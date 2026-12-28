
import hashlib

_installed = False
_lb_max_cache = None


def _roster_lb_sig(data) -> str:
    roster = (data or {}).get('roster') or []
    parts = [
        f"{u.get('master_id')}:{u.get('lb_level')}:{u.get('rarity')}"
        for u in roster
        if isinstance(u, dict)
    ]
    return hashlib.sha1('|'.join(parts).encode('utf-8')).hexdigest()[:16]


def _lb_max_map():
    global _lb_max_cache
    if _lb_max_cache is not None:
        return _lb_max_cache
    import player_state as ps
    max_by_lb = {}
    try:
        rows = ps._load_ndjson('F_LIMITBURST_LV_MST.ndjson').get('__rows__', [])
    except Exception as exc:  # noqa: BLE001 - never break save loading if master is missing
        print('JP multi-LB: failed to load F_LIMITBURST_LV_MST: %s' % exc, flush=True)
        return max_by_lb
    for row in rows:
        if not isinstance(row, dict):
            continue
        lid = str(row.get(ps.LB_KEY) or '').strip()
        lv_raw = str(row.get('7wV3QZ80') or '').strip()
        if lid and lv_raw.isascii() and lv_raw.isdigit():
            lv = int(lv_raw)
            if lv > max_by_lb.get(lid, 0):
                max_by_lb[lid] = lv
    if max_by_lb:
        _lb_max_cache = max_by_lb
    return max_by_lb


def unit_lb_bounds(master_id):
    import player_state as ps
    mst = ps.unit_mst(str(master_id))
    if not mst:
        return None
    lb_str = str(mst.get(ps.LB_KEY) or '').strip()
    if not lb_str or lb_str == '0':
        return None
    max_by_lb = _lb_max_map()
    part_maxes = []
    for part in lb_str.split(','):
        pid = part.strip()
        if pid and pid != '0' and pid in max_by_lb:
            part_maxes.append(max_by_lb[pid])
    if not part_maxes:
        return None
    cap = min(part_maxes)
    u_max_raw = str(mst.get('ENwn42DV') or '').strip()
    if u_max_raw.isascii() and u_max_raw.isdigit() and int(u_max_raw) > 0:
        cap = min(cap, int(u_max_raw))
    return (1, max(1, cap))


def clamp_lb_level(master_id, lb_level):
    try:
        lv = int(lb_level or 0)
    except (TypeError, ValueError):
        lv = 0
    bounds = unit_lb_bounds(master_id)
    if bounds is None:
        return max(0, lv)
    lo, hi = bounds
    return max(lo, min(lv, hi))


def _repair(data):
    import player_state as ps
    if not isinstance(data, dict):
        return []
    sig = _roster_lb_sig(data)
    meta = data.get('meta')
    if isinstance(meta, dict) and meta.get('multi_lb_roster_sig') == sig:
        return []
    fixed = []
    roster = data.get('roster') or []
    for unit in roster:
        if not isinstance(unit, dict):
            continue
        mid = unit.get('master_id')
        if not mid:
            continue
        raw_lv = unit.get('lb_level')
        try:
            lv = int(raw_lv or 0)
        except (TypeError, ValueError):
            lv = 0
        bounds = unit_lb_bounds(mid)
        if bounds is not None:
            lo, hi = bounds
            clamped = max(lo, min(lv, hi))
            if clamped != lv:
                unit['lb_level'] = clamped
                fixed.append(str(unit.get('instance_id')))
        elif lv < 1 and ps.limit_burst(mid):
            unit['lb_level'] = 1
            fixed.append(str(unit.get('instance_id')))
    if not roster or _lb_max_cache:
        data.setdefault('meta', {})['multi_lb_roster_sig'] = _roster_lb_sig(data)
    return fixed


def install(server):
    import sys
    import player_state as ps
    from functools import wraps

    global _installed
    if _installed:
        return
    _installed = True

    original = ps.limit_burst

    def limit_burst(master_id):
        row = original(master_id)
        if row is not None:
            return row
        lb_id = str((ps.unit_mst(str(master_id)) or {}).get(ps.LB_KEY) or '')
        if ',' not in lb_id:
            return None
        table = ps._load_ndjson('F_LIMITBURST_MST.ndjson', ps.LB_KEY)
        for part in lb_id.split(','):
            row = table.get(part.strip())
            if row is not None:
                return row
        return None

    ps.limit_burst = limit_burst
    for name in ('exvius_arena', 'ffbe_friends'):
        module = sys.modules.get(name)
        if module is None:
            try:
                module = __import__(name)
            except Exception:  # noqa: BLE001 - an optional module must not block the fix
                module = None
        if module is not None and getattr(module, 'limit_burst', None) is original:
            module.limit_burst = limit_burst

    orig_normalise = getattr(ps, '_normalise', None)
    if callable(orig_normalise) and not getattr(orig_normalise, '_jp_multi_lb_wrapped', False):
        def _wrapped_normalise(data, *args, **kwargs):
            res = orig_normalise(data, *args, **kwargs)
            try:
                _repair(res)
            except Exception as exc:  # noqa: BLE001 - guard must never break save loading
                print('JP multi-LB: _normalise repair skipped due to error: %s' % exc, flush=True)
            return res
        _wrapped_normalise._jp_multi_lb_wrapped = True
        ps._normalise = _wrapped_normalise

    # State.player may already exist when the overlay is installed. Repair
    # before its first projection or battle, including an account replacement.
    def on_first_use(original_fn):
        @wraps(original_fn)
        def wrapped(player, *args, **kwargs):
            if not getattr(player, '_jp_lb_checked', False):
                try:
                    before = (player.data.get('meta') or {}).get('multi_lb_roster_sig')
                    fixed = _repair(player.data)
                    after = (player.data.get('meta') or {}).get('multi_lb_roster_sig')
                    if fixed or after != before:
                        player.dirty = True
                    if after and after == _roster_lb_sig(player.data):
                        player._jp_lb_checked = True
                except Exception as exc:
                    print('JP multi-LB: first use repair skipped: %s' % exc, flush=True)
            return original_fn(player, *args, **kwargs)
        return wrapped

    for name in ('_unit_rows', 'battle_party'):
        method = getattr(ps.PlayerState, name, None)
        if callable(method):
            setattr(ps.PlayerState, name, on_first_use(method))
    print('JP multi-LB: CSV limit-burst ids resolved; repair on first use', flush=True)
