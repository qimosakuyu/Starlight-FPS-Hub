"""Bilibili mod radar, async jobs and AsterLink automation routes."""
from .http_api import JsonResponse, RequestContext, Router


def _map_busy(res):
    if isinstance(res, dict) and res.get("_busy"):
        clean = {k: v for k, v in res.items() if k != "_busy"}
        return JsonResponse(clean, status=409, error_code="busy")
    return JsonResponse(res, status=200)


def register_auto_routes(router: Router, srv_mod) -> None:
    def handle_bili_mods(_ctx: RequestContext):
        return JsonResponse(srv_mod.get_bili_mods(), status=200)

    def handle_auto_status(_ctx: RequestContext):
        return JsonResponse(srv_mod.get_auto_status(), status=200)

    def handle_bili_scan(ctx: RequestContext):
        prefer = (ctx.headers.get("prefer") or "").lower()
        kw = ctx.data.get("keywords", "")
        if "respond-async" in prefer:
            res = srv_mod.start_async_bili_scan(kw)
            if res.get("_busy"):
                clean = {k: v for k, v in res.items() if k != "_busy"}
                return JsonResponse(clean, status=409, error_code="busy")
            return JsonResponse(res, status=202)
        guard = getattr(srv_mod, "HEAVY_GUARD", None)
        if guard is not None and not guard.try_acquire():
            return JsonResponse({"ok": False, "error": "当前重操作槽位已满，请稍后再试"}, status=409, error_code="busy")
        try:
            return _map_busy(srv_mod.scan_bili_mods(kw))
        finally:
            if guard is not None:
                guard.release()

    def match_job(path: str):
        if path.startswith("/api/jobs/"):
            jid = path.split("/api/jobs/", 1)[1].strip("/")
            return jid if jid else None
        return None

    def handle_job_status(_ctx: RequestContext, jid: str):
        rec = srv_mod.JOB_MANAGER.get_job(jid)
        if rec is None:
            return JsonResponse(
                {"ok": False, "error": "服务已重启或任务记录已过期"},
                status=404,
                error_code="not_found",
            )
        return JsonResponse({"ok": True, **rec}, status=200)

    def handle_auto_toggle(ctx: RequestContext):
        data = ctx.data
        def _mut(cfg):
            if "auto_watch" in data:
                cfg["auto_watch"] = bool(data["auto_watch"])
            if "parse_wait" in data:
                cfg["parse_wait"] = float(data["parse_wait"])
        srv_mod.svc.update_config(_mut)
        return JsonResponse({"ok": True, "msg": "全自动设置已保存", **srv_mod.get_auto_status()}, status=200)

    def handle_auto_calibrate(ctx: RequestContext):
        return _map_busy(srv_mod.do_calibrate_slot(ctx.data.get("slot", "input")))

    def handle_auto_clear_cal(_ctx: RequestContext):
        def _mut(cfg):
            cfg["asterlink_cal"] = {}
        srv_mod.svc.update_config(_mut)
        return JsonResponse({"ok": True, "msg": "已清空文析校准坐标"}, status=200)

    def handle_auto_send(ctx: RequestContext):
        if ctx.data.get("retry_id"):
            return _map_busy(srv_mod.do_auto_send("", retry_id=ctx.data["retry_id"]))
        return _map_busy(srv_mod.do_auto_send(ctx.data.get("link", "")))

    def handle_auto_batch_send(_ctx: RequestContext):
        return _map_busy(srv_mod.do_auto_batch_send())

    router.add("GET", "/api/bili/mods", handle_bili_mods)
    router.add("GET", "/api/auto/status", handle_auto_status)
    router.add("POST", "/api/bili/scan", handle_bili_scan)
    router.add_dynamic("GET", match_job, handle_job_status)
    router.add("POST", "/api/auto/toggle", handle_auto_toggle)
    router.add("POST", "/api/auto/calibrate", handle_auto_calibrate)
    router.add("POST", "/api/auto/clear_cal", handle_auto_clear_cal)
    router.add("POST", "/api/auto/send", handle_auto_send)
    router.add("POST", "/api/auto/batch_send", handle_auto_batch_send)
