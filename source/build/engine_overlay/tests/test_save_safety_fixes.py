from __future__ import annotations

import contextlib
import copy
import io
import hashlib
import json
import os
import sys
import types
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import jp_accounts  # noqa: E402
import jp_compat  # noqa: E402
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
            mock.patch.object(jp_accounts, '_reload_server_player', lambda server: True),
            mock.patch.object(jp_accounts, '_copy_state_to_slot', lambda *a, **k: None),
            mock.patch.object(jp_accounts, '_clear_suspend_files', lambda *a, **k: None),
            mock.patch.object(jp_accounts, 'sync_active_to_slot', lambda server, **k: {'active_id': 'slot1'}),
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



class SaveFailurePropagationTests(unittest.TestCase):
    def _idx(self):
        return {'active_id': 'slot1', 'accounts': [{'id': 'slot1', 'updated_at': 'OLD'}]}

    def test_sync_save_false_skips_slot_copy_and_index(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'campaign.json').write_text('MAIN', encoding='utf-8')
            slot_dir = root / 'accounts' / 'slot1'
            slot_dir.mkdir(parents=True)
            (slot_dir / 'campaign.json').write_text('SLOT', encoding='utf-8')
            player = _FakePlayer({'identity': {}})
            player.dirty = True
            player.save = lambda path, force=False: False
            server = SimpleNamespace(State=SimpleNamespace(player=player))
            idx = self._idx()
            with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                 mock.patch.object(jp_accounts, '_state_dir', lambda s: root), \
                 mock.patch.object(jp_accounts, '_copy_state_to_slot') as copy_mock, \
                 mock.patch.object(jp_accounts, '_save_index') as save_index_mock:
                jp_accounts.sync_active_to_slot(server)
            copy_mock.assert_not_called()
            save_index_mock.assert_not_called()
            self.assertEqual(idx['accounts'][0]['updated_at'], 'OLD')
            self.assertEqual((slot_dir / 'campaign.json').read_text(encoding='utf-8'), 'SLOT')

    def test_sync_save_exception_skips_slot_copy_and_index(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'campaign.json').write_text('MAIN', encoding='utf-8')
            player = _FakePlayer({'identity': {}})
            player.dirty = True

            def boom(path, force=False):
                raise OSError('injected')

            player.save = boom
            server = SimpleNamespace(State=SimpleNamespace(player=player))
            idx = self._idx()
            with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                 mock.patch.object(jp_accounts, '_state_dir', lambda s: root), \
                 mock.patch.object(jp_accounts, '_copy_state_to_slot') as copy_mock, \
                 mock.patch.object(jp_accounts, '_save_index') as save_index_mock:
                jp_accounts.sync_active_to_slot(server)
            copy_mock.assert_not_called()
            save_index_mock.assert_not_called()
            self.assertEqual(idx['accounts'][0]['updated_at'], 'OLD')

    def test_on_new_game_save_false_skips_slot_copy_and_index(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            player = _FakePlayer({'identity': {}})
            player.save = lambda path, force=False: False
            server = SimpleNamespace(
                st=SimpleNamespace(STATE_FILE=str(root / 'campaign.json')),
                State=SimpleNamespace(player=player, state_dirty=False),
            )
            idx = self._idx()
            with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                 mock.patch.object(jp_accounts, '_state_dir', lambda s: root), \
                 mock.patch.object(jp_accounts, '_copy_state_to_slot') as copy_mock, \
                 mock.patch.object(jp_accounts, '_save_index') as save_index_mock:
                jp_accounts.on_new_game_created(server)
            copy_mock.assert_not_called()
            save_index_mock.assert_not_called()
            self.assertEqual(idx['accounts'][0]['updated_at'], 'OLD')
            self.assertTrue(player.dirty)
            self.assertTrue(server.State.state_dirty)

    def test_reload_save_false_keeps_dirty_flags(self):
        with tempfile.TemporaryDirectory() as td:
            loaded = _FakePlayer({'identity': {}})
            loaded.dirty = True
            loaded.save = lambda path, force=False: False
            mod = types.ModuleType('player_state')

            class _PS:
                @staticmethod
                def load(*a, **k):
                    return loaded

            mod.PlayerState = _PS
            server = SimpleNamespace(
                st=SimpleNamespace(STATE_FILE=str(Path(td) / 'campaign.json'), STATE_SLOT=1),
                State=SimpleNamespace(player=None, state_dirty=False),
            )
            with mock.patch.dict(sys.modules, {'player_state': mod}), \
                 mock.patch.object(jp_accounts, '_grant_jp_startup_switches', lambda p: None):
                jp_accounts._reload_server_player(server)
            self.assertIs(server.State.player, loaded)
            self.assertTrue(loaded.dirty)
            self.assertTrue(server.State.state_dirty)

    def test_equip_restore_save_false_rolls_back_memory(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            disk_data = {
                'currencies': {'lapis': 100},
                'equipment': {'slot1': 'A'},
                'identity': {'user_id': '1'},
            }
            main_save = root / 'campaign.json'
            main_save.write_text(json.dumps(disk_data), encoding='utf-8')
            player = _FakePlayer(copy.deepcopy(disk_data))
            player.save = lambda path, force=False: False
            server = SimpleNamespace(
                STATE_LOCK=threading.RLock(),
                st=SimpleNamespace(STATE_FILE=str(main_save)),
                State=SimpleNamespace(player=player),
            )

            def fake_restore(snapshot, state_file='', selection=None):
                work = copy.deepcopy(snapshot)
                work['equipment']['slot1'] = 'B'
                return work, {'ok': True, 'changed': True}

            reload_mock = mock.Mock(name='reload')
            copy_mock = mock.Mock(name='copy')
            patches = [
                mock.patch.object(jp_accounts, '_equipment_fingerprint', lambda data: 'fp'),
                mock.patch.object(jp_accounts, '_state_dir', lambda s: root),
                mock.patch.object(jp_accounts, '_reload_server_player', reload_mock),
                mock.patch.object(jp_accounts, '_copy_state_to_slot', copy_mock),
                mock.patch.object(jp_accounts, '_clear_suspend_files', lambda *a, **k: None),
                mock.patch.object(jp_accounts, 'sync_active_to_slot', lambda s, **k: {'active_id': 'slot1'}),
                mock.patch.object(jp_accounts, '_backup_current_save',
                                  lambda d: SimpleNamespace(name='backup1')),
                mock.patch('jp_equip_restore.restore', fake_restore),
            ]
            for p in patches:
                p.start()
                self.addCleanup(p.stop)
            with self.assertRaises(OSError):
                jp_accounts._handle_equip_restore(server, 'equip_restore', {'keys': ['slot1']})
            self.assertEqual(player.data['equipment']['slot1'], 'A')
            copy_mock.assert_not_called()
            reload_mock.assert_not_called()

    def test_sync_none_return_with_dirty_is_not_failure(self):
        # Legacy test doubles return None from save(); only explicit False fails.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'campaign.json').write_text('MAIN', encoding='utf-8')
            player = _FakePlayer({'identity': {}})
            player.dirty = True
            player.save = lambda path, force=False: None
            server = SimpleNamespace(State=SimpleNamespace(player=player, state_dirty=False))
            idx = self._idx()
            with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                 mock.patch.object(jp_accounts, '_state_dir', lambda s: root), \
                 mock.patch.object(jp_accounts, '_copy_state_to_slot', return_value=True) as copy_mock, \
                 mock.patch.object(jp_accounts, '_save_index'):
                jp_accounts.sync_active_to_slot(server)
            copy_mock.assert_called_once()

    def test_sync_false_live_sets_dirty_and_raise_mode(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'campaign.json').write_text('MAIN', encoding='utf-8')
            player = _FakePlayer({'identity': {}})
            player.dirty = True
            player.save = lambda path, force=False: False
            server = SimpleNamespace(State=SimpleNamespace(player=player, state_dirty=False))
            idx = self._idx()
            with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                 mock.patch.object(jp_accounts, '_state_dir', lambda s: root), \
                 mock.patch.object(jp_accounts, '_copy_state_to_slot') as copy_mock:
                jp_accounts.sync_active_to_slot(server)
            copy_mock.assert_not_called()
            self.assertTrue(player.dirty)
            self.assertTrue(server.State.state_dirty)
            with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                 mock.patch.object(jp_accounts, '_state_dir', lambda s: root), \
                 mock.patch.object(jp_accounts, '_copy_state_to_slot') as copy_mock2:
                with self.assertRaises(OSError):
                    jp_accounts.sync_active_to_slot(server, raise_on_save_error=True)
            copy_mock2.assert_not_called()

    def test_sync_false_ephemeral_is_not_failure_but_live_raises(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'campaign.json').write_text('MAIN', encoding='utf-8')
            # ephemeral/frozen: force=False False is policy (not persisted), not a failure.
            # Slot copy is also skipped (frozen non-persistence / split-brain prevention).
            for mode in ('ephemeral', 'frozen'):
                player = _FakePlayer({'identity': {}}, mode=mode)
                player.save = lambda path, force=False: False
                server = SimpleNamespace(State=SimpleNamespace(player=player, state_dirty=False))
                idx = self._idx()
                with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                     mock.patch.object(jp_accounts, '_state_dir', lambda s: root), \
                     mock.patch.object(jp_accounts, '_copy_state_to_slot', return_value=True) as copy_mock, \
                     mock.patch.object(jp_accounts, '_save_index') as save_index_mock:
                    result = jp_accounts.sync_active_to_slot(server, raise_on_save_error=True)
                self.assertIs(result, idx)
                copy_mock.assert_not_called()
                save_index_mock.assert_not_called()
                self.assertFalse(player.dirty)
                self.assertFalse(server.State.state_dirty)
            # live/None/unexpected (fail-closed): False remains a failure.
            for mode in ('live', None, 'unexpected', ''):
                player = _FakePlayer({'identity': {}}, mode=mode)
                player.save = lambda path, force=False: False
                server = SimpleNamespace(State=SimpleNamespace(player=player, state_dirty=False))
                idx = self._idx()
                with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                     mock.patch.object(jp_accounts, '_state_dir', lambda s: root), \
                     mock.patch.object(jp_accounts, '_copy_state_to_slot') as copy_mock, \
                     mock.patch.object(jp_accounts, '_save_index') as save_index_mock:
                    with self.assertRaises(OSError):
                        jp_accounts.sync_active_to_slot(server, raise_on_save_error=True)
                copy_mock.assert_not_called()
                save_index_mock.assert_not_called()
                self.assertTrue(player.dirty)
                self.assertTrue(server.State.state_dirty)

    def test_sync_exception_sets_dirty_and_raise_mode(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'campaign.json').write_text('MAIN', encoding='utf-8')
            player = _FakePlayer({'identity': {}})

            def boom(path, force=False):
                raise OSError('injected')

            player.save = boom
            server = SimpleNamespace(State=SimpleNamespace(player=player, state_dirty=False))
            idx = self._idx()
            with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                 mock.patch.object(jp_accounts, '_state_dir', lambda s: root), \
                 mock.patch.object(jp_accounts, '_copy_state_to_slot') as copy_mock:
                jp_accounts.sync_active_to_slot(server)
            copy_mock.assert_not_called()
            self.assertTrue(player.dirty)
            self.assertTrue(server.State.state_dirty)
            with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                 mock.patch.object(jp_accounts, '_state_dir', lambda s: root):
                with self.assertRaises(OSError):
                    jp_accounts.sync_active_to_slot(server, raise_on_save_error=True)

    def test_on_new_game_exception_single_warning_and_dirty(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            player = _FakePlayer({'identity': {}})

            def boom(path, force=False):
                raise OSError('injected')

            player.save = boom
            server = SimpleNamespace(
                st=SimpleNamespace(STATE_FILE=str(root / 'campaign.json')),
                State=SimpleNamespace(player=player, state_dirty=False),
            )
            idx = self._idx()
            out = io.StringIO()
            with mock.patch.object(jp_accounts, 'ensure_initialized', lambda s: idx), \
                 mock.patch.object(jp_accounts, '_state_dir', lambda s: root), \
                 mock.patch.object(jp_accounts, '_copy_state_to_slot') as copy_mock, \
                 mock.patch.object(jp_accounts, '_save_index') as save_index_mock, \
                 contextlib.redirect_stdout(out):
                jp_accounts.on_new_game_created(server)
            self.assertEqual(out.getvalue().count('WARNING'), 1)
            self.assertNotIn('returned False', out.getvalue())
            copy_mock.assert_not_called()
            save_index_mock.assert_not_called()
            self.assertTrue(player.dirty)
            self.assertTrue(server.State.state_dirty)

    def _reload_server(self, loaded, td):
        mod = types.ModuleType('player_state')

        class _PS:
            @staticmethod
            def load(*a, **k):
                return loaded

        mod.PlayerState = _PS
        return SimpleNamespace(
            st=SimpleNamespace(STATE_FILE=str(Path(td) / 'campaign.json'), STATE_SLOT=1),
            State=SimpleNamespace(player=None, state_dirty=False),
        ), mod

    def test_reload_exception_single_warning_and_dirty(self):
        with tempfile.TemporaryDirectory() as td:
            loaded = _FakePlayer({'identity': {}})

            def boom(path, force=False):
                raise OSError('injected')

            loaded.save = boom
            server, mod = self._reload_server(loaded, td)
            out = io.StringIO()
            with mock.patch.dict(sys.modules, {'player_state': mod}), \
                 mock.patch.object(jp_accounts, '_grant_jp_startup_switches', lambda p: None), \
                 contextlib.redirect_stdout(out):
                result = jp_accounts._reload_server_player(server)
            self.assertFalse(result)
            self.assertEqual(out.getvalue().count('WARNING'), 1)
            self.assertNotIn('returned False', out.getvalue())
            self.assertIs(server.State.player, loaded)
            self.assertTrue(loaded.dirty)
            self.assertTrue(server.State.state_dirty)

    def test_reload_false_single_warning_and_returns_false(self):
        with tempfile.TemporaryDirectory() as td:
            loaded = _FakePlayer({'identity': {}})
            loaded.save = lambda path, force=False: False
            server, mod = self._reload_server(loaded, td)
            out = io.StringIO()
            with mock.patch.dict(sys.modules, {'player_state': mod}), \
                 mock.patch.object(jp_accounts, '_grant_jp_startup_switches', lambda p: None), \
                 contextlib.redirect_stdout(out):
                result = jp_accounts._reload_server_player(server)
            self.assertFalse(result)
            self.assertEqual(out.getvalue().count('WARNING'), 1)
            self.assertIs(server.State.player, loaded)
            self.assertTrue(loaded.dirty)
            self.assertTrue(server.State.state_dirty)

    def test_reload_success_returns_true_and_clears_state_dirty(self):
        with tempfile.TemporaryDirectory() as td:
            loaded = _FakePlayer({'identity': {}})
            loaded.save = lambda path, force=False: True
            server, mod = self._reload_server(loaded, td)
            server.State.state_dirty = True
            with mock.patch.dict(sys.modules, {'player_state': mod}), \
                 mock.patch.object(jp_accounts, '_grant_jp_startup_switches', lambda p: None):
                result = jp_accounts._reload_server_player(server)
            self.assertTrue(result)
            self.assertIs(server.State.player, loaded)
            self.assertFalse(server.State.state_dirty)

    def _equip_server(self, root, player):
        main_save = root / 'campaign.json'
        return SimpleNamespace(
            STATE_LOCK=threading.RLock(),
            st=SimpleNamespace(STATE_FILE=str(main_save)),
            State=SimpleNamespace(player=player, state_dirty=False),
        )

    def test_equip_restore_leading_sync_failure_stops_before_backup(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            disk_data = {'equipment': {'slot1': 'A'}, 'identity': {'user_id': '1'}}
            (root / 'campaign.json').write_text(json.dumps(disk_data), encoding='utf-8')
            player = _FakePlayer(copy.deepcopy(disk_data))

            def fake_restore(snapshot, state_file='', selection=None):
                work = copy.deepcopy(snapshot)
                work['equipment']['slot1'] = 'B'
                return work, {'ok': True, 'changed': True}

            backup_mock = mock.Mock(name='backup')
            reload_mock = mock.Mock(name='reload', return_value=True)
            copy_mock = mock.Mock(name='copy')
            patches = [
                mock.patch.object(jp_accounts, '_equipment_fingerprint', lambda data: 'fp'),
                mock.patch.object(jp_accounts, '_state_dir', lambda s: root),
                mock.patch.object(jp_accounts, '_reload_server_player', reload_mock),
                mock.patch.object(jp_accounts, '_copy_state_to_slot', copy_mock),
                mock.patch.object(jp_accounts, '_clear_suspend_files', lambda *a, **k: None),
                mock.patch.object(jp_accounts, 'sync_active_to_slot',
                                  mock.Mock(side_effect=OSError('leading sync failed'))),
                mock.patch.object(jp_accounts, '_backup_current_save', backup_mock),
                mock.patch('jp_equip_restore.restore', fake_restore),
            ]
            for p in patches:
                p.start()
                self.addCleanup(p.stop)
            server = self._equip_server(root, player)
            with self.assertRaises(OSError):
                jp_accounts._handle_equip_restore(server, 'equip_restore', {'keys': ['slot1']})
            backup_mock.assert_not_called()
            reload_mock.assert_not_called()
            copy_mock.assert_not_called()
            self.assertEqual(player.data['equipment']['slot1'], 'A')
            self.assertFalse(player.dirty)

    def test_equip_restore_reload_false_skips_slot_copy(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            disk_data = {'equipment': {'slot1': 'A'}, 'identity': {'user_id': '1'}}
            (root / 'campaign.json').write_text(json.dumps(disk_data), encoding='utf-8')
            player = _FakePlayer(copy.deepcopy(disk_data))

            def fake_restore(snapshot, state_file='', selection=None):
                work = copy.deepcopy(snapshot)
                work['equipment']['slot1'] = 'B'
                return work, {'ok': True, 'changed': True}

            copy_mock = mock.Mock(name='copy')
            patches = [
                mock.patch.object(jp_accounts, '_equipment_fingerprint', lambda data: 'fp'),
                mock.patch.object(jp_accounts, '_state_dir', lambda s: root),
                mock.patch.object(jp_accounts, '_reload_server_player', mock.Mock(return_value=False)),
                mock.patch.object(jp_accounts, '_copy_state_to_slot', copy_mock),
                mock.patch.object(jp_accounts, '_clear_suspend_files', lambda *a, **k: None),
                mock.patch.object(jp_accounts, 'sync_active_to_slot',
                                  mock.Mock(return_value={'active_id': 'slot1'})),
                mock.patch.object(jp_accounts, '_backup_current_save',
                                  lambda d: SimpleNamespace(name='backup1')),
                mock.patch('jp_equip_restore.restore', fake_restore),
            ]
            for p in patches:
                p.start()
                self.addCleanup(p.stop)
            server = self._equip_server(root, player)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                jp_accounts._handle_equip_restore(server, 'equip_restore', {'keys': ['slot1']})
            copy_mock.assert_not_called()
            self.assertIn('WARNING', out.getvalue())

    def test_handle_action_equip_restore_save_false_returns_ok_false(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            disk_data = {'equipment': {'slot1': 'A'}, 'identity': {'user_id': '1'}}
            main_save = root / 'campaign.json'
            main_save.write_text(json.dumps(disk_data), encoding='utf-8')
            player = _FakePlayer(copy.deepcopy(disk_data))
            player.save = lambda path, force=False: False

            def fake_restore(snapshot, state_file='', selection=None):
                work = copy.deepcopy(snapshot)
                work['equipment']['slot1'] = 'B'
                return work, {'ok': True, 'changed': True}

            patches = [
                mock.patch.object(jp_accounts, '_equipment_fingerprint', lambda data: 'fp'),
                mock.patch.object(jp_accounts, '_state_dir', lambda s: root),
                mock.patch.object(jp_accounts, '_reload_server_player', mock.Mock(return_value=True)),
                mock.patch.object(jp_accounts, '_copy_state_to_slot', mock.Mock()),
                mock.patch.object(jp_accounts, '_clear_suspend_files', lambda *a, **k: None),
                mock.patch.object(jp_accounts, 'sync_active_to_slot',
                                  mock.Mock(return_value={'active_id': 'slot1'})),
                mock.patch.object(jp_accounts, '_backup_current_save',
                                  lambda d: SimpleNamespace(name='backup1')),
                mock.patch.object(jp_accounts, '_handle_sync_action', lambda s, op, pl: None),
                mock.patch('jp_equip_restore.restore', fake_restore),
            ]
            for p in patches:
                p.start()
                self.addCleanup(p.stop)
            server = self._equip_server(root, player)
            game = SimpleNamespace(server=server)
            raw = json.dumps({'op': 'equip_restore', 'keys': ['slot1']})
            result = json.loads(jp_accounts.handle_action(game, raw))
            self.assertFalse(result['ok'])
            self.assertIn('error', result)



class FastSaveFailureTests(unittest.TestCase):
    def _fresh_fake_player(self):
        class FakePS:
            def __init__(self):
                self.mode = 'live'
                self.dirty = True
                self.data = {'x': 1}

            def _persist_view(self, force=False):
                return {'x': 1}

            def save(self, path, force=False):
                return True

        mod = types.ModuleType('player_state')
        mod.PlayerState = FakePS
        mod._serialise = lambda view: view
        server = SimpleNamespace(STATE_LOCK=threading.RLock(), st=SimpleNamespace())
        with mock.patch.dict(sys.modules, {'player_state': mod}):
            jp_compat.install_fast_save_state(server)
        return FakePS()

    @unittest.skipUnless(hasattr(os, 'fsync') and hasattr(os, 'replace'), 'needs posix-style os calls')
    def test_fsync_and_replace_failures_preserve_disk_and_dirty(self):
        for failure in ('fsync', 'replace'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as td:
                player = self._fresh_fake_player()
                path = Path(td) / 'save.json'
                path.write_bytes(b'original')
                player.dirty = True
                with mock.patch.object(os, failure, side_effect=OSError('injected')):
                    self.assertFalse(player.save(str(path)))
                self.assertTrue(player.dirty)
                self.assertEqual(path.read_bytes(), b'original')
                self.assertFalse(Path(str(path) + '.tmp').exists())


class SafeSaveStateWrapperTests(unittest.TestCase):
    def test_wrapper_keeps_state_dirty_on_false_and_clears_on_success(self):
        player = _FakePlayer({'identity': {}})
        player.dirty = True
        results = [False, True]
        player.save = lambda path, force=False: results.pop(0)
        orig_calls = []

        def orig_save_state():
            orig_calls.append(1)

        st = SimpleNamespace(
            State=SimpleNamespace(player=player, state_dirty=True),
            STATE_FILE='state.json',
            STATE_PERSIST=True,
            save_state=orig_save_state,
        )
        server = SimpleNamespace(st=st, save_state=orig_save_state, STATE_LOCK=threading.RLock())
        mod = types.ModuleType('player_state')
        mod.PlayerState = object
        with mock.patch.dict(sys.modules, {'player_state': mod}):
            jp_compat.install_fast_save_state(server)
        wrapper = st.save_state
        self.assertIs(server.save_state, wrapper)
        self.assertFalse(wrapper())
        self.assertTrue(st.State.state_dirty)
        self.assertEqual(orig_calls, [])
        player.dirty = True
        self.assertTrue(wrapper())
        self.assertFalse(st.State.state_dirty)
        # STATE_PERSIST=False clears the flag without saving.
        st.STATE_PERSIST = False
        st.State.state_dirty = True
        self.assertTrue(wrapper())
        self.assertFalse(st.State.state_dirty)

    def _install_wrapper(self, player, orig_save_state=None):
        orig_calls = []

        def _orig():
            orig_calls.append(1)

        st = SimpleNamespace(
            State=SimpleNamespace(player=player, state_dirty=True),
            STATE_FILE='state.json',
            STATE_PERSIST=True,
            save_state=orig_save_state or _orig,
        )
        server = SimpleNamespace(st=st, save_state=st.save_state, STATE_LOCK=threading.RLock())
        mod = types.ModuleType('player_state')
        mod.PlayerState = object
        with mock.patch.dict(sys.modules, {'player_state': mod}):
            jp_compat.install_fast_save_state(server)
        return st, server, orig_calls

    def test_wrapper_exception_keeps_state_dirty_and_returns_false(self):
        player = _FakePlayer({'identity': {}})
        player.dirty = True

        def boom(path, force=False):
            raise OSError('injected')

        player.save = boom
        st, _server, _calls = self._install_wrapper(player)
        self.assertFalse(st.save_state())
        self.assertTrue(st.State.state_dirty)

    def test_wrapper_false_non_live_resets_state_dirty(self):
        player = _FakePlayer({'identity': {}}, mode='snapshot')
        player.dirty = True
        player.save = lambda path, force=False: False
        st, _server, _calls = self._install_wrapper(player)
        self.assertTrue(st.save_state())
        self.assertFalse(st.State.state_dirty)

    def test_wrapper_else_branch_calls_orig_save_state(self):
        player = _FakePlayer({'identity': {}})
        player.dirty = False
        player.save = mock.Mock(side_effect=AssertionError('save must not be called'))
        st, _server, orig_calls = self._install_wrapper(player)
        st.State.state_dirty = False
        self.assertTrue(st.save_state())
        self.assertEqual(orig_calls, [1])
        player.save.assert_not_called()
        self.assertFalse(st.State.state_dirty)

    def test_wrapper_install_is_idempotent(self):
        player = _FakePlayer({'identity': {}})
        player.dirty = True
        player.save = lambda path, force=False: True
        st, server, _calls = self._install_wrapper(player)
        first = st.save_state
        mod = types.ModuleType('player_state')
        mod.PlayerState = object
        with mock.patch.dict(sys.modules, {'player_state': mod}):
            jp_compat.install_fast_save_state(server)
        self.assertIs(st.save_state, first)
        self.assertIs(server.save_state, first)



class RaidCoinSaveFailureTests(unittest.TestCase):
    def _run_shop_entry(self, save_impl, state_file):
        player = _FakePlayer({'identity': {}, 'currencies': {}})
        player.dirty = False
        player.item_rows = lambda: []
        player.save = save_impl
        state_obj = SimpleNamespace(player=player, state_dirty=False)
        st = SimpleNamespace(State=state_obj, STATE_FILE=state_file)
        server = SimpleNamespace(st=st)

        sc = types.ModuleType('exvius_shop_catalogue')
        sc.START = ''
        sc.END = ''
        sc.parse = lambda text: {}
        sc.catalogue = lambda: ([], [], {})
        sc.entry = lambda spec, req: {}
        sc._pay = lambda *a, **k: None
        sc._rewards = lambda rows: None

        ffbe_state = types.ModuleType('ffbe_state')
        ffbe_state.State = state_obj
        ps_mod = types.ModuleType('player_state')
        jcr = types.ModuleType('jp_craft_recovery')
        jcr.recover_xenostone_counts = lambda *a, **k: None
        eas = types.ModuleType('exvius_actions_shops')

        class _Refused(Exception):
            pass

        eas.Refused = _Refused
        eas._rows = lambda *a, **k: []
        eas._table = lambda *a, **k: {}

        fake_mods = {
            'exvius_shop_catalogue': sc,
            'ffbe_state': ffbe_state,
            'player_state': ps_mod,
            'jp_craft_recovery': jcr,
            'exvius_actions_shops': eas,
        }
        req = {'hyKs6Sn9': [{'JV8AIH3n': '9'}]}
        with mock.patch.dict(sys.modules, fake_mods), \
             mock.patch.object(jp_compat, 'normalize_raid_coins', lambda p: 2):
            jp_compat.install_shop(server)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                sc.entry('spec', req)
        return player, state_obj, out.getvalue()

    def test_raid_save_false_keeps_dirty_flags(self):
        player, state_obj, logs = self._run_shop_entry(lambda path, force=False: False, 'state.json')
        self.assertTrue(player.dirty)
        self.assertTrue(state_obj.state_dirty)
        self.assertIn('WARNING raid coin conversion save failed (save returned False)', logs)

    def test_raid_save_exception_keeps_dirty_flags(self):
        def boom(path, force=False):
            raise OSError('injected')

        player, state_obj, logs = self._run_shop_entry(boom, 'state.json')
        self.assertTrue(player.dirty)
        self.assertTrue(state_obj.state_dirty)
        self.assertIn('WARNING raid coin conversion save failed', logs)
        self.assertIn('injected', logs)

    def test_raid_no_state_file_keeps_dirty_flags(self):
        calls = []

        def save_impl(path, force=False):
            calls.append(path)
            return True

        player, state_obj, logs = self._run_shop_entry(save_impl, None)
        self.assertEqual(calls, [])
        self.assertTrue(player.dirty)
        self.assertTrue(state_obj.state_dirty)
        self.assertIn('WARNING raid coin conversion save failed (no STATE_FILE)', logs)


if __name__ == '__main__':
    unittest.main()
