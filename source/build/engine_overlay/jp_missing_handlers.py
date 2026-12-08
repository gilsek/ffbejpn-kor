"""JP 11.0.0 pass-through handlers for requests the English engine never answered.

WHY THIS EXISTS
---------------
`capture_server._handle` chooses a reply from `responses.json` (exact `<reply_id>@<mission>`,
then `<reply_id>`, then `_default`) and only then runs `ffbe_pipeline.reply_pipeline`.
`responses.json` has no `_default` entry, so a request with neither a recorded reply nor an
`exvius_actions.HANDLERS` entry gets `spec = None` -> `body_plain = None` -> an EMPTY body.
The JP client reads an empty body as `MessageState::exist() == false` and shows
「通信エラーが発生しました」 (see ffbe_player.py's emblem block: "a reply must produce at least
one dispatchable group").  The pipeline stages do NOT rescue these requests -- they all receive
`spec=None` and return `None` -- so the report's "7 of these are handled in ffbe_pipeline" is
wrong (only `EquipGrowEntry` has an engine handler, and that one only refreshes the unit list).

This module installs one handler per request.  The goal is exactly what the JP-side reference
server (L) achieves with its `acknowledge` fallback: a valid, non-empty reply that carries the
player's own user-state groups, so the scene can be entered and left.  It does not implement
Chocobo Exploration, account transfer, the item-world run or account deletion.  Where an
action would change state (ExploreStart, Transfer, DeleteUser) the handler changes NOTHING.

REPLY SHAPE
-----------
`{"LhVz6aD2": [{}]}` is the engine's own minimal-ack idiom (`spec.setdefault("LhVz6aD2", [{}])`
in ffbe_player.py's panel/SP claims): the later `apply_to_reply` pipeline step sees
`UserInfoResponse` and projects the twelve player groups plus the team row into the reply, and
the JP client accepts it as a normal user-state answer.  Request-specific groups are added
*before* that projection and are not in `PlayerState.groups()`, so they survive unchanged.

L references (read-only; keys and rules only, no code copied):
  explore.py, explore_keys.py, explore_view.py
  transfer.py, transfer_keys.py
  equip_grow.py, equip_grow_keys.py, equip_grow_flow.py
  map_mission.py (MissionBreak), quest.py (`_error`)
  handlers/user.py (`acknowledge`, the disabled/default answer)

OUT OF SCOPE (deliberately): item-world run progress, Chocobo exploration state, real account
transfer, actual account deletion, Ultimania code issuance.  See
build/out/jp_offline/missing_handlers_notes.md for the per-request table.
"""
from __future__ import annotations

import json
import os
import re

# --- reply tags (JP 11.0.0 response_tags; also used by the engine) ---------------------------------
USER_INFO_TAG = "LhVz6aD2"          # UserInfoResponse -- also the engine's projection trigger
MESSAGE_TAG = "bCf65yoK"            # MessageResponse (JP response_tags_jp.json)

# MessageResponse fields (L handlers/quest.py MSG_*, documented survey §19.1)
MSG_TYPE_FIELD = "D8aznm56"         # setType
MSG_CMD_FIELD = "5oHZM9zK"          # setCmd (2 = back to the previous scene)
MSG_TEXT_FIELD = "Wk1v6upb"         # setMessage
MSG_URL_FIELD = "8o6GLMTw"          # setUrl
MSG_TYPE_ERROR = "1"                # L quest_keys.MSG_TYPE_ERROR
MSG_CMD_BACK = "2"                  # L quest_keys.MSG_CMD_BACK

# Transfer (L transfer_keys.py)
TRANSFER_CODE_FIELD = "c52MWCji"    # UserInfo.accountID -- 12 digits, first digit non-zero
TRANSFER_PASSWORD_FIELD = "D3fzIL1s"  # UserInfo.password -- 4..12 ASCII alphanumerics
TRANSFER_CODE = "123456789012"      # fixed dummy; nothing is stored or checked
DEFAULT_PASSWORD = "1234"
PASSWORD_RE = re.compile(r"[A-Za-z0-9]{4,12}")

# Equip-grow (L equip_grow_keys.py)
EQUIP_GROW_EVENT_TAG = "1P4YjSbT"   # EquipGrowEventInfoResponse (replaces the whole singleton)
EI_CATEGORIES = "h3N2ZU5Q"          # csv of equipment categories
EI_AREA_MISSION = "qhMKRz81"        # "difficulty@<mission id>"; the screen dereferences the mission
EI_GROWING = "J1YX9kmM"             # "<type>:<id>" of the equipment being grown; "" = none
EI_PLAYING = "aXqD3i9J"             # "" = no run in progress
EI_BONUS_CATEGORIES = "93Y6evuT"
EI_TARGET_INFO = "7iJpH5zZ"
EI_RARE_MAP = "1Zsh27mS"
EQUIP_GROW_STATUS_TAG = "81kzGcgF"  # EquipGrowStatusInfoResponse
ST_STATE = "ah9URJd7"               # "0" = event open
ST_ABILITY_FIXED = "cEVau7d8"       # "1" = no ability pick pending
EQUIP_GROW_SNAPSHOT_TAG = "bvd6n4u2"  # clears the client's carried HP/MP of the last floor
SNAPSHOT_KEY = "3KJpzuC5"

# F_MISSION_MST / F_EQUIP_ITEM_MST columns (JP masters; the same tokens the engine uses)
MISSION_KEY = "qo3PECw6"
MISSION_SUBTYPE = "gQR24kST"
MISSION_EQUIP_GROW = "6"            # item-world floor
MISSION_AREA = "U9iHsau3"
EQUIP_ITEM_KEY = "J1YX9kmM"
EQUIP_CATEGORY = "8DZGF4Nn"         # 1..16 weapon, 30s shield, 40s hat, 50s body, 60 accessory
# The first JP item-world floor (area 78601, 鍛鉄城メルフィキア 1F) as a last-resort constant:
# it is a real F_MISSION_MST row, which qhMKRz81 needs, and the table is always shipped.
FALLBACK_EQUIP_GROW_MISSION = "7860101"

# --- request ids (JP 11.0.0 protocol.json; identical to the engine's endpoints) --------------------
EXPLORE_REQUESTS = (
    "Tnkz60cb",   # ExploreEntryRequest
    "f8Q0BJVX",   # ExploreSettingRequest
    "FR4ISN7P",   # ExploreStartRequest
    "t8Yd2Pcy",   # ExploreRetireRequest
    "XG3CwM1N",   # ExploreRewardGetRequest
)
TRANSFER_CODE_ISSUE = "crzI2bA5"    # TransferCodeIssueRequest
TRANSFER_CODE_CHECK = "CY89mIdz"    # TransferCodeCheckRequest
TRANSFER_EXECUTE = "oE5fmZN9"       # TransferRequest
ULTIMANIA_CODE_ISSUE = "D1gXmV3L"   # UltimaniaCodeIssueRequest
DELETE_USER = "5Rsp7xM6"            # DeleteUserRequest
EQUIP_GROW_ENTRY = "U8F0Q25i"       # EquipGrowEntryRequest (already had a unit-refresh handler)
EQUIP_GROW_RESUME = "80R6BXUw"      # EquipGrowAbilitySelectResumeRequest
EQUIP_GROW_FIX = "k8ew94DN"         # EquipGrowAbilityFixRequest
MISSION_BREAK = "17LFJD0b"          # MissionBreakRequest (currently an empty body)
SEARCH_GET_ITEM_INFO = "0D9mpGUR"   # SearchGetItemInfoRequest

# JP-only endpoints absent from GL 9.0.0 endpoints.json (D1 rowid 40: LocalLoad:empty_cipher G7JwXnFK).
# Without registration in State.by_reqid / State.by_token, capture_server.py cannot decrypt the request
# or encrypt the reply, emitting an empty qrVcDe48 (-3997) even though handlers already exist.
MISSING_ENDPOINTS = (
    ("DeleteUserRequest", "G7JwXnFK", "6E0Ia1Ss", "5Rsp7xM6"),
    ("UltimaniaCodeIssueRequest", "2D3yLWcW", "4ouG6AjK", "D1gXmV3L"),
    ("UserUnitStorageNameUpdateRequest", "vZPd0eTx", "S40FI37Q", "1ghJ8WpG"),
)

# --- SearchGetItemInfo (drop/reward quest lookup by item id) ---------------------------------------
SEARCH_ITEM_REQ_TAG = "7KAG1f0L"
SEARCH_ITEM_RESP_TAG = "wsItm74h"   # SearchGetItemInfoResponse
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
    """The engine's minimal non-empty answer: a seeded UserInfoResponse.

    `apply_to_reply` then adds `PlayerState.groups()` + the team row (the same projection every
    recorded action reply gets).  The sparse row itself is the engine's own idiom; the client
    merges the fields it reads into the identity it already holds.
    """
    out = dict(spec) if isinstance(spec, dict) else {}
    out.setdefault(USER_INFO_TAG, [{}])
    return out


def _refuse(spec, text):
    """Refuse with a MessageResponse (type 1 / cmd 2 = error, return to the previous scene).

    L sends this as `respond_error`: a normal body plus MessageResponse with a non-empty text.
    The engine's own replies never carried one, but `bCf65yoK` is present in the JP 11.0.0
    response table and the create-user note in the audit records that sending it SETS
    MessageState.  The identity group beside it keeps the reply a normal user-state answer if a
    scene ignores the message.
    """
    out = _ack(spec)
    out[MESSAGE_TAG] = [{MSG_TYPE_FIELD: MSG_TYPE_ERROR, MSG_CMD_FIELD: MSG_CMD_BACK,
                         MSG_TEXT_FIELD: text, MSG_URL_FIELD: ""}]
    return out


def _first_row(req, group):
    rows = (req or {}).get(group) if isinstance(req, dict) else None
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        return rows[0]
    return {}


# --- Chocobo Exploration (disabled) ----------------------------------------------------------------
def explore_ack(spec, req):
    """Entry/Setting/Start/Retire/RewardGet: L answers its fallback while explore is disabled.

    L returns None from every explore handler unless `explore_enabled` and config/explore.yaml are
    usable, and the fallback (`acknowledge`) then sends the account identity.  Nothing is started,
    retired or claimed here either; the reply is only there so the scene can be entered and left.
    """
    return _ack(spec)


# --- Data Transfer (offline: never moves an account) ----------------------------------------------
def transfer_code_issue(spec, req):
    """Show a fixed dummy 12-digit code; store nothing.

    L stores a code and password hash and requires an existing account.  Offline there is no
    second server to move to, so the code is a constant in the shape the client's numeric box
    accepts (`[1-9][0-9]{11}`, L transfer.py CODE_FORMAT) and the password is echoed only when it
    matches the client's own 4..12 ASCII alphanumeric rule.
    """
    row = _first_row(req, USER_INFO_TAG)
    password = row.get(TRANSFER_PASSWORD_FIELD)
    if not (isinstance(password, str) and PASSWORD_RE.fullmatch(password)):
        password = DEFAULT_PASSWORD
    out = _ack(spec)
    out[USER_INFO_TAG] = [{TRANSFER_CODE_FIELD: TRANSFER_CODE,
                           TRANSFER_PASSWORD_FIELD: password}]
    return out


def transfer_code_check(spec, req):
    """Refuse: nothing to look up, nothing changes."""
    return _refuse(spec, "오프라인 버전에서는 데이터 인계를 이용할 수 없습니다.")


def transfer_execute(spec, req):
    """Refuse: the save never leaves this device."""
    return _refuse(spec, "오프라인 버전에서는 데이터 인계를 이용할 수 없습니다.")


# --- Account deletion / Ultimania code -------------------------------------------------------------
def delete_user(spec, req):
    """Refuse. This handler never touches State (no save, no roster, no file)."""
    return _refuse(
        spec,
        "오프라인 버전에서는 이 메뉴로 데이터를 삭제할 수 없습니다.\n"
        "초기화는 앱 데이터 삭제 또는 세이브 관리를 이용해 주세요.",
    )


def ultimania_code_issue(spec, req):
    """Refuse with a Korean notice so UltimaniaCodeIssueRequestScene backs out cleanly."""
    return _refuse(spec, "오프라인 버전에서는 얼티매니아 연동 코드를 발급할 수 없습니다.")


# --- Item world (EquipGrow) "no run in progress" ---------------------------------------------------
def _equip_grow_missions():
    """(first subtype-6 mission id) from the shipped F_MISSION_MST, cached in the caller."""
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
    """The weapon categories (1..16) the shipped F_EQUIP_ITEM_MST carries (csv of ints)."""
    import player_state as ps
    rows = ps._load_ndjson("F_EQUIP_ITEM_MST.ndjson").get("__rows__", [])
    cats = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw = str(row.get(EQUIP_CATEGORY) or "").strip()
        if raw.isascii() and raw.isdigit():
            c = int(raw)
            if 1 <= c <= 16:
                cats.add(c)
    return ",".join(str(c) for c in sorted(cats))


_EQUIP_GROW_CACHE = {}


def _equip_grow_derived():
    if not _EQUIP_GROW_CACHE:
        mission, categories = FALLBACK_EQUIP_GROW_MISSION, ""
        try:
            mission = _equip_grow_missions()
            categories = _equip_grow_categories()
        except (OSError, KeyError, ValueError):
            pass                      # masters not readable here: keep the known real mission
        _EQUIP_GROW_CACHE["mission"] = mission
        _EQUIP_GROW_CACHE["categories"] = categories
    return _EQUIP_GROW_CACHE["mission"], _EQUIP_GROW_CACHE["categories"]


def _equip_grow_no_run(spec):
    """EventInfo (no run), StatusInfo (no pending pick), an empty floor snapshot, identity.

    L's run_tags with run=None: growing/playing empty, the area's first mission in
    qhMKRz81 (TopScene::backScene dereferences it), and the empty snapshot record so the client
    drops the previous run's HP/MP.  No run is created and no orb is spent.
    """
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
    """Enter the item world with no run; replaces the engine's unit-refresh-only handler."""
    return _equip_grow_no_run(spec)


def equip_grow_resume(spec, req):
    """Nothing is waiting; answer the same no-run state so the screen opens and backs out."""
    return _equip_grow_no_run(spec)


def equip_grow_fix(spec, req):
    """A pending pick cannot exist offline; echo the no-run state and change nothing."""
    return _equip_grow_no_run(spec)


# --- Mission break ---------------------------------------------------------------------------------
def mission_break(spec, req):
    """L answers an ack (SignalKeyResponse) after parking the attempt; the engine has no attempt.

    There is no `MissionBreakResponse` class in the JP 11.0.0 response table, so the engine's
    identity projection is the equivalent non-empty ack and lets MapScene continue.
    """
    return _ack(spec)


# --- SearchGetItemInfo -----------------------------------------------------------------------------
_SEARCH_ITEM_CACHE = {}


def _load_collapsed_missions():
    """Load collapsed duplicate mission IDs so item search skips hidden stages."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jp_collapsed_missions.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return set(str(k) for k in (data.get("drop_to_keep") or {}))
    except (OSError, ValueError):
        return set()


def _switch_tokens(raw):
    """Yield non-zero switch IDs from a comma-separated field."""
    seen = []
    for tok in str(raw or "").split(","):
        sw = tok.strip()
        if sw and sw != "0" and sw not in seen:
            seen.append(sw)
    return seen


def _extract_kind20_items(raw):
    """Yield item IDs for kind=20 entries in a comma-separated reward/drop string."""
    for tok in str(raw or "").split(","):
        parts = tok.strip().split(":")
        if len(parts) >= 2 and parts[0] == "20" and parts[1].isdigit():
            yield parts[1]


def _load_monster_drop_map(missions, valid_missions):
    """Index item_id -> set(mission_ids) from monster combat drops and exploration pools."""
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

    # Explorations share random encounters with their dungeon's preceding story missions.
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
    """Index item_id -> set(mission_ids) from exploration/mission chests."""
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
    """True when the mission is unlocked for `player` (or needs no switch if player is None)."""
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
    """Sort missions (tier 0 first, then currently open, then lower tier/id) and apply cap."""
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
    """Build (entries, switches, default_map) across dungeon key items, drops, chests, and challenges."""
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
    """Index item ID -> comma-separated mission IDs from dungeon key items, drops, chests, and challenges."""
    entries, switches, out_map = _build_search_item_index()
    _SEARCH_ITEM_CACHE["entries"] = entries
    _SEARCH_ITEM_CACHE["switches"] = switches
    _SEARCH_ITEM_CACHE["map"] = out_map
    return out_map


def _search_item_missions(item_id):
    """Return cached comma-separated mission IDs for `item_id`, prioritizing open stages."""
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
    """Answer SearchGetItemInfoRequest with SearchGetItemInfoResponse (wsItm74h)."""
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
    "1YnQM4iB": lambda spec, req: _ack(spec),  # PlaybackMissionStartRequest
    "1BpXP3Fs": lambda spec, req: _ack(spec),  # PlaybackMissionWaveStartRequest
    # Remaining JP 11.0.0 zero-handler endpoints (prevents empty_cipher -> -3997)
    "ocP3A1FI": lambda spec, req: _ack(spec),  # GetTitleInfoRequest
    "Uq4gcH1s": lambda spec, req: _ack(spec),  # ClientReportRequest
    "32YLaEmn": lambda spec, req: _refuse(spec, "오프라인 버전에서는 가챠 패널을 갱신할 수 없습니다."),  # GachaPanelNextRequest
    "mI0Q2YhW": lambda spec, req: _refuse(spec, "오프라인 버전에서는 캠페인 코드를 이용할 수 없습니다."),  # CampaignTieupRequest
    "6PDhpa5T": lambda spec, req: _refuse(spec, "오프라인 버전에서는 외부 프로모션 보상을 이용할 수 없습니다."),  # GooglePromotionRewardRequest
    "HtR8XF4e": lambda spec, req: _refuse(spec, "오프라인 버전에서는 길드 기능을 이용할 수 없습니다."),  # AllianceEntryRequest
    "P76LYXow": lambda spec, req: _refuse(spec, "오프라인 버전에서는 길드 기능을 이용할 수 없습니다."),  # AllianceDeckEditRequest
    "qj63QmHE": lambda spec, req: _refuse(spec, "오프라인 버전에서는 길드 기능을 이용할 수 없습니다."),  # AllianceUndercoverStrengthenRequest
    "qAUzP3R6": lambda spec, req: _refuse(spec, "오프라인 버전에서는 인앱 결제를 이용할 수 없습니다."),  # PurchaseStartRequest
    "JsFd4b7j": lambda spec, req: _refuse(spec, "오프라인 버전에서는 인앱 결제를 이용할 수 없습니다."),  # PurchaseSettlementRequest
    "9mM3eXgi": lambda spec, req: _ack(spec),  # PurchaseCurrentStateRequest
    "L7K0ezU2": lambda spec, req: _ack(spec),  # PurchaseCancelRequest
    "jSe80Gx7": lambda spec, req: _ack(spec),  # PurchaseFailedRequest
    "BFf1nwh6": lambda spec, req: _ack(spec),  # PurchaseGiveUpRequest
    "79EVRjeM": lambda spec, req: _ack(spec),  # PurchaseHoldRequest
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
    """Patch upstream _refuse helpers so spec=None/empty returns Korean MessageResponse + LhVz6aD2 instead of None/{}."""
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
    """Register JP-only endpoints in State.by_reqid / State.by_token and wrap load_endpoints idempotently."""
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
    """Register every handler and missing JP-only endpoint in the engine (call from jp_compat.install)."""
    import exvius_actions as ea
    _register_missing_endpoints(server)
    _patch_upstream_refuse()
    for rid, fn in HANDLERS.items():
        ea.HANDLERS[rid] = fn     # wins over the family merge: _all_handlers keeps existing ids
    print("JP missing handlers: %d registered (%s), %d endpoints ensured"
          % (len(HANDLERS), ", ".join(sorted(HANDLERS)), len(MISSING_ENDPOINTS)), flush=True)
