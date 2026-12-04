"""Dynamic NV / NV+ Companion & Friend Catalog overlay (2026-11-20).

Replaces the static sample list in friends.yaml with a category-browsable
catalog of all 507 playable NV / NV+ units (build/engine_overlay/jp_friend_catalog.json)
carrying full BiS presets (EX+3, max Lv 130/120, max LB, max pots/doors/EX stats,
STMR/TMR + BiS gear & materia for normal and Brave Shift forms, Vision Card,
and R3/L60 Esper).

Workflow in-game:
  * FriendSuggestScene (iAs67PhJ) serves the selected category's un-added units
    and syncs <FFBE_DATA>/friend_menu.json for the native category dropdown.
  * FriendRequest (j0A5vQd8) enforces native friend capacity (F_TEAM_LV_MST
    base Q7Lwvb9q + shop FriendCntAdd counts['friend']) and immediately accepts
    the requested unit as a full friend (type=1).
  * FriendDelete (a2d6omAy) removes the friend and returns it to the catalog's
    suggestion pool.
  * FriendSearch (3siZRSU4) finds any catalog unit by its 9-digit unit_id.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import time

_CATALOG: dict | None = None
_EX_META: dict | None = None
_INSTALLED = False

DATE_FMT = '%Y-%m-%d %H:%M:%S'
VCINFO_TAG = '9iW4xAFL'
VCINFO_LEGACY_TAG = '2MKHk9cg'
FRIEND_VC_LIST_TAG = 'Txkgy80q'      # FriendVisionCardInfoResponse (pairs with 56gJBnVh)
FRIEND_VC_DETAIL_TAG = 'E6F15aW2'    # FriendVisionCardInfoResponse(1) (pairs with 2vuhy0Ex)
FRIEND_VC_SUGGEST_TAG = 't6TEMSm0'   # FriendVisionCardInfoResponse(0, 5) (pairs with f6yGgCj2)
FRIEND_VC_SEARCH_TAG = '34gR2aD9'    # FriendVisionCardInfoResponse(0, 4) (pairs with 2K05IxtX)
FRIEND_LV_TAG = 'UaPBS5H0'
DEFAULT_CAT = 'nvp'
SELF_COMPANION_PREFIX = '99999000'
SELF_COMPANION_IDS = frozenset('%s%d' % (SELF_COMPANION_PREFIX, i) for i in range(1, 6))
REINFORCEMENT_SETTING_REQ = 'ZSq2y7EX'

# Official F_SEASON_EVENT_GROUP_FRIEND_LV_MST (Ver39_v5aCt9ne.dat) thresholds:
# Lv 1 (0..1), Lv 2 (2..3), Lv 3 (4..5), Lv 4 (6..7), Lv 5 (8..9),
# Lv 6 (10..14), Lv 7 (15..19), Lv 8 (20..24), Lv 9 (25..29), Lv 10 (30+).
_FRIEND_LV_THRESHOLDS = (
    (30, 10),
    (25, 9),
    (20, 8),
    (15, 7),
    (10, 6),
    (8, 5),
    (6, 4),
    (4, 3),
    (2, 2),
    (0, 1),
)


def _load_catalog() -> dict:
    global _CATALOG
    if _CATALOG is None:
        here = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(here, 'jp_friend_catalog.json')
        try:
            with open(path, encoding='utf-8') as fh:
                raw = json.load(fh)
            if not isinstance(raw, dict):
                raise ValueError('catalog root is not a dict')
        except (OSError, ValueError):
            raw = {'category_order': [{'id': DEFAULT_CAT, 'label': 'NV+ 전체', 'count': 0}], 'units': []}
        units = [u for u in (raw.get('units') or []) if isinstance(u, dict) and u.get('friend_id') is not None]
        by_id = {str(u['friend_id']): u for u in units}
        cats = [c for c in (raw.get('category_order') or []) if isinstance(c, dict) and 'id' in c and 'label' in c]
        cat_map = {c['id']: c['label'] for c in cats}
        _CATALOG = {
            'units': units,
            'by_id': by_id,
            'category_order': cats,
            'cat_labels': cat_map,
        }
    return _CATALOG


def _data_dir() -> str:
    env = os.environ.get('FFBE_DATA')
    if env:
        return env
    from ffbe_state import State
    player = State.player
    if player is not None and getattr(player, 'path', None):
        return os.path.dirname(os.path.abspath(str(player.path)))
    return os.path.dirname(os.path.abspath(__file__))


def _selected_cat() -> str:
    cat = _load_catalog()
    path = os.path.join(_data_dir(), 'friend_cat.txt')
    try:
        with open(path, encoding='utf-8') as fh:
            choice = fh.read().strip()
        if choice in cat['cat_labels']:
            return choice
    except OSError:
        pass
    cats = cat['category_order']
    return cats[0]['id'] if cats else DEFAULT_CAT


def _write_menu(state: dict) -> dict:
    cat = _load_catalog()
    selected = _selected_cat()
    rels = state.get('relations') or {}
    groups = []
    for meta in cat['category_order']:
        cid = meta['id']
        avail = sum(
            1 for u in cat['units']
            if cid in u.get('categories', ())
            and rels.get(str(u['friend_id']), {}).get('type', 0) == 0
        )
        groups.append({'id': cid, 'label': meta['label'], 'count': avail})
    payload = {
        'selected': selected,
        'selected_label': cat['cat_labels'].get(selected, 'NV+ 전체'),
        'groups': groups,
    }
    ddir = _data_dir()
    try:
        os.makedirs(ddir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=ddir, prefix='.friend_menu_', suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                json.dump(payload, fh, ensure_ascii=False)
            os.replace(tmp, os.path.join(ddir, 'friend_menu.json'))
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    except OSError:
        pass
    return payload


def _int(val, default: int = 0) -> int:
    try:
        return int(str(val))
    except (TypeError, ValueError):
        return default


def _state() -> dict:
    from ffbe_state import State
    cat = _load_catalog()
    by_id = cat['by_id']
    saved = State.player.data.get('exvius_friends')
    if not isinstance(saved, dict):
        return {'relations': {}}
    rels = saved.get('relations')
    if not isinstance(rels, dict):
        return {'relations': {}}
    clean = {}
    for fid, rel in rels.items():
        sfid = str(fid)
        if sfid in by_id and isinstance(rel, dict) and _int(rel.get('type'), 0) == 1:
            clean[sfid] = {'type': 1, 'favorite': 1 if _int(rel.get('favorite'), 0) else 0}
    return {'relations': clean}


def _save(state: dict) -> None:
    from ffbe_state import State
    # Preserve State.player.data['counts']['friend'] (FriendCntAdd shop expansions).
    # Accepted friends live solely in exvius_friends['relations'].
    State.player.data['exvius_friends'] = state
    State.player.dirty = True


def _capacity() -> int:
    import player_state as ps
    from ffbe_state import State
    p = State.player
    rank = _int((p.data.get('rank') or {}).get('level'), 1)
    lv_row = ps.team_level_mst(rank) or {}
    base = _int(lv_row.get('Q7Lwvb9q'), 30)
    ext = _int(lv_row.get('f14WH76D'), 100)
    added = max(0, _int((p.data.get('counts') or {}).get('friend'), 0))
    return min(base + added, base + ext)


def _vc_key(fid: str, vc_id: str) -> str:
    # No '-' inside key: ReinforcementResponse splits nQ1iAGf3 on '-' and takes field [1].
    return '%s_%s' % (fid, vc_id)


def _pack_slots(values: list) -> str:
    return '@'.join('%d-%s' % (i + 1, v) for i, v in enumerate(values))


def _load_ex_meta() -> dict:
    """Lazily cache per-series EX bonus stats, EX unlocked skills (LKfgs12C), and sublimated skills (7prvxi90)."""
    global _EX_META
    if _EX_META is not None:
        return _EX_META
    unit_series: dict[str, str] = {}
    series_skills: dict[str, list[tuple[int, str]]] = {}
    sub_recipes: dict[str, tuple[str, str]] = {}
    ex_stats_by_series: dict[str, list[tuple[int, int, int]]] = {}
    ex_sub_by_series: dict[str, list[tuple[int, str]]] = {}
    ex_skill_by_id: dict[str, str] = {}
    magic_ids: set[str] = set()
    try:
        import player_state as ps
        mst = ps._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B') or {}
        for uid, row in mst.items():
            if isinstance(row, dict):
                s = str(row.get('woghJa61') or '').strip()
                if s:
                    unit_series[str(uid)] = s
        for r in (ps._load_ndjson('F_UNIT_SERIES_LV_ACQUIRE_MST.ndjson', None).get('__rows__') or ()):
            if not isinstance(r, dict) or r.get('59kRbpKz') != '1':
                continue
            s = str(r.get('woghJa61') or '')
            ex_req = _int(r.get('f8vk4JrD'), 0)
            for field_name in ('1Zsh27mS', 'i6kc1jN0'):
                for sid in str(r.get(field_name) or '').split(','):
                    sid = sid.strip()
                    if sid and s:
                        series_skills.setdefault(s, []).append((ex_req, sid))
        for r in (ps._load_ndjson('F_SUBLIMATION_RECIPE_MST.ndjson', None).get('__rows__') or ()):
            if not isinstance(r, dict):
                continue
            rid = str(r.get('SJ56uhz2') or '')
            orig_sk = str(r.get('hxu12ZFS') or '')
            new_sk = str(r.get('Q1n9iYgz') or '')
            if rid and orig_sk and new_sk and r.get('59kRbpKz', '1') == '1':
                sub_recipes[rid] = (orig_sk, new_sk)
        for r in (ps._load_ndjson('F_UNIT_EX_BONUS_MST.ndjson', None).get('__rows__') or ()):
            if not isinstance(r, dict):
                continue
            s = str(r.get('woghJa61') or '')
            kind = _int(r.get('xm7c08IS'), 0)
            step = _int(r.get('upv38FtD'), 0)
            if not s:
                continue
            if 1 <= kind <= 6:
                val = _int(r.get('xHZj7Va5'), 0) * max(1, _int(r.get('es0Yun3Z'), 1))
                ex_stats_by_series.setdefault(s, []).append((kind - 1, val, step))
            elif kind == 7:
                bid = str(r.get('L3Nx1Jpb') or '').strip()
                aid = str(r.get('xHZj7Va5') or '').strip()
                if bid and aid:
                    ex_skill_by_id[bid] = aid
            elif kind == 8:
                rid = str(r.get('xHZj7Va5') or '')
                if rid:
                    ex_sub_by_series.setdefault(s, []).append((step, rid))
        magic_tbl = ps._load_ndjson('F_MAGIC_MST.ndjson', 'QV1HE7Wq') or {}
        magic_ids = {str(k) for k in magic_tbl}
    except Exception:
        pass
    _EX_META = {
        'unit_series': unit_series,
        'series_skills': series_skills,
        'sub_recipes': sub_recipes,
        'ex_stats': ex_stats_by_series,
        'ex_sub': ex_sub_by_series,
        'ex_skill_by_id': ex_skill_by_id,
        'magic_ids': magic_ids,
    }
    return _EX_META


def _friend_ex_fields(uid: str, nv_ex: int, lv: int) -> tuple[list[int], str, str, str]:
    meta = _load_ex_meta()
    series = meta['unit_series'].get(uid, '')
    exbonus = [0] * 6
    if series:
        for idx, val, _step in meta['ex_stats'].get(series, ()):
            exbonus[idx] += val
    skills = []
    seen_sk = set()
    if series:
        for ex_req, sid in meta['series_skills'].get(series, ()):
            if ex_req <= nv_ex and sid not in seen_sk:
                seen_sk.add(sid)
                skills.append('0:' + sid)
    subs = []
    seen_sub = set()
    if series:
        for _step, rid in meta['ex_sub'].get(series, ()):
            pair = meta['sub_recipes'].get(rid)
            if pair and pair not in seen_sub:
                seen_sub.add(pair)
                subs.append('2:%s:%s' % pair)
    limit_ex = '10'
    return exbonus, ','.join(skills), ','.join(subs), limit_ex


def _reinforce_row(entry: dict, tab: str = '1') -> dict:
    import player_state as ps
    fid = str(entry.get('friend_id') or '')
    uid = str(entry.get('master_id') or '')
    lv = _int(entry.get('level'), 1)
    instance_id = fid + '1'

    equip_wire = _pack_slots(entry.get('equipment') or [])
    if entry.get('shift_equipment'):
        equip_wire += '|' + _pack_slots(entry.get('shift_equipment') or [])

    mat_wire = _pack_slots(entry.get('abilities') or [])
    if entry.get('shift_abilities'):
        mat_wire += '|' + _pack_slots(entry.get('shift_abilities') or [])

    try:
        import jp_multi_lb
        lb_lv = jp_multi_lb.clamp_lb_level(uid, entry.get('lb_level'))
    except Exception:
        lb_lv = _int(entry.get('lb_level'), 0)
        if lb_lv < 1 and ps.limit_burst(uid):
            lb_lv = 1

    row = {
        'm3Wghr1j': fid,
        '9qh17ZUf': str(entry.get('display_name') or ''),
        'n69quiCJ': str(entry.get('emblem_id') or 0),
        'og2GHy49': instance_id,
        ps.UNIT_KEY: uid,
        '10fNKueF': str(lv),
        ps.TEAM_NEED_EXP: '0',
        'X9ABM7En': '0',
        'a71oxzCH': str(lb_lv),
        'EXf5G3Mk': '0',
        '80NUYFMJ': mat_wire,
        '93Y6evuT': equip_wire,
        'Y58ENcB4': tab,
        'L8d0fqpT': str(entry.get('rank') or 200),
        'f8vk4JrD': str(entry.get('nv_ex_level') or 3),
    }

    esper = _int(entry.get('esper'), 0)
    if esper:
        erar = _int(entry.get('esper_rarity'), 3)
        elv = _int(entry.get('esper_level'), 60)
        bst = ps.beast_stats(esper, erar, elv)
        if bst and any(bst):
            row['XZ4Kh7Ic'] = ','.join(str(v) for v in ([esper, erar, elv] + list(bst)))

    vc_id = str(entry.get('vision_card') or '')
    if vc_id:
        row['5giCMUd2'] = vc_id
        row['nQ1iAGf3'] = '0-' + _vc_key(fid, vc_id)

    base_stats = ps.unit_stats(uid, lv)
    pots = entry.get('pots') or [0] * 6
    doors = entry.get('doors') or [0] * 6
    ex_st = entry.get('ex_stats') or [0] * 6
    exbonus, skill_open, sub_skills, limit_ex = _friend_ex_fields(
        uid, _int(entry.get('nv_ex_level'), 3), lv
    )
    for idx, tok in enumerate(ps.STAT_TOKENS):
        row[tok] = '%d-%d-%d-%d-%d' % (base_stats[idx], pots[idx], doors[idx], ex_st[idx], exbonus[idx])
    if skill_open:
        row['LKfgs12C'] = skill_open
    if sub_skills:
        row['7prvxi90'] = sub_skills
    if limit_ex:
        row['P8S2IV7C'] = limit_ex

    row['9Tbns0eI'] = fid
    return row


def _vc_info_row(entry: dict, tab: str = '1') -> dict | None:
    vc_id = str(entry.get('vision_card') or '')
    if not vc_id:
        return None
    fid = str(entry['friend_id'])
    vc_lv = max(1, _int(entry.get('vision_card_lv'), 1))
    return {
        '5giCMUd2': vc_id,
        'gXb32xzQ': _vc_key(fid, vc_id),
        'm3Wghr1j': fid,
        'og2GHy49': fid + '1',
        'Y58ENcB4': tab,
        '7wV3QZ80': str(vc_lv),
        'B6H34Mea': '0',
        'X9ABM7En': '0',
    }


def _friend_list_row(entry: dict, relation: dict, category: int, now: str) -> dict:
    row = _reinforce_row(entry)
    row.update({
        'K3BV17gk': str(category),
        'Utx8P1Qo': '10',
        '4p8h7i9g': now,
        'G8mtXbf6': now,
        'X6jT6zrQ': '',
        '8zE6w9RP': str(1 if _int(relation.get('favorite'), 0) else 0),
    })
    return row


def _accepted_entries(state: dict) -> list[tuple[dict, dict]]:
    cat = _load_catalog()
    by_id = cat['by_id']
    rels = state.get('relations') or {}
    out = []
    # Preserve catalog sort order for accepted friends
    for entry in cat['units']:
        fid = str(entry['friend_id'])
        rel = rels.get(fid)
        if rel and rel.get('type') == 1 and fid in by_id:
            out.append((entry, rel))
    return out


def _suggest_entries(state: dict, selected_cat: str) -> list[dict]:
    cat = _load_catalog()
    rels = state.get('relations') or {}
    return [
        u for u in cat['units']
        if selected_cat in u.get('categories', ())
        and rels.get(str(u['friend_id']), {}).get('type', 0) == 0
    ]


def _vc_rows(entries: list[dict], tab: str = '1') -> list[dict]:
    known: dict[tuple[str, str], dict] = {}
    for entry in entries:
        vrow = _vc_info_row(entry, tab=tab)
        if vrow is not None:
            known[(str(vrow.get('Y58ENcB4') or '1'), str(vrow['gXb32xzQ']))] = vrow
    return list(known.values())


def _attach_vc_rows(out: dict, tag: str, rows: list[dict]) -> None:
    known: dict[tuple[str, str], dict] = {}
    for vrow in rows:
        if isinstance(vrow, dict) and vrow.get('gXb32xzQ'):
            known[(str(vrow.get('Y58ENcB4') or '1'), str(vrow['gXb32xzQ']))] = vrow
    if known:
        out[tag] = list(known.values())
    else:
        out.pop(tag, None)


def _attach_vc_tag(out: dict, tag: str, entries: list[dict]) -> None:
    _attach_vc_rows(out, tag, _vc_rows(entries) if entries else [])


def _slot_values(raw, size: int = 6) -> list[str]:
    if isinstance(raw, dict):
        return [str(raw.get(str(i), raw.get(i, '0')) or '0') for i in range(1, size + 1)]
    if isinstance(raw, list):
        vals = [str(v or '0') for v in raw]
        return (vals + ['0'] * size)[:size]
    return ['0'] * size


def _materia_values(raw) -> list[str]:
    if isinstance(raw, list):
        vals = [str(v or '0') for v in raw]
        return vals if len(vals) >= 4 else vals + ['0'] * (4 - len(vals))
    if isinstance(raw, dict):
        top = max((int(k) for k in raw if str(k).isdigit()), default=4)
        size = max(4, top)
        return [str(raw.get(str(i), raw.get(i, '0')) or '0') for i in range(1, size + 1)]
    return ['0'] * 4


def _resolve_owned_vc(raw_val, by_uid: dict[str, dict], by_mid: dict[str, dict]) -> dict | None:
    text = str(raw_val or '').strip()
    if not text or text in ('0', '0-0'):
        return None
    parts = [p.strip() for p in text.split('-') if p.strip() and p.strip() != '0']
    if not parts:
        return None
    for tok in parts:
        vc = by_uid.get(tok)
        if vc is not None:
            return vc
    for tok in parts:
        vc = by_mid.get(tok)
        if vc is not None:
            return vc
    return None


def _custom_weapon_wire(customs: dict, eq_ids: list[str]) -> str:
    if not isinstance(customs, dict) or not customs:
        return ''
    seen: set[str] = set()
    entries: list[str] = []
    for raw_id in eq_ids:
        cid = str(raw_id or '').strip()
        if not cid or cid == '0' or cid in seen or cid not in customs:
            continue
        seen.add(cid)
        rec = customs.get(cid)
        if not isinstance(rec, dict):
            continue
        base_id = str(rec.get('base_item_id') or '').strip()
        if not base_id:
            continue
        parts = [cid, base_id]
        for tok in str(rec.get('ex_learn') or '').split(','):
            tok = tok.strip()
            if ':' in tok:
                stype, aid = tok.split(':', 1)
                stype, aid = stype.strip(), aid.strip()
                if stype.isdigit() and aid.isdigit() and int(aid) > 0:
                    parts.append('%s@%s' % (stype, aid))
        entries.append(':'.join(parts))
    return ','.join(entries)


def self_companion_entries(player=None) -> list[dict]:
    """Build up to 5 self-companion entries from special_party('7') deck 0 (slots 0..4 -> tabs 1..5).

    Synthetic IDs '999990001'..'999990005' are never stored in exvius_friends['relations'] or
    returned by load_friends().
    """
    import player_state as ps
    if player is None:
        from ffbe_state import State
        player = State.player
    if player is None or not isinstance(getattr(player, 'data', None), dict):
        return []
    data = player.data
    special7 = ((data.get('party') or {}).get('special') or {}).get('7')
    if not isinstance(special7, dict) or not special7.get('user_edited'):
        return []
    decks = special7.get('decks') or []
    deck0 = next((d for d in decks if isinstance(d, dict) and str(d.get('id')) == '0'), None)
    if deck0 is None:
        return []
    members = deck0.get('members') or []
    if not members:
        return []

    raw_units = data.get('roster')
    if isinstance(raw_units, list):
        roster_by_id = {
            str(u.get('instance_id')): u
            for u in raw_units
            if isinstance(u, dict) and u.get('instance_id') is not None
        }
    elif isinstance(data.get('units'), dict):
        roster_by_id = {str(k): v for k, v in data['units'].items() if isinstance(v, dict)}
    else:
        roster_by_id = {}

    vc_by_uid: dict[str, dict] = {}
    vc_by_mid: dict[str, dict] = {}
    raw_vcs = data.get('vision_cards')
    vc_iter = raw_vcs.values() if isinstance(raw_vcs, dict) else (raw_vcs or ())
    for vc in vc_iter:
        if not isinstance(vc, dict):
            continue
        vid = str(vc.get('vc_id') or '').strip()
        uvid = str(vc.get('user_vc_id') or '').strip()
        if uvid:
            vc_by_uid[uvid] = vc
        if vid and vid not in vc_by_mid:
            vc_by_mid[vid] = vc

    beasts_by_id: dict[str, dict] = {}
    raw_beasts = data.get('beasts')
    if isinstance(raw_beasts, dict):
        beasts_by_id = {str(k): v for k, v in raw_beasts.items() if isinstance(v, dict)}
    elif isinstance(raw_beasts, list):
        for b in raw_beasts:
            if isinstance(b, dict) and b.get('esper_id') is not None:
                beasts_by_id[str(b['esper_id'])] = b

    deck0_equips = (special7.get('deck_equips') or {}).get('0')
    if not isinstance(deck0_equips, dict):
        deck0_equips = {}
    deck0_bs = deck0.get('brave_shift') if isinstance(deck0.get('brave_shift'), dict) else {}
    beast_deck0 = (special7.get('beast_decks') or {}).get('0')
    customs = ((data.get('exvius_equip_grow') or {}).get('custom') or {})
    sub_block = data.get('exvius_sublimation') or {}
    sub_skills_map = sub_block.get('skills') or {}
    sub_slots_map = sub_block.get('slots') or {}
    exbonus_units = (data.get('exvius_exbonus') or {}).get('units') or {}

    player_name = str(((data.get('identity') or {}).get('handle_name')) or 'Rain')
    emblem_id = _int((data.get('profile') or {}).get('player_emblem_id'), 0)
    rank = max(1, _int((data.get('rank') or {}).get('level'), 1))
    meta = _load_ex_meta()

    out: list[dict] = []
    seen_slots: set[int] = set()
    ordered_members = sorted(
        (m for m in members if isinstance(m, dict)),
        key=lambda m: _int(m.get('disp_order'), 99),
    )
    for member in ordered_members:
        slot = _int(member.get('disp_order'), -1)
        if not (0 <= slot < 5) or slot in seen_slots:
            continue
        iid = str(member.get('instance_id') or member.get('id') or '').strip()
        unit = roster_by_id.get(iid)
        if unit is None:
            continue
        uid = str(unit.get('master_id') or '').strip()
        if not uid:
            continue
        seen_slots.add(slot)

        fid = '%s%d' % (SELF_COMPANION_PREFIX, slot + 1)
        tab = str(slot + 1)
        synth_uid = fid + '1'
        display_name = '%s [슬롯%d]' % (player_name, slot + 1)

        lv = max(1, _int(unit.get('level'), 1))
        nv_ex = _int(unit.get('nv_ex_level'), 0)
        limit_ex = _int(unit.get('limit_ex_lv'), 0)
        try:
            import jp_multi_lb
            lb_lv = jp_multi_lb.clamp_lb_level(uid, unit.get('lb_level'))
        except Exception:
            lb_lv = _int(unit.get('lb_level'), 0)
            if lb_lv < 1 and ps.limit_burst(uid):
                lb_lv = 1
        lb_exp = _int(unit.get('lb_exp'), 0)

        raw_deck_loadout = deck0_equips.get(iid)
        if isinstance(raw_deck_loadout, dict):
            loadout = dict(unit)
            loadout.update(raw_deck_loadout)
        else:
            loadout = unit
        norm_vc = _resolve_owned_vc(loadout.get('vision_card'), vc_by_uid, vc_by_mid)
        shift_vc_cand = _resolve_owned_vc(loadout.get('shift_vision_card'), vc_by_uid, vc_by_mid)
        has_shift = bool(
            loadout.get('shift_equipment')
            or loadout.get('shift_materia')
            or shift_vc_cand is not None
        )
        eq_norm = _slot_values(loadout.get('equipment'), 6)
        eq_bs = _slot_values(loadout.get('shift_equipment'), 6) if has_shift else []
        equip_wire = _pack_slots(eq_norm)
        if has_shift:
            equip_wire += '|' + _pack_slots(eq_bs)

        mat_norm = _materia_values(loadout.get('materia'))
        mat_wire = _pack_slots(mat_norm)
        if has_shift:
            mat_bs = _materia_values(loadout.get('shift_materia'))
            mat_wire += '|' + _pack_slots(mat_bs)

        row: dict[str, str] = {
            'm3Wghr1j': fid,
            '9qh17ZUf': display_name,
            'n69quiCJ': str(emblem_id),
            'og2GHy49': synth_uid,
            ps.UNIT_KEY: uid,
            '10fNKueF': str(lv),
            ps.TEAM_NEED_EXP: '0',
            'X9ABM7En': '0',
            'a71oxzCH': str(lb_lv),
            'EXf5G3Mk': str(lb_exp),
            '80NUYFMJ': mat_wire,
            '93Y6evuT': equip_wire,
            'Y58ENcB4': tab,
            'L8d0fqpT': str(rank),
            'f8vk4JrD': str(nv_ex),
            'P8S2IV7C': str(limit_ex),
        }

        for token, point in zip(('f17L8wuX', 'o6m7L38B'), unit.get('affinity_points') or ()):
            if str(point).isdigit():
                row[token] = str(point)

        base_stats = ps.unit_stats(uid, lv)
        pots = unit.get('stat_pots') or [0] * 6
        doors = unit.get('stat_doors') or [0] * 6
        ex_st = ps.unit_ex_stats(unit)
        exbonus = unit.get('exbonus_stats') or [0] * 6
        if not any(exbonus):
            eb_details = (exbonus_units.get(iid) or {}).get('details')
            if isinstance(eb_details, dict) and eb_details:
                exbonus = ps.exbonus_status_bonus(uid, eb_details)
        for idx, tok in enumerate(ps.STAT_TOKENS):
            row[tok] = '%d-%d-%d-%d-%d' % (
                _int(base_stats[idx], 0),
                _int(pots[idx], 0),
                _int(doors[idx], 0),
                _int(ex_st[idx], 0),
                _int(exbonus[idx], 0),
            )

        # EX unlocked skills (LKfgs12C): series NV-EX level unlocks + acquired EX-bonus kind-7 skills
        series = meta['unit_series'].get(uid, '')
        unlocked_skills: list[str] = []
        seen_sk: set[str] = set()
        if series:
            for ex_req, sid in meta['series_skills'].get(series, ()):
                if ex_req <= nv_ex and sid not in seen_sk:
                    seen_sk.add(sid)
                    unlocked_skills.append('0:' + sid)
        eb_details = (exbonus_units.get(iid) or {}).get('details')
        if isinstance(eb_details, dict):
            for bid, cnt in eb_details.items():
                if _int(cnt, 0) > 0:
                    aid = meta['ex_skill_by_id'].get(str(bid))
                    if aid and aid not in seen_sk:
                        seen_sk.add(aid)
                        unlocked_skills.append('0:' + aid)
        if unlocked_skills:
            row['LKfgs12C'] = ','.join(unlocked_skills)

        # Sublimation / Crown awakenings (7prvxi90) & slot bitmask (T9Apq5fS)
        unit_subs = sub_skills_map.get(iid)
        if isinstance(unit_subs, dict) and unit_subs:
            sub_parts = []
            magic_ids = meta['magic_ids']
            for root_id, new_id in unit_subs.items():
                r_s, n_s = str(root_id or '').strip(), str(new_id or '').strip()
                if r_s and n_s:
                    stype = '1' if r_s in magic_ids else '2'
                    sub_parts.append('%s:%s:%s' % (stype, r_s, n_s))
            if sub_parts:
                row['7prvxi90'] = ','.join(sub_parts)
        if iid in sub_slots_map:
            row['T9Apq5fS'] = str(_int(sub_slots_map[iid], 0))

        # Brave Shift starting form flag (w1JG7i9j)
        if iid in deck0_bs:
            bs_flag = _int(deck0_bs.get(iid), 0)
        elif 'brave_shift' in loadout:
            bs_flag = _int(loadout.get('brave_shift'), 0)
        else:
            bs_flag = _int(unit.get('brave_shift'), 0)
        if bs_flag == 1:
            row['w1JG7i9j'] = '%s:1' % synth_uid

        if loadout.get('skin_id') not in (None, ''):
            row['2c8nqLrM'] = str(loadout['skin_id'])

        # Item World custom weapon abilities (7yPoWe4Z) across normal & shift equipment
        cw_wire = _custom_weapon_wire(customs, eq_norm + eq_bs)
        if cw_wire:
            row['7yPoWe4Z'] = cw_wire

        # Esper & Esper Board (XZ4Kh7Ic + Th31onuv; never set i5pd8xr3)
        esper_id = 0
        if isinstance(beast_deck0, list) and slot < len(beast_deck0):
            esper_id = _int(beast_deck0[slot], 0)
        elif isinstance(beast_deck0, dict):
            esper_id = _int(beast_deck0.get(str(slot), beast_deck0.get(slot)), 0)
        if esper_id > 0:
            beast = beasts_by_id.get(str(esper_id))
            if beast is not None:
                erar = max(1, _int(beast.get('rarity'), 1))
                elv = max(1, _int(beast.get('level'), 1))
                bst = ps.beast_stats(esper_id, erar, elv)
                if bst and any(bst):
                    row['XZ4Kh7Ic'] = ','.join(str(v) for v in ([esper_id, erar, elv] + list(bst)))
                    board = str(beast.get('board') or '').strip()
                    if board:
                        row['Th31onuv'] = board

        # Companion Vision Cards (9iW4xAFL) with synthetic keys f'{fid}_0' / f'{fid}_1'
        vc_rows: list[dict] = []
        shift_vc = shift_vc_cand if has_shift else None
        if norm_vc is not None:
            vc_rows.append({
                '5giCMUd2': str(norm_vc['vc_id']),
                'gXb32xzQ': '%s_0' % fid,
                'm3Wghr1j': fid,
                'og2GHy49': synth_uid,
                'Y58ENcB4': tab,
                '7wV3QZ80': str(max(1, _int(norm_vc.get('level'), 1))),
                'B6H34Mea': str(_int(norm_vc.get('exp'), 0)),
                'X9ABM7En': str(_int(norm_vc.get('total_exp'), 0)),
            })
        if shift_vc is not None:
            vc_rows.append({
                '5giCMUd2': str(shift_vc['vc_id']),
                'gXb32xzQ': '%s_1' % fid,
                'm3Wghr1j': fid,
                'og2GHy49': synth_uid,
                'Y58ENcB4': tab,
                '7wV3QZ80': str(max(1, _int(shift_vc.get('level'), 1))),
                'B6H34Mea': str(_int(shift_vc.get('exp'), 0)),
                'X9ABM7En': str(_int(shift_vc.get('total_exp'), 0)),
            })
        if norm_vc is not None and shift_vc is not None:
            row['5giCMUd2'] = str(norm_vc['vc_id'])
            row['nQ1iAGf3'] = '0-%s_0|0-%s_1' % (fid, fid)
        elif norm_vc is not None:
            row['5giCMUd2'] = str(norm_vc['vc_id'])
            row['nQ1iAGf3'] = '0-%s_0' % fid
        elif shift_vc is not None:
            row['5giCMUd2'] = str(shift_vc['vc_id'])
            row['nQ1iAGf3'] = '0-0|0-%s_1' % fid

        # 9Tbns0eI commits the object on client readParam — keep it last.
        row['9Tbns0eI'] = fid
        out.append({
            'slot': slot,
            'tab': tab,
            'friend_id': fid,
            'instance_id': synth_uid,
            'source_instance_id': iid,
            'master_id': uid,
            'level': lv,
            'display_name': display_name,
            'row': row,
            'vc_rows': vc_rows,
        })
    return out


def _self_detail_row(entry: dict, category: int, now: str) -> dict:
    row = dict(entry['row'])
    owner = row.pop('9Tbns0eI', entry['friend_id'])
    row.update({
        'K3BV17gk': str(category),
        'Utx8P1Qo': '10',
        '4p8h7i9g': now,
        'G8mtXbf6': now,
        'X6jT6zrQ': '',
        '8zE6w9RP': '0',
    })
    row['9Tbns0eI'] = owner
    return row


def _ope(out: dict, deleted: str = '') -> dict:
    out['I53AVzSo'] = [{'0j67QHm1': '', '0NVFk2fD': deleted, 'H4zD2IQ5': '-1'}]
    return out


def _monthly_pass_friend_bonus() -> int:
    """Return F_LIMITED_PASS_MST.yn38A09g (+7 Friend Lv) when Monthly Pass is active."""
    try:
        from ffbe_state import State
        player = State.player
        if player is None or not isinstance(getattr(player, 'data', None), dict):
            return 0
        mp = player.data.get('jp_monthly_pass')
        if isinstance(mp, dict) and int(mp.get('end_ts') or 0) > int(time.time()):
            return 7
    except Exception:
        pass
    return 0


def _friend_lv(state: dict) -> int:
    cnt = sum(1 for r in ((state or {}).get('relations') or {}).values() if r.get('type') == 1)
    lv = 1
    for low, lvl in _FRIEND_LV_THRESHOLDS:
        if cnt >= low:
            lv = lvl
            break
    return min(10, lv + _monthly_pass_friend_bonus())


def friend_bonus_pct(state: dict | None = None) -> tuple[int, int]:
    """(quest gil %, unit EXP %) granted by the current Friend Lv.

    F_SEASON_EVENT_GROUP_FRIEND_LV_MST effects: quest gil +10..60% (Lv1 10, +5 per
    level, Lv10 60) and quest unit EXP +5..50% (5 * Lv, capped at 50).
    `state` defaults to the accepted-friend state used by `_friend_lv_row`.
    """
    if state is None:
        state = _state()
    lv = _friend_lv(state)
    gil_pct = 60 if lv >= 10 else 5 * (lv + 1)
    exp_pct = min(50, 5 * lv)
    return gil_pct, exp_pct


def _friend_lv_row(state: dict) -> dict:
    cnt = sum(1 for r in (state.get('relations') or {}).values() if r.get('type') == 1)
    lv = _friend_lv(state)
    return {
        '7oi9fet2': str(lv),   # UserFriendLvInfo::m_friendLv (1..10, never 0)
        'Ey50pR6I': str(cnt),  # UserFriendLvInfo::m_reinforceCnt
        'AH3JW1Ds': str(cnt),  # UserFriendLvInfo::m_judgeReinforceCnt
    }


def _target(req: dict) -> str:
    node = (req.get('I53AVzSo') or [{}])[0] if isinstance(req.get('I53AVzSo'), list) and req.get('I53AVzSo') else {}
    return str((node or {}).get('m3Wghr1j') or '')


def _writable() -> bool:
    from ffbe_state import State
    return State.player is not None and State.player.mode != 'frozen'


def _refuse(spec, reason: str) -> dict:
    from ffbe_state import _note
    _note('jp_friends: refused: ' + reason)
    return dict(spec) if isinstance(spec, dict) else {}


def _now() -> str:
    return time.strftime(DATE_FMT, time.gmtime())


def friend_suggest(spec, req):
    state = _state()
    _write_menu(state)
    selected = _selected_cat()
    cands = _suggest_entries(state, selected)
    now = _now()
    out = dict(spec) if isinstance(spec, dict) else {}
    out['f6yGgCj2'] = [_friend_list_row(u, {}, 5, now) for u in cands]
    _attach_vc_tag(out, FRIEND_VC_SUGGEST_TAG, cands)
    out[FRIEND_LV_TAG] = [_friend_lv_row(state)]
    return _ope(out)


def friend_list(spec, req):
    state = _state()
    _write_menu(state)
    accepted = _accepted_entries(state)
    now = _now()
    out = dict(spec) if isinstance(spec, dict) else {}
    out['56gJBnVh'] = [_friend_list_row(u, rel, 1, now) for u, rel in accepted]
    out['hZR64mDe'] = []
    out['9Qt5cI0n'] = []
    _attach_vc_tag(out, FRIEND_VC_LIST_TAG, [u for u, _ in accepted])
    out[FRIEND_LV_TAG] = [_friend_lv_row(state)]
    return _ope(out)


def _populate_all_tab_reinforcements(out: dict, by_tab: dict[str, dict], acc_units: list[dict]) -> None:
    out.pop('9Tp2fiyB', None)
    out.pop(VCINFO_TAG, None)
    out.pop(VCINFO_LEGACY_TAG, None)

    slot1 = by_tab.get('1')
    pzf_rows = ([dict(slot1['row'])] if slot1 is not None else []) + [_reinforce_row(u, tab='1') for u in acc_units]
    tab1_vc = (list(slot1['vc_rows']) if slot1 is not None else []) + _vc_rows(acc_units, tab='1')
    out['pzf5se6V'] = pzf_rows
    _attach_vc_rows(out, VCINFO_TAG, tab1_vc)

    extra_rows: list[dict] = []
    extra_vc: list[dict] = []
    for tab in ('2', '3', '4', '5'):
        entry = by_tab.get(tab)
        if entry is not None:
            extra_rows.append(dict(entry['row']))
            extra_vc.extend(entry['vc_rows'])
        extra_rows.extend(_reinforce_row(u, tab=tab) for u in acc_units)
        extra_vc.extend(_vc_rows(acc_units, tab=tab))
    if extra_rows:
        out['9Tp2fiyB'] = extra_rows
    _attach_vc_rows(out, VCINFO_LEGACY_TAG, extra_vc)


def friend_reinforcements(spec, req):
    state = _state()
    _write_menu(state)
    accepted = _accepted_entries(state)
    acc_units = [u for u, _ in accepted]
    self_entries = self_companion_entries()
    by_tab = {e['tab']: e for e in self_entries}

    node = (
        (req.get('I53AVzSo') or [{}])[0]
        if isinstance(req, dict) and isinstance(req.get('I53AVzSo'), list) and req.get('I53AVzSo')
        else {}
    )
    req_tab = str((node or {}).get('Y58ENcB4') or '').strip()

    now = _now()
    out = dict(spec) if isinstance(spec, dict) else {}

    if req_tab in ('1', '2', '3', '4', '5'):
        out.pop('9Tp2fiyB', None)
        out.pop(VCINFO_TAG, None)
        out.pop(VCINFO_LEGACY_TAG, None)
        entry = by_tab.get(req_tab)
        pzf_rows = ([dict(entry['row'])] if entry is not None else []) + [
            _reinforce_row(u, tab=req_tab) for u in acc_units
        ]
        vc_rows = (list(entry['vc_rows']) if entry is not None else []) + _vc_rows(acc_units, tab=req_tab)
        out['pzf5se6V'] = pzf_rows
        _attach_vc_rows(out, VCINFO_TAG, vc_rows)
    else:
        # Full load / MissionEnd refresh (req_tab == '-1' or omitted):
        # Tab 1 goes in pzf5se6V + 9iW4xAFL (clearing); Tabs 2..5 ride 9Tp2fiyB + 2MKHk9cg (non-clearing).
        _populate_all_tab_reinforcements(out, by_tab, acc_units)

    out['56gJBnVh'] = [_friend_list_row(u, rel, 1, now) for u, rel in accepted]
    _attach_vc_tag(out, FRIEND_VC_LIST_TAG, acc_units)
    out[FRIEND_LV_TAG] = [_friend_lv_row(state)]
    return _ope(out)


def reinforcement_setting(spec, req):
    """ReinforcementSettingRequest (ZSq2y7EX): return updated reinforcements + LhVz6aD2 projection."""
    out = friend_reinforcements(spec, req)
    out.setdefault('LhVz6aD2', [{}])
    return out


def friend_search(spec, req):
    cat = _load_catalog()
    state = _state()
    target = _target(req)
    entry = cat['by_id'].get(target)
    out = dict(spec) if isinstance(spec, dict) else {}
    if entry is not None:
        rel = state['relations'].get(target, {})
        out['2K05IxtX'] = [_friend_list_row(entry, rel, 4, _now())]
        _attach_vc_tag(out, FRIEND_VC_SEARCH_TAG, [entry])
    else:
        out['2K05IxtX'] = []
    return out


def friend_detail(spec, req):
    target = _target(req)
    node = (req.get('I53AVzSo') or [{}])[0] if isinstance(req.get('I53AVzSo'), list) and req.get('I53AVzSo') else {}
    category = _int((node or {}).get('K3BV17gk'), 1)
    if target in SELF_COMPANION_IDS:
        out = dict(spec) if isinstance(spec, dict) else {}
        entry = next((e for e in self_companion_entries() if e['friend_id'] == target), None)
        if entry is not None:
            cat_val = category if category in (1, 2, 3, 4, 5) else 1
            out['2vuhy0Ex'] = [_self_detail_row(entry, cat_val, _now())]
            _attach_vc_rows(out, FRIEND_VC_DETAIL_TAG, entry['vc_rows'])
        else:
            out['2vuhy0Ex'] = []
        return out
    cat = _load_catalog()
    state = _state()
    entry = cat['by_id'].get(target)
    if entry is None or category not in (1, 2, 3, 4, 5):
        return _refuse(spec, 'unknown friend detail target %r/%r' % (target, category))
    rel = state['relations'].get(target, {'type': 0, 'favorite': 0})
    if category in (1, 2, 3) and category != rel.get('type', 0):
        return _refuse(spec, 'friend detail category mismatch')
    out = dict(spec) if isinstance(spec, dict) else {}
    out['2vuhy0Ex'] = [_friend_list_row(entry, rel, category, _now())]
    _attach_vc_tag(out, FRIEND_VC_DETAIL_TAG, [entry])
    return out


def friend_request(spec, req):
    cat = _load_catalog()
    state = _state()
    target = _target(req)
    entry = cat['by_id'].get(target)
    if entry is None:
        return _refuse(spec, 'unknown unit friend %r' % target)
    if not _writable():
        return _refuse(spec, 'frozen player')
    rel = state['relations'].get(target, {'type': 0, 'favorite': 0})
    if rel.get('type', 0) == 1:
        return _refuse(spec, 'already friend %r' % target)
    cap = _capacity()
    accepted_cnt = sum(1 for r in state['relations'].values() if r.get('type') == 1)
    if accepted_cnt >= cap:
        return _refuse(spec, 'friend capacity %d reached' % cap)

    state['relations'][target] = {'type': 1, 'favorite': 0}
    _save(state)
    _write_menu(state)

    from ffbe_player import score_quest_action
    score_quest_action('14')

    now = _now()
    accepted = _accepted_entries(state)
    cands = _suggest_entries(state, _selected_cat())
    by_tab = {e['tab']: e for e in self_companion_entries()}
    from exvius_actions import _refresh
    out = dict(spec) if isinstance(spec, dict) else {}
    out['2vuhy0Ex'] = [_friend_list_row(entry, state['relations'][target], 1, now)]
    out['56gJBnVh'] = [_friend_list_row(u, r, 1, now) for u, r in accepted]
    out['f6yGgCj2'] = [_friend_list_row(u, {}, 5, now) for u in cands]
    acc_units = [u for u, _ in accepted]
    _populate_all_tab_reinforcements(out, by_tab, acc_units)
    _attach_vc_tag(out, FRIEND_VC_LIST_TAG, acc_units)
    _attach_vc_tag(out, FRIEND_VC_SUGGEST_TAG, cands)
    _attach_vc_tag(out, FRIEND_VC_DETAIL_TAG, [entry])
    out[FRIEND_LV_TAG] = [_friend_lv_row(state)]
    return _refresh(_ope(out))


def friend_agree(spec, req):
    # Immediate acceptance already happens on request; treat agree identically.
    cat = _load_catalog()
    state = _state()
    target = _target(req)
    entry = cat['by_id'].get(target)
    if entry is None or not _writable():
        return _refuse(spec, 'invalid agree %r' % target)
    rel = state['relations'].get(target)
    if not rel or rel.get('type') != 1:
        cap = _capacity()
        if sum(1 for r in state['relations'].values() if r.get('type') == 1) >= cap:
            return _refuse(spec, 'friend capacity %d reached' % cap)
        state['relations'][target] = {'type': 1, 'favorite': 0}
        _save(state)
        _write_menu(state)
    now = _now()
    accepted = _accepted_entries(state)
    from exvius_actions import _refresh
    out = dict(spec) if isinstance(spec, dict) else {}
    out['2vuhy0Ex'] = [_friend_list_row(entry, state['relations'][target], 1, now)]
    out['56gJBnVh'] = [_friend_list_row(u, r, 1, now) for u, r in accepted]
    _attach_vc_tag(out, FRIEND_VC_LIST_TAG, [u for u, _ in accepted])
    _attach_vc_tag(out, FRIEND_VC_DETAIL_TAG, [entry])
    out[FRIEND_LV_TAG] = [_friend_lv_row(state)]
    return _refresh(_ope(out))


def friend_delete(spec, req):
    state = _state()
    target = _target(req)
    if target in SELF_COMPANION_IDS:
        now = _now()
        accepted = _accepted_entries(state)
        acc_units = [u for u, _ in accepted]
        cands = _suggest_entries(state, _selected_cat())
        by_tab = {e['tab']: e for e in self_companion_entries()}
        out = dict(spec) if isinstance(spec, dict) else {}
        out['56gJBnVh'] = [_friend_list_row(u, r, 1, now) for u, r in accepted]
        out['f6yGgCj2'] = [_friend_list_row(u, {}, 5, now) for u in cands]
        _populate_all_tab_reinforcements(out, by_tab, acc_units)
        _attach_vc_tag(out, FRIEND_VC_LIST_TAG, acc_units)
        _attach_vc_tag(out, FRIEND_VC_SUGGEST_TAG, cands)
        out[FRIEND_LV_TAG] = [_friend_lv_row(state)]
        return _ope(out, deleted='')
    if target not in state['relations'] or not _writable():
        return _refuse(spec, 'delete unknown friend %r' % target)
    state['relations'].pop(target, None)
    _save(state)
    _write_menu(state)

    now = _now()
    accepted = _accepted_entries(state)
    cands = _suggest_entries(state, _selected_cat())
    by_tab = {e['tab']: e for e in self_companion_entries()}
    from exvius_actions import _refresh
    out = dict(spec) if isinstance(spec, dict) else {}
    out['56gJBnVh'] = [_friend_list_row(u, r, 1, now) for u, r in accepted]
    acc_units = [u for u, _ in accepted]
    out['f6yGgCj2'] = [_friend_list_row(u, {}, 5, now) for u in cands]
    _populate_all_tab_reinforcements(out, by_tab, acc_units)
    _attach_vc_tag(out, FRIEND_VC_LIST_TAG, acc_units)
    _attach_vc_tag(out, FRIEND_VC_SUGGEST_TAG, cands)
    out[FRIEND_LV_TAG] = [_friend_lv_row(state)]
    return _refresh(_ope(out, deleted=target))


def friend_refuse(spec, req):
    return friend_delete(spec, req)


def friend_favorite(spec, req):
    target = _target(req)
    if target in SELF_COMPANION_IDS:
        out = dict(spec) if isinstance(spec, dict) else {}
        entry = next((e for e in self_companion_entries() if e['friend_id'] == target), None)
        if entry is not None:
            out['2vuhy0Ex'] = [_self_detail_row(entry, 1, _now())]
            _attach_vc_rows(out, FRIEND_VC_DETAIL_TAG, entry['vc_rows'])
        return out
    cat = _load_catalog()
    state = _state()
    node = (req.get('I53AVzSo') or [{}])[0] if isinstance(req.get('I53AVzSo'), list) and req.get('I53AVzSo') else {}
    flag = _int((node or {}).get('8zE6w9RP'), -1)
    if target not in cat['by_id'] or target not in state['relations'] or flag not in (0, 1) or not _writable():
        return _refuse(spec, 'favorite requires accepted friend %r flag=%r' % (target, flag))
    state['relations'][target]['favorite'] = flag
    _save(state)
    entry = cat['by_id'][target]
    out = dict(spec) if isinstance(spec, dict) else {}
    out['2vuhy0Ex'] = [_friend_list_row(entry, state['relations'][target], 1, _now())]
    _attach_vc_tag(out, FRIEND_VC_DETAIL_TAG, [entry])
    return out


_HANDLERS = {
    'iAs67PhJ': friend_suggest,         # FriendSuggestRequest
    'j0A5vQd8': friend_request,         # FriendRequest
    'a2d6omAy': friend_delete,          # FriendDeleteRequest
    'u7Id4bMg': friend_list,            # FriendListRequest
    'AJhnI37s': friend_reinforcements,  # GetReinforcementInfoRequest
    REINFORCEMENT_SETTING_REQ: reinforcement_setting,  # ReinforcementSettingRequest
    '7kG0JAvE': friend_detail,          # FriendDetailRequest
    '1oE3Fwn4': friend_favorite,        # FriendFavoriteRequest
    '3siZRSU4': friend_search,          # FriendSearchRequest
    'kx13SLUY': friend_agree,           # FriendAgreeRequest
    '1nbWRV9w': friend_refuse,          # FriendRefuseRequest
}


def serve_friends(spec, reply_id=None):
    """Pipeline serve_friends replacement: seed accepted friends & menu at boot."""
    import ffbe_friends as ff
    from ffbe_state import State
    if State.player is None:
        return spec
    if not isinstance(spec, dict):
        return spec
    rid = str(reply_id)
    try:
        import jp_home_features as jhf
        home_carriers = jhf.HOME_CARRIERS
    except Exception:
        home_carriers = ()
    if rid in ff.BOOT_REPLIES:
        state = _state()
        _write_menu(state)
        accepted = _accepted_entries(state)
        now = _now()
        out = dict(spec)
        out['56gJBnVh'] = [_friend_list_row(u, rel, 1, now) for u, rel in accepted]
        out['hZR64mDe'] = []
        out['9Qt5cI0n'] = []
        _attach_vc_tag(out, FRIEND_VC_LIST_TAG, [u for u, _ in accepted])
        out[FRIEND_LV_TAG] = [_friend_lv_row(state)]
        return out
    if rid in home_carriers:
        out = dict(spec)
        out[FRIEND_LV_TAG] = [_friend_lv_row(_state())]
        return out
    return spec


def load_friends(path=None) -> list[dict]:
    """Return catalog friends formatted for exvius_actions_shops.gift_update."""
    from ffbe_state import State
    if State.player is not None:
        entries = [u for u, _ in _accepted_entries(_state())]
    else:
        entries = _load_catalog()['units']
    return [
        {
            'friend_id': str(u['friend_id']),
            'display_name': str(u.get('display_name') or ''),
            'rank': _int(u.get('rank'), 200),
            'unit': {
                'master_id': str(u['master_id']),
                'level': _int(u.get('level'), 120),
            },
        }
        for u in entries
    ]


def install(server):
    global _INSTALLED
    import exvius_actions as ea
    import ffbe_friends as ff
    import ffbe_pipeline as pl

    ea._all_handlers()
    ea.HANDLERS.update(_HANDLERS)

    try:
        import exvius_actions_arena as arena
        arena.HANDLERS.update(_HANDLERS)
    except ImportError:
        pass

    ff.load_friends = load_friends
    ff.serve_friends = serve_friends
    pl.serve_friends = serve_friends

    try:
        import exvius_actions_modes as modes
        if not getattr(modes._helper, '_jp_friends_wrapped', False):
            orig_helper = modes._helper

            def _helper_with_self_companions(op):
                fri = str(op.get('dUX7Pt5i') or '')
                guest = str(op.get('w40YsHIz') or '')
                modes._need(not (fri and guest), 'two selected helpers')
                helper = fri or guest
                if helper in SELF_COMPANION_IDS:
                    entry = next((e for e in self_companion_entries() if e['friend_id'] == helper), None)
                    modes._need(entry is not None, 'helper is not in the offline friend roster')
                    sent_mid = str(op.get('qLke7K8f') or '').strip()
                    resolved_mid = sent_mid or str(entry['master_id'])
                    modes._need(
                        resolved_mid == str(entry['master_id']),
                        'helper master ID mismatch',
                    )
                    own = str(op.get('ATkxpa3b') or '')
                    if own:
                        from ffbe_state import State
                        modes._need(
                            any(str(u['instance_id']) == own for u in State.player.data['roster']),
                            'own helper is not owned',
                        )
                    modes._number(op.get('0XUs3Tv6', 0))
                    return helper
                return orig_helper(op)

            _helper_with_self_companions._jp_friends_wrapped = True
            modes._helper = _helper_with_self_companions
    except ImportError:
        pass

    cat = _load_catalog()
    _INSTALLED = True
    print('JP friends: %d NV/NV+ units in %d categories (instant accept, native rank+shop cap)'
          % (len(cat['units']), len(cat['category_order'])), flush=True)
