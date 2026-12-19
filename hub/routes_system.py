import os
"""System, HTML root, static asset whitelist, ping, overview, open, shortcut, shutdown and reinstall routes."""
import json
import threading
import time
from .http_api import BytesResponse, JsonResponse, RequestContext, Router

STATIC_ASSETS = {
    "/assets/app.css": ("ui/assets/app.css", "text/css; charset=utf-8"),
    "/assets/core.js": ("ui/assets/core.js", "text/javascript; charset=utf-8"),
    "/assets/exg.js": ("ui/assets/exg.js", "text/javascript; charset=utf-8"),
    "/assets/apex.js": ("ui/assets/apex.js", "text/javascript; charset=utf-8"),
    "/assets/crosshair.js": ("ui/assets/crosshair.js", "text/javascript; charset=utf-8"),
    "/assets/cs2.js": ("ui/assets/cs2.js", "text/javascript; charset=utf-8"),
    "/assets/radar-auto.js": ("ui/assets/radar-auto.js", "text/javascript; charset=utf-8"),
    "/assets/reinstall.js": ("ui/assets/reinstall.js", "text/javascript; charset=utf-8"),
    "/assets/app.js": ("ui/assets/app.js", "text/javascript; charset=utf-8"),
    "/assets/avatar.png": ("ui/assets/avatar.png", "image/png"),
    "/assets/avatar.ico": ("ui/assets/avatar.ico", "image/x-icon"),
    "/favicon.ico": ("starlight.ico", "image/x-icon"),
    "/manifest.webmanifest": ("ui/manifest.webmanifest", "application/manifest+json; charset=utf-8"),
}


def register_system_routes(router: Router, srv_mod) -> None:
    def handle_root(_ctx: RequestContext):
        srv_mod.CLIENT_SEEN = True
        srv_mod.LAST_PING = time.time()
        raw = srv_mod.UI_FILE.read_bytes()
        return BytesResponse(raw, content_type="text/html; charset=utf-8", status=200)

    def make_static_handler(rel_path: str, mime: str):
        def _handler(_ctx: RequestContext):
            f = srv_mod.BASE_DIR / rel_path
            if (not f.exists() or not f.is_file()) and rel_path == "ui/assets/avatar.ico":
                f = srv_mod.BASE_DIR / "starlight.ico"
            if not f.exists() or not f.is_file():
                return JsonResponse({"ok": False, "error": "Not Found"}, status=404, error_code="not_found")
            return BytesResponse(f.read_bytes(), content_type=mime, status=200)
        return _handler

    def handle_ping(_ctx: RequestContext):
        srv_mod.CLIENT_SEEN = True
        srv_mod.LAST_PING = time.time()
        return JsonResponse({"ok": True}, status=200)

    def handle_health(_ctx: RequestContext):
        return JsonResponse({
            "ok": True,
            "service": "starlight-fps-hub",
            "pid": os.getpid(),
            "port": getattr(srv_mod, "ACTIVE_PORT", 18766),
        }, status=200)

    def handle_overview(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.get_overview_status(), status=200)

    def handle_get_prefs(_ctx: RequestContext):
        cfg = srv_mod.svc.load_hub_cfg()
        prefs = cfg.get("ui_prefs") if isinstance(cfg.get("ui_prefs"), dict) else {}
        return JsonResponse({"ok": True, "prefs": prefs}, status=200)

    def handle_save_prefs(ctx: RequestContext):
        data = ctx.data if isinstance(ctx.data, dict) else {}
        def _mut(cfg):
            cur = cfg.get("ui_prefs") if isinstance(cfg.get("ui_prefs"), dict) else {}
            cur.update(data)
            cur["onboarding_done"] = True
            cfg["ui_prefs"] = cur
        cfg = srv_mod.svc.update_config(_mut)
        return JsonResponse({"ok": True, "prefs": cfg.get("ui_prefs", {})}, status=200)

    def handle_reinstall_status(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.get_reinstall_status(), status=200)

    def handle_shutdown(_ctx: RequestContext):
        threading.Thread(target=lambda: (time.sleep(0.2), srv_mod.SERVER_REF.shutdown()), daemon=True).start()
        return JsonResponse({"ok": True}, status=200)

    def handle_shortcut(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.create_desktop_shortcut(), status=200)

    def handle_open(ctx: RequestContext):
        data = ctx.data
        res = srv_mod.svc.open_target(data.get("target", ""))
        return JsonResponse(res if isinstance(res, dict) else {"ok": True}, status=200)

    def handle_reinstall_backup(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.do_reinstall_backup(), status=200)

    def handle_reinstall_restore(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.do_reinstall_restore(), status=200)

    def handle_reinstall_share_pack(_ctx: RequestContext):
        if _ctx.data.get("source"):
            from .public_pack import export_source
            return JsonResponse(export_source(srv_mod.BASE_DIR), status=200)
        return JsonResponse(srv_mod.svc.export_friend_share_pack(), status=200)

    def handle_reinstall_launch_options(ctx: RequestContext):
        data = ctx.data
        svc = srv_mod.svc
        cur = svc.get_launch_options()
        if "apex" in data:
            cur["apex"] = data["apex"]
        if "cs2" in data:
            cur["cs2"] = data["cs2"]
        svc.LAUNCH_FILE.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
        if data.get("copy") in ("apex", "cs2"):
            svc.copy_to_clipboard(cur[data["copy"]])
            return JsonResponse({"ok": True, "msg": f"已复制 {data['copy'].upper()} 启动项到剪贴板"}, status=200)
        return JsonResponse({"ok": True, "msg": "启动项已保存"}, status=200)

    router.add("GET", "/", handle_root)
    router.add("GET", "/index.html", handle_root)
    for url_path, (rel_path, mime) in STATIC_ASSETS.items():
        router.add("GET", url_path, make_static_handler(rel_path, mime))
    router.add("GET", "/api/ping", handle_ping)
    router.add("GET", "/api/health", handle_health)
    router.add("GET", "/api/overview", handle_overview)
    router.add("GET", "/api/prefs", handle_get_prefs)
    router.add("POST", "/api/prefs", handle_save_prefs)
    router.add("GET", "/api/reinstall/status", handle_reinstall_status)
    router.add("POST", "/api/shutdown", handle_shutdown)
    router.add("POST", "/api/shortcut", handle_shortcut)
    router.add("POST", "/api/open", handle_open)
    router.add("POST", "/api/reinstall/backup", handle_reinstall_backup)
    router.add("POST", "/api/reinstall/restore", handle_reinstall_restore)
    router.add("POST", "/api/reinstall/launch_options", handle_reinstall_launch_options)
    router.add("POST", "/api/reinstall/share_pack", handle_reinstall_share_pack)
