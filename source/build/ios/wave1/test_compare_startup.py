import importlib
import hashlib
import json
import os
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from analyze import Event
from compare_startup import ORDER, compare, compare_trace, launch_tag
import run_startup
import startup_receipts


def run_fixture(slot, arm):
    rows = []

    def emit(tag, a=0, b=0, c=0, req=0):
        seq = len(rows) + 1
        rows.append(Event(seq, seq * 1000, 1, req, tag, a, b, c))

    emit('boot', 270, 0, 2)
    emit('wave2')
    emit('trial', 123, slot, int(arm == 'B'))
    emit('trial_power')
    emit('trial_image', 42, 123456, 999)
    if arm == 'B':
        emit('fast_startup')
    emit('trial_window', 0, 0, 120)
    emit('installed', 25, 1)
    emit('manifest_end', 1)
    emit('revision', 25, 25)
    emit('current', 25, 14)
    emit('updater_ready')
    emit('startup_frame')
    for state in range(2, 6):
        emit('logo_begin', state)
        if arm == 'B':
            emit('logo_stop', state, 17000)
    if arm == 'B':
        emit('forward', 15_000_000, req=1)
    emit('trial_save', 999, 1, -3)
    emit('scan_result', 185)
    emit('scan_end', 88, 271174780, 123)
    emit('cow_missing_package')
    emit('py_ready')
    if arm == 'A':
        emit('forward', 15_000_000, req=1)
    emit('scan_result', 185, req=1)
    emit('scan_end', 88, 271174780, 456, req=1)
    emit('result', 200, 321, req=1)
    emit('response', 200, 321, req=1)
    emit('delivered', req=1)
    emit('stop', req=1)
    emit('title_update')
    emit('title_frame')
    emit('trial_title', 0, 0, 120)
    elapsed = 90_000_000 if slot <= 2 else (20_000_000 if arm == 'A' else 8_000_000)
    return [replace(e, us=e.us + (elapsed if e.tag in ('title_frame', 'trial_title') else 0))
            for e in rows]


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.runs = [run_fixture(i, arm) for i, arm in enumerate(ORDER, 1)]

    def test_balanced_pairs_without_warmups(self):
        self.assertEqual(ORDER, 'ABABBAABBAABBA')
        self.assertEqual(launch_tag(123, 3), '123-3-A')
        self.assertEqual(launch_tag(123, 4), '123-4-B')
        for tag in [(0, 1), (123, 15), (10**9, 5)]:
            with self.assertRaises(ValueError):
                launch_tag(*tag)
        output = compare(self.runs)
        self.assertEqual(len(output['paired_deltas_us']), 6)
        self.assertEqual(output['median_paired_delta_us'], 11_995_000)
        for arm in 'AB':
            self.assertLess(output['arms'][arm]['max'], 30_000_000)

    def test_never_mix_or_replace_launches(self):
        for runs in [[], self.runs[:2], self.runs[1:], self.runs[::-1],
                     self.runs[:-1] + self.runs[:1], self.runs + self.runs[-1:],
                     [[e for e in self.runs[0] if e.tag != 'trial']] + self.runs[1:]]:
            with self.assertRaises(ValueError):
                compare(runs)
        wrong = [replace(e, a=4321) if e.tag == 'trial_image' else e for e in self.runs[0]]
        with self.assertRaisesRegex(ValueError, 'warm-up'):
            compare([wrong] + self.runs[1:])

    def test_condition_changes_are_not_outliers(self):
        for tag, change in [
            ('trial', dict(a=124)), ('trial', dict(c=0)), ('boot', dict(b=1)),
            ('trial_power', dict(b=1)), ('trial_image', dict(a=11)), ('trial_save', dict(c=-7)),
            ('trial_window', dict(c=0)), ('trial_title', dict(c=60)), ('trial_title', dict(a=1)),
            ('trial_window', dict(us=109000)), ('installed', dict(c=1)), ('current', dict(a=26)),
            ('current', dict(b=15)), ('manifest_end', dict(a=0)), ('revision', dict(c=1)),
            ('scan_result', dict(c=1)), ('scan_end', dict(b=0)), ('logo_begin', dict(a=2)),
            ('logo_stop', dict(b=1000)), ('forward', dict(a=60_000_000)), ('stop', dict(us=300)),
            ('result', dict(c=1)), ('response', dict(a=500)), ('delivered', dict(req=2)),
        ]:
            with self.subTest(tag=tag, change=change), self.assertRaises(ValueError):
                run = [replace(e, **change) if e.tag == tag else e for e in self.runs[3]]
                compare(self.runs[:3] + [run] + self.runs[4:])
        with self.assertRaisesRegex(ValueError, 'response length'):
            last = [replace(e, b=322) if e.tag in ('result', 'response') else e for e in self.runs[-1]]
            compare(self.runs[:-1] + [last])

    def test_no_touches_background_updates_or_missing_evidence(self):
        for tag in ['trial_input', 'trial_changed', 'trial_save_error', 'trial_display_error', 'title_touch',
                    'download_begin', 'login_exit', 'footer']:
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                compare(self.runs[:-1] + [self.runs[-1] + [Event(88, 999, 1, 0, tag, 0, 0, 0)]])
        for tag in ['trial_window', 'trial_title', 'startup_frame', 'delivered', 'title_frame',
                    'logo_stop', 'trial_save', 'wave2', 'fast_startup']:
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                compare(self.runs[:3] + [[e for e in self.runs[3] if e.tag != tag]] + self.runs[4:])

    def test_save_fingerprint_is_read_only_and_batch_local(self):
        marks = []
        native = SimpleNamespace(_wave1=lambda *args: marks.append(args))
        with patch.dict(sys.modules, {'_exv_cc': native}), patch.dict(os.environ), tempfile.TemporaryDirectory() as tmp:
            probe = importlib.import_module('_ios_wave1')
            target = Path(tmp) / 'example'
            target.write_bytes(b'example')
            os.environ.pop('EXVKR_W1_TRIAL', None)
            probe.startup_state(target)
            self.assertEqual(marks, [])
            for trial in ('123-1-A', '123-2-B', '456-1-A'):
                os.environ['EXVKR_W1_TRIAL'] = trial
                probe.startup_state(target)
            self.assertEqual(marks[0], marks[1])
            self.assertNotEqual(marks[1], marks[2])
            self.assertEqual(marks[0][:2], ('trial_save', 7))
            self.assertEqual(target.read_bytes(), b'example')
            target.write_bytes(b'changed')
            probe.startup_state(target)
            self.assertNotEqual(marks[-1], marks[-2])
            probe.startup_state(Path(tmp) / 'missing')
            self.assertEqual(marks[-1][0], 'trial_save_error')


class DeviceFixture:
    def __init__(self, failure=None):
        self.now = 1000.0
        self.failure = failure
        self.rows = ['old launch']
        self.stops = []
        self.active = None
        self.starts = []

    def monotonic(self):
        return self.now

    def sleep(self, delta):
        self.now += delta

    def installation(self):
        return 'app'

    def idle(self, installation):
        if self.active or self.failure == 'busy':
            raise RuntimeError('already active')

    def snapshot(self):
        return self.rows[:]

    def launch(self, tag):
        _, slot, arm = tag.split('-')
        slot = int(slot)
        self.starts.append(self.now)
        self.active = 70 + slot
        stamp = int(self.now * 1e6)
        pid = self.active
        group = run_fixture(slot, arm)
        if slot == 6:
            if self.failure == 'foreign':
                pid += 2
            elif self.failure == 'cadence':
                stamp += 3_000_000
            elif self.failure == 'touch':
                group.append(Event(len(group) + 1, 99_000_000, 1, 0, 'title_touch', 0, 0, 0))
        for e in group:
            self.rows.append('\t'.join(map(str, ('W1', f'{stamp}-{pid}', e.seq, e.us, e.tid, e.req,
                                                  e.tag, e.a, e.b, e.c))))
        return self.active

    def stop(self, pid, installation):
        if self.active != pid or self.installation() != installation:
            raise AssertionError('attempt to close a different process')
        self.stops.append(pid)
        self.active = None


class RunnerTest(unittest.TestCase):
    @patch('builtins.print')
    def test_collect_matches_one_relative_timeline_and_discards_payloads(self, _):
        phone = DeviceFixture()
        listing = []
        private = 'fixture-private-body'

        def add_batch(day):
            for i in range(14):
                start = datetime(2026, 12, day) + timedelta(seconds=i * 40)
                listing.append({'name': start.strftime('%Y%m%dT%H%M%S_0001.json')})

        def ctl(verb, *args):
            if verb == 'info files':
                return {'files': listing}
            self.assertEqual(verb, 'copy from')
            dest = Path(args[args.index('--destination') + 1])
            log = {'header': {'ytHoz4E2': '123', 'z5hB3P01': '01234567', '9K0Pzcpd': '1234'},
                   'reply': {'flags': {'OMIT_HEADER': False}, 'envelope_keys': ['TEAYk6R1'],
                             'len': 321, 'body_plain_len': 222},
                   'body_len': 140, 'plaintext': private}
            dest.write_text(json.dumps(log), encoding='utf-8')

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'trace.tsv'
            run_startup.run(phone, path, 123, clock=phone)
            reader = SimpleNamespace(ctl=ctl)
            add_batch(26)
            evidence = startup_receipts.collect(reader, path)
            self.assertNotIn(private, json.dumps(evidence))
            self.assertEqual(evidence['records'][-1]['second'], 520)
            report = compare_trace(path.read_text().splitlines(), receipts=evidence)
            self.assertEqual(len(report['paired_deltas_us']), 6)
            add_batch(27)
            with self.assertRaisesRegex(ValueError, 'unique'):
                startup_receipts.collect(reader, path)

    def test_aggregate_only_after_matching_all_echoed_fields(self):
        rows, records = [], []
        for i, arm in enumerate(ORDER, 1):
            ms = '1234' if arm == 'A' else '123'
            n = 317 + len(ms)
            for e in run_fixture(i, arm):
                b = n if e.tag in ('result', 'response') else e.b
                rows.append('\t'.join(map(str, ('W1', f'{i * 40000000}-{i}', e.seq, e.us, e.tid, e.req,
                                               e.tag, e.a, b, e.c))))
            records.append(startup_receipts.lengths({
                'header': {'ytHoz4E2': ms, 'z5hB3P01': 'request', '9K0Pzcpd': 'app'},
                'reply': {'flags': {'OMIT_HEADER': False}, 'envelope_keys': ['TEAYk6R1'],
                          'len': n, 'body_plain_len': 250},
                'body_len': len(ms) + 123,
            }, i, i * 40))
        with self.assertRaisesRegex(ValueError, 'response length'):
            compare_trace(rows)
        digest = hashlib.sha256(('\n'.join(rows) + '\n').encode()).hexdigest()
        data = {'trace_sha256': digest, 'records': records}
        report = compare_trace(rows, receipts=data)
        self.assertEqual(report['response_check'], 'echoed_milliseconds_verified')
        self.assertEqual(len(report['paired_deltas_us']), 6)
        with self.assertRaisesRegex(ValueError, '14 launches'):
            compare_trace(rows[:len(run_fixture(1, 'A'))], receipts=data)
        self.assertNotIn('ytHoz4E2', json.dumps(records))
        for key, value in [('second', 0), ('slot', 1), ('echoed_ms', False), ('body_chars', 251),
                           ('reply_bytes', 123), ('request_bytes', 1), ('ms_json_bytes', 7),
                           ('version_bytes', 2), ('request_id_bytes', 3)]:
            altered = [*records[:-1], {**records[-1], key: value}]
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare_trace(rows, receipts={**data, 'records': altered})
        for altered in [{'trace_sha256': 'different'}, {'records': records[:-1]}]:
            with self.assertRaises(ValueError):
                compare_trace(rows, receipts={**data, **altered})

    @patch('builtins.print')
    def test_predeclared_sizes_produce_no_unverified_report(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            phone = DeviceFixture()
            out = Path(tmp) / 'test.tsv'
            self.assertIsNone(run_startup.run(phone, out, 123, clock=phone, envelope_sizes={'A': 321, 'B': 321}))
            phone = DeviceFixture()
            with self.assertRaisesRegex(RuntimeError, 'envelope size'):
                run_startup.run(phone, out.with_suffix('.bad'), 123, clock=phone, envelope_sizes={'A': 321, 'B': 320})
            self.assertEqual(phone.stops, [71])

    def test_idle_requires_an_active_display_even_without_a_passcode(self):
        target = object.__new__(run_startup.Device)
        with patch.object(target, 'installation', return_value='app'), patch.object(target, 'pids', return_value=set()):
            for state in ('off', None, 'activeOn'):
                with patch.object(target, 'ctl', side_effect=[{'passcodeRequired': False}, {'backlightState': state}]):
                    if state == 'activeOn':
                        target.idle('app')
                    else:
                        with self.assertRaisesRegex(RuntimeError, 'inactive display'):
                            target.idle('app')

    @patch('run_startup.subprocess.run')
    def test_trace_uses_the_selected_devices_hardware_id(self, command):
        core = '00000000-1111-2222-3333-444444444444'
        hardware = '00000000-1234567890ABCDEF'
        device = {'identifier': core, 'hardwareProperties': {'udid': hardware}}
        other = {'identifier': 'other', 'hardwareProperties': {'udid': '0' * 40}}

        def inventory(*items):
            return SimpleNamespace(returncode=0, stdout=json.dumps({'result': {'devices': items}}).encode())

        for invalid in [inventory(other), inventory(device, device), inventory({'identifier': core})]:
            command.return_value = invalid
            with self.assertRaises(RuntimeError):
                run_startup.Device(core)
        command.return_value = inventory(other, device)
        target = run_startup.Device(core)
        command.return_value = SimpleNamespace(returncode=0, stdout=b'W1\t1-1\t1\t1\t1\t0\tboot\t270\t0\t2\n')
        self.assertEqual(len(target.snapshot()), 1)
        self.assertEqual(command.call_args.args[0][3], hardware)
        command.return_value = SimpleNamespace(returncode=0, stdout=b'{"result": {}}')
        target.ctl('info lockState')
        cmd = command.call_args.args[0]
        self.assertEqual(cmd[cmd.index('--device') + 1], core)

    @patch('builtins.print')
    def test_controlled_schedule_and_replay(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'batch.tsv'
            device = DeviceFixture()
            report = run_startup.run(device, path, 123, clock=device)
            self.assertEqual(device.stops, list(range(71, 85)))
            self.assertEqual(device.starts, [1000 + i * 40 for i in range(14)])
            self.assertEqual(report, compare(run_startup.parse(path.read_text().splitlines())))
            off_schedule = path.read_text().replace('1520000000-84', '1523000000-84')
            with self.assertRaisesRegex(ValueError, 'interval'):
                compare_trace(off_schedule.splitlines())
            with self.assertRaises(FileExistsError):
                run_startup.run(device, path, 124, clock=device)
            self.assertEqual(len(device.starts), 14)

    @patch('builtins.print')
    def test_no_close_after_input_or_pid_change(self, _):
        for failure in ('foreign', 'touch', 'busy', 'cadence'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                device = DeviceFixture(failure)
                path = Path(tmp) / 'batch.tsv'
                with self.assertRaises((RuntimeError, ValueError)):
                    run_startup.run(device, path, 123, clock=device)
                if failure == 'busy':
                    self.assertEqual(device.starts, [])
                else:
                    self.assertEqual(device.stops, list(range(71, 76)))
                    self.assertEqual(device.active, 76)
                    self.assertEqual(len(run_startup.parse(path.read_text().splitlines())), 6)
