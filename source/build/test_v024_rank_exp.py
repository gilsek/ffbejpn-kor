import json
import os
import site
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.append(site.getusersitepackages())

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / 'build/out/ios_engine_runtime/app'
OVERLAY_DIR = ROOT / 'build/engine_overlay'
JP_MST_DIR = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'

os.environ['MST_DIR'] = str(JP_MST_DIR)
sys.path.insert(0, str(APP_DIR))
sys.path.insert(0, str(OVERLAY_DIR))

import data_paths
data_paths.MST_DIR = str(JP_MST_DIR)
import ffbe_battle as fb
import ffbe_state
import jp_repeat_end as jre
import player_state

TAG = fb.RESULT_TAG


def body(mid, cleared=True):
    out = {'jQsE54Iz': [{'qo3PECw6': mid}], TAG: [{'S4U09svH': '12', 'Wdi3MAs2': '5'}]}
    if cleared:
        out['2urzfX6d'] = [{'69ieJGhD': '1:1:3'}]
    return json.dumps(out)


def spec():
    return {TAG: [{'wuUakq71': '10'}]}


def fresh():
    player = player_state.PlayerState(player_state.default_state(), mode='live')
    ffbe_state.State.player = player
    return player


def pending(player, mid):
    player.data['exvius_repeat'] = {'attempt': {'mid': str(mid), 'status': 'pending'}}
    return player


class RankExp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import ffbe_player as fp
        cls.seen = []
        cls._orig_credit = fb.credit_mission_rewards
        cls._orig_progress = fp.apply_progress
        cls._orig_installed = jre._INSTALLED
        cls._orig_pipeline = sys.modules.get('ffbe_pipeline')
        cls._orig_pipeline_attrs = None
        if cls._orig_pipeline is not None:
            cls._orig_pipeline_attrs = {
                name: getattr(cls._orig_pipeline, name)
                for name in ('credit_mission_rewards', 'apply_progress')
                if hasattr(cls._orig_pipeline, name)
            }
        cls._restored = False
        cls.addClassCleanup(cls._restore_state)

        def fake_credit(plaintext, sp=None):
            cls.seen.append(sp)
            row = sp[TAG][0]
            ffbe_state.State.player.add_rank_exp(int(row['wuUakq71']))
            return sp

        fb.credit_mission_rewards = fake_credit
        jre._INSTALLED = False
        jre.install()
        cls.credit = staticmethod(fb.credit_mission_rewards)

    @classmethod
    def _restore_state(cls):
        if getattr(cls, '_restored', False):
            return
        cls._restored = True
        import ffbe_player as fp
        fb.credit_mission_rewards = cls._orig_credit
        fp.apply_progress = cls._orig_progress
        jre._INSTALLED = cls._orig_installed
        if cls._orig_pipeline is not None and cls._orig_pipeline_attrs is not None:
            for name, value in cls._orig_pipeline_attrs.items():
                setattr(cls._orig_pipeline, name, value)

    @classmethod
    def tearDownClass(cls):
        cls._restore_state()

    def run_mid(self, mid, player=None, cleared=True):
        player = player or fresh()
        pending(player, mid)
        out = self.credit(body(mid, cleared), spec())
        return player, out[TAG][0]['wuUakq71']

    def test_values_match_master_and_grant(self):
        for mid, exp in (('1110101', 10), ('1230104', 506), ('9430801', 2500)):
            self.assertEqual(int(player_state.mission_row(mid)['B6H34Mea']), exp)
            player, shown = self.run_mid(mid)
            self.assertEqual(shown, str(exp))
            r = player.data['rank']
            self.assertEqual(self.seen[-1][TAG][0]['wuUakq71'], str(exp))
            self.assertGreaterEqual(r['level'], 1)

    def test_unknown_mission_keeps_template(self):
        _, shown = self.run_mid('9999999')
        self.assertEqual(shown, '10')

    def test_claim_fail_keeps_template(self):
        cases = {
            'no_attempt': lambda p: p.data.pop('exvius_repeat', None),
            'not_pending': lambda p: p.data['exvius_repeat']['attempt'].update(status='completed'),
            'recorded': lambda p: p.data['exvius_repeat']['attempt'].update(normal_rewards_recorded=True),
            'other_mid': lambda p: p.data['exvius_repeat']['attempt'].update(mid='1110101'),
            'frozen': lambda p: setattr(p, 'mode', 'frozen'),
        }
        for name, mutate in cases.items():
            player = pending(fresh(), '1230104')
            mutate(player)
            out = self.credit(body('1230104'), spec())
            self.assertEqual(out[TAG][0]['wuUakq71'], '10', name)

    def test_defeat_keeps_template(self):
        _, shown = self.run_mid('1230104', cleared=False)
        self.assertEqual(shown, '10')

    def test_template_spec_not_mutated(self):
        sp = spec()
        pending(fresh(), '1230104')
        self.credit(body('1230104'), sp)
        self.assertEqual(sp[TAG][0]['wuUakq71'], '10')

    def test_multi_rank_up_and_table_end(self):
        player = fresh()
        start_nrg = player.data['rank']['nrg']
        before = player.data['rank']['level']
        self.run_mid('9430801', player)
        r = player.data['rank']
        self.assertGreater(r['level'], before)
        self.assertGreater(r['nrg'], start_nrg)
        cumulative = sum(player_state.need_exp(lv) for lv in range(before + 1, r['level'] + 1)) + r['exp']
        self.assertEqual(cumulative, 2500 + 0)

    def test_table_end_stops(self):
        player = fresh()
        table = {2: 20, 3: 40}
        with mock.patch.object(player_state, 'need_exp', lambda lv: table.get(lv, 0)):
            player.add_rank_exp(10 ** 6)
        self.assertEqual(player.data['rank']['level'], 3)
        self.assertEqual(player.data['rank']['exp'], 10 ** 6 - 60)

    def test_repeat_end_resend_pays_zero(self):
        player = fresh()
        player.data['exvius_repeat'] = {'attempt': {
            'mid': '1230104', 'status': 'completed', 'cleared': True, 'normal_rewards_recorded': True}}
        self.seen.clear()
        out = self.credit(body('1230104'), spec())
        self.assertEqual(out[TAG][0]['wuUakq71'], '0')
        self.assertEqual(self.seen, [])
        self.assertEqual(player.data['rank']['exp'], 0)
        self.assertEqual(player.data['rank']['level'], 1)


if __name__ == '__main__':
    unittest.main()
