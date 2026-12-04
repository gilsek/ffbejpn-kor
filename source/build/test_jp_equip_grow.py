"""End-to-end tests for build/engine_overlay/jp_equip_grow.py."""
from __future__ import annotations

import copy
import json
import pathlib
import site
import sys
import tempfile
import time
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import capture_server as cs  # noqa: E402
import exvius_actions as ea  # noqa: E402
import exvius_actions_expedition as eae  # noqa: E402
import exvius_actions_modes as eam  # noqa: E402
import exvius_actions_shops as eas  # noqa: E402
import ffbe_battle as fb  # noqa: E402
import ffbe_pipeline as fpipe  # noqa: E402
import ffbe_player as fp  # noqa: E402
import jp_compat  # noqa: E402
import jp_equip_grow as eg  # noqa: E402
import local_game  # noqa: E402
import player_state as ps  # noqa: E402


ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fb.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)


def _fresh_player() -> ps.PlayerState:
    data = ps.default_state()
    u1 = dict(data['roster'][0])
    # Ensure at least one owned unequipped weapon (Broadsword / Bronze Knife style id from F_EQUIP_ITEM_MST).
    equips = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
    sample_eid = next(iter(equips))
    data['inventory']['equipment'] = [{'item_id': int(sample_eid), 'count': 2}]
    # Ensure no unit holds sample_eid so 2 unequipped copies exist.
    for u in data['roster']:
        eq = u.get('equipment') or {}
        for slot in list(eq):
            if str(eq[slot]) == str(sample_eid):
                eq[slot] = '0'
    player = ps.PlayerState(data, mode='ephemeral')
    player.sample_equip_id = str(sample_eid)
    player.sample_unit_id = str(u1['instance_id'])
    return player


_INITIALIZED = False


def _ensure_installed():
    global _INITIALIZED
    if not _INITIALIZED:
        fp.State.player = _fresh_player()
        jp_compat.install(cs)
        _INITIALIZED = True


class EquipGrowTests(unittest.TestCase):
    def setUp(self):
        _ensure_installed()
        self.player = _fresh_player()
        fp.State.player = self.player
        self.equip_id = self.player.sample_equip_id
        self.unit_id = self.player.sample_unit_id

    def test_01_master_tables_and_70_jp_abilities(self):
        abilities = ps._load_ndjson('F_ABILITY_MST.ndjson', 'Ga5V42LZ')
        ids = eg.all_pool_ids()
        self.assertEqual(len(ids), 70)
        self.assertEqual(len(set(ids)), 70)
        self.assertIn(108302, ids)
        self.assertNotIn(108300, ids)
        missing = [aid for aid in ids if str(aid) not in abilities]
        self.assertEqual(missing, [])

        dungeon_id, floors = eg._area_floors(ps, '786')
        self.assertEqual(dungeon_id, '78601')
        self.assertEqual([str(f['qo3PECw6']) for f in floors], [str(7860101 + i) for i in range(10)])

        banners = ps._load_ndjson('F_BANNER_MST.ndjson', 'fSxqkF10')
        self.assertIn('64017', banners)

    def test_02_serve_event_gate_banner_64017_and_area_786_exclusive(self):
        # Include stale/duplicate EquipGrow rows that must be stripped regardless of archive season.
        seed_spec = {
            '0xkoNP8U': [
                {'uv60hgDW': '3024', 'U9iHsau3': '302401', 'qo3PECw6': '30240101'},
                {'uv60hgDW': '3055', 'U9iHsau3': '305501', 'qo3PECw6': '30550101'},
            ],
            'jBL5XNf6': [{'fSxqkF10': '99999', 'VjJQ51uG': '2020-01-01 00:00:00', 'm8ivD4NX': '2021-01-01 00:00:00'}],
        }
        out = fpipe.serve_event_gate(seed_spec, 'lEHBdOEf')
        gate_areas = {r['uv60hgDW'] for r in out['0xkoNP8U']}
        self.assertIn('786', gate_areas)
        self.assertTrue(eg.OTHER_EQUIP_GROW_AREAS.isdisjoint(gate_areas))
        rows_786 = [r for r in out['0xkoNP8U'] if r['uv60hgDW'] == '786']
        self.assertEqual(len(rows_786), 10)
        self.assertEqual(rows_786[0]['qnUhs32P'], '11')
        self.assertEqual(rows_786[0]['4yT7FUqj'], eg.AREA_ART)
        self.assertEqual(rows_786[0]['oY0vAuE9'], '99')

        sched = {r['fSxqkF10']: r for r in out['jBL5XNf6']}
        self.assertIn('64017', sched)
        _, _, _, s_start, s_end = eg.ensure_season(ps, self.player)
        self.assertEqual(sched['64017']['VjJQ51uG'], eg._fmt_dt(s_start))
        self.assertEqual(sched['64017']['m8ivD4NX'], eg._fmt_dt(s_end))

        # Login carrier 75fYdNxq also receives schedule banner 64017 even without jBL5XNf6 input.
        login_out = fpipe.serve_event_gate({}, '75fYdNxq')
        login_sched = {r['fSxqkF10'] for r in login_out['jBL5XNf6']}
        self.assertIn('64017', login_sched)

    def test_03_entry_and_resume_grant_potions_once(self):
        self.assertEqual(self.player.item_count(23, 270), 0)
        res1 = ea.HANDLERS['U8F0Q25i']({}, {})
        self.assertEqual(self.player.item_count(23, 270), 10)
        self.assertEqual(res1['1P4YjSbT'][0]['qhMKRz81'], '0@7860101')
        self.assertEqual(res1['81kzGcgF'][0]['cEVau7d8'], '1')

        # Re-entering or resuming must not grant another 10 potions.
        res2 = ea.HANDLERS['80R6BXUw']({}, {})
        self.assertEqual(self.player.item_count(23, 270), 10)
        self.assertEqual(res2['1P4YjSbT'][0]['qhMKRz81'], '0@7860101')

    def test_04_weapon_selection_rq5bjde0_does_not_touch_party_slots(self):
        eae._put('party_register', {'slots': {'0:0': {'YLi31qam': '0', 'o0T4S52k': '0', 'Na7YM2v4': 'keep'}}})
        res = ea.HANDLERS['RQ5BjDE0']({}, {'b7Ay4Ju8': [{'Na7YM2v4': self.equip_id, '2A6fYiEC': ''}]})
        self.assertEqual(eg.eg_state(self.player)['selected'], self.equip_id)
        self.assertEqual(eae._store('party_register')['slots']['0:0']['Na7YM2v4'], 'keep')
        proj = self.player.apply_to_reply(res, reply_id='RQ5BjDE0')
        self.assertIn('MBPCGT84', proj)

    def test_05_start_floor_stock_orb_and_retry(self):
        # Cannot start without an equipment selected or provided.
        err = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101'}]})
        self.assertEqual(len(eg.custom_records(self.player)), 0)
        self.assertEqual(self.player.orb_view('equip_grow')[0], 10)
        self.assertIn('bCf65yoK', err)

        ea.HANDLERS['RQ5BjDE0']({}, {'b7Ay4Ju8': [{'Na7YM2v4': self.equip_id, '2A6fYiEC': ''}]})
        start_res = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101'}]})
        self.assertEqual(self.player.orb_view('equip_grow')[0], 9)
        self.assertEqual(start_res['uRZxw78i'][0]['XjLm3Y0r'], str(eg.CUSTOM_OFFSET + 1))
        self.assertEqual(start_res['uRZxw78i'][0]['J1YX9kmM'], self.equip_id)
        self.assertEqual(start_res['uRZxw78i'][0]['cEVau7d8'], '0')
        self.assertTrue(start_res['1P4YjSbT'][0]['aXqD3i9J'].startswith('78601,7860101,1,10,'))
        # Base copy count decreased from 2 -> 1.
        inv_count = next(r['count'] for r in self.player.data['inventory']['equipment'] if str(r['item_id']) == self.equip_id)
        self.assertEqual(inv_count, 1)

        # Retrying same floor while already fighting does not spend a second orb.
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101'}]})
        self.assertEqual(self.player.orb_view('equip_grow')[0], 9)

    def test_06_floor_end_draw_points_and_retry_idempotency(self):
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.equip_id}]})
        plaintext = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '7860101'}],
            'bvd6n4u2': [{'3KJpzuC5': '100-50-0'}],
            '09HRWXDf': [{'f6M1cJgk': '5001:2,5002:1', 'Wdi3MAs2': '100', 'S4U09svH': '0'}],
        })
        spec = {'09HRWXDf': [{}]}
        out1 = fpipe.credit_mission_rewards(plaintext, copy.deepcopy(spec))
        self.assertEqual(eg.eg_state(self.player)['points'], 100 * 1 + 50 * 3)
        self.assertEqual(out1['09HRWXDf'][0]['7a1Ugx4e'], '100')
        self.assertEqual(out1['09HRWXDf'][0]['1UCrP06E'], '150')
        self.assertEqual(out1['81kzGcgF'][0]['cEVau7d8'], '0')
        self.assertEqual(out1['bvd6n4u2'][0]['3KJpzuC5'], '100-50-0')
        cand_str = out1['5yLD4dYI'][0]['UJz5QED2']
        cands = cand_str.split(',')
        self.assertEqual(len(cands), 3)

        # Duplicate MissionEnd must NOT double points and still returns same candidates/result.
        out2 = fpipe.credit_mission_rewards(plaintext, copy.deepcopy(spec))
        self.assertEqual(eg.eg_state(self.player)['points'], 250)
        self.assertEqual(out2['5yLD4dYI'][0]['UJz5QED2'], cand_str)
        self.assertEqual(out2['09HRWXDf'][0]['7a1Ugx4e'], '100')

        # Floor 10 guaranteed rare or unique.
        picks10 = eg.draw('seed-floor-10', 10, 10, [])
        self.assertEqual(len(picks10), 3)
        self.assertTrue(any(rarity in (eg.RARE, eg.UNIQUE) for rarity, _ in picks10))

    def test_07_fix_pick_replace_finish_and_empty_return(self):
        # Complete floor 1, then reject non-offered ability, pick offered ability, replace, and finish on floor 10.
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.equip_id}]})
        end1 = fpipe.credit_mission_rewards(
            json.dumps({'jQsE54Iz': [{'qo3PECw6': '7860101'}], '09HRWXDf': [{}]}),
            {'09HRWXDf': [{}]},
        )
        offered_parts = end1['5yLD4dYI'][0]['UJz5QED2'].split(',')
        picked_id = offered_parts[0].split(':')[-1]

        # Non-offered id is ignored cleanly.
        ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': '24:999999', '6tSP4s8J': '0', 'a1bk2rmo': '1'}]})
        self.assertEqual(eg.eg_state(self.player)['custom'][str(eg.CUSTOM_OFFSET + 1)]['ex_learn'], '')

        # Empty-finish on floor 1 with no ability learned deletes custom equip and returns base copy.
        fin_empty = ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': '', '6tSP4s8J': '1', 'a1bk2rmo': '1'}]})
        self.assertEqual(fin_empty['uRZxw78i'], [])
        self.assertIsNone(eg.eg_state(self.player)['run'])
        self.assertEqual(eg.eg_state(self.player)['custom'], {})
        inv_count = next(r['count'] for r in self.player.data['inventory']['equipment'] if str(r['item_id']) == self.equip_id)
        self.assertEqual(inv_count, 2)

        # Fresh run picking ability and finishing on floor 1.
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.equip_id}]})
        end1b = fpipe.credit_mission_rewards(
            json.dumps({'jQsE54Iz': [{'qo3PECw6': '7860101'}], '09HRWXDf': [{}]}),
            {'09HRWXDf': [{}]},
        )
        picked_id = end1b['5yLD4dYI'][0]['UJz5QED2'].split(',')[0].split(':')[-1]
        fin_kept = ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': f'24:{picked_id}', '6tSP4s8J': '1', 'a1bk2rmo': '1'}]})
        self.assertEqual(fin_kept['uRZxw78i'][0]['cEVau7d8'], '1')
        self.assertEqual(fin_kept['uRZxw78i'][0]['nM63Zvtp'], f'24:{picked_id}')

        # Verify slot replacement helper directly (replace slot 1).
        replaced = eg.apply_pick([100070, 100100, 450800], 108302, 1)
        self.assertEqual(replaced, [100070, 108302, 450800])

    def test_08_keep_before_and_retire_and_continue_retire_rollback(self):
        cid = str(eg.CUSTOM_OFFSET + 1)
        # Create owned custom item (CUSTOM_OFFSET + 1) with 24:100070 first.
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.equip_id}]})
        eg.eg_state(self.player)['run']['ex_learn'] = '24:100070'
        ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': '', '6tSP4s8J': '1', 'a1bk2rmo': '1'}]})
        self.assertEqual(eg.eg_state(self.player)['custom'][cid]['ex_learn'], '24:100070')

        # Re-enter with custom item, mutate ex_learn in run, then retire via v51PM7wj -> rollback to 24:100070.
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': cid}]})
        eg.eg_state(self.player)['run']['ex_learn'] = '24:100070,24:450800'
        ret = ea.HANDLERS['v51PM7wj']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101'}]})
        self.assertIsNone(eg.eg_state(self.player)['run'])
        self.assertEqual(eg.eg_state(self.player)['custom'][cid]['ex_learn'], '24:100070')
        self.assertEqual(ret['uRZxw78i'][0]['cEVau7d8'], '1')

        # Re-enter with custom item, gain 450800, clear floor 1 & start floor 2, then V3CiWT0r -> rollback.
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': cid}]})
        fpipe.credit_mission_rewards(
            json.dumps({'jQsE54Iz': [{'qo3PECw6': '7860101'}], '09HRWXDf': [{}]}),
            {'09HRWXDf': [{}]},
        )
        eg.eg_state(self.player)['run'].update({'phase': 'floor', 'candidates': '', 'ex_learn': '24:100070,24:450800'})
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860102'}]})
        ea.HANDLERS['V3CiWT0r']({}, {'jQsE54Iz': [{'qo3PECw6': '7860102'}]})
        self.assertIsNone(eg.eg_state(self.player)['run'])
        self.assertEqual(eg.eg_state(self.player)['custom'][cid]['ex_learn'], '24:100070')

        # Finishing with a1bk2rmo='2' (keep_before) also rolls back to before_ex_learn.
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': cid}]})
        eg.eg_state(self.player)['run']['ex_learn'] = '24:100070,24:450800'
        ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': '', '6tSP4s8J': '1', 'a1bk2rmo': '2'}]})
        self.assertEqual(eg.eg_state(self.player)['custom'][cid]['ex_learn'], '24:100070')

    def test_09_custom_equip_mbpcgt84_non_pollution_sell_fav_and_validate_state(self):
        cid = str(eg.CUSTOM_OFFSET + 1)
        bad_cid = str(eg.CUSTOM_OFFSET + 999)
        # Create owned custom item (CUSTOM_OFFSET + 1).
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.equip_id}]})
        eg.eg_state(self.player)['run']['ex_learn'] = '24:100070'
        ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': '', '6tSP4s8J': '1', 'a1bk2rmo': '1'}]})

        # Equip custom item via UnitEquipRequest with party type '4'.
        res = ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{'xBi3L6yR': '4', 'r21y0YzS': '0', '93Y6evuT': f'{self.unit_id}:1-{cid}@2-0'}],
        })
        proj = self.player.apply_to_reply(res, reply_id='pB3st6Tg')
        # Server-side equip_item_rows() keeps the worn custom id for internal ownership checks
        # (e.g. party_load gear_left), while wire MBPCGT84 MUST omit custom ids (>= CUSTOM_OFFSET) so the
        # client renders them solely from uRZxw78i without ghost duplicates in EquipGrowEquipListScene.
        mbp = {r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in self.player.equip_item_rows()}
        self.assertEqual(mbp.get(cid), 1)
        self.assertNotIn(cid, {r['J1YX9kmM'] for r in proj['MBPCGT84']})
        self.assertNotIn(cid, {r['J1YX9kmM'] for r in self.player.groups()['MBPCGT84']})
        self.assertNotIn(cid, {str(r['item_id']) for r in self.player.data['inventory']['equipment']})
        self.assertIn(cid, {r['XjLm3Y0r'] for r in proj['uRZxw78i']})
        self.assertNotIn('m9n5WfZC', proj)

        # state_coherence_issues accepts known custom equip ids while still rejecting bogus ids.
        self.assertEqual(ps.state_coherence_issues(self.player.data), [])
        bad = copy.deepcopy(self.player.data)
        bad['roster'][0]['equipment']['1'] = bad_cid
        self.assertTrue(any(bad_cid in issue for issue in ps.state_coherence_issues(bad)))

        # Selling or favouriting a custom equip id does not crash or touch inventory/favourites.
        ea.HANDLERS['d9Si7TYm']({}, {'2tHu3Chy': [{'8X7LwE3r': f'21:{cid}:1', '97h4mIQo': '100'}]})
        self.assertIn(cid, eg.eg_state(self.player)['custom'])
        ea.HANDLERS['cVRHU84e']({}, {'K8pR0Fvb': [{'fW1S9dH0': f'{cid}:1'}]})
        self.assertNotIn(cid, self.player.data.get('inventory_favourites', {}).get('K8pR0Fvb', {}))

    def test_10_party_type_4_edit_groups_and_deck_tag_stripping(self):
        story_active_before = str(self.player.data['party']['active_deck'])
        story_deck1_before = copy.deepcopy(self.player.data['party']['decks'][1]['members'])

        # Edit party type 4 deck 1 and switch type 4 active_deck to 1.
        req_edit = {
            'CN92arJK': [{'xBi3L6yR': '4', '9ze0U6kA': '1', 'r21y0YzS': '1'}],
            '5Eb0Rig6': [{'r21y0YzS': '1', '2A6fYiEC': f'0:0:{self.unit_id}', 'G4L0YIB2': 'IWParty'}],
        }
        fpipe.apply_party_edit(json.dumps(req_edit))
        self.assertEqual(str(self.player.special_party('4')['active_deck']), '1')
        self.assertEqual(self.player.special_party('4')['decks'][1]['name'], 'IWParty')
        self.assertEqual(str(self.player.data['party']['active_deck']), story_active_before)
        self.assertEqual(self.player.data['party']['decks'][1]['members'], story_deck1_before)
        self.assertIs(self.player.battle_party('7860101'), self.player.special_party('4'))

        grp = self.player.groups()
        self.assertIn('m9n5WfZC', grp)
        self.assertIn('2Vpt4r6j', grp)
        self.assertIn('XHDGT97W', grp)
        self.assertEqual(grp['8PEB5o7G'][0]['9ze0U6kA'], '1')

        # UnitEquip & UpdateSwitchInfo strip m9n5WfZC.
        for rid in ('pB3st6Tg', 'mRPo5n2j'):
            projected = self.player.apply_to_reply({'LhVz6aD2': [{}]}, reply_id=rid)
            self.assertNotIn('m9n5WfZC', projected)

        # Save & load slot for party type 4 preserves type 4 and custom equip.
        ea.HANDLERS['CE98eghN']({}, {
            'b7Ay4Ju8': [{
                'o0T4S52k': '0', 'YLi31qam': '0', 'xBi3L6yR': '4', 'r21y0YzS': '0',
                'G4L0YIB2': 'IW-Saved', '2A6fYiEC': f'0:0:{self.unit_id}', 'w1JG7i9j': f'{self.unit_id}:0',
                'XZ4Kh7Ic': '', '93Y6evuT': '', '80NUYFMJ': '', 'nQ1iAGf3': '', '2c8nqLrM': '',
            }],
        })
        load_out = ea.HANDLERS['Q7jV6pno']({}, {'b7Ay4Ju8': [{'o0T4S52k': '0', 'YLi31qam': '0', 'xBi3L6yR': '4', 'r21y0YzS': '0'}]})
        load_proj = self.player.apply_to_reply(load_out, reply_id='Q7jV6pno')
        self.assertIn('m9n5WfZC', load_proj)
        self.assertIn('2Vpt4r6j', load_proj)

    def test_11_shop_use_24_potion_and_23_lapis_refill(self):
        ea.HANDLERS['U8F0Q25i']({}, {})
        self.assertTrue(self.player.spend_orbs('equip_grow', 3))
        self.assertEqual(self.player.orb_view('equip_grow')[0], 7)

        # Shop 24 potion refill.
        pt_use = json.dumps({'L5Nj3cKE': [{'gdR2tJI9': '24', 'Vt2I4RjX': '23:270:1'}]})
        out24 = self.player.apply_shop_use({}, reply_id='73SD2aMR', plaintext=pt_use)
        self.assertEqual(self.player.orb_view('equip_grow')[0], 10)
        self.assertEqual(self.player.item_count(23, 270), 9)
        self.assertEqual(out24['3oU9Ktb7'][0]['9vBE36PW'], '10')

        # Using lapis (shop 23) when already full spends nothing.
        lapis_before = self.player.currencies['lapis_free']
        pt_dia = json.dumps({'L5Nj3cKE': [{'gdR2tJI9': '23'}]})
        self.player.apply_shop_use({}, reply_id='73SD2aMR', plaintext=pt_dia)
        self.assertEqual(self.player.currencies['lapis_free'], lapis_before)

        # Spend orbs then refill with shop 23 (lapis).
        self.assertTrue(self.player.spend_orbs('equip_grow', 2))
        self.player.currencies['lapis_free'] = 500
        self.player.apply_shop_use({}, reply_id='73SD2aMR', plaintext=pt_dia)
        self.assertEqual(self.player.orb_view('equip_grow')[0], 10)
        self.assertLess(self.player.currencies['lapis_free'], 500)

    def test_12_full_10_floor_loop_slot_replace_and_auto_finish(self):
        # Play sequentially from 1F to 10F, filling all 3 slots and replacing slot 1 on wire.
        for floor in range(1, 11):
            mid = str(7860100 + floor)
            op = {'qo3PECw6': mid}
            if floor == 1:
                op['J1YX9kmM'] = self.equip_id
            start_out = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [op]})
            self.assertEqual(start_out['81kzGcgF'][0]['cEVau7d8'], '1')
            end_out = fpipe.credit_mission_rewards(
                json.dumps({'jQsE54Iz': [{'qo3PECw6': mid}], '09HRWXDf': [{}]}),
                {'09HRWXDf': [{}]},
            )
            cands = end_out['5yLD4dYI'][0]['UJz5QED2'].split(',')
            pick_aid = cands[0].split(':')[-1]
            cur_slots = eg.parse_slots(eg.eg_state(self.player)['run']['ex_learn'])
            if 0 not in cur_slots and all(cur_slots):
                ability_arg = f'24:{pick_aid},24:{cur_slots[1]}:1'
            else:
                ability_arg = f'24:{pick_aid}'
            # Even with 6tSP4s8J='0' on floor 10, clearing floor 10 finishes automatically.
            fix_out = ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': ability_arg, '6tSP4s8J': '0', 'a1bk2rmo': '1'}]})
        self.assertIsNone(eg.eg_state(self.player)['run'])
        self.assertEqual(fix_out['uRZxw78i'][0]['cEVau7d8'], '1')
        self.assertEqual(fix_out['1P4YjSbT'][0]['aXqD3i9J'], '')
        final_slots = eg.parse_slots(eg.eg_state(self.player)['custom'][str(eg.CUSTOM_OFFSET + 1)]['ex_learn'])
        self.assertEqual(len([a for a in final_slots if a > 0]), 3)

    def test_13_orb_recover_time_180_seconds(self):
        self.assertEqual(ps.RECOVER_TIME_ARMS_ORB, 180)
        self.assertEqual(ps.ORB_FAMILIES['equip_grow']['recover_time'], 180)

        t0 = float(int(time.time()))
        self.assertTrue(self.player.spend_orbs('equip_grow', 2, now=t0))
        point0, cap0, rest0 = self.player.orb_view('equip_grow', now=t0)
        self.assertEqual((point0, cap0), (8, 10))
        self.assertTrue(0 < rest0 <= 180)

        proj = self.player.apply_to_reply({'3oU9Ktb7': [{}]}, reply_id='U8F0Q25i')
        team_row = proj['3oU9Ktb7'][0]
        self.assertEqual(team_row['9vBE36PW'], '8')
        self.assertTrue(0 < int(team_row['UIL6Ft1T']) <= 180)

        # Before 180s elapsed, still 8 orbs; at +180s, regenerates to 9; at +360s, full (10, rest=0).
        point_mid, _, rest_mid = self.player.orb_view('equip_grow', now=t0 + 179)
        self.assertEqual(point_mid, 8)
        self.assertEqual(rest_mid, 1)
        point_one, _, rest_one = self.player.orb_view('equip_grow', now=t0 + 180)
        self.assertEqual(point_one, 9)
        self.assertEqual(rest_one, 180)
        point_full, _, rest_full = self.player.orb_view('equip_grow', now=t0 + 360)
        self.assertEqual((point_full, rest_full), (10, 0))

    def test_14_preload_strips_unknown_equip_and_preserves_valid_custom_on_load(self):
        eg.install_preload()
        cid = str(eg.CUSTOM_OFFSET + 1)
        bad_cid = str(eg.CUSTOM_OFFSET + 999)
        with tempfile.TemporaryDirectory() as tmp:
            # 1) Save with unknown equipment id (no custom record) loads cleanly and strips only slot 1.
            broken_path = pathlib.Path(tmp) / 'broken.json'
            raw_broken = copy.deepcopy(self.player.data)
            raw_broken['roster'][0]['equipment']['1'] = cid
            raw_broken['roster'][0]['equipment']['2'] = self.equip_id
            broken_path.write_text(json.dumps(ps._serialise(raw_broken)), encoding='utf-8')
            loaded_broken = ps.PlayerState.load(str(broken_path), mode='ephemeral')
            self.assertEqual(loaded_broken.data['roster'][0]['equipment']['1'], '0')
            self.assertEqual(loaded_broken.data['roster'][0]['equipment']['2'], self.equip_id)
            self.assertEqual(ps.state_coherence_issues(loaded_broken.data), [])

            # 2) Save with valid custom equip in exvius_equip_grow.custom keeps it equipped on load.
            ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.equip_id}]})
            eg.eg_state(self.player)['run']['ex_learn'] = '24:100070'
            ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': '', '6tSP4s8J': '1', 'a1bk2rmo': '1'}]})
            self.player.data['roster'][0]['equipment']['1'] = cid
            custom_path = pathlib.Path(tmp) / 'valid_custom.json'
            custom_path.write_text(json.dumps(ps._serialise(self.player.data)), encoding='utf-8')
            loaded_custom = ps.PlayerState.load(str(custom_path), mode='ephemeral')
            self.assertEqual(loaded_custom.data['roster'][0]['equipment']['1'], cid)
            self.assertEqual(ps.state_coherence_issues(loaded_custom.data), [])

            # 2b) Legacy pre-v0.2.0 save with custom id '1000000001' auto-migrates to CUSTOM_OFFSET + 1 on load.
            raw_legacy = copy.deepcopy(self.player.data)
            legacy_rec = raw_legacy['exvius_equip_grow']['custom'].pop(cid)
            raw_legacy['exvius_equip_grow']['custom']['1000000001'] = legacy_rec
            raw_legacy['roster'][0]['equipment']['1'] = '1000000001'
            legacy_path = pathlib.Path(tmp) / 'legacy_custom.json'
            legacy_path.write_text(json.dumps(ps._serialise(raw_legacy)), encoding='utf-8')
            loaded_legacy = ps.PlayerState.load(str(legacy_path), mode='ephemeral')
            self.assertEqual(loaded_legacy.data['roster'][0]['equipment']['1'], cid)
            self.assertIn(cid, loaded_legacy.data['exvius_equip_grow']['custom'])
            self.assertNotIn('1000000001', loaded_legacy.data['exvius_equip_grow']['custom'])
            self.assertEqual(ps.state_coherence_issues(loaded_legacy.data), [])

        # 3) UnitEquipRequest refuses unknown custom and unknown standard equipment ids while returning refresh.
        before = copy.deepcopy(self.player.data['roster'][0]['equipment'])
        for bad_item in (bad_cid, '999999999'):
            res = ea.HANDLERS['pB3st6Tg']({}, {
                'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{self.unit_id}:1-{bad_item}@2-0'}],
            })
            self.assertIn('B71MekS8', res)
            self.assertEqual(self.player.data['roster'][0]['equipment'], before)

    def _start_and_clear_floor(self, mid: str, weapon_id: str | None = None, kills: str = ''):
        op = {'qo3PECw6': mid}
        if weapon_id is not None:
            op['J1YX9kmM'] = weapon_id
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [op]})
        end_plain = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': mid}],
            '09HRWXDf': [{'f6M1cJgk': kills, 'Wdi3MAs2': '50', 'S4U09svH': '0'}],
        })
        end_out = fpipe.reply_pipeline({'09HRWXDf': [{}]}, reply_id='x5Unqg2d', plaintext=end_plain, mid=mid, spec_key='x5Unqg2d')
        pick_aid = end_out['5yLD4dYI'][0]['UJz5QED2'].split(',')[0].split(':')[-1]
        ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': f'24:{pick_aid}', '6tSP4s8J': '0', 'a1bk2rmo': '1'}]})
        return pick_aid

    def test_15_pipeline_retire_on_defeat_does_not_advance_or_offer_pick(self):
        # 1) Fresh weapon: clear 1F + pick ability, start 2F, then retire via full reply_pipeline (v51PM7wj).
        self._start_and_clear_floor('7860101', weapon_id=self.equip_id)
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860102'}]})
        points_before = eg.eg_state(self.player)['points']
        retire_plain = json.dumps({'jQsE54Iz': [{'qo3PECw6': '7860102'}]})
        res = fpipe.reply_pipeline(
            {'LhVz6aD2': [{}]},
            reply_id='v51PM7wj',
            plaintext=retire_plain,
            mid='7860102',
            spec_key='v51PM7wj',
        )
        self.assertIsNone(eg.eg_state(self.player)['run'])
        self.assertEqual(eg.eg_state(self.player)['points'], points_before)
        self.assertEqual(res['81kzGcgF'][0]['cEVau7d8'], '1')
        self.assertEqual(res['1P4YjSbT'][0]['aXqD3i9J'], '')
        self.assertNotIn('5yLD4dYI', res)
        self.assertEqual(res['uRZxw78i'], [])
        self.assertEqual(self.player.data['exvius_repeat']['attempt']['status'], 'retired')
        inv_count = next(r['count'] for r in self.player.data['inventory']['equipment'] if str(r['item_id']) == self.equip_id)
        self.assertEqual(inv_count, 2)

        # 2) Pre-enhanced weapon (1 ability): gain 2nd ability on 1F, lose on 2F -> rolls back to 1st ability.
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.equip_id}]})
        cid2 = str(eg.eg_state(self.player)['run']['custom_id'])
        eg.eg_state(self.player)['run']['ex_learn'] = '24:100070'
        ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': '', '6tSP4s8J': '1', 'a1bk2rmo': '1'}]})
        self._start_and_clear_floor('7860101', weapon_id=cid2)
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860102'}]})
        res2 = fpipe.reply_pipeline(
            {'LhVz6aD2': [{}]},
            reply_id='v51PM7wj',
            plaintext=retire_plain,
            mid='7860102',
            spec_key='v51PM7wj',
        )
        self.assertIsNone(eg.eg_state(self.player)['run'])
        self.assertEqual(res2['81kzGcgF'][0]['cEVau7d8'], '1')
        self.assertEqual(eg.eg_state(self.player)['custom'][cid2]['ex_learn'], '24:100070')

    def test_16_pipeline_continue_retire_spends_100_lapis_and_keeps_abilities(self):
        cid = str(eg.CUSTOM_OFFSET + 1)
        # Create pre-enhanced item (CUSTOM_OFFSET + 1) with 24:100070.
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.equip_id}]})
        eg.eg_state(self.player)['run']['ex_learn'] = '24:100070'
        ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': '', '6tSP4s8J': '1', 'a1bk2rmo': '1'}]})

        # Enter run on custom item, gain 2nd ability on 1F, start 2F, lose & pay 100 lapis via V3CiWT0r.
        aid2 = self._start_and_clear_floor('7860101', weapon_id=cid)
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860102'}]})
        self.player.currencies['lapis_free'] = 250
        self.player.currencies['lapis_paid'] = 0
        cont_plain = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '7860102'}],
            'YEFfeo27': [{'1Zsh27mS': '', '6tSP4s8J': '1', 'a1bk2rmo': '1'}],
        })
        res = fpipe.reply_pipeline(
            {'LhVz6aD2': [{}]},
            reply_id='V3CiWT0r',
            plaintext=cont_plain,
            mid='7860102',
            spec_key='V3CiWT0r',
        )
        self.assertIsNone(eg.eg_state(self.player)['run'])
        self.assertEqual(self.player.currencies['lapis_free'], 150)
        self.assertEqual(res['J3pAG0I5'][0]['T7sah9rc'], '150')
        self.assertEqual(res['81kzGcgF'][0]['cEVau7d8'], '1')
        self.assertEqual(eg.eg_state(self.player)['custom'][cid]['ex_learn'], f'24:100070,24:{aid2}')
        self.assertEqual(self.player.data['exvius_repeat']['attempt']['status'], 'retired')

        # Insufficient lapis (< 100) falls back cleanly to rollback.
        self._start_and_clear_floor('7860101', weapon_id=cid)
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860102'}]})
        self.player.currencies['lapis_free'] = 50
        fpipe.reply_pipeline(
            {'LhVz6aD2': [{}]},
            reply_id='V3CiWT0r',
            plaintext=cont_plain,
            mid='7860102',
            spec_key='V3CiWT0r',
        )
        self.assertEqual(self.player.currencies['lapis_free'], 50)
        self.assertEqual(eg.eg_state(self.player)['custom'][cid]['ex_learn'], f'24:100070,24:{aid2}')

    def test_17_point_milestone_rewards_mailbox_delivery_and_receive(self):
        # Clear 1F with 1 kill -> 150 pt reaches 7000101 (80pt: Rare Ticket x1) & 7000102 (150pt: Fire Cryst x10).
        self.assertEqual(self.player.item_count(23, 50), 0)
        self._start_and_clear_floor('7860101', weapon_id=self.equip_id, kills='5001:1')
        self.assertEqual(eg.eg_state(self.player)['points'], 150)
        claimed = eg.eg_state(self.player)['claimed_rewards']
        self.assertEqual(claimed, ['7000101', '7000102'])

        by_id = {str(m['mail_id']): m for m in self.player.mailbox}
        mid1 = str(eg.MAIL_ID_OFFSET + 7000101)
        mid2 = str(eg.MAIL_ID_OFFSET + 7000102)
        self.assertIn(mid1, by_id)
        self.assertIn(mid2, by_id)

        # Idempotent: calling again issues nothing extra.
        self.assertEqual(eg.credit_point_rewards(ps, self.player), [])

        self.assertEqual(len(self.player.receive_mail(mid1)), 1)
        self.assertEqual(len(self.player.receive_mail(mid2)), 1)
        self.assertEqual(self.player.item_count(23, 50), 1)
        self.assertEqual(self.player.item_count(20, 201000900), 10)

        # High points retroactive delivery on entry (72,000 Bowie Knife + 173,000 ★5 Trust Moogle).
        roster_before = len(self.player.data['roster'])
        eg.eg_state(self.player)['points'] = 173000
        ea.HANDLERS['U8F0Q25i']({}, {})
        self.assertIn('7000140', eg.eg_state(self.player)['claimed_rewards'])
        self.assertIn('7000155', eg.eg_state(self.player)['claimed_rewards'])
        knife_mid = str(eg.MAIL_ID_OFFSET + 7000140)
        moogle_mid = str(eg.MAIL_ID_OFFSET + 7000155)
        self.player.receive_mail(knife_mid)
        self.player.receive_mail(moogle_mid)
        self.assertTrue(any(int(r['item_id']) == 301001700 for r in self.player.data['inventory']['equipment']))
        self.assertEqual(len(self.player.data['roster']), roster_before + 1)
        self.assertEqual(str(self.player.data['roster'][-1]['master_id']), '904000105')

        # Max points (315,000) delivers all 62 tiers of season 1 (70001), auto-advances to season 2,
        # and every delivered season-1 mail is receivable.
        season1_rows = [str(r['rYGk3Q7t']) for r in eg._season_reward_rows(ps, '70001') if str(r.get('rYGk3Q7t', '')).isdigit()]
        self.assertEqual(len(season1_rows), 62)
        eg.eg_state(self.player)['points'] = 315000
        ea.HANDLERS['U8F0Q25i']({}, {})
        self.assertEqual(eg.eg_state(self.player)['season_idx'], 1)
        self.assertEqual(eg.eg_state(self.player)['claimed_rewards'], [])
        for rid in season1_rows:
            mid = str(eg.MAIL_ID_OFFSET + int(rid))
            mail_row = next(m for m in self.player.mailbox if str(m['mail_id']) == mid)
            if not mail_row.get('receive_date'):
                self.assertTrue(len(self.player.receive_mail(mid)) >= 1, f'failed to receive mail {rid}')

    def test_18_webview_pages_cdn_fetch_and_local_game_double_slash(self):
        ea.HANDLERS['U8F0Q25i']({}, {})
        eg.eg_state(self.player)['points'] = 1800
        eg.credit_point_rewards(ps, self.player)

        lg = local_game.LocalGame.__new__(local_game.LocalGame)
        lg.server = cs

        resp1 = lg.request('POST', '/<NOTICE>/lapis/content/howtoplay/howtoplay_bugukyouka.html', b'foo=bar')
        body1 = resp1.body.decode('utf-8')
        self.assertEqual(resp1.status, 200)
        self.assertIn('text/html', resp1.headers['Content-Type'])
        self.assertIn('1,800 pt', body1)
        self.assertIn('10개', body1)
        self.assertIn('레어 소환 티켓', body1)
        self.assertIn('보위 나이프', body1)
        self.assertIn('재앙의 봉신주', body1)
        self.assertIn('신마왕결정', body1)

        resp2 = lg.request('GET', '//lapis/app/php/web/statics/arms_reward.php?EventId=70001')
        body2 = resp2.body.decode('utf-8')
        self.assertEqual(resp2.status, 200)
        self.assertIn('무구강화 달성 보상 현황', body2)
        self.assertIn('1,800 pt', body2)
        self.assertIn('지급 완료', body2)

        with self.assertRaises(ValueError):
            lg.request('GET', '//etc/passwd')

    def test_19_item_sell_plain_item_and_equipment_settle_without_recursion(self):
        items = ps._load_ndjson('F_ITEM_MST.ndjson', 'tL6G9egd')
        item_id = next(iid for iid, row in items.items() if int(row.get('bz6RS3pI') or 0) > 0)
        self.player.grant_item(20, item_id, 3)
        price = int(items[item_id]['bz6RS3pI'])
        gil_before = int(self.player.data['currencies'].get('gil', 0))
        out = ea.HANDLERS['d9Si7TYm']({}, {'2tHu3Chy': [
            {'8X7LwE3r': f'20:{item_id}:1', '97h4mIQo': str(price)}]})
        self.assertIsInstance(out, dict)
        self.assertEqual(self.player.item_count(20, item_id), 2)
        self.assertEqual(int(self.player.data['currencies'].get('gil', 0)), gil_before + price)

        equips = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
        eprice = int(equips[self.equip_id].get('bz6RS3pI') or 0)
        before = next(r['count'] for r in self.player.data['inventory']['equipment']
                      if str(r['item_id']) == self.equip_id)
        out = ea.HANDLERS['d9Si7TYm']({}, {'2tHu3Chy': [
            {'8X7LwE3r': f'21:{self.equip_id}:1', '97h4mIQo': str(eprice)}]})
        self.assertIsInstance(out, dict)
        after = next(r['count'] for r in self.player.data['inventory']['equipment']
                     if str(r['item_id']) == self.equip_id)
        self.assertEqual(after, before - 1)

    def test_20_custom_slot_is_owned_for_the_client_count_and_normal_unequip_still_works(self):
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.equip_id}]})
        eg.eg_state(self.player)['run']['ex_learn'] = '24:100070'
        ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': '', '6tSP4s8J': '1', 'a1bk2rmo': '1'}]})
        cid = str(eg.CUSTOM_OFFSET + 1)
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
            {'xBi3L6yR': '4', 'r21y0YzS': '0', '93Y6evuT': f'{self.unit_id}:1-{cid}@2-{self.equip_id}'}]})
        self.assertEqual(self.player.special_party('4')['deck_equips']['0'][self.unit_id]['equipment'].get('1'), cid)
        # Server-side equip_item_rows() counts worn custom gear as owned (1) for internal checks,
        # while wire groups()['MBPCGT84'] omits it (wire delivery is exclusively via uRZxw78i).
        self.assertEqual({r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in self.player.equip_item_rows()}.get(cid), 1)
        self.assertNotIn(cid, {r['J1YX9kmM'] for r in self.player.groups()['MBPCGT84']})
        # Retaining owned equipment for a party save must not put the synthetic id into the plain bag.
        eae._retain_owned_equipment()
        self.assertNotIn(cid, {str(r['item_id']) for r in self.player.data['inventory']['equipment']})
        # A normal piece still unequips normally while the custom one stays.
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
            {'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{self.unit_id}:1-{cid}@2-0'}]})
        gear = self.player.data['roster'][0]['equipment']
        self.assertEqual(gear.get('1'), cid)
        self.assertEqual(gear.get('2', '0'), '0')

    def test_21_unit_mix_fuses_every_row_of_one_batch(self):
        for _ in range(4):
            self.player.grant_unit('100000102')
        roster = [str(u['instance_id']) for u in self.player.data['roster']]
        self.assertGreaterEqual(len(roster), 5)
        base1, base2, mat1, mat2 = roster[0], roster[1], roster[2], roster[3]
        req = json.dumps({'f08du6EW': [
            {'og2GHy49': base1, 'WbGYcN17': mat1},
            {'og2GHy49': base2, 'WbGYcN17': mat2}]})
        before = len(self.player.data['roster'])
        out = fpipe.serve_unit_mix({}, req)
        self.assertEqual(len(self.player.data['roster']), before - 2)
        rows = out['f08du6EW']
        self.assertEqual([r['og2GHy49'] for r in rows], [base1, base2])
        self.assertEqual({r['WbGYcN17'] for r in rows}, {mat1, mat2})
        units = {r['og2GHy49'] for r in out['B71MekS8']}
        self.assertTrue({mat1, mat2}.isdisjoint(units))
        self.assertIn(base1, units)
        self.assertIn(base2, units)
        for row in rows:
            self.assertGreater(int(row['B6H34Mea']), 0)
            self.assertEqual(row['7UR4J2SE'], '0')      # unit fusion costs no gil (none exists in the binary)
        # A single-row request still takes the shipped path unchanged.
        rest = [str(u['instance_id']) for u in self.player.data['roster']]
        before = len(self.player.data['roster'])
        out = fpipe.serve_unit_mix({}, json.dumps({'f08du6EW': [
            {'og2GHy49': rest[0], 'WbGYcN17': rest[1]}]}))
        self.assertEqual(len(self.player.data['roster']), before - 1)
        self.assertEqual([r['og2GHy49'] for r in out['f08du6EW']], [rest[0]])

    def test_22_unit_equip_nv_plus_materia5_multiform_skin_and_vc(self):
        materia_id = next(iter(ps._load_ndjson('F_MATERIA_MST.ndjson', 'H5jBL0Vf')))
        self.player.grant_item(22, int(materia_id), 1)
        self.player.data['vision_cards'] = [
            {'user_vc_id': '9001', 'vc_id': '500000100', 'level': 1},
            {'user_vc_id': '9002', 'vc_id': '500000200', 'level': 1},
        ]
        # Equip 5th materia slot, multi-form skin '0|0', and VC '0-9001|0-9002'.
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [{
            'xBi3L6yR': '1', 'r21y0YzS': '0',
            '93Y6evuT': f'{self.unit_id}:1-0',
            '80NUYFMJ': f'{self.unit_id}:1-0@2-0@3-0@4-0@5-{materia_id}',
            'nQ1iAGf3': f'{self.unit_id}:0-9001|0-9002',
            '2c8nqLrM': f'{self.unit_id}:0|0',
        }]})
        u = self.player.data['roster'][0]
        self.assertEqual(len(u['materia']), 5)
        self.assertEqual(u['materia'][4], materia_id)
        self.assertEqual(u['vision_card'], '0-9001')
        self.assertEqual(u['shift_vision_card'], '0-9002')
        self.assertEqual(u['skin_id'], '0|0')

        # Unequip VC with '1-0|0-0' clears both forms without error.
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [{
            'xBi3L6yR': '1', 'r21y0YzS': '0',
            'nQ1iAGf3': f'{self.unit_id}:1-0|0-0',
        }]})
        self.assertEqual(u['vision_card'], '')
        self.assertEqual(u['shift_vision_card'], '')

    def test_23_party_load_preserves_vision_cards_for_regular_and_type4(self):
        self.player.grant_unit('100000102')
        u1 = str(self.player.data['roster'][0]['instance_id'])
        u2 = str(self.player.data['roster'][1]['instance_id'])
        self.player.data['vision_cards'] = [
            {'user_vc_id': '9101', 'vc_id': '500000100', 'level': 1},
            {'user_vc_id': '9102', 'vc_id': '500000200', 'level': 1},
        ]
        self.player.data['roster'][0]['vision_card'] = '0-9101'
        self.player.data['roster'][1]['vision_card'] = '0-9102'

        # Regular party (type 1): save u1 with 0-9101, then load; both u1 and non-party u2 keep VCs.
        ea.HANDLERS['CE98eghN']({}, {'b7Ay4Ju8': [{
            'o0T4S52k': '0', 'YLi31qam': '1', 'xBi3L6yR': '1', 'r21y0YzS': '0',
            'G4L0YIB2': 'Saved1', '2A6fYiEC': f'0:0:{u1}', 'w1JG7i9j': f'{u1}:0',
            'XZ4Kh7Ic': '', '93Y6evuT': '', '80NUYFMJ': '',
            'nQ1iAGf3': f'{u1}:0-9101', '2c8nqLrM': '',
        }]})
        # Also test unowned VC is stripped while owned VC stays.
        self.player.data['roster'][1]['shift_vision_card'] = '0-999999'
        out1 = ea.HANDLERS['Q7jV6pno']({}, {'b7Ay4Ju8': [
            {'o0T4S52k': '0', 'YLi31qam': '1', 'xBi3L6yR': '1', 'r21y0YzS': '0'}]})
        proj1 = self.player.apply_to_reply(out1, reply_id='Q7jV6pno')
        self.assertEqual(self.player.data['roster'][0]['vision_card'], '0-9101')
        self.assertEqual(self.player.data['roster'][1]['vision_card'], '0-9102')
        self.assertEqual(self.player.data['roster'][1]['shift_vision_card'], '')
        rows1 = {r['og2GHy49']: r['nQ1iAGf3'] for r in proj1['TJ9eL80N']}
        self.assertEqual(rows1[u1], '0-9101')

        # Party type 4: save and load preserves 0-9101 and deduplicates duplicate VCs.
        ea.HANDLERS['CE98eghN']({}, {'b7Ay4Ju8': [{
            'o0T4S52k': '0', 'YLi31qam': '2', 'xBi3L6yR': '4', 'r21y0YzS': '0',
            'G4L0YIB2': 'Saved4', '2A6fYiEC': f'0:0:{u1}', 'w1JG7i9j': f'{u1}:0',
            'XZ4Kh7Ic': '', '93Y6evuT': '', '80NUYFMJ': '',
            'nQ1iAGf3': f'{u1}:0-9101', '2c8nqLrM': '',
        }]})
        sp4 = self.player.special_party('4')
        sp4.setdefault('deck_equips', {}).setdefault('0', {})[u2] = {'vision_card': '0-9101'}  # duplicate of u1's VC
        ea.HANDLERS['Q7jV6pno']({}, {'b7Ay4Ju8': [
            {'o0T4S52k': '0', 'YLi31qam': '2', 'xBi3L6yR': '4', 'r21y0YzS': '0'}]})
        self.assertEqual(sp4['deck_equips']['0'][u1]['vision_card'], '0-9101')
        self.assertEqual(sp4['deck_equips']['0'][u2]['vision_card'], '')

    def test_24_type4_beast_deck_edit_projection_and_tag_stripping(self):
        beast_id = next(iter(ps._load_ndjson('F_BEAST_MST.ndjson', 'Iwfx42Wo')))
        self.player.data.setdefault('beasts', []).append({'esper_id': int(beast_id), 'rarity': 3, 'level': 1, 'exp': 0})
        req_edit = {
            'CN92arJK': [{'xBi3L6yR': '4', '9ze0U6kA': '0', 'r21y0YzS': '0'}],
            '5Eb0Rig6': [{'r21y0YzS': '0', '2A6fYiEC': f'0:0:{self.unit_id}', 'G4L0YIB2': 'IWBeast'}],
            '49rQB3fP': [{'r21y0YzS': '0', 'XZ4Kh7Ic': f'0:{beast_id},1:0,2:0,3:0,4:0'}],
        }
        fpipe.apply_party_edit(json.dumps(req_edit))
        self.assertEqual(self.player.special_party('4')['beast_decks']['0'], [int(beast_id), 0, 0, 0, 0])
        sp4 = self.player.special_party_groups('4')
        self.assertEqual(sp4['XHDGT97W'][0]['XZ4Kh7Ic'], f'0:{beast_id},1:0,2:0,3:0,4:0')

        sw = self.player.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='mRPo5n2j')
        for tag in ('m9n5WfZC', '2Vpt4r6j', 'XHDGT97W', '49rQB3fP'):
            self.assertNotIn(tag, sw)
        eq = self.player.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='pB3st6Tg')
        for tag in ('m9n5WfZC', 'XHDGT97W', '49rQB3fP'):
            self.assertNotIn(tag, eq)
        pe = self.player.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='TS5Dx9aZ')
        for tag in ('2Vpt4r6j', 'TJ9eL80N'):
            self.assertNotIn(tag, pe)
        self.assertIn('49rQB3fP', pe)

    def test_25_special_party_empty_equip_does_not_wipe_story_loadout(self):
        # 1. EquipGrowEntryRequest initializes party type 4 and projects 2Vpt4r6j / XHDGT97W.
        entry_out = ea.HANDLERS['U8F0Q25i']({}, {})
        entry_proj = self.player.apply_to_reply(entry_out, reply_id='U8F0Q25i')
        self.assertIn('4', self.player.data['party']['special'])
        self.assertIn('2Vpt4r6j', entry_proj)
        self.assertIn('XHDGT97W', entry_proj)

        # 2. Equip gear + VC on self.unit_id via Story party '1'.
        self.player.data['vision_cards'] = [{'user_vc_id': '9201', 'vc_id': '500000100', 'level': 1}]
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [{
            'xBi3L6yR': '1', 'r21y0YzS': '0',
            '93Y6evuT': f'{self.unit_id}:1-{self.equip_id}@2-0',
            'nQ1iAGf3': f'{self.unit_id}:0-9201',
        }]})
        u = self.player.data['roster'][0]
        self.assertEqual(u['equipment']['1'], self.equip_id)
        self.assertEqual(u['vision_card'], '0-9201')

        # 3. Single pB3st6Tg with Story node ('1') + empty special node ('4') keeps gear & VC.
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
            {
                'xBi3L6yR': '1', 'r21y0YzS': '0',
                '93Y6evuT': f'{self.unit_id}:1-{self.equip_id}@2-0',
                'nQ1iAGf3': f'{self.unit_id}:0-9201',
            },
            {
                'xBi3L6yR': '4', 'r21y0YzS': '0',
                '93Y6evuT': f'{self.unit_id}:1-0@2-0@3-0@4-0@5-0@6-0',
                '80NUYFMJ': f'{self.unit_id}:1-0@2-0@3-0@4-0',
                'nQ1iAGf3': f'{self.unit_id}:0-0',
                '2c8nqLrM': f'{self.unit_id}:0',
            },
        ]})
        self.assertEqual(u['equipment']['1'], self.equip_id)
        self.assertEqual(u['vision_card'], '0-9201')

        # 4. Standalone empty special node ('4') does not wipe existing gear & VC.
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [{
            'xBi3L6yR': '4', 'r21y0YzS': '0',
            '93Y6evuT': f'{self.unit_id}:1-0@2-0@3-0@4-0@5-0@6-0',
            'nQ1iAGf3': f'{self.unit_id}:0-0',
        }]})
        self.assertEqual(u['equipment']['1'], self.equip_id)
        self.assertEqual(u['vision_card'], '0-9201')

        # 5. Explicit unequip in Story party ('1') still clears gear & VC.
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [{
            'xBi3L6yR': '1', 'r21y0YzS': '0',
            '93Y6evuT': f'{self.unit_id}:1-0@2-0@3-0@4-0@5-0@6-0',
            'nQ1iAGf3': f'{self.unit_id}:0-0',
        }]})
        self.assertEqual(u['equipment']['1'], '0')
        self.assertEqual(u['vision_card'], '')

    def test_26_beast_deck_5slot_with_special_kind_and_vc_formats(self):
        beast_id = next(iter(ps._load_ndjson('F_BEAST_MST.ndjson', 'Iwfx42Wo')))
        self.player.data.setdefault('beasts', []).append({'esper_id': int(beast_id), 'rarity': 3, 'level': 1, 'exp': 0})

        # 5-slot 49rQB3fP arriving with CN92arJK.xBi3L6yR='7' (Companion/Friend party) must persist
        # to special_party('7')['beast_decks']['0'] WITHOUT polluting story player.data['beast_decks'].
        story_beasts_before = copy.deepcopy(self.player.data['beast_decks'])
        req_sp7 = json.dumps({
            'CN92arJK': [{'xBi3L6yR': '7', '9ze0U6kA': '0', 'r21y0YzS': '0'}],
            '5Eb0Rig6': [{'r21y0YzS': '0', '2A6fYiEC': f'0:0:{self.unit_id}', 'G4L0YIB2': 'PARTY1'}],
            '49rQB3fP': [{'r21y0YzS': '0', 'XZ4Kh7Ic': f'0:{beast_id},1:0,2:0,3:0,4:0'}],
        })
        fpipe.apply_party_edit(req_sp7)
        self.assertEqual(self.player.special_party('7')['beast_decks']['0'], [int(beast_id), 0, 0, 0, 0])
        self.assertTrue(self.player.special_party('7').get('user_edited'))
        self.assertEqual(self.player.data['beast_decks'], story_beasts_before)

        # Also verify via full TS5Dx9aZ reply_pipeline with xBi3L6yR='7'.
        req_sp7_slot1 = json.dumps({
            'CN92arJK': [{'xBi3L6yR': '7', '9ze0U6kA': '0', 'r21y0YzS': '0'}],
            '5Eb0Rig6': [{'r21y0YzS': '0', '2A6fYiEC': f'0:0:{self.unit_id}', 'G4L0YIB2': 'PARTY1'}],
            '49rQB3fP': [{'r21y0YzS': '0', 'XZ4Kh7Ic': f'0:0,1:{beast_id},2:0,3:0,4:0'}],
        })
        ts5_out = fpipe.reply_pipeline({'LhVz6aD2': [{}]}, reply_id='TS5Dx9aZ', plaintext=req_sp7_slot1, mid=None, spec_key='TS5Dx9aZ')
        self.assertEqual(self.player.special_party('7')['beast_decks']['0'], [0, int(beast_id), 0, 0, 0])
        self.assertEqual(self.player.data['beast_decks'], story_beasts_before)
        rebh = next(r for r in ts5_out['REbh19u0'] if r['r21y0YzS'] == '0')
        self.assertEqual(rebh['XZ4Kh7Ic'], f'0:0,1:{beast_id},2:0,3:0,4:0')

        # 5-slot 49rQB3fP for Story party ('1') without 5Eb0Rig6 persists to story beast_decks only.
        fpipe.apply_party_edit(json.dumps({
            'CN92arJK': [{'xBi3L6yR': '1', '9ze0U6kA': '0', 'r21y0YzS': '0'}],
            '49rQB3fP': [{'r21y0YzS': '0', 'XZ4Kh7Ic': f'0:{beast_id},1:0,2:0,3:0,4:0'}],
        }))
        self.assertEqual(self.player.data['beast_decks']['0'], [int(beast_id), 0, 0, 0, 0])
        self.assertEqual(self.player.special_party('7')['beast_decks']['0'], [0, int(beast_id), 0, 0, 0])

        # Vision card formats: <slot>-<user_vc_id>, <user_vc_id>-<vc_id>, <slot>-<user_vc_id>-<vc_id>.
        self.player.data['vision_cards'] = [{'user_vc_id': '9301', 'vc_id': '500000100', 'level': 1}]
        u = self.player.data['roster'][0]
        for fmt in ('0-9301', '9301-500000100', '0-9301-500000100'):
            ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [{
                'xBi3L6yR': '1', 'r21y0YzS': '0',
                'nQ1iAGf3': f'{self.unit_id}:{fmt}',
            }]})
            self.assertEqual(u['vision_card'], fmt)

        # Unowned VC is still rejected and does not overwrite existing VC.
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [{
            'xBi3L6yR': '1', 'r21y0YzS': '0',
            'nQ1iAGf3': f'{self.unit_id}:999999-888888',
        }]})
        self.assertEqual(u['vision_card'], '0-9301-500000100')

    def test_27_custom_wire_filtering_and_off_slot_party_load_preservation(self):
        import jp_login_bonus

        # Ensure a second roster unit exists outside the saved party slot.
        if len(self.player.data['roster']) < 2:
            self.player.grant_unit('100000102')
        u_in_slot = self.player.data['roster'][0]
        u_off_slot = self.player.data['roster'][1]
        uid_in = str(u_in_slot['instance_id'])
        uid_off = str(u_off_slot['instance_id'])

        # Create owned custom weapon 1000000001 and equip it on the off-slot unit in story party.
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.equip_id}]})
        eg.eg_state(self.player)['run']['ex_learn'] = '24:100070'
        ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': '', '6tSP4s8J': '1', 'a1bk2rmo': '1'}]})
        cid = str(eg.CUSTOM_OFFSET + 1)
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
            {'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{uid_off}:1-{cid}@2-0'}]})
        self.assertEqual(u_off_slot['equipment']['1'], cid)

        # Save a regular (party type 1) slot containing ONLY u_in_slot, then load it.
        ea.HANDLERS['CE98eghN']({}, {'b7Ay4Ju8': [{
            'YLi31qam': '1', 'o0T4S52k': '0', 'xBi3L6yR': '1', 'r21y0YzS': '0',
            '2A6fYiEC': f'0:0:{uid_in}', '93Y6evuT': f'{uid_in}:1-0', '80NUYFMJ': '',
            'XZ4Kh7Ic': '', 'G4L0YIB2': 'SlotA', 'w1JG7i9j': '', '2c8nqLrM': '', 'nQ1iAGf3': '',
        }]})
        load_res = ea.HANDLERS['Q7jV6pno']({}, {'b7Ay4Ju8': [{
            'YLi31qam': '1', 'o0T4S52k': '0', 'xBi3L6yR': '1', 'r21y0YzS': '0',
        }]})
        proj = self.player.apply_to_reply(load_res, reply_id='Q7jV6pno')

        # Off-slot unit MUST retain its custom weapon (not stripped to '0' by upstream gear_left).
        self.assertEqual(u_off_slot['equipment']['1'], cid)
        # Wire MBPCGT84 must NOT contain the custom id, while uRZxw78i MUST carry it.
        self.assertNotIn(cid, {r['J1YX9kmM'] for r in proj.get('MBPCGT84', [])})
        self.assertIn(cid, {r['XjLm3Y0r'] for r in proj.get('uRZxw78i', [])})

        # jp_login_bonus._credit_groups(player, {21}) must also omit custom ids from MBPCGT84.
        lb_groups = jp_login_bonus._credit_groups(self.player, {21})
        self.assertNotIn(cid, {r['J1YX9kmM'] for r in lb_groups.get('MBPCGT84', [])})

    def test_28_rare_vs_unique_draw_odds_distribution(self):
        rare_set = set(eg.POOL['rare'])
        unique_set = set(eg.POOL['unique'])

        # 8-10F normal slots (floor 8 of 10): 0% NORMAL, RARE (665/1000) vs UNIQUE (335/1000) (~2:1).
        r_cnt = u_cnt = 0
        trials = 1000
        for i in range(trials):
            for rar, aid in eg.draw(f'v0119-f8-{i}', 8, 10, ()):
                self.assertIn(rar, (eg.RARE, eg.UNIQUE))
                if aid in rare_set:
                    r_cnt += 1
                elif aid in unique_set:
                    u_cnt += 1
        self.assertGreater(r_cnt, u_cnt * 1.6)

        # 10F draws guarantee at least one special (RARE or UNIQUE) and keep RARE:UNIQUE near 70:30.
        f10_r = f10_u = 0
        for i in range(trials):
            picks = eg.draw(f'v0119-f10-{i}', 10, 10, ())
            self.assertTrue(any(rar in (eg.RARE, eg.UNIQUE) for rar, _ in picks))
            for _rar, aid in picks:
                if aid in rare_set:
                    f10_r += 1
                elif aid in unique_set:
                    f10_u += 1
        ratio_r = f10_r / (f10_r + f10_u)
        self.assertGreater(ratio_r, 0.62)
        self.assertLess(ratio_r, 0.78)


if __name__ == '__main__':
    res = unittest.main(verbosity=2, exit=False)
    if not res.result.wasSuccessful():
        sys.exit(1)
    print('ALL JP EQUIP GROW TESTS PASSED')
