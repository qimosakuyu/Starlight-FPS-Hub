#!/usr/bin/env python3
"""Starlight FPS Hub v3 - Thin HTTP router with multi-thread batch query & single-instance guard."""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, urlsplit

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from hub.routes_system import STATIC_ASSETS
from hub.runtime import AppLogger
from hub.automation import DispatchQueue, cs2_archive, link_id, mark_local
import hub_services as svc  # noqa: E402

UI_FILE = BASE_DIR / "ui" / "index.html"
LAST_PING = 0.0
CS2_GSI_LOCK = threading.Lock()
CS2_GSI_STATE = {"ts": 0.0, "map": "", "phase": "", "activity": "", "in_game": False}


def update_cs2_gsi(data: dict) -> dict:
    if not isinstance(data, dict):
        return {"ok": True}
    mp = data.get("map") if isinstance(data.get("map"), dict) else {}
    pl = data.get("player") if isinstance(data.get("player"), dict) else {}
    map_name = str(mp.get("name") or "").strip()
    phase = str(mp.get("phase") or "").strip()
    activity = str(pl.get("activity") or "").strip().lower()
    in_game = bool(map_name) or activity == "playing"
    with CS2_GSI_LOCK:
        CS2_GSI_STATE.update({
            "ts": time.time(),
            "map": map_name,
            "phase": phase,
            "activity": activity,
            "in_game": in_game,
        })
    return {"ok": True}


def _probe_cs2_console_connecting() -> tuple[bool, str]:
    """Check recent CS2 console.log transitions to detect server connecting/loading before GSI fires."""
    try:
        cs2_root = svc.get_cs2_root()
        log_path = cs2_root / "game" / "csgo" / "console.log"
        if not log_path.is_file():
            return False, ""
        st = log_path.stat()
        if time.time() - st.st_mtime > 180.0:
            return False, ""
        with log_path.open("rb") as f:
            size = st.st_size
            f.seek(max(0, size - 6144))
            tail = f.read().decode("utf-8", errors="replace")
        state = ""
        for line in tail.splitlines():
            low = line.lower()
            if any(k in low for k in (
                "csgo_game_ui_state_mainmenu",
                "disconnect:",
                "server is full",
                "connection failed",
                "failed to connect",
                "disconnected from server",
                "switchloopmode(levelload -> mainmenu)",
            )):
                if "-> csgo_game_ui_state_loadingscreen" in low or "-> csgo_game_ui_state_ingame" in low:
                    state = "loading"
                else:
                    state = "menu"
            elif any(k in low for k in (
                "csgo_game_ui_state_loadingscreen",
                "csgo_game_ui_state_ingame",
                "connecting to",
                "connected to ",
                "signonstate_connected",
                "signonstate_new",
                "signonstate_prespawn",
                "signonstate_spawn",
                "signonstate_full",
                "loading map",
                "clientputinserver",
            )):
                state = "connecting"
        if state in ("connecting", "loading"):
            return True, f"console:{state}"
    except Exception:
        pass
    return False, ""


def get_cs2_in_game_status() -> dict:
    now = time.time()
    with CS2_GSI_LOCK:
        st = dict(CS2_GSI_STATE)
    gsi_active = st["ts"] > 0 and (now - st["ts"] <= 15.0)
    gsi_in_game = bool(gsi_active and st["in_game"])
    gsi_loading = bool(
        gsi_active and not gsi_in_game and (
            st["activity"] in ("loading", "textinput")
            or (bool(st["phase"]) and st["phase"].lower() != "menu")
        )
    )
    console_conn, console_reason = _probe_cs2_console_connecting()
    connecting = bool(gsi_loading or console_conn)
    should_stop_queue = bool(gsi_in_game or connecting)
    reason = "gsi_in_game" if gsi_in_game else ("gsi_loading" if gsi_loading else console_reason)
    return {
        "ok": True,
        "in_game": gsi_in_game,
        "connecting": connecting,
        "should_stop_queue": should_stop_queue,
        "reason": reason,
        "gsi_active": gsi_active,
        "map": st["map"] if gsi_active else "",
        "phase": st["phase"] if gsi_active else "",
        "activity": st["activity"] if gsi_active else "",
    }
CLIENT_SEEN = False
SERVER_REF = None
ACTIVE_PORT = 18766
MUTEX_HANDLE = None


def acquire_single_instance(port: int = 18766) -> bool:
    """Ensure only one backend instance runs; if already up, focus window and exit."""
    global MUTEX_HANDLE
    try:
        kernel32 = ctypes.windll.kernel32
        h = kernel32.CreateMutexW(None, False, "Global\\StarlightFPSHub_v3_Mutex")
        err = kernel32.GetLastError()
        MUTEX_HANDLE = h
        if err == 183:  # ERROR_ALREADY_EXISTS
            try:
                webbrowser.open(f"http://localhost:{port}/")
            except Exception:
                pass
            return False
    except Exception:
        pass
    return True


# --- Auto Watch Downloads ---
AUTO_IMPORTED_FILE = BASE_DIR / "auto_imported.json"
AUTO_LOGS = []
DISPATCH = DispatchQueue(BASE_DIR / "dispatch_queue.json")


def add_auto_log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    AUTO_LOGS.insert(0, f"[{ts}] {msg}")
    del AUTO_LOGS[30:]


def load_imported_set() -> set:
    if AUTO_IMPORTED_FILE.exists():
        try:
            return set(json.loads(AUTO_IMPORTED_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return set()


def save_imported_set(s: set):
    tmp = AUTO_IMPORTED_FILE.with_name(f".{AUTO_IMPORTED_FILE.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(sorted(s), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, AUTO_IMPORTED_FILE)


def init_download_baseline():
    if AUTO_IMPORTED_FILE.exists():
        return
    cfg = svc.load_hub_cfg()
    if not cfg.get("download_dir"):
        return
    dl = Path(cfg["download_dir"])
    known = set()
    if dl.exists():
        for p in dl.iterdir():
            if not p.name.startswith("."):
                known.add(p.name)
    save_imported_set(known)


def get_path_size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    total = 0
    for sub in p.rglob("*"):
        if sub.is_file():
            try:
                total += sub.stat().st_size
            except Exception:
                pass
    return total


def _is_likely_cs2_mod_zip(p: Path) -> bool:
    return cs2_archive(p, svc.SEVENZA_EXE)


def auto_watch_loop():
    init_download_baseline()
    pending_sizes = {}
    exts = {".zip", ".7z", ".rar", ".vpk", ".vpkmod"}
    while True:
        time.sleep(4)
        try:
            cfg = svc.load_hub_cfg()
            if not cfg.get("auto_watch", True):
                continue
            if not cfg.get("download_dir"):
                continue
            dl = Path(cfg["download_dir"])
            if not dl.is_dir():
                continue
            if not AUTO_IMPORTED_FILE.exists():
                init_download_baseline()
            known = load_imported_set()
            for p in list(dl.iterdir()):
                if p.name.startswith(".") or p.name in known:
                    continue
                if p.suffix.lower() in {".tmp", ".part", ".crdownload", ".gopeed"}:
                    continue
                is_cand = (p.is_file() and p.suffix.lower() in exts) or (
                    p.is_dir() and any(x.suffix.lower() in exts for x in p.rglob("*"))
                )
                if not is_cand:
                    continue
                sz = get_path_size(p)
                if sz <= 0:
                    continue
                prev = pending_sizes.get(p.name)
                if prev is None or prev != sz:
                    pending_sizes[p.name] = sz
                    continue
                pending_sizes.pop(p.name, None)
                if not _is_likely_cs2_mod_zip(p):
                    known.add(p.name)
                    save_imported_set(known)
                    add_auto_log("自动跳过未识别为 CS2 的文件")
                    continue
                name = p.name if p.is_dir() else p.stem
                target_name = p.name if (p.is_dir() or p.suffix.lower() in (".vpk", ".vpkmod")) else p.stem
                if target_name and (svc.MODS_DIR / target_name).exists():
                    add_auto_log(f"本地已有同名模组（{target_name}），跳过自动覆盖")
                    known.add(p.name)
                    save_imported_set(known)
                    continue
                try:
                    res = svc.import_mod_archive(str(p), automatic=True)
                except Exception:
                    res = {"ok": False}
                if res.get("duplicate"):
                    add_auto_log(f"本地已有同名模组（{target_name}），跳过自动覆盖")
                    known.add(p.name)
                    save_imported_set(known)
                    continue
                DISPATCH.record_import(name, bool(res.get("ok")))
                known.add(p.name)
                save_imported_set(known)
                if res.get("ok"):
                    add_auto_log("自动入库成功")
                else:
                    add_auto_log("自动入库失败，请检查下载文件")
        except Exception:
            add_auto_log("下载目录监控异常")


def get_auto_status() -> dict:
    cfg = svc.load_hub_cfg()
    return {
        "ok": True,
        "auto_watch": cfg.get("auto_watch", True),
        "parse_wait": cfg.get("parse_wait", 5.5),
        "download_dir": cfg.get("download_dir", ""),
        "cal": cfg.get("asterlink_cal", {}),
        "logs": AUTO_LOGS[:12],
        "queue": DISPATCH.snapshot(),
        "library_version": svc.MODS_DIR.stat().st_mtime_ns if svc.MODS_DIR.is_dir() else 0,
    }


_DESKTOP_LOCK = threading.Lock()
_SCAN_LOCK = threading.Lock()


def do_calibrate_slot(slot: str) -> dict:
    if not _DESKTOP_LOCK.acquire(blocking=False):
        return {"ok": False, "_busy": True, "error": "桌面自动化正在执行中，请稍后再校准"}
    try:
        import asterlink_auto
        res = asterlink_auto.capture_point_relative(3.0)
        if res.get("ok"):
            def _mut(cfg):
                cal = cfg.get("asterlink_cal") or {}
                cal[slot] = {"rx": res["rx"], "ry": res["ry"]}
                cfg["asterlink_cal"] = cal
            cfg = svc.update_config(_mut)
            add_auto_log(f"已校准文析助手 [{slot}] 坐标 ({res['rx']}, {res['ry']})")
            return {"ok": True, "cal": cfg.get("asterlink_cal", {}), "msg": f"校准成功！已记录 {slot} 相对坐标"}
        return res
    finally:
        _DESKTOP_LOCK.release()


def _dispatch(key):
    def send(link):
        import asterlink_auto
        cfg = svc.load_hub_cfg()
        return asterlink_auto.dispatch_link_to_asterlink(
            link, cfg.get("asterlink_cal", {}), parse_wait=cfg.get("parse_wait", 5.5)
        )
    res = DISPATCH.dispatch(key, send)
    add_auto_log("已执行文析派发操作" if res.get("ok") else "文析派发失败")
    return res


def do_auto_send(link: str, retry_id="") -> dict:
    if not _DESKTOP_LOCK.acquire(blocking=False):
        return {"ok": False, "_busy": True, "error": "桌面自动化正在执行中，请稍后再推送"}
    try:
        if retry_id and not any(r["id"] == retry_id and r["state"] == "failed" for r in DISPATCH.snapshot()):
            return {"ok": False, "error": "仅可重试失败记录"}
        if retry_id:
            link = DISPATCH.links.get(retry_id, "")
        key = retry_id or link_id(link)
        item = {}
        for video in get_bili_mods().get("items", []):
            found = next((c for c in video.get("clues") or [] if link_id(c) == key), None)
            if found:
                link, item = found, video
                break
        if not link.startswith(("http://", "https://")):
            return {"ok": False, "error": "缺少下载链接，请刷新雷达"}
        if not DISPATCH.enqueue([(link, item)]):
            return {"ok": False, "error": "已入库或已派发，跳过重复任务"}
        return _dispatch(key)
    finally:
        _DESKTOP_LOCK.release()


def do_auto_batch_send() -> dict:
    if not _DESKTOP_LOCK.acquire(blocking=False):
        return {"ok": False, "_busy": True, "error": "桌面自动化正在执行中，请勿重复启动批量推送"}
    keys = []
    started = False

    def worker():
        try:
            for key in keys:
                if JOB_MANAGER.stop_event.is_set():
                    break
                _dispatch(key)
                if JOB_MANAGER.stop_event.wait(2.5):
                    break
        finally:
            try:
                DISPATCH.interrupt(keys)
            finally:
                _DESKTOP_LOCK.release()

    try:
        links = []
        for item in get_bili_mods().get("items", []):
            for clue in item.get("clues") or []:
                if clue.startswith(("https://", "http://")) and any(
                        host in clue.lower() for host in ("pan.", "123pan", "lanzou")):
                    links.append((clue, item))
                    break
        keys = DISPATCH.enqueue(links)
        if not keys:
            return {"ok": False, "error": "没有待派发的网盘链接，已跳过本地和已派发项"}
        th = threading.Thread(target=worker, daemon=True)
        JOB_MANAGER.track_thread(th)
        th.start()
        started = True
        return {"ok": True, "msg": f"已排队 {len(keys)} 项，期间请勿晃动鼠标"}
    finally:
        if not started:
            _DESKTOP_LOCK.release()
            if keys:
                DISPATCH.interrupt(keys)


def get_bili_mods() -> dict:
    cache = BASE_DIR / "bili_mods_cache.json"
    if not cache.exists():
        return {"ok": True, "updated_at": "", "count": 0, "items": []}
    try:
        data = json.loads(cache.read_text(encoding="utf-8"))
        mark_local(data.get("items", []), svc.MODS_DIR)
        return {"ok": True, **data}
    except Exception as e:
        return {"ok": False, "error": str(e), "items": []}


def _run_bili_scan_core(custom_kw: str = "") -> dict:
    import bili_mod_radar
    kws = [k.strip() for k in custom_kw.split(",") if k.strip()] if custom_kw.strip() else None
    items = bili_mod_radar.search_mods(keywords=kws, per_kw=12, fetch_details=True)
    mark_local(items, svc.MODS_DIR)
    return {"ok": True, "count": len(items), "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "items": items}


def scan_bili_mods(custom_kw: str = "") -> dict:
    if not _SCAN_LOCK.acquire(blocking=False):
        return {"ok": False, "_busy": True, "error": "B站雷达正在扫描中，请稍候"}
    try:
        return _run_bili_scan_core(custom_kw)
    finally:
        _SCAN_LOCK.release()


def start_async_bili_scan(custom_kw: str = "") -> dict:
    if not _SCAN_LOCK.acquire(blocking=False):
        return {"ok": False, "_busy": True, "error": "B站雷达正在扫描中，请稍候"}
    if not HEAVY_GUARD.try_acquire():
        _SCAN_LOCK.release()
        return {"ok": False, "_busy": True, "error": "当前重操作槽位已满，请稍后再试"}
    rec = JOB_MANAGER.create_job("bili_scan")
    jid = rec["job_id"]

    def worker():
        JOB_MANAGER.mark_running(jid)
        try:
            res = _run_bili_scan_core(custom_kw)
            JOB_MANAGER.mark_done(jid, ok=True, result=res)
        except Exception as exc:
            APP_LOGGER.log_exception(jid, "BG", "/api/bili/scan", exc)
            JOB_MANAGER.mark_done(jid, ok=False, error=str(exc))
        finally:
            HEAVY_GUARD.release()
            _SCAN_LOCK.release()

    th = threading.Thread(target=worker, daemon=True)
    JOB_MANAGER.track_thread(th)
    th.start()
    return {
        "ok": True,
        "job_id": jid,
        "status": "queued",
        "status_url": f"/api/jobs/{jid}",
    }


class _DeferredLogger(AppLogger):
    """Import and read-only probes must not create the log directory or file."""
    def _init_handler(self):
        pass

    def enable(self):
        if self._handler is None:
            super()._init_handler()


def _build_router():
    import importlib
    http_api = importlib.import_module("hub.http_api")
    runtime = importlib.import_module("hub.runtime")
    routes_system = importlib.import_module("hub.routes_system")
    routes_exg = importlib.import_module("hub.routes_exg")
    routes_games = importlib.import_module("hub.routes_games")
    routes_auto = importlib.import_module("hub.routes_auto")
    router = http_api.Router()
    srv_mod = sys.modules[__name__]
    routes_system.register_system_routes(router, srv_mod)
    routes_exg.register_exg_routes(router, srv_mod)
    routes_games.register_game_routes(router, srv_mod)
    routes_auto.register_auto_routes(router, srv_mod)
    app_logger = _DeferredLogger(BASE_DIR / "logs" / "app.log")
    display_res = importlib.import_module("hub.display_res")
    heavy_guard = runtime.HeavySlotGuard(max_slots=4)
    job_manager = runtime.JobManager()
    apex_res_sync = display_res.ApexResSyncManager(svc, app_logger=app_logger)
    return router, http_api, runtime, app_logger, heavy_guard, job_manager, apex_res_sync


ROUTER, _HTTP_API, _RUNTIME, APP_LOGGER, HEAVY_GUARD, JOB_MANAGER, APEX_RES_SYNC = _build_router()


def create_server(host: str = "127.0.0.1", port: int = 18766, max_connections: int = 16, *, readonly: bool = False):
    if readonly:
        if host not in ("127.0.0.1", "localhost"):
            raise ValueError("只读体检仅允许本机回环地址")
    else:
        svc.init_paths(BASE_DIR)
        APP_LOGGER.enable()
    return _RUNTIME.BoundedThreadingHTTPServer(
        (host, port),
        ReadOnlyHandler if readonly else Handler,
        max_connections=max_connections,
        app_logger=None if readonly else APP_LOGGER,
    )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send_bytes(self, raw: bytes, content_type: str, code: int = 200) -> bool:
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return True
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return False

    def _send_json(self, obj, code=200) -> bool:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        return self._send_bytes(raw, "application/json; charset=utf-8", code=code)

    def _read_json(self):
        raw_len = self.headers.get("Content-Length")
        if raw_len is None or raw_len == "":
            return {}
        try:
            n = int(raw_len)
            if n < 0:
                raise ValueError("negative Content-Length")
        except Exception as exc:
            raise ValueError("非法的请求长度") from exc
        if n == 0:
            return {}
        raw = self.rfile.read(n).decode("utf-8", errors="replace").strip()
        if not raw:
            return {}
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return parsed

    def _write_resp(self, resp, req_id: str) -> bool:
        if isinstance(resp, _HTTP_API.BytesResponse):
            return self._send_bytes(resp.body, resp.content_type, resp.status)
        enriched = _HTTP_API.enrich_json_payload(
            resp.payload,
            request_id=req_id,
            status=resp.status,
            log_writable=APP_LOGGER.writable,
            error_code=getattr(resp, "error_code", None),
        )
        return self._send_json(enriched, resp.status)

    def do_GET(self):
        t0 = time.perf_counter()
        req_id = _RUNTIME.new_request_id()
        try:
            resp = ROUTER.dispatch("GET", self.path, request_id=req_id, headers=dict(self.headers.items()))
            ok_write = self._write_resp(resp, req_id)
            note = "" if ok_write else "client_disconnected"
            APP_LOGGER.log_request(req_id, "GET", self.path, resp.status, (time.perf_counter() - t0) * 1000, note=note)
        except Exception as exc:
            APP_LOGGER.log_exception(req_id, "GET", self.path, exc)
            err = _HTTP_API.enrich_json_payload(
                {"ok": False, "error": f"{exc} (编号 {req_id})"},
                request_id=req_id,
                status=500,
                log_writable=APP_LOGGER.writable,
                error_code="internal",
            )
            self._send_json(err, 500)

    def do_POST(self):
        t0 = time.perf_counter()
        req_id = _RUNTIME.new_request_id()
        try:
            data = self._read_json()
        except Exception as exc:
            APP_LOGGER.log_request(req_id, "POST", self.path, 400, (time.perf_counter() - t0) * 1000, note=f"invalid_json:{exc}")
            err = _HTTP_API.enrich_json_payload(
                {"ok": False, "error": f"请求 JSON 解析失败：{exc}"},
                request_id=req_id,
                status=400,
                log_writable=APP_LOGGER.writable,
                error_code="invalid_json",
            )
            self._send_json(err, 400)
            return

        try:
            resp = ROUTER.dispatch("POST", self.path, data=data, request_id=req_id, headers=dict(self.headers.items()))
            ok_write = self._write_resp(resp, req_id)
            note = "" if ok_write else "client_disconnected"
            APP_LOGGER.log_request(req_id, "POST", self.path, resp.status, (time.perf_counter() - t0) * 1000, note=note)
        except Exception as exc:
            APP_LOGGER.log_exception(req_id, "POST", self.path, exc)
            err = _HTTP_API.enrich_json_payload(
                {"ok": False, "error": f"{exc} (编号 {req_id})"},
                request_id=req_id,
                status=500,
                log_writable=APP_LOGGER.writable,
                error_code="internal",
            )
            self._send_json(err, 500)


class ReadOnlyHandler(Handler):
    """Deny before reading a body, resolving a write handler or emitting request logs."""
    allowed = frozenset({"/", "/index.html", "/api/health", "/api/apex/status",
                         "/api/cs2/cloud/get", *STATIC_ASSETS})

    def parse_request(self):
        if not super().parse_request():
            return False
        try:
            self.route_path = urlsplit(self.path).path
        except ValueError:
            self.route_path = ""
        if self.command == "GET" and self.route_path in self.allowed:
            return True
        self.close_connection = True
        self._write_resp(_HTTP_API.JsonResponse(
            {"ok": False, "error": "只读体检模式禁止此操作"}, status=403, error_code="readonly"
        ), _RUNTIME.new_request_id())
        return False

    def do_GET(self):
        req_id = _RUNTIME.new_request_id()
        try:
            resp = ROUTER.dispatch("GET", self.path, request_id=req_id, headers=dict(self.headers.items()))
            if self.route_path == "/api/health":
                resp.payload.update(readonly=True, port=self.server.server_port)
            self._write_resp(resp, req_id)
        except Exception:
            self._send_json({"ok": False, "error": "只读体检失败", "request_id": req_id}, 500)


def _probe_edge_app_state() -> str:
    """Tri-state probe: ALIVE | GONE | UNKNOWN. Timeout/error returns UNKNOWN and keeps server alive."""
    try:
        ps = (
            "$p = Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" -ErrorAction SilentlyContinue | "
            "Where-Object { $_.CommandLine -like '*Starlight-FPS-Hub*.edge_app_profile*' -and $_.CommandLine -notlike '*--type=*' }; "
            "if ($p) { 'ALIVE' } else { 'GONE' }"
        )
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=0x08000000,
        )
        if r.returncode != 0:
            return "UNKNOWN"
        out = (r.stdout or "").strip()
        if "ALIVE" in out:
            return "ALIVE"
        if "GONE" in out:
            return "GONE"
        return "UNKNOWN"
    except Exception:
        return "UNKNOWN"


def watchdog():
    global LAST_PING
    while True:
        time.sleep(4)
        if CLIENT_SEEN and (time.time() - LAST_PING > 25):
            state = _probe_edge_app_state()
            if state in ("ALIVE", "UNKNOWN"):
                LAST_PING = time.time()
                continue
            if SERVER_REF:
                SERVER_REF.shutdown()
            break



def vpkmod_guard_loop():
    """Keep enabled .vpkmod mods active permanently across Steam Workshop updates."""
    while not JOB_MANAGER.stop_event.wait(90.0):
        try:
            r = svc.check_and_reapply_vpkmods(force=False)
            if r.get("reapplied"):
                APP_LOGGER.info("vpkmod_guard auto-reapplied: %s", r.get("msg", ""))
        except Exception as e:
            APP_LOGGER.warning("vpkmod_guard error: %s", e)

def main():
    global SERVER_REF
    host = "127.0.0.1"
    port = 18766
    if "--readonly" in sys.argv:
        with create_server(host, port, readonly=True) as srv:
            print(f"Starlight FPS Hub readonly at http://{host}:{port}/", flush=True)
            srv.serve_forever()
        return
    if not acquire_single_instance(port):
        return
    try:
        srv = create_server(host, port)
    except OSError as exc:
        # Check if 18766 is already our own Starlight FPS Hub via side-effect-free /api/health
        try:
            import urllib.request as _ur
            with _ur.urlopen(f"http://{host}:{port}/api/health", timeout=1.2) as _r:
                _info = json.loads(_r.read().decode("utf-8", errors="replace"))
                if _info.get("service") == "starlight-fps-hub":
                    webbrowser.open(f"http://{host}:{port}/")
                    return
        except Exception:
            pass
        APP_LOGGER.log_exception("boot", "BIND", f"{host}:{port}", exc)
        print(f"[ERROR] 端口 {host}:{port} 已被其他程序占用，已中止启动并保留现有 CS2 GSI 配置。")
        return
    global ACTIVE_PORT
    ACTIVE_PORT = port
    SERVER_REF = srv
    threading.Thread(target=auto_watch_loop, daemon=True).start()
    threading.Thread(target=vpkmod_guard_loop, daemon=True).start()
    threading.Thread(target=APEX_RES_SYNC.watch_loop, args=(JOB_MANAGER.stop_event,), daemon=True).start()
    url = "http://" + host + ":" + str(port) + "/"

    try:
        from hub.config import sync_avatar_icons
        sync_avatar_icons(BASE_DIR)
    except Exception:
        pass
    try:
        svc.ensure_cs2_gsi_config(port)
    except Exception:
        pass

    if "--launch-app" in sys.argv:
        threading.Thread(target=watchdog, daemon=True).start()
        edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
        if not edge.exists():
            edge = Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
        if edge.exists():
            app_profile = BASE_DIR / ".edge_app_profile"
            app_profile.mkdir(parents=True, exist_ok=True)
            subprocess.Popen([
                str(edge),
                f"--user-data-dir={app_profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-timer-throttling",
                "--disable-renderer-backgrounding",
                "--disable-backgrounding-occluded-windows",
                f"--app={url}",
                "--window-size=1320,880",
            ])
        else:
            webbrowser.open(url)
    else:
        print(f"Starlight FPS Hub running at {url}")

    try:
        srv.serve_forever()
    finally:
        JOB_MANAGER.request_shutdown(wait_timeout=2.0)
        APEX_RES_SYNC.shutdown_restore()
        srv.server_close()


if __name__ == "__main__":
    main()
