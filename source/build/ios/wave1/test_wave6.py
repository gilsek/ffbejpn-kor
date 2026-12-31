"""Wave 6 runs only on local, pinned fixtures. No network or device dependency."""
import ast
from contextlib import redirect_stdout
import hashlib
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
from unittest.mock import patch

import instrument
import master267
import test_wave5
from test_wave5 import extract
from test_wave5_report import summarize
import verify_wave6_native
import wave5_sites
import wave6_sites

FIXTURE = Path(os.environ.get('W1_FIXTURE', '.'))
MACHO = os.environ.get('W1_MACHO')
HERE = Path(__file__).resolve().parent


def source(name, wave6=True):
    folder = 'engine_app' if name.endswith('.py') else 'src'
    text = (FIXTURE / folder / name).read_text(encoding='utf-8')
    pins = instrument.PINS | instrument.W5_PINS | instrument.w6.PINS
    if name in pins and hashlib.sha256(text.encode()).hexdigest() != pins[name]:
        raise ValueError('Unexpected 267 fixture')
    return instrument.instrument(name, text, wave6=True) if wave6 else text


class Binary(unittest.TestCase):
    @unittest.skipUnless(shutil.which('clang'), 'requires clang with libc++')
    def test_native_state_machine_and_frames(self):
        verify_wave6_native.run()

    @unittest.skipUnless(MACHO, 'W1_MACHO not set')
    def test_factory_ownership_and_mission_getter(self):
        data = Path(MACHO).read_bytes()
        def u(pc):
            return struct.unpack_from('<I', data, pc)[0]
        def addr(pc):
            return struct.unpack_from('<Q', data, pc)[0] - master267.BASE
        def dest(pc):
            offset = u(pc) & 0x3ffffff
            return pc + 4 * (offset - (1 << 26) if offset & (1 << 25) else offset)
        tables = master267.table_names(MACHO)
        factories = [addr(v + 0xb8) for v in tables if addr(v + 16) == 0x1d5720]
        self.assertEqual(len(set(factories)), 123)
        for fn in factories:
            if u(fn) >> 26 == 5:
                fn = dest(fn)
            body = range(fn, fn + 0x58, 4)
            ret = next(pc for pc in body if u(pc) == 0xd65f03c0)
            calls = [dest(pc) for pc in body if pc < ret and u(pc) >> 26 == 37]
            self.assertIn(calls[0], (0xf45f6c, 0xf45f78))
            self.assertNotIn(0xd537e8, calls)
        self.assertEqual(dest(0x218560), 0xd537e8)
        getter = addr(0x1295e08 + 0x38)
        pages = ((u(getter) >> 5) & 0x7ffff) * 4 + ((u(getter) >> 29) & 3)
        self.assertEqual((getter & ~4095) + pages * 4096 + ((u(getter + 4) >> 10) & 4095), 0x10c272e)
        self.assertEqual(data.index(0, 0x10c272e) - 0x10c272e, 8)

    @unittest.skipUnless(MACHO, 'W1_MACHO not set')
    def test_sites_only_touch_verified_words_and_empty_cave(self):
        raw = Path(MACHO).read_bytes()
        expected = bytearray(wave5_sites.patched_image(raw))
        patched = wave6_sites.patched_image(raw)
        self.assertEqual(len({row[0] for row in wave6_sites.SITES}), len(wave6_sites.SITES))
        for i, (pc, word, kind, _, _) in enumerate(wave6_sites.SITES):
            slot = wave6_sites.SLOTS + i * wave6_sites.STRIDE
            off = master267.CAVE_FILE + slot - master267.CAVE
            body = wave6_sites.stub(i)
            self.assertEqual(struct.unpack_from('<I', expected, pc)[0], word)
            self.assertEqual(expected[off:off + len(body)], bytes(len(body)))
            expected[off:off + len(body)] = body
            struct.pack_into('<I', expected, pc, master267.branch(pc, slot, wave6_sites.link(kind)))
        self.assertTrue(patched == expected)
        self.assertIn((0x888d34, 0x97e63d0e, 'step', 0x21816c, 0x888d20), wave6_sites.SITES)
        for point in (0x889cd0, 0x888064, 0x887b50, 0x66b9d4, 0x3f338c, 0xe0798, 0xe089c):
            self.assertIn(point, [row[0] for row in wave6_sites.SITES])
        bad = bytearray(raw)
        bad[0x888d34] ^= 1
        with self.assertRaises(ValueError):
            wave6_sites.patched_image(bytes(bad))

    @unittest.skipUnless(MACHO, 'W1_MACHO not set')
    def test_all_163_table_layouts_and_path_thunks(self):
        data = Path(MACHO).read_bytes()
        def addr(at):
            return struct.unpack_from('<Q', data, at)[0] - master267.BASE
        tables = master267.table_names(MACHO)
        self.assertEqual(len(tables), 163)
        self.assertEqual(sum(addr(v + 16) == 0x1d5720 for v in tables), 123)
        legacy = [addr(v + 0x50) for v in tables if addr(v + 16) == 0x75a1c0]
        self.assertEqual((len(legacy), legacy.count(0x75a448)), (40, 7))
        for target in legacy:
            if target == 0x75a448:
                continue
            self.assertEqual(struct.unpack_from('<12I', data, target),
                             (0xa9be4ff4, 0xa9017bfd, 0x910043fd, 0xaa0103f3, 0xaa0003f4, 0x91004000,
                              master267.branch(target + 24, 0xf45bdc, True), 0xaa1403e0, 0xaa1303e1,
                              0xa9417bfd, 0xa8c24ff4, master267.branch(target + 44, 0x75a448)))


@unittest.skipUnless(MACHO, 'W1_MACHO not set')
class Reload267(unittest.TestCase):
    """Pin the original calls that make a live-scene synchronous retry safe."""
    @classmethod
    def setUpClass(cls):
        cls.data = Path(MACHO).read_bytes()
        cls.tables = master267.table_names(MACHO)

    def word(self, pc):
        return struct.unpack_from('<I', self.data, pc)[0]

    def pointer(self, at):
        return struct.unpack_from('<Q', self.data, at)[0] - master267.BASE

    def target(self, pc):
        word = self.word(pc)
        self.assertIn(word >> 26, (5, 37))  # B or BL
        return pc + 4 * ((word & 0x1ffffff) - (word & 0x2000000))

    def follow(self, pc):
        return self.target(pc) if self.word(pc) >> 26 == 5 else pc

    def test_original_retry_and_shared_scene_update(self):
        self.assertEqual(self.target(0x888d30), 0x216f1c)  # fetch current singleton
        self.assertEqual(self.target(0x888d34), 0x21816c)
        self.assertEqual(self.word(0x888d38), 0x35ffff00)  # cbnz w0,888d18
        self.assertEqual(struct.unpack_from('<II', self.data, 0x888d18), (0x52800148, 0xb904de68))
        self.assertEqual(self.word(0x1ae58), 0xf9436908)  # receiver vtable +0x6d0
        for vt in (0x13e1498, 0x1306340, 0x13ab238, 0x1235f60, 0x1406218, 0x12f29e8):
            self.assertEqual(self.pointer(vt + 0x6d0), 0xe0788)
            self.assertEqual(self.pointer(vt + 0x760) == 0x8880bc, vt == 0x13e1498)
        self.assertEqual(self.word(0xe0794), 0xaa0003f3)  # x19 = this
        self.assertEqual(struct.unpack_from('<III', self.data, 0xe0890),
                         (0xf943b108, 0xaa1303e0, 0xd63f0100))  # +0x760(this)
        self.assertEqual(self.target(0x888194), 0x888cc4)
        self.assertEqual(self.target(0xe08a8), 0x391584)

    def response_vtable(self, table):
        factory = self.follow(self.pointer(table + 0xb8))
        calls = [self.target(pc) for pc in range(factory, factory + 0x2c, 4)
                 if self.word(pc) >> 26 == 37]
        ctor = self.follow(calls[1])
        if ctor == 0x3b8250:  # F_UNIT_MST inlines the derived constructor
            self.assertEqual(factory, 0x166bcc)
            self.assertEqual(struct.unpack_from('<II', self.data, 0x166bf0), (0x91004108, 0xf9000268))
            return 0x13349d8
        pc = next(k for k in range(ctor, ctor + 0x20, 4) if self.word(k) & 0x9f00001f == 0x90000008)
        self.assertEqual(self.word(pc + 4) & 0xffc003ff, 0x91000108)
        self.assertEqual(self.word(pc + 8), 0xf9000008)
        pages = ((self.word(pc) >> 5) & 0x7ffff) * 4 + ((self.word(pc) >> 29) & 3)
        return (pc & ~4095) + pages * 4096 + ((self.word(pc + 4) >> 10) & 4095)

    def test_common_reload_clears_collections_or_overwrites_scalars(self):
        self.assertEqual(self.target(0x1d57a8), 0x218530)
        self.assertEqual(self.target(0x2185c0), 0x1d9d8c)
        self.assertEqual(struct.unpack_from('<II', self.data, 0x1d9db4), (0xf9401108, 0xd63f0100))
        self.assertEqual(self.word(0x3b8268), 0xb900241f)  # fresh response +0x24 = 0
        self.assertEqual(self.word(0x3b3c94), 0x52800001)  # alternate ctor parameter = 0
        self.assertEqual(self.target(0x3c9e04), 0x3b8250)
        # Wrappers which forward to dictionary/array clear or free a private tree.
        delegated = {0x116dfc: 0x116e00, 0x23c67c: 0x23c680, 0x76d7c8: 0x76d7cc,
                     0x71eec4: 0x71eed8, 0xa09a14: 0xa09a24, 0x73113c: 0x73115c}
        clears = {0xcb81b0, 0xd62864, 0xa04f8}
        count = conditional = 0
        for vt, name in self.tables.items():
            if self.pointer(vt + 0x10) != 0x1d5720:
                continue
            response = self.response_vtable(vt)
            init = self.pointer(response + 0x20)
            if init == 0x1da40c:  # no collection, eight 32-bit field setters
                self.assertEqual((name, self.pointer(response + 0x18)), ('F_RB_DEFINE_MST', 0x37ba4c))
                for i in range(8):
                    setter = self.target(0x37bb4c + 28 * i)
                    self.assertEqual(self.word(setter + 20), 0xb9003909 + (i << 10))
                continue
            if self.word(init + 8) == 0xb9402408:
                self.assertEqual(self.word(init + 12), 0x34000068)  # cbz w8,init+24
                init += 24
                conditional += 1
            tail = next(k for k in range(init, init + 64, 4) if self.word(k) >> 26 == 5)
            calls = {self.target(pc) for pc in range(init, tail + 4, 4) if self.word(pc) >> 26 in (5, 37)}
            self.assertTrue(clears.intersection(self.target(delegated[k]) if k in delegated else k
                                                for k in calls), name)
            count += 1
        self.assertEqual((count, conditional), (122, 83))

    def test_legacy_reload_clears_before_both_cache_and_rows(self):
        for pc in (0x75a834, 0x75a4bc):
            self.assertEqual((self.word(pc), self.word(pc + 8)), (0xf9403108, 0xd63f0100))
        indexed, direct = 0, []
        for vt in self.tables:
            if self.pointer(vt + 0x10) != 0x75a1c0:
                continue
            init = self.pointer(vt + 0x60)
            if self.pointer(vt + 0x50) == 0x75a448:
                direct.append(self.target(init if self.word(init) >> 26 == 5 else init + 4))
                continue
            # A nonempty +0x28 index is cleared through +0xb8, then replaced.
            self.assertEqual(struct.unpack_from('<7I', self.data, init),
                             (0xf9401408, 0xb9401108, 0x34000088, 0xf9400008, 0xf9405d01, 0xd61f0020, 0xd65f03c0))
            reset = self.follow(self.pointer(vt + 0xb8))
            if self.word(reset + 16) >> 26 == 37:
                reset = self.target(reset + 16)
            self.assertEqual([self.target(reset + n) for n in (32, 40, 52)], [0x23e2c, 0xf45f3c, 0xf45f6c])
            self.assertEqual([self.word(reset + n) for n in (16, 44, 72)], [0xf9401414, 0xf900167f, 0xf9001660])
            indexed += 1
        self.assertEqual(indexed, 33)
        self.assertCountEqual(direct, [0xcb81b0] * 3 + [0xd62864, 0xcab34, 0x62b5d4, 0x7fba00])
        self.assertEqual(self.word(0xcabb0), 0xa901fe7f)  # clear switch map
        self.assertEqual([self.target(pc) for pc in (0x62b5f0, 0x7fba10)], [0xcb81b0] * 2)


class Runtime(unittest.TestCase):
    def setUp(self):
        self.req, self.clock, self.events = 8, 0, []
        self.w1 = SimpleNamespace(mark=lambda tag, *v: self.events.append((tag, *map(int, v))),
                                  now=lambda: self.clock)
        self.mission = 'mission'
        native = SimpleNamespace(_wave6_request=lambda: self.req, _wave6_mission=lambda name: name == self.mission)
        scope = {}
        with patch.dict(sys.modules, {'_exv_cc': native, '_ios_wave1': self.w1}):
            exec((HERE / '_ios_wave6.py').read_text(encoding='utf-8'), scope)
        self.w6 = SimpleNamespace(**scope)

    def report(self):
        return summarize([(0, 'wave6'), *((self.req, *e) for e in self.events)])['wave6']


class Wrappers(Runtime):
    def test_request_filter_nonoverlap_repeated_calls_and_exception(self):
        @self.w6.wrapper(2)
        def inner():
            self.clock += 999
            self.w6.returned()
            self.clock += 5

        @self.w6.wrapper(0)
        def outer(fail=False):
            inner()
            self.clock += 17
            if fail:
                raise ValueError
            return 42

        @self.w6.request
        def dispatch(fail=False):
            outer()
            return outer(fail)

        for self.req in (0, 6, 7, 8, 9, 10):
            self.events.clear()
            self.assertEqual(dispatch(), 42)
            wanted = [('w6_wrap', 0, 2, 34), ('w6_wrap', 2, 2, 10)] if 7 <= self.req <= 9 else []
            self.assertEqual(self.events, wanted)
            with self.assertRaises(ValueError):
                dispatch(True)
            outer()
            self.assertEqual(self.events, wanted * 2)

    def test_nested_request_restores_outer_scope(self):
        @self.w6.wrapper(0)
        def consume(dt):
            self.w6.returned()
            self.clock += dt

        @self.w6.request
        def inner():
            consume(2)

        @self.w6.request
        def outer():
            consume(3)
            inner()
            consume(4)

        outer()
        self.assertEqual(self.events, [('w6_wrap', 0, 1, 2), ('w6_wrap', 0, 2, 7)])

    def test_aggregate_deletions_and_copies_without_identifiers(self):
        rows = {}
        self.w6.deletion(rows, 4, 'mission', (2, 0))
        self.w6.deletion(rows, 4, 'mission', (0, 1))
        self.w6.deletion(rows, 4, 'other', (1, 0))
        self.w6.deletions(rows)
        self.w6.mismatch(10, 5, True, {0: (6, 3), 2: (5, 7)}, 'mismatch', False, True)
        self.w6.mismatch(11, 5, False, {}, 'ok', True, False)
        self.assertTrue(all(isinstance(v, int) for e in self.events for v in e[1:]))
        detail = self.report()
        ordinary, special = detail['index_deletions']
        self.assertFalse(ordinary['mission'])
        self.assertEqual(special, dict(source='python', mission=True, calls=2, removed=2,
                                       failed=1, reason='older'))
        ios, ko = detail['patch_failures']
        self.assertEqual((ios['copy'], ios['reason'], ios['actual_rows']), ('ios', 'extended_validation', 7))
        self.assertEqual((ko['copy'], ko['reason'], ko['actual_rows']), ('ko', 'copy_sync', None))


@unittest.skipUnless(os.getenv('W1_FIXTURE'), 'W1_FIXTURE not set')
class Pinned(Runtime):
    def test_actual_index_removal_preserves_older_changed_and_missing_decisions(self):
        # Reuse Wave 5's real manifest, lock and proof implementation in an
        # isolated temporary directory, with the Wave 6 verifier installed.
        fixture = test_wave5.DigestTest('runTest')
        with patch.object(test_wave5, 'source', source), patch.dict(sys.modules, {'_ios_wave6': self.w6}):
            self.addCleanup(fixture.doCleanups)
            fixture.setUp()
            self.mission = fixture.token
            fixture.scan()
            self.events.clear()
            fixture.index.write_bytes(b'old')
            os.utime(fixture.index, (1000000000, 1000000000))
            fixture.scan()
            self.assertFalse(fixture.index.exists())
            self.assertEqual(self.events, [('w6_unlink', 104, 1, 1)])
            self.events.clear()
            fixture.target.write_bytes(b'new bytes\n')
            fixture.index.write_bytes(b'current')
            fixture.scan()
            self.assertFalse(fixture.index.exists())
            self.assertEqual(self.events, [('w6_unlink', 103, 1, 1)])
            self.events.clear()
            fixture.target.unlink()
            fixture.index.write_bytes(b'orphan')
            fixture.scan()
            self.assertFalse(fixture.index.exists())
            self.assertEqual(self.events, [('w6_unlink', 106, 1, 1)])

    def test_stage_pins_fail_closed_before_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in instrument.PINS | instrument.W5_PINS | instrument.w6.PINS:
                folder = 'engine_app' if name.endswith('.py') else 'src'
                (root / folder).mkdir(exist_ok=True)
                shutil.copyfile(FIXTURE / folder / name, root / folder / name)
            engine, native = root / 'engine_app', root / 'src'
            last = engine / 'jp_seal_room.py'
            original = last.read_bytes()
            last.write_bytes(original + b'\n')
            with self.assertRaises(ValueError):
                instrument.prepare(native, engine, wave6=True)
            self.assertEqual((native / 'core.c').read_bytes(), (FIXTURE / 'src' / 'core.c').read_bytes())
            self.assertFalse((engine / '_ios_wave6.py').exists())
            last.write_bytes(original)
            instrument.prepare(native, engine, wave6=True)
            for name in ('ios_wave6.cpp', 'ios_wave6.h', 'ios_wave6_metrics.hpp'):
                self.assertEqual((native / name).read_bytes(), (HERE / name).read_bytes())
            for i, (name, _, _) in enumerate(instrument.w6.WRAPPERS):
                self.assertEqual((engine / name).read_text(encoding='utf-8').count(f'@_w6.wrapper({i})'), 1)
            self.assertIn('@_w6.request', (engine / 'local_game.py').read_text(encoding='utf-8'))
            pipeline = (engine / 'ffbe_pipeline.py').read_text(encoding='utf-8')
            self.assertLess(pipeline.index('_w5.pipeline('), pipeline.index('_w6.returned()'))
            self.assertIn('w6_exit(', (native / 'jp_ui_override_art.c').read_text(encoding='utf-8'))
            core = (native / 'core.c').read_text(encoding='utf-8')
            self.assertIn('w6_manager_event(', core)
            self.assertNotIn('w1_configure_startup', core)
            with self.assertRaises(ValueError):
                instrument.instrument('core.c', source('core.c', False), wave6=True, fast_startup=True)

    def test_credit_is_local_and_preserves_actual_groups_and_item_repairs(self):
        # The original production groups, currency filter and item projections
        # run against a minimal player. All fixture response keys stay in memory.
        methods = extract(source('player_state.py', False), {'BAG_ITEM_TYPE': 20},
                          'groups', 'currency_groups', '_items', 'item_rows', 'important_item_rows')

        class Player:
            def __init__(self):
                self.data = {'party': {'active_deck': 1}}
                self.currencies = dict(lapis_free=10, lapis_paid=3)
                self.calls = self.saves = self.regular = self.important = 0
            def currency_groups(self):
                self.calls += 1
                return methods['currency_groups'](self)
            def item_rows(self):
                self.regular += 1
                return methods['item_rows'](self)
            def important_item_rows(self):
                self.important += 1
                return methods['important_item_rows'](self)
            def _unit_rows(self):
                self.data.setdefault('repaired', True)
                return [{'unit': 1}]
            def _team_row(self):
                return {'gil': 12}
            def equip_item_rows(self):
                return [{'equip': 1}]
            def materia_rows(self):
                return [{'materia': 1}]
            def vision_card_rows(self):
                return [{'vision': 1}]
            def __getattr__(self, name):
                if name.endswith('_rows'):
                    return lambda: []
                raise AttributeError(name)

        for name in ('groups', '_items'):
            setattr(Player, name, methods[name])

        def make(wave6):
            player = Player()
            def ensure(server, save):
                self.assertFalse(save)
                if not server.get('blocked'):
                    player.currencies['lapis_free'] += 11
                    player.data.setdefault('inventory', {})['items'] = [
                        dict(item_id=i, item_type=k, count=player.currencies['lapis_free'])
                        for i, k in enumerate((20, 23))]
                return server
            def save(server, current):
                self.assertIs(player, current)
                current.saves += 1
            text = source('jp_login_bonus.py', wave6)
            scope = {n.id: n.id for n in ast.walk(ast.parse(text))
                     if isinstance(n, ast.Name) and n.id.isupper()}
            scope.update(CURRENCY_KINDS={1, 2}, _player=lambda: player, _ensure_day=ensure,
                         _save=save, _log=lambda *a: None, _assign_sp_banners=lambda slots: ['banner'])
            extract(text, scope, '_credit_groups', '_serve_login')
            return player, scope

        old, before = make(False)
        new, after = make(True)
        previous = None
        for kinds in ({1, 10, 20, 21, 22, 23, 27}, {23}, {1}, {20}, set(), None):
            info = dict(week_due=True, week_day=3, crossed=[1], ymd=20260101, total=42, bits='a',
                        credited=kinds, changed=True, sp_due=True, blocked=kinds is None,
                        sp_slots=[dict(id=3, start_ymd=1, end_ymd=9, day_ymds=[2], day=1, max_days=9)])
            before_calls, after_calls = old.calls, new.calls
            a, b = (env['_serve_login'](info, {'SP_GROUP': 'stale'}, 'LOGIN_REQUEST')
                    for env in (before, after))
            self.assertTrue(json.dumps(a) == json.dumps(b))
            self.assertEqual((old.data, old.currencies, old.saves), (new.data, new.currencies, new.saves))
            self.assertEqual(new.calls - after_calls, int(kinds is not None))
            self.assertEqual(old.calls - before_calls, 0 if kinds is None else 1 + bool(kinds & {1, 2, 23}))
            self.assertEqual(old.regular - old.calls, new.regular - new.calls)
            self.assertEqual(old.important - old.calls, new.important - new.calls)
            self.assertTrue(previous != b)
            previous = b
        self.assertEqual((new.calls, new.saves, new.regular, new.important), (5, 5, 12, 10))
        self.assertEqual(after['_credit_groups'](new, {23}, {}), {})
        self.assertEqual(new.calls, 5)
        after['_credit_groups'](new, {23})
        self.assertEqual(new.calls, 6)

    def test_13_failed_specs_only_emit_ordinal_counts_and_reasons(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = root / 'bundle'
            bundle.mkdir()
            game = root / 'game'
            game.mkdir()
            files = {}
            validators = {}
            for i in range(1, 15):
                name = f'anon{i:02}.dat'
                files[name] = dict(sha256='0' * 64, total_lines=2)
                if i == 14:  # absent and never counted as a failed present file
                    continue
                (root / name).write_bytes(b'a\n' if i == 13 else b'a\nb\nc\n')
                if i >= 10:
                    validators[name] = True
            (bundle / 'jp_mst_ko_patch.json').write_text(json.dumps(dict(version='one', files=files)))
            digest = SimpleNamespace(PatchProofs=type('Proof', (), {}), stamp_reason=lambda *a: 'miss',
                                     patch_read=lambda p: (p.read_bytes(), None, 'x'))
            scope = dict(Path=Path, json=json, hashlib=hashlib, __file__=str(bundle / 'jp_korean.py'),
                         _w1=self.w1, _w5d=digest, _w6=self.w6, _DAT_KEYS=validators,
                         _extract_token=lambda x: x, _verify_dat_lines=lambda *a: False,
                         _files_sig=lambda *a: 'sig')
            extract(source('jp_korean.py'), scope, '_patch_one_dat', 'apply_mst_ko_patch')
            with redirect_stdout(io.StringIO()):
                scope['apply_mst_ko_patch'](SimpleNamespace(st=SimpleNamespace(STATE_FILE=game / 'save' / 'state')))
            self.assertFalse((game / 'mst_ko_patch.stamp').exists())
            self.assertIn(('w5_patch', 13, 0, 13), self.events)
            self.assertEqual(sum(e[0].startswith('w6_') for e in self.events), 26)
            self.assertTrue(all(isinstance(v, int) for e in self.events for v in e[1:]))
            failures = self.report()['patch_failures']
            self.assertEqual([e['ordinal'] for e in failures], list(range(1, 14)))
            self.assertEqual([e['actual_rows'] for e in failures], [3]*12 + [1])
            self.assertEqual([e['expected_rows'] for e in failures], [2]*13)
            self.assertEqual([e['validator'] for e in failures], [False]*9 + [True]*4)
            self.assertEqual([e['code'] for e in failures], [4]*9 + [5]*3 + [6])

    def test_patch_validator_short_circuit_and_failure_codes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'sample.dat'
            path.write_bytes(b'x\n')
            digest = SimpleNamespace(PatchProofs=type('Proof', (), {}),
                                     patch_read=lambda p: (p.read_bytes(), None, 'x'))
            spec = dict(sha256='0' * 64, total_lines=1, lines={}, eol='\n')
            for sample_ok, superset_ok, code in ((False, False, 7), (True, False, 10), (True, True, 0)):
                calls = []
                scope = dict(hashlib=hashlib, _w5d=digest, _w6=self.w6, _DAT_KEYS={'test': True},
                             _extract_token=lambda x: 'test', _spec_sample_indices=lambda x: [],
                             _verify_dat_lines=lambda *a: calls.append('sample') or sample_ok,
                             _verify_ko_superset=lambda *a: calls.append('superset') or superset_ok)
                extract(source('jp_korean.py'), scope, '_patch_one_dat')
                failures = {}
                with redirect_stdout(io.StringIO()):
                    status = scope['_patch_one_dat'](path, spec, None, failures, 1)
                self.assertEqual(calls, ['sample', 'superset'] if sample_ok else ['sample'])
                self.assertEqual(status, 'mismatch' if code else 'ko_superset')
                self.assertEqual(failures, {1: (code, 1)} if code else {})
                self.assertEqual(path.read_bytes(), b'x\n')

    @unittest.skipUnless(shutil.which('clang'), 'requires clang')
    def test_real_qol_tick_retains_650ms_and_both_retry_thresholds(self):
        text = source('jp_qol.c')
        defs = text[text.index('#define QOL_LB_WAIT_NS'):text.index('#define QOL_BTALK_AUTO')]
        self.assertIn(defs, source('jp_qol.c', False))
        globals_ = text[text.index('typedef int (*qol_lb_is_anim_fn)'):text.index('static volatile int g_btalk')]
        tick = text[text.index('static int qol_lb_tick('):text.index('int exvkr_h_qol_lb_base_update(')]
        program = r'''
#include <stdint.h>
#include <assert.h>
#define EXVKR_SCENE_OFF(x) (x)
#define EXVKR_LOG(...) ((void)0)
''' + defs + globals_ + r'''
static int64_t ns;
static uint64_t elapsed, waits[4], count[4];
static int64_t qol_now_ns(void) { return ns; }
static void qol_resolve_lb_syms(void) { g_lb_syms_resolved = 1; }
static uint64_t w1_now(void) { return elapsed; }
static void w6_auto(int k, uint64_t delay, uint64_t us) {
    assert(us == 27);
    ++count[k]; waits[k] = delay;
}
static int animated(void *scene) { assert(scene); return count[2] > count[3]; }
static void close_scene(void *scene) { assert(scene); elapsed += 27; }
''' + tick + r'''
int main(void) {
    int32_t total[400] = {0};
    void (*vt[250])(void *) = {0};
    void (**base)(void *) = vt;
    vt[0x798 / sizeof(void *)] = close_scene;
    p_lb_total_back = p_lb_force_finish = close_scene;
    p_lb_is_animated = animated;
    total[0x584 / 4] = 3;
#define tick(t, isTotal) do { ns = (int64_t)(t) * 1000000; \
    assert(qol_lb_tick((isTotal) ? (void *)total : (void *)&base, isTotal) == 0); } while (0)
    tick(100, 1); tick(749, 1); assert(!count[0]);
    tick(750, 1); tick(751, 1); assert(count[0] == 1 && waits[0] == 650000);
    total[0x588 / 4] = 1;
    tick(1399, 1); assert(!count[1]); tick(1400, 1);
    assert(count[1] == 1 && waits[1] == 650000);
    tick(1899, 1); assert(count[1] == 1); tick(1900, 1);
    assert(count[1] == 2 && waits[1] == 1150000);
    tick(2000, 0); tick(2649, 0); assert(!count[2] && !count[3]);
    tick(2650, 0); assert(count[2] == 1 && count[3] == 1 && waits[3] == 650000);
    tick(3049, 0); assert(count[2] == 1); tick(3050, 0);
    assert(count[2] == 2 && count[3] == 2 && waits[2] == 1050000);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'tick.c'
            exe = Path(tmp) / ('tick.exe' if os.name == 'nt' else 'tick')
            path.write_text(program, encoding='utf-8')
            subprocess.run(['clang', '-std=c11', '-Wall', '-Werror', path, '-o', exe], check=True)
            subprocess.run([exe], check=True, timeout=10)


class Report(unittest.TestCase):
    def test_motion_gaps_slices_and_both_post_branches(self):
        rows = [(0, 'wave5'), (0, 'wave6'), (0, 'w6_load', 1), (0, 'w6_tables', 123, 40),
                (0, 'w6_rows', 278108, 19277, 163), (0, 'w6_work', 60, 660000, 14000),
                (0, 'w6_yields', 59, 59), (0, 'w6_chocobo', 60, 20, 60),
                (0, 'w6_sprite', 56, 31500, 1050000), (0, 'w6_post_a', 2, 0, 1),
                (0, 'w6_post_b', 1, 1, 0)]
        for scope, maximum in (('m', 105000), ('l', 605000)):
            rows += [(0, 'w6_' + scope + '_gap', maximum, 22, maximum + 22),
                     (0, 'w6_' + scope + '_50', 60, 5, 2),
                     (0, 'w6_' + scope + '_250', int(scope == 'l'), int(scope == 'l'))]
        data = summarize(rows)
        self.assertEqual((data['wave'], data['variant']), (6, 'wave6'))
        d = data['wave6']
        self.assertEqual((d['loader']['mean_us'], d['loader']['yield_frames']), (11000, 59))
        self.assertEqual((d['motion']['cell_changes'], d['motion']['sprite_frames']), (20, 31.5))
        self.assertEqual(d['master_frames']['end_us'], 105022)
        self.assertEqual((d['login_frames']['over_500ms'], d['login_frames']['over_100ms']), (1, 2))
        self.assertEqual(d['post']['0x66b9a4'], dict(empty=2, candidate=0, unknown=1))
        self.assertEqual(d['post']['0x3f3360'], dict(empty=1, candidate=1, unknown=0))

    def test_scenes_index_and_cumulative_request_cost(self):
        rows = [(0, 'wave6'), (0, 'w6_scene', 4, 1), (0, 'w6_created', 4, 1, 20),
                (0, 'w6_visible', 4, 1, 710000), (0, 'w6_exited', 4, 1, 0), (0, 'w6_connect', 1, 100, 1),
                (0, 'w6_auto', 1, 2, 1800000), (0, 'w6_auto_call', 1, 2, 240),
                (0, 'w6_home_init', 1, 300000), (0, 'w6_banner', 2, 150000),
                (0, 'w6_index', 1, 4), (0, 'w6_index_write', 1, 1, 321),
                (0, 'w6_index_delete', 1, 0), (0, 'w6_update_unlink', 1, 2, 1)]
        for n in range(6, 11):
            rows += [(n, 'forward'), (n, 'w6_wrap', 0, 1, 3), (n, 'w6_wrap', 1, 1, 8),
                     (n, 'w6_wrap', 1, 1, 4)]
        data = summarize(rows)
        self.assertEqual([r.get('wrappers_us') for r in data['requests']], [None, 15, 15, 15, None])
        self.assertEqual(data['requests'][1]['wrappers'][0]['calls'], 2)
        d = data['wave6']
        self.assertEqual(d['scenes']['connect']['visible_us'], 710000)
        self.assertTrue(d['transitions_truncated'])
        self.assertEqual(d['transitions'][0]['phase'], 'show')
        self.assertEqual(d['autoclose']['total_second']['call_us'], 240)
        self.assertEqual(d['home_init']['elapsed_us'], 300000)
        self.assertEqual(d['banners']['calls'], 2)
        self.assertEqual(d['mission_index'], dict(attempts=1, result='version', writes=1, exists=1,
                                                  bytes=321, delete_attempts=1, removed=0))
        self.assertEqual(d['index_deletions'][0]['failed'], 1)

    def test_partial_cancelled_and_old_traces(self):
        for tag in ['boot', 'wave2', 'wave3', 'wave3b', 'wave4', 'wave5']:
            old = summarize([(0, tag), (8, 'forward')])
            self.assertNotIn('wave6', old)
            self.assertNotIn('wrappers_us', old['requests'][0])
        d = summarize([(0, 'wave6'), (0, 'w6_load', -1, 1, 7), (0, 'w6_m_gap', 3, 1, 4),
                       (0, 'w6_chocobo', 5), (0, 'w6_patch', 1, -1, 3), (0, 'trace_truncated')])
        self.assertTrue(d['truncated'])
        d = d['wave6']
        self.assertEqual(d['loader']['status'], 'cancelled')
        self.assertIsNone(d['motion'])
        self.assertIsNone(d['master_frames'])
        self.assertIsNone(d['patch_failures'][0]['validator'])
        self.assertIsNone(d['patch_failures'][0]['actual_rows'])
        self.assertEqual(d['patch_failures'][0]['reason'], 'unknown')

    def test_partial_wrappers_home_boundaries_and_repeated_scans(self):
        rows = [(0, 'wave6'), (8, 'forward'), (0, 'footer'), (8, 'delivered'),
                (0, 'w6_auto_at', 0, 651000, 8), (0, 'w6_home_at', 1, 0, 0),
                (0, 'w6_home_at', 1, 1, 10), (0, 'w5_home_first'), (0, 'home_check'),
                (1, 'w6_unlink', 104, 3, 2), (1, 'w6_unlink_error', 104, 1),
                (8, 'w6_unlink', 104, 1, 1), (1, 'w6_patch', 7, 1, 4),
                (1, 'w6_reason', 7, 0, 4), (8, 'w6_patch', 7, 2, 4), (8, 'w6_reason', 7, 1, 6)]
        data = summarize(rows)
        self.assertIsNone(data['requests'][0]['wrappers_us'])
        d = data['wave6']
        self.assertEqual(d['home_interval'], dict(footer_to_first_us=50, delivery8_to_first_us=40,
                                                 first_to_check_us=10))
        self.assertEqual(d['home_events'][1]['phase'], 'end')
        self.assertEqual(d['autoclose_events'][0]['call_us'], 8)
        self.assertEqual([e['code'] for e in d['patch_failures']], [4, 6])
        self.assertEqual(d['index_deletions'], [dict(source='python', mission=True, reason='older',
                                                     calls=4, removed=3, failed=1)])


if __name__ == '__main__':
    unittest.main()
