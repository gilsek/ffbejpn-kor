import copy
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common_inputs import upstream_server  # noqa: E402

OVL = os.path.join(REPO, 'build', 'engine_overlay')
MST = os.path.join(REPO, 'scratch', 'fix43', 'mst_normal')
SAVES_DIR = r'C:\Users\USER\AppData\Local\Temp\opencode\dupe-fix\saves'

if OVL not in sys.path:
    sys.path.insert(0, OVL)

import jp_equip_grow
import jp_equip_recover
import jp_dupe_reclaim


class FakePS:
    MST_DIR = MST
    _cache = {}

    @classmethod
    def _load_ndjson(cls, fn, key=None):
        ck = (fn, key)
        if ck in cls._cache:
            return cls._cache[ck]
        rows = []
        with open(os.path.join(MST, fn), 'r', encoding='utf-8') as f:
            for line in f:
                rows.append(json.loads(line))
        res = {str(r[key]): r for r in rows} if key else {'__rows__': rows}
        cls._cache[ck] = res
        return res


def _make_unit(uid, equip=None, shift_equip=None):
    return {
        'instance_id': str(uid),
        'equipment': equip or {'1': '0', '2': '0'},
        'shift_equipment': shift_equip or {'1': '0', '2': '0'},
        'materia': ['0', '0', '0', '0'],
        'shift_materia': ['0', '0', '0', '0'],
        'vision_card': '',
        'shift_vision_card': '',
    }


def _make_base_data():
    return {
        'roster': [_make_unit('u1'), _make_unit('u2'), _make_unit('u3')],
        'inventory': {'equipment': [{'item_id': '1100000729', 'count': 1}]},
        'party': {
            'active_deck': '0',
            'decks': [
                {'id': '0', 'members': [{'instance_id': 'u1'}, {'instance_id': 'u2'}]},
                {'id': '1', 'members': [{'instance_id': 'u2'}, {'instance_id': 'u3'}]},
            ],
            'deck_equips': {},
            'special': {},
        },
        'exvius_equip_grow': {'custom': {}, 'custom_quarantine': {}},
    }


class TestV024EquipDupe(unittest.TestCase):
    def test_max_deck_worn_counts_independent_decks(self):
        data = _make_base_data()
        data['party']['deck_equips'] = {
            '0': {'u1': {'equipment': {'1': '1100000729'}, 'shift_equipment': {'1': '1100000729'}}},
            '1': {'u2': {'equipment': {'1': '1100000729'}, 'shift_equipment': {'1': '0'}}},
        }
        worn = jp_equip_grow._max_deck_worn_counts(data, kind='equipment')
        self.assertEqual(worn['1100000729'], 1)

    def test_recover_apply_pre_deducts_current_worn_max(self):
        data = _make_base_data()
        data['roster'][1]['equipment']['1'] = '1100000729'
        cands = {
            ('u1', 'equipment', '1'): {'id': '1100000729', 'source': 'backup:1'},
        }
        _work, restored, skipped, _synced = jp_equip_recover._apply(
            data,
            cands,
            {'1100000729': {}},
            {'1100000729': 1},
            set(),
        )
        self.assertEqual(len(restored), 0)
        self.assertEqual(skipped[0]['reason'], 'quantity_cap')

    def test_reclaim_sim1_cross_deck_8_to_1(self):
        data = _make_base_data()
        data['inventory']['equipment'] = [{'item_id': '1100000729', 'count': 8}]
        data['party']['deck_equips'] = {
            '0': {'u1': {'equipment': {'1': '1100000729'}, 'shift_equipment': {}}},
            '1': {'u2': {'equipment': {'1': '1100000729'}, 'shift_equipment': {}}},
        }
        p = type('P', (), {'data': copy.deepcopy(data), 'dirty': False})()
        out = jp_dupe_reclaim.run(p, FakePS)
        self.assertEqual(out['status'], 'ok')
        self.assertEqual(out['reclaimed'][0]['reclaimed'], 7)
        self.assertEqual(len(out['unequipped_slots']), 0)
        bag = {r['item_id']: r['count'] for r in p.data['inventory']['equipment']}
        self.assertEqual(bag['1100000729'], 1)

    def test_reclaim_sim2_unequipped_8_to_1(self):
        data = _make_base_data()
        data['inventory']['equipment'] = [{'item_id': '1100000729', 'count': 8}]
        p = type('P', (), {'data': copy.deepcopy(data), 'dirty': False})()
        out = jp_dupe_reclaim.run(p, FakePS)
        self.assertEqual(out['reclaimed'][0]['reclaimed'], 7)
        self.assertEqual(len(out['unequipped_slots']), 0)

    def test_reclaim_sim3_strict_same_deck_8_to_1(self):
        data = _make_base_data()
        data['inventory']['equipment'] = [{'item_id': '1100000729', 'count': 8}]
        data['party']['deck_equips'] = {
            '0': {
                'u1': {'equipment': {'1': '1100000729'}, 'shift_equipment': {}},
                'u2': {'equipment': {'1': '1100000729'}, 'shift_equipment': {}},
            },
        }
        p = type('P', (), {'data': copy.deepcopy(data), 'dirty': False})()
        out = jp_dupe_reclaim.run(p, FakePS)
        self.assertEqual(out['status'], 'ok')
        self.assertEqual(out['reclaimed'][0]['reclaimed'], 7)
        self.assertEqual(len(out['unequipped_slots']), 1)
        bag = {r['item_id']: r['count'] for r in p.data['inventory']['equipment']}
        self.assertEqual(bag['1100000729'], 1)
        self.assertEqual(jp_equip_grow._max_deck_worn_counts(p.data)['1100000729'], 1)

    def test_reclaim_sim4_custom_cid_preserved(self):
        data = _make_base_data()
        data['inventory']['equipment'] = [{'item_id': '1100000729', 'count': 5}]
        data['exvius_equip_grow']['custom'] = {'1520000001': {'base_item_id': '1100000729'}}
        p = type('P', (), {'data': copy.deepcopy(data), 'dirty': False})()
        out = jp_dupe_reclaim.run(p, FakePS)
        self.assertEqual(out['reclaimed'][0]['reclaimed'], 5)
        self.assertEqual(p.data['inventory']['equipment'], [])
        self.assertIn('1520000001', p.data['exvius_equip_grow']['custom'])

    def test_reclaim_sim5_two_cap_family(self):
        data = _make_base_data()
        data['inventory']['equipment'] = [{'item_id': '1100000754', 'count': 5}]
        p = type('P', (), {'data': copy.deepcopy(data), 'dirty': False})()
        out = jp_dupe_reclaim.run(p, FakePS)
        self.assertEqual(out['reclaimed'][0]['reclaimed'], 3)
        bag = {r['item_id']: r['count'] for r in p.data['inventory']['equipment']}
        self.assertEqual(bag['1100000754'], 2)

    def test_reclaim_idempotent_and_backup_and_error_noop(self):
        data = _make_base_data()
        data['inventory']['equipment'] = [{'item_id': '1100000729', 'count': 3}]
        with tempfile.TemporaryDirectory() as td:
            sp = os.path.join(td, 'campaign.json')
            with open(sp, 'w', encoding='utf-8') as f:
                json.dump(data, f)
            p = type('P', (), {'data': copy.deepcopy(data), 'dirty': False})()
            out1 = jp_dupe_reclaim.run(p, FakePS, load_path=sp)
            self.assertEqual(out1['status'], 'ok')
            snap1 = json.dumps(p.data, sort_keys=True)
            out2 = jp_dupe_reclaim.run(p, FakePS, load_path=sp)
            self.assertEqual(out2['status'], 'skipped')
            self.assertEqual(out2['reason'], 'already_ran')
            self.assertEqual(json.dumps(p.data, sort_keys=True), snap1)
            baks = [fn for fn in os.listdir(td) if fn.startswith('campaign.json.bak_pre_dupe_reclaim_')]
            self.assertEqual(len(baks), 1)
            rec_dir = os.path.join(td, 'recovery')
            self.assertTrue(os.path.isdir(rec_dir))

        p_err = type('P', (), {'data': copy.deepcopy(data), 'dirty': False})()
        snap_err = json.dumps(p_err.data, sort_keys=True)
        with mock.patch.object(jp_dupe_reclaim, '_reclaim_on_clone', side_effect=RuntimeError('boom')):
            out_err = jp_dupe_reclaim.run(p_err, FakePS)
        self.assertEqual(out_err['status'], 'error')
        self.assertEqual(json.dumps(p_err.data, sort_keys=True), snap_err)

    def test_user_saves_dry_run_zero_reclaim(self):
        if not os.path.isdir(SAVES_DIR):
            self.skipTest('saves dir not present')
        checked = 0
        for root_dir, _, files in os.walk(SAVES_DIR):
            for fn in files:
                if not fn.endswith('.json'):
                    continue
                fp = os.path.join(root_dir, fn)
                with open(fp, 'r', encoding='utf-8') as f:
                    raw = json.load(f)
                if not isinstance(raw, dict) or 'inventory' not in raw:
                    continue
                p = type('P', (), {'data': copy.deepcopy(raw), 'dirty': False})()
                out = jp_dupe_reclaim.run(p, FakePS)
                self.assertEqual(out['status'], 'ok', fp)
                self.assertEqual(out['reclaimed'], [], fp)
                self.assertEqual(out['unequipped_slots'], [], fp)
                checked += 1
        self.assertGreater(checked, 0)


class TestV024EquipDupeIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app_dir = str(upstream_server())
        if not os.path.isdir(cls.app_dir):
            cls.app_dir = os.path.join(REPO, 'build', 'out', 'ios_engine_runtime', 'app')
        if not os.path.isdir(cls.app_dir):
            raise unittest.SkipTest('upstream server dir not present')
        if cls.app_dir not in sys.path:
            sys.path.insert(0, cls.app_dir)
        jp_engine = os.path.join(REPO, 'build', 'out', 'jp_offline', 'engine')
        jp_mst = os.path.join(jp_engine, 'static', 'mst_decoded')
        if os.path.isdir(jp_mst):
            os.environ.setdefault('MST_DIR', jp_mst)
            os.environ.setdefault('TEXT_DIR', os.path.join(jp_engine, 'static', 'text_decoded'))
        import site
        if site.getusersitepackages() not in sys.path:
            sys.path.append(site.getusersitepackages())
        import player_state as ps
        import ffbe_player as fp
        import exvius_actions as ea
        import exvius_actions_shops as eas
        cls.ps = ps
        cls.ea = ea
        cls.eas = eas
        cls.fp = fp
        if os.path.isdir(MST):
            ps.PlayerState.MST_DIR = MST
        jp_equip_grow.install(None)

    def _make_state(self, tmpdir, equip_id=301001400, count=1, materia_id=None, materia_count=0):
        path = os.path.join(tmpdir, 'campaign.json')
        state = self.ps.PlayerState.load(path)
        state.data['roster'][0]['instance_id'] = '101'
        state.data['roster'][0]['equipment'] = {}
        state.data['roster'][0]['shift_equipment'] = {}
        state.data['roster'][1]['instance_id'] = '102'
        state.data['roster'][1]['equipment'] = {}
        state.data['roster'][1]['shift_equipment'] = {}
        state.data['party']['active_deck'] = 0
        state.data['party']['deck_equips'] = {}
        state.data['inventory']['equipment'] = [{'item_id': int(equip_id), 'count': count}]
        if materia_id:
            state.data['inventory']['materia'] = [{'item_id': int(materia_id), 'count': materia_count}]
        state.data['currencies']['gil'] = 100000
        return state, path

    def test_a_sequential_deck_equip_retain_keeps_count_one(self):
        with tempfile.TemporaryDirectory() as td:
            state, _ = self._make_state(td, equip_id=301001400, count=1)
            for deck_id in range(5):
                state.set_active_deck(deck_id)
                state.data['roster'][0]['equipment'] = {'1': '301001400'}
            bag = {str(r['item_id']): r['count'] for r in state.data['inventory']['equipment']}
            self.assertEqual(bag['301001400'], 1)
            rows = {r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in state.equip_item_rows()}
            self.assertEqual(rows['301001400'], 1)

    def test_b_unit_equip_rules(self):
        with tempfile.TemporaryDirectory() as td:
            state, _ = self._make_state(td, equip_id=301001400, count=1)
            self.fp.State.player = state
            spec = {'status': '200'}

            def fake_apply_equip(spec_arg, req_arg):
                for row in req_arg.get('Er92Kdhm') or []:
                    for entry in filter(None, str(row.get('93Y6evuT') or '').split(',')):
                        iid, raw = entry.split(':', 1)
                        normal_raw, _, shift_raw = raw.partition('-')
                        target_u = next(u for u in state.data['roster'] if str(u['instance_id']) == iid)
                        for part in filter(None, normal_raw.split(';')):
                            sl, eq = part.split('=', 1)
                            target_u.setdefault('equipment', {})[sl] = eq
                        for part in filter(None, shift_raw.split(';')):
                            sl, eq = part.split('=', 1)
                            target_u.setdefault('shift_equipment', {})[sl] = eq
                return {'ok': True}

            import exvius_actions_expedition as eae
            def fake_wire(slot_row, members, slots=5):
                out = {}
                for entry in filter(None, str(slot_row.get('93Y6evuT') or '').split(',')):
                    iid, raw = entry.split(':', 1)
                    normal_raw, _, shift_raw = raw.partition('-')
                    eq = {}
                    for part in filter(None, normal_raw.split(';')):
                        sl, it = part.split('=', 1)
                        eq[sl] = it
                    seq = {}
                    for part in filter(None, shift_raw.split(';')):
                        sl, it = part.split('=', 1)
                        seq[sl] = it
                    out[iid] = {'equipment': eq, 'shift_equipment': seq}
                return out, {}

            with mock.patch.object(eae, '_wire_loadouts', side_effect=fake_wire), \
                 mock.patch.object(self.ea, 'unit_equip', side_effect=fake_apply_equip):
                req_u1 = {'Er92Kdhm': [{'93Y6evuT': '101:1=301001400'}]}
                self.ea.HANDLERS['pB3st6Tg'](spec, req_u1)
                self.assertEqual(state.data['roster'][0]['equipment'].get('1'), '301001400')

                req_shift = {'Er92Kdhm': [{'93Y6evuT': '101:1=301001400-1=301001400'}]}
                self.ea.HANDLERS['pB3st6Tg'](spec, req_shift)
                self.assertEqual(state.data['roster'][0]['shift_equipment'].get('1'), '301001400')

                req_u2_same_deck = {'Er92Kdhm': [{'93Y6evuT': '102:1=301001400'}]}
                self.ea.HANDLERS['pB3st6Tg'](spec, req_u2_same_deck)
                self.assertIsNone(state.data['roster'][1]['equipment'].get('1'))

                state.set_active_deck(1)
                self.ea.HANDLERS['pB3st6Tg'](spec, req_u2_same_deck)
                self.assertEqual(state.data['roster'][1]['equipment'].get('1'), '301001400')

                state.set_active_deck(0)
                state.data['roster'][1]['equipment'] = {'1': '301001400'}
                req_unequip_u2 = {'Er92Kdhm': [{'93Y6evuT': '102:1=0'}]}
                self.ea.HANDLERS['pB3st6Tg'](spec, req_unequip_u2)
                self.assertEqual(state.data['roster'][1]['equipment'].get('1'), '0')

    def test_c_set_active_deck_syncs_roster_and_preserves_deck_equips(self):
        with tempfile.TemporaryDirectory() as td:
            state, _ = self._make_state(td, equip_id=301001400, count=1)
            state.set_active_deck(1)
            state.data['roster'][0]['equipment'] = {'0': '301001400'}
            state.set_active_deck(0)
            self.assertEqual(state.data['roster'][0]['equipment'], {})
            self.assertEqual(state.data['party']['deck_equips']['1']['101']['equipment'], {'0': '301001400'})
            state.set_active_deck(1)
            self.assertEqual(state.data['roster'][0]['equipment'], {'0': '301001400'})

    def test_d_shop_sell_and_craft_pay_protect_inactive_deck_worn(self):
        with tempfile.TemporaryDirectory() as td:
            state, _ = self._make_state(td, equip_id=301001400, count=1)
            self.fp.State.player = state
            state.set_active_deck(1)
            state.data['roster'][0]['equipment'] = {'0': '301001400'}
            state.set_active_deck(0)

            with self.assertRaises(Exception):
                self.eas._pay(materials=[{'kind': 21, 'id': '301001400', 'count': 1}], gil=0)

            spec = {'status': '200'}
            sell_req = {'2tHu3Chy': [{'8X7LwE3r': '21:301001400:1', '97h4mIQo': '100'}]}
            with mock.patch.object(self.eas, '_product', return_value={'bz6RS3pI': '100'}):
                with self.assertRaises(Exception):
                    self.eas.HANDLERS['d9Si7TYm'](spec, sell_req)

            state.data['inventory']['equipment'][0]['count'] = 2
            with mock.patch.object(self.eas, '_product', return_value={'bz6RS3pI': '100'}), \
                 mock.patch.object(self.eas, '_reply', return_value={'ok': True}):
                res = self.eas.HANDLERS['d9Si7TYm'](spec, sell_req)
                self.assertEqual(res, {'ok': True})
            self.assertEqual(state.data['inventory']['equipment'][0]['count'], 1)

    def test_e_reclaim_persists_ran_at_on_load_no_rerun(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, 'campaign.json')
            seed = self.ps.PlayerState.load(path)
            cap_iid = int(next(iter(jp_dupe_reclaim.BASE_CAPS)))
            seed.data['inventory']['equipment'] = [{'item_id': cap_iid, 'count': 5}]
            seed.dirty = True
            seed.save(path)

            with mock.patch.object(jp_equip_recover, 'is_active_state_file', return_value=True), \
                 mock.patch.object(jp_equip_grow, '_equip_table', return_value={'312002801': {'item_id': 312002801}}), \
                 mock.patch.object(jp_dupe_reclaim.jcr, 'master_ready', return_value=True):
                s1 = self.ps.PlayerState.load(path)
                self.assertIn('jp_dupe_reclaim', s1.data)
                ran_at_1 = s1.data['jp_dupe_reclaim']['ran_at']
                baks_1 = [fn for _, _, fns in os.walk(td) for fn in fns if 'bak_pre_dupe_reclaim_' in fn]

                with open(path, 'r', encoding='utf-8') as f:
                    disk_data = json.load(f)
                self.assertIn('jp_dupe_reclaim', disk_data)
                self.assertEqual(disk_data['jp_dupe_reclaim']['ran_at'], ran_at_1)

                s2 = self.ps.PlayerState.load(path)
                self.assertEqual(s2.data['jp_dupe_reclaim']['ran_at'], ran_at_1)
                baks_2 = [fn for _, _, fns in os.walk(td) for fn in fns if 'bak_pre_dupe_reclaim_' in fn]
                self.assertEqual(len(baks_2), len(baks_1))


if __name__ == '__main__':
    unittest.main()
