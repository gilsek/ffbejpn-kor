"""Standalone unit tests for v0.2.1 crash fixes (5J14x3Qz VisionCardMix refusal + native guard metadata).

Run:
    python -I -X utf8 build/test_v021_crash_fixes.py -v
"""
from __future__ import annotations

import json
import os
import pathlib
import site
import sys
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(
    os.environ.get('EXVIUS_ENGINE_SERVER')
    or r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
)
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

os.environ['MST_DIR'] = str(JP_MST)
os.environ['TEXT_DIR'] = str(JP_ENGINE / 'static' / 'text_decoded')
sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import capture_server as cs  # noqa: E402
import data_paths as dp  # noqa: E402
import exvius_actions as ea  # noqa: E402
import exvius_actions_shops as sh  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state as fs  # noqa: E402
import jp_compat  # noqa: E402
import player_state as ps  # noqa: E402

dp.MST_DIR = str(JP_MST)
ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)

fs.State.player = ps.PlayerState(ps.default_state(), mode='live')
jp_compat.install(cs)


def _valid_vc_master_id() -> str:
    table = sh._table('F_VISION_CARD_MST', '5giCMUd2')
    for vid, row in table.items():
        if vid == '__rows__':
            continue
        cap = int(row.get('aU3o2D4t', 1))
        if cap >= 2:
            return str(vid)
    raise AssertionError('No F_VISION_CARD_MST entry with cap >= 2 found')


def _fresh_player(mode: str = 'live', gil: int = 100000) -> tuple[ps.PlayerState, str]:
    import copy
    p = ps.PlayerState(ps.default_state(), mode=mode)
    p.data.setdefault('currencies', {})['gil'] = gil
    p.data.setdefault('profile', {})['decorate_home_vc_id'] = ''
    vc_mst = _valid_vc_master_id()
    p.data['vision_cards'] = [
        {'user_vc_id': '9001', 'vc_id': vc_mst, 'level': 1, 'exp': 0, 'total_exp': 0},
        {'user_vc_id': '9002', 'vc_id': vc_mst, 'level': 1, 'exp': 0, 'total_exp': 0},
        {'user_vc_id': '9003', 'vc_id': vc_mst, 'level': 1, 'exp': 0, 'total_exp': 0},
    ]
    template = copy.deepcopy(p.data['roster'][0])
    u_active = copy.deepcopy(template)
    u_active['instance_id'] = '990001'
    u_active['vision_card'] = ''
    u_active['shift_vision_card'] = ''
    u_bench = copy.deepcopy(template)
    u_bench['instance_id'] = '990002'
    u_bench['vision_card'] = ''
    u_bench['shift_vision_card'] = ''
    p.data['roster'] = [u_active, u_bench]
    deck0 = copy.deepcopy(p.data['party']['decks'][0])
    deck0['members'] = [{'member_type': 1, 'disp_order': 1, 'instance_id': '990001'}]
    p.data['party'] = {
        'active_deck': deck0['id'],
        'decks': [deck0],
        'special': {},
    }
    p.dirty = False
    fs.State.player = p
    fp.State.player = p
    return p, vc_mst


def _vc_mix_req(base_id: str, mat_ids: list[str]) -> dict:
    return {'oh5yce1m': [{'gXb32xzQ': base_id, 'iUeA3z71': ','.join(mat_ids)}]}


class TestVisionCardMixRefusal(unittest.TestCase):
    def test_01_normal_mix_succeeds_without_error_popup(self):
        p, _ = _fresh_player(gil=50000)
        out = ea.HANDLERS['5J14x3Qz']({}, _vc_mix_req('9001', ['9002']))
        self.assertIn('oh5yce1m', out)
        self.assertNotIn('bCf65yoK', out)
        self.assertEqual(out['oh5yce1m'][0]['gXb32xzQ'], '9001')
        self.assertEqual(out['oh5yce1m'][0]['iUeA3z71'], '9002')
        owned = {str(c['user_vc_id']) for c in p.data['vision_cards']}
        self.assertEqual(owned, {'9001', '9003'})
        self.assertLess(p.currencies['gil'], 50000)

    def test_02_active_party_equipped_vc_refused_with_popup_and_no_strip(self):
        p, _ = _fresh_player(gil=50000)
        p.data['roster'][0]['vision_card'] = '0-9002'  # active party unit
        out = ea.HANDLERS['5J14x3Qz']({}, _vc_mix_req('9001', ['9002']))
        self.assertNotIn('oh5yce1m', out)
        self.assertIn('bCf65yoK', out)
        msg = out['bCf65yoK'][0]
        self.assertEqual(msg['D8aznm56'], '1')
        self.assertEqual(msg['5oHZM9zK'], '2')
        self.assertIn('장착', msg['Wk1v6upb'])
        # Active unit's equipped VC and card inventory remain completely untouched.
        self.assertEqual(p.data['roster'][0]['vision_card'], '0-9002')
        self.assertEqual({str(c['user_vc_id']) for c in p.data['vision_cards']}, {'9001', '9002', '9003'})
        self.assertEqual(p.currencies['gil'], 50000)

    def test_03_home_display_vc_refused_with_popup_and_preserved(self):
        p, _ = _fresh_player(gil=50000)
        p.data['profile']['decorate_home_vc_id'] = '9002'
        out = ea.HANDLERS['5J14x3Qz']({}, _vc_mix_req('9001', ['9002']))
        self.assertNotIn('oh5yce1m', out)
        self.assertIn('bCf65yoK', out)
        msg = out['bCf65yoK'][0]
        self.assertEqual(msg['D8aznm56'], '1')
        self.assertEqual(msg['5oHZM9zK'], '2')
        self.assertIn('홈 화면', msg['Wk1v6upb'])
        self.assertEqual(p.data['profile']['decorate_home_vc_id'], '9002')
        self.assertEqual({str(c['user_vc_id']) for c in p.data['vision_cards']}, {'9001', '9002', '9003'})

    def test_04_offparty_ghost_vc_autocleared_and_mix_succeeds(self):
        p, vc_mst = _fresh_player(gil=50000)
        # Off-party bench unit holds stale ghost VC equip (client never shows it or unequips it).
        p.data['roster'][1]['vision_card'] = f'{vc_mst}-9002'
        p.data['roster'][1]['shift_vision_card'] = f'{vc_mst}-9002'
        out = ea.HANDLERS['5J14x3Qz']({}, _vc_mix_req('9001', ['9002']))
        self.assertIn('oh5yce1m', out)
        self.assertNotIn('bCf65yoK', out)
        self.assertEqual(p.data['roster'][1]['vision_card'], '')
        self.assertEqual(p.data['roster'][1]['shift_vision_card'], '')
        self.assertEqual({str(c['user_vc_id']) for c in p.data['vision_cards']}, {'9001', '9003'})
        self.assertTrue(p.dirty)

    def test_05_insufficient_gil_refused_and_restores_offparty_ghost(self):
        p, vc_mst = _fresh_player(gil=0)
        p.data['roster'][1]['vision_card'] = f'{vc_mst}-9002'
        out = ea.HANDLERS['5J14x3Qz']({}, _vc_mix_req('9001', ['9002']))
        self.assertNotIn('oh5yce1m', out)
        self.assertIn('bCf65yoK', out)
        msg = out['bCf65yoK'][0]
        self.assertEqual(msg['D8aznm56'], '1')
        self.assertEqual(msg['5oHZM9zK'], '2')
        self.assertIn('길', msg['Wk1v6upb'])
        # Ghost VC and dirty flag restored on refusal (zero mutation).
        self.assertEqual(p.data['roster'][1]['vision_card'], f'{vc_mst}-9002')
        self.assertFalse(p.dirty)
        self.assertEqual({str(c['user_vc_id']) for c in p.data['vision_cards']}, {'9001', '9002', '9003'})

    def test_06_inconsistent_exp_and_frozen_mode_refused_with_popup(self):
        p, _ = _fresh_player(gil=50000)
        p.data['vision_cards'][0]['total_exp'] = 999999  # inconsistent with level=1, exp=0
        out = ea.HANDLERS['5J14x3Qz']({}, _vc_mix_req('9001', ['9002']))
        self.assertNotIn('oh5yce1m', out)
        self.assertIn('bCf65yoK', out)
        self.assertEqual(out['bCf65yoK'][0]['D8aznm56'], '1')
        self.assertEqual(out['bCf65yoK'][0]['5oHZM9zK'], '2')

        p2, _ = _fresh_player(mode='frozen', gil=50000)
        out2 = ea.HANDLERS['5J14x3Qz']({}, _vc_mix_req('9001', ['9002']))
        self.assertNotIn('oh5yce1m', out2)
        self.assertIn('bCf65yoK', out2)
        self.assertIn('계정 상태', out2['bCf65yoK'][0]['Wk1v6upb'])
        self.assertEqual(len(p2.data['vision_cards']), 3)

    def test_07_active_deployed_shift_vc_refused_with_popup_and_preserved(self):
        p, vc_mst = _fresh_player(gil=50000)
        p.data['roster'][0]['shift_vision_card'] = f'{vc_mst}-9002'  # active party unit BS form
        out = ea.HANDLERS['5J14x3Qz']({}, _vc_mix_req('9001', ['9002']))
        self.assertNotIn('oh5yce1m', out)
        self.assertIn('bCf65yoK', out)
        self.assertIn('장착', out['bCf65yoK'][0]['Wk1v6upb'])
        self.assertEqual(p.data['roster'][0]['shift_vision_card'], f'{vc_mst}-9002')
        self.assertEqual({str(c['user_vc_id']) for c in p.data['vision_cards']}, {'9001', '9002', '9003'})
        self.assertEqual(p.currencies['gil'], 50000)

    def test_08_mix_scrubs_dangling_vc_in_deck_equips_special_and_party_register(self):
        p, vc_mst = _fresh_player(gil=50000)
        deck0_id = str(p.data['party']['decks'][0]['id'])
        p.data['party']['deck_equips'] = {
            deck0_id: {
                '990001': {'vision_card': f'{vc_mst}-9001', 'shift_vision_card': ''},
                '990002': {'vision_card': f'{vc_mst}-9002', 'shift_vision_card': '0-9002'},
            },
            '1': {
                '990001': {'vision_card': f'{vc_mst}-9002', 'shift_vision_card': f'{vc_mst}-9003'},
            },
        }
        sp7 = p.special_party('7')
        sp7_did = str(sp7['decks'][0]['id'])
        sp7['deck_equips'] = {
            sp7_did: {
                '990002': {'vision_card': f'0-9002-{vc_mst}', 'shift_vision_card': f'9002-{vc_mst}'},
                '990001': {'vision_card': f'0-9003-{vc_mst}', 'shift_vision_card': ''},
            },
        }
        p.data['exvius_party_register'] = {
            'slots': {
                '1:0': {
                    'loadouts': {
                        '990001': {'vision_card': f'{vc_mst}-9002', 'shift_vision_card': '0-9003'},
                        '990002': {'vision_card': '9002', 'shift_vision_card': f'{vc_mst}-9001'},
                    },
                },
            },
        }
        out = ea.HANDLERS['5J14x3Qz']({}, _vc_mix_req('9001', ['9002']))
        self.assertIn('oh5yce1m', out)
        self.assertNotIn('bCf65yoK', out)
        self.assertEqual({str(c['user_vc_id']) for c in p.data['vision_cards']}, {'9001', '9003'})
        # All consumed 9002 refs scrubbed to "", while owned 9001 & 9003 refs remain intact.
        self.assertEqual(p.data['party']['deck_equips'][deck0_id]['990001']['vision_card'], f'{vc_mst}-9001')
        self.assertEqual(p.data['party']['deck_equips'][deck0_id]['990002']['vision_card'], '')
        self.assertEqual(p.data['party']['deck_equips'][deck0_id]['990002']['shift_vision_card'], '')
        self.assertEqual(p.data['party']['deck_equips']['1']['990001']['vision_card'], '')
        self.assertEqual(p.data['party']['deck_equips']['1']['990001']['shift_vision_card'], f'{vc_mst}-9003')
        self.assertEqual(sp7['deck_equips'][sp7_did]['990002']['vision_card'], '')
        self.assertEqual(sp7['deck_equips'][sp7_did]['990002']['shift_vision_card'], '')
        self.assertEqual(sp7['deck_equips'][sp7_did]['990001']['vision_card'], f'0-9003-{vc_mst}')
        reg_loadouts = p.data['exvius_party_register']['slots']['1:0']['loadouts']
        self.assertEqual(reg_loadouts['990001']['vision_card'], '')
        self.assertEqual(reg_loadouts['990001']['shift_vision_card'], '0-9003')
        self.assertEqual(reg_loadouts['990002']['vision_card'], '')
        self.assertEqual(reg_loadouts['990002']['shift_vision_card'], f'{vc_mst}-9001')
        # Projected equip rows in the 5J14x3Qz reply itself must carry no dangling 9002.
        for tag in ('TJ9eL80N', 'DW7uH6Mn'):
            for row in out.get(tag, []):
                self.assertNotIn('9002', str(row.get('nQ1iAGf3', '')))

    def test_09_normalise_scrubs_unowned_vc_on_save_reload_and_preserves_owned(self):
        import copy
        p, vc_mst = _fresh_player(gil=50000)
        p.special_party('7')
        # Drop 9002 from vision_cards (same master vc_id as owned 9001/9003) and simulate save reload.
        raw = copy.deepcopy(p.data)
        raw['vision_cards'] = [c for c in raw['vision_cards'] if str(c['user_vc_id']) != '9002']
        raw['roster'][0]['vision_card'] = f'{vc_mst}-9001'
        raw['roster'][0]['shift_vision_card'] = f'{vc_mst}-9002'
        raw['roster'][1]['vision_card'] = '0-9002'
        raw['roster'][1]['shift_vision_card'] = f'9003-{vc_mst}'
        deck0_id = str(raw['party']['decks'][0]['id'])
        raw['party']['deck_equips'] = {
            deck0_id: {
                '990001': {'vision_card': f'{vc_mst}-9001', 'shift_vision_card': f'0-9002-{vc_mst}'},
                '990002': {'vision_card': '9002', 'shift_vision_card': '0-9003'},
            },
        }
        sp7_did = str(raw['party']['special']['7']['decks'][0]['id'])
        raw['party']['special']['7']['deck_equips'] = {
            sp7_did: {
                '990002': {'vision_card': f'{vc_mst}-9002', 'shift_vision_card': f'0-9001-{vc_mst}'},
            },
        }
        raw['exvius_party_register'] = {
            'slots': {
                '1:0': {
                    'loadouts': {
                        '990001': {'vision_card': f'9002-{vc_mst}', 'shift_vision_card': '0-9003'},
                    },
                },
            },
        }
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            save_path = pathlib.Path(td) / 'state.json'
            save_path.write_text(json.dumps(ps._serialise(raw)), encoding='utf-8')
            reloaded = ps.PlayerState.load(str(save_path), mode='live')
        self.assertEqual(reloaded.data['roster'][0]['vision_card'], f'{vc_mst}-9001')
        self.assertEqual(reloaded.data['roster'][0]['shift_vision_card'], '')
        self.assertEqual(reloaded.data['roster'][1]['vision_card'], '')
        self.assertEqual(reloaded.data['roster'][1]['shift_vision_card'], f'9003-{vc_mst}')
        self.assertEqual(reloaded.data['party']['deck_equips'][deck0_id]['990001']['vision_card'], f'{vc_mst}-9001')
        self.assertEqual(reloaded.data['party']['deck_equips'][deck0_id]['990001']['shift_vision_card'], '')
        self.assertEqual(reloaded.data['party']['deck_equips'][deck0_id]['990002']['vision_card'], '')
        self.assertEqual(reloaded.data['party']['deck_equips'][deck0_id]['990002']['shift_vision_card'], '0-9003')
        self.assertEqual(reloaded.data['party']['special']['7']['deck_equips']['0']['990002']['vision_card'], '')
        self.assertEqual(
            reloaded.data['party']['special']['7']['deck_equips']['0']['990002']['shift_vision_card'],
            f'0-9001-{vc_mst}',
        )
        self.assertEqual(reloaded.data['exvius_party_register']['slots']['1:0']['loadouts']['990001']['vision_card'], '')
        self.assertEqual(
            reloaded.data['exvius_party_register']['slots']['1:0']['loadouts']['990001']['shift_vision_card'],
            '0-9003',
        )

        # Missing, empty, or corrupt vision_cards must NOT wipe existing vision_card fields
        # across roster, deck_equips, or party_register (including via ps._upgrade and PlayerState.load).
        raw_missing = copy.deepcopy(p.data)
        raw_missing.pop('vision_cards', None)
        raw_missing['roster'][0]['vision_card'] = f'{vc_mst}-9001'
        raw_missing['roster'][0]['shift_vision_card'] = '0-9002'
        raw_missing['roster'][1]['vision_card'] = '0-9999999'
        raw_missing['party']['deck_equips'] = {
            deck0_id: {
                '990001': {'vision_card': f'{vc_mst}-9001', 'shift_vision_card': '0-9002'},
            },
        }
        raw_missing['exvius_party_register'] = {
            'slots': {
                '1:0': {
                    'loadouts': {
                        '990001': {'vision_card': '0-9002', 'shift_vision_card': f'{vc_mst}-9003'},
                    },
                },
            },
        }

        upgraded_missing = ps._upgrade(copy.deepcopy(raw_missing))
        self.assertEqual(upgraded_missing['roster'][0]['vision_card'], f'{vc_mst}-9001')
        self.assertEqual(upgraded_missing['roster'][0]['shift_vision_card'], '0-9002')
        self.assertEqual(upgraded_missing['roster'][1]['vision_card'], '0-9999999')
        self.assertEqual(upgraded_missing['party']['deck_equips'][deck0_id]['990001']['vision_card'], f'{vc_mst}-9001')
        self.assertEqual(upgraded_missing['party']['deck_equips'][deck0_id]['990001']['shift_vision_card'], '0-9002')
        self.assertEqual(
            upgraded_missing['exvius_party_register']['slots']['1:0']['loadouts']['990001']['vision_card'],
            '0-9002',
        )
        self.assertEqual(
            upgraded_missing['exvius_party_register']['slots']['1:0']['loadouts']['990001']['shift_vision_card'],
            f'{vc_mst}-9003',
        )

        with tempfile.TemporaryDirectory() as td:
            save_missing = pathlib.Path(td) / 'state_no_vcs.json'
            serialised_missing = ps._serialise(raw_missing)
            serialised_missing.pop('vision_cards', None)
            save_missing.write_text(json.dumps(serialised_missing), encoding='utf-8')
            reloaded_missing = ps.PlayerState.load(str(save_missing), mode='live')
        self.assertEqual(reloaded_missing.data['roster'][0]['vision_card'], f'{vc_mst}-9001')
        self.assertEqual(reloaded_missing.data['roster'][0]['shift_vision_card'], '0-9002')
        self.assertEqual(reloaded_missing.data['roster'][1]['vision_card'], '0-9999999')
        self.assertEqual(reloaded_missing.data['party']['deck_equips'][deck0_id]['990001']['vision_card'], f'{vc_mst}-9001')
        self.assertEqual(reloaded_missing.data['party']['deck_equips'][deck0_id]['990001']['shift_vision_card'], '0-9002')
        self.assertEqual(
            reloaded_missing.data['exvius_party_register']['slots']['1:0']['loadouts']['990001']['vision_card'],
            '0-9002',
        )
        self.assertEqual(
            reloaded_missing.data['exvius_party_register']['slots']['1:0']['loadouts']['990001']['shift_vision_card'],
            f'{vc_mst}-9003',
        )

        raw_empty = copy.deepcopy(raw_missing)
        raw_empty['vision_cards'] = []
        upgraded_empty = ps._upgrade(raw_empty)
        self.assertEqual(upgraded_empty['roster'][0]['vision_card'], f'{vc_mst}-9001')
        self.assertEqual(upgraded_empty['roster'][0]['shift_vision_card'], '0-9002')

        raw_bad_list = copy.deepcopy(p.data)
        raw_bad_list['vision_cards'] = ['corrupt']
        raw_bad_list['roster'][0]['vision_card'] = '0-9002'
        out_bad = ps._normalise(raw_bad_list)
        self.assertEqual(out_bad['roster'][0]['vision_card'], '0-9002')

    def test_10_multi_vc_scrub_preserves_owned_part_in_at_and_pipe_strings(self):
        import jp_equip_grow as jeg
        p, _ = _fresh_player(gil=50000)
        p.data['vision_cards'] = [c for c in p.data['vision_cards'] if str(c['user_vc_id']) != '9002']
        p.data['roster'][0]['vision_card'] = '0-9001@1-9002'
        p.data['roster'][0]['shift_vision_card'] = '0-9002|0-9003'
        p.data['roster'][1]['vision_card'] = '0-9002@1-9999'
        p.data['roster'][1]['shift_vision_card'] = '0-9001|0-9002'

        cleared = jeg.scrub_unowned_vision_cards(p.data)
        self.assertEqual(cleared, 4)
        self.assertEqual(p.data['roster'][0]['vision_card'], '0-9001')
        self.assertEqual(p.data['roster'][0]['shift_vision_card'], '0-0|0-9003')
        self.assertEqual(p.data['roster'][1]['vision_card'], '')
        self.assertEqual(p.data['roster'][1]['shift_vision_card'], '0-9001|0-0')


class TestNativeCrashGuardMetadata(unittest.TestCase):
    def test_new_crash_guard_sites_registered_for_android_and_ios(self):
        sites = json.loads((REPO / 'build/static_patch/sites/jp_crash_guards.json').read_text(encoding='utf-8'))
        by_handler = {s['handler']: s for s in sites}
        src = (REPO / 'build/static_patch/src/jp_crash_guards.c').read_text(encoding='utf-8')
        imap = json.loads((REPO / 'build/ios/ios_addr_map.json').read_text(encoding='utf-8'))
        off_map = {x['label']: x for x in imap['in_func_offsets']}

        expected = (
            'crash_guard_vc_mix_dir_init',
            'crash_guard_vc_mix_dir_base',
            'crash_guard_vc_mix_dir_update',
            'crash_guard_unit_detail_push_item',
            'crash_guard_map_update_player_chip',
            'crash_guard_map_char_update_anime_chip',
            'crash_guard_map_event_update_chip',
            'crash_guard_unit_detail_lb_name',
        )
        for h in expected:
            self.assertIn(h, by_handler)
            self.assertIn(f'int exvkr_h_{h}(exvkr_ctx *c)', src)
            s = by_handler[h]
            if 'symbol' in s:
                ent = imap['symbols'].get(s['symbol'])
                self.assertIsNotNone(ent, f'missing iOS symbol {s["symbol"]}')
                self.assertEqual(ent['status'], 'verified')
                self.assertTrue(ent.get('ios_va'))
            else:
                ent = off_map.get(f'site:jp_crash_guards.json:{h}')
                self.assertIsNotNone(ent, f'missing iOS offset for {h}')
                self.assertEqual(ent['status'], 'verified')
                self.assertTrue(ent.get('ios_va'))


class TestVisionCardLiveSync(unittest.TestCase):
    """Verify live 4hPYneL3 projection, unique user_vc_id allocation, and post-restart parity."""

    @staticmethod
    def _call_pipeline(spec, reply_id: str, plaintext: str = '{}'):
        return cs.reply_pipeline(spec, reply_id=reply_id, plaintext=plaintext, mid=None, spec_key=reply_id)

    @staticmethod
    def _assert_restart_parity(tc, player, reply_vc_rows):
        import copy
        reloaded = ps.PlayerState(copy.deepcopy(player.data), mode='live')
        tc.assertEqual(reply_vc_rows, reloaded.vision_card_rows())

    def test_01_nv_summon_projects_4hPYneL3_and_deduplicates_colliding_user_vc_id(self):
        import ffbe_gacha as fg
        p, vc_mst = _fresh_player(gil=100000)
        p.data['vision_cards'] = [
            {'user_vc_id': '5550001', 'vc_id': vc_mst, 'level': 1, 'exp': 0, 'total_exp': 0},
        ]
        nv_unit_id = '100031007'
        expected_vc = ps.nv_vision_card(nv_unit_id)
        banner = {
            'id': '99998881',
            'detail_id': '999988811',
            'name': 'VC Live Sync Test',
            'type': 'normal',
            'draws': 1,
            'cost': {'kind': 'free', 'amount': 0},
            'pool': [{'unit_id': nv_unit_id, 'rarity': 7, 'rate': 100.0}],
        }
        orig_banners = fg.all_banners
        orig_grant_unit = p.grant_unit

        def _colliding_grant_unit(master_id, granted_rarity=None, first_get_unit_id=None, instance_id=None):
            return orig_grant_unit(
                master_id,
                granted_rarity=granted_rarity,
                first_get_unit_id=first_get_unit_id,
                instance_id='5550001',
            )

        fg.all_banners = lambda: [banner]
        p.grant_unit = _colliding_grant_unit
        try:
            req = json.dumps({'5yLD4dYI': [{'X1IuZnj2': '99998881', 'nqzG3b2v': '999988811', '2RtVPS3b': '1'}]})
            out = self._call_pipeline({'5yLD4dYI': [{}]}, '9fVIioy1', req)
        finally:
            fg.all_banners = orig_banners
            p.grant_unit = orig_grant_unit

        self.assertIn('4hPYneL3', out)
        rows = out['4hPYneL3']
        self.assertEqual(len(rows), 2)
        uids = [r['gXb32xzQ'] for r in rows]
        self.assertEqual(len(set(uids)), 2, 'colliding user_vc_id must be deduplicated')
        new_row = next(r for r in rows if r['gXb32xzQ'] != '5550001')
        self.assertEqual(new_row['5giCMUd2'], expected_vc)
        self.assertEqual(new_row['7wV3QZ80'], '1')
        # eb2ANT1m and 8schfem9 must reference the deduplicated user_vc_id
        gnode = out['5yLD4dYI'][0]
        self.assertIn(f'27:{expected_vc}:{new_row["gXb32xzQ"]}', gnode.get('eb2ANT1m', ''))
        self.assertIn(f'{new_row["gXb32xzQ"]}:', gnode.get('8schfem9', ''))
        self._assert_restart_parity(self, p, rows)

    def test_02_ex_awakening_handles_non_numeric_vc_id_and_projects_4hPYneL3(self):
        p, vc_mst = _fresh_player(gil=2000000)
        p.data['vision_cards'] = [
            {'user_vc_id': 'legacy-vc-1', 'vc_id': vc_mst, 'level': 1, 'exp': 0, 'total_exp': 0},
        ]
        u = p.grant_unit('100031007', granted_rarity=7)
        u['nv_ex_level'] = 2
        p.grant_item(20, 250000040, 200)
        p.grant_item(20, 293000100, 2)
        req = json.dumps({
            '14vWb7kX': [{
                'og2GHy49': str(u['instance_id']),
                'KCk8u0am': '20:250000040:200,20:293000100:2',
                'Knra4I19': '0',
            }],
        })
        out = self._call_pipeline({}, 'k6NI9Tm1', req)
        self.assertIn('4hPYneL3', out)
        self.assertEqual(u['nv_ex_level'], 3)
        vc_ids = [r['5giCMUd2'] for r in out['4hPYneL3']]
        self.assertIn('100000501', vc_ids)
        self.assertEqual(len({r['gXb32xzQ'] for r in out['4hPYneL3']}), len(out['4hPYneL3']))
        self._assert_restart_parity(self, p, out['4hPYneL3'])

    def test_03_shop_grant_preserves_level_and_projects_4hPYneL3_via_W58vo4Hp(self):
        import exvius_shop_catalogue as esc
        p, vc_mst = _fresh_player(gil=100000)
        p.data['currencies']['lapis_free'] = 5000
        p.data['vision_cards'] = [
            {'user_vc_id': 'non-numeric-0', 'vc_id': vc_mst, 'level': 1, 'exp': 0, 'total_exp': 0},
        ]
        req = json.dumps({'4mrD6JuA': [{'jPV7Xc4N': '940000012', 'Qy5EvcK1': '1'}]})
        out = self._call_pipeline({}, 'W58vo4Hp', req)
        self.assertIn('4hPYneL3', out)
        self.assertIn('900020101', [r['5giCMUd2'] for r in out['4hPYneL3']])
        self._assert_restart_parity(self, p, out['4hPYneL3'])
        # Also verify level > 1 preservation & _card_progress compatibility via wrapped _grant
        esc._grant([{'kind': 27, 'id': int(vc_mst), 'count': 1, 'level': 2}])
        lv2_card = p.data['vision_cards'][-1]
        self.assertEqual(lv2_card['level'], 2)
        self.assertNotIn('exp', lv2_card)
        master = sh._table('F_VISION_CARD_MST', '5giCMUd2')[vc_mst]
        cap, lv, exp, total, _ = sh._card_progress(lv2_card, master)
        self.assertEqual(lv, 2)
        self.assertEqual(exp, 0)
        self.assertGreaterEqual(cap, 2)
        self.assertGreater(total, 0)

    def test_04_mail_claim_kind_27_projects_4hPYneL3(self):
        p, vc_mst = _fresh_player(gil=100000)
        p.data['vision_cards'] = []
        p.deliver_mail('VC Mail Test', [(27, int(vc_mst), 1)], mail_id='900000099901')
        req = json.dumps({'rStH7od8': [{'gSEN0jb7': '1', 'Qe02W7rX': '900000099901'}]})
        out = self._call_pipeline({}, 'XK7efER9', req)
        self.assertIn('4hPYneL3', out)
        self.assertEqual(len(out['4hPYneL3']), 1)
        self.assertEqual(out['4hPYneL3'][0]['5giCMUd2'], vc_mst)
        self.assertEqual(out['4hPYneL3'][0]['7wV3QZ80'], '1')
        self._assert_restart_parity(self, p, out['4hPYneL3'])

    def test_05_non_projecting_endpoints_inject_4hPYneL3_and_ap9do2GX(self):
        p, vc_mst = _fresh_player(gil=100000)
        p.data['vision_cards'] = []
        # 5a. _project_reward_groups_to_reply handles kind 27 directly
        p._grant_items([{'kind': 27, 'id': int(vc_mst), 'count': 1, 'level': 1}])
        direct_out = jp_compat._project_reward_groups_to_reply(
            p, [{'kind': 27, 'id': int(vc_mst), 'count': 1}], {},
        )
        self.assertIn('4hPYneL3', direct_out)
        self.assertEqual(len(direct_out['4hPYneL3']), 1)

        # 5b. An endpoint (e.g. daily quest / CoW / battle drop / field treasure) that grants kind 27
        #     without emitting any player group in its own reply still gets 4hPYneL3 + ap9do2GX live!
        p.data['vision_cards'] = []
        custom_rid = 'ZZ_VC_TEST_NOPROJ'

        def _silent_vc_handler(spec, req):
            p._grant_items([{'kind': 27, 'id': int(vc_mst), 'count': 1, 'level': 1}])
            return {'Hqdgx83H': [{'ok': '1'}]}

        ea.HANDLERS[custom_rid] = _silent_vc_handler
        try:
            out = self._call_pipeline({}, custom_rid, '{}')
        finally:
            ea.HANDLERS.pop(custom_rid, None)

        self.assertIn('4hPYneL3', out)
        self.assertIn('ap9do2GX', out)
        self.assertEqual(len(out['4hPYneL3']), 1)
        self.assertEqual(out['4hPYneL3'][0]['5giCMUd2'], vc_mst)
        self.assertEqual(out['4hPYneL3'][0]['7wV3QZ80'], '1')
        self._assert_restart_parity(self, p, out['4hPYneL3'])

    def test_06_vision_card_mix_and_empty_reply_vc_sync(self):
        p, vc_mst = _fresh_player(gil=50000)
        req = json.dumps(_vc_mix_req('9001', ['9002']))
        out = self._call_pipeline({}, '5J14x3Qz', req)
        self.assertIn('4hPYneL3', out)
        # Mode 1 mix preserves surviving cards (base updated, consumed 9002 omitted from 4hPYneL3)
        self.assertEqual([r['gXb32xzQ'] for r in out['4hPYneL3']], ['9001', '9003'])
        self.assertNotIn('2Xi0wuGA', out)
        self._assert_restart_parity(self, p, out['4hPYneL3'])

        # Even an action returning an empty dict {} after mutating vision_cards gets live 4hPYneL3 + ap9do2GX
        p, _ = _fresh_player(gil=50000)
        p.data['vision_cards'] = []
        custom_rid = 'ZZ_VC_TEST_EMPTY'

        def _empty_reply_vc_handler(spec, req):
            p._grant_items([{'kind': 27, 'id': int(vc_mst), 'count': 1, 'level': 1}])
            return {}

        ea.HANDLERS[custom_rid] = _empty_reply_vc_handler
        try:
            out_empty = self._call_pipeline({}, custom_rid, '{}')
        finally:
            ea.HANDLERS.pop(custom_rid, None)
        self.assertIn('4hPYneL3', out_empty)
        self.assertIn('ap9do2GX', out_empty)
        self.assertEqual(len(out_empty['4hPYneL3']), 1)
        self._assert_restart_parity(self, p, out_empty['4hPYneL3'])

    def test_07_vc_mutation_with_bCf65yoK_and_pure_deletion_sync(self):
        p, vc_mst = _fresh_player(gil=50000)
        p.data['vision_cards'] = []
        rid_warn = 'ZZ_VC_TEST_BCF65YOK_MUTATE'

        def _warn_and_grant_handler(spec, req):
            p._grant_items([{'kind': 27, 'id': int(vc_mst), 'count': 1, 'level': 1}])
            return {'bCf65yoK': [{'D8aznm56': '1', '5oHZM9zK': '2', 'Wk1v6upb': 'partial warning'}]}

        ea.HANDLERS[rid_warn] = _warn_and_grant_handler
        try:
            out_warn = self._call_pipeline({}, rid_warn, '{}')
        finally:
            ea.HANDLERS.pop(rid_warn, None)
        self.assertIn('bCf65yoK', out_warn)
        self.assertIn('4hPYneL3', out_warn)
        self.assertIn('ap9do2GX', out_warn)
        self.assertEqual(len(out_warn['4hPYneL3']), 1)
        self._assert_restart_parity(self, p, out_warn['4hPYneL3'])

        # Pure deletion without oh5yce1m/2Xi0wuGA injects destructive 2Xi0wuGA live
        p2, _ = _fresh_player(gil=50000)
        rid_del = 'ZZ_VC_TEST_PURE_DELETE'

        def _pure_delete_handler(spec, req):
            p2.data['vision_cards'] = [
                c for c in p2.data['vision_cards'] if str(c['user_vc_id']) != '9002'
            ]
            p2.dirty = True
            return {'Hqdgx83H': [{'ok': '1'}]}

        ea.HANDLERS[rid_del] = _pure_delete_handler
        try:
            out_del = self._call_pipeline({}, rid_del, '{}')
        finally:
            ea.HANDLERS.pop(rid_del, None)
        self.assertIn('2Xi0wuGA', out_del)
        self.assertNotIn('4hPYneL3', out_del)
        self.assertEqual([r['gXb32xzQ'] for r in out_del['2Xi0wuGA']], ['9001', '9003'])
        self._assert_restart_parity(self, p2, out_del['2Xi0wuGA'])


class TestKnownModifiedMstTokens(unittest.TestCase):
    """Regression tests for jp_korean._KNOWN_MODIFIED_MST_TOKENS coverage & first_run invalidation."""

    def test_01_union_covers_jp_patch_v020_and_v021_including_0EvyjKh8(self):
        import re
        import jp_korean

        def _tok(name: str) -> str:
            m = re.match(r'^Ver\d+_([A-Za-z0-9]+)\.dat$', pathlib.Path(name).name)
            return m.group(1) if m else ''

        patch_path = REPO / 'build' / 'engine_overlay' / 'jp_mst_ko_patch.json'
        patch_tokens = {
            _tok(k) for k in json.loads(patch_path.read_text(encoding='utf-8'))['files'] if _tok(k)
        }
        v020_dir = REPO / 'build' / 'out' / 'v020_gl_port' / 'mst'
        v021_dir = REPO / 'build' / 'out' / 'v021_gl_events' / 'res' / 'mst'

        v020_tokens = {_tok(p.name) for p in v020_dir.glob('Ver*_*.dat') if _tok(p.name)} if v020_dir.is_dir() else set()
        v021_tokens = {_tok(p.name) for p in v021_dir.glob('Ver*_*.dat') if _tok(p.name)} if v021_dir.is_dir() else set()

        EXPECTED_KNOWN_MODIFIED_TOKENS = frozenset((
            '0EvyjKh8', '0vf1STU2', '1Bj4oy5Q', '1CUX0Qwr', '1jVfJ6CB', '1ks9q4Pj', '1r6jb9wB',
            '24Eka6wL', '27pGMZDm', '2p79TmkL', '2qDEnLF9', '35SAR4Ui', '4b6NcpLo', '4vVe2hpL',
            '60FtuAhp', '65fHqgnT', '6J8jwSDW', '6ucn8IZ4', '7FGj2bCh', '7s4egUBN', '7zEc85n1',
            '8i9R2qUY', '8qbVQUx5', '91D3CfxA', '9uqRjwS6', 'Af46DrVW', 'B7LnP2TH', 'B9K8ULHc',
            'DQ71KBSd', 'Da62x85q', 'E7YMdK3P', 'Eb5ewi87', 'F2mQ87Wt', 'F4iU3HVM', 'Fvix6V0n',
            'G9K8kLXz', 'GL9t6cMF', 'HfRPdg65', 'LM1APs6u', 'M9K0SJgR', 'Nny6xD90', 'P3raZX89',
            'PCm9K3no', 'QH70YTbz', 'RU2MH9o5', 'S67QEJsz', 'Snj41EiQ', 'SsidX62G', 'SuM2XA05',
            'Svq1K0rh', 'T46RpNZH', 'TK61DudV', 'WbK40XqE', 'Y3H1q2XS', 'Y9yix20c', 'ZQqB38Ns',
            'b2VdS9Pv', 'bqR4p8SN', 'c5T4PIyL', 'gd74jWQn', 'hJRV5oB0', 'i7STtbw8', 'jTGeKc87',
            'jqv20D3o', 'kMnY10ry', 'psuJ5VE2', 'qRb73JSY', 'sT9k7wLE', 'sd1a2bPL', 'utBeD01i',
            'v5aCt9ne', 'vdeSoq61', 'w5JFGPh3', 'y8G2PKDk', 'yu5rvEI3',
        ))

        known = jp_korean._KNOWN_MODIFIED_MST_TOKENS
        self.assertEqual(known, EXPECTED_KNOWN_MODIFIED_TOKENS)

        # 0EvyjKh8 (F_LIMITBURST_LV_MST), RU2MH9o5 (raid734), P3raZX89 (login bonus), and v020_gl_port tables.
        for must_have in ('0EvyjKh8', '0vf1STU2', '2p79TmkL', 'Eb5ewi87', 'P3raZX89', 'RU2MH9o5', 'sT9k7wLE', 'y8G2PKDk'):
            self.assertIn(must_have, known)

        self.assertTrue((patch_tokens | v020_tokens | v021_tokens).issubset(known))

    def test_02_first_run_unlinks_0EvyjKh8_and_preserves_untouched_base_index(self):
        import tempfile
        import time
        import jp_korean

        with tempfile.TemporaryDirectory() as td:
            nf = pathlib.Path(td)
            mst_dir = nf / 'res' / 'mst'
            mst_dir.mkdir(parents=True, exist_ok=True)

            now = time.time()
            # Modified v020_gl_port table: .i is newer than .dat so only _KNOWN_MODIFIED_MST_TOKENS triggers unlink.
            mod_dat = mst_dir / 'Ver1001_0EvyjKh8.dat'
            mod_idx = mst_dir / '0EvyjKh8.i'
            mod_dat.write_bytes(b'modified-v020-dat')
            mod_idx.write_bytes(b'stale-index')
            os.utime(mod_dat, (now - 100, now - 100))
            os.utime(mod_idx, (now, now))

            # Untouched base JP table: not in _KNOWN_MODIFIED_MST_TOKENS and .i is newer than .dat -> preserved.
            base_dat = mst_dir / 'Ver1001_ZZZZ9999.dat'
            base_idx = mst_dir / 'ZZZZ9999.i'
            base_dat.write_bytes(b'untouched-base-dat')
            base_idx.write_bytes(b'fresh-base-index')
            os.utime(base_dat, (now - 100, now - 100))
            os.utime(base_idx, (now, now))

            res = jp_korean.invalidate_stale_mst_indexes(nf)
            self.assertTrue(res['first_run'])
            self.assertEqual(res['scanned'], 2)
            self.assertEqual(res['unlinked'], 1)
            self.assertFalse(mod_idx.exists(), '0EvyjKh8.i must be unlinked on first_run')
            self.assertTrue(base_idx.exists(), 'untouched base .i must be preserved on first_run')
            self.assertTrue((nf / '.mst_dat_stamps.json').is_file())


class TestLoginBurstGroupsCacheSafety(unittest.TestCase):
    """Regression tests for jp_compat login-burst PlayerState.groups() cache safety."""

    @staticmethod
    def _settled_clean_player(gil: int = 50000):
        """Return a player whose one-time lazy groups() state (jp_explore, arena party) is already saved."""
        p, vc_mst = _fresh_player(gil=gil)
        # Simulate a persisted save: run groups() once outside burst, then mark clean as after save().
        p.groups()
        p.dirty = False
        p._jp_groups_cache = None
        return p, vc_mst

    def test_01_dirty_true_bypasses_and_does_not_populate_cache(self):
        # 1a. Uninitialized player where orig_groups() itself flips dirty=True must NOT populate cache.
        p_raw, _ = _fresh_player(gil=50000)
        p_raw.dirty = False
        p_raw.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='X07iYtp5')
        self.assertTrue(p_raw.dirty)
        self.assertIsNone(getattr(p_raw, '_jp_groups_cache', None))

        # 1b. Settled clean player populates cache during readonly burst, then dirty=True bypasses it.
        p, _ = self._settled_clean_player(gil=50000)
        p.data['currencies']['lapis_free'] = 100
        p.dirty = False

        r1 = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='X07iYtp5')
        self.assertEqual(r1['J3pAG0I5'][0]['T7sah9rc'], '100')
        self.assertIsNotNone(getattr(p, '_jp_groups_cache', None))

        # Setting dirty=True after direct mutation must bypass AND clear cache without populating it.
        p.data['currencies']['lapis_free'] = 7777
        p.dirty = True
        r2 = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='2eK5Vkr8')
        self.assertEqual(r2['J3pAG0I5'][0]['T7sah9rc'], '7777')
        self.assertIsNone(getattr(p, '_jp_groups_cache', None))

        # Subsequent call while still dirty also bypasses and leaves cache unpopulated.
        p.data['currencies']['lapis_free'] = 8888
        r3 = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='4rjw5pnv')
        self.assertEqual(r3['J3pAG0I5'][0]['T7sah9rc'], '8888')
        self.assertIsNone(getattr(p, '_jp_groups_cache', None))

        # Once clean again, burst call populates cache cleanly.
        p.dirty = False
        r4 = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='AJhnI37s')
        self.assertEqual(r4['J3pAG0I5'][0]['T7sah9rc'], '8888')
        self.assertIsNotNone(getattr(p, '_jp_groups_cache', None))

    def test_02_non_lapis_field_mutations_invalidate_cache_without_dirty(self):
        import copy
        p, _ = self._settled_clean_player(gil=50000)
        p.data['inventory']['items'] = [
            {'item_type': '20', 'item_id': '1000001', 'count': 5},
            {'item_type': '23', 'item_id': '2300001', 'count': 2},
            {'item_type': '22', 'item_id': '2200001', 'count': 1},
        ]
        p.data['inventory']['equipment'] = [
            {'item_id': '3000001', 'count': 2},
        ]
        p.data['exvius_map'] = {'quests': {'q1': {'id': 'q1', 'state': '1'}}}
        p.dirty = False

        def burst(rid='X07iYtp5'):
            return p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id=rid)

        # Warm cache.
        r0 = burst('X07iYtp5')
        self.assertIsNotNone(getattr(p, '_jp_groups_cache', None))
        self.assertEqual(r0['J3pAG0I5'][0]['cb3WmiD0'], '0')

        # 1. lapis_paid
        p.data['currencies']['lapis_paid'] = 1234
        self.assertEqual(burst('2eK5Vkr8')['J3pAG0I5'][0]['cb3WmiD0'], '1234')

        # 2. nrg & team profile fields
        p.data['rank']['nrg'] = 19
        p.data['profile']['message'] = 'cache-test-msg'
        r_team = burst('4rjw5pnv')
        self.assertEqual(r_team['3oU9Ktb7'][0]['B6kyCQ9M'], '19')
        self.assertEqual(r_team['3oU9Ktb7'][0]['Wk1v6upb'], 'cache-test-msg')

        # 3. roster in-place content change (same length)
        p.data['roster'][0]['level'] = 55
        self.assertEqual(burst('AJhnI37s')['B71MekS8'][0]['7wV3QZ80'], '55')

        # 4. bag item (type 20) in-place count change (same length)
        p.data['inventory']['items'][0]['count'] = 99
        bag = {r['tL6G9egd']: r['Qy5EvcK1'] for r in burst('X07iYtp5')['0dNXQa3R']}
        self.assertEqual(bag['1000001'], '99')

        # 5. important item (type 23) in-place count change
        p.data['inventory']['items'][1]['count'] = 17
        imp = {r['2dfixko3']: r['Qy5EvcK1'] for r in burst('2eK5Vkr8')['Md0N5abE']}
        self.assertEqual(imp['2300001'], '17')

        # 6. materia (type 22) in-place count change
        p.data['inventory']['items'][2]['count'] = 4
        mat = {r['H5jBL0Vf']: r['Qy5EvcK1'] for r in burst('4rjw5pnv')['rL81fVUI']}
        self.assertEqual(mat['2200001'], '4')

        # 7. equipment in-place count change
        p.data['inventory']['equipment'][0]['count'] = 6
        eq = {r['J1YX9kmM']: r['Qy5EvcK1'] for r in burst('AJhnI37s')['MBPCGT84']}
        self.assertEqual(eq['3000001'], '6')

        # 8. deck name & active_deck change
        p.data['party']['decks'][0]['name'] = 'RenamedDeck'
        p.data['party']['active_deck'] = 3
        r_deck = burst('X07iYtp5')
        self.assertEqual(r_deck['5Eb0Rig6'][0]['G4L0YIB2'], 'RenamedDeck')
        self.assertEqual(r_deck['8PEB5o7G'][0]['r21y0YzS'], '3')

        # 9. vision_cards in-place level change (same length)
        p.data['vision_cards'][0]['level'] = 7
        vcs = {r['gXb32xzQ']: r['7wV3QZ80'] for r in burst('2eK5Vkr8')['4hPYneL3']}
        self.assertEqual(vcs['9001'], '7')

        # 10. quests in-place content change (same length)
        p.data['exvius_map']['quests']['q1']['state'] = '2'
        self.assertEqual(burst('4rjw5pnv')['hQKAwj18'][0]['state'], '2')

        # 11. id(data) swap invalidates cache
        prev_key = p._jp_groups_cache[0]
        p.data = copy.deepcopy(p.data)
        burst('AJhnI37s')
        self.assertNotEqual(p._jp_groups_cache[0][0], prev_key[0])

    def test_03_row_dict_mutation_isolation_on_populate_and_hit(self):
        p, _ = self._settled_clean_player(gil=50000)
        p.data['currencies']['lapis_free'] = 500
        p.data['rank']['nrg'] = 33
        p.dirty = False

        p._jp_in_readonly_burst = True
        try:
            g1 = p.groups()  # populates cache
            self.assertIsNotNone(getattr(p, '_jp_groups_cache', None))
            cached_rows = p._jp_groups_cache[1]
            self.assertIsNot(g1['J3pAG0I5'][0], cached_rows['J3pAG0I5'][0])

            # Mutate returned inner dicts and outer lists from populating call.
            g1['J3pAG0I5'][0]['T7sah9rc'] = 'CORRUPTED_1'
            g1['B71MekS8'][0]['og2GHy49'] = 'CORRUPTED_UNIT'
            g1['B71MekS8'].append({'og2GHy49': 'INJECTED'})

            g2 = p.groups()  # served from cache
            self.assertEqual(g2['J3pAG0I5'][0]['T7sah9rc'], '500')
            self.assertEqual(g2['B71MekS8'][0]['og2GHy49'], '990001')
            self.assertEqual(len(g2['B71MekS8']), len(p.data['roster']))
            self.assertIsNot(g2['J3pAG0I5'][0], cached_rows['J3pAG0I5'][0])

            # Mutate returned inner dicts from cache-hit call.
            g2['J3pAG0I5'][0]['T7sah9rc'] = 'CORRUPTED_2'
            g2['3oU9Ktb7'][0]['B6kyCQ9M'] = '9999'

            g3 = p.groups()  # second cache hit must remain completely clean
            self.assertEqual(g3['J3pAG0I5'][0]['T7sah9rc'], '500')
            self.assertEqual(g3['3oU9Ktb7'][0]['B6kyCQ9M'], '33')
            self.assertIsNot(g3['J3pAG0I5'][0], g2['J3pAG0I5'][0])
        finally:
            p._jp_in_readonly_burst = False


class TestV021RewardParseAndClaimFixes(unittest.TestCase):
    def test_01_all_553_v021_sp_challenges_parse_and_claim_cleanly(self):
        from unittest import mock
        import exvius_rewards as er

        doc = json.loads((OVERLAY_DIR / 'jp_sp_detail_text.json').read_text(encoding='utf-8'))
        v021 = doc['v021_sp_challenges']
        rows = v021['rows']
        groups = v021['groups']
        self.assertEqual(len(rows), 553)

        by_qid = {str(r['V36ygRYs']): r for r in rows}
        self.assertEqual(by_qid['9100402']['dX6cor8j'], '10:902000405:5:100:1')
        self.assertEqual(by_qid['9100403']['dX6cor8j'], '10:902000405:5:100:1')

        # Every reward string across all 553 rows & all group full_clear_rewards must parse cleanly.
        for r in rows:
            qid = str(r['V36ygRYs'])
            raw = str(r.get('dX6cor8j') or '')
            self.assertTrue(raw, f'empty dX6cor8j on {qid}')
            parsed = jp_compat._parse_sp_reward_string(raw)
            self.assertTrue(parsed, f'empty parsed reward on {qid}: {raw!r}')
            for entry in raw.split(','):
                entry = entry.strip()
                if entry and len(entry.split(':')) >= 3:
                    self.assertTrue(er.parse(entry), f'er.parse empty on {qid}: {entry!r}')
                    segs = entry.split(':')
                    if len(segs) > 3:
                        self.assertEqual(segs[3], '100', f'non-100 rate on {qid}: {entry!r}')

        for g in groups:
            fc = str(g.get('full_clear_reward') or '').strip()
            if fc:
                self.assertTrue(jp_compat._parse_sp_reward_string(fc), f"empty full_clear on {g['group_id']}")

        # Exercise real claim_sp_challenge (2G7ZVs4A) across all 553 v021 SP challenges with 0 exceptions.
        p, _ = _fresh_player(gil=50000)
        roster_902_before = sum(1 for u in p.data['roster'] if str(u.get('master_id')) == '902000405')
        nodes = [
            {
                fp.SP_SCHEDULE_ID: fp.sp_schedule_id(str(r['zF6QIY2r'])),
                fp.SP_GROUP_ID: str(r['zF6QIY2r']),
                fp.SP_CHALLENGE_ID: str(r['V36ygRYs']),
            }
            for r in rows
        ]
        plaintext = json.dumps({fp.SP_CHALLENGE_CLAIM_GROUP: nodes})
        with mock.patch.object(fp, 'player_progress', side_effect=lambda qid, meta: max(1, int(meta.get('max') or 1))):
            out = fp.claim_sp_challenge({}, fp.SP_CHALLENGE_CLAIM_REQUEST, plaintext)

        self.assertIsInstance(out, dict)
        # Specifically confirm the two previously crashing Rookie Panel IV quests (9100402, 9100403)
        # were actually claimed and granted 5 + 5 = 10 Mini Tough Pots (902000405).
        self.assertTrue(p.progress_value(fp._progress_key('claimed', '91004', '9100402')))
        self.assertTrue(p.progress_value(fp._progress_key('claimed', '91004', '9100403')))
        roster_902_after = sum(1 for u in p.data['roster'] if str(u.get('master_id')) == '902000405')
        self.assertEqual(roster_902_after, roster_902_before + 10)

    def test_02_all_gl_event_milestones_parse_cleanly(self):
        import exvius_rewards as er

        em = json.loads((OVERLAY_DIR / 'gl_event_milestones.json').read_text(encoding='utf-8'))
        checked = 0
        for sid, sched in (em.get('schedules') or {}).items():
            for tier in sched.get('tiers') or ():
                raw = str(tier.get('reward') or '').strip()
                if not raw:
                    continue
                checked += 1
                self.assertTrue(jp_compat._parse_sp_reward_string(raw), f'{sid}/{tier.get("id")}: {raw!r}')
                for entry in raw.split(','):
                    entry = entry.strip()
                    if entry and len(entry.split(':')) >= 3:
                        self.assertTrue(er.parse(entry))
                        segs = entry.split(':')
                        if len(segs) > 3:
                            self.assertEqual(segs[3], '100', f'non-100 rate in milestone {sid}/{tier.get("id")}: {entry!r}')
        self.assertGreater(checked, 100)

    def test_03_runtime_defense_in_depth_non_100_rate_and_zero_count(self):
        import exvius_rewards as er

        # Exact live v0.2.1 crash input: 10:902000405:5:0:1 (fields[3] == '0')
        expected_pot = [{'kind': 10, 'id': 902000405, 'count': 5, 'level': 1}]
        self.assertEqual(er.parse('10:902000405:5:0:1'), expected_pot)
        self.assertEqual(jp_compat._parse_sp_reward_string('10:902000405:5:0:1'), expected_pot)

        # Other non-100 rate forms seen in JP/GL tables (0, 1, 124, empty '')
        multi = '10:900020401:5:0:1,20:106307100:5000:124,10:214000203:1::1'
        parsed_multi = er.parse(multi)
        self.assertEqual(len(parsed_multi), 3)
        self.assertEqual(parsed_multi[0], {'kind': 10, 'id': 900020401, 'count': 5, 'level': 1})
        self.assertEqual(parsed_multi[1], {'kind': 20, 'id': 106307100, 'count': 5000})
        self.assertEqual(parsed_multi[2], {'kind': 10, 'id': 214000203, 'count': 1, 'level': 1})

        # Generic Trust Moogle pattern mapping still works when fields[3] == '0'
        mog = er.parse('10:904000105:1:0:1:0:100000006')
        self.assertEqual(len(mog), 1)
        self.assertEqual(mog[0]['affinity_points'], ['1000', ''])

        # Zero / negative count inputs must never raise ValueError
        for zero_raw in ('10:902000405:0:100:1', '10:902000405:0:0:1', '20:101000400:0', '10:902000405:-2:0:1'):
            self.assertEqual(er.parse(zero_raw), [])
            self.assertEqual(jp_compat._parse_sp_reward_string(zero_raw), [])

        # Mixed valid + zero-count tokens keep valid entries and drop zero-count entries
        mixed = '50:1:500,10:902000405:0:0:1,10:902000405:5:0:1'
        expected_mixed = [{'kind': 50, 'id': 1, 'count': 500}, {'kind': 10, 'id': 902000405, 'count': 5, 'level': 1}]
        self.assertEqual(er.parse(mixed), expected_mixed)
        self.assertEqual(jp_compat._parse_sp_reward_string(mixed), expected_mixed)

        # _parse_sp_reward_string also skips 2-field zero count & malformed tokens without raising
        self.assertEqual(
            jp_compat._parse_sp_reward_string('30:0,50:1:100,not_a_reward'),
            [{'kind': 50, 'id': 1, 'count': 100}],
        )

    def test_04_crash_report_app_version_synced_not_stale_020(self):
        import importlib.util
        import re
        import jp_crash_report

        build_path = REPO / 'build' / 'jp_offline_build.py'
        spec = importlib.util.spec_from_file_location('jp_offline_build', build_path)
        self.assertIsNotNone(spec)
        assert spec is not None and spec.loader is not None
        jp_offline_build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(jp_offline_build)

        build_txt = build_path.read_text(encoding='utf-8')
        m = re.search(r"RELEASE_VERSION_CODE\s*,\s*RELEASE_VERSION_NAME\s*=\s*\d+\s*,\s*'([^']+)'", build_txt)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), jp_offline_build.RELEASE_VERSION_NAME)
        self.assertNotEqual(jp_crash_report.APP_VERSION, '0.2.0')
        self.assertEqual(jp_crash_report.APP_VERSION, jp_offline_build.RELEASE_VERSION_NAME)

    def test_05_jp_moogle_parse_two_field_currency_shorthand_and_malformed_tokens(self):
        import exvius_rewards as er

        # Direct er.parse call with 2-field currency shorthand + rate=0 unit token
        parsed = er.parse('30:30000,10:902000405:5:0:1')
        self.assertEqual(parsed, [
            {'kind': 30, 'id': 0, 'count': 30000},
            {'kind': 10, 'id': 902000405, 'count': 5, 'level': 1},
        ])
        self.assertEqual(er.parse('51:1000,50:500'), [
            {'kind': 51, 'id': 0, 'count': 1000},
            {'kind': 50, 'id': 0, 'count': 500},
        ])
        # Zero-count 2-field & malformed tokens are skipped cleanly without raising ValueError
        self.assertEqual(er.parse('30:0,51:1000,bad_token,99:10'), [
            {'kind': 51, 'id': 0, 'count': 1000},
        ])


class TestServeSwitchesAndLocalLoadReporting(unittest.TestCase):
    def test_01_serve_switches_guards_none_player_repeat_and_attempt(self):
        import ffbe_battle as fb
        import ffbe_pipeline as pl

        orig_player = fb.State.player
        try:
            spec = {fb.RESULT_TAG: [{'qo3PECw6': '1110101'}], '8J1R5PXG': []}
            # 1) fb.State.player is None
            fb.State.player = None
            out_none = pl.serve_switches(spec, reply_id='x5Unqg2d')
            self.assertIsInstance(out_none, dict)
            self.assertIn('8J1R5PXG', out_none)

            # 2) player.data['exvius_repeat'] is None
            p, _ = _fresh_player()
            fb.State.player = p
            p.data['exvius_repeat'] = None
            out_rep_none = pl.serve_switches(spec, reply_id='x5Unqg2d')
            self.assertIsInstance(out_rep_none, dict)

            # 3) player.data['exvius_repeat']['attempt'] is None
            p.data['exvius_repeat'] = {'attempt': None}
            out_att_none = pl.serve_switches(spec, reply_id='x5Unqg2d')
            self.assertIsInstance(out_att_none, dict)
        finally:
            fb.State.player = orig_player

    def test_02_report_local_load_error_schema_opt_out_budget_and_sanitization(self):
        import re
        import tempfile
        import types
        from unittest import mock
        import jp_account_sync
        import jp_accounts
        import jp_crash_report

        # 1) Payload validation matching worker.js validateCrashPayload rules
        dirty_target = (
            '/var/mobile/Containers/Data/Application/12345678-1234-1234-1234-1234567890AB/'
            'Library/Application Support/Lapis/ffbe/mst/Ver1001_0EvyjKh8.dat?user_id=555&token=abc123'
        )
        payload = jp_crash_report.build_local_load_payload(
            'asset_404',
            target=dirty_target,
            extra_frames=[
                'status=404',
                'path=/data/user/0/com.exvius.offline.jpkr/files/ffbe/flat/111010100.cpk?pin=9999',
                '{"user_id":12345,"sync_key":"deadbeef"}',
            ],
            req_id='jnw49dUq',
        )
        self.assertEqual(payload['kind'], 'python')
        self.assertRegex(payload['app_version'], r'^[A-Za-z0-9._-]{1,32}$')
        self.assertRegex(payload['platform'], r'^[a-z0-9_-]{1,24}$')
        self.assertRegex(payload['fingerprint'], r'^[0-9a-f]{16,64}$')
        self.assertTrue(payload['summary'] and len(payload['summary']) <= 160)
        self.assertEqual(payload['detail']['exc_type'], 'LocalLoad:asset_404')
        self.assertIn('Ver1001_0EvyjKh8.dat', payload['summary'])
        self.assertNotIn('12345678-1234', payload['summary'])
        self.assertNotIn('user_id', payload['summary'])
        self.assertNotIn('token', payload['summary'])
        self.assertNotIn('/var/mobile', payload['summary'])
        self.assertLessEqual(len(payload['detail']['frames']), 10)
        for fr in payload['detail']['frames']:
            self.assertNotIn('/data/user/', fr)
            self.assertNotIn('pin=', fr)
            self.assertNotIn('sync_key', fr)

        # Windows path & JSON body sanitization
        self.assertEqual(
            jp_crash_report._sanitize_load_target(r'C:\Users\Alice\secret\map_common.cpk?foo=bar'),
            'map_common.cpk',
        )
        self.assertEqual(jp_crash_report._sanitize_load_target('{"user_id":"123"}'), '')

        # 2) Opt-out (crash_report=False) blocks sending immediately
        with tempfile.TemporaryDirectory() as td:
            state_dir = pathlib.Path(td)
            state_file = state_dir / 'campaign.json'
            srv = types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=str(state_file)))
            jp_account_sync.set_crash_report(state_dir, False)

            jp_crash_report._LAST_LOAD_REPORT_TS.clear()
            jp_crash_report._SESSION_LOAD_REPORT_COUNT = 0
            sent = []
            with mock.patch.object(jp_crash_report, '_send_payload', side_effect=lambda u, p, timeout=8: sent.append(p) or True):
                ok = jp_crash_report.report_local_load_error(srv, 'asset_404', target='flat/test.cpk')
                self.assertFalse(ok)
                self.assertEqual(jp_crash_report._SESSION_LOAD_REPORT_COUNT, 0)
                self.assertEqual(sent, [])
                # Fail-closed when state_dir cannot be resolved (server=None or missing STATE_FILE)
                self.assertFalse(jp_crash_report.report_local_load_error(None, 'asset_404', target='flat/test.cpk'))
                self.assertFalse(
                    jp_crash_report.report_local_load_error(types.SimpleNamespace(st=None), 'asset_404', target='flat/test.cpk')
                )
                self.assertEqual(sent, [])

            # 2b) Win32 guard blocks crash reports unless EXVKR_ALLOW_WIN_CRASH_REPORT=1 is set
            jp_account_sync.set_crash_report(state_dir, True)
            with mock.patch.object(jp_crash_report.sys, 'platform', 'win32'), \
                 mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop('EXVKR_ALLOW_WIN_CRASH_REPORT', None)
                self.assertEqual(jp_crash_report._is_enabled(state_dir), (False, ''))
                self.assertEqual(jp_crash_report._is_enabled(None), (False, ''))
                self.assertFalse(jp_crash_report.report_local_load_error(srv, 'asset_404', target='flat/win.cpk'))
                self.assertFalse(jp_crash_report.report_python_exception(srv, RuntimeError('win test'), req_id='Test'))

            # 3) Opt-in: cooldown + separate MAX_SESSION_LOAD_REPORTS=4 budget + non-blocking handle_action
            jp_account_sync.set_crash_report(state_dir, True)
            orig_thread = jp_crash_report.threading.Thread

            class _SyncThread:
                def __init__(self, target=None, name=None, daemon=None):
                    self._target = target
                def start(self):
                    if self._target:
                        self._target()

            class _PoisonLock:
                def __enter__(self):
                    raise AssertionError('report_local_error must NOT acquire STATE_LOCK')
                def __exit__(self, *a):
                    return False

            game = types.SimpleNamespace(
                server=types.SimpleNamespace(
                    st=types.SimpleNamespace(STATE_FILE=str(state_file)),
                    STATE_LOCK=_PoisonLock(),
                )
            )
            with mock.patch.dict(os.environ, {'EXVKR_ALLOW_WIN_CRASH_REPORT': '1'}), \
                 mock.patch.object(jp_crash_report.threading, 'Thread', _SyncThread), \
                 mock.patch.object(jp_crash_report, '_send_payload', side_effect=lambda u, p, timeout=8: sent.append(p) or True):
                res_json = jp_accounts.handle_action(
                    game,
                    json.dumps({'op': 'report_local_error', 'subkind': 'cri_missing', 'target': 'flat/111010100.cpk', 'notice': -3997}),
                )
                self.assertEqual(json.loads(res_json), {'ok': True})
                self.assertEqual(len(sent), 1)
                self.assertEqual(sent[0]['detail']['exc_type'], 'LocalLoad:cri_missing')
                self.assertIn('notice=-3997', sent[0]['detail']['frames'])

                # Same fingerprint within cooldown is dropped
                self.assertFalse(jp_crash_report.report_local_load_error(srv, 'cri_missing', target='flat/111010100.cpk'))
                # Fill remaining 3 of 4 load budget slots, then 5th is blocked
                self.assertTrue(jp_crash_report.report_local_load_error(srv, 'asset_404', target='flat/a.cpk'))
                self.assertTrue(jp_crash_report.report_local_load_error(srv, 'asset_404', target='flat/b.cpk'))
                self.assertTrue(jp_crash_report.report_local_load_error(srv, 'asset_404', target='flat/c.cpk'))
                self.assertFalse(jp_crash_report.report_local_load_error(srv, 'asset_404', target='flat/d.cpk'))
                self.assertEqual(len(sent), jp_crash_report.MAX_SESSION_LOAD_REPORTS)

    def test_03_handler_wrappers_ignore_png_404_and_report_cpk_404_and_empty_cipher(self):
        import io
        import tempfile
        import types
        from unittest import mock
        import jp_crash_report

        class _FakeHandler:
            def __init__(self, path, status=200, body=b''):
                self.path = path
                self._out_status = status
                self._out_body = body
                self.wfile = io.BytesIO()
                self.status = None

            def send_response(self, code, message=None):
                self.status = code

            def end_headers(self):
                pass

            def _cdn_fetch(self):
                self.send_response(self._out_status)
                self.end_headers()
                if self._out_body:
                    self.wfile.write(self._out_body)

            def _handle(self):
                self.send_response(self._out_status)
                self.end_headers()
                if self._out_body:
                    self.wfile.write(self._out_body)

        with tempfile.TemporaryDirectory() as td:
            srv = types.SimpleNamespace(
                Handler=_FakeHandler,
                st=types.SimpleNamespace(STATE_FILE=str(pathlib.Path(td) / 'campaign.json')),
            )
            jp_crash_report._wrap_handler_class(_FakeHandler, srv)
            # Re-wrapping must be idempotent
            wrapped_cdn = _FakeHandler._cdn_fetch
            jp_crash_report._wrap_handler_class(_FakeHandler, srv)
            self.assertIs(_FakeHandler._cdn_fetch, wrapped_cdn)

            calls = []
            with mock.patch.object(
                jp_crash_report,
                'report_local_load_error',
                side_effect=lambda s, sub, target='', extra_frames=None, req_id=None: calls.append((sub, target, extra_frames, req_id)) or True,
            ):
                # UI image probes (.png/.jpg/.jpeg/.webp) 404 MUST be ignored
                for ext in ('.png', '.jpg', '.jpeg', '.webp'):
                    _FakeHandler(f'/lapis/resource/banner/missing{ext}?v=1', status=404)._cdn_fetch()
                self.assertEqual(calls, [])

                # Core resource (.cpk/.dat) 404 MUST be reported as asset_404
                _FakeHandler('/lapis/resource/flat/999000100.cpk?v=9', status=404)._cdn_fetch()
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0][0], 'asset_404')
                self.assertEqual(calls[0][1], 'flat/999000100.cpk')

                # Action symbol 404 (missing_battle) reported
                jp_crash_report._TL.last_mid = None
                _FakeHandler('/actionSymbol/jnw49dUq.php', status=404, body=b'')._handle()
                self.assertEqual(len(calls), 2)
                self.assertEqual(calls[1][0], 'missing_battle')
                self.assertEqual(calls[1][1], 'jnw49dUq')

                # Action symbol 200 with empty qrVcDe48 reported as empty_cipher
                empty_env = json.dumps({'t7n6cVWf': {'qrVcDe48': ''}}).encode('utf-8')
                _FakeHandler('/actionSymbol/X07iYtp5.php', status=200, body=empty_env)._handle()
                self.assertEqual(len(calls), 3)
                self.assertEqual(calls[2][0], 'empty_cipher')
                self.assertEqual(calls[2][1], 'X07iYtp5')

                # Normal encrypted reply does NOT trigger a report
                ok_env = json.dumps({'t7n6cVWf': {'qrVcDe48': 'QUJDRA=='}}).encode('utf-8')
                _FakeHandler('/actionSymbol/X07iYtp5.php', status=200, body=ok_env)._handle()
                self.assertEqual(len(calls), 3)


class TestDungeonUpgradePrune(unittest.TestCase):
    """Verify v0.2.1 -> v0.2.1-hotfix on-device F_DUNGEON_MST (Ver1339_1Bj4oy5Q.dat) upgrade pruning."""

    @staticmethod
    def _encrypt_dungeon_rows(rows: list[dict]) -> bytes:
        import base64
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        import jp_korean

        raw_key = jp_korean._DAT_KEYS['1Bj4oy5Q'].encode('utf-8')[:16]
        key = raw_key + b'\x00' * (16 - len(raw_key))
        cipher = Cipher(algorithms.AES(key), modes.CBC(jp_korean._DAT_IV))
        out_lines = []
        for obj in rows:
            raw = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
            pad_len = 16 - (len(raw) % 16)
            enc = cipher.encryptor()
            ct = enc.update(raw + bytes([pad_len]) * pad_len) + enc.finalize()
            out_lines.append(base64.b64encode(ct).decode('ascii'))
        return ('\n'.join(out_lines) + '\n').encode('ascii')

    def test_01_prunes_90009_and_orphan_1011_to_1016_on_android_and_ios_and_unlinks_index(self):
        import tempfile
        import jp_korean

        sample_rows = [
            {'U9iHsau3': '90901', 'uv60hgDW': '909', 'G4L0YIB2': '시리즈 보스 1'},
            {'U9iHsau3': '90009', 'uv60hgDW': '909', 'G4L0YIB2': 'Dangerous Woman Tour'},
            {'U9iHsau3': '101101', 'uv60hgDW': '1011', 'G4L0YIB2': '사막의 절망'},
            {'U9iHsau3': '101201', 'uv60hgDW': '1012', 'G4L0YIB2': '진홍의 기어'},
            {'U9iHsau3': '101401', 'uv60hgDW': '1014', 'G4L0YIB2': '레자드 발레스의 탑'},
            {'U9iHsau3': '101501', 'uv60hgDW': '1015', 'G4L0YIB2': '강적 엥겔스'},
            {'U9iHsau3': '101601', 'uv60hgDW': '1016', 'G4L0YIB2': '지에 리보스 토벌'},
            {'U9iHsau3': '953001', 'uv60hgDW': '9530', 'G4L0YIB2': 'CoW Morgana'},
        ]
        raw_dat = self._encrypt_dungeon_rows(sample_rows)

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            # Populate Android live (files/), Android mirror (ffbe/mst_ko/), and iOS live (ffbe/mst/)
            targets = [
                root / 'Ver1339_1Bj4oy5Q.dat',
                root / 'ffbe' / 'mst_ko' / 'Ver1339_1Bj4oy5Q.dat',
                root / 'ffbe' / 'mst' / 'Ver1339_1Bj4oy5Q.dat',
            ]
            idx_files = [
                root / '1Bj4oy5Q.i',
                root / 'ffbe' / 'mst_ko' / '1Bj4oy5Q.i',
                root / 'ffbe' / 'mst' / '1Bj4oy5Q.i',
                root / 'ffbe' / 'flat' / '1Bj4oy5Q.i',
            ]
            for t in targets:
                t.parent.mkdir(parents=True, exist_ok=True)
                t.write_bytes(raw_dat)
            for idx in idx_files:
                idx.parent.mkdir(parents=True, exist_ok=True)
                idx.write_bytes(b'stale-index')

            res1 = jp_korean.prune_removed_dungeons(root)
            self.assertFalse(res1['cached'])
            self.assertEqual(res1['scanned'], 3)
            self.assertEqual(res1['modified'], 3)
            self.assertEqual(res1['removed_rows'], 18)  # 6 removed rows x 3 copies
            self.assertGreaterEqual(res1['unlinked'], 4)

            # All stale .i indexes must be removed
            for idx in idx_files:
                self.assertFalse(idx.exists(), f'stale index not unlinked: {idx}')

            # Every copy must retain ONLY valid rows 90901 and 953001
            for t in targets:
                lines = t.read_bytes().decode('ascii').splitlines()
                objs = [jp_korean._decrypt_dat_line(l, '1Bj4oy5Q') for l in lines]
                ids = [o['U9iHsau3'] for o in objs]
                self.assertEqual(ids, ['90901', '953001'], f'unexpected remaining rows in {t}')

            # Second call hits fast-path stamp cache with zero decryption/writes
            res2 = jp_korean.prune_removed_dungeons(root)
            self.assertTrue(res2['cached'])
            self.assertEqual(res2['modified'], 0)
            self.assertEqual(res2['removed_rows'], 0)

            # Subsequent invalidate_stale_mst_indexes cleanly stamps updated files
            inv = jp_korean.invalidate_stale_mst_indexes(root)
            self.assertEqual(inv['scanned'], 3)

    def test_02_event_art_has_no_orphan_1011_to_1016_entries(self):
        art = json.loads((OVERLAY_DIR / 'jp_event_art.json').read_text(encoding='utf-8'))
        for aid in ('1011', '1012', '1014', '1015', '1016'):
            self.assertNotIn(aid, art.get('by_area') or {})
            self.assertNotIn(aid + '01', art.get('by_dungeon') or {})


class TestMissingJpEndpointsRoundtrip(unittest.TestCase):
    """E2E AES HTTP/pipeline tests for DeleteUser, UltimaniaCodeIssue, and UserUnitStorageNameUpdate (D1 rowid 40)."""

    @staticmethod
    def _post_encrypted(url_token: str, req_id: str, enc_key: str, payload: dict) -> tuple[int, dict, dict]:
        import io
        import ffbe_crypto as fc

        plain = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        ct = fc.cbc_encrypt(fc.key16(enc_key), plain, fc.IV, double_pad=True)
        env = {
            'TEAYk6R1': {'z5hB3P01': req_id, 'ytHoz4E2': '1700000000000', '9K0Pzcpd': '11.0.0'},
            't7n6cVWf': {'qrVcDe48': ct},
        }
        raw = json.dumps(env).encode('utf-8')

        h = cs.Handler.__new__(cs.Handler)
        h.path = f'/actionSymbol/{url_token}.php'
        h.command = 'POST'
        h.headers = {'Content-Length': str(len(raw))}
        h.rfile = io.BytesIO(raw)
        h.wfile = io.BytesIO()
        h.client_address = ('127.0.0.1', 0)
        captured = {'status': None}
        h.send_response = lambda code, message=None: captured.__setitem__('status', code)
        h.send_header = lambda k, v: None
        h.end_headers = lambda: None
        h.log_message = lambda *a, **kw: None
        h._handle()

        resp_env = json.loads(h.wfile.getvalue().decode('utf-8'))
        resp_ct = (resp_env.get('t7n6cVWf') or {}).get('qrVcDe48', '')
        dec_obj = {}
        if resp_ct:
            dec_raw = fc.cbc_decrypt(fc.key16(enc_key), resp_ct)
            # capture_server uses FFBE double PKCS#7 padding; strip inner pad if present.
            if dec_raw and 1 <= dec_raw[-1] <= 16 and dec_raw.endswith(bytes([dec_raw[-1]]) * dec_raw[-1]):
                dec_raw = dec_raw[:-dec_raw[-1]]
            dec_obj = json.loads(dec_raw.decode('utf-8'))
        return captured['status'], resp_env, dec_obj

    def test_01_endpoints_registered_and_preserved_across_load_endpoints(self):
        import jp_missing_handlers as jmh

        ep_json = UPSTREAM_SERVER / 'endpoints.json'
        if not ep_json.is_file():
            ep_json = REPO / 'build' / 'out' / 'ios_engine_runtime' / 'app' / 'endpoints.json'

        by_reqid, by_token = fs.load_endpoints(str(ep_json))
        by_reqid_cs, by_token_cs = cs.load_endpoints(str(ep_json))
        for cls, token, enc, reqid in jmh.MISSING_ENDPOINTS:
            self.assertEqual(by_reqid[reqid]['encode_key'], enc)
            self.assertEqual(by_reqid[reqid]['url_token'], token)
            self.assertEqual(by_reqid_cs[reqid]['encode_key'], enc)
            self.assertTrue(any(e['request_id'] == reqid and e['encode_key'] == enc for e in by_token.get(token, [])))
            self.assertTrue(any(e['request_id'] == reqid and e['encode_key'] == enc for e in by_token_cs.get(token, [])))
            ep_by_id, how_id = fs.endpoint_for(f'/actionSymbol/{token}.php', reqid)
            ep_by_tok, how_tok = fs.endpoint_for(f'/actionSymbol/{token}.php', None)
            self.assertEqual(how_id, 'reqid')
            self.assertEqual(ep_by_id['encode_key'], enc)
            self.assertEqual(how_tok, 'url')
            self.assertEqual(ep_by_tok['encode_key'], enc)

    def test_02_delete_user_encrypted_roundtrip_returns_korean_notice_without_mutation(self):
        import copy
        p, _ = _fresh_player(gil=50000)
        # Settle one-time lazy pipeline/groups initialization before snapshotting.
        cs.reply_pipeline({'LhVz6aD2': [{}]}, reply_id='4kA1Ne05', plaintext='{}', mid=None, spec_key='4kA1Ne05')
        p.dirty = False
        before = copy.deepcopy(p.data)
        status, env, dec = self._post_encrypted('G7JwXnFK', '5Rsp7xM6', '6E0Ia1Ss', {'LhVz6aD2': [{}]})
        self.assertEqual(status, 200)
        self.assertTrue((env.get('t7n6cVWf') or {}).get('qrVcDe48'), 'qrVcDe48 must not be empty')
        self.assertIn('LhVz6aD2', dec)
        self.assertIn('bCf65yoK', dec)
        msg = dec['bCf65yoK'][0]
        self.assertEqual(msg['D8aznm56'], '1')
        self.assertEqual(msg['5oHZM9zK'], '2')
        self.assertIn('오프라인', msg['Wk1v6upb'])
        self.assertEqual(p.data, before)
        self.assertFalse(p.dirty)

    def test_03_ultimania_code_issue_encrypted_roundtrip_returns_korean_notice(self):
        p, _ = _fresh_player(gil=50000)
        status, env, dec = self._post_encrypted('2D3yLWcW', 'D1gXmV3L', '4ouG6AjK', {'LhVz6aD2': [{}]})
        self.assertEqual(status, 200)
        self.assertTrue((env.get('t7n6cVWf') or {}).get('qrVcDe48'), 'qrVcDe48 must not be empty')
        self.assertIn('LhVz6aD2', dec)
        self.assertIn('bCf65yoK', dec)
        msg = dec['bCf65yoK'][0]
        self.assertEqual(msg['D8aznm56'], '1')
        self.assertEqual(msg['5oHZM9zK'], '2')
        self.assertIn('오프라인', msg['Wk1v6upb'])

    def test_04_unit_storage_name_update_encrypted_roundtrip_persists_name(self):
        p, _ = _fresh_player(gil=50000)
        status, env, dec = self._post_encrypted(
            'vZPd0eTx',
            '1ghJ8WpG',
            'S40FI37Q',
            {'n0uA2hzR': [{'QHFU1k43': '2', 'G4L0YIB2': '테스트보관함'}]},
        )
        self.assertEqual(status, 200)
        self.assertTrue((env.get('t7n6cVWf') or {}).get('qrVcDe48'), 'qrVcDe48 must not be empty')
        self.assertIn('n0uA2hzR', dec)
        self.assertEqual(dec['n0uA2hzR'][0]['QHFU1k43'], '2')
        self.assertEqual(dec['n0uA2hzR'][0]['G4L0YIB2'], '테스트보관함')
        self.assertEqual(p.data.get('unit_storage_names', {}).get('2'), '테스트보관함')


class TestPartyLoadRefusalAndEndpointSweep(unittest.TestCase):
    """Verify D1 rowid 41 (Q7jV6pno / 2y4BVhyj) Korean refusal and zero empty_cipher across all 230 requests."""

    @staticmethod
    def _ensure_endpoints_and_replies():
        ios_app = REPO / 'build' / 'out' / 'ios_engine_runtime' / 'app'
        ep_json = UPSTREAM_SERVER / 'endpoints.json'
        if not ep_json.is_file():
            ep_json = ios_app / 'endpoints.json'
        resp_json = UPSTREAM_SERVER / 'responses.json'
        if not resp_json.is_file():
            resp_json = ios_app / 'responses.json'
        by_reqid, by_token = fs.load_endpoints(str(ep_json))
        fs.State.by_reqid, fs.State.by_token = by_reqid, by_token
        fs.State.replies = json.loads(resp_json.read_text(encoding='utf-8'))

    def test_01_party_load_missing_or_warehoused_unit_returns_korean_popup_and_nonempty_cipher(self):
        self._ensure_endpoints_and_replies()
        p, _ = _fresh_player(gil=50000)
        uid_keep = p.data['roster'][0]['instance_id']
        uid_drop = p.data['roster'][1]['instance_id']
        deck0_id = str(p.data['party']['decks'][0]['id'])

        # Save party slot 0:1 containing both units.
        save_payload = {
            'b7Ay4Ju8': [{
                'YLi31qam': '1',
                'o0T4S52k': '0',
                'xBi3L6yR': '1',
                'r21y0YzS': deck0_id,
                'G4L0YIB2': 'SavedParty',
                '2A6fYiEC': f'1:0:{uid_keep},0:1:{uid_drop}',
                'w1JG7i9j': f'{uid_keep}:0,{uid_drop}:0',
                'XZ4Kh7Ic': '',
                '93Y6evuT': '',
                '80NUYFMJ': '',
                '2c8nqLrM': '',
                'nQ1iAGf3': '',
            }],
        }
        save_out = ea.HANDLERS['CE98eghN'](None, save_payload)
        self.assertIn('0wV1vDmK', save_out)

        load_payload = {
            'b7Ay4Ju8': [{
                'YLi31qam': '1',
                'o0T4S52k': '0',
                'xBi3L6yR': '1',
                'r21y0YzS': deck0_id,
            }],
        }

        # Case A: second unit moved to unit storage warehouse (storage_state = 1)
        p.data['roster'][1]['storage_state'] = 1
        status_w, env_w, dec_w = TestMissingJpEndpointsRoundtrip._post_encrypted(
            '2y4BVhyj', 'Q7jV6pno', '7zcaE16T', load_payload
        )
        self.assertEqual(status_w, 200)
        self.assertTrue((env_w.get('t7n6cVWf') or {}).get('qrVcDe48'), 'warehoused party load must not emit empty_cipher')
        self.assertIn('LhVz6aD2', dec_w)
        self.assertIn('bCf65yoK', dec_w)
        self.assertNotIn('B71MekS8', dec_w)
        msg_w = dec_w['bCf65yoK'][0]
        self.assertEqual(msg_w['D8aznm56'], '1')
        self.assertEqual(msg_w['5oHZM9zK'], '2')
        self.assertIn('보관함', msg_w['Wk1v6upb'])

        # Case B: second unit sold / fused / removed completely from roster
        p.data['roster'] = [u for u in p.data['roster'] if str(u['instance_id']) != str(uid_drop)]
        status_r, env_r, dec_r = TestMissingJpEndpointsRoundtrip._post_encrypted(
            '2y4BVhyj', 'Q7jV6pno', '7zcaE16T', load_payload
        )
        self.assertEqual(status_r, 200)
        self.assertTrue((env_r.get('t7n6cVWf') or {}).get('qrVcDe48'), 'removed-unit party load must not emit empty_cipher')
        self.assertIn('LhVz6aD2', dec_r)
        self.assertIn('bCf65yoK', dec_r)
        self.assertNotIn('B71MekS8', dec_r)
        msg_r = dec_r['bCf65yoK'][0]
        self.assertEqual(msg_r['D8aznm56'], '1')
        self.assertEqual(msg_r['5oHZM9zK'], '2')
        self.assertIn('보유하지 않거나', msg_r['Wk1v6upb'])

        # Case C: empty body ("") and missing slot also return non-empty Korean refusal without B71MekS8
        out_empty = cs.reply_pipeline(None, 'Q7jV6pno', '', '1', None)
        self.assertIsInstance(out_empty, dict)
        self.assertIn('bCf65yoK', out_empty)
        self.assertIn('LhVz6aD2', out_empty)
        self.assertNotIn('B71MekS8', out_empty)
        self.assertEqual(out_empty['bCf65yoK'][0]['5oHZM9zK'], '2')

        # Case D: CE98eghN (PartyRegisterSlotSave) refusal also carries bCf65yoK (cmd=2) and omits B71MekS8
        out_save_refuse = cs.reply_pipeline(None, 'CE98eghN', json.dumps(save_payload), '1', None)
        self.assertIsInstance(out_save_refuse, dict)
        self.assertIn('bCf65yoK', out_save_refuse)
        self.assertIn('LhVz6aD2', out_save_refuse)
        self.assertNotIn('B71MekS8', out_save_refuse)
        self.assertEqual(out_save_refuse['bCf65yoK'][0]['5oHZM9zK'], '2')

    def test_02_refusal_fallback_carries_bCf65yoK_without_B71MekS8_and_preserves_empty_dict_acks(self):
        self._ensure_endpoints_and_replies()
        refused_rids = (
            'dZA90j5s',  # TowerStartRequest
            'eHY7X8Nn',  # RbStartRequest
            '4uCSA3ko',  # ClsmStartRequest
            'oj76TPS2',  # GloryMissionStartRequest
            '7tWdn9zH',  # SacrificeRequest
            'x94MnujU',  # NvSacrificeRequest
            'Q7jV6pno',  # PartyRegisterSlotLoadRequest
            'CE98eghN',  # PartyRegisterSlotSaveRequest
        )
        for rid in refused_rids:
            _fresh_player(gil=50000)
            for pt in ('{}', ''):
                res = cs.reply_pipeline(None, rid, pt, '1', None)
                self.assertIsInstance(res, dict, f'{rid} ({pt!r}) must return dict')
                self.assertIn('bCf65yoK', res, f'{rid} ({pt!r}) refusal must include bCf65yoK')
                self.assertEqual(res['bCf65yoK'][0]['5oHZM9zK'], '2', f'{rid} ({pt!r}) cmd must be "2"')
                self.assertNotIn('B71MekS8', res, f'{rid} ({pt!r}) refusal must NOT project B71MekS8')

        # Intentional {} acks (capture_server encrypts json.dumps({}) -> non-empty qrVcDe48) must NOT be intercepted
        for ack_rid in ('pC3a2JWU', '2G7ZVs4A'):
            _fresh_player(gil=50000)
            res = cs.reply_pipeline(None, ack_rid, '{}', '1', None)
            self.assertEqual(res, {}, f'{ack_rid} intentional empty-dict ack must stay {{}}')

        # Direct _safe_refuse (eae/eaa) and jp_explore refusal must NOT call apply_to_reply / project B71MekS8
        import exvius_actions_arena as eaa
        import exvius_actions_expedition as eae
        _fresh_player(gil=50000)
        for fn in (eae._refuse, eaa._refuse):
            r = fn(None, 'frozen player; action refused')
            self.assertIn('bCf65yoK', r)
            self.assertEqual(r['bCf65yoK'][0]['5oHZM9zK'], '2')
            self.assertNotIn('B71MekS8', r)
        r_exp = ea.HANDLERS['FR4ISN7P'](None, {})
        self.assertIn('bCf65yoK', r_exp)
        self.assertEqual(r_exp['bCf65yoK'][0]['5oHZM9zK'], '2')
        self.assertNotIn('B71MekS8', r_exp)

    def test_03_all_230_client_requests_never_return_none(self):
        self._ensure_endpoints_and_replies()
        rt = json.loads((REPO / 'translations' / 'reports' / 'request_tables.json').read_text(encoding='utf-8'))
        all_reqs = {}
        for src in ('g900', 'jp1100'):
            for cls, info in rt[src].items():
                all_reqs[cls] = info
        self.assertEqual(len(all_reqs), 230)

        failures = []
        for cls, info in sorted(all_reqs.items()):
            _fresh_player(gil=50000)
            req_id = info['getRequestID']
            spec = fs.State.replies.get(req_id)
            key = req_id if spec is not None else None
            for pt in ('{}', ''):
                try:
                    out = cs.reply_pipeline(spec, req_id, pt, '1', key)
                except Exception as exc:  # noqa: BLE001
                    failures.append((cls, req_id, pt, f'EXC:{type(exc).__name__}:{exc}'))
                    continue
                if not isinstance(out, dict):
                    failures.append((cls, req_id, pt, repr(out)))
        self.assertEqual(failures, [], f'Non-None reply sweep failures ({len(failures)}): {failures[:10]}')


if __name__ == '__main__':
    unittest.main()
