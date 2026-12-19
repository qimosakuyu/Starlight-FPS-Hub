"""EXG server list, live meta, maps, wheels, A2S query and connect routes."""
from .http_api import JsonResponse, RequestContext, Router


def register_exg_routes(router: Router, srv_mod) -> None:
    def handle_servers(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.load_exg_servers(), status=200)

    def handle_meta(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.get_exg_live_meta(), status=200)

    def handle_maps(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.get_exg_maps(), status=200)

    def handle_wheels(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.list_exg_wheels(), status=200)

    def handle_query(ctx: RequestContext):
        data = ctx.data
        return JsonResponse(srv_mod.svc.query_a2s(data["ip"], data["port"], timeout=0.7), status=200)

    def handle_query_all(ctx: RequestContext):
        guard = getattr(srv_mod, "HEAVY_GUARD", None)
        if guard is not None and not guard.try_acquire():
            return JsonResponse({"ok": False, "error": "当前重操作槽位已满，请稍后再试"}, status=409, error_code="busy")
        try:
            data = ctx.data
            svc = srv_mod.svc
            servers = data.get("servers") or svc.load_exg_servers().get("servers", [])
            res = svc.batch_query_servers(servers)
            if isinstance(res, dict) and res.get("_busy"):
                clean = {k: v for k, v in res.items() if k != "_busy"}
                return JsonResponse(clean, status=409, error_code="busy")
            return JsonResponse(res, status=200)
        finally:
            if guard is not None:
                guard.release()

    def handle_favorite(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.toggle_favorite_server(ctx.data.get("id", "")), status=200)

    def handle_add_custom(ctx: RequestContext):
        data = ctx.data
        return JsonResponse(
            srv_mod.svc.add_custom_server(
                data.get("name", ""),
                data.get("ip", ""),
                data.get("port", 27015),
                data.get("region", "自定义"),
            ),
            status=200,
        )

    def handle_connect(ctx: RequestContext):
        data = ctx.data
        addr = f"{data['ip']}:{data['port']}"
        try:
            srv_mod.svc.copy_to_clipboard(f"connect {addr}")
        except Exception:
            pass
        uri = f"steam://rungame/730/76561202255233023/+connect%20{addr}"
        srv_mod.os.startfile(uri)
        return JsonResponse({"ok": True, "uri": uri}, status=200)

    def handle_wheels_save(ctx: RequestContext):
        data = ctx.data
        return JsonResponse(srv_mod.svc.save_exg_wheel(data["name"], data["content"]), status=200)

    router.add("GET", "/api/exg/servers", handle_servers)
    router.add("GET", "/api/exg/meta", handle_meta)
    router.add("GET", "/api/exg/maps", handle_maps)
    router.add("GET", "/api/exg/wheels", handle_wheels)
    router.add("POST", "/api/exg/query", handle_query)
    router.add("POST", "/api/exg/query_all", handle_query_all)
    router.add("POST", "/api/exg/favorite", handle_favorite)
    router.add("POST", "/api/exg/add_custom", handle_add_custom)
    router.add("POST", "/api/exg/connect", handle_connect)
    router.add("POST", "/api/exg/wheels/save", handle_wheels_save)
