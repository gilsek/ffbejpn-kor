"""Unit tests for v0.1.9 Arena overlay (jp_arena) and Exploration Harvest Points (jp_compat)."""
import json
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE_APP = ROOT / 'build/out/ios_engine_runtime/app'
OVERLAY_DIR = ROOT / 'build/engine_overlay'
MST_DIR = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'

# Insert ENGINE_APP first, then OVERLAY_DIR so OVERLAY_DIR takes precedence at index 0.
for p in (str(ENGINE_APP), str(OVERLAY_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

sys.modules.setdefault('yaml', types.SimpleNamespace(safe_load=lambda s: {}))

import player_state  # noqa: E402
player_state.MST_DIR = str(MST_DIR)

import exvius_actions_arena as eaa  # noqa: E402
import exvius_arena as ar  # noqa: E402
import ffbe_battle as fb  # noqa: E402
import ffbe_state as fs  # noqa: E402
import jp_arena  # noqa: E402
import jp_arena_opponents as jao  # noqa: E402
import jp_compat  # noqa: E402


def _make_dummy_player():
    return types.SimpleNamespace(
        mode='normal',
        dirty=False,
        data={
            'party': {
                'active_deck': 1,
                'arena_deck': 1,
                'decks': [{'id': 1, 'members': [{'instance_id': 1}]}],
            },
            'roster': [{
                'instance_id': 1,
                'master_id': '100000102',
                'level': 120,
                'ex_level': 0,
            }],
            'inventory': {
                'items': [{'kind': 23, 'id': 60, 'count': 3}],
            },
        },
        friend_id=lambda: '100047727',
        name=lambda: '길섹',
        rank_level=lambda: 50,
    )


class ArenaOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._prev_player = fs.State.player
        fs.State.player = _make_dummy_player()
        jp_arena.install()

    @classmethod
    def tearDownClass(cls):
        fs.State.player = cls._prev_player

    def test_season_normalized_and_ranking_banner_preserved(self):
        model = ar._model()
        self.assertEqual(model.get('season_id'), '496')
        out = eaa._arena_rows(dict(model, season_id='497'))
        rows = out.get('h5zN9MvP') or []
        self.assertTrue(rows)
        self.assertEqual(rows[0].get('4yT7FUqj'), 'rb_bn_weekly2.png')
        self.assertIn('보상', rows[0].get('0dh7yRIN', ''))

    def test_opponent_candidates_and_ranking_lists(self):
        cands = jao.pick_candidates(player_points=1200, count=5)
        self.assertEqual(len(cands), 5)
        for cand in cands:
            self.assertEqual(len(cand['party']), 5)
            row_str = jao.candidate_row_string(cand)
            cols = row_str.split(':')
            self.assertGreaterEqual(len(cols), 11)
            self.assertGreater(int(cols[4]), 0)
            self.assertGreater(int(cols[5]), 0)

        lists = jao.build_all_ranking_lists(
            {'season_id': '496', 'points': 1200}, fs.State.player,
        )
        disp_types = {r.get('8s9wNSpd') for r in lists}
        self.assertEqual(disp_types, {'1', '2', '3'})
        tab1 = [r for r in lists if r.get('8s9wNSpd') == '1']
        self.assertTrue(tab1)
        entries = [x for x in (tab1[0].get('CLg9j1sh') or '').split(',') if x]
        self.assertGreaterEqual(len(entries), 13)


class HarvestPointsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = types.SimpleNamespace()
        jp_compat.install_harvest_points(cls.srv)
        maps = player_state._load_ndjson('F_RESOURCE_MAP_MST.ndjson', 'Nnb20keZ')
        cls.rids = {
            v['pJ56sAEo']: k
            for k, v in maps.items()
            if v.get('pJ56sAEo') in ('111010100.cpk', '111010200.cpk')
        }

    def test_extract_loc_and_cpks_normalizes_extensions(self):
        req = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '1110104'}],
            'XTz8dp5A': [{'Nnb20keZ': self.rids['111010100.cpk']}],
        })
        loc, with_ext = jp_compat._extract_request_loc_and_cpks(req, with_ext=True)
        _, no_ext = jp_compat._extract_request_loc_and_cpks(req, with_ext=False)
        self.assertEqual(loc, '1110104')
        self.assertIn('111010100.cpk', with_ext)
        self.assertIn('111010100', no_ext)

    def test_exploration_harvest_points_and_ewmqy52k_echo(self):
        for mid, cpk, expected_n in (('1110104', '111010100.cpk', 8), ('1110204', '111010200.cpk', 4)):
            req = json.dumps({
                'jQsE54Iz': [{'qo3PECw6': mid}],
                'XTz8dp5A': [{'Nnb20keZ': self.rids[cpk]}],
            })
            rows = self.srv._jp_harvest_tags_for_request(req)
            self.assertEqual(len(rows), expected_n)
            self.assertIn('N3hB0CwE', rows[0])
            self.assertIn('1Fa7rL5R', rows[0])

        drops = fb._reported_drops({'xF9Sr1a6': '20:101000100:1', 'EWmQy52k': '20:204000100:2'})
        self.assertEqual(drops, '20:101000100:1,20:204000100:2')
        echo_out = fb.mission_end_echo(
            {'09HRWXDf': [{}]},
            json.dumps({'09HRWXDf': [{'EWmQy52k': '20:204000100:2'}]}),
        )
        self.assertEqual(echo_out['09HRWXDf'][0]['EWmQy52k'], '20:204000100:2')


if __name__ == '__main__':
    unittest.main()
