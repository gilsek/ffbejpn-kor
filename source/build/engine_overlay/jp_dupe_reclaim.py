import copy
import json
import os
from collections import Counter
from datetime import datetime, timezone

import jp_craft_recovery as jcr


BASE_CAPS = {
    '1100000500': 1,
    '1100000543': 1,
    '1100000562': 1,
    '1100000604': 2,
    '1100000672': 1,
    '1100000771': 1,
}


def _utc_now():
    return datetime.now(timezone.utc)


def _utc_stamp(dt=None):
    dt = dt or _utc_now()
    return dt.strftime('%Y%m%dT%H%M%SZ')


def build_capped_families(ps):
    closures = jcr.family_closures(ps)
    families = []
    for root, cap in BASE_CAPS.items():
        families.append({
            'family_id': f'xeno_base:{root}',
            'cap': int(cap),
            'ids': set(closures.get(root) or [root]),
        })
    for pid, frag_id, eids, limit in jcr.UPPER_PID_ROWS:
        families.append({
            'family_id': f'xeno_upper:{eids[0]}',
            'cap': int(limit),
            'ids': set(eids),
        })
    return families


def _custom_counts_by_base(data):
    eg = data.get('exvius_equip_grow') or {}
    seen = set()
    by_base = Counter()
    for section in ('custom', 'custom_quarantine'):
        entries = eg.get(section)
        if not isinstance(entries, dict):
            continue
        for cid, entry in entries.items():
            cid_s = str(cid)
            if cid_s in seen or not isinstance(entry, dict):
                continue
            seen.add(cid_s)
            bid = str(entry.get('base_item_id') or '')
            if bid:
                by_base[bid] += 1
    run = eg.get('run')
    if isinstance(run, dict):
        cid_s = str(run.get('custom_id') or '')
        bid = str(run.get('base_item_id') or '')
        if cid_s and cid_s not in seen and bid:
            by_base[bid] += 1
    return by_base


def _loadout_equip_counts(loadout):
    if not isinstance(loadout, dict):
        return Counter()
    normal = Counter(str(v) for v in (loadout.get('equipment') or {}).values() if str(v or '') not in ('', '0'))
    shifted = Counter(str(v) for v in (loadout.get('shift_equipment') or {}).values() if str(v or '') not in ('', '0'))
    return normal | shifted


def _max_deck_worn_counts(data):
    import jp_equip_grow
    return jp_equip_grow._max_deck_worn_counts(data, kind='equipment')


def _plus_level(equips, iid):
    row = equips.get(str(iid)) if isinstance(equips, dict) else None
    if not isinstance(row, dict):
        return 0
    try:
        return int(row.get('uj0xM8dH') or 0)
    except (TypeError, ValueError):
        return 0


def _equip_name(equips, iid):
    row = equips.get(str(iid)) if isinstance(equips, dict) else None
    if isinstance(row, dict):
        return str(row.get('f7f38222') or row.get('name') or iid)
    return str(iid)


def _unequip_excess_in_deck(work, ptype, p_obj, d_obj, target_ids, keep_by_id, roster_by_id, unequipped_log):
    did = str(d_obj.get('id'))
    active = str(p_obj.get('active_deck', '0'))
    is_active_normal = (ptype == '1' and did == active)
    member_ids = [
        str(m['instance_id'])
        for m in (d_obj.get('members') or [])
        if isinstance(m, dict) and m.get('instance_id') is not None
    ]
    member_set = set(member_ids)
    deck_equips = p_obj.get('deck_equips')
    saved_map = deck_equips.get(did) if isinstance(deck_equips, dict) else None

    slots_by_id = {}
    if isinstance(saved_map, dict):
        uids = list(saved_map.keys())
        for uid in member_ids:
            if uid not in saved_map and uid in roster_by_id:
                uids.append(uid)
        for uid in uids:
            uid_s = str(uid)
            loadout = saved_map.get(uid_s) if uid_s in saved_map else roster_by_id.get(uid_s)
            if not isinstance(loadout, dict):
                continue
            for field in ('equipment', 'shift_equipment'):
                eq = loadout.get(field)
                if not isinstance(eq, dict):
                    continue
                for slot, val in list(eq.items()):
                    iid = str(val or '')
                    if iid in target_ids:
                        slots_by_id.setdefault(iid, []).append((uid_s, field, str(slot), loadout))
    else:
        if is_active_normal:
            uids = [str(u.get('instance_id')) for u in (work.get('roster') or []) if isinstance(u, dict) and u.get('instance_id') is not None]
        else:
            uids = [uid for uid in member_ids if uid in roster_by_id]
        for uid_s in uids:
            loadout = roster_by_id.get(uid_s)
            if not isinstance(loadout, dict):
                continue
            for field in ('equipment', 'shift_equipment'):
                eq = loadout.get(field)
                if not isinstance(eq, dict):
                    continue
                for slot, val in list(eq.items()):
                    iid = str(val or '')
                    if iid in target_ids:
                        slots_by_id.setdefault(iid, []).append((uid_s, field, str(slot), loadout))

    for iid, entries in slots_by_id.items():
        allowed = keep_by_id.get(iid, 0)
        by_unit = {}
        for uid_s, field, slot, loadout in entries:
            by_unit.setdefault(uid_s, []).append((field, slot, loadout))
        if len(by_unit) <= allowed:
            continue
        def _unit_priority(uid_s):
            in_party = 1 if uid_s in member_set else 0
            is_act = 1 if is_active_normal else 0
            return (is_act, in_party, uid_s)
        ordered_units = sorted(by_unit.keys(), key=_unit_priority, reverse=True)
        to_strip = ordered_units[allowed:]
        for uid_s in to_strip:
            for field, slot, loadout in by_unit[uid_s]:
                loadout[field][slot] = '0'
                if is_active_normal and uid_s in roster_by_id:
                    r_eq = roster_by_id[uid_s].get(field)
                    if isinstance(r_eq, dict) and slot in r_eq:
                        r_eq[slot] = '0'
                unequipped_log.append({
                    'party_type': ptype,
                    'deck_id': did,
                    'unit_id': uid_s,
                    'form': field,
                    'slot': slot,
                    'item_id': iid,
                })


def _reclaim_on_clone(work, ps):
    equips = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
    families = build_capped_families(ps)
    custom_by_base = _custom_counts_by_base(work)
    bag_list = (work.get('inventory') or {}).get('equipment')
    if not isinstance(bag_list, list):
        bag_list = []

    bag_counts = Counter()
    for row in bag_list:
        if isinstance(row, dict):
            iid = str(row.get('item_id') or '')
            if iid and iid != '0':
                bag_counts[iid] = max(bag_counts[iid], int(row.get('count') or 0))

    max_worn = _max_deck_worn_counts(work)
    roster_by_id = {
        str(u['instance_id']): u
        for u in (work.get('roster') or [])
        if isinstance(u, dict) and u.get('instance_id') is not None
    }
    party_root = work.get('party') or {}
    parties = [('1', party_root)] + [
        (str(k), sp) for k, sp in (party_root.get('special') or {}).items() if isinstance(sp, dict)
    ]

    reclaimed_log = []
    unequipped_log = []
    warnings = []
    target_all_ids = set()
    for fam in families:
        target_all_ids.update(fam['ids'])

    for fam in families:
        ids = fam['ids']
        hard_cap = fam['cap']
        custom_cnt = sum(custom_by_base.get(iid, 0) for iid in ids)
        normal_cap = max(0, hard_cap - custom_cnt)

        present = [iid for iid in ids if bag_counts.get(iid, 0) > 0 or max_worn.get(iid, 0) > 0]
        if not present:
            continue

        total_bag = sum(bag_counts.get(iid, 0) for iid in present)
        total_worn = sum(max_worn.get(iid, 0) for iid in present)
        if total_bag <= normal_cap and total_worn <= normal_cap:
            continue

        present.sort(
            key=lambda iid: (_plus_level(equips, iid), 1 if max_worn.get(iid, 0) > 0 else 0, iid),
            reverse=True,
        )
        keep_by_id = {}
        rem_cap = normal_cap
        for iid in present:
            want = min(rem_cap, max(bag_counts.get(iid, 0), min(max_worn.get(iid, 0), rem_cap)))
            keep_by_id[iid] = want
            rem_cap -= want

        for ptype, p_obj in parties:
            if not isinstance(p_obj, dict):
                continue
            for d_obj in (p_obj.get('decks') or []):
                if isinstance(d_obj, dict) and d_obj.get('id') is not None:
                    _unequip_excess_in_deck(work, ptype, p_obj, d_obj, ids, keep_by_id, roster_by_id, unequipped_log)

        for iid in present:
            before_bag = bag_counts.get(iid, 0)
            after_bag = min(before_bag, keep_by_id.get(iid, 0))
            if after_bag != before_bag:
                reclaimed_log.append({
                    'family': fam['family_id'],
                    'iid': iid,
                    'name': _equip_name(equips, iid),
                    'before_bag': before_bag,
                    'after_bag': after_bag,
                    'reclaimed': before_bag - after_bag,
                    'max_deck_worn': max_worn.get(iid, 0),
                    'custom_cnt': custom_cnt,
                    'hard_cap': hard_cap,
                })
                bag_counts[iid] = after_bag

    if reclaimed_log:
        new_bag = []
        seen_bag = set()
        for row in bag_list:
            if not isinstance(row, dict):
                new_bag.append(row)
                continue
            iid = str(row.get('item_id') or '')
            if iid in target_all_ids:
                if iid in seen_bag:
                    continue
                seen_bag.add(iid)
                cnt = bag_counts.get(iid, 0)
                if cnt > 0:
                    row['count'] = cnt
                    new_bag.append(row)
            else:
                new_bag.append(row)
        inv = work.setdefault('inventory', {})
        inv['equipment'] = new_bag

    new_max_worn = _max_deck_worn_counts(work)
    for iid in target_all_ids:
        if new_max_worn.get(iid, 0) > bag_counts.get(iid, 0) and bag_counts.get(iid, 0) > 0:
            raise ValueError(f'post-check failed for {iid}: worn={new_max_worn[iid]} > bag={bag_counts[iid]}')

    return reclaimed_log, unequipped_log, warnings


def run(player, ps, *, load_path=None):
    if player is None or not isinstance(getattr(player, 'data', None), dict):
        return {'status': 'skipped', 'reason': 'no_player'}
    if isinstance(player.data.get('jp_dupe_reclaim'), dict) and player.data['jp_dupe_reclaim'].get('ran_at'):
        return {'status': 'skipped', 'reason': 'already_ran'}
    if not jcr.master_ready(ps):
        return {'status': 'skipped', 'reason': 'master_not_ready'}

    now = _utc_now()
    stamp = _utc_stamp(now)
    try:
        work = copy.deepcopy(player.data)
        reclaimed_log, unequipped_log, warnings = _reclaim_on_clone(work, ps)
        work['jp_dupe_reclaim'] = {
            'version': 1,
            'ran_at': now.isoformat(),
            'reclaimed': reclaimed_log,
            'unequipped_slots': unequipped_log,
            'warnings': warnings,
        }
    except Exception as exc:
        print(f'state: dupe reclaim aborted ({exc!r})', flush=True)
        return {'status': 'error', 'error': repr(exc)}

    if (reclaimed_log or unequipped_log) and load_path and os.path.isfile(load_path):
        bak_path = f'{load_path}.bak_pre_dupe_reclaim_{stamp}'
        try:
            with open(load_path, 'rb') as src, open(bak_path, 'wb') as dst:
                dst.write(src.read())
        except OSError as exc:
            print(f'state: dupe reclaim backup failed ({exc!r})', flush=True)
            return {'status': 'error', 'error': repr(exc)}

    player.data.clear()
    player.data.update(work)
    if reclaimed_log or unequipped_log:
        player.dirty = True
        total_reclaimed = sum(r['reclaimed'] for r in reclaimed_log)
        print(f'state: dupe reclaim removed {total_reclaimed} item(s), unequipped {len(unequipped_log)} slot(s)', flush=True)
        if load_path:
            rec_dir = os.path.join(os.path.dirname(load_path), 'recovery')
            try:
                os.makedirs(rec_dir, exist_ok=True)
                rec_path = os.path.join(rec_dir, f'equip-dupe-reclaim-{stamp}.json')
                with open(rec_path, 'w', encoding='utf-8') as f:
                    json.dump(work['jp_dupe_reclaim'], f, ensure_ascii=False, indent=2)
            except OSError:
                pass
    return {
        'status': 'ok',
        'reclaimed': reclaimed_log,
        'unequipped_slots': unequipped_log,
        'warnings': warnings,
    }
