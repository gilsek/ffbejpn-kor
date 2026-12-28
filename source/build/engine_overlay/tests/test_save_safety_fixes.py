from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import jp_accounts  # noqa: E402
import jp_login_bonus  # noqa: E402


class _FakePlayer:
    def __init__(self, data, mode='live'):
        self.data = data
        self.mode = mode
        self.dirty = False
        self.sessions = 0
        self.pay_ladder = []

    def save(self, path, force=False):
        self.saved = (path, force)

    def advance_catchup(self, today, flag, count):
        return {'advanced': False}

    def pay_catchup_ladder(self, tiers):
        return self.pay_ladder

    def catchup(self):
        return {'total_login_days': 3, 'serial_days': 1}


class EquipRestoreMergeTests(unittest.TestCase):
    def _run_restore(self, mutate_live, work_builder, report=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        state = Path(tmp.name) / 'campaign.json'
        snapshot_data = {
            'currencies': {'lapis': 100, 'gil': 50},
            'rank': 1,
            'story': {'chapter': 1},
            'inventory': {'items': [{'item_type': 20, 'item_id': 1, 'count': 2}]},
            'missions': {'m1': 0},
            'equipment': {'slot1': 'A'},
        }
        live_data = copy.deepcopy(snapshot_data)
        player = _FakePlayer(live_data)
        server = SimpleNamespace(
            STATE_LOCK=threading.RLock(),
            st=SimpleNamespace(STATE_FILE=str(state)),
            State=SimpleNamespace(player=player),
        )
        report = dict(report or {'ok': True, 'changed': True})

        def fake_restore(snapshot, state_file='', selection=None):
            mutate_live(player.data)
            work = work_builder(copy.deepcopy(snapshot))
            return work, report

        patches = [
            mock.patch.object(jp_accounts, '_equipment_fingerprint', lambda data: 'fp'),
            mock.patch.object(jp_accounts, '_state_dir', lambda server: Path(tmp.name)),
            mock.patch.object(jp_accounts, '_reload_server_player', lambda server: None),
            mock.patch.object(jp_accounts, '_copy_state_to_slot', lambda *a, **k: None),
            mock.patch.object(jp_accounts, '_clear_suspend_files', lambda *a, **k: None),
            mock.patch.object(jp_accounts, 'sync_active_to_slot', lambda server: {'active_id': 'slot1'}),
            mock.patch.object(jp_accounts, '_backup_current_save', lambda d: SimpleNamespace(name='backup1')),
            mock.patch('jp_equip_restore.restore', fake_restore),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        out = jp_accounts._handle_equip_restore(server, 'equip_restore', {'keys': ['slot1']})
        return json.loads(out), player

    def test_non_equipment_changes_during_scan_are_preserved(self):
        def mutate_live(live):
            live['currencies']['lapis'] = 150
            live['inventory']['items'][0]['count'] = 5
            live['missions']['m1'] = 1
            live['rank'] = 2

        def work_builder(snap):
            snap['equipment']['slot1'] = 'B'
            return snap

        result, player = self._run_restore(mutate_live, work_builder)
        self.assertTrue(result['ok'])
        self.assertEqual(player.data['equipment']['slot1'], 'B')
        self.assertEqual(player.data['currencies']['lapis'], 150)
        self.assertEqual(player.data['inventory']['items'][0]['count'], 5)
        self.assertEqual(player.data['missions']['m1'], 1)
        self.assertEqual(player.data['rank'], 2)

    def test_conflicting_equipment_change_rejects_and_leaves_save_untouched(self):
        def mutate_live(live):
            live['equipment']['slot1'] = 'C'
            live['currencies']['lapis'] = 175

        def work_builder(snap):
            snap['equipment']['slot1'] = 'B'
            return snap

        result, player = self._run_restore(mutate_live, work_builder)
        self.assertFalse(result['ok'])
        self.assertFalse(result['changed'])
        self.assertIn('복구하는 동안', result['message'])
        self.assertEqual(player.data['equipment']['slot1'], 'C')
        self.assertEqual(player.data['currencies']['lapis'], 175)
        self.assertFalse(player.dirty)

    def test_merge_helper_rejects_divergent_leaf(self):
        with self.assertRaises(jp_accounts._MergeConflict):
            jp_accounts._merge_restored(
                {'a': 2}, {'a': 1}, {'a': 3}
            )

    def test_merge_helper_does_not_mutate_snapshot(self):
        live = {'a': {'x': 0, 'y': [1, 2]}, 'b': 3}
        snapshot = {'a': {'x': 0, 'y': [1, 2]}, 'b': 2}
        work = {'a': {'x': 5, 'y': [1, 2]}, 'b': 2}
        digest = lambda value: hashlib.sha256(
            json.dumps(value, sort_keys=True).encode('utf-8')
        ).hexdigest()
        before = digest(snapshot)
        merged = jp_accounts._merge_restored(live, snapshot, work)
        self.assertEqual(digest(snapshot), before)
        self.assertEqual(merged['a']['x'], 5)
        self.assertEqual(merged['b'], 3)


class LoginBonusRollbackTests(unittest.TestCase):
    def test_rollback_preserves_data_identity_and_runtime_block_updates(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        state = Path(tmp.name) / 'campaign.json'
        data = {
            'jp_login_bonus': {'conn_seq': 0, 'week_day': 0, 'paid_day': '', 'sp_slots': []},
            'inventory': {'items': [{'item_type': 1, 'item_id': 2, 'count': 1}]},
        }
        player = _FakePlayer(data)
        player_data_id = id(player.data)
        server = SimpleNamespace(st=SimpleNamespace(STATE_FILE=str(state)))
        saved = []
        weekly_calls = []
        sp_calls = []
        spend_state = {'fail': True}

        def spend_item(kind, iid, count):
            if spend_state['fail']:
                # Simulate a mid-migration mutation followed by a failure.
                player.data['transient_marker'] = 1
                raise RuntimeError('simulated migration failure')
            return False

        player.spend_item = spend_item

        def credit(pl, rows, where):
            weekly_calls.append(where)
            return list(rows), {int(r.get('kind', 0)) for r in rows}, []

        def advance_sp(server_, pl, block, ymd, conn, pool):
            sp_calls.append((conn, id(pl.data)))
            block['sp_conn'] = conn
            block['sp_slots'] = [{'slot': 0, 'campaign': 7, 'day': 1}]
            return {20}, []

        patches = [
            mock.patch.object(jp_login_bonus, '_player', lambda: player),
            mock.patch.object(jp_login_bonus, '_dates', lambda epoch=None: ('2026-12-28', '20261228')),
            mock.patch.object(jp_login_bonus, '_window_row', lambda ymd: {'row': 1}),
            mock.patch.object(jp_login_bonus, '_normalize_reward_row',
                              lambda row: {'kind': 23, 'id': 999, 'count': int(row.get('count', 0) or 0)}),
            mock.patch.object(jp_login_bonus, '_weekly',
                              lambda: {1: [{'kind': 20, 'id': 1, 'count': 1}]}),
            mock.patch.object(jp_login_bonus, '_credit', credit),
            mock.patch.object(jp_login_bonus, '_tiers', lambda: []),
            mock.patch.object(jp_login_bonus, '_sp_pool', lambda: {'campaigns': {}}),
            mock.patch.object(jp_login_bonus, '_advance_sp_slots', advance_sp),
            mock.patch.object(jp_login_bonus, '_count_connection', lambda pl, today: None),
            mock.patch.object(jp_login_bonus, '_save',
                              lambda server_, pl: saved.append((id(pl.data), pl))),
            mock.patch.object(jp_login_bonus, '_log', lambda server_, msg: None),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        out = jp_login_bonus._ensure_day(server, new_session=True, save=True)
        self.assertEqual(id(player.data), player_data_id)
        self.assertNotIn('transient_marker', player.data)
        block = player.data['jp_login_bonus']
        self.assertEqual(block['conn_seq'], 1)
        self.assertEqual(block['paid_day'], '2026-12-28')
        self.assertEqual(block['week_day'], 1)
        self.assertEqual(block['sp_conn'], 1)
        self.assertEqual(block['sp_slots'][0]['campaign'], 7)
        self.assertEqual(len(saved), 1)
        self.assertEqual(out['conn'], 1)
        self.assertEqual(len(weekly_calls), 1)

        # Second call on the same day must not re-grant the weekly reward.
        spend_state['fail'] = False
        jp_login_bonus._ensure_day(server, new_session=True, save=True)
        self.assertEqual(len(weekly_calls), 1)
        block = player.data['jp_login_bonus']
        self.assertEqual(block['week_day'], 1)
        self.assertEqual(block['conn_seq'], 2)
        self.assertEqual(len(saved), 2)


if __name__ == '__main__':
    unittest.main()
