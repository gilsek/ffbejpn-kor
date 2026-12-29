from __future__ import annotations

import copy
import json
import os
import pathlib
import site
import sys
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'build'))
from common_inputs import upstream_server  # noqa: E402

OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = upstream_server()
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

os.environ['MST_DIR'] = str(JP_MST)
sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER), str(REPO / 'tools'), str(REPO / 'tools' / 'vendor')]

import capture_server as cs  # noqa: E402
import exvius_actions as ea  # noqa: E402
import exvius_actions_arena as eaa  # noqa: E402
import exvius_arena as ar  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state as fs  # noqa: E402
import jp_compat  # noqa: E402
import jp_equip_grow as eg  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)
jp_compat.install(cs)


def _fresh_player(mode: str = 'live') -> ps.PlayerState:
    p = ps.PlayerState(ps.default_state(), mode=mode)
    fs.State.player = p
    return p


class MultiPartyEquipAndArenaTests(unittest.TestCase):
    def test_equip_rows_emit_for_all_decks_with_single_vc(self):
        p = _fresh_player()
        decks = p.data['party']['decks']
        self.assertGreaterEqual(len(decks), 2)
        u0 = p.data['roster'][0]
        u0['equipment'] = {'1': '301000100'}
        u0['vision_card'] = '400000100-1'
        u0['shift_vision_card'] = '400000200-1'
        if len(p.data['roster']) > 1:
            decks[1]['members'] = [{'member_type': 1, 'disp_order': 0, 'instance_id': str(p.data['roster'][1]['instance_id'])}]

        rows = p._equip_rows()
        active_id = str(p.data['party']['active_deck'])
        by_deck = {}
        for r in rows:
            by_deck.setdefault(str(r['r21y0YzS']), []).append(r)

        self.assertIn(active_id, by_deck)
        self.assertEqual(len(by_deck[active_id]), len(p.data['roster']))
        u0_row = next((r for r in by_deck[active_id] if str(r['og2GHy49']) == str(u0['instance_id'])), None)
        self.assertIsNotNone(u0_row)
        self.assertNotIn('|', str(u0_row.get('nQ1iAGf3', '')))
        if len(p.data['roster']) > 1:
            d1_id = str(decks[1]['id'])
            self.assertIn(d1_id, by_deck)
            u1_row = next((r for r in by_deck[d1_id] if str(r['og2GHy49']) == str(p.data['roster'][1]['instance_id'])), None)
            self.assertIsNotNone(u1_row)

        if len(p.data['roster']) > 1 and len(decks) > 2:
            u1_id = str(p.data['roster'][1]['instance_id'])
            p.data['roster'][1]['equipment'] = {}
            p.data['roster'][1]['materia'] = []
            p.data['roster'][1]['vision_card'] = ''
            p.data['roster'][1].pop('shift_equipment', None)
            p.data['roster'][1].pop('shift_materia', None)
            p.data['roster'][1].pop('shift_vision_card', None)
            p.data['roster'][1].pop('skin_id', None)
            rows2 = p._equip_rows()
            d2_ids = {str(r['og2GHy49']) for r in rows2 if str(r['r21y0YzS']) == str(decks[2]['id'])}
            d1_ids = {str(r['og2GHy49']) for r in rows2 if str(r['r21y0YzS']) == str(decks[1]['id'])}
            self.assertIn(u1_id, d1_ids)
            if all(str(m.get('instance_id')) != u1_id for m in decks[2].get('members') or []):
                self.assertNotIn(u1_id, d2_ids)

    def test_is_need_validate_request_handler(self):
        pf = _fresh_player(mode='frozen')
        pf.dirty = False
        out_f = ea.HANDLERS['er5xMIj6']({'TEAYk6R1': []}, {})
        self.assertIsInstance(out_f, dict)
        self.assertFalse(pf.dirty)

        _fresh_player(mode='live')
        out = ea.HANDLERS['er5xMIj6']({'TEAYk6R1': []}, {})
        self.assertIsInstance(out, dict)
        for tag in ('yT12twnc', 'h5zN9MvP', 'g4Pu8oUt', 'UC91b2Vj', 'IqkX0gV1', 'Bin1S0Wc'):
            self.assertIn(tag, out, f'er5xMIj6 missing {tag}')

    def test_arena_party_edit_does_not_overwrite_normal_party(self):
        p = _fresh_player()
        normal_before = copy.deepcopy(p.data['party']['decks'])
        normal_active_before = p.data['party']['active_deck']

        p2 = p.special_party('2')
        self.assertGreaterEqual(len(p2['decks']), 2)
        d1 = p2['decks'][1]
        iid = str(p.data['roster'][0]['instance_id'])
        req = json.dumps({
            'CN92arJK': [{'r21y0YzS': str(d1['id']), 'igrz05CY': str(d1['id']), 'xBi3L6yR': '2'}],
            '5Eb0Rig6': [{'r21y0YzS': str(d1['id']), 'G4L0YIB2': 'Arena2Custom',
                          '2A6fYiEC': f'1:0:{iid}', 'w1JG7i9j': f'{iid}:1'}],
            '49rQB3fP': [{'r21y0YzS': str(d1['id']), 'XZ4Kh7Ic': '0:0,1:0,2:0,3:0,4:0'}],
        })
        fp.apply_party_edit(req)

        self.assertEqual(p.data['party']['decks'], normal_before)
        self.assertEqual(p.data['party']['active_deck'], normal_active_before)

        p2_after = p.special_party('2')
        self.assertEqual(str(p2_after['active_deck']), str(d1['id']))
        self.assertEqual(p2_after['decks'][1]['name'], 'Arena2Custom')
        self.assertEqual(p2_after['decks'][1]['members'], [{'member_type': 1, 'disp_order': 0, 'instance_id': iid}])
        self.assertEqual(p2_after['decks'][1].get('brave_shift', {}).get(iid), 1)
        self.assertEqual(p2_after.get('beast_decks', {}).get(str(d1['id'])), [0, 0, 0, 0, 0])

        pf = _fresh_player(mode='frozen')
        pf.dirty = False
        _ = pf.special_party('2')
        self.assertFalse(pf.dirty)

    def test_groups_and_reply_projection_tags(self):
        p = _fresh_player()
        p.special_party('2')['active_deck'] = 1
        groups = p.groups()
        self.assertIn('UC91b2Vj', groups)
        self.assertIn('IqkX0gV1', groups)
        self.assertIn('Bin1S0Wc', groups)
        self.assertEqual(groups['8PEB5o7G'][0]['igrz05CY'], '1')

        sw_reply = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='mRPo5n2j')
        for tag in ('UC91b2Vj', 'IqkX0gV1', 'Bin1S0Wc'):
            self.assertNotIn(tag, sw_reply)

        eq_reply = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='pB3st6Tg')
        self.assertNotIn('UC91b2Vj', eq_reply)
        self.assertNotIn('Bin1S0Wc', eq_reply)
        self.assertIn('IqkX0gV1', eq_reply)

        pe_reply = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='TS5Dx9aZ')
        self.assertNotIn('IqkX0gV1', pe_reply)
        self.assertIn('UC91b2Vj', pe_reply)

        p.data.setdefault('exvius_party_register', {})['last_load'] = {'party_type': '2'}
        ld_reply = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='Q7jV6pno')
        self.assertIn('UC91b2Vj', ld_reply)
        self.assertIn('IqkX0gV1', ld_reply)
        self.assertIn('Bin1S0Wc', ld_reply)
        self.assertNotIn('5Eb0Rig6', ld_reply)

    def test_arena_party_selector_reads_special_party_2(self):
        p = _fresh_player()
        u0 = p.data['roster'][0]
        p2 = p.special_party('2')
        p2['active_deck'] = p2['decks'][1]['id']
        p2['decks'][1]['members'] = [{'member_type': 1, 'disp_order': 0, 'instance_id': str(u0['instance_id'])}]
        p.data['party']['decks'][1]['members'] = []
        units = ar._party()
        self.assertEqual([str(u['instance_id']) for u in units], [str(u0['instance_id'])])

    def test_shared_single_copy_and_custom_weapon_across_decks_isolated(self):
        p = _fresh_player()
        u0 = p.data['roster'][0]
        u1 = p.data['roster'][1]
        u0['equipment'] = {}
        u1['equipment'] = {}
        uid0, uid1 = str(u0['instance_id']), str(u1['instance_id'])
        p.data['party']['decks'][0]['members'] = [{'member_type': 1, 'disp_order': 0, 'instance_id': uid0}]
        p.data['party']['decks'][1]['members'] = [{'member_type': 1, 'disp_order': 0, 'instance_id': uid1}]
        p.data.setdefault('inventory', {}).setdefault('equipment', []).append({'item_id': '302000100', 'count': 1})
        cid = str(eg.CUSTOM_OFFSET + 1)
        p.data.setdefault('exvius_equip_grow', {}).setdefault('custom', {})[cid] = {
            'base_id': '302000100', 'ex_learn': '',
        }

        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{uid0}:1-302000100@2-{cid}'}],
        })
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '1', '93Y6evuT': f'{uid1}:1-302000100@2-{cid}'}],
        })

        for active in (0, 1):
            p.data['party']['active_deck'] = active
            rows = p._equip_rows()
            d0 = {r['og2GHy49']: r['93Y6evuT'] for r in rows if r['r21y0YzS'] == '0'}
            d1 = {r['og2GHy49']: r['93Y6evuT'] for r in rows if r['r21y0YzS'] == '1'}
            self.assertIn(f'1-302000100@2-{cid}', d0.get(uid0, ''))
            self.assertNotIn('302000100', d0.get(uid1, ''))
            self.assertIn(f'1-302000100@2-{cid}', d1.get(uid1, ''))
            self.assertNotIn('302000100', d1.get(uid0, ''))

        p.data['party']['decks'][0]['members'].append({'member_type': 0, 'disp_order': 1, 'instance_id': uid1})
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{uid1}:1-{cid}'}],
        })
        d0_after = {r['og2GHy49']: r['93Y6evuT'] for r in p._equip_rows() if r['r21y0YzS'] == '0'}
        self.assertNotIn(cid, d0_after.get(uid1, ''))

    def test_multi_deck_semicolon_unit_equip_request(self):
        p = _fresh_player()
        uid0 = str(p.data['roster'][0]['instance_id'])
        p.data.setdefault('inventory', {}).setdefault('equipment', []).extend([
            {'item_id': '302000100', 'count': 1},
            {'item_id': '404000200', 'count': 1},
        ])
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{
                'xBi3L6yR': '1',
                'r21y0YzS': '0;1',
                '93Y6evuT': f'{uid0}:1-302000100;{uid0}:3-404000200',
            }],
        })
        rows = p._equip_rows()
        d0 = next(r for r in rows if r['r21y0YzS'] == '0' and r['og2GHy49'] == uid0)
        d1 = next(r for r in rows if r['r21y0YzS'] == '1' and r['og2GHy49'] == uid0)
        self.assertTrue(d0['93Y6evuT'].startswith('1-302000100@'))
        self.assertIn('3-404000200', d1['93Y6evuT'])

    def test_special_party_unequip_all_leaves_normal_party_intact(self):
        p = _fresh_player()
        uid0 = str(p.data['roster'][0]['instance_id'])
        p.data.setdefault('inventory', {}).setdefault('equipment', []).append({'item_id': '302000100', 'count': 1})
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{uid0}:1-302000100'}],
        })
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '2', 'r21y0YzS': '0', '93Y6evuT': f'{uid0}:1-302000100'}],
        })
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '2', 'r21y0YzS': '0', '93Y6evuT': f'{uid0}:1-0@2-0@3-0@4-0@5-0@6-0'}],
        })
        norm_d0 = next(r for r in p._equip_rows() if r['r21y0YzS'] == '0' and r['og2GHy49'] == uid0)
        arena_d0 = next(r for r in p._equip_rows(p.special_party('2')) if r['r21y0YzS'] == '0' and r['og2GHy49'] == uid0)
        self.assertTrue(norm_d0['93Y6evuT'].startswith('1-302000100@'))
        self.assertTrue(arena_d0['93Y6evuT'].startswith('1-0@'))

    def test_arena_party_save_and_load_isolated_from_normal_party(self):
        p = _fresh_player()
        uid0 = str(p.data['roster'][0]['instance_id'])
        uid1 = str(p.data['roster'][1]['instance_id'])
        p.data.setdefault('inventory', {}).setdefault('equipment', []).extend([
            {'item_id': '302000100', 'count': 1},
            {'item_id': '404000200', 'count': 1},
        ])
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{uid0}:1-302000100'}],
        })
        normal_decks_before = copy.deepcopy(p.data['party']['decks'])

        save_out = ea.HANDLERS['CE98eghN']({}, {'b7Ay4Ju8': [{
            'o0T4S52k': '0', 'YLi31qam': '0', 'xBi3L6yR': '2', 'r21y0YzS': '1',
            'G4L0YIB2': 'ArenaSlot1', '2A6fYiEC': f'1:0:{uid1}',
            '93Y6evuT': f'{uid1}:3-404000200', '80NUYFMJ': '', 'nQ1iAGf3': '', 'XZ4Kh7Ic': '0:0,1:0,2:0,3:0,4:0',
        }]})
        self.assertIn('0wV1vDmK', save_out)

        load_out = ea.HANDLERS['Q7jV6pno']({}, {'b7Ay4Ju8': [{
            'o0T4S52k': '0', 'YLi31qam': '0', 'xBi3L6yR': '2', 'r21y0YzS': '1',
        }]})
        self.assertIn('0wV1vDmK', load_out)
        self.assertEqual(p.data['exvius_party_register']['last_load']['party_type'], '2')
        self.assertEqual(p.data['party']['decks'], normal_decks_before)
        norm_d0 = next(r for r in p._equip_rows() if r['r21y0YzS'] == '0' and r['og2GHy49'] == uid0)
        self.assertTrue(norm_d0['93Y6evuT'].startswith('1-302000100@'))
        arena_d1 = next(r for r in p._equip_rows(p.special_party('2')) if r['r21y0YzS'] == '1' and r['og2GHy49'] == uid1)
        self.assertIn('3-404000200', arena_d1['93Y6evuT'])

    def test_rb_entry_iqk_uses_special_party_2_gear(self):
        p = _fresh_player()
        uid0 = str(p.data['roster'][0]['instance_id'])
        p.data.setdefault('inventory', {}).setdefault('equipment', []).extend([
            {'item_id': '302000100', 'count': 1},
            {'item_id': '404000200', 'count': 1},
        ])
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{uid0}:1-302000100'}],
        })
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '2', 'r21y0YzS': '0', '93Y6evuT': f'{uid0}:3-404000200'}],
        })
        out = eaa.HANDLERS['f8kXGWy0']({}, {})
        self.assertIn('IqkX0gV1', out)
        iqk_d0 = next(r for r in out['IqkX0gV1'] if r['r21y0YzS'] == '0' and r['og2GHy49'] == uid0)
        self.assertIn('3-404000200', iqk_d0['93Y6evuT'])

    def test_deck_equips_lifecycle_and_no_active_truncation(self):
        import jp_equip_grow as eg
        p = _fresh_player()
        uid0 = str(p.data['roster'][0]['instance_id'])
        p.data.setdefault('inventory', {}).setdefault('equipment', []).append({'item_id': '302000100', 'count': 1})
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{uid0}:1-302000100'}],
        })
        active_rows = [r for r in p._equip_rows() if r['r21y0YzS'] == '0']
        self.assertEqual(len(active_rows), len(p.data['roster']))

        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '1', '93Y6evuT': f'{uid0}:1-302000100'}],
        })
        self.assertGreaterEqual(eg._worn_equip_counts(p).get('302000100', 0), 1)

        p.data['party']['deck_equips']['1'][uid0]['equipment']['2'] = '1000009999'
        norm = ps._normalise(copy.deepcopy(p.data))
        self.assertEqual(norm['party']['deck_equips']['1'][uid0]['equipment'].get('2'), '0')


if __name__ == '__main__':
    unittest.main(verbosity=2)
