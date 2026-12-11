from __future__ import annotations

import jp_equip_recover as er

BASE_FAMILY_IDS = {
    '1100000500': frozenset({
        '1100000500', '1100000501', '1100000502', '1100000503', '1100000504', '1100000505',
        '1100000506', '1100000507', '1100000508', '1100000509', '1100000510', '1100000517',
        '1100000518', '1100000725', '1100000726', '1100000727', '1100000728', '1100000729',
    }),
    '1100000543': frozenset({
        '1100000543', '1100000544', '1100000545', '1100000546', '1100000547', '1100000548',
        '1100000549', '1100000550', '1100000551', '1100000552', '1100000553', '1100000554',
        '1100000555', '1100000705', '1100000706', '1100000707', '1100000708', '1100000709',
    }),
    '1100000562': frozenset({
        '1100000562', '1100000563', '1100000564', '1100000565', '1100000566', '1100000567',
        '1100000568', '1100000569', '1100000570', '1100000571', '1100000572', '1100000573',
        '1100000574', '1100000712', '1100000713', '1100000714', '1100000715', '1100000716',
    }),
    '1100000604': frozenset({
        '1100000604', '1100000605', '1100000606', '1100000607', '1100000608', '1100000609',
        '1100000610', '1100000611', '1100000612', '1100000613', '1100000614', '1100000615',
        '1100000616', '1100000631', '1100000632', '1100000633', '1100000634', '1100000635',
        '1100000735', '1100000736', '1100000737', '1100000738', '1100000739', '1100000750',
        '1100000751', '1100000752', '1100000753', '1100000754',
    }),
    '1100000672': frozenset({
        '1100000672', '1100000673', '1100000674', '1100000675', '1100000676', '1100000677',
        '1100000678', '1100000679', '1100000680', '1100000681', '1100000682', '1100000683',
        '1100000684', '1100000766', '1100000767', '1100000768', '1100000769', '1100000770',
    }),
    '1100000771': frozenset({
        '1100000771', '1100000772', '1100000773', '1100000774', '1100000775', '1100000776',
        '1100000777', '1100000778', '1100000779', '1100000780', '1100000781', '1100000782',
        '1100000783', '1100000802', '1100000803', '1100000804', '1100000805', '1100000806',
    }),
}

BASE_PID_ROWS = (
    (('960015000',), '1100000500', 1),
    (('960015017',), '1100000543', 1),
    (('960015034',), '1100000562', 1),
    (('960015051', '960015052'), '1100000604', 1),
    (('960015079',), '1100000672', 1),
    (('960015096',), '1100000771', 1),
)

UPPER_PID_ROWS = (
    ('960015115', '1209002020', ('1100000816', '1100000832'), 1),
    ('960015116', '1209002021', ('1100000817', '1100000833'), 1),
    ('960015117', '1209002022', ('1100000818', '1100000834'), 1),
    ('960015150', '1209002087', ('1100000822', '1100000835'), 1),
    ('960015151', '1209002088', ('1100000823', '1100000836'), 1),
    ('960015152', '1209002089', ('1100000824', '1100000837'), 1),
)

REQUIRED_EQUIP_IDS = tuple(BASE_FAMILY_IDS) + tuple(
    eid for _, _, eids, _ in UPPER_PID_ROWS for eid in eids
)

_LAST_CLOSURE: tuple[str, list[dict], dict[str, frozenset[str]]] | None = None


def _safe_int(value, default: int = 0) -> int:
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _load_equips(ps) -> dict:
    try:
        return ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
    except Exception:
        return {}


def _load_recipes(ps) -> list[dict]:
    try:
        tbl = ps._load_ndjson('F_RECIPE_MST.ndjson')
        rows = tbl.get('__rows__') if isinstance(tbl, dict) else None
        return rows if isinstance(rows, list) else []
    except Exception:
        return []


def master_ready(ps) -> bool:
    equips = _load_equips(ps)
    if er.master_incomplete(equips):
        return False
    return all(eid in equips for eid in REQUIRED_EQUIP_IDS)


def family_closures(ps) -> dict[str, frozenset[str]]:
    global _LAST_CLOSURE
    mst_dir = str(getattr(ps, 'MST_DIR', '') or '')
    rec_rows = _load_recipes(ps)
    if _LAST_CLOSURE is not None and _LAST_CLOSURE[0] == mst_dir and _LAST_CLOSURE[1] is rec_rows:
        return _LAST_CLOSURE[2]
    adj: dict[str, set[str]] = {}
    for row in rec_rows:
        if not isinstance(row, dict) or str(row.get('gak9Gb3N') or '') != '21':
            continue
        res_id = str(row.get('6uIYE15X') or '').strip()
        if not res_id.isdigit():
            continue
        for part in str(row.get('HS7V6Ww1') or '').split(','):
            segs = part.strip().split(':')
            if len(segs) >= 2 and segs[0].strip() == '21' and segs[1].strip().isdigit():
                adj.setdefault(segs[1].strip(), set()).add(res_id)
    out: dict[str, frozenset[str]] = {}
    for root, seed in BASE_FAMILY_IDS.items():
        seen = set(seed)
        queue = list(seen)
        while queue:
            cur = queue.pop()
            for nxt in adj.get(cur, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        out[root] = frozenset(seen)
    _LAST_CLOSURE = (mst_dir, rec_rows, out)
    return out


def equipment_totals(player) -> dict[str, int]:
    data = getattr(player, 'data', None)
    if not isinstance(data, dict):
        return {}
    totals = er._holdings(data)
    eg = data.get('exvius_equip_grow')
    if not isinstance(eg, dict):
        return totals
    seen_cids: set[str] = set()
    custom = eg.get('custom')
    if isinstance(custom, dict):
        for cid, entry in custom.items():
            cid_s = str(cid)
            if not isinstance(entry, dict):
                continue
            seen_cids.add(cid_s)
            base_id = str(entry.get('base_item_id') or '').strip()
            if base_id:
                totals[base_id] = totals.get(base_id, 0) + 1
    quarantine = eg.get('custom_quarantine')
    if isinstance(quarantine, dict):
        for cid, entry in quarantine.items():
            cid_s = str(cid)
            if cid_s in seen_cids or not isinstance(entry, dict):
                continue
            rec = entry.get('rec') if isinstance(entry.get('rec'), dict) else entry
            base_id = str((rec or {}).get('base_item_id') or '').strip()
            if base_id:
                seen_cids.add(cid_s)
                totals[base_id] = totals.get(base_id, 0) + 1
    run = eg.get('run')
    if isinstance(run, dict):
        run_cid = str(run.get('custom_id') or '').strip()
        if run_cid and run_cid not in seen_cids:
            base_id = str(run.get('base_item_id') or '').strip()
            if base_id:
                seen_cids.add(run_cid)
                totals[base_id] = totals.get(base_id, 0) + 1
    return totals


def recover_xenostone_counts(player, ps, offer_limits=None, state_file=None) -> bool:
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return False
    data = getattr(player, 'data', None)
    if not isinstance(data, dict):
        return False
    shop_cat = data.get('exvius_shop_catalogue')
    raw_counts = shop_cat.get('counts') if isinstance(shop_cat, dict) else None
    if not isinstance(raw_counts, dict) or not raw_counts:
        return False
    if not master_ready(ps):
        return False

    counts = dict(raw_counts)
    totals = equipment_totals(player)
    closures = family_closures(ps)
    limits = offer_limits if isinstance(offer_limits, dict) else {}
    changed = False

    for pids, root_id, default_limit in BASE_PID_ROWS:
        rem = sum(totals.get(eid, 0) for eid in closures[root_id])
        for pid in pids:
            old_count = _safe_int(counts.get(pid), 0)
            limit = _safe_int(limits.get(pid), default_limit)
            alloc = min(old_count, limit, rem) if old_count > 0 else 0
            rem = max(0, rem - alloc)
            if old_count > 0 and alloc < old_count:
                counts[pid] = alloc
                changed = True

    for pid, frag_id, equip_ids, default_limit in UPPER_PID_ROWS:
        old_count = _safe_int(counts.get(pid), 0)
        if old_count <= 0:
            continue
        owned = sum(totals.get(eid, 0) for eid in equip_ids) + int(player.item_count(20, frag_id))
        limit = _safe_int(limits.get(pid), default_limit)
        alloc = min(old_count, limit, owned)
        if alloc < old_count:
            counts[pid] = alloc
            changed = True

    if not changed:
        return False

    updated_cat = dict(shop_cat)
    updated_cat['counts'] = counts
    data['exvius_shop_catalogue'] = updated_cat
    player.dirty = True
    if state_file:
        try:
            player.save(state_file)
        except Exception:
            pass
    return True
