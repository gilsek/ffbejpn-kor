"""Read local Wave 1 TSV. All *_us outputs use the same monotonic clock."""
import argparse
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Event:
    seq: int
    us: int
    tid: int
    req: int
    tag: str
    a: int
    b: int
    c: int


def parse(lines):
    sessions = defaultdict(list)
    for number, line in enumerate(lines, 1):
        fields = line.rstrip('\r\n').split('\t')
        if (len(fields) != 10 or fields[0] != 'W1' or not re.fullmatch(r'\d+-\d+', fields[1])
                or not re.fullmatch('[a-z_0-9]{1,48}', fields[6])):
            raise ValueError(f'Invalid Wave 1 record on line {number}')
        event = Event(*map(int, fields[2:6]), fields[6], *map(int, fields[7:]))
        events = sessions[fields[1]]
        if event.seq != len(events) + 1 or not (0 <= event.req <= 24) or event.us < 0:
            raise ValueError(f'Missing, duplicated or invalid record at line {number}')
        events.append(event)
    return [sorted(group, key=lambda e: e.us) for group in sessions.values()]


def elapsed(begin, end):
    if begin is None or end is None or end.us < begin.us:
        return None
    return end.us - begin.us


def master_detail(events, mode, master, names):
    """Separate per-table timings from the outer 30/2 scene updates."""
    if mode is None:
        return None
    detail = {'accelerated': bool(mode.a), 'status': 'inactive', 'fast_path_engaged': False}
    records = [e for e in events if e.tag.startswith('w4_')]
    if not records:
        return detail
    detail['status'] = 'incomplete'
    if records[0].tag == 'w4_wait':
        detail.update(original_wait=records[0].a, wait=records[0].b)
    if [e.tag for e in records[:5]] != ['w4_wait', 'w4_tables', 'w4_split', 'w4_errors', 'w4_rows']:
        return detail
    wait, tables, split, errors, rows = records[:5]
    top = records[5:]
    detail.update(failures=errors.a, unpaired=errors.b, open_table=bool(errors.c))
    if errors.a or errors.b or errors.c:
        detail['status'] = 'error'
        return detail
    if (mode.a not in (0, 1) or (wait.a, wait.b, wait.c) != (30, 2 if mode.a else 30, mode.a)
            or not master or master.a < wait.b or not 0 < tables.a or not 0 <= tables.b <= master.b
            or not 0 <= split.a <= tables.a or min(split.b, split.c, tables.c) < 0
            or split.b + tables.c + split.c != tables.b
            or not 0 <= rows.b <= rows.a or rows.c < rows.b or (not mode.a and rows.b)
            or len(top) != min(8, tables.a) or sum(e.b for e in top) > tables.b
            or any(e.tag != 'w4_table' or e.b < 0 or not -1 <= e.c <= e.b for e in top)
            or any(a.b < b.b for a, b in zip(top, top[1:]))):
        return detail
    detail.update(status='complete', fast_path_engaged=bool(mode.a and rows.b),
                  tables=tables.a, tables_us=tables.b, split_tables=split.a,
                  before_parse_us=split.b, parse_tail_us=tables.c, unsplit_us=split.c,
                  outside_tables_us=master.b - tables.b,
                  getline_calls=rows.a, fast_lines=rows.b, consumed_bytes=rows.c,
                  top=[{'vtable_rva': hex(e.a), 'table': names.get(e.a), 'elapsed_us': e.b,
                        'parse_tail_us': e.c if e.c >= 0 else None} for e in top])
    return detail


def single(events, tag):
    matches = [e for e in events if e.tag == tag]
    return matches[0] if len(matches) == 1 else None


def request_detail(events):
    groups, saves = single(events, 'w5_groups'), single(events, 'w5_save')
    result = {
        'groups': dict(calls=groups.a, hits=groups.b, elapsed_us=groups.c,
                       valid=0 <= groups.b <= groups.a and groups.c >= 0) if groups else None,
        # A direct PlayerState.save can succeed independently of save_state.
        'save_state': dict(calls=saves.a, attempts=saves.b, writes=saves.c,
                           valid=0 <= saves.b <= saves.a and saves.c >= 0) if saves else None,
        'pipelines': [],
    }
    # A single request may cause more than one reply. Do not merge their steps.
    for i, e in enumerate(events):
        if e.tag != 'w5_pipeline':
            continue
        top = []
        for step in events[i + 1:]:
            if not step.tag.startswith('w5_step_'):
                break
            top.append(dict(key=step.tag[8:], index=step.a, elapsed_us=step.b))
        valid = (0 <= e.a and 0 <= e.b and e.c in (0, 1) and len(top) == min(e.a, 8)
                 and len({s['index'] for s in top}) == len(top)
                 and all(s['key'] and 0 <= s['index'] < e.a and s['elapsed_us'] >= 0 for s in top)
                 and all(a['elapsed_us'] >= b['elapsed_us'] for a, b in zip(top, top[1:]))
                 and sum(s['elapsed_us'] for s in top) <= e.b)
        result['pipelines'].append(dict(steps=e.a, elapsed_us=e.b, complete=valid and bool(e.c),
                                        valid=valid, top=top))
    return result


def python_detail(events):
    counts, types = single(events, 'w5_patch'), single(events, 'w5_patch_types')
    stamp = single(events, 'patch_stamp')
    reasons = [e.tag[9:] for e in events if e.tag.startswith('w5_stamp_')]
    info = dict(stamp_events=reasons, kyros=[e.tag[6:] for e in events if e.tag.startswith('kyros_')],
                outside_requests={}, patch=None)
    keys = ('group_calls', 'group_hits', 'group_us', 'save_calls', 'save_attempts', 'writes')
    for e in events:
        if e.tag == 'w5_outside' and 0 <= e.a < len(keys) and e.b >= 0:
            key = keys[e.a]
            info['outside_requests'][key] = info['outside_requests'].get(key, 0) + e.b
    info['stamp_complete'] = bool(stamp and stamp.a == 1 and reasons == ['hit'] and not counts and not types)
    if counts and types:
        valid = (stamp is not None and stamp.a == 0 and 0 <= counts.b <= counts.a <= stamp.c
                 and counts.c == counts.a - counts.b and 0 <= types.a <= counts.b
                 and 0 <= types.b <= counts.b and types.c >= 0)
        info['patch'] = dict(present_count=counts.a, verified=counts.b, mismatch=counts.c,
                             extended=types.a, ko_superset=types.b, reused=types.c, valid=valid)
        info['stamp_complete'] = (valid and counts.a > 0 and counts.c == 0 and len(reasons) == 2
                                  and reasons[0] in ('absent', 'format', 'version', 'signature', 'old_repair')
                                  and reasons[1] == 'written')
    return info


def native_detail(events, detail):
    timers = ('original', 'json', 'apply', 'mission_row', 'mission_write', 'convert')
    required = ('prefetch', 'transfer', 'window', 'slices', 'mission_cache', *timers)
    records = {tag: single(events, 'w5_' + tag) for tag in required}
    snapshots = [dict(jobs=e.a, elapsed_us=e.b, budget_bytes=e.c) for e in events if e.tag == 'w5_snapshot']
    info = dict(status='inactive', snapshots=snapshots)
    post = [e for e in events if e.tag == 'w5_post']
    if not any(records.values()) and not post and (not detail or detail['status'] == 'inactive'):
        return info
    info['status'] = 'incomplete'
    if not all(records.values()) or [e.a for e in post] != list(range(6)):
        return info
    p, t, w, lines, cache = (records[k] for k in required[:5])
    info['prefetch'] = dict(hits=p.a, misses=p.b, lookup_us=p.c, wait_us=t.c, bytes=t.a, swaps=t.b,
                            peak_bytes=w.a, completed=w.b, rejected=w.c, slices=lines.a, sliced_bytes=lines.b)
    info['mission_cache'] = dict(attempts=cache.a, hits=cache.b, elapsed_us=cache.c)
    for name in timers:
        e = records[name]
        info[name] = dict(calls=e.a, elapsed_us=e.b, open=bool(e.c))
    targets = (0x66b9a4, 0x3f3360, 0x201d60, 0x201d74, 0x201d88, 0x201d9c)
    info['post'] = [dict(rva=hex(targets[e.a]), calls=e.b, elapsed_us=e.c) for e in post]
    if (not detail or detail['status'] != 'complete' or not detail['accelerated']
            or any(min(e.a, e.b, e.c) < 0 for e in [*records.values(), *post])
            or any(records[name].c for name in timers)
            or any(not 0 <= s['jobs'] <= 123 or s['elapsed_us'] < 0 or
                   s['budget_bytes'] != (60 * 1024**2 if s['jobs'] else 0) for s in snapshots)
            or p.a + p.b != detail['split_tables'] or records['original'].a != p.b
            or p.a > w.b or w.a > 60 * 1024**2 or t.c or t.b > p.a or bool(t.a) != bool(p.a)
            or (p.a and (not snapshots or p.a > snapshots[-1]['jobs'] or not w.a))
            or lines.a > records['json'].a or lines.b > t.a or lines.c or (lines.a and not t.b)
            or records['json'].a != records['apply'].a or cache.b > cache.a
            or any(e.b != 1 for e in post)):
        return info
    info['status'] = 'complete'
    return info


def home_detail(events, footer, check):
    from wave5_sites import HOME
    first = single(events, 'w5_home_first')
    summary = single(events, 'w5_home')
    exits = [e for e in events if e.tag == 'w5_home_exit']
    result = dict(status='incomplete' if first or summary or exits else 'inactive',
                  footer_to_first_us=elapsed(footer, first), first_to_check_us=elapsed(first, check))
    if (not summary or not first or not check or not first.us <= summary.us <= check.us
            or summary.a < 1 or summary.b < 0 or summary.c < 0 or summary.b >= summary.a
            or len(set(e.a for e in exits)) != len(exits) or sum(e.b for e in exits) != summary.b
            or any(not 0 <= e.a < len(HOME) or e.b <= 0 or e.c for e in exits)):
        return result
    result.update(status='complete' if summary.b == summary.a - 1 else 'unclassified',
                  calls=summary.a, early_returns=summary.b, elapsed_us=summary.c,
                  exits=[dict(index=e.a, rva=hex(HOME[e.a][0]), count=e.b) for e in exits])
    return result


def summarize(events, table_names=None):
    def first(tag, req=None, after=None):
        return next((e for e in events if e.tag == tag and (req is None or e.req == req)
                     and (after is None or e.us >= after.us)), None)

    def span(start, end, req=None):
        return elapsed(first(start, req), first(end, req))

    boot, ready = first('boot'), first('py_ready')
    req1, req2, req7 = (first('forward', i) for i in (1, 2, 7))
    exit_event = first('login_exit')
    footer = first('footer', after=exit_event) if exit_event else None
    title = first('title_frame')
    # A touch may arrive during the very first update, before its frame returns.
    # Keep the whole count and use only the last pre-login callback as a proxy.
    touches = [e for e in events if e.tag == 'title_touch' and (req2 is None or e.us < req2.us)]
    touch = touches[-1] if touches else None
    requests = []
    wave5 = first('wave5')
    wave6 = first('wave6')
    if wave6:
        import wave6_report
    for i in range(1, 25):
        fwd = first('forward', i)
        if not fwd:
            continue
        result, response = first('result', i), first('response', i)
        delivered, stop = first('delivered', i), first('stop', i)
        tables = first('tables', i)
        requests.append({
            'request': i, 'status': response.a if response else None,
            'result_status': result.a if result else None,
            'bytes': response.b if response else None,
            'timeout_us': fwd.a if boot and boot.c >= 2 else None,
            'forward_us': elapsed(boot, fwd),
            'dispatch_us': elapsed(fwd, first('worker', i)),
            'init_lock_us': span('lock_wait', 'lock_acquired', i),
            'gil_us': span('gil_wait', 'gil_acquired', i),
            'state_lock_us': span('state_wait', 'handler_begin', i),
            'pipeline_us': span('pipeline_begin', 'pipeline_end', i),
            'table_calls': tables.a if tables else None, 'table_hits': tables.b if tables else None,
            'table_us': tables.c if tables else None,
            'serialize_us': span('serialize_begin', 'serialize_end', i),
            'request_us': span('request_begin', 'request_end', i),
            'result_us': elapsed(fwd, result),
            'response_us': elapsed(fwd, response), 'delivery_us': elapsed(fwd, delivered),
            'stop_us': elapsed(fwd, stop),
            'cancelled_before_result': bool(result.c) if result else None,
            'until_next_us': elapsed(delivered, first('forward', i + 1)),
        })
        if wave5:
            requests[-1].update(request_detail([e for e in events if e.req == i]))
        if wave6 and 7 <= i <= 9:
            wrappers = wave6_report.wrappers(events, i)
            requests[-1].update(wrappers=wrappers,
                                wrappers_us=sum(e['elapsed_us'] for e in wrappers) if wrappers else None)
    current = first('current')
    update = any(e.tag in {'prompt', 'download_begin', 'extract_begin', 'update_finish'} for e in events)
    def delivered_all(rows):
        return all(row['status'] == 200 and row['delivery_us'] is not None for row in rows)

    # Later work can continue (or be cancelled) after the seventh response.
    # Never count such a request as a substitute for a missing login request.
    finished = (boot and footer and title and touch and [r['request'] for r in requests[:7]] == list(range(1, 8))
                and delivered_all(requests[:7]))
    if not finished:
        kind = 'incomplete'
    elif update or not current:
        kind = 'update_or_unconfirmed'
    elif req1 and ready and req1.us >= ready.us:
        kind = 'request_after_ready'
    elif not ready or not requests[0]['init_lock_us']:
        kind = 'other_start'
    else:
        kind = 'overlap'
    master = next((e for e in reversed(events) if e.tag == 'master'), None)
    bounds = next((e for e in reversed(events) if e.tag == 'master_bounds'), None)
    stamp, proofs = first('patch_stamp'), first('patch_verified')
    mode = first('wave4')
    variant = ('wave4' if mode.a else 'wave4-profile') if mode else next(
        (v for v in ('wave3b', 'wave3', 'fast_startup', 'wave2') if first(v)), 'wave1')
    if wave5:
        variant = 'wave5'
    if wave6:
        variant = 'wave6'
    detail = master_detail(events, mode, master, table_names or {0x1361e40: 'F_ABILITY_MST',
                                                               0x1295e08: 'F_MISSION_MST'})
    native = native_detail(events, detail) if wave5 else None
    if wave5 and detail:
        detail['fast_path_engaged'] = (native['status'] == 'complete' and
                                       (detail['fast_path_engaged'] or native['prefetch']['hits'] > 0))
    phases = {key: span(key + '_begin', key + '_end') for key in (
        'manifest', 'cpy', 'import', 'start', 'equip', 'local_import', 'local', 'server_import',
        'server', 'state_load', 'replies', 'versions', 'korean_import', 'korean', 'ko_patch',
        'areas', 'prune', 'story', 'names', 'mission', 'mail', 'compat_import', 'compat',
        'gacha', 'art', 'home_warm')}
    scans = []
    for begin in (e for e in events if e.tag == 'scan_begin'):
        result = first('scan_result', begin.req, begin)
        end = first('scan_end', begin.req, begin)
        reuse = first('scan_reuse', begin.req, begin)
        if end and result and result.us <= end.us:
            scans.append({
                'request': begin.req, 'scanned': result.a, 'invalidated': result.b,
                'cached': bool(result.c), 'hashed_files': end.a, 'hashed_bytes': end.b,
                'hash_us': end.c, 'elapsed_us': elapsed(begin, end),
            })
            if reuse and reuse.us <= result.us:
                scans[-1].update(reused_files=reuse.a, reused_bytes=reuse.b,
                                 reuse_enabled=bool(reuse.c))
            proof = first('w5_proofs', begin.req, begin)
            if proof and proof.us <= result.us:
                valid = (proof.a in (0, 1, 2) and proof.c in (0, 1) and 0 <= proof.b <= scans[-1].get('reused_files', 0)
                         and (not proof.b or (proof.a == 1 and not begin.a)))
                scans[-1]['proofs'] = dict(source={0: 'bypass', 1: 'loaded', 2: 'absent_or_changed'}.get(proof.a),
                                           from_disk=proof.b, saved=bool(proof.c), valid=valid)
    extra = [row for row in requests if row['request'] > 7]
    home_check = first('home_check')
    return {
        'kind': kind, 'build': boot.a if boot else None, 'probe': boot.c if boot else None,
        'truncated': first('trace_truncated') is not None,
        'wave': 6 if wave6 else 5 if wave5 else 4 if mode else 3 if first('wave3') or first('wave3b') else 2 if first('wave2') else 1,
        **({'wave6': wave6_report.summarize(events)} if wave6 else {}),
        'variant': variant.replace('_', '-'),
        'fast_path_engaged': bool(detail and detail['fast_path_engaged']),
        'fast_startup': first('fast_startup') is not None,
        'startup_frame_us': elapsed(boot, first('startup_frame')),
        'logo_states': [e.a for e in events if e.tag == 'logo_begin'],
        'logo_stops': [{'state': e.a, 'elapsed_us': e.b} for e in events if e.tag == 'logo_stop'],
        'logo_observations': [{'state': e.a, 'elapsed_us': e.b, 'had_node': bool(e.c)}
                              for e in events if e.tag == 'logo_end'],
        'startup_to_request1_us': elapsed(first('startup_frame'), req1),
        'to_title_frame_us': elapsed(boot, title),
        'first_response_to_title_us': elapsed(first('response', 1), title),
        'revision': current.a if current else None, 'thermal_start': boot.b if boot else None,
        'thermal_footer': first('thermal').a if first('thermal') else None,
        'to_footer_us': elapsed(boot, footer), 'to_request1_us': elapsed(boot, req1),
        'init_us': span('py_init', 'py_ready'), 'prewarm_queue_us': span('prewarm_queue', 'prewarm_start'),
        'request1_to_ready_us': elapsed(req1, ready), 'ready_to_request1_us': elapsed(ready, req1),
        'to_ready_us': elapsed(boot, ready),
        'ready_to_delivery1_us': elapsed(ready, first('delivered', 1)),
        'delivery1_to_title_us': elapsed(first('delivered', 1), title),
        'delivery7_to_footer_us': elapsed(first('delivered', 7), footer),
        'ready_to_login_us': elapsed(ready, req2), 'login_to_footer_us': elapsed(req2, footer),
        'login_to_confirm_us': elapsed(req2, first('confirm')),
        'confirm_to_home_request_us': elapsed(first('confirm'), req7),
        'home_request_to_footer_us': elapsed(req7, footer),
        'title_frame_to_touch_us': elapsed(title, touch), 'touches': len(touches),
        'touches_before_title_frame': sum(e.us < title.us for e in touches) if title else None,
        'touch_to_login_us': elapsed(touch, req2), 'touch_to_footer_us': elapsed(touch, footer),
        'footer_to_frame_us': elapsed(footer, first('footer_frame')),
        'to_home_check_us': elapsed(boot, home_check),
        'footer_to_home_check_us': elapsed(footer, home_check),
        'extended_requests_complete': (delivered_all(extra) and [r['request'] for r in extra] ==
                                       list(range(8, extra[-1]['request'] + 1))) if extra else None,
        'phases_us': phases, 'requests': requests, 'scans': scans,
        'patch_stamp': {'hit': bool(stamp.a), 'signature_us': stamp.b, 'entries': stamp.c}
                       if stamp else None,
        'patch_verified': {'files': proofs.a, 'bytes': proofs.b} if proofs else None,
        'inventory': [{'snapshots': e.a, 'reused_lookups': e.b, 'accepted': bool(e.c)}
                      for e in events if e.tag == 'inventory_probe'],
        'translations': [{'request': e.req, 'kind': 'skills' if e.a else 'names',
                          'entries': e.b, 'elapsed_us': e.c} for e in events if e.tag == 'translation_load'],
        'master_detail': detail,
        'wave5_native': native,
        'wave5_python': python_detail(events) if wave5 else None,
        'wave5_home': home_detail(events, footer, home_check) if wave5 else None,
        'compat_us_by_source_line': {e.a: e.b for e in events if e.tag == 'compat_slow'},
        'cow': [[e.tag, e.a, e.b, e.c] for e in events if e.tag.startswith('cow_')],
        'master': {'calls': master.a, 'active_us': master.b, 'wall_us': master.c,
                   'gaps_us': master.c - master.b,
                   'begin_us': bounds.a - boot.us if bounds and boot else None,
                   'end_us': bounds.b - boot.us if bounds and boot else None} if master else None,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--image', type=Path, help='Resolve master names using the unmodified 267 executable')
    args = parser.parse_args()
    names = None
    if args.image:
        from master267 import table_names
        names = table_names(args.image)
    with args.trace.open(encoding='utf-8-sig') as f:
        print(json.dumps([summarize(events, names) for events in parse(f)], indent=2))
