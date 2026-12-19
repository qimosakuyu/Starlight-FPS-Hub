"""Read-only HTTP contract in the same isolated copy as the normal route suite."""
from http.client import HTTPConnection
import json
import sys
import threading
import unittest
from unittest.mock import patch

from test_http_contract import _load_isolated_fps


class ReadOnlyTests(unittest.TestCase):
    def setUp(self):
        tmp, self.root, guard, paths, modules, self.srv, self.svc = _load_isolated_fps()

        def restore():
            self.srv.APP_LOGGER.close()
            sys.path[:] = paths
            for name in list(sys.modules):
                if name in ("server", "hub_services", "bili_mod_radar", "asterlink_auto", "hub") or name.startswith("hub."):
                    sys.modules.pop(name, None)
            sys.modules.update(modules)
            guard.__exit__(None, None, None)
            tmp.cleanup()

        self.addCleanup(restore)
        self.assertFalse(any((self.root / folder).exists() for folder in ("logs", "mods", "backups", "reinstall_backup")))
        self.original = self.snapshot()
        self.http = self.srv.create_server(port=0, readonly=True)
        self.addCleanup(self.http.server_close)
        thread = threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.http.shutdown)

    def snapshot(self):
        return {p.relative_to(self.root): (p.stat().st_size, p.stat().st_mtime_ns)
                for p in self.root.rglob("*") if "__pycache__" not in p.parts}

    def request(self, method, path):
        conn = HTTPConnection("127.0.0.1", self.http.server_port, timeout=4)
        try:
            conn.request(method, path, body=b"invalid" if method == "POST" else None)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_read_only_health_assets_and_status(self):
        for path in ("/", "/index.html", "/assets/crosshair.js"):
            self.assertEqual(self.request("GET", path)[0], 200)
        status, body = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["readonly"])
        self.assertEqual(json.loads(body)["port"], self.http.server_port)
        with patch.object(self.svc, "get_apex_status", return_value={"ok": True}), patch.object(
                self.svc, "get_cs2_cloud_settings", return_value={"ok": True}) as cloud:
            self.assertEqual(self.request("GET", "/api/apex/status")[0], 200)
            self.assertEqual(self.request("GET", "/api/cs2/cloud/get?account_id=test")[0], 200)
            cloud.assert_called_once_with(account_id="test")
        self.assertEqual(self.original, self.snapshot())

    def test_denies_every_non_whitelisted_route_before_dispatch(self):
        with patch.object(self.srv.ROUTER, "dispatch") as dispatch:
            candidates = set(self.srv.ROUTER._exact) | {
                ("GET", "/api/jobs/mock"), ("GET", "/api/unknown"),
                ("DELETE", "/api/health"), ("POST", "/"), ("PATCH", "/api/prefs"),
            }
            for method, path in sorted(candidates):
                if method == "GET" and path in self.srv.ReadOnlyHandler.allowed:
                    continue
                with self.subTest(method=method, path=path):
                    status, body = self.request(method, path)
                    self.assertEqual(status, 403)
                    self.assertEqual(json.loads(body)["problem"]["code"], "readonly")
            dispatch.assert_not_called()
        self.assertEqual(self.original, self.snapshot())

    def test_reject_non_local_bind_and_readonly_cli_avoids_writers(self):
        with self.assertRaises(ValueError):
            self.srv.create_server("0.0.0.0", port=0, readonly=True)
        with patch.object(sys, "argv", ["server.py", "--readonly"]), patch.object(
                self.srv, "create_server") as create, patch("threading.Thread.start") as start, patch.object(
                self.svc, "ensure_cs2_gsi_config") as gsi, patch("builtins.print"):
            self.srv.main()
            create.assert_called_once_with("127.0.0.1", 18766, readonly=True)
            start.assert_not_called()
            gsi.assert_not_called()
        self.assertEqual(self.original, self.snapshot())
