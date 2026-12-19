"""Synthetic downloads, no desktop interaction, no actual radar cache."""
import json
import sys
import unittest
import zipfile
from unittest.mock import patch
from test_http_contract import _load_isolated_fps


class RadarTests(unittest.TestCase):
    def setUp(self):
        tmp, self.root, sentinel, original, saved, self.srv, self.svc = _load_isolated_fps()

        def restore():
            self.srv.APP_LOGGER.close()
            sys.path[:] = original
            for name in list(sys.modules):
                if name in ("server", "hub_services", "bili_mod_radar", "asterlink_auto", "hub") or name.startswith("hub."):
                    sys.modules.pop(name, None)
            sys.modules.update(saved)
            sentinel.__exit__(None, None, None)
            tmp.cleanup()

        self.addCleanup(restore)
        self.link = "https://pan.example.invalid/demo?pwd=mock"
        self.item = {"title": "【CS2】免费鸡蛋 星光旅者", "bvid": "BVdemo", "clues": [self.link]}
        (self.root / "bili_mods_cache.json").write_text(json.dumps({"items": [self.item]}), "utf-8")

    def test_normalize_preserves_fragment_and_existing_pwd(self):
        from asterlink_auto import _normalize_pan_link as normalize
        self.assertEqual(normalize("https://example.invalid/x 提取码：abCD"), "https://example.invalid/x?pwd=abCD")
        self.assertEqual(normalize(self.link + " 口令:new1"), self.link)
        self.assertEqual(normalize("https://example.invalid/?x=1#demo 密码:abcd"),
                         "https://example.invalid/?x=1&pwd=abcd#demo")

    def test_local_and_batch_dedup(self):
        self.svc.MODS_DIR.mkdir(exist_ok=True)
        (self.svc.MODS_DIR / "星光旅者.vpkmod").touch()
        self.assertTrue(self.srv.get_bili_mods()["items"][0]["in_library"])
        with patch("threading.Thread.start") as start:
            self.assertFalse(self.srv.do_auto_batch_send()["ok"])
            start.assert_not_called()

    def test_failed_retry_then_import(self):
        with patch.object(self.svc, "load_hub_cfg", return_value={}), patch(
                "asterlink_auto.dispatch_link_to_asterlink", side_effect=[RuntimeError("test"), {"ok": True}]) as send:
            self.assertFalse(self.srv.do_auto_send(self.link)["ok"])
            row = self.srv.get_auto_status()["queue"][0]
            self.assertEqual(row["state"], "failed")
            self.assertTrue(self.srv.do_auto_send("", retry_id=row["id"])["ok"])
            self.assertFalse(self.srv.do_auto_send(self.link)["ok"])
            self.assertEqual(send.call_count, 2)
        queue = self.srv.DISPATCH
        queue.record_import("无关文件", True)
        self.assertEqual(queue.snapshot()[0]["state"], "sent")
        queue.record_import("星光旅者", True)
        row = type(queue)(queue.path).snapshot()[0]
        self.assertTrue(row["imported"])
        self.assertFalse(queue.enqueue([(self.link, self.item)]))
        self.assertEqual(row["attempts"], 2)
        self.assertTrue(row["sent_at"])
        self.assertNotIn("pwd", queue.path.read_text("utf-8"))

    def test_auto_watch_loop_filters_unrelated_archives(self):
        folder = self.root / "downloads"
        folder.mkdir()
        for name, entry in [("other.zip", "models/photo.png"), ("material.zip", "other.vmat_c"), ("ok.zip", "data/demo.vpkmod")]:
            with zipfile.ZipFile(folder / name, "w") as z:
                z.writestr(entry, b"test")
        (folder / "broken.zip").write_bytes(b"bad")
        (folder / "test.rar").write_bytes(b"bad")
        self.srv.save_imported_set(set())
        with patch.object(self.svc, "load_hub_cfg", return_value={"download_dir": str(folder)}), \
                patch.object(self.svc, "SEVENZA_EXE", self.root / "missing.exe"), \
                patch.object(self.svc, "import_mod_archive", return_value={"ok": True}) as importer, \
                patch.object(self.srv.time, "sleep", side_effect=[None, None, StopIteration]):
            with self.assertRaises(StopIteration):
                self.srv.auto_watch_loop()
            importer.assert_called_once_with(str(folder / "ok.zip"), automatic=True)

    def test_auto_publish_and_no_overwrite(self):
        lib = self.svc.MODS_DIR
        lib.mkdir(exist_ok=True)
        (lib / "星光旅者").mkdir()
        self.assertFalse(self.srv.get_bili_mods()["items"][0]["in_library"])
        for name in ("test.vpk", "pack.zip"):
            src = self.root / name
            if name.endswith(".zip"):
                with zipfile.ZipFile(src, "w") as z:
                    z.writestr("mod.vpk", b"old")
                dst = lib / "pack" / "mod.vpk"
            else:
                src.write_bytes(b"old")
                dst = lib / name
            self.assertTrue(self.svc.import_mod_archive(str(src), automatic=True)["ok"])
            src.write_bytes(b"new")
            res_dup = self.svc.import_mod_archive(str(src), automatic=True)
            self.assertFalse(res_dup["ok"])
            self.assertTrue(res_dup.get("duplicate"))
            self.assertEqual(dst.read_bytes(), b"old")
            # Manual import also protects existing mod by default unless overwrite=True
            res_manual_dup = self.svc.import_mod_archive(str(src), automatic=False)
            self.assertFalse(res_manual_dup["ok"])
            self.assertTrue(res_manual_dup.get("duplicate"))
            self.assertEqual(dst.read_bytes(), b"old")

    def test_zip_slip_rejected_and_watch_skips_duplicates_without_failing_dispatch(self):
        lib = self.svc.MODS_DIR
        lib.mkdir(exist_ok=True)
        evil_zip = self.root / "evil.zip"
        with zipfile.ZipFile(evil_zip, "w") as z:
            z.writestr("../escape.vpk", b"bad")
        for auto in (False, True):
            res = self.svc.import_mod_archive(str(evil_zip), automatic=auto)
            self.assertFalse(res["ok"])
        self.assertFalse((lib.parent / "escape.vpk").exists())
        self.assertFalse((lib / "evil").exists())

        # Dispatch first, then simulate pre-existing mod in library; watch loop must skip duplicate without failing dispatch
        with patch.object(self.svc, "load_hub_cfg", return_value={}), patch(
                "asterlink_auto.dispatch_link_to_asterlink", return_value={"ok": True}):
            self.assertTrue(self.srv.do_auto_send(self.link)["ok"])
        (lib / "星光旅者").mkdir()
        (lib / "星光旅者" / "orig.vpk").write_bytes(b"orig")
        (lib / "dup.vpk").write_bytes(b"orig_vpk")
        dl = self.root / "downloads_dup"
        dl.mkdir()
        with zipfile.ZipFile(dl / "星光旅者.zip", "w") as z:
            z.writestr("new.vpk", b"overwrite_attempt")
        (dl / "dup.vpk").write_bytes(b"overwrite_vpk")
        self.srv.save_imported_set(set())
        with patch.object(self.svc, "load_hub_cfg", return_value={"download_dir": str(dl)}), \
                patch.object(self.svc, "SEVENZA_EXE", self.root / "missing.exe"), \
                patch.object(self.svc, "import_mod_archive") as importer, \
                patch.object(self.srv.time, "sleep", side_effect=[None, None, StopIteration]):
            with self.assertRaises(StopIteration):
                self.srv.auto_watch_loop()
            importer.assert_not_called()
        self.assertEqual((lib / "星光旅者" / "orig.vpk").read_bytes(), b"orig")
        self.assertEqual((lib / "dup.vpk").read_bytes(), b"orig_vpk")
        self.assertEqual(self.srv.DISPATCH.snapshot()[0]["state"], "sent")
        self.assertTrue({"星光旅者.zip", "dup.vpk"} <= self.srv.load_imported_set())
