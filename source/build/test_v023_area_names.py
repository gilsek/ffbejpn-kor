from __future__ import annotations

import os
import pathlib
import site
import sys
import tempfile
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(
    os.environ.get('EXVIUS_ENGINE_SERVER')
    or r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
)

sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import jp_area_names  # noqa: E402

SOURCE = REPO / 'build' / 'out' / 'v021_gl_events' / 'res' / 'mst' / jp_area_names.DAT_NAME
DAT = jp_area_names.DAT_NAME
KO = 'ffbe/mst_ko/' + DAT
IOS = 'ffbe/mst/' + DAT
OLD = 1000000000


class TestAreaMasterTargets(unittest.TestCase):

    def setUp(self):
        if not SOURCE.is_file():
            self.skipTest('extended area master not built in this checkout')
        self.original = SOURCE.read_text(encoding='ascii')
        text, changed = jp_area_names.patch_text(self.original)
        self.assertEqual(changed, 6)
        self.patched = text
        self._tmp = tempfile.TemporaryDirectory()
        self.native = pathlib.Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _write(self, rel, text):
        path = self.native / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='ascii')
        os.utime(path, (OLD, OLD))
        return path

    def _tower_rows(self, path):
        cbc_decrypt, _cbc_encrypt, key16 = jp_area_names._crypto()
        key = key16(jp_area_names.KEY)
        order = []
        names = {}
        for line in path.read_text(encoding='ascii').splitlines():
            if not line.strip():
                continue
            row = jp_area_names._decode_line(line, key, cbc_decrypt)
            if row is None:
                continue
            area = str(row.get(jp_area_names.AREA_FIELD))
            if area in jp_area_names.AREA_NAMES:
                order.append(area)
                names[area] = row.get(jp_area_names.NAME_FIELD)
        return order, names

    def test_01_root_and_mst_ko_are_both_recorded(self):
        root = self._write(DAT, self.original)
        ko = self._write(KO, self.original)
        self.assertEqual(jp_area_names.apply(self.native), 'patched')
        self.assertEqual(root.read_text(encoding='ascii'), self.patched)
        self.assertEqual(ko.read_text(encoding='ascii'), self.patched)

    def test_02_names_and_gate_order(self):
        root = self._write(DAT, self.original)
        jp_area_names.apply(self.native)
        order, names = self._tower_rows(root)
        self.assertEqual(order, ['1000', '1001', '1004', '1005', '1002', '1003', '1006', '1007'])
        self.assertEqual(names, {
            '1000': '영웅의 탑 β NORMAL',
            '1001': '영웅의 탑 β HARD',
            '1002': '11월 영웅의 탑 NORMAL',
            '1003': '11월 영웅의 탑 HARD',
            '1004': '5주년 영웅의 탑 NORMAL',
            '1005': '5주년 영웅의 탑 HARD',
            '1006': '카도마츠의 탑 NORMAL',
            '1007': '카도마츠의 탑 HARD',
        })
        self.assertEqual(len(set(names.values())), 8)

    def test_03_matching_targets_are_not_rewritten(self):
        root = self._write(DAT, self.patched)
        ko = self._write(KO, self.patched)
        self.assertEqual(jp_area_names.apply(self.native), 'ok')
        for path in (root, ko):
            self.assertEqual(path.stat().st_mtime, OLD)
            self.assertEqual(path.read_text(encoding='ascii'), self.patched)

    def test_04_root_only_original_is_recorded_again(self):
        root = self._write(DAT, self.original)
        ko = self._write(KO, self.patched)
        self.assertEqual(jp_area_names.apply(self.native), 'patched')
        self.assertEqual(root.read_text(encoding='ascii'), self.patched)
        self.assertEqual(ko.stat().st_mtime, OLD)
        self.assertEqual(ko.read_text(encoding='ascii'), self.patched)

    def test_05_patched_root_is_not_rewritten(self):
        root = self._write(DAT, self.patched)
        self.assertEqual(jp_area_names.apply(self.native), 'patched')
        self.assertEqual(root.stat().st_mtime, OLD)
        self.assertEqual((self.native / KO).read_text(encoding='ascii'), self.patched)

    def test_06_missing_mst_ko_copy_is_created(self):
        self._write(DAT, self.original)
        self.assertEqual(jp_area_names.apply(self.native), 'patched')
        self.assertEqual((self.native / KO).read_text(encoding='ascii'), self.patched)

    def test_07_ios_copy_is_synced_when_present(self):
        self._write(DAT, self.original)
        ios = self._write(IOS, self.original)
        self.assertEqual(jp_area_names.apply(self.native), 'patched')
        self.assertEqual(ios.read_text(encoding='ascii'), self.patched)

    def test_08_no_area_master_returns_missing(self):
        self.assertEqual(jp_area_names.apply(self.native), 'missing')

    def test_09_patched_copy_wins_even_when_rows_match_another_revision(self):
        ko = self._write(KO, self.patched)
        self._write('res/mst/' + DAT, self.original)
        self.assertEqual(jp_area_names.apply(self.native), 'patched')
        self.assertEqual(ko.read_text(encoding='ascii'), self.patched)
        self.assertEqual((self.native / DAT).read_text(encoding='ascii'), self.patched)


if __name__ == '__main__':
    unittest.main()
