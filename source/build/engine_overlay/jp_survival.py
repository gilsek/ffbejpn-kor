import os

ENTRY_REQUEST = 'cH9DnW03'
EVENT_LIST_REQUEST = '4kA1Ne05'
HOME_REQUEST = 'Daud71Hn'
START_REQUEST = '67tFRKyo'
MISSION_START_IDS = ('29JRaDbd',)
MISSION_START_GROUP, MISSION_START_KEY = 'JR7jZci2', 'ja07xgLF'
END_REQUEST = '3cuPF20R'
RESTART_REQUEST = 'p02YN1JA'
RETIRE_REQUEST = 'yW35iC40'
RETURN_REQUEST = 'Ge2ZLDC1'
GATE_CARRIERS = ('lEHBdOEf', '6H1R9WID', 'MTf2j9aK', EVENT_LIST_REQUEST, HOME_REQUEST)
TOWER_CARRIERS = (ENTRY_REQUEST, END_REQUEST, RESTART_REQUEST, RETIRE_REQUEST)
LIST_CARRIERS = TOWER_CARRIERS
BREAK_CARRIERS = GATE_CARRIERS + TOWER_CARRIERS + (RETURN_REQUEST,)
STATE_CARRIERS = ('6H1R9WID', ENTRY_REQUEST)

EVENT_TAG = 'NsC8t4Qr'
USER_TAG = '65cMLkuQ'
BREAK_TAG = 'in6Fpa2y'
STATE_TAG = '2w9Iyeaq'
STATE_TOKEN = '3KJpzuC5'
DECK_TAG = '5Eb0Rig6'

TOWERS = (
    ('191001', '1000', '1001'),
    ('191002', '1004', '1005'),
    ('191003', '1002', '1003'),
    ('191004', '1006', '1007'),
)
EVENT_ID = os.environ.get('JP_SURVIVAL_EVENT', TOWERS[0][0])
EVENT_PAIR = os.environ.get('JP_SURVIVAL_PAIR', '1')
HARD_PAIR = '2'
EVENT_KIND = '1'
HARD_KIND = '2'
SUMALLY = '0'
BANNER = '0'
TOWER_BANNERS = {
    '1000': ('1120001', 'spd_bn_top_hero.png'),
    '1002': ('1120011', 'spd_bn_top_00004.png'),
    '1004': ('1120006', 'spd_bn_top_hero5th.png'),
    '1006': ('1120016', 'spd_bn_top_kadomatu.png'),
}
WINDOW_START = '2020-01-01 00:00:00'
WINDOW_END = '2099-12-31 23:59:59'
BREAK_GATE = '0'
BREAK_PROGRESS = '0'
BREAK_CLAMPED = '2'
STATE_VERSION = '1'
RULES_VERSION = '2'
SUMMON_GAUGE = '0'
AREAS_KEY = 'exvius_survival_areas'

_AREAS = None
_AREA_ERROR = None
_PHASE_WAVES = None
_INSTALLED = False


def locked_tower_areas():
    try:
        import jp_event_archive as archive
        return frozenset(str(area) for area in archive.locked_area_ids())
    except Exception:                # noqa: BLE001 - the lock must never break a reply
        return frozenset()


def area_locked(area):
    return str(area) in locked_tower_areas()


def tower_locked(area):
    area = str(area)
    locked = locked_tower_areas()
    if area in locked:
        return True
    for _event, normal, hard in TOWERS:
        if area in (normal, hard):
            return normal in locked
    return False


def survival_areas():
    override = os.environ.get('JP_SURVIVAL_AREAS')
    if override:
        return tuple(x for x in (s.strip() for s in override.split(',')) if x)
    global _AREAS, _AREA_ERROR
    if _AREAS is not None:
        return _AREAS
    import player_state as ps
    try:
        missions = ps._load_ndjson('F_MISSION_MST.ndjson')['__rows__']
        dungeons = ps._load_ndjson('F_DUNGEON_MST.ndjson')['__rows__']
    except (OSError, KeyError, ValueError) as exc:
        _AREA_ERROR = exc
        _AREAS = tuple()
        return _AREAS
    with_dungeon = {str(row.get('uv60hgDW')) for row in dungeons if row.get('uv60hgDW')}
    areas = {str(row.get('uv60hgDW')) for row in missions
             if str(row.get('gQR24kST')) == '13' and row.get('uv60hgDW')}
    _AREAS = tuple(sorted((a for a in areas if a in with_dungeon), key=int))
    return _AREAS


def tower_areas():
    return tuple(area for _event, normal, hard in TOWERS for area in (hard, normal))


def tower_order():
    ordered = list(tower_areas())
    known = set(ordered)
    ordered.extend(area for area in survival_areas() if area not in known)
    return tuple(ordered)


def area_event(area):
    area = str(area)
    for event_id, normal, hard in TOWERS:
        if area == normal:
            return event_id, EVENT_PAIR, EVENT_KIND
        if area == hard:
            return event_id, HARD_PAIR, HARD_KIND
    return EVENT_ID, EVENT_PAIR, EVENT_KIND


def tower_banner(area):
    area = str(area)
    for _event, normal, hard in TOWERS:
        if area in (normal, hard):
            return TOWER_BANNERS.get(normal, (BANNER, ''))
    return TOWER_BANNERS.get(area, (BANNER, ''))


def area_missions(area):
    import player_state as ps
    try:
        missions = ps._load_ndjson('F_MISSION_MST.ndjson')['__rows__']
    except (OSError, KeyError, ValueError):
        return []
    rows = [row for row in missions
            if str(row.get('uv60hgDW')) == str(area) and str(row.get('gQR24kST')) == '13']
    rows.sort(key=lambda row: (int(str(row.get('Z0EN6jSh') or 0)), str(row.get('qo3PECw6') or '')))
    return [str(row.get('qo3PECw6')) for row in rows if row.get('qo3PECw6')]


def first_floor(area):
    rows = area_missions(area)
    return rows[0] if rows else ''


def next_floor(area, mission):
    rows = area_missions(area)
    if mission not in rows:
        return ''
    pos = rows.index(mission) + 1
    return rows[pos] if pos < len(rows) else ''


def _cleared():
    import ffbe_player as fp
    player = getattr(fp.State, 'player', None)
    data = getattr(player, 'data', None) or {}
    progress = data.get('progress') or {}
    return {str(mid) for mid in progress.get('cleared_missions') or ()}


def _area_state(area):
    import ffbe_player as fp
    player = getattr(fp.State, 'player', None)
    data = getattr(player, 'data', None) or {}
    current = data.get('exvius_survival')
    if isinstance(current, dict) and str(current.get('area') or '') == str(area):
        return current
    store = data.get(AREAS_KEY) or {}
    state = store.get(str(area))
    return state if isinstance(state, dict) else {}


def _tower_run_area(active):
    if not isinstance(active, dict):
        return ''
    area = str(active.get('area') or '')
    if area:
        return area
    mission = str(active.get('mission') or '')
    if not mission:
        return ''
    try:
        import player_state as ps
        row = ps.mission_row(mission)
    except Exception:            # noqa: BLE001 - the guard must never break a reply
        return ''
    return str((row or {}).get('uv60hgDW') or '') if isinstance(row, dict) else ''


def release_stale_tower(data):
    tower = data.get('exvius_tower') if isinstance(data, dict) else None
    active = tower.get('active') if isinstance(tower, dict) else None
    if not isinstance(active, dict) or not active:
        return ''
    area = _tower_run_area(active)
    if area not in locked_tower_areas():
        return ''
    mission = str(active.get('mission') or '')
    tower['active'] = None
    print('JP survival: released the abandoned tower run %s (area %s)'
          % (mission or '?', area), flush=True)
    return mission


def _release_live_tower_run(server):
    state = getattr(server, 'State', None)
    player = getattr(state, 'player', None)
    if player is None or state is None:
        return
    if release_stale_tower(getattr(player, 'data', None)):
        state.state_dirty = True


def _install_tower_run_release():
    import player_state as ps
    original = getattr(ps, '_normalise', None)
    if not callable(original) or getattr(original, '_jp_survival_tower_wrapped', False):
        return

    def _normalise(data):
        out = original(data)
        if isinstance(out, dict):
            release_stale_tower(out)
        return out

    _normalise._jp_survival_tower_wrapped = True
    ps._normalise = _normalise


def area_facts():
    import player_state as ps
    try:
        missions = ps._load_ndjson('F_MISSION_MST.ndjson')['__rows__']
        dungeons = ps._load_ndjson('F_DUNGEON_MST.ndjson')['__rows__']
    except (OSError, KeyError, ValueError):
        return []
    out = []
    for area in survival_areas():
        dgn = next((str(r.get('U9iHsau3')) for r in dungeons
                    if str(r.get('uv60hgDW')) == area and r.get('U9iHsau3')), None)
        if dgn is None:
            continue
        mission = next((str(r.get('qo3PECw6')) for r in missions
                        if str(r.get('U9iHsau3')) == dgn and r.get('qo3PECw6')), None)
        if mission is None:
            continue
        out.append((area, dgn, mission))
    return out


def _phase_wave_counts():
    global _PHASE_WAVES
    if _PHASE_WAVES is not None:
        return _PHASE_WAVES
    counts = {}
    try:
        import battle_content as bc
        rows = bc._default_index_source().load('F_MISSION_PHASE_MST')
    except Exception as exc:            # noqa: BLE001
        print('JP survival: phase table unavailable (%r)' % (exc,), flush=True)
        _PHASE_WAVES = counts
        return counts
    for row in rows:
        if str(row.get('gou39JeI')) != '2':
            continue
        mid = str(row.get('qo3PECw6') or '')
        if mid:
            counts[mid] = counts.get(mid, 0) + 1
    _PHASE_WAVES = counts
    return counts


def aligned_wave_count(mission_id, declared):
    import player_state as ps
    if declared is None:
        return None
    row = ps.mission_row(mission_id)
    if not isinstance(row, dict) or str(row.get('gQR24kST')) != '13':
        return declared
    phases = _phase_wave_counts().get(str(mission_id))
    if phases is None or phases <= 0 or phases >= declared:
        return declared
    return phases


def install_wave_alignment(server):
    original = server.mission_wave_count
    if getattr(original, '_jp_survival_aligned', False):
        return

    def mission_wave_count(mission_id):
        return aligned_wave_count(mission_id, original(mission_id))

    mission_wave_count._jp_survival_aligned = True
    server.mission_wave_count = mission_wave_count
    import ffbe_battle as fb
    fb.mission_wave_count = mission_wave_count
    print('JP survival: survival wave count follows the original combat phases', flush=True)


def event_row(area):
    event_id, pair, kind = area_event(area)
    banner_id, banner_art = tower_banner(area)
    return {
        'pvS5A4kE': event_id,
        'L9IAY8iW': pair,
        'L84eYzxv': SUMALLY,
        'uv60hgDW': str(area),
        'fSxqkF10': banner_id,
        'VjJQ51uG': WINDOW_START,
        'm8ivD4NX': WINDOW_END,
        'Z0EN6jSh': kind,
        'pAwU2R6W': '0',
        'td06MKEX': '0',
        '4yT7FUqj': banner_art,
        'BGFw7qi4': '',
        '2oL4dNFy': '',
        'uwHx3jk0': '',
        'XY5ZfS0w': '',
        '0dh7yRIN': '',
    }


def user_rows():
    seen = []
    for event_id, _normal, _hard in TOWERS:
        if event_id not in seen:
            seen.append(event_id)
    return [{'pvS5A4kE': event_id, '52ibRBqw': '0', '7SPHKY1j': '0', 'UbQ26oH4': '0'}
            for event_id in seen]


def tower_rows(area):
    area = str(area)
    for _event, normal, hard in TOWERS:
        if area in (normal, hard):
            return [event_row(normal), event_row(hard)]
    return [event_row(area)]


def challenge_rows(req):
    from exvius_actions import _node
    mid = str((_node(req, 'jQsE54Iz') or {}).get('qo3PECw6') or '')
    player = _player()
    data = getattr(player, 'data', None) or {}
    store = (data.get('progress') or {}).get('cleared_challenges') or {}
    ids = sorted({str(i) for i in (store.get(mid) or ())})
    if not mid or not ids:
        return []
    return [{'qo3PECw6': mid, 'qdhWF7z9': ','.join(ids), 'wf5Toh4k': ''}]


def tower_id(area):
    area = str(area)
    for event_id, normal, hard in TOWERS:
        if area in (normal, hard):
            return event_id
    return ''


def _int(value):
    try:
        return int(str(value or 0))
    except (TypeError, ValueError):
        return 0


def _settled_rows(state):
    rows = state.get('settled') if isinstance(state, dict) else None
    if not isinstance(rows, list):
        return []
    out = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            out.append((int(str(row.get('sequence') or 0)), str(row.get('mission') or '')))
        except (TypeError, ValueError):
            continue
    return out


def _settled_laps(state, area):
    missions = area_missions(area)
    last = missions[-1] if missions else ''
    if not last:
        return 0
    return sum(1 for _sequence, mission in _settled_rows(state) if mission == last)


def _laps(state, area):
    if not isinstance(state, dict):
        return 0
    laps = max(_int(state.get('lap')), _settled_laps(state, area))
    if not laps:
        missions = area_missions(area)
        if missions and all(mid in _cleared() for mid in missions):
            laps = 1
    return laps


def _open_expedition(area):
    state = _area_state(area)
    active = state.get('active') if isinstance(state, dict) else None
    return str((active or {}).get('mission') or '') if isinstance(active, dict) else ''


def break_row(area):
    event_id, pair, _kind = area_event(area)
    state = _area_state(area)
    state = state if isinstance(state, dict) else {}
    mission = _open_expedition(area)
    if not mission:
        mission = str(state.get('mission') or '')
    return {
        'L9IAY8iW': pair, 'pvS5A4kE': event_id,
        'hN57axnr': mission or BREAK_GATE,
        'IRca7hx9': str(_laps(state, area)),
        'M43f8qUV': '0', 'CMg9aYh2': '0', 'ncDi5Hu4': '0', 'eGy7QdD1': '0', 'Tkeh4Ly5': '0',
        '8QfZ6NIK': '', 'm3Wghr1j': '0', 'Y58ENcB4': BREAK_CLAMPED,
    }


def break_rows(area=None):
    target = tower_id(area) if area else ''
    rows = []
    for other in tower_order():
        row = break_row(other)
        if not target or tower_id(other) != target:
            row['hN57axnr'] = BREAK_GATE
        elif str(other) != str(area) and not _open_expedition(other):
            row['hN57axnr'] = BREAK_GATE
        rows.append(row)
    return rows


def _has_party(block):
    parts = str(block or '').split('@')
    return len(parts) > 2 and any(block_part.strip() for block_part in parts[2:])


def _saved_party(state):
    groups = state.get('groups') if isinstance(state, dict) else None
    rows = groups.get(STATE_TAG) if isinstance(groups, dict) else None
    row = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None
    return str((row or {}).get(STATE_TOKEN) or '')


def _request_party(req):
    from exvius_actions import _node
    row = _node(req, STATE_TAG) or {}
    block = str((row or {}).get(STATE_TOKEN) or '')
    return block if _has_party(block) else ''


def state_block(player, area=None):
    if area is None:
        current = player.data.get('exvius_survival') if isinstance(getattr(player, 'data', None), dict) else None
        area = str(current.get('area') or '') if isinstance(current, dict) else ''
    state = _area_state(area) if area else {}
    if not (_open_expedition(area) or str(state.get('mission') or '')):
        return ''
    saved = _saved_party(state)
    return saved if _has_party(saved) else ''


def _snapshot_party(state, player, block=None):
    block = block or _saved_party(state)
    if not _has_party(block):
        return
    state.setdefault('groups', {})[STATE_TAG] = [{STATE_TOKEN: block}]


def _drop_party(state):
    groups = state.get('groups')
    if isinstance(groups, dict):
        groups.pop(STATE_TAG, None)


def _keep_party(state, block):
    if not _has_party(block):
        return
    state.setdefault('groups', {})[STATE_TAG] = [{STATE_TOKEN: block}]


def _advance_cursor(state, area):
    last = state.get('last_end') or {}
    sequence = _int(last.get('sequence'))
    if sequence <= _int(state.get('cursor_sequence')):
        return False
    state['cursor_sequence'] = str(sequence)
    mission = str(last.get('mission') or '')
    if mission not in area_missions(area):
        return False
    following = next_floor(area, mission)
    if following:
        state['mission'] = following
        return False
    state['mission'] = ''
    state['lap'] = str(max(_int(state.get('lap')), _settled_laps(state, area) - 1) + 1)
    _drop_party(state)
    return True


def payload(reply_id):
    if (reply_id not in LIST_CARRIERS and reply_id not in BREAK_CARRIERS
            and reply_id not in STATE_CARRIERS):
        return None
    groups = {USER_TAG: user_rows()}
    if reply_id in LIST_CARRIERS:
        groups[EVENT_TAG] = [event_row(area) for area in tower_order()]
    if reply_id in BREAK_CARRIERS:
        groups[BREAK_TAG] = break_rows()
    if reply_id in STATE_CARRIERS:
        groups[STATE_TAG] = [{STATE_TOKEN: state_block(_player())}]
    return groups


def serve(spec, reply_id):
    groups = payload(reply_id) if _player() is not None else None
    if groups is None:
        return spec
    out = dict(spec) if isinstance(spec, dict) else {}
    out.update(groups)
    return out


def _player():
    import ffbe_player as fp
    return getattr(fp.State, 'player', None)


def _area_for(req):
    from exvius_actions import _node
    import player_state as ps
    area = str((_node(req, 'V3oXMq9f') or {}).get('uv60hgDW') or '')
    if area:
        return area
    mission = str((_node(req, 'jQsE54Iz') or {}).get('qo3PECw6') or '')
    if not mission:
        return ''
    row = ps.mission_row(mission)
    return str((row or {}).get('uv60hgDW') or '') if isinstance(row, dict) else ''


def _normalise_state(state, area):
    if not isinstance(state, dict) or str(state.get('rules') or '') == RULES_VERSION:
        return
    state['rules'] = RULES_VERSION
    rows = _settled_rows(state)
    if rows:
        sequence, _last = max(rows)
        if sequence > _int(state.get('cursor_sequence')):
            state['cursor_sequence'] = str(sequence)
    active = state.get('active')
    if isinstance(active, dict) and str(active.get('mission') or ''):
        state['mission'] = str(active.get('mission'))
        return
    mission = str(state.get('mission') or '')
    if not rows:
        return
    if not mission:
        state['mission'] = next_floor(area, max(rows)[1])
        return
    if mission == first_floor(area) and _int(state.get('lap')) >= 1:
        state['mission'] = ''
        return
    last = state.get('last_end') if isinstance(state.get('last_end'), dict) else {}
    if str(last.get('mission') or '') and mission == next_floor(area, str(last.get('mission') or '')):
        return
    if mission not in {mid for _sequence, mid in rows}:
        return
    state['mission'] = next_floor(area, mission)


def _enter_area(area):
    player = _player()
    if player is None:
        return
    data = player.data
    store = data.setdefault(AREAS_KEY, {})
    current = data.get('exvius_survival')
    if isinstance(current, dict):
        previous = str(current.get('area') or '')
        if previous and previous != str(area):
            store[previous] = current
    state = store.get(str(area))
    state = dict(state) if isinstance(state, dict) else {}
    state['area'] = str(area)
    _normalise_state(state, area)
    state.setdefault('mission', '')
    state['lap'] = str(_laps(state, area))
    event_id = area_event(area)[0]
    groups = state.setdefault('groups', {})
    if '65cMLkuQ' not in groups:
        groups['65cMLkuQ'] = [{'pvS5A4kE': event_id, '52ibRBqw': '0',
                               '7SPHKY1j': '0', 'UbQ26oH4': '0'}]
    data['exvius_survival'] = state


def _leave_area(area):
    player = _player()
    if player is None:
        return
    data = player.data
    store = data.setdefault(AREAS_KEY, {})
    current = data.get('exvius_survival')
    if isinstance(current, dict):
        store[str(current.get('area') or area)] = current


def handle_entry(spec, req):
    area = _area_for(req if isinstance(req, dict) else {})
    player = _player()
    if not area or player is None or tower_locked(area):
        return spec
    release_stale_tower(player.data)
    _enter_area(area)
    out = dict(spec) if isinstance(spec, dict) else {}
    out[EVENT_TAG] = tower_rows(area)
    out[BREAK_TAG] = break_rows(area)
    out[STATE_TAG] = [{STATE_TOKEN: state_block(player, area)}]
    out[DECK_TAG] = player._deck_rows()
    _leave_area(area)
    return out


def _after_area(kind, area, out, keep=None, departure=False):
    if not isinstance(out, dict):
        return
    if kind != 'return':
        out[EVENT_TAG] = tower_rows(area)
    player = _player()
    if player is None:
        return
    state = player.data.get('exvius_survival')
    if not isinstance(state, dict) or '1Ke2wFgm' not in out:
        out[STATE_TAG] = [{STATE_TOKEN: state_block(player, area)}]
        return
    if kind == 'start':
        if departure:
            _drop_party(state)
        else:
            _snapshot_party(state, player, keep)
    elif kind == 'end':
        if not _advance_cursor(state, area):
            _keep_party(state, keep)
    elif kind == 'restart':
        _keep_party(state, keep)
    elif kind == 'return':
        state['mission'] = ''
        _drop_party(state)
    out[BREAK_TAG] = break_rows(area if kind != 'return' else None)
    out[STATE_TAG] = [{STATE_TOKEN: state_block(player, area)}]


def _wrap_area(base, kind=None, clear_active=False):
    def handler(spec, req):
        area = _area_for(req if isinstance(req, dict) else {})
        if not area:
            return base(spec, req)
        if kind == 'start' and tower_locked(area):
            return spec
        _enter_area(area)
        player = _player()
        departure = False
        if kind == 'start' and player is not None:
            release_stale_tower(player.data)
        if kind == 'start' and player is not None:
            state = player.data.get('exvius_survival')
            departure = isinstance(state, dict) and not str(state.get('mission') or '')
        if clear_active and player is not None:
            data = player.data
            state = data.get('exvius_survival')
            if not isinstance(state, dict):
                state = {}
            state['area'] = area
            active = state.get('active')
            if active:
                print('JP survival: return clears the active mission of area %s (%s)'
                      % (area, active.get('mission')), flush=True)
                state['active'] = None
            data['exvius_survival'] = state
        try:
            keep = None
            if kind in ('start', 'end', 'restart') and player is not None:
                keep = (_request_party(req if isinstance(req, dict) else {})
                        or _saved_party(_area_state(area))
                        or (state_block(player, area) if kind == 'start' else None))
            out = base(spec, req)
            _after_area(kind, area, out, keep, departure)
            if kind == 'end' and isinstance(out, dict):
                rows = challenge_rows(req if isinstance(req, dict) else {})
                if rows:
                    out['TQ5AJd2K'] = rows
            return out
        finally:
            _leave_area(area)
    return handler


def _install_mission_start_guard():
    import exvius_actions as ea
    bases = dict(ea._all_handlers())
    for rid in MISSION_START_IDS:
        base = bases.get(rid)
        if base is None:
            continue

        def handler(spec, req, _base=base):
            if _locked_start_mission(req):
                return spec
            return _base(spec, req)
        ea.HANDLERS[rid] = handler


def _locked_start_mission(req):
    rows = req.get(MISSION_START_GROUP) if isinstance(req, dict) else None
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return False
    mid = str(rows[0].get(MISSION_START_KEY) or '')
    if not mid:
        return False
    try:
        import player_state as ps
        row = ps.mission_row(mid)
        area = str((row or {}).get('uv60hgDW') or '')
    except Exception:                # noqa: BLE001 - the guard must never break a reply
        return False
    if not area or not tower_locked(area):
        return False
    print('JP survival: refused mission start %s in locked area %s' % (mid, area), flush=True)
    return True


def install_area_state():
    global _INSTALLED
    if _INSTALLED:
        return
    import exvius_actions as ea
    import exvius_actions_modes as am
    for token, kind in ((START_REQUEST, 'start'), (END_REQUEST, 'end'),
                        (RESTART_REQUEST, 'restart'), (RETIRE_REQUEST, 'retire')):
        base = am.HANDLERS.get(token)
        if base is None:
            continue
        wrapped = _wrap_area(base, kind)
        am.HANDLERS[token] = wrapped
        if token in ea.HANDLERS:
            ea.HANDLERS[token] = wrapped
    base = am.HANDLERS.get(RETURN_REQUEST)
    if base is not None:
        wrapped = _wrap_area(base, 'return', clear_active=True)
        am.HANDLERS[RETURN_REQUEST] = wrapped
        if RETURN_REQUEST in ea.HANDLERS:
            ea.HANDLERS[RETURN_REQUEST] = wrapped
    ea.HANDLERS[ENTRY_REQUEST] = handle_entry
    _install_mission_start_guard()
    _INSTALLED = True
    print('JP survival: %d towers -> events %s, per-area progress'
          % (len(TOWERS), ','.join(event for event, _n, _h in TOWERS)), flush=True)


def _install_entry_deck_guard():
    import player_state as ps
    if getattr(ps.PlayerState.apply_to_reply, '_jp_survival_deck_wrapped', False):
        return
    orig_apply_to_reply = ps.PlayerState.apply_to_reply

    def apply_to_reply(self, spec, reply_id=None):
        if str(reply_id) == ENTRY_REQUEST and isinstance(spec, dict):
            return dict(spec)
        return orig_apply_to_reply(self, spec, reply_id=reply_id)

    apply_to_reply._jp_survival_deck_wrapped = True
    ps.PlayerState.apply_to_reply = apply_to_reply


def install(server=None):
    import ffbe_player as fp
    import ffbe_pipeline as pl
    if server is None:
        import capture_server as server
    install_wave_alignment(server)
    install_area_state()
    _install_tower_run_release()
    _release_live_tower_run(server)
    _install_entry_deck_guard()
    if getattr(fp, '_jp_survival_installed', False):
        return
    missing = [n for n in ('serve_survival', 'State') if not hasattr(fp, n)]
    if missing:
        raise RuntimeError('jp survival: engine layout changed, missing ' + ','.join(missing))
    fp.serve_survival = serve
    pl.serve_survival = serve
    fp._jp_survival_installed = True
    print('JP survival: entry %s -> %s (lazy areas); events %s'
          % (ENTRY_REQUEST, ', '.join((EVENT_TAG, USER_TAG, BREAK_TAG, STATE_TAG)),
             ','.join(event for event, _n, _h in TOWERS)), flush=True)
