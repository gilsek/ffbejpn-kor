from __future__ import annotations

import json
import os
import re

USER_INFO_TAG = "LhVz6aD2"
MESSAGE_TAG = "bCf65yoK"

MSG_TYPE_FIELD = "D8aznm56"
MSG_CMD_FIELD = "5oHZM9zK"
MSG_TEXT_FIELD = "Wk1v6upb"
MSG_URL_FIELD = "8o6GLMTw"
MSG_TYPE_ERROR = "1"
MSG_CMD_BACK = "2"

TRANSFER_CODE_FIELD = "c52MWCji"
TRANSFER_PASSWORD_FIELD = "D3fzIL1s"
TRANSFER_CODE = "123456789012"
DEFAULT_PASSWORD = "1234"
PASSWORD_RE = re.compile(r"[A-Za-z0-9]{4,12}")

EQUIP_GROW_EVENT_TAG = "1P4YjSbT"
EI_CATEGORIES = "h3N2ZU5Q"
EI_AREA_MISSION = "qhMKRz81"
EI_GROWING = "J1YX9kmM"
EI_PLAYING = "aXqD3i9J"
EI_BONUS_CATEGORIES = "93Y6evuT"
EI_TARGET_INFO = "7iJpH5zZ"
EI_RARE_MAP = "1Zsh27mS"
EQUIP_GROW_STATUS_TAG = "81kzGcgF"
ST_STATE = "ah9URJd7"
ST_ABILITY_FIXED = "cEVau7d8"
EQUIP_GROW_SNAPSHOT_TAG = "bvd6n4u2"
SNAPSHOT_KEY = "3KJpzuC5"

MISSION_KEY = "qo3PECw6"
MISSION_SUBTYPE = "gQR24kST"
MISSION_EQUIP_GROW = "6"
MISSION_AREA = "U9iHsau3"
EQUIP_ITEM_KEY = "J1YX9kmM"
EQUIP_CATEGORY = "8DZGF4Nn"
FALLBACK_EQUIP_GROW_MISSION = "7860101"

EXPLORE_REQUESTS = (
    "Tnkz60cb",
    "f8Q0BJVX",
    "FR4ISN7P",
    "t8Yd2Pcy",
    "XG3CwM1N",
)
TRANSFER_CODE_ISSUE = "crzI2bA5"
TRANSFER_CODE_CHECK = "CY89mIdz"
TRANSFER_EXECUTE = "oE5fmZN9"
ULTIMANIA_CODE_ISSUE = "D1gXmV3L"
DELETE_USER = "5Rsp7xM6"
EQUIP_GROW_ENTRY = "U8F0Q25i"
EQUIP_GROW_RESUME = "80R6BXUw"
EQUIP_GROW_FIX = "k8ew94DN"
MISSION_BREAK = "17LFJD0b"
SEARCH_GET_ITEM_INFO = "0D9mpGUR"

MISSING_ENDPOINTS = (
    ("DeleteUserRequest", "G7JwXnFK", "6E0Ia1Ss", "5Rsp7xM6"),
    ("UltimaniaCodeIssueRequest", "2D3yLWcW", "4ouG6AjK", "D1gXmV3L"),
    ("UserUnitStorageNameUpdateRequest", "vZPd0eTx", "S40FI37Q", "1ghJ8WpG"),
)

SEARCH_ITEM_REQ_TAG = "7KAG1f0L"
SEARCH_ITEM_RESP_TAG = "wsItm74h"
SEARCH_ITEM_ID_KEY = "tL6G9egd"
SEARCH_MISSION_INFO_KEY = "EaQgN15c"
DUNGEON_KEY = "U9iHsau3"
DUNGEON_KEY_ITEMS = "4TMf2Kjy"
AREA_KEY = "uv60hgDW"
OPEN_SWITCH_KEY = "juA0Z4m7"
MISSION_CLOSE_SWITCH = "1C7GDEv4"
CHALLENGE_REWARD = "dX6cor8j"
_SEARCH_ITEM_MAX_MISSIONS = 60


def _ack(spec):
    out = dict(spec) if isinstance(spec, dict) else {}
    out.setdefault(USER_INFO_TAG, [{}])
    return out


def _refuse(spec, text):
    out = _ack(spec)
    out[MESSAGE_TAG] = [{MSG_TYPE_FIELD: MSG_TYPE_ERROR, MSG_CMD_FIELD: MSG_CMD_BACK,
                         MSG_TEXT_FIELD: text, MSG_URL_FIELD: ""}]
    return out


def _first_row(req, group):
    rows = (req or {}).get(group) if isinstance(req, dict) else None
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        return rows[0]
    return {}


def explore_ack(spec, req):
    return _ack(spec)


def transfer_code_issue(spec, req):
    row = _first_row(req, USER_INFO_TAG)
    password = row.get(TRANSFER_PASSWORD_FIELD)
    if not (isinstance(password, str) and PASSWORD_RE.fullmatch(password)):
        password = DEFAULT_PASSWORD
    out = _ack(spec)
    out[USER_INFO_TAG] = [{TRANSFER_CODE_FIELD: TRANSFER_CODE,
                           TRANSFER_PASSWORD_FIELD: password}]
    return out


def transfer_code_check(spec, req):
    return _refuse(spec, "오프라인 버전에서는 데이터 인계를 이용할 수 없습니다.")


def transfer_execute(spec, req):
    return _refuse(spec, "오프라인 버전에서는 데이터 인계를 이용할 수 없습니다.")


def delete_user(spec, req):
    return _refuse(
        spec,
        "오프라인 버전에서는 이 메뉴로 데이터를 삭제할 수 없습니다.\n"
        "초기화는 앱 데이터 삭제 또는 세이브 관리를 이용해 주세요.",
    )


def ultimania_code_issue(spec, req):
    return _refuse(spec, "오프라인 버전에서는 얼티매니아 연동 코드를 발급할 수 없습니다.")


def _equip_grow_missions():
    import player_state as ps
    rows = ps._load_ndjson("F_MISSION_MST.ndjson", MISSION_KEY)
    floors = [(str(mid), row) for mid, row in rows.items()
              if isinstance(row, dict) and str(row.get(MISSION_SUBTYPE)) == MISSION_EQUIP_GROW]
    if not floors:
        return FALLBACK_EQUIP_GROW_MISSION
    area_786 = [mid for mid, row in floors if str(row.get(MISSION_AREA)) == "78601"]
    pool = area_786 or [mid for mid, _row in floors]
    return min(pool, key=int)


def _equip_grow_categories():
    import player_state as ps
    rows = ps._load_ndjson("F_EQUIP_ITEM_MST.ndjson").get("__rows__", [])
    values = {str(row.get(EQUIP_CATEGORY)) for row in rows if isinstance(row, dict)}
    return ",".join(str(v) for v in sorted(int(v) for v in values if v.isdigit()))


_EQUIP_GROW_CACHE = {}


def _equip_grow_derived():
    if not _EQUIP_GROW_CACHE:
        mission, categories = FALLBACK_EQUIP_GROW_MISSION, ""
        try:
            mission = _equip_grow_missions()
            categories = _equip_grow_categories()
        except (OSError, KeyError, ValueError):
            pass
        _EQUIP_GROW_CACHE["mission"] = mission
        _EQUIP_GROW_CACHE["categories"] = categories
    return _EQUIP_GROW_CACHE["mission"], _EQUIP_GROW_CACHE["categories"]


def _equip_grow_no_run(spec):
    mission, categories = _equip_grow_derived()
    out = _ack(spec)
    out[EQUIP_GROW_EVENT_TAG] = [{EI_CATEGORIES: categories,
                                  EI_AREA_MISSION: "0@" + mission,
                                  EI_GROWING: "", EI_PLAYING: "",
                                  EI_BONUS_CATEGORIES: "", EI_TARGET_INFO: "", EI_RARE_MAP: ""}]
    out[EQUIP_GROW_STATUS_TAG] = [{ST_STATE: "0", ST_ABILITY_FIXED: "1"}]
    out[EQUIP_GROW_SNAPSHOT_TAG] = [{SNAPSHOT_KEY: ""}]
    return out


def equip_grow_entry(spec, req):
    return _equip_grow_no_run(spec)


def equip_grow_resume(spec, req):
    return _equip_grow_no_run(spec)


def equip_grow_fix(spec, req):
    return _equip_grow_no_run(spec)


def mission_break(spec, req):
    return _ack(spec)


_SEARCH_ITEM_CACHE = {}


def _load_collapsed_missions():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jp_collapsed_missions.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return set(str(k) for k in (data.get("drop_to_keep") or {}))
    except (OSError, ValueError):
        return set()


def _switch_tokens(raw):
    seen = []
    for tok in str(raw or "").split(","):
        sw = tok.strip()
        if sw and sw != "0" and sw not in seen:
            seen.append(sw)
    return seen


def _extract_kind20_items(raw):
    for tok in str(raw or "").split(","):
        parts = tok.strip().split(":")
        if len(parts) >= 2 and parts[0] == "20" and parts[1].isdigit():
            yield parts[1]


def _load_monster_drop_map(missions, valid_missions):
    drop_map = {}
    try:
        import battle_content as bc
        src = bc._default_index_source()
        parts = src.load("F_MONSTER_PARTS_MST")
        groups = src.load("F_BATTLE_GROUP_MST")
        lottery = src.load("F_BATTLE_LOTTERY_MST")
        phases = src.load("F_MISSION_PHASE_MST")
    except Exception:  # noqa: BLE001 - standalone MST_DIR mode may omit battle_content
        return drop_map

    part_items = {}
    for row in parts:
        pid = str(row.get("xqartN26") or "")
        drops = str(row.get("9BetM2Ds") or "")
        if pid and drops:
            items = part_items.setdefault(pid, set())
            items.update(_extract_kind20_items(drops))

    group_items = {}
    for row in groups:
        gid = str(row.get("2fY1IomW") or "")
        items = part_items.get(str(row.get("xqartN26") or ""))
        if gid and items:
            group_items.setdefault(gid, set()).update(items)

    lot_items = {}
    for row in lottery:
        try:
            weight = int(row.get("ixDq7yJ8") or 0)
        except (TypeError, ValueError):
            weight = 0
        if weight <= 0:
            continue
        lid = str(row.get("c2gnh6Jd") or "")
        items = group_items.get(str(row.get("2fY1IomW") or ""))
        if lid and items:
            lot_items.setdefault(lid, set()).update(items)

    mission_items = {}
    phase_story_items = {}
    for row in phases:
        if str(row.get("gou39JeI") or "") != "2":
            continue
        mid_s = str(row.get("qo3PECw6") or "")
        items = lot_items.get(str(row.get("6uIYE15X") or ""))
        if not mid_s or not items:
            continue
        phase_story_items.setdefault(mid_s, set()).update(items)
        if mid_s in valid_missions:
            mission_items.setdefault(mid_s, set()).update(items)

    for gid, items in group_items.items():
        if len(gid) >= 9 and gid[:-2] in valid_missions:
            mission_items.setdefault(gid[:-2], set()).update(items)

    try:
        bind_path = os.path.join(os.path.dirname(os.path.abspath(bc.__file__)), "content", "field_group_bindings.json")
        with open(bind_path, encoding="utf-8") as fh:
            bdata = json.load(fh)
        for mid_s, gids in (bdata.get("missions") or {}).items():
            mid_key = str(mid_s)
            if mid_key in valid_missions:
                target = mission_items.setdefault(mid_key, set())
                for gid in gids:
                    target.update(group_items.get(str(gid), ()))
    except (OSError, ValueError):
        pass

    for mid_s in valid_missions:
        mrow = missions.get(mid_s) or {}
        if str(mrow.get("Y4VoF8yu") or "") != "2" or not mid_s[-2:].isdigit():
            continue
        dun = mid_s[:-2]
        for idx in range(1, int(mid_s[-2:])):
            story_mid = "%s%02d" % (dun, idx)
            inherited = mission_items.get(story_mid) or phase_story_items.get(story_mid)
            if inherited:
                mission_items.setdefault(mid_s, set()).update(inherited)

    for mid_s, items in mission_items.items():
        for iid in items:
            drop_map.setdefault(iid, set()).add(mid_s)
    return drop_map


def _load_treasure_map(valid_missions):
    treasure_map = {}
    try:
        import exvius_field_treasures as ft
        catalogue = ft.catalogue()
    except Exception:  # noqa: BLE001 - standalone MST_DIR mode may omit exvius_field_treasures
        return treasure_map

    mid_by_tid = {}
    fix_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jp_exploration_fix.json")
    try:
        with open(fix_path, encoding="utf-8") as fh:
            fix = json.load(fh)
        for rmid, tids in (fix.get("mission_treasures") or {}).items():
            for tid in tids:
                mid_by_tid.setdefault(str(tid), set()).add(str(rmid))
    except (OSError, ValueError):
        pass

    for tid, row in catalogue.items():
        if not isinstance(row, dict):
            continue
        tid_s = str(tid)
        mids = set(str(x) for x in (row.get("missions") or ([row["mission"]] if row.get("mission") else [])))
        mids.update(mid_by_tid.get(tid_s, ()))
        if len(tid_s) in (9, 10) and tid_s[:-2] in valid_missions:
            mids.add(tid_s[:-2])
        mids = {m for m in mids if m in valid_missions}
        if not mids:
            continue
        for iid in _extract_kind20_items(row.get("rewards")):
            treasure_map.setdefault(iid, set()).update(mids)
    return treasure_map


def _is_mission_open(mid_str, req_switches, player, switch_position_fn):
    if player is None:
        return not req_switches
    pdata = getattr(player, 'data', None)
    if not isinstance(pdata, dict):
        return not req_switches
    cleared = (pdata.get("progress") or {}).get("cleared_missions") or ()
    if mid_str in cleared:
        return True
    switches = getattr(player, 'switches', None)
    if not isinstance(switches, dict):
        switches = {}
    for sw in req_switches:
        pos = switch_position_fn(sw)
        if pos and pos[1] not in switches.get(pos[0], set()):
            return False
    return True


def _format_search_entries(item_entries, switches, player=None, switch_position_fn=None):
    pos_fn = switch_position_fn or (lambda _sw: None)
    ordered = sorted(
        item_entries,
        key=lambda e: (
            0 if e[0] == 0 else (0 if _is_mission_open(e[2], switches.get(e[2], ()), player, pos_fn) else 1),
            e[0],
            e[1],
        ),
    )
    tier0_count = sum(1 for e in ordered if e[0] == 0)
    kept = ordered[:max(tier0_count, _SEARCH_ITEM_MAX_MISSIONS)]
    return ",".join(e[2] for e in kept)


def _build_search_item_index():
    import player_state as ps

    collapsed = _load_collapsed_missions()
    missions = ps._load_ndjson("F_MISSION_MST.ndjson", MISSION_KEY)
    dungeons = ps._load_ndjson("F_DUNGEON_MST.ndjson", DUNGEON_KEY)
    areas = ps._load_ndjson("F_AREA_MST.ndjson", AREA_KEY)

    valid_missions = set()
    by_dungeon = {}
    switches = {}
    for mid, row in missions.items():
        if not isinstance(row, dict):
            continue
        mid_s = str(mid)
        if not mid_s or not mid_s.isdigit() or mid_s in collapsed or str(row.get(MISSION_CLOSE_SWITCH) or "") != "":
            continue
        valid_missions.add(mid_s)
        did = str(row.get(DUNGEON_KEY) or "")
        if did:
            by_dungeon.setdefault(did, set()).add(mid_s)
        drow = dungeons.get(did) or {}
        aid = str(drow.get(AREA_KEY) or "")
        arow = areas.get(aid) or {}
        req = []
        for src_row in (row, drow, arow):
            for sw in _switch_tokens(src_row.get(OPEN_SWITCH_KEY)):
                if sw not in req:
                    req.append(sw)
        switches[mid_s] = tuple(req)

    dungeon_map = {}
    for did, row in dungeons.items():
        if not isinstance(row, dict):
            continue
        ki = str(row.get(DUNGEON_KEY_ITEMS) or "")
        ms = by_dungeon.get(str(did)) if ki else None
        if not ms:
            continue
        for tok in ki.split(","):
            parts = tok.strip().split(":")
            if len(parts) >= 2 and parts[1].isdigit():
                dungeon_map.setdefault(parts[1], set()).update(ms)

    drop_map = _load_monster_drop_map(missions, valid_missions)
    treasure_map = _load_treasure_map(valid_missions)

    challenge_map = {}
    challenges = ps._load_ndjson("F_CHALLENGE_MST.ndjson")
    for row in challenges.get("__rows__", ()):
        if not isinstance(row, dict):
            continue
        mid = str(row.get(MISSION_KEY) or "")
        rew = str(row.get(CHALLENGE_REWARD) or "") if mid in valid_missions else ""
        if not rew:
            continue
        for iid in _extract_kind20_items(rew):
            challenge_map.setdefault(iid, set()).add(mid)

    by_item_mid = {}
    for tier, src_map in ((0, dungeon_map), (1, drop_map), (1, treasure_map), (2, challenge_map)):
        for iid, mids in src_map.items():
            target = by_item_mid.setdefault(iid, {})
            for mid_s in mids:
                if mid_s not in target or tier < target[mid_s]:
                    target[mid_s] = tier

    entries = {}
    out_map = {}
    for iid, mid_tiers in by_item_mid.items():
        entry_list = [(tier, int(mid_s), mid_s) for mid_s, tier in mid_tiers.items()]
        entries[iid] = entry_list
        out_map[iid] = _format_search_entries(entry_list, switches, player=None, switch_position_fn=ps.switch_position)
    return entries, switches, out_map


def _build_search_item_map():
    entries, switches, out_map = _build_search_item_index()
    _SEARCH_ITEM_CACHE["entries"] = entries
    _SEARCH_ITEM_CACHE["switches"] = switches
    _SEARCH_ITEM_CACHE["map"] = out_map
    return out_map


def _search_item_missions(item_id):
    if "entries" not in _SEARCH_ITEM_CACHE and "map" not in _SEARCH_ITEM_CACHE:
        try:
            entries, switches, out_map = _build_search_item_index()
            _SEARCH_ITEM_CACHE["entries"] = entries
            _SEARCH_ITEM_CACHE["switches"] = switches
            _SEARCH_ITEM_CACHE["map"] = out_map
        except (OSError, KeyError, ValueError):
            _SEARCH_ITEM_CACHE["entries"] = {}
            _SEARCH_ITEM_CACHE["switches"] = {}
            _SEARCH_ITEM_CACHE["map"] = {}
    item_s = str(item_id)
    if "entries" in _SEARCH_ITEM_CACHE and "switches" in _SEARCH_ITEM_CACHE:
        item_entries = _SEARCH_ITEM_CACHE["entries"].get(item_s)
        if not item_entries:
            return ""
        try:
            import ffbe_state
            player = getattr(ffbe_state.State, "player", None)
        except Exception:  # noqa: BLE001
            player = None
        try:
            import player_state as ps
            pos_fn = ps.switch_position
        except Exception:  # noqa: BLE001
            pos_fn = lambda _sw: None
        return _format_search_entries(item_entries, _SEARCH_ITEM_CACHE["switches"], player=player, switch_position_fn=pos_fn)
    return _SEARCH_ITEM_CACHE.get("map", {}).get(item_s, "")


def search_get_item_info(spec, req):
    row = _first_row(req, SEARCH_ITEM_REQ_TAG)
    item_id = str(row.get(SEARCH_ITEM_ID_KEY) or "")
    missions = _search_item_missions(item_id) if item_id else ""
    out = _ack(spec)
    out[SEARCH_ITEM_RESP_TAG] = [{SEARCH_ITEM_ID_KEY: item_id,
                                  SEARCH_MISSION_INFO_KEY: missions}]
    return out


HANDLERS = {
    **{rid: explore_ack for rid in EXPLORE_REQUESTS},
    TRANSFER_CODE_ISSUE: transfer_code_issue,
    TRANSFER_CODE_CHECK: transfer_code_check,
    TRANSFER_EXECUTE: transfer_execute,
    DELETE_USER: delete_user,
    ULTIMANIA_CODE_ISSUE: ultimania_code_issue,
    EQUIP_GROW_ENTRY: equip_grow_entry,
    EQUIP_GROW_RESUME: equip_grow_resume,
    EQUIP_GROW_FIX: equip_grow_fix,
    MISSION_BREAK: mission_break,
    SEARCH_GET_ITEM_INFO: search_get_item_info,
    "1YnQM4iB": lambda spec, req: _ack(spec),
    "1BpXP3Fs": lambda spec, req: _ack(spec),
    "ocP3A1FI": lambda spec, req: _ack(spec),
    "Uq4gcH1s": lambda spec, req: _ack(spec),
    "32YLaEmn": lambda spec, req: _refuse(spec, "오프라인 버전에서는 가챠 패널을 갱신할 수 없습니다."),
    "mI0Q2YhW": lambda spec, req: _refuse(spec, "오프라인 버전에서는 캠페인 코드를 이용할 수 없습니다."),
    "6PDhpa5T": lambda spec, req: _refuse(spec, "오프라인 버전에서는 외부 프로모션 보상을 이용할 수 없습니다."),
    "HtR8XF4e": lambda spec, req: _refuse(spec, "오프라인 버전에서는 길드 기능을 이용할 수 없습니다."),
    "P76LYXow": lambda spec, req: _refuse(spec, "오프라인 버전에서는 길드 기능을 이용할 수 없습니다."),
    "qj63QmHE": lambda spec, req: _refuse(spec, "오프라인 버전에서는 길드 기능을 이용할 수 없습니다."),
    "qAUzP3R6": lambda spec, req: _refuse(spec, "오프라인 버전에서는 인앱 결제를 이용할 수 없습니다."),
    "JsFd4b7j": lambda spec, req: _refuse(spec, "오프라인 버전에서는 인앱 결제를 이용할 수 없습니다."),
    "9mM3eXgi": lambda spec, req: _ack(spec),
    "L7K0ezU2": lambda spec, req: _ack(spec),
    "jSe80Gx7": lambda spec, req: _ack(spec),
    "BFf1nwh6": lambda spec, req: _ack(spec),
    "79EVRjeM": lambda spec, req: _ack(spec),
}


def _ko_refuse_text(reason: str) -> str:
    low = str(reason or "").lower()
    if "frozen" in low:
        return "현재 계정 상태에서는 이 작업을 수행할 수 없습니다."
    if "unknown units" in low or "party load" in low:
        return "저장된 파티의 유닛 중 보유하지 않거나 보관함에 있는 유닛이 있어 불러올 수 없습니다."
    if "party" in low:
        return "저장된 파티를 처리할 수 없습니다."
    if "friend" in low:
        return "오프라인 버전에서는 해당 친구 요청을 처리할 수 없습니다."
    if "board" in low or "arena" in low or "ranking" in low:
        return "아레나 요청을 처리할 수 없습니다."
    if "carry" in low:
        return "휴대품 설정을 갱신할 수 없습니다."
    if "panel" in low or "comeback" in low:
        return "보상을 수령할 수 없는 상태입니다."
    return "요청을 처리할 수 없습니다."


def _patch_upstream_refuse():
    import ffbe_state as fs

    def _make_safe_refuse(prefix: str):
        def _safe_refuse(spec, reason):
            fs._note(prefix + str(reason))
            if isinstance(spec, dict) and spec:
                return dict(spec)
            return {
                USER_INFO_TAG: [{}],
                MESSAGE_TAG: [{
                    MSG_TYPE_FIELD: MSG_TYPE_ERROR,
                    MSG_CMD_FIELD: MSG_CMD_BACK,
                    MSG_TEXT_FIELD: _ko_refuse_text(reason),
                    MSG_URL_FIELD: "",
                }],
            }

        _safe_refuse._jp_nonempty_refuse_wrapped = True
        return _safe_refuse

    for mod_name, prefix in (
        ("exvius_actions_expedition", "expedition actions: "),
        ("exvius_actions_arena", "arena/social: refused: "),
    ):
        try:
            mod = __import__(mod_name)
        except ImportError:
            continue
        cur = getattr(mod, "_refuse", None)
        if callable(cur) and not getattr(cur, "_jp_nonempty_refuse_wrapped", False):
            mod._refuse = _make_safe_refuse(prefix)


def _inject_missing_endpoints(by_reqid, by_token):
    for cls, token, enc, reqid in MISSING_ENDPOINTS:
        entry = {"url_token": token, "encode_key": enc, "request_id": reqid, "class": cls}
        if isinstance(by_reqid, dict):
            by_reqid[reqid] = dict(entry)
        if isinstance(by_token, dict):
            hits = by_token.setdefault(token, [])
            if not any(h.get("request_id") == reqid for h in hits):
                hits.append(dict(entry))


def _register_missing_endpoints(server=None):
    import ffbe_state as fs

    _inject_missing_endpoints(
        getattr(fs.State, "by_reqid", None),
        getattr(fs.State, "by_token", None),
    )
    srv_state = getattr(server, "State", None)
    if srv_state is not None and srv_state is not fs.State:
        _inject_missing_endpoints(
            getattr(srv_state, "by_reqid", None),
            getattr(srv_state, "by_token", None),
        )

    if not getattr(fs.load_endpoints, "_jp_missing_endpoints_wrapped", False):
        orig_load = fs.load_endpoints

        def load_endpoints(path=None):
            by_reqid, by_token = orig_load(path)
            _inject_missing_endpoints(by_reqid, by_token)
            return by_reqid, by_token

        load_endpoints._jp_missing_endpoints_wrapped = True
        fs.load_endpoints = load_endpoints
    if server is not None and hasattr(server, "load_endpoints"):
        server.load_endpoints = fs.load_endpoints


def install(server):
    import exvius_actions as ea
    _register_missing_endpoints(server)
    _patch_upstream_refuse()
    for rid, fn in HANDLERS.items():
        ea.HANDLERS[rid] = fn
    print("JP missing handlers: %d registered (%s), %d endpoints ensured"
          % (len(HANDLERS), ", ".join(sorted(HANDLERS)), len(MISSING_ENDPOINTS)), flush=True)
