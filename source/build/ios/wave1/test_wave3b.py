"""Exercise the original 268 inventory implementation and the two translation wrappers."""
import ast
from contextlib import redirect_stdout
import copy
import hashlib
import importlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import build_probe
import instrument


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'engine_app'
        self.root.mkdir()
        self.records = []
        native = SimpleNamespace(_wave1=lambda *a: self.records.append(a))
        modules = patch.dict(sys.modules, {'_exv_cc': native})
        modules.start()
        self.addCleanup(modules.stop)
        for name in ('_ios_wave1', '_ios_wave3b'):
            sys.modules.pop(name, None)
        self.w3 = importlib.import_module('_ios_wave3b')
        self.w3.__file__ = str(self.root / '_ios_wave3b.py')


class ShortcutTest(Fixture):
    def test_incomplete_catalogues_rejected_at_build(self):
        with self.assertRaises(FileNotFoundError):
            build_probe.check_translations(self.root)
        (self.root / 'jp_monster_names_ko.json').write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'names'):
            build_probe.check_translations(self.root)

    def test_overlay_is_eager_and_never_shares_bundled_data(self):
        other = self.root.parent / 'engine_overlay'
        other.mkdir()
        path = other / 'jp_monster_names_ko.json'
        for name in ('a', 'b'):
            path.write_text(json.dumps({'1': name}), encoding='utf-8')
            self.assertEqual(self.w3.translations(other / 'jp_compat.py', 'names'), {'1': name})
        path.write_text('{', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.w3.translations(other / 'jp_compat.py', 'names')

    def test_error_change_and_nested_pass_are_never_accepted(self):
        ps = object()
        data = {'inventory': {'items': [{'count': 42}]}, 'currencies': {'gil': 3}}
        read = self.w3.catalogue(lambda _: frozenset(('new',)))
        for mode in ('changed', 'exception', 'scope'):
            def probe(owner, doc):
                if doc is data:
                    self.assertIsNone(getattr(self.w3._state, 'trial', None))
                    return (1, 21)
                if mode == 'exception':
                    doc['inventory']['items'][0]['count'] = 0
                    doc['currencies']['gil'] = 7
                    raise OSError('fixture')
                read(owner)
                if mode == 'scope':
                    self.assertEqual(self.w3.check_inventory(owner, doc, bool,
                                                            lambda *_: (4, 8)), (4, 8))
                return (0, 0)
            self.assertEqual(self.w3.check_inventory(ps, data, bool, probe), (1, 21))
            self.assertEqual(data, {'inventory': {'items': [{'count': 42}]}, 'currencies': {'gil': 3}})
            self.assertEqual(self.records[-1][-1], 0)

    def test_lookup_scope_is_thread_local(self):
        from concurrent.futures import ThreadPoolExecutor
        calls = Mock(return_value=frozenset(('ok',)))
        get = self.w3.catalogue(calls)
        ps = object()

        def probe(owner, doc):
            self.assertIs(get(owner), get(owner))
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(get, owner).result()
            get(object())
            return (0, 0)

        self.w3.check_inventory(ps, {'inventory': {'items': [{}]}}, bool, probe)
        self.assertEqual(calls.call_count, 4)  # one hit, other thread, other owner, post-check
        self.assertEqual(self.records, [('inventory_probe', 1, 1, 1)])
        get(ps)
        self.assertEqual(calls.call_count, 5)


@unittest.skipUnless(os.getenv('W1_FIXTURE'), 'W1_FIXTURE not set')
class PinnedTest(Fixture):
    @classmethod
    def setUpClass(cls):
        engine = Path(os.environ['W1_FIXTURE']) / 'engine_app'
        cls.code = {}
        for name in ('jp_compat.py', 'jp_korean.py'):
            src = (engine / name).read_text(encoding='utf-8')
            for fast in (False, True):
                stage = instrument.instrument(name, src, wave3=True, wave3b=fast)
                cls.code[name, fast] = stage

    def patch_scan(self):
        ns = {'__file__': str(self.root / 'jp_korean.py')}
        exec(self.code['jp_korean.py', True], ns)
        self.enterContext(patch.object(self.w3._w3, '_SUPPORTED', True))
        self.enterContext(patch.object(self.w3._w3, '_previous', {}))
        if sys.platform == 'win32':
            def entries(folder):
                with os.scandir(folder) as listing:
                    return [SimpleNamespace(name=e.name, path=e.path, is_file=e.is_file,
                                            stat=Path(e.path).stat) for e in listing]
            ns['os'] = Mock(wraps=os, scandir=entries)
        # Darwin's temporary directory may be accessed through /var or
        # /private/var. Use 268's own resolved root for both passes.
        root = (self.root.parent / 'native').resolve()
        (root / 'ffbe/mst').mkdir(parents=True)
        (root / 'saves/slot').mkdir(parents=True)
        name = 'Ver1_' + min(ns['_KNOWN_MODIFIED_MST_TOKENS']) + '.dat'
        target = root / name
        duplicate = root / 'ffbe/mst' / name
        for timestamp, path in enumerate((target, duplicate), 1700000000):
            path.write_bytes(b'example\n')
            # The newer duplicate is kept without a second comparison in 268.
            os.utime(path, (timestamp, timestamp))
        spec = dict(sha256=hashlib.sha256(target.read_bytes()).hexdigest(), total_lines=1, eol='\n')
        (self.root / 'jp_mst_ko_patch.json').write_text(
            json.dumps(dict(version='example', files={name: spec})), encoding='utf-8')
        state = SimpleNamespace(STATE_FILE=str(root / 'saves/slot/state.json'))
        server = SimpleNamespace(st=state, reply_pipeline=lambda spec, *args, **kwargs: spec)
        self.assertEqual(ns['_resolve_native_files'](server), root)
        ns.update(install_mst_cdn_fallback=lambda _: True, prune_removed_dungeons=lambda _: None)
        self.enterContext(redirect_stdout(io.StringIO()))
        ns['invalidate_stale_mst_indexes'](root)
        self.records.clear()
        return ns, server, target, duplicate, spec

    def test_patch_to_index_only_with_full_match_and_existing_stamps(self):
        ns, server, target, duplicate, spec = self.patch_scan()
        stamp = target.parent / '.mst_dat_stamps.json'
        before = stamp.read_bytes()
        dummy = SimpleNamespace(apply_to_server=lambda _: None, apply_story_ko_patch=lambda _: None)
        with patch.dict(sys.modules, {'capture_server': server, 'jp_area_names': dummy,
                                       'jp_story_patch': dummy}):
            ns['install'](server)
        metrics = {tag: (a, b, c) for tag, a, b, c in self.records}
        self.assertEqual(metrics['patch_stamp'][::2], (0, 1))
        self.assertEqual(metrics['patch_verified'], (2, 16, 0))
        self.assertEqual(metrics['scan_reuse'], (2, 16, 1))
        self.assertEqual(metrics['scan_end'][:2], (0, 0))
        self.assertEqual(stamp.read_bytes(), before)
        proofs = {}
        ns['apply_mst_ko_patch'](server, proofs)
        self.assertEqual(self.records[-1][0:2], ('patch_stamp', 1))
        self.assertEqual(proofs, {})
        # Normalized CRLF can compare equal in 268 but is not an exact digest.
        duplicate.write_bytes(b'example\r\n')
        self.assertEqual(ns['_patch_one_dat'](duplicate, spec, proofs), 'ok')
        self.assertEqual(proofs, {})

    def test_patch_proofs_cannot_skip_forced_changed_or_missing_stamps(self):
        base = self.root.parent
        for condition in ('forced', 'replaced', 'cold', 'wrong_digest', 'older_index'):
            with self.subTest(condition=condition):
                # Each subtest receives a separate scan root.
                self.root = base / condition / 'engine_app'
                self.root.mkdir(parents=True)
                ns, server, target, duplicate, spec = self.patch_scan()
                proof = {}
                ns['apply_mst_ko_patch'](server, proof)
                self.assertEqual(len(proof), 2)
                stamp = target.parent / '.mst_dat_stamps.json'
                if condition == 'replaced':
                    other = target.with_suffix('.new')
                    other.write_bytes(b'changed\n')
                    os.utime(other, ns=(target.stat().st_atime_ns, target.stat().st_mtime_ns))
                    os.replace(other, target)
                if condition == 'cold':
                    stamp.write_bytes(b'{')
                if condition == 'wrong_digest':
                    data = json.loads(stamp.read_bytes())
                    data[target.name]['sha256'] = '0' * 64
                    stamp.write_text(json.dumps(data), encoding='utf-8')
                if condition == 'older_index':
                    index = target.with_name(ns['_extract_token'](target.name) + '.i')
                    index.write_bytes(b'index')
                    os.utime(index, (1600000000, 1600000000))
                actual = ns['invalidate_stale_mst_indexes'](target.parent,
                                                            force_hash=condition == 'forced', _verified=proof)
                metrics = {tag: (a, b, c) for tag, a, b, c in self.records}
                self.assertEqual(metrics['scan_end'][0], 1 if condition in ('replaced', 'wrong_digest') else 2)
                self.assertEqual(actual['scanned'], 2)
                self.assertEqual(json.loads(stamp.read_bytes())[target.name]['sha256'],
                                 hashlib.sha256(target.read_bytes()).hexdigest())
                self.assertEqual(duplicate.read_bytes(), b'example\n')

    def test_duplicate_removal_still_rechecks_both_files(self):
        ns, server, target, duplicate, _ = self.patch_scan()
        proof = {}
        ns['apply_mst_ko_patch'](server, proof)
        target.write_bytes(b'changed\n')
        os.utime(target, (1700000002, 1700000002))
        ns['invalidate_stale_mst_indexes'](target.parent, _verified=proof)
        metrics = {tag: (a, b) for tag, a, b, _ in self.records}
        self.assertEqual(metrics['scan_end'], (3, 24))  # root plus both files again before removal
        self.assertEqual(metrics['scan_reuse'], (1, 8))
        self.assertFalse(duplicate.exists())
        self.assertEqual(target.read_bytes(), b'changed\n')

    def use_inventory(self, rows, fast, mode='live', gil=0):
        # Only extract 268's own helpers. Stub the two game modules, never import a real save.
        body = self.code['jp_compat.py', fast]
        ns = {'__file__': str(self.root / 'jp_compat.py'), 'COMMON_RAID_COIN_ID': 106301500,
              'LEGACY_RAID_COIN_IDS': frozenset((106309500,)), 'GIL_POSSESSION_LIMIT': 500000000,
              '_clamp_gil': lambda n: max(0, min(int(n), 500000000))}
        # 268 added five protected GL raid coins to the currency catalogue.
        coins, = (n for n in ast.parse(body).body if isinstance(n, ast.Assign)
                  and getattr(n.targets[0], 'id', '') == 'GL_PORTED_RAID_COIN_IDS')
        ns['GL_PORTED_RAID_COIN_IDS'] = frozenset(ast.literal_eval(coins.value.args[0]))
        self.assertEqual(len(ns['GL_PORTED_RAID_COIN_IDS']), 5)
        block = body[body.index('_ESPER_ORE_SELL_GIL ='):body.index('_LOGIN_READONLY_BURST_IDS =')]
        block += body[body.index('def _items_need_overflow_scan'):body.index('_GL_COW_REWARDS_CACHE =')]
        exec(block, ns)
        sig = ns['_file_sig'] = Mock(wraps=ns['_file_sig'])
        player = SimpleNamespace(data={'inventory': {'items': copy.deepcopy(rows)}, 'currencies': {'gil': gil}},
                                 dirty=False, mode=mode)
        ps = SimpleNamespace(MST_DIR=str(self.root), _normalise=lambda d: d,
                             PlayerState=type('PlayerState', (), {'grant_item': lambda *_: None}))
        items = player.data['inventory']['items']
        self.records.clear()
        with patch.dict(sys.modules, {'player_state': ps, 'ffbe_state': SimpleNamespace(
                State=SimpleNamespace(player=player)), 'jp_gacha': SimpleNamespace(EXTRA_TICKETS={})}):
            with redirect_stdout(io.StringIO()) as log:
                ns['install_item_stack_autosell']()
            self.assertNotIn('skipped', log.getvalue())
        self.assertIs(items, player.data['inventory']['items'])
        return player, sig.call_count

    def item_files(self):
        meta = [{'tL6G9egd': str(i), '9J6uRe8f': '999', 'bz6RS3pI': '3'} for i in range(1, 6)]
        (self.root / 'F_ITEM_MST.ndjson').write_text('\n'.join(map(json.dumps, meta)), encoding='utf-8')
        (self.root / 'F_MEDAL_EXCHANGE_MST.ndjson').write_text('{"ak2dhKm3":"1"}', encoding='utf-8')
        (self.root / 'F_TICKET_MST.ndjson').write_text('{"89EvGKHx":"20","tL6G9egd":"2"}', encoding='utf-8')
        (self.root / 'jp_shops.json').write_text('{"shops":[{"currency":[20,"3"]}]}', encoding='utf-8')
        (self.root / 'gl_permanent_shops.json').write_text('{}', encoding='utf-8')
        (self.root / 'gacha_authored.json').write_text('[{"cost":{"kind":"item","item_id":"4"}}]', encoding='utf-8')

    @staticmethod
    def item(i, n):
        return {'item_id': str(i), 'item_type': '20', 'count': n}

    def test_pinned_unchanged_inventory_has_constant_file_lookups(self):
        self.item_files()
        rows = [self.item(i, 11000 if i <= 4 else 1) for i in range(1, 129)]
        original, before = self.use_inventory(rows, False)
        actual, after = self.use_inventory(rows, True)
        self.assertEqual(actual, original)
        self.assertFalse(actual.dirty)
        self.assertEqual((before, after), (1025, 14))  # Six signatures + item metadata, twice.
        self.assertEqual(self.records, [('inventory_probe', 2, 383, 1)])

    def test_real_mutations_and_frozen_saves_use_baseline(self):
        self.item_files()
        for rows, mode, gil in [
                ([self.item(5, 12500)], 'live', 499999999),
                ([self.item(1, 2000000)], 'live', 10),
                ([self.item(5, 9990), self.item(5, 800)], 'live', 0),
                ([self.item(5, 1), self.item(5, 1)], 'live', 0),
                ([self.item(9, 777777777)], 'live', 0),
                ([self.item('bad', 'none'), {'item_type': 10}], 'live', 0),
                ([self.item(5, 30000)], 'frozen', 0),
                ([self.item(5, 12)], 'live', 0)]:
            with self.subTest(rows=rows, mode=mode):
                expected, _ = self.use_inventory(rows, False, mode, gil)
                actual, _ = self.use_inventory(rows, True, mode, gil)
                self.assertEqual(actual, expected)
                if actual.dirty:
                    self.assertEqual(self.records[-1][-1], 0)
                if mode == 'frozen':
                    self.assertEqual(self.records, [])

    def test_two_wrappers_no_load_until_used_and_same_translation(self):
        names = {'original': '번역'}
        skills = {'2': {'source': 'fire', 'translation': '불', 'effect_source': 'a', 'effect_translation': '나'}}
        for kind, data in [('names', names), ('skills', skills)]:
            (self.root / f'jp_monster_{kind}_ko.json').write_text(json.dumps(data), encoding='utf-8')
        request = {'bV34YIJQ': [{'G4L0YIB2': 'original'}, None], 'wbet57nF': [{'G4L0YIB2': 'unknown'}],
                   'Wp39QX52': [{'6E5u1xrs': 2, 'G4L0YIB2': 'fire', 'Ha9G5sCS': 'a'}, None]}
        output = []
        for fast in (False, True):
            ns = {'__file__': str(self.root / 'jp_korean.py')}
            exec(self.code['jp_korean.py', fast], ns)
            ns.update(apply_mst_ko_patch=lambda *_: None, _resolve_native_files=lambda _: None,
                      install_mst_cdn_fallback=lambda _: True)
            install = next(f for f in ast.parse(self.code['jp_compat.py', fast]).body
                           if getattr(f, 'name', '') == 'install_skill_names')
            compat = {'__file__': str(self.root / 'jp_compat.py')}
            exec(compile(ast.Module(body=[install], type_ignores=[]), '<fixture>', 'exec'), compat)
            server = SimpleNamespace(reply_pipeline=lambda spec, *args, **kw: spec)
            dummy = SimpleNamespace(apply_to_server=lambda _: None, apply_story_ko_patch=lambda _: None)
            with patch.dict(sys.modules, {'capture_server': server, 'jp_area_names': dummy,
                                           'jp_story_patch': dummy}), redirect_stdout(io.StringIO()):
                ns['install'](server)
                compat['install_skill_names'](server)
                for value in ({}, None, {'Wp39QX52': [], 'bV34YIJQ': []}, {'other': [1]}):
                    self.assertEqual(server.reply_pipeline(value), value)
                self.assertFalse([r for r in self.records if r[0] == 'translation_load'])
                output.append(server.reply_pipeline(request))
                self.assertEqual(server.reply_pipeline(request), output[-1])
        self.assertEqual(output[0], output[1])
        self.assertEqual(output[1]['Wp39QX52'][0]['Ha9G5sCS'], '나')
        self.assertEqual(output[1]['bV34YIJQ'][0]['G4L0YIB2'], '번역')
        self.assertEqual([r[1] for r in self.records if r[0] == 'translation_load'], [0, 1])
        self.assertEqual(request['Wp39QX52'][0]['G4L0YIB2'], 'fire')
