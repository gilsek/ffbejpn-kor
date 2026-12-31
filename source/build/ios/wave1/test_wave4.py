"""Static checks against an offline 267 executable and a synthetic C/C++ host."""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from analyze import Event, summarize
import instrument
import master267 as m


class ReportTest(unittest.TestCase):
    @staticmethod
    def report(*rows):
        return summarize([Event(i, i * 1000, 1, 0, *row) for i, row in enumerate(rows, 1)])

    @staticmethod
    def detail(fast):
        return [('wave4', fast, 0, 0), ('w4_wait', 30, 2 if fast else 30, fast),
                ('w4_tables', 2, 300, 160), ('w4_split', 1, 40, 100),
                ('w4_errors', 0, 0, 0), ('w4_rows', 10, fast * 9, fast * 2048),
                ('w4_table', 0x1361e40, 200, 160), ('w4_table', 0, 100, -1),
                ('master', 2 if fast else 30, 350, 500)]

    def test_no_false_success_on_cancel_errors_or_missing_records(self):
        records = self.detail(1)
        self.assertEqual(self.report(records[0])['master_detail']['status'], 'inactive')
        for index in range(1, len(records)):
            partial = records[:index] + records[index + 1:]
            self.assertEqual(self.report(*partial)['master_detail']['status'], 'incomplete')
        for index, record in [(2, ('w4_tables', 2, 301, 160)), (3, ('w4_split', 3, 40, 100)),
                              (5, ('w4_rows', 10, 11, 2048)), (6, ('w4_table', 0, 200, 300)),
                              (8, ('master', 2, 200, 500))]:
            bad = records.copy()
            bad[index] = record
            self.assertEqual(self.report(*bad)['master_detail']['status'], 'incomplete')
        for error in [(1, 0, 0), (0, 1, 0), (0, 0, 1)]:
            records[4] = ('w4_errors', *error)
            detail = self.report(*records)['master_detail']
            self.assertEqual(detail['status'], 'error')
            self.assertNotIn('top', detail)

    def test_profile_and_acceleration_are_distinct(self):
        for fast in (0, 1):
            report = self.report(('wave3', 0, 0, 0), ('wave3b', 0, 0, 0), *self.detail(fast))
            self.assertEqual((report['wave'], report['variant']), (4, 'wave4' if fast else 'wave4-profile'))
            detail = report['master_detail']
            self.assertEqual(detail['status'], 'complete')
            self.assertEqual((detail['before_parse_us'], detail['parse_tail_us'],
                              detail['unsplit_us'], detail['outside_tables_us']), (40, 160, 100, 50))
            self.assertEqual(detail['fast_lines'], 9 * fast)
            self.assertEqual(detail['top'][0]['table'], 'F_ABILITY_MST')
            self.assertIsNone(detail['top'][1]['parse_tail_us'])
            self.assertIsNone(detail['top'][1]['table'])

    def test_historical_and_lazy_loading_reports(self):
        report = self.report(('wave2', 0, 0, 0), ('fast_startup', 0, 0, 0))
        self.assertEqual((report['wave'], report['variant']), (2, 'fast-startup'))
        self.assertIsNone(report['master_detail'])
        report = self.report(('wave3b', 0, 0, 0), ('patch_stamp', 0, 765, 43),
                             ('patch_verified', 2, 16, 0), ('inventory_probe', 2, 383, 1),
                             ('translation_load', 1, 17886, 14567))
        self.assertEqual((report['wave'], report['variant']), (3, 'wave3b'))
        self.assertEqual(report['patch_stamp'], dict(hit=False, signature_us=765, entries=43))
        self.assertEqual(report['patch_verified'], dict(files=2, bytes=16))
        self.assertEqual(report['inventory'][0], dict(snapshots=2, reused_lookups=383, accepted=True))
        self.assertEqual(report['translations'][0], dict(request=0, kind='skills', entries=17886,
                                                         elapsed_us=14567))


def target(pc, word, link):
    if word >> 26 != (0x25 if link else 0x05):
        raise ValueError('Expected B or BL')
    return pc + 4 * (((word & 0x3ffffff) ^ 0x2000000) - 0x2000000)


class BranchTest(unittest.TestCase):
    def test_range_alignment_and_release_guard(self):
        for dst in (-0x8000004, 0x8000000, 1):
            with self.assertRaises(ValueError):
                m.branch(0, dst)
        for dst in (-0x8000000, 0x7fffffc, -12, 0, 12):
            for link in (True, False):
                self.assertEqual(target(0, m.branch(0, dst, link), link), dst)
        with self.assertRaisesRegex(ValueError, 'unmodified'):
            m.patched_image(bytes(100))

    def test_fallthroughs_live_registers_and_both_result_paths(self):
        for i in range(4):
            stub = m._stub(i)
            words = struct.unpack(f'<{len(stub) // 4}I', stub)
            pc = m.SLOTS + m.STRIDE * i
            if i == 3:
                self.assertEqual(words[0], 0xf9400270)  # ldr x16,[x19]
                pages = ((words[1] >> 5 & 0x7ffff) << 2) | (words[1] >> 29 & 3)
                base = (pc & ~4095) + ((pages ^ 0x100000) - 0x100000) * 4096
                self.assertEqual(base + (words[2] >> 10 & 4095), 0x138ee18)
                self.assertEqual(words[3:5], (0xeb11021f, 0x54000161))
                self.assertEqual(16 + (words[4] >> 5 & 0x7ffff) * 4, len(stub) - 4)
                pc += 20
                words = words[5:]
            self.assertEqual(words[:3], (0xd10c83ff, 0xa90007e0, 0xf9007bfe))
            self.assertEqual(words[3] >> 5 & 65535, 0x4000 + i)
            self.assertEqual(target(pc + 16, words[4], True), 0x15fb5fc)
            self.assertEqual(words[5], 0xf9407bfe)
            if i == 3:
                self.assertEqual(words[6:10], (0xf94087f0, 0x910c83ff, 0xb4000050, 0xd65f03c0))
                self.assertEqual(target(pc + 40, words[10], False), 0x1da4ec)
                continue
            self.assertEqual(words[6], 0x910c83ff)
            if i == 0:
                self.assertEqual(words[7], 0xd61f0100)  # br x8, preserve LR
            elif i == 1:
                self.assertEqual(words[7], 0x35000040)
                self.assertEqual(target(pc + 32, words[8], False), 0x21826c)
                self.assertEqual(target(pc + 36, words[9], False), 0x2181f0)
            else:
                self.assertEqual(target(pc + 28, words[7], False), 0x1d9d8c)

    @unittest.skipUnless(os.getenv('W1_MACHO'), 'W1_MACHO not set')
    def test_pinned_macho_all_changes_and_getters(self):
        p = Path(os.environ['W1_MACHO'])
        raw = p.read_bytes()
        result = m.patched_image(raw)
        self.assertEqual(len(result), len(raw))
        self.assertEqual(hashlib.sha256(result).hexdigest(),
                         'd77b4f214b141dc8eb1698b88fd7f4a29f1506af50760ea8cb703a509774b81f')
        mask = bytearray(result)
        for i, (site, _, link) in enumerate(m.SITES):
            self.assertEqual(target(site, struct.unpack_from('<I', result, site)[0], link),
                             m.SLOTS + m.STRIDE * i)
            mask[site:site + 4] = raw[site:site + 4]
        mask[0x1548000:0x1548100] = bytes(256)
        self.assertEqual(mask, raw)
        with self.assertRaises(ValueError):
            m.patched_image(result)
        names = m.table_names(p)
        self.assertEqual(names[0x1361e40], 'F_ABILITY_MST')
        self.assertEqual(names[0x12a7b48], 'F_ITEM_MST')
        self.assertEqual(len(names), 163)
        self.assertEqual(struct.unpack_from('<3I', raw, 0x888cac), (0xd2800129, 0xf2c003c9, 0xf9000109))
        self.assertEqual(struct.unpack_from('<3I', raw, 0x1d9e20), (0x910123e0, 0x9100c3e1, 0xaa1503e2))
        self.assertEqual(struct.unpack_from('<Q', raw, 0x1361e50)[0], 0x1001d5720)
        self.assertEqual(struct.unpack_from('<Q', raw, 0x1361ef8)[0], 0x100644c0c)

    @unittest.skipUnless(os.getenv('W1_FIXTURE'), 'W1_FIXTURE not set')
    def test_pinned_source_opt_in_and_original_call_order(self):
        ref = Path(os.environ['W1_FIXTURE'])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in instrument.PINS:
                folder = 'engine_app' if name.endswith('.py') else 'src'
                (root / folder).mkdir(exist_ok=True)
                shutil.copyfile(ref / folder / name, root / folder / name)
            instrument.prepare(root / 'src', root / 'engine_app', wave4=True)
            for name in instrument.PINS:
                folder = 'engine_app' if name.endswith('.py') else 'src'
                source = (ref / folder / name).read_text(encoding='utf-8')
                baseline = instrument.instrument(name, source, wave3b=True)
                candidate = (root / folder / name).read_text(encoding='utf-8')
                self.assertNotIn('w4_', baseline)
                if name.endswith('.py'):
                    self.assertEqual(candidate, baseline)
                if name == 'jp_ui_override_art.c':
                    body = candidate.split('int exvkr_h_uiovr_mst_load(', 1)[1].split('\n}', 1)[0]
                    checks = ['w4_enter(', 'w1_now()', 'exvkr_call_orig(c, uiovr_mst_load)',
                              'w1_master_done(', 'w4_leave()', 'return 1']
                    self.assertEqual([body.count(t) for t in checks], [1] * len(checks))
                    self.assertEqual(sorted(checks, key=body.index), checks)
                if name == 'ios_updater.m':
                    self.assertIn('curRev == 25 && manRev == 25 && packs.count == 14', candidate)
                    self.assertIn('!hasPartial && !mustFinish && !pendingManifest && !iosApp', candidate)
                if name == 'jp_title_menu.c':
                    self.assertEqual(candidate.count('w4_disable();'), 4)
                    for action in ('TM_INFO_TAG', 'TM_RECOVER_TAG'):
                        self.assertIn(f'if (tag == {action}) {{\n    w4_disable();', candidate)
            self.assertTrue((root / 'engine_app/_ios_wave3b.py').is_file())
            self.assertTrue((root / 'src/ios_wave4_rows.cpp').is_file())


@unittest.skipUnless(shutil.which('clang'), 'requires clang with libc++')
class NativeTest(unittest.TestCase):
    def test_profile_and_fast_paths_on_synthetic_master(self):
        here = instrument.HERE
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'probe.o'
            exe = Path(tmp) / 'test_master'
            args = ['clang', '-O2', '-Wall', '-Wextra', '-Werror']
            for mode in ('profile', 'fast'):
                subprocess.run([*args, '-std=c11', '-c', here / 'ios_wave4.c', '-o', obj,
                                f'-DW4_ACCELERATE={int(mode == "fast")}'], check=True)
                linker = ['-static'] if os.name == 'nt' else []
                subprocess.run([*args, '--driver-mode=g++', '-std=c++17', '-stdlib=libc++', *linker,
                                here / 'test_wave4_native.cpp', here / 'ios_wave4_rows.cpp', obj,
                                '-o', exe], check=True)
                for scenario in ('normal', 'interrupt', 'menu', 'counter'):
                    subprocess.run([exe, mode, scenario], check=True, timeout=20)

if __name__ == '__main__':
    unittest.main()
