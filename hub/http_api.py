"""Minimal standard-library HTTP router & unified error envelope for Starlight FPS Hub."""
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit


@dataclass
class JsonResponse:
    payload: Any
    status: int = 200
    error_code: str | None = None


@dataclass
class BytesResponse:
    body: bytes
    content_type: str = "text/html; charset=utf-8"
    status: int = 200


@dataclass
class RequestContext:
    method: str
    path: str
    query: dict
    data: Any = None
    request_id: str = ""
    headers: dict = field(default_factory=dict)


def enrich_json_payload(
    payload: Any,
    request_id: str,
    status: int,
    log_writable: bool = True,
    error_code: str | None = None,
) -> dict:
    out = dict(payload) if isinstance(payload, dict) else {"data": payload}
    ok = bool(out.get("ok", status < 400))
    out["ok"] = ok
    out["request_id"] = request_id
    if ok:
        out["problem"] = None
    else:
        code = error_code
        if not code:
            if status == 404:
                code = "not_found"
            elif status == 400:
                code = "invalid_json"
            elif status == 409:
                code = "busy"
            elif status == 503:
                code = "overloaded"
            elif status >= 500:
                code = "internal"
            else:
                code = "operation_failed"
        msg = out.get("error") or out.get("msg") or out.get("message") or "操作失败"
        if not isinstance(msg, str):
            msg = str(msg)
        if not log_writable and status >= 500 and "日志不可写" not in msg:
            msg = f"{msg}（日志不可写）"
            out["error"] = msg
        out["problem"] = {"code": code, "message": msg}
    return out


class Router:
    def __init__(self):
        self._exact: dict[tuple[str, str], Callable[[RequestContext], Any]] = {}
        self._dynamic: list[tuple[str, Callable[[str], Any], Callable[[RequestContext, Any], Any]]] = []

    def add(self, method: str, path: str, handler: Callable[[RequestContext], Any]) -> None:
        key = (method.upper(), path)
        if key in self._exact:
            raise ValueError(f"Duplicate route registered: {key}")
        self._exact[key] = handler

    def add_dynamic(
        self,
        method: str,
        matcher: Callable[[str], Any],
        handler: Callable[[RequestContext, Any], Any],
    ) -> None:
        self._dynamic.append((method.upper(), matcher, handler))

    def dispatch(
        self,
        method: str,
        raw_target: str,
        data: Any = None,
        request_id: str = "",
        headers: dict | None = None,
    ):
        m = method.upper()
        parts = urlsplit(raw_target)
        ctx = RequestContext(
            method=m,
            path=parts.path,
            query=parse_qs(parts.query),
            data=data,
            request_id=request_id,
            headers={k.lower(): v for k, v in (headers or {}).items()},
        )
        fn = self._exact.get((m, ctx.path))
        if fn is not None:
            return fn(ctx)
        for dm, matcher, handler in self._dynamic:
            if dm == m:
                matched = matcher(ctx.path)
                if matched is not None:
                    return handler(ctx, matched)
        if m == "POST":
            return JsonResponse({"ok": False, "error": "Unknown API"}, status=404, error_code="not_found")
        return JsonResponse({"ok": False, "error": "Not Found"}, status=404, error_code="not_found")
