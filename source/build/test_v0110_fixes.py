"""Tests for v0.1.10 bug fixes:
1. Sub-quest completion switches (prevent re-accepting finished quests)
2. ★6 -> ★7 awakening with ALL輝源 / Omniprism (p9Xj4Anc == '1') for Rain / Lasswell
3. Esper battle crash (1115005/1115006/1115007 Ifrit & other field esper fights)
4. Story companion recruitment (Fina, Lid, Nichol, Jake, Sakura)
"""
import os
import site
import sys
import tempfile
import types
import unittest

sys.path.append(site.getusersitepackages())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_MAIN_FALLBACK = r'C:\Users\USER\Documents\Projects\exvius-offline-ko'
ENGINE = os.path.join(ROOT, 'build', 'out', 'ios_engine_runtime', 'app')
if not os.path.isdir(ENGINE):
    ENGINE = os.path.join(_MAIN_FALLBACK, 'build', 'out', 'ios_engine_runtime', 'app')
KO_MST_DIR = os.path.join(ROOT, 'build', 'out', 'ko_names', 'mst_ko')
if not os.path.isdir(KO_MST_DIR):
    KO_MST_DIR = os.path.join(_MAIN_FALLBACK, 'build', 'out', 'ko_names', 'mst_ko')
MST = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
OVERLAY = os.path.join(ROOT, 'build', 'engine_overlay')

os.environ['MST_DIR'] = MST
sys.path.insert(0, ENGINE)
sys.path.insert(0, OVERLAY)

import json  # noqa: E402
import data_paths  # noqa: E402
data_paths.MST_DIR = MST

import ffbe_state  # noqa: E402
import player_state  # noqa: E402
import ffbe_player  # noqa: E402
import ffbe_pipeline  # noqa: E402
import capture_server  # noqa: E402
import exvius_actions as ea  # noqa: E402
import exvius_actions_expedition as eae  # noqa: E402
import battle_content as bc  # noqa: E402
import jp_compat  # noqa: E402
import jp_equip_grow  # noqa: E402
import jp_mission  # noqa: E402
import jp_missing_handlers  # noqa: E402
import jp_unit_fixes  # noqa: E402
import jp_unit_refusals  # noqa: E402


def _make_server(tmpdir):
    st = types.SimpleNamespace(STATE_FILE=os.path.join(tmpdir, 'save', 'state.json'))
    os.makedirs(os.path.dirname(st.STATE_FILE), exist_ok=True)
    return types.SimpleNamespace(st=st)


class TestV0110Fixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.server = _make_server(cls.tmpdir.name)
        ffbe_state.State.player = player_state.PlayerState(player_state.default_state(), mode='live')
        with open(os.path.join(ENGINE, 'responses.json'), encoding='utf-8') as fh:
            ffbe_state.State.replies = json.load(fh)
        jp_compat.install_quest_info(cls.server)
        jp_compat.install_encount(cls.server)
        jp_compat.install_profile_update(cls.server)
        jp_compat.install_story_units(cls.server)
        jp_unit_fixes.install(cls.server)
        jp_equip_grow.install(cls.server)
        jp_mission.install(cls.server.st.STATE_FILE)
        jp_missing_handlers.install(cls.server)
        jp_unit_refusals.install(cls.server)

    @classmethod
    def tearDownClass(cls):
        cls.tmpdir.cleanup()

    def setUp(self):
        ffbe_state.State.player = player_state.PlayerState(player_state.default_state(), mode='live')

    def _has_switch(self, player, sid):
        pos = player_state.switch_position(sid)
        self.assertIsNotNone(pos, f'unknown switch {sid}')
        stype, idx = pos
        return idx in (player.data.get('progress', {}).get('switches', {}).get(stype) or set())

    def _assert_switch_in_reply(self, out, sid):
        pos = player_state.switch_position(sid)
        self.assertIsNotNone(pos, f'unknown switch {sid}')
        stype, idx = pos
        rows = out.get('ExQ7H1ok') or []
        self.assertTrue(rows, 'ExQ7H1ok must not be empty')
        row = next((r for r in rows if str(r.get('5opcUT9t')) == str(stype)), None)
        self.assertIsNotNone(row, f'ExQ7H1ok missing switch type {stype}')
        hex_str = str(row.get('juA0Z4m7') or '')
        nibble = int(hex_str[idx // 4], 16)
        self.assertTrue(nibble & (8 >> (idx % 4)), f'switch {sid} ({stype}:{idx}) bit not set in {hex_str}')

    # --- 1. Sub-quest switches -----------------------------------------------------------------
    def test_quest_accept_and_complete_sets_switches(self):
        p = ffbe_state.State.player
        # Give eye drop item 20:102001100:1 needed by quest 1001001 step 100100101
        p.grant_item(20, '102001100', 1)

        # Accept quest 1001001:100100101 with town switches in JcxS6A8N
        req_start = {
            'JcxS6A8N': [{'Gh92V3Tx': '1101', 'dIPkNn61': '10004001'}],
            '1sGiqV9T': [{'i9han5Sz': '1001001:100100101'}],
        }
        out = eae.HANDLERS['j5JHKq6S']({'Z': 1}, req_start)
        self.assertTrue(self._has_switch(p, '10004001'))
        self.assertTrue(self._has_switch(p, '20004001'))  # step juA0Z4m7
        self._assert_switch_in_reply(out, '10004001')
        self._assert_switch_in_reply(out, '20004001')

        # Complete quest 1001001:100100101 -> step dIPkNn61 (20004002) & quest dIPkNn61 must be ON
        req_end = {
            'JcxS6A8N': [{'Gh92V3Tx': '1101'}],
            '1sGiqV9T': [{'9YPZuB2i': '1001001:100100101'}],
        }
        out2 = eae.HANDLERS['j5JHKq6S']({'Z': 1}, req_end)
        self.assertTrue(self._has_switch(p, '20004002'))
        self._assert_switch_in_reply(out2, '20004002')
        self.assertEqual(p.data['exvius_map']['quests']['100100101']['4kcAD9fW'], '2')

    def test_quest_multiple_pairs_in_one_request(self):
        p = ffbe_state.State.player
        req = {
            'JcxS6A8N': [{'Gh92V3Tx': '1101'}],
            '1sGiqV9T': [{'i9han5Sz': '1001001:100100101,1001003:100100301'}],
        }
        out = eae.HANDLERS['G1hQM8Dr']({'Z': 1}, req)
        self.assertTrue(self._has_switch(p, '20004001'))
        self.assertTrue(self._has_switch(p, '20004021'))
        self._assert_switch_in_reply(out, '20004021')

    def test_quest_switches_retro_sync_on_login_reply(self):
        p = ffbe_state.State.player
        # Simulate an old save where quest 100100101 was marked state='2' without its switches
        p.data.setdefault('exvius_map', {}).setdefault('quests', {})['100100101'] = {
            'Z34jU7ue': '1001001', '7Svg2kdT': '100100101', '4kcAD9fW': '2', '0G7J2vfD': '',
        }
        self.assertFalse(self._has_switch(p, '20004002'))
        out = capture_server.reply_pipeline({'hQKAwj18': [], '3oU9Ktb7': []}, 'login', None, None, 'login')
        self.assertTrue(self._has_switch(p, '20004001'))
        self.assertTrue(self._has_switch(p, '20004002'))
        self._assert_switch_in_reply(out, '20004002')
        self.assertIn('XoPQ5Rs3', out)

    # --- 2. Rain & Lasswell ★6 -> ★7 with ALL輝源 (Omniprism) ----------------------------------
    def test_rain_and_lasswell_6_to_7_with_omniprism(self):
        p = ffbe_state.State.player
        p.data['currencies']['gil'] = 10_000_000
        p.grant_item(20, '900000001', 2)  # ALL輝源 x2, NO unit-specific 300005800/300005900

        rain = p.grant_unit('100000106', instance_id=880001)
        lass = p.grant_unit('100000206', instance_id=880002)

        out_r = ea.HANDLERS['zf49XKg8']({'Z': 1}, {'sWc7EH69': [{'og2GHy49': str(rain['instance_id']), 'p9Xj4Anc': '1'}]})
        node_r = (out_r.get('sWc7EH69') or [{}])[0]
        self.assertEqual(node_r.get('og2GHy49'), '880001')
        self.assertEqual(node_r.get('p9Xj4Anc'), '1')
        self.assertEqual(node_r.get('KCk8u0am'), '20:900000001:1')
        new_rain = p.roster_row(node_r.get('5u7VYNEX'))
        self.assertIsNotNone(new_rain)
        self.assertEqual(new_rain['master_id'], '100000107')

        out_l = ea.HANDLERS['zf49XKg8']({'Z': 1}, {'sWc7EH69': [{'og2GHy49': str(lass['instance_id']), 'p9Xj4Anc': '1'}]})
        node_l = (out_l.get('sWc7EH69') or [{}])[0]
        new_lass = p.roster_row(node_l.get('5u7VYNEX'))
        self.assertIsNotNone(new_lass)
        self.assertEqual(new_lass['master_id'], '100000207')
        self.assertEqual(p.item_count(20, '900000001'), 0)

        # Blue Mage Fina (100025706) whose shine 300001800 is missing from F_SACRIFICE_MST
        p.grant_item(20, '900000001', 1)
        bm_fina = p.grant_unit('100025706', instance_id=880004)
        out_f = ea.HANDLERS['zf49XKg8']({'Z': 1}, {'sWc7EH69': [{'og2GHy49': str(bm_fina['instance_id']), 'p9Xj4Anc': '1'}]})
        node_f = (out_f.get('sWc7EH69') or [{}])[0]
        new_bm = p.roster_row(node_f.get('5u7VYNEX'))
        self.assertIsNotNone(new_bm)
        self.assertEqual(new_bm['master_id'], '100025707')

    def test_omniprism_lacking_material_refuses_safely(self):
        p = ffbe_state.State.player
        p.data['currencies']['gil'] = 10_000_000
        rain = p.grant_unit('100000106', instance_id=880003)
        out = ea.HANDLERS['zf49XKg8']({'Z': 1}, {'sWc7EH69': [{'og2GHy49': '880003', 'p9Xj4Anc': '1'}]})
        node = (out.get('sWc7EH69') or [{}])[0]
        # Refused safely: empty old id, same id as new, still ★6
        self.assertEqual(node.get('og2GHy49'), '')
        self.assertEqual(node.get('5u7VYNEX'), '880003')
        self.assertEqual(p.roster_row('880003')['master_id'], '100000106')

    # --- 3. Ifrit & other esper field battles --------------------------------------------------
    def test_ifrit_and_esper_field_bundles_valid(self):
        # Broken jnw49dUq@1115005 / 1125105 / 1125204 overrides must be stripped
        for bad_mid in ('1115005', '1125105', '1125204'):
            self.assertNotIn(f'jnw49dUq@{bad_mid}', ffbe_state.State.replies)

        carrier = ffbe_state.State.replies['jnw49dUq']
        for mid, expected_mon in (
            ('1115005', '301021000'),  # Ifrit ★1
            ('1115006', '301021001'),  # Ifrit ★2
            ('1115007', '301021002'),  # Ifrit ★3
            ('1125105', '210011000'),  # Golem ★1
            ('1125204', '205021000'),  # Shiva ★1
        ):
            row = player_state.mission_row(mid)
            self.assertIsNotNone(row)
            fb = bc.field_mission_bundle(carrier, row)
            self.assertTrue(fb.get('1IfDqR4n'), f'{mid}: missing 1IfDqR4n')
            mons = {str(r.get('xqartN26')) for r in (fb.get('wbet57nF') or [])}
            self.assertIn(expected_mon, mons, f'{mid}: missing esper monster {expected_mon} in {mons}')

        # Titan ★2/★3 (1515006/1515007) also get boss groups
        for mid in ('1515006', '1515007'):
            fb = bc.field_mission_bundle(carrier, player_state.mission_row(mid))
            self.assertTrue(fb.get('Bi6hVv34'), f'{mid}: missing Bi6hVv34')

    # --- 4. Story companion recruitment --------------------------------------------------------
    def test_story_fina_recruitment_on_clear_and_retro(self):
        p = ffbe_state.State.player
        # Having Dark Fina (100000315) or gacha NV Fina (100000377) must NOT block story Fina (100000302)
        p.grant_unit('100000315', instance_id=880010)
        p.grant_unit('100000377', instance_id=880011)
        p.data['progress']['cleared_missions'].append('1120704')

        saved_calls = []
        orig_st = getattr(capture_server, 'st', None)
        capture_server.st = types.SimpleNamespace(save_state=lambda: saved_calls.append(True))
        try:
            out = capture_server.reply_pipeline({'3oU9Ktb7': []}, 'login', None, None, 'login')
        finally:
            if orig_st is None:
                delattr(capture_server, 'st')
            else:
                capture_server.st = orig_st
        mids = {u['master_id'] for u in p.data['roster']}
        self.assertIn('100000302', mids)
        self.assertTrue(saved_calls, 'save_state() must be called when story companion is granted')
        self.assertIn('B71MekS8', out)
        self.assertTrue(any(r.get('3HriTp6B') == '100000302' for r in out['B71MekS8']))

        # On a subsequent MissionEndRequest (no B71MekS8), incremental 8gSkPD6b is emitted
        p.data['jp_story_units_granted'] = []
        p.data['roster'] = [u for u in p.data['roster'] if u['master_id'] != '100000302']
        out_end = capture_server.reply_pipeline({'ExQ7H1ok': []}, 'mission_end', '{"09HRWXDf":[{"qo3PECw6":"1120704"}]}', None, 'mission_end')
        self.assertIn('8gSkPD6b', out_end)
        self.assertTrue(any(r.get('3HriTp6B') == '100000302' for r in out_end['8gSkPD6b']))

    def test_story_companions_retro_from_later_arc_and_no_duplicate(self):
        p = ffbe_state.State.player
        # Already awakened Fina to ★6 (100000306), and cleared Chapter 4 part 1 (1410806 Jake)
        p.grant_unit('100000306', instance_id=880020)
        p.data['progress']['cleared_missions'].append('1410806')

        out = capture_server.reply_pipeline({'B71MekS8': []}, 'login', None, None, 'login')
        mids = [u['master_id'] for u in p.data['roster']]
        # Fina not duplicated; Lid, Nichol, Jake granted; Sakura not yet
        self.assertNotIn('100000302', mids)
        self.assertIn('100000503', mids)
        self.assertIn('100000403', mids)
        self.assertIn('100000703', mids)
        self.assertNotIn('100000603', mids)
        self.assertTrue(any(r.get('3HriTp6B') == '100000503' for r in out['B71MekS8']))

    # --- 5. MissionContinueRequest (LuCN4tU5) & PlaybackMission acks & Esper EncountInfo & Profile ---
    def test_mission_continue_deducts_lapis_and_counts_continue(self):
        p = ffbe_state.State.player
        p.data['currencies']['lapis_free'] = 500
        ea._all_handlers()['29JRaDbd']({'Z': 1}, {'jQsE54Iz': [{'qo3PECw6': '1110101'}]})
        self.assertEqual(jp_mission.continue_count('1110101'), 0)
        ea._all_handlers()['LuCN4tU5']({'Z': 1}, {'jQsE54Iz': [{'qo3PECw6': '1110101'}]})
        self.assertEqual(p.currencies['lapis_free'], 400)
        self.assertEqual(jp_mission.continue_count('1110101'), 1)

    def test_playback_mission_handlers_return_ack(self):
        for rid in ('1YnQM4iB', '1BpXP3Fs'):
            out = ea._all_handlers()[rid]({}, {'jQsE54Iz': [{'qo3PECw6': '1110101'}]})
            self.assertIsInstance(out, dict)
            self.assertIn('LhVz6aD2', out)

    def test_esper_boss_skips_encount_rows_and_random_pool(self):
        carrier = ffbe_state.State.replies['jnw49dUq']
        for mid in ('1115005', '1115006', '1115007'):
            fb = bc.field_mission_bundle(carrier, player_state.mission_row(mid))
            self.assertEqual(jp_compat.encount_rows(mid, fb), [], f'{mid} should not attach EncountInfo')
        # 1115006 must only have the Ifrit boss scenario groups, not 47 random dungeon groups
        fb_ifrit2 = bc.field_mission_bundle(carrier, player_state.mission_row('1115006'))
        groups = {r.get('2fY1IomW') for r in (fb_ifrit2.get('Bi6hVv34') or [])}
        self.assertEqual(groups, {'111500511', '111500512', '111500513'})
        # Normal exploration 1110104 still gets EncountInfo
        fb_exp = bc.field_mission_bundle(carrier, player_state.mission_row('1110104'))
        self.assertTrue(jp_compat.encount_rows('1110104', fb_exp))

    def test_profile_update_allows_newline_comment_and_gift_id(self):
        p = ffbe_state.State.player
        req = {'MZzST52W': [{'9qh17ZUf': '레인', 'Wk1v6upb': '안녕\r\n반가워', 'Utx8P1Qo': '20'}]}
        ea.HANDLERS['ey8mupb4']({'Z': 1}, req)
        self.assertEqual(p.data['identity']['handle_name'], '레인')
        self.assertEqual(p.data['profile']['message'], '안녕\n반가워')
        self.assertEqual(p.data['profile']['gift_id'], 20)
        team_row = p.groups()['3oU9Ktb7'][0]
        self.assertEqual(team_row['Wk1v6upb'], '안녕\n반가워')
        self.assertEqual(team_row['Utx8P1Qo'], '20')

    def test_vision_card_single_slot_on_brave_shift_nv_unit(self):
        p = ffbe_state.State.player
        p.data['vision_cards'] = [{'user_vc_id': '9001', 'vc_id': '500000100', 'level': 1}]
        nv = p.grant_unit('100031527', instance_id=880099)
        nv['shift_equipment'] = {'1': '0'}
        nv['shift_materia'] = ['0', '0', '0', '0']
        iid = str(nv['instance_id'])

        out = ea.HANDLERS['pB3st6Tg']({'Z': 1}, {
            'Er92Kdhm': [{
                'xBi3L6yR': '1', 'r21y0YzS': '0',
                '93Y6evuT': f'{iid}:1-0|1-0', '80NUYFMJ': f'{iid}:1-0|1-0',
                'nQ1iAGf3': f'{iid}:0-9001', '2c8nqLrM': f'{iid}:0',
            }]
        })
        out = p.apply_to_reply(out, 'pB3st6Tg')
        eq_row = next(r for r in out['TJ9eL80N'] if str(r.get('og2GHy49')) == iid)
        self.assertEqual(eq_row['nQ1iAGf3'], '0-9001')
        self.assertNotIn('|', eq_row['nQ1iAGf3'])

        login_row = next(r for r in p.groups()['TJ9eL80N'] if str(r.get('og2GHy49')) == iid)
        self.assertEqual(login_row['nQ1iAGf3'], '0-9001')

        # Multi-deck semicolon request must not clobber equipped card with empty second deck
        ea.HANDLERS['pB3st6Tg']({'Z': 1}, {
            'Er92Kdhm': [{
                'xBi3L6yR': '1', 'r21y0YzS': '0',
                '93Y6evuT': f'{iid}:1-0', '80NUYFMJ': f'{iid}:1-0',
                'nQ1iAGf3': f'{iid}:0-9001;{iid}:0-0', '2c8nqLrM': f'{iid}:0',
            }]
        })
        self.assertEqual(nv['vision_card'], '0-9001')

        # Explicit single-deck unequip clears it
        ea.HANDLERS['pB3st6Tg']({'Z': 1}, {
            'Er92Kdhm': [{
                'xBi3L6yR': '1', 'r21y0YzS': '0',
                '93Y6evuT': f'{iid}:1-0', '80NUYFMJ': f'{iid}:1-0',
                'nQ1iAGf3': f'{iid}:0-0', '2c8nqLrM': f'{iid}:0',
            }]
        })
        self.assertEqual(nv['vision_card'], '')

    def test_14_ios_vision_card_vtable_address(self):
        from pathlib import Path
        addr_map = json.loads((Path(ROOT) / 'build/ios/ios_addr_map.json').read_text(encoding='utf-8'))
        syms = addr_map.get('symbols', addr_map)
        vc = syms['_ZTV18UserVisionCardInfo']
        self.assertEqual(vc['ios_va'], '0x1012a9938')
        self.assertEqual(vc['ios_off'], '0x12a9938')
        patch_py = (Path(ROOT) / 'build/ios/match_static_patch.py').read_text(encoding='utf-8')
        self.assertIn("'_ZTV18UserVisionCardInfo': {'ios_va': 0x1012a9938", patch_py)

    def test_15_gacha_banners_restore_four_nv_units(self):
        from pathlib import Path
        authored = json.loads((Path(OVERLAY) / 'gacha_authored.json').read_text(encoding='utf-8'))
        pool_ids = {
            str(r.get('unit_id'))
            for b in authored['banners']
            for r in (b.get('pool') or [])
            if isinstance(r, dict)
        }
        for uid in ('401014207', '401014307', '401014507', '401014607'):
            self.assertIn(uid, pool_ids)
        for bad in ('401014227', '401014327', '401014527', '401014627'):
            self.assertNotIn(bad, pool_ids)

    def test_16_slot_expansion_cost_10_lapis_server_and_client(self):
        from pathlib import Path
        import decode_client_data as D
        target_ids = {'10', '11', '12', '13', '14', '15'}
        nd_rows = {}
        for line in (Path(MST) / 'F_SHOP_MST.ndjson').read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get('gdR2tJI9') in target_ids:
                nd_rows[r['gdR2tJI9']] = r.get('8f7mxN3j')
        self.assertEqual(nd_rows, {k: '10' for k in target_ids})

        dat_path = Path(KO_MST_DIR) / 'Ver41_1ks9q4Pj.dat'
        recs = D.decode(dat_path.read_bytes(), 'X0FA6Ewh', localized=False)[1]
        dat_rows = {r['gdR2tJI9']: r.get('8f7mxN3j') for r in recs if r.get('gdR2tJI9') in target_ids}
        self.assertEqual(dat_rows, {k: '10' for k in target_ids})

    def test_17_gacha_rates_page_shows_owned_badge(self):
        from pathlib import Path
        import jp_gacha
        import ffbe_gacha
        authored = json.loads((Path(OVERLAY) / 'gacha_authored.json').read_text(encoding='utf-8'))
        banner = next(b for b in authored['banners'] if b.get('pool'))
        first_uid = str(banner['pool'][0]['unit_id'])
        ffbe_gacha.all_banners = lambda: authored['banners']
        p = ffbe_state.State.player
        p.data['jp_dictionary'] = {'unit': [first_uid]}
        html = jp_gacha.rates_page(banner['id'])
        self.assertIsNotNone(html)
        self.assertIn('보유 현황:', html)
        self.assertIn('보유중 ✓', html)

        # Unowned player sees no badge
        p.data['jp_dictionary'] = {'unit': []}
        p.data['roster'] = []
        html_none = jp_gacha.rates_page(banner['id'])
        self.assertNotIn('보유중 ✓', html_none)

    def test_18_friend_vc_replace_tag_and_ex_fields(self):
        import jp_friends as jf
        jf.install(None)
        p = ffbe_state.State.player
        cat = jf._load_catalog()['units']
        f1, f2 = str(cat[0]['friend_id']), str(cat[1]['friend_id'])
        p.data['exvius_friends'] = {'relations': {f1: {'type': 1, 'favorite': 0}, f2: {'type': 1, 'favorite': 0}}}

        rep = jf.friend_reinforcements({}, {})
        self.assertTrue(rep.get('9iW4xAFL'))
        self.assertEqual({r['Y58ENcB4'] for r in rep['9iW4xAFL']}, {'1'})
        vc_keys = {r['gXb32xzQ'] for r in rep['9iW4xAFL']}
        self.assertGreaterEqual(len(vc_keys), 2)
        # Full load populates Tabs 2..5 in 9Tp2fiyB + 2MKHk9cg; single-tab omits both
        self.assertEqual({r['Y58ENcB4'] for r in rep.get('9Tp2fiyB', [])}, {'2', '3', '4', '5'})
        self.assertEqual({r['Y58ENcB4'] for r in rep.get('2MKHk9cg', [])}, {'2', '3', '4', '5'})
        rep_tab1 = jf.friend_reinforcements({}, {'I53AVzSo': [{'Y58ENcB4': '1'}]})
        self.assertNotIn('9Tp2fiyB', rep_tab1)
        self.assertNotIn('2MKHk9cg', rep_tab1)
        self.assertEqual({r['gXb32xzQ'] for r in rep_tab1.get('9iW4xAFL', [])}, vc_keys)

        # Single-friend detail emits only the target entry in E6F15aW2 (m_mode=1 updates in-place without clearing)
        det = jf.friend_detail({}, {'I53AVzSo': [{'m3Wghr1j': f1, 'K3BV17gk': '1'}]})
        self.assertNotIn('2MKHk9cg', det)
        self.assertEqual(len(det.get('E6F15aW2', [])), 1)
        self.assertEqual(det['E6F15aW2'][0]['m3Wghr1j'], f1)

        # Check P8S2IV7C for Lv 130 NV+ friend and LKfgs12C / 7prvxi90 / 5th stat when present
        ri_rows = {r['m3Wghr1j']: r for r in rep['pzf5se6V']}
        if cat[0]['level'] == 130:
            self.assertEqual(ri_rows[f1].get('P8S2IV7C'), '10')
        # Verify at least one friend in catalog has LKfgs12C and non-zero 5th stat
        has_lk = any('LKfgs12C' in jf._reinforce_row(u) for u in cat[:50])
        has_5th = any(
            int(jf._reinforce_row(u)[player_state.STAT_TOKENS[0]].split('-')[4]) > 0
            for u in cat[:50]
        )
        self.assertTrue(has_lk)
        self.assertTrue(has_5th)

    def test_19_friend_bonus_lv_includes_monthly_pass_and_home_carriers(self):
        import time as _time
        import jp_friends as jf
        import jp_home_features as jhf
        jf.install(None)
        p = ffbe_state.State.player
        p.data['exvius_friends'] = {'relations': {}}
        # Without monthly pass: 0 friends -> Lv 1
        self.assertEqual(jf._friend_lv(jf._state()), 1)
        # With active monthly pass: +7 -> Lv 8
        p.data['jp_monthly_pass'] = {'start_ts': int(_time.time()), 'end_ts': int(_time.time()) + 86400, 'continues': 1}
        self.assertEqual(jf._friend_lv(jf._state()), 8)
        home_out = jf.serve_friends({}, reply_id=next(iter(jhf.HOME_CARRIERS)))
        self.assertEqual(home_out['UaPBS5H0'][0]['7oi9fet2'], '8')

    def test_20_cactuar_over_level_raise_and_reset(self):
        p = ffbe_state.State.player
        # Grant an NV base unit (401014607 Richt) and 2 Cactuar Emperors (902000405) + 1 Eraser (902000505)
        base = p.grant_unit('401014607', instance_id='880001')
        emp1 = p.grant_unit('902000405', instance_id='880002')
        emp2 = p.grant_unit('902000405', instance_id='880003')
        ers1 = p.grant_unit('902000505', instance_id='880004')
        self.assertIsNotNone(base)
        self.assertIsNotNone(emp1)
        self.assertIsNotNone(emp2)
        self.assertIsNotNone(ers1)

        # Raise +2 EX Lv
        req_raise = json.dumps({'f08du6EW': [{'og2GHy49': '880001', 'WbGYcN17': '880002,880003'}]})
        res_raise = ffbe_player.serve_unit_mix({}, req_raise)
        self.assertEqual(base.get('limit_ex_lv'), 2)
        self.assertIsNone(p.roster_row('880002'))
        self.assertIsNone(p.roster_row('880003'))
        self.assertEqual(res_raise['IJwN0yW3'][0]['og2GHy49'], '880001')
        self.assertEqual(res_raise['IJwN0yW3'][0]['P8S2IV7C'], '2')
        qic = res_raise['f08du6EW'][0]['Qic38SuC']
        before_s, after_s = qic.split('@', 1)[1].split('_', 1)
        self.assertEqual(before_s.split(':')[1], '0')
        self.assertEqual(after_s.split(':')[1], '2')
        self.assertEqual(p.groups()['4ixEZ1Pt'][0]['P8S2IV7C'], '2')

        # Cap refusal (> 10)
        base['limit_ex_lv'] = 10
        emp3 = p.grant_unit('902000405', instance_id='880005')
        self.assertIsNotNone(emp3)
        res_over = ffbe_player.serve_unit_mix({}, json.dumps({'f08du6EW': [{'og2GHy49': '880001', 'WbGYcN17': '880005'}]}))
        self.assertEqual(base.get('limit_ex_lv'), 10)
        self.assertIsNotNone(p.roster_row('880005'))
        self.assertNotIn('IJwN0yW3', res_over)

        # Reset EX Lv -> 0 and refund 10 Emperors (902000405)
        emp_count_before = sum(1 for u in p.data['roster'] if str(u['master_id']) == '902000405')
        res_reset = ffbe_player.serve_unit_mix({}, json.dumps({'f08du6EW': [{'og2GHy49': '880001', 'WbGYcN17': '880004'}]}))
        self.assertEqual(base.get('limit_ex_lv'), 0)
        self.assertIsNone(p.roster_row('880004'))
        emp_count_after = sum(1 for u in p.data['roster'] if str(u['master_id']) == '902000405')
        self.assertEqual(emp_count_after - emp_count_before, 10)
        # IJwN0yW3 still includes the reset base with P8S2IV7C='0'
        reset_rows = {r['og2GHy49']: r for r in res_reset['IJwN0yW3']}
        self.assertEqual(reset_rows['880001']['P8S2IV7C'], '0')

    def test_21_mst_ko_patch_includes_slot_cost_and_server_overrides_10(self):
        from pathlib import Path
        patch_doc = json.loads((Path(OVERLAY) / 'jp_mst_ko_patch.json').read_text(encoding='utf-8'))
        self.assertIn('Ver41_1ks9q4Pj.dat', patch_doc['files'])
        self.assertEqual(len(patch_doc['files']['Ver41_1ks9q4Pj.dat']['lines']), 6)

        p = ffbe_state.State.player
        p.data['currencies']['lapis_free'] = 50
        p.data['counts']['unit_add'] = 0
        # Even if F_SHOP_MST row in memory/data-pack says 100, server expand_slots must charge 10 lapis
        orig_shop_mst = player_state.shop_mst
        player_state.shop_mst = lambda sid: {'gdR2tJI9': str(sid), 'xHZj7Va5': '5', '8f7mxN3j': '100'}
        try:
            msg = jp_compat.expand_slots(p, '10', 5)
        finally:
            player_state.shop_mst = orig_shop_mst
        self.assertIn('spent 10 lapis', msg)
        self.assertEqual(p.data['currencies']['lapis_free'], 40)
        self.assertEqual(p.data['counts']['unit_add'], 5)

    def test_22_unequip_vc_clears_stale_shift_vision_card(self):
        p = ffbe_state.State.player
        nv = p.grant_unit('401014607', instance_id='770123')
        nv['vision_card'] = '0-9001'
        nv['shift_vision_card'] = '0-9001'
        p.data['party']['decks'][0]['members'] = [{'slot': 0, 'instance_id': '770123', 'role': 'leader'}]
        p.data['vision_cards'] = [{'instance_id': '9001', 'master_id': '401007001', 'level': 1}]

        ea.HANDLERS['pB3st6Tg']({'Z': 1}, {
            'Er92Kdhm': [{
                'xBi3L6yR': '1', 'r21y0YzS': '0',
                '93Y6evuT': '770123:1-0', '80NUYFMJ': '770123:1-0',
                'nQ1iAGf3': '770123:0-0', '2c8nqLrM': '770123:0',
            }]
        })
        self.assertEqual(nv['vision_card'], '')
        self.assertEqual(nv['shift_vision_card'], '')
        vc_rows = [r['nQ1iAGf3'] for r in p._equip_rows() if r['og2GHy49'] == '770123']
        self.assertEqual(vc_rows, [''])

    def test_23_friend_suggest_preserves_accepted_vcs_and_all_nv_ex_lv_10(self):
        import jp_friends as jf
        jf.install(None)
        p = ffbe_state.State.player
        cat = jf._load_catalog()['units']
        nv_unit = next(u for u in cat if u['level'] == 120)
        nvp_unit = next(u for u in cat if u['level'] == 130)
        self.assertEqual(jf._reinforce_row(nv_unit).get('P8S2IV7C'), '10')
        self.assertEqual(jf._reinforce_row(nvp_unit).get('P8S2IV7C'), '10')

        # friend_suggest emits only cands in t6TEMSm0 without duplicating accepted friends across tags
        fid = str(nv_unit['friend_id'])
        p.data['exvius_friends'] = {'relations': {fid: {'type': 1, 'favorite': 0}}}
        sug = jf.friend_suggest({}, {})
        self.assertNotIn('Txkgy80q', sug)
        sug_keys = {r['gXb32xzQ'] for r in sug.get('t6TEMSm0', [])}
        self.assertNotIn(jf._vc_key(fid, nv_unit['vision_card']), sug_keys)
        # friend_list emits accepted friends in Txkgy80q
        fl = jf.friend_list({}, {})
        fl_keys = {r['gXb32xzQ'] for r in fl.get('Txkgy80q', [])}
        self.assertIn(jf._vc_key(fid, nv_unit['vision_card']), fl_keys)

    def test_24_monthly_pass_initialized_before_serve_friends_on_boot(self):
        import jp_friends as jf
        import jp_home_features as jhf
        jf.install(None)
        # Fresh server stub where reply_pipeline runs serve_friends inside inner
        srv = types.SimpleNamespace(
            st=self.server.st,
            reply_pipeline=lambda spec, reply_id=None: jf.serve_friends(spec, reply_id=reply_id),
        )
        # Wrap with jp_home_features using capture_server.reply_pipeline temporarily
        orig_cs_pl = capture_server.reply_pipeline
        capture_server.reply_pipeline = srv.reply_pipeline
        try:
            jhf.install(srv)
            p = ffbe_state.State.player
            p.data.pop('jp_monthly_pass', None)
            p.data['exvius_friends'] = {'relations': {}}
            boot_rid = next(iter(jhf.HOME_CARRIERS))
            out = capture_server.reply_pipeline({}, reply_id=boot_rid)
        finally:
            capture_server.reply_pipeline = orig_cs_pl
        self.assertEqual(out['UaPBS5H0'][0]['7oi9fet2'], '8')

    def test_25_over_level_batch_and_duplicate_material_validation(self):
        jp_compat.install_unit_mix_batch(self.server)
        p = ffbe_state.State.player
        base = p.grant_unit('401014607', instance_id='880101')
        emp = p.grant_unit('902000405', instance_id='880102')
        other = p.grant_unit('100000115', instance_id='880103')
        cact = p.grant_unit('902000405', instance_id='880104')

        # Duplicate / self-referencing materials must be refused
        res_dup = ffbe_player.serve_unit_mix({}, json.dumps({'f08du6EW': [{'og2GHy49': '880101', 'WbGYcN17': '880102,880102'}]}))
        self.assertEqual(int(base.get('limit_ex_lv') or 0), 0)
        self.assertIsNotNone(p.roster_row('880102'))
        self.assertNotIn('IJwN0yW3', res_dup)

        # Batch with 2 rows (1 normal fusion + 1 over-level) must invoke over-level handler too
        batch_req = json.dumps({'f08du6EW': [
            {'og2GHy49': '880103', 'WbGYcN17': '880104'},
            {'og2GHy49': '880101', 'WbGYcN17': '880102'},
        ]})
        res_batch = ffbe_player.serve_unit_mix({}, batch_req)
        self.assertEqual(base.get('limit_ex_lv'), 1)
        self.assertEqual(len(res_batch.get('f08du6EW', [])), 2)

    def test_26_friend_gift_send_and_receive(self):
        import jp_friends as jf
        jf.install(None)
        p = ffbe_state.State.player
        p.grant_unit('100000115', instance_id='880201')
        fid = str(jf._load_catalog()['units'][0]['friend_id'])
        p.data['exvius_friends'] = {'relations': {fid: {'type': 1, 'favorite': 0}}}
        uid = p.friend_id()
        gil_before = int(p.data['currencies'].get('gil', 0))

        # Send gift 10 (20 gil) to accepted catalog friend
        out_send = ea.HANDLERS['9KN5rcwj']({'Z': 1}, {
            'WSH38iMI': [{'Utx8P1Qo': '10', '2L0dxwuN': f'{fid}:10'}]
        })
        receipts = out_send.get('h5XGny0N') or []
        self.assertEqual(len(receipts), 2)
        self.assertEqual(p.archive_value('TOTAL_GIFT_PRESENT'), 1)

        incoming = next(r for r in receipts if str(r.get('bUfq8BJ3')) == uid)
        self.assertEqual(incoming['Igd28KXq'], '0')

        # Receive incoming reciprocated gift
        out_recv = ea.HANDLERS['9KN5rcwj']({'Z': 1}, {
            'WSH38iMI': [{'Utx8P1Qo': '10', '9wXIbKq2': incoming['2HqjK1F7'], '2L0dxwuN': ''}]
        })
        recv_row = next(r for r in out_recv['h5XGny0N'] if r['2HqjK1F7'] == incoming['2HqjK1F7'])
        self.assertEqual(recv_row['Igd28KXq'], '1')
        self.assertEqual(p.archive_value('TOTAL_GIFT_RECIEVE'), 1)
        gil_after = int(p.data['currencies'].get('gil', 0))
        self.assertGreater(gil_after, gil_before)

        # Second receive on same receipt must not double-credit
        ea.HANDLERS['9KN5rcwj']({'Z': 1}, {
            'WSH38iMI': [{'Utx8P1Qo': '10', '9wXIbKq2': incoming['2HqjK1F7'], '2L0dxwuN': ''}]
        })
        self.assertEqual(int(p.data['currencies'].get('gil', 0)), gil_after)

    def test_27_ios_mst_ko_patch_updates_ffbe_mst(self):
        from pathlib import Path
        import hashlib
        import jp_korean
        patch_doc = json.loads((Path(OVERLAY) / 'jp_mst_ko_patch.json').read_text(encoding='utf-8'))
        # Simulate iOS Lapis/ffbe/mst/ layout with a stale Ver41_1ks9q4Pj.dat from v0.1.0 baseline
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'Lapis'
            state_dir = root / 'exvius' / 'state'
            ios_mst = root / 'ffbe' / 'mst'
            state_dir.mkdir(parents=True)
            ios_mst.mkdir(parents=True)
            # Write minimal dummy .dat for all files except Ver41, and put real baseline or mismatched Ver41
            ko_ver41 = Path(KO_MST_DIR) / 'Ver41_1ks9q4Pj.dat'
            # Copy all 20 current ko files to native_files so verified == len(files), except Ver41 in ffbe/mst/ has 20 lines of dummy
            for bname in patch_doc['files']:
                src = Path(KO_MST_DIR) / bname
                if src.is_file():
                    (root / bname).write_bytes(src.read_bytes())
            spec41 = patch_doc['files']['Ver41_1ks9q4Pj.dat']
            (ios_mst / 'Ver41_1ks9q4Pj.dat').write_bytes(b'dummy\n' * spec41['total_lines'])
            srv = types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=str(state_dir / 'state.json')))
            jp_korean.apply_mst_ko_patch(srv)
            self.assertEqual(hashlib.sha256((ios_mst / 'Ver41_1ks9q4Pj.dat').read_bytes()).hexdigest(), spec41['sha256'])

    def test_28_friend_vc_tags_pair_with_friend_unit_lists(self):
        import jp_friends as jf
        jf.install(None)
        p = ffbe_state.State.player
        cat = jf._load_catalog()['units']
        fid = str(cat[0]['friend_id'])
        p.data['exvius_friends'] = {'relations': {fid: {'type': 1, 'favorite': 0}}}

        fl = jf.friend_list({}, {})
        self.assertTrue(fl.get('Txkgy80q'))  # pairs with 56gJBnVh

        sug = jf.friend_suggest({}, {})
        self.assertTrue(sug.get('t6TEMSm0'))  # pairs with f6yGgCj2

        det = jf.friend_detail({}, {'I53AVzSo': [{'m3Wghr1j': fid, 'K3BV17gk': '1'}]})
        self.assertTrue(det.get('E6F15aW2'))  # pairs with 2vuhy0Ex

        srch = jf.friend_search({}, {'I53AVzSo': [{'m3Wghr1j': fid}]})
        self.assertTrue(srch.get('34gR2aD9'))  # pairs with 2K05IxtX

        rei = jf.friend_reinforcements({}, {})
        self.assertTrue(rei.get('9iW4xAFL'))  # pairs with pzf5se6V
        self.assertTrue(rei.get('Txkgy80q'))  # pairs with 56gJBnVh

    def test_29_fragment_select_and_exchange_tickets_preserved(self):
        import jp_login_bonus as lb
        orig_mst_dir = lb.MST_DIR
        lb.MST_DIR = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
        lb._META_CACHE.clear()
        lb._MEDAL_CACHE.clear()
        try:
            # Fragment select ticket (20:106213510), STMR exchange ticket (20:106211340),
            # gold map (20:110001800), Gil Snapper Family (20:400000030) must be preserved verbatim.
            self.assertEqual(
                lb._normalize_reward_row({'kind': 20, 'id': 106213510, 'count': 10}),
                {'kind': 20, 'id': 106213510, 'count': 10},
            )
            self.assertEqual(
                lb._normalize_reward_row({'kind': 20, 'id': 106211340, 'count': 5}),
                {'kind': 20, 'id': 106211340, 'count': 5},
            )
            self.assertEqual(
                lb._normalize_reward_row({'kind': 20, 'id': 110001800, 'count': 1}),
                {'kind': 20, 'id': 110001800, 'count': 1},
            )
            self.assertEqual(
                lb._normalize_reward_row({'kind': 20, 'id': 400000030, 'count': 2}),
                {'kind': 20, 'id': 400000030, 'count': 2},
            )
            # Gil Snapper Tower still converts to 500,000 gil per tower.
            self.assertEqual(
                lb._normalize_reward_row({'kind': 20, 'id': 400000040, 'count': 2}),
                {'kind': 30, 'id': 1000000, 'count': 1000000},
            )
            # Orphaned event SP summon ticket still converts to spendable standard ticket (23:50).
            self.assertEqual(
                lb._normalize_reward_row({'kind': 20, 'id': 106213040, 'count': 3}),
                {'kind': 23, 'id': 50, 'count': 3},
            )

            # migrate_special_tickets must NOT strip 20:106213510 or 20:106211340 from player inventory.
            p = ffbe_state.State.player
            p.data['inventory']['items'] = [
                {'item_type': 20, 'item_id': 106213510, 'count': 10},
                {'item_type': 20, 'item_id': 106211340, 'count': 5},
                {'item_type': 20, 'item_id': 106213040, 'count': 2},
            ]
            touched = lb.migrate_special_tickets(p)
            self.assertIn(20, touched)
            self.assertIn(23, touched)
            by_id = {(int(it['item_type']), int(it['item_id'])): int(it['count']) for it in p.data['inventory']['items']}
            self.assertEqual(by_id.get((20, 106213510)), 10)
            self.assertEqual(by_id.get((20, 106211340)), 5)
            self.assertNotIn((20, 106213040), by_id)
        finally:
            lb.MST_DIR = orig_mst_dir
            lb._META_CACHE.clear()
            lb._MEDAL_CACHE.clear()

    def test_30_ios_mst_ko_patch_clears_root_index_and_repairs_hotfix_stamp(self):
        from pathlib import Path
        import jp_korean
        patch_doc = json.loads((Path(OVERLAY) / 'jp_mst_ko_patch.json').read_text(encoding='utf-8'))
        version = str(patch_doc['version'])
        spec = patch_doc['files']['Ver4493_TK61DudV.dat']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'Lapis'
            state_dir = root / 'exvius' / 'state'
            ios_mst = root / 'ffbe' / 'mst'
            state_dir.mkdir(parents=True)
            ios_mst.mkdir(parents=True)
            for bname in patch_doc['files']:
                src = Path(KO_MST_DIR) / bname
                if src.is_file():
                    (root / bname).write_bytes(src.read_bytes())

            # Case A: target is already up-to-date ('ok'), only ffbe/mst/Ver4493_TK61DudV.dat is patched.
            (ios_mst / 'Ver4493_TK61DudV.dat').write_bytes(b'dummy\n' * spec['total_lines'])
            (root / 'TK61DudV.i').write_bytes(b'stale_root_idx')
            (ios_mst / 'TK61DudV.i').write_bytes(b'stale_mst_idx')
            srv = types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=str(state_dir / 'state.json')))
            jp_korean.apply_mst_ko_patch(srv)
            self.assertFalse((root / 'TK61DudV.i').exists())
            self.assertFalse((ios_mst / 'TK61DudV.i').exists())

            # Case B: existing v0.1.10-hotfix user with ':ios_mst' stamp and stale root .i index.
            stamp = root / 'exvius' / 'mst_ko_patch.stamp'
            stamp.write_text(version + ':ios_mst', encoding='utf-8')
            (root / 'TK61DudV.i').write_bytes(b'stale_root_idx_from_hotfix')
            (ios_mst / 'TK61DudV.i').write_bytes(b'stale_mst_idx_from_hotfix')
            jp_korean.apply_mst_ko_patch(srv)
            self.assertFalse((root / 'TK61DudV.i').exists())
            self.assertFalse((ios_mst / 'TK61DudV.i').exists())
            self.assertTrue(
                stamp.read_text(encoding='utf-8').strip().startswith(version + ':ios_mst_idx3|')
            )

            # Case C: partial sha_mismatch (verified < len(files)) does NOT delete unmodified .dat's .i on subsequent boots.
            (root / 'Ver12_QH70YTbz.dat').write_bytes(b'corrupted_partial\n')
            stamp.unlink()
            (root / 'TK61DudV.i').write_bytes(b'rebuilt_by_client')
            jp_korean.apply_mst_ko_patch(srv)
            self.assertTrue((root / 'TK61DudV.i').exists())
            jp_korean.apply_mst_ko_patch(srv)
            self.assertTrue((root / 'TK61DudV.i').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
