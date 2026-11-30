"""Generate build/engine_overlay/jp_friend_catalog.json for all playable NV / NV+ units.

Reads decoded JP 11.0.0 master tables in build/out/jp_offline/engine/static/mst_decoded/
and Korean unit names from build/engine_overlay/jp_unit_names_ko.json, selecting the
507 distinct playable NV / NV+ characters (144 NV+ and 363 NV; enhancement pots and
secondary Brave Shift rows I3SKJ4q0=1 are excluded from roster entries while Brave Shift
form gear/materia sets are attached for dual-form companions).

Usage:
    python -I -X utf8 build/make_jp_friend_presets.py
"""
from __future__ import annotations

import collections
import json
from pathlib import Path
import site
import sys

ROOT = Path(__file__).resolve().parents[1]
MST_DIR = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
NAMES_KO_PATH = ROOT / 'build/engine_overlay/jp_unit_names_ko.json'
OUT_PATH = ROOT / 'build/engine_overlay/jp_friend_catalog.json'

sys.path.append(site.getusersitepackages())
ENGINE_SRC = ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'
if str(ENGINE_SRC) not in sys.path:
    sys.path.insert(0, str(ENGINE_SRC))

import os  # noqa: E402
os.environ.setdefault('MST_DIR', str(MST_DIR))
import player_state as ps  # noqa: E402

CATEGORIES = [
    ('nvp', 'NV+ 전체'),
    ('ffbe12', 'FFBE 1~2부'),
    ('ffbe35', 'FFBE 3~5부'),
    ('ffbe_etc', 'FFBE 기타'),
    ('ff1_5', 'FF 1~5'),
    ('ff6_7', 'FF 6~7'),
    ('ff8_9', 'FF 8~9'),
    ('ff10', 'FF 10'),
    ('ff11_13', 'FF 11~13'),
    ('ff14_t0', 'FF 14~16·FFT·영식'),
    ('collab', '콜라보·외전'),
]

SERIES_TAG_TO_CAT = {
    '40000001': 'ffbe12',
    '40000002': 'ffbe12',
    '40000003': 'ffbe35',
    '40000004': 'ffbe35',
    '40000035': 'ffbe35',
    '30011001': 'ffbe_etc',
    '30010001': 'ff1_5',
    '30010002': 'ff1_5',
    '30010003': 'ff1_5',
    '30010004': 'ff1_5',
    '30010005': 'ff1_5',
    '30010006': 'ff6_7',
    '30010007': 'ff6_7',
    '30010008': 'ff8_9',
    '30010009': 'ff8_9',
    '30010010': 'ff10',
    '30010011': 'ff11_13',
    '30010012': 'ff11_13',
    '30010013': 'ff11_13',
    '30010014': 'ff14_t0',
    '30010015': 'ff14_t0',
    '30010016': 'ff14_t0',
    '30011002': 'ff14_t0',
    '30011003': 'ff14_t0',
    # Collab group 60 tags explicitly map to collab
    '30020001': 'collab',
    '40000021': 'collab',
    '40000016': 'collab',
    '30011012': 'collab',
    '30011013': 'collab',
    '30011014': 'collab',
    '30011015': 'collab',
    '30011016': 'collab',
    '30011017': 'collab',
}

ROLE_TO_PRIMARY = {
    '20000001': 'atk',
    '20000002': 'mag',
    '20000003': 'def',
    '20000004': 'spr',
    '20000005': 'spr',
}

STAT_COLS = ('em5hx4FX', 'L0MX7edB', 'o7Ynu1XP', '6tyb58Kc', 'Y9H6TWnv', 'sa8Ewx3H')
PRIMARY_TO_EQ_KEY = {'atk': '9NBV1XCS', 'def': 'Pn5w9dfh', 'mag': 'T8xMDAZ4', 'spr': '84FJM3PD'}
PRIMARY_TO_VC_KEY = {'atk': 'o7Ynu1XP', 'def': '6tyb58Kc', 'mag': 'Y9H6TWnv', 'spr': 'sa8Ewx3H'}
PRIMARY_TO_AB_IDX = {'atk': 0, 'def': 1, 'mag': 2, 'spr': 3}
PRIMARY_TO_STAT_IDX = {'atk': 2, 'def': 3, 'mag': 4, 'spr': 5}


def _load_rows(filename: str) -> list[dict]:
    path = MST_DIR / filename
    with path.open(encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _int(val, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _parse_stat_col(raw: str) -> tuple[int, int, int, int]:
    parts = [_int(x) for x in str(raw or '').split(',')[:4]]
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts)  # type: ignore[return-value]


def _pick_categories(row: dict) -> list[str]:
    tags = [t.strip() for t in str(row.get('GPUkhv72') or '').split(',') if t.strip()]
    cats = []
    if str(row.get('5Mgpv8hJ')) == '2':
        cats.append('nvp')
    series_cats = []
    # Check specific series first before generic collab/ffbe_etc
    for priority_prefix in ('ffbe12', 'ffbe35', 'ff1_5', 'ff6_7', 'ff8_9', 'ff10', 'ff11_13', 'ff14_t0', 'ffbe_etc', 'collab'):
        for t in tags:
            if SERIES_TAG_TO_CAT.get(t) == priority_prefix and priority_prefix not in series_cats:
                series_cats.append(priority_prefix)
    # Note: ffbe12/ffbe35 units also often carry generic 30011001 (FFBE); omit ffbe_etc when part-tagged.
    if any(c in ('ffbe12', 'ffbe35') for c in series_cats) and 'ffbe_etc' in series_cats:
        series_cats.remove('ffbe_etc')
    if not series_cats:
        if str(row.get('taQ69cIx')) == '11001':
            series_cats.append('ffbe_etc')
        else:
            series_cats.append('collab')
    for c in series_cats:
        if c not in cats:
            cats.append(c)
    return cats


def _primary_stat(row: dict) -> str:
    tags = [t.strip() for t in str(row.get('GPUkhv72') or '').split(',') if t.strip()]
    roles = [ROLE_TO_PRIMARY[t] for t in tags if t in ROLE_TO_PRIMARY]
    stat_vals = {
        'atk': _parse_stat_col(row.get('o7Ynu1XP'))[1],
        'def': _parse_stat_col(row.get('6tyb58Kc'))[1],
        'mag': _parse_stat_col(row.get('Y9H6TWnv'))[1],
        'spr': _parse_stat_col(row.get('sa8Ewx3H'))[1],
    }
    if len(roles) == 1:
        return roles[0]
    if roles:
        return max(roles, key=lambda r: stat_vals[r])
    return max(('atk', 'mag', 'def', 'spr'), key=lambda r: stat_vals[r])


def _equip_score(item: dict, primary: str) -> tuple[int, int, int]:
    key = PRIMARY_TO_EQ_KEY[primary]
    p_val = _int(item.get(key))
    sub = _int(item.get('9NBV1XCS')) + _int(item.get('Pn5w9dfh')) + _int(item.get('T8xMDAZ4')) + _int(item.get('84FJM3PD'))
    hp = _int(item.get('fh31sk7B')) // 25
    twoh_bonus = 25 if item.get('fUnkv59o') == '1' and primary in ('atk', 'mag') else 0
    return (p_val + twoh_bonus, sub + hp, _int(item.get('J1YX9kmM')))


def _parse_reward_pairs(raw: str) -> list[tuple[str, str]]:
    out = []
    for seg in str(raw or '').split('&'):
        parts = seg.strip().split(':')
        if len(parts) >= 2 and parts[0] and parts[1]:
            out.append((parts[0], parts[1]))
    return out


def _select_gear_and_materia(
    form: dict,
    own_stmr: str,
    own_tmr: str,
    equip_by_id: dict[str, dict],
    gear_pools: dict[tuple[str, str], list[dict]],
    materia_by_id: dict[str, dict],
    materia_pools: dict[str, list[tuple[tuple[int, int, int], str]]],
) -> tuple[list[str], list[str], str]:
    primary = _primary_stat(form)
    allowed = {t.strip() for t in str(form.get('yY7U9TsP') or '').split(',') if t.strip()}
    slots = ['0', '0', '0', '0', '0', '0']  # 1:rhand, 2:lhand, 3:head, 4:body, 5:acc1, 6:acc2
    used_eq = set()
    preferred_mat = []

    def try_place_equip(eid: str) -> bool:
        eq = equip_by_id.get(eid)
        if not eq or eid in used_eq:
            return False
        if eq.get('8DZGF4Nn') not in allowed:
            return False
        s_kind = str(eq.get('znGsI4f8'))
        if s_kind == '1' and slots[0] == '0':
            slots[0] = eid
        elif s_kind == '2' and slots[1] == '0' and equip_by_id.get(slots[0], {}).get('fUnkv59o') != '1':
            slots[1] = eid
        elif s_kind == '3' and slots[2] == '0':
            slots[2] = eid
        elif s_kind == '4' and slots[3] == '0':
            slots[3] = eid
        elif s_kind == '5':
            if slots[4] == '0':
                slots[4] = eid
            elif slots[5] == '0':
                slots[5] = eid
            else:
                return False
        else:
            return False
        used_eq.add(eid)
        return True

    # Prefer own STMR then own TMR first (unlocks Trust Ability & ensures authentic signature kit)
    for raw_spec in (own_stmr, own_tmr):
        for kind, iid in _parse_reward_pairs(raw_spec):
            if kind == '21':
                try_place_equip(iid)
            elif kind == '22' and iid in materia_by_id and iid not in preferred_mat:
                preferred_mat.append(iid)

    def best_unrestricted(slot_type: str, exclude_ids: set[str]) -> str:
        cands = []
        for sub in allowed:
            for item in gear_pools.get((slot_type, sub), []):
                eid = item['J1YX9kmM']
                if eid in exclude_ids:
                    continue
                cands.append((_equip_score(item, primary), eid))
                break  # gear_pools is already pre-sorted by default generic score; collect top per subtype
        # Wait: gear_pools keyed by (slot, sub) could be sorted for a specific primary stat!
        # Use gear_pools pre-sorted lists via dedicated primary pools in caller or direct scan below.
        if not cands:
            return '0'
        cands.sort(reverse=True)
        return cands[0][1]

    # Rebuild using pre-sorted top unrestricted candidates per (primary, slot, sub)
    for idx, slot_type in ((0, '1'), (2, '3'), (3, '4')):
        if slots[idx] == '0':
            best = best_unrestricted(slot_type, used_eq)
            if best != '0':
                slots[idx] = best
                used_eq.add(best)

    # Left hand: leave '0' when Right hand is 2H, else give best legal shield ONLY for def/spr tanks/healers
    rhand = equip_by_id.get(slots[0], {})
    if rhand.get('fUnkv59o') == '1':
        if slots[1] != '0':
            used_eq.discard(slots[1])
            slots[1] = '0'
    elif slots[1] == '0' and primary in ('def', 'spr'):
        best_sh = best_unrestricted('2', used_eq)
        if best_sh != '0':
            slots[1] = best_sh
            used_eq.add(best_sh)

    # Two distinct accessories
    for acc_idx in (4, 5):
        if slots[acc_idx] == '0':
            best_acc = best_unrestricted('5', used_eq)
            if best_acc != '0':
                slots[acc_idx] = best_acc
                used_eq.add(best_acc)

    # Four distinct materia: own STMR/TMR first, then top unrestricted passive stat materia
    mat_slots = list(preferred_mat[:4])
    for _, mid in materia_pools[primary]:
        if len(mat_slots) >= 4:
            break
        if mid not in mat_slots:
            mat_slots.append(mid)
    while len(mat_slots) < 4:
        mat_slots.append('0')

    return slots, mat_slots, primary


def build_catalog() -> dict:
    names_ko = json.loads(NAMES_KO_PATH.read_text(encoding='utf-8')) if NAMES_KO_PATH.is_file() else {}
    unit_rows = _load_rows('F_UNIT_MST.ndjson')
    ex_rows = _load_rows('F_NV_EX_CLASS_UP_MST.ndjson')
    eq_rows = _load_rows('F_EQUIP_ITEM_MST.ndjson')
    mat_rows = _load_rows('F_MATERIA_MST.ndjson')
    mlim_rows = _load_rows('F_MATERIA_LIMIT_MST.ndjson')
    ab_rows = _load_rows('F_ABILITY_MST.ndjson')
    vc_rows = _load_rows('F_VISION_CARD_MST.ndjson')
    beast_rows = _load_rows('F_BEAST_MST.ndjson')
    lb_rows = _load_rows('F_LIMITBURST_LV_MST.ndjson')

    unit_by_id = {r['3HriTp6B']: r for r in unit_rows}
    bs_by_base = {}
    for r in unit_rows:
        if str(r.get('I3SKJ4q0')) == '1' and r.get('JPW8Vs40'):
            bs_by_base[str(r['JPW8Vs40'])] = r

    # Index max LB level present per LB id
    lb_max_lv: dict[str, int] = {}
    for r in lb_rows:
        lid = str(r.get('PR2HIc71') or '')
        lv = _int(r.get('7wV3QZ80'))
        if lid and lv > lb_max_lv.get(lid, 0):
            lb_max_lv[lid] = lv

    # Index EX stats sum (EX 1..3) and EX Vision Card per JPW8Vs40 group
    ex_by_group: dict[str, dict[int, dict]] = collections.defaultdict(dict)
    for r in ex_rows:
        grp = str(r.get('JPW8Vs40') or '')
        lv = _int(r.get('f8vk4JrD'))
        if grp and lv in (1, 2, 3):
            ex_by_group[grp][lv] = r

    # Index Vision Cards
    vc_by_id = {str(r['5giCMUd2']): r for r in vc_rows}
    top_vc_by_primary: dict[str, tuple[str, int]] = {}
    usable_vcs = [v for v in vc_rows if str(v.get('A86KwrGh')) == '1' and not str(v['5giCMUd2']).startswith('9')
                  and _int(v.get('aU3o2D4t')) >= 1]
    for p, vc_col in PRIMARY_TO_VC_KEY.items():
        best_v = max(
            usable_vcs,
            key=lambda v: (
                _parse_stat_col(v.get(vc_col))[1],
                _parse_stat_col(v.get('em5hx4FX'))[1],
                _int(v.get('5giCMUd2')),
            ),
        )
        top_vc_by_primary[p] = (str(best_v['5giCMUd2']), max(1, _int(best_v.get('aU3o2D4t'), 1)))

    # Index best rarity-3 lv-60 Esper per primary stat
    espers_by_primary: dict[str, tuple[int, int, int]] = {}
    best_espers = {}
    for b in beast_rows:
        bid = _int(b.get('Iwfx42Wo'))
        if not bid:
            continue
        st = ps.beast_stats(bid, 3, 60)
        if st and any(st):
            best_espers[bid] = st
    for p, st_idx in PRIMARY_TO_STAT_IDX.items():
        best_bid = max(best_espers, key=lambda bid: (best_espers[bid][st_idx], best_espers[bid][0], bid))
        espers_by_primary[p] = (best_bid, 3, 60)

    # Index Equip pools (only unrestricted obtainable items for generic fallback)
    equip_by_id = {str(e['J1YX9kmM']): e for e in eq_rows}
    gear_pools_by_primary: dict[str, dict[tuple[str, str], list[dict]]] = {}
    unrestricted_eq = [
        e for e in eq_rows
        if str(e.get('A86KwrGh')) == '1' and str(e.get('t5Q4wZ7v') or '').strip() in ('', '0')
    ]
    for p in ('atk', 'def', 'mag', 'spr'):
        pools: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
        for e in unrestricted_eq:
            pools[(str(e.get('znGsI4f8')), str(e.get('8DZGF4Nn')))].append(e)
        for k, lst in pools.items():
            lst.sort(key=lambda it: _equip_score(it, p), reverse=True)
        gear_pools_by_primary[p] = pools

    # Index Materia pools (exclude F_MATERIA_LIMIT_MST, conditional 6p90IFnC, and crown g5bs7Y4j for fallback)
    materia_by_id = {str(m['H5jBL0Vf']): m for m in mat_rows}
    ab_by_id = {str(a['Ga5V42LZ']): a for a in ab_rows}
    mlim_ids = {
        pid.strip()
        for r in mlim_rows
        for pid in str(r.get('H5jBL0Vf') or '').split(',')
        if pid.strip()
    }
    materia_pools: dict[str, list[tuple[tuple[int, int, int], str]]] = {p: [] for p in ('atk', 'def', 'mag', 'spr')}
    for m in mat_rows:
        mid = str(m['H5jBL0Vf'])
        if str(m.get('A86KwrGh')) != '1' or mid in mlim_ids:
            continue
        if str(m.get('g5bs7Y4j') or '').strip() not in ('', '0'):
            continue
        ab_ids = [a.strip() for a in str(m.get('t42Xb3jV') or '').split(',') if a.strip()]
        if not ab_ids:
            continue
        stat_pct = [0, 0, 0, 0, 0, 0]
        cond = False
        for aid in ab_ids:
            ab = ab_by_id.get(aid) or {}
            if str(ab.get('6p90IFnC') or '').strip() not in ('', '0'):
                cond = True
                break
            for kq, hv in zip(str(ab.get('2kq0BpnD') or '').split('@'), str(ab.get('Ha9G5sCS') or '').split('@')):
                if kq == '1':
                    nums = [_int(x) for x in hv.split(',')]
                    for idx in range(min(len(nums), 6)):
                        stat_pct[idx] += nums[idx]
                elif kq == '89':
                    nums = [_int(x) for x in hv.split(',')]
                    for idx in range(min(len(nums), 4)):
                        stat_pct[idx] += nums[idx] // 20
        if cond:
            continue
        for p, ab_idx in PRIMARY_TO_AB_IDX.items():
            pv = stat_pct[ab_idx]
            if pv <= 0:
                continue
            hp_mp = stat_pct[4] + stat_pct[5] // 2
            score = (pv, hp_mp, _int(mid))
            materia_pools[p].append((score, mid))
    for p in materia_pools:
        materia_pools[p].sort(reverse=True)

    # Select exact 507 playable NV / NV+ units
    playable = [
        r for r in unit_rows
        if str(r.get('A86KwrGh')) == '1'
        and not str(r['3HriTp6B']).startswith('9')
        and str(r.get('I3SKJ4q0')) != '1'
    ]
    by_fam: dict[str, list[dict]] = collections.defaultdict(list)
    for r in playable:
        by_fam[str(r['woghJa61'])].append(r)

    nv_best = []
    for lst in by_fam.values():
        lst.sort(
            key=lambda x: (_int(x.get('5Mgpv8hJ')), _int(x.get('9fW0TePj')), _int(x.get('aU3o2D4t')), _int(x['3HriTp6B'])),
            reverse=True,
        )
        if _int(lst[0].get('5Mgpv8hJ')) >= 1:
            nv_best.append(lst[0])

    # Sort globally: NV+ first, then unit_id descending
    nv_best.sort(key=lambda r: (_int(r.get('5Mgpv8hJ')), _int(r['3HriTp6B'])), reverse=True)

    units_out = []
    for r in nv_best:
        uid = str(r['3HriTp6B'])
        max_lv = max(1, _int(r.get('aU3o2D4t'), 120))
        st_check = ps.unit_stats(uid, max_lv)
        if not any(st_check):
            raise RuntimeError(f'unit_stats returned all zeros for {uid} lv={max_lv}')

        # LB level clamped to F_LIMITBURST_LV_MST max for first LB id
        first_lb = str(r.get('PR2HIc71') or '').split(',')[0].strip()
        lb_cap = lb_max_lv.get(first_lb, 0)
        want_lb = _int(r.get('ENwn42DV'))
        if lb_cap > 0:
            lb_level = max(1, min(want_lb or lb_cap, lb_cap))
        elif ps.limit_burst(uid):
            lb_level = max(1, want_lb)
        else:
            lb_level = 0

        # Pots & Doors from col 2 & 3 of STAT_COLS
        pots = [_parse_stat_col(r.get(col))[2] for col in STAT_COLS]
        doors = [_parse_stat_col(r.get(col))[3] for col in STAT_COLS]

        # EX+3 stats & EX Vision Card from F_NV_EX_CLASS_UP_MST
        ex_group = str(r.get('JPW8Vs40') or r.get('woghJa61') or '0')
        ex_levels = ex_by_group.get(ex_group) or ex_by_group.get(str(r.get('woghJa61') or '0')) or {}
        if 3 not in ex_levels:
            raise RuntimeError(f'Missing EX+3 row in F_NV_EX_CLASS_UP_MST for {uid} (group={ex_group})')
        ex_stats = [0] * 6
        ex_vc_id = ''
        for lv in (1, 2, 3):
            er = ex_levels.get(lv) or {}
            parts = [_int(x) for x in str(er.get('3X2V5mxS') or '').split(',')[:6]]
            for i in range(min(len(parts), 6)):
                ex_stats[i] += parts[i]
            for kind, iid in _parse_reward_pairs(er.get('dX6cor8j') or ''):
                if kind == '27' and iid in vc_by_id and not iid.startswith('9'):
                    ex_vc_id = iid

        primary = _primary_stat(r)
        if ex_vc_id:
            vc_row = vc_by_id[ex_vc_id]
            vc_id, vc_lv = ex_vc_id, max(1, _int(vc_row.get('aU3o2D4t'), 1))
        else:
            vc_id, vc_lv = top_vc_by_primary[primary]

        esper_id, esper_rar, esper_lv = espers_by_primary[primary]

        # Normal form gear & materia
        norm_eq, norm_mat, _ = _select_gear_and_materia(
            r, str(r.get('C74EmZ1I') or ''), str(r.get('9mu4boy7') or ''),
            equip_by_id, gear_pools_by_primary[primary], materia_by_id, materia_pools,
        )

        # Brave Shift form gear & materia (when BS form exists)
        bs_row = bs_by_base.get(uid)
        shift_eq = None
        shift_mat = None
        if bs_row is not None:
            bs_prim = _primary_stat(bs_row)
            shift_eq, shift_mat, _ = _select_gear_and_materia(
                bs_row, str(bs_row.get('C74EmZ1I') or r.get('C74EmZ1I') or ''),
                str(bs_row.get('9mu4boy7') or r.get('9mu4boy7') or ''),
                equip_by_id, gear_pools_by_primary[bs_prim], materia_by_id, materia_pools,
            )

        entry = {
            'friend_id': uid,
            'master_id': uid,
            'display_name': names_ko.get(uid) or r.get('G4L0YIB2') or uid,
            'nv_type': _int(r.get('5Mgpv8hJ')),
            'categories': _pick_categories(r),
            'rank': 200,
            'emblem_id': 0,
            'level': max_lv,
            'lb_level': lb_level,
            'nv_ex_level': 3,
            'pots': pots,
            'doors': doors,
            'ex_stats': ex_stats,
            'equipment': norm_eq,
            'abilities': norm_mat,
            'vision_card': vc_id,
            'vision_card_lv': vc_lv,
            'esper': esper_id,
            'esper_rarity': esper_rar,
            'esper_level': esper_lv,
        }
        if bs_row is not None:
            entry['shift_unit_id'] = str(bs_row['3HriTp6B'])
            entry['shift_equipment'] = shift_eq
            entry['shift_abilities'] = shift_mat
        units_out.append(entry)

    cat_counts = collections.Counter(c for u in units_out for c in u['categories'])
    catalog = {
        'category_order': [{'id': cid, 'label': lbl, 'count': cat_counts[cid]} for cid, lbl in CATEGORIES],
        'units': units_out,
    }
    OUT_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'Wrote {OUT_PATH}: {len(units_out)} units '
          f'(NV+={sum(u["nv_type"] == 2 for u in units_out)}, NV={sum(u["nv_type"] == 1 for u in units_out)})')
    for row in catalog['category_order']:
        print(f"  {row['id']:10s} {row['label']:18s}: {row['count']}")
    return catalog


if __name__ == '__main__':
    build_catalog()
