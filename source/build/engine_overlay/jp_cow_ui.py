
from __future__ import annotations

import json
import math
import os
import copy

try:
    from jp_battle_source import (
        _COW_S1_BOSS_RAW_MIDS,
        _COW_S1_BOSS_SERVED_MIDS,
        _COW_S1_BOSS_RES,
    )
except ImportError:  # pragma: no cover - package import
    from .jp_battle_source import (
        _COW_S1_BOSS_RAW_MIDS,
        _COW_S1_BOSS_SERVED_MIDS,
        _COW_S1_BOSS_RES,
    )

_DOC_CACHE: tuple | None = None
_GAMBIT_CACHE: dict | None = None

TEXTS_EN = {
    'TFA_BOSS_LEVEL': 'Echelon <param=boss_tier> Level <param=boss_level>',
    'TFA_BONUS_REWARD_DISCLAIMER': 'Note: The above reward(s) will be sent to your mailbox at the end of the event.',
    'TFA_GET_REWARD_OBTAINED_REWARD_EMPTY': 'Empty',
    'TFA_EVENT_ENDED': 'Event ended',
    'TFA_TIME_LEFT': '12 day(s) 13:14:37',
}
TEXTS_KO: dict[str, str] = {
    'TFA_BOSS_LEVEL': '단계 <param=boss_tier> 레벨 <param=boss_level>',
    'TFA_BONUS_REWARD_DISCLAIMER': '주의: 상기 보상은 이벤트 종료 후 선물함으로 지급됩니다.',
    'TFA_GET_REWARD_OBTAINED_REWARD_EMPTY': '미획득',
    'TFA_EVENT_ENDED': '이벤트 종료',
    'TFA_TIME_LEFT': '상시 개최',
}
TEXTS = {k: (TEXTS_KO.get(k) or v) for k, v in TEXTS_EN.items()}
NO_DEADLINE_TEXT = TEXTS['TFA_TIME_LEFT']


BOSS_ANIME_SEASONS: dict[str, list[tuple[int, int, int, int, int, int, int]]] = {
    '7102': [(1, 4, 900000031, 0, 100, 100, 0), (5, 5, 900000032, 0, 100, 100, 0)],
    '7103': [(1, 4, 900000035, 0, 100, 100, 0), (5, 5, 900000036, 0, 100, 100, 0)],
    '7104': [(1, 4, 900000038, 0, 100, 100, 0), (5, 5, 900000039, 0, 100, 100, 0)],
    '9500': [(1, 4, 900000046, 0, 70, 70, 0), (5, 5, 900000047, 0, 70, 70, 0)],
    '9501': [(1, 4, 900000056, 0, 100, 100, 0), (5, 5, 900000057, 0, 100, 100, 0)],
    '9502': [(1, 4, 900000054, 0, 100, 100, 0), (5, 5, 900000055, 0, 100, 100, 0)],
    '9503': [(1, 4, 900000060, 0, 100, 100, 0), (5, 5, 900000061, 0, 100, 100, 0)],
    '9504': [(1, 4, 900000062, 0, 100, 100, 0), (5, 5, 900000063, 0, 100, 100, 0)],
    '9505': [(1, 4, 900000064, 0, 100, 100, 0), (5, 5, 900000065, 0, 100, 100, 0)],
    '9506': [(1, 4, 900000070, -20, 100, 100, 0), (5, 5, 900000071, -20, 100, 100, 0)],
    '9507': [(1, 4, 900000072, 0, 100, 100, 0), (5, 5, 900000073, 0, 100, 100, 0)],
    '9508': [(1, 4, 900000074, 0, 100, 100, 0), (5, 5, 900000075, 0, 100, 100, 0)],
    '9509': [(1, 4, 900000077, 0, 100, 100, 0), (5, 5, 900000078, 0, 100, 100, 0)],
    '9510': [(1, 4, 900000079, 0, 100, 100, 0), (5, 5, 900000080, 0, 100, 100, 0)],
    '9511': [(1, 4, 900000086, 0, 100, 100, 0), (5, 5, 900000087, 0, 100, 100, 0)],
    '9512': [(1, 4, 900000090, 0, 100, 100, 0), (5, 5, 900000091, 0, 100, 100, 0)],
    '9513': [(1, 4, 900000094, 0, 100, 90, 0), (5, 5, 900000095, 0, 100, 90, 0)],
    '9514': [(1, 4, 900000096, 0, 100, 100, 0), (5, 5, 900000097, 0, 100, 100, 0)],
    '9515': [(1, 4, 900000101, 0, 100, 100, 0), (5, 5, 900000102, 0, 100, 100, 0)],
    '9516': [(1, 4, 900000103, 0, 100, 100, 0), (5, 5, 900000104, 0, 100, 100, 0)],
    '9517': [(1, 4, 900000107, 0, 100, 100, 0), (5, 5, 900000108, 0, 100, 100, 0)],
    '9518': [(1, 4, 900000109, 0, 100, 100, 0), (5, 5, 900000110, 0, 100, 100, 0)],
    '9519': [(1, 4, 900000111, 0, 100, 100, 0), (5, 5, 900000112, 0, 100, 100, 0)],
    '9520': [(1, 4, 900000115, 0, 100, 100, 0), (5, 5, 900000116, 0, 100, 100, 0)],
    '9521': [(1, 4, 900000117, 0, 100, 100, 0), (5, 5, 900000118, 0, 100, 100, 0)],
    '9522': [(1, 4, 900000119, 0, 100, 100, 0), (5, 5, 900000120, 0, 100, 100, 0)],
    '9523': [(1, 4, 900000121, 0, 100, 100, 0), (5, 5, 900000122, 0, 100, 100, 0)],
    '9524': [(1, 4, 900000123, 0, 100, 100, 0), (5, 5, 900000124, 0, 100, 100, 0)],
    '9525': [(1, 4, 900000125, 0, 100, 100, 0), (5, 5, 900000126, 0, 100, 100, 0)],
    '9526': [(1, 4, 900000127, 0, 100, 100, 0), (5, 5, 900000128, 0, 100, 100, 0)],
    # r7u53: 900000129 CGG dx normalized by -27px; adjust Screen 4 off_x -45 -> -18 to avoid double-shift.
    '9527': [(1, 4, 900000129, -18, 65, 100, 0), (5, 5, 900000130, 0, 90, 100, 0)],
    '9528': [(1, 4, 900000131, 0, 100, 100, 0), (5, 5, 900000132, 0, 100, 100, 0)],
    '9529': [(1, 2, 900000133, 0, 100, 50, 0), (3, 4, 900000134, 0, 100, 50, 0), (5, 5, 900000135, 0, 100, 50, 0)],
    '9530': [(1, 4, 900000017, 0, 70, 100, 0), (5, 5, 900000018, 0, 70, 100, 0)],
    '9531': [(1, 4, 900000025, 0, 100, 70, 0), (5, 5, 900000026, 0, 100, 70, 0)],
}


def _doc() -> dict:
    global _DOC_CACHE
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gl_cow_rewards.json')
    try:
        sig = os.stat(path).st_mtime_ns
    except OSError:
        return {}
    if _DOC_CACHE is None or _DOC_CACHE[0] != sig:
        with open(path, encoding='utf-8') as fh:
            _DOC_CACHE = (sig, json.load(fh))
    return _DOC_CACHE[1]


_BATTLE_TEXT_CACHE: tuple | None = None


def _gl_battle_monsters() -> dict:
    """monsters_by_id from gl_battle_text_ko.json (same dir, packaged in
    app.imy next to this module; see tools/cow_ref/mk_cow_apk.py)."""
    global _BATTLE_TEXT_CACHE
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gl_battle_text_ko.json')
    try:
        sig = os.stat(path).st_mtime_ns
    except OSError:
        return {}
    if _BATTLE_TEXT_CACHE is None or _BATTLE_TEXT_CACHE[0] != sig:
        try:
            with open(path, encoding='utf-8') as fh:
                _BATTLE_TEXT_CACHE = (sig, json.load(fh))
        except (OSError, ValueError):
            return {}
    doc = _BATTLE_TEXT_CACHE[1]
    return doc.get('monsters_by_id') or {} if isinstance(doc, dict) else {}


def boss_display_name(season: dict, tier: int, base_name: str, anime_dict_id: int = 0) -> str:
    """r7u60: official GL boss display name by tier.

    Tiers 1-4 show the Form 1 name (the season name, e.g. "미지의
    만티코어"). Tier 5 (Lv.80-99) shows the Form 2 true name from
    gl_battle_text_ko.json monsters_by_id[form2_sprite] (e.g.
    "잔하스바라"), selected with the same ranges as BOSS_ANIME_SEASONS.
    Seasons without form sprites (season 35, three-way tier split) fall
    back to the tier's BOSS_ANIME_SEASONS dict id. The red mission-name
    banner is unaffected (it renders dungeon_name/Form 1 separately).
    """
    if tier != 5:
        return base_name
    dict_id = season.get('form2_sprite') or anime_dict_id or boss_anime_params(season, tier)['dict_id']
    if not dict_id:
        return base_name
    monsters = _gl_battle_monsters()
    true_name = monsters.get(str(dict_id))
    if not true_name:
        try:
            true_name = monsters.get(str(int(dict_id)))
        except (TypeError, ValueError):
            true_name = None
    return true_name or base_name


def boss_anime_params(season: dict, tier: int) -> dict:
    area = str(season.get('served_area_id') or '')
    for lo, hi, dict_id, off_x, off_y, scale, flip in BOSS_ANIME_SEASONS.get(area, ()):
        if lo <= tier <= hi:
            return {'dict_id': dict_id, 'off_x': off_x, 'off_y': off_y, 'scale': scale, 'flip': flip}
    return {'dict_id': 0, 'off_x': 0, 'off_y': 0, 'scale': 100, 'flip': 0}


def _static_dirs() -> tuple[str, str]:
    try:
        import data_paths  
        return str(data_paths.MST_DIR), str(data_paths.TEXT_DIR)
    except Exception:
        pass
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (
        os.path.join(here, '..', 'out', 'jp_offline', 'engine', 'static'),
        os.path.join(here, '..', '..', 'build', 'out', 'jp_offline', 'engine', 'static'),
    ):
        mst = os.path.join(cand, 'mst_decoded')
        txt = os.path.join(cand, 'text_decoded')
        if os.path.isdir(mst):
            return mst, txt
    return '', ''


def _load_ndjson_rows(path: str) -> list[dict]:
    if not path or not os.path.isfile(path):
        return []
    out: list[dict] = []
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def _gambit_tables() -> dict:
    global _GAMBIT_CACHE
    if _GAMBIT_CACHE is not None:
        return _GAMBIT_CACHE
    mst_dir, text_dir = _static_dirs()
    mst_by_id: dict[str, dict] = {}
    for r in _load_ndjson_rows(os.path.join(mst_dir, 'F_TFA_GAMBIT_MST.ndjson')):
        gid = str(r.get('d1499fb3') or '').strip()
        if gid:
            mst_by_id[gid] = r
    # S09 (event 7100008) references gambit 8004 (Enemy HP Lock 50%, 3pt, +65%,
    # Type 8), which is missing from the upstream JP master dump.
    if '8004' not in mst_by_id:
        mst_by_id['8004'] = {
            'd1499fb3': '8004',
            'sx4kyW0i': '8',
            'xHZj7Va5': '1:950300001',
            'a4hXTIm0': '1',
            'Yc8Mm6y7': '3',
            'e7018d59': 'ability_98',
            'b9ee82af': '65',
            'eda4d200': '0',
        }
    evt_by_id: dict[str, list[dict]] = {}
    for r in _load_ndjson_rows(os.path.join(mst_dir, 'F_TFA_GAMBIT_EVENT_MST.ndjson')):
        eid = str(r.get('pvS5A4kE') or '').strip()
        if eid:
            evt_by_id.setdefault(eid, []).append(r)
    names: dict[str, str] = {}
    for r in _load_ndjson_rows(os.path.join(text_dir, 'F_TEXT_GAMBIT_NAME.ndjson')):
        k = str(r.get('key') or '')
        v = r.get('v')
        if k and isinstance(v, list) and v:
            names[k] = str(v[0] or '')
    explains: dict[str, str] = {}
    for r in _load_ndjson_rows(os.path.join(text_dir, 'F_TEXT_GAMBIT_EXPLAIN.ndjson')):
        k = str(r.get('key') or '')
        v = r.get('v')
        if k and isinstance(v, list) and v:
            explains[k] = str(v[0] or '')
    ko_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gl_cow_gambit_ko.json')
    if os.path.isfile(ko_path):
        try:
            with open(ko_path, encoding='utf-8-sig') as fh:
                ko = json.load(fh)
            if isinstance(ko, dict):
                ko_names = ko.get('names')
                if isinstance(ko_names, dict):
                    for k, v in ko_names.items():
                        if v:
                            names[str(k)] = str(v)
                ko_explains = ko.get('explains')
                if isinstance(ko_explains, dict):
                    for k, v in ko_explains.items():
                        if v:
                            explains[str(k)] = str(v)
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    _GAMBIT_CACHE = {'mst': mst_by_id, 'evt': evt_by_id, 'names': names, 'explains': explains}
    return _GAMBIT_CACHE


def season_for_area(area) -> dict | None:
    seasons = _doc().get('seasons') or {}
    a = str(area).strip()
    if a in seasons:
        return seasons[a]
    for s in seasons.values():
        if str(s.get('raw_area_id')) == a:
            return s
    return None


def tier_for_level(level: int) -> int:
    # Official GL echelon ranges: Lv.1-19 / 20-39 / 40-59 / 60-79 / 80-99.
    lv = max(1, min(99, int(level)))
    if lv <= 19:
        return 1
    if lv <= 39:
        return 2
    if lv <= 59:
        return 3
    if lv <= 79:
        return 4
    return 5


TIER_RANGES = {1: 'Lv.1-19', 2: 'Lv.20-39', 3: 'Lv.40-59', 4: 'Lv.60-79', 5: 'Lv.80-99'}


def fortuna_preview(tier: int, unit_bonus_pct: int = 0, gambit_bonus_pct: int = 0) -> list[dict]:
    """Official GL XAPK TfaBonusRewardsViewScene mode 2 payload (single echelon).

    Mirrors upstream exvius_fortuna.preview(): count multiplier is
    (1000 + 10*unit_pct) * (1000 + 10*gambit_pct) / 1_000_000, rate is
    weight/1000 percent (weights sum to 100000 per echelon = 100.000%).
    """
    policy = _fortuna_policy()
    rows = (policy.get('tiers') or {}).get(str(max(1, min(5, int(tier))))) or []
    mult = (1000 + 10 * max(0, int(unit_bonus_pct))) * (1000 + 10 * max(0, int(gambit_bonus_pct)))
    out: list[dict] = []
    for row in rows:
        kind_s, iid_s, cnt_s = str(row.get('reward') or '0:0:1').split(':')[:3]
        kind, iid, base_cnt = int(kind_s), int(iid_s), int(cnt_s)
        weight = int(row.get('weight') or 0)
        out.append({
            'name': _fortuna_name(kind, iid),
            'kind': kind,
            'id': iid,
            'count': max(1, base_cnt * mult // 1000000),
            'base_count': base_cnt,
            'weight': weight,
            'rate': weight / 1000.0,
            'is_rare': 1 if row.get('rare') else 0,
            'icon_no': _fortuna_icon_no(kind, iid),
            'icon_file': _fortuna_icon_file(kind, iid),
        })
    return out


def _cow_data_map(player, key: str) -> dict:
    
    data = getattr(player, 'data', None)
    if not isinstance(data, dict):
        return {}
    values = data.get(key)
    if not isinstance(values, dict):
        legacy = getattr(player, key, None)
        values = dict(legacy) if isinstance(legacy, dict) else {}
        data[key] = values
        if legacy:
            _mark_dirty(player)
    if key == 'cow_levels':
        _merge_pending_levels(player, values)
    return values


def _cow_clamped_int(value, lo: int, hi: int, default: int) -> int:
    
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(v):
        return default
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError, OverflowError):
        return default


def _player_level(player, season_no: int) -> int:
    levels = _cow_data_map(player, 'cow_levels')
    return _cow_clamped_int(levels.get(str(season_no), 1), 1, 99, 1)


def _player_best_level(player, season_no: int) -> int:
    
    best = _cow_data_map(player, 'cow_best_level')
    return _cow_clamped_int(best.get(str(season_no), 0), 0, 99, 0)


_STATE_FILE: str | None = None


def set_state_file(path) -> None:
    global _STATE_FILE
    if path:
        _STATE_FILE = str(path)


def _state_file_path():
    sf = _STATE_FILE
    if sf:
        return sf
    for modname in ('full_server', 'server', 'state'):
        try:
            m = __import__(modname)
            st = getattr(m, 'st', m)
            if hasattr(st, 'STATE_FILE'):
                return str(st.STATE_FILE)
        except Exception:
            pass
    return None


_PENDING_NAME = 'cow_levels_pending.json'
_PENDING_WARN_SIG = None


def _pending_path():
    sf = _state_file_path()
    return os.path.join(os.path.dirname(sf), _PENDING_NAME) if sf else None


def _valid_level(value):
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if 1 <= n <= 99 else None


def _read_pending_levels() -> dict:
    global _PENDING_WARN_SIG
    p = _pending_path()
    if not p:
        return {}
    try:
        with open(p, encoding='utf-8') as fh:
            st = os.fstat(fh.fileno())
            sig = (st.st_mtime_ns, st.st_size)
            raw = json.load(fh)
    except FileNotFoundError:
        return {}
    except Exception as exc:  
        print('JP: cow pending levels unreadable, ignored: ' + repr(exc), flush=True)
        return {}
    if not isinstance(raw, dict):
        print('JP: cow pending levels not an object, ignored', flush=True)
        return {}
    out: dict[str, int] = {}
    dropped: list = []
    for k, v in raw.items():
        key = str(k).strip()
        level = _valid_level(v)
        if not key.isdigit() or level is None:
            dropped.append((k, v))
            continue
        out[key] = level
    if dropped and sig != _PENDING_WARN_SIG:
        _PENDING_WARN_SIG = sig
        print('JP: cow pending levels dropped %r (want key=season 1..99)' % (dropped[:6],), flush=True)
    return out


def _stage_pending_levels(updates: dict) -> None:
    
    p = _pending_path()
    if not p:
        return
    raw = _read_pending_raw()
    if raw is None:
        print('JP: cow pending level write skipped (existing sidecar unreadable)', flush=True)
        return
    merged = dict(raw)
    for k, v in updates.items():
        level = _valid_level(v)
        if level is not None:
            merged[str(k)] = level
    try:
        _write_pending_raw(p, merged)
    except Exception as exc:
        print('JP: cow pending level write failed: ' + repr(exc), flush=True)


def _read_pending_raw() -> dict | None:
    p = _pending_path()
    if not p:
        return None
    try:
        with open(p, encoding='utf-8') as fh:
            raw = json.load(fh)
    except FileNotFoundError:
        return {}
    except Exception as exc:
        print('JP: cow pending levels unreadable, sidecar kept: ' + repr(exc), flush=True)
        return None
    if not isinstance(raw, dict):
        print('JP: cow pending levels not an object, sidecar kept', flush=True)
        return None
    return raw


def _write_pending_raw(p: str, data: dict) -> None:
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = '%s.%d.tmp' % (p, os.getpid())
    try:
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, sort_keys=True)
        os.replace(tmp, p)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _saved_levels(sf: str) -> dict | None:
    try:
        with open(sf, encoding='utf-8') as fh:
            raw = json.load(fh)
    except FileNotFoundError:
        return None
    except Exception as exc:
        print('JP: campaign.json unreadable, cow sidecar kept: ' + repr(exc), flush=True)
        return None
    if not isinstance(raw, dict):
        return None
    for node in (raw, raw.get('data')):
        if isinstance(node, dict) and isinstance(node.get('cow_levels'), dict):
            return node['cow_levels']
    return {}


def _drop_pending_if_saved() -> None:
    p = _pending_path()
    sf = _state_file_path()
    if not (p and sf):
        return
    try:
        if os.stat(sf).st_mtime_ns < os.stat(p).st_mtime_ns:
            return
    except FileNotFoundError:
        return
    except Exception as exc:
        print('JP: cow pending level cleanup failed: ' + repr(exc), flush=True)
        return
    raw = _read_pending_raw()
    if raw is None:
        return
    saved = _saved_levels(sf)
    if saved is None:
        return
    remaining: dict = {}
    dropped: list = []
    for k, v in raw.items():
        key = str(k).strip()
        level = _valid_level(v)
        if level is not None and key.isdigit() and _cow_clamped_int(saved.get(key), 0, 999, -1) == level:
            dropped.append(key)
        else:
            remaining[key] = v
    if not dropped:
        return
    try:
        if remaining:
            _write_pending_raw(p, remaining)
        else:
            os.remove(p)
        print('JP: cow pending levels folded into campaign.json (%d key(s), %d left)' % (len(dropped), len(remaining)),
              flush=True)
    except Exception as exc:
        print('JP: cow pending level cleanup failed: ' + repr(exc), flush=True)


def _merge_pending_levels(player, values: dict) -> bool:
    pending = _read_pending_levels()
    if not pending:
        return False
    changed = False
    for key, level in pending.items():
        if _cow_clamped_int(values.get(key), 0, 999, -1) != level:
            values[key] = level
            changed = True
    if changed:
        _mark_dirty(player)
        print('JP: cow pending levels merged %r' % (pending,), flush=True)
    else:
        _drop_pending_if_saved()
    return changed


_SERVER_REF = None


def set_server(server) -> None:
    global _SERVER_REF
    _SERVER_REF = server


def _mark_dirty(player) -> None:
    try:
        player.dirty = True
    except Exception:
        pass


def _persist_player(player, raise_on_error: bool = False) -> None:
    _mark_dirty(player)
    srv = _SERVER_REF
    if srv is not None:
        st = getattr(srv, 'st', None)
        save_fn = getattr(st, 'save_state', None)
        if callable(save_fn):
            if not raise_on_error:
                try:
                    save_fn()
                except Exception as exc:
                    print('JP: cow save_state failed: ' + repr(exc), flush=True)
                return
            # raise_on_error path: ffbe_state.save_state() discards
            # PlayerState.save()'s return value, and save() itself swallows
            # write errors (e.g. PermissionError) into a False return. Wrap
            # player.save so a False return is detected after save_state()
            # runs (its side effects are preserved 100%), then fail loudly
            # so callers can roll back.
            _orig_save = getattr(player, 'save', None)
            _failed = []
            _wrapped = False
            _had_inst = False
            _inst_save = None
            if callable(_orig_save):
                try:
                    _inst_save = vars(player).get('save')
                    _had_inst = 'save' in vars(player)
                except Exception:
                    pass

                def _save_wrap(*a, _orig=_orig_save, **kw):
                    res = _orig(*a, **kw)
                    if res is False:
                        _failed.append(True)
                    return res

                try:
                    player.save = _save_wrap
                    _wrapped = True
                except Exception:
                    _wrapped = False
            _result = None
            try:
                _result = save_fn()
            finally:
                if _wrapped:
                    try:
                        if _had_inst:
                            player.save = _inst_save
                        else:
                            del player.save
                    except Exception:
                        pass
            if _failed:
                raise OSError('player.save() returned False')
            if _result is False:
                raise OSError('save_state() returned False')


def _migrate_cow_party(player) -> bool:
    data = getattr(player, 'data', None)
    if not isinstance(data, dict):
        return False
    party = data.get('party')
    if not isinstance(party, dict):
        return False
    special = party.setdefault('special', {})
    new = special.get('8')
    if not isinstance(new, dict):
        return False
    decks = new.setdefault('decks', [])
    if not isinstance(decks, list):
        return False
    d16 = next((d for d in decks if isinstance(d, dict) and str(d.get('id')) == COW_PARADE_DECK_ID), None)
    old = special.get('11')
    old0 = None
    if isinstance(old, dict):
        old0 = next((d for d in (old.get('decks') or []) if isinstance(d, dict) and str(d.get('id')) == '0'), None)
    if d16 is not None and (d16.get('members') or new.get('migrated_from_party11')):
        # Even if deck 16 members already exist (e.g. created by the
        # _ensure_cow_party fallback), repair a missing deck_equips['16']
        # from the old party 11 deck 0 saved equips once.
        eq_map = new.get('deck_equips')
        if not (isinstance(eq_map, dict) and COW_PARADE_DECK_ID in eq_map and eq_map[COW_PARADE_DECK_ID] is not None):
            old_eq = ((old.get('deck_equips') or {}).get('0') if isinstance(old, dict) else None)
            if old_eq:
                if not isinstance(eq_map, dict):
                    eq_map = new['deck_equips'] = {}
                eq_map[COW_PARADE_DECK_ID] = copy.deepcopy(old_eq)
                _persist_player(player)
                print('JP: cow party deck 16 equips supplemented from partyType 11 deck 0', flush=True)
                return True
        return False
    if not (old0 and old0.get('members')):
        return False
    if d16 is None:
        d16 = {'id': int(COW_PARADE_DECK_ID), 'name': '', 'members': []}
        decks.append(d16)
    d16['members'] = copy.deepcopy(old0['members'])
    if old0.get('name') and not d16.get('name'):
        d16['name'] = str(old0['name'])
    beasts = (old.get('beast_decks') or {}).get('0')
    if beasts:
        new.setdefault('beast_decks', {})[COW_PARADE_DECK_ID] = copy.deepcopy(beasts)
    old_eq_map = new.get('deck_equips')
    if not (isinstance(old_eq_map, dict) and COW_PARADE_DECK_ID in old_eq_map and old_eq_map[COW_PARADE_DECK_ID] is not None):
        equips = (old.get('deck_equips') or {}).get('0')
        if equips:
            if not isinstance(old_eq_map, dict):
                old_eq_map = new['deck_equips'] = {}
            old_eq_map[COW_PARADE_DECK_ID] = copy.deepcopy(equips)
    new['migrated_from_party11'] = True
    _persist_player(player)
    print('JP: cow party migrated partyType 11 deck 0 -> partyType 8 deck 16', flush=True)
    return True


def _cow_deck(party: dict) -> dict:
    decks = party.get('decks')
    if not isinstance(decks, list):
        decks = party['decks'] = []
    deck = next((d for d in decks if isinstance(d, dict) and str(d.get('id')) == COW_PARADE_DECK_ID), None)
    if deck is None:
        deck = {'id': int(COW_PARADE_DECK_ID), 'name': '', 'members': []}
        decks.append(deck)
    return deck


def _cow_party_name(party: dict) -> None:
    deck = _cow_deck(party)
    name = str(deck.get('name') or '').strip()
    if not name or name.upper() in ('EMPTY', 'NORMAL', 'ノーマル', 'PARTY 1'):
        deck['name'] = '파티 1'


def _deck_no(deck) -> int | None:
    if not isinstance(deck, dict):
        return None
    try:
        return int(str(deck.get('id')))
    except (TypeError, ValueError):
        return None



def _map_get(mapping, key):
    if not isinstance(mapping, dict):
        return None
    if key in mapping:
        return mapping[key]
    try:
        ikey = int(str(key))
    except (TypeError, ValueError):
        return None
    return mapping.get(ikey)


def _cleanup_parade_dup_decks(player, party) -> None:
    if not isinstance(party, dict) or 'parade_dup_cleaned_v1' in party:
        return
    dirty_before = getattr(player, 'dirty', False)
    _backups = []
    _flag_set = False
    def _rollback():
        for _d, _mem in _backups:
            try:
                _d['members'] = _mem
            except Exception:
                pass
        party.pop('parade_dup_cleaned_v1', None)
        try:
            player.dirty = dirty_before
        except Exception:
            pass
    try:
        main_party = (getattr(player, 'data', None) or {}).get('party') or {}
        mdecks = main_party.get('decks') or []
        by_id = {str(d.get('id')): d for d in mdecks if isinstance(d, dict)}
        try:
            active_idx = int(main_party.get('active_deck') or 0)
        except (TypeError, ValueError):
            active_idx = 0
        active_deck = mdecks[active_idx] if 0 <= active_idx < len(mdecks) else None
        active_ids = {str(active_idx)}
        if isinstance(active_deck, dict):
            active_ids.add(str(active_deck.get('id')))
        def _sig(deck):
            if not isinstance(deck, dict):
                return None
            _members = deck.get('members')
            if not isinstance(_members, list) or not _members:
                return None
            _sig_list = []
            for _m in _members:
                if not isinstance(_m, dict):
                    return None
                _iid = _m.get('instance_id')
                if _iid is None or str(_iid).strip() == '':
                    return None
                try:
                    _sig_list.append((str(_iid).strip(), int(_m.get('disp_order', -1)), int(_m.get('member_type', -1))))
                except (TypeError, ValueError):
                    return None
            return tuple(_sig_list)
        sources = []
        for cand in (active_deck, by_id.get('0')):
            _s = _sig(cand)
            if _s:
                sources.append(_s)
        # Protect parade party active deck by id and by array index.
        _pdecks = party.get('decks') or []
        try:
            _p_active_idx = int(party.get('active_deck')) if party.get('active_deck') is not None else None
        except (TypeError, ValueError):
            _p_active_idx = None
        if _p_active_idx is not None and 0 <= _p_active_idx < len(_pdecks) and isinstance(_pdecks[_p_active_idx], dict):
            active_ids.add(str(_pdecks[_p_active_idx].get('id')))
        equips_map = party.get('deck_equips') or {}
        beasts_map = party.get('beast_decks') or {}
        _targets = []
        for deck in _pdecks:
            if not isinstance(deck, dict):
                continue
            did = str(deck.get('id'))
            if did not in {str(i) for i in range(1, 16)}:
                continue
            name = str(deck.get('name') or '')
            if name not in ('', 'Party %d' % (int(did) + 1)):
                continue
            if _map_get(equips_map, did) or _map_get(beasts_map, did):
                continue
            if did in active_ids:
                continue
            if party.get('active_deck') is not None and str(party.get('active_deck')).strip() == did:
                continue
            member_sig = _sig(deck)
            if not member_sig:
                continue
            cands = list(sources)
            _same = _sig(by_id.get(did))
            if _same:
                cands.append(_same)
            if member_sig not in cands:
                continue
            _targets.append(deck)
        _backups = [(d, copy.deepcopy(d.get('members'))) for d in _targets]
        for _d in _targets:
            _d['members'] = []
        party['parade_dup_cleaned_v1'] = True
        _flag_set = True
        try:
            _persist_player(player, raise_on_error=True)
        except Exception as exc:
            print('JP: cow parade dup cleanup persist failed, rolled back: %r' % (exc,), flush=True)
            _rollback()
            return
    except Exception as exc:
        print('JP: cow parade dup cleanup failed, rolled back: %r' % (exc,), flush=True)
        _rollback()

def _ensure_cow_party(player) -> dict:
    _migrate_cow_party(player)
    party = player.special_party('8')
    _cleanup_parade_dup_decks(player, party)
    deck = _cow_deck(party)
    if deck.get('members'):
        _cow_party_name(party)
        return party
    try:
        main_party = player.data.get('party') or {}
        mdecks = main_party.get('decks') or []
        active_idx = int(main_party.get('active_deck') or 0)
        src = mdecks[active_idx] if 0 <= active_idx < len(mdecks) else (mdecks[0] if mdecks else None)
        if not (src and src.get('members')):
            src = next((d for d in mdecks if d.get('members')), src)
        if src and src.get('members'):
            copied = []
            for m in src['members']:
                try:
                    order = int(m.get('disp_order', -1))
                except (TypeError, ValueError):
                    continue
                if 0 <= order <= 5 and m.get('instance_id') is not None:
                    copied.append(dict(m))
            if copied:
                deck['members'] = copied
                eq_map = party.get('deck_equips')
                if not (isinstance(eq_map, dict) and ('16' in eq_map or 16 in eq_map)):
                    src_id = str(src.get('id')) if isinstance(src, dict) else ''
                    src_eq = _map_get(main_party.get('deck_equips') or {}, src_id)
                    if src_eq:
                        if not isinstance(eq_map, dict):
                            eq_map = party['deck_equips'] = {}
                        eq_map['16'] = copy.deepcopy(src_eq)
                _persist_player(player)
    except Exception:
        pass
    _cow_party_name(party)
    return party


def _party_ex_points(player) -> int:
    try:
        party = _ensure_cow_party(player)
        members = _cow_deck(party).get('members') or []
        roster = {str(u.get('instance_id')): u for u in (player.data.get('roster') or [])}
        total = 0
        for m in members:
            try:
                order = int(m.get('disp_order', -1))
            except (TypeError, ValueError):
                continue
            if 0 <= order <= 5:
                u = roster.get(str(m.get('instance_id')))
                if u:
                    total += max(0, int(u.get('nv_ex_level') or 0))
        return total
    except Exception:
        return 0


def top(player, area, mission_row=None) -> dict:
    s = season_for_area(area)
    if not s:
        return {'ok': 0, 'error': 'unknown CoW area ' + str(area)}
    season_no = int(s.get('cow_season') or 0)
    level = _player_level(player, season_no)
    tier = tier_for_level(level)
    tiers = s.get('tiers') or []
    trow = next((t for t in tiers if int(t.get('tier', 0)) == tier), tiers[0] if tiers else {})
    mid = str(trow.get('served_mission_id') or '')
    row = mission_row(mid) if (mission_row and mid) else None
    try:
        waves = int((row or {}).get('8xi6Xvyk') or 1)
    except (TypeError, ValueError):
        waves = 1
    name = str(s.get('name_ko') or '')
    # r7u69: screen 1 (940000) personal achievement points = this season's
    # settled best score (cow_tfa[season].best_score), default 0.
    _cow_tfa = (getattr(player, 'data', None) or {}).get('cow_tfa')
    _tfa_state = _cow_tfa.get(str(season_no)) if isinstance(_cow_tfa, dict) else {}
    try:
        points = int(_tfa_state.get('best_score') or 0) if isinstance(_tfa_state, dict) else 0
    except (TypeError, ValueError):
        points = 0
    # r7u71 M3-B: unclaimed Fortuna (pending candidates or stored slots)
    # resumes on screen 1 via cow_tfa_resume -> scene 940009.
    pending_fortuna = 0
    pending_mid = int(mid) if mid.isdigit() else 0
    capacity = max(1, min(4, int((_fortuna_policy() or {}).get('slots') or 4)))
    stored_raw = _tfa_parse_slots(_tfa_state.get('slots')) if isinstance(_tfa_state, dict) else []
    stored_slots = [_tfa_enrich_slot(sl) for sl in stored_raw[:capacity]]
    reward_claimed = 1 if (isinstance(_tfa_state, dict) and _tfa_state.get('claimed') and stored_slots) else 0
    if isinstance(_tfa_state, dict) and not _tfa_state.get('claimed'):
        if (_tfa_parse_slots(_tfa_state.get('candidates'))
                or stored_raw
                or (_tfa_state.get('queue') or [])):
            pending_fortuna = 1
            _pmid = str(_tfa_state.get('mid') or '')
            if _pmid.isdigit():
                pending_mid = int(_pmid)
    texts = dict(TEXTS)
    texts['TFA_BOSS_LEVEL'] = texts['TFA_BOSS_LEVEL'].replace('<param=boss_tier>', str(tier)).replace(
        '<param=boss_level>', str(level))
    return {
        'ok': 1,
        'area': str(area),
        'season': season_no,
        'dungeon_name': name,
        'boss_name': boss_display_name(s, tier, name.split(':', 1)[-1].replace('(GL)', '').strip()),
        'boss_bg': ('image/ui/tfa_boss/tfa_boss_bg_%s.png' % s.get('served_area_id')) if s.get('form1_sprite') else '',
        'mission_id': int(mid) if mid.isdigit() else 0,
        'tier': tier,
        'level': level,
        'waves': waves,
        'cost': 1,
        'orbs': 10,
        'orb_max': 10,
        'points': points,
        'pending_fortuna': pending_fortuna,
        'pending_mid': pending_mid,
        'rank': 0,
        'ended': 0,
        'time_left': NO_DEADLINE_TEXT,
        'reward_slots_max': capacity,
        'reward_slots_user': capacity,
        'reward_claimed': reward_claimed,
        'slots': stored_slots,
        'slots_count': len(stored_slots),
        'texts': texts,
    }


# S01-S09 full gambit selection must total 300% score bonus; bump/trim the
# single-option master deltas in both UI and settle (S09 reaches 300% via 8004).
_COW_GAMBIT_SCORE_BONUS_OVERRIDES = {
    ('7100000', '1005'): 85,  # S01: 275% -> 300%
    ('7100001', '1007'): 80,  # S02: 275% -> 300%
    ('7100002', '1007'): 70,  # S03: 285% -> 300%
    ('7100003', '1007'): 65,  # S04: 290% -> 300%
    ('7100004', '1007'): 65,  # S05: 290% -> 300%
    ('7100005', '1007'): 70,  # S06: 285% -> 300%
    ('7100007', '8003'): 65,  # S08: 305% -> 300%
}


def _cow_gambit_score_bonus(event_id, gid, raw) -> int:
    key = (str(event_id).strip(), str(gid).strip())
    if key in _COW_GAMBIT_SCORE_BONUS_OVERRIDES:
        return int(_COW_GAMBIT_SCORE_BONUS_OVERRIDES[key])
    try:
        return int(raw or 0)
    except (TypeError, ValueError):
        return 0


def manage_difficulty(player, area, mission_row=None) -> dict:
    del mission_row
    s = season_for_area(area)
    if not s:
        return {'ok': 0, 'error': 'unknown CoW area ' + str(area)}
    season_no = int(s.get('cow_season') or 1)
    event_id = 7100000 + max(0, season_no - 1)
    level = _player_level(player, season_no)
    tiers = s.get('tiers') or []
    trow = tiers[0] if tiers else {}
    dungeon_id = int(str(trow.get('raw_dungeon_id') or s.get('raw_area_id') or 0) or 0)

    tbl = _gambit_tables()
    evt_rows = tbl['evt'].get(str(event_id)) or []
    mst_by_id = tbl['mst']
    names = tbl['names']
    explains = tbl['explains']

    gambit_order: list[str] = []
    gambit_min_tier: dict[str, int] = {}
    for er in evt_rows:
        try:
            min_tier = int(er.get('d4d924eb') or 1)
        except (TypeError, ValueError):
            min_tier = 1
        raw_ids = str(er.get('i1kVPwjL') or '')
        for gid in (x.strip() for x in raw_ids.split(',') if x.strip()):
            if gid not in mst_by_id:
                continue
            if gid not in gambit_min_tier:
                gambit_order.append(gid)
                gambit_min_tier[gid] = min_tier
            elif min_tier < gambit_min_tier[gid]:
                gambit_min_tier[gid] = min_tier

    gambits: list[dict] = []
    texts: dict[str, str] = {}
    for gid in gambit_order:
        m = mst_by_id[gid]
        nkey = 'MST_GAMBIT_NAME_' + gid
        ekey = 'MST_GAMBIT_EXPLAIN_' + gid
        texts[nkey] = names.get(nkey, '')
        texts[ekey] = explains.get(ekey, '')
        gambits.append({
            'id': int(gid),
            'type': int(m.get('sx4kyW0i') or 0),
            'param': str(m.get('xHZj7Va5') or ''),
            'target': int(m.get('a4hXTIm0') or 0),
            'point': int(m.get('Yc8Mm6y7') or 0),
            'img': str(m.get('e7018d59') or ''),
            'score_bonus': _cow_gambit_score_bonus(event_id, gid, m.get('b9ee82af')),
            'drop_bonus': int(m.get('eda4d200') or 0),
            'min_tier': gambit_min_tier[gid],
        })

    return {
        'ok': 1,
        'area': str(area),
        'season': season_no,
        'event_id': event_id,
        'dungeon_id': dungeon_id,
        'level': level,
        'highest_lod': _player_best_level(player, season_no),
        'highest_grade': 0,
        'max_selectable_lod': 99,
        'boss_max_level': 99,
        'boss_max_tier': 5,
        'max_points': _party_ex_points(player),
        'gambits': gambits,
        'texts': texts,
    }



def _party_slots(player) -> tuple[str, int, int, list[dict]]:
    party_name = '파티 1'
    max_ex = 0
    total_power = 0
    slots: list[dict] = [{'slot': i, 'member_type': 0 if i == 0 else 1, 'instance_id': '',
                          'unit_id': 0, 'name': '', 'level': 0, 'rarity': 0, 'nv_ex_level': 0,
                          'beast_id': 0, 'beast_lv': 0} for i in range(6)]
    try:
        party = _ensure_cow_party(player)
        d0 = _cow_deck(party)
        # r7u41 change 19 (MEDIUM-4): slot beast ids come from
        # beast_decks["16"] slot-wise, never from member fields and
        # never by falling back to deck 0. Short rows pad to 6.
        _raw_beasts = ((party.get('beast_decks') or {}).get(COW_PARADE_DECK_ID) or [])
        beast_slots = []
        for _bi in range(6):
            try:
                beast_slots.append(int(_raw_beasts[_bi]) if _bi < len(_raw_beasts) else 0)
            except (TypeError, ValueError):
                beast_slots.append(0)
        if d0.get('name'):
            party_name = str(d0.get('name'))
        if party_name.strip().upper() in ('', 'NORMAL', 'ノーマル', 'PARTY 1'):
            party_name = '파티 1'
        roster = {str(u.get('instance_id')): u for u in (player.data.get('roster') or [])}
        for m in (d0.get('members') or []):
            try:
                order = int(m.get('disp_order', -1))
            except (TypeError, ValueError):
                continue
            if not (0 <= order <= 5):
                continue
            u = roster.get(str(m.get('instance_id')))
            if not u:
                continue
            ex_lv = max(0, int(u.get('nv_ex_level') or 0))
            lv = max(1, int(u.get('level') or 1))
            rarity = max(1, int(u.get('granted_rarity') or u.get('rarity') or 1))
            uid = int(u.get('master_id') or u.get('unit_id') or 0)
            atk = int(u.get('atk') or 0)
            mag = int(u.get('mag') or 0)
            max_ex += ex_lv
            total_power += max(atk, mag, lv * 10 + ex_lv * 500)
            slots[order] = {
                'slot': order,
                'member_type': 0 if order == 0 else 1,
                'instance_id': str(m.get('instance_id') or ''),
                'unit_id': uid,
                'name': str(u.get('name') or ''),
                'level': lv,
                'rarity': rarity,
                'nv_ex_level': ex_lv,
                'beast_id': beast_slots[order],
                'beast_lv': int(m.get('beast_level') or 0),
            }
    except Exception:
        pass
    return party_name, max_ex, total_power, slots


_ENCOUNTERS_CACHE: dict | None = None


def _boss_weak_elements(raw_mid: str, served_mid: str) -> list[int]:
    global _ENCOUNTERS_CACHE
    if _ENCOUNTERS_CACHE is None:
        enc = None
        try:
            import battle_content as bc
            enc = getattr(bc, '_EVENT_ENCOUNTERS', None)
            if not isinstance(enc, dict):
                here = getattr(bc, 'HERE', None) or os.path.dirname(os.path.abspath(bc.__file__))
                p = os.path.join(here, 'event_encounters.json')
                if os.path.isfile(p):
                    with open(p, encoding='utf-8') as fh:
                        enc = (json.load(fh) or {}).get('missions') or {}
        except Exception:
            enc = None
        if not isinstance(enc, dict):
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'event_encounters.json')
            try:
                with open(p, encoding='utf-8') as fh:
                    enc = (json.load(fh) or {}).get('missions') or {}
            except Exception:
                enc = {}
        _ENCOUNTERS_CACHE = enc if isinstance(enc, dict) else {}
    entry = _ENCOUNTERS_CACHE.get(str(raw_mid)) or _ENCOUNTERS_CACHE.get(str(served_mid))
    if not isinstance(entry, dict):
        return []
    bv = ((entry.get('bundle') or {}).get('bV34YIJQ') or [])
    if not bv or not isinstance(bv[0], dict):
        return []
    raw_res = str(bv[0].get('hn42BL3Q') or '')
    # S01 Vestige of Morgana: fire/light weak (-50%), wind/dark resistant (+85%).
    if str(raw_mid) in _COW_S1_BOSS_RAW_MIDS or str(served_mid) in _COW_S1_BOSS_SERVED_MIDS:
        raw_res = _COW_S1_BOSS_RES
    out: list[int] = []
    for idx, tok in enumerate(raw_res.split(',')[:8]):
        try:
            if int(tok.strip()) < 0:
                out.append(idx + 1)
        except ValueError:
            pass
    return out


def _norm_cow_gambit_scope(val) -> str:
    if val is None or isinstance(val, bool):
        return ''
    return str(val).strip()


def _stored_cow_gambit_ids_for_scope(data: dict, season_no: int, area: str,
                                     level: int | None = None) -> list[int]:
    raw_ids = data.get('cow_tfa_gambit_ids')
    if raw_ids is None:
        return []
    if (_norm_cow_gambit_scope(data.get('cow_tfa_gambit_season')) != _norm_cow_gambit_scope(season_no)
            or _norm_cow_gambit_scope(data.get('cow_tfa_gambit_area')) != _norm_cow_gambit_scope(area)):
        return []
    if not isinstance(raw_ids, (list, tuple, set)):
        print('JP: [COW_GAMBIT] ignored invalid stored cow_tfa_gambit_ids type=%r val=%r season=%r area=%r'
              % (type(raw_ids).__name__, raw_ids, season_no, area), flush=True)
        return []
    return _valid_cow_gambit_ids(
        season_no, ','.join(str(x) for x in raw_ids), level=level)


def ready_for_mission(player, arg: str, mission_row=None, screen4_visit: bool = False) -> dict:
    del mission_row
    parts = str(arg).split(':')
    area = parts[0] if parts else ''
    sel_lv = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
    gambit_bonus = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    used_ex = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0

    s = season_for_area(area)
    if not s:
        return {'ok': 0, 'error': 'unknown CoW area ' + str(area)}
    season_no = int(s.get('cow_season') or 1)
    event_id = 7100000 + max(0, season_no - 1)
    level = max(1, min(99, sel_lv)) if sel_lv > 0 else _player_level(player, season_no)
    tier = tier_for_level(level)
    tiers = s.get('tiers') or []
    trow = next((t for t in tiers if int(t.get('tier', 0)) == tier), tiers[0] if tiers else {})
    dungeon_id = int(str(trow.get('raw_dungeon_id') or s.get('raw_area_id') or 0) or 0)
    raw_mid = str(trow.get('raw_mission_id') or '')
    mid = str(trow.get('served_mission_id') or '')
    weak_elements = _boss_weak_elements(raw_mid, mid)
    name = str(s.get('name_ko') or '')
    party_name, max_ex, party_power, units = _party_slots(player)
    unit_bonus = 0
    total_score_bonus = gambit_bonus + unit_bonus
    anime = boss_anime_params(s, tier)
    # Explicit 5th field (including "" -> []) is authoritative and overwrites
    # stored gambits. When the 5th field is omitted (None, e.g. legacy 4-field
    # or bridge-bypassing requests), preserve valid stored ids for the same
    # season/area (with level-lock filtering) and clear only across a different
    # season/area. The C bridge (jp_cow_rfm.inc) always sends the 5th field.
    _rfm4_ids = _parse_gambit_ids_field(parts, season_no, level=level)
    if _rfm4_ids is None:
        _d = getattr(player, 'data', None)
        if isinstance(_d, dict):
            _kept = _stored_cow_gambit_ids_for_scope(_d, season_no, str(area), level=level)
            _store_cow_gambit_ids(player, _kept, season_no, str(area))
    else:
        _store_cow_gambit_ids(player, _rfm4_ids, season_no, str(area))

    try:
        levels = _cow_data_map(player, 'cow_levels')
        if _cow_clamped_int(levels.get(str(season_no), 1), 1, 99, 1) != level:
            levels[str(season_no)] = level
            _mark_dirty(player)                            
            _stage_pending_levels({str(season_no): level})  
            print('JP: cow level queued season=%d lv=%d (rfm)' % (season_no, level), flush=True)
    except Exception as exc:
        print('JP: cow level save failed: ' + repr(exc), flush=True)

    # r7u34 MEDIUM-2: arm the one-shot screen4-visit mark only for the
    # marked cow_rfm4: fetch, which the client sends exclusively from
    # CoW screen4 contexts (prepare at screen4/clone entry, clone
    # initialize refresh, RFM slot-return redraw). The plain cow_rfm:
    # fetch also serves genuine DV entry, which must never arm it
    # (r7u33 regression). This closes the r7u33 residual: a screen4
    # visit with NO deck16-context edit still arms the mark, so the
    # parade-deck0 leak guard in jp_equip_grow covers unedited visits
    # too. The deck16-context edit in _apply_beast_rows also sets it.
    if screen4_visit:
        try:
            player._jp_cow_screen4_visit = True
        except Exception:
            pass

    return {
        'ok': 1,
        'area': str(area),
        'season': season_no,
        'event_id': event_id,
        'dungeon_id': dungeon_id,
        'mission_id': int(mid) if mid.isdigit() else 0,
        'dungeon_name': name,
        'boss_name': boss_display_name(s, tier, name.split(':', 1)[-1].replace('(GL)', '').strip(),
                                      anime['dict_id']),
        'boss_bg': ('image/ui/tfa_boss/tfa_boss_bg_%s.png' % s.get('served_area_id')) if s.get('form1_sprite') else '',
        'boss_dict_id': anime['dict_id'],
        'boss_off_x': anime['off_x'],
        'boss_off_y': anime['off_y'],
        'boss_scale': anime['scale'],
        'boss_flip': anime['flip'],
        'level': level,
        'tier': tier,
        'gambit_bonus': gambit_bonus,
        'unit_bonus': unit_bonus,
        'total_score_bonus': total_score_bonus,
        'used_ex': used_ex,
        'max_ex': max_ex,
        'party_name': party_name,
        'party_power': party_power,
        'weak_elements': weak_elements,
        'units': units,
        'orbs': 10,
        'orb_max': 10,
        'cost': 1,
        'recharge_text': '00:00',
    }



def _stash_gambit_bonus(player, season_no: int, pct) -> None:
    # M3-A: the client tracks only the summed gambit bonus pct (no ids), so
    # depart/ready stash it per season for tfa_end_settle's challenge/drop
    # permyriads (1000 + 10*pct). Explicit gambit ids still win when sent.
    try:
        pct_i = max(0, min(500, int(pct or 0)))
    except (TypeError, ValueError):
        return
    try:
        stash = player.data.setdefault('cow_tfa_gambit_bonus', {})
        if stash.get(str(season_no)) != pct_i:
            stash[str(season_no)] = pct_i
            _mark_dirty(player)
    except Exception:
        pass


def _arm_cow_boss_level(player, season_no: int, level: int, mission_id: str = '') -> None:
    """Record the selected boss level where the battle scaler reads it.

    jp_battle_source.resolve_cow_target_level honours
    exvius_tfa.active.boss_level (when its mission_id/season match the
    mission being assembled); cow_levels alone never reached the scaler,
    so every tier fell back to its fixed representative level.
    """
    try:
        data = getattr(player, 'data', None)
        if not isinstance(data, dict):
            return
        tfa = data.get('exvius_tfa')
        if not isinstance(tfa, dict):
            tfa = {}
            data['exvius_tfa'] = tfa
        active = tfa.get('active')
        if not isinstance(active, dict):
            active = {}
            tfa['active'] = active
        changed = (
            active.get('boss_level') != level
            or bool(mission_id) and active.get('mission_id') != str(mission_id)
            or active.get('season') != season_no
            or bool(mission_id) and active.get('mission') != str(mission_id)
        )
        active['boss_level'] = level
        if mission_id:
            active['mission_id'] = str(mission_id)
            # r7u72 CRITICAL: upstream tfa_retire reads f['active']['mission']
            # directly (exvius_actions_modes.py); depart() must arm it here so
            # a MissionRetire can never hit KeyError: 'mission'.
            active['mission'] = str(mission_id)
        active['season'] = season_no
        if changed:
            _mark_dirty(player)
    except Exception:
        pass


def depart(player, arg: str, mission_row=None) -> dict:
    del mission_row
    parts = str(arg).split(':')
    area = parts[0] if parts else ''
    sel_lv = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
    s = season_for_area(area)
    if not s:
        return {'ok': 0, 'error': 'unknown CoW area ' + str(area)}
    season_no = int(s.get('cow_season') or 1)
    level = max(1, min(99, sel_lv))
    if len(parts) > 2 and parts[2].isdigit():
        _stash_gambit_bonus(player, season_no, int(parts[2]))
    # Depart without the 5th field (legacy 2/4-field client requests) must keep
    # the gambit ids armed by screen-4 cow_rfm4. Explicit field always wins.
    _dep_ids = _parse_gambit_ids_field(parts, season_no, level=level)
    _d = getattr(player, 'data', None)
    if _dep_ids is None:
        if isinstance(_d, dict):
            _kept = _stored_cow_gambit_ids_for_scope(_d, season_no, str(area), level=level)
            _store_cow_gambit_ids(player, _kept, season_no, str(area))
    else:
        _store_cow_gambit_ids(player, _dep_ids, season_no, str(area))
    levels = _cow_data_map(player, 'cow_levels')
    prev = _cow_clamped_int(levels.get(str(season_no), 1), 1, 99, 1)
    if prev != level:
        levels[str(season_no)] = level
        _mark_dirty(player)
        _stage_pending_levels({str(season_no): level})
        print('JP: cow level queued season=%d lv=%d (sidecar)' % (season_no, level), flush=True)
    else:
        print('JP: cow level unchanged season=%d lv=%d' % (season_no, level), flush=True)
    # Arm the battle scaler (exvius_tfa.active.boss_level) with the served
    # mission for this level's tier so resolve_cow_target_level applies the
    # player's selection instead of the tier's fixed representative level.
    _tier = tier_for_level(level)
    _trow = next((t for t in (s.get('tiers') or []) if int(t.get('tier', 0)) == _tier), {})
    _arm_cow_boss_level(
        player, season_no, level,
        str(_trow.get('served_mission_id') or _trow.get('raw_mission_id') or ''),
    )
    return {'ok': 1, 'area': str(area), 'season': season_no, 'level': level}



def sync_party(player, arg: str, mission_row=None) -> dict:
    del mission_row
    party = _ensure_cow_party(player)
    deck = _cow_deck(party)
    # r7u41 change 18 (MEDIUM-4): the member beast_id writeback below
    # is a CoW-bridge-only field and may only ever land on deck 16
    # members. _cow_deck guarantees that, but refuse loudly if the
    # invariant ever breaks instead of writing decks 0-15.
    if str(deck.get('id')) != COW_PARADE_DECK_ID:
        return {'ok': 0, 'error': 'refuse non-deck16 sync'}
    roster_ids = {str(u.get('instance_id')) for u in (player.data.get('roster') or []) if u.get('instance_id') is not None}
    slot_iids: dict[int, str] = {}
    beasts: dict[int, int] = {}
    for tok in str(arg).split(','):
        tok = tok.strip()
        if '=' not in tok:
            continue
        k, v = tok.split('=', 1)
        k, v = k.strip(), v.strip()
        if k.startswith('b') and k[1:].isdigit():
            slot = int(k[1:])
            if 0 <= slot <= 5 and v.isdigit():
                beasts[slot] = int(v)
            continue
        if not k.isdigit() or not v:
            continue
        slot = int(k)
        if not (0 <= slot <= 5) or slot in slot_iids:
            continue
        if roster_ids and v not in roster_ids:
            continue
        slot_iids[slot] = v
    members: dict[int, dict] = {}
    seen_iids: dict[str, int] = {}
    for slot in sorted(slot_iids):
        v = slot_iids[slot]
        if v in seen_iids:
            # Reject the whole sync instead of silently dropping a slot
            # (which looked like a party member evaporating). Deck stays unchanged.
            print('JP: cow sync duplicate instance_id=%s slots=%d,%d refused' % (
                v, seen_iids[v], slot), flush=True)
            return {'ok': 0, 'error': 'duplicate instance_id %s' % v}
        seen_iids[v] = slot
        members[slot] = {
            'member_type': 0 if slot == 0 else 1,
            'disp_order': slot,
            'instance_id': v,
        }
    if not members:
        return {'ok': 0, 'error': 'refuse to clear CoW party'}
    beasts = {slot: bid for slot, bid in beasts.items() if slot in members}
    out: list[dict] = []
    prev = {str(m.get('instance_id')): m for m in (deck.get('members') or []) if isinstance(m, dict)}
    prev_slot = {}
    for m in (deck.get('members') or []):
        if isinstance(m, dict):
            try:
                prev_slot[int(m.get('disp_order', -1))] = m
            except (TypeError, ValueError):
                pass
    saved_equips = copy.deepcopy((party.get('deck_equips') or {}).get(COW_PARADE_DECK_ID))
    for slot in sorted(members):
        m = members[slot]
        old = prev.get(str(m.get('instance_id'))) or prev_slot.get(slot) or {}
        bid = beasts.get(slot, int(old.get('beast_id') or 0))
        if bid > 0:
            m['beast_id'] = bid
            lv = int(old.get('beast_level') or 0)
            if lv > 0 and int(old.get('beast_id') or 0) == bid:
                m['beast_level'] = lv
        out.append(m)
    if out and not any(m.get('member_type') == 0 for m in out):
        out[0]['member_type'] = 0
    deck['members'] = out
    if saved_equips is not None:
        eq_map = party.get('deck_equips')
        if not isinstance(eq_map, dict) or COW_PARADE_DECK_ID not in eq_map:
            if not isinstance(eq_map, dict):
                eq_map = party['deck_equips'] = {}
            eq_map[COW_PARADE_DECK_ID] = saved_equips
    # r7u45 Stage A: persist b0..b5 into party['beast_decks']['16'] as well,
    # since _party_slots and special_party_groups read beast_decks['16'].
    # Strictly scoped to COW_PARADE_DECK_ID ('16'); decks 0-15 are never touched.
    if beasts:
        bmap = party.setdefault('beast_decks', {})
        cur_b = list(bmap.get(COW_PARADE_DECK_ID) or [0] * 6)
        cur_b = [int(x or 0) for x in (cur_b + [0] * 6)[:6]]
        for slot, bid in beasts.items():
            if 0 <= slot <= 5:
                cur_b[slot] = int(bid)
        bmap[COW_PARADE_DECK_ID] = cur_b
    party['user_edited'] = True
    _persist_player(player)
    return {'ok': 1, 'count': len(out)}


_REWARD_NAME_CACHE: dict | None = None
_REWARD_DESC_CACHE: dict | None = None


def _reward_name_tables() -> dict:
    global _REWARD_NAME_CACHE
    if _REWARD_NAME_CACHE is not None:
        return _REWARD_NAME_CACHE
    _, text_dir = _static_dirs()
    items: dict[str, str] = {}
    imp: dict[str, str] = {}
    units: dict[str, str] = {}
    for fname, prefix, dst in (
        ('F_TEXT_ITEM_NAME.ndjson', 'MST_ITEM_NAME_', items),
        ('F_TEXT_IMPORTANT_ITEM_NAME.ndjson', 'MST_IMPORTANT_ITEM_NAME_', imp),
        ('F_TEXT_UNITS_NAME.ndjson', 'MST_UNIT_NAME_', units),
    ):
        for r in _load_ndjson_rows(os.path.join(text_dir, fname)):
            k = str(r.get('key') or '')
            v = r.get('v')
            if k.startswith(prefix) and isinstance(v, list) and v and v[0]:
                dst[k[len(prefix):]] = str(v[0])
    _REWARD_NAME_CACHE = {'items': items, 'imp': imp, 'units': units}
    return _REWARD_NAME_CACHE


def _reward_desc_tables() -> dict:
    global _REWARD_DESC_CACHE
    if _REWARD_DESC_CACHE is not None:
        return _REWARD_DESC_CACHE
    _, text_dir = _static_dirs()
    item_short: dict[str, str] = {}
    item_long: dict[str, str] = {}
    imp_short: dict[str, str] = {}
    imp_long: dict[str, str] = {}
    for fname, prefix, dst in (
        ('F_TEXT_ITEM_EXPLAIN_SHORT.ndjson', 'MST_ITEM_SHORTDESCRIPTION_', item_short),
        ('F_TEXT_ITEM_EXPLAIN_LONG.ndjson', 'MST_ITEM_LONGDESCRIPTION_', item_long),
        ('F_TEXT_IMPORTANT_ITEM_EXPLAIN_SHORT.ndjson', 'MST_IMPORTANT_ITEM_SHORTDESCRIPTION_', imp_short),
        ('F_TEXT_IMPORTANT_ITEM_EXPLAIN_LONG.ndjson', 'MST_IMPORTANT_ITEM_LONGDESCRIPTION_', imp_long),
    ):
        for r in _load_ndjson_rows(os.path.join(text_dir, fname)):
            k = str(r.get('key') or '')
            v = r.get('v')
            if k.startswith(prefix) and isinstance(v, list) and v and v[0]:
                dst[k[len(prefix):]] = str(v[0]).strip()
    _REWARD_DESC_CACHE = {
        'item_short': item_short,
        'item_long': item_long,
        'imp_short': imp_short,
        'imp_long': imp_long,
    }
    return _REWARD_DESC_CACHE


_FORTUNA_POLICY_CACHE: tuple | None = None
_FORTUNA_ICON_CACHE: dict | None = None

# GL-only Fortuna items missing from JP masters get explicit Korean names so
# the rewards scene never shows a raw id or empty label.
_FORTUNA_KO_NAMES = {
    (23, 260): '5★ 셀렉트 소환 티켓',
    (20, 1209001380): 'EX 코인',
    (23, 110160): 'NV EX 티켓 (3★/4★/5★/NV)',
    (23, 110170): 'NV EX 티켓 (4★/5★/NV)',
    (23, 110180): 'NV EX 티켓 (5★/NV)',
    (50, 1): '라피스',
    (23, 50): '레어 소환 티켓 (3★/4★/5★/NV)',
    (20, 293000200): '승천의 진주',
    (20, 293000100): '초월의 진주',
    (23, 110003): 'VIP 코인',
    (20, 106211340): '슈트모 교환 티켓',
    (23, 70): '★4/★5/NV 확정 티켓',
}

# 1-2 line Korean descriptions for all Fortuna rewards (tiers 1-5) so screen 9
# candidate/slot cards always render natural Korean text (master NDJSON texts
# for GL Fortuna items are English).
_FORTUNA_KO_DESCS = {
    (23, 260): '10장으로 대상 유닛 1명과 교환할 수 있습니다.',
    (20, 1209001380): '아이템으로 교환할 수 있는 특별한 코인입니다.',
    (23, 110160): 'NV EX 소환을 1회 진행할 수 있는 티켓입니다.',
    (23, 160): 'NV EX 소환을 1회 진행할 수 있는 티켓입니다.',
    (50, 1): '소환, 회복 등 다양한 기능에 쓰이는 보석입니다.',
    (23, 110170): '4★ 이상 또는 NV 유닛이 확정 등장하는 티켓입니다.',
    (23, 170): '4★ 이상 또는 NV 유닛이 확정 등장하는 티켓입니다.',
    (23, 110180): '5★ 또는 NV 유닛이 확정 등장하는 티켓입니다.',
    (23, 180): '5★ 또는 NV 유닛이 확정 등장하는 티켓입니다.',
    (23, 50): '레어 소환을 1회 진행할 수 있는 소환 티켓입니다.',
    (20, 293000200): '유닛의 네오 비전 및 EX 각성에 쓰이는 진주입니다.',
    (20, 293000100): '네오 비전 유닛의 EX 각성에 쓰이는 희귀 진주입니다.',
    (23, 110003): 'VIP 상점에서 아이템과 교환할 수 있는 코인입니다.',
    (23, 70): '4★ 이상 또는 NV 유닛이 확정 등장하는 티켓입니다.',
    (20, 106211340): '슈퍼 트러스트 모그리와 교환할 수 있는 티켓입니다.',
}


def _fortuna_policy() -> dict:
    global _FORTUNA_POLICY_CACHE
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (
        os.path.join(here, 'fortuna_rewards.json'),
        os.path.join(here, 'content', 'fortuna_rewards.json'),
        os.path.join(here, '..', 'content', 'fortuna_rewards.json'),
    ):
        try:
            sig = os.stat(cand).st_mtime_ns
        except OSError:
            continue
        if _FORTUNA_POLICY_CACHE is None or _FORTUNA_POLICY_CACHE[0] != sig:
            with open(cand, encoding='utf-8') as fh:
                _FORTUNA_POLICY_CACHE = (sig, json.load(fh))
        return _FORTUNA_POLICY_CACHE[1]
    return {}


def _fortuna_icon_no(kind: int, iid: int) -> int:
    global _FORTUNA_ICON_CACHE
    if _FORTUNA_ICON_CACHE is None:
        _FORTUNA_ICON_CACHE = {}
        mst_dir, _ = _static_dirs()
        for fname, id_key in (('F_ITEM_MST.ndjson', 'tL6G9egd'),
                              ('F_IMPORTANT_ITEM_MST.ndjson', '2dfixko3')):
            for r in _load_ndjson_rows(os.path.join(mst_dir, fname)):
                k = str(r.get(id_key) or '')
                if k:
                    _FORTUNA_ICON_CACHE.setdefault(k, int(r.get('Z0EN6jSh') or 0))
    return int(_FORTUNA_ICON_CACHE.get(str(iid), 0))


# Icon file per Fortuna reward, measured from the JP native chain
# (GameUtils::getItemIconImageName -> BaseItem::getIconId (+0x48 = the
# 0HUPxDf1 column) -> IconMstList::getFileName -> F_ICON_MST.qtkvrS60)
# and from F_ICON_MST.ndjson.global for the GL-only currencies.
# GL ticket ids map to their JP IMPORTANT counterparts (110160->160 etc.,
# whose 0HUPxDf1 is 600000xxx). PNGs are packed loose in tfa_cow.cpk root
# by tools/cow_ref/patch_rewards_cpk.py.
_FORTUNA_ICON_FILES = {
    (50, 1): 'icon_lapis.png',
    (23, 50): 'item_9102.png',
    (23, 70): 'item_9112.png',
    (23, 110160): 'item_9131.png',
    (23, 110170): 'item_9132.png',
    (23, 110180): 'item_9133.png',
    (23, 260): 'item_1050179.png',
    (20, 1209001380): 'global_item_10452.png',
    (23, 110003): 'global_item_10408.png',
    (20, 106211340): 'item_9227.png',
    (20, 293000100): 'item_1040113.png',
    (20, 293000200): 'item_1040127.png',
}

_ICON_FILE_CACHE: dict | None = None


def _fortuna_icon_file(kind: int, iid: int) -> str:
    global _ICON_FILE_CACHE
    direct = _FORTUNA_ICON_FILES.get((kind, iid))
    if direct:
        return direct
    if kind == 50:
        return 'icon_lapis.png'
    if _ICON_FILE_CACHE is None:
        _ICON_FILE_CACHE = {}
        mst_dir, _ = _static_dirs()
        icon_by_id = {}
        for r in _load_ndjson_rows(os.path.join(mst_dir, 'F_ICON_MST.ndjson')):
            k = str(r.get('0HUPxDf1') or '')
            if k:
                icon_by_id[k] = str(r.get('qtkvrS60') or '')
        for fname, id_key in (('F_ITEM_MST.ndjson', 'tL6G9egd'),
                              ('F_IMPORTANT_ITEM_MST.ndjson', '2dfixko3')):
            for r in _load_ndjson_rows(os.path.join(mst_dir, fname)):
                icon_id = str(r.get('0HUPxDf1') or '')
                f = icon_by_id.get(icon_id, '')
                if f:
                    _ICON_FILE_CACHE.setdefault(str(r.get(id_key) or ''), f)
    return _ICON_FILE_CACHE.get(str(iid), '')


def _fortuna_name(kind: int, iid: int) -> str:
    ko = _FORTUNA_KO_NAMES.get((kind, iid))
    if ko:
        return ko
    return _reward_label(kind, iid)


def _fortuna_desc(kind: int, iid: int) -> str:
    ko = _FORTUNA_KO_DESCS.get((kind, iid))
    if ko:
        return ko
    if kind == 50:
        return _FORTUNA_KO_DESCS[(50, 1)]
    rid_s = str(iid)
    tbl = _reward_desc_tables()
    order = (('imp_short', 'item_short', 'imp_long', 'item_long') if kind == 23
             else ('item_short', 'imp_short', 'item_long', 'imp_long'))
    for bucket in order:
        text = tbl[bucket].get(rid_s)
        if text:
            return text
    if kind == 23:
        return '소환이나 교환에 사용할 수 있는 특별한 티켓입니다.'
    return '포르투나 보상으로 획득할 수 있는 아이템입니다.'


def _reward_label(kind: int, rid: int) -> str:
    rid_s = str(rid)
    if kind == 50:
        return '라피스'
    tbl = _reward_name_tables()
    if kind == 10:
        return tbl['units'].get(rid_s) or ('유닛 #' + rid_s)
    if kind == 20:
        return tbl['items'].get(rid_s) or tbl['imp'].get(rid_s) or ('아이템 #' + rid_s)
    if kind == 23:
        return tbl['items'].get(rid_s) or tbl['imp'].get(rid_s) or ('소환 티켓 #' + rid_s)
    return tbl['items'].get(rid_s) or tbl['imp'].get(rid_s) or ('보상 #' + rid_s)


def projected_rewards(player, arg: str, mission_row=None) -> dict:
    del mission_row
    parts = str(arg).split(':')
    area = parts[0] if parts else ''
    sel_lv = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
    gambit_bonus = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    unit_bonus = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
    s = season_for_area(area)
    if not s:
        return {'ok': 0, 'error': 'unknown CoW area ' + str(area)}
    season_no = int(s.get('cow_season') or 1)
    level = max(1, min(99, sel_lv)) if sel_lv > 0 else _player_level(player, season_no)
    best_lv = _player_best_level(player, season_no)
    tier = tier_for_level(level)
    levels = s.get('levels') or {}

    # Order: current selected level first, then upcoming milestone levels up to 99,
    # then earlier levels in current tier so the player sees full obtainable rewards.
    all_lvs = sorted(int(k) for k in levels.keys() if str(k).isdigit())
    ordered_lvs: list[int] = []
    if level in all_lvs:
        ordered_lvs.append(level)
    for lv in all_lvs:
        if lv > level:
            ordered_lvs.append(lv)
    for lv in reversed(all_lvs):
        if lv < level and tier_for_level(lv) == tier:
            ordered_lvs.append(lv)

    rows: list[dict] = []
    for lv in ordered_lvs:
        entry = levels.get(str(lv)) or {}
        for rw in (entry.get('rewards') or []):
            kind = int(rw.get('kind') or 0)
            rid = int(rw.get('id') or 0)
            cnt = int(rw.get('count') or 1)
            rows.append({
                'level': lv,
                'name': _reward_label(kind, rid),
                'count': cnt,
                'claimed': 1 if lv <= best_lv else 0,
            })
            if len(rows) >= 32:
                break
        if len(rows) >= 32:
            break

    obnixus_id = int(s.get('obnixus_id') or 0)
    if obnixus_id > 0:
        rows.insert(0, {
            'level': level,
            'name': _reward_label(20, obnixus_id),
            'count': max(1, tier * 20),
            'claimed': 0,
            'clear_drop': 1,
        })

    return {
        'ok': 1,
        'area': str(area),
        'season': season_no,
        'level': level,
        'tier': tier,
        'best_level': best_lv,
        'title': '획득 가능 보상 (Lv.%d · 단계 %d)' % (level, tier),
        'items': rows,
        # Official GL TfaBonusRewardsViewScene mode 2 (single selected echelon).
        'mode': 2,
        'echelon': tier,
        'tier_range': TIER_RANGES.get(tier, ''),
        'gambit_bonus': gambit_bonus,
        'unit_bonus': unit_bonus,
        'fortuna_items': fortuna_preview(tier, unit_bonus, gambit_bonus),
        'fortuna_info_ko': ('단계별로 획득 가능한 보상이 다릅니다.\n'
                            '여기에 표시된 드롭률은 단계를 클리어한 후\n'
                            '획득 가능한 세 가지 포르투나 보상 중 하나로\n'
                            '등장할 확률입니다.'),
    }


# --- M3-A (r7u65): tfa_end/tfa_fix/tfa_resume server settle + CoW score ---
# Score spec (official GL result screen, 8 items; documented fixed table):
#   quest_clear        flat 50,000pt on victory (any tier)
#   max_damage_turn    linear to 30,000pt at 2,500,000,000 damage in one turn
#   weakness_hits      1,700pt per hit, capped 10,000pt (reached at 6 hits)
#   turns              10,000pt at <=10 turns, -1,000pt per extra turn (floor 0)
#   max_chain          100pt per chain, capped 10,000pt (100 chains)
#   final_morale       linear to 10,000pt at morale_max (raw 0..20000 scale)
#   morale_gained      1pt per point gained, capped 30,000pt
#   step_level_bonus   tier table below + (level-1)*100pt (Echelon 1 Lv.1 = 1,000pt, measured on official GL)
# Challenge (gambit) bonus: score_bonus_permyriad multiplies the item sum
# (1000 = x1.0; upstream gambit_bonuses uses 1000 + 10 * sum(pct)).
COW_SCORE_QUEST_CLEAR = 50000
COW_SCORE_MAX_DAMAGE_TURN = 2500000000
COW_SCORE_MAX_DAMAGE_MAX = 30000
COW_SCORE_WEAK_PER_HIT = 1700
COW_SCORE_WEAK_MAX = 10000
COW_SCORE_TURN_BASE = 10000
COW_SCORE_TURN_FREE = 10
COW_SCORE_TURN_PENALTY = 1000
COW_SCORE_CHAIN_PER = 100
COW_SCORE_CHAIN_MAX = 10000
COW_SCORE_FINAL_MORALE_MAX = 10000
COW_SCORE_MORALE_GAINED_MAX = 30000
# S31-S34 Echelon 5 ANOTHER Chance Time clear bonus (added after challenge multiplier).
COW_SCORE_CHANCE_TIME_BONUS = 10000
COW_ANOTHER_SEASONS = (31, 32, 33, 34)
COW_ANOTHER_ECHELON = 5


def _cow_flag_true(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ('1', 'true', 'yes')
    if isinstance(value, (int, float)):
        return value != 0
    return bool(value)


def _cow_another_score_scope(season, tier, chance_time_clear) -> bool:
    """True only for S31-S34 Echelon 5 with the Chance Time clear flag."""
    if not _cow_flag_true(chance_time_clear):
        return False
    try:
        season_i = int(season)
        tier_i = int(tier)
    except (TypeError, ValueError):
        return False
    seasons = COW_ANOTHER_SEASONS
    echelon = COW_ANOTHER_ECHELON
    try:
        try:
            from . import jp_battle_source as _jbs
        except ImportError:
            import jp_battle_source as _jbs
        seasons = tuple(getattr(_jbs, 'COW_ANOTHER_SEASONS', COW_ANOTHER_SEASONS))
        echelon = int(getattr(_jbs, 'COW_ANOTHER_ECHELON', echelon))
    except Exception:  # noqa: BLE001
        pass
    return tier_i == echelon and season_i in seasons
COW_STEP_TIER_BONUS = {1: 1000, 2: 6000, 3: 11000, 4: 16000, 5: 21000}
COW_STEP_PER_LEVEL = 100
# Total-grade thresholds on the (challenge-multiplied) total score.
COW_GRADE_THRESHOLDS = (('SSS', 150000), ('SS', 120000), ('S', 90000), ('A', 60000), ('B', 30000))
# Per-item grade by fraction of that item's own maximum.
COW_ITEM_GRADE_FRACTIONS = (('SSS', 0.90), ('SS', 0.75), ('S', 0.60), ('A', 0.40), ('B', 0.20))


def _cow_grade_for_fraction(frac: float) -> str:
    for grade, threshold in COW_ITEM_GRADE_FRACTIONS:
        if frac >= threshold:
            return grade
    return 'C'


def _cow_total_grade(total: int) -> str:
    for grade, threshold in COW_GRADE_THRESHOLDS:
        if total >= threshold:
            return grade
    return 'C'


def compute_cow_score(tier: int, level: int, max_dmg_turn: int = 0, weak_hits: int = 0,
                      max_chain: int = 0, turns: int = 0, final_morale: int = 0,
                      morale_gained: int = 0, morale_max: int = 20000,
                      score_bonus_permyriad: int = 1000,
                      season: int = 0, chance_time_clear: bool = False) -> dict:
    tier = max(1, min(5, int(tier)))
    level = max(1, min(99, int(level)))
    morale_max = max(1, int(morale_max))
    step_max = COW_STEP_TIER_BONUS[tier] + (level - 1) * COW_STEP_PER_LEVEL
    turns_i = int(turns)
    rows = [
        ('quest_clear', '퀘스트 완료', COW_SCORE_QUEST_CLEAR, COW_SCORE_QUEST_CLEAR),
        ('max_damage_turn', '1턴 최대 피해',
         min(COW_SCORE_MAX_DAMAGE_MAX, max(0, int(max_dmg_turn)) * COW_SCORE_MAX_DAMAGE_MAX // COW_SCORE_MAX_DAMAGE_TURN),
         COW_SCORE_MAX_DAMAGE_MAX),
        ('weakness_hits', '약점 속성 공격 횟수',
         min(COW_SCORE_WEAK_MAX, max(0, int(weak_hits)) * COW_SCORE_WEAK_PER_HIT), COW_SCORE_WEAK_MAX),
        ('turns', '완료 턴 수',
         0 if turns_i <= 0 else
         (COW_SCORE_TURN_BASE if turns_i <= COW_SCORE_TURN_FREE else
          max(0, COW_SCORE_TURN_BASE - (turns_i - COW_SCORE_TURN_FREE) * COW_SCORE_TURN_PENALTY)),
         COW_SCORE_TURN_BASE),
        ('max_chain', '최대 CHAIN 수',
         min(COW_SCORE_CHAIN_MAX, max(0, int(max_chain)) * COW_SCORE_CHAIN_PER), COW_SCORE_CHAIN_MAX),
        ('final_morale', '최종 사기',
         min(COW_SCORE_FINAL_MORALE_MAX, max(0, int(final_morale)) * COW_SCORE_FINAL_MORALE_MAX // morale_max),
         COW_SCORE_FINAL_MORALE_MAX),
        ('morale_gained', '총 사기 획득량',
         min(COW_SCORE_MORALE_GAINED_MAX, max(0, int(morale_gained))), COW_SCORE_MORALE_GAINED_MAX),
        ('step_level_bonus', '단계/레벨 보너스', step_max, step_max),
    ]
    items = []
    for key, name, score, maximum in rows:
        frac = (score / maximum) if maximum > 0 else 1.0
        items.append({'key': key, 'name': name, 'score': int(score), 'max': int(maximum),
                      'grade': _cow_grade_for_fraction(frac)})
    subtotal = sum(i['score'] for i in items)
    base_total = subtotal * max(0, int(score_bonus_permyriad)) // 1000
    chance_time_bonus = 0
    if _cow_another_score_scope(season, tier, chance_time_clear):
        chance_time_bonus = COW_SCORE_CHANCE_TIME_BONUS
    total = base_total + chance_time_bonus
    return {'items': items, 'subtotal': subtotal, 'base_total': int(base_total),
            'challenge_bonus': max(0, int(base_total - subtotal)),
            'chance_time_bonus': int(chance_time_bonus),
            'total': int(total), 'grade': _cow_total_grade(int(total)),
            'tier': tier, 'level': level, 'score_bonus_permyriad': int(score_bonus_permyriad)}


def draw_fortuna(tier: int, drop_bonus_permyriad: int = 1000, randbelow=None) -> list[dict]:
    """Draw 3 Fortuna candidates without replacement (weighted, fortuna_rewards.json).

    Mirrors upstream exvius_fortuna.draw(): sequential weighted picks over the
    shrinking pool; count scales by drop_bonus_permyriad (1000 = as-is).
    `randbelow(total) -> int in [0, total)` defaults to secrets.randbelow;
    tests inject random.Random().randbelow.
    """
    if randbelow is None:
        import secrets
        randbelow = secrets.randbelow
    policy = _fortuna_policy()
    pool = list((policy.get('tiers') or {}).get(str(max(1, min(5, int(tier))))) or [])
    permyriad = max(0, int(drop_bonus_permyriad))
    out: list[dict] = []
    for _ in range(min(3, len(pool))):
        total_w = sum(int(r.get('weight') or 0) for r in pool)
        if total_w <= 0:
            break
        pick = randbelow(total_w)
        chosen = pool[-1]
        for row in pool:
            pick -= int(row.get('weight') or 0)
            if pick < 0:
                chosen = row
                break
        pool.remove(chosen)
        kind_s, iid_s, cnt_s = str(chosen.get('reward') or '0:0:1').split(':')[:3]
        kind, iid, base_cnt = int(kind_s), int(iid_s), int(cnt_s)
        count = max(1, base_cnt * permyriad // 1000)
        out.append({
            'name': _fortuna_name(kind, iid),
            'desc': _fortuna_desc(kind, iid),
            'kind': kind,
            'id': iid,
            'count': count,
            'base_count': base_cnt,
            'weight': int(chosen.get('weight') or 0),
            'is_rare': 1 if chosen.get('rare') else 0,
            'icon_no': _fortuna_icon_no(kind, iid),
            'icon_file': _fortuna_icon_file(kind, iid),
            'reward': '%d:%d:%d' % (kind, iid, count),
        })
    return out


def _tfa_pack_slots(slots: list[tuple[int, int, int, int]]) -> str:
    return ','.join('%d:%d:%d-%d' % (k, i, c, f) for k, i, c, f in slots)


def _tfa_parse_slots(text) -> list[tuple[int, int, int, int]]:
    import re
    out = []
    for tok in str(text or '').split(','):
        m = re.fullmatch(r'(\d+):(\d+):(\d+)-([01])', tok.strip())
        if m:
            out.append(tuple(int(g) for g in m.groups()))
    return out


def _tfa_enrich_slot(slot: tuple[int, int, int, int]) -> dict:
    kind, iid, count, flag = slot
    icon_file = _fortuna_icon_file(kind, iid)
    return {'kind': kind, 'id': iid, 'count': count, 'is_rare': int(flag), 'rare': int(flag),
            'name': _fortuna_name(kind, iid), 'desc': _fortuna_desc(kind, iid),
            'icon_no': _fortuna_icon_no(kind, iid),
            'icon_file': icon_file, 'icon': icon_file,
            'reward': '%d:%d:%d' % (kind, iid, count)}


def _tfa_mission_info(mid):
    """(season_dict, season_no, tier) for a served CoW mission id, else None."""
    mid_s = str(mid)
    for s in (_doc().get('seasons') or {}).values():
        for t in (s.get('tiers') or []):
            if str(t.get('served_mission_id') or '') == mid_s:
                return s, int(s.get('cow_season') or 0), int(t.get('tier') or 1)
    return None


def _tfa_tier_level_range(tier: int) -> tuple[int, int]:
    tier = max(1, min(5, int(tier)))
    return {1: (1, 19), 2: (20, 39), 3: (40, 59), 4: (60, 79), 5: (80, 99)}[tier]


def _tfa_map(player) -> dict:
    data = getattr(player, 'data', None)
    if not isinstance(data, dict):
        return {}
    values = data.get('cow_tfa')
    if not isinstance(values, dict):
        values = {}
        data['cow_tfa'] = values
    return values


def _tfa_stashed_gambit_pct(player, season_no: int) -> int:
    try:
        return max(0, int((player.data.get('cow_tfa_gambit_bonus') or {}).get(str(season_no), 0) or 0))
    except Exception:
        return 0


def _valid_cow_gambit_ids(season_no: int, raw_csv, level=None,
                          max_points=None) -> list[int]:
    """Parse/validate the cow_rfm4/cow_depart 5th field: comma-separated gambit ids.

    Only gambits belonging to this season's event master (and whose min_tier is
    unlocked by `level`, when given) are accepted. Order-preserving dedupe,
    max 16 selections, and optional point-budget filtering.
    """
    out: list[int] = []
    seen: set[int] = set()
    try:
        season_i = int(season_no)
        tbl = _gambit_tables()
    except Exception:
        return out
    mst = tbl.get('mst') or {}
    event_id = str(7100000 + season_i - 1)
    if level is not None:
        try:
            max_tier = tier_for_level(level)
        except (TypeError, ValueError):
            return out
    else:
        max_tier = None
    allowed: set[str] = set()
    for row in (tbl.get('evt') or {}).get(event_id, ()):
        try:
            min_tier = int(row.get('d4d924eb') or 0)
        except (TypeError, ValueError):
            continue
        if max_tier is not None and min_tier > max_tier:
            continue
        for tok in str(row.get('i1kVPwjL') or '').split(','):
            tok = tok.strip()
            if tok and tok.isascii() and tok.isdigit():
                allowed.add(str(int(tok)))
    points_limit = None
    if max_points is not None:
        try:
            points_limit = int(max_points)
        except (TypeError, ValueError):
            points_limit = None
    used_points = 0
    for tok in str(raw_csv or '').split(','):
        tok = tok.strip()
        if not tok or not tok.isascii() or not tok.isdigit():
            continue
        gid_i = int(tok)
        if gid_i <= 0 or gid_i in seen:
            continue
        gid_s = str(gid_i)
        if gid_s not in allowed or gid_s not in mst:
            continue
        if points_limit is not None:
            try:
                cost = int(mst[gid_s].get('Yc8Mm6y7') or 0)
            except (TypeError, ValueError):
                cost = 0
            if used_points + cost > points_limit:
                continue
            used_points += cost
        seen.add(gid_i)
        out.append(gid_i)
        if len(out) >= 16:
            break
    return out


_COW_GAMBIT_SYNC_NAME = 'cow_gambit_sync.txt'


def _cow_gambit_sync_path():
    """Runtime `<files>/exvius/cow_gambit_sync.txt` (same dir C reads via exvkr_exvius_dir)."""
    sf = _state_file_path()
    if not sf:
        return None
    try:
        exvius_dir = os.path.dirname(os.path.dirname(os.path.abspath(sf)))
    except Exception:
        return None
    if os.path.basename(exvius_dir) != 'exvius' or not os.path.isdir(exvius_dir):
        return None
    return os.path.join(exvius_dir, _COW_GAMBIT_SYNC_NAME)


def _write_cow_gambit_sync(season, area, ids) -> None:
    """Atomically publish the active CoW gambit selection for the C client."""
    path = None
    tmp = None
    try:
        path = _cow_gambit_sync_path()
        if not path:
            return
        season_i = int(season)
        area_i = int(str(area).strip())
        clean: list[str] = []
        seen: set[int] = set()
        for val in (ids or []):
            try:
                gid = int(val)
            except (TypeError, ValueError):
                continue
            if gid <= 0 or gid in seen:
                continue
            seen.add(gid)
            clean.append(str(gid))
        line = 'season=%d;area=%d;ids=%s\n' % (season_i, area_i, ','.join(clean))
        tmp = '%s.%d.tmp' % (path, os.getpid())
        with open(tmp, 'w', encoding='ascii', newline='\n') as fh:
            fh.write(line)
        os.replace(tmp, path)
        tmp = None
    except Exception as exc:
        print('JP: [COW_GAMBIT] sync write failed path=%r season=%r area=%r err=%r'
              % (path, season, area, exc), flush=True)
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass


def _store_cow_gambit_ids(player, gambit_ids, season_no=None, area=None) -> None:
    try:
        data = getattr(player, 'data', None)
        if not isinstance(data, dict):
            return
        ids = [int(x) for x in (gambit_ids or [])]
        changed = data.get('cow_tfa_gambit_ids') != ids
        data['cow_tfa_gambit_ids'] = ids
        if season_no is not None:
            if data.get('cow_tfa_gambit_season') != int(season_no):
                data['cow_tfa_gambit_season'] = int(season_no)
                changed = True
        if area is not None:
            if data.get('cow_tfa_gambit_area') != str(area):
                data['cow_tfa_gambit_area'] = str(area)
                changed = True
        if changed:
            _mark_dirty(player)
        if season_no is not None and area is not None:
            _write_cow_gambit_sync(season_no, area, ids)
    except Exception as exc:
        print('JP: [COW_GAMBIT] store failed season=%r area=%r ids=%r err=%r'
              % (season_no, area, gambit_ids, exc), flush=True)


def _parse_gambit_ids_field(parts: list[str], season_no: int, level=None) -> list[int] | None:
    # None = request carried no 5th field (caller decides preserve vs clear);
    # [] = explicit empty/zero-option field.
    if len(parts) <= 4:
        return None
    return _valid_cow_gambit_ids(season_no, parts[4], level=level)


def _tfa_gambit_permyriads(player, season_no: int, gambit_ids) -> tuple[int, int]:
    """(score_permyriad, drop_permyriad) from explicit gambit ids, else the
    depart-stashed gambit bonus pct (client only tracks the summed pct)."""
    raw_ids = [str(g).strip() for g in (gambit_ids or []) if str(g).strip()]
    if raw_ids:
        tbl = _gambit_tables()
        event_id = str(7100000 + int(season_no) - 1)
        score_pct = drop_pct = 0
        for gid_i in _valid_cow_gambit_ids(season_no, ','.join(raw_ids)):
            row = tbl['mst'].get(str(gid_i))
            if row:
                score_pct += _cow_gambit_score_bonus(event_id, gid_i, row.get('b9ee82af'))
                drop_pct += int(row.get('eda4d200') or 0)
        return 1000 + 10 * score_pct, 1000 + 10 * drop_pct
    pct = _tfa_stashed_gambit_pct(player, season_no)
    return 1000 + 10 * pct, 1000


def _tfa_settlement_key(mid, attempt) -> str:
    seq = None
    if isinstance(attempt, dict):
        seq = attempt.get('sequence')
        if seq is None or seq == '':
            seq = attempt.get('attempt_id')
    # r7u67: explicit None/'' checks, not truthiness, so sequence=0 keeps
    # its own 'mid:0' key instead of collapsing onto the bare mid key.
    return '%s:%s' % (str(mid), seq) if seq is not None and seq != '' else str(mid)


def _tfa_stats_gambit_ids(stats):
    if not isinstance(stats, dict):
        return None
    if stats.get('gambits') is not None:
        return stats.get('gambits')
    if stats.get('gambits_csv'):
        return str(stats['gambits_csv']).split(',')
    return None


def _tfa_consume_gambit_stash(player, season_no: int) -> None:
    """Pop the depart-stashed gambit bonus after a victory settles, so a
    retry never reuses the previous battle's stash."""
    try:
        stash = player.data.get('cow_tfa_gambit_bonus')
        if isinstance(stash, dict):
            stash.pop(str(season_no), None)
    except Exception:
        pass


def _tfa_apply_stats(player, state: dict, stats: dict) -> None:
    season_no = int(state.get('season') or 0)
    tier = int(state.get('tier') or 1)
    level = int(state.get('level') or 1)
    gambit_ids = _tfa_stats_gambit_ids(stats)
    score_pm, drop_pm = _tfa_gambit_permyriads(player, season_no, gambit_ids)
    score = compute_cow_score(
        tier, level,
        max_dmg_turn=int(stats.get('max_dmg_turn') or 0),
        weak_hits=int(stats.get('weak_hits') or 0),
        max_chain=int(stats.get('max_chain') or 0),
        turns=int(stats.get('turns') or 0),
        final_morale=int(stats.get('final_morale') or 0),
        morale_gained=int(stats.get('morale_gained') or 0),
        score_bonus_permyriad=score_pm,
        season=season_no,
        chance_time_clear=_cow_flag_true(stats.get('chance_time_clear')))
    state['score'] = score
    state['stats'] = {k: stats.get(k) for k in
                      ('max_dmg_turn', 'weak_hits', 'max_chain', 'turns', 'final_morale', 'morale_gained', 'dead_count')}
    state['scored'] = True
    total = int(score['total'])
    prev_best = int(state.get('best_score') or 0)
    state['is_new_best'] = total > prev_best
    state['best_score'] = max(prev_best, total)
    prev_best_level = _player_best_level(player, season_no)
    state['level_unlocked'] = level > prev_best_level
    # r7u73: echelon (tier) unlock = first clear reaching this tier's level
    # floor (or the very first best_level ever recorded this season).
    _elo, _ehi = _tfa_tier_level_range(tier)
    state['echelon_unlocked'] = bool(state['level_unlocked'] and
                                     (prev_best_level <= 0 or prev_best_level < _elo))
    if level > prev_best_level:
        best_map = _cow_data_map(player, 'cow_best_level')
        best_map[str(season_no)] = level
    _tfa_consume_gambit_stash(player, season_no)
    _mark_dirty(player)


def tfa_end_settle(player, mid, attempt, stats=None):
    """Settle a CoW victory: Fortuna candidates + score/single best update.

    Idempotent per settlement key (mid:attempt-sequence). Level/first-clear/
    repeat rewards stay solely owned by jp_compat.award_cow_clear_rewards;
    this only draws candidates, computes the score once stats arrive, and
    updates best_score / cow_best_level[season]. Returns the season state
    dict (player.data['cow_tfa'][season]) or None when not a CoW mission.
    """
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return None
    info = _tfa_mission_info(mid)
    if info is None:
        return None
    _season, season_no, tier = info
    lo, hi = _tfa_tier_level_range(tier)
    level = max(lo, min(hi, _player_level(player, season_no)))
    key = _tfa_settlement_key(mid, attempt)
    tfa = _tfa_map(player)
    state = tfa.get(str(season_no))
    if not isinstance(state, dict):
        state = {}
        tfa[str(season_no)] = state
    settlements = state.setdefault('settlements', [])
    if 'drawn_keys' not in state:
        # Pre-r7u66 saves: every previously settled key was already drawn
        # once (snapshot taken before the current key is appended).
        state['drawn_keys'] = list(settlements)
    drawn_keys = state['drawn_keys']
    if key not in settlements:
        settlements.append(key)
    if 'last_result_key' not in state and state.get('settlement_key'):
        state['last_result_key'] = state['settlement_key']
        state['last_stats_applied'] = bool(state.get('scored'))
    state.setdefault('best_score', 0)
    if key not in drawn_keys:
        # First sight of this victory key: draw its Fortuna candidates
        # exactly once. Result/score tracking below is kept separate from
        # the candidate queue, so a still-unpicked pending batch never
        # blocks later victories from being scored.
        drawn_keys.append(key)
        _score_pm, drop_pm = _tfa_gambit_permyriads(
            player, season_no, _tfa_stats_gambit_ids(stats))
        drawn = draw_fortuna(tier, drop_pm)
        candidate_str = _tfa_pack_slots([(c['kind'], c['id'], c['count'], c['is_rare']) for c in drawn])
        if state.get('pending') and not state.get('claimed') and state.get('candidates'):
            # A batch is still unpicked: queue this clear's candidates
            # (upstream candidate_queue semantics).
            state.setdefault('queue', []).append(candidate_str)
        else:
            if state.get('claimed'):
                state.update(slots='', last_choice='', queue=[], slot_granted=[])
            state.update(candidates=candidate_str, pending=True, claimed=False, selection=True)
        state.update(season=season_no, mid=str(mid), tier=tier, level=level, settlement_key=key,
                     scored=False, score=None, is_new_best=False, level_unlocked=False,
                     echelon_unlocked=False,
                     drop_bonus_permyriad=drop_pm)
        if stats is None:
            # cow_mission_end_credit already verified completed&&cleared.
            state['credit_key'] = key
    else:
        state.update(season=season_no, mid=str(mid), tier=tier, level=level, settlement_key=key)
    if state.get('last_result_key') != key:
        state['last_result_key'] = key
        state['last_result'] = {'mid': str(mid), 'season': season_no, 'tier': tier,
                                'level': level, 'key': key}
        state['last_stats_applied'] = False
        state['scored'] = False
    if stats and not state.get('last_stats_applied'):
        state.update(season=season_no, tier=tier, level=level)
        _tfa_apply_stats(player, state, stats)
        state['last_stats_applied'] = True
    _persist_player(player)
    return state


# GL Fortuna reward -> JP grantable id. JP IMPORTANT counterparts exist for
# the three NV EX tickets (160/170/180, icon ids 600000160/... — the same
# mapping _FORTUNA_ICON_FILES documents); every other GL id is already
# JP-grantable as-is (kind 20 pearls/EX coin bank through the bag projection
# exactly like jp_compat.award_cow_clear_rewards grants them).
_FORTUNA_GL_TO_JP = {
    (23, 110160): (23, 160),
    (23, 110170): (23, 170),
    (23, 110180): (23, 180),
}


def _normalize_fortuna_reward(kind: int, iid: int) -> tuple[int, int]:
    return _FORTUNA_GL_TO_JP.get((kind, iid), (kind, iid))


def _tfa_payload(state: dict, mid) -> dict:
    season_doc, season_no, tier = _tfa_mission_info(mid) or ({}, int(state.get('season') or 0), int(state.get('tier') or 1))
    name = str(season_doc.get('name_ko') or '')
    score = state.get('score') or {}
    score_items = score.get('items') or []
    score_total = int(score.get('total') or 0)
    step_level_bonus = int(next(
        (int(item.get('score') or 0) for item in score_items
         if isinstance(item, dict) and item.get('key') == 'step_level_bonus'),
        0,
    ))
    items_sum = sum(int(item.get('score') or 0) for item in score_items if isinstance(item, dict))
    chance_time_bonus = int(score.get('chance_time_bonus') or 0)
    if 'challenge_bonus' in score:
        challenge_bonus = max(0, int(score.get('challenge_bonus') or 0))
    else:
        raw_base = score.get('base_total')
        base_total = int(raw_base) if raw_base is not None else max(0, score_total - chance_time_bonus)
        challenge_bonus = max(0, base_total - items_sum)
    return {
        'ok': 1,
        'mid': int(str(mid)) if str(mid).isdigit() else 0,
        'season': season_no,
        'tier': int(state.get('tier') or tier),
        'level': int(state.get('level') or 1),
        'boss_name': boss_display_name(season_doc, int(state.get('tier') or tier),
                                       name.split(':', 1)[-1].replace('(GL)', '').strip()),
        'dungeon_name': name,
        'score_items': score_items,
        'score_total': score_total,
        'step_level_bonus': step_level_bonus,
        'challenge_bonus': challenge_bonus,
        'chance_time_bonus': chance_time_bonus,
        'stats': dict(state.get('stats') or {}),
        'grade': str(score.get('grade') or ''),
        'best_score': int(state.get('best_score') or 0),
        'is_new_best': 1 if state.get('is_new_best') else 0,
        'level_unlocked': 1 if state.get('level_unlocked') else 0,
        'echelon_unlocked': 1 if state.get('echelon_unlocked') else 0,
        'pending': 1 if state.get('pending') else 0,
        'claimed': 1 if state.get('claimed') else 0,
        'candidates': [_tfa_enrich_slot(s) for s in _tfa_parse_slots(state.get('candidates'))],
        'slots': [_tfa_enrich_slot(s) for s in _tfa_parse_slots(state.get('slots'))],
        'cand_count': len(_tfa_parse_slots(state.get('candidates'))),
        'slots_count': len(_tfa_parse_slots(state.get('slots'))),
        'queue_count': len(state.get('queue') or []),
        'granted': sum(1 for f in (state.get('slot_granted') or []) if f),
    }


def _tfa_current_attempt(player, mid) -> dict:
    try:
        attempt = (player.data.get('exvius_repeat') or {}).get('attempt') or {}
    except Exception:
        return {}
    return attempt if isinstance(attempt, dict) and str(attempt.get('mid') or '') == str(mid) else {}


def tfa_end(player, arg: str, mission_row=None) -> dict:
    """cow_tfa_end:<mid>:<max_dmg_turn>:<weak_hits>:<max_chain>:<turns>:
    <final_morale>:<morale_gained>:<dead_count>:<gambits_csv>"""
    del mission_row
    parts = str(arg).split(':')
    mid = parts[0] if parts else ''
    if mid not in _cow_mission_ids():
        return {'ok': 0, 'error': 'not a CoW mission ' + str(mid)}

    def _num(i):
        try:
            return int(parts[i]) if len(parts) > i and str(parts[i]).lstrip('-').isdigit() else 0
        except (TypeError, ValueError):
            return 0

    # Backward-compatible optional tail after <gambits_csv>: C appends the S31-S33
    # Echelon 5 Chance Time clear flag as a trailing token (e.g. ...:<dead>:ct=1).
    # Legacy 8-field strings (and tokens without the flag) parse as False.
    chance_time_clear = False
    tail = list(parts[8:]) if len(parts) > 8 else []
    if tail:
        last = str(tail[-1]).strip().lower()
        if last in ('ct=0', 'ct=1'):
            tail.pop()
            chance_time_clear = (last == 'ct=1')
    stats = {
        'max_dmg_turn': _num(1), 'weak_hits': _num(2), 'max_chain': _num(3),
        'turns': _num(4), 'final_morale': _num(5), 'morale_gained': _num(6),
        'dead_count': _num(7),
        'gambits_csv': ':'.join(tail),
        'chance_time_clear': chance_time_clear,
    }
    # Strict server-side victory check (read-only peek: a rejected call
    # must not create/mutate any state). Accept only a completed&&cleared
    # attempt for this mid, or a key cow_mission_end_credit approved.
    # r7u69: condition matches the on-device exvius_repeat.attempt schema
    # exactly (complete_attempt records status='completed' + cleared=True
    # only on a real clear; defeat records cleared=False, retire never
    # completes) — do not loosen.
    attempt = _tfa_current_attempt(player, mid)
    cleared = attempt.get('status') == 'completed' and attempt.get('cleared') is True
    if not cleared:
        info = _tfa_mission_info(mid)
        peek = {}
        if info is not None and isinstance(getattr(player, 'data', None), dict):
            tfa_peek = player.data.get('cow_tfa') or {}
            if isinstance(tfa_peek, dict):
                peek = tfa_peek.get(str(info[1])) or {}
        key = _tfa_settlement_key(mid, attempt)
        cleared = bool(peek) and peek.get('last_result_key') == key \
            and peek.get('credit_key') == key
        if not cleared and not attempt:
            # r7u67: the attempt was lost (e.g. exvius_repeat emptied by a
            # later non-CoW battle) after cow_mission_end_credit approved
            # the clear. Fall back to the stored credit key when it is a
            # valid approval key for this mid, and synthesize an attempt
            # carrying its sequence so the settle recomputes the same key
            # (no second Fortuna draw). Mismatched-mid keys stay rejected.
            credit_key = peek.get('credit_key') or peek.get('last_result_key')
            if isinstance(credit_key, str) and \
                    (credit_key == str(mid) or credit_key.startswith('%s:' % str(mid))):
                cleared = True
                seq = credit_key[len(str(mid)) + 1:] if ':' in credit_key else ''
                attempt = {'mid': str(mid), 'sequence': seq}
    if not cleared:
        return {'ok': 0, 'reason': 'not_cleared'}
    state = tfa_end_settle(player, mid, attempt, stats)
    if state is None:
        return {'ok': 0, 'error': 'CoW settle unavailable for ' + str(mid)}
    return _tfa_payload(state, mid)


def tfa_fix(player, arg: str, mission_row=None) -> dict:
    """cow_tfa_fix:<mid>:<choice> — upstream tfa_fix grammar:
    ''=finalize+grant slots | 'k:i:c-f'=add slot | 'k:i:c-f,k:i:c-idx-f'=replace
    | 'skip'=discard pending selection."""
    del mission_row
    import re
    from collections import Counter
    mid, _sep, choice = str(arg).partition(':')
    if mid not in _cow_mission_ids():
        return {'ok': 0, 'error': 'not a CoW mission ' + str(mid)}
    info = _tfa_mission_info(mid)
    if info is None:
        return {'ok': 0, 'error': 'unknown CoW mission ' + str(mid)}
    _s, season_no, _t = info
    state = _tfa_map(player).get(str(season_no)) or {}
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return {'ok': 0, 'error': 'frozen player'}
    if not state.get('settlement_key'):
        return {'ok': 0, 'error': 'no settled TFA batch for mission'}
    if state.get('claimed'):
        return _tfa_payload(state, mid)
    if choice == 'skip':
        # r7u72 HIGH: skip discards ONLY the current candidate batch. Stored
        # slots and queued batches survive; the next queue entry is promoted
        # immediately. Only when candidates+queue are both empty AND no slot
        # is stored does the batch become claimed (terminal), so a stray
        # finalize can never re-grant skipped rewards.
        queue = list(state.get('queue') or [])
        slots = _tfa_parse_slots(state.get('slots'))
        if queue:
            state['candidates'] = queue.pop(0)
            state['queue'] = queue
            state['pending'] = True
        else:
            state['candidates'] = ''
            state['pending'] = False
            if not slots:
                state['claimed'] = True
                state['slot_granted'] = []
        state.update(selection=False, last_choice='skip')
        _persist_player(player)
        out = _tfa_payload(state, mid)
        out['skipped'] = 1
        return out
    if choice == '':
        # r7u72 HIGH: finalize only when the whole batch is fully stored —
        # no pending candidates, no queued batches, and >=1 stored slot.
        # A stray [보상 수령] tap must never grant while rewards are still
        # unselected; both rejections leave the state untouched.
        if _tfa_parse_slots(state.get('candidates')) or (state.get('queue') or []):
            return {'ok': 0, 'reason': 'pending_candidates'}
        slots = _tfa_parse_slots(state.get('slots'))
        if not slots:
            return {'ok': 0, 'reason': 'no_slots'}
        rows = []
        for kind, iid, count, _flag in slots:
            nkind, niid = _normalize_fortuna_reward(kind, iid)
            rows.append({'kind': nkind, 'id': niid, 'count': count})
        import jp_compat
        # Grant per slot and persist each success immediately: a retry
        # after a partial failure must never re-grant a landed slot.
        granted_flags = state.get('slot_granted')
        if not isinstance(granted_flags, list) or len(granted_flags) != len(rows):
            granted_flags = [False] * len(rows)
            state['slot_granted'] = granted_flags
        for idx, row in enumerate(rows):
            if granted_flags[idx]:
                continue
            granted = jp_compat._grant_v021_reward_list(player, [row])
            want = Counter({(row['kind'], row['id'], row['count']): 1})
            got = Counter((int(r['kind']), int(r['id']), int(r['count']))
                          for r in granted if isinstance(r, dict))
            if got != want:
                print('JP: cow tfa_fix grant mismatch mid=%s slot=%d want=%s got=%s'
                      % (mid, idx, dict(want), dict(got)), flush=True)
                _persist_player(player)
                out = _tfa_payload(state, mid)
                out.update(ok=0, error='grant mismatch')
                return out
            granted_flags[idx] = True
            state['slot_granted'] = granted_flags
            _persist_player(player)
        if not all(granted_flags):
            out = _tfa_payload(state, mid)
            out.update(ok=0, error='grant incomplete')
            return out
        state.update(claimed=True, pending=False, selection=False, candidates='')
        _persist_player(player)
        return _tfa_payload(state, mid)
    if choice == state.get('last_choice') and not state.get('pending'):
        return _tfa_payload(state, mid)
    if not state.get('pending'):
        return {'ok': 0, 'error': 'no pending candidate batch'}
    capacity = int((_fortuna_policy() or {}).get('slots') or 4)
    slots = _tfa_parse_slots(state.get('slots'))
    if len(slots) > capacity:
        return {'ok': 0, 'error': 'obtained slots exceed capacity'}
    pieces = choice.split(',')
    if len(pieces) not in (1, 2):
        return {'ok': 0, 'error': 'invalid TFA replacement'}
    new = _tfa_parse_slots(pieces[0])
    candidates = _tfa_parse_slots(state.get('candidates'))
    if len(new) != 1 or new[0] not in candidates:
        return {'ok': 0, 'error': 'reward is not a persisted server candidate'}
    if len(pieces) == 2:
        m = re.fullmatch(r'(\d+):(\d+):(\d+)-(\d+)-([01])', pieces[1].strip())
        if not m:
            return {'ok': 0, 'error': 'invalid replaced slot'}
        k, i, n, index, flag = (int(g) for g in m.groups())
        if index >= len(slots) or index >= capacity or slots[index] != (k, i, n, flag):
            return {'ok': 0, 'error': 'old provisional slot mismatch'}
        slots[index] = new[0]
    else:
        if len(slots) >= capacity:
            return {'ok': 0, 'error': 'TFA slots are full; replacement required'}
        slots.append(new[0])
    state.update(slots=_tfa_pack_slots(slots), candidates='', pending=False, last_choice=choice,
                 slot_granted=[])
    queue = state.get('queue') or []
    if queue:
        state['candidates'] = queue.pop(0)
        state['pending'] = True
    _persist_player(player)
    return _tfa_payload(state, mid)


def tfa_resume(player, arg: str, mission_row=None) -> dict:
    """cow_tfa_resume:<mid> — pending candidate/slot state lookup."""
    del mission_row
    mid = str(arg).split(':')[0]
    if mid not in _cow_mission_ids():
        return {'ok': 0, 'error': 'not a CoW mission ' + str(mid)}
    info = _tfa_mission_info(mid)
    if info is None:
        return {'ok': 0, 'error': 'unknown CoW mission ' + str(mid)}
    _s, season_no, _t = info
    state = _tfa_map(player).get(str(season_no)) or {}
    # r7u71: resume also covers stored-slots-only state (player left
    # scene 940009 with slots kept but no pending candidates).
    # r7u72 LOW: once the batch is claimed (finalized or fully skipped),
    # resume must NOT re-enter 940009 — the C handler only switches on
    # ok==1 && claimed==0.
    if state.get('claimed'):
        return {'ok': 0, 'reason': 'no_pending'}
    if (not state.get('pending') and not _tfa_parse_slots(state.get('slots'))
            and not (state.get('queue') or [])):
        return {'ok': 0, 'error': 'no persisted pending TFA candidates'}
    return _tfa_payload(state, mid)


def rename_party(player, arg: str, mission_row=None) -> dict:
    del mission_row
    if player is None:
        return {'ok': 0, 'error': 'no player'}
    raw = str(arg or '').replace('\r', '').replace('\n', '').strip()
    if not raw:
        return {'ok': 0, 'error': 'empty name'}
    name = raw[:24]
    party = _ensure_cow_party(player)
    d16 = _cow_deck(party)
    d16['name'] = name
    party['user_edited'] = True
    _persist_player(player)
    return {'ok': 1, 'name': name}


def handle(player, selection: str, mission_row=None) -> dict:
    import time

    t0 = time.perf_counter()
    try:
        if selection.startswith('cow_top:'):
            return top(player, selection[8:], mission_row)
        if selection.startswith('cow_md:'):
            return manage_difficulty(player, selection[7:], mission_row)
        if selection.startswith('cow_rfm4:'):
            return ready_for_mission(player, selection[9:], mission_row, True)
        if selection.startswith('cow_rfm:'):
            return ready_for_mission(player, selection[8:], mission_row)
        if selection.startswith('cow_depart:'):
            return depart(player, selection[11:], mission_row)
        if selection.startswith('cow_sync:'):
            return sync_party(player, selection[9:], mission_row)
        if selection.startswith('cow_rewards:'):
            return projected_rewards(player, selection[12:], mission_row)
        if selection.startswith('cow_name:'):
            return rename_party(player, selection[9:], mission_row)
        if selection.startswith('cow_tfa_end:'):
            return tfa_end(player, selection[12:], mission_row)
        if selection.startswith('cow_tfa_fix:'):
            return tfa_fix(player, selection[12:], mission_row)
        if selection.startswith('cow_tfa_resume:'):
            return tfa_resume(player, selection[15:], mission_row)
        return {'ok': 0, 'error': 'unknown CoW request ' + str(selection)}
    finally:
        try:
            print('JP: cow handle %s took %dus' % (str(selection).split(':', 1)[0], int((time.perf_counter() - t0) * 1e6)),
                  flush=True)
        except Exception:
            pass


COW_PARADE_DECK_ID = '16'
_COW_MISSION_IDS: set[str] | None = None


def _cow_mission_ids() -> set[str]:
    global _COW_MISSION_IDS
    if _COW_MISSION_IDS is None:
        mids: set[str] = set()
        for s in (_doc().get('seasons') or {}).values():
            for t in (s.get('tiers') or []):
                mid = str(t.get('served_mission_id') or '').strip()
                if mid:
                    mids.add(mid)
        _COW_MISSION_IDS = mids
    return _COW_MISSION_IDS


def install_cow_party_bridge(ps_mod=None, fp_mod=None, pl_mod=None) -> bool:
    if ps_mod is None:
        try:
            import player_state as ps_mod  
        except Exception:
            return False
    if fp_mod is None:
        try:
            import full_player as fp_mod  
        except Exception:
            fp_mod = None
    if pl_mod is None:
        try:
            import player as pl_mod  
        except Exception:
            pl_mod = None

    PS = ps_mod.PlayerState

    if not getattr(PS.special_party_groups, '_jp_cow_deck16_wrapped', False):
        orig_spg = PS.special_party_groups

        def _spg_cow(self, kind):
            out = orig_spg(self, kind)
            if str(kind) == '8' and isinstance(out, dict):
                cow = _ensure_cow_party(self)
                deck = _cow_deck(cow)
                cow_single = {
                    'decks': [deck],
                    'active_deck': int(COW_PARADE_DECK_ID),
                    'beast_decks': cow.get('beast_decks') or {},
                    'deck_equips': cow.get('deck_equips') or {},
                }
                did0 = str(deck.get('id', COW_PARADE_DECK_ID))
                try:
                    cow_single['active_deck'] = int(did0)
                except (TypeError, ValueError):
                    cow_single['active_deck'] = int(COW_PARADE_DECK_ID)
                drows = [dict(r, r21y0YzS=COW_PARADE_DECK_ID) for r in self._deck_rows(cow_single)]
                erows = [dict(r, r21y0YzS=COW_PARADE_DECK_ID) for r in self._equip_rows(cow_single)]
                bslots = list((cow.get('beast_decks') or {}).get(did0) or [0] * 6)
                bslots = [int(x or 0) for x in (bslots + [0] * 6)[:6]]
                brow = {'r21y0YzS': COW_PARADE_DECK_ID, 'XZ4Kh7Ic': ','.join(f'{i}:{bslots[i]}' for i in range(6))}
                for tag, add in (('GV7Ej6n0', drows), ('VE7KZ8CY', erows), ('qVX5Lab8', [brow])):
                    base = [r for r in (out.get(tag) or []) if not (isinstance(r, dict) and str(r.get('r21y0YzS')) == COW_PARADE_DECK_ID)]
                    out[tag] = base + add
            return out

        _spg_cow._jp_cow_deck16_wrapped = True
        PS.special_party_groups = _spg_cow

    if hasattr(PS, 'battle_party') and not getattr(PS.battle_party, '_jp_cow_wrapped', False):
        orig_bp = PS.battle_party

        def _bp_cow(self, mission_id):
            if str(mission_id) in _cow_mission_ids():
                party = _ensure_cow_party(self)
                out = dict(party)
                out['active_deck'] = int(COW_PARADE_DECK_ID)
                return out
            return orig_bp(self, mission_id)

        _bp_cow._jp_cow_wrapped = True
        PS.battle_party = _bp_cow

    return True
