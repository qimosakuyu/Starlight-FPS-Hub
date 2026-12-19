import hashlib
import io
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
import zipfile

from hub import public_pack as pack


class PublicPackTests(unittest.TestCase):
    def test_public_pack_and_portable_reexport(self):
        root = Path(__file__).resolve().parents[1]
        data, count = pack.build_archive(root, source=True)
        with TemporaryDirectory() as tmp, zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIsNone(z.testzip())
            names = {n.removeprefix(pack._ROOT) for n in z.namelist()}
            self.assertEqual(count + 1, len(names))
            self.assertTrue(set(pack._RUNTIME + pack._TOOLS + ['mods/', pack._LIST]) <= names)
            self.assertFalse(any(n.startswith(('backups/', 'logs/', 'tools/SourceBox/'))
                                 or n.endswith(('.exe', '.log', '.pyc', '.bak')) for n in names))
            self.assertFalse({'hub_config.json', 'dispatch_queue.json', 'bili_mods_cache.json'} & names)
            def read(name):
                return z.read(pack._ROOT + name).decode('utf8')
            self.assertIn('PREFERRED_STEAM_ACCOUNT = ""', read('hub/cs2.py'))
            self.assertNotIn('DANIA_CRED' + '_FILE', read('bili_mod_radar.py'))
            self.assertNotIn('01_' + '游戏', read('ui/index.html'))
            catalog = read(pack._LIST)
            self.assertIn('https://www.bilibili.com/video/', catalog)
            self.assertFalse(re.search(r'提取码|[?]pwd=|pan\.baidu', catalog))
            z.extractall(tmp)
            clean = Path(tmp) / pack._ROOT
            (clean / 'hub' / 'private.py').write_text('not_for_publication', encoding='utf8')
            (clean / 'hub_config.json').write_text('{}', encoding='utf8')
            out = pack.export_source(clean)
            self.assertTrue(out['ok'])
            self.assertEqual(hashlib.sha256(Path(out['path']).read_bytes()).hexdigest(), out['sha256'])
            with zipfile.ZipFile(out['path']) as exported:
                self.assertNotIn(pack._ROOT + 'hub/private.py', exported.namelist())
                self.assertNotIn(pack._ROOT + 'hub_config.json', exported.namelist())
                self.assertEqual(catalog, exported.read(pack._ROOT + pack._LIST).decode('utf8'))

    def test_rejects_missing_files_and_private_paths(self):
        with TemporaryDirectory() as tmp:
            self.assertFalse(pack.export_source(tmp)['ok'])
            self.assertFalse((Path(tmp) / 'share_exports').exists())
        with self.assertRaises(ValueError):
            pack._portable('ui/index.html', b'X:' + b'/Users/' + b'fixture', '')
        self.assertEqual(pack._portable('test.py', b'user="123456"', '123456'), b'user="12345"')

    def test_public_catalog_discards_extra_fields(self):
        listing = pack._catalog('## Title\nAuthor\nBVabcdefghij\nprivate-detail\n')
        self.assertIn('Title', listing)
        self.assertNotIn('Author', listing)
        self.assertNotIn('private-detail', listing)
