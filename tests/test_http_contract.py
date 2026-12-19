#!/usr/bin/env python3
"""Isolated HTTP contract tests for Starlight FPS Hub (S1 + S2 full 11 GET + 27 POST)."""
import builtins
import http.client
import importlib
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

SOURCE_ROOT = Path(__file__).resolve().parent.parent
REQUIRED_TEST_METHODS = [
    "test_01_root_and_index_html",
    "test_02_ping",
    "test_03_auto_status",
    "test_04_bili_mods_empty",
    "test_05_exg_query_ok",
    "test_06_exg_query_missing_ip_500",
    "test_07_get_missing_404",
    "test_08_post_missing_404",
    "test_09_post_bad_json_old_disconnect",
    "test_10_all_remaining_get_routes",
    "test_11_all_system_and_exg_post_routes",
    "test_12_all_games_and_auto_post_routes",
    "test_13_duplicate_route_rejected",
    "test_14_s3_envelope_logging_and_headless_radar",
    "test_15_s4_config_concurrent_and_corrupt_guard",
    "test_16_s4_async_scan_and_job_poll",
    "test_17_s4_desktop_mutex_and_conn_503",
    "test_18_s5_domain_modules_and_facade",
    "test_19_s6_static_assets_and_html_order",
    "test_20_feat_share_pack_export",
    "test_21_feat_cs2_gsi_in_game_detection",
    "test_22_feat_apex_res_sync",
    "test_23_audit_fixes_and_guards",
    "test_24_cs2_res_sync_and_snapshots",
]


class _FsWriteSentinel:
    """Block any write/create/move/delete outside the temporary test root."""

    def __init__(self, allowed_root: Path):
        self.allowed_root = allowed_root.resolve()
        self._patches = []

    def _assert_inside(self, raw_path):
        if raw_path is None or isinstance(raw_path, int):
            return
        p = Path(os.fspath(raw_path)).resolve()
        try:
            p.relative_to(self.allowed_root)
        except ValueError:
            raise PermissionError(f"FS_SENTINEL_BLOCKED: {p} outside {self.allowed_root}")

    def __enter__(self):
        orig_open = builtins.open
        orig_mkdir = os.mkdir
        orig_makedirs = os.makedirs
        orig_replace = os.replace
        orig_rename = os.rename
        orig_remove = os.remove
        orig_unlink = os.unlink
        orig_move = shutil.move

        def guarded_open(file, mode="r", *args, **kwargs):
            if any(ch in mode for ch in ("w", "a", "x", "+")):
                self._assert_inside(file)
            return orig_open(file, mode, *args, **kwargs)

        def guarded_mkdir(path, *args, **kwargs):
            self._assert_inside(path)
            return orig_mkdir(path, *args, **kwargs)

        def guarded_makedirs(name, *args, **kwargs):
            self._assert_inside(name)
            return orig_makedirs(name, *args, **kwargs)

        def guarded_replace(src, dst, *args, **kwargs):
            self._assert_inside(src)
            self._assert_inside(dst)
            return orig_replace(src, dst, *args, **kwargs)

        def guarded_rename(src, dst, *args, **kwargs):
            self._assert_inside(src)
            self._assert_inside(dst)
            return orig_rename(src, dst, *args, **kwargs)

        def guarded_remove(path, *args, **kwargs):
            self._assert_inside(path)
            return orig_remove(path, *args, **kwargs)

        def guarded_unlink(path, *args, **kwargs):
            self._assert_inside(path)
            return orig_unlink(path, *args, **kwargs)

        def guarded_move(src, dst, *args, **kwargs):
            self._assert_inside(src)
            self._assert_inside(dst)
            return orig_move(src, dst, *args, **kwargs)

        self._patches = [
            mock.patch.object(builtins, "open", side_effect=guarded_open),
            mock.patch.object(os, "mkdir", side_effect=guarded_mkdir),
            mock.patch.object(os, "makedirs", side_effect=guarded_makedirs),
            mock.patch.object(os, "replace", side_effect=guarded_replace),
            mock.patch.object(os, "rename", side_effect=guarded_rename),
            mock.patch.object(os, "remove", side_effect=guarded_remove),
            mock.patch.object(os, "unlink", side_effect=guarded_unlink),
            mock.patch.object(shutil, "move", side_effect=guarded_move),
        ]
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        for p in reversed(self._patches):
            p.stop()


def _load_isolated_fps():
    tmp_obj = tempfile.TemporaryDirectory(prefix="fps_测试 副本_")
    tmp_root = Path(tmp_obj.name) / "星光 副本"
    (tmp_root / "ui").mkdir(parents=True, exist_ok=True)

    for fn in ("server.py", "hub_services.py", "bili_mod_radar.py", "asterlink_auto.py"):
        shutil.copy2(SOURCE_ROOT / fn, tmp_root / fn)
    shutil.copy2(SOURCE_ROOT / "ui" / "index.html", tmp_root / "ui" / "index.html")
    assets_src = SOURCE_ROOT / "ui" / "assets"
    if assets_src.is_dir():
        shutil.copytree(assets_src, tmp_root / "ui" / "assets")
    hub_src = SOURCE_ROOT / "hub"
    if hub_src.is_dir():
        shutil.copytree(hub_src, tmp_root / "hub", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    sentinel = _FsWriteSentinel(Path(tmp_obj.name))
    sentinel.__enter__()
    orig_sys_path = list(sys.path)
    saved_mods = {}
    for mod_name in list(sys.modules.keys()):
        if mod_name in ("server", "hub_services", "bili_mod_radar", "asterlink_auto", "hub") or mod_name.startswith("hub."):
            saved_mods[mod_name] = sys.modules.pop(mod_name)

    try:
        sys.path.insert(0, str(tmp_root))
        hub_svc = importlib.import_module("hub_services")
        srv_mod = importlib.import_module("server")
        Path(hub_svc.__file__).resolve().relative_to(tmp_root.resolve())
        Path(srv_mod.__file__).resolve().relative_to(tmp_root.resolve())
        if hasattr(srv_mod, "_HTTP_API"):
            Path(srv_mod._HTTP_API.__file__).resolve().relative_to(tmp_root.resolve())
        return tmp_obj, tmp_root, sentinel, orig_sys_path, saved_mods, srv_mod, hub_svc
    except Exception:
        sys.path[:] = orig_sys_path
        for k in list(sys.modules.keys()):
            if k in ("server", "hub_services", "bili_mod_radar", "asterlink_auto", "hub") or k.startswith("hub."):
                sys.modules.pop(k, None)
        sys.modules.update(saved_mods)
        sentinel.__exit__(None, None, None)
        tmp_obj.cleanup()
        raise


class FpsHubHttpContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (
            cls.tmp_obj,
            cls.tmp_root,
            cls.sentinel,
            cls.orig_sys_path,
            cls.saved_mods,
            cls.srv,
            cls.svc,
        ) = _load_isolated_fps()

        cls.synthetic_cal = {
            "search_box": {"rx": 0.25, "ry": 0.15},
            "paste_btn": {"rx": 0.55, "ry": 0.35},
            "download_btn": {"rx": 0.80, "ry": 0.65},
        }
        synthetic_cfg = {
            "auto_watch": False,
            "parse_wait": 5.5,
            "download_dir": str(cls.tmp_root / "downloads"),
            "asterlink_cal": cls.synthetic_cal,
        }
        (cls.tmp_root / "hub_config.json").write_text(
            json.dumps(synthetic_cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        cls.query_calls = []

        def fake_query_a2s(ip, port, timeout=1.4):
            cls.query_calls.append((ip, port, timeout))
            return {
                "ok": True,
                "name": "EXG 测试服",
                "map": "ze_test",
                "players": 42,
                "max_players": 64,
                "ping_ms": 21,
            }

        cls._mocks = [
            mock.patch.object(cls.svc, "query_a2s", side_effect=fake_query_a2s),
            mock.patch.object(cls.srv, "AUTO_LOGS", ["[12:00:00] 合成日志"]),
            mock.patch.object(cls.srv.subprocess, "Popen", side_effect=AssertionError("unexpected Popen")),
            mock.patch.object(cls.svc.subprocess, "Popen", side_effect=AssertionError("unexpected Popen")),
            mock.patch.object(cls.srv.os, "startfile", side_effect=AssertionError("unexpected startfile")),
            mock.patch.object(cls.svc.urllib.request, "urlopen", side_effect=AssertionError("unexpected network")),
        ]
        for m in cls._mocks:
            m.start()

        cls.server = cls.srv.create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.server.shutdown()
            cls.server.server_close()
            cls.thread.join(timeout=3.0)
        finally:
            for m in reversed(cls._mocks):
                m.stop()
            if hasattr(cls.srv, 'APP_LOGGER'):
                cls.srv.APP_LOGGER.close()
            sys.path[:] = cls.orig_sys_path
            for k in list(sys.modules.keys()):
                if k in ("server", "hub_services", "bili_mod_radar", "asterlink_auto", "hub") or k.startswith("hub."):
                    sys.modules.pop(k, None)
            sys.modules.update(cls.saved_mods)
            cls.sentinel.__exit__(None, None, None)
            cls.tmp_obj.cleanup()

    def _req(self, method: str, path: str, body: bytes = b"", headers: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5.0)
        try:
            hdrs = dict(headers or {})
            if body:
                hdrs.setdefault("Content-Length", str(len(body)))
            conn.request(method, path, body=body, headers=hdrs)
            resp = conn.getresponse()
            raw = resp.read()
            return resp.status, dict(resp.getheaders()), raw
        finally:
            conn.close()

    def _post_json(self, path: str, obj: dict):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        return self._req("POST", path, raw)

    def _assert_json_headers(self, headers: dict, raw: bytes):
        self.assertIn("application/json", headers.get("Content-Type", ""))
        self.assertEqual(int(headers.get("Content-Length", "-1")), len(raw))

    def test_01_root_and_index_html(self):
        s1, h1, r1 = self._req("GET", "/")
        s2, h2, r2 = self._req("GET", "/index.html")
        self.assertEqual(s1, 200)
        self.assertEqual(s2, 200)
        self.assertIn("text/html", h1.get("Content-Type", ""))
        self.assertIn("text/html", h2.get("Content-Type", ""))
        self.assertEqual(int(h1.get("Content-Length", "-1")), len(r1))
        self.assertEqual(int(h2.get("Content-Length", "-1")), len(r2))
        self.assertEqual(r1, r2)
        self.assertGreater(len(r1), 100)

    def test_02_ping(self):
        self.srv.CLIENT_SEEN = False
        self.srv.LAST_PING = 0.0
        status, headers, raw = self._req("GET", "/api/ping")
        self.assertEqual(status, 200)
        self._assert_json_headers(headers, raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertIs(data.get("ok"), True)
        self.assertIs(self.srv.CLIENT_SEEN, True)
        self.assertGreater(self.srv.LAST_PING, 0.0)

    def test_03_auto_status(self):
        status, headers, raw = self._req("GET", "/api/auto/status")
        self.assertEqual(status, 200)
        self._assert_json_headers(headers, raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertIs(data.get("ok"), True)
        self.assertEqual(data.get("cal"), self.synthetic_cal)
        self.assertIsInstance(data.get("logs"), list)
        self.assertEqual(data["logs"], ["[12:00:00] 合成日志"])

    def test_04_bili_mods_empty(self):
        status, headers, raw = self._req("GET", "/api/bili/mods")
        self.assertEqual(status, 200)
        self._assert_json_headers(headers, raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertIs(data.get("ok"), True)
        self.assertEqual(data.get("items"), [])

    def test_05_exg_query_ok(self):
        self.query_calls.clear()
        status, headers, raw = self._post_json("/api/exg/query", {"ip": "203.0.113.10", "port": 27015})
        self.assertEqual(status, 200)
        self._assert_json_headers(headers, raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertIs(data.get("ok"), True)
        self.assertEqual(data.get("players"), 42)
        self.assertEqual(self.query_calls, [("203.0.113.10", 27015, 0.7)])

    def test_06_exg_query_missing_ip_500(self):
        status, headers, raw = self._post_json("/api/exg/query", {"port": 27015})
        self.assertEqual(status, 500)
        self._assert_json_headers(headers, raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertIs(data.get("ok"), False)
        self.assertIsInstance(data.get("error"), str)
        self.assertTrue(data["error"])

    def test_07_get_missing_404(self):
        status, headers, raw = self._req("GET", "/api/__missing__")
        self.assertEqual(status, 404)
        self._assert_json_headers(headers, raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertIs(data.get("ok"), False)
        self.assertEqual(data.get("error"), "Not Found")

    def test_08_post_missing_404(self):
        status, headers, raw = self._req("POST", "/api/__missing__", b"{}")
        self.assertEqual(status, 404)
        self._assert_json_headers(headers, raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertIs(data.get("ok"), False)
        self.assertEqual(data.get("error"), "Unknown API")

    def test_09_post_bad_json_old_disconnect(self):
        # S3 error boundary landed: bad JSON now returns 400 JSON instead of disconnecting
        status, headers, raw = self._req("POST", "/api/exg/query", b"{bad-json")
        self.assertEqual(status, 400)
        self._assert_json_headers(headers, raw)
        d = json.loads(raw.decode("utf-8"))
        self.assertIs(d.get("ok"), False)
        self.assertEqual(d["problem"]["code"], "invalid_json")
        self.assertIsInstance(d.get("request_id"), str)

    def test_10_all_remaining_get_routes(self):
        get_cases = [
            ("/api/overview", "get_overview_status", {"ok": True, "tag": "ov"}),
            ("/api/exg/servers", "load_exg_servers", {"ok": True, "servers": []}),
            ("/api/exg/meta", "get_exg_live_meta", {"ok": True, "online": 1}),
            ("/api/exg/maps", "get_exg_maps", {"ok": True, "maps": []}),
            ("/api/exg/wheels", "list_exg_wheels", {"ok": True, "wheels": []}),
            ("/api/apex/status", "get_apex_status", {"ok": True, "apex": 1}),
            ("/api/cs2/status", "get_cs2_status", {"ok": True, "cs2": 1}),
            ("/api/reinstall/status", "get_reinstall_status", {"ok": True, "re": 1}),
        ]
        for path, fn_name, ret in get_cases:
            with mock.patch.object(self.svc, fn_name, return_value=ret) as m:
                status, headers, raw = self._req("GET", path)
                self.assertEqual(status, 200, path)
                self._assert_json_headers(headers, raw)
                body = json.loads(raw.decode("utf-8"))
                for k, v in ret.items():
                    self.assertEqual(body.get(k), v)
                self.assertIsInstance(body.get("request_id"), str)
                self.assertIsNone(body.get("problem"))
                m.assert_called_once_with()

    def test_11_all_system_and_exg_post_routes(self):
        # /api/shutdown
        shutdown_called = threading.Event()
        fake_srv = mock.MagicMock()
        fake_srv.shutdown.side_effect = lambda: shutdown_called.set()
        with mock.patch.object(self.srv, "SERVER_REF", fake_srv):
            status, _, raw = self._post_json("/api/shutdown", {})
            self.assertEqual(status, 200)
            self.assertIs(json.loads(raw.decode("utf-8")).get("ok"), True)
            self.assertTrue(shutdown_called.wait(timeout=2.0), "shutdown thread did not invoke SERVER_REF.shutdown()")

        # /api/shortcut
        with mock.patch.object(self.svc, "create_desktop_shortcut", return_value={"ok": True, "tag": "sc"}) as m:
            status, _, raw = self._post_json("/api/shortcut", {})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw.decode("utf-8"))["tag"], "sc")
            m.assert_called_once_with()

        # /api/open
        with mock.patch.object(self.svc, "open_target", return_value={"ok": True, "tag": "op"}) as m:
            status, _, raw = self._post_json("/api/open", {"target": str(self.tmp_root)})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw.decode("utf-8"))["tag"], "op")
            m.assert_called_once_with(str(self.tmp_root))

        # /api/reinstall/backup & restore & launch_options
        with mock.patch.object(self.svc, "do_reinstall_backup", return_value={"ok": True, "tag": "bk"}) as m:
            status, _, raw = self._post_json("/api/reinstall/backup", {})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw.decode("utf-8"))["tag"], "bk")
            m.assert_called_once_with()

        with mock.patch.object(self.svc, "do_reinstall_restore", return_value={"ok": True, "tag": "rs"}) as m:
            status, _, raw = self._post_json("/api/reinstall/restore", {})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw.decode("utf-8"))["tag"], "rs")
            m.assert_called_once_with()

        launch_f = self.tmp_root / "launch_opts.json"
        with mock.patch.object(self.svc, "LAUNCH_FILE", launch_f),              mock.patch.object(self.svc, "get_launch_options", return_value={"apex": "-dev", "cs2": "-novid"}),              mock.patch.object(self.svc, "copy_to_clipboard") as cp_mock:
            status, _, raw = self._post_json("/api/reinstall/launch_options", {"cs2": "-vulkan", "copy": "cs2"})
            self.assertEqual(status, 200)
            self.assertIs(json.loads(raw.decode("utf-8")).get("ok"), True)
            cp_mock.assert_called_once_with("-vulkan")
            self.assertEqual(json.loads(launch_f.read_text("utf-8"))["cs2"], "-vulkan")

        # /api/exg/query_all, favorite, add_custom, connect, wheels/save
        with mock.patch.object(self.svc, "batch_query_servers", return_value={"ok": True, "results": []}) as m:
            status, _, _ = self._post_json("/api/exg/query_all", {"servers": [{"ip": "1.1.1.1", "port": 27015}]})
            self.assertEqual(status, 200)
            m.assert_called_once_with([{"ip": "1.1.1.1", "port": 27015}])

        with mock.patch.object(self.svc, "toggle_favorite_server", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/exg/favorite", {"id": "sv1"})
            self.assertEqual(status, 200)
            m.assert_called_once_with("sv1")

        with mock.patch.object(self.svc, "add_custom_server", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/exg/add_custom", {"name": "N", "ip": "1.2.3.4", "port": 27016, "region": "R"})
            self.assertEqual(status, 200)
            m.assert_called_once_with("N", "1.2.3.4", 27016, "R")

        with mock.patch.object(self.svc, "copy_to_clipboard") as cp_mock,              mock.patch.object(self.srv.os, "startfile") as sf_mock:
            status, _, raw = self._post_json("/api/exg/connect", {"ip": "203.0.113.10", "port": 27015})
            self.assertEqual(status, 200)
            cp_mock.assert_called_once_with("connect 203.0.113.10:27015")
            sf_mock.assert_called_once()
            self.assertIn("203.0.113.10:27015", json.loads(raw.decode("utf-8"))["uri"])

        with mock.patch.object(self.svc, "save_exg_wheel", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/exg/wheels/save", {"name": "w1", "content": "abc"})
            self.assertEqual(status, 200)
            m.assert_called_once_with("w1", "abc")

    def test_12_all_games_and_auto_post_routes(self):
        # Apex routes
        with mock.patch.object(self.svc, "apply_apex_video", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/apex/apply_video", {"fps": 240})
            self.assertEqual(status, 200)
            m.assert_called_once_with({"fps": 240})

        with mock.patch.object(self.svc, "apply_apex_settings", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/apex/apply_settings", {"sens": 1.2})
            self.assertEqual(status, 200)
            m.assert_called_once_with({"sens": 1.2})

        with mock.patch.object(self.svc, "set_readonly") as m:
            status, _, raw = self._post_json("/api/apex/unlock", {})
            self.assertEqual(status, 200)
            self.assertIs(json.loads(raw.decode("utf-8")).get("ok"), True)
            self.assertEqual(m.call_count, 2)

        # CS2 routes
        with mock.patch.object(self.svc, "save_cs2_quick", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/cs2/save_quick", {"vm_fov": "68"})
            self.assertEqual(status, 200)
            m.assert_called_once_with({"vm_fov": "68"})

        fake_cs2_root = self.tmp_root / "fake_cs2"
        ae_file = fake_cs2_root / "game" / "csgo" / "cfg" / "autoexec.cfg"
        ae_file.parent.mkdir(parents=True, exist_ok=True)
        ae_file.write_text("// old", encoding="utf-8")
        with mock.patch.object(self.svc, "get_cs2_root", return_value=fake_cs2_root),              mock.patch.object(self.svc._config, "backup_file", wraps=self.svc._config.backup_file) as bk_mock:
            status, _, _ = self._post_json("/api/cs2/save_autoexec", {"content": "// new"})
            self.assertEqual(status, 200)
            bk_mock.assert_called_once()
            self.assertEqual(ae_file.read_text("utf-8"), "// new")

        with mock.patch.object(self.svc, "apply_cs2_mods", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/cs2/mods/apply", {"enabled": ["m1"], "pure": False})
            self.assertEqual(status, 200)
            m.assert_called_once_with(["m1"], False)

        dl_dir = str(self.tmp_root / "downloads_custom")
        with mock.patch.object(self.svc, "scan_downloads_for_mods", return_value={"ok": True, "files": []}) as m:
            status, _, _ = self._post_json("/api/cs2/mods/scan_downloads", {"dir": dl_dir})
            self.assertEqual(status, 200)
            m.assert_called_once_with(dl_dir)

        with mock.patch.object(self.svc, "import_mod_archive", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/cs2/mods/import", {"path": "x.vpk"})
            self.assertEqual(status, 200)
            m.assert_called_once_with("x.vpk")

        with mock.patch.object(self.svc, "launch_sourcebox_for_mod", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/cs2/sourcebox", {"name": "m1"})
            self.assertEqual(status, 200)
            m.assert_called_once_with("m1")

        # Bili & Auto routes
        with mock.patch.object(self.srv, "scan_bili_mods", return_value={"ok": True, "items": []}) as m:
            status, _, _ = self._post_json("/api/bili/scan", {"keywords": "cs2"})
            self.assertEqual(status, 200)
            m.assert_called_once_with("cs2")

        status, _, raw = self._post_json("/api/auto/toggle", {"auto_watch": True, "parse_wait": 4.0})
        self.assertEqual(status, 200)
        toggled = json.loads(raw.decode("utf-8"))
        self.assertIs(toggled.get("auto_watch"), True)
        self.assertEqual(toggled.get("parse_wait"), 4.0)

        with mock.patch.object(self.srv, "do_calibrate_slot", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/auto/calibrate", {"slot": "paste_btn"})
            self.assertEqual(status, 200)
            m.assert_called_once_with("paste_btn")

        # Restore synthetic_cal after testing clear_cal so test order stays clean
        status, _, raw = self._post_json("/api/auto/clear_cal", {})
        self.assertEqual(status, 200)
        self.assertIs(json.loads(raw.decode("utf-8")).get("ok"), True)
        cfg = self.svc.load_hub_cfg()
        cfg["asterlink_cal"] = self.synthetic_cal
        self.svc.save_hub_cfg(cfg)

        with mock.patch.object(self.srv, "do_auto_send", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/auto/send", {"link": "https://example.invalid/a"})
            self.assertEqual(status, 200)
            m.assert_called_once_with("https://example.invalid/a")

        with mock.patch.object(self.srv, "do_auto_batch_send", return_value={"ok": True}) as m:
            status, _, _ = self._post_json("/api/auto/batch_send", {})
            self.assertEqual(status, 200)
            m.assert_called_once_with()

    def test_13_duplicate_route_rejected(self):
        if hasattr(self.srv, "_HTTP_API"):
            r = self.srv._HTTP_API.Router()
            r.add("GET", "/dup", lambda _c: None)
            with self.assertRaises(ValueError):
                r.add("GET", "/dup", lambda _c: None)



    def test_14_s3_envelope_logging_and_headless_radar(self):
        # 500 error logs traceback + request_id to app.log
        with mock.patch.object(self.svc, "get_overview_status", side_effect=RuntimeError("boom_fps_s3")):
            status, _, raw = self._req("GET", "/api/overview")
            self.assertEqual(status, 500)
            d500 = json.loads(raw.decode("utf-8"))
            self.assertIs(d500.get("ok"), False)
            self.assertEqual(d500["problem"]["code"], "internal")
            self.assertIn(d500["request_id"], d500["error"])
            log_file = self.tmp_root / "logs" / "app.log"
            self.assertTrue(log_file.exists())
            log_txt = log_file.read_text("utf-8", errors="replace")
            self.assertIn(d500["request_id"], log_txt)
            self.assertIn("boom_fps_s3", log_txt)

        # Rotating log rollover with 256B threshold
        rot_dir = self.tmp_root / "rot_test"
        rot_log = rot_dir / "app.log"
        logger = self.srv._RUNTIME.AppLogger(rot_log, max_bytes=256, backup_count=3)
        try:
            for i in range(25):
                logger.log_request(f"r-fps-{i:02d}", "GET", "/api/ping", 200, 1.1, note="Y" * 30)
        finally:
            logger.close()
        rotated = sorted(p.name for p in rot_dir.glob("app.log*"))
        self.assertGreaterEqual(len(rotated), 2)
        self.assertLessEqual(len(rotated), 4)

        # Headless pythonw import of bili_mod_radar (sys.stdout = None) must not crash
        sys.modules.pop("bili_mod_radar", None)
        with mock.patch.object(sys, "stdout", None):
            mod_radar = importlib.import_module("bili_mod_radar")
            Path(mod_radar.__file__).resolve().relative_to(self.tmp_root.resolve())



    def test_15_s4_config_concurrent_and_corrupt_guard(self):
        # Concurrent updates to two different fields preserve both + existing asterlink_cal
        barrier = threading.Barrier(2)

        def upd_a():
            barrier.wait(timeout=2.0)
            self.svc.update_config(lambda c: c.__setitem__("field_a", "val_a"))

        def upd_b():
            barrier.wait(timeout=2.0)
            self.svc.update_config(lambda c: c.__setitem__("field_b", 123))

        t1 = threading.Thread(target=upd_a)
        t2 = threading.Thread(target=upd_b)
        t1.start()
        t2.start()
        t1.join(timeout=3.0)
        t2.join(timeout=3.0)

        saved = json.loads((self.tmp_root / "hub_config.json").read_text("utf-8"))
        self.assertEqual(saved.get("field_a"), "val_a")
        self.assertEqual(saved.get("field_b"), 123)
        self.assertEqual(saved.get("asterlink_cal"), self.synthetic_cal)

        # Corrupt hub_config.json must raise instead of clobbering
        cfg_p = self.tmp_root / "hub_config.json"
        backup_txt = cfg_p.read_text("utf-8")
        try:
            cfg_p.write_text("{corrupt-json", encoding="utf-8")
            with self.assertRaises(ValueError):
                self.svc.update_config(lambda c: c.__setitem__("x", 1))
            self.assertEqual(cfg_p.read_text("utf-8"), "{corrupt-json")
        finally:
            cfg_p.write_text(backup_txt, encoding="utf-8")

    def test_16_s4_async_scan_and_job_poll(self):
        import time as _t
        with mock.patch.object(
            self.srv,
            "_run_bili_scan_core",
            return_value={"ok": True, "count": 1, "updated_at": "2026-12-10 21:00:00", "items": [{"title": "demo"}]},
        ):
            payload = json.dumps({"keywords": "cs2"}).encode("utf-8")
            st, _, raw = self._req("POST", "/api/bili/scan", payload, headers={"Prefer": "respond-async"})
            self.assertEqual(st, 202)
            d = json.loads(raw.decode("utf-8"))
            self.assertIs(d.get("ok"), True)
            self.assertTrue(d.get("job_id", "").startswith("job-"))
            status_url = d.get("status_url")
            self.assertTrue(status_url.startswith("/api/jobs/"))

            final = None
            for _ in range(30):
                jst, _, jraw = self._req("GET", status_url)
                self.assertEqual(jst, 200)
                jd = json.loads(jraw.decode("utf-8"))
                if jd.get("status") in ("succeeded", "failed"):
                    final = jd
                    break
                _t.sleep(0.05)
            self.assertIsNotNone(final)
            self.assertEqual(final["status"], "succeeded")
            self.assertEqual(final["result"]["count"], 1)

        # Missing / expired job_id returns 404
        st404, _, raw404 = self._req("GET", "/api/jobs/job-does-not-exist")
        self.assertEqual(st404, 404)
        self.assertEqual(json.loads(raw404.decode("utf-8"))["problem"]["code"], "not_found")

    def test_17_s4_desktop_mutex_and_conn_503(self):
        # Desktop automation mutex returns 409 busy on concurrent send
        self.assertTrue(self.srv._DESKTOP_LOCK.acquire(blocking=False))
        try:
            st, _, raw = self._post_json("/api/auto/send", {"link": "https://example.invalid/x"})
            self.assertEqual(st, 409)
            self.assertEqual(json.loads(raw.decode("utf-8"))["problem"]["code"], "busy")
        finally:
            self.srv._DESKTOP_LOCK.release()

        # Connection limit 16 -> 17th gets 503 fast
        gate = threading.Event()
        entered = threading.Event()
        lock = threading.Lock()
        cnt = [0]

        def slow_overview():
            with lock:
                cnt[0] += 1
                if cnt[0] >= 16:
                    entered.set()
            gate.wait(timeout=3.0)
            return {"ok": True}

        threads = []
        statuses = []
        with mock.patch.object(self.svc, "get_overview_status", side_effect=slow_overview):
            for _ in range(16):
                th = threading.Thread(target=lambda: statuses.append(self._req("GET", "/api/overview")[0]))
                th.start()
                threads.append(th)
            self.assertTrue(entered.wait(timeout=3.0), "16 connections did not enter")

            import time as _t
            t0 = _t.perf_counter()
            st17, _, raw17 = self._req("GET", "/api/ping")
            dt17 = _t.perf_counter() - t0
            self.assertEqual(st17, 503)
            self.assertLess(dt17, 1.0)
            self.assertEqual(json.loads(raw17.decode("utf-8"))["problem"]["code"], "overloaded")

            gate.set()
            for th in threads:
                th.join(timeout=3.0)

        self.assertEqual(len(statuses), 16)
        self.assertTrue(all(s == 200 for s in statuses))
        self.assertEqual(self._req("GET", "/api/ping")[0], 200)



    def test_18_s5_domain_modules_and_facade(self):
        for sub in ("hub.config", "hub.exg", "hub.apex", "hub.cs2", "hub.reinstall", "hub.automation"):
            m = importlib.import_module(sub)
            Path(m.__file__).resolve().relative_to(self.tmp_root.resolve())
        cfg_mod = importlib.import_module("hub.config")
        self.assertEqual(cfg_mod.BASE_DIR.resolve(), self.tmp_root.resolve())
        # Legacy names still exported from hub_services facade
        for fn_name in (
            "load_hub_cfg", "save_hub_cfg", "update_config", "query_a2s",
            "batch_query_servers", "get_apex_status", "get_cs2_status",
            "unpack_vpkmod", "launch_sourcebox_for_mod", "get_overview_status",
        ):
            self.assertTrue(callable(getattr(self.svc, fn_name)), f"missing facade fn {fn_name}")



    def test_19_s6_static_assets_and_html_order(self):
        from html.parser import HTMLParser

        class _AssetParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.links = []
                self.scripts = []

            def handle_starttag(self, tag, attrs):
                ad = dict(attrs)
                if tag == "link" and ad.get("rel") == "stylesheet" and ad.get("href"):
                    self.links.append(ad["href"])
                elif tag == "script" and ad.get("src"):
                    self.scripts.append((ad["src"], "defer" in ad))

        expected_js = [
            "assets/core.js",
            "assets/exg.js",
            "assets/apex.js",
            "assets/crosshair.js",
            "assets/cs2.js",
            "assets/radar-auto.js",
            "assets/reinstall.js",
            "assets/app.js",
        ]
        for entry in ("/", "/index.html"):
            st, _, raw = self._req("GET", entry)
            self.assertEqual(st, 200)
            p = _AssetParser()
            p.feed(raw.decode("utf-8"))
            self.assertEqual(p.links, ["assets/app.css"])
            self.assertEqual(p.scripts, [(s, True) for s in expected_js])

        for url, mime in [("/assets/app.css", "text/css")] + [("/" + s, "text/javascript") for s in expected_js]:
            ast, ahdr, araw = self._req("GET", url)
            self.assertEqual(ast, 200, url)
            self.assertIn(mime, ahdr.get("Content-Type", ""), url)
            self.assertEqual(int(ahdr.get("Content-Length", "-1")), len(araw), url)
            self.assertGreater(len(araw), 50, url)

        st404, _, _ = self._req("GET", "/assets/not_whitelisted.js")
        self.assertEqual(st404, 404)



    def test_20_feat_share_pack_export(self):
        import zipfile
        # Create fake personal files inside tmp_root to verify they are strictly excluded
        (self.tmp_root / "bili_mods_cache.json").write_text("{}", encoding="utf-8")
        (self.tmp_root / "exg_live_cache.json").write_text("{}", encoding="utf-8")
        (self.tmp_root / "auto_imported.json").write_text("[]", encoding="utf-8")
        st, headers, raw = self._post_json("/api/reinstall/share_pack", {})
        self.assertEqual(st, 200)
        self._assert_json_headers(headers, raw)
        d = json.loads(raw.decode("utf-8"))
        self.assertIs(d.get("ok"), True)
        zp = Path(d["path"])
        self.assertTrue(zp.exists())
        zp.resolve().relative_to(self.tmp_root.resolve())
        with zipfile.ZipFile(zp, "r") as zf:
            names = set(zf.namelist())
        self.assertIn("Starlight-FPS-Hub/server.py", names)
        self.assertIn("Starlight-FPS-Hub/ui/index.html", names)
        self.assertIn("Starlight-FPS-Hub/ui/assets/exg.js", names)
        self.assertIn("Starlight-FPS-Hub/给朋友的使用说明.txt", names)
        for private_name in ("hub_config.json", "bili_mods_cache.json", "exg_live_cache.json", "auto_imported.json"):
            self.assertFalse(any(private_name in n for n in names), f"leaked private file: {private_name}")



    def test_21_feat_cs2_gsi_in_game_detection(self):
        # Initial state: not in game
        st0, _, raw0 = self._req("GET", "/api/cs2/in_game")
        self.assertEqual(st0, 200)
        d0 = json.loads(raw0.decode("utf-8"))
        self.assertIs(d0.get("ok"), True)
        self.assertIs(d0.get("in_game"), False)

        # Simulate CS2 GSI push when entering a ZE map
        st1, _, _ = self._post_json("/api/cs2/gsi", {
            "map": {"name": "ze_starlight_demo", "phase": "live"},
            "player": {"activity": "playing"},
        })
        self.assertEqual(st1, 200)
        st2, _, raw2 = self._req("GET", "/api/cs2/in_game")
        self.assertEqual(st2, 200)
        d2 = json.loads(raw2.decode("utf-8"))
        self.assertIs(d2.get("in_game"), True)
        self.assertIs(d2.get("gsi_active"), True)
        self.assertEqual(d2.get("map"), "ze_starlight_demo")

        # Simulate returning to main menu
        self._post_json("/api/cs2/gsi", {"player": {"activity": "menu"}})
        _, _, raw3 = self._req("GET", "/api/cs2/in_game")
        d3 = json.loads(raw3.decode("utf-8"))
        self.assertIs(d3.get("in_game"), False)
        self.assertIs(d3.get("gsi_active"), True)

        # Verify ensure_cs2_gsi_config writes only inside isolated temp CS2 root
        fake_cs2 = self.tmp_root / "fake_cs2_gsi"
        (fake_cs2 / "game" / "csgo" / "cfg").mkdir(parents=True, exist_ok=True)
        with mock.patch.object(self.svc._cs2, "get_cs2_root", return_value=fake_cs2):
            res = self.svc.ensure_cs2_gsi_config(18765)
            self.assertIs(res.get("ok"), True)
            gsi_p = Path(res["path"])
            self.assertTrue(gsi_p.exists())
            gsi_p.resolve().relative_to(self.tmp_root.resolve())
            self.assertIn("/api/cs2/gsi", gsi_p.read_text("utf-8"))



    def test_22_feat_apex_res_sync(self):
        disp = importlib.import_module("hub.display_res")
        cur_state = {"width": 1920, "height": 1080, "hz": 280}
        applied_calls = []

        def fake_get_cur():
            return dict(cur_state)

        def fake_best_hz(w, h, prefer_hz=0):
            return 280 if (w, h) in ((1680, 1050), (1920, 1080)) else 0

        def fake_apply(w, h, hz=0):
            applied_calls.append((w, h, hz))
            cur_state.update({"width": w, "height": h, "hz": hz or 280})
            return {"ok": True, "width": w, "height": h, "hz": hz or 280}

        mgr = self.srv.APEX_RES_SYNC
        mgr.native_mode = None
        mgr.switched = False
        mgr.manual_session = False
        mgr.absent_ticks = 0

        with mock.patch.object(disp, "get_current_display_mode", side_effect=fake_get_cur), \
             mock.patch.object(disp, "find_best_hz", side_effect=fake_best_hz), \
             mock.patch.object(disp, "apply_display_mode", side_effect=fake_apply), \
             mock.patch.object(self.svc, "get_apex_status", return_value={"video": {"defaultres": "1680", "defaultresheight": "1050"}}), \
             mock.patch.object(self.svc, "_is_process_running", return_value=False):
            # 1. Status endpoint
            st, _, raw = self._req("GET", "/api/apex/res_sync/status")
            self.assertEqual(st, 200)
            d = json.loads(raw.decode("utf-8"))
            self.assertIs(d.get("ok"), True)
            self.assertEqual(d["target"]["width"], 1680)
            self.assertEqual(d["target"]["best_hz"], 280)

            # 2. Toggle on
            st2, _, raw2 = self._post_json("/api/apex/res_sync/toggle", {"enabled": True})
            self.assertEqual(st2, 200)
            self.assertIs(json.loads(raw2.decode("utf-8")).get("enabled"), True)

            # 3. Simulate Apex process start -> poll_once switches to 1680x1050@280
            with mock.patch.object(self.svc, "_is_process_running", return_value=True):
                mgr.poll_once()
            self.assertTrue(mgr.switched)
            self.assertEqual(applied_calls[-1], (1680, 1050, 280))

            # 4. Simulate Apex exit (2 consecutive absent ticks) -> auto restores 1920x1080@280
            mgr.poll_once()
            self.assertTrue(mgr.switched)
            mgr.poll_once()
            self.assertFalse(mgr.switched)
            self.assertEqual(applied_calls[-1], (1920, 1080, 280))

            # 5. Manual launch endpoint switches & calls startfile
            with mock.patch.object(disp.os, "startfile") as sf:
                st3, _, raw3 = self._post_json("/api/apex/res_sync/launch", {})
                self.assertEqual(st3, 200)
                self.assertIs(json.loads(raw3.decode("utf-8")).get("ok"), True)
                sf.assert_called_once_with("steam://rungameid/1172470")
                self.assertTrue(mgr.switched)

            # 6. Manual restore endpoint restores native
            st4, _, raw4 = self._post_json("/api/apex/res_sync/restore", {})
            self.assertEqual(st4, 200)
            self.assertFalse(mgr.switched)
            self.assertEqual(cur_state, {"width": 1920, "height": 1080, "hz": 280})



    def test_23_audit_fixes_and_guards(self):
        # 1) /api/health is side-effect-free (does not update LAST_PING)
        old_ping = self.srv.LAST_PING
        st, _, raw = self._req("GET", "/api/health")
        self.assertEqual(st, 200)
        hd = json.loads(raw.decode("utf-8"))
        self.assertEqual(hd.get("service"), "starlight-fps-hub")
        self.assertEqual(self.srv.LAST_PING, old_ping)

        # 2) Verify 3 previously broken NameError paths via real functions in isolated temp dir
        import tempfile
        for tdp in [self.tmp_root / "t_iso_dir"]:
            tdp.mkdir(parents=True, exist_ok=True)
            exg_mod = importlib.import_module("hub.exg")
            re_mod = importlib.import_module("hub.reinstall")
            cs2_root = tdp / "cs2"
            (cs2_root / "game" / "csgo" / "cfg" / "exgtools").mkdir(parents=True, exist_ok=True)
            with mock.patch.object(exg_mod, "get_cs2_root", return_value=cs2_root):
                w1 = exg_mod.save_exg_wheel("test.cfg", "say hi")
                self.assertTrue(w1.get("ok"))
                w2 = exg_mod.list_exg_wheels()
                self.assertTrue(w2.get("ok"))
                self.assertEqual(len(w2.get("files", [])), 1)
            with mock.patch.object(re_mod, "copy_to_clipboard") as cp:
                r_cp = re_mod.open_target("copy:hello")
                self.assertTrue(r_cp.get("ok"))
                cp.assert_called_once_with("hello")

        # 3) A2S truncated packet must return ok=False
        exg_mod = importlib.import_module("hub.exg")
        class _FakeSock:
            def settimeout(self, _t): pass
            def sendto(self, _d, _a): pass
            def recvfrom(self, _n):
                return (b"\xff\xff\xff\xffI\x11srv\x00map\x00dir\x00game\x00\x00\x00", ("127.0.0.1", 27015))
            def close(self): pass
        with mock.patch.object(exg_mod.socket, "socket", return_value=_FakeSock()):
            qa = exg_mod.query_a2s("127.0.0.1", 27015)
            self.assertFalse(qa.get("ok"))

        # 4) CS2 mouse_x / mouse_y safety check & empty cloud bindings rejection
        cs2_mod = importlib.import_module("hub.cs2")
        self.assertIsNotNone(cs2_mod._check_cs2_mouse_axis_safe("autoexec.cfg", 'bind "mouse_x" "shake_stop; yaw"'))
        self.assertIsNone(cs2_mod._check_cs2_mouse_axis_safe("autoexec.cfg", 'bind "mouse_x" "yaw"\nbind "mouse_y" "pitch"'))
        with mock.patch.object(cs2_mod, "_is_cs2_running", return_value=False), \
             mock.patch.object(cs2_mod, "_find_cs2_cloud_account_dir", return_value=("12345", self.tmp_root)):
            r_empty = cs2_mod.save_cs2_cloud_settings({"bindings": []})
            self.assertFalse(r_empty.get("ok"))

    def test_24_cs2_res_sync_and_snapshots(self):
        # 0) Verify real cs2_video.txt parser (guards against regex group IndexError)
        disp = importlib.import_module("hub.display_res")
        vid_tmp = self.tmp_root / "t24_cs2_video.txt"
        vid_tmp.write_text('"video.cfg"\n{\n\t"setting.defaultres"\t\t"1440"\n\t"setting.defaultresheight"\t\t"1080"\n}\n', encoding="utf-8")
        self.assertEqual(disp._parse_cs2_video_res(vid_tmp), (1440, 1080))

        # 1) CS2 auto res_sync endpoints (all display APIs mocked)
        disp = importlib.import_module("hub.display_res")
        cur_state = {"width": 1920, "height": 1080, "hz": 280}
        def fake_get_cur(): return dict(cur_state)
        def fake_best_hz(w, h, prefer_hz=0): return 280 if (w, h) in ((1440, 1080), (1920, 1080)) else 0
        def fake_apply(w, h, hz=0):
            cur_state.update({"width": w, "height": h, "hz": hz or 280})
            return {"ok": True, "width": w, "height": h, "hz": hz or 280}

        mgr = self.srv.APEX_RES_SYNC
        mgr.native_mode = None
        mgr.switched = False
        mgr.active_owner = None
        with mock.patch.object(disp, "get_current_display_mode", side_effect=fake_get_cur), \
             mock.patch.object(disp, "find_best_hz", side_effect=fake_best_hz), \
             mock.patch.object(disp, "apply_display_mode", side_effect=fake_apply), \
             mock.patch.object(self.svc, "_is_process_running", return_value=False):
            st, _, raw = self._post_json("/api/cs2/res_sync/config", {"override": "1440x1080"})
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(raw.decode("utf-8"))["target"]["width"], 1440)
            st2, _, raw2 = self._post_json("/api/cs2/res_sync/toggle", {"enabled": True})
            self.assertEqual(st2, 200)
            self.assertTrue(json.loads(raw2.decode("utf-8"))["enabled"])
            with mock.patch.object(self.svc, "_is_process_running", side_effect=lambda exe: exe == "cs2.exe"):
                mgr.poll_once()
            self.assertTrue(mgr.switched)
            self.assertEqual(mgr.active_owner, "cs2")
            self.assertEqual(cur_state["width"], 1440)
            st3, _, _ = self._post_json("/api/cs2/res_sync/restore", {})
            self.assertEqual(st3, 200)
            self.assertEqual(cur_state["width"], 1920)

        # 2) Core config snapshot create & one-step rollback in isolated temp dir
        import tempfile
        re_mod = importlib.import_module("hub.reinstall")
        for tdp in [self.tmp_root / "t_iso_dir"]:
            tdp.mkdir(parents=True, exist_ok=True)
            f_v = tdp / "videoconfig.txt"
            f_v.write_text("v1_orig", encoding="utf-8")
            with mock.patch.object(re_mod, "APEX_DIR", tdp), \
                 mock.patch.object(re_mod._cfg, "BACKUPS_DIR", tdp / "backups"), mock.patch.object(re_mod, "set_readonly"), mock.patch.object(re_mod._cfg, "set_readonly"):
                sc = re_mod.create_game_snapshot("apex")
                self.assertTrue(sc.get("ok"))
                f_v.write_text("v2_modified", encoding="utf-8")
                rb = re_mod.rollback_latest_snapshot("apex")
                self.assertTrue(rb.get("ok"))
                self.assertEqual(f_v.read_text(encoding="utf-8"), "v1_orig")


def _collect_test_ids(suite):
    ids = []
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            ids.extend(_collect_test_ids(item))
        else:
            ids.append(item.id())
    return ids


def serve_fixtures() -> int:
    FpsHubHttpContractTest.setUpClass()
    url = "http" + f"://127.0.0.1:{FpsHubHttpContractTest.port}/"
    print(f"FIXTURE_SERVER_URL: {url}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        FpsHubHttpContractTest.tearDownClass()
    return 0


def main() -> int:
    if "--serve-fixtures" in sys.argv:
        return serve_fixtures()
    tests_dir = Path(__file__).resolve().parent
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(tests_dir), pattern="test_*.py")
    discovered_ids = _collect_test_ids(suite)
    if not discovered_ids:
        print("ERROR: zero tests discovered", file=sys.stderr)
        return 2

    missing = [req for req in REQUIRED_TEST_METHODS if not any(tid.endswith("." + req) for tid in discovered_ids)]
    if missing:
        print(f"ERROR: missing required tests: {missing}", file=sys.stderr)
        return 2

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if result.testsRun < len(REQUIRED_TEST_METHODS) or result.skipped or not result.wasSuccessful():
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
