"""Regression tests for v0.1.13 Session 4 fixes (battle growth/source, mission, explore, arena)."""
from __future__ import annotations

import copy
import json
import os
import pathlib
import site
import sys
import tempfile
import time
import types
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import battle_content as bc  # noqa: E402
import capture_server as cs  # noqa: E402
import exvius_actions as ea  # noqa: E402
import exvius_actions_arena as eaa  # noqa: E402
import exvius_arena as ar  # noqa: E402
import ffbe_battle as fb  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state as fs  # noqa: E402
import jp_arena  # noqa: E402
import jp_arena_opponents as jao  # noqa: E402
import jp_battle_growth as jbg  # noqa: E402
import jp_battle_source as jbs  # noqa: E402
import jp_compat  # noqa: E402
import jp_explore as jex  # noqa: E402
import jp_mission  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)

_INSTALLED = False


def _ensure_installed():
    global _INSTALLED
    if not _INSTALLED:
        jp_compat.install(cs)
        _INSTALLED = True


def _fresh_player(mode: str = 'live') -> ps.PlayerState:
    data = ps.default_state()
    p = ps.PlayerState(data, mode=mode)
    fs.State.player = p
    return p


class Session4RegressionTests(unittest.TestCase):
    def setUp(self):
        _ensure_installed()

    def test_battle_growth_skips_duplicate_paid_end_and_lv_half_pads_stats(self):
        p = _fresh_player()
        u = p.data['roster'][0]
        u['lb_level'] = 1
        u['lb_exp'] = 0
        p.data['exvius_repeat'] = {
            'attempt': {
                'mission_id': '1110101',
                'status': 'cleared',
                'normal_rewards_recorded': True,
                'jp_repeat_end_reply': {'rows': [{fb.RESULT_TAG: [{'Wdi3MAs2': '50'}]}]},
            },
        }
        before_lb_exp = u['lb_exp']
        plaintext = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '1110101'}],
            fb.RESULT_TAG: [{'Wdi3MAs2': '50', 'S4U09svH': '100', 'B6H34Mea': '10'}],
        })
        out = fb.credit_mission_rewards(plaintext, {fb.RESULT_TAG: [{}]})
        self.assertIsInstance(out, dict)
        self.assertEqual(u['lb_exp'], before_lb_exp)

        # _lv_half must not crash with AssertionError when stats length != 6
        s_short = jbg._lv_half(1, 0, [100, 20], 1, 0)
        s_long = jbg._lv_half(1, 0, [100, 20, 30, 40, 50, 60, 70], 1, 0)
        self.assertEqual(len(s_short.split(':')), 15)
        self.assertEqual(len(s_long.split(':')), 15)

    def test_jp_mission_install_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            state_file = os.path.join(td, 'state.json')
            jp_mission.install(state_file)
            fn1 = ea._all_handlers()['BSq28mwY']
            jp_mission.install(state_file)
            fn2 = ea._all_handlers()['BSq28mwY']
            self.assertIs(fn1, fn2)

    def test_battle_source_authored_cache_returns_deepcopy(self):
        sample_mid = '1110101'
        authored_bundle = {
            f'{bc.BATTLE_BUNDLE_REPLY_ID}@{sample_mid}': {
                bc.BATTLE_BUNDLE_REPLY_ID: [{'round': 1}],
            },
        }
        orig_passes = jbs._passes
        try:
            jbs._passes = lambda bundle, mid: True
            res1 = bc.assemble(sample_mid, authored=authored_bundle)
            res1[bc.BATTLE_BUNDLE_REPLY_ID][0]['round'] = 999
            res2 = bc.assemble(sample_mid, authored=authored_bundle)
            self.assertEqual(res2[bc.BATTLE_BUNDLE_REPLY_ID][0]['round'], 1)
        finally:
            jbs._passes = orig_passes

    def test_explore_reward_rollback_setting_unopened_and_frozen_immutable(self):
        # 1. frozen _explore_state does not mutate player.data
        fp_player = _fresh_player(mode='frozen')
        before_frozen = copy.deepcopy(fp_player.data)
        jex._explore_state(fp_player, time.time())
        self.assertEqual(fp_player.data, before_frozen)
        self.assertFalse(fp_player.dirty)

        # 2. handle_setting rejects unopened slot 2
        p = _fresh_player(mode='live')
        uid = str(p.data['roster'][0]['instance_id'])
        area_id = jex.AREAS[0]['id']
        time_id = next(iter(jex.TIMES_MINUTES))
        req_set = {'i6M7o0cg': [{'Vt2I4RjX': '2', 'uv60hgDW': str(area_id), 'rY9zE02a': str(time_id), 'og2GHy49': uid}]}
        out_set = ea.HANDLERS[jex.SETTING_REQUEST]({}, req_set)
        self.assertNotIn('2J1wCyhQ', out_set)

        # 3. handle_reward rolls back completely if _apply_unit_growth raises
        decks = jex._explore_state(p, time.time())
        decks['1']['state'] = jex.EXPLORING
        decks['1']['area'] = area_id
        decks['1']['time_id'] = time_id
        decks['1']['units'] = [uid]
        decks['1']['started_at'] = time.time() - 7200
        decks['1']['ends_at'] = time.time() - 60
        before_data = copy.deepcopy(p.data)
        p.dirty = False

        orig_growth = jex._apply_unit_growth
        try:
            def boom(*_a, **_kw):
                raise RuntimeError('boom')
            jex._apply_unit_growth = boom
            req_rew = {'LaFmew85': [{'Vt2I4RjX': '1', 'uv60hgDW': str(area_id), 'rY9zE02a': str(time_id)}]}
            out_rew = ea.HANDLERS[jex.REWARD_REQUEST]({}, req_rew)
            self.assertNotIn('09HRWXDf', out_rew)
            self.assertEqual(p.data, before_data)
            self.assertFalse(p.dirty)
        finally:
            jex._apply_unit_growth = orig_growth

    def test_arena_ticket_conversion_rollback_and_matching_validation(self):
        p = _fresh_player(mode='live')
        p.grant_item(23, 60, 2)
        before_tix = p.item_count(23, 60)
        orig_grant = p._grant_items
        try:
            p._grant_items = lambda items: []
            eaa.rb_entry({}, {})
            self.assertEqual(p.item_count(23, 60), before_tix)
        finally:
            p._grant_items = orig_grant

        # _matching rejects non-numeric target fallback
        out_bad = eaa.rb_matching({}, {'N7Bd3IuL': [{'fP8Nv0KZ': 'bad:target,1'}]})
        self.assertNotIn('u1h8b6zP', out_bad)

    def test_arena_opponents_corrupt_catalog_does_not_crash(self):
        orig_join = os.path.join
        with tempfile.TemporaryDirectory() as td:
            bad_path = os.path.join(td, 'jp_friend_catalog.json')
            with open(bad_path, 'w', encoding='utf-8') as fh:
                fh.write('{corrupt json')
            try:
                jao._POOLS_BY_RARITY_CACHE = None
                jao.os.path.join = lambda *parts: bad_path if parts[-1] == 'jp_friend_catalog.json' else orig_join(*parts)
                pools = jao._load_pools_by_rarity()
                self.assertIsInstance(pools['7'], list)
            finally:
                jao.os.path.join = orig_join
                jao._POOLS_BY_RARITY_CACHE = None


if __name__ == '__main__':
    unittest.main()
