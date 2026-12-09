from __future__ import annotations

import copy
import json
import os
import re
import sys

_installed = False
_warned: set[str] = set()
_jp_cache: dict[str, dict] = {}
_authored_cache: dict | None = None
_jp_break_cache: dict[str, dict] | None = None
_jp_ai_fixes_cache: dict[str, dict] | None = None
_gl_remap_cache: tuple[tuple[str, int | None, int | None], dict] | None = None
_gl_cow_meta_cache: tuple[tuple[str, int | None, int | None], dict] | None = None
_gl_battle_text_ko_cache: tuple[tuple[str, int | None, int | None], dict] | None = None
_gl_encounters_raw_cache: dict | None = None

_RAID_INCREASE_NORMALIZE_AREAS = frozenset({'6380', '6390', '6410', '6530'})
_RAID_INCREASE_IDS = frozenset({'36', '37', '38'})
_RAID_BASE_HP_THRESHOLD = 100_000_000
_RAID_NORMALIZED_BASE = {
    'fh31sk7B': '100',
    '9NBV1XCS': '100',
    'Pn5w9dfh': '5',
    '84FJM3PD': '100',
    'T8xMDAZ4': '5',
}

_COW_MIN_TO_TIER = {1: 1, 20: 2, 40: 3, 60: 4, 80: 5}
_COW_TIER_LEVELS = {1: 15, 2: 35, 3: 60, 4: 80, 5: 99}
_COW_LEVEL_CURVE = (
    (15, 15, 40, 150),
    (35, 60, 120, 350),
    (60, 200, 300, 550),
    (80, 500, 600, 750),
    (99, 1000, 1000, 1000),
)
_COW_BASE_HP_99 = {
    1: 815_124_072,
    3: 1_100_000_000,
    12: 1_000_000_000,
}
_COW_BASE_ATK_MAG_99 = {
    1: 1_598,
    2: 1_600,
    3: 1_700,
    5: 2_500,
}
_COW_MULTI_BODY_HP_PCT = 55

_DEFAULT_AREA_ORIG_TO_NEW = {
    '7100': '9530', '7101': '9531',
    '912': '9800', '967': '9801', '970': '9802', '975': '9803',
    '979': '9804', '981': '9805', '983': '9806', '985': '9807',
    '1004': '9808', '1007': '9809', '1104': '9810', '1108': '9811',
}
_DEFAULT_MISSION_ORIG_TO_NEW = {
    '2220105': '98000001', '9670101': '98000002', '9670102': '98000003',
    '9700101': '98000004', '9700102': '98000005', '9750101': '98000006',
    '9750102': '98000007', '9790101': '98000008', '9790102': '98000009',
    '9810101': '98000010', '9810102': '98000011', '9830101': '98000012',
    '9830102': '98000013', '9850101': '98000014', '9850102': '98000015',
    '10040101': '98000016', '11080101': '98000017',
    '71000101': '98000018', '71000102': '98000019', '71000103': '98000020',
    '71000104': '98000021', '71000105': '98000022',
}
_DEFAULT_AI_ORIG_TO_NEW = {
    '106': '2070000001',
    '109': '2070000002',
    '325141004': '2070000003',
    '508001000': '2070000004',
}

_BRACKET_RE = re.compile(r'\[([^\[\]]+)\]')
_KILLER_COLON_RE = re.compile(r'^(\d+):(\d+)$')
_KILLER_PAIR_OPS = frozenset({'92', '93', '153', '154'})
_MST_TOKEN_RE = re.compile(r'MST_[A-Z0-9_]+')
_MST_SKILL_NAME_RE = re.compile(r'^MST_MONSTER_SKILL_NAME_(\d+)$')

_HA9_DELIMITERS = (',', '@', '&', ':')
_HA9_DELIMITER_SAFE = str.maketrans({ch: '\u00b7' for ch in _HA9_DELIMITERS})


def _same_delimiter_counts(original: str, replaced: str) -> bool:
    return all(original.count(ch) == replaced.count(ch) for ch in _HA9_DELIMITERS)


def sanitize_ha9_text(text: str) -> str:
    if not isinstance(text, str) or not text:
        return text
    return text.translate(_HA9_DELIMITER_SAFE)

_MISSION_PHASE_DEFAULTS = {
    'i2ar9yXM': '1',
    '5LZN8C9I': '0',
    'T03qgLWA': '1',
    'J9gafF0t': '0',
    'V2mCH5UR': '',
    'juA0Z4m7': '',
    '1C7GDEv4': '',
    'Us0znif6': '0',
    'k6Y8ysMA': '0',
    'wTMK0x5p': '0:0:0:0',
}


def ensure_mission_phase_defaults(bundle):
    if not isinstance(bundle, dict):
        return bundle
    rows = bundle.get('an6TB4WS')
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict):
                for key, val in _MISSION_PHASE_DEFAULTS.items():
                    if key not in row or row[key] is None:
                        row[key] = val
    return bundle


def _extract_map(doc: dict, *keys: str) -> dict[str, str]:
    for key in keys:
        val = doc.get(key)
        if isinstance(val, dict):
            if 'orig_to_new' in val and isinstance(val['orig_to_new'], dict):
                return {str(k): str(v) for k, v in val['orig_to_new'].items()}
            if 'raw_to_served' in val and isinstance(val['raw_to_served'], dict):
                return {str(k): str(v) for k, v in val['raw_to_served'].items()}
            if all(not isinstance(v, (dict, list)) for v in val.values()):
                return {str(k): str(v) for k, v in val.items()}
    return {}


def _file_sig(path: str) -> tuple[str, int | None, int | None]:
    try:
        st = os.stat(path)
        return (path, st.st_mtime_ns, st.st_size)
    except OSError:
        return (path, None, None)


def _load_gl_remap() -> dict:
    global _gl_remap_cache
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gl_remap.json')
    sig = _file_sig(path)
    if _gl_remap_cache is not None and _gl_remap_cache[0] == sig:
        return _gl_remap_cache[1]

    raw: dict = {}
    if sig[1] is not None:
        try:
            with open(path, encoding='utf-8') as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                raw = loaded
        except (OSError, ValueError, TypeError):
            raw = {}

    area_o2n = _extract_map(raw, 'area_orig_to_new', 'area_raw_to_served', 'areas', 'area') or dict(_DEFAULT_AREA_ORIG_TO_NEW)
    dungeon_o2n = _extract_map(raw, 'dungeon_orig_to_new', 'dungeon_raw_to_served', 'dungeons', 'dungeon')
    mission_o2n = _extract_map(raw, 'mission_orig_to_new', 'mission_raw_to_served', 'missions', 'mission') or dict(_DEFAULT_MISSION_ORIG_TO_NEW)
    mission_n2o_raw = raw.get('mission_new_to_orig') or raw.get('mission_served_to_raw')
    if isinstance(mission_n2o_raw, dict) and mission_n2o_raw:
        mission_n2o = {str(k): str(v) for k, v in mission_n2o_raw.items()}
    else:
        mission_n2o = {v: k for k, v in mission_o2n.items()}
    for k, v in mission_o2n.items():
        mission_n2o.setdefault(v, k)

    ai_o2n = dict(_DEFAULT_AI_ORIG_TO_NEW)
    ai_o2n.update(_extract_map(raw, 'ai_orig_to_new', 'ai_remap', 'ai'))

    monster_o2n = _extract_map(raw, 'monster_orig_to_new', 'monsters', 'monster')
    part_o2n = _extract_map(raw, 'monster_part_orig_to_new', 'part_orig_to_new', 'monster_parts', 'parts')
    skill_set_o2n = _extract_map(raw, 'skill_set_orig_to_new', 'monster_skill_set_orig_to_new', 'skill_sets')
    skill_o2n = _extract_map(raw, 'skill_orig_to_new', 'monster_skill_orig_to_new', 'skills')
    ability_o2n = _extract_map(raw, 'ability_orig_to_new', 'abilities', 'ability')

    reward_by_kind = {
        10: _extract_map(raw, 'unit_orig_to_new', 'units', 'unit'),
        20: _extract_map(raw, 'item_orig_to_new', 'items', 'item'),
        21: _extract_map(raw, 'equip_orig_to_new', 'equip_item_orig_to_new', 'equips', 'equip'),
        22: _extract_map(raw, 'materia_orig_to_new', 'materias', 'materia'),
        23: _extract_map(raw, 'important_orig_to_new', 'important_item_orig_to_new', 'important_items'),
        26: _extract_map(raw, 'emblem_orig_to_new', 'emblems', 'emblem'),
        27: _extract_map(raw, 'vc_orig_to_new', 'vision_card_orig_to_new', 'vision_cards', 'vc'),
        60: _extract_map(raw, 'recipe_orig_to_new', 'recipes', 'recipe'),
    }

    ported_gl_missions = frozenset(
        str(x) for x in (raw.get('ported_gl_missions') or raw.get('gl_missions') or ())
        if str(x)
    )

    parsed = {
        'area_orig_to_new': area_o2n,
        'area_new_to_orig': {v: k for k, v in area_o2n.items()},
        'dungeon_orig_to_new': dungeon_o2n,
        'mission_orig_to_new': mission_o2n,
        'mission_new_to_orig': mission_n2o,
        'ai_orig_to_new': ai_o2n,
        'monster_orig_to_new': monster_o2n,
        'monster_part_orig_to_new': part_o2n,
        'skill_set_orig_to_new': skill_set_o2n,
        'skill_orig_to_new': skill_o2n,
        'ability_orig_to_new': ability_o2n,
        'reward_by_kind': reward_by_kind,
        'ported_gl_missions': ported_gl_missions,
    }
    _gl_remap_cache = (sig, parsed)
    return parsed


def _load_cow_meta() -> dict:
    global _gl_cow_meta_cache
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gl_cow_rewards.json')
    sig = _file_sig(path)
    if _gl_cow_meta_cache is not None and _gl_cow_meta_cache[0] == sig:
        return _gl_cow_meta_cache[1]
    meta: dict = {}
    if sig[1] is not None:
        try:
            with open(path, encoding='utf-8') as fh:
                doc = json.load(fh)
            if isinstance(doc, dict) and isinstance(doc.get('mission_to_cow'), dict):
                area_to_season: dict[str, int] = {}
                seasons = doc.get('seasons')
                if isinstance(seasons, dict):
                    for sa, s_obj in seasons.items():
                        if isinstance(s_obj, dict) and s_obj.get('cow_season') is not None:
                            try:
                                sn = int(s_obj['cow_season'])
                            except (TypeError, ValueError):
                                continue
                            area_to_season[str(sa)] = sn
                            raw_sa = str(s_obj.get('raw_area_id') or '')
                            if raw_sa:
                                area_to_season.setdefault(raw_sa, sn)
                enriched: dict = {}
                for mid_k, info_v in doc['mission_to_cow'].items():
                    if isinstance(info_v, dict):
                        row = dict(info_v)
                        if row.get('cow_season') is None:
                            sa = str(row.get('served_area_id') or '')
                            ra = str(row.get('raw_area_id') or '')
                            sn = area_to_season.get(sa) or area_to_season.get(ra)
                            if sn is not None:
                                row['cow_season'] = sn
                        enriched[str(mid_k)] = row
                meta = enriched
        except (OSError, ValueError, TypeError):
            meta = {}
    _gl_cow_meta_cache = (sig, meta)
    return meta


def _load_gl_battle_text_ko() -> dict:
    global _gl_battle_text_ko_cache
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gl_battle_text_ko.json')
    sig = _file_sig(path)
    if _gl_battle_text_ko_cache is not None and _gl_battle_text_ko_cache[0] == sig:
        return _gl_battle_text_ko_cache[1]
    empty = {
        'monsters_by_id': {},
        'monsters_by_name': {},
        'skills_by_id': {},
        'skills_by_name': {},
        'param_tokens': {},
    }
    parsed = empty
    if sig[1] is not None:
        try:
            with open(path, encoding='utf-8') as fh:
                doc = json.load(fh)
            if isinstance(doc, dict):
                parsed = {
                    k: (doc.get(k) if isinstance(doc.get(k), dict) else {})
                    for k in empty
                }
        except (OSError, ValueError, TypeError):
            parsed = empty
    _gl_battle_text_ko_cache = (sig, parsed)
    return parsed


def localize_gl_battle_bundle(
    bundle: dict,
    *,
    orig_part_mon_ids: dict[int, str] | None = None,
    orig_skill_ids: dict[int, str] | None = None,
) -> dict:
    if not isinstance(bundle, dict):
        return bundle
    text_ko = _load_gl_battle_text_ko()
    mon_by_id = text_ko['monsters_by_id']
    mon_by_name = text_ko['monsters_by_name']
    sk_by_id = text_ko['skills_by_id']
    sk_by_name = text_ko['skills_by_name']
    param_tokens = text_ko['param_tokens']
    if not (mon_by_id or mon_by_name or sk_by_id or sk_by_name or param_tokens):
        return bundle

    def _replace_mst_tokens(val: str, *, ha9: bool = False) -> str:
        if 'MST_' not in val:
            return val

        def _safe(text: str) -> str:
            return sanitize_ha9_text(text) if ha9 else text

        def _repl(match):
            tok = match.group(0)
            hit = param_tokens.get(tok)
            if hit:
                return _safe(hit)
            m_sk = _MST_SKILL_NAME_RE.match(tok)
            if m_sk:
                sk_hit = sk_by_id.get(m_sk.group(1))
                if sk_hit:
                    return _safe(sk_hit)
            return tok

        out = _MST_TOKEN_RE.sub(_repl, val)
        if ha9 and not _same_delimiter_counts(val, out):
            return val
        return out

    for grp in ('wbet57nF', 'bV34YIJQ'):
        rows = bundle.get(grp)
        if not isinstance(rows, list):
            continue
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            raw_name = row.get('G4L0YIB2')
            if not isinstance(raw_name, str) or not raw_name:
                continue
            orig_id = orig_part_mon_ids.get(idx) if (grp == 'bV34YIJQ' and orig_part_mon_ids) else None
            cur_id = str(row.get('xqartN26') or '')
            ko = (
                (mon_by_id.get(orig_id) if orig_id else None)
                or (mon_by_id.get(cur_id) if cur_id else None)
                or mon_by_name.get(raw_name)
            )
            if ko:
                row['G4L0YIB2'] = ko
            elif 'MST_' in raw_name:
                row['G4L0YIB2'] = _replace_mst_tokens(raw_name)

    sk_rows = bundle.get('Wp39QX52')
    if isinstance(sk_rows, list):
        for idx, sk in enumerate(sk_rows):
            if not isinstance(sk, dict):
                continue
            orig_sid = orig_skill_ids.get(idx) if orig_skill_ids else None
            cur_sid = str(sk.get('6E5u1xrs') or '')
            raw_name = sk.get('G4L0YIB2')
            if isinstance(raw_name, str) and raw_name:
                ko = (
                    (sk_by_id.get(orig_sid) if orig_sid else None)
                    or (sk_by_id.get(cur_sid) if cur_sid else None)
                    or sk_by_name.get(raw_name)
                )
                if ko:
                    sk['G4L0YIB2'] = ko
                elif 'MST_' in raw_name:
                    sk['G4L0YIB2'] = _replace_mst_tokens(raw_name)
            ha9 = sk.get('Ha9G5sCS')
            if isinstance(ha9, str) and 'MST_' in ha9:
                sk['Ha9G5sCS'] = _replace_mst_tokens(ha9, ha9=True)

    return bundle


def cow_progressive_bg_id(raw_area_id: str, tier: int) -> str:
    t = max(1, min(5, int(tier)))
    return str(1000059 + t) if str(raw_area_id) == '9500' else str(1000051 + t)


def _cow_mission_info(
    new_mid: str | None = None,
    orig_mid: str | None = None,
    remap: dict | None = None,
) -> dict | None:
    cow_meta = _load_cow_meta()
    if not cow_meta:
        return None
    for cand in (new_mid, orig_mid):
        if cand is not None:
            info = cow_meta.get(str(cand))
            if isinstance(info, dict):
                return info
    if orig_mid is not None:
        rm = _load_gl_remap() if remap is None else remap
        mapped = (rm.get('mission_orig_to_new') or {}).get(str(orig_mid))
        if mapped:
            info = cow_meta.get(str(mapped))
            if isinstance(info, dict):
                return info
    return None


def normalize_ha9g5scs(val):
    if isinstance(val, list):
        parts = []
        for elem in val:
            if isinstance(elem, list):
                parts.append(normalize_ha9g5scs(elem))
            else:
                parts.append(str(elem).strip().strip("'\""))
        return '&'.join(parts)
    if not isinstance(val, str) or '[' not in val:
        return val

    def _repl(match):
        items = [tok.strip().strip("'\"") for tok in match.group(1).split(',')]
        return '&'.join(items)

    out = val
    for _ in range(4):
        nxt = _BRACKET_RE.sub(_repl, out)
        if nxt == out:
            break
        out = nxt
    return out


def align_ha9g5scs_to_ops(ha9_val, ops_val):
    norm = normalize_ha9g5scs(ha9_val)
    if norm is None:
        norm = ''
    elif not isinstance(norm, str):
        norm = str(norm)

    ops_s = '' if ops_val is None else str(ops_val).strip()
    if not ops_s:
        return norm
    ops_list = [tok.strip() for tok in ops_s.split('@')]
    par_list = norm.split('@') if norm != '' else []
    changed = False

    if len(par_list) < len(ops_list):
        par_list.extend(['0'] * (len(ops_list) - len(par_list)))
        changed = True

    for idx, op in enumerate(ops_list):
        seg = par_list[idx]
        if seg == '':
            par_list[idx] = '0'
            changed = True
            continue
        if op in _KILLER_PAIR_OPS and ':' in seg:
            fields = seg.split(',')
            slot_limit = 8 if op in ('92', '93') else 6
            seg_changed = False
            for fi in range(min(slot_limit, len(fields))):
                m = _KILLER_COLON_RE.match(fields[fi].strip())
                if m:
                    fields[fi] = f'{m.group(1)}&{m.group(2)}'
                    seg_changed = True
            if seg_changed:
                par_list[idx] = ','.join(fields)
                changed = True

    return '@'.join(par_list) if changed else norm


def _rewrite_reward_csv(raw_csv, reward_by_kind: dict[int, dict[str, str]]):
    if not isinstance(raw_csv, str) or not raw_csv.strip():
        return raw_csv
    if not any(reward_by_kind.values()):
        return raw_csv
    changed = False
    out_parts = []
    for entry in raw_csv.split(','):
        tok = entry.strip()
        if not tok:
            continue
        fields = tok.split(':')
        if len(fields) >= 2 and fields[0].isdigit():
            k = int(fields[0])
            kmap = reward_by_kind.get(k)
            if kmap and fields[1] in kmap:
                fields[1] = kmap[fields[1]]
                tok = ':'.join(fields)
                changed = True
        out_parts.append(tok)
    return ','.join(out_parts) if changed else raw_csv


def rewrite_gl_bundle(bundle: dict, new_mid: str, remap: dict | None = None) -> dict:
    if not isinstance(bundle, dict):
        return bundle
    rm = _load_gl_remap() if remap is None else remap
    mid_s = str(new_mid)
    out = copy.deepcopy(bundle)

    for arr_key in ('an6TB4WS', 'y35YvQjZ', '1IfDqR4n'):
        rows = out.get(arr_key)
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    row['qo3PECw6'] = mid_s
    ensure_mission_phase_defaults(out)

    cow_info = _cow_mission_info(new_mid=mid_s, remap=rm)
    if isinstance(cow_info, dict):
        cow_bg = str(cow_info.get('battle_bg_id') or '').strip()
        if not cow_bg and cow_info.get('raw_area_id') and cow_info.get('tier') is not None:
            try:
                cow_bg = cow_progressive_bg_id(str(cow_info['raw_area_id']), int(cow_info['tier']))
            except (TypeError, ValueError):
                cow_bg = ''
        if cow_bg:
            for arr_key in ('an6TB4WS', '1IfDqR4n'):
                rows = out.get(arr_key)
                if isinstance(rows, list):
                    for row in rows:
                        if isinstance(row, dict):
                            row['DYTx1Is3'] = cow_bg

    area_map = rm.get('area_orig_to_new') or {}
    dungeon_map = rm.get('dungeon_orig_to_new') or {}
    reward_by_kind = rm.get('reward_by_kind') or {}

    if isinstance(out.get('1IfDqR4n'), list):
        for row in out['1IfDqR4n']:
            if not isinstance(row, dict):
                continue
            aid = str(row.get('uv60hgDW') or '')
            if aid in area_map:
                row['uv60hgDW'] = area_map[aid]
            did = str(row.get('U9iHsau3') or '')
            if did in dungeon_map:
                row['U9iHsau3'] = dungeon_map[did]
            if str(row.get('gQR24kST') or '') == '50':
                row['gQR24kST'] = '0'
            if str(row.get('CQN15Hgr') or '') == '50':
                row['CQN15Hgr'] = '0'
            for col in ('1x4bG2J8', 'dX6cor8j'):
                if col in row:
                    row[col] = _rewrite_reward_csv(row[col], reward_by_kind)

    if isinstance(out.get('y35YvQjZ'), list):
        for row in out['y35YvQjZ']:
            if isinstance(row, dict) and '9BetM2Ds' in row:
                row['9BetM2Ds'] = _rewrite_reward_csv(row['9BetM2Ds'], reward_by_kind)

    ai_map = rm.get('ai_orig_to_new') or {}
    mon_map = rm.get('monster_orig_to_new') or {}
    part_map = rm.get('monster_part_orig_to_new') or {}
    ss_map = rm.get('skill_set_orig_to_new') or {}
    orig_part_mon_ids: dict[int, str] = {}
    if isinstance(out.get('bV34YIJQ'), list):
        for idx, part in enumerate(out['bV34YIJQ']):
            if not isinstance(part, dict):
                continue
            ai = str(part.get('8a6gAwN9') or '')
            if ai in ai_map:
                part['8a6gAwN9'] = ai_map[ai]
            mid_mon = str(part.get('xqartN26') or '')
            if mid_mon:
                orig_part_mon_ids[idx] = mid_mon
            if mid_mon in mon_map:
                part['xqartN26'] = mon_map[mid_mon]
            pid_mon = str(part.get('6Yc4RkdM') or '')
            if pid_mon in part_map:
                part['6Yc4RkdM'] = part_map[pid_mon]
            ssid = str(part.get('A5x02C6a') or '')
            if ssid in ss_map:
                part['A5x02C6a'] = ss_map[ssid]

    if mon_map and isinstance(out.get('Bi6hVv34'), list):
        for spawn in out['Bi6hVv34']:
            if isinstance(spawn, dict):
                mid_mon = str(spawn.get('xqartN26') or '')
                if mid_mon in mon_map:
                    spawn['xqartN26'] = mon_map[mid_mon]

    sk_map = rm.get('skill_orig_to_new') or {}
    ab_map = rm.get('ability_orig_to_new') or {}
    orig_skill_ids: dict[int, str] = {}
    if isinstance(out.get('Wp39QX52'), list):
        for idx, sk in enumerate(out['Wp39QX52']):
            if not isinstance(sk, dict):
                continue
            sid = str(sk.get('6E5u1xrs') or '')
            if sid:
                orig_skill_ids[idx] = sid
            if sid in sk_map:
                sk['6E5u1xrs'] = sk_map[sid]
            elif sid in ab_map:
                sk['6E5u1xrs'] = ab_map[sid]
            if 'Ha9G5sCS' in sk or '2kq0BpnD' in sk:
                sk['Ha9G5sCS'] = align_ha9g5scs_to_ops(sk.get('Ha9G5sCS', ''), sk.get('2kq0BpnD', ''))

    localize_gl_battle_bundle(
        out,
        orig_part_mon_ids=orig_part_mon_ids,
        orig_skill_ids=orig_skill_ids,
    )

    return out


def resolve_cow_target_level(clash_scale: dict | None, orig_mid: str | None = None,
                             new_mid: str | None = None) -> int | None:
    tier = None
    if isinstance(clash_scale, dict) and clash_scale.get('minimum') is not None:
        try:
            tier = _COW_MIN_TO_TIER.get(int(clash_scale['minimum']))
        except (TypeError, ValueError):
            tier = None
    if tier is None:
        info = _cow_mission_info(new_mid=new_mid, orig_mid=orig_mid)
        if isinstance(info, dict) and info.get('tier') is not None:
            try:
                tier = int(info['tier'])
            except (TypeError, ValueError):
                tier = None
    if tier is None:
        return None

    try:
        from ffbe_state import State
        player = getattr(State, 'player', None)
        active = ((getattr(player, 'data', None) or {}).get('exvius_tfa') or {}).get('active') or {}
        if isinstance(active, dict) and active.get('boss_level') is not None:
            return max(1, min(99, int(active['boss_level'])))
    except Exception:  # noqa: BLE001
        pass

    return _COW_TIER_LEVELS.get(tier, 99)


def _cow_season_from_area(area_id: str | None) -> int | None:
    if not area_id:
        return None
    s = str(area_id).strip()
    if s in ('7100', '9530'):
        return 1
    if s in ('7101', '9531'):
        return 2
    if not s.isdigit():
        return None
    aid = int(s)
    if 7102 <= aid <= 7104:
        return aid - 7100 + 1
    if 9500 <= aid <= 9529:
        return aid - 9500 + 6
    return None


def _resolve_cow_season(
    cow_info: dict | None,
    bundle: dict,
    orig_mid: str | None = None,
    new_mid: str | None = None,
) -> int | None:
    if isinstance(cow_info, dict):
        if cow_info.get('cow_season') is not None:
            try:
                sn = int(cow_info['cow_season'])
                if 1 <= sn <= 35:
                    return sn
            except (TypeError, ValueError):
                pass
        for key in ('raw_area_id', 'served_area_id'):
            sn = _cow_season_from_area(cow_info.get(key))
            if sn is not None:
                return sn
    m_rows = bundle.get('1IfDqR4n')
    if isinstance(m_rows, list):
        for row in m_rows:
            if isinstance(row, dict):
                sn = _cow_season_from_area(row.get('uv60hgDW'))
                if sn is not None:
                    return sn
    for cand in (orig_mid, new_mid):
        if cand is not None:
            cs = str(cand).strip()
            if len(cs) == 8 and cs.isdigit():
                sn = _cow_season_from_area(cs[:4])
                if sn is not None:
                    return sn
    return None


def _cow_lv99_targets(season: int | None) -> tuple[int, int, int]:
    s = 1 if season is None else int(season)
    base_hp = _COW_BASE_HP_99.get(s, 800_000_000)
    if s <= 11:
        hp_num, hp_den = 3250, 1000
        def_spr_99 = 350_000
    elif s == 12:
        hp_num, hp_den = 5100, 1000
        def_spr_99 = 500_000
    elif s == 24:
        hp_num, hp_den = 6500, 1000
        def_spr_99 = 750_000
    elif s <= 26:
        hp_num, hp_den = 4225, 1000
        def_spr_99 = 500_000
    else:
        hp_num, hp_den = 6625, 1000
        def_spr_99 = 750_000
    hp_99 = base_hp * hp_num // hp_den
    atk_mag_99 = _COW_BASE_ATK_MAG_99.get(s, 2_000)
    return hp_99, def_spr_99, atk_mag_99


def _cow_tier_permille(level: int) -> tuple[int, int, int]:
    lv = max(1, min(99, int(level)))
    first_lv, first_hp, first_def, first_atk = _COW_LEVEL_CURVE[0]
    if lv < first_lv:
        return (
            max(1, first_hp * lv // first_lv),
            max(1, first_def * lv // first_lv),
            max(1, first_atk * lv // first_lv),
        )
    for idx, (cur_lv, cur_hp, cur_def, cur_atk) in enumerate(_COW_LEVEL_CURVE):
        if lv == cur_lv:
            return cur_hp, cur_def, cur_atk
        if lv < cur_lv:
            prev_lv, prev_hp, prev_def, prev_atk = _COW_LEVEL_CURVE[idx - 1]
            span = cur_lv - prev_lv
            delta = lv - prev_lv
            return (
                prev_hp + (cur_hp - prev_hp) * delta // span,
                prev_def + (cur_def - prev_def) * delta // span,
                prev_atk + (cur_atk - prev_atk) * delta // span,
            )
    return 1000, 1000, 1000


def _scale_paired_target(target: int, raw_a: int, raw_b: int) -> tuple[int, int]:
    if raw_a > 0 and raw_b > 0 and raw_a != raw_b:
        total = raw_a + raw_b
        return (
            max(1, (target * 2 * raw_a + total // 2) // total),
            max(1, (target * 2 * raw_b + total // 2) // total),
        )
    return target, target


def _safe_int(val, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _ensure_cow_boss_immunities(row: dict) -> None:
    raw_rcq = str(row.get('Rcqa1Zt7') or '').strip()
    rcq_tokens = [tok.strip() for tok in raw_rcq.split(',')] if raw_rcq else []
    vals = [_safe_int(tok, 0) for tok in rcq_tokens]
    if len(vals) < 7:
        vals.extend([0] * (7 - len(vals)))
    for idx in (4, 5, 6):
        if vals[idx] < 100:
            vals[idx] = 100
    row['Rcqa1Zt7'] = ','.join(str(v) for v in vals)

    raw_zpu = str(row.get('zPu2iUK8') or '').strip()
    existing = [tok.strip() for tok in raw_zpu.split(',') if tok.strip()] if raw_zpu else []
    merged = list(dict.fromkeys(['1', '2', *existing]))
    row['zPu2iUK8'] = ','.join(merged)


def apply_cow_tier_scaling(bundle: dict, clash_scale: dict | None,
                           orig_mid: str | None = None, new_mid: str | None = None) -> dict:
    if not isinstance(bundle, dict) or not isinstance(bundle.get('bV34YIJQ'), list):
        return bundle
    level = resolve_cow_target_level(clash_scale, orig_mid=orig_mid, new_mid=new_mid)
    if level is None:
        return bundle
    out = copy.deepcopy(bundle)
    cow_info = _cow_mission_info(new_mid=new_mid, orig_mid=orig_mid)
    season = _resolve_cow_season(cow_info, out, orig_mid=orig_mid, new_mid=new_mid)
    target_hp_99, target_def_spr_99, target_atk_mag_99 = _cow_lv99_targets(season)
    hp_pm, def_spr_pm, atk_mag_pm = _cow_tier_permille(level)

    parts = out['bV34YIJQ']
    raw_hps = [
        _safe_int(row.get('fh31sk7B')) if isinstance(row, dict) else 0
        for row in parts
    ]
    max_raw_hp = max((h for h in raw_hps if h > 0), default=0)
    major_bodies = sum(1 for h in raw_hps if max_raw_hp > 0 and h * 2 >= max_raw_hp)

    for row, raw_hp in zip(parts, raw_hps):
        if not isinstance(row, dict):
            continue
        if raw_hp > 0:
            if major_bodies > 1 and raw_hp * 2 >= max_raw_hp:
                part_hp_99 = target_hp_99 * _COW_MULTI_BODY_HP_PCT * raw_hp // (100 * max_raw_hp)
            elif max_raw_hp > 0 and raw_hp != max_raw_hp:
                part_hp_99 = max(1, target_hp_99 * raw_hp // max_raw_hp)
            else:
                part_hp_99 = target_hp_99
            row['fh31sk7B'] = str(max(1, part_hp_99 * hp_pm // 1000))

        raw_def = _safe_int(row.get('Pn5w9dfh'))
        raw_spr = _safe_int(row.get('T8xMDAZ4'))
        def_99, spr_99 = _scale_paired_target(target_def_spr_99, raw_def, raw_spr)
        if 'Pn5w9dfh' in row and raw_def > 0:
            row['Pn5w9dfh'] = str(max(1, def_99 * def_spr_pm // 1000))
        if 'T8xMDAZ4' in row and raw_spr > 0:
            row['T8xMDAZ4'] = str(max(1, spr_99 * def_spr_pm // 1000))

        raw_atk = _safe_int(row.get('9NBV1XCS'))
        raw_mag = _safe_int(row.get('84FJM3PD'))
        atk_99, mag_99 = _scale_paired_target(target_atk_mag_99, raw_atk, raw_mag)
        if '9NBV1XCS' in row and raw_atk > 0:
            row['9NBV1XCS'] = str(max(1, atk_99 * atk_mag_pm // 1000))
        if '84FJM3PD' in row and raw_mag > 0:
            row['84FJM3PD'] = str(max(1, mag_99 * atk_mag_pm // 1000))

        raw_mp = _safe_int(row.get('PC97pWQj'))
        if 'PC97pWQj' in row and raw_mp > 0:
            row['PC97pWQj'] = str(max(1, raw_mp * atk_mag_pm // 1000))

        row['7wV3QZ80'] = str(level)
        _ensure_cow_boss_immunities(row)

    if isinstance(cow_info, dict) and isinstance(out.get('wbet57nF'), list):
        f1 = str(cow_info.get('form1_sprite') or '').strip()
        f2 = str(cow_info.get('form2_sprite') or '').strip()
        if f1 and f2:
            target_sprite = f2 if level >= 51 else f1
            for mon in out['wbet57nF']:
                if isinstance(mon, dict):
                    mon['V9j8wJcC'] = target_sprite
    return out


def _raw_event_encounter_entry(bc, mid: str) -> dict | None:
    global _gl_encounters_raw_cache
    enc = getattr(bc, '_EVENT_ENCOUNTERS', None)
    if enc is None:
        if _gl_encounters_raw_cache is None:
            here = getattr(bc, 'HERE', None) or os.path.dirname(os.path.abspath(bc.__file__))
            path = os.path.join(here, 'event_encounters.json')
            try:
                with open(path, encoding='utf-8') as fh:
                    _gl_encounters_raw_cache = json.load(fh).get('missions') or {}
            except (OSError, ValueError, TypeError):
                _gl_encounters_raw_cache = {}
        enc = _gl_encounters_raw_cache
    return enc.get(str(mid)) if isinstance(enc, dict) else None


def _is_ported_gl_mission(mid: str, remap: dict) -> bool:
    mid_s = str(mid)
    if mid_s in (remap.get('mission_new_to_orig') or {}):
        return True
    if mid_s in (remap.get('ported_gl_missions') or ()):
        return True
    if mid_s in _load_cow_meta():
        return True
    try:
        from player_state import mission_row
        row = mission_row(mid_s)
    except Exception:  # noqa: BLE001
        row = None
    if isinstance(row, dict):
        try:
            import jp_event_archive as jea
            aid = str(row.get('uv60hgDW') or '')
            did = str(row.get('U9iHsau3') or '')
            if aid and aid in jea.gl_area_ids():
                return True
            if did and did in jea.shared_gl_dungeons():
                return True
        except Exception:  # noqa: BLE001
            pass
    return False


def _jp_break_parts() -> dict[str, dict]:
    global _jp_break_cache
    if _jp_break_cache is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_break_status.json')
        try:
            if os.path.isfile(path):
                with open(path, encoding='utf-8') as fh:
                    raw = json.load(fh)
                parts = raw.get('parts') if isinstance(raw, dict) else {}
                _jp_break_cache = parts if isinstance(parts, dict) else {}
            else:
                _jp_break_cache = {}
        except (OSError, ValueError, TypeError, AttributeError):
            _jp_break_cache = {}
    return _jp_break_cache


def _jp_part_ai_fixes() -> dict[str, dict]:
    global _jp_ai_fixes_cache
    if _jp_ai_fixes_cache is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_part_ai_fixes.json')
        try:
            if os.path.isfile(path):
                with open(path, encoding='utf-8') as fh:
                    raw = json.load(fh)
                parts = raw.get('parts') if isinstance(raw, dict) else {}
                _jp_ai_fixes_cache = parts if isinstance(parts, dict) else {}
            else:
                _jp_ai_fixes_cache = {}
        except (OSError, ValueError, TypeError, AttributeError):
            _jp_ai_fixes_cache = {}
    return _jp_ai_fixes_cache


def _apply_part_ai_fixes(bundle):
    if not isinstance(bundle, dict) or not isinstance(bundle.get('bV34YIJQ'), list):
        return bundle
    fixes = _jp_part_ai_fixes()
    if not fixes:
        return bundle
    new_parts = []
    changed = False
    for row in bundle['bV34YIJQ']:
        if isinstance(row, dict):
            fix = fixes.get(str(row.get('xqartN26') or ''))
            if fix is not None:
                updated = dict(row)
                updated['8a6gAwN9'] = fix['8a6gAwN9']
                updated['4Y2DGP7m'] = fix['4Y2DGP7m']
                new_parts.append(updated)
                changed = True
                continue
        new_parts.append(row)
    if changed:
        bundle['bV34YIJQ'] = new_parts
    return bundle


def _normalize_raid_increase_stats(bundle, mission):
    if not isinstance(bundle, dict) or not isinstance(bundle.get('bV34YIJQ'), list):
        return bundle
    from player_state import mission_row
    row = mission_row(str(mission))
    if not isinstance(row, dict):
        return bundle
    area = str(row.get('uv60hgDW') or '')
    inc = str(row.get('9Ahc8Vqn') or '')
    if (
        area not in _RAID_INCREASE_NORMALIZE_AREAS
        or str(row.get('Esxe71j3') or '') != '21'
        or inc not in _RAID_INCREASE_IDS
    ):
        return bundle
    new_parts = []
    changed = False
    for part in bundle['bV34YIJQ']:
        if isinstance(part, dict):
            try:
                hp = int(part.get('fh31sk7B') or 0)
            except (TypeError, ValueError):
                hp = 0
            if hp >= _RAID_BASE_HP_THRESHOLD:
                updated = dict(part)
                updated.update(_RAID_NORMALIZED_BASE)
                new_parts.append(updated)
                changed = True
                continue
        new_parts.append(part)
    if changed:
        bundle['bV34YIJQ'] = new_parts
        _note(f'battle: normalized raid base stats for {mission} (area={area}, inc={inc})')
    return bundle


def _load_authored(authored, default_path):
    global _authored_cache
    if authored is not None:
        return authored
    if _authored_cache is None:
        with open(default_path, encoding='utf-8') as fh:
            _authored_cache = {k: v for k, v in json.load(fh).items() if not k.startswith('_')}
    return _authored_cache


def _wave_count(mission):
    cs = sys.modules.get('capture_server')
    fn = getattr(cs, 'mission_wave_count', None) if cs is not None else None
    if fn is not None:
        return fn(mission)
    import player_state as ps
    row = ps.mission_row(mission)
    if row is not None and str(row.get('gQR24kST')) in ('3', '5'):
        return 0
    return ps.mission_wave_count(mission)


def _passes(spec, mission):
    if not isinstance(spec, dict):
        return False
    mid = str(mission)
    rows = spec.get('an6TB4WS') or spec.get('1IfDqR4n')
    if not isinstance(rows, list) or not rows:
        return False
    if any(not isinstance(row, dict) or str(row.get('qo3PECw6')) != mid for row in rows):
        return False
    expected = _wave_count(mid)
    combat = sum(str(row.get('gou39JeI')) == '2' for row in rows)
    if expected == 0 and combat > 0:
        return False
    if spec.get('an6TB4WS') and expected is not None and combat < expected:
        return False
    return True


def _jp_derived(mission, authored):
    import battle_content as bc
    from player_state import mission_row
    mid = str(mission)
    bundle = bc.derive_mission(int(mid), bc._default_index_source())
    bundle = bc.wire_bundle(bundle, authored)
    if bc.event_binding(mid):
        row = mission_row(mid)
        if row:
            bundle['1IfDqR4n'] = [copy.deepcopy(row)]
    return ensure_mission_phase_defaults(_normalize_raid_increase_stats(_apply_part_ai_fixes(bundle), mid))


def _assemble_gl_bundle(bc, inner_assemble, mid: str, lookup_mid: str, authored: dict,
                        remap: dict, args, kwargs):
    origin = kwargs.get('origin')

    for cand in dict.fromkeys((lookup_mid, mid)):
        key = f'{bc.BATTLE_BUNDLE_REPLY_ID}@{cand}'
        if key in authored:
            cand_bundle = copy.deepcopy(authored[key])
            cand_bundle = apply_cow_tier_scaling(cand_bundle, None, orig_mid=lookup_mid, new_mid=mid)
            cand_bundle = rewrite_gl_bundle(cand_bundle, mid, remap)
            if _passes(cand_bundle, mid):
                if origin is not None:
                    origin['where'] = 'authored'
                return cand_bundle

    entry = _raw_event_encounter_entry(bc, lookup_mid)
    if entry is not None and isinstance(entry.get('bundle'), dict):
        cand_bundle = copy.deepcopy(entry['bundle'])
        if entry.get('clash_scale') or _cow_mission_info(new_mid=mid, orig_mid=lookup_mid, remap=remap):
            cand_bundle = apply_cow_tier_scaling(cand_bundle, entry.get('clash_scale'),
                                                 orig_mid=lookup_mid, new_mid=mid)
        cand_bundle = bc.wire_bundle(cand_bundle, authored)
        cand_bundle = rewrite_gl_bundle(cand_bundle, mid, remap)
        if _passes(cand_bundle, mid):
            if origin is not None:
                origin['where'] = 'global-reconstruction'
                origin.pop('path', None)
            return cand_bundle

    try:
        raw_bundle = inner_assemble(lookup_mid, *args, **kwargs)
    except (SystemExit, Exception) as exc:
        _note('battle: GL bundle unavailable for %s (orig=%s, %r)' % (mid, lookup_mid, exc))
        return None
    if raw_bundle is None:
        return None
    cand_bundle = apply_cow_tier_scaling(raw_bundle, None, orig_mid=lookup_mid, new_mid=mid)
    cand_bundle = rewrite_gl_bundle(cand_bundle, mid, remap)
    if _passes(cand_bundle, mid):
        return _normalize_raid_increase_stats(_apply_part_ai_fixes(cand_bundle), mid)
    _note('battle: GL bundle failed _passes for %s (orig=%s)' % (mid, lookup_mid))
    return None


def install(server=None):
    global _installed
    if _installed:
        return
    import battle_content as bc

    inner_assemble = bc.assemble
    inner_field = bc.field_mission_bundle

    def assemble(mission, *args, **kwargs):
        mid = str(mission)
        origin = kwargs.get('origin')
        authored = _load_authored(kwargs.get('authored'), bc.DEFAULT_RESPONSES)
        mode = kwargs.get('mode') or bc.derive_mode()
        remap = _load_gl_remap()
        orig_mid = remap['mission_new_to_orig'].get(mid)

        if kwargs.get('source') is None and mode != 'off' and _is_ported_gl_mission(mid, remap):
            lookup_mid = orig_mid or mid
            return _assemble_gl_bundle(bc, inner_assemble, mid, lookup_mid, authored, remap, args, kwargs)

        key = f'{bc.BATTLE_BUNDLE_REPLY_ID}@{mid}'
        if key in authored and not mid.startswith('970') and _passes(authored[key], mid):
            if origin is not None:
                origin['where'] = 'authored'
            return ensure_mission_phase_defaults(copy.deepcopy(authored[key]))

        if mode == 'off':
            return ensure_mission_phase_defaults(inner_assemble(mission, *args, **kwargs))

        if kwargs.get('source') is None:
            if mode != 'on' and mid in _jp_cache:
                if origin is not None:
                    origin['where'] = 'index-jp'
                    origin.pop('path', None)
                return copy.deepcopy(_jp_cache[mid])
            try:
                derived = _jp_derived(mid, authored)
            except (SystemExit, Exception) as exc:
                _note('battle: JP derivation unavailable for %s (%r); falling back to upstream'
                      % (mid, exc))
            else:
                if _passes(derived, mid):
                    if mode != 'on':
                        _jp_cache[mid] = copy.deepcopy(derived)
                    if origin is not None:
                        origin['where'] = 'index-jp'
                        origin.pop('path', None)
                    return derived
                _note('battle: JP derivation failed the wave judge for %s; falling back to upstream'
                      % mid)

            gl_fallback = _assemble_gl_bundle(bc, inner_assemble, mid, mid, authored, remap, args, kwargs)
            if gl_fallback is not None:
                return gl_fallback

        try:
            res = inner_assemble(mission, *args, **kwargs)
            if isinstance(res, dict):
                res = rewrite_gl_bundle(res, mid, remap)
            return _normalize_raid_increase_stats(_apply_part_ai_fixes(res), mid)
        except (SystemExit, Exception) as exc:
            _note('battle: derived bundle unavailable for %s (%r)' % (mid, exc))
            return None

    def field_mission_bundle(carrier, mission):
        try:
            return inner_field(carrier, mission)
        except (SystemExit, Exception) as exc:
            mid = str((mission or {}).get('qo3PECw6') or '?')
            _note('battle: field bundle unavailable for %s (%r); refusing normally' % (mid, exc))
            return {}

    inner_load_break = bc.load_break_status

    def load_break_status(path):
        merged = dict(inner_load_break(path) or {})
        for k, v in _jp_break_parts().items():
            if k not in merged:
                merged[k] = copy.deepcopy(v)
        return merged

    bc.load_break_status = load_break_status
    bc.assemble = assemble
    bc.field_mission_bundle = field_mission_bundle
    _installed = True
    print('JP battle source: JP-index priority, v0.2.1 GL remap/CoW scaling, and derivation guard installed', flush=True)


def _note(message):
    if message in _warned:
        return
    _warned.add(message)
    print(message, flush=True)
