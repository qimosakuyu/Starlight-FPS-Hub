"""All Steam trees, game files and backups in these tests are synthetic."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hub import cs2, cs2_settings as kv


def write_section(path, name, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f'"{name}"', '{', *(f'  "{k}"  "{v}"' for k, v in values.items()), '}', '']
    path.write_bytes('\r\n'.join(lines).encode())


class CloudTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.backup = self.root / 'backups'
        self.accounts = [('first', self.root / 'first', 2), ('second', self.root / 'second', 1)]
        for obj, name, value in (
            (cs2, 'list_cs2_steam_accounts', lambda: self.accounts),
            (cs2, 'get_cs2_root', lambda: self.root),
            (cs2, '_is_cs2_running', lambda: False),
            (cs2._cfg, 'BACKUPS_DIR', self.backup),
            (cs2._cfg, 'set_readonly', lambda *args: None),
        ):
            guard = patch.object(obj, name, value)
            guard.start()
            self.addCleanup(guard.stop)
        for _, folder, value in self.accounts:
            local, remote = folder / 'local' / 'cfg', folder / 'remote'
            self.video = local / 'cs2_video.txt'
            write_section(self.video, 'video.cfg', {'setting.defaultres': 1280, 'Version': 15})
            write_section(local / 'cs2_machine_convars.vcfg', 'convars', {'fps_max': 300})
            self.convars = (remote / 'cs2_user_convars.vcfg', local / 'cs2_user_convars_0_slot0.vcfg')
            self.keys = (remote / 'cs2_user_keys.vcfg', local / 'cs2_user_keys_0_slot0.vcfg')
            for path in self.convars:
                write_section(path, 'convars', {'sensitivity': value, 'cl_crosshairgap': -2, 'custom': 'skip'})
            for path in self.keys:
                write_section(path, 'bindings', {'MOUSE1': '+test', 'Z': 'radio', 'x': 'old', 'a': 'keep'})
            with self.keys[0].open('ab') as f:
                f.write(b'"analogbindings"\n{\n\t"MOUSE_X" "yaw"\n}\n')
        self.ae = self.root / 'game' / 'csgo' / 'cfg' / 'autoexec.cfg'
        self.ae.parent.mkdir(parents=True)

    def save(self, **data):
        return cs2.save_cs2_cloud_settings({'account_id': 'second', **data})

    def sync(self, direction):
        return cs2.sync_cs2_autoexec({'account_id': 'second', 'direction': direction})

    def test_video_backup_and_account_selection(self):
        before = self.video.read_bytes()
        self.assertTrue(self.save(video={'setting.defaultres': 1920}, convars={'sensitivity': 3})['ok'])
        for path in self.convars:
            self.assertEqual(kv.read_pairs(path, 'convars')['sensitivity'], '3')
        first = cs2.get_cs2_cloud_settings('first')
        self.assertEqual(first['convars']['sensitivity'], '2')
        self.assertEqual(first['video']['setting.defaultres'], '1280')
        self.assertEqual(cs2.get_cs2_cloud_settings('second')['video'], {'setting.defaultres': '1920', 'Version': '15'})
        self.assertEqual(next(self.backup.rglob('*.txt')).read_bytes(), before)
        self.assertFalse(self.save(account_id='unknown', video={'Version': 1})['ok'])

    def test_bindings_explicit_delete_protection_and_backup(self):
        old = {p.read_bytes() for p in self.keys}
        result = self.save(bindings=[{'key': 'b', 'cmd': 'new'}, {'key': 'Z', 'cmd': 'override'}],
                           deleted_keys=['X', 'MOUSE1', 'mouse_x', 'mouse_y', 'z'])
        self.assertTrue(result['ok'], result)
        for i, path in enumerate(self.keys):
            binds = kv.read_pairs(path, 'bindings')
            self.assertNotIn('x', binds)
            self.assertEqual([binds[k] for k in ('MOUSE1', 'Z', 'a', 'b')], ['+test', 'radio', 'keep', 'new'])
            axis = kv.read_pairs(path, 'analogbindings') if i == 0 else binds
            self.assertEqual([axis['MOUSE_X'], axis['MOUSE_Y']], ['yaw', 'pitch'])
        self.assertEqual({p.read_bytes() for p in self.backup.rglob('*.vcfg')}, old)

    def test_bad_axis_or_broken_file_cannot_partially_save(self):
        before = self.convars[0].read_bytes()
        for key, cmd in [('MOUSE_X', 'yaw; other'), ('mouse_y', 'yaw'), ('a', 'invalid\nrow')]:
            self.assertFalse(self.save(bindings=[{'key': key, 'cmd': cmd}], convars={'sensitivity': 5})['ok'])
        self.video.write_bytes(b'invalid')
        self.assertFalse(self.save(video={'a': 1}, convars={'sensitivity': 5})['ok'])
        self.assertEqual(self.convars[0].read_bytes(), before)

    def test_second_write_failed_restores_first(self):
        old = [p.read_bytes() for p in self.convars]
        original = kv.atomic_write

        def fail_second(path, data):
            if path == self.convars[1]:
                raise PermissionError
            original(path, data)

        with patch.object(kv, 'atomic_write', fail_second):
            self.assertFalse(self.save(convars={'sensitivity': 5})['ok'])
        self.assertEqual([p.read_bytes() for p in self.convars], old)

    def test_autoexec_round_trip_safe_filter_and_last_value(self):
        prefix = b'\xef\xbb\xbf// note\r\nbind x "say hi; sensitivity 20"\r\n'
        self.ae.write_bytes(prefix)
        self.assertEqual(self.sync('export')['count'], 3)
        block = self.ae.read_bytes()
        self.assertTrue(block.startswith(prefix))
        self.assertNotIn(b'custom', block)
        self.assertTrue(self.sync('export')['ok'])
        self.assertEqual(self.ae.read_bytes(), block)
        self.ae.write_bytes(block + b'sensitivity 2; "sensitivity" "3.5"; fps_max 240 // sensitivity 9\n'
                            b'alias test "a; sensitivity 42; b"\nexec test\ncl_crosshairsize 1.5\n')
        self.assertEqual(self.sync('import')['count'], 4)
        for path in self.convars:
            self.assertEqual(kv.read_pairs(path, 'convars'),
                             {'sensitivity': '3.5', 'cl_crosshairgap': '-2', 'custom': 'skip', 'cl_crosshairsize': '1.5'})
        self.assertEqual(cs2.get_cs2_cloud_settings('second')['machine_convars']['fps_max'], '240')

    def test_broken_marker_or_running_game(self):
        self.ae.write_bytes(b'// STARLIGHT_CLOUD_BEGIN\n')
        self.assertFalse(self.sync('export')['ok'])
        self.assertFalse(self.sync('import')['ok'])
        with patch.object(cs2, '_is_cs2_running', return_value=True):
            self.assertFalse(self.save(convars={'sensitivity': 1})['ok'])
        self.assertFalse(self.backup.exists())
