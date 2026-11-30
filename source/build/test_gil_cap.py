"""Tests for JP GIL_POSSESSION_LIMIT (500,000,000) overflow fix."""
import os
import site
import sys
import tempfile
import types
import unittest

sys.path.append(site.getusersitepackages())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, 'build', 'out', 'ios_engine_runtime', 'app')
MST = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
OVERLAY = os.path.join(ROOT, 'build', 'engine_overlay')

os.environ['MST_DIR'] = MST
sys.path.insert(0, ENGINE)
sys.path.insert(0, OVERLAY)

import data_paths  # noqa: E402
data_paths.MST_DIR = MST

import player_state  # noqa: E402
import ffbe_player  # noqa: E402
import capture_server  # noqa: E402
import jp_compat  # noqa: E402
import jp_explore  # noqa: E402


class GilCapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        jp_compat.install(capture_server)

    def _make_player(self, gil=0):
        data = {
            'mode': 'live',
            'rank': {'level': 10, 'exp': 0, 'nrg': 50},
            'currencies': {'lapis_free': 100, 'lapis_paid': 0, 'gil': gil, 'friend_point': 0},
            'roster': [
                {'instance_id': '1001', 'master_id': '100000105', 'level': 1, 'exp': 0},
            ],
            'party': {'decks': []},
            'profile': {'message': 'hi'},
            'counts': {'unit': 1, 'storage': 0, 'friend': 0, 'equip_item': 0, 'item': 0, 'materia': 0, 'material_item': 0},
        }
        p = player_state.PlayerState(data)
        p.dirty = False
        return p

    def test_add_currency_clamps_to_500m(self):
        p = self._make_player(490_000_000)
        res = p.add_currency('gil', 30_000_000)
        self.assertEqual(res, 500_000_000)
        self.assertEqual(p.currencies['gil'], 500_000_000)

        res2 = p.add_currency('gil', 1_000_000)
        self.assertEqual(res2, 500_000_000)
        self.assertEqual(p.currencies['gil'], 500_000_000)

    def test_sell_units_clamps_to_500m(self):
        p = self._make_player(495_000_000)
        sold, unknown = p.sell_units(['1001'], 20_000_000)
        self.assertEqual(sold, ['1001'])
        self.assertEqual(unknown, [])
        self.assertEqual(p.currencies['gil'], 500_000_000)

    def test_team_row_repairs_existing_700m_and_negative_save(self):
        p = self._make_player(700_000_000)
        row = p._team_row()
        self.assertEqual(row['7UR4J2SE'], '500000000')
        self.assertEqual(p.currencies['gil'], 500_000_000)
        self.assertTrue(p.dirty)

        p_neg = self._make_player(-12345)
        row_neg = p_neg._team_row()
        self.assertEqual(row_neg['7UR4J2SE'], '0')
        self.assertEqual(p_neg.currencies['gil'], 0)
        self.assertTrue(p_neg.dirty)

    def test_spend_currency_works_from_cap(self):
        p = self._make_player(500_000_000)
        ok = p.spend_currency('gil', 50_000_000)
        self.assertTrue(ok)
        self.assertEqual(p.currencies['gil'], 450_000_000)

    def test_jp_explore_uses_add_currency(self):
        src = open(os.path.join(OVERLAY, 'jp_explore.py'), encoding='utf-8').read()
        self.assertIn("player.add_currency('gil', total_gil)", src)
        self.assertNotIn("player.currencies['gil'] = int(player.currencies.get('gil') or 0) + total_gil", src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
