"""Offline tests of the actual generated 267 Python and startup code."""
import ast
from contextlib import redirect_stdout
import hashlib
import importlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import instrument
import master267
import wave5_sites as sites


def source(name, fast=True):
    ref = Path(os.environ['W1_FIXTURE'])
    text = (ref / ('engine_app' if name.endswith('.py') else 'src') / name).read_text(encoding='utf-8')
    assert hashlib.sha256(text.encode()).hexdigest() == (instrument.PINS | instrument.W5_PINS)[name]
    return instrument.instrument(name, text, wave5=True) if fast else text


def extract(text, scope, *names):
    nodes = {n.name: n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef)
             and n.name in names}
    exec(compile(ast.Module(body=[nodes[key] for key in names], type_ignores=[]), 'fixture', 'exec'), scope)
    return scope


class LogoTest(unittest.TestCase):
    def test_binary32_encodings_and_actual_action_order(self):
        self.assertEqual([sum(entry[3] for entry in group) for group in sites.LOGOS.values()],
                         [1.125, 1, 1, 1.25])
        self.assertEqual(sum(e[3] for g in sites.LOGOS.values() for e in g), 4.375)
        # Independent machine words checked with the ARM64 assembler.
        for value, word in ((.125, 0x1e281000), (.1875, 0x1e291000), (.625, 0x1e2c9000),
                            (.875, 0x1e2d9000), (5, 0x1e229000)):
            self.assertEqual(sites.fmov(value), word)
            self.assertEqual(sites.decode_fmov(word), value)
        for i in range(256):
            word = 0x1e201000 | i << 13
            self.assertEqual(sites.fmov(sites.decode_fmov(word)), word)
        for value in (0.1, 0.0, 64.0, .187501):
            with self.assertRaises(ValueError):
                sites.fmov(value)
        with self.assertRaises(ValueError):
            sites.decode_fmov(0x1e281001)
        for name, expected in (('sq_logo', 'DIDO'), ('alim_logo', 'DOI'),
                               ('middleware', 'ODI'), ('notes', 'DOI')):
            kinds = {sites.FADE_IN: 'I', sites.DELAY: 'D', sites.FADE_OUT: 'O'}
            self.assertEqual(''.join(kinds[e[1]] for e in sites.LOGOS[name]), expected)

    @unittest.skipUnless(os.getenv('W1_MACHO'), 'W1_MACHO not set')
    def test_only_the_13_immediates_change(self):
        raw = Path(os.environ['W1_MACHO']).read_bytes()
        master267.check_image(raw)
        image = bytearray(raw)
        sites.tune_logos(image)
        changed = set()
        for group in sites.LOGOS.values():
            for pc, _, old, new in group:
                a, b = [struct.unpack_from('<I', data, pc)[0] for data in (raw, image)]
                self.assertEqual((sites.decode_fmov(a), sites.decode_fmov(b)), (old, new))
                self.assertFalse((a ^ b) & ~(255 << 13))
                changed.add(pc)
                image[pc:pc + 4] = raw[pc:pc + 4]
        self.assertEqual(len(changed), 13)
        self.assertEqual(image, raw)
        image[0x4e90c8] ^= 1
        with self.assertRaises(ValueError):
            sites.tune_logos(image)

    @unittest.skipUnless(os.getenv('W1_FIXTURE'), 'W1_FIXTURE not set')
    def test_independent_flags_and_read_only_handler(self):
        core = source('core.c', False)
        for name in ('wave3', 'wave3b', 'wave4', 'wave5'):
            text = instrument.instrument('core.c', core, **{name: True})
            self.assertNotIn('w1_configure_startup', text)
            self.assertIn('W1("wave2")', text)
        self.assertIn('w1_configure_startup', instrument.instrument('core.c', core, fast_startup=True))
        with self.assertRaises(ValueError):
            instrument.instrument('core.c', core, wave5=True, fast_startup=True)
        body = source('jp_ui_override_art.c').split('int exvkr_h_uiovr_startup_update', 1)[1].split('\n}', 1)[0]
        for bad in ('p_stop', 'stopAllActions', '16000000', 'w1_shorten_logos', 'logo_stop'):
            self.assertNotIn(bad, body)
        for good in ('0x4e0', '0x4e8', '0x4f0', '0x500', '0x508', 'logo_end'):
            self.assertIn(good, body)

    @unittest.skipUnless(shutil.which('clang'), 'requires clang')
    def test_observed_state_changes_never_modify_scene_or_consume_input(self):
        code = r'''
#include <stdint.h>
#include <stddef.h>
#include <assert.h>
#include <string.h>
#define EXVKR_SCENE_OFF(x) ((x)-0x68)
#define W1(s) ((void)0)
typedef struct {uintptr_t x[1];} exvkr_ctx;
static unsigned calls;
static int mem_ok(const void *p, size_t n) {return p && n == 0x30;}
static uint64_t w1_now(void) {static uint64_t t; return t+=100;}
static void w1_emit(const char *tag, unsigned s, uint64_t t, unsigned had) {
  assert(s == 2 + calls/2);
  if (calls & 1) {assert(!strcmp(tag,"logo_end") && t==100 && had);}
  else {assert(!strcmp(tag,"logo_begin") && t==1);}
  ++calls;
}
''' + instrument.w5.OBSERVE + r'''
int main(void) {
  unsigned char scene[0x510], before[0x510];
  exvkr_ctx c = {{(uintptr_t)scene}};
  memset(scene, 1, sizeof scene);
  for (uint32_t s=1; s<=6; ++s) {
    memcpy(scene+0x4e0, &s, 4);
    memcpy(before, scene, sizeof scene);
    for(int n=0; n<20; ++n) assert(!exvkr_h_uiovr_startup_update(&c));
    assert(!memcmp(before, scene, sizeof scene));
  }
  assert(calls==8);
}
'''
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / 'logo'
            subprocess.run(['clang', '-std=c11', '-Wall', '-Werror', '-x', 'c', '-', '-o', exe],
                           input=code, text=True, check=True)
            subprocess.run([exe], check=True)


@unittest.skipUnless(os.getenv('W1_FIXTURE'), 'W1_FIXTURE not set')
class Fixture(unittest.TestCase):
    def setUp(self):
        self.records = []
        self.native = SimpleNamespace(_wave1=lambda *args: self.records.append(args),
                                      _wave5_current=lambda: True)
        self.enterContext(patch.dict(sys.modules, {'_exv_cc': self.native}))
        for name in ('_ios_wave1', '_ios_wave3b', '_ios_wave5_digest', '_ios_wave5'):
            sys.modules.pop(name, None)
        self.w5 = importlib.import_module('_ios_wave5')
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = dict(_w1=self.w5._w1, _w5=self.w5)
        self.enterContext(redirect_stdout(io.StringIO()))


class PythonTest(Fixture):
    def test_kyros_stamp_first_missing_and_uncertain(self):
        ai = self.root / 'Ver1_PCm9K3no.dat'
        ss = self.root / 'Ver1_B9K8ULHc.dat'
        for path in (ai, ss):
            path.write_bytes(b'line\n')
        stamp = self.root / '.cow_s3_kyros_ai_stamp.json'
        installed = set()
        mock = Mock(return_value={})
        jc = SimpleNamespace(_cow_dat_decode_row=mock)
        jk = SimpleNamespace(_resolve_native_files=lambda _: self.root)
        self.enterContext(patch.dict(sys.modules, {'jp_korean': jk, 'jp_compat': jc}))
        self.env.update(_s3_kyros_ai_installed=installed, json=json, _COW_S3_KYROS_PART_ID_SET=set())
        fn = extract(source('jp_battle_source.py'), self.env, 'install_cow_s3_kyros_ai_master')[
            'install_cow_s3_kyros_ai_master']
        with patch('importlib.util.find_spec', return_value=None), patch.object(Path, 'read_bytes',
                                                                               side_effect=AssertionError):
            self.assertEqual(fn(None), 0)
        mock.assert_not_called()
        self.assertFalse(stamp.exists())
        self.assertEqual(sorted(self.root.iterdir()), sorted([ai, ss]))
        self.assertEqual([p.read_bytes() for p in (ai, ss)], [b'line\n'] * 2)
        for value, error in ((object(), None), (None, ValueError('unknown'))):
            with patch('importlib.util.find_spec', return_value=value, side_effect=error):
                self.assertEqual(fn(None), 0)
        self.assertEqual(mock.call_count, 2)
        stamp.write_text(json.dumps(dict(version='v1-f19f20', installed=[42], files={
            str(p): [p.stat().st_size, p.stat().st_mtime_ns] for p in (ai, ss)})))
        with patch('importlib.util.find_spec', side_effect=AssertionError) as search:
            self.assertEqual(fn(None), 0)
            search.assert_not_called()
        self.assertEqual(installed, {'42'})
        self.assertEqual(self.records[-1][0], 'kyros_stamp_hit')

    def test_exp_last_valid_and_nv_all_duplicates_match_original(self):
        class Rows(list):
            passes = 0

            def __iter__(self):
                self.passes += 1
                return super().__iter__()

        exp = Rows([dict(pid='1', no=2, need=20), dict(pid=1, no='2', need=30),
                    dict(pid=1, no=2, need='bad'), dict(pid=1, no=1, need=3),
                    dict(pid='9', no=5, need=None), {}, dict(pid=None, no=None, need=3)])
        nv = Rows([{'JPW8Vs40': g, 'f8vk4JrD': level, '3X2V5mxS': bonus} for g, level, bonus in (
            ('1', 2, '1,2,3,4,5,6'), ('1', 1, '5,4,3,2,1,0'), ('1', 2, '6,5,4,3,2,1'),
            ('1', 0, '1,1,1,1,1,1'), ('1', 3, 'bad'), (1, 1, '9,9,9,9,9,9'), ('9', 3, '1,1,1,2,3,1'))])
        tables = {'F_UNIT_EXP_PATTERN_MST.ndjson': exp, 'F_NV_EX_CLASS_UP_MST.ndjson': nv}
        scope = dict(self.env, EXP_PATTERN_KEY='pid', EXP_LEVEL='no', EXP_NEED='need',
                     unit_mst=lambda k: {'pid': k, 'JPW8Vs40': k} if k else {},
                     _load_ndjson=lambda n: {'__rows__': tables[n]})
        old, new = [extract(source('player_state.py', fast), scope.copy(), 'exp_pattern', 'unit_ex_stats')
                    for fast in (False, True)]
        for key in ('1', 1, '9', None, 'missing'):
            a, b = old['exp_pattern'](key), new['exp_pattern'](key)
            self.assertEqual(list(a.items()), list(b.items()))
            b.clear()
            self.assertEqual(new['exp_pattern'](key), a)
            for level in (-1, 0, 1, 2, 3, 9):
                unit = dict(master_id=key, nv_ex_level=level)
                a, b = old['unit_ex_stats'](unit), new['unit_ex_stats'](unit)
                self.assertEqual(a, b)
                b[0] = 999
                self.assertEqual(new['unit_ex_stats'](unit), a)
        passes = exp.passes, nv.passes
        for _ in range(1000):
            new['exp_pattern'](1)
            new['unit_ex_stats'](dict(master_id=1, nv_ex_level=2))
        self.assertEqual((exp.passes, nv.passes), passes)
        tables['F_UNIT_EXP_PATTERN_MST.ndjson'] = [dict(pid=1, no=1, need=99)]
        self.assertEqual(new['exp_pattern'](1), {1: 99})
        nv.append({'JPW8Vs40': '9', 'f8vk4JrD': 'bad'})
        self.assertEqual(new['unit_ex_stats'](dict(master_id='1', nv_ex_level=2)), [12, 11, 10, 9, 8, 7])
        with self.assertRaises(ValueError):
            new['unit_ex_stats'](dict(master_id='9', nv_ex_level=2))

    def test_only_duplicate_vortex_avoids_mutation(self):
        tree = ast.parse(source('ffbe_player.py'))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'serve_switches')
        fn.body = fn.body[:next(i for i, n in enumerate(fn.body) if isinstance(n, ast.Assign)
                                and ast.unparse(n.targets[0]) == 'wanted')]
        player = SimpleNamespace(switches={'9': {3}}, dirty=False, mode='live')
        self.env.update(State=SimpleNamespace(player=player), SWITCH_TYPE_MISSION='1', SWITCH_BASE_INDICES=[])
        extract(source('player_state.py'), self.env, '_mutate', 'grant_switch')
        player._mutate = Mock(side_effect=lambda: self.env['_mutate'](player))
        player.grant_switch = Mock(side_effect=lambda *a: self.env['grant_switch'](player, *a))
        ps = SimpleNamespace(_load_ndjson=lambda *_: {}, switch_position=lambda _: (9, 3))
        self.enterContext(patch.dict(sys.modules, {'player_state': ps}))
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'switch', 'exec'), self.env)
        serve = self.env['serve_switches']
        serve({})
        self.assertFalse(player.dirty)
        player._mutate.assert_not_called()
        player.dirty = True
        serve({})
        self.assertTrue(player.dirty)
        player.dirty = False
        ps.switch_position = lambda _: ('9', 4)
        serve({})
        self.assertEqual(player.switches['9'], {3, 4})
        self.assertTrue(player.dirty)
        player._mutate.assert_called_once()
        player.mode, player.dirty = 'frozen', False
        ps.switch_position = lambda _: ('9', 5)
        serve({})
        self.assertEqual(player.switches['9'], {3, 4})
        self.assertFalse(player.dirty)
        self.assertEqual(player._mutate.call_count, 2)

    def test_actual_pipeline_order_and_failure_and_save_telemetry(self):
        seen = []
        steps = [SimpleNamespace(key=f'test_{i}', call=lambda ctx, i=i: seen.append(i) or ctx.spec + [i])
                 for i in range(10)]
        self.env.update(PIPELINE=steps, _Ctx=lambda spec, *_: SimpleNamespace(spec=spec))
        fn = extract(source('ffbe_pipeline.py'), self.env, 'reply_pipeline')['reply_pipeline']
        self.assertEqual(fn([], '', None, None, None), list(range(10)))
        self.assertEqual(seen, list(range(10)))
        self.assertEqual(sum(rec[0].startswith('w5_step_') for rec in self.records), 8)
        steps[2].call = Mock(side_effect=RuntimeError('stop'))
        with self.assertRaises(RuntimeError):
            fn([], '', None, None, None)
        self.assertEqual([v[3] for v in self.records if v[0] == 'w5_pipeline'], [1, 0])
        self.env.update(STATE_PERSIST=True, STATE_FILE=str(self.root / 'save'), os=os, json=json,
                        _serialise=lambda val: val)
        player = SimpleNamespace(mode='live', dirty=False, _persist_view=lambda **kw: {'changed': True})
        self.env['State'] = SimpleNamespace(player=player, state_dirty=False)
        save = extract(source('player_state.py'), self.env, 'save')['save']
        player.save = lambda path: save(player, path)
        check = extract(source('ffbe_state.py'), self.env, 'save_state')['save_state']

        @self.w5.request
        def request():
            check()
            player.dirty = True
            check()
            self.env['State'].state_dirty = True
            check()
            self.w5.groups(lambda: self.w5.count(1))()
        request()
        self.assertEqual(self.records[-1], ('w5_save', 3, 2, 2))
        self.assertEqual(self.records[-2][:3], ('w5_groups', 1, 1))
        self.assertFalse(player.dirty)
        self.assertEqual(json.loads((self.root / 'save').read_bytes()), {'changed': True})


class DigestTest(Fixture):
    def setUp(self):
        super().setUp()
        self.engine = self.root / 'engine_app'
        self.engine.mkdir()
        # Exercise the signed layout and the actual staged verifier bytes.
        self.korean = self.engine / 'jp_korean.py'
        self.korean.write_bytes(source('jp_korean.py').encode())
        shutil.copyfile(instrument.HERE / '_ios_wave5_digest.py', self.engine / '_ios_wave5_digest.py')
        self.enterContext(patch.object(sys, 'path', [str(self.engine), *sys.path]))
        self.d = importlib.import_module('_ios_wave5_digest')
        self.enterContext(patch.object(self.d._w3, '_SUPPORTED', True))
        self.data = self.root / 'native'
        self.manifest = self.data / self.d.MANIFEST
        self.manifest.parent.mkdir(parents=True)
        packs = [{'id': f'pack-{i}', 'sha256': hashlib.sha256(bytes([i])).hexdigest()} for i in range(14)]
        self.manifest.write_text(json.dumps({'revision': 25, 'packs': packs}))
        self.cache = self.data / self.d.CACHE
        self.stamps = self.data / self.d.STAMPS
        self.ns = {'__file__': str(self.korean)}
        exec(self.korean.read_bytes(), self.ns)
        if sys.platform == 'win32':
            # CPython on Windows omits inode numbers from DirEntry.stat().
            def entries(folder):
                with os.scandir(folder) as it:
                    return [SimpleNamespace(name=e.name, path=e.path, is_file=e.is_file,
                                            stat=Path(e.path).stat) for e in it]
            self.ns['os'] = Mock(wraps=os, scandir=entries)
        self.token = min(self.ns['_KNOWN_MODIFIED_MST_TOKENS'])
        self.target = self.data / f'Ver1_{self.token}.dat'
        self.target.write_bytes(b'abcdefgh\n')
        self.index = self.data / (self.token + '.i')
        self.scan_fn = self.ns['invalidate_stale_mst_indexes']

    def scan(self, **kw):
        self.records.clear()
        self.outcome = self.scan_fn(self.data, **kw)
        metrics = {tag: (a, b, c) for tag, a, b, c in self.records}
        self.proofs = metrics['w5_proofs']
        return metrics['scan_end'][0], metrics['scan_reuse'][0]

    def test_offline_267_stamps_and_two_zero_read_scans(self):
        self.native._wave5_current = lambda: False
        legacy = self.data / 'Ver1_untouched.dat'
        legacy.write_bytes(b'legacy')
        # A distinct valid digest proves the old stamp, not a silent full read,
        # supplied the value. It must never become a persistent proof.
        stamps = {p.name: dict(size=p.stat().st_size, mtime_ns=p.stat().st_mtime_ns,
                               sha256=hashlib.sha256(p.read_bytes()).hexdigest())
                  for p in (legacy, self.target)}
        stamps[legacy.name]['sha256'] = 'f' * 64
        self.stamps.write_text(json.dumps(stamps))
        with patch.object(self.d, '_read', wraps=self.d._read) as reads:
            self.assertEqual(self.scan(), (1, 0))
            reads.assert_called_once_with(self.target, digest_only=True)
            self.assertEqual(json.loads(self.stamps.read_bytes()), stamps)
            self.assertEqual(self.proofs, (0, 0, 0))
            reads.reset_mock()
            for _ in range(2):
                self.assertEqual(self.scan(), (0, 1))
                self.assertEqual(self.proofs, (0, 0, 0))
            reads.assert_not_called()
        self.assertFalse(self.cache.exists())
        self.assertEqual(self.scan(force_hash=True), (2, 0))
        self.assertEqual(self.scan(), (0, 1))
        self.native._wave5_current = lambda: True
        self.assertEqual(self.scan(), (2, 0))
        self.assertEqual(self.scan(), (0, 2))

    def test_offline_changed_identity_old_index_and_interruption(self):
        self.native._wave5_current = lambda: False
        self.assertEqual(self.scan(), (1, 0))
        self.assertEqual(self.scan(), (0, 1))
        st = self.target.stat()
        new = self.target.with_suffix('.replacement')
        new.write_bytes(b'changed!\n')
        os.utime(new, ns=(st.st_atime_ns, st.st_mtime_ns))
        os.replace(new, self.target)
        self.assertEqual(self.scan(), (1, 0))
        self.assertEqual(self.outcome['invalidated'], 1)
        self.index.write_bytes(b'old')
        os.utime(self.index, (1000000000, 1000000000))
        self.assertEqual(self.scan(), (1, 0))
        self.assertFalse(self.index.exists())
        self.d.DigestScan(self.data, False, None, None)  # interrupted before finish
        self.assertEqual(self.scan(), (1, 0))
        self.assertEqual(self.scan(), (0, 1))
        self.assertFalse(self.cache.exists())

    def test_mismatched_packs_and_unavailable_store_keep_267_scan_cost(self):
        secondary = self.data / 'Ver1_unchanged.dat'
        secondary.write_bytes(b'other')
        self.assertEqual(self.scan(), (2, 0))
        before = self.cache.read_bytes()
        check = self.d._checked

        def unreadable(path):
            if path == self.cache:
                raise PermissionError('offline store')
            return check(path)

        with patch.object(self.d, '_checked', side_effect=unreadable):
            self.assertEqual([self.scan() for _ in range(3)], [(1, 0), (0, 1), (0, 1)])
            self.assertEqual(self.proofs, (0, 0, 0))
        data = json.loads(self.manifest.read_bytes())
        data['packs'].pop()
        self.manifest.write_text(json.dumps(data))
        self.assertEqual([self.scan() for _ in range(3)], [(1, 0), (0, 1), (0, 1)])
        self.assertEqual(self.proofs, (0, 0, 0))
        self.assertEqual(self.cache.read_bytes(), before)

    def test_verifier_source_changes_invalidate_both_korean_verdicts(self):
        self.scan()
        indexes = self.d.IndexFiles(self.data, self.ns['_MST_INDEX_DIRS'],
                                    self.ns['_index_candidate_names'], self.ns['_has_older_index_file'])
        for status, module in (('extended', self.korean), ('ko_superset', Path(self.d.__file__))):
            spec = dict(sha256='a' * 64, total_lines=int(status == 'ko_superset'), eol='\n', lines={})
            self.ns.update(_verify_dat_lines=lambda *_: True, _verify_ko_superset=lambda *_: True)
            proofs = self.d.PatchProofs(self.data, indexes)
            self.assertEqual(self.ns['_patch_one_dat'](self.target, spec, proofs), status)
            self.scan(_verified=proofs)
            cached = self.d.PatchProofs(self.data, indexes)
            self.assertEqual(cached.lookup(self.target, spec, self.token), status)
            old = cached.store.generation
            module.write_bytes(module.read_bytes() + b'\n# revised verifier\n')
            self.d._verifier.cache_clear()  # an app update starts a new process
            changed = self.d.PatchProofs(self.data, indexes)
            self.assertNotEqual(old, changed.store.generation)
            self.assertIsNone(changed.lookup(self.target, spec, self.token))
            self.ns.update(_verify_dat_lines=lambda *_: False, _verify_ko_superset=lambda *_: False)
            self.assertEqual(self.ns['_patch_one_dat'](self.target, spec, changed), 'mismatch')
            self.assertEqual(self.scan(_verified=proofs), (1, 0))
            self.assertFalse(json.loads(self.cache.read_bytes())['patch'])

    def test_persistence_no_size_only_promotion_and_force(self):
        secondary = self.data / 'Ver1_other.dat'
        secondary.write_bytes(b'other')
        self.assertEqual(self.scan(), (2, 0))
        self.assertTrue(self.cache.exists())
        self.assertEqual(self.scan(), (0, 2))
        self.assertEqual(self.proofs, (1, 2, 1))
        importlib.reload(self.d)
        self.assertEqual(self.scan(), (0, 2))
        self.cache.unlink()
        self.assertEqual(self.scan(), (2, 0))
        self.assertEqual(self.scan(force_hash=True), (2, 0))
        self.assertEqual(self.scan(), (0, 2))
        raw = json.loads(self.cache.read_bytes())
        self.assertEqual(len(raw['files'][self.target.name]), 6)
        self.assertEqual(raw['files'][self.target.name][-1], hashlib.sha256(self.target.read_bytes()).hexdigest())
        self.assertNotIn(str(self.root), self.cache.read_text())
        for name, val in (('format', 0), ('files', {'x': None}), ('generation', []),
                          ('files', {self.target.name: [*raw['files'][self.target.name][:-1], 'f' * 64]})):
            modified = dict(raw)
            modified.pop('checksum')
            modified[name] = val
            modified['checksum'] = self.d._hash(self.d._json(modified).encode())
            self.cache.write_text(json.dumps(modified))
            self.assertEqual(self.scan(), (2, 0))
        self.cache.write_bytes(b'not JSON')
        self.assertEqual(self.scan(), (2, 0))
        self.stamps.write_bytes(b'{')
        self.assertEqual(self.scan(), (2, 0))
        self.assertTrue(self.outcome['first_run'])

    def test_proofs_survive_process_exit(self):
        script = r'''
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
from test_wave5 import DigestTest
case = DigestTest()
try:
    case.setUp()
    case.data = Path(sys.argv[2])
    reads, hits = case.scan()
finally:
    case.doCleanups()
print(reads, hits)
'''
        def fresh():
            args = [sys.executable, '-I', '-B', '-X', 'utf8', '-c', script, instrument.HERE, self.data]
            return subprocess.check_output(args, text=True, timeout=30).strip()

        self.assertEqual(fresh(), '1 0')
        self.assertEqual(fresh(), '0 1')
        stamp = self.target.stat()
        replacement = self.target.with_suffix('.new')
        replacement.write_bytes(b'changed!\n')
        os.utime(replacement, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        os.replace(replacement, self.target)
        self.assertEqual(fresh(), '1 0')
        self.assertEqual(fresh(), '0 1')

    def test_extended_and_superset_require_matching_verified_bytes_and_spec(self):
        self.scan()
        for status in ('extended', 'ko_superset'):
            spec = dict(sha256='a' * 64, total_lines=0 if status == 'extended' else 1, eol='\n', lines={})
            def proofs():
                indexes = self.d.IndexFiles(self.data, self.ns['_MST_INDEX_DIRS'],
                                            self.ns['_index_candidate_names'], self.ns['_has_older_index_file'])
                return self.d.PatchProofs(self.data, indexes)
            verify = self.ns['_patch_one_dat']
            self.ns.update(_verify_dat_lines=lambda *_: True, _verify_ko_superset=lambda *_: True)
            first = proofs()
            self.assertEqual(verify(self.target, spec, first), status)
            self.assertEqual(first.hits, 0)
            self.scan(_verified=first)
            second = proofs()
            self.assertEqual(verify(self.target, spec, second), status)
            self.assertEqual(second.hits, 1)
            self.ns.update(_verify_dat_lines=lambda *_: False)
            self.assertEqual(verify(self.target, dict(spec, sha256='b' * 64), proofs()), 'mismatch')
            self.target.write_bytes(b'01234567\n' if status == 'extended' else b'76543210\n')
            self.assertEqual(verify(self.target, spec, proofs()), 'mismatch')
            self.scan()

    def test_changed_inode_preserved_time_and_older_index(self):
        self.scan()
        before = self.target.stat()
        tmp = self.target.with_suffix('.new')
        tmp.write_bytes(b'changed!\n')
        os.utime(tmp, ns=(before.st_atime_ns, before.st_mtime_ns))
        os.replace(tmp, self.target)
        self.assertEqual(self.scan(), (1, 0))
        self.assertEqual(self.outcome['invalidated'], 1)
        self.assertEqual(self.scan(), (0, 1))
        fast = self.data / 'fastdecode_v1' / (self.target.name + '_dummy.txt')
        fast.parent.mkdir()
        fast.write_bytes(b'old')
        self.index.write_bytes(b'stale')
        os.utime(self.index, (1000000000, 1000000000))
        self.assertEqual(self.scan(), (1, 0))
        self.assertFalse(self.index.exists())
        self.assertFalse(fast.exists())
        self.assertEqual(self.outcome['invalidated'], 1)
        previous = json.loads(self.stamps.read_bytes())
        previous[self.target.name]['sha256'] = 'f' * 64
        self.stamps.write_text(json.dumps(previous))
        self.assertEqual(self.scan(), (1, 0))
        self.assertEqual(self.outcome['invalidated'], 1)

    def test_install_generation_update_restore_and_missing_gate(self):
        self.scan()
        self.assertEqual(self.scan(), (0, 1))
        orig = self.manifest.read_bytes()
        for value in (b'{}', b'null', b'{', orig.replace(b'25', b'26', 1),
                      json.dumps(dict(revision=25, packs=[{}] * 14)).encode()):
            self.manifest.write_bytes(value)
            self.assertEqual(self.scan(), (1, 0))
            self.assertFalse(self.proofs[2])
        self.manifest.write_bytes(orig)
        self.assertEqual(self.scan(), (1, 0))
        for journal in ('install-progress.json', 'pending.json'):
            path = self.manifest.with_name(journal)
            path.write_bytes(b'{}')
            self.assertEqual(self.scan(), (1, 0))
            path.unlink()
        self.native._wave5_current = lambda: False
        self.assertEqual(self.scan(), (1, 0))
        self.native._wave5_current = lambda: True
        other = self.manifest.with_suffix('.new')
        other.write_bytes(orig)
        os.replace(other, self.manifest)
        self.assertEqual(self.scan(), (1, 0))
        self.assertEqual(self.scan(), (0, 1))
        with patch.object(self.d._w3, '_SUPPORTED', False):
            self.assertEqual(self.scan(), (1, 0))

    def test_duplicate_priority_flip_and_deletion_still_read_both(self):
        other = self.data / 'ffbe/mst' / self.target.name
        other.parent.mkdir(parents=True)
        other.write_bytes(b'different')
        os.utime(self.target, (1700000000, 1700000000))
        os.utime(other, (1700000001, 1700000001))
        self.assertEqual(self.scan(), (2, 0))
        self.assertTrue(other.exists())
        self.assertEqual(self.scan(), (0, 2))
        os.utime(self.target, (1700000001, 1700000001))
        self.assertEqual(self.scan(), (3, 1))  # 1 scan + 2 unconditional duplicate reads
        self.assertEqual(self.outcome['invalidated'], 1)
        self.assertFalse(other.exists())
        self.assertNotIn('ffbe/mst/' + other.name, json.loads(self.stamps.read_bytes()))
        self.target.unlink()
        self.scan()
        self.assertEqual(self.outcome['invalidated'], 1)
        self.assertEqual(json.loads(self.cache.read_bytes())['files'], {})

    def test_unstable_read_and_write_failure_are_never_hits(self):
        self.scan()
        self.cache.unlink()
        orig = self.d._identity
        unstable = SimpleNamespace(**{k: getattr(self.target.stat(), k) for k in (
            'st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns', 'st_mode')})
        unstable.st_ino += 10
        real = os.fstat
        def changed(fd):
            info = real(fd)
            return unstable if orig(info) == orig(self.target.stat()) else info
        with patch.object(os, 'fstat', side_effect=changed):
            hashed, hits = self.scan()
            self.assertGreaterEqual(hashed, 1)
            self.assertEqual(hits, 0)
            self.assertFalse(self.cache.exists())
        with patch.object(self.d, 'atomic_text', side_effect=OSError('full')):
            self.assertEqual(self.scan(), (1, 0))
            self.assertFalse(self.proofs[2])
            self.assertEqual(self.scan(), (0, 1))
            self.assertFalse(self.proofs[2])
        self.assertEqual(self.scan(), (0, 1))
        self.assertEqual(self.proofs, (2, 0, 1))
        self.assertEqual(self.scan(), (0, 1))
        before = self.cache.read_bytes()
        with patch.object(os, 'replace', side_effect=OSError('full')):
            with self.assertRaises(OSError):
                self.d.atomic_text(self.cache, 'never installed')
        self.assertEqual(self.cache.read_bytes(), before)
        self.assertFalse(list(self.data.glob('.w5-*')))

    def test_snapshot_matches_original_even_when_directory_changes(self):
        old = self.ns['_has_older_index_file']
        dirs = self.ns['_MST_INDEX_DIRS']
        for parts in dirs:
            folder = self.data.joinpath(*parts)
            folder.mkdir(parents=True, exist_ok=True)
            index = folder / self.index.name
            index.write_bytes(b'index')
            os.utime(index, (1000000000, 1000000000))
            snapshot = self.d.IndexFiles(self.data, dirs, self.ns['_index_candidate_names'], old)
            for when in (1, self.target.stat().st_mtime_ns):
                args = self.token, self.target.name, when
                self.assertEqual(snapshot.older(*args), old(self.data, *args))
            index.unlink()
            self.assertEqual(snapshot.older(*args), old(self.data, *args))

    def test_patch_failure_not_forged_and_independent_exact_file_reused(self):
        for kind in ('names', 'skills'):
            (self.engine / f'jp_monster_{kind}_ko.json').write_text('{}')
        bad = self.data / 'Ver1_bad.dat'
        bad.write_bytes(b'\xff')
        spec = dict(sha256=hashlib.sha256(self.target.read_bytes()).hexdigest(), total_lines=1,
                    eol='\n', lines={})
        patchfile = self.engine / 'jp_mst_ko_patch.json'
        patchfile.write_text(json.dumps(dict(version='sample', files={self.target.name: spec, bad.name: spec})))
        state = self.data / 'exvius/slot/save.json'
        state.parent.mkdir(parents=True)
        server = SimpleNamespace(st=SimpleNamespace(STATE_FILE=str(state)), reply_pipeline=lambda *_: {})
        stamp = state.parent.parent / 'mst_ko_patch.stamp'
        self.ns.update(install_mst_cdn_fallback=lambda _: True, prune_removed_dungeons=lambda _: None)
        dummy = SimpleNamespace(apply_to_server=lambda _: True, apply_story_ko_patch=lambda _: True)
        self.enterContext(patch.dict(sys.modules, {'jp_area_names': dummy, 'jp_story_patch': dummy}))
        def install():
            self.ns['_INSTALLED'] = False
            self.records.clear()
            self.ns['install'](server)
            return {tag: (a, b, c) for tag, a, b, c in self.records}
        first = install()
        self.assertIn('w5_stamp_absent', first)
        self.assertEqual(first['w5_patch'], (2, 1, 1))
        self.assertIn('w5_stamp_incomplete', first)
        self.assertFalse(stamp.exists())
        self.assertEqual(first['scan_end'][0], 2)
        self.assertEqual(install()['w5_patch_types'], (0, 0, 1))
        for reason, text in (('format', 'bad'), ('version', 'old|0123456789abcdef'),
                             ('old_repair', 'sample:ios_mst'), ('signature', 'sample:ios_mst_idx3|0000000000000000')):
            stamp.write_text(text)
            self.assertIn('w5_stamp_' + reason, install())
            self.assertEqual(stamp.read_text(), text)
        bad.unlink()
        with patch.object(self.d, 'atomic_text', side_effect=OSError('full')):
            self.assertIn('w5_stamp_write_failed', install())
        self.assertIn('w5_stamp_written', install())
        self.assertIn('w5_stamp_hit', install())
        self.assertTrue(stamp.is_file())


    def test_links_and_unstable_proof_do_not_promote(self):
        self.scan()
        if os.name != 'nt':
            real = self.data / 'alternate'
            self.target.rename(real)
            self.target.symlink_to(real)
            self.assertEqual(self.scan(), (1, 0))
            self.assertEqual(self.scan(), (1, 0))
            self.assertNotIn(self.target.name, json.loads(self.cache.read_bytes())['files'])
            self.target.unlink()
            real.rename(self.target)
        self.scan()
        old = self.stamps.read_bytes()
        cache = self.d.Store(self.data)
        self.stamps.write_bytes(old + b' ')
        self.assertIsNone(cache.lookup(self.target.name, self.target, self.d.identity(self.target)))
        self.assertEqual(self.scan(), (1, 0))


class StaticTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('clang'), 'requires clang with libc++')
    def test_native_cancel_preserves_data_until_updater_invalidation(self):
        # Use the production atomics and entry points on both OSes. The Mac
        # arm64 fixture separately exercises drop() with an actual queue.
        source_mm = (instrument.HERE / 'ios_wave5.mm').read_text(encoding='utf-8')
        state = source_mm[source_mm.index('std::atomic<bool> data_current'):
                          source_mm.index('std::atomic<uintptr_t> image')]
        gates = source_mm[source_mm.index('extern "C" void w5_current('):
                          source_mm.index('extern "C" void w5_frame(')]
        code = r'''
#include <atomic>
#include <cassert>
#include "ios_wave5.h"
static unsigned dropped;
static void drop() { ++dropped; }
''' + state + gates + r'''
int main(int argc, char **) {
    assert(!w5_is_current());
    w5_current();
    assert(w5_is_current() && prefetch_gate.load() == 1);
    requested.store(true);
    if (argc == 1) {
        w5_cancel();
        assert(w5_is_current() && !requested.load() && dropped == 1);
        assert(prefetch_gate.load() == 2);
        w5_current();
        assert(w5_is_current() && prefetch_gate.load() == 2);
    }
    w5_data_invalidate();
    assert(!w5_is_current() && prefetch_gate.load() == 2 && !requested.load());
    assert(dropped == (argc == 1 ? 2U : 1U));
    w5_current();
    assert(w5_is_current() && prefetch_gate.load() == 2);
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'gates'
            linker = ['-static'] if os.name == 'nt' else []
            subprocess.run(['clang', '--driver-mode=g++', '-std=c++17', '-stdlib=libc++', *linker,
                            '-Wall', '-Werror', '-I', instrument.HERE, '-x', 'c++', '-', '-o', exe],
                           input=code, text=True, check=True)
            for args in ([], ['direct']):
                subprocess.run([exe, *args], check=True, timeout=20)

    @unittest.skipUnless(os.getenv('W1_MACHO'), 'W1_MACHO not set')
    def test_line_gate_in_267_writable_padding_and_short_branch(self):
        raw = Path(os.environ['W1_MACHO']).read_bytes()
        master267.check_image(raw)
        pos = 32
        for _ in range(struct.unpack_from('<I', raw, 16)[0]):
            cmd, size = struct.unpack_from('<II', raw, pos)
            if cmd == 25 and raw[pos + 8:pos + 24].rstrip(b'\0') == b'__DATA':
                vm, span, _, stored, _, perms, count = struct.unpack_from('<QQQQIII', raw, pos + 24)
                end = max(sum(struct.unpack_from('<QQ', raw, pos + 72 + i * 80 + 32)) for i in range(count))
                break
            pos += size
        else:
            self.fail('no __DATA')
        flag = master267.BASE + sites.LINE_FLAG
        self.assertEqual(perms, 3)  # RW, never executable
        self.assertLessEqual(max(end, vm + stored), flag - 8)
        self.assertEqual(flag - 8, master267.BASE + 0x15f6a60)  # original dispatcher
        self.assertLessEqual(flag + 4, vm + span)
        self.assertEqual(flag % 4, 0)
        self.assertIn(f'W5_LINE_FLAG_RVA = {sites.LINE_FLAG:#x}',
                      (instrument.HERE / 'ios_wave5.h').read_text(encoding='utf-8'))
        slot = sites.SLOTS + 6 * sites.STRIDE
        stub = sites.stub(6)
        self.assertEqual(len(stub), sites.STRIDE)
        words = struct.unpack('<16I', stub)
        self.assertEqual(words[0] & 0x9f00001f, 0x10000010)
        self.assertEqual(words[1:3], (0x88dffe10, 0x340001b0))
        imm = ((words[0] >> 5 & 0x7ffff) << 2) | (words[0] >> 29 & 3)
        for slide in (0, 0x1000, 0x4000, 0x12340000, 0x7fff0000):
            pc = master267.BASE + slide + slot
            self.assertEqual(pc + ((imm ^ 0x100000) - 0x100000), flag + slide)
            self.assertEqual(pc + 8 + 4 * (words[2] >> 5 & 0x7ffff), pc + 60)
            self.assertEqual(words[15], master267.branch(pc + 60, master267.BASE + slide + 0x1da4ec))
        for invalid in (sites.LINE_FLAG + 1, slot + (1 << 20), slot - (1 << 20) - 4):
            with patch.object(sites, 'LINE_FLAG', invalid), self.assertRaises(ValueError):
                sites.stub(6)

    @unittest.skipUnless(os.getenv('W1_MACHO'), 'W1_MACHO not set')
    def test_full_static_delta_and_common_getters(self):
        m = master267
        p = Path(os.environ['W1_MACHO'])
        original = p.read_bytes()
        patched = sites.patched_image(original)
        self.assertEqual(hashlib.sha256(patched).hexdigest(),
                         'd9461ce586165aaec51a325977d48a2870cfc757533543737349c4b0fd58621f')
        self.assertEqual(len(sites.ALL), 44)
        self.assertEqual(len({item[0] for item in sites.ALL}), 44)
        restored = bytearray(patched)
        for i, (pc, _, kind, _) in enumerate(sites.ALL):
            start = sites.SLOTS + sites.STRIDE * i
            offset = m.CAVE_FILE + start - m.CAVE
            stub = sites.stub(i)
            self.assertEqual(patched[offset:offset + len(stub)], stub)
            word = struct.unpack_from('<I', patched, pc)[0]
            self.assertEqual(word >> 26, 0x25 if sites.link(kind) else 5)
            self.assertEqual(pc + 4 * (word & 0x3ffffff), start)
            restored[offset:offset + len(stub)] = bytes(len(stub))
            restored[pc:pc + 4] = original[pc:pc + 4]
        baseline = bytearray(m.patched_image(original, include_line=False))
        sites.tune_logos(baseline)
        self.assertEqual(restored, baseline)
        with self.assertRaises(ValueError):
            sites.patched_image(patched)

        def pointer(pc):
            return struct.unpack_from('<Q', original, pc)[0] - m.BASE

        tables = [v for v in m.table_names(p) if pointer(v + 0x10) == 0x1d5720]
        self.assertEqual(len(tables), 123)
        for v in tables:
            self.assertEqual((pointer(v + 0x28), pointer(v + 0x88)), (0x75a440, 0x1dc80))
            for offset in (0x30, 0x38, 0x40):
                fn = pointer(v + offset)
                a, b, c = struct.unpack_from('<III', original, fn)
                self.assertEqual((a & 0x9f00001f, b & 0xffc003ff, c),
                                 (0x90000000, 0x91000000, 0xd65f03c0))
                pages = (a >> 5 & 0x7ffff) * 4 + (a >> 29 & 3)
                ptr = (fn & ~4095) + ((pages ^ 0x100000) - 0x100000) * 4096 + (b >> 10 & 4095)
                self.assertTrue(0x10a1c30 <= ptr < 0x1163970)
                self.assertTrue(b'\0' in original[ptr:min(ptr + 96, 0x1163970)])

    @unittest.skipUnless(os.getenv('W1_FIXTURE'), 'W1_FIXTURE not set')
    def test_generation_guards_and_timing_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in instrument.PINS | instrument.W5_PINS:
                folder = 'engine_app' if name.endswith('.py') else 'src'
                (root / folder).mkdir(exist_ok=True)
                shutil.copyfile(Path(os.environ['W1_FIXTURE']) / folder / name, root / folder / name)
            instrument.prepare(root / 'src', root / 'engine_app', wave5=True)
            for name in ('ios_wave5.mm', 'ios_wave5.h', 'ios_wave5_queue.hpp'):
                self.assertEqual((root / 'src' / name).read_bytes(), (instrument.HERE / name).read_bytes())
            for name in ('_ios_wave5.py', '_ios_wave5_digest.py'):
                self.assertTrue((root / 'engine_app' / name).is_file())
            for name in ('jp_title_menu.c', 'ios_account_manager.m',
                         'ios_runtime.m', 'jp_ui_override_art.c'):
                ui = (root / 'src' / name).read_text(encoding='utf-8')
                self.assertIn('w5_cancel();', ui)
                self.assertNotIn('w5_data_invalidate();', ui)
            src = (root / 'src/ios_updater.m').read_text(encoding='utf-8')
            self.assertNotIn('w5_cancel();', src)
            self.assertIn('if (needUpdate || packs.count != 14) w5_data_invalidate();', src)
            self.assertIn('if (curRev != 25 || manRev != 25 || mustFinish) w5_data_invalidate();', src)
            self.assertEqual(src.count('w5_data_invalidate();'), 7)
            self.assertIn('packs.count == 14) { w4_current(); w5_current(); }', src)
            data = (root / 'engine_app/jp_battle_source.py')
            data.write_bytes(b'not 267')
            with self.assertRaises(ValueError):
                instrument.prepare(root / 'src', root / 'engine_app', wave5=True)

    @unittest.skipUnless(shutil.which('clang'), 'requires clang with libc++')
    def test_multithreaded_budget_and_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'queue'
            linker = ['-static'] if os.name == 'nt' else []
            subprocess.run(['clang', '--driver-mode=g++', '-std=c++17', '-stdlib=libc++', '-O2',
                            '-Wall', '-Wextra', '-Werror', *linker, instrument.HERE / 'test_wave5_native.cpp',
                            '-o', exe], check=True)
            subprocess.run([exe, '200'], check=True, timeout=90)
