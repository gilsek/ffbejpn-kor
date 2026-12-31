"""Run the pinned index scan on disposable data, without starting the game."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import _ios_wave3 as w3
from analyze import Event, summarize
import instrument


class IdentityTest(unittest.TestCase):
    def setUp(self):
        self.support = patch.object(w3, '_SUPPORTED', True)
        self.support.start()
        self.addCleanup(self.support.stop)
        self.path = Mock()
        self.info = SimpleNamespace(st_dev=1, st_ino=2, st_size=3, st_mtime_ns=4,
                                    st_ctime_ns=5, st_mode=stat.S_IFREG)
        self.path.lstat.return_value = self.info
        self.read = Mock(return_value='abc')
        self.stamp = (3, 4, 'abc')
        self.check()

    def check(self, *, root='root', bypass=False, older=False, invalidate=False):
        scan = w3.DigestScan(root, bypass)
        value = scan.digest(self.path, self.info, self.stamp, older, self.read)
        scan.finish(invalidate)
        self.assertEqual(value, self.read.return_value)
        return scan.hits

    def test_same_size_restored_mtime_and_replacement(self):
        self.assertEqual(self.check(), 1)
        for field in ('st_ctime_ns', 'st_ino', 'st_dev'):
            setattr(self.info, field, 10)
            self.assertEqual(self.check(), 0)
            self.assertEqual(self.check(), 1)
        self.assertEqual(self.check(root='different'), 0)
        self.stamp = (3, 4, 'mismatch')
        self.assertEqual(self.check(root='different'), 0)

    def test_uncertain_or_interrupted_scan_cannot_seed_next_scan(self):
        self.assertEqual(self.check(invalidate=True), 1)
        self.assertEqual(self.check(), 0)
        self.assertEqual(self.check(older=True), 0)
        self.assertEqual(self.check(), 0)
        self.path.lstat.side_effect = OSError('unavailable')
        self.assertEqual(self.check(), 0)
        self.path.lstat.side_effect = None
        self.assertEqual(self.check(), 0)
        self.path.lstat.return_value = SimpleNamespace(st_mode=stat.S_IFLNK)
        self.assertEqual(self.check(), 0)
        self.path.lstat.return_value = self.info
        self.assertEqual(self.check(), 0)
        self.read.side_effect = OSError('read failed')
        with self.assertRaises(OSError):
            self.check(bypass=True)
        self.read.side_effect = None
        self.assertEqual(self.check(), 0)
        with patch.object(w3, '_SUPPORTED', False):
            self.assertEqual(self.check(), 0)

    def test_telemetry_keeps_physical_and_reused_bytes_separate(self):
        events = [Event(i, i, 1, 1, *row) for i, row in enumerate([
            ('wave2', 0, 0, 0), ('wave3', 0, 0, 0), ('scan_begin', 0, 0, 0),
            ('scan_reuse', 87, 1234, 1), ('scan_result', 185, 0, 0),
            ('scan_end', 1, 4321, 90)], 1)]
        report = summarize(events)
        self.assertEqual(report['wave'], 3)
        scan, = report['scans']
        self.assertEqual((scan['hashed_bytes'], scan['reused_bytes']), (4321, 1234))
        self.assertEqual((scan['hashed_files'], scan['reused_files']), (1, 87))


@unittest.skipUnless(os.getenv('W1_FIXTURE'), 'W1_FIXTURE not set')
class PinnedScanTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        ref = Path(os.environ['W1_FIXTURE'])
        for name in instrument.PINS:
            folder = 'engine_app' if name.endswith('.py') else 'src'
            (self.root / folder).mkdir(exist_ok=True)
            shutil.copyfile(ref / folder / name, self.root / folder / name)
        engine = self.root / 'engine_app'
        instrument.prepare(self.root / 'src', engine, wave3=True)
        self.assertIn('W1("wave3")', (self.root / 'src/core.c').read_text(encoding='utf-8'))
        self.assertEqual((engine / '_ios_wave3.py').read_bytes(),
                         (instrument.HERE / '_ios_wave3.py').read_text(encoding='utf-8').encode())
        self.records = []
        native = SimpleNamespace(_wave1=lambda *args: self.records.append(args))
        ns = {}
        with patch.dict(sys.modules, {'_exv_cc': native}):
            sys.modules.pop('_ios_wave1', None)
            exec((engine / 'jp_korean.py').read_text(encoding='utf-8'), ns)
        if sys.platform == 'win32':
            # DirEntry.stat on Windows reports zero for inode and device.
            # Model Apple's scandir using the actual file identity from stat.
            def entries(folder):
                with os.scandir(folder) as listing:
                    return [SimpleNamespace(name=e.name, path=e.path, is_file=e.is_file,
                                            stat=Path(e.path).stat) for e in listing]
            ns['os'] = Mock(wraps=os, scandir=entries)
        self.run_scan = ns['invalidate_stale_mst_indexes']
        self.tokens = sorted(ns['_KNOWN_MODIFIED_MST_TOKENS'])
        self.support = patch.object(w3, '_SUPPORTED', True)
        self.support.start()
        self.addCleanup(self.support.stop)
        self.data = self.root / 'data'
        self.data.mkdir()
        self.stamp = self.data / '.mst_dat_stamps.json'

    def scan(self, **kwargs):
        self.records.clear()
        with redirect_stdout(io.StringIO()):
            self.result = self.run_scan(self.data, **kwargs)
        metrics = {tag: (a, b) for tag, a, b, _ in self.records}
        return metrics['scan_end'], metrics['scan_reuse']

    def test_duplicate_paths_force_hash_and_changed_file(self):
        duplicate = self.data / 'ffbe/mst'
        duplicate.mkdir(parents=True)
        paths = [self.data / f'Ver1_{t}.dat' for t in self.tokens]
        paths += [duplicate / p.name for p in paths[:6]]
        paths += [self.data / f'Ver1_other{i}.dat' for i in range(97)]
        for path in paths:
            path.write_bytes(b'data')
        self.assertEqual(self.scan(), ((185, 740), (0, 0)))
        self.assertEqual(self.scan(), ((88, 352), (0, 0)))
        before = self.stamp.read_bytes()
        self.assertEqual(self.scan(), ((0, 0), (88, 352)))
        self.assertEqual(self.result['scanned'], 185)
        self.assertEqual(self.stamp.read_bytes(), before)
        self.assertEqual(self.scan(force_hash=True), ((185, 740), (0, 0)))
        self.assertEqual(self.scan(), ((88, 352), (0, 0)))
        changed = paths[10]
        changed.write_bytes(b'new data')
        self.assertEqual(self.scan(), ((1, 8), (87, 348)))
        self.assertEqual(self.result['invalidated'], 1)
        self.assertEqual(json.loads(self.stamp.read_bytes())[changed.name]['sha256'],
                         hashlib.sha256(b'new data').hexdigest())
        self.assertEqual(self.scan(), ((88, 356), (0, 0)))
        changed.unlink()
        self.scan()
        self.assertEqual(self.result['invalidated'], 1)
        self.assertNotIn(changed.name, json.loads(self.stamp.read_bytes()))

    def test_corrupt_stamp_and_older_index(self):
        token = self.tokens[0]
        path = self.data / f'Ver1_{token}.dat'
        path.write_bytes(b'data')
        self.scan()
        self.scan()
        self.assertEqual(self.scan(), ((0, 0), (1, 4)))
        index = self.data / (token + '.i')
        index.write_bytes(b'old')
        os.utime(index, (1_600_000_000, 1_600_000_000))
        self.assertEqual(self.scan(), ((1, 4), (0, 0)))
        self.assertFalse(index.exists())
        self.scan()
        self.stamp.write_bytes(b'{')
        self.assertEqual(self.scan(), ((1, 4), (0, 0)))
        self.assertTrue(self.result['first_run'])


if __name__ == '__main__':
    unittest.main()
