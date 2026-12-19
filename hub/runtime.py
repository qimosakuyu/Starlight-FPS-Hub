"""Application rotating logger, bounded HTTP server & concurrency guards (S3 + S4)."""
import json
import logging
import socket
import threading
import time
import traceback
import uuid
from http.server import ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from pathlib import Path


def new_request_id() -> str:
    return f"r-{uuid.uuid4().hex[:8]}"


class AppLogger:
    def __init__(self, log_path: Path, max_bytes: int = 1048576, backup_count: int = 3):
        self.log_path = Path(log_path)
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self.writable = False
        self._handler = None
        self._logger = logging.getLogger(f"app_log_{id(self)}")
        self._logger.setLevel(logging.INFO)
        self._logger.propagate = False
        self._init_handler()

    def _init_handler(self) -> None:
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(
                str(self.log_path),
                maxBytes=self.max_bytes,
                backupCount=self.backup_count,
                encoding="utf-8",
            )
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            self._logger.addHandler(handler)
            self._handler = handler
            self.writable = True
        except Exception:
            self.writable = False
            self._handler = None

    def close(self) -> None:
        if self._handler is not None:
            try:
                self._logger.removeHandler(self._handler)
                self._handler.close()
            except Exception:
                pass
            self._handler = None

    def _safe_log(self, level: int, msg: str) -> None:
        if not self.writable or self._handler is None:
            return
        try:
            self._logger.log(level, msg)
        except Exception:
            self.writable = False

    def log_request(
        self,
        request_id: str,
        method: str,
        path: str,
        status: int,
        elapsed_ms: float,
        note: str = "",
    ) -> None:
        extra = f" note={note}" if note else ""
        self._safe_log(
            logging.INFO,
            f"req={request_id} {method} {path} status={status} ms={elapsed_ms:.1f}{extra}",
        )

    def log_exception(self, request_id: str, method: str, path: str, exc: BaseException) -> None:
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
        self._safe_log(
            logging.ERROR,
            f"req={request_id} {method} {path} unhandled={type(exc).__name__}: {exc}\n{tb}",
        )


class HeavySlotGuard:
    """Non-blocking bounded semaphore for heavy operations (default 4)."""

    def __init__(self, max_slots: int = 4):
        self.max_slots = max_slots
        self._sem = threading.BoundedSemaphore(max_slots)
        self._lock = threading.Lock()
        self._active = 0

    @property
    def active_count(self) -> int:
        with self._lock:
            return self._active

    def try_acquire(self) -> bool:
        if not self._sem.acquire(blocking=False):
            return False
        with self._lock:
            self._active += 1
        return True

    def release(self) -> None:
        with self._lock:
            self._active = max(0, self._active - 1)
        self._sem.release()


class BoundedThreadingHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer that caps active connections before spawning threads."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address,
        RequestHandlerClass,
        max_connections: int = 16,
        socket_timeout: float = 15.0,
        app_logger: AppLogger | None = None,
    ):
        self.max_connections = max_connections
        self.socket_timeout = socket_timeout
        self.app_logger = app_logger
        self._conn_sem = threading.BoundedSemaphore(max_connections)
        self._active_lock = threading.Lock()
        self._active_conns = 0
        super().__init__(server_address, RequestHandlerClass)

    @property
    def active_connections(self) -> int:
        with self._active_lock:
            return self._active_conns

    def _reject_503(self, request) -> None:
        req_id = new_request_id()
        body = json.dumps(
            {
                "ok": False,
                "request_id": req_id,
                "error": "Server Busy",
                "message": "当前并发连接已满，请稍后重试",
                "problem": {"code": "overloaded", "message": "当前并发连接已满，请稍后重试"},
            },
            ensure_ascii=False,
        ).encode("utf-8")
        hdr = (
            "HTTP/1.1 503 Service Unavailable\r\n"
            "Content-Type: application/json; charset=utf-8\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode("ascii")
        try:
            request.settimeout(0.5)
            request.sendall(hdr + body)
        except Exception:
            pass
        finally:
            try:
                self.shutdown_request(request)
            except Exception:
                pass
        if self.app_logger is not None:
            self.app_logger.log_request(req_id, "CONN", "/", 503, 0.0, note="conn_limit_503")

    def process_request(self, request, client_address):
        if not self._conn_sem.acquire(blocking=False):
            self._reject_503(request)
            return
        with self._active_lock:
            self._active_conns += 1
        try:
            t = threading.Thread(
                target=self.process_request_thread,
                args=(request, client_address),
                daemon=self.daemon_threads,
            )
            t.start()
        except Exception:
            with self._active_lock:
                self._active_conns = max(0, self._active_conns - 1)
            self._conn_sem.release()
            try:
                self.shutdown_request(request)
            except Exception:
                pass

    def process_request_thread(self, request, client_address):
        try:
            try:
                request.settimeout(self.socket_timeout)
            except Exception:
                pass
            super().process_request_thread(request, client_address)
        finally:
            with self._active_lock:
                self._active_conns = max(0, self._active_conns - 1)
            self._conn_sem.release()


class JobManager:
    """In-memory async job tracker for slow operations (e.g. Bilibili radar scan)."""

    def __init__(self, max_finished: int = 20, ttl_seconds: float = 600.0):
        self.max_finished = max_finished
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._jobs: dict[str, dict] = {}
        self._threads: list[threading.Thread] = []
        self.stop_event = threading.Event()

    def _prune_locked(self) -> None:
        now = time.time()
        finished = []
        for jid, info in list(self._jobs.items()):
            if info["status"] in ("succeeded", "failed"):
                if now - info.get("finished_at", now) > self.ttl_seconds:
                    del self._jobs[jid]
                else:
                    finished.append((info.get("finished_at", now), jid))
        if len(finished) > self.max_finished:
            finished.sort()
            for _, jid in finished[: len(finished) - self.max_finished]:
                self._jobs.pop(jid, None)

    def create_job(self, kind: str) -> dict:
        jid = f"job-{uuid.uuid4().hex[:10]}"
        now = time.time()
        rec = {
            "job_id": jid,
            "kind": kind,
            "status": "queued",
            "created_at": now,
            "finished_at": None,
            "result": None,
            "error": None,
        }
        with self._lock:
            self._prune_locked()
            self._jobs[jid] = rec
        return dict(rec)

    def mark_running(self, jid: str) -> None:
        with self._lock:
            if jid in self._jobs:
                self._jobs[jid]["status"] = "running"

    def mark_done(self, jid: str, ok: bool, result=None, error: str | None = None) -> None:
        with self._lock:
            if jid in self._jobs:
                self._jobs[jid]["status"] = "succeeded" if ok else "failed"
                self._jobs[jid]["finished_at"] = time.time()
                self._jobs[jid]["result"] = result
                self._jobs[jid]["error"] = error
            self._prune_locked()

    def get_job(self, jid: str) -> dict | None:
        with self._lock:
            self._prune_locked()
            rec = self._jobs.get(jid)
            return dict(rec) if rec is not None else None

    def track_thread(self, th: threading.Thread) -> None:
        with self._lock:
            self._threads = [t for t in self._threads if t.is_alive()]
            self._threads.append(th)

    def request_shutdown(self, wait_timeout: float = 3.0) -> None:
        self.stop_event.set()
        with self._lock:
            threads = list(self._threads)
        deadline = time.time() + wait_timeout
        for t in threads:
            rem = max(0.05, deadline - time.time())
            if t.is_alive():
                t.join(timeout=rem)
