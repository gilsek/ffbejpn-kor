"""Adversarial & round-trip verification for ``jp_story_patch.py``."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))
sys.path.insert(0, str(ROOT / 'tools/vendor'))

import apply_ko_story as aks  # noqa: E402
import jp_story_patch as jsp  # noqa: E402
from cricodecs import cpk  # noqa: E402

BASELINE_DIR = ROOT / 'build/out/release/v0.1.0'
FLAT_KO_DIR = ROOT / 'build/out/ko_story/flat_ko'
PATCH_GZ = ROOT / 'build/engine_overlay/jp_story_ko_patch.json.gz'


def _read_event_text_with_cricodecs(cpk_bytes: bytes) -> bytes:
    try:
        pkg = cpk.Cpk.load_bytes(cpk_bytes, encoding='cp932')
        infos = list(pkg.file_infos())
        _ = [i.full_path for i in infos]
    except RuntimeError:
        sanitized, _ = aks.sanitize_names(cpk_bytes)
        pkg = cpk.Cpk.load_bytes(sanitized, encoding='cp932')
        infos = list(pkg.file_infos())
    for info in infos:
        if info.filename.endswith('_event_text.txt'):
            return pkg.file_bytes(info.toc_index)
    raise AssertionError('No *_event_text.txt in CPK')


class StoryPatchTests(unittest.TestCase):
    def test_patch_gz_exists_and_under_2mb(self):
        self.assertTrue(PATCH_GZ.is_file())
        self.assertLessEqual(PATCH_GZ.stat().st_size, 2 * 1024 * 1024)

    def test_unit_formatting_bom_sjis_multipage_comma(self):
        # 1. BOM + multi-[PAGE] + comma + tail preserved
        orig_text = (
            '\ufeff1001,<name=피나><br>옛날 대사<wait=30><page><br>두번째<keywait><page><br>세번째<keywait>\r\n'
            '1002,유지되는 줄\r\n'
        ).encode('utf-8')
        out = jsp._apply_row_updates(orig_text, {'1001': '새 대사, 쉼표[PAGE]둘째[PAGE]셋째'})
        self.assertTrue(out.startswith(b'\xef\xbb\xbf'))
        decoded = out.decode('utf-8-sig')
        self.assertIn(
            '1001,<name=피나><br>새 대사‚ 쉼표<wait=30><page><br>둘째<keywait><page><br>셋째<keywait>\r\n',
            decoded,
        )
        self.assertIn('1002,유지되는 줄\r\n', decoded)

        # 2. No BOM + CP932 (Shift-JIS) source -> UTF-8 without BOM
        sjis_bytes = '2001,日本語テキスト\n'.encode('cp932')
        out2 = jsp._apply_row_updates(sjis_bytes, {'2001': '한국어 텍스트'})
        self.assertFalse(out2.startswith(b'\xef\xbb\xbf'))
        self.assertEqual(out2.decode('utf-8'), '2001,한국어 텍스트\n')

    def test_stamp_not_written_when_no_cpks_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nf = root / 'files'
            nf.mkdir()
            srv = SimpleNamespace(state_file=str(root / 'state.json'))
            old_env = os.environ.get('EXVIUS_NATIVE_FILES_DIR')
            os.environ['EXVIUS_NATIVE_FILES_DIR'] = str(nf)
            try:
                jsp.apply_story_ko_patch(srv)
            finally:
                if old_env is None:
                    os.environ.pop('EXVIUS_NATIVE_FILES_DIR', None)
                else:
                    os.environ['EXVIUS_NATIVE_FILES_DIR'] = old_env
            self.assertFalse((root / jsp.STAMP_NAME).exists())

    def test_full_corpus_cricodecs_roundtrip_and_idempotency(self):
        with gzip.open(PATCH_GZ, 'rt', encoding='utf-8') as f:
            payload = json.load(f)
        scenes: dict[str, dict[str, str]] = payload['scenes']
        version: str = payload['version']
        self.assertGreater(len(scenes), 1000)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nf = root / 'files'
            flat_dir = nf / 'ffbe' / 'flat'
            flat_dir.mkdir(parents=True)

            # Extract all target baseline CPKs from v0.1.0 zips
            wanted = {f'res/flat/{stem}.cpk': stem for stem in scenes}
            extracted = 0
            for zpath in sorted(BASELINE_DIR.glob('jpkr-data-*.zip')):
                with zipfile.ZipFile(zpath, 'r') as zf:
                    for name in zf.namelist():
                        stem = wanted.get(name)
                        if stem is not None:
                            (flat_dir / f'{stem}.cpk').write_bytes(zf.read(name))
                            extracted += 1
            self.assertEqual(extracted, len(scenes))

            srv = SimpleNamespace(state_file=str(root / 'state.json'))
            old_env = os.environ.get('EXVIUS_NATIVE_FILES_DIR')
            os.environ['EXVIUS_NATIVE_FILES_DIR'] = str(nf)
            try:
                t0 = time.monotonic()
                jsp.apply_story_ko_patch(srv)
                elapsed = time.monotonic() - t0
                print(f'FULL_CORPUS_PATCH count={extracted} elapsed={elapsed:.2f}s', flush=True)

                # Verify stamp written
                stamp_path = root / jsp.STAMP_NAME
                self.assertTrue(stamp_path.is_file())
                self.assertEqual(stamp_path.read_text(encoding='utf-8').strip(), f'{version}:{jsp.STAMP_TAG}')

                # Second call should fast-path via stamp
                t1 = time.monotonic()
                jsp.apply_story_ko_patch(srv)
                self.assertLess(time.monotonic() - t1, 0.2)
            finally:
                if old_env is None:
                    os.environ.pop('EXVIUS_NATIVE_FILES_DIR', None)
                else:
                    os.environ['EXVIUS_NATIVE_FILES_DIR'] = old_env

            # Angle 1: Verify EVERY patched CPK loads cleanly in cricodecs and matches flat_ko
            for stem, row_updates in scenes.items():
                patched_path = flat_dir / f'{stem}.cpk'
                patched_bytes = patched_path.read_bytes()
                got_txt = _read_event_text_with_cricodecs(patched_bytes)
                got_lines, _, _ = aks.split_rows(got_txt)
                wait_re = re.compile(r'(?:<wait=\d+>|<keywait>)', re.IGNORECASE)

                def _norm(ln: str) -> str:
                    rid, sep, body = ln.partition(',')
                    if not sep:
                        return ln
                    body = aks.NAME_TAG.sub('', body)
                    body = wait_re.sub('', aks.TAIL.sub('', body))
                    return rid + ',' + body

                ref_path = FLAT_KO_DIR / f'{stem}.cpk'
                if ref_path.is_file():
                    ref_txt = _read_event_text_with_cricodecs(ref_path.read_bytes())
                    ref_lines, _, _ = aks.split_rows(ref_txt)
                    self.assertEqual(
                        [_norm(x) for x in got_lines],
                        [_norm(x) for x in ref_lines],
                        f'Mismatch in {stem}',
                    )
                else:
                    got_map = {}
                    for ln in got_lines:
                        rid, sep, body = ln.partition(',')
                        if sep:
                            got_map[rid.strip()] = body
                    for rid, msg in row_updates.items():
                        self.assertIn(rid, got_map, f'Missing row {rid} in {stem}')
                        expected_frag = jsp._ko_body(msg, '<page><br>')
                        # Compare without <page>/<wait>/<keywait> tags
                        clean = lambda s: re.sub(r'<[^>]+>', '', s)
                        self.assertEqual(clean(aks.NAME_TAG.sub('', got_map[rid])).strip(), clean(expected_frag).strip())

            # Angle 2: Idempotency check on 20 samples (including any sanitized/non-CP932)
            sample_stems = sorted(scenes.keys())[:20]
            for stem in sample_stems:
                p = flat_dir / f'{stem}.cpk'
                before_hash = hashlib.sha256(p.read_bytes()).hexdigest()
                before_size = p.stat().st_size
                res = jsp.patch_cpk_file(p, scenes[stem])
                self.assertEqual(res, 'ok')
                self.assertEqual(p.stat().st_size, before_size)
                self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), before_hash)

    def test_android_state_file_layout(self):
        with gzip.open(PATCH_GZ, 'rt', encoding='utf-8') as f:
            payload = json.load(f)
        stem = '111010101'
        self.assertIn(stem, payload['scenes'])
        with tempfile.TemporaryDirectory() as tmp:
            native_files = Path(tmp) / 'files'
            engine_saves = native_files / 'engine' / 'saves'
            engine_saves.mkdir(parents=True)
            cpk_path = native_files / f'{stem}.cpk'
            for zpath in sorted(BASELINE_DIR.glob('jpkr-data-*.zip')):
                with zipfile.ZipFile(zpath, 'r') as zf:
                    entry = f'res/flat/{stem}.cpk'
                    if entry in zf.namelist():
                        cpk_path.write_bytes(zf.read(entry))
                        break
            self.assertTrue(cpk_path.is_file())
            before_hash = hashlib.sha256(cpk_path.read_bytes()).hexdigest()
            srv = SimpleNamespace(st=SimpleNamespace(STATE_FILE=str(engine_saves / 'state.json')))
            jsp.apply_story_ko_patch(srv)
            after_hash = hashlib.sha256(cpk_path.read_bytes()).hexdigest()
            self.assertNotEqual(before_hash, after_hash)
            stamp_path = native_files / 'engine' / jsp.STAMP_NAME
            self.assertTrue(stamp_path.is_file())
            self.assertEqual(
                stamp_path.read_text(encoding='utf-8').strip(),
                f"{payload['version']}:{jsp.STAMP_TAG}",
            )


if __name__ == '__main__':
    unittest.main()
