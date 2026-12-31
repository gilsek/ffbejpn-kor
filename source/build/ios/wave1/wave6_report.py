"""Decode bounded 267 diagnostic counters. Unknown/incomplete samples stay explicit."""
from collections import defaultdict

from wave6_instrument import WRAPPERS

SCENES = ('bonus_special_a', 'bonus_special_b', 'bonus_total', 'bonus_weekly', 'connect')
CLOSE = ('total_first', 'total_second', 'force_finish', 'base_back')
INDEX = ('unknown', 'missing', 'open', 'header', 'version', 'body', 'trailer', 'hit',
         'unsupported', 'alternate_path')
DELETE = ('unknown', 'initial_older', 'initial_modified', 'changed', 'older', 'priority',
          'removed_dat', 'patch_changed', 'index_repair', 'dungeon_prune')
FAILURE = ('unknown', 'missing', 'read', 'encoding', 'no_validator', 'extended_validation',
           'row_count', 'sample_validation', 'copy_sync', 'write', 'ko_superset_validation')


def label(names, index):
    return names[index] if 0 <= index < len(names) else 'unknown'


def wrappers(events, req):
    samples = defaultdict(lambda: [0, 0])
    for e in events:
        if e.req == req and e.tag == 'w6_wrap' and 0 <= e.a < len(WRAPPERS) and min(e.b, e.c) >= 0:
            samples[e.a][0] += e.b
            samples[e.a][1] += e.c
    return [dict(index=i, wrapper=WRAPPERS[i][2], calls=n, elapsed_us=us)
            for i, (n, us) in sorted(samples.items(), key=lambda pair: -pair[1][1])]


def summarize(events):
    tags = defaultdict(list)
    for e in events:
        if e.tag.startswith('w6_'):
            tags[e.tag[3:]].append(e)

    def once(tag):
        return tags[tag][0] if len(tags[tag]) == 1 else None

    def gaps(scope):
        gap, a, b = (once(scope + '_' + s) for s in ('gap', '50', '250'))
        if not (gap and a and b and 0 <= gap.b <= gap.c and gap.c - gap.b == gap.a
                and 0 <= b.b <= b.a <= a.c <= a.b <= a.a):
            return None
        return dict(intervals=a.a, maximum_us=gap.a, start_us=gap.b, end_us=gap.c,
                    over_50ms=a.b, over_100ms=a.c, over_250ms=b.a, over_500ms=b.b)

    def timer(name):
        ev = once(name)
        return dict(calls=ev.a, elapsed_us=ev.b, open=bool(ev.c)) if ev else None

    def indexed(name):
        return {e.a: e for e in tags[name]}

    load, tables, rows, work, yields = map(once, ('load', 'tables', 'rows', 'work', 'yields'))
    loader = dict(status={-1: 'cancelled', 0: 'failed', 1: 'done'}.get(load.a, 'unknown')
                  if load else 'incomplete', errors=load.b if load else None,
                  stop_code=load.c if load else None)
    if tables and rows:
        loader.update(common_tables=tables.a, legacy_tables=tables.b, original_tables=tables.c,
                      common_rows=rows.a, legacy_rows=rows.b, visited=rows.c)
    if work and yields and 0 < work.a and 0 <= yields.a <= work.a and 0 <= work.c <= work.b:
        loader.update(slices=work.a, work_us=work.b, peak_us=work.c, mean_us=work.b / work.a,
                      yield_frames=yields.a, guarded_frames=yields.b)
    bird, sprite = once('chocobo'), once('sprite')
    motion = None
    if bird and sprite and 0 <= bird.b <= bird.a and 0 <= sprite.a <= bird.c:
        motion = dict(cell_samples=bird.a, cell_changes=bird.b, sprite_samples=bird.c,
                      sprite_advances=sprite.a, sprite_frames=sprite.b / 1000, sprite_time_us=sprite.c)
    post = {}
    for key, rva in (('post_a', '0x66b9a4'), ('post_b', '0x3f3360')):
        ev = once(key)
        if ev:
            post[rva] = dict(empty=ev.a, candidate=ev.b, unknown=ev.c)
    created, shown, exited = map(indexed, ('created', 'visible', 'exited'))
    scenes = {}
    for i, name in enumerate(SCENES):
        if i in created and i in shown and i in exited:
            scenes[name] = dict(creates=created[i].b, create_us=created[i].c, shows=shown[i].b,
                                visible_us=shown[i].c, exits=exited[i].b, open=bool(exited[i].c))
    auto, call = indexed('auto'), indexed('auto_call')
    close = {name: dict(calls=auto[i].b, wait_us=auto[i].c, call_us=call[i].c)
             for i, name in enumerate(CLOSE) if i in auto and i in call and auto[i].b == call[i].b}
    connect = once('connect')
    timeline = [dict(at_us=e.us, scene=label(SCENES, e.a),
                     phase=label(('create', 'show', 'exit', 'completed'), e.b), duration_us=e.c)
                for e in tags['scene']]
    auto_events = [dict(at_us=e.us, stage=label(CLOSE, e.a), wait_us=e.b, call_us=e.c)
                   for e in tags['auto_at']]
    home_events = [dict(at_us=e.us, stage=label(('init', 'banner'), e.a),
                        phase=label(('begin', 'end'), e.b), elapsed_us=e.c)
                   for e in tags['home_at']]
    def between(begin, end, req=None):
        starts = [e.us for e in events if e.tag == begin and (req is None or e.req == req)]
        ends = [e.us for e in events if e.tag == end]
        if len(starts) == len(ends) == 1 and ends[0] >= starts[0]:
            return ends[0] - starts[0]
        return None
    interval = dict(footer_to_first_us=between('footer', 'w5_home_first'),
                    delivery8_to_first_us=between('delivered', 'w5_home_first', 8),
                    first_to_check_us=between('w5_home_first', 'home_check'))
    index, write, deleted = map(once, ('index', 'index_write', 'index_delete'))
    mission = dict(attempts=index.a, result=label(INDEX, index.b)) if index else {}
    if write:
        mission.update(writes=write.a, exists=write.b, bytes=write.c)
    if deleted:
        mission.update(delete_attempts=deleted.a, removed=deleted.b)
    deletions = []
    if deleted and deleted.a:
        deletions.append(dict(source='loader', mission=True, reason=mission.get('result', 'unknown'),
                              calls=deleted.a, removed=deleted.b, failed=deleted.a - deleted.b))
    for key, source in (('unlink', 'python'), ('update_unlink', 'updater')):
        scopes = defaultdict(lambda: [0, 0, 0])
        for e in tags[key]:
            scopes[e.a][0] += e.b
            scopes[e.a][1] += e.c
        if source == 'python':
            for e in tags['unlink_error']:
                scopes[e.a][2] += e.b
        for scope, (calls, removed, failed) in sorted(scopes.items()):
            deletions.append(dict(source=source, mission=bool(scope) if source == 'updater' else scope >= 100,
                                  reason='update' if source == 'updater' else label(DELETE, scope % 100),
                                  calls=calls, removed=removed,
                                  failed=calls - removed if source == 'updater' else failed))
    failures = []
    waiting, reasons = {}, {}
    for e in events:
        if e.tag == 'w6_patch':
            waiting[e.req, e.a] = e.seq
        elif e.tag == 'w6_reason' and (e.req, e.a) in waiting:
            reasons[waiting.pop((e.req, e.a))] = e
    for e in tags['patch']:
        r = reasons.get(e.seq)
        failures.append(dict(ordinal=e.a, actual_rows=e.b if e.b >= 0 else None, expected_rows=e.c,
                             validator=bool(r.b) if r else None, code=r.c % 100 if r else None,
                             reason=label(FAILURE, r.c % 100) if r else 'unknown',
                             copy=label(('primary', 'ko', 'ios'), r.c // 100) if r else None))
    return dict(loader=loader, master_frames=gaps('m'), login_frames=gaps('l'), motion=motion,
                post=post, scenes=scenes, transitions=timeline, autoclose=close,
                autoclose_events=auto_events, home_events=home_events, home_interval=interval,
                connect_completions=connect.a if connect else None,
                transitions_truncated=bool(connect.c) if connect else None,
                home_init=timer('home_init'), banners=timer('banner'), mission_index=mission,
                index_deletions=deletions, patch_failures=failures)
