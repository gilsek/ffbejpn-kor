"""Admit only a complete, pre-ordered, no-input iPhone 268 startup batch."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

from analyze import parse


ORDER = 'AB' + 'ABBA' * 3  # Warm each arm once, then balance the order of six pairs.
WARMUPS = 2
INTERVAL = 40


def verify_interval(previous, current):
    if previous is not None and abs(current - previous - INTERVAL * 1_000_000) > 2_000_000:
        raise ValueError('device launch interval changed')


def compare_trace(lines, *, receipts=None):
    """Enforce the on-device monotonic launch cadence again during offline replay."""
    rows = list(lines)
    sessions = parse(rows)
    if not sessions or not any(e.tag == 'trial' for e in sessions[0]):
        raise ValueError('uncontrolled launch: no trial marker')
    last_id = previous = None
    starts = []
    for row in rows:
        session_id = row.split('\t', 2)[1]
        if session_id != last_id:
            current = int(session_id.split('-')[0])
            verify_interval(previous, current)
            starts.append(current)
            last_id, previous = session_id, current
    if receipts is None:
        return compare(sessions)
    # Keep the original total-size rule unless every request has independent,
    # trace-bound evidence of the milliseconds field echoed by capture_server.
    digest = hashlib.sha256(('\n'.join(row.rstrip('\r\n') for row in rows) + '\n').encode()).hexdigest()
    if len(starts) != len(ORDER):
        raise ValueError(f'expected exactly {len(ORDER)} launches, found {len(starts)}')
    if not isinstance(receipts, dict) or receipts.get('trace_sha256') != digest:
        raise ValueError('request evidence does not match the exact trace')
    records = receipts.get('records', [])
    if not isinstance(records, list) or len(records) != len(ORDER):
        raise ValueError('missing per-launch request evidence')
    offsets = []
    for i, (start, group, record) in enumerate(zip(starts, sessions, records), 1):
        response = [e for e in group if e.tag == 'response' and e.req == 1]
        if (not isinstance(record, dict) or record.get('slot') != i or len(response) != 1
                or type(record.get('second')) is not int):
            raise ValueError(f'run {i}: missing response or unpaired record')
        offsets.append(record['second'] * 1_000_000 - start - response[0].us)
    # The request file name has whole seconds, the trace a monotonic microsecond clock.
    if max(offsets) - min(offsets) > 1_100_000:
        raise ValueError('request log and launch timestamps disagree')
    return _compare(sessions, records)


def launch_tag(batch, slot):
    if not (1 <= batch <= 999_999_999 and 1 <= slot <= len(ORDER)):
        raise ValueError('invalid batch or slot')
    return f'{batch}-{slot}-{ORDER[slot - 1]}'


def inspect_run(events, batch, slot):
    """Return only the endpoint and condition key. Never infer an arm from speed."""
    def require(ok, why):
        if not ok:
            raise ValueError(f'run {slot}: {why}')

    def all_of(tag):
        return [e for e in events if e.tag == tag]

    def one(tag):
        rows = all_of(tag)
        require(len(rows) == 1, f'expected one {tag}')
        return rows[0]

    def values(tag):
        e = one(tag)
        return e.a, e.b, e.c

    fast = ORDER[slot - 1] == 'B'
    require(values('trial') == (batch, slot, int(fast)), 'wrong batch, order or arm')
    require(values('boot') == (270, 0, 2), 'build, thermal state or probe changed')
    one('wave2')
    require(not all_of('wave3'), 'unexpected Wave 3 master scan')
    require(len(all_of('fast_startup')) == int(fast), 'logo switch mismatch')
    require(values('trial_power') == (0, 0, 0), 'thermal state or low power mode')
    screen = values('trial_window')
    require(screen[:2] == (0, 0) and screen[2] > 0 and values('trial_title') == screen,
            'inactive screen, thermal state, low power or refresh rate changed')
    image, save = values('trial_image'), values('trial_save')
    require(all(n > 0 for n in image) and save[0] > 0, 'missing app or save identity')
    forbidden = {'trial_changed', 'trial_input', 'trial_save_error', 'trial_display_error', 'title_touch', 'menu_touch',
                 'prompt', 'answer', 'download_begin', 'extract_begin', 'update_finish',
                 'login_exit', 'footer', 'home_check', 'cow_rows', 'cow_stamp_written'}
    require(not any(e.tag in forbidden or e.req > 1 for e in events),
            'interruption, touch, update, unexpected game work or login')
    require(values('installed') == (25, 1, 0) and values('revision') == (25, 25, 0)
            and values('current') == (25, 14, 0) and one('manifest_end').a == 1,
            'data or update check changed')
    one('updater_ready')
    one('cow_missing_package')
    for tag, expected in [('scan_result', (185, 0, 0)), ('scan_end', (88, 271174780))]:
        rows = all_of(tag)
        require([e.req for e in rows] == [0, 1] and
                all((e.a, e.b, e.c)[:len(expected)] == expected for e in rows),
                'file scan or cache state changed')

    stages = all_of('logo_begin')
    stops = all_of('logo_stop')
    require([e.a for e in stages] == [2, 3, 4, 5], 'unexpected startup states')
    require([e.a for e in stops] == ([2, 3, 4, 5] if fast else []), 'wrong logo actions')
    timeline = [one(t) for t in ('boot', 'trial', 'trial_window', 'startup_frame')]
    for i, stage in enumerate(stages):
        timeline.append(stage)
        if fast:
            require(stops[i].b >= 16000, 'action stopped too early')
            timeline.append(stops[i])
    forward, result, response, delivered = (one(k) for k in ('forward', 'result', 'response', 'delivered'))
    require(all(e.req == 1 for e in (forward, result, response, delivered))
            and forward.a == 15_000_000 and result.c == 0 and result.a == response.a == 200
            and result.b == response.b > 0 and delivered.us - forward.us <= forward.a,
            'first request failed, expired or was cancelled')
    require(all(e.us >= delivered.us for e in all_of('stop')), 'cancelled before delivery')
    title = one('title_frame')
    timeline += [forward, result, response, delivered, one('title_update'), title, one('trial_title')]
    require(all(a.us <= b.us for a, b in zip(timeline, timeline[1:])), 'invalid event order')
    require(one('boot').us <= one('py_ready').us <= result.us, 'engine not ready')
    return title.us - one('boot').us, (image, screen, save, response.b)


def compare(sessions):
    """Do not pool older sessions, replace failed slots, or report a partial gain."""
    return _compare(sessions, None)


def _compare(sessions, records):
    if not sessions or not any(e.tag == 'trial' for e in sessions[0]):
        raise ValueError('uncontrolled launch: no trial marker')
    if len(sessions) != len(ORDER):
        raise ValueError(f'expected exactly {len(ORDER)} launches, found {len(sessions)}')
    batch = next(e.a for e in sessions[0] if e.tag == 'trial')
    launch_tag(batch, 1)
    arms = {'A': [], 'B': []}
    installation = key = envelope = None
    for i, events in enumerate(sessions, 1):
        duration, current = inspect_run(events, batch, i)
        if installation is not None and installation != current[:2]:
            raise ValueError(f'run {i}: installation or display changed since warm-up')
        installation = current[:2]
        if records is not None:
            entry = records[i - 1]
            ms = entry.get('ms_json_bytes')
            if (entry.get('slot') != i or entry.get('echoed_ms') is not True
                    or type(ms) is not int or ms <= 0 or entry.get('reply_bytes') != current[-1]
                    or any(type(entry.get(k)) is not int or entry[k] <= 0 for k in
                           ('request_bytes', 'body_chars', 'request_id_bytes', 'version_bytes'))):
                raise ValueError(f'run {i}: invalid milliseconds field evidence')
            current = (*current[:-1], current[-1] - ms, entry['request_bytes'] - ms,
                       entry['body_chars'], entry['request_id_bytes'], entry['version_bytes'])
            if min(current[3:]) <= 0 or (envelope is not None and current[3:] != envelope):
                raise ValueError(f'run {i}: input or output length drift beyond the echoed time')
            envelope = current[3:]
        if i <= WARMUPS:
            continue
        if key is not None and key != current:
            raise ValueError(f'run {i}: app, display, save or response length changed')
        key = current
        arms[ORDER[i - 1]].append(duration)
    deltas = [a - b for a, b in zip(arms['A'], arms['B'])]
    return {'endpoint': 'boot_to_title_frame_us', 'warmups_excluded': WARMUPS,
            'response_check': 'echoed_milliseconds_verified' if records is not None else 'exact_size',
            'arms': {name: {'samples': times, 'median': median(times),
                            'min': min(times), 'max': max(times)} for name, times in arms.items()},
            'paired_deltas_us': deltas, 'median_paired_delta_us': median(deltas)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path, help='Exact batch only, including both warm-ups')
    parser.add_argument('--receipts', type=Path, help='Verify the echoed time field against all request logs')
    args = parser.parse_args()
    try:
        receipts = json.loads(args.receipts.read_text(encoding='utf-8')) if args.receipts else None
        with args.trace.open(encoding='utf-8-sig') as source:
            print(json.dumps(compare_trace(source, receipts=receipts), indent=2))
    except ValueError as exc:
        parser.exit(2, f'No comparison: {exc}\n')
