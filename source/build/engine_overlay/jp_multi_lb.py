"""JP units with several Limit Bursts (2026-11-17).

JP F_UNIT_MST `PR2HIc71` (the unit's LB id) is a CSV for 94 units (NV forms: e.g. 100044707 ->
"100044700,100044701,100044702"). The engine's player_state.limit_burst() looks the whole string up in
F_LIMITBURST_MST, finds nothing, and every such unit is served `lb_level = 0`. Level 0 has no
F_LIMITBURST_LV_MST row, and BattleCharacter::reserveLimitBurstAction dereferences that null lookup
unguarded: the client crashed the moment such a unit's LB was activated (tablet 2026-11-17 16:22:13,
TFA mission 1110301, SIGSEGV at NULL+0x28 -- the same signature the engine documents for lb_level 0).

Every id in those CSVs has its own F_LIMITBURST_MST row and level rows from 1, so the first id stands
for the unit: the engine's level/exp bookkeeping uses that row, and the client reads the level for
whichever id it activates. The engine (ffbe_offline_modfix upstream) is NOT edited; install() replaces
player_state.limit_burst and the copies other modules imported by name, and repairs a roster that was
already written with level 0.
"""

import hashlib

_installed = False
_lb_max_cache = None


def _roster_lb_sig(data) -> str:
    """Fast SHA-1 signature over roster (master_id, lb_level, rarity) for boot fast-path."""
    roster = (data or {}).get('roster') or []
    parts = [
        f"{u.get('master_id')}:{u.get('lb_level')}:{u.get('rarity')}"
        for u in roster
        if isinstance(u, dict)
    ]
    return hashlib.sha1('|'.join(parts).encode('utf-8')).hexdigest()[:16]


def _lb_max_map():
    """Return {lb_id: max_lv} cached from F_LIMITBURST_LV_MST.ndjson (exception-safe)."""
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
    """Return (1, max_lb) for a unit with valid F_LIMITBURST_LV_MST rows, else None.

    Upper bound matches upstream exvius_actions_shops.py:728,770 and jp_battle_growth.py:85:
    min(F_LIMITBURST_LV_MST max across all CSV LB parts, F_UNIT_MST.ENwn42DV unit max LB lv).
    """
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
    """Clamp lb_level into [1, max_lb] when the unit has an LB; preserve 0 otherwise."""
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
    # Persist post-repair signature only when bounds were actually verified (or roster is empty)
    # so subsequent boots skip synchronously loading 16.5MB F_LIMITBURST_LV_MST.ndjson.
    if not roster or _lb_max_cache:
        data.setdefault('meta', {})['multi_lb_roster_sig'] = _roster_lb_sig(data)
    return fixed


def install(server):
    import sys
    import player_state as ps
    from ffbe_state import State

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
    for name in ('exvius_arena', 'ffbe_friends'):      # modules that imported the function by name
        module = sys.modules.get(name)
        if module is None:
            try:
                module = __import__(name)
            except Exception:  # noqa: BLE001 - an optional module must not block the fix
                module = None
        if module is not None and getattr(module, 'limit_burst', None) is original:
            module.limit_burst = limit_burst

    # Ensure every subsequent PlayerState.load() (account switch, backup restore, cloud sync)
    # also repairs out-of-range (0 or > max_lb) lb_level values without ever failing load.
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

    # A state loaded later goes through _wrapped_normalise; one already loaded is repaired here.
    fixed = []
    player = State.player
    if player is not None and isinstance(getattr(player, 'data', None), dict):
        before_sig = (player.data.get('meta') or {}).get('multi_lb_roster_sig')
        fixed = _repair(player.data)
        after_sig = (player.data.get('meta') or {}).get('multi_lb_roster_sig')
        if fixed or after_sig != before_sig:
            player.dirty = True
    print('JP multi-LB: CSV limit-burst ids resolved + lb_level bounds enforced; repaired %d unit(s)%s'
          % (len(fixed), ': ' + ','.join(fixed) if fixed else ''), flush=True)
