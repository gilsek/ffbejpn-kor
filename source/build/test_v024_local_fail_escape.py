import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

OVL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'engine_overlay')
if OVL not in sys.path:
    sys.path.insert(0, OVL)

import jp_accounts
import jp_crash_report


class _St:
    def __init__(self, f):
        self.STATE_FILE = str(f)


class _Server:
    def __init__(self, d):
        self.STATE_LOCK = threading.RLock()
        self.st = _St(Path(d) / 'a' / 'b' / 'state.json')


class _Game:
    def __init__(self, d):
        self.server = _Server(d)


class LocalFailEscape(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.game = _Game(self.root)
        self.sd = self.root / 'a' / 'b'
        self.sd.mkdir(parents=True)
        self.set_active('acc_1')

    def set_active(self, slot):
        idx = self.sd / 'accounts' / 'index.json'
        idx.parent.mkdir(parents=True, exist_ok=True)
        idx.write_text(json.dumps({'active_id': slot}), encoding='utf-8')

    def resume(self, on=True):
        f = self.root / 'a' / 'SuspendFieldMission'
        if on:
            f.write_text('x', encoding='utf-8')
        elif f.exists():
            f.unlink()
        return f

    def pending(self):
        return json.loads((self.sd / jp_accounts.LOCAL_FAIL_PENDING_FILE).read_text(encoding='utf-8')) \
            if (self.sd / jp_accounts.LOCAL_FAIL_PENDING_FILE).exists() else {}

    def fail(self, now, subkind=''):
        return jp_accounts._note_local_fail(self.game.server, now, subkind)

    def send(self, notice, subkind='notice_retry'):
        return json.loads(jp_accounts.handle_action(self.game, json.dumps(
            {'op': 'report_local_error', 'subkind': subkind, 'target': 'x', 'notice': notice})))

    def test_single_failure_keeps(self):
        f = self.resume()
        self.assertFalse(self.fail(1000))
        self.assertTrue(f.exists())
        self.assertEqual(self.pending(), {})

    def test_two_failures_schedule_without_immediate_clear(self):
        f = self.resume()
        self.fail(1000)
        self.assertTrue(self.fail(1100))
        self.assertTrue(f.exists())
        self.assertEqual(list(self.pending()), ['acc_1'])
        self.assertFalse(self.fail(1200))

    def test_next_boot_clears_and_removes_marker(self):
        f = self.resume()
        self.fail(1000)
        self.fail(1100)
        fresh = _Game(self.root)
        self.assertEqual(jp_accounts.apply_pending_resume_clear(fresh.server, now=1150), 1)
        self.assertFalse(f.exists())
        self.assertFalse((self.sd / jp_accounts.LOCAL_FAIL_PENDING_FILE).exists())
        self.assertIsNone(jp_accounts.apply_pending_resume_clear(fresh.server, now=1150))

    def test_marker_format_matches_native_readers(self):
        self.resume()
        self.fail(1000)
        self.fail(1100)
        data = json.loads((self.sd / jp_accounts.LOCAL_FAIL_PENDING_FILE).read_bytes().decode('utf-8'))
        self.assertEqual(list(data), ['acc_1'])
        self.assertIsInstance(data['acc_1'], (int, float))
        self.assertEqual(set(jp_accounts.SUSPEND_FILES), {
            'SuspendFieldMission', 'SuspendFieldMissionBattle', 'SuspendFieldMissionBattleReady',
            'SuspendWaveMission', 'SuspendWaveMissionReady', 'SuspendColosseum', 'SuspendTown', 'MissionRepeat'})

    def test_boot_without_marker_keeps_resume(self):
        f = self.resume()
        self.assertIsNone(jp_accounts.apply_pending_resume_clear(self.game.server, now=1150))
        self.assertTrue(f.exists())

    def test_pending_applies_only_to_its_account(self):
        f = self.resume()
        self.fail(1000)
        self.fail(1100)
        self.set_active('acc_2')
        self.assertIsNone(jp_accounts.apply_pending_resume_clear(self.game.server, now=1150))
        self.assertTrue(f.exists())
        self.assertEqual(list(self.pending()), ['acc_1'])
        self.set_active('acc_1')
        self.assertEqual(jp_accounts.apply_pending_resume_clear(self.game.server, now=1150), 1)

    def test_no_resume_state_not_counted(self):
        self.assertFalse(self.fail(1000))
        self.assertFalse(self.fail(1100))
        self.assertFalse((self.sd / jp_accounts.LOCAL_FAIL_FILE).exists())
        self.assertEqual(self.pending(), {})

    def test_playing_map_event_counts_as_resume(self):
        prefs = self.root / 'shared_prefs'
        prefs.mkdir()
        (prefs / 'gamedata.xml').write_text(
            '<map><string name="keyplaying_map_event">123</string></map>', encoding='utf-8')
        self.fail(1000)
        self.assertTrue(self.fail(1100))

    def test_empty_playing_map_event_not_resume(self):
        prefs = self.root / 'shared_prefs'
        prefs.mkdir()
        (prefs / 'gamedata.xml').write_text(
            '<map><string name="keyplaying_map_event"></string></map>', encoding='utf-8')
        self.assertFalse(self.fail(1000))
        self.assertFalse(self.fail(1100))

    def test_subkinds_counted_separately(self):
        self.resume()
        self.fail(1000, 'a')
        self.assertFalse(self.fail(1100, 'b'))
        self.assertTrue(self.fail(1200, 'a'))

    def test_window_expiry_resets(self):
        self.resume()
        self.fail(1000)
        self.assertFalse(self.fail(1000 + 601))
        self.assertEqual(self.pending(), {})

    def test_accounts_separate(self):
        self.resume()
        self.fail(1000)
        self.set_active('acc_2')
        self.assertFalse(self.fail(1010))
        self.assertEqual(self.pending(), {})

    def test_persists_across_restart(self):
        self.resume()
        self.fail(1000)
        fresh = _Game(self.root)
        self.assertTrue(jp_accounts._note_local_fail(fresh.server, 1050))

    def test_handle_action_triggers_on_3997_only(self):
        self.resume()
        with mock.patch.object(jp_crash_report, 'report_local_load_error') as r:
            self.send(-3993)
            self.send(-3993)
            self.assertEqual(self.pending(), {})
            self.send(-3997)
            self.send(-3997)
            self.assertIn('auto_clear=scheduled', r.call_args.kwargs['extra_frames'])
            self.assertEqual(list(self.pending()), ['acc_1'])
            self.assertTrue(self.send(-3997)['ok'])

    def test_frame_kept_when_counter_write_fails(self):
        self.resume()
        real = jp_accounts._atomic_write_text

        def flaky(path, text):
            if Path(path).name == jp_accounts.LOCAL_FAIL_FILE:
                raise OSError('disk')
            return real(path, text)
        with mock.patch.object(jp_accounts, '_atomic_write_text', side_effect=flaky), \
                mock.patch.object(jp_crash_report, 'report_local_load_error') as r:
            self.send(-3997)
            self.send(-3997)
            self.assertIn('auto_clear=scheduled', r.call_args.kwargs['extra_frames'])
            self.assertEqual(list(self.pending()), ['acc_1'])

    def test_exception_does_not_break_game(self):
        self.resume()
        with mock.patch.object(jp_accounts, '_note_local_fail', side_effect=OSError('x')), \
                mock.patch.object(jp_crash_report, 'report_local_load_error') as r:
            for _ in range(2):
                self.assertTrue(self.send(-3997)['ok'])
            self.assertEqual(r.call_count, 2)
            self.assertNotIn('auto_clear=scheduled', r.call_args.kwargs['extra_frames'])

    def test_corrupt_files(self):
        self.resume()
        (self.sd / jp_accounts.LOCAL_FAIL_FILE).write_text('{{', encoding='utf-8')
        (self.sd / jp_accounts.LOCAL_FAIL_PENDING_FILE).write_text('[', encoding='utf-8')
        self.assertFalse(self.fail(1000))
        self.assertIsNone(jp_accounts.apply_pending_resume_clear(self.game.server, now=1150))

    def test_manual_clear_removes_now_and_schedules(self):
        f = self.resume()
        res = json.loads(jp_accounts.handle_action(self.game, json.dumps({'op': 'clear_suspend'})))
        self.assertTrue(res['ok'])
        self.assertTrue(res['pending'])
        self.assertFalse(f.exists())
        self.assertEqual(list(self.pending()), ['acc_1'])
        f = self.resume()
        self.assertEqual(jp_accounts.apply_pending_resume_clear(self.game.server), 1)
        self.assertFalse(f.exists())

    def test_expired_marker_removed_without_clear(self):
        f = self.resume()
        self.fail(1000)
        self.fail(1100)
        self.assertIsNone(jp_accounts.apply_pending_resume_clear(self.game.server, now=1100 + 1801))
        self.assertTrue(f.exists())
        self.assertEqual(self.pending(), {})

    def test_marker_within_ttl_clears(self):
        f = self.resume()
        self.fail(1000)
        self.fail(1100)
        self.assertEqual(jp_accounts.apply_pending_resume_clear(self.game.server, now=1100 + 1800), 1)
        self.assertFalse(f.exists())

    def test_marker_without_timestamp_removed_without_clear(self):
        f = self.resume()
        (self.sd / jp_accounts.LOCAL_FAIL_PENDING_FILE).write_text(json.dumps({'acc_1': 'x'}), encoding='utf-8')
        self.assertIsNone(jp_accounts.apply_pending_resume_clear(self.game.server))
        self.assertTrue(f.exists())
        self.assertEqual(self.pending(), {})

    def test_mission_start_drops_marker(self):
        self.resume()
        self.fail(1000)
        self.fail(1100)
        self.set_active('acc_2')
        jp_accounts._schedule_resume_clear(self.sd, 'acc_2', 1100)
        jp_accounts.clear_pending_for_active(self.sd)
        self.assertEqual(list(self.pending()), ['acc_1'])
        self.set_active('acc_1')
        jp_accounts.clear_pending_for_active(self.sd)
        self.assertEqual(self.pending(), {})

    def test_mission_start_wrapper_drops_marker(self):
        import types
        import jp_mission
        self.resume()
        self.fail(1000)
        self.fail(1100)
        calls = []
        handlers = {rid: (lambda spec, req: calls.append(1) or spec) for rid in ('BSq28mwY', '29JRaDbd')}
        for rid in jp_mission.CONTINUE_IDS:
            handlers[rid] = lambda spec, req: spec
        actions = types.SimpleNamespace(_all_handlers=lambda: handlers, HANDLERS=handlers)
        battle = types.SimpleNamespace(CONDITION_CHECKS={'38': lambda c, p: True}, mission_result_from=lambda p=None: p)
        with mock.patch.dict(sys.modules, {'exvius_actions': actions, 'ffbe_battle': battle}), \
                mock.patch.object(jp_mission, '_installed', False), mock.patch.object(jp_mission, '_save'), \
                mock.patch.object(jp_mission, '_load'), mock.patch.object(jp_mission, '_path', None):
            jp_mission.install(str(self.sd / 'state.json'))
            handlers['BSq28mwY']({}, {})
        self.assertEqual(calls, [1])
        self.assertEqual(self.pending(), {})

    def test_mission_start_wrapper_keeps_marker_on_rejected_start(self):
        import types
        import jp_mission
        import jp_survival
        self.resume()
        self.fail(1000)
        self.fail(1100)
        handlers = {rid: (lambda spec, req: spec) for rid in ('BSq28mwY', '29JRaDbd')}
        for rid in jp_mission.CONTINUE_IDS:
            handlers[rid] = lambda spec, req: spec
        actions = types.SimpleNamespace(_all_handlers=lambda: handlers, HANDLERS=handlers)
        battle = types.SimpleNamespace(CONDITION_CHECKS={'38': lambda c, p: True}, mission_result_from=lambda p=None: p)
        with mock.patch.dict(sys.modules, {'exvius_actions': actions, 'ffbe_battle': battle}), \
                mock.patch.object(jp_mission, '_installed', False), mock.patch.object(jp_mission, '_save'), \
                mock.patch.object(jp_mission, '_load'), mock.patch.object(jp_mission, '_path', None):
            jp_mission.install(str(self.sd / 'state.json'), self.game.server.STATE_LOCK)
            with mock.patch.object(jp_survival, '_locked_start_mission', return_value=True):
                handlers['BSq28mwY']({}, {})
            self.assertEqual(list(self.pending()), ['acc_1'])
            with mock.patch.object(jp_survival, '_locked_start_mission', return_value=False):
                handlers['BSq28mwY']({}, {})
            self.assertEqual(self.pending(), {})

    def test_http_subkind(self):
        self.assertEqual(jp_crash_report._http_subkind(404, 'jnw49dUq'), 'missing_battle')
        self.assertEqual(jp_crash_report._http_subkind(404, 'Sl8UgmP4'), 'http_404')
        self.assertEqual(jp_crash_report._http_subkind(500, 'jnw49dUq'), 'http_500')
        self.assertEqual(jp_crash_report._http_subkind(404, None), 'http_404')


if __name__ == '__main__':
    unittest.main()
