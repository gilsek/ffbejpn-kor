"""Unit tests for Colosseum JP fixes, Brave 260000420 / drop table cleanup, Doors in shop, and 1x4bG2J8 rewards.

Run: python -I -X utf8 build/test_colosseum_doors_brave.py
"""
from __future__ import annotations

import copy
import json
import os
import pathlib
import site
import sys
import time
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

os.environ['MST_DIR'] = str(JP_MST)
os.environ['TEXT_DIR'] = str(JP_ENGINE / 'static' / 'text_decoded')
sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import capture_server as cs  # noqa: E402
import exvius_actions as ea  # noqa: E402
import exvius_colosseum as ec  # noqa: E402
import exvius_repeat as er  # noqa: E402
import exvius_rewards as erw  # noqa: E402
import exvius_shop_catalogue as sc  # noqa: E402
import ffbe_battle as fb  # noqa: E402
import ffbe_pipeline as fpipe  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state as fs  # noqa: E402
import jp_compat  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)
jp_compat.install(cs)

DOOR_IDS = [f'903001{s}{t:02d}' for s in range(1, 7) for t in (1, 2)]
SEAL_ROOM_KEYS = (
    ('500000001', '적섬의 열쇠'),
    ('500000002', '황섬의 열쇠'),
    ('500000003', '녹섬의 열쇠'),
    ('500000004', '청섬의 열쇠'),
    ('500000005', '자섬의 열쇠'),
)


def _fresh_player(mode: str = 'live') -> ps.PlayerState:
    p = ps.PlayerState(ps.default_state(), mode=mode)
    fs.State.player = p
    return p


def _clear_req(mid: str, cleared: bool = True, story_scene: bool = False) -> str:
    body = {
        'jQsE54Iz': [{'qo3PECw6': str(mid)}],
        '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
    }
    if not story_scene:
        body['2urzfX6d'] = [{'69ieJGhD': '1:1001:1' if cleared else ''}]
    return json.dumps(body)


def _set_zero_clsm_orbs(p: ps.PlayerState) -> None:
    now_iso = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    p.data.setdefault('orbs', {})['clsm'] = {'point': 0, 'anchor_utc': now_iso}


class TestColosseumFixes(unittest.TestCase):
    def test_01_handlers_wrapped_and_start_bypasses_arena_orbs(self):
        handlers = ea._all_handlers()
        for rid in ('4uCSA3ko', '3zgbapQ7', 'Un16HuNI'):
            self.assertTrue(getattr(handlers[rid], '_jp_clsm_safe', False), f'{rid} not wrapped')

        p = _fresh_player()
        _set_zero_clsm_orbs(p)
        self.assertEqual(p.orb_view('clsm')[0], 0)
        # Arena still cannot spend 'clsm' orbs when 0.
        self.assertFalse(p.spend_orbs('clsm', 1))

        # Colosseum lottery + start succeeds with 0 Arena orbs, spawns encounter, and syncs JP NRG=5.
        p.data['rank']['nrg'] = 41
        lot_req = {'wPBq3it9': [{'i5pd8xr3': '10101'}]}
        lot_out = handlers['Un16HuNI'](None, lot_req)
        self.assertIsInstance(lot_out, dict)
        self.assertIn('y35YvQjZ', lot_out)

        start_req = {'wPBq3it9': [{'i5pd8xr3': '10101', 'Jnt7cCV5': '0'}]}
        start_out = handlers['4uCSA3ko'](None, start_req)
        self.assertIsInstance(start_out, dict)
        self.assertIn('y35YvQjZ', start_out)
        self.assertIn('bV34YIJQ', start_out)
        self.assertEqual(p.orb_view('clsm')[0], 0)
        self.assertEqual(p.data['rank']['nrg'], 36)
        self.assertEqual(start_out['3oU9Ktb7'][0]['B6kyCQ9M'], '36')

        # Retrying start while the battle is already active must NOT deduct another 5 NRG.
        start_retry = handlers['4uCSA3ko'](None, start_req)
        self.assertIn('y35YvQjZ', start_retry)
        self.assertEqual(p.data['rank']['nrg'], 36)

        # When Arena orbs are 5 and NRG < 5, Colosseum start still succeeds without blocking or underflow
        # and does NOT decrement Arena orbs.
        p.data['orbs']['clsm'] = {'point': 5, 'anchor_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
        p.data['rank']['nrg'] = 3
        end_req = {'wPBq3it9': [{'i5pd8xr3': '10101', 'VR3DuS2M': '2'}]}
        handlers['3zgbapQ7'](None, end_req)
        handlers['Un16HuNI'](None, lot_req)
        start_out2 = handlers['4uCSA3ko'](None, start_req)
        self.assertIn('y35YvQjZ', start_out2)
        self.assertEqual(p.orb_view('clsm')[0], 5)
        self.assertEqual(p.data['rank']['nrg'], 3)
        # Arena spending still decrements normally outside Colosseum.
        self.assertTrue(p.spend_orbs('clsm', 1))
        self.assertEqual(p.orb_view('clsm')[0], 4)

    def test_02_start_guard_recovers_missing_selection_and_blocks_encounterless_start(self):
        handlers = ea._all_handlers()
        p = _fresh_player()
        _set_zero_clsm_orbs(p)

        # Calling start without lottery first on an unlocked round auto-picks an encounter.
        start_out = handlers['4uCSA3ko'](None, {'wPBq3it9': [{'i5pd8xr3': '10101', 'Jnt7cCV5': '0'}]})
        self.assertIsInstance(start_out, dict)
        self.assertIn('y35YvQjZ', start_out)

        # Calling start on a locked round must NEVER return an encounter-less battle start reply.
        locked_out = handlers['4uCSA3ko'](None, {'wPBq3it9': [{'i5pd8xr3': '30101', 'Jnt7cCV5': '0'}]})
        self.assertTrue(locked_out is None or 'pZY6Vw70' not in locked_out)

    def test_03_grade3_jp_masters_vc_reward_and_no_305xx_progression(self):
        p = _fresh_player()
        rnd_mst = ps._load_ndjson('F_CLSM_ROUND_MST.ndjson', 'LiQ36UFf')
        prog_mst = ps._load_ndjson('F_CLSM_PROGRESS_MST.ndjson', 'i5pd8xr3')

        # 30501..30505 absent in JP client .dat -> removed in-memory; 30405 terminates at '0'.
        self.assertEqual(prog_mst['30405']['ewPqs8h6'], '0')
        for removed in ('30501', '30502', '30503', '30504', '30505'):
            self.assertNotIn(removed, prog_mst)
            self.assertNotIn(removed, rnd_mst)

        # Every Grade 3 JP round 30101..30405 has valid parseable, creditable JP rewards.
        for rid, (want_first, want_rep) in jp_compat._JP_CLSM_GRADE3_REWARDS.items():
            row = rnd_mst[rid]
            self.assertEqual(row['1x4bG2J8'], want_first)
            self.assertEqual(row['dX6cor8j'], want_rep)
            for col in ('1x4bG2J8', 'dX6cor8j'):
                parsed = erw.parse(row[col])
                self.assertTrue(parsed, f'empty reward on {rid}.{col}')
                for item in parsed:
                    self.assertTrue(p._can_credit(item), f'uncreditable {rid}.{col}: {item}')

        # Boss clear on 30105 grants 5-field JP Vision Card 27:900020101:1:100:1 + 4hPYneL3 projection.
        handlers = ea._all_handlers()
        model = ec._state()
        model['unlocked'].extend(['30105', '30405'])
        model['highest'] = '30105'
        ec._progress(model, '30105')['points'] = 1000
        ec._progress(model, '30405')['points'] = 1000
        ec._save(model)

        _set_zero_clsm_orbs(p)
        vc_before = len(p.data.get('vision_cards') or [])
        handlers['Un16HuNI'](None, {'wPBq3it9': [{'i5pd8xr3': '30105'}]})
        s1 = handlers['4uCSA3ko'](None, {'wPBq3it9': [{'i5pd8xr3': '30105', 'Jnt7cCV5': '0'}]})
        self.assertIn('y35YvQjZ', s1)
        e1 = handlers['3zgbapQ7'](None, {'wPBq3it9': [{'i5pd8xr3': '30105', 'VR3DuS2M': '2'}]})
        self.assertIsInstance(e1, dict)
        self.assertIn('4hPYneL3', e1)
        self.assertEqual(len(p.data['vision_cards']), vc_before + 1)
        self.assertEqual(p.data['vision_cards'][-1]['vc_id'], '900020101')
        self.assertEqual(p.data['vision_cards'][-1]['level'], 1)
        self.assertIn('30201', ec._state()['unlocked'])

        # Repeat boss clear on 30105 credits JP repeat reward 20:201000900:55:100.
        item_before = p.item_count(20, 201000900)
        handlers['Un16HuNI'](None, {'wPBq3it9': [{'i5pd8xr3': '30105'}]})
        handlers['4uCSA3ko'](None, {'wPBq3it9': [{'i5pd8xr3': '30105', 'Jnt7cCV5': '0'}]})
        handlers['3zgbapQ7'](None, {'wPBq3it9': [{'i5pd8xr3': '30105', 'VR3DuS2M': '2'}]})
        self.assertEqual(p.item_count(20, 201000900), item_before + 55)

        # Boss clear on 30405 grants VC 900020101 and does NOT unlock nonexistent 30501.
        model = ec._state()
        model['highest'] = '30405'
        ec._save(model)
        handlers['Un16HuNI'](None, {'wPBq3it9': [{'i5pd8xr3': '30405'}]})
        handlers['4uCSA3ko'](None, {'wPBq3it9': [{'i5pd8xr3': '30405', 'Jnt7cCV5': '0'}]})
        e30405 = handlers['3zgbapQ7'](None, {'wPBq3it9': [{'i5pd8xr3': '30405', 'VR3DuS2M': '2'}]})
        self.assertIn('4hPYneL3', e30405)
        self.assertEqual(len(p.data['vision_cards']), vc_before + 2)
        after_model = ec._state()
        self.assertEqual(after_model['highest'], '30405')
        self.assertNotIn('30501', after_model['unlocked'])

    def test_04_legacy_save_30501_sanitized(self):
        p = _fresh_player()
        p.data['exvius_colosseum'] = {
            'highest': '30501',
            'unlocked': ['10101', '30405', '30501'],
            'rounds': {'10101': {'points': 0, 'battles': 0, 'wins': 0, 'boss_wins': 0, 'selection': None},
                       '30405': {'points': 1000, 'battles': 10, 'wins': 10, 'boss_wins': 1, 'selection': None},
                       '30501': {'points': 0, 'battles': 0, 'wins': 0, 'boss_wins': 0, 'selection': None}},
            'sequence': 10,
            'active': {'id': 10, 'progress': '30501', 'boss': False, 'group_id': '1'},
        }
        sanitized = ec._state()
        self.assertEqual(sanitized['highest'], '30405')
        self.assertNotIn('30501', sanitized['unlocked'])
        self.assertNotIn('30501', sanitized['rounds'])
        self.assertIsNone(sanitized['active'])


class TestBraveAndShops(unittest.TestCase):
    def test_01_dungeon_key_drop_table_skips_chronicle_medals(self):
        jp_compat._DUNGEON_KEY_DROPS_CACHE.clear()
        table = jp_compat._dungeon_key_drop_table()
        # Dungeon 700201 has 4TMf2Kjy = '20:235036700,20:260000290'; mission 70020101 must resolve to 260000290.
        self.assertTrue(table.get('70020101', '').startswith('20:260000290:'), table.get('70020101'))
        # Dungeon 701001 has 4TMf2Kjy = '20:235045400,20:260000390'; mission 70100101 must resolve to 260000390.
        self.assertTrue(table.get('70100101', '').startswith('20:260000390:'), table.get('70100101'))

    def test_02_brave_and_all_12_doors_in_shops_and_purchasable(self):
        p = _fresh_player()
        p.currencies['gil'] = 10_000_000
        p.grant_item(20, 106211240, 500)

        details, products, offers = sc.catalogue()
        by_did = {d['3X1gLufw']: d for d in details}
        self.assertIn('1500059', by_did)  # Gil Shop
        self.assertIn('1500218', by_did)  # Raid Coin Exchange preserved
        self.assertIn('1500016', by_did)  # Red Star Quartz Exchange
        self.assertEqual(by_did['1500016']['0GgK6ytT'], '20:106211240')

        gil_prods = {p_row['P4puB2ch'].split(':')[0] + ':' + p_row['P4puB2ch'].split(':')[1]: p_row
                     for p_row in products if p_row['3X1gLufw'] == '1500059'}
        rsq_prods = {p_row['P4puB2ch'].split(':')[0] + ':' + p_row['P4puB2ch'].split(':')[1]: p_row
                     for p_row in products if p_row['3X1gLufw'] == '1500016'}

        # Brave 260000420 present in Gil shop, unlimited, purchasable.
        self.assertIn('20:260000420', gil_prods)
        brave_prod = gil_prods['20:260000420']
        self.assertEqual(brave_prod['uYcL8IQ1'], '-1')
        buy = ea._all_handlers()['W58vo4Hp']
        gil_before = p.currencies['gil']
        out_brave = buy({}, {'4mrD6JuA': [{'jPV7Xc4N': brave_prod['jPV7Xc4N'], 'Qy5EvcK1': '5'}]})
        self.assertIn('4owH1uT2', out_brave)
        self.assertEqual(p.item_count(20, 260000420), 5)
        self.assertEqual(p.currencies['gil'], gil_before - int(brave_prod['e4mG8jTc']) * 5)

        # All 12 Door units present & purchasable in BOTH Gil Shop and Red Star Quartz Exchange.
        for uid in DOOR_IDS:
            key = '10:' + uid
            self.assertIn(key, gil_prods, f'{key} missing from Gil shop')
            self.assertIn(key, rsq_prods, f'{key} missing from Red Star Quartz shop')

            roster_before = len(p.data['roster'])
            g_prod = gil_prods[key]
            g_out = buy({}, {'4mrD6JuA': [{'jPV7Xc4N': g_prod['jPV7Xc4N'], 'Qy5EvcK1': '1'}]})
            self.assertIn('4owH1uT2', g_out)
            self.assertEqual(len(p.data['roster']), roster_before + 1)
            self.assertEqual(str(p.data['roster'][-1]['master_id']), uid)

            rsq_before = p.item_count(20, 106211240)
            r_prod = rsq_prods[key]
            r_out = buy({}, {'4mrD6JuA': [{'jPV7Xc4N': r_prod['jPV7Xc4N'], 'Qy5EvcK1': '1'}]})
            self.assertIn('4owH1uT2', r_out)
            self.assertEqual(len(p.data['roster']), roster_before + 2)
            self.assertEqual(str(p.data['roster'][-1]['master_id']), uid)
            self.assertEqual(p.item_count(20, 106211240), rsq_before - int(r_prod['e4mG8jTc']))

    def test_03_seal_room_keys_in_gil_shop_and_purchasable(self):
        p = _fresh_player()
        p.currencies['gil'] = 1_000_000

        _, products, _ = sc.catalogue()
        labels = sc.labels()
        gil_prods = {
            p_row['P4puB2ch'].split(':')[0] + ':' + p_row['P4puB2ch'].split(':')[1]: p_row
            for p_row in products if p_row['3X1gLufw'] == '1500059'
        }
        buy = ea._all_handlers()['W58vo4Hp']

        for kid, expected_ko in SEAL_ROOM_KEYS:
            key = '20:' + kid
            self.assertIn(key, gil_prods, f'{key} missing from Gil shop')
            prod = gil_prods[key]
            self.assertEqual(prod['uYcL8IQ1'], '-1', f'{key} must be unlimited')
            self.assertEqual(labels[prod['jPV7Xc4N']]['name'], expected_ko)

            qty = 3
            before_cnt = p.item_count(20, int(kid))
            before_gil = p.currencies['gil']
            out = buy({}, {'4mrD6JuA': [{'jPV7Xc4N': prod['jPV7Xc4N'], 'Qy5EvcK1': str(qty)}]})
            self.assertIn('4owH1uT2', out)
            self.assertEqual(p.item_count(20, int(kid)), before_cnt + qty)
            self.assertEqual(p.currencies['gil'], before_gil - int(prod['e4mG8jTc']) * qty)


class TestMissionClear1x4Rewards(unittest.TestCase):
    def _run_clear(self, mid: str, *, cleared: bool = True, story_scene: bool = False,
                   existing_reb: str = '', via_pipeline: bool = False) -> dict:
        p = fs.State.player
        er.begin_attempt(p, mid)
        spec = {'09HRWXDf': [{'REB5tAL9': existing_reb} if existing_reb else {}]}
        req = _clear_req(mid, cleared=cleared, story_scene=story_scene)
        if via_pipeline:
            return fpipe.reply_pipeline(spec, 'x5Unqg2d', req, str(mid), f'x5Unqg2d@{mid}')
        return er.repeat_challenge_rewards(spec, str(mid), req)

    def test_01_1x4_not_injected_into_9BetM2Ds(self):
        for mid in ('9050105', '9020382'):
            spec = {'y35YvQjZ': [{'qo3PECw6': mid, '6v7y3QcJ': '1'}]}
            out = fb.roll_drops(spec, mid=mid, is_battle_bundle=True)
            row = out['y35YvQjZ'][0]
            self.assertEqual(str(row.get('9BetM2Ds') or ''), '', f'{mid} must not inject 1x4bG2J8 into 9BetM2Ds')

    def test_02_chamber_of_challenges_doors_and_red_star_quartz_repeatable(self):
        p = _fresh_player()
        # 9050105 (gQR24kST=8): 10:903001401:1:100:1,10:903001401:1:100:1 (Mini Def Door x2)
        doors_before = sum(1 for u in p.data['roster'] if str(u['master_id']) == '903001401')
        out1 = self._run_clear('9050105', via_pipeline=True)
        doors_after1 = sum(1 for u in p.data['roster'] if str(u['master_id']) == '903001401')
        self.assertEqual(doors_after1, doors_before + 2)
        self.assertIn('0@10:903001401:1@0,0@10:903001401:1@0', out1['09HRWXDf'][0].get('REB5tAL9', ''))
        self.assertIn('B71MekS8', out1)
        self.assertEqual(sum(1 for u in out1['B71MekS8'] if u.get('3HriTp6B') == '903001401'), doors_after1)

        # Duplicate MissionEnd without a new begin_attempt must NOT double-credit.
        dup_out = er.repeat_challenge_rewards({'09HRWXDf': [{}]}, '9050105', _clear_req('9050105'))
        self.assertEqual(sum(1 for u in p.data['roster'] if str(u['master_id']) == '903001401'), doors_after1)
        self.assertNotIn('REB5tAL9', dup_out['09HRWXDf'][0])

        # Second real clear repeats Door rewards!
        out2 = self._run_clear('9050105', via_pipeline=True)
        self.assertEqual(sum(1 for u in p.data['roster'] if str(u['master_id']) == '903001401'), doors_before + 4)
        self.assertIn('0@10:903001401:1@0,0@10:903001401:1@0', out2['09HRWXDf'][0].get('REB5tAL9', ''))

        # 9020382 (gQR24kST=8): 20:106211240:40:100 (Red Star Quartz x40)
        rsq_before = p.item_count(20, 106211240)
        out_r1 = self._run_clear('9020382', via_pipeline=True)
        self.assertEqual(p.item_count(20, 106211240), rsq_before + 40)
        self.assertIn('0@20:106211240:40@0', out_r1['09HRWXDf'][0].get('REB5tAL9', ''))
        self.assertIn('0dNXQa3R', out_r1)
        self.assertTrue(any(r.get('tL6G9egd') == '106211240' and int(r.get('Qy5EvcK1')) == rsq_before + 40
                            for r in out_r1['0dNXQa3R']))

        out_r2 = self._run_clear('9020382', via_pipeline=True)
        self.assertEqual(p.item_count(20, 106211240), rsq_before + 80)
        self.assertIn('0@20:106211240:40@0', out_r2['09HRWXDf'][0].get('REB5tAL9', ''))

    def test_03_lapis_and_3field_item_repeatable_and_preserves_existing_reb(self):
        p = _fresh_player()
        # 1110103 (gQR24kST=0): 50:0:100:100 (Lapis x100) + preserves existing challenge REB5tAL9.
        lapis0 = p.currencies['lapis_free']
        out1 = self._run_clear('1110103', existing_reb='0@50:1:30@0')
        self.assertGreaterEqual(p.currencies['lapis_free'], lapis0 + 100)
        reb1 = out1['09HRWXDf'][0].get('REB5tAL9', '')
        self.assertTrue(reb1.startswith('0@50:1:30@0,'), reb1)
        self.assertTrue(reb1.endswith('0@50:1:100@0'), reb1)
        self.assertIn('J3pAG0I5', out1)
        self.assertIn('3oU9Ktb7', out1)

        lapis1 = p.currencies['lapis_free']
        out2 = self._run_clear('1110103')
        self.assertGreaterEqual(p.currencies['lapis_free'], lapis1 + 100)
        self.assertIn('0@50:1:100@0', out2['09HRWXDf'][0].get('REB5tAL9', ''))

        # 9110101 (gQR24kST=9): 3-field item '20:290060100:20' is repeatable.
        cnt0 = p.item_count(20, 290060100)
        out_i1 = self._run_clear('9110101')
        self.assertEqual(p.item_count(20, 290060100), cnt0 + 20)
        self.assertIn('0@20:290060100:20@0', out_i1['09HRWXDf'][0].get('REB5tAL9', ''))
        self.assertIn('0dNXQa3R', out_i1)

        out_i2 = self._run_clear('9110101')
        self.assertEqual(p.item_count(20, 290060100), cnt0 + 40)
        self.assertIn('0@20:290060100:20@0', out_i2['09HRWXDf'][0].get('REB5tAL9', ''))

    def test_04_onetime_equip_moogle_emblem_non_duplication_and_failed_battle(self):
        p = _fresh_player()

        # Failed battle (cleared=False) must NOT grant anything or mark claims.
        equip_before = next((int(r['Qy5EvcK1']) for r in p.equip_item_rows() if r['J1YX9kmM'] == '404000600'), 0)
        out_fail = self._run_clear('7050102', cleared=False)
        self.assertNotIn('REB5tAL9', out_fail['09HRWXDf'][0])
        self.assertNotIn('7050102:0', p.data.get('exvius_mission_1x4_claims', []))

        # 1) 7050102: 4-field equip '21:404000600:1:100' -> one-time only.
        out_e1 = self._run_clear('7050102')
        equip_after1 = next((int(r['Qy5EvcK1']) for r in p.equip_item_rows() if r['J1YX9kmM'] == '404000600'), 0)
        self.assertEqual(equip_after1, equip_before + 1)
        self.assertIn('0@21:404000600:1@0', out_e1['09HRWXDf'][0].get('REB5tAL9', ''))
        self.assertIn('MBPCGT84', out_e1)
        self.assertIn('7050102:0', p.data['exvius_mission_1x4_claims'])

        out_e2 = self._run_clear('7050102')
        equip_after2 = next((int(r['Qy5EvcK1']) for r in p.equip_item_rows() if r['J1YX9kmM'] == '404000600'), 0)
        self.assertEqual(equip_after2, equip_after1)
        self.assertNotIn('0@21:404000600:1@0', out_e2['09HRWXDf'][0].get('REB5tAL9', ''))

        # 2) 1910805: 7-field trust moogle '10:904000105:1:100:1:0:100000006' -> one-time only.
        moogle_before = sum(1 for u in p.data['roster'] if str(u['master_id']) == '904000105')
        out_m1 = self._run_clear('1910805')
        moogle_after1 = sum(1 for u in p.data['roster'] if str(u['master_id']) == '904000105')
        self.assertEqual(moogle_after1, moogle_before + 1)
        self.assertIn('0@10:904000105:1@0', out_m1['09HRWXDf'][0].get('REB5tAL9', ''))
        self.assertIn('B71MekS8', out_m1)
        self.assertIn('1910805:0', p.data['exvius_mission_1x4_claims'])

        out_m2 = self._run_clear('1910805')
        self.assertEqual(sum(1 for u in p.data['roster'] if str(u['master_id']) == '904000105'), moogle_after1)
        self.assertNotIn('0@10:904000105:1@0', out_m2['09HRWXDf'][0].get('REB5tAL9', ''))

        # 3) 33010306 (gQR24kST='5' story cutscene): 3-field emblem '26:4000499:1' -> one-time only + 3Ys8WPS6.
        out_emb1 = self._run_clear('33010306', story_scene=True, via_pipeline=True)
        self.assertIn('0@26:4000499:1@0', out_emb1['09HRWXDf'][0].get('REB5tAL9', ''))
        self.assertIn('3Ys8WPS6', out_emb1)
        self.assertTrue(any(str(r.get('0w6XzofV')) == '4000499' for r in out_emb1['3Ys8WPS6']))
        self.assertIn('33010306:0', p.data['exvius_mission_1x4_claims'])

        out_emb2 = self._run_clear('33010306', story_scene=True, via_pipeline=True)
        self.assertNotIn('0@26:4000499:1@0', out_emb2['09HRWXDf'][0].get('REB5tAL9', ''))

        # 4) 4021117 (gQR24kST='5'): 5-field VC '27:100005201:1:100:1' -> one-time only + 4hPYneL3.
        vc0 = len(p.data.get('vision_cards') or [])
        out_vc1 = self._run_clear('4021117', story_scene=True, via_pipeline=True)
        self.assertEqual(len(p.data.get('vision_cards') or []), vc0 + 1)
        self.assertIn('0@27:100005201:1@0', out_vc1['09HRWXDf'][0].get('REB5tAL9', ''))
        self.assertIn('4hPYneL3', out_vc1)
        self.assertIn('4021117:0', p.data['exvius_mission_1x4_claims'])

        out_vc2 = self._run_clear('4021117', story_scene=True, via_pipeline=True)
        self.assertEqual(len(p.data.get('vision_cards') or []), vc0 + 1)
        self.assertNotIn('0@27:100005201:1@0', out_vc2['09HRWXDf'][0].get('REB5tAL9', ''))

        # 5) 9111405 (gQR24kST='9'): 9-field STMR moogle '10:906000103:1:100:1:0:0:0:1100024605' -> one-time only.
        stmr_before = sum(1 for u in p.data['roster'] if str(u['master_id']) == '906000103')
        out_s1 = self._run_clear('9111405')
        self.assertEqual(sum(1 for u in p.data['roster'] if str(u['master_id']) == '906000103'), stmr_before + 1)
        self.assertIn('0@10:906000103:1@0', out_s1['09HRWXDf'][0].get('REB5tAL9', ''))
        self.assertIn('B71MekS8', out_s1)
        self.assertIn('9111405:0', p.data['exvius_mission_1x4_claims'])

        out_s2 = self._run_clear('9111405')
        self.assertEqual(sum(1 for u in p.data['roster'] if str(u['master_id']) == '906000103'), stmr_before + 1)
        self.assertNotIn('0@10:906000103:1@0', out_s2['09HRWXDf'][0].get('REB5tAL9', ''))

    def test_05_mode_finish_preserves_1x4_and_mode_challenge_reb_without_duplication(self):
        import exvius_actions_modes as eam

        p = _fresh_player()
        mid = '10000101'  # Survival mission
        missions = ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
        mrow = missions[mid]
        orig_1x4 = mrow.get('1x4bG2J8')
        mrow['1x4bG2J8'] = '20:106211240:40:100'
        chal_rows = ps._load_ndjson('F_CHALLENGE_MST.ndjson', None)['__rows__']
        # Mode-only challenge row paid by eam._challenges (not in disk CHALLENGE_MST) so _finish
        # exercises BOTH _credit_mission_clear_1x4 AND _challenges writing REB5tAL9 in one call.
        mode_chal = {
            'qo3PECw6': mid, 'V36ygRYs': '99999901', 'Pzn5h0Ga': '68', 'dX6cor8j': '20:106213260:3',
        }
        chal_rows.append(mode_chal)
        try:
            rsq_before = p.item_count(20, 106211240)
            chal_before = p.item_count(20, 106213260)

            er.begin_attempt(p, mid)
            f = {
                'active': {
                    'mission': mid, 'dungeon': str(mrow['U9iHsau3']), 'area': str(mrow['uv60hgDW']),
                    'sequence': 1, 'helper': '', 'operation': {}, 'carry': [],
                },
                'groups': {},
            }
            req = {
                'jQsE54Iz': [{'qo3PECw6': mid}],
                '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
                '2urzfX6d': [{'69ieJGhD': '1:1001:1'}],
            }
            self.assertTrue(eam._finish('survival', f, req, switches=False))
            self.assertEqual(p.item_count(20, 106211240), rsq_before + 40)
            # Disk challenges 100001010 & 100001013 (+2) + mode_chal 99999901 (+3) = +5
            self.assertEqual(p.item_count(20, 106213260), chal_before + 5)
            tokens1 = [t for t in f['last_end']['result'][0].get('REB5tAL9', '').split(',') if t]
            self.assertEqual(tokens1.count('0@20:106211240:40@0'), 1, tokens1)
            self.assertEqual(tokens1.count('20:106213260:3'), 1, tokens1)

            # Second clear: mode challenge already paid (no new mode reward), 1x4bG2J8 repeatable token
            # must still be preserved exactly once (no duplication).
            er.begin_attempt(p, mid)
            f['active'] = {
                'mission': mid, 'dungeon': str(mrow['U9iHsau3']), 'area': str(mrow['uv60hgDW']),
                'sequence': 2, 'helper': '', 'operation': {}, 'carry': [],
            }
            self.assertTrue(eam._finish('survival', f, req, switches=False))
            self.assertEqual(p.item_count(20, 106211240), rsq_before + 80)
            self.assertEqual(p.item_count(20, 106213260), chal_before + 5)
            tokens2 = [t for t in f['last_end']['result'][0].get('REB5tAL9', '').split(',') if t]
            self.assertEqual(tokens2, ['0@20:106211240:40@0'])

            # Direct _challenges check: overlapping token already in base_result is not duplicated.
            p.data['progress']['paid_challenges'][mid].discard('99999901')
            p.data['progress']['cleared_challenges'][mid].discard('99999901')
            merged = eam._challenges(
                mid, f['last_end'], req,
                base_result=[{'REB5tAL9': '0@20:106211240:40@0,20:106213260:3'}],
            )
            tokens3 = [t for t in merged[0].get('REB5tAL9', '').split(',') if t]
            self.assertEqual(tokens3, ['0@20:106211240:40@0', '20:106213260:3'])
        finally:
            chal_rows.remove(mode_chal)
            if orig_1x4 is None:
                mrow.pop('1x4bG2J8', None)
            else:
                mrow['1x4bG2J8'] = orig_1x4


if __name__ == '__main__':
    unittest.main(verbosity=2)
