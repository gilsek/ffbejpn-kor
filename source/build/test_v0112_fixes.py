"""Adversarial & regression tests for v0.1.12 bug fixes:
1. SublimationSkillRequest (s48Qzvhd): j0e1xIv9 preservation (no B71MekS8 UAF) & magic awakening (yjY4GK3X == '1')
2. CraftExeRequest (PKDhIN34): custom Item World equipment as material, '0' token cleanup, rollback on failure
3. Material/enhance dungeon drops: 818/6504 real drops, exp/gil dungeons no DROP_TABLE fallback, existing drops intact
4. Fragment select tickets: 67 JP fragment tickets -> 20:106213510, preserve normal/collab tickets, challenge 0dNXQa3R sync
5. UnitEquipRequest (pB3st6Tg): empty VC form ('1-999|', '|0-0'), all party types, diff-aware story/special merge
"""
import copy
import json
import os
import site
import sys
import tempfile
import types
import unittest

sys.path.append(site.getusersitepackages())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE_CANDIDATE = os.path.join(ROOT, 'build', 'out', 'ios_engine_runtime', 'app')
ENGINE = ENGINE_CANDIDATE if os.path.isdir(ENGINE_CANDIDATE) else os.path.join(
    os.path.dirname(ROOT), 'ffbe_offline_modfix', 'upstream', 'source', 'server'
)
DATA_ROOT = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static')
MST = os.path.join(DATA_ROOT, 'mst_decoded')
OVERLAY = os.path.join(ROOT, 'build', 'engine_overlay')

os.environ['FFBE_DATA'] = DATA_ROOT
os.environ['MST_DIR'] = MST
sys.path.insert(0, ENGINE)
sys.path.insert(0, OVERLAY)

import data_paths  # noqa: E402
data_paths.MST_DIR = MST

import ffbe_state  # noqa: E402
import player_state  # noqa: E402
import ffbe_battle  # noqa: E402
import ffbe_pipeline  # noqa: E402
import exvius_repeat  # noqa: E402
import exvius_actions as ea  # noqa: E402
import exvius_actions_shops as eas  # noqa: E402
import battle_content as bc  # noqa: E402
import jp_battle_source  # noqa: E402
import jp_compat  # noqa: E402
import jp_equip_grow  # noqa: E402
import jp_login_bonus  # noqa: E402
import jp_unit_fixes  # noqa: E402


def _make_server(tmpdir):
    st = types.SimpleNamespace(STATE_FILE=os.path.join(tmpdir, 'save', 'state.json'))
    os.makedirs(os.path.dirname(st.STATE_FILE), exist_ok=True)
    return types.SimpleNamespace(st=st, State=ffbe_state.State)


class TestV0112Fixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.server = _make_server(cls.tmpdir.name)
        ffbe_state.State.player = player_state.PlayerState(player_state.default_state(), mode='live')
        resp_path = os.path.join(ENGINE, 'responses.json')
        if os.path.isfile(resp_path):
            with open(resp_path, encoding='utf-8') as fh:
                ffbe_state.State.replies = json.load(fh)
        jp_battle_source.install(cls.server)
        jp_equip_grow.install_preload()
        jp_equip_grow.install(cls.server)
        jp_compat.install_dungeon_key_drops(cls.server)
        jp_compat.install_challenge_item_sync(cls.server)
        jp_unit_fixes.install(cls.server)

    @classmethod
    def tearDownClass(cls):
        cls.tmpdir.cleanup()

    def _fresh_player(self):
        p = player_state.PlayerState(player_state.default_state(), mode='live')
        ffbe_state.State.player = p
        return p

    # ------------------------------------------------------------------
    # 1. Sublimation skill reply (j0e1xIv9) & magic awakening
    # ------------------------------------------------------------------
    def test_01_sublimation_reply_preserves_j0e1xIv9_and_magic_awakening(self):
        p = self._fresh_player()
        # Pick two units: 100007705 (magic sublimation recipe 2170410: 20410 -> 70410) and another unit
        u1 = p.grant_unit('100007705', granted_rarity=6)
        u2 = p.grant_unit('100000105', granted_rarity=5)
        iid1 = str(u1['instance_id'])
        iid2 = str(u2['instance_id'])
        # Seed existing sublimation skill on u2 to verify multi-unit preservation
        p.data.setdefault('exvius_sublimation', {}).setdefault('skills', {})[iid2] = {'100010': '100020'}
        p.add_currency('gil', 10_000_000)
        for mat_id, cnt in ((270000600, 100), (270000700, 100), (270000800, 100), (270000900, 50), (270001000, 50)):
            p.grant_item(20, mat_id, cnt)

        # Magic sublimation request with yjY4GK3X == '1'
        req = {'NcI0GgU9': [{'6uIYE15X': iid1, 'SJ56uhz2': '2170410', 'yjY4GK3X': '1'}]}
        raw_out = ea.HANDLERS['s48Qzvhd']({}, req)
        out = p.apply_to_reply(raw_out, reply_id='s48Qzvhd')

        self.assertNotIn('B71MekS8', out, 'Must NOT return full unit list (UAF crash)')
        self.assertNotIn('8gSkPD6b', out, 'Must NOT return incremental unit list on s48Qzvhd')
        self.assertIn('j0e1xIv9', out, 'Must include j0e1xIv9 in s48Qzvhd reply')
        rows = {(r['og2GHy49'], r['1MH7Na23']): r['6bHxDEL0'] for r in out['j0e1xIv9']}
        self.assertEqual(rows.get((iid1, '20410')), '70410')
        self.assertEqual(rows.get((iid2, '100010')), '100020')
        self.assertIn('0dNXQa3R', out)
        self.assertIn('3oU9Ktb7', out)

        # Adversarial: non-magic ability recipe with yjY4GK3X='1' must still be refused
        # Find an ability recipe (e.g. 100508001 for 100038207)
        u3 = p.grant_unit('100038207', granted_rarity=7)
        p.grant_item(20, 235037700, 5)
        bad_req = {'NcI0GgU9': [{'6uIYE15X': str(u3['instance_id']), 'SJ56uhz2': '100508001', 'yjY4GK3X': '1'}]}
        bad_out = ea.HANDLERS['s48Qzvhd']({}, bad_req)
        self.assertNotIn('j0e1xIv9', bad_out, 'Non-magic recipe with yjY4GK3X=1 must be refused')

        # Adversarial: invalid yjY4GK3X='99' on magic recipe must be refused
        bad_req2 = {'NcI0GgU9': [{'6uIYE15X': iid1, 'SJ56uhz2': '2170420', 'yjY4GK3X': '99'}]}
        bad_out2 = ea.HANDLERS['s48Qzvhd']({}, bad_req2)
        self.assertNotIn('j0e1xIv9', bad_out2, 'Invalid yjY4GK3X=99 must be refused')

    # ------------------------------------------------------------------
    # 2. CraftExe (PKDhIN34): custom Item World gear as material & rollback
    # ------------------------------------------------------------------
    def test_02_craft_exe_custom_equip_and_adversarial_rollback(self):
        p = self._fresh_player()
        # Recipe 903001100: out=21:303001300, mats=21:303000800:1, 20:203000500:12, 20:202000800:1, gil=900
        p.data.setdefault('exvius_craft', {}).setdefault('books', {})['903001100'] = True
        p.add_currency('gil', 10000)
        p.grant_item(20, 203000500, 20)
        p.grant_item(20, 202000800, 5)
        cid = str(jp_equip_grow.CUSTOM_OFFSET + 1)
        p.data['exvius_equip_grow'] = {
            'custom': {cid: {'base_item_id': '303000800', 'ex_learn': '24:100070', 'before_ex_learn': ''}},
            'custom_seq': 1,
            'run': None,
        }

        # Adversarial 1: custom gear equipped on a unit -> must refuse and preserve custom
        u = p.data['roster'][0]
        u.setdefault('equipment', {})['1'] = cid
        req = {'ayrzi0H4': [{'staFu8U1': '903001100', 'MpNE6gB5': '903001100', '3EhUu8Xm': '1', 'XjLm3Y0r': f'{cid},0'}]}
        refused_out = ea.HANDLERS['PKDhIN34']({}, req)
        self.assertNotIn('0T5wP98d', refused_out, 'Equipped custom gear must be refused')
        self.assertIn(cid, p.data['exvius_equip_grow']['custom'])
        p.data['roster'][0]['equipment']['1'] = '0'

        # Adversarial 2: insufficient gil -> must rollback custom equip (not delete it!)
        p.currencies['gil'] = 0
        refused_gil = ea.HANDLERS['PKDhIN34']({}, req)
        self.assertNotIn('0T5wP98d', refused_gil)
        self.assertIn(cid, p.data['exvius_equip_grow']['custom'], 'Custom gear must be rolled back on insufficient gil')

        # Success case: custom gear unequipped + enough gil & mats -> succeeds and emits uRZxw78i: []
        p.currencies['gil'] = 10000
        ok_out = ea.HANDLERS['PKDhIN34']({}, req)
        self.assertIn('0T5wP98d', ok_out)
        self.assertNotIn(cid, p.data['exvius_equip_grow']['custom'])
        self.assertEqual(ok_out.get('uRZxw78i'), [], 'Last custom equip deleted -> uRZxw78i must be []')
        eq_counts = {str(r['J1YX9kmM']): int(r['Qy5EvcK1']) for r in p.equip_item_rows()}
        self.assertEqual(eq_counts.get('303001300'), 1)
        self.assertEqual(eq_counts.get('303000800', 0), 0)

    # ------------------------------------------------------------------
    # 3. Material dungeon drops (818 / 6504 / exp & gil chambers)
    # ------------------------------------------------------------------
    def test_03_material_dungeon_drops_and_no_earth_shrine_fallback(self):
        # Pot map (8180117): must drop mini pots, NOT Earth Shrine DROP_TABLE items
        b_pot = bc.assemble(8180117)
        r_pot = ffbe_battle.roll_drops(b_pot, mid='8180117', is_battle_bundle=True)
        pot_drops = ','.join(r.get('9BetM2Ds', '') for r in r_pot['y35YvQjZ'])
        self.assertIn('10:900000101:1:100', pot_drops)
        self.assertNotIn('290050100', pot_drops)

        # Trust Moogle map (8180101): all 3 waves drop 1 Trust Moogle (total 3)
        b_mog = bc.assemble(8180101)
        r_mog = ffbe_battle.roll_drops(b_mog, mid='8180101', is_battle_bundle=True)
        self.assertEqual(len(r_mog['y35YvQjZ']), 3)
        for row in r_mog['y35YvQjZ']:
            self.assertEqual(row.get('9BetM2Ds'), '10:904000101:1:100')
            self.assertNotIn('101000100', row.get('9BetM2Ds', ''))
            self.assertNotIn('290050100', row.get('9BetM2Ds', ''))

        # Star Quartz (8180105), Cactuar (8180116), Festival (65040101)
        for mid, expected in (
            ('8180105', '20:106200100:5:100'),
            ('8180116', '10:900020301:1:100'),
            ('65040101', '10:900020301:1:100'),
        ):
            b = bc.assemble(int(mid))
            r = ffbe_battle.roll_drops(b, mid=mid, is_battle_bundle=True)
            joined = ','.join(row.get('9BetM2Ds', '') for row in r['y35YvQjZ'])
            self.assertIn(expected, joined, f'Missing expected drop for {mid}')

        # Repeat-end guard: re-entering 8180101 via BSq28mwY must NOT inject previous 09HRWXDf
        import jp_repeat_end as jre
        jre.install()
        p = self._fresh_player()
        p.data['exvius_repeat'] = {'attempt': {
            'mid': '8180101', 'sequence': 1, 'status': 'completed', 'cleared': True,
            'normal_rewards_recorded': True, 'quest_progress_recorded': True,
            jre.SNAPSHOT_KEY: {'rows': [{'xF9Sr1a6': '20:101000100:1,20:290050100:1'}]},
        }}
        bsq_req = json.dumps({'jQsE54Iz': [{'qo3PECw6': '8180101'}]})
        bsq_out = ffbe_battle.credit_mission_rewards(bsq_req, {'JR7jZci2': [], 'LhVz6aD2': [{}]})
        self.assertNotIn('09HRWXDf', bsq_out)

        # Exp / Gil-only chambers (2110401, 2111001, 8180103): must NOT inject Earth Shrine DROP_TABLE
        for mid in ('2110401', '2111001', '8180103'):
            b = bc.assemble(int(mid))
            r = ffbe_battle.roll_drops(b, mid=mid, is_battle_bundle=True)
            for row in r['y35YvQjZ']:
                self.assertNotIn('9BetM2Ds', row, f'{mid} must not have DROP_TABLE fallback or empty 9BetM2Ds')

        # Existing dungeons (2110391 Awakening, 2110501 Cryst) remain untouched
        b_awk = bc.assemble(2110391)
        r_awk = ffbe_battle.roll_drops(b_awk, mid='2110391', is_battle_bundle=True)
        self.assertIn('20:290020100', r_awk['y35YvQjZ'][0]['9BetM2Ds'])

    # ------------------------------------------------------------------
    # 4. Fragment select tickets -> 20:106213510 & challenge 0dNXQa3R sync
    # ------------------------------------------------------------------
    def test_04_fragment_tickets_normalize_and_challenge_item_sync(self):
        p = self._fresh_player()
        # Other fragment tickets (e.g., 106233640, 106230340) normalize to 20:106213510
        for tid in (106233640, 106230340, 106213510):
            norm = jp_login_bonus._normalize_reward_row({'kind': 20, 'id': tid, 'count': 3})
            self.assertEqual(norm, {'kind': 20, 'id': 106213510, 'count': 3})

        # Normal SP ticket (e.g., 106230000 or non-fragment) still goes to 23:180 / preserved
        # And migrate_special_tickets consolidates legacy bag items into 106213510 idempotently
        p.grant_item(20, 106233640, 4)
        p.grant_item(20, 106213510, 2)
        touched = jp_login_bonus.migrate_special_tickets(p)
        self.assertIn(20, touched)
        self.assertEqual(p.item_count(20, 106213510), 6)
        self.assertEqual(p.item_count(20, 106233640), 0)
        # Idempotent second pass
        self.assertEqual(jp_login_bonus.migrate_special_tickets(p), set())

        # Challenge reward granting 20:106213510:10 includes 0dNXQa3R in MissionEnd reply
        # Mission 6500305 has challenge 65003052 (cond='38', rewards='20:106213510:10')
        exvius_repeat.begin_attempt(p, '6500305')
        req_plain = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '6500305'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
            '2urzfX6d': [{'Z1p0j9uF': '0', '69ieJGhD': '1:1:1'}],
            'L4i4418y': [{'6q35TL07': '0'}],
        })
        spec = {'09HRWXDf': [{'16LQuC5r': '0', 'wuUakq71': '0'}]}
        out = ffbe_pipeline.repeat_challenge_rewards(spec, '6500305', req_plain)
        self.assertEqual(p.item_count(20, 106213510), 16)
        self.assertIn('0dNXQa3R', out, 'MissionEnd reply must include 0dNXQa3R when kind-20 item credited')

    # ------------------------------------------------------------------
    # 5. UnitEquipRequest (pB3st6Tg): empty VC form, all party types, diff-aware merge
    # ------------------------------------------------------------------
    def test_05_unit_equip_empty_vc_form_and_party_merge(self):
        p = self._fresh_player()
        u = p.data['roster'][0]
        iid = str(u['instance_id'])
        p.grant_equipment(301001700, 1)  # Bowie Knife
        p.grant_equipment(309020600, 1)  # Kaiser Knuckles
        p.data.setdefault('vision_cards', []).append({'user_vc_id': '777', 'vc_id': '270000100', 'level': 1, 'exp': 0, 'total_exp': 0})
        u['equipment'] = {str(i): '0' for i in range(1, 7)}
        u['shift_equipment'] = {str(i): '0' for i in range(1, 7)}
        u['vision_card'] = '1-777'
        u['shift_vision_card'] = ''

        # Case A: empty shift VC form ('1-777|') and ptype='2' (Arena) must succeed
        req_vc = {
            'Er92Kdhm': [{
                'xBi3L6yR': '2',
                '93Y6evuT': f'{iid}:1-301001700',
                'nQ1iAGf3': f'{iid}:1-777|',
            }]
        }
        out_vc = ea.HANDLERS['pB3st6Tg']({}, req_vc)
        self.assertEqual(u['equipment']['1'], '301001700')
        self.assertEqual(u['vision_card'], '1-777')

        # Case B: story (ptype='1') unchanged + special (ptype='7') changed -> special change wins!
        req_merge = {
            'Er92Kdhm': [
                {'xBi3L6yR': '1', '93Y6evuT': f'{iid}:1-301001700'},
                {'xBi3L6yR': '7', '93Y6evuT': f'{iid}:1-309020600'},
            ]
        }
        ea.HANDLERS['pB3st6Tg']({}, req_merge)
        self.assertEqual(u['equipment']['1'], '309020600')

        # Adversarial Case C: unowned equipment must still be refused
        req_bad = {'Er92Kdhm': [{'xBi3L6yR': '1', '93Y6evuT': f'{iid}:1-303000800'}]}
        ea.HANDLERS['pB3st6Tg']({}, req_bad)
        self.assertEqual(u['equipment']['1'], '309020600')

    # ------------------------------------------------------------------
    # 6. mission_end_echo: strip hardcoded template xF9Sr1a6 (Potion/Esper Shard)
    # ------------------------------------------------------------------
    def test_06_mission_end_echo_strips_template_drops_when_no_item_drop(self):
        self._fresh_player()
        template_spec = {
            '09HRWXDf': [{
                '16LQuC5r': '12',
                'kcb0tsM6': '1',
                'xF9Sr1a6': '20:101000100:1,20:290050100:1',
            }]
        }
        # Case A: unit-only drop (2U05aV9Z) -> 2U05aV9Z kept, template xF9Sr1a6 stripped
        req_unit = json.dumps({'09HRWXDf': [{'Wdi3MAs2': '34', 'S4U09svH': '210', '2U05aV9Z': '10:904000101:1'}]})
        out_unit = ffbe_pipeline.mission_end_echo(template_spec, req_unit)
        self.assertEqual(out_unit['09HRWXDf'][0].get('2U05aV9Z'), '10:904000101:1')
        self.assertNotIn('xF9Sr1a6', out_unit['09HRWXDf'][0])

        # Case B: no drops at all (e.g. Chamber of Experience) -> template xF9Sr1a6 stripped
        req_empty = json.dumps({'09HRWXDf': [{'Wdi3MAs2': '10', 'S4U09svH': '500'}]})
        out_empty = ffbe_pipeline.mission_end_echo(template_spec, req_empty)
        self.assertNotIn('xF9Sr1a6', out_empty['09HRWXDf'][0])

        # Case C: real generic item drop (xF9Sr1a6) -> kept as reported
        req_item = json.dumps({'09HRWXDf': [{'Wdi3MAs2': '10', 'S4U09svH': '100', 'xF9Sr1a6': '20:270000100:3'}]})
        out_item = ffbe_pipeline.mission_end_echo(template_spec, req_item)
        self.assertEqual(out_item['09HRWXDf'][0].get('xF9Sr1a6'), '20:270000100:3')

    # ------------------------------------------------------------------
    # 7. Ramuh (7) <-> Carbuncle (4) esper switch mapping & save repair
    # ------------------------------------------------------------------
    def test_07_ramuh_carbuncle_esper_switch_and_save_repair(self):
        jp_compat.install_esper_switch_fix(None)
        # Ramuh R1/R2/R3 -> esper_id 7
        self.assertEqual(player_state.story_beast_for_mission('1135505', 1), 7)
        self.assertEqual(player_state.story_beast_for_mission('1135506', 2), 7)
        self.assertEqual(player_state.story_beast_for_mission('1135507', 3), 7)
        self.assertEqual(ffbe_battle.story_beast_for_mission('1135505', 1), 7)
        # Carbuncle R1/R2/R3 -> esper_id 4
        self.assertEqual(player_state.story_beast_for_mission('1325105', 1), 4)
        self.assertEqual(player_state.story_beast_for_mission('1325106', 2), 4)
        self.assertEqual(player_state.story_beast_for_mission('1325107', 3), 4)
        # Other espers remain intact (Siren -> 1)
        self.assertEqual(player_state.story_beast_for_mission('1110404', 1), 1)

        # Save repair A: Ramuh cleared (10043500), untouched Carbuncle (4) -> replaced with Ramuh (7)
        p = self._fresh_player()
        st_r, idx_r = player_state.switch_position('10043500')
        st_c, idx_c = player_state.switch_position('10078500')
        p.switches.setdefault(str(st_r), set()).add(int(idx_r))
        p.grant_beast(4, rarity=1, level=1)
        self.assertTrue(jp_compat._repair_swapped_ramuh_carbuncle(p))
        self.assertTrue(p.owns_beast(7))
        self.assertFalse(p.owns_beast(4))
        # Idempotent: second call returns False and changes nothing
        self.assertFalse(jp_compat._repair_swapped_ramuh_carbuncle(p))

        # Save repair B: leveled or board-unlocked Carbuncle (4) is kept, Ramuh (7) is still granted
        p2 = self._fresh_player()
        p2.switches.setdefault(str(st_r), set()).add(int(idx_r))
        p2.grant_beast(4, rarity=1, level=1, board='1')
        self.assertTrue(jp_compat._repair_swapped_ramuh_carbuncle(p2))
        self.assertTrue(p2.owns_beast(7))
        self.assertTrue(p2.owns_beast(4))

        # Save repair C: reverse direction (Carbuncle cleared 10078500, untouched Ramuh 7)
        p3 = self._fresh_player()
        p3.switches.setdefault(str(st_c), set()).add(int(idx_c))
        p3.grant_beast(7, rarity=1, level=1)
        self.assertTrue(jp_compat._repair_swapped_ramuh_carbuncle(p3))
        self.assertTrue(p3.owns_beast(4))
        self.assertFalse(p3.owns_beast(7))

        # Save repair D: both cleared -> grants missing esper(s) without removing either
        p4 = self._fresh_player()
        p4.switches.setdefault(str(st_r), set()).add(int(idx_r))
        p4.switches.setdefault(str(st_c), set()).add(int(idx_c))
        p4.grant_beast(4, rarity=1, level=1)
        self.assertTrue(jp_compat._repair_swapped_ramuh_carbuncle(p4))
        self.assertTrue(p4.owns_beast(7))
        self.assertTrue(p4.owns_beast(4))

        # Save repair E: None and frozen guards
        self.assertFalse(jp_compat._repair_swapped_ramuh_carbuncle(None))
        p5 = self._fresh_player()
        p5.switches.setdefault(str(st_r), set()).add(int(idx_r))
        p5.mode = 'frozen'
        self.assertFalse(jp_compat._repair_swapped_ramuh_carbuncle(p5))
        self.assertFalse(p5.owns_beast(7))

        # Save repair F: PlayerState.load automatically repairs reloaded saves
        with tempfile.TemporaryDirectory() as td:
            save_path = os.path.join(td, 'save.json')
            p6 = self._fresh_player()
            p6.switches.setdefault(str(st_r), set()).add(int(idx_r))
            p6.grant_beast(4, rarity=1, level=1)
            with open(save_path, 'w', encoding='utf-8') as fh:
                json.dump(player_state._serialise(p6._persist_view(force=True)), fh)
            loaded = player_state.PlayerState.load(save_path)
            self.assertTrue(loaded.owns_beast(7))
            self.assertFalse(loaded.owns_beast(4))

    def test_10_magicite_chamber_appends_esper_ores(self):
        expected_totals = {
            '2111104': {
                '20:107003000': 20, '20:107003100': 20,
                '20:107001900': 15, '20:107002000': 15,
                '20:106210600': 60, '20:106210700': 60, '20:106210200': 40,
            },
            '2111105': {
                '20:107002900': 20, '20:107003300': 20,
                '20:107001800': 15, '20:107002500': 15,
                '20:106210500': 60, '20:106210900': 60, '20:106210200': 40,
            },
            '2111106': {
                '20:107003200': 20, '20:107002800': 20,
                '20:107002400': 15, '20:107001700': 15,
                '20:106210800': 60, '20:106210400': 60, '20:106210200': 40,
            },
            '2111107': {
                '20:107002700': 20, '20:107003400': 20,
                '20:107001600': 15, '20:107002600': 15,
                '20:106210300': 60, '20:106211000': 60, '20:106210200': 40,
            },
        }
        for mid, want in expected_totals.items():
            b = bc.assemble(int(mid))
            r = ffbe_battle.roll_drops(b, mid=mid, is_battle_bundle=True)
            totals = {}
            for row in r['y35YvQjZ']:
                for tok in str(row.get('9BetM2Ds') or '').split(','):
                    if not tok.strip():
                        continue
                    ps = tok.strip().split(':')
                    k = f'{ps[0]}:{ps[1]}'
                    totals[k] = totals.get(k, 0) + int(ps[2])
            self.assertEqual(totals, want, f'{mid} totals mismatch: {totals}')

    def test_11_esper_ore_sellable(self):
        import exvius_actions_shops as eas
        jp_compat.install_esper_ore_sell_price()
        p = self._fresh_player()
        gil0 = int(p.currencies.get('gil') or 0)
        for ore_id in (106210200, 106210300, 106211000):
            p.grant_item(20, ore_id, 5)
        p.grant_item(20, 101000100, 2)  # 포션 (bz6RS3pI=10)

        # Valid esper ore sale: 400 gil each -> 3 * 400 + 2 * 400 = 2000 gil
        req_ok = {'2tHu3Chy': [{
            '8X7LwE3r': '20:106210200:3,20:106210300:2',
            '97h4mIQo': '2000',
        }]}
        eas.item_sell({}, req_ok)
        self.assertEqual(p.item_count(20, 106210200), 2)
        self.assertEqual(p.item_count(20, 106210300), 3)
        self.assertEqual(int(p.currencies.get('gil') or 0), gil0 + 2000)

        # Mismatched price (0 gil) must still be refused
        req_bad = {'2tHu3Chy': [{
            '8X7LwE3r': '20:106211000:1',
            '97h4mIQo': '0',
        }]}
        out_bad = eas.item_sell({'SENTINEL': 1}, req_bad)
        self.assertEqual(out_bad.get('SENTINEL'), 1)
        self.assertEqual(p.item_count(20, 106211000), 5)

        # Normal item (Potion, 10 gil) regression check
        req_pot = {'2tHu3Chy': [{
            '8X7LwE3r': '20:101000100:2',
            '97h4mIQo': '20',
        }]}
        eas.item_sell({}, req_pot)
        self.assertEqual(p.item_count(20, 101000100), 0)
        self.assertEqual(int(p.currencies.get('gil') or 0), gil0 + 2020)

    def test_12_bag_slot_expansion_cap_8000(self):
        p = self._fresh_player()
        p.currencies['lapis_free'] = 100000

        # Shop '11' (item): base 1400 -> can expand +6600 (total 8000), refuse +5 over 8000
        res_item = jp_compat.expand_slots(p, '11', 6600)
        self.assertNotIn('refused', res_item, res_item)
        self.assertEqual(int(p.data['counts']['item']), 6600)
        res_item_over = jp_compat.expand_slots(p, '11', 5)
        self.assertIn('refused', res_item_over)
        self.assertEqual(int(p.data['counts']['item']), 6600)

        # Shop '10' (unit): base 1000 -> can expand +7000 (total 8000), refuse +5 over 8000
        res_unit = jp_compat.expand_slots(p, '10', 7000)
        self.assertNotIn('refused', res_unit, res_unit)
        self.assertEqual(int(p.data['counts']['unit_add']), 7000)
        res_unit_over = jp_compat.expand_slots(p, '10', 5)
        self.assertIn('refused', res_unit_over)
        self.assertEqual(int(p.data['counts']['unit_add']), 7000)

        # Shop '14' (friend): keep original F_TEAM_LV_MST ext cap (100), refuse +105
        res_friend_ok = jp_compat.expand_slots(p, '14', 100)
        self.assertNotIn('refused', res_friend_ok, res_friend_ok)
        self.assertEqual(int(p.data['counts']['friend']), 100)
        res_friend_over = jp_compat.expand_slots(p, '14', 5)
        self.assertIn('refused', res_friend_over)
        self.assertEqual(int(p.data['counts']['friend']), 100)

    def test_13_bs_sublimation_skill_awakening(self):
        p = self._fresh_player()
        tifa = p.grant_unit('207000317', granted_rarity=7)
        other = p.grant_unit('100000105', granted_rarity=5)
        iid = str(tifa['instance_id'])
        p.add_currency('gil', 1_000_000)
        for mat_id, cnt in ((271001300, 100), (271001400, 50), (260000010, 50)):
            p.grant_item(20, mat_id, cnt)

        # Tier 1 -> 2 (236134 -> 236135) and Tier 2 -> 3 (236135 -> 236136) for BS-exclusive ability
        for rid in ('300000057', '300000058'):
            req = {'NcI0GgU9': [{'6uIYE15X': iid, 'SJ56uhz2': rid, 'yjY4GK3X': '2'}]}
            raw_out = ea.HANDLERS['s48Qzvhd']({}, req)
            out = p.apply_to_reply(raw_out, reply_id='s48Qzvhd')
            self.assertNotIn('B71MekS8', out)
            self.assertIn('j0e1xIv9', out)

        rows = {(r['og2GHy49'], r['1MH7Na23']): r['6bHxDEL0'] for r in out['j0e1xIv9']}
        self.assertEqual(rows.get((iid, '236134')), '236136')
        self.assertEqual(p.data['exvius_sublimation']['skills'][iid]['236134'], '236136')

        # Unrelated unit must still be refused
        bad_req = {'NcI0GgU9': [{'6uIYE15X': str(other['instance_id']), 'SJ56uhz2': '300000057', 'yjY4GK3X': '2'}]}
        bad_out = ea.HANDLERS['s48Qzvhd']({}, bad_req)
        self.assertNotIn('j0e1xIv9', bad_out)

    def test_14_collab_raid_increase_stats_normalized(self):
        for mid in ('64100101', '64100103', '63800101', '65300101'):
            b = bc.assemble(mid)
            self.assertIsInstance(b, dict)
            parts = b.get('bV34YIJQ') or []
            self.assertTrue(parts, f'missing bV34YIJQ for {mid}')
            self.assertEqual(parts[0].get('fh31sk7B'), '100', mid)
            self.assertEqual(parts[0].get('Pn5w9dfh'), '5', mid)
            self.assertEqual(parts[0].get('T8xMDAZ4'), '5', mid)

        # Non-allowlisted area 4480 must remain untouched
        b4480 = bc.assemble('44800101')
        self.assertIsInstance(b4480, dict)
        self.assertGreaterEqual(int(b4480['bV34YIJQ'][0]['fh31sk7B']), 100_000_000)

    def test_15_nv_starlight_elena_in_gacha(self):
        ga_path = os.path.join(OVERLAY, 'gacha_authored.json')
        with open(ga_path, encoding='utf-8') as fh:
            ga = json.load(fh)
        by_id = {str(b['id']): set() for b in ga.get('banners', [])}
        for b in ga.get('banners', []):
            bid = str(b['id'])
            pool = b.get('pool')
            if isinstance(pool, list):
                by_id[bid].update(str(u.get('unit_id')) for u in pool)
            elif isinstance(pool, dict):
                for t in pool.get('tiers', []):
                    by_id[bid].update(str(u.get('unit_id')) for u in t.get('units', []))
        self.assertIn('401008607', by_id.get('99100013', set()))
        self.assertIn('401008607', by_id.get('99200000', set()))
        self.assertIn('401008507', by_id.get('99200000', set()))
        self.assertIn('401008707', by_id.get('99200000', set()))

        html_path = os.path.join(ROOT, 'docs', 'gacha-table.html')
        with open(html_path, encoding='utf-8') as fh:
            html = fh.read()
        self.assertIn('401008607', html)

    def test_16_crash_report_whitelist_and_optout(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        import jp_account_sync
        import jp_crash_report

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_dir = root / 'state'
            state_dir.mkdir(parents=True)
            (state_dir / 'campaign.json').write_text('{"identity":{"user_id":"999999"}}', encoding='utf-8')
            jp_account_sync.save_config(state_dir, {
                'server_url': 'https://ffbekr.gilsek.me',
                'sync_key': 'EXV-SECRET-KEY-1234',
                'pin': '9876',
                'crash_report': True,
            })

            dump_text = (
                'sig=SIGSEGV\nsi_code=1\nfault=0x18\n'
                'pc=game+0x123456\nlr=game+0x654321\nsp=0x7fff0000\nfp=0x7fff0020\n'
                'f0=game+0x111111\nf1=exvkr+0x2220\n'
            )
            payload = jp_crash_report.build_native_payload(dump_text, app_version='0.1.18')
            self.assertIsNotNone(payload)
            serialized = json.dumps(payload)
            for forbidden in ('EXV-SECRET-KEY-1234', '9876', '999999', 'campaign'):
                self.assertNotIn(forbidden, serialized)
            self.assertEqual(set(payload.keys()), {
                'kind', 'app_version', 'platform', 'os_version', 'fingerprint', 'summary', 'detail',
            })

            # Opt-out must delete pending dump without calling HTTP
            pending = root / jp_crash_report.PENDING_FILENAME
            pending.write_text(dump_text, encoding='utf-8')
            jp_account_sync.set_crash_report(state_dir, False)
            with patch.object(jp_account_sync, '_http_request') as mock_http:
                jp_crash_report._upload_pending_once(state_dir)
                mock_http.assert_not_called()
            self.assertFalse(pending.exists())

            # Retry meta cleanup after MAX_RETRIES
            jp_account_sync.set_crash_report(state_dir, True)
            pending.write_text(dump_text, encoding='utf-8')
            meta = root / jp_crash_report.META_FILENAME
            meta.write_text(json.dumps({'attempts': 2, 'first_try_at': 9999999999.0}), encoding='utf-8')
            with patch.dict(os.environ, {'EXVKR_ALLOW_WIN_CRASH_REPORT': '1'}), \
                 patch.object(jp_account_sync, '_http_request', side_effect=RuntimeError('net err')):
                jp_crash_report._upload_pending_once(state_dir)
            self.assertFalse(pending.exists())
            self.assertFalse(meta.exists())

            # Cooldown + session cap on Python exception hook
            srv = SimpleNamespace(st=SimpleNamespace(STATE_FILE=str(state_dir / 'campaign.json')))
            jp_crash_report._LAST_REPORT_TS.clear()
            jp_crash_report._SESSION_REPORT_COUNT = 0
            with patch.dict(os.environ, {'EXVKR_ALLOW_WIN_CRASH_REPORT': '1'}), \
                 patch.object(jp_account_sync, '_http_request', return_value=(201, {}, b'{"ok":true}')):
                try:
                    raise KeyError('secret_user_id_should_not_appear_if_not_used')
                except KeyError as exc:
                    self.assertTrue(jp_crash_report.report_python_exception(srv, exc, req_id='BtlStart'))
                    # Same fingerprint within 5 min cooldown -> skipped
                    self.assertFalse(jp_crash_report.report_python_exception(srv, exc, req_id='BtlStart'))

    def test_17_arena_special_party_contiguous_decks(self):
        import jp_arena
        jp_arena.install()
        p = self._fresh_player()
        # Simulate corrupted/short arena special party with non-contiguous IDs and invalid active_deck
        p.data.setdefault('party', {}).setdefault('special', {})['2'] = {
            'decks': [{'id': 2, 'name': 'Arena3', 'members': []}],
            'active_deck': 99,
            'beast_decks': {},
        }
        p2 = p.special_party('2')
        ids = [d['id'] for d in p2['decks']]
        self.assertGreaterEqual(len(ids), 5)
        self.assertEqual(ids, list(range(len(ids))))
        self.assertIn(p2['active_deck'], ids)


if __name__ == '__main__':
    unittest.main(verbosity=2)
