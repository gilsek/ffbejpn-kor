"""Regression tests for v0.1.13 Session 5 fixes (login, seal room, friends, home, webviews, korean, missing, archive)."""
from __future__ import annotations

import copy
import os
import pathlib
import site
import sys
import tempfile
import types
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import capture_server as cs  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state as fs  # noqa: E402
import jp_event_archive as jea  # noqa: E402
import jp_friends as jfr  # noqa: E402
import jp_home_features as jhf  # noqa: E402
import jp_korean as jk  # noqa: E402
import jp_login_bonus as jlb  # noqa: E402
import jp_missing_handlers as jmh  # noqa: E402
import jp_seal_room as jsr  # noqa: E402
import jp_webviews as jwv  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)


def _fresh_player(mode: str = 'live') -> ps.PlayerState:
    data = ps.default_state()
    p = ps.PlayerState(data, mode=mode)
    fs.State.player = p
    return p


class Session5RegressionTests(unittest.TestCase):
    def test_migrate_special_tickets_rolls_back_on_grant_failure(self):
        p = _fresh_player(mode='live')
        # Pick any convertible ticket in _normalize_reward_row by injecting a known special ticket if any,
        # or stubbing _normalize_reward_row.
        p.grant_item(23, 999001, 2)
        orig_norm = jlb._normalize_reward_row
        orig_grant = p._grant_items
        before_data = copy.deepcopy(p.data)
        p.dirty = False
        try:
            jlb._normalize_reward_row = lambda row: (
                {'kind': 23, 'id': 50, 'count': row['count']}
                if row.get('id') == 999001 else orig_norm(row)
            )
            p._grant_items = lambda rows: []
            touched = jlb.migrate_special_tickets(p)
        finally:
            jlb._normalize_reward_row = orig_norm
            p._grant_items = orig_grant
        self.assertEqual(touched, set())
        self.assertEqual(p.data, before_data)
        self.assertFalse(p.dirty)

    def test_seal_room_ensure_test_keys_frozen_noop(self):
        p = _fresh_player(mode='frozen')
        before_data = copy.deepcopy(p.data)
        orig_done = jsr._done_grant
        try:
            jsr._done_grant = lambda: False
            res = jsr.ensure_test_keys(types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE='unused')))
        finally:
            jsr._done_grant = orig_done
        self.assertEqual(res, [])
        self.assertEqual(p.data, before_data)

    def test_home_features_corrupt_monthly_pass_and_idempotent_install(self):
        p = _fresh_player(mode='live')
        p.data['jp_monthly_pass'] = {'start_ts': 'bad', 'end_ts': 'not_int', 'continues': 'xyz'}
        mp = jhf.ensure_monthly_pass(p, now=1700000000)
        self.assertEqual(mp['start_ts'], 1700000000)
        self.assertGreater(mp['end_ts'], 1700000000)
        self.assertEqual(mp['continues'], 1)

        jhf.install(cs)
        rp1 = cs.reply_pipeline
        jhf.install(cs)
        rp2 = cs.reply_pipeline
        self.assertIs(rp1, rp2)

    def test_webviews_corrupt_sp_slots_does_not_crash(self):
        p = _fresh_player(mode='live')
        p.data['jp_monthly_pass'] = {'start_ts': 1700000000, 'end_ts': 1702592000, 'continues': 'bad'}
        p.data['jp_login_bonus'] = {'sp_slots': [{'slot': 'bad', 'id': 'x', 'day': 'y'}, {'slot': '3', 'id': 'bad', 'day': 'bad'}]}
        html = jwv._render_monthly_pass(p, '')
        self.assertIn('<html', html.lower())

    def test_friends_corrupt_catalog_and_bad_reinforce_row(self):
        orig_join = os.path.join
        with tempfile.TemporaryDirectory() as td:
            bad_path = os.path.join(td, 'jp_friend_catalog.json')
            with open(bad_path, 'w', encoding='utf-8') as fh:
                fh.write('{not json')
            try:
                jfr._CATALOG = None
                jfr.os.path.join = lambda *parts: bad_path if parts[-1] == 'jp_friend_catalog.json' else orig_join(*parts)
                cat = jfr._load_catalog()
                self.assertEqual(cat['units'], [])
            finally:
                jfr.os.path.join = orig_join
                jfr._CATALOG = None

        row = jfr._reinforce_row({'friend_id': '123', 'master_id': '100000105', 'level': None, 'equipment': None, 'abilities': None})
        self.assertEqual(row['m3Wghr1j'], '123')

    def test_korean_localize_skills_missing_keys_safe(self):
        spec = {'Wp39QX52': [{'6E5u1xrs': '1', 'G4L0YIB2': 'orig'}]}
        out = jk.localize_skills(spec, {'1': {'translation': 'ko'}})
        self.assertEqual(out['Wp39QX52'][0]['G4L0YIB2'], 'orig')
        jk.install(cs)
        rp1 = cs.reply_pipeline
        jk.install(cs)
        self.assertIs(cs.reply_pipeline, rp1)

    def test_missing_handlers_and_event_archive_defensive(self):
        dummy = types.SimpleNamespace(data=None, switches=None)
        self.assertFalse(jmh._is_mission_open('1', ('100',), dummy, lambda _s: ('0', 1)))
        self.assertTrue(jmh._is_mission_open('1', (), dummy, lambda _s: ('0', 1)))
        dummy_bad_sw = types.SimpleNamespace(data={'progress': {}}, switches=['bad'])
        self.assertFalse(jmh._is_mission_open('1', ('100',), dummy_bad_sw, lambda _s: ('0', 1)))

        res1 = jea.menu(dummy, selection='season2')
        self.assertEqual(res1['selected']['id'], 'season2')
        res1['groups'].append({'id': 'tamper'})
        res2 = jea.menu(dummy)
        self.assertNotIn({'id': 'tamper'}, res2['groups'])


if __name__ == '__main__':
    unittest.main()
