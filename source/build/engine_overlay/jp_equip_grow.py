from __future__ import annotations

import copy
import json
import os
import random
import re
import threading
import time
import urllib.parse
from collections import Counter
from html import escape

CUSTOM_OFFSET = 1_520_000_000
LEGACY_CUSTOM_MIN = 1_000_000_000
LEGACY_CUSTOM_MAX = 1_100_000_000
LEGACY_CUSTOM_DELTA = CUSTOM_OFFSET - LEGACY_CUSTOM_MIN
_ORIG_ITEM_SELL = None
EQUIP_TYPE = 21
ABILITY_TYPE = 24
SUBTYPE = '6'
SLOTS = 3

ACTIVE_AREA = '786'
OTHER_EQUIP_GROW_AREAS = frozenset({'3024', '3032', '3055', '3076', '3094', '3110', '3127'})
AREA_ART = 'spd_20200630_bn_list_bossrush_02_last.png'
GATE_TAB = '11'
GATE_KIND = '2'

HOME_BANNER_ID = '64017'
NOTICE_BANNER_ID = '63014'
NOTICE_ID = '1294'
REWARD_EVENT_ID = '70001'
SEASON_DURATION_SECONDS = 7 * 86400
OPEN_FROM = '2020-01-01 00:00:00'
OPEN_UNTIL = '2037-12-31 23:59:59'
HOME_SCHEDULE_CARRIERS = frozenset({'75fYdNxq', 'lEHBdOEf', '6H1R9WID', '4kA1Ne05', 'Daud71Hn'})
_SEASON_IDS_CACHE = None

# --- CoW deck-16 candidate guard (r7u41 HIGH-3) ---
# The parade deck-edit builder may carry candidate deck 16 in the
# active-deck setting row. Upstream apply_party_edit persists any
# candidate that names a served deck (deck 16 always exists on the
# special parties), and for special 11 it also writes the story
# party (type 1) active deck. Snapshot both actives before the
# original runs and put them back when the candidate is 16, so a
# CoW-context request can never move special "8"/"11" or story
# active_deck. Candidate keys are the confirmed upstream ones:
# kind 8 -> b61ICxJk, kind 11 -> r21y0YzS.
COW_GUARD_SPECIAL_KIND = {'8': '8', '11': '11', '50': '11'}


def _cow_active_snapshot(player, special_kind):
    snap = {'special_kind': special_kind, 'special': None,
            'special_active': None, 'story_active': None}
    try:
        special = player.special_party(special_kind)
    except Exception:
        special = None
    if isinstance(special, dict):
        snap['special'] = special
        snap['special_active'] = special.get('active_deck')
    if special_kind == '11':
        snap['story_active'] = (player.data.get('party') or {}).get('active_deck')
    return snap


def _cow_active_restore(player, snap, candidate):
    """Undo a candidate-16 active write. Returns True when restored."""
    if snap is None or str(candidate) != '16':
        return False
    restored = []
    special = snap.get('special')
    if special is not None and snap.get('special_active') is not None:
        if str(special.get('active_deck')) != str(snap['special_active']):
            special['active_deck'] = snap['special_active']
            restored.append('special')
    if snap.get('special_kind') == '11' and snap.get('story_active') is not None:
        story = player.data.get('party') or {}
        if str(story.get('active_deck')) != str(snap['story_active']):
            setter = getattr(player, 'set_active_deck', None)
            if callable(setter):
                try:
                    setter(str(snap['story_active']))
                except Exception:
                    pass
            if str(story.get('active_deck')) != str(snap['story_active']):
                story['active_deck'] = snap['story_active']
            restored.append('story')
    if restored:
        try:
            player.dirty = True
        except Exception:
            pass
    print(f"party-guard: candidate 16 blocked kind={snap.get('special_kind')} "
          f"restored={restored} special_active={snap.get('special_active')} "
          f"story_active={snap.get('story_active')}", flush=True)
    return bool(restored)

ALL_CATEGORIES = tuple(range(1, 17)) + (30, 31, 40, 41, 50, 51, 52, 53, 60)
CATEGORY_CSV = ','.join(str(c) for c in ALL_CATEGORIES)

POTION_ITEM_TYPE = 23
POTION_ITEM_ID = 270
STARTER_POTIONS = 10
SHOP_ORB_LAPIS = '23'
SHOP_ORB_POTION = '24'
DEFAULT_ORB_LAPIS_COST = 100
DEFAULT_ORB_CAP = 10
ORB_RECOVER_SECONDS = 180

POINTS_PER_FLOOR = 100
POINTS_PER_KILL = 50
INT32_MAX = 2 ** 31 - 1

GAMEOVER_RETURN_LAPIS_COST = 100
MAIL_ID_OFFSET = 970_000_000_000
HOWTO_URL_SUFFIX = '/howtoplay_bugukyouka.html'
HOWTO_LEGACY_PATH = '/exvius/equipment-enhancement.html'
REWARD_URL_SUFFIX = '/arms_reward.php'

REWARD_KO_NAMES = {
    '23:50': '레어 소환 티켓',
    '23:70': '★4・★5・NV 소환 티켓',
    '23:270': '무구 강화 이벤트 오브 회복약',
    '21:301001700': '보위 나이프',
    '20:106200100': '스타쿼츠',
    '20:201000900': '불의 대결정',
    '20:201001000': '얼음의 대결정',
    '20:201001100': '번개의 대결정',
    '20:201001200': '물의 대결정',
    '20:201001300': '땅의 대결정',
    '20:201001400': '바람의 대결정',
    '20:201001500': '빛의 대결정',
    '20:201001600': '어둠의 대결정',
    '20:290050500': '신마왕결정',
    '20:290060000': '요정왕의 밀서',
    '20:290060100': '낙원의 환홍화',
    '20:290060200': '재앙의 봉신주',
    '20:290060300': '신수의 극채각',
    '20:290060400': '종언의 예언서',
    '10:904000101': '트러스트 모그리 (★1)',
    '10:904000104': '트러스트 모그리 (★4)',
    '10:904000105': '트러스트 모그리 (★5)',
    '10:900000101': '미니 터프팟',
    '10:900001101': '미니 매지팟',
    '10:900002101': '미니 파워팟',
    '10:900003101': '미니 디프팟',
    '10:900004101': '미니 인텔리팟',
    '10:900005101': '미니 스피릿팟',
    '10:905000102': '미니 버스트 포트',
    '10:900000201': '터프팟',
    '10:900001201': '매지팟',
    '10:900002201': '파워팟',
    '10:900003201': '디프팟',
    '10:900004201': '인텔리팟',
    '10:900005201': '스피릿팟',
    '10:905000103': '버스트 포트',
    '10:900000301': '킹 터프팟',
    '10:900001301': '킹 매지팟',
    '10:900002301': '킹 파워팟',
    '10:900003301': '킹 디프팟',
    '10:900004301': '킹 인텔리팟',
    '10:900005301': '킹 스피릿팟',
    '10:905000104': '킹 버스트 포트',
    '20:106213040': 'SP 소환 티켓 (2020/5)',
    '20:106213080': 'B 어빌리티 강화 박스 소환 티켓 (2020/5)',
    '20:106213100': 'SP 소환 티켓 (2020/6)',
    '20:106213110': '★4・★5・NV SP 소환 티켓 (2020/6)',
    '21:309020600': '카이저 너클',
    '23:160': 'EX 소환 티켓',
}

NORMAL, RARE, UNIQUE = 0, 1, 2
KILLERS = (108102, 108105, 108108, 108111, 108114, 108117,
           108120, 108123, 108126, 108129, 108132, 108135)
LB_BOOSTS = (157163, 157166, 157174)
EVADES = (108209, 108219)
POOL = {
    'stats': {
        'ATK': {10: 100070, 15: 101600, 20: 100080, 30: 100090, 40: 100091},
        'MAG': {10: 100100, 15: 101700, 20: 100110, 30: 100120, 40: 100125},
        'SPR': {10: 100160, 20: 100170, 30: 100180, 40: 100185},
        'MP': {10: 100040, 20: 100050, 30: 100060, 40: 100065},
        'HP': {10: 100010, 15: 101500, 20: 100020, 30: 100030},
        'DEF': {10: 100130, 20: 100140, 30: 100150},
    },
    'rare': (
        108302, 107030, 108171, 239080, 102900, 103900, 104900, 105900,
        108402, 108412, 238051, 240725, 234847,
        *LB_BOOSTS, *KILLERS, *EVADES,
    ),
    'unique': (
        450800, 450870, 450810, 450880, 450820, 450900, 450830, 450930,
        450840, 450940, 450860, 450910, 450850, 450890, 451110,
    ),
    'value_weights': {10: 5, 15: 10, 20: 25, 30: 35, 40: 25},
    'odds': ((200, 535, 265), (100, 600, 300), (0, 665, 335)),
    'last_floor_special': True,
}

_KILL_PAIR = re.compile(r'([0-9]+):([0-9]+)')
_EVENT_ID_RE = re.compile(r'EventId=([0-9]+)$')
_POTION_USE_RE = re.compile(r'^([0-9]+):([0-9]+):([0-9]+)$')


def all_pool_ids() -> list[int]:
    plain = [i for vals in POOL['stats'].values() for i in vals.values()]
    return plain + list(POOL['rare']) + list(POOL['unique'])


def _first_node(req, tag: str) -> dict:
    if not isinstance(req, dict):
        return {}
    val = req.get(tag)
    if isinstance(val, list) and val and isinstance(val[0], dict):
        return val[0]
    if isinstance(val, dict):
        return val
    return {}


def _decode_plaintext(plaintext) -> dict | None:
    if not plaintext:
        return None
    try:
        parsed = json.JSONDecoder().raw_decode(plaintext)[0]
    except Exception:  # noqa: BLE001
        return None
    return parsed if isinstance(parsed, dict) else None


_WIRE_EQUIP_PAIR_RE = re.compile(r'(?<=-)(\d+)(?=(?:[@|,;]|$))')


def _is_custom_id(value) -> bool:
    if isinstance(value, bool):
        return False
    s = str(value or '')
    return s.isascii() and s.isdigit() and int(s) >= CUSTOM_OFFSET


def _is_legacy_custom_id(value) -> bool:
    if isinstance(value, bool):
        return False
    s = str(value or '')
    return s.isascii() and s.isdigit() and LEGACY_CUSTOM_MIN <= int(s) < LEGACY_CUSTOM_MAX


def _is_gl_equip_id(value) -> bool:
    if isinstance(value, bool):
        return False
    s = str(value or '')
    return s.isascii() and s.isdigit() and LEGACY_CUSTOM_MAX <= int(s) < CUSTOM_OFFSET


def _remap_legacy_custom_id(value, id_map: dict[int, int] | None = None):
    if not _is_legacy_custom_id(value):
        return value, False
    old_int = int(str(value))
    shifted = id_map.get(old_int, old_int + LEGACY_CUSTOM_DELTA) if id_map else (old_int + LEGACY_CUSTOM_DELTA)
    return (shifted if isinstance(value, int) else str(shifted)), True


def _remap_wire_equip_str(raw: str, id_map: dict[int, int] | None = None) -> tuple[str, int]:
    hits = 0

    def _sub(m: re.Match) -> str:
        nonlocal hits
        tok = m.group(1)
        if _is_legacy_custom_id(tok):
            hits += 1
            old_int = int(tok)
            return str(id_map.get(old_int, old_int + LEGACY_CUSTOM_DELTA) if id_map else (old_int + LEGACY_CUSTOM_DELTA))
        return tok

    return _WIRE_EQUIP_PAIR_RE.sub(_sub, raw), hits


def _remap_equip_fields(container, id_map: dict[int, int] | None = None) -> int:
    if not isinstance(container, dict):
        return 0
    changed = 0
    for field in ('equipment', 'shift_equipment'):
        eq = container.get(field)
        if isinstance(eq, dict):
            for slot, val in list(eq.items()):
                new_val, hit = _remap_legacy_custom_id(val, id_map)
                if hit:
                    eq[slot] = new_val
                    changed += 1
        elif isinstance(eq, list):
            for idx, val in enumerate(eq):
                new_val, hit = _remap_legacy_custom_id(val, id_map)
                if hit:
                    eq[idx] = new_val
                    changed += 1
    return changed


def _remap_id_keyed_dict(mapping, id_map: dict[int, int] | None = None) -> int:
    if not isinstance(mapping, dict):
        return 0
    legacy_keys = [k for k in list(mapping) if _is_legacy_custom_id(k)]
    if not legacy_keys:
        return 0
    changed = 0
    for k in list(mapping):
        if not _is_legacy_custom_id(k) and not isinstance(k, str):
            val = mapping.pop(k)
            sk = str(k)
            if sk in mapping:
                cur = mapping[sk]
                if isinstance(cur, int) and not isinstance(cur, bool) and isinstance(val, int) and not isinstance(val, bool):
                    mapping[sk] = cur + val
            else:
                mapping[sk] = val
    for old_k in sorted(legacy_keys, key=lambda k: int(str(k))):
        val = mapping.pop(old_k)
        old_int = int(str(old_k))
        new_int = id_map.get(old_int, old_int + LEGACY_CUSTOM_DELTA) if id_map else (old_int + LEGACY_CUSTOM_DELTA)
        new_k = str(new_int)
        if new_k in mapping:
            cur = mapping[new_k]
            if isinstance(cur, int) and not isinstance(cur, bool) and isinstance(val, int) and not isinstance(val, bool):
                mapping[new_k] = cur + val
        else:
            mapping[new_k] = val
        changed += 1
    return changed


def migrate_legacy_custom_ids(data: dict) -> int:
    if not isinstance(data, dict):
        return 0
    changed = 0
    id_map: dict[int, int] = {}

    eg = data.get('exvius_equip_grow')
    if isinstance(eg, dict):
        customs = eg.get('custom')
        if isinstance(customs, dict):
            legacy_keys = [k for k in list(customs) if _is_legacy_custom_id(k)]
            if legacy_keys:
                existing_custom_ints = {int(str(k)) for k in customs if _is_custom_id(k)}
                next_free = max(existing_custom_ints, default=CUSTOM_OFFSET) + 1
                max_seq = 0
                for old_k in sorted(legacy_keys, key=lambda k: int(str(k))):
                    rec = customs.pop(old_k)
                    old_int = int(str(old_k))
                    cand = old_int + LEGACY_CUSTOM_DELTA
                    if str(cand) in customs or cand in existing_custom_ints:
                        while str(next_free) in customs or next_free in existing_custom_ints:
                            next_free += 1
                        new_int = next_free
                        next_free += 1
                    else:
                        new_int = cand
                    existing_custom_ints.add(new_int)
                    id_map[old_int] = new_int
                    customs[str(new_int)] = rec
                    max_seq = max(max_seq, new_int - CUSTOM_OFFSET)
                    changed += 1
                if max_seq > 0:
                    cur_seq = int(eg.get('custom_seq', 0) or 0)
                    if max_seq > cur_seq:
                        eg['custom_seq'] = max_seq
        run = eg.get('run')
        if isinstance(run, dict) and 'custom_id' in run:
            new_val, hit = _remap_legacy_custom_id(run.get('custom_id'), id_map)
            if hit:
                run['custom_id'] = new_val
                changed += 1
        if 'selected' in eg:
            new_val, hit = _remap_legacy_custom_id(eg.get('selected'), id_map)
            if hit:
                eg['selected'] = new_val
                changed += 1

    for unit in data.get('roster') or []:
        changed += _remap_equip_fields(unit, id_map)

    party_root = data.get('party')
    if isinstance(party_root, dict):
        parties = [party_root] + [
            sp for sp in (party_root.get('special') or {}).values() if isinstance(sp, dict)
        ]
        for p_obj in parties:
            for d_map in (p_obj.get('deck_equips') or {}).values():
                if not isinstance(d_map, dict):
                    continue
                for loadout in d_map.values():
                    changed += _remap_equip_fields(loadout, id_map)

    favs = data.get('favorite_equips')
    if isinstance(favs, dict):
        for loadout in favs.values():
            changed += _remap_equip_fields(loadout, id_map)

    party_reg = data.get('exvius_party_register')
    if isinstance(party_reg, dict):
        for slot_rec in (party_reg.get('slots') or {}).values():
            if not isinstance(slot_rec, dict):
                continue
            for loadout in (slot_rec.get('loadouts') or {}).values():
                changed += _remap_equip_fields(loadout, id_map)
            wire_eq = slot_rec.get('93Y6evuT')
            if isinstance(wire_eq, str) and wire_eq:
                new_wire, hits = _remap_wire_equip_str(wire_eq, id_map)
                if hits:
                    slot_rec['93Y6evuT'] = new_wire
                    changed += hits
            if 'Na7YM2v4' in slot_rec:
                new_val, hit = _remap_legacy_custom_id(slot_rec.get('Na7YM2v4'), id_map)
                if hit:
                    slot_rec['Na7YM2v4'] = new_val
                    changed += 1

    for key in ('companions', 'exvius_companions'):
        comp = data.get(key)
        if isinstance(comp, list):
            for entry in comp:
                changed += _remap_equip_fields(entry, id_map)
        elif isinstance(comp, dict):
            for entry in comp.values():
                changed += _remap_equip_fields(entry, id_map)

    inv = data.get('inventory')
    if isinstance(inv, dict) and isinstance(inv.get('equipment'), list):
        eq_list = inv['equipment']
        bag_changed = False
        for idx, row in enumerate(eq_list):
            if isinstance(row, dict) and 'item_id' in row:
                new_val, hit = _remap_legacy_custom_id(row.get('item_id'), id_map)
                if hit:
                    row['item_id'] = new_val
                    changed += 1
                    bag_changed = True
            else:
                new_val, hit = _remap_legacy_custom_id(row, id_map)
                if hit:
                    eq_list[idx] = new_val
                    changed += 1
                    bag_changed = True
        if bag_changed:
            deduped = []
            by_id = {}
            for row in eq_list:
                if not isinstance(row, dict) or 'item_id' not in row:
                    deduped.append(row)
                    continue
                k = str(row['item_id'])
                if k in by_id:
                    by_id[k]['count'] = max(int(by_id[k].get('count', 0) or 0), int(row.get('count', 0) or 0))
                else:
                    by_id[k] = row
                    deduped.append(row)
            eq_list[:] = deduped

    equip_items = data.get('equip_items')
    if isinstance(equip_items, dict):
        changed += _remap_id_keyed_dict(equip_items, id_map)
    elif isinstance(equip_items, list):
        for idx, row in enumerate(equip_items):
            if isinstance(row, dict) and 'item_id' in row:
                new_val, hit = _remap_legacy_custom_id(row.get('item_id'), id_map)
                if hit:
                    row['item_id'] = new_val
                    changed += 1
            else:
                new_val, hit = _remap_legacy_custom_id(row, id_map)
                if hit:
                    equip_items[idx] = new_val
                    changed += 1

    inv_fav = data.get('inventory_favourites')
    if isinstance(inv_fav, dict):
        changed += _remap_id_keyed_dict(inv_fav.get('K8pR0Fvb'), id_map)
    fav = data.get('favourites')
    if isinstance(fav, dict):
        for sub_key in ('K8pR0Fvb', 'equipment', 'equip_items'):
            sub = fav.get(sub_key)
            if isinstance(sub, dict):
                changed += _remap_id_keyed_dict(sub, id_map)
            elif isinstance(sub, list):
                for idx, val in enumerate(sub):
                    new_val, hit = _remap_legacy_custom_id(val, id_map)
                    if hit:
                        sub[idx] = new_val
                        changed += 1

    if changed:
        print(
            f'state: migrated {changed} legacy custom equip reference(s) (+{LEGACY_CUSTOM_DELTA} -> >= {CUSTOM_OFFSET})',
            flush=True,
        )
    return changed


def _mission_table(ps) -> dict:
    return ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')


_EQUIP_TABLE_SIG: tuple[str, int, int] | None = None


def _equip_mst_sig(ps) -> tuple[str, int, int] | None:
    mst_dir = str(getattr(ps, 'MST_DIR', '') or '')
    if not mst_dir:
        return None
    path = os.path.join(mst_dir, 'F_EQUIP_ITEM_MST.ndjson')
    try:
        st = os.stat(path)
        return (os.path.abspath(path), st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _equip_table(ps) -> dict:
    global _EQUIP_TABLE_SIG
    sig = _equip_mst_sig(ps)
    if sig is not None:
        if _EQUIP_TABLE_SIG is not None and sig != _EQUIP_TABLE_SIG:
            tables = getattr(ps, '_TABLES', None)
            if isinstance(tables, dict):
                tables.pop(('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM'), None)
        _EQUIP_TABLE_SIG = sig
    return ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')


def _ability_table(ps) -> dict:
    return ps._load_ndjson('F_ABILITY_MST.ndjson', 'Ga5V42LZ')


def _banner_table(ps) -> dict:
    return ps._load_ndjson('F_BANNER_MST.ndjson', 'fSxqkF10')


def _shop_table(ps) -> dict:
    return ps._load_ndjson('F_SHOP_MST.ndjson', 'gdR2tJI9')


def _area_floors(ps, area_id: str = ACTIVE_AREA) -> tuple[str, list[dict]]:
    by_dungeon: dict[str, list[dict]] = {}
    for row in _mission_table(ps).values():
        if str(row.get('uv60hgDW') or '') == str(area_id) and str(row.get('gQR24kST') or '') == SUBTYPE:
            by_dungeon.setdefault(str(row.get('U9iHsau3') or ''), []).append(row)
    if not by_dungeon:
        return '', []
    first_dungeon = min(by_dungeon, key=lambda d: int(d) if d.isdigit() else 1 << 62)
    floors = sorted(
        by_dungeon[first_dungeon],
        key=lambda r: int(r['qo3PECw6']) if str(r.get('qo3PECw6', '')).isdigit() else 1 << 62,
    )
    return first_dungeon, floors


def _locate_floor(ps, mission_id: str) -> tuple[str, int, int, dict] | None:
    dungeon_id, floors = _area_floors(ps, ACTIVE_AREA)
    mid = str(mission_id or '')
    for idx, row in enumerate(floors, 1):
        if str(row.get('qo3PECw6')) == mid:
            return dungeon_id, idx, len(floors), row
    return None


def _is_equip_grow_mission(ps, mission_id: str) -> bool:
    row = _mission_table(ps).get(str(mission_id or ''))
    return bool(row and str(row.get('gQR24kST') or '') == SUBTYPE)


def _all_season_ids(ps) -> tuple[str, ...]:
    global _SEASON_IDS_CACHE
    if _SEASON_IDS_CACHE is not None:
        return _SEASON_IDS_CACHE
    raw = ps._load_ndjson('F_SEASON_EVENT_REWARD_MST.ndjson').get('__rows__', [])
    ids = sorted(
        {
            str(r.get('pvS5A4kE') or '')
            for r in raw
            if isinstance(r, dict) and str(r.get('pvS5A4kE') or '').startswith('700')
            and len(str(r.get('pvS5A4kE') or '')) == 5
            and str(r.get('pvS5A4kE') or '').isdigit()
        },
        key=int,
    )
    _SEASON_IDS_CACHE = tuple(ids) if ids else (REWARD_EVENT_ID,)
    return _SEASON_IDS_CACHE


def _fmt_dt(ts: int) -> str:
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(int(ts)))


def advance_season(ps, player, now: int | None = None) -> tuple[str, int, int, int, int]:
    seasons = _all_season_ids(ps)
    t = int(time.time() if now is None else now)
    if player is None or getattr(player, 'mode', None) == 'frozen':
        st = _read_eg_state(player) if player is not None else {}
        sid = str(st.get('season_id') or seasons[0])
        idx = seasons.index(sid) if sid in seasons else 0
        start_ts = int(st.get('season_start_ts') or t)
        end_ts = int(st.get('season_end_ts') or (start_ts + SEASON_DURATION_SECONDS))
        return seasons[idx], idx, len(seasons), start_ts, end_ts
    st = eg_state(player)
    cur_idx = int(st.get('season_idx', 0) or 0)
    next_idx = (cur_idx + 1) % len(seasons)
    if next_idx == 0:
        st['season_cycle'] = int(st.get('season_cycle', 0) or 0) + 1
    st['season_idx'] = next_idx
    st['season_id'] = seasons[next_idx]
    st['season_start_ts'] = t
    st['season_end_ts'] = t + SEASON_DURATION_SECONDS
    st['points'] = 0
    st['claimed_rewards'] = []
    player.dirty = True
    return seasons[next_idx], next_idx, len(seasons), t, t + SEASON_DURATION_SECONDS


def ensure_season(ps, player, now: int | None = None) -> tuple[str, int, int, int, int]:
    seasons = _all_season_ids(ps)
    t = int(time.time() if now is None else now)
    if player is None:
        return seasons[0], 0, len(seasons), t, t + SEASON_DURATION_SECONDS
    if getattr(player, 'mode', None) == 'frozen':
        st = _read_eg_state(player)
        sid = str(st.get('season_id') or '')
        idx = seasons.index(sid) if sid in seasons else 0
        start_ts = int(st.get('season_start_ts') or t)
        end_ts = int(st.get('season_end_ts') or (start_ts + SEASON_DURATION_SECONDS))
        return seasons[idx], idx, len(seasons), start_ts, end_ts
    st = eg_state(player)
    sid = str(st.get('season_id') or '')
    if sid not in seasons or not st.get('season_end_ts'):
        idx = seasons.index(sid) if sid in seasons else 0
        st['season_idx'] = idx
        st['season_id'] = seasons[idx]
        st['season_start_ts'] = int(st.get('season_start_ts') or t)
        st['season_end_ts'] = int(st['season_start_ts']) + SEASON_DURATION_SECONDS
        player.dirty = True
    if t >= int(st['season_end_ts']):
        return advance_season(ps, player, now=t)
    idx = seasons.index(str(st['season_id']))
    st['season_idx'] = idx
    return str(st['season_id']), idx, len(seasons), int(st['season_start_ts']), int(st['season_end_ts'])


def _reward_banner_id(ps, event_id: str | None = None) -> str | None:
    target = str(event_id or REWARD_EVENT_ID)
    hits = []
    for row in _banner_table(ps).values():
        if str(row.get('w2A76noc') or '') != '7' or str(row.get('rUP3Gix0') or '') != '1':
            continue
        m = _EVENT_ID_RE.search(str(row.get('1X65WPLU') or ''))
        if m and m.group(1) == target:
            hits.append(row)
    if not hits:
        return '62014'
    best = min(hits, key=lambda r: int(r['fSxqkF10']) if str(r.get('fSxqkF10', '')).isdigit() else 1 << 62)
    return str(best['fSxqkF10'])


def _empty_eg_state() -> dict:
    return {
        'selected': '',
        'custom_seq': 0,
        'custom': {},
        'run': None,
        'points': 0,
        'potions_granted': False,
        'claimed_rewards': [],
    }


def _read_eg_state(player) -> dict:
    raw = player.data.get('exvius_equip_grow')
    if not isinstance(raw, dict):
        return _empty_eg_state()
    base = _empty_eg_state()
    base.update(raw)
    if not isinstance(base['custom'], dict):
        base['custom'] = {}
    if not isinstance(base['claimed_rewards'], list):
        base['claimed_rewards'] = []
    return base


def eg_state(player) -> dict:
    raw = player.data.get('exvius_equip_grow')
    if not isinstance(raw, dict):
        raw = _empty_eg_state()
        if player.mode != 'frozen':
            player.data['exvius_equip_grow'] = raw
        return raw
    for k, v in _empty_eg_state().items():
        raw.setdefault(k, copy.deepcopy(v))
    if not isinstance(raw['custom'], dict):
        raw['custom'] = {}
    if not isinstance(raw['claimed_rewards'], list):
        raw['claimed_rewards'] = []
    return raw


def owned_custom_ids(player) -> set[str]:
    st = _read_eg_state(player)
    run = st.get('run')
    running_cid = str(run['custom_id']) if isinstance(run, dict) and run.get('custom_id') else None
    return {str(cid) for cid in st.get('custom', {}) if str(cid) != running_cid}


def custom_records(player) -> list[dict]:
    st = _read_eg_state(player)
    run = st.get('run')
    running_cid = str(run['custom_id']) if isinstance(run, dict) and run.get('custom_id') else None
    out = []
    for cid in sorted(st.get('custom', {}), key=lambda k: int(k) if str(k).isdigit() else 0):
        rec = st['custom'][cid]
        is_running = str(cid) == running_cid
        ex_learn = run['ex_learn'] if is_running else rec.get('ex_learn', '')
        before_ex = run['before_ex_learn'] if is_running else rec.get('before_ex_learn', '')
        out.append({
            'XjLm3Y0r': str(cid),
            'J1YX9kmM': str(rec.get('base_item_id', '')),
            'nM63Zvtp': str(ex_learn or ''),
            '2p9qywBL': str(before_ex or ''),
            'cEVau7d8': '0' if is_running else '1',
        })
    return out


def parse_slots(text: str) -> list[int]:
    out: list[int] = []
    for token in str(text or '').split(',')[:SLOTS]:
        kind, _, ident = token.partition(':')
        out.append(int(ident) if kind == str(ABILITY_TYPE) and ident.isdigit() else 0)
    return out + [0] * (SLOTS - len(out))


def format_slots(slots) -> str:
    items = [('%d:%d' % (ABILITY_TYPE, a) if a else '') for a in list(slots)[:SLOTS]]
    while items and not items[-1]:
        items.pop()
    return ','.join(items)


def apply_pick(slots, gain: int | None, remove: int | None) -> list[int]:
    out = list(slots)
    if not gain or gain in out:
        return out
    if remove is not None and 0 <= remove < SLOTS:
        out[remove] = gain
    elif 0 in out:
        out[out.index(0)] = gain
    return out


def parse_fix(node: dict) -> tuple[int | None, int | None, bool, bool]:
    gain = remove = None
    tokens = str((node or {}).get('1Zsh27mS') or '').split(',')
    first = tokens[0].split(':') if tokens and tokens[0] else []
    if len(first) == 2 and first[0] == str(ABILITY_TYPE) and first[1].isdigit():
        gain = int(first[1])
    if len(tokens) > 1 and gain:
        second = tokens[1].split(':')
        if len(second) == 3 and second[0] == str(ABILITY_TYPE) and second[2].isdigit():
            remove = int(second[2])
    finish = str((node or {}).get('6tSP4s8J') or '') == '1'
    keep_before = str((node or {}).get('a1bk2rmo') or '') == '2'
    return gain, remove, finish, keep_before


def _third(floor_no: int, max_floor: int) -> int:
    return min(2, max(0, (floor_no - 1) * 3 // max(1, max_floor)))


def _pick_one(rng: random.Random, odds, taken: set[int], taken_stats: set[str]):
    plain = []
    for stat in sorted(POOL['stats']):
        values = {v: aid for v, aid in POOL['stats'][stat].items() if aid not in taken}
        if stat not in taken_stats and values:
            plain.append((stat, values))
    options = {
        NORMAL: plain,
        RARE: [aid for aid in POOL['rare'] if aid not in taken],
        UNIQUE: [aid for aid in POOL['unique'] if aid not in taken],
    }
    tiers = [t for t in (NORMAL, RARE, UNIQUE) if options[t] and odds[t] > 0]
    weights = [odds[t] for t in tiers]
    if not tiers:
        tiers = [t for t in (NORMAL, RARE, UNIQUE) if options[t]]
        weights = [1] * len(tiers)
    if not tiers:
        return None
    tier = rng.choices(tiers, weights)[0]
    if tier == NORMAL:
        stat, values = rng.choice(plain)
        ordered = sorted(values)
        val_weights = [POOL['value_weights'].get(v, 1) for v in ordered]
        val = rng.choices(ordered, val_weights if sum(val_weights) > 0 else None)[0]
        return NORMAL, values[val], stat
    return tier, rng.choice(options[tier]), ''


def draw(seed: str, floor_no: int, max_floor: int, held) -> list[tuple[int, int]]:
    rng = random.Random(seed)
    odds = POOL['odds'][_third(floor_no, max_floor)]
    taken = {int(h) for h in held if h}
    stats: set[str] = set()
    picks = []
    for _ in range(3):
        pick = _pick_one(rng, odds, taken, stats)
        if pick is None:
            break
        picks.append(pick)
        taken.add(pick[1])
        if pick[2]:
            stats.add(pick[2])
    if POOL['last_floor_special'] and floor_no >= max_floor and picks and all(p[0] == NORMAL for p in picks):
        last = picks.pop()
        taken.discard(last[1])
        stats.discard(last[2])
        special_odds = (0, odds[RARE], odds[UNIQUE]) if odds[RARE] + odds[UNIQUE] > 0 else (0, 1, 1)
        picks.append(_pick_one(rng, special_odds, taken, stats) or last)
    return [(r, i) for r, i, _ in picks]


def candidates_text(picks) -> str:
    return ','.join('%d:%d:%d' % (r, ABILITY_TYPE, aid) for r, aid in picks)


def offered(text: str, ability_id: int) -> bool:
    target = str(int(ability_id))
    return any(part.split(':')[-1] == target for part in str(text or '').split(',') if part)


def kill_count(text: str) -> int:
    return sum(
        int(m.group(2))
        for m in (_KILL_PAIR.fullmatch(e.strip()) for e in str(text or '').split(','))
        if m
    )


def _loadout_kind_counts(loadout, kind: str) -> Counter:
    if not isinstance(loadout, dict):
        return Counter()
    fields = ('equipment', 'shift_equipment') if kind == 'equipment' else ('materia', 'shift_materia')
    counts = []
    for field in fields:
        raw = loadout.get(field)
        c: Counter = Counter()
        if isinstance(raw, dict):
            for v in raw.values():
                s = str(v or '')
                if s not in ('', '0'):
                    c[s] += 1
        elif isinstance(raw, list):
            for v in raw:
                s = str(v or '')
                if s not in ('', '0'):
                    c[s] += 1
        counts.append(c)
    return counts[0] | counts[1]


def _max_deck_worn_counts(player_or_data, *, kind: str = 'equipment') -> Counter:
    data = player_or_data.data if hasattr(player_or_data, 'data') else player_or_data
    if not isinstance(data, dict):
        return Counter()
    roster_list = [u for u in (data.get('roster') or []) if isinstance(u, dict) and u.get('instance_id') is not None]
    roster_by_id = {str(u['instance_id']): u for u in roster_list}
    party_root = data.get('party') or {}
    parties = [party_root] + [
        sp for sp in (party_root.get('special') or {}).values() if isinstance(sp, dict)
    ]
    max_worn: Counter = Counter()
    for p_obj in parties:
        if not isinstance(p_obj, dict):
            continue
        decks = [d for d in (p_obj.get('decks') or []) if isinstance(d, dict) and d.get('id') is not None]
        if not decks:
            deck_worn: Counter = Counter()
            for u in roster_list:
                deck_worn.update(_loadout_kind_counts(u, kind))
            for iid, cnt in deck_worn.items():
                if cnt > max_worn[iid]:
                    max_worn[iid] = cnt
            continue
        active = str(p_obj.get('active_deck', decks[0]['id']))
        deck_equips = p_obj.get('deck_equips')
        if not isinstance(deck_equips, dict):
            deck_equips = {}
        for d in decks:
            did = str(d['id'])
            saved_map = deck_equips.get(did)
            member_ids = []
            seen_m = set()
            for m in d.get('members') or []:
                if isinstance(m, dict) and m.get('instance_id') is not None:
                    uid = str(m['instance_id'])
                    if uid not in seen_m:
                        seen_m.add(uid)
                        member_ids.append(uid)
            deck_worn = Counter()
            if isinstance(saved_map, dict):
                for uid, loadout in saved_map.items():
                    uid_s = str(uid)
                    if uid_s in roster_by_id and isinstance(loadout, dict):
                        deck_worn.update(_loadout_kind_counts(loadout, kind))
                for uid_s in member_ids:
                    if uid_s in roster_by_id and uid_s not in saved_map:
                        deck_worn.update(_loadout_kind_counts(roster_by_id[uid_s], kind))
            elif p_obj is party_root and did == active:
                for u in roster_list:
                    deck_worn.update(_loadout_kind_counts(u, kind))
            else:
                for uid_s in member_ids:
                    if uid_s in roster_by_id:
                        deck_worn.update(_loadout_kind_counts(roster_by_id[uid_s], kind))
            for iid, cnt in deck_worn.items():
                if cnt > max_worn[iid]:
                    max_worn[iid] = cnt
    return max_worn


def _worn_equip_counts(player) -> Counter:
    return _max_deck_worn_counts(player.data, kind='equipment')


def _loadout_item_count(loadout, item_id: str) -> int:
    if not isinstance(loadout, dict):
        return 0
    normal = sum(1 for v in (loadout.get('equipment') or {}).values() if str(v) == item_id)
    shifted = sum(1 for v in (loadout.get('shift_equipment') or {}).values() if str(v) == item_id)
    return max(normal, shifted)


def _clear_item_from_loadout(loadout, item_id: str, need_reduce: int) -> int:
    if need_reduce <= 0 or not isinstance(loadout, dict):
        return 0
    cur = _loadout_item_count(loadout, item_id)
    if cur <= 0:
        return 0
    new_cap = max(0, cur - need_reduce)
    for field in ('equipment', 'shift_equipment'):
        eq = loadout.get(field)
        if not isinstance(eq, dict):
            continue
        matched = [s for s in sorted(eq, key=lambda k: (0, int(str(k))) if str(k).isdigit() else (1, str(k)))
                   if str(eq.get(s)) == item_id]
        while len(matched) > new_cap:
            eq[matched.pop()] = '0'
    return cur - new_cap


def _strip_excess_equip(player, item_id: str, max_keep: int) -> bool:
    target = str(item_id)
    cap = max(0, int(max_keep))
    changed = False
    party_root = player.data.get('party') or {}
    parties = [party_root] + [
        sp for sp in (party_root.get('special') or {}).values() if isinstance(sp, dict)
    ]
    for p_obj in parties:
        members_by_deck: dict[str, set[str]] = {}
        for deck in (p_obj.get('decks') or []):
            if not isinstance(deck, dict) or deck.get('id') is None:
                continue
            members_by_deck[str(deck['id'])] = {
                str(m['instance_id'])
                for m in (deck.get('members') or [])
                if isinstance(m, dict) and m.get('instance_id') is not None
            }
        for did, d_map in (p_obj.get('deck_equips') or {}).items():
            if not isinstance(d_map, dict):
                continue
            deck_total = sum(_loadout_item_count(l, target) for l in d_map.values())
            if deck_total <= cap:
                continue
            excess = deck_total - cap
            mset = members_by_deck.get(str(did), set())
            ordered_uids = sorted(d_map.keys(), key=lambda u: (1 if str(u) in mset else 0, str(u)))
            for uid in ordered_uids:
                if excess <= 0:
                    break
                freed = _clear_item_from_loadout(d_map.get(uid), target, excess)
                if freed > 0:
                    excess -= freed
                    changed = True

    roster = [u for u in (player.data.get('roster') or []) if isinstance(u, dict)]
    roster_total = sum(_loadout_item_count(u, target) for u in roster)
    if roster_total > cap:
        active_did = str(party_root.get('active_deck', '0'))
        active_members = {
            str(m['instance_id'])
            for d in (party_root.get('decks') or [])
            if isinstance(d, dict) and str(d.get('id')) == active_did
            for m in (d.get('members') or [])
            if isinstance(m, dict) and m.get('instance_id') is not None
        }
        excess = roster_total - cap
        ordered_units = sorted(
            roster,
            key=lambda u: (1 if str(u.get('instance_id')) in active_members else 0, str(u.get('instance_id') or '')),
        )
        for unit in ordered_units:
            if excess <= 0:
                break
            freed = _clear_item_from_loadout(unit, target, excess)
            if freed > 0:
                excess -= freed
                changed = True
    if changed:
        player.dirty = True
    return changed


def _take_base_equip(player, item_id: str, stripped_out: list[bool] | None = None) -> bool:
    if player.mode == 'frozen':
        return False
    import exvius_actions_expedition as eae
    eae._retain_owned_equipment()
    target = str(item_id)
    equipment = player.data.setdefault('inventory', {}).setdefault('equipment', [])
    matches = [r for r in equipment if isinstance(r, dict) and str(r.get('item_id')) == target]
    if not matches:
        return False
    total_count = sum(max(0, int(r.get('count', 0) or 0)) for r in matches)
    if total_count < 1:
        return False
    remaining = total_count - 1
    stripped = False
    if _worn_equip_counts(player).get(target, 0) > remaining:
        stripped = _strip_excess_equip(player, target, remaining)
    if stripped_out is not None and stripped:
        stripped_out.append(True)
    if remaining <= 0:
        equipment[:] = [r for r in equipment if not (isinstance(r, dict) and str(r.get('item_id')) == target)]
    else:
        primary = matches[0]
        primary['count'] = remaining
        if len(matches) > 1:
            equipment[:] = [
                r for r in equipment
                if r is primary or not (isinstance(r, dict) and str(r.get('item_id')) == target)
            ]
    player.dirty = True
    return True


def _give_base_equip(player, item_id: str) -> None:
    if player.mode == 'frozen':
        return
    equipment = player.data.setdefault('inventory', {}).setdefault('equipment', [])
    row = next((r for r in equipment if str(r.get('item_id')) == str(item_id)), None)
    if row is None:
        equipment.append({'item_id': int(item_id), 'count': 1})
    else:
        row['count'] = int(row.get('count', 0) or 0) + 1
    player.dirty = True


def _event_info_record(ps, player) -> dict:
    _, floors = _area_floors(ps, ACTIVE_AREA)
    first_mission = str(floors[0]['qo3PECw6']) if floors else '7860101'
    st = _read_eg_state(player)
    run = st.get('run')
    growing = ''
    playing = ''
    if isinstance(run, dict):
        growing = '%d:%s' % (EQUIP_TYPE, run['custom_id'])
        nf = int(run.get('next_floor', 1))
        mf = int(run.get('max_floor', len(floors)))
        if nf <= mf and nf <= len(floors):
            m = floors[nf - 1]
            diff = str(m.get('52KBR9qV') or '0')
            playing = '%s,%s,%d,%d,%s,0' % (run['dungeon_id'], m['qo3PECw6'], nf, mf, diff)
    return {
        'h3N2ZU5Q': CATEGORY_CSV,
        'qhMKRz81': '0@%s' % first_mission,
        'J1YX9kmM': growing,
        'aXqD3i9J': playing,
        '93Y6evuT': '',
        '7iJpH5zZ': '',
        '1Zsh27mS': '',
    }


def run_tags(ps, player, custom_deleted: bool = False) -> dict:
    st = _read_eg_state(player)
    run = st.get('run')
    pending = isinstance(run, dict) and run.get('phase') == 'pick'
    records = custom_records(player)
    groups = player.groups()
    out = {
        '1P4YjSbT': [_event_info_record(ps, player)],
        '81kzGcgF': [{'ah9URJd7': '0', 'cEVau7d8': '0' if pending else '1'}],
        'MBPCGT84': groups['MBPCGT84'],
        'Md0N5abE': groups['Md0N5abE'],
        '3oU9Ktb7': groups['3oU9Ktb7'],
        'J3pAG0I5': groups['J3pAG0I5'],
        'bvd6n4u2': [{'3KJpzuC5': str(run.get('hp_snapshot') or '') if isinstance(run, dict) else ''}],
    }
    if records or custom_deleted:
        out['uRZxw78i'] = records
    if pending and run.get('candidates'):
        out['5yLD4dYI'] = [{'UJz5QED2': str(run['candidates'])}]
    return out


def _finish_run(player, keep_before: bool) -> bool:
    if player is None or getattr(player, 'mode', None) == 'frozen':
        return False
    st = eg_state(player)
    run = st.get('run')
    if not isinstance(run, dict):
        return False
    final = str((run.get('before_ex_learn') if keep_before else run.get('ex_learn')) or '')
    cid = str(run.get('custom_id') or '')
    base_id = str(run.get('base_item_id') or '')
    st['run'] = None
    if not any(parse_slots(final)):
        st.get('custom', {}).pop(cid, None)
        if cid:
            for unit in (player.data.get('roster') or []):
                if not isinstance(unit, dict):
                    continue
                for field in ('equipment', 'shift_equipment'):
                    eq = unit.get(field)
                    if isinstance(eq, dict):
                        for pos, val in list(eq.items()):
                            if str(val) == cid:
                                eq[pos] = '0'
            preg = player.data.get('exvius_party_register')
            if isinstance(preg, dict):
                for slot in (preg.get('slots') or {}).values():
                    if isinstance(slot, dict):
                        for loadout in (slot.get('loadouts') or {}).values():
                            if isinstance(loadout, dict):
                                for field in ('equipment', 'shift_equipment'):
                                    eq = loadout.get(field)
                                    if isinstance(eq, dict):
                                        for pos, val in list(eq.items()):
                                            if str(val) == cid:
                                                eq[pos] = '0'
            party_root = player.data.get('party') or {}
            for p_obj in [party_root] + [sp for sp in (party_root.get('special') or {}).values() if isinstance(sp, dict)]:
                for d_map in (p_obj.get('deck_equips') or {}).values():
                    if not isinstance(d_map, dict):
                        continue
                    for loadout in d_map.values():
                        if not isinstance(loadout, dict):
                            continue
                        for field in ('equipment', 'shift_equipment'):
                            eq = loadout.get(field)
                            if isinstance(eq, dict):
                                for pos, val in list(eq.items()):
                                    if str(val) == cid:
                                        eq[pos] = '0'
            favs = player.data.get('favorite_equips')
            if isinstance(favs, dict):
                for loadout in favs.values():
                    if not isinstance(loadout, dict):
                        continue
                    for field in ('equipment', 'shift_equipment'):
                        eq = loadout.get(field)
                        if isinstance(eq, dict):
                            for pos, val in list(eq.items()):
                                if str(val) == cid:
                                    eq[pos] = '0'
        _give_base_equip(player, base_id)
        player.dirty = True
        return True
    rec = st.setdefault('custom', {}).setdefault(cid, {'base_item_id': base_id})
    rec['base_item_id'] = base_id
    rec['ex_learn'] = final
    rec['before_ex_learn'] = ''
    player.dirty = True
    return False


def _refresh_reply(ea, ps, spec, extra: dict | None = None) -> dict:
    ref = getattr(ea, '_refresh', None)
    out = ref(spec) if callable(ref) else {**(spec if isinstance(spec, dict) else {}), **ea.State.player.groups()}
    if extra:
        out.update(extra)
    return out


def _season_reward_rows(ps, event_id: str = REWARD_EVENT_ID) -> list[dict]:
    raw = ps._load_ndjson('F_SEASON_EVENT_REWARD_MST.ndjson').get('__rows__', [])
    rows = [r for r in raw if isinstance(r, dict) and str(r.get('pvS5A4kE') or '') == str(event_id)]
    rows.sort(key=lambda r: (
        int(r['1UB3Hqfc']) if str(r.get('1UB3Hqfc', '')).isdigit() else 0,
        int(r['rYGk3Q7t']) if str(r.get('rYGk3Q7t', '')).isdigit() else 0,
    ))
    return rows


def _parse_reward_spec(text: str) -> tuple[int, int, int] | None:
    parts = str(text or '').split(':')
    if len(parts) == 2 and parts[0] == '30' and parts[1].isdigit():
        amount = int(parts[1])
        return (30, 0, amount) if amount > 0 else None
    if len(parts) < 3 or not (parts[0].isdigit() and parts[1].isdigit() and parts[2].isdigit()):
        return None
    kind, iid, count = int(parts[0]), int(parts[1]), int(parts[2])
    return (kind, iid, count) if count > 0 else None


def reward_label(ps, kind: int, iid: int) -> str:
    if kind == 30:
        return '길'
    key = '%d:%d' % (kind, iid)
    if key in REWARD_KO_NAMES:
        return REWARD_KO_NAMES[key]
    if kind == EQUIP_TYPE:
        row = _equip_table(ps).get(str(iid))
    elif kind == 20:
        row = ps._load_ndjson('F_ITEM_MST.ndjson', 'tL6G9egd').get(str(iid))
    elif kind == POTION_ITEM_TYPE:
        row = ps._load_ndjson('F_IMPORTANT_ITEM_MST.ndjson', '2dfixko3').get(str(iid))
    elif kind == 10:
        row = ps._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B').get(str(iid))
    else:
        row = None
    return str((row or {}).get('G4L0YIB2') or key)


def credit_point_rewards(ps, player, event_id: str | None = None) -> list[str]:
    if player is None or player.mode == 'frozen':
        return []
    active_sid, _, _, _, _ = ensure_season(ps, player)
    if event_id is not None and str(event_id) != str(active_sid):
        return []
    target_eid = str(active_sid)
    st = eg_state(player)
    points = int(st.get('points', 0) or 0)
    claimed_list = st.setdefault('claimed_rewards', [])
    claimed_set = {str(x) for x in claimed_list}
    cycle_offset = int(st.get('season_cycle', 0) or 0) * 100_000_000
    rows = _season_reward_rows(ps, target_eid)
    newly_claimed: list[str] = []
    for row in rows:
        rid = str(row.get('rYGk3Q7t') or '')
        if not rid or not rid.isdigit() or rid in claimed_set:
            continue
        threshold = int(row['1UB3Hqfc']) if str(row.get('1UB3Hqfc', '')).isdigit() else 0
        if threshold > points:
            continue
        parsed = _parse_reward_spec(row.get('dX6cor8j'))
        if parsed is None:
            continue
        kind, iid, count = parsed
        if not player._can_credit({'kind': kind, 'id': iid, 'count': count}):
            continue
        label = reward_label(ps, kind, iid)
        mail = player.deliver_mail(
            '무구강화 달성 보상 (%s pt)' % format(threshold, ','),
            [(kind, iid, count)],
            mail_id=MAIL_ID_OFFSET + cycle_offset + int(rid),
            message='무구강화 이벤트(%s) %s pt 달성 보상: %s x%d' % (target_eid, format(threshold, ','), label, count),
        )
        if mail is not None:
            claimed_list.append(rid)
            claimed_set.add(rid)
            newly_claimed.append(rid)
            player.dirty = True
    row_ids = {str(r.get('rYGk3Q7t') or '') for r in rows if str(r.get('rYGk3Q7t') or '').isdigit()}
    if row_ids and len(claimed_set & row_ids) >= len(row_ids) and event_id in (None, active_sid):
        nxt_sid, nxt_idx, total, _, _ = advance_season(ps, player)
        print('JP equip-grow: all %d tiers claimed on %s -> auto-advanced to season %d/%d (%s)'
              % (len(rows), target_eid, nxt_idx + 1, total, nxt_sid), flush=True)
    return newly_claimed


def _wrap_html_doc(title: str, body: str) -> str:
    return (
        '<!doctype html><html lang="ko"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>' + escape(title) + '</title><style>'
        'body{margin:0;padding:14px;background:#16091c;color:#f7eed9;font:15px/1.55 sans-serif}'
        'h1{margin:0 0 12px;font-size:20px;color:#ffd978}'
        'h2{margin:18px 0 8px;font-size:16px;color:#ffd978;border-left:4px solid #d9822b;padding-left:8px}'
        '.card{background:#24112e;border:1px solid #6b417a;border-radius:8px;padding:12px;margin-bottom:12px}'
        '.stat-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}'
        '.stat{background:#2f173c;border-radius:6px;padding:8px 10px}'
        '.stat .k{font-size:12px;color:#d6b8e3}.stat .v{font-size:16px;font-weight:700;color:#ffe69b;margin-top:2px}'
        '.sub{margin:8px 0 0;font-size:13px;color:#d6b8e3}'
        'ul{margin:6px 0 0;padding-left:18px}li{margin:4px 0}'
        'table{width:100%;border-collapse:collapse;background:#24112e;margin-top:6px}'
        'th,td{padding:8px 9px;border:1px solid #593566;text-align:left;font-size:14px}'
        'th{background:#381b47;color:#ffd978}td:first-child{white-space:nowrap;text-align:right;width:82px}'
        'td:last-child{white-space:nowrap;text-align:center}'
        'tr.done{background:#1b332f}tr.done td{color:#c9f5df}'
        '.badge{display:inline-block;padding:2px 7px;border-radius:4px;font-size:12px;font-weight:700}'
        '.badge.ok{background:#236647;color:#d8ffe9}.badge.todo{background:#43284f;color:#d2badb}'
        '.season-bar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;'
        'background:#2f173c;border:1px solid #8a56a3;border-radius:6px;padding:9px 11px;margin-bottom:10px}'
        '.season-info{font-size:13px;color:#f3e2ff}.season-info b{color:#ffd978}'
        '.btn-reset{display:inline-block;padding:7px 12px;border-radius:6px;background:linear-gradient(180deg,#d9822b,#a85a12);'
        'color:#fff;font-weight:700;font-size:13px;text-decoration:none;border:1px solid #ffd978;cursor:pointer}'
        '.btn-reset.armed{background:linear-gradient(180deg,#c93b2b,#8c2216);border-color:#ffb3a7}'
        '.flash-ok{background:#1b3b2f;border:1px solid #48b583;color:#d8ffe9;border-radius:6px;padding:8px 10px;margin-bottom:10px;font-size:13px;font-weight:700}'
        '@media (min-width:600px){html{zoom:1.35}}@media (min-width:840px){html{zoom:1.6}}'
        '</style></head><body>' + body + '</body></html>'
    )


def _summary_and_ladder_html(ps, player, event_id: str | None = None, switched: bool = False) -> tuple[str, str]:
    sid, s_idx, s_total, _, s_end = ensure_season(ps, player)
    target_eid = str(event_id or sid)
    st = _read_eg_state(player) if player is not None else _empty_eg_state()
    points = int(st.get('points', 0) or 0)
    potions = int(player.item_count(POTION_ITEM_TYPE, POTION_ITEM_ID)) if player is not None else 0
    claimed = {str(x) for x in st.get('claimed_rewards', [])}
    rows = _season_reward_rows(ps, target_eid)
    rem = max(0, s_end - int(time.time()))
    rem_days, rem_hours = rem // 86400, (rem % 86400) // 3600
    end_txt = time.strftime('%Y-%m-%d %H:%M', time.localtime(s_end))

    next_goal = None
    tr_parts = []
    for r in rows:
        rid = str(r.get('rYGk3Q7t') or '')
        pts = int(r['1UB3Hqfc']) if str(r.get('1UB3Hqfc', '')).isdigit() else 0
        parsed = _parse_reward_spec(r.get('dX6cor8j'))
        if parsed is not None:
            if parsed[0] == 30:
                label = '%s 길' % format(parsed[2], ',')
            else:
                label = '%s ×%s' % (reward_label(ps, parsed[0], parsed[1]), format(parsed[2], ','))
        else:
            label = str(r.get('dX6cor8j') or '')
        done = rid in claimed or points >= pts
        if not done and next_goal is None:
            next_goal = pts
        badge = '<span class="badge ok">지급 완료</span>' if rid in claimed else (
            '<span class="badge ok">달성</span>' if done else '<span class="badge todo">미달성</span>'
        )
        tr_parts.append(
            '<tr class="%s"><td>%s pt</td><td>%s</td><td>%s</td></tr>' % (
                'done' if done else '', format(pts, ','), escape(label), badge,
            )
        )

    goal_note = (
        '다음 보상까지 <b>%s pt</b> 남음 (달성 시 우편함 자동 지급)' % format(next_goal - points, ',')
        if next_goal is not None
        else '모든 달성 보상을 획득했습니다!'
    )
    flash_html = (
        '<div class="flash-ok">다음 시즌(시즌 %d / %d, #%s)으로 전환되었습니다! (포인트가 초기화되었습니다.)</div>'
        % (s_idx + 1, s_total, escape(target_eid))
        if switched
        else ''
    )
    season_bar = (
        '<div class="season-bar">'
        '<div class="season-info"><b>시즌 %d / %d</b> (보상 #%s)<br>'
        '남은 기간: %d일 %d시간 (%s까지 · 7일 주기 자동 순환)</div>'
        '<a class="btn-reset" href="/lapis/content/howtoplay/howtoplay_bugukyouka.html?reset_season=1" '
        'onclick="if(!this.dataset.armed){this.dataset.armed=1;this.className=\'btn-reset armed\';'
        'this.textContent=\'한 번 더 눌러 다음 시즌 전환 확정\';return false;}">'
        '다음 시즌으로 넘어가기 (보상 리셋)</a></div>'
    ) % (s_idx + 1, s_total, escape(target_eid), rem_days, rem_hours, escape(end_txt))
    summary_html = (
        '<div class="card">%s%s<div class="stat-grid">'
        '<div class="stat"><div class="k">누적 이벤트 포인트</div><div class="v">%s pt</div></div>'
        '<div class="stat"><div class="k">보유 오브 회복약</div><div class="v">%s개</div></div>'
        '<div class="stat"><div class="k">포인트 달성 보상</div><div class="v">%d / %d 단계</div></div>'
        '<div class="stat"><div class="k">클리어 포인트</div><div class="v">층수×%d + 처치×%d</div></div>'
        '</div><p class="sub">%s</p></div>'
    ) % (flash_html, season_bar, format(points, ','), format(potions, ','), len(claimed), len(rows),
         POINTS_PER_FLOOR, POINTS_PER_KILL, goal_note)
    table_html = (
        '<h2>포인트 달성 보상 목록 — 시즌 %d (%d단계)</h2>'
        '<table><thead><tr><th>필요 PT</th><th>보상 내용</th><th>상태</th></tr></thead>'
        '<tbody>%s</tbody></table>'
    ) % (s_idx + 1, len(rows), ''.join(tr_parts))
    return summary_html, table_html


def equip_grow_howto_page(ps, player, event_id: str | None = None, switched: bool = False) -> str:
    summary_html, table_html = _summary_and_ladder_html(ps, player, event_id, switched=switched)
    guide_html = (
        '<div class="card"><h2>무구강화 이벤트 안내 (단철성 멜피키아)</h2><ul>'
        '<li>하단 <b>「강화할 장비 선택」</b>에서 무기를 선택하고 전용 파티로 1층~10층에 도전하세요.</li>'
        '<li>각 층 입장 시 무구강화 오브를 <b>1개</b> 소모합니다. (최대 10개 / 3분마다 1개 자동 회복)</li>'
        '<li>오브가 부족할 때 <b>오브 회복약</b>(중요 아이템) 1개로 오브를 전부 채울 수 있습니다.</li>'
        '<li>층을 클리어하면 랜덤 어빌리티 3개 중 1개를 골라 무기에 최대 <b>3슬롯</b>까지 부여할 수 있습니다.</li>'
        '<li>깊은 층(특히 10층)일수록 <b>레어·고유 어빌리티</b>(무기종류별 공/마+20% 등) 등장 확률이 높아집니다.</li>'
        '<li><b>패배 및 포기 규칙</b>: 1층 패배나 「포기」 시 탈락 처리되며 무기 어빌리티가 도전 전 상태로 되돌아갑니다. '
        '2층 이후 패배 시에는 <b>100 라피스</b>를 소비해 지금까지 얻은 어빌리티를 유지한 채 귀환할 수 있습니다.</li>'
        '</ul></div>'
    )
    return _wrap_html_doc('무구강화 이벤트', '<h1>단철성 멜피키아 — 무구강화 이벤트</h1>' + summary_html + guide_html + table_html)


def equip_grow_reward_page(ps, player, event_id: str | None = None, switched: bool = False) -> str:
    summary_html, table_html = _summary_and_ladder_html(ps, player, event_id, switched=switched)
    return _wrap_html_doc('무구강화 달성 상황', '<h1>무구강화 달성 보상 현황</h1>' + summary_html + table_html)


def _install_web_routes(server, ps, fp) -> None:
    import contextlib
    import sys

    try:
        import local_game as lg
        if hasattr(lg, 'LocalGame') and not getattr(lg.LocalGame, '_eg_req_patched', False):
            orig_req = lg.LocalGame.request

            def _eg_request(self, method, path, body=b'', headers=None):
                if isinstance(path, str) and path.startswith('//'):
                    head = path.split('?', 1)[0]
                    if head.endswith(REWARD_URL_SUFFIX) or head.endswith(HOWTO_URL_SUFFIX):
                        path = '/' + path.lstrip('/')
                return orig_req(self, method, path, body=body, headers=headers)

            lg.LocalGame.request = _eg_request
            lg.LocalGame._eg_req_patched = True
    except ImportError:
        pass

    candidates = []
    if server is not None and hasattr(server, 'Handler'):
        candidates.append(server.Handler)
    for mod in list(sys.modules.values()):
        h = getattr(mod, 'Handler', None)
        if h is not None and h not in candidates:
            candidates.append(h)

    for handler_cls in candidates:
        if not hasattr(handler_cls, '_cdn_fetch') or getattr(handler_cls, '_eg_cdn_patched', False):
            continue
        orig_cdn_fetch = handler_cls._cdn_fetch
        srv_mod = server if (server is not None and hasattr(server, 'STATE_LOCK')) else sys.modules.get('capture_server')

        def _eg_cdn_fetch(self, _orig=orig_cdn_fetch, _srv=srv_mod):
            url_parts = urllib.parse.urlsplit(self.path)
            clean_path = urllib.parse.unquote(url_parts.path)
            is_howto = clean_path.endswith(HOWTO_URL_SUFFIX) or clean_path == HOWTO_LEGACY_PATH
            is_reward = clean_path.endswith(REWARD_URL_SUFFIX)
            if not (is_howto or is_reward):
                return _orig(self)
            qs = urllib.parse.parse_qs(url_parts.query)
            reset_req = (qs.get('reset_season') or [''])[0] == '1'
            lock = getattr(_srv, 'STATE_LOCK', None)
            with (lock if lock is not None else contextlib.nullcontext()):
                player = fp.State.player
                is_head = (getattr(self, 'command', 'GET') == 'HEAD')
                is_frozen = (player is None or getattr(player, 'mode', None) == 'frozen')
                switched = False
                if reset_req and not is_head and not is_frozen:
                    active_sid = advance_season(ps, player)[0]
                    switched = True
                    if _srv is not None and hasattr(_srv, 'st') and hasattr(_srv.st, 'save_state'):
                        _srv.st.save_state()
                    event_id = active_sid
                else:
                    active_sid = ensure_season(ps, player)[0] if player is not None else REWARD_EVENT_ID
                    event_id = str((qs.get('EventId') or [active_sid])[0] or active_sid)
                if not is_head and not is_frozen:
                    credit_point_rewards(ps, player, active_sid)
                    if player.dirty and _srv is not None and hasattr(_srv, 'st') and hasattr(_srv.st, 'save_state'):
                        _srv.st.save_state()
                html = (
                    equip_grow_howto_page(ps, player, event_id, switched=switched)
                    if (is_howto or switched)
                    else equip_grow_reward_page(ps, player, event_id, switched=switched)
                )
            data = html.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            if getattr(self, 'command', 'GET') != 'HEAD':
                self.wfile.write(data)
            return

        handler_cls._cdn_fetch = _eg_cdn_fetch
        handler_cls._eg_cdn_patched = True


def _refuse_reply(eae, eam, ea, ps, spec, message: str) -> dict:
    return _refresh_reply(
        ea, ps, spec,
        {'bCf65yoK': [{'D8aznm56': '1', '5oHZM9zK': '2', 'Wk1v6upb': str(message)}]},
    )


CUSTOM_QUARANTINE_KEY = 'custom_quarantine'


def _custom_state_of(ps, cid_s: str, rec, equips: dict, cache: dict) -> tuple[str, str]:
    """Classify one `exvius_equip_grow.custom` record.

    'valid'    -- the master serves its base item and every learned ability: serve it.
    'unloaded' -- the base row is missing from F_EQUIP_ITEM_MST: KEEP it (a crafted item is the player's
                  data; a pack that lost a row must not delete it), exactly as before.
    'bad'      -- unusable right now (id below the custom band, not an object, unknown ability id). The
                  record is quarantined, never deleted, and returns when the master makes it valid again.
    """
    if not _is_custom_id(cid_s):
        return 'bad', f'custom equip id {cid_s!r} is below {CUSTOM_OFFSET}'
    if not isinstance(rec, dict):
        return 'bad', f'custom equip {cid_s} is not an object'
    base_id = str(rec.get('base_item_id') or '')
    if not base_id or equips.get(base_id) is None:
        allow_unloaded_gl = False
        if _is_gl_equip_id(base_id):
            if 'has_gl_equips' not in cache:
                cache['has_gl_equips'] = any(_is_gl_equip_id(k) for k in equips)
            allow_unloaded_gl = not cache['has_gl_equips']
        if not allow_unloaded_gl:
            return 'unloaded', f'base {base_id!r} is missing from F_EQUIP_ITEM_MST'
    slots = parse_slots(rec.get('ex_learn', '')) + parse_slots(rec.get('before_ex_learn', ''))
    if any(slots):
        if 'abilities' not in cache:
            cache['abilities'] = _ability_table(ps)
        abilities = cache['abilities']
        if abilities:
            bad_ab = [a for a in slots if a and abilities.get(str(a)) is None]
            if bad_ab:
                return 'bad', f'custom equip {cid_s} names unknown ability id {bad_ab[0]}'
    return 'valid', ''


def _custom_validator(ps, equips: dict):
    """`jp_equip_recover` rule: a custom record may be restored only when the live masters serve it."""
    cache: dict = {}

    def ok(cid_s, rec):
        state, reason = _custom_state_of(ps, str(cid_s), rec, equips, cache)
        return state == 'valid', reason

    return ok


def _inspect_custom_state(ps, data, reasons: dict | None = None) -> tuple[set[str], list[str], list[str]]:
    issues: list[str] = []
    valid_cids: set[str] = set()
    bad_cids: list[str] = []
    if not isinstance(data, dict):
        return valid_cids, bad_cids, issues
    eg = data.get('exvius_equip_grow')
    customs = (eg.get('custom') or {}) if isinstance(eg, dict) else {}
    if not customs:
        if isinstance(eg, dict) and isinstance(eg.get('run'), dict):
            run_cid = str(eg['run'].get('custom_id') or '')
            issues.append(f'active equip grow run references missing custom equip {run_cid!r}')
        return valid_cids, bad_cids, issues
    equips = _equip_table(ps)
    if not equips:
        for cid, rec in list(customs.items()):
            cid_s = str(cid)
            if _is_custom_id(cid_s) and isinstance(rec, dict):
                valid_cids.add(cid_s)
        return valid_cids, bad_cids, issues
    cache: dict = {}
    for cid, rec in list(customs.items()):
        cid_s = str(cid)
        state, reason = _custom_state_of(ps, cid_s, rec, equips, cache)
        if state == 'bad':
            issues.append(reason)
            bad_cids.append(cid_s)
            if reasons is not None:
                reasons[cid_s] = reason
        elif state == 'unloaded':
            print(f'state: custom equip {cid_s}: {reason} -- keeping it (pack may be incomplete)', flush=True)
            valid_cids.add(cid_s)
        else:
            valid_cids.add(cid_s)
    if isinstance(eg, dict) and isinstance(eg.get('run'), dict):
        run_cid = str(eg['run'].get('custom_id') or '')
        if run_cid not in valid_cids:
            issues.append(f'active equip grow run references missing custom equip {run_cid!r}')
    return valid_cids, bad_cids, issues


def _quarantine_customs(data: dict, bad_cids, reasons: dict) -> int:
    """Park unusable custom definitions instead of deleting them (a hotfix must never destroy player data).

    The definition is kept verbatim under `exvius_equip_grow.custom_quarantine`; a slot that still wears
    it is quarantined by the ordinary equipment pass (`jp_orphan_equipment`), so both come back together
    once the base/ability master serves the record again (`_restore_quarantined_customs`).
    """
    eg = data.get('exvius_equip_grow') if isinstance(data, dict) else None
    customs = eg.get('custom') if isinstance(eg, dict) else None
    if not isinstance(customs, dict) or not bad_cids:
        return 0
    quarantine = eg.get(CUSTOM_QUARANTINE_KEY)
    if not isinstance(quarantine, dict):
        quarantine = eg[CUSTOM_QUARANTINE_KEY] = {}
    moved = 0
    for cid in bad_cids:
        rec = customs.pop(cid, None)
        if not isinstance(rec, dict):
            continue
        quarantine[str(cid)] = {
            'rec': rec,
            'reason': str(reasons.get(cid) or 'invalid custom equip'),
            'at': int(time.time()),
        }
        moved += 1
        print(f'state: quarantined custom equip {cid!r} (kept, not deleted): {reasons.get(cid) or ""}', flush=True)
    return moved


def _restore_quarantined_customs(ps, data: dict) -> int:
    """Put a quarantined custom definition back once the live masters can serve it again."""
    eg = data.get('exvius_equip_grow') if isinstance(data, dict) else None
    quarantine = eg.get(CUSTOM_QUARANTINE_KEY) if isinstance(eg, dict) else None
    if not isinstance(quarantine, dict) or not quarantine:
        return 0
    equips = _equip_table(ps)
    if not equips:
        return 0                      # a half-applied pack cannot judge: keep everything quarantined
    customs = eg.get('custom')
    if not isinstance(customs, dict):
        customs = eg['custom'] = {}
    cache: dict = {}
    restored = 0
    for cid, entry in list(quarantine.items()):
        rec = entry.get('rec') if isinstance(entry, dict) else entry
        if not isinstance(rec, dict):
            continue
        state, _reason = _custom_state_of(ps, str(cid), rec, equips, cache)
        if state == 'bad':
            continue                  # only a record the masters call unusable stays parked
        customs[str(cid)] = rec
        quarantine.pop(cid, None)
        restored += 1
        print(f'state: restored quarantined custom equip {cid} (base {rec.get("base_item_id")})', flush=True)
    if not quarantine:
        eg.pop(CUSTOM_QUARANTINE_KEY, None)
    return restored


_TLS = threading.local()


def _vc_part_tokens(part: str) -> set[str]:
    segs = [s.strip() for s in part.split('-')]
    if len(segs) == 1:
        return {segs[0]} if segs[0] not in ('', '0') else set()
    if len(segs) == 2:
        if segs[1] in ('', '0'):
            return set()
        if segs[0] in ('', '0', '1'):
            return {segs[1]}
        return {segs[0], segs[1]}
    return {s for s in segs[1:] if s not in ('', '0')}


def _scrub_vc_value(val, owned_vc_uids: set[str]) -> tuple[str, bool]:
    text = str(val or '').strip()
    if not text:
        return '', False

    forms = text.split('|')
    cleaned_forms: list[str] = []
    any_unowned = False
    any_owned = False

    for form in forms:
        form_s = form.strip()
        if not form_s:
            cleaned_forms.append('')
            continue
        kept_parts: list[str] = []
        form_had_unowned = False
        form_has_owned = False
        for part in form_s.split('@'):
            part_s = part.strip()
            if not part_s:
                continue
            toks = _vc_part_tokens(part_s)
            if not toks:
                kept_parts.append(part_s)
            elif toks.intersection(owned_vc_uids):
                kept_parts.append(part_s)
                form_has_owned = True
                any_owned = True
            else:
                form_had_unowned = True
                any_unowned = True
        if not form_had_unowned:
            cleaned_forms.append(form_s)
        elif form_has_owned:
            cleaned_forms.append('@'.join(kept_parts))
        else:
            cleaned_forms.append('0-0' if len(forms) > 1 else '')

    if not any_unowned:
        return text, False
    if not any_owned:
        return '', True
    return '|'.join(cleaned_forms), True


def _vc_value_is_unowned(val, owned_vc_uids: set[str]) -> bool:
    return _scrub_vc_value(val, owned_vc_uids)[1]


def scrub_unowned_vision_cards(data: dict, *, allow_empty: bool = False) -> int:
    if not isinstance(data, dict) or 'vision_cards' not in data:
        return 0
    raw_vcs = data.get('vision_cards')
    if not isinstance(raw_vcs, list) or (len(raw_vcs) == 0 and not allow_empty):
        return 0
    if any(not isinstance(c, dict) for c in raw_vcs):
        return 0
    owned_vc_uids = {
        uid
        for c in raw_vcs
        for uid in (str(c.get('user_vc_id') or c.get('vc_id') or '').strip(),)
        if uid and uid != '0'
    }
    cleared = 0
    for unit in data.get('roster') or []:
        if not isinstance(unit, dict):
            continue
        iid = str(unit.get('instance_id') or '')
        for field in ('vision_card', 'shift_vision_card'):
            old_val = unit.get(field)
            new_val, changed = _scrub_vc_value(old_val, owned_vc_uids)
            if changed:
                unit[field] = new_val
                cleared += 1
                print(f'state: stripped unowned {field} {old_val!r} -> {new_val!r} from roster instance {iid}', flush=True)

    party_reg = data.get('exvius_party_register') or {}
    if isinstance(party_reg, dict):
        slots = party_reg.get('slots')
        if isinstance(slots, dict):
            for slot_key, slot_rec in slots.items():
                loadouts = slot_rec.get('loadouts') if isinstance(slot_rec, dict) else None
                if not isinstance(loadouts, dict):
                    continue
                for uid, loadout in loadouts.items():
                    if not isinstance(loadout, dict):
                        continue
                    for field in ('vision_card', 'shift_vision_card'):
                        old_val = loadout.get(field)
                        new_val, changed = _scrub_vc_value(old_val, owned_vc_uids)
                        if changed:
                            loadout[field] = new_val
                            cleared += 1
                            print(f'state: stripped unowned saved {field} {old_val!r} -> {new_val!r} from slot {slot_key} unit {uid}', flush=True)

    party_root = data.get('party') or {}
    if isinstance(party_root, dict):
        special_map = party_root.get('special')
        parties = [party_root] + (
            [sp for sp in special_map.values() if isinstance(sp, dict)]
            if isinstance(special_map, dict) else []
        )
        for p_obj in parties:
            deck_equips = p_obj.get('deck_equips')
            if not isinstance(deck_equips, dict):
                continue
            for did_k, d_map in deck_equips.items():
                if not isinstance(d_map, dict):
                    continue
                for uid, loadout in d_map.items():
                    if not isinstance(loadout, dict):
                        continue
                    for field in ('vision_card', 'shift_vision_card'):
                        old_val = loadout.get(field)
                        new_val, changed = _scrub_vc_value(old_val, owned_vc_uids)
                        if changed:
                            loadout[field] = new_val
                            cleared += 1
                            print(f'state: stripped unowned deck {did_k} {field} {old_val!r} -> {new_val!r} for unit {uid}', flush=True)
    favs = data.get('favorite_equips')
    if isinstance(favs, dict):
        for uid, loadout in favs.items():
            if not isinstance(loadout, dict):
                continue
            for field in ('vision_card', 'shift_vision_card'):
                old_val = loadout.get(field)
                new_val, changed = _scrub_vc_value(old_val, owned_vc_uids)
                if changed:
                    loadout[field] = new_val
                    cleared += 1
                    print(f'state: stripped unowned favorite {field} {old_val!r} -> {new_val!r} for unit {uid}', flush=True)
    return cleared


ORPHAN_EQUIP_KEY = 'jp_orphan_equipment'

#: `F_EQUIP_ITEM_MST` must carry roughly this many rows before an unknown id means anything. The live JP
#: pack ships 4,301 rows; an empty table or a handful of rows is a half-applied data pack (the client booted
#: between extraction steps), NOT save corruption. Only in that case may an unknown equipment id be
#: served as a warning; at a normal row count it stays a hard issue, because a genuinely unknown id is
#: either corruption or a hand-edited save and the load must refuse it.
#:
#: A row count alone misses rev17: 3,902 rows (399 short of normal) that carried only 187 of the 586
#: hotfix-band ids. `_equipment_master_incomplete` therefore also requires the band coverage that
#: `jp_equip_recover` measures.
EQUIP_MASTER_MIN_ROWS = 3000


def _equipment_master_incomplete(equips: dict) -> bool:
    """A pack too thin to judge an unknown id: empty, far short of normal, or missing part of the band."""
    if not equips or len(equips) < EQUIP_MASTER_MIN_ROWS:
        return True
    try:
        import jp_equip_recover as _recover  # noqa: PLC0415 - same overlay, kept optional
    except Exception:  # noqa: BLE001 - fall back to the row count; never break the load over a diagnostic
        return False
    return _recover.master_incomplete(equips)



def _equipment_bag_count(data: dict, iid: str) -> int:
    """How many copies of `iid` the inventory row carries right now."""
    bag = ((data.get('inventory') or {}).get('equipment') or []) if isinstance(data, dict) else []
    total = 0
    for row in bag if isinstance(bag, list) else []:
        if isinstance(row, dict) and str(row.get('item_id')) == str(iid):
            total += int(row.get('count') or 0)
        elif not isinstance(row, dict) and row is not None and str(row) == str(iid):
            total += 1
    return total


def _lower_equipment_floor(data: dict, iid: str, keep: int = 0) -> None:
    """Undo one floor copy of `iid`, never dropping below `keep` (what the bag held originally).

    The quarantine pass raises `inventory.equipment` so a copy that only lived in a slot stays owned.
    When the master comes back and the slot is restored, without this the same copy stays in the bag as
    well: a ghost row the player can never spend. `keep` is the bag count captured at quarantine time.
    """
    inventory = data.get('inventory')
    bag = inventory.get('equipment') if isinstance(inventory, dict) else None
    if not isinstance(bag, list):
        return
    for idx, row in enumerate(bag):
        match = (isinstance(row, dict) and str(row.get('item_id')) == str(iid))
        if not match:
            continue
        current = int(row.get('count') or 0)
        new_count = max(int(keep or 0), current - 1)
        if new_count <= 0:
            del bag[idx]
            print(f'state: dropped the floor row of equipment {iid} (restored to a worn slot)', flush=True)
        elif new_count != current:
            row['count'] = new_count
            print(f'state: lowered the floor row of equipment {iid} {current} -> {new_count}', flush=True)
        return


def _equipment_owners(data: dict) -> dict:
    """Owned copies per id projected from the roster, using `equip_item_rows`' per-unit max(normal, shift)."""
    counts: dict = {}
    for unit in (data.get('roster') or []) if isinstance(data, dict) else []:
        if not isinstance(unit, dict):
            continue
        normal = Counter(str(v) for v in (unit.get('equipment') or {}).values() if str(v) not in ('', '0'))
        shifted = Counter(str(v) for v in (unit.get('shift_equipment') or {}).values() if str(v) not in ('', '0'))
        for iid, n in (normal | shifted).items():
            counts[iid] = counts.get(iid, 0) + int(n)
    return counts


def _path_get(data, path):
    cur = data
    for step in path:
        if isinstance(cur, dict):
            cur = cur.get(step)
        elif isinstance(cur, list):
            try:
                cur = cur[int(step)]
            except (IndexError, TypeError, ValueError):
                return None
        else:
            return None
        if cur is None:
            return None
    return cur


def ensure_equipment_floor(data: dict, counts: dict) -> None:
    """Raise `inventory.equipment` to at least `counts` per id.

    One place for the rule both the quarantine pass and the slot recovery need: a copy that lives only in
    a worn/reference position is not projected by `equip_item_rows` once that position is empty, so the
    inventory row is what keeps it owned (and what `party_load`'s gear check approves).
    """
    if not counts:
        return
    bag = data.setdefault('inventory', {}).setdefault('equipment', [])
    if not isinstance(bag, list):
        return
    for iid, n in counts.items():
        if int(n) <= 0:
            continue
        row = next((r for r in bag if isinstance(r, dict) and str(r.get('item_id')) == str(iid)), None)
        if row is not None:
            if int(row.get('count', 0) or 0) < int(n):
                row['count'] = int(n)
        else:
            bag.append({'item_id': int(iid) if str(iid).isdigit() else iid, 'count': int(n)})
        print(f'state: kept {n} cop(y/ies) of equipment {iid} owned in inventory', flush=True)


def _quarantined_owners(records) -> dict:
    """Copies the quarantined positions point at, counted like `equip_item_rows` (per unit, max over forms).

    A roster count difference alone misses the case where only a party loadout held the id: the roster
    never carried it, so the delta is zero while the copy still has to stay owned for `party_load`.
    """
    groups: dict = {}
    for rec in records if isinstance(records, list) else []:
        if not isinstance(rec, dict):
            continue
        iid = str(rec.get('id') or '')
        field = str(rec.get('field') or '')
        uid = str(rec.get('unit') or '')
        if not iid or iid == '0' or not uid or field not in ('equipment', 'shift_equipment'):
            continue
        path = tuple(str(step) for step in (rec.get('path') or []))
        if path and path[0] == 'favorite_equips':
            continue
        per = groups.setdefault((uid, iid), {'equipment': {}, 'shift_equipment': {}})
        per[field][path] = per[field].get(path, 0) + 1
    owners: dict = {}
    for (_uid, iid), per in groups.items():
        n = max(max(per['equipment'].values(), default=0), max(per['shift_equipment'].values(), default=0))
        owners[iid] = owners.get(iid, 0) + int(n)
    return owners


def _quarantine_slot(holder, field: str, slot, value: str, path: list, uid, data: dict) -> None:
    holder[field][slot] = '0'
    records = data.setdefault(ORPHAN_EQUIP_KEY, [])
    if not isinstance(records, list):
        records = data[ORPHAN_EQUIP_KEY] = []
    record = {'path': list(path), 'field': field, 'slot': str(slot), 'id': str(value), 'unit': str(uid),
              # The bag count BEFORE the floor pass runs, so a later restore can take back exactly the
              # copy the floor added instead of leaving a ghost inventory row (see `_lower_equipment_floor`).
              'bag': _equipment_bag_count(data, str(value))}
    if record not in records:
        records.append(record)
    print(f'state: quarantined unknown equipment {value} at {"/".join(map(str, path))} '
          f'{field}[{slot}] (kept, not deleted)', flush=True)


def _restore_orphan_equipment(data: dict, equips: dict, valid_cids: set) -> int:
    """Put a quarantined id back once the masters carry it again, if the slot is still empty."""
    records = data.get(ORPHAN_EQUIP_KEY)
    if not isinstance(records, list) or not records:
        return 0
    kept, restored = [], 0
    for rec in records:
        if not isinstance(rec, dict):
            continue
        iid = str(rec.get('id') or '')
        field = str(rec.get('field') or '')
        slot = str(rec.get('slot') or '')
        path = rec.get('path')
        if (not iid or iid == '0' or field not in ('equipment', 'shift_equipment')
                or not slot or not isinstance(path, list)):
            continue
        if equips.get(iid) is None and iid not in valid_cids:
            kept.append(rec)          # masters still incomplete: hold the position
            continue
        target = _path_get(data, path)
        if isinstance(target, dict):
            # The index in the path is a position, not an identity: after a roster reorder it points at
            # another unit. Only write when the holder is still the recorded unit.
            owner = str(target.get('instance_id') or (path[-1] if path else ''))
            if rec.get('unit') and owner and owner != str(rec['unit']):
                target = None
        if not isinstance(target, dict) and rec.get('unit') and path and path[0] == 'roster':
            target = next((u for u in data.get('roster') or []
                           if isinstance(u, dict) and str(u.get('instance_id')) == str(rec['unit'])), None)
        eq = target.get(field) if isinstance(target, dict) else None
        if not isinstance(eq, dict):
            kept.append(rec)          # position gone (roster reorder / unit removed): do not lose the id
            continue
        if str(eq.get(slot) or '0') not in ('', '0'):
            continue                  # the player filled the slot meanwhile: keep their choice
        eq[slot] = iid
        if 'bag' in rec and not (path and path[0] == 'favorite_equips'):
            # Cancel the copy the quarantine floor added; the count that was in the bag stays.
            _lower_equipment_floor(data, iid, int(rec.get('bag') or 0))
        restored += 1
        print(f'state: restored quarantined equipment {iid} at {"/".join(map(str, path))} '
              f'{field}[{slot}]', flush=True)
    data[ORPHAN_EQUIP_KEY] = kept
    if not kept:
        data.pop(ORPHAN_EQUIP_KEY, None)
    return restored


def install_preload() -> None:
    global _EQUIP_TABLE_SIG
    import player_state as ps

    if _EQUIP_TABLE_SIG is None:
        _EQUIP_TABLE_SIG = _equip_mst_sig(ps)
    if getattr(install_preload, '_installed', False):
        return
    install_preload._installed = True

    ps.RECOVER_TIME_ARMS_ORB = ORB_RECOVER_SECONDS
    if 'equip_grow' in getattr(ps, 'ORB_FAMILIES', {}):
        ps.ORB_FAMILIES['equip_grow']['recover_time'] = ORB_RECOVER_SECONDS

    shop_map = getattr(ps, 'SHOP_ORB_FAMILY', None)
    if isinstance(shop_map, dict) and SHOP_ORB_LAPIS not in shop_map:
        shop_map[SHOP_ORB_LAPIS] = 'equip_grow'

    def equip_item_rows(self) -> list:
        max_worn = _max_deck_worn_counts(self.data, kind='equipment')
        bag_counts: dict = {}
        for item in (self.data.get('inventory') or {}).get('equipment') or []:
            if not isinstance(item, dict):
                continue
            iid = str(item.get('item_id') or '')
            if not iid or iid == '0' or _is_custom_id(iid):
                continue
            cnt = int(item.get('count') or 0)
            if cnt > bag_counts.get(iid, 0):
                bag_counts[iid] = cnt
        out = []
        for iid in sorted(set(max_worn) | set(bag_counts)):
            if _is_custom_id(iid):
                continue
            cnt = max(max_worn.get(iid, 0), bag_counts.get(iid, 0))
            if cnt > 0:
                out.append({'J1YX9kmM': iid, 'Qy5EvcK1': str(cnt)})
        customs = owned_custom_ids(self)
        for cid in sorted(customs):
            out.append({'J1YX9kmM': cid, 'Qy5EvcK1': '1'})
        return out

    ps.PlayerState.equip_item_rows = equip_item_rows

    orig_set_active_deck = ps.PlayerState.set_active_deck

    def set_active_deck(self, deck_id):
        party = self.data.get('party') or {}
        old_did = str(party.get('active_deck', '0'))
        new_did = str(deck_id)
        if old_did != new_did and isinstance(party, dict):
            deck_equips = party.setdefault('deck_equips', {})
            if old_did not in deck_equips:
                seeded = {}
                for u in self.data.get('roster') or []:
                    if isinstance(u, dict) and u.get('instance_id') is not None:
                        uid = str(u['instance_id'])
                        seeded[uid] = {
                            k: copy.deepcopy(u[k])
                            for k in ('equipment', 'shift_equipment', 'materia', 'shift_materia', 'vision_card', 'shift_vision_card')
                            if k in u
                        }
                deck_equips[old_did] = seeded
        result = orig_set_active_deck(self, deck_id)
        if old_did != new_did and isinstance(party, dict):
            deck_equips = party.get('deck_equips') or {}
            new_map = deck_equips.get(new_did)
            if isinstance(new_map, dict):
                for u in self.data.get('roster') or []:
                    if not isinstance(u, dict) or u.get('instance_id') is None:
                        continue
                    uid = str(u['instance_id'])
                    src = new_map.get(uid)
                    if isinstance(src, dict):
                        for k in ('equipment', 'shift_equipment', 'materia', 'shift_materia', 'vision_card', 'shift_vision_card'):
                            if k in src:
                                u[k] = copy.deepcopy(src[k])
                    else:
                        for k in ('equipment', 'shift_equipment'):
                            if isinstance(u.get(k), dict):
                                u[k] = {slot: '0' for slot in u[k]}
                        for k in ('materia', 'shift_materia'):
                            if isinstance(u.get(k), list):
                                u[k] = ['0' for _ in u[k]]
                        for k in ('vision_card', 'shift_vision_card'):
                            if k in u:
                                u[k] = ''
        return result

    ps.PlayerState.set_active_deck = set_active_deck

    orig_upgrade = ps._upgrade

    def _upgrade(raw: dict) -> dict:
        prev = getattr(_TLS, 'raw_missing_vcs', False)
        _TLS.raw_missing_vcs = isinstance(raw, dict) and 'vision_cards' not in raw
        try:
            return orig_upgrade(raw)
        finally:
            _TLS.raw_missing_vcs = prev

    ps._upgrade = _upgrade

    orig_normalise = ps._normalise

    orig_load = ps.PlayerState.load

    def load(cls, path, *args, **kwargs):
        """Remember which save the engine is loading, so only the ACTIVE save gets the recovery pass.

        `_normalise` also runs for an account import, a preview or a fresh account; those must not write
        the one-shot flag (it would burn the real recovery) or a pre-recovery backup.
        """
        prev = getattr(_TLS, 'loading_path', '')
        prev_reclaim = getattr(_TLS, 'reclaim_dirty', False)
        _TLS.loading_path = str(path or '')
        _TLS.reclaim_dirty = False
        try:
            result = orig_load.__func__(cls, path, *args, **kwargs)
            if getattr(_TLS, 'reclaim_dirty', False) and result is not None:
                result.dirty = True
                if hasattr(result, 'save') and getattr(result, 'mode', 'live') != 'frozen':
                    result.save(path)
            return result
        finally:
            _TLS.loading_path = prev
            _TLS.reclaim_dirty = prev_reclaim

    ps.PlayerState.load = classmethod(load)

    def _normalise(data: dict) -> dict:
        out = orig_normalise(data)
        if not isinstance(out, dict):
            return out
        migrate_legacy_custom_ids(out)
        # A custom definition is player data. park what cannot be served right now instead of deleting it,
        # and put back anything an earlier build quarantined once the masters can serve it again.
        _restore_quarantined_customs(ps, out)
        reasons: dict[str, str] = {}
        valid_cids, bad_cids, _ = _inspect_custom_state(ps, out, reasons=reasons)
        _quarantine_customs(out, bad_cids, reasons)
        eg = out.get('exvius_equip_grow')
        if isinstance(eg, dict):
            if isinstance(eg.get('run'), dict) and str(eg['run'].get('custom_id') or '') not in valid_cids:
                print(f'state: cleared broken active equip_grow run referencing {eg["run"].get("custom_id")!r}', flush=True)
                eg['run'] = None

        equips = _equip_table(ps)
        if equips:
            # rev17's incomplete master emptied slots BEFORE this build could quarantine them, so the save
            # carries no record of what was worn. Rebuild those from pre-accident evidence (one shot per
            # save) before the orphan pass, so a restored id is never seen as unknown.
            #
            # Gated on the ACTIVE save: `_normalise` is also the account-import/preview path, and there the
            # flag and the pre-recovery backup must not be written -- that would make the real boot think
            # this save had already been repaired.
            load_path = getattr(_TLS, 'loading_path', '')
            if load_path:
                try:
                    import jp_equip_recover as _jp_equip_recover
                    if _jp_equip_recover.is_active_state_file(load_path):
                        _jp_equip_recover.run(out, equips, valid_cids, state_file=load_path,
                                              custom_ok=_custom_validator(ps, equips))
                except Exception as exc:  # noqa: BLE001 - a repair attempt must never block the boot
                    print(f'state: equip recovery unavailable ({exc!r})', flush=True)
            # A missing master row is an incomplete data pack, NOT save corruption. Put back anything a
            # previous run quarantined once the row returns, then quarantine (never delete) what is still
            # unknown: the slot is cleared so the load passes, and the id + position are kept for later.
            _restore_orphan_equipment(out, equips, valid_cids)
            if load_path:
                try:
                    import jp_equip_recover as _jp_equip_recover
                    if _jp_equip_recover.is_active_state_file(load_path):
                        import jp_dupe_reclaim as _jp_dupe_reclaim
                        _reclaim_proxy = type('_P', (), {'data': out, 'dirty': False})()
                        _jp_dupe_reclaim.run(_reclaim_proxy, ps, load_path=load_path)
                        if _reclaim_proxy.dirty:
                            _TLS.reclaim_dirty = True
                except Exception as exc:
                    print(f'state: dupe reclaim unavailable ({exc!r})', flush=True)
            owned_before = _equipment_owners(out)
            for idx, unit in enumerate(out.get('roster') or []):
                if not isinstance(unit, dict):
                    continue
                iid = str(unit.get('instance_id') or '')
                for field in ('equipment', 'shift_equipment'):
                    eq = unit.get(field)
                    if not isinstance(eq, dict):
                        continue
                    for slot, val in list(eq.items()):
                        sval = str(val)
                        if sval not in ('', '0') and equips.get(sval) is None and sval not in valid_cids:
                            _quarantine_slot(unit, field, slot, sval, ['roster', idx], iid, out)

            party_reg = out.get('exvius_party_register') or {}
            for slot_key, slot_rec in (party_reg.get('slots') or {}).items():
                loadouts = slot_rec.get('loadouts') if isinstance(slot_rec, dict) else None
                if not isinstance(loadouts, dict):
                    continue
                for uid, loadout in loadouts.items():
                    if not isinstance(loadout, dict):
                        continue
                    for field in ('equipment', 'shift_equipment'):
                        eq = loadout.get(field)
                        if not isinstance(eq, dict):
                            continue
                        path = ['exvius_party_register', 'slots', slot_key, 'loadouts', uid]
                        for slot, val in list(eq.items()):
                            sval = str(val)
                            if sval not in ('', '0') and equips.get(sval) is None and sval not in valid_cids:
                                _quarantine_slot(loadout, field, slot, sval, path, uid, out)
            party_root = out.get('party') or {}
            parties = [(party_root, ['party'])]
            for sp_key, sp in (party_root.get('special') or {}).items():
                if isinstance(sp, dict):
                    parties.append((sp, ['party', 'special', sp_key]))
            for p_obj, base in parties:
                for did_k, d_map in (p_obj.get('deck_equips') or {}).items():
                    if not isinstance(d_map, dict):
                        continue
                    for uid, loadout in d_map.items():
                        if not isinstance(loadout, dict):
                            continue
                        for field in ('equipment', 'shift_equipment'):
                            eq = loadout.get(field)
                            if not isinstance(eq, dict):
                                continue
                            path = base + ['deck_equips', did_k, uid]
                            for slot, val in list(eq.items()):
                                sval = str(val)
                                if sval not in ('', '0') and equips.get(sval) is None and sval not in valid_cids:
                                    _quarantine_slot(loadout, field, slot, sval, path, uid, out)
            favs = out.get('favorite_equips')
            if isinstance(favs, dict):
                for uid, loadout in favs.items():
                    if not isinstance(loadout, dict):
                        continue
                    for field in ('equipment', 'shift_equipment'):
                        eq = loadout.get(field)
                        if not isinstance(eq, dict):
                            continue
                        path = ['favorite_equips', uid]
                        for slot, val in list(eq.items()):
                            sval = str(val)
                            if sval not in ('', '0') and equips.get(sval) is None and sval not in valid_cids:
                                _quarantine_slot(loadout, field, slot, sval, path, uid, out)
            owned_after = _equipment_owners(out)
            floor = {iid: n - int(owned_after.get(iid, 0))
                     for iid, n in owned_before.items()
                     if int(n) > int(owned_after.get(iid, 0))}
            for iid, n in _quarantined_owners(out.get(ORPHAN_EQUIP_KEY)).items():
                floor[iid] = max(int(floor.get(iid, 0)), int(n))
            # A custom equip id is not a bag item: the floor rule (and its inventory row) only exists for
            # real equipment. Keeping a crafted id in `inventory.equipment` would serve a ghost row.
            floor = {iid: n for iid, n in floor.items() if n > 0 and not _is_custom_id(iid)}
            ensure_equipment_floor(out, floor)
        if not getattr(_TLS, 'raw_missing_vcs', False):
            scrub_unowned_vision_cards(out)
        return out

    ps._normalise = _normalise

    orig_validate_state = ps.state_coherence_issues

    def state_coherence_issues(data) -> list[str]:
        issues = list(orig_validate_state(data))
        valid_cids, _, eg_issues = _inspect_custom_state(ps, data)
        issues.extend(eg_issues)

        filtered: list[str] = []
        equips = _equip_table(ps)
        # `masters_incomplete` is true for an EMPTY table, one far below a normal pack, or one that carries
        # only part of the equipment band (rev17: 3,902 rows / 187 of 586 band ids). A rev17-era pack looks
        # like a full table by row count alone, yet there an unknown in-band id is a hole in the DATA, not
        # in the save, so the load must be excused. At a normal, band-complete master the original hard
        # refusal stands -- that is the only place a genuinely unknown id can be caught.
        masters_incomplete = _equipment_master_incomplete(equips)

        for msg in issues:
            marker = ' equips unknown item '
            if marker in msg:
                item_id = msg.rsplit(marker, 1)[-1].strip()
                if item_id in valid_cids:
                    continue
                if masters_incomplete:
                    # Half-applied pack (extraction interrupted / rows not landed yet), not the save.
                    print(f'state: masters carry {len(equips)} equipment row(s) -- treating unknown '
                          f'equipment {item_id} as a warning only', flush=True)
                    continue
            filtered.append(msg)

        for unit in (data.get('roster') or []) if isinstance(data, dict) else []:
            if not isinstance(unit, dict):
                continue
            iid = str(unit.get('instance_id') or '')
            for field in ('equipment', 'shift_equipment'):
                eq = unit.get(field) or {}
                if isinstance(eq, dict):
                    for slot, val in eq.items():
                        sval = str(val)
                        if _is_custom_id(sval) and sval not in valid_cids:
                            filtered.append(f'roster instance {iid} {field}[{slot}] references unknown custom item {sval}')
        return filtered

    ps.state_coherence_issues = state_coherence_issues


_COW_REWARDS_DOC = None


def _cow_rewards_doc():
    global _COW_REWARDS_DOC
    if _COW_REWARDS_DOC is None:
        try:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gl_cow_rewards.json')
            with open(path, encoding='utf-8') as fh:
                _COW_REWARDS_DOC = json.load(fh)
        except (OSError, ValueError):
            _COW_REWARDS_DOC = {}
    return _COW_REWARDS_DOC


def _cow_clear_mission(mid: str) -> bool:
    info = (_cow_rewards_doc().get('mission_to_cow') or {}).get(str(mid))
    if not isinstance(info, dict):
        return False
    try:
        from player_state import mission_row
        row = mission_row(str(mid))
        if isinstance(row, dict):
            area = str(row.get('uv60hgDW') or '')
            if area and (area == '7100' or area != str(info.get('served_area_id') or '')):
                return False
    except Exception:  # noqa: BLE001
        pass
    return True


def _cow_served(mid):
    return isinstance((_cow_rewards_doc().get('mission_to_cow') or {}).get(str(mid)), dict)


def cow_mission_end_credit(player, out, attempt_before=None):
    if player is None or not isinstance(out, dict) or getattr(player, 'mode', '') == 'frozen':
        return out
    attempt = (player.data.get('exvius_repeat') or {}).get('attempt') or {}
    before = attempt_before if isinstance(attempt_before, dict) else {}
    mid = str(attempt.get('mid') or '')
    # r7u69: victory evidence must match the real JP MissionEndRequest
    # completion recorded by exvius_repeat.complete_attempt on the device
    # (status='completed' + cleared=True; a defeat records cleared=False,
    # a retire never reaches 'completed'). Do NOT gate on
    # `not attempt['v021_gl_paid']`: jp_compat's repeat_challenge_rewards
    # wrapper runs INSIDE orig_credit and already set v021_gl_paid=True
    # (and awarded) by the time this runs, so that conjunct made every
    # real CoW clear skip with pending=0 and tfa_end_settle never ran
    # (device campaign.json: completed+cleared+v021_gl_paid, no cow_tfa).
    # Transition evidence: this End moved pending->completed, or the
    # attempt already carries normal_rewards_recorded (JP duplicate End /
    # jp_compat already awarded this clear).
    cleared_ok = attempt.get('status') == 'completed' and attempt.get('cleared') is True
    # r7u70 LOW: mission continuity guard. The normal_rewards_recorded
    # shortcut must not fire when `before` was a different non-CoW
    # mission (retire/quest switch left a stale completed CoW attempt
    # in exvius_repeat): only a same-mission pending->completed move,
    # or a rewards-recorded attempt with no foreign non-CoW `before`,
    # counts as this clear's transition.
    _before_mid = str(before.get('mid') or '')
    try:
        _before_mid_int = int(_before_mid)
    except (TypeError, ValueError):
        _before_mid_int = 0
    _foreign_non_cow_before = bool(_before_mid) and _before_mid != mid and not (
        98000000 <= _before_mid_int <= 98009999)
    transition_ok = bool((before.get('mid') == mid and before.get('status') == 'pending')
                         or (attempt.get('normal_rewards_recorded') and not _foreign_non_cow_before))
    pending_ok = bool(mid) and cleared_ok and transition_ok
    already_paid = bool(attempt.get('v021_gl_paid'))
    clear = _cow_clear_mission(mid) if pending_ok else False
    if not (pending_ok and clear):
        if _cow_served(mid):
            print('cow: mission_end_credit skip mid=%s pending=%d clear=%d before=%s/%s after=%s/%s paid=%s'
                  % (mid, pending_ok, clear, before.get('mid'), before.get('status'),
                     attempt.get('status'), attempt.get('cleared'),
                     attempt.get('v021_gl_paid')), flush=True)
        return out
    if not already_paid:
        attempt['v021_gl_paid'] = True
        print('cow: mission_end_credit award mid=%s' % mid, flush=True)
        import jp_compat
        out = jp_compat.process_v021_mission_clear(player, mid, out)
    else:
        # Level/first-clear/repeat rewards were already awarded inside
        # orig_credit (jp_compat wrapper); only the TFA settle below may
        # still be owed. tfa_end_settle is idempotent per settlement key.
        print('cow: mission_end_credit already_paid mid=%s -> settle only' % mid, flush=True)
    # r7u65 M3-A: CoW victory settle (Fortuna candidates + score/best). Runs
    # only on this completed&&cleared CoW path (never lose/retire/non-CoW);
    # stats arrive later via the cow_tfa_end bridge and score exactly once.
    # Level/first-clear/repeat rewards above stay solely owned by
    # award_cow_clear_rewards inside process_v021_mission_clear.
    try:
        import jp_cow_ui
        jp_cow_ui.tfa_end_settle(player, mid, attempt, None)
    except Exception as exc:  # noqa: BLE001
        print('cow: tfa_end_settle failed mid=%s: %r' % (mid, exc), flush=True)
    # r7u72 CRITICAL: this CoW mission is over - drop the stale exvius_tfa
    # active arm (upstream tfa_retire reads f['active']['mission'] directly).
    # depart() re-arms it on the next departure; resolve_cow_target_level
    # only reads it between depart() and MissionStart, both long past here.
    # The retire path needs no cleanup: upstream tfa_retire itself sets
    # active=None on a mission match.
    try:
        data = getattr(player, 'data', None)
        if isinstance(data, dict):
            tfa = data.get('exvius_tfa')
            if isinstance(tfa, dict) and isinstance(tfa.get('active'), dict):
                active = tfa['active']
                if str(active.get('mission') or active.get('mission_id') or '') == mid:
                    tfa['active'] = None
                    player.dirty = True
    except Exception:
        pass
    return out


def _fix_legacy_tfa_active(player) -> None:
    """r7u72 CRITICAL: legacy CoW saves can carry exvius_tfa['active'] dicts
    written before r7u68 armed the 'mission' key (only boss_level/
    mission_id/season). Upstream tfa_retire reads f['active']['mission']
    directly (exvius_actions_modes.py), so a MissionRetire against such a
    save crashes with KeyError: 'mission'. Repair in place before the
    upstream handler runs: dict without 'mission' -> synthesize from
    mission_id; non-dict junk -> None (upstream treats falsy as no-active).
    """
    if player is None:
        return
    try:
        data = getattr(player, 'data', None)
        if not isinstance(data, dict):
            return
        tfa = data.get('exvius_tfa')
        if not isinstance(tfa, dict):
            return
        active = tfa.get('active')
        if isinstance(active, dict):
            if 'mission' not in active:
                active['mission'] = str(active.get('mission_id') or '')
                player.dirty = True
        elif active is not None:
            tfa['active'] = None
            player.dirty = True
    except Exception:
        pass


def install(server=None) -> None:  # noqa: ARG001
    import player_state as ps
    import ffbe_player as fp
    import ffbe_battle as fb
    import ffbe_pipeline as fpipe
    import exvius_actions as ea
    import exvius_actions_expedition as eae
    import exvius_actions_modes as eam
    import exvius_actions_shops as eas
    import exvius_repeat as er

    install_preload()
    try:
        import jp_equip_recover as _jp_equip_recover
        _jp_equip_recover.install(server)
    except Exception as exc:  # noqa: BLE001 - diagnostics only; the load-time fallback still works
        print(f'state: equip recovery install failed ({exc!r})', flush=True)
    _active_player = getattr(fp.State, 'player', None)
    if _active_player is not None and isinstance(getattr(_active_player, 'data', None), dict):
        if migrate_legacy_custom_ids(_active_player.data):
            if getattr(_active_player, 'mode', 'live') != 'frozen':
                _active_player.dirty = True
    ea._all_handlers()
    _install_web_routes(server, ps, fp)
    try:
        import jp_cow_ui as _cow_ui
        _cow_ui.set_server(server)
    except Exception:
        pass

    # r7u48: wrap server.reply_pipeline so CoW jnw49dUq (ResourceLoad / wave bundle)
    # shifts the hardcoded "170,310" boss spawn position down onto the battlefield floor.
    if server is not None and hasattr(server, 'reply_pipeline') and not getattr(server.reply_pipeline, '_cow_pos_wrapped', False):
        _inner_cow_rp = server.reply_pipeline

        def _cow_pos_reply_pipeline(spec, *args, **kwargs):
            out = _inner_cow_rp(spec, *args, **kwargs)
            reply_id = kwargs.get('reply_id') if 'reply_id' in kwargs else (args[0] if args else None)
            if reply_id in ('jnw49dUq', 'BSq28mwY') and isinstance(out, dict) and isinstance(out.get('Bi6hVv34'), list):
                mid = kwargs.get('mid')
                if not mid:
                    pt = kwargs.get('plaintext') if 'plaintext' in kwargs else (args[1] if len(args) > 1 else None)
                    try:
                        mid = fb.mission_id_from(pt)
                    except Exception:
                        mid = None
                mid_s = str(mid or '')
                try:
                    import jp_cow_ui as _cow_ui
                    if mid_s and mid_s in _cow_ui._cow_mission_ids():
                        changed = 0
                        for _row in out['Bi6hVv34']:
                            if isinstance(_row, dict) and str(_row.get('MxLFKZ13') or '') == '170,310':
                                # r7u52: exact median of 274 official FFBE single-boss encounters
                                # (DV 60044..60062 = 156,357; GL CoW/event bosses = 149..167, 333..366).
                                _row['MxLFKZ13'] = '156,357'
                                changed += 1
                        if changed:
                            print('JP: cow boss pos %s 170,310 -> 156,357 (%d)' % (mid_s, changed), flush=True)
                except Exception:
                    pass
            return out

        _cow_pos_reply_pipeline._cow_pos_wrapped = True
        server.reply_pipeline = _cow_pos_reply_pipeline

    if getattr(install, '_installed', False):
        return
    install._installed = True

    orig_special_party = ps.PlayerState.special_party

    def special_party(self, kind):
        if str(kind) == '4':
            party_root = self.data.setdefault('party', {})
            special = party_root.get('special')
            if isinstance(special, dict) and '4' in special:
                return special['4']
            default = {
                'decks': copy.deepcopy(party_root['decks']),
                'active_deck': party_root['active_deck'],
                'beast_decks': copy.deepcopy(self.data.get('beast_decks', {})),
            }
            if self._mutate():
                party_root.setdefault('special', {})['4'] = default
                self.dirty = True
            return default
        return orig_special_party(self, kind)

    ps.PlayerState.special_party = special_party

    orig_special_party_groups = ps.PlayerState.special_party_groups

    def special_party_groups(self, kind):
        if str(kind) == '4':
            party = self.special_party('4')
            decks = party.get('beast_decks') or {}
            beast_rows = []
            for deck in party.get('decks') or []:
                did = str(deck['id'])
                slots = list(decks.get(did) or [0] * 5)
                slots = [int(x or 0) for x in (slots + [0] * 5)[:5]]
                beast_rows.append({'r21y0YzS': did, 'XZ4Kh7Ic': ','.join(f'{i}:{slots[i]}' for i in range(5))})
            return {
                'm9n5WfZC': self._deck_rows(party),
                '2Vpt4r6j': self._equip_rows(party),
                'XHDGT97W': beast_rows,
            }
        return orig_special_party_groups(self, kind)

    ps.PlayerState.special_party_groups = special_party_groups

    orig_battle_party = ps.PlayerState.battle_party

    def battle_party(self, mission_id):
        row = _mission_table(ps).get(str(mission_id), {})
        if str(row.get('gQR24kST') or '') == SUBTYPE:
            return self.special_party('4')
        return orig_battle_party(self, mission_id)

    ps.PlayerState.battle_party = battle_party

    orig_groups = ps.PlayerState.groups

    def groups(self) -> dict:
        out = orig_groups(self)
        if isinstance(out.get('MBPCGT84'), list):
            out['MBPCGT84'] = [r for r in out['MBPCGT84'] if not _is_custom_id((r or {}).get('J1YX9kmM'))]
        special4 = (self.data.get('party') or {}).get('special', {}).get('4')
        if special4 is not None:
            out.update(self.special_party_groups('4'))
            out['8PEB5o7G'][0]['9ze0U6kA'] = str(special4['active_deck'])
        records = custom_records(self)
        if records:
            out['uRZxw78i'] = records
        run = _read_eg_state(self).get('run')
        if isinstance(run, dict) and run.get('phase') == 'pick':
            out['81kzGcgF'] = [{'ah9URJd7': '0', 'cEVau7d8': '0'}]
        return out

    ps.PlayerState.groups = groups

    orig_apply_to_reply = ps.PlayerState.apply_to_reply

    def apply_to_reply(self, spec, reply_id=None):
        rid = str(reply_id)
        if isinstance(spec, dict) and rid in ('Q7jV6pno', 'CE98eghN') and 'bCf65yoK' in spec:
            return dict(spec)
        if isinstance(spec, dict) and rid == 'Q7jV6pno':
            loaded = self.data.get('exvius_party_register', {}).get('last_load', {})
            if str(loaded.get('party_type', '1')) == '4':
                grp = self.groups()
                out = {tag: rows for tag, rows in spec.items() if tag not in grp}
                out.update(self.special_party_groups('4'))
                out['8PEB5o7G'] = grp['8PEB5o7G']
                out['MBPCGT84'] = grp['MBPCGT84']
                if 'uRZxw78i' in grp:
                    out['uRZxw78i'] = grp['uRZxw78i']
                return out
        out = orig_apply_to_reply(self, spec, reply_id=reply_id)
        if isinstance(out, dict) and out is not spec:
            if rid == 'Q7jV6pno' and 'uRZxw78i' not in out:
                records = custom_records(self)
                if records:
                    out['uRZxw78i'] = records
            elif rid == 'mRPo5n2j':
                for tag in ('m9n5WfZC', '2Vpt4r6j', 'XHDGT97W', '49rQB3fP'):
                    out.pop(tag, None)
            elif rid == 'pB3st6Tg':
                for tag in ('m9n5WfZC', 'XHDGT97W', '49rQB3fP'):
                    out.pop(tag, None)
            elif rid == 'TS5Dx9aZ':
                for tag in ('2Vpt4r6j', 'TJ9eL80N'):
                    out.pop(tag, None)
        return out

    ps.PlayerState.apply_to_reply = apply_to_reply

    orig_apply_shop_use = ps.PlayerState.apply_shop_use

    def apply_shop_use(self, spec, reply_id=None, plaintext=None):
        if str(reply_id) != '73SD2aMR':
            return orig_apply_shop_use(self, spec, reply_id=reply_id, plaintext=plaintext)
        req = _decode_plaintext(plaintext)
        node = _first_node(req, 'L5Nj3cKE')
        shop_id = str(node.get('gdR2tJI9') or '')
        if shop_id not in (SHOP_ORB_POTION, SHOP_ORB_LAPIS):
            return orig_apply_shop_use(self, spec, reply_id=reply_id, plaintext=plaintext)
        out = dict(spec) if isinstance(spec, dict) else {}
        point, cap, _ = self.orb_view('equip_grow')
        if shop_id == SHOP_ORB_POTION:
            count = 1
            add_info = str(node.get('Vt2I4RjX') or '').strip()
            valid = True
            if add_info:
                m = _POTION_USE_RE.fullmatch(add_info)
                if not m or int(m.group(1)) != POTION_ITEM_TYPE or int(m.group(2)) != POTION_ITEM_ID or int(m.group(3)) < 1:
                    valid = False
                else:
                    count = int(m.group(3))
            if valid and self.mode != 'frozen' and point < cap and self.item_count(POTION_ITEM_TYPE, POTION_ITEM_ID) >= 1:
                use_n = min(count, 1)
                if self.spend_item(POTION_ITEM_TYPE, POTION_ITEM_ID, use_n):
                    self.data.setdefault('orbs', {})['equip_grow'] = {
                        'point': int(cap),
                        'anchor_utc': ps._now_iso(),
                    }
                    self.dirty = True
            out['3oU9Ktb7'] = [self._team_row()]
            out['Md0N5abE'] = self.important_item_rows()
            return out
        if point < cap and self.mode != 'frozen':
            shop_row = _shop_table(ps).get(SHOP_ORB_LAPIS) or {}
            try:
                price = int(shop_row.get('8f7mxN3j') or DEFAULT_ORB_LAPIS_COST)
            except (TypeError, ValueError):
                price = DEFAULT_ORB_LAPIS_COST
            if price > 0 and self.spend_lapis(price):
                self.data.setdefault('orbs', {})['equip_grow'] = {
                    'point': int(cap),
                    'anchor_utc': ps._now_iso(),
                }
                self.dirty = True
        out['3oU9Ktb7'] = [self._team_row()]
        out['J3pAG0I5'] = [{
            'T7sah9rc': str(self.currencies['lapis_free']),
            'cb3WmiD0': str(self.currencies['lapis_paid']),
        }]
        return out

    ps.PlayerState.apply_shop_use = apply_shop_use

    orig_apply_party_edit = fp.apply_party_edit

    def _apply_beast_rows(req, kind, state, player):
        beast_rows = req.get('49rQB3fP')
        if not isinstance(beast_rows, list) or player is None or player.mode == 'frozen':
            return
        special_kind = {'7': '7', '8': '8', '11': '11', '50': '11'}.get(str(kind))
        owned_beasts = {str(b.get('esper_id')) for b in state.get('beasts') or []}
        story_decks = {str(d.get('id')) for d in (state.get('party') or {}).get('decks') or []}
        special_party = player.special_party(special_kind) if special_kind else None
        special_decks = {str(d.get('id')) for d in (special_party or {}).get('decks') or []}
        for brow in beast_rows:
            if not isinstance(brow, dict):
                continue
            did = str(brow.get('r21y0YzS') or '')
            parsed = {}
            bad = False
            for pair in filter(None, str(brow.get('XZ4Kh7Ic') or '').split(',')):
                bits = pair.split(':')
                if len(bits) != 2 or not bits[0].isdigit() or not bits[1].isdigit():
                    bad = True
                    break
                slot_i, esper = int(bits[0]), bits[1]
                if slot_i < 0 or slot_i >= 6 or slot_i in parsed or (esper != '0' and esper not in owned_beasts):
                    bad = True
                    break
                parsed[slot_i] = esper
            n = len(parsed)
            if bad or n not in (5, 6) or set(parsed) != set(range(n)):
                print(f'party-beast: rejected deck={did} raw={brow.get("XZ4Kh7Ic")!r}', flush=True)
                continue
            if special_kind == '7' and n == 5 and special_party is not None and did in special_decks:
                new_slots = [int(parsed[i]) for i in range(5)]
                if special_party.get('beast_decks', {}).get(did) != new_slots or not special_party.get('user_edited'):
                    special_party.setdefault('beast_decks', {})[did] = new_slots
                    special_party['user_edited'] = True
                    player.dirty = True
                    print(f'party-beast: special(7) deck={did} -> {new_slots}', flush=True)
            elif n == 6 and special_party is not None and did in special_decks:
                new_slots = [int(parsed[i]) for i in range(6)]
                if special_party.get('beast_decks', {}).get(did) != new_slots:
                    special_party.setdefault('beast_decks', {})[did] = new_slots
                    special_party['user_edited'] = True
                    player.dirty = True
                    print(f'party-beast: special({special_kind}) deck={did} -> {new_slots}', flush=True)
            elif special_party is None and n == 5 and did in story_decks:
                new_slots = [int(parsed[i]) for i in range(5)]
                cur = (state.get('beast_decks') or {}).get(did)
                if cur != new_slots:
                    for slot_i, esper in parsed.items():
                        player.link_beast(did, slot_i, int(esper))
                    player.dirty = True
                    print(f'party-beast: story deck={did} -> {new_slots}', flush=True)

    def apply_party_edit(plaintext):
        req = _decode_plaintext(plaintext)
        if not isinstance(req, dict) or fp.State.player is None:
            return orig_apply_party_edit(plaintext)
        setting = _first_node(req, 'CN92arJK')
        kind = str(setting.get('xBi3L6yR') or '1')
        if kind != '4':
            # r7u41 HIGH-3: snapshot the actives a candidate-16 write
            # could move (special 8/11, plus story type 1 for 11)
            # before the original persists anything, then restore.
            guard_special = COW_GUARD_SPECIAL_KIND.get(kind)
            guard_snap = None
            guard_candidate = ''
            if guard_special is not None and isinstance(setting, dict):
                cand_key = 'b61ICxJk' if guard_special == '8' else 'r21y0YzS'
                guard_candidate = str(setting.get(cand_key) or '')
                guard_snap = _cow_active_snapshot(fp.State.player, guard_special)
            res = orig_apply_party_edit(plaintext)
            if guard_snap is not None:
                _cow_active_restore(fp.State.player, guard_snap, guard_candidate)
            _apply_beast_rows(req, kind, fp.State.player.data, fp.State.player)
            if guard_snap is not None:
                _cow_active_restore(fp.State.player, guard_snap, guard_candidate)
            return res
        rows = req.get('5Eb0Rig6')
        if not isinstance(rows, list) or fp.State.player.mode == 'frozen':
            return None
        state = fp.State.player.data
        party = fp.State.player.special_party('4')
        known = {str(u.get('instance_id')) for u in state.get('roster') or []}
        decks = {str(d.get('id')): d for d in party.get('decks') or []}
        for row in rows:
            if not isinstance(row, dict):
                continue
            deck = decks.get(str(row.get('r21y0YzS')))
            if deck is None:
                continue
            members = []
            seen_ids: set[str] = set()
            seen_orders: set[int] = set()
            malformed = False
            for tri in str(row.get('2A6fYiEC') or '').split(','):
                if not tri:
                    continue
                parts = [x.strip() for x in tri.split(':')]
                if len(parts) != 3 or not all(parts) or not (parts[0].isdigit() and parts[1].isdigit()):
                    malformed = True
                    break
                mtype, order_i, iid = int(parts[0]), int(parts[1]), parts[2]
                if mtype not in (0, 1) or not (0 <= order_i < 5) or order_i in seen_orders or iid in seen_ids or iid not in known:
                    malformed = True
                    break
                seen_orders.add(order_i)
                seen_ids.add(iid)
                members.append({'member_type': mtype, 'disp_order': order_i, 'instance_id': iid})
            if malformed or not members or len(members) > 5:
                continue
            if members != deck.get('members'):
                deck['members'] = members
                fp.State.player.dirty = True
            new_name = row.get('G4L0YIB2')
            if isinstance(new_name, str) and new_name and new_name != deck.get('name'):
                deck['name'] = new_name
                fp.State.player.dirty = True
        candidate = str(setting.get('9ze0U6kA') or setting.get('r21y0YzS') or '')
        if candidate in decks and candidate != str(party.get('active_deck')):
            party['active_deck'] = int(candidate)
            fp.State.player.dirty = True
        beast_rows = req.get('49rQB3fP')
        if isinstance(beast_rows, list):
            owned_beasts = {str(b.get('esper_id')) for b in state.get('beasts') or []}
            for brow in beast_rows:
                if not isinstance(brow, dict) or str(brow.get('r21y0YzS')) not in decks:
                    continue
                parsed: dict[int, str] = {}
                bad = False
                for pair in str(brow.get('XZ4Kh7Ic') or '').split(','):
                    bits = pair.split(':')
                    if len(bits) != 2 or not bits[0].isdigit() or not bits[1].isdigit():
                        bad = True
                        break
                    slot_i, esper = int(bits[0]), bits[1]
                    if slot_i < 0 or slot_i >= 5 or slot_i in parsed or (esper != '0' and esper not in owned_beasts):
                        bad = True
                        break
                    parsed[slot_i] = esper
                if not bad and set(parsed) == set(range(5)):
                    party.setdefault('beast_decks', {})[str(brow['r21y0YzS'])] = [int(parsed[n]) for n in range(5)]
                    fp.State.player.dirty = True
        return None

    fp.apply_party_edit = apply_party_edit
    fpipe.apply_party_edit = apply_party_edit

    orig_serve_event_gate = fp.serve_event_gate

    def _notice_row() -> dict:
        return {
            'td06MKEX': NOTICE_ID,
            '5GNraZM0': '1',
            'i4Bb9ySk': '무구 강화 이벤트 안내',
            '1d8R5ajV': '2026-11-22 00:00:00',
            'VjJQ51uG': OPEN_FROM,
            'm8ivD4NX': OPEN_UNTIL,
            '1X65WPLU': 'https://v24.notice.exvius.com/archives/' + NOTICE_ID,
            'o6n5aQ8C': '0',
            '9miE75sp': '0',
            '5r8HSq1N': '0',
            'M9ZKJY3w': '0',
            'DSJpb89M': '0',
            'oIra47LK': '1',
            '1fKgZk2I': '0',
            '15Y3fBmF': '0',
            'w7VR6ypY': '0',
        }

    def _inject_notice(out_dict: dict) -> dict:
        rows = [dict(r) for r in (out_dict.get('3BI1xSGW') or []) if isinstance(r, dict)]
        if any(str(r.get('td06MKEX') or '') == NOTICE_ID for r in rows):
            return out_dict
        rows.append(_notice_row())
        res = dict(out_dict)
        res['3BI1xSGW'] = rows
        return res

    def _build_786_gate_rows(floors: list[dict], reward_bid: str | None,
                             s_from: str, s_until: str) -> list[dict]:
        rows = []
        for row in floors:
            rows.append({
                'uv60hgDW': ACTIVE_AREA,
                'U9iHsau3': str(row['U9iHsau3']),
                'qo3PECw6': str(row['qo3PECw6']),
                'qnUhs32P': GATE_TAB,
                'Z0EN6jSh': GATE_KIND,
                'VjJQ51uG': s_from,
                'm8ivD4NX': s_until,
                'NTXoA6e2': s_from,
                'V48um7Jw': s_until,
                '7Gvw6J82': s_until,
                '4yT7FUqj': AREA_ART,
                'A5efbo71': AREA_ART,
                'fSxqkF10': reward_bid or '0',
                '0iWgxc1X': '0', '45wVefcS': '', '5mouF8P1': '', 'B2FW5Qjq': '',
                'C8Qf5bs6': '1' if reward_bid else '0', 'ET8L6iDw': '0', 'M1p3ehVU': '', 'MrxFQ63W': '',
                'QCLs6SV8': '0', 'mTHe6pI0': '', 'oY0vAuE9': '99', 'vnhT2EM5': '',
                'xm7c08IS': '0', 'z0ft1PK8': '0', 'pAwU2R6W': '0', 'td06MKEX': '0',
                'BGFw7qi4': '', '2oL4dNFy': '', 'uwHx3jk0': '', 'XY5ZfS0w': '', '0dh7yRIN': '',
            })
        return rows

    def serve_event_gate(spec, reply_id):
        out = orig_serve_event_gate(spec, reply_id)
        if not isinstance(out, dict):
            return out
        rid = str(reply_id or '')
        need_gate = rid in fp.EVENT_GATE_CARRIERS
        need_sched = rid in HOME_SCHEDULE_CARRIERS or 'jBL5XNf6' in out
        if need_gate or need_sched:
            player = fp.State.player
            active_sid, _, _, s_start, s_end = ensure_season(ps, player)
            s_from, s_until = _fmt_dt(s_start), _fmt_dt(s_end)
            reward_bid = _reward_banner_id(ps, active_sid)

            if need_gate:
                _, floors = _area_floors(ps, ACTIVE_AREA)
                if floors:
                    existing_rows = [
                        dict(r) for r in (out.get(fp.EVENT_GATE_TAG) or [])
                        if isinstance(r, dict) and str(r.get('uv60hgDW')) not in OTHER_EQUIP_GROW_AREAS
                    ]
                    have_786 = {}
                    for row in existing_rows:
                        if str(row.get('uv60hgDW')) == ACTIVE_AREA:
                            have_786[str(row.get('qo3PECw6'))] = row
                    for row in _build_786_gate_rows(floors, reward_bid, s_from, s_until):
                        mid = row['qo3PECw6']
                        if mid in have_786:
                            have_786[mid].update({
                                'qnUhs32P': GATE_TAB,
                                'Z0EN6jSh': GATE_KIND,
                                'VjJQ51uG': s_from,
                                'm8ivD4NX': s_until,
                                'NTXoA6e2': s_from,
                                'V48um7Jw': s_until,
                                '7Gvw6J82': s_until,
                                '4yT7FUqj': AREA_ART,
                                'A5efbo71': AREA_ART,
                                'fSxqkF10': reward_bid or '0',
                                'C8Qf5bs6': '1' if reward_bid else '0',
                                'oY0vAuE9': '99',
                            })
                        else:
                            existing_rows.append(row)
                    out = dict(out)
                    out[fp.EVENT_GATE_TAG] = existing_rows

            if need_sched:
                schedules = [dict(r) for r in (out.get('jBL5XNf6') or []) if isinstance(r, dict)]
                needed = [(HOME_BANNER_ID, s_from, s_until), (NOTICE_BANNER_ID, OPEN_FROM, OPEN_UNTIL)]
                if reward_bid:
                    needed.append((reward_bid, s_from, s_until))
                by_id = {str(r.get('fSxqkF10')): r for r in schedules}
                changed = False
                for bid, b_from, b_until in needed:
                    if bid in by_id:
                        if by_id[bid].get('VjJQ51uG') != b_from or by_id[bid].get('m8ivD4NX') != b_until:
                            by_id[bid]['VjJQ51uG'] = b_from
                            by_id[bid]['m8ivD4NX'] = b_until
                            changed = True
                    else:
                        schedules.append({'fSxqkF10': bid, 'VjJQ51uG': b_from, 'm8ivD4NX': b_until})
                        changed = True
                if changed or 'jBL5XNf6' in out:
                    out = dict(out)
                    out['jBL5XNf6'] = schedules
        if rid == 'CQ4jTm2F' or '3BI1xSGW' in out:
            out = _inject_notice(out)
        return out

    fp.serve_event_gate = serve_event_gate
    fpipe.serve_event_gate = serve_event_gate

    def handle_entry(spec, req):  # noqa: ARG001
        player = fp.State.player
        if player is None:
            return spec
        st = eg_state(player)
        if player.mode != 'frozen' and not st.get('potions_granted'):
            player.grant_item(POTION_ITEM_TYPE, POTION_ITEM_ID, STARTER_POTIONS)
            st['potions_granted'] = True
            player.dirty = True
        credit_point_rewards(ps, player)
        player.special_party('4')
        out = _refresh_reply(ea, ps, spec, run_tags(ps, player))
        return _inject_notice(out) if isinstance(out, dict) else out

    def handle_fix(spec, req):
        player = fp.State.player
        if player is None or player.mode == 'frozen':
            return spec
        node = _first_node(req, 'YEFfeo27')
        gain, remove, finish, keep_before = parse_fix(node)
        st = eg_state(player)
        run = st.get('run')
        if not isinstance(run, dict):
            return _refresh_reply(ea, ps, spec, run_tags(ps, player))
        if run.get('phase') == 'pick':
            slots = parse_slots(run.get('ex_learn', ''))
            if gain and offered(run.get('candidates', ''), gain):
                slots = apply_pick(slots, gain, remove)
            cid = str(run['custom_id'])
            formatted = format_slots(slots)
            run['ex_learn'] = formatted
            run['candidates'] = ''
            run['phase'] = 'floor'
            st.setdefault('custom', {}).setdefault(cid, {'base_item_id': run['base_item_id']})['ex_learn'] = formatted
            player.dirty = True
        custom_deleted = False
        if finish or int(run.get('next_floor', 1)) > int(run.get('max_floor', 10)):
            custom_deleted = _finish_run(player, keep_before)
        return _refresh_reply(ea, ps, spec, run_tags(ps, player, custom_deleted=custom_deleted))

    ea.HANDLERS['U8F0Q25i'] = handle_entry
    ea.HANDLERS['80R6BXUw'] = handle_entry
    ea.HANDLERS['k8ew94DN'] = handle_fix

    try:
        import jp_missing_handlers as jmh
        if hasattr(jmh, 'HANDLERS') and isinstance(jmh.HANDLERS, dict):
            jmh.HANDLERS['U8F0Q25i'] = handle_entry
            jmh.HANDLERS['80R6BXUw'] = handle_entry
            jmh.HANDLERS['k8ew94DN'] = handle_fix
    except ImportError:
        pass

    orig_party_update = ea.HANDLERS.get('RQ5BjDE0') or eae.party_update

    def party_update(spec, req):
        node = _first_node(req, 'b7Ay4Ju8')
        equip_id = str(node.get('Na7YM2v4') or '')
        if equip_id.isdigit() and not str(node.get('2A6fYiEC') or ''):
            player = fp.State.player
            if player is not None and player.mode != 'frozen':
                eg_state(player)['selected'] = equip_id
                player.dirty = True
            return _refresh_reply(ea, ps, spec)
        return orig_party_update(spec, req)

    eae.party_update = party_update
    eae.HANDLERS['RQ5BjDE0'] = party_update
    ea.HANDLERS['RQ5BjDE0'] = party_update

    orig_tfa_start = ea.HANDLERS.get('BSq28mwY') or eam.tfa_start

    def tfa_start(spec, req):
        op = _first_node(req, 'jQsE54Iz')
        mid = str(op.get('qo3PECw6') or '')
        if not _is_equip_grow_mission(ps, mid):
            out = orig_tfa_start(spec, req)
            # r7u47: event_encounters.json hardcodes MxLFKZ13="170,310" for all
            # 150 CoW missions, which floats large CoW bosses into the upper
            # morale bar. Shift only CoW missions onto the battlefield floor.
            if isinstance(out, dict) and isinstance(out.get('Bi6hVv34'), list):
                try:
                    import jp_cow_ui as _cow_ui
                    if mid in _cow_ui._cow_mission_ids():
                        for _row in out['Bi6hVv34']:
                            if isinstance(_row, dict) and str(_row.get('MxLFKZ13') or '') == '170,310':
                                _row['MxLFKZ13'] = '160,405'
                except Exception:
                    pass
            return out
        player = fp.State.player
        if player is None or player.mode == 'frozen':
            return _refuse_reply(eae, eam, ea, ps, spec, '현재 이용할 수 없는 이벤트입니다.')
        loc = _locate_floor(ps, mid)
        if loc is None:
            return _refuse_reply(eae, eam, ea, ps, spec, '현재 이용할 수 없는 이벤트입니다.')
        dungeon_id, floor_no, max_floor, _row = loc
        st = eg_state(player)
        run = st.get('run')
        charge = True
        if isinstance(run, dict):
            if str(run.get('dungeon_id')) != dungeon_id or int(run.get('next_floor', 0)) != floor_no:
                return _refuse_reply(eae, eam, ea, ps, spec, '진행 중인 층부터 이어서 도전해 주세요.')
            if run.get('phase') == 'pick':
                return _refuse_reply(eae, eam, ea, ps, spec, '먼저 어빌리티를 선택해 주세요.')
            charge = run.get('phase') == 'floor'
        elif floor_no != 1:
            return _refuse_reply(eae, eam, ea, ps, spec, '진행 중인 층부터 이어서 도전해 주세요.')

        if charge:
            point, _, _ = player.orb_view('equip_grow')
            if point < 1:
                return _refuse_reply(eae, eam, ea, ps, spec, '무구강화 오브가 부족합니다.')

        raw_weapon = ''
        weapon_int = 0
        custom_rec = None
        if run is None:
            op_weapon = str(op.get('J1YX9kmM') or '').strip()
            if not (op_weapon.isascii() and op_weapon.isdigit() and int(op_weapon) >= 1):
                op_weapon = ''
            raw_weapon = op_weapon or str(st.get('selected') or '').strip()
            if not (raw_weapon.isascii() and raw_weapon.isdigit() and int(raw_weapon) >= 1):
                return _refuse_reply(eae, eam, ea, ps, spec, '선택한 장비를 사용할 수 없습니다.')
            weapon_int = int(raw_weapon)
            if weapon_int >= CUSTOM_OFFSET:
                custom_rec = st.get('custom', {}).get(raw_weapon)
                if not isinstance(custom_rec, dict):
                    return _refuse_reply(eae, eam, ea, ps, spec, '선택한 장비를 사용할 수 없습니다.')
                equip_row = _equip_table(ps).get(str(custom_rec.get('base_item_id') or ''))
            else:
                equip_row = _equip_table(ps).get(raw_weapon)
            if not isinstance(equip_row, dict):
                return _refuse_reply(eae, eam, ea, ps, spec, '선택한 장비를 사용할 수 없습니다.')
            raw_cat = str(equip_row.get('8DZGF4Nn') or '').strip()
            if not (raw_cat.isascii() and raw_cat.isdigit() and int(raw_cat) in ALL_CATEGORIES):
                return _refuse_reply(eae, eam, ea, ps, spec, '선택한 장비를 사용할 수 없습니다.')

        prev_orb = copy.deepcopy((player.data.get('orbs') or {}).get('equip_grow')) if charge else None
        prev_dirty = player.dirty
        if charge and not player.spend_orbs('equip_grow', 1):
            return _refuse_reply(eae, eam, ea, ps, spec, '무구강화 오브가 부족합니다.')

        stripped = False
        if run is None:
            if weapon_int >= CUSTOM_OFFSET:
                stripped = _strip_excess_equip(player, raw_weapon, 0)
                cid = raw_weapon
                base_id = str(custom_rec['base_item_id'])
                ex = str(custom_rec.get('ex_learn') or '')
            else:
                stripped_flags: list[bool] = []
                if not _take_base_equip(player, raw_weapon, stripped_out=stripped_flags):
                    if charge:
                        orbs = player.data.setdefault('orbs', {})
                        if prev_orb is None:
                            orbs.pop('equip_grow', None)
                        else:
                            orbs['equip_grow'] = prev_orb
                        player.dirty = prev_dirty
                    return _refuse_reply(eae, eam, ea, ps, spec, '선택한 장비를 사용할 수 없습니다.')
                stripped = bool(stripped_flags)
                st['custom_seq'] = int(st.get('custom_seq', 0)) + 1
                cid = str(CUSTOM_OFFSET + st['custom_seq'])
                base_id = raw_weapon
                ex = ''
                st.setdefault('custom', {})[cid] = {
                    'base_item_id': base_id,
                    'ex_learn': '',
                    'before_ex_learn': '',
                }
            run = {
                'dungeon_id': dungeon_id,
                'next_floor': 1,
                'max_floor': max_floor,
                'phase': 'floor',
                'custom_id': int(cid),
                'base_item_id': base_id,
                'ex_learn': ex,
                'before_ex_learn': ex,
                'candidates': '',
                'hp_snapshot': '',
                'started_at': time.time(),
            }
            st['run'] = run

        run['phase'] = 'fighting'
        st.setdefault('custom', {}).setdefault(str(run['custom_id']), {}).update({
            'base_item_id': str(run['base_item_id']),
            'ex_learn': str(run['ex_learn']),
            'before_ex_learn': str(run['before_ex_learn']),
        })
        er.begin_attempt(player, mid)
        player.dirty = True
        extra = run_tags(ps, player)
        if stripped:
            extra['2Vpt4r6j'] = player.special_party_groups('4')['2Vpt4r6j']
            extra['TJ9eL80N'] = player._equip_rows()
        return _refresh_reply(ea, ps, spec, extra)

    eam.tfa_start = tfa_start
    eam.HANDLERS['BSq28mwY'] = tfa_start
    ea.HANDLERS['BSq28mwY'] = tfa_start

    orig_credit = fb.credit_mission_rewards

    def credit_mission_rewards(plaintext, spec=None):
        player = fp.State.player
        attempt_before = (
            dict((player.data.get('exvius_repeat') or {}).get('attempt') or {})
            if player is not None else {}
        )
        out = orig_credit(plaintext, spec=spec)
        out = cow_mission_end_credit(fp.State.player, out, attempt_before)
        if (not plaintext or not isinstance(out, dict) or fp.State.player is None
                or not isinstance(out.get('09HRWXDf'), list) or not out.get('09HRWXDf')):
            return out
        req = _decode_plaintext(plaintext)
        if req is None or not isinstance(req.get('09HRWXDf'), list) or not req.get('09HRWXDf'):
            return out
        mid = str(_first_node(req, 'jQsE54Iz').get('qo3PECw6') or '')
        loc = _locate_floor(ps, mid)
        if loc is None:
            return out
        dungeon_id, floor_no, max_floor, _ = loc
        player = fp.State.player
        st = eg_state(player)
        run = st.get('run')
        if not isinstance(run, dict) or str(run.get('dungeon_id')) != dungeon_id:
            return out

        if run.get('phase') == 'fighting' and int(run.get('next_floor', 0)) == floor_no and player.mode != 'frozen':
            uid = str(player.data.get('identity', {}).get('user_id') or '0')
            seed = '%s|%r|%d' % (uid, run.get('started_at', 0), floor_no)
            picks = draw(seed, floor_no, max_floor, parse_slots(run.get('ex_learn', '')))
            snap = str(_first_node(req, 'bvd6n4u2').get('3KJpzuC5') or '')
            src = _first_node(req, '09HRWXDf')
            base_pts = POINTS_PER_FLOOR * floor_no
            kill_pts = POINTS_PER_KILL * kill_count(str(src.get('f6M1cJgk') or ''))
            st['points'] = min(int(st.get('points', 0)) + base_pts + kill_pts, INT32_MAX)
            run['next_floor'] = floor_no + 1
            run['phase'] = 'pick'
            run['candidates'] = candidates_text(picks)
            if snap:
                run['hp_snapshot'] = snap
            run['last_floor_ended'] = floor_no
            run['last_result_fields'] = {'7a1Ugx4e': str(base_pts), '1UCrP06E': str(kill_pts)}
            player.dirty = True
            credit_point_rewards(ps, player)
        elif not (run.get('phase') == 'pick' and int(run.get('last_floor_ended', 0)) == floor_no):
            return out

        fields = run.get('last_result_fields') or {}
        if isinstance(out.get('09HRWXDf'), list):
            for r in out['09HRWXDf']:
                if isinstance(r, dict):
                    r.update(fields)
        out = dict(out)
        out.update(run_tags(ps, player))
        return out

    fb.credit_mission_rewards = credit_mission_rewards
    fpipe.credit_mission_rewards = credit_mission_rewards

    orig_tfa_retire = ea.HANDLERS.get('v51PM7wj') or eam.tfa_retire
    orig_continue_retire = ea.HANDLERS.get('V3CiWT0r')

    def _equip_grow_retire(spec, req, fallback, *, is_continue: bool = False):
        mid = str(_first_node(req, 'jQsE54Iz').get('qo3PECw6') or '')
        if not _is_equip_grow_mission(ps, mid):
            return fallback(spec, req) if callable(fallback) else spec
        player = fp.State.player
        loc = _locate_floor(ps, mid)
        if player is None or loc is None or player.mode == 'frozen':
            return spec
        dungeon_id, floor_no, _max, _row = loc
        st = eg_state(player)
        run = st.get('run')
        if (not isinstance(run, dict) or str(run.get('dungeon_id')) != dungeon_id
                or run.get('phase') not in ('fighting', 'floor') or int(run.get('next_floor', 0)) != floor_no):
            return spec
        keep_before = True
        if is_continue:
            node = _first_node(req, 'YEFfeo27')
            _gain, _remove, finish, req_keep_before = parse_fix(node)
            if finish and not req_keep_before and player.spend_lapis(GAMEOVER_RETURN_LAPIS_COST):
                keep_before = False
        custom_deleted = _finish_run(player, keep_before=keep_before)
        attempt = player.data.get('exvius_repeat', {}).get('attempt', {})
        if isinstance(attempt, dict) and str(attempt.get('mid')) == mid:
            attempt['status'] = 'retired'
        player.dirty = True
        return _refresh_reply(ea, ps, spec, run_tags(ps, player, custom_deleted=custom_deleted))

    def tfa_retire(spec, req):
        # r7u72 CRITICAL: repair legacy active dicts before the upstream
        # handler reads f['active']['mission'] (KeyError: 'mission').
        _fix_legacy_tfa_active(fp.State.player)
        return _equip_grow_retire(spec, req, orig_tfa_retire, is_continue=False)

    def continue_retire(spec, req):
        _fix_legacy_tfa_active(fp.State.player)
        return _equip_grow_retire(spec, req, orig_continue_retire, is_continue=True)

    eam.tfa_retire = tfa_retire
    eam.HANDLERS['v51PM7wj'] = tfa_retire
    ea.HANDLERS['v51PM7wj'] = tfa_retire
    ea.HANDLERS['V3CiWT0r'] = continue_retire

    orig_unit_equip = ea.HANDLERS.get('pB3st6Tg') or ea.unit_equip

    orig_retain_owned = eae._retain_owned_equipment

    def retain_owned_equipment():
        result = orig_retain_owned()
        player = fp.State.player
        bag = ((player.data.get('inventory') or {}).get('equipment') or []) if player is not None else []
        for item in [it for it in bag if _is_custom_id((it or {}).get('item_id'))]:
            bag.remove(item)
        return result

    eae._retain_owned_equipment = retain_owned_equipment

    import jp_unit_fixes as _juf

    _vc_ids = _juf.vc_ids

    def _vc_part_owned(part, cards):
        key = _vc_key(part)
        if not key or key == '0':
            return True
        return key in cards

    def _vc_key(card):
        ids = _vc_ids(card)
        return ids[0] if ids else ''

    if not getattr(eae._wire_loadouts, '_jp_equip_grow_wrapped', False):
        def _wire_loadouts(slot, members, slots=5):
            loadouts = {}
            for token, fields, max_size in [('93Y6evuT', ('equipment', 'shift_equipment'), 6),
                                            ('80NUYFMJ', ('materia', 'shift_materia'), 5)]:
                for seg in str(slot.get(token) or '').split(';'):
                    for entry in filter(None, seg.split(',')):
                        iid, raw = entry.split(':', 1)
                        if iid not in members:
                            raise ValueError('saved loadout unit is not in party')
                        forms = raw.split('|')
                        if len(forms) > 2:
                            raise ValueError('too many unit forms')
                        for field, form in zip(fields, forms):
                            if token == '80NUYFMJ':
                                values = {str(n): '0' for n in range(1, 5)}
                                seen = set()
                                for pair in filter(None, form.split('@')):
                                    position, item = pair.split('-', 1)
                                    if not position.isdigit() or not 1 <= int(position) <= max_size or position in seen or not item.isdigit():
                                        raise ValueError('invalid saved equipment slot')
                                    seen.add(position)
                                    values[position] = item
                                size = 5 if '5' in values else 4
                                loadouts.setdefault(iid, {})[field] = [values.get(str(n), '0') for n in range(1, size + 1)]
                            else:
                                values = {str(n): '0' for n in range(1, max_size + 1)}
                                seen = set()
                                for pair in filter(None, form.split('@')):
                                    position, item = pair.split('-', 1)
                                    if position not in values or position in seen or not item.isdigit():
                                        raise ValueError('invalid saved equipment slot')
                                    seen.add(position)
                                    values[position] = item
                                loadouts.setdefault(iid, {})[field] = values
            for token, field in [('w1JG7i9j', 'brave_shift'), ('2c8nqLrM', 'skin_id')]:
                for seg in str(slot.get(token) or '').split(';'):
                    for entry in filter(None, seg.split(',')):
                        iid, value = entry.split(':', 1)
                        if iid not in members:
                            raise ValueError('saved loadout unit is not in party')
                        if field == 'skin_id':
                            parts = value.split('|')
                            if not parts or len(parts) > 2 or any(not p.isdigit() for p in parts):
                                raise ValueError('invalid saved unit property')
                            loadouts.setdefault(iid, {})[field] = value if '|' in value else int(value)
                        else:
                            if not value.isdigit():
                                raise ValueError('invalid saved unit property')
                            loadouts.setdefault(iid, {})[field] = int(value)
            vc_segs = [s for s in str(slot.get('nQ1iAGf3') or '').split(';') if s]
            for seg in vc_segs:
                for entry in filter(None, seg.split(',')):
                    iid, raw = entry.split(':', 1)
                    forms = raw.split('|')
                    if iid not in members or len(forms) > 2 or any(v != '' and not re.fullmatch(r'[0-9@-]+', v) for v in forms):
                        raise ValueError('invalid saved vision card')
                    unit_loadout = loadouts.setdefault(iid, {})
                    for field, card in zip(('vision_card', 'shift_vision_card'), forms):
                        new_val = '' if not _vc_ids(card) else card
                        if len(vc_segs) > 1 and not new_val and _vc_ids(unit_loadout.get(field)):
                            continue
                        unit_loadout[field] = new_val
                    if len(forms) == 1 and (len(vc_segs) == 1 or not _vc_ids(unit_loadout.get('shift_vision_card'))):
                        unit_loadout['shift_vision_card'] = ''
            espers = [0] * slots
            for entry in filter(None, str(slot.get('XZ4Kh7Ic') or '').split(',')):
                position, value = entry.split(':', 1)
                if not position.isdigit() or not 0 <= int(position) < slots or not value.isdigit():
                    raise ValueError('invalid saved esper')
                espers[int(position)] = int(value)
            return loadouts, espers

        _wire_loadouts._jp_equip_grow_wrapped = True
        eae._wire_loadouts = _wire_loadouts

    def _loadout_has_any(fields):
        if not isinstance(fields, dict):
            return False
        for key in ('equipment', 'shift_equipment'):
            if any(str(v) != '0' for v in (fields.get(key) or {}).values()):
                return True
        for key in ('materia', 'shift_materia'):
            if any(str(v) != '0' for v in (fields.get(key) or [])):
                return True
        for key in ('vision_card', 'shift_vision_card'):
            if _vc_ids(fields.get(key)):
                return True
        return False

    _LOADOUT_FIELDS = (
        'equipment', 'materia', 'vision_card', 'skin', 'skin_id',
        'brave_shift', 'shift_equipment', 'shift_materia', 'shift_vision_card',
    )

    def _copy_unit_loadout(unit_row):
        return {k: copy.deepcopy(unit_row[k]) for k in _LOADOUT_FIELDS if k in unit_row}

    def _resolve_party_for_type(player, ptype):
        pt = str(ptype or '1')
        if pt == '1':
            return player.data.get('party')
        if pt in ('2', '4', '7', '8', '11'):
            return player.special_party(pt)
        if pt == '50':
            return player.special_party('11')
        return None

    def _seed_deck_equips(player, target_party, did):
        deck_equips = target_party.setdefault('deck_equips', {})
        did_s = str(did)
        if did_s in deck_equips and isinstance(deck_equips[did_s], dict):
            return deck_equips[did_s]
        roster_by_id = {str(u['instance_id']): u for u in player.data.get('roster') or [] if isinstance(u, dict) and u.get('instance_id') is not None}
        deck_obj = next((d for d in (target_party.get('decks') or []) if isinstance(d, dict) and str(d.get('id')) == did_s), None)
        seeded = {}
        for m in ((deck_obj or {}).get('members') or []):
            if isinstance(m, dict) and m.get('instance_id') is not None:
                uid = str(m['instance_id'])
                if uid in roster_by_id:
                    seeded[uid] = _copy_unit_loadout(roster_by_id[uid])
        deck_equips[did_s] = seeded
        return seeded

    def _wire_loadouts_by_deck(row, roster, default_did):
        raw_dids = [d.strip() for d in str(row.get('r21y0YzS') or '').split(';') if d.strip()]
        if not raw_dids:
            raw_dids = [str(default_did)]
        if len(raw_dids) == 1:
            decoded, _ = eae._wire_loadouts(row, roster)
            return [(raw_dids[0], decoded)]
        segs = {
            tok: str(row.get(tok) or '').split(';')
            for tok in ('93Y6evuT', '80NUYFMJ', 'nQ1iAGf3', '2c8nqLrM', 'w1JG7i9j')
        }
        out = []
        for idx, did in enumerate(raw_dids):
            sub_row = {tok: (vals[idx] if idx < len(vals) else '') for tok, vals in segs.items()}
            decoded, _ = eae._wire_loadouts(sub_row, roster)
            out.append((did, decoded))
        return out

    def _fav_has_any(fields):
        if _loadout_has_any(fields):
            return True
        skin = (fields or {}).get('skin_id')
        if skin is None or skin == '':
            return False
        return any(part not in ('', '0') for part in str(skin).split('|'))

    def unit_equip(spec, req):
        player = fp.State.player
        rows = req.get('Er92Kdhm') if isinstance(req, dict) else None
        if player is None or player.mode == 'frozen' or not isinstance(rows, list):
            return orig_unit_equip(spec, req)
        roster = {str(unit['instance_id']): unit for unit in player.data['roster']}
        equips = _equip_table(ps)
        gear = {row['J1YX9kmM']: int(row['Qy5EvcK1']) for row in player.equip_item_rows()
                if equips.get(str(row['J1YX9kmM'])) is not None}
        for cid in owned_custom_ids(player):
            gear[cid] = 1
        materia = {row['H5jBL0Vf']: int(row['Qy5EvcK1']) for row in player.materia_rows()}
        cards = set()
        for card in player.data.get('vision_cards', []):
            if card.get('user_vc_id'):
                cards.add(str(card['user_vc_id']))
            if card.get('vc_id'):
                cards.add(str(card['vc_id']))
        updates_by_bucket = {}
        fav_updates = {}
        try:
            for row in rows:
                ptype = str(row.get('xBi3L6yR', '1'))
                if ptype == '0':
                    default_did = ''
                else:
                    target_party = _resolve_party_for_type(player, ptype)
                    if target_party is None:
                        continue
                    default_did = str(target_party.get('active_deck', '0'))
                for did, decoded in _wire_loadouts_by_deck(row, roster, default_did):
                    for iid, fields in decoded.items():
                        for field, values in fields.items():
                            if field in ('equipment', 'shift_equipment', 'materia', 'shift_materia'):
                                is_mat = 'materia' in field
                                owned = materia if is_mat else gear
                                counts = Counter(values if is_mat else values.values())
                                for item, count in counts.items():
                                    if item == '0':
                                        continue
                                    if not is_mat and not _is_custom_id(item) and equips.get(item) is None:
                                        raise ValueError(f'unknown equipment {item}')
                                    if count > owned.get(item, 0):
                                        raise ValueError(f'unowned equipment or materia {item}')
                            if field in ('vision_card', 'shift_vision_card') and values:
                                if any(not _vc_part_owned(part, cards) for part in str(values).split('@') if part):
                                    raise ValueError('unowned vision card')
                        if ptype == '0':
                            fav_updates.setdefault(iid, {}).update(fields)
                        else:
                            updates_by_bucket.setdefault((ptype, str(did)), {}).setdefault(iid, {}).update(fields)
        except (AttributeError, TypeError, ValueError) as exc:
            print(f'unit-equip: refused invalid equipment update ({exc})', flush=True)
            return _refresh_reply(ea, ps, spec)

        for (ptype, did), bucket_updates in updates_by_bucket.items():
            target_party = _resolve_party_for_type(player, ptype)
            existing_map = (target_party.get('deck_equips') or {}).get(did) if isinstance(target_party, dict) else None
            if isinstance(existing_map, dict):
                deck_uids = set(existing_map) | set(bucket_updates)
                before_src = {uid: (existing_map[uid] if uid in existing_map else roster.get(uid, {})) for uid in deck_uids}
            else:
                deck_obj = next((d for d in ((target_party or {}).get('decks') or [])
                                 if isinstance(d, dict) and str(d.get('id')) == did), None)
                member_uids = {str(m['instance_id']) for m in ((deck_obj or {}).get('members') or [])
                               if isinstance(m, dict) and m.get('instance_id') is not None}
                deck_uids = member_uids | set(bucket_updates)
                before_src = {uid: roster.get(uid, {}) for uid in deck_uids}
            before_equip: Counter = Counter()
            after_equip: Counter = Counter()
            before_mat: Counter = Counter()
            after_mat: Counter = Counter()
            before_vc: Counter = Counter()
            after_vc: Counter = Counter()
            for uid in deck_uids:
                b_unit = before_src.get(uid, {})
                u_upd = bucket_updates.get(uid, {})
                a_unit = dict(b_unit)
                a_unit.update(u_upd)
                before_equip.update(_loadout_kind_counts(b_unit, 'equipment'))
                after_equip.update(_loadout_kind_counts(a_unit, 'equipment'))
                before_mat.update(_loadout_kind_counts(b_unit, 'materia'))
                after_mat.update(_loadout_kind_counts(a_unit, 'materia'))
                b_vcs = {p for f in ('vision_card', 'shift_vision_card') for p in _vc_ids(b_unit.get(f))}
                a_vcs = {p for f in ('vision_card', 'shift_vision_card') for p in _vc_ids(a_unit.get(f))}
                for vc in b_vcs:
                    before_vc[vc] += 1
                for vc in a_vcs:
                    after_vc[vc] += 1
            over_equip = [iid for iid, cnt in after_equip.items()
                          if cnt > gear.get(iid, 0) and cnt > before_equip.get(iid, 0)]
            if over_equip:
                print(f'unit-equip: refused over-owned equipment {over_equip}', flush=True)
                return _refresh_reply(ea, ps, spec)
            over_mat = [mid for mid, cnt in after_mat.items()
                        if cnt > materia.get(mid, 0) and cnt > before_mat.get(mid, 0)]
            if over_mat:
                print(f'unit-equip: refused over-owned materia {over_mat}', flush=True)
                return _refresh_reply(ea, ps, spec)
            dup_vcs = [vc for vc, cnt in after_vc.items()
                       if cnt > 1 and cnt > before_vc.get(vc, 0)]
            if dup_vcs:
                print(f'unit-equip: refused duplicate vision card {dup_vcs}', flush=True)
                return _refresh_reply(ea, ps, spec)

        if updates_by_bucket:
            eae._retain_owned_equipment()
            changed = False
            normal_active = str((player.data.get('party') or {}).get('active_deck', '0'))
            for (ptype, did), bucket_updates in updates_by_bucket.items():
                target_party = _resolve_party_for_type(player, ptype)
                deck_map = _seed_deck_equips(player, target_party, did)
                for iid, fields in bucket_updates.items():
                    prev_loadout = deck_map.get(iid)
                    if not isinstance(prev_loadout, dict):
                        prev_loadout = _copy_unit_loadout(roster[iid])
                    if any(prev_loadout.get(k) != v for k, v in fields.items()):
                        if any(field in fields and fields[field] != prev_loadout.get(field) and any(i != '0' for i in fields[field])
                               for field in ('materia', 'shift_materia')):
                            fp.score_quest_action('13')
                        prev_loadout.update(fields)
                        deck_map[iid] = prev_loadout
                        if ptype == '1' and did == normal_active:
                            roster[iid].update(fields)
                        changed = True
                if ptype == '7' and isinstance(target_party, dict) and bucket_updates:
                    if not target_party.get('user_edited'):
                        target_party['user_edited'] = True
                        changed = True
            if changed:
                player.dirty = True
        extra = None
        if fav_updates:
            favs = player.data.get(_juf.FAVORITE_EQUIPS_KEY)
            if not isinstance(favs, dict):
                favs = {}
            fav_changed = False
            fav_reply_rows = []
            for iid, fields in fav_updates.items():
                had_prev = iid in favs and isinstance(favs.get(iid), dict)
                prev = copy.deepcopy(favs[iid]) if had_prev else {}
                next_entry = copy.deepcopy(fields)
                if _fav_has_any(next_entry):
                    if not had_prev or prev != next_entry:
                        favs[iid] = next_entry
                        fav_changed = True
                        fav_reply_rows.append(_juf.format_favorite_equip_row(iid, next_entry, iid))
                elif had_prev:
                    favs.pop(iid, None)
                    fav_changed = True
                    fav_reply_rows.append(_juf.format_favorite_equip_row(iid, next_entry, iid))
            if fav_changed:
                player.data[_juf.FAVORITE_EQUIPS_KEY] = favs
                player.dirty = True
            if fav_reply_rows:
                extra = {_juf.FAVORITE_EQUIP_UPDATE_TAG: fav_reply_rows}
        return _refresh_reply(ea, ps, spec, extra)

    ea.unit_equip = unit_equip
    ea.HANDLERS['pB3st6Tg'] = unit_equip

    if not getattr(ps.PlayerState._equip_rows, '_jp_vc_single_slot_wrapped', False):
        orig_equip_rows = ps.PlayerState._equip_rows

        def _equip_rows_single_vc(self, party=None):
            rows = orig_equip_rows(self, party)
            for row in rows:
                if not isinstance(row, dict):
                    continue
                card = row.get('nQ1iAGf3')
                if isinstance(card, str) and '|' in card:
                    row['nQ1iAGf3'] = _juf.collapse_single_vc(card)
            return rows

        _equip_rows_single_vc._jp_vc_single_slot_wrapped = True
        ps.PlayerState._equip_rows = _equip_rows_single_vc

    orig_party_save = ea.HANDLERS.get('CE98eghN') or eae.party_save
    orig_party_load = ea.HANDLERS.get('Q7jV6pno') or eae.party_load

    def _party_refuse(spec, reason: str, message: str) -> dict:
        eae._note('party_register: ' + reason)
        out = dict(spec) if isinstance(spec, dict) else {}
        out.setdefault('LhVz6aD2', [{}])
        out['bCf65yoK'] = [{
            'D8aznm56': '1',
            '5oHZM9zK': '2',
            'Wk1v6upb': message,
            '8o6GLMTw': '',
        }]
        return out

    def _party_missing_or_warehoused(uids, roster_all) -> bool:
        for uid in uids:
            u = roster_all.get(uid)
            if u is None or int(u.get('storage_state', 0) or 0) != 0:
                return True
        return False

    def party_save(spec, req):
        node = _first_node(req, 'b7Ay4Ju8')
        raw_kind = str(node.get('xBi3L6yR', '1'))
        player = fp.State.player
        if player is None or not eae._writable(spec):
            return _party_refuse(spec, 'frozen or unavailable', '현재 계정 상태에서는 파티를 저장할 수 없습니다.')
        if not node or eae._int(node.get('YLi31qam'), -1) < 0 or eae._int(node.get('o0T4S52k'), -1) < 0:
            return _party_refuse(spec, 'invalid party slot', '파티를 저장할 수 없는 슬롯입니다.')
        slot = {k: str(node.get(k, '')) for k in eae.SLOT_FIELDS}
        special_kind = {'7': '7', '8': '8', '11': '11', '50': '11'}.get(raw_kind)
        size = 6 if special_kind else 5
        roster = {str(u['instance_id']): u for u in player.data.get('roster') or [] if isinstance(u, dict)}
        members = [p.split(':') for p in slot['2A6fYiEC'].split(',') if p]
        if (not 1 <= len(members) <= size
                or any(len(p) != 3 or p[0] not in ('0', '1') or not p[1].isdigit() or not 0 <= int(p[1]) < size for p in members)
                or len({p[1] for p in members}) != len(members)
                or len({p[2] for p in members}) != len(members)):
            return _party_refuse(spec, 'invalid saved party members', '파티 구성이 올바르지 않아 저장할 수 없습니다.')
        if _party_missing_or_warehoused((p[2] for p in members), roster):
            return _party_refuse(
                spec,
                'party save refused: missing or warehoused unit',
                '보유하지 않거나 보관함에 있는 유닛이 포함되어 파티를 저장할 수 없습니다.',
            )
        if raw_kind not in ('2', '4'):
            out = orig_party_save(spec, req)
            if not isinstance(out, dict) or ('0wV1vDmK' not in out and 'bCf65yoK' not in out):
                return _party_refuse(spec, 'party save refused', '파티를 저장할 수 없습니다.')
            return out
        party = player.special_party(raw_kind)
        did = str(node.get('r21y0YzS', party['active_deck']))
        deck_map = (party.get('deck_equips') or {}).get(did) or {}
        slot['loadouts'] = {
            p[2]: _copy_unit_loadout(deck_map.get(p[2]) or roster[p[2]])
            for p in members
        }
        try:
            decoded, espers = eae._wire_loadouts(slot, slot['loadouts'], 5)
        except (ValueError, TypeError):
            return _party_refuse(spec, 'invalid saved loadout', '장비 정보에 오류가 있어 파티를 저장할 수 없습니다.')
        for iid, values in decoded.items():
            slot['loadouts'][iid].update(values)
        slot['espers'] = espers if slot['XZ4Kh7Ic'] else copy.deepcopy(party.get('beast_decks', {}).get(did, [0] * 5))
        block = copy.deepcopy(eae._store('party_register'))
        eae._retain_owned_equipment()
        block.setdefault('slots', {})[eae._slot_key(slot)] = slot
        eae._put('party_register', block)
        return eae._out(spec, **{'0wV1vDmK': [eae._slot_row(slot)]})

    def party_load(spec, req):
        node = _first_node(req, 'b7Ay4Ju8')
        raw_kind = str(node.get('xBi3L6yR', '1'))
        player = fp.State.player
        if player is None or not eae._writable(spec):
            return _party_refuse(spec, 'frozen or unavailable', '현재 계정 상태에서는 파티를 불러올 수 없습니다.')
        slot = eae._store('party_register').get('slots', {}).get(eae._slot_key(node)) if node else None
        if not slot:
            return _party_refuse(spec, 'party slot not found', '저장된 파티 정보를 찾을 수 없습니다.')
        special_kind = {'7': '7', '8': '8', '11': '11', '50': '11'}.get(raw_kind)
        size = 6 if special_kind else 5
        roster = {str(u['instance_id']): u for u in player.data.get('roster') or [] if isinstance(u, dict)}
        pairs = [p.split(':') for p in str(slot.get('2A6fYiEC') or '').split(',') if p]
        shifts = [p.split(':') for p in str(slot.get('w1JG7i9j') or '').split(',') if p]
        if (not 1 <= len(pairs) <= size
                or any(len(p) != 3 or p[0] not in ('0', '1') or not p[1].isdigit() or not 0 <= int(p[1]) < size for p in pairs)
                or len({p[1] for p in pairs}) != len(pairs)
                or len({p[2] for p in pairs}) != len(pairs)
                or any(len(p) != 2 or not p[1].isdigit() for p in shifts)):
            return _party_refuse(
                spec,
                'party load refused: invalid members, duplicate positions or shifted forms',
                '저장된 파티 구성이 올바르지 않아 불러올 수 없습니다.',
            )
        if _party_missing_or_warehoused([p[2] for p in pairs] + [p[0] for p in shifts], roster):
            return _party_refuse(
                spec,
                'party load refused: saved unit missing from active roster or in storage',
                '저장된 파티의 유닛 중 보유하지 않거나 보관함에 있는 유닛이 있어 불러올 수 없습니다.',
            )
        party_check = (
            player.special_party(raw_kind) if raw_kind in ('2', '4')
            else (player.special_party(special_kind) if special_kind else player.data['party'])
        )
        did_check = str(node.get('r21y0YzS', '0'))
        if next((d for d in party_check.get('decks') or [] if str(d.get('id')) == did_check), None) is None:
            return _party_refuse(spec, 'unknown destination party deck', '대상 파티 슬롯을 찾을 수 없습니다.')
        if raw_kind in ('2', '4'):
            party = party_check
            did = did_check
            deck = next(d for d in party['decks'] if str(d['id']) == did)
            try:
                decoded, wire_espers = eae._wire_loadouts(slot, {p[2] for p in pairs}, 5)
            except (ValueError, TypeError):
                return _party_refuse(spec, 'invalid saved loadout', '저장된 장비 정보에 오류가 있어 파티를 불러올 수 없습니다.')
            owned = eae._retain_owned_equipment()
            deck['members'] = [{'member_type': int(t), 'disp_order': int(p), 'instance_id': iid} for t, p, iid in pairs]
            party['active_deck'] = int(did)
            if raw_kind == '2':
                fp.State.player.data.setdefault('party', {})['arena_deck'] = int(did)
            espers = copy.deepcopy(slot.get('espers', wire_espers))
            party.setdefault('beast_decks', {})[did] = [e if not e or fp.State.player.owns_beast(e) else 0 for e in espers]
            deck_map = _seed_deck_equips(fp.State.player, party, did)
            for _, _, iid in pairs:
                saved = slot.get('loadouts', {}).get(iid)
                base_l = deck_map.get(iid) or _copy_unit_loadout(roster[iid])
                base_l.update(copy.deepcopy(saved if saved is not None else decoded.get(iid, {})))
                deck_map[iid] = base_l
            gear_left = Counter({r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in owned})
            for cid in owned_custom_ids(fp.State.player):
                gear_left[cid] = 1
            materia_left = Counter({r['H5jBL0Vf']: int(r['Qy5EvcK1']) for r in fp.State.player.materia_rows()})
            cards_left = {str(c.get('user_vc_id') or c.get('vc_id')) for c in fp.State.player.data.get('vision_cards', [])
                          if c.get('user_vc_id') or c.get('vc_id')}
            selected = [p[2] for p in pairs]
            for iid in selected + [uid for uid in list(deck_map) if uid not in selected]:
                if iid not in deck_map:
                    continue
                unit = deck_map[iid]
                used_gear, used_materia, used_cards = Counter(), Counter(), set()
                for field in ('equipment', 'shift_equipment'):
                    counts, clean = Counter(), {}
                    for pos, item in (unit.get(field) or {}).items():
                        item = str(item)
                        counts[item] += 1
                        clean[pos] = item if item != '0' and counts[item] <= gear_left[item] + used_gear[item] else '0'
                    unit[field] = clean
                    for item, count in Counter(clean.values()).items():
                        if item != '0':
                            extra = max(0, count - used_gear[item])
                            gear_left[item] -= extra
                            used_gear[item] += extra
                for field in ('materia', 'shift_materia'):
                    clean, counts = [], Counter()
                    for item in unit.get(field) or []:
                        item = str(item)
                        counts[item] += 1
                        clean.append(item if item != '0' and counts[item] <= materia_left[item] + used_materia[item] else '0')
                    unit[field] = clean
                    for item, count in Counter(clean).items():
                        if item != '0':
                            extra = max(0, count - used_materia[item])
                            materia_left[item] -= extra
                            used_materia[item] += extra
                for field in ('vision_card', 'shift_vision_card'):
                    card = str(unit.get(field) or '')
                    key = _vc_key(card)
                    unit[field] = card if key and (key in cards_left or key in used_cards) else ''
                    if unit[field]:
                        cards_left.discard(key)
                        used_cards.add(key)
            fp.State.player.dirty = True
            block = copy.deepcopy(eae._store('party_register'))
            block['last_load'] = {'slot': eae._slot_key(node), 'deck': did, 'party_type': raw_kind}
            eae._put('party_register', block)
            return eae._out(eae._refresh(spec), **{'0wV1vDmK': [eae._slot_row(slot)]})

        # Regular party load: preserve owned custom gear and vision cards against upstream filters.
        # r7u46: when loading a template into CoW deck 16 (kind 8, did 16),
        # upstream party_load sets party['active_deck'] = 16. Snapshot and
        # restore active_deck so DV's active_deck (0-15) is never polluted.
        player = fp.State.player
        cow_load_prev_active = None
        if player is not None and raw_kind == '8' and did_check == '16':
            p8 = player.special_party('8')
            if isinstance(p8, dict) and 'active_deck' in p8:
                cow_load_prev_active = p8['active_deck']
        before_custom = {}
        intended_vcs = {}
        if player is not None:
            cids = owned_custom_ids(player)
            if slot and cids:
                for iid, saved_loadout in (slot.get('loadouts') or {}).items():
                    for field in ('equipment', 'shift_equipment'):
                        for pos, val in (saved_loadout.get(field) or {}).items():
                            if str(val) in cids:
                                before_custom.setdefault(str(iid), {}).setdefault(field, {})[str(pos)] = str(val)
            slot_loadouts = (slot.get('loadouts') or {}) if slot else {}
            for u in player.data.get('roster') or []:
                uid = str(u['instance_id'])
                src = slot_loadouts[uid] if uid in slot_loadouts else u
                intended_vcs[uid] = {
                    'vision_card': str(src.get('vision_card') or ''),
                    'shift_vision_card': str(src.get('shift_vision_card') or ''),
                }
        out = orig_party_load(spec, req)
        cow_active_restored = False
        if player is not None and cow_load_prev_active is not None:
            p8 = player.special_party('8')
            if isinstance(p8, dict) and str(p8.get('active_deck')) == '16':
                p8['active_deck'] = cow_load_prev_active
                cow_active_restored = True
                print('JP: cow party_load active_deck 16 restored -> %r' % (cow_load_prev_active,), flush=True)
        if player is not None and isinstance(out, dict) and '0wV1vDmK' in out:
            vc_restored = False
            if before_custom:
                roster = {str(u['instance_id']): u for u in player.data['roster']}
                restore_cids = {
                    cid
                    for flds in before_custom.values()
                    for slots_map in flds.values()
                    for cid in slots_map.values()
                }
                for urow in roster.values():
                    for field in ('equipment', 'shift_equipment'):
                        eq = urow.get(field)
                        if isinstance(eq, dict):
                            for pos, val in list(eq.items()):
                                if str(val) in restore_cids:
                                    eq[pos] = '0'
                used_cids = set()
                for iid, flds in before_custom.items():
                    if iid in roster:
                        for field, slots_map in flds.items():
                            for pos, cid in slots_map.items():
                                if cid not in used_cids:
                                    roster[iid].setdefault(field, {})[pos] = cid
                                    used_cids.add(cid)
                if used_cids:
                    player.dirty = True
            block = copy.deepcopy(eae._store('party_register'))
            if isinstance(block.get('last_load'), dict):
                block['last_load']['party_type'] = raw_kind
                eae._put('party_register', block)
            cards_left = {str(c.get('user_vc_id') or c.get('vc_id')) for c in player.data.get('vision_cards', [])
                          if c.get('user_vc_id') or c.get('vc_id')}
            if intended_vcs and cards_left:
                roster = {str(u['instance_id']): u for u in player.data['roster']}
                pairs_raw = [p.split(':') for p in str((slot or {}).get('2A6fYiEC') or '').split(',') if p]
                selected = [p[2] for p in pairs_raw if len(p) == 3 and p[2] in roster]
                order = selected + [uid for uid in roster if uid not in selected]
                for uid in order:
                    unit = roster[uid]
                    want = intended_vcs.get(uid) or {}
                    used_cards = set()
                    for field in ('vision_card', 'shift_vision_card'):
                        card = want.get(field, '')
                        key = _vc_key(card)
                        kept = card if key and (key in cards_left or key in used_cards) else ''
                        if kept != str(unit.get(field) or ''):
                            unit[field] = kept
                            vc_restored = True
                        if kept:
                            cards_left.discard(key)
                            used_cards.add(key)
                if vc_restored:
                    player.dirty = True
            if before_custom or vc_restored or cow_active_restored:
                out = _refresh_reply(ea, ps, out)
            target_party = _resolve_party_for_type(player, raw_kind)
            if isinstance(target_party, dict) and slot:
                did_s = str(node.get('r21y0YzS', target_party.get('active_deck', '0')))
                deck_map = _seed_deck_equips(player, target_party, did_s)
                roster_now = {str(u['instance_id']): u for u in player.data.get('roster') or [] if isinstance(u, dict)}
                pairs_raw = [p.split(':') for p in str(slot.get('2A6fYiEC') or '').split(',') if p]
                for p_entry in pairs_raw:
                    if len(p_entry) == 3 and p_entry[2] in roster_now:
                        deck_map[p_entry[2]] = _copy_unit_loadout(roster_now[p_entry[2]])
        elif not isinstance(out, dict) or ('0wV1vDmK' not in out and 'bCf65yoK' not in out):
            return _party_refuse(spec, 'party load refused', '저장된 파티를 불러올 수 없습니다.')
        return out

    eae.party_save = party_save
    eae.HANDLERS['CE98eghN'] = party_save
    ea.HANDLERS['CE98eghN'] = party_save
    eae.party_load = party_load
    eae.HANDLERS['Q7jV6pno'] = party_load
    ea.HANDLERS['Q7jV6pno'] = party_load

    global _ORIG_PAY
    if globals().get('_ORIG_PAY') is None:
        _ORIG_PAY = eas._pay
    orig_pay = _ORIG_PAY

    def _pay(materials=(), gil=0):
        totals = {}
        for row in materials:
            kind, iid = row["kind"], str(row["id"])
            if kind in (21, 22):
                totals[kind, iid] = totals.get((kind, iid), 0) + row["count"]
        if totals:
            equipment = {r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in eas.State.player.equip_item_rows()}
            worn_equip = _max_deck_worn_counts(eas.State.player.data, kind='equipment')
            worn_materia = _max_deck_worn_counts(eas.State.player.data, kind='materia')
            for (kind, iid), count in totals.items():
                owned = equipment.get(iid, 0) if kind == 21 else eas.State.player.item_count(kind, iid)
                worn = worn_equip.get(iid, 0) if kind == 21 else worn_materia.get(iid, 0)
                eas._require(owned - worn >= count, "insufficient unequipped materials")
        return orig_pay(materials, gil)

    eas._pay = _pay

    global _ORIG_ITEM_SELL
    if globals().get('_ORIG_ITEM_SELL') is None:
        _ORIG_ITEM_SELL = eas.item_sell
    orig_item_sell = _ORIG_ITEM_SELL

    def item_sell(spec, req):
        node = _first_node(req, '2tHu3Chy')
        for entry in str(node.get('8X7LwE3r') or '').split(','):
            parts = entry.split(':')
            if len(parts) >= 2 and parts[0] == str(EQUIP_TYPE) and _is_custom_id(parts[1]):
                return eas._reply(spec) if hasattr(eas, '_reply') else spec
        sell_node = eas._node(req, "2tHu3Chy")
        if sell_node is not None:
            rows = eas._triples(sell_node.get("8X7LwE3r"))
            if rows:
                totals = {}
                for row in rows:
                    kind, iid = row["kind"], str(row["id"])
                    if kind in (21, 22):
                        totals[kind, iid] = totals.get((kind, iid), 0) + row["count"]
                if totals:
                    owned = {r["J1YX9kmM"]: int(r["Qy5EvcK1"]) for r in eas.State.player.equip_item_rows()}
                    worn_equip = _max_deck_worn_counts(eas.State.player.data, kind='equipment')
                    worn_materia = _max_deck_worn_counts(eas.State.player.data, kind='materia')
                    for (kind, iid), count in totals.items():
                        available = (owned.get(iid, 0) - worn_equip.get(iid, 0) if kind == 21
                                     else eas.State.player.item_count(kind, iid) - worn_materia.get(iid, 0))
                        eas._require(available >= count, "insufficient unequipped sale inventory")
        return orig_item_sell(spec, req)

    eas.item_sell = item_sell
    eas.HANDLERS['d9Si7TYm'] = item_sell
    ea.HANDLERS['d9Si7TYm'] = item_sell

    orig_equip_fav = ea.HANDLERS.get('cVRHU84e')

    def equip_fav(spec, req):
        node = _first_node(req, 'K8pR0Fvb')
        if node:
            cleaned_req = copy.deepcopy(req)
            target = _first_node(cleaned_req, 'K8pR0Fvb')
            for k in list(target):
                vals = [v for v in str(target[k] or '').split(',') if v and not _is_custom_id(v.split(':')[0])]
                target[k] = ','.join(vals)
            req = cleaned_req
        return orig_equip_fav(spec, req) if callable(orig_equip_fav) else spec

    ea.HANDLERS['cVRHU84e'] = equip_fav

    orig_craft_exe = eas.HANDLERS.get('PKDhIN34') or eas.craft_exe
    if not getattr(orig_craft_exe, '_jp_equip_grow_wrapped', False):
        def craft_exe_wrapped(spec, req):
            player = fp.State.player
            nodes = req.get('ayrzi0H4') if isinstance(req, dict) else None
            if player is None or player.mode == 'frozen' or not isinstance(nodes, list) or not nodes:
                return orig_craft_exe(spec, req)

            custom_to_consume = []
            cleaned_req = copy.deepcopy(req)
            cleaned_nodes = cleaned_req.get('ayrzi0H4') or []
            owned_customs = owned_custom_ids(player)
            worn_counts = _worn_equip_counts(player)
            recipes = _table = None
            try:
                recipes = eas._table('F_RECIPE_MST', 'MpNE6gB5')
            except Exception:
                recipes = {}

            for node in cleaned_nodes:
                if not isinstance(node, dict):
                    continue
                selected_raw = str(node.get('XjLm3Y0r') or '').strip()
                if not selected_raw:
                    continue
                tokens = [t.strip() for t in selected_raw.split(',') if t.strip() and t.strip() != '0']
                rid = str(node.get('MpNE6gB5') or '')
                rrow = recipes.get(rid) or {}
                allowed_base_ids = set()
                for part in str(rrow.get('HS7V6Ww1') or '').split(','):
                    ps_parts = [x.strip() for x in part.split(':')]
                    if len(ps_parts) == 3 and ps_parts[0] == str(EQUIP_TYPE) and ps_parts[1].isdigit():
                        allowed_base_ids.add(ps_parts[1])

                new_tokens = []
                active_run_cid = str((eg_state(player).get('run') or {}).get('custom_id') or '')
                for tok in tokens:
                    if _is_custom_id(tok):
                        if tok not in owned_customs or worn_counts.get(tok, 0) > 0 or tok == active_run_cid:
                            return orig_craft_exe(spec, req)
                        rec = (eg_state(player).get('custom') or {}).get(tok) or {}
                        base_id = str(rec.get('base_item_id') or '')
                        if not base_id.isdigit() or (allowed_base_ids and base_id not in allowed_base_ids):
                            return orig_craft_exe(spec, req)
                        custom_to_consume.append((tok, base_id))
                        new_tokens.append(base_id)
                    else:
                        new_tokens.append(tok)
                node['XjLm3Y0r'] = ','.join(new_tokens)

            if not custom_to_consume:
                return orig_craft_exe(spec, cleaned_req)

            if len({cid for cid, _ in custom_to_consume}) != len(custom_to_consume):
                return orig_craft_exe(spec, req)

            before_data = copy.deepcopy(player.data)
            before_dirty = player.dirty
            try:
                customs_map = eg_state(player).setdefault('custom', {})
                for cid, base_id in custom_to_consume:
                    customs_map.pop(cid, None)
                    player.grant_equipment(int(base_id), 1)
                out = orig_craft_exe(spec, cleaned_req)
                if not isinstance(out, dict) or not out.get('0T5wP98d'):
                    player.data = before_data
                    player.dirty = before_dirty
                    return out
                if not customs_map:
                    out = dict(out)
                    out['uRZxw78i'] = []
                return out
            except Exception:
                player.data = before_data
                player.dirty = before_dirty
                raise

        craft_exe_wrapped._jp_equip_grow_wrapped = True
        eas.craft_exe = craft_exe_wrapped
        eas.HANDLERS['PKDhIN34'] = craft_exe_wrapped
        ea.HANDLERS['PKDhIN34'] = craft_exe_wrapped

    print(f'JP equip-grow: area {ACTIVE_AREA}, banner {HOME_BANNER_ID}, {len(all_pool_ids())} abilities, custom offset {CUSTOM_OFFSET}', flush=True)
