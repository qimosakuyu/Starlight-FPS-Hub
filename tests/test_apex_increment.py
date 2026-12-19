"""Isolated Apex configuration and preview regression tests."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from hub import apex, apex_patterns, apex_recoil


class ApexTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.settings = self.root / "settings.cfg"
        self.settings.write_text(
            '  bind_US_standard "MOUSE2" "+zoom" 0\n'
            'bind_held_US_standard "e" "+use_long" 1\n'
            'bind_US_standard "A_BUTTON" "+jump" 0\n'
            'bind_US_standard "unknown"\n// keep\nmouse_sensitivity "1.5"\n',
            encoding="utf-8-sig",
        )
        for name, value in (("APEX_DIR", self.root), ("set_readonly", lambda *_: None)):
            context = patch.object(apex, name, value)
            context.start()
            self.addCleanup(context.stop)

    def test_status_and_save_both_field_names(self):
        for field in ("binds", "binds_all"):
            status = apex.get_apex_status()
            self.assertEqual(status["binds"], status["binds_all"])
            self.assertEqual(status["binds_count"], 2)
            self.assertEqual(status["settings"]["zoom_mode"], "hold")
            self.assertEqual(status["binds"][1]["slot"], 1)
            before = self.settings.read_bytes()
            rows = status[field]
            rows[1]["key"] = "q"
            result = apex.apply_apex_settings({field: rows, "lock_readonly": False})
            self.assertTrue(result["ok"])
            self.assertTrue(any(p.read_bytes() == before for p in (self.root / "backup_old").glob("pre_*")))
            self.assertEqual(apex.get_apex_status()[field], rows)
            saved = self.settings.read_text(encoding="utf8")
            for token in ('"A_BUTTON"', '"unknown"', "// keep", 'mouse_sensitivity "1.5"'):
                self.assertIn(token, saved)

    def test_malformed_list_does_not_clear_settings(self):
        before = self.settings.read_bytes()
        for payload in ({"binds": None}, {"binds": [{}]}, {"binds": [], "binds_all": [{}]},
                        {"binds": [{"key": "r", "action": "a\nb"}]}):
            self.assertFalse(apex.apply_apex_settings(payload)["ok"])
            self.assertEqual(self.settings.read_bytes(), before)

    def test_apply_apex_video_verified_backup_drift_and_readonly_recovery(self):
        import hashlib
        vc = self.root / "videoconfig.txt"
        vc.write_text('"VideoConfig"\n{\n\t"setting.defaultres"\t\t"1920"\n\t"setting.defaultresheight"\t\t"1080"\n}\n', encoding="utf-8")
        with patch.object(apex, "set_readonly", apex._REAL_SET_READONLY):
            apex.set_readonly(vc, True)
            try:
                self.assertTrue(apex._is_readonly(vc))
                orig_bytes = vc.read_bytes()
                orig_sha = hashlib.sha256(orig_bytes).hexdigest()
                st = apex.get_apex_status()
                self.assertEqual(st["video_sha256"], orig_sha)

                # Drift check refuses write and preserves original file + readonly lock
                drift = apex.apply_apex_video({"defaultres": "1600", "expected_sha256": "0" * 64, "lock_readonly": True})
                self.assertFalse(drift["ok"])
                self.assertEqual(vc.read_bytes(), orig_bytes)
                self.assertTrue(apex._is_readonly(vc))

                # Injection / newline in video_all rejected cleanly
                bad = apex.apply_apex_video({"video_all": {"setting.defaultres": "1600\"\n\"evil"}})
                self.assertFalse(bad["ok"])
                self.assertEqual(vc.read_bytes(), orig_bytes)

                # Simulated write failure cleans tmp file and restores readonly attribute
                with patch.object(apex.os, "replace", side_effect=OSError("disk full")):
                    fail = apex.apply_apex_video({"defaultres": "1600", "expected_sha256": orig_sha, "lock_readonly": True})
                self.assertFalse(fail["ok"])
                self.assertEqual(vc.read_bytes(), orig_bytes)
                self.assertTrue(apex._is_readonly(vc))
                self.assertEqual(list(self.root.glob(".videoconfig.txt.*.tmp")), [])

                # Verified atomic write updates file, verifies backup + post-write sha256 + readonly lock
                ok = apex.apply_apex_video({"defaultres": "1680", "defaultresheight": "1050", "expected_sha256": orig_sha, "lock_readonly": True})
                self.assertTrue(ok["ok"])
                self.assertTrue(ok["verified"])
                self.assertTrue(ok["readonly"])
                self.assertTrue(apex._is_readonly(vc))
                self.assertEqual(hashlib.sha256(vc.read_bytes()).hexdigest(), ok["sha256"])
                self.assertTrue(any(p.read_bytes() == orig_bytes for p in (self.root / "backup_old").glob("pre_videoconfig_*")))
            finally:
                apex.set_readonly(vc, False)

    def test_pattern_reload_and_recovery(self):
        path = self.root / "patterns.json"
        store = apex_patterns.PatternStore(path)
        self.assertEqual(store.read(), {})
        path.write_bytes(apex_patterns.patterns.path.read_bytes())
        original = store.read()
        self.assertEqual(len(original), 16)
        data = json.loads(path.read_text(encoding="utf8"))
        data["havoc"]["points"][1] = [0, 10]
        path.write_text(json.dumps(data), encoding="utf8")
        changed = store.read()
        self.assertEqual(changed["havoc"]["points"][1], [0, 10])
        self.assertIsNot(original, changed)
        data["havoc"]["points"][1] = [1, float("nan")]
        for bad in ("{", "{}", json.dumps(data)):
            path.write_text(bad, encoding="utf8")
            self.assertIs(store.read(), changed)
            self.assertTrue(store.error)
        path.write_bytes(apex_patterns.patterns.path.read_bytes())
        self.assertEqual(store.read(), original)
        self.assertFalse(store.error)

    @patch.object(apex_recoil, "_find_overlay_pids", return_value=[])
    @patch.object(apex_recoil, "load_recoil_cfg", return_value={})
    def test_preview_matches_overlay(self, *_):
        rows = apex_recoil.get_recoil_status()["weapons"]
        self.assertEqual(len(rows), 16)
        for row in rows:
            self.assertEqual(row["points"], apex_patterns.patterns.read()[row["id"]]["points"])
        js = Path(__file__).resolve().parents[1] / "ui" / "assets" / "apex.js"
        script = js.read_text(encoding="utf8") + """
const assert = require('node:assert/strict');
const weapons = __WEAPONS__;
const marks = [];
const ctx = new Proxy({arc: (x,y) => marks.push([x,y])}, {get: (obj,k) => obj[k] || (()=>{})});
const elements = {apexPattern:{width:320,height:360,getContext:()=>ctx}, recoilScale:{}, apexPatternLabel:{}};
const document = {getElementById:k=>elements[k]};
_apexPatterns = weapons;
for (const w of weapons) {
  _recoilCurrentWeapon = w.id;
  for (const scale of [1,2.5]) {
    elements.recoilScale.value = scale;
    drawApexPattern();
    assert.ok(elements.apexPatternLabel.textContent.includes(w.short));
  }
  const [[x,y],[x1,y1],start,[x2,y2]] = marks.splice(0);
  assert.deepEqual([x,y],start);
  assert.ok(y2 > y1 && y2 < 360);
  assert.ok(Math.abs((y2-y) - (y1-y)*2.5) < 0.001);
}
"""
        subprocess.run(["node", "-"], input=script.replace("__WEAPONS__", json.dumps(rows)),
                       encoding="utf8", check=True, timeout=10)
