"""Tests for build/engine_overlay/jp_parade_rewards.py.

Run: python -I -X utf8 build/test_jp_parade_rewards.py
"""
import json
import os
import site
import sys
import unittest

sys.path.append(site.getusersitepackages())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
MST = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
OVERLAY = os.path.join(ROOT, 'build', 'engine_overlay')

os.environ['MST_DIR'] = MST
os.environ['TEXT_DIR'] = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'text_decoded')
sys.path.insert(0, ENGINE)
sys.path.insert(0, OVERLAY)

import exvius_actions as ea          # noqa: E402
import exvius_actions_modes as eam   # noqa: E402
import ffbe_state                    # noqa: E402
import jp_parade_rewards             # noqa: E402
import player_state                  # noqa: E402


class TestJpParadeRewards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        jp_parade_rewards.install(None)
        resp_path = os.path.join(ENGINE, 'responses.json')
        if os.path.isfile(resp_path):
            with open(resp_path, encoding='utf-8') as fh:
                ffbe_state.State.replies = json.load(fh)

    def _fresh_player(self):
        p = player_state.PlayerState(player_state.default_state(), mode='live')
        ffbe_state.State.player = p
        return p

    def _item_qty(self, p, item_id):
        for row in p.data.get('inventory', {}).get('items', []):
            if str(row.get('item_id')) == str(item_id):
                return int(row.get('count') or row.get('quantity') or 0)
        return 0

    def _parade_missions_for_area(self, area):
        out = [m for m in eam._missions('parade') if str(m.get('uv60hgDW')) == str(area)]
        if not out:
            raise AssertionError(f'No parade mission for area {area}')
        return out

    def test_schedule_mapping(self):
        for i in range(9):
            self.assertEqual(jp_parade_rewards.parade_schedule_for_area(str(2000 + i)), str(68001 + i))
        self.assertEqual(jp_parade_rewards.parade_schedule_for_area('2512'), '65077')
        self.assertEqual(jp_parade_rewards.parade_schedule_for_area('2501'), '65077')

    def test_virtual_rank_monotonic(self):
        self.assertEqual(jp_parade_rewards.virtual_rank_for_score(0), 0)
        prev = jp_parade_rewards.virtual_rank_for_score(1)
        for s in (50_000, 100_000, 300_000, 550_000, 850_000, 1_000_000):
            cur = jp_parade_rewards.virtual_rank_for_score(s)
            self.assertLessEqual(cur, prev)
            self.assertGreaterEqual(cur, 1)
            prev = cur
        self.assertEqual(jp_parade_rewards.virtual_rank_for_score(1_000_000), 1)

    def test_dv_and_abyss_complete_grants_schedule_and_rank_tiers_without_duplicates(self):
        p = self._fresh_player()
        lapis0 = int(p.currencies.get('lapis_free') or 0)

        # 1) Enter DV 2512 and clear 2 stages with high damage -> cumulative score >= 100,000
        ms_dv = self._parade_missions_for_area('2512')
        mid_dv = str(ms_dv[0]['qo3PECw6'])
        mid_dv2 = str(ms_dv[-1]['qo3PECw6'])
        entry_dv = eam.parade_entry({}, {'V3oXMq9f': [{'uv60hgDW': '2512'}]})
        self.assertEqual(entry_dv['gXrD1h58'][0]['td06MKEX'], '65077')
        self.assertEqual(entry_dv['gXrD1h58'][0]['RdV4nK8w'], '0')
        self.assertEqual(entry_dv['yA8Nn9vK'][0]['52ibRBqw'], '0')

        f = p.data['exvius_parade']
        for cur_mid in (mid_dv, mid_dv2):
            f['active'] = {'mission': cur_mid, 'sequence': 1, 'carry': [], 'operation': {}, 'helper': ''}
            req_dv = {
                'jQsE54Iz': [{'qo3PECw6': cur_mid, 'r21y0YzS': '1', 'wJ4kT1nM': '0', 'S0aZ1r8H': '2'}],
                'nSG9Jb1s': [{'NYb0Cri6': 'MAX_DAMAGE_TURN', '6gAX1BpC': '3000000000'},
                             {'NYb0Cri6': 'MAX_CHAIN_TURN', '6gAX1BpC': '100'}],
            }
            eam._parade_complete(f, cur_mid, req_dv)
        self.assertEqual(f['schedule'], '65077')
        score1 = int(f['groups']['yA8Nn9vK'][0]['UbQ26oH4'])
        self.assertGreaterEqual(score1, 100_000)
        rank1 = int(f['groups']['yA8Nn9vK'][0]['52ibRBqw'])
        self.assertGreater(rank1, 0)
        self.assertLessEqual(rank1, 10000)
        dm1 = self._item_qty(p, jp_parade_rewards.DARK_MATTER_ITEM_ID)
        self.assertGreater(dm1, 0)
        tiers_after_1 = list(f['rank_tiers'])
        self.assertIn('tier_10000', tiers_after_1)

        # Re-clearing with same score must NOT duplicate tier or milestone rewards
        eam._parade_complete(f, mid_dv2, req_dv)
        f.pop('active', None)
        self.assertEqual(self._item_qty(p, jp_parade_rewards.DARK_MATTER_ITEM_ID), dm1)
        self.assertEqual(f['rank_tiers'], tiers_after_1)

        # 2) Switch to Abyss 2008 -> independent milestones & rank_tiers + schedule 68009
        entry_ab = eam.parade_entry({}, {'V3oXMq9f': [{'uv60hgDW': '2008'}]})
        self.assertEqual(entry_ab['gXrD1h58'][0]['td06MKEX'], '68009')
        self.assertEqual(entry_ab['gXrD1h58'][0]['RdV4nK8w'], '2')
        f_ab = p.data['exvius_parade']
        self.assertEqual(f_ab['rank_tiers'], [])
        ms_ab = self._parade_missions_for_area('2008')
        for cur_mid in (str(ms_ab[0]['qo3PECw6']), str(ms_ab[-1]['qo3PECw6'])):
            f_ab['active'] = {'mission': cur_mid, 'sequence': 2, 'carry': [], 'operation': {}, 'helper': ''}
            req_ab = {
                'jQsE54Iz': [{'qo3PECw6': cur_mid, 'r21y0YzS': '1', 'wJ4kT1nM': '0', 'S0aZ1r8H': '2'}],
                'nSG9Jb1s': [{'NYb0Cri6': 'MAX_DAMAGE_TURN', '6gAX1BpC': '3000000000'}],
            }
            eam._parade_complete(f_ab, cur_mid, req_ab)
        self.assertEqual(f_ab['schedule'], '68009')
        dm2 = self._item_qty(p, jp_parade_rewards.DARK_MATTER_ITEM_ID)
        self.assertGreater(dm2, dm1)
        self.assertGreaterEqual(int(p.currencies.get('lapis_free') or 0), lapis0)

        # 3) Re-enter DV 2512 -> saved rank_tiers & milestones must persist without duplicate grants
        f_ab.pop('active', None)
        eam.parade_entry({}, {'V3oXMq9f': [{'uv60hgDW': '2512'}]})
        f_back = p.data['exvius_parade']
        self.assertEqual(f_back['rank_tiers'], tiers_after_1)
        eam._parade_complete(f_back, mid_dv2, req_dv)
        self.assertEqual(self._item_qty(p, jp_parade_rewards.DARK_MATTER_ITEM_ID), dm2)

        # 4) Rewards HTML page renders both virtual rank tiers and schedule milestones
        html = eam.parade_rewards_page(p)
        self.assertIn('가상 순위 랭킹 보상', html)
        self.assertIn('스케줄 65077', html)
        self.assertIn('수령 완료', html)

    def test_max_score_reachability_and_parade_end_flow(self):
        p = self._fresh_player()
        # Full clear of Abyss 2008 (2 stages) through parade_end must reach >= 1,000,000 and rank #1
        eam.parade_entry({}, {'V3oXMq9f': [{'uv60hgDW': '2008'}]})
        ms_ab = self._parade_missions_for_area('2008')
        self.assertEqual(len(ms_ab), 2)
        for seq, m in enumerate(ms_ab, 1):
            mid = str(m['qo3PECw6'])
            p.data['exvius_parade']['active'] = {
                'mission': mid, 'sequence': seq, 'carry': [], 'operation': {}, 'helper': '',
            }
            p.data.setdefault('exvius_repeat', {})['attempt'] = {
                'mid': mid, 'sequence': seq, 'status': 'pending',
            }
            req = {
                'jQsE54Iz': [{'qo3PECw6': mid, 'r21y0YzS': '1', 'wJ4kT1nM': '0', 'S0aZ1r8H': '2'}],
                '2urzfX6d': [{'69ieJGhD': '1:1'}],
                'nSG9Jb1s': [
                    {'NYb0Cri6': 'DMG_RANK_MAX_DAMAGE_TURN', '6gAX1BpC': '3000000000'},
                    {'NYb0Cri6': 'TOTAL_DAMAGE_TAKE', '6gAX1BpC': '0'},
                    {'NYb0Cri6': 'DMG_RANK_MAX_CHAIN_TURN', '6gAX1BpC': '100'},
                ],
            }
            out = eam.parade_end({}, req)
            self.assertIn('yA8Nn9vK', out)

        f_ab = p.data['exvius_parade']
        score_ab = int(f_ab['groups']['yA8Nn9vK'][0]['UbQ26oH4'])
        self.assertGreaterEqual(score_ab, 1_000_000)
        self.assertEqual(f_ab['groups']['yA8Nn9vK'][0]['52ibRBqw'], '1')
        self.assertIn('tier_1', f_ab['rank_tiers'])
        # 68009 milestone Dark Matter (1000) + all rank tiers Dark Matter (2000) = 3000
        self.assertEqual(self._item_qty(p, jp_parade_rewards.DARK_MATTER_ITEM_ID), 3000)

        # DV 2512 (11 stages) max-parts clear also reaches >= 1,000,000
        eam.parade_entry({}, {'V3oXMq9f': [{'uv60hgDW': '2512'}]})
        ms_dv = self._parade_missions_for_area('2512')
        for seq, m in enumerate(ms_dv, 10):
            mid = str(m['qo3PECw6'])
            p.data['exvius_parade']['active'] = {
                'mission': mid, 'sequence': seq, 'carry': [], 'operation': {}, 'helper': '',
            }
            req = {
                'jQsE54Iz': [{'qo3PECw6': mid, 'r21y0YzS': '1', 'wJ4kT1nM': '0', 'S0aZ1r8H': '2'}],
                '2urzfX6d': [{'69ieJGhD': '1:1'}],
                'nSG9Jb1s': [
                    {'NYb0Cri6': 'DMG_RANK_MAX_DAMAGE_TURN', '6gAX1BpC': '3000000000'},
                    {'NYb0Cri6': 'TOTAL_DAMAGE_TAKE', '6gAX1BpC': '0'},
                    {'NYb0Cri6': 'DMG_RANK_MAX_CHAIN_TURN', '6gAX1BpC': '100'},
                ],
            }
            eam._parade_complete(p.data['exvius_parade'], mid, req)
        score_dv = int(p.data['exvius_parade']['groups']['yA8Nn9vK'][0]['UbQ26oH4'])
        self.assertGreaterEqual(score_dv, 1_000_000)
        self.assertEqual(p.data['exvius_parade']['groups']['yA8Nn9vK'][0]['52ibRBqw'], '1')
        # +3000 more Dark Matter from DV 2512 (1000 milestone + 2000 rank tiers) = 6000
        self.assertEqual(self._item_qty(p, jp_parade_rewards.DARK_MATTER_ITEM_ID), 6000)


if __name__ == '__main__':
    unittest.main(verbosity=2)
