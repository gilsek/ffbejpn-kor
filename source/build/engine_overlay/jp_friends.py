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
            elif kind == 8:
                rid = str(r.get('xHZj7Va5') or '')
                if rid:
                    ex_sub_by_series.setdefault(s, []).append((step, rid))
    except Exception:
        pass
    _EX_META = {
        'unit_series': unit_series,
        'series_skills': series_skills,
        'sub_recipes': sub_recipes,
        'ex_stats': ex_stats_by_series,
        'ex_sub': ex_sub_by_series,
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


def _reinforce_row(entry: dict) -> dict:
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
        'Y58ENcB4': '1',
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


def _vc_info_row(entry: dict) -> dict | None:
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
        'Y58ENcB4': '1',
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


def _vc_rows(entries: list[dict]) -> list[dict]:
    known: dict[str, dict] = {}
    for entry in entries:
        vrow = _vc_info_row(entry)
        if vrow is not None:
            known[vrow['gXb32xzQ']] = vrow
    return list(known.values())


def _attach_vc_tag(out: dict, tag: str, entries: list[dict]) -> None:
    out.pop(VCINFO_LEGACY_TAG, None)
    if not entries:
        return
    rows = _vc_rows(entries)
    if rows:
        out[tag] = rows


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


def friend_reinforcements(spec, req):
    state = _state()
    _write_menu(state)
    accepted = _accepted_entries(state)
    now = _now()
    out = dict(spec) if isinstance(spec, dict) else {}
    out.pop('9Tp2fiyB', None)
    out.pop(VCINFO_TAG, None)
    out['pzf5se6V'] = [_reinforce_row(u) for u, _ in accepted]
    out['56gJBnVh'] = [_friend_list_row(u, rel, 1, now) for u, rel in accepted]
    acc_units = [u for u, _ in accepted]
    _attach_vc_tag(out, VCINFO_TAG, acc_units)
    _attach_vc_tag(out, FRIEND_VC_LIST_TAG, acc_units)
    out[FRIEND_LV_TAG] = [_friend_lv_row(state)]
    return _ope(out)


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
    cat = _load_catalog()
    state = _state()
    target = _target(req)
    node = (req.get('I53AVzSo') or [{}])[0] if isinstance(req.get('I53AVzSo'), list) and req.get('I53AVzSo') else {}
    category = _int((node or {}).get('K3BV17gk'), 1)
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
    from exvius_actions import _refresh
    out = dict(spec) if isinstance(spec, dict) else {}
    out.pop('9Tp2fiyB', None)
    out.pop(VCINFO_TAG, None)
    out['2vuhy0Ex'] = [_friend_list_row(entry, state['relations'][target], 1, now)]
    out['56gJBnVh'] = [_friend_list_row(u, r, 1, now) for u, r in accepted]
    out['f6yGgCj2'] = [_friend_list_row(u, {}, 5, now) for u in cands]
    out['pzf5se6V'] = [_reinforce_row(u) for u, _ in accepted]
    acc_units = [u for u, _ in accepted]
    _attach_vc_tag(out, VCINFO_TAG, acc_units)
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
    if target not in state['relations'] or not _writable():
        return _refuse(spec, 'delete unknown friend %r' % target)
    state['relations'].pop(target, None)
    _save(state)
    _write_menu(state)

    now = _now()
    accepted = _accepted_entries(state)
    cands = _suggest_entries(state, _selected_cat())
    from exvius_actions import _refresh
    out = dict(spec) if isinstance(spec, dict) else {}
    out.pop('9Tp2fiyB', None)
    out.pop(VCINFO_TAG, None)
    out['56gJBnVh'] = [_friend_list_row(u, r, 1, now) for u, r in accepted]
    out['pzf5se6V'] = [_reinforce_row(u) for u, _ in accepted]
    out['f6yGgCj2'] = [_friend_list_row(u, {}, 5, now) for u in cands]
    acc_units = [u for u, _ in accepted]
    _attach_vc_tag(out, VCINFO_TAG, acc_units)
    _attach_vc_tag(out, FRIEND_VC_LIST_TAG, acc_units)
    _attach_vc_tag(out, FRIEND_VC_SUGGEST_TAG, cands)
    out[FRIEND_LV_TAG] = [_friend_lv_row(state)]
    return _refresh(_ope(out, deleted=target))


def friend_refuse(spec, req):
    return friend_delete(spec, req)


def friend_favorite(spec, req):
    cat = _load_catalog()
    state = _state()
    target = _target(req)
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

    cat = _load_catalog()
    _INSTALLED = True
    print('JP friends: %d NV/NV+ units in %d categories (instant accept, native rank+shop cap)'
          % (len(cat['units']), len(cat['category_order'])), flush=True)
