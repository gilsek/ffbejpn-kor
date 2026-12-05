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


if __name__ == '__main__':
    unittest.main()
