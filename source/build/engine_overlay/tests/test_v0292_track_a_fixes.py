from __future__ import annotations

import copy
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import jp_login_bonus as jlb  # noqa: E402
import jp_webviews  # noqa: E402


class _FakePlayer:
    def __init__(self, data, mode='live'):
        self.data = data
        self.mode = mode
        self.dirty = False
        self.saved = []

    def save(self, path, force=False):
        self.saved.append((path, force))

    def advance_catchup(self, today, flag, count):
        return {'advanced': False}

    def pay_catchup_ladder(self, tiers):
        return tiers

    def catchup(self):
        return self.data.setdefault('catchup', {'total_login_days': 3, 'serial_days': 1})

    def _grant_items(self, accepted):
        inv = self.data.setdefault('inventory', {}).setdefault('items', [])
        for row in accepted:
            inv.append({'item_type': row['kind'], 'item_id': row['id'], 'count': row['count']})
        return list(accepted)


def _pool():
    row = '20:1:1'
    return {'campaigns': {2001: [row] * 30, 2002: [row] * 30}, 'by_days': {}}


class MonthlyPassResetTests(unittest.TestCase):
    def _advance(self, player, block, ymd='20261228', conn=1):
        with mock.patch.object(jlb, '_credit', lambda pl, rows, where: ([], set(), [])), \
             mock.patch.object(jlb, '_log', lambda srv, msg: None):
            return jlb._advance_sp_slots(None, player, block, ymd, conn, _pool())

    def test_reset_2001_to_2002_then_login_keeps_2002_day1(self):
        player = _FakePlayer({'jp_login_bonus': {'sp_slots': [
            {'slot': 3, 'id': 2001, 'day': 30, 'max_days': 30,
             'start_ymd': 20261101, 'end_ymd': 20261130, 'day_ymds': [20261101] * 30},
        ]}})
        with mock.patch.object(jlb, '_log', lambda srv, msg: None):
            self.assertEqual(jlb.reset_monthly_pass_progress(player, now=1798400000), 2002)
        self.assertEqual(player.data['jp_monthly_pass']['continues'], 2)
        block = player.data['jp_login_bonus']
        self.assertEqual(block['sp_slots'][0]['day'], 0)
        continues_before = player.data['jp_monthly_pass']['continues']

        kinds, slots = self._advance(player, block)
        mp_slot = [s for s in slots if s['slot'] == 3][0]
        self.assertEqual(mp_slot['id'], 2002)
        self.assertEqual(mp_slot['day'], 1)
        self.assertEqual(mp_slot['start_ymd'], 20261228)
        self.assertEqual(mp_slot['day_ymds'], [20261228])
        self.assertEqual(player.data['jp_monthly_pass']['continues'], continues_before)
        self.assertEqual(block['mp_paid_day'], '20261228')

    def test_reset_2002_continues4_to_2001_then_login_keeps_2001_day1(self):
        player = _FakePlayer({
            'jp_login_bonus': {'sp_slots': [
                {'slot': 3, 'id': 2002, 'day': 3, 'max_days': 30,
                 'start_ymd': 20261201, 'end_ymd': 20261230, 'day_ymds': [20261201] * 3},
            ]},
            'jp_monthly_pass': {'start_ts': 1, 'end_ts': 2, 'continues': 3},
        })
        with mock.patch.object(jlb, '_log', lambda srv, msg: None):
            self.assertEqual(jlb.reset_monthly_pass_progress(player, now=1798400000), 2001)
        self.assertEqual(player.data['jp_monthly_pass']['continues'], 4)
        block = player.data['jp_login_bonus']
        continues_before = player.data['jp_monthly_pass']['continues']

        _, slots = self._advance(player, block)
        mp_slot = [s for s in slots if s['slot'] == 3][0]
        self.assertEqual(mp_slot['id'], 2001)
        self.assertEqual(mp_slot['day'], 1)
        self.assertEqual(mp_slot['day_ymds'], [20261228])
        self.assertEqual(player.data['jp_monthly_pass']['continues'], continues_before)


class LoginBonusRollbackTests(unittest.TestCase):
    def _make(self):
        data = {
            'jp_login_bonus': {'conn_seq': 0, 'week_day': 0, 'paid_day': '', 'sp_slots': []},
            'inventory': {'items': [{'item_type': 1, 'item_id': 2, 'count': 1}]},
            'catchup': {'total_login_days': 3, 'serial_days': 1},
        }
        player = _FakePlayer(data)
        server = SimpleNamespace(st=SimpleNamespace(STATE_FILE='dummy_state.json'))
        return player, server

    def _patches(self, player, credit_fn=None):
        ps = [
            mock.patch.object(jlb, '_player', lambda: player),
            mock.patch.object(jlb, '_dates', lambda epoch=None: ('2026-12-28', '20261228')),
            mock.patch.object(jlb, '_window_row', lambda ymd: {'row': 1}),
            mock.patch.object(jlb, 'migrate_special_tickets', lambda pl: set()),
            mock.patch.object(jlb, '_weekly', lambda: {1: [{'kind': 20, 'id': 1, 'count': 1}]}),
            mock.patch.object(jlb, '_sp_pool', lambda: _pool()),
            mock.patch.object(jlb, '_tiers', lambda: [{'index': 1, 'days': 2, 'bit': 1, 'reward': '20:1:1'}]),
            mock.patch.object(jlb, '_count_connection', lambda pl, today: None),
            mock.patch.object(jlb, '_log', lambda srv, msg: None),
        ]
        if credit_fn is not None:
            ps.append(mock.patch.object(jlb, '_credit', credit_fn))
        return ps

    def _run_failure(self, fail_stage):
        player, server = self._make()
        calls = []

        def credit(pl, rows, where):
            calls.append(where)
            pl.data['inventory']['items'][0]['count'] += 5
            if fail_stage == 'credit' and len(calls) == 1:
                raise RuntimeError('credit boom')
            if fail_stage == 'ladder' and where.startswith('ladder'):
                raise RuntimeError('ladder boom')
            return [], set(), []

        for p in self._patches(player, credit):
            p.start()
            self.addCleanup(p.stop)
        before = copy.deepcopy(player.data)
        player.dirty = False
        saved = []
        with mock.patch.object(jlb, '_save', lambda srv, pl: saved.append(1)):
            with self.assertRaises(RuntimeError):
                jlb._ensure_day(server, new_session=True, save=True)
        self.assertEqual(player.data, before)
        self.assertFalse(player.dirty)
        self.assertEqual(saved, [])

    def test_credit_failure_rolls_back_data_and_dirty(self):
        self._run_failure('credit')

    def test_ladder_failure_rolls_back_data_and_dirty(self):
        self._run_failure('ladder')

    def test_early_return_skips_deepcopy(self):
        player, server = self._make()
        with mock.patch.object(jlb, '_player', lambda: player), \
             mock.patch.object(jlb, '_window_row', lambda ymd: None), \
             mock.patch.object(jlb, '_log', lambda srv, msg: None), \
             mock.patch.object(jlb.copy, 'deepcopy', side_effect=AssertionError('deepcopy called')):
            info = jlb._ensure_day(server, new_session=False, save=True)
        self.assertTrue(info.get('blocked'))
        player.mode = 'frozen'
        with mock.patch.object(jlb, '_player', lambda: player), \
             mock.patch.object(jlb.copy, 'deepcopy', side_effect=AssertionError('deepcopy called')):
            info = jlb._ensure_day(server, new_session=False, save=True)
        self.assertTrue(info.get('blocked'))


class WebviewResetFailureTests(unittest.TestCase):
    def test_reset_failure_rolls_back_and_does_not_show_success(self):
        data = {'jp_login_bonus': {'mp_paid_day': '20261228',
                                   'sp_slots': [{'slot': 3, 'id': 2001, 'day': 5}]}}
        player = _FakePlayer(data)
        player.dirty = True
        save_calls = []

        class Handler:
            _jp_webviews_patched = False

            def _cdn_fetch(self):
                return None

            def send_response(self, code):
                pass

            def send_header(self, k, v):
                pass

            def end_headers(self):
                pass

            def __init__(self):
                self.path = '/lapis/content/monthly_pass.html?reset_mp=1'
                self.command = 'GET'
                self.wfile = types.SimpleNamespace(write=lambda b: None)

        server = SimpleNamespace(
            Handler=Handler,
            STATE_LOCK=type('L', (), {'__enter__': lambda s: s, '__exit__': lambda s, *a: None})(),
            State=SimpleNamespace(player=player),
            st=SimpleNamespace(save_state=lambda: save_calls.append(1)),
        )
        fp = types.ModuleType('ffbe_player')
        fp.State = server.State
        old_fp = sys.modules.get('ffbe_player')
        sys.modules['ffbe_player'] = fp
        self.addCleanup(lambda: sys.modules.__setitem__('ffbe_player', old_fp) if old_fp is not None else sys.modules.pop('ffbe_player', None))

        def broken_reset(pl, now=None):
            pl.data['jp_login_bonus']['sp_slots'][0]['day'] = 0
            pl.dirty = True
            raise RuntimeError('reset boom')

        switched_seen = []
        orig_render = jp_webviews._render_monthly_pass

        def fake_render(pl, query='', switched=False):
            switched_seen.append(switched)
            return '<html>ok</html>'

        with mock.patch.object(jlb, 'reset_monthly_pass_progress', broken_reset), \
             mock.patch.object(jp_webviews, '_render_monthly_pass', fake_render), \
             mock.patch.object(jp_webviews, '_install_on_handlers', wraps=jp_webviews._install_on_handlers):
            patched = jp_webviews._install_on_handlers(server)
            self.assertEqual(patched, 1)
            Handler()._cdn_fetch()
        self.assertEqual(switched_seen, [False])
        self.assertEqual(player.data, data)
        self.assertTrue(player.dirty)
        self.assertEqual(save_calls, [])
        self.assertIs(jp_webviews._render_monthly_pass, orig_render)

    def test_reset_failure_without_dirty_attribute_restores_data(self):
        data = {'jp_login_bonus': {'mp_paid_day': '20261228',
                                   'sp_slots': [{'slot': 3, 'id': 2001, 'day': 5}]}}
        player = SimpleNamespace(data=data)
        save_calls = []

        class Handler:
            _jp_webviews_patched = False

            def _cdn_fetch(self):
                return None

            def send_response(self, code):
                pass

            def send_header(self, k, v):
                pass

            def end_headers(self):
                pass

            def __init__(self):
                self.path = '/lapis/content/monthly_pass.html?reset_mp=1'
                self.command = 'GET'
                self.wfile = types.SimpleNamespace(write=lambda b: None)

        server = SimpleNamespace(
            Handler=Handler,
            STATE_LOCK=type('L', (), {'__enter__': lambda s: s, '__exit__': lambda s, *a: None})(),
            State=SimpleNamespace(player=player),
            st=SimpleNamespace(save_state=lambda: save_calls.append(1)),
        )
        fp = types.ModuleType('ffbe_player')
        fp.State = server.State
        old_fp = sys.modules.get('ffbe_player')
        sys.modules['ffbe_player'] = fp
        self.addCleanup(lambda: sys.modules.__setitem__('ffbe_player', old_fp) if old_fp is not None else sys.modules.pop('ffbe_player', None))

        def broken_reset(pl, now=None):
            pl.data['jp_login_bonus']['sp_slots'][0]['day'] = 0
            raise RuntimeError('reset boom')

        with mock.patch.object(jlb, 'reset_monthly_pass_progress', broken_reset), \
             mock.patch.object(jp_webviews, '_render_monthly_pass', lambda pl, query='', switched=False: '<html>ok</html>'):
            self.assertEqual(jp_webviews._install_on_handlers(server), 1)
            Handler()._cdn_fetch()
        self.assertEqual(player.data, data)
        self.assertFalse(hasattr(player, 'dirty'))
        self.assertEqual(save_calls, [])


class CustomSeqParseTests(unittest.TestCase):
    BAD = ('abc', 'NaN', None, {}, [], '1.5')

    def test_parse_custom_seq_non_numeric(self):
        import jp_equip_restore as jer
        for bad in self.BAD:
            self.assertEqual(jer._parse_custom_seq({'custom_seq': bad}), 0)
        self.assertEqual(jer._parse_custom_seq({'custom_seq': '42'}), 42)
        self.assertEqual(jer._parse_custom_seq({}), 0)

    def test_parse_custom_seq_edge_values(self):
        import jp_equip_restore as jer
        self.assertEqual(jer._parse_custom_seq({'custom_seq': float('inf')}), 0)
        self.assertEqual(jer._parse_custom_seq({'custom_seq': float('-inf')}), 0)
        self.assertEqual(jer._parse_custom_seq({'custom_seq': -5}), 0)
        self.assertEqual(jer._parse_custom_seq({'custom_seq': True}), 0)
        self.assertEqual(jer._parse_custom_seq({'custom_seq': False}), 0)
        self.assertEqual(jer._parse_custom_seq(None), 0)
        self.assertEqual(jer._parse_custom_seq([]), 0)
        self.assertEqual(jer._parse_custom_seq(5), 0)
        self.assertEqual(jer._parse_custom_seq({'custom_seq': 7}), 7)

    def test_build_handles_non_numeric_custom_seq(self):
        import jp_equip_restore as jer
        for bad in self.BAD + ('42',):
            eg = {'custom_seq': bad}
            cid = str(jer.grow.CUSTOM_OFFSET + 1)
            plan = {
                'report': {'restored_customs': [], 'restored_slots': [], 'pending': [],
                           'undefined': [], 'skipped': [], 'ok': True},
                'work': {}, 'eg': eg, 'customs': {},
                'known': {}, 'quarantine': None,
                'usable': {cid: {'rec': {'base_item_id': '1', 'ex_learn': '', 'before_ex_learn': ''},
                                 'source': 'requests', 'base_name': 'x', 'abilities': []}},
                'cands': {}, 'observed': {}, 'equips': {},
                'ps': SimpleNamespace(state_coherence_issues=lambda d: []), 'data': {},
            }
            plan['report']['skipped'] = []
            with mock.patch.object(jer, '_item_name', lambda eq, i: 'x'), \
                 mock.patch.object(jer, '_unit_name', lambda ps, w, u: 'u'), \
                 mock.patch.object(jer, '_undefined_rows', lambda ps, w: []), \
                 mock.patch.object(jer.rec, '_verify', lambda *a, **k: []), \
                 mock.patch.object(jer.rec, '_custom_share_problems', lambda *a, **k: []):
                out_work, rep = jer._build(plan, None)
            self.assertTrue(rep['ok'], (bad, rep))
            self.assertIsInstance(eg['custom_seq'], int)

    def test_plan_handles_non_numeric_custom_seq(self):
        import jp_equip_restore as jer
        fake_ps = types.ModuleType('player_state')
        fake_ps.state_coherence_issues = lambda d: []
        for bad in self.BAD:
            data = {'exvius_equip_grow': {'custom_seq': bad, 'custom': {}}}
            cached = {'found': {'customs': {}, 'rejected': {}, 'sources': [], 'truncated': False},
                      'events': [], 'truncated': False, 'slots': {}}
            with mock.patch.dict(sys.modules, {'player_state': fake_ps}), \
                 mock.patch.object(jer.rec, '_state_file', lambda: 'x'), \
                 mock.patch.object(jer.rec, '_jp_state_dir', lambda p: '/tmp'), \
                 mock.patch.object(jer, '_fingerprint', lambda d: 'fp'), \
                 mock.patch.object(jer, '_cached_evidence', lambda sd, fp: cached), \
                 mock.patch.object(jer.grow, '_equip_table', lambda ps: {'1': {}}), \
                 mock.patch.object(jer.rec, '_iter_equipment', lambda w: iter(())), \
                 mock.patch.object(jer, '_undefined_rows', lambda ps, w: []):
                plan, rep = jer._plan(data)
            self.assertIsNotNone(plan, (bad, rep))
            self.assertTrue(rep['ok'])


if __name__ == '__main__':
    unittest.main()
