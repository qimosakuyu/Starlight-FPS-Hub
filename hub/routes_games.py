"""Apex Legends and CS2 status/config/mod/SourceBox routes."""
from .http_api import JsonResponse, RequestContext, Router


def register_game_routes(router: Router, srv_mod) -> None:
    def handle_apex_status(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.get_apex_status(), status=200)

    def handle_cs2_status(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.get_cs2_status(), status=200)

    def handle_apex_video(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.apply_apex_video(ctx.data), status=200)

    def handle_apex_settings(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.apply_apex_settings(ctx.data), status=200)

    def handle_apex_res_sync_status(_ctx: RequestContext):
        return JsonResponse(srv_mod.APEX_RES_SYNC.get_status(), status=200)

    def handle_apex_res_sync_toggle(ctx: RequestContext):
        return JsonResponse(srv_mod.APEX_RES_SYNC.set_enabled(bool(ctx.data.get("enabled", False))), status=200)

    def handle_apex_res_sync_launch(_ctx: RequestContext):
        return JsonResponse(srv_mod.APEX_RES_SYNC.launch_apex_with_res(), status=200)

    def handle_apex_res_sync_restore(_ctx: RequestContext):
        return JsonResponse(srv_mod.APEX_RES_SYNC.restore_native(allow_fallback=True), status=200)

    def handle_cs2_res_sync_status(_ctx: RequestContext):
        return JsonResponse(srv_mod.APEX_RES_SYNC.get_status("cs2"), status=200)

    def handle_cs2_res_sync_toggle(ctx: RequestContext):
        return JsonResponse(srv_mod.APEX_RES_SYNC.set_enabled(bool(ctx.data.get("enabled", False)), "cs2"), status=200)

    def handle_cs2_res_sync_config(ctx: RequestContext):
        return JsonResponse(srv_mod.APEX_RES_SYNC.set_cs2_config(ctx.data.get("account", ""), ctx.data.get("override", "")), status=200)

    def handle_cs2_res_sync_launch(_ctx: RequestContext):
        return JsonResponse(srv_mod.APEX_RES_SYNC.launch_game_with_res("cs2"), status=200)

    def handle_cs2_res_sync_restore(_ctx: RequestContext):
        return JsonResponse(srv_mod.APEX_RES_SYNC.restore_native(allow_fallback=True), status=200)

    def handle_snapshot_list(ctx: RequestContext):
        game = ctx.query.get("game", ["apex"])[0]
        return JsonResponse(srv_mod.svc.list_game_snapshots(game), status=200)

    def handle_snapshot_create(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.create_game_snapshot(ctx.data.get("game", "apex")), status=200)

    def handle_snapshot_rollback(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.rollback_latest_snapshot(ctx.data.get("game", "apex")), status=200)


    def handle_apex_recoil_status(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.get_apex_recoil_status(), status=200)

    def handle_apex_recoil_config(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.save_apex_recoil_config(ctx.data), status=200)

    def handle_apex_recoil_toggle(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.toggle_apex_recoil_overlay(ctx.data.get("action", "toggle")), status=200)

    def handle_apex_recoil_test_ocr(_ctx: RequestContext):
        return JsonResponse(srv_mod.svc.test_apex_recoil_ocr(), status=200)

    def handle_apex_unlock(_ctx: RequestContext):
        svc = srv_mod.svc
        svc.set_readonly(svc.APEX_DIR / "videoconfig.txt", False)
        svc.set_readonly(svc.APEX_DIR / "settings.cfg", False)
        return JsonResponse({"ok": True, "msg": "已临时解锁 Apex 配置文件只读属性"}, status=200)

    def handle_cs2_save_quick(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.save_cs2_quick(ctx.data), status=200)

    def handle_cs2_cloud_get(ctx: RequestContext):
        acc = (ctx.query.get("account_id") or [None])[0]
        return JsonResponse(srv_mod.svc.get_cs2_cloud_settings(account_id=acc), status=200)

    def handle_sync(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.sync_cs2_autoexec(ctx.data), status=200)

    def handle_cs2_cloud_save(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.save_cs2_cloud_settings(ctx.data), status=200)

    def handle_cs2_cfgs(_ctx: RequestContext):
        return JsonResponse({"ok": True, "files": srv_mod.svc.list_cs2_cfgs()}, status=200)

    def handle_cs2_cfg_read(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.read_cs2_cfg(ctx.data.get("path", "")), status=200)

    def handle_cs2_cfg_save(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.save_cs2_cfg(ctx.data.get("path", ""), ctx.data.get("content", "")), status=200)

    def handle_cs2_save_autoexec(ctx: RequestContext):
        svc = srv_mod.svc
        ae = svc.get_cs2_root() / "game" / "csgo" / "cfg" / "autoexec.cfg"
        from .cs2 import save_cfg_text
        return JsonResponse(save_cfg_text(ae, ctx.data.get("content")), status=200)

    def handle_cs2_mods_apply(ctx: RequestContext):
        data = ctx.data
        enabled = data.get("enabled") if "enabled" in data else data.get("mods", [])
        pure = data.get("pure") if "pure" in data else data.get("pure_mode", False)
        return JsonResponse(srv_mod.svc.apply_cs2_mods(enabled or [], bool(pure)), status=200)

    def handle_cs2_mods_reapply(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.check_and_reapply_vpkmods(force=bool(ctx.data.get("force", False))), status=200)

    def handle_cs2_mods_scan_downloads(ctx: RequestContext):
        svc = srv_mod.svc
        dl = ctx.data.get("dir", "").strip()
        if dl:
            cfg = svc.load_hub_cfg()
            cfg["download_dir"] = dl
            svc.save_hub_cfg(cfg)
        return JsonResponse(svc.scan_downloads_for_mods(dl or svc.load_hub_cfg()["download_dir"]), status=200)

    def handle_cs2_mods_import(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.import_mod_archive(ctx.data.get("path", "")), status=200)

    def handle_cs2_gsi(ctx: RequestContext):
        return JsonResponse(srv_mod.update_cs2_gsi(ctx.data), status=200)

    def handle_cs2_in_game(_ctx: RequestContext):
        return JsonResponse(srv_mod.get_cs2_in_game_status(), status=200)

    def handle_cs2_sourcebox(ctx: RequestContext):
        return JsonResponse(srv_mod.svc.launch_sourcebox_for_mod(ctx.data.get("name", "")), status=200)

    router.add("GET", "/api/apex/status", handle_apex_status)
    router.add("GET", "/api/apex/recoil/status", handle_apex_recoil_status)
    router.add("POST", "/api/apex/recoil/config", handle_apex_recoil_config)
    router.add("POST", "/api/apex/recoil/toggle", handle_apex_recoil_toggle)
    router.add("POST", "/api/apex/recoil/test_ocr", handle_apex_recoil_test_ocr)
    router.add("GET", "/api/cs2/status", handle_cs2_status)
    router.add("POST", "/api/apex/apply_video", handle_apex_video)
    router.add("POST", "/api/apex/apply_settings", handle_apex_settings)
    router.add("POST", "/api/apex/unlock", handle_apex_unlock)
    router.add("GET", "/api/apex/res_sync/status", handle_apex_res_sync_status)
    router.add("POST", "/api/apex/res_sync/toggle", handle_apex_res_sync_toggle)
    router.add("POST", "/api/apex/res_sync/launch", handle_apex_res_sync_launch)
    router.add("POST", "/api/apex/res_sync/restore", handle_apex_res_sync_restore)
    router.add("GET", "/api/cs2/res_sync/status", handle_cs2_res_sync_status)
    router.add("POST", "/api/cs2/res_sync/toggle", handle_cs2_res_sync_toggle)
    router.add("POST", "/api/cs2/res_sync/config", handle_cs2_res_sync_config)
    router.add("POST", "/api/cs2/res_sync/launch", handle_cs2_res_sync_launch)
    router.add("POST", "/api/cs2/res_sync/restore", handle_cs2_res_sync_restore)
    router.add("GET", "/api/snapshot/list", handle_snapshot_list)
    router.add("POST", "/api/snapshot/create", handle_snapshot_create)
    router.add("POST", "/api/snapshot/rollback", handle_snapshot_rollback)
    router.add("POST", "/api/cs2/save_quick", handle_cs2_save_quick)
    router.add("POST", "/api/cs2/save_autoexec", handle_cs2_save_autoexec)
    router.add("GET", "/api/cs2/cfgs", handle_cs2_cfgs)
    router.add("POST", "/api/cs2/cfg/read", handle_cs2_cfg_read)
    router.add("POST", "/api/cs2/cfg/save", handle_cs2_cfg_save)
    router.add("GET", "/api/cs2/cloud/get", handle_cs2_cloud_get)
    router.add("POST", "/api/cs2/cloud/sync", handle_sync)
    router.add("POST", "/api/cs2/cloud/save", handle_cs2_cloud_save)
    router.add("POST", "/api/cs2/mods/apply", handle_cs2_mods_apply)
    router.add("POST", "/api/cs2/mods/reapply", handle_cs2_mods_reapply)
    router.add("POST", "/api/cs2/mods/scan_downloads", handle_cs2_mods_scan_downloads)
    router.add("POST", "/api/cs2/mods/import", handle_cs2_mods_import)
    router.add("POST", "/api/cs2/sourcebox", handle_cs2_sourcebox)
    router.add("POST", "/api/cs2/gsi", handle_cs2_gsi)
    router.add("GET", "/api/cs2/in_game", handle_cs2_in_game)
