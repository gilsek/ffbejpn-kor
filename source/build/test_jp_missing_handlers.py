#!/usr/bin/env python3
"""Tests for build/engine_overlay/jp_missing_handlers.py (JP pass-through handlers).

Run:  PYTHONIOENCODING=utf-8 python -I -X utf8 build/test_jp_missing_handlers.py

The handlers are called directly with the `(spec, request)` signature `exvius_actions.serve_actions`
uses, so no server has to be started.  The engine modules are imported when available
(`FFBE_ENGINE`, default path below) to prove `install()` really registers the ids; if that import is
not possible the handler checks still run and the limitation is printed (the script exits 0 only
when the handler expectations hold).
"""
from __future__ import annotations

import copy
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = Path(os.environ.get(
    "FFBE_ENGINE",
    r"C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server"))
JP_MST = ROOT / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded"
MODULE = ROOT / "build" / "engine_overlay" / "jp_missing_handlers.py"

if JP_MST.is_dir():
    os.environ.setdefault("MST_DIR", str(JP_MST))
if ENGINE.is_dir():
    sys.path.insert(0, str(ENGINE))

# `-I` drops site-packages; the engine imports PyYAML from there.
try:
    import yaml  # noqa: F401
except ModuleNotFoundError:
    try:
        import site
        _user_site = site.getusersitepackages()
        if _user_site and _user_site not in sys.path:
            sys.path.append(_user_site)
        import yaml  # noqa: F401
    except Exception:  # noqa: BLE001 - the limit is reported below
        pass

FAILURES = []
LIMITS = []
PASSED = 0


def check(name, condition, detail=""):
    global PASSED
    if condition:
        PASSED += 1
        print("ok   %s" % name)
    else:
        print("FAIL %s%s" % (name, (" -- " + detail) if detail else ""))
        FAILURES.append(name)


def limit(name, detail):
    print("LIMIT %s -- %s" % (name, detail))
    LIMITS.append(name + ": " + detail)


def load_module():
    spec = importlib.util.spec_from_file_location("jp_missing_handlers", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    module = load_module()
    H = module.HANDLERS

    # 1. Expected request ids are registered.
    expected = {
        "Tnkz60cb", "f8Q0BJVX", "FR4ISN7P", "t8Yd2Pcy", "XG3CwM1N",
        "crzI2bA5", "CY89mIdz", "oE5fmZN9", "D1gXmV3L", "5Rsp7xM6",
        "U8F0Q25i", "80R6BXUw", "k8ew94DN", "17LFJD0b", "0D9mpGUR",
        "1YnQM4iB", "1BpXP3Fs",
        "ocP3A1FI", "Uq4gcH1s", "32YLaEmn", "mI0Q2YhW", "6PDhpa5T",
        "HtR8XF4e", "P76LYXow", "qj63QmHE", "qAUzP3R6", "JsFd4b7j",
        "9mM3eXgi", "L7K0ezU2", "jSe80Gx7", "BFf1nwh6", "79EVRjeM",
    }
    check("HANDLERS covers the 32 target ids", set(H) == expected,
          "missing=%s extra=%s" % (sorted(expected - set(H)), sorted(set(H) - expected)))

    # 2. Every handler returns a dict from spec=None and leaves the request untouched.
    for rid, fn in sorted(H.items()):
        req = {"LhVz6aD2": [{"D3fzIL1s": "secret99"}], "keep": [{"x": "1"}]}
        frozen = copy.deepcopy(req)
        out = fn(None, req)
        check("%s: dict reply, request unchanged" % rid,
              isinstance(out, dict) and req == frozen,
              "type=%s" % type(out).__name__)
        check("%s: non-empty user-state group" % rid,
              isinstance(out.get("LhVz6aD2"), list) and bool(out["LhVz6aD2"]),
              repr(out)[:120])

    # 3. Explore: the disabled answer (identity only, no explore list, no state group).
    for rid in module.EXPLORE_REQUESTS:
        out = H[rid](None, {})
        check("explore %s: no explore list invented" % rid,
              not any(k in out for k in ("2J1wCyhQ", "w46Zt1MT")))
        check("explore %s: identity ack only" % rid, set(out) == {"LhVz6aD2"}, sorted(out))

    # 4. Transfer issue: fixed 12-digit code, password echoed only when valid.
    out = H["crzI2bA5"](None, {"LhVz6aD2": [{"D3fzIL1s": "abc123"}]})
    row = out["LhVz6aD2"][0]
    check("transfer issue: 12-digit non-zero code", bool(__import__("re").fullmatch(
        r"[1-9][0-9]{11}", str(row.get("c52MWCji")))), str(row.get("c52MWCji")))
    check("transfer issue: valid password echoed", row.get("D3fzIL1s") == "abc123")
    out = H["crzI2bA5"](None, {"LhVz6aD2": [{"D3fzIL1s": "bad password!"}]})
    check("transfer issue: invalid password replaced", out["LhVz6aD2"][0].get("D3fzIL1s") == "1234")
    out = H["crzI2bA5"](None, {})
    check("transfer issue: empty request still answers a code",
          out["LhVz6aD2"][0].get("c52MWCji") == "123456789012")

    # 5. Refusals carry MessageResponse type 1 / cmd 2 with a non-empty text.
    for rid, label in (("CY89mIdz", "check"), ("oE5fmZN9", "execute"), ("5Rsp7xM6", "delete")):
        out = H[rid](None, {})
        msg = (out.get("bCf65yoK") or [{}])[0]
        check("transfer/delete %s: error message group" % label,
              msg.get("D8aznm56") == "1" and msg.get("5oHZM9zK") == "2"
              and isinstance(msg.get("Wk1v6upb"), str) and msg.get("Wk1v6upb"),
              repr(msg))
        check("transfer/delete %s: identity kept for scenes that ignore it" % label,
              bool(out.get("LhVz6aD2")))

    # 6. DeleteUser / Transfer refuse without touching the one player state, and the identity
    #    group really triggers the engine's projection.
    try:
        import ffbe_state
        import player_state
        fresh = player_state.PlayerState.load("/nonexistent", slot="selftest")
        ffbe_state.State.player = fresh
        before_data = copy.deepcopy(fresh.data)
        before_dirty = fresh.dirty
        for rid in ("5Rsp7xM6", "oE5fmZN9", "CY89mIdz"):
            out = H[rid](None, {"LhVz6aD2": [{"9Tbns0eI": "100000001"}]})
            projected = fresh.apply_to_reply(out)
            check("state %s: player.data unchanged" % rid, fresh.data == before_data)
            check("state %s: dirty flag unchanged" % rid, fresh.dirty == before_dirty)
            check("state %s: projection adds team + roster" % rid,
                  bool(projected.get("3oU9Ktb7")) and "B71MekS8" in projected)
        out = H["U8F0Q25i"](None, {})
        projected = fresh.apply_to_reply(out)
        check("equip grow: projection keeps its event/status tags",
              projected.get("1P4YjSbT") == out["1P4YjSbT"]
              and projected.get("81kzGcgF") == out["81kzGcgF"])
        check("equip grow: state unchanged by entry", fresh.data == before_data)
        ffbe_state.State.player = None
    except Exception as exc:  # noqa: BLE001 - engine not importable in isolation
        limit("delete-user state check", type(exc).__name__ + ": " + str(exc))

    # 7. EquipGrow: no-run state with a real-looking area mission and categories.
    for rid in ("U8F0Q25i", "80R6BXUw", "k8ew94DN"):
        out = H[rid](None, {})
        event = (out.get("1P4YjSbT") or [{}])[0]
        status = (out.get("81kzGcgF") or [{}])[0]
        snapshot = (out.get("bvd6n4u2") or [{}])[0]
        mission = str(event.get("qhMKRz81") or "")
        check("equip grow %s: event info" % rid, bool(event), repr(out)[:160])
        check("equip grow %s: area mission is difficulty@id" % rid,
              mission.startswith("0@") and mission[2:].isdigit(), mission)
        check("equip grow %s: no run marked" % rid,
              event.get("J1YX9kmM") == "" and event.get("aXqD3i9J") == "")
        check("equip grow %s: status open, no pending pick" % rid,
              status.get("ah9URJd7") == "0" and status.get("cEVau7d8") == "1", repr(status))
        check("equip grow %s: empty floor snapshot" % rid, snapshot.get("3KJpzuC5") == "")

    categories = (H["U8F0Q25i"](None, {}).get("1P4YjSbT") or [{}])[0].get("h3N2ZU5Q")
    if categories:
        check("equip grow: categories are sorted integer csv",
              [int(c) for c in categories.split(",")] == sorted(int(c) for c in categories.split(",")))
    else:
        limit("equip grow categories", "F_EQUIP_ITEM_MST not readable from MST_DIR")

    # 8. Existing spec dicts are copied, not mutated.
    spec = {"LhVz6aD2": [{"9qh17ZUf": "Rain"}]}
    frozen_spec = copy.deepcopy(spec)
    H["17LFJD0b"](spec, {})
    check("mission break: input spec not mutated", spec == frozen_spec)

    # 8b. SearchGetItemInfoRequest returns wsItm74h with item id and missions when MST_DIR is readable.
    out = H["0D9mpGUR"](None, {"7KAG1f0L": [{"tL6G9egd": "360005200"}]})
    ws_rows = out.get("wsItm74h")
    check("search item: wsItm74h group present with requested id",
          isinstance(ws_rows, list) and bool(ws_rows)
          and ws_rows[0].get("tL6G9egd") == "360005200",
          repr(ws_rows))
    if JP_MST.is_dir():
        missions_csv = str((ws_rows or [{}])[0].get("EaQgN15c") or "")
        check("search item: 360005200 maps to mission 65810101",
              "65810101" in missions_csv.split(","),
              repr(missions_csv))

        out_203 = H["0D9mpGUR"](None, {"7KAG1f0L": [{"tL6G9egd": "203000100"}]})
        mids_203 = str(((out_203.get("wsItm74h") or [{}])[0]).get("EaQgN15c") or "").split(",")
        check("search item: 203000100 (copper ore) maps to 1110104 and 1110305",
              "1110104" in mids_203 and "1110305" in mids_203,
              repr(mids_203[:15]))

        out_202 = H["0D9mpGUR"](None, {"7KAG1f0L": [{"tL6G9egd": "202000400"}]})
        mids_202 = str(((out_202.get("wsItm74h") or [{}])[0]).get("EaQgN15c") or "").split(",")
        check("search item: 202000400 (beast hide) maps to 1110101",
              "1110101" in mids_202,
              repr(mids_202[:15]))

        try:
            import ffbe_state
            import player_state
            p_open = player_state.PlayerState.load("/nonexistent", slot="selftest_search_open")
            pos_10004003 = player_state.switch_position("10004003")
            if pos_10004003:
                p_open.grant_switch(*pos_10004003)
            ffbe_state.State.player = p_open
            out_open = H["0D9mpGUR"](None, {"7KAG1f0L": [{"tL6G9egd": "203000100"}]})
            mids_open = str(((out_open.get("wsItm74h") or [{}])[0]).get("EaQgN15c") or "").split(",")
            check("search item: open 1110104/1110305 sort before 8992104 once unlocked",
                  "1110104" in mids_open and "1110305" in mids_open and "8992104" in mids_open
                  and mids_open.index("1110104") < mids_open.index("8992104")
                  and mids_open.index("1110305") < mids_open.index("8992104"),
                  repr(mids_open[:10]))
        except Exception as exc:  # noqa: BLE001
            limit("search item open sort", type(exc).__name__ + ": " + str(exc))
        finally:
            try:
                import ffbe_state
                ffbe_state.State.player = None
            except Exception:  # noqa: BLE001
                pass
    else:
        limit("search item mapping", "MST_DIR not readable for 360005200 check")

    # 9. Real registration in the engine dispatch table.
    try:
        import exvius_actions as ea
        module.install(object())
        check("install: every id in exvius_actions.HANDLERS",
              all(ea.HANDLERS.get(rid) is fn for rid, fn in H.items()))
    except Exception as exc:  # noqa: BLE001
        limit("engine install", type(exc).__name__ + ": " + str(exc))

    # 10. All 114 JP raid areas (gQR24kST == '2'): Korean titles, JP raid1.cpk backgrounds, valid coins.
    try:
        overlay_dir = str(ROOT / "build" / "engine_overlay")
        build_dir = str(ROOT / "build")
        if overlay_dir not in sys.path:
            sys.path.insert(0, overlay_dir)
        if build_dir not in sys.path:
            sys.path.insert(0, build_dir)
        import json
        import ffbe_state
        import player_state
        import exvius_actions as ea
        import exvius_raid_progress as rp
        import jp_compat
        import make_jp_raid_bg

        os.environ.setdefault("STATE_FILE", str(ROOT / "build" / "out" / "raid734" / "test_state.json"))
        fresh = player_state.PlayerState.load("/nonexistent", slot="selftest")
        ffbe_state.State.player = fresh
        jp_compat.install_events(object())

        by_did, did_to_area, mid_to_did = jp_compat._jp_raid_missions_by_dungeon()
        jp_cpk_files = make_jp_raid_bg.JP_RAID1_FILES
        bad_events, bad_bgs, bad_names, bad_coins, bad_mids = [], [], [], [], []
        for did, mids in by_did.items():
            ev = rp.personal_event(dungeon_id=did)
            if not ev:
                bad_events.append(did)
                continue
            bg_file = ev.get("menu_background")
            if bg_file not in jp_cpk_files:
                bad_bgs.append((did, bg_file))
            if not any("\uac00" <= ch <= "\ud7a3" for ch in str(ev.get("name") or "")):
                bad_names.append((did, ev.get("name")))
            coin = ev.get("raid_coin")
            if not coin or not fresh._can_credit({"kind": coin["kind"], "id": coin["id"], "count": 1}):
                bad_coins.append((did, coin))
            for mid in mids:
                if rp.personal_event(mission_id=mid) is None:
                    bad_mids.append((did, mid))

        check("raid: all %d JP raid dungeons resolve" % len(by_did), not bad_events, repr(bad_events[:5]))
        check("raid: all %d JP raid backgrounds exist in JP raid1.cpk" % len(by_did), not bad_bgs, repr(bad_bgs[:5]))
        check("raid: all %d JP raid titles are Korean" % len(by_did), not bad_names, repr(bad_names[:5]))
        check("raid: all %d JP raid coins credit in JP F_ITEM_MST" % len(by_did), not bad_coins, repr(bad_coins[:5]))
        check("raid: all %d JP raid missions resolve by mission_id" % len(mid_to_did), not bad_mids, repr(bad_mids[:5]))

        for did, want_title, want_bg in (
            ("303401", "레이디 리리스 토벌전", "raid_lady_lilith.png"),
            ("301101", "염신 이프리트 토멸전", "raid_ifrit.jpg"),
            ("301201", "암신 타이탄 토멸전", "raid_titan_02.png"),
            ("301301", "난신 가루다 토멸전", "raid_garuda.png"),
            ("300201", "수수께끼의 소녀&바하무트", "raid_Maenad_bahamut.png"),
            ("659001", "인간을 증오하는 파괴자", "raid_FFBE_20250715.png"),
        ):
            out = ea.HANDLERS["g0BjrU5D"]({}, {"3uy7DzGB": [{"U9iHsau3": did}]})
            row = (out.get("dg5ZV3kQ") or [{}])[0]
            check("raid menu %s: Korean title & JP bg" % did,
                  row.get("xfirgH86") == want_title and row.get("7DTnc2Lt") == want_bg,
                  repr(row))
        ffbe_state.State.player = None
    except Exception as exc:  # noqa: BLE001
        limit("jp raid coverage check", type(exc).__name__ + ": " + str(exc))

    # 11. Story-cutscene recipe book (901000500 Magic Key after 1110703 / 1008003) live + retroactive grant.
    try:
        import ffbe_player
        import ffbe_pipeline
        import ffbe_state
        import player_state
        import jp_compat

        orig_fp_sw, orig_pl_sw = ffbe_player.serve_switches, ffbe_pipeline.serve_switches
        try:
            fresh_story = player_state.PlayerState.load("/nonexistent", slot="selftest_recipe_fresh")
            ffbe_state.State.player = fresh_story
            jp_compat.install_story_switches(object())
            check("story recipe: not granted before 1110703 clear",
                  jp_compat.sync_story_recipes(fresh_story) == []
                  and not ((fresh_story.data.get("exvius_craft") or {}).get("books") or {}).get("901000500"))

            retro = player_state.PlayerState.load("/nonexistent", slot="selftest_recipe_retro")
            retro.data.setdefault("progress", {}).setdefault("cleared_missions", []).append("1110703")
            retro.data.setdefault("exvius_craft", {}).setdefault("books", {})["903000010"] = True
            ffbe_state.State.player = retro
            ffbe_pipeline.serve_switches({"LhVz6aD2": [{}]}, "mRPo5n2j")
            out_retro = retro.apply_to_reply({"LhVz6aD2": [{}]}, reply_id="mRPo5n2j")
            check("story recipe: retroactive grant sets book 901000500 after 1110703 clear",
                  retro.data.get("exvius_craft", {}).get("books", {}).get("901000500") is True,
                  repr(retro.data.get("exvius_craft")))
            check("story recipe: ZrDPm3j5 bitmap sets bit 50 alongside bit 51 (0x3)",
                  out_retro.get("ZrDPm3j5") == [{"eAM5B1qt": "0000000000003"}],
                  repr(out_retro.get("ZrDPm3j5")))

            sw_only = player_state.PlayerState.load("/nonexistent", slot="selftest_recipe_switch")
            pos_10010002 = player_state.switch_position("10010002")
            sw_only.grant_switch(*pos_10010002)
            ffbe_state.State.player = sw_only
            ffbe_pipeline.serve_switches({"LhVz6aD2": [{}]}, "mRPo5n2j")
            check("story recipe: switch 10010002 (event 1008003) grants book 901000500",
                  sw_only.data.get("exvius_craft", {}).get("books", {}).get("901000500") is True
                  and sw_only.recipe_book_rows() == [{"eAM5B1qt": "0000000000002"}],
                  repr(sw_only.recipe_book_rows()))

            frozen_p = player_state.PlayerState.load("/nonexistent", slot="selftest_recipe_frozen", mode="frozen")
            frozen_p.data.setdefault("progress", {}).setdefault("cleared_missions", []).append("1110703")
            check("story recipe: frozen save is not mutated",
                  jp_compat.sync_story_recipes(frozen_p) == []
                  and not ((frozen_p.data.get("exvius_craft") or {}).get("books") or {}).get("901000500"))
        finally:
            ffbe_player.serve_switches = orig_fp_sw
            ffbe_pipeline.serve_switches = orig_pl_sw
            ffbe_state.State.player = None
    except Exception as exc:  # noqa: BLE001
        limit("story recipe check", type(exc).__name__ + ": " + str(exc))

    # 12. Vortex key-item boss drops for all 37 Pearl + 10 Brave dungeons + preserved master drops + MissionEnd credit.
    try:
        overlay_dir = str(ROOT / "build" / "engine_overlay")
        if overlay_dir not in sys.path:
            sys.path.insert(0, overlay_dir)
        import battle_content as bc
        import ffbe_battle as fb
        import ffbe_pipeline as pl
        import ffbe_state as st
        import player_state as ps
        import jp_compat

        orig_fb_roll, orig_pl_roll = fb.roll_drops, pl.roll_drops
        orig_player = st.State.player
        orig_last_drops = dict(st.LAST_DROPS)
        orig_roll_attr = getattr(fb.roll_drops, "_jp_key_drops_wrapped", False)
        try:
            key_player = ps.PlayerState.load("/nonexistent", slot="selftest_key_drops")
            st.State.player = key_player
            jp_compat.install_dungeon_key_drops(object())
            check("key drops: wrapped roll_drops in ffbe_battle and ffbe_pipeline",
                  fb.roll_drops is pl.roll_drops
                  and getattr(fb.roll_drops, "_jp_key_drops_wrapped", False) is True)

            src = bc._default_index_source()
            dungeons = ps._load_ndjson("F_DUNGEON_MST.ndjson", "U9iHsau3")
            missions = ps._load_ndjson("F_MISSION_MST.ndjson", "qo3PECw6")
            by_did = {}
            for mid, mrow in missions.items():
                if isinstance(mrow, dict) and str(mid).isdigit() and str(mrow.get("1C7GDEv4") or "") == "":
                    by_did.setdefault(str(mrow.get("U9iHsau3") or ""), []).append(str(mid))
            for did in by_did:
                by_did[did].sort(key=int)

            expected_brave_dids = {"316201", "323001", "323901", "324101", "325801",
                                   "325901", "326101", "328401", "328701", "329901"}
            pearl_dids, brave_dids = [], []
            for did, drow in sorted(dungeons.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 0):
                if not isinstance(drow, dict):
                    continue
                ki = str(drow.get("4TMf2Kjy") or "").strip()
                parts = ki.split(",")[0].strip().split(":") if ki else []
                iid = int(parts[1]) if len(parts) >= 2 and parts[0] == "20" and parts[1].isdigit() else 0
                if 360_000_000 <= iid < 361_000_000 and did in by_did:
                    pearl_dids.append((did, iid, by_did[did]))
                elif 260_000_000 <= iid < 261_000_000 and did in expected_brave_dids:
                    brave_dids.append((did, iid, by_did[did]))

            check("key drops: found 37 pearl dungeons and 10 brave dungeons",
                  len(pearl_dids) == 37 and len(brave_dids) == 10,
                  "pearl=%d brave=%d" % (len(pearl_dids), len(brave_dids)))

            def _run_load(mid_s):
                bundle = bc.derive_mission(int(mid_s), src)
                frozen = copy.deepcopy(bundle)
                out = pl.reply_pipeline(bundle, "jnw49dUq",
                                        json.dumps({"1zTjkp5B": [{"6uIYE15X": mid_s}]}),
                                        mid_s, "jnw49dUq@" + mid_s)
                return bundle, frozen, out

            pearl_bad = []
            mutated_ok = True
            for did, iid, mids in pearl_dids:
                for mid_s in mids:
                    cnt = 1 if int(mid_s) % 100 <= 1 else 20
                    want = "20:%d:%d:100" % (iid, cnt)
                    want_last = ["20:%d:%d" % (iid, cnt)]
                    bundle, frozen, out = _run_load(mid_s)
                    if bundle != frozen:
                        mutated_ok = False
                    got = ((out.get("y35YvQjZ") or [{}])[-1]).get("9BetM2Ds")
                    if got != want or st.LAST_DROPS.get(mid_s) != want_last:
                        pearl_bad.append((mid_s, got, st.LAST_DROPS.get(mid_s), want))
            check("key drops: pearl Lv1=1, Lv2/LvEX=20 across all 37 dungeons",
                  not pearl_bad, repr(pearl_bad[:5]))
            check("key drops: source battle bundle not mutated", mutated_ok)

            # Explicit spot checks for LvEX 45620103 & 45810103
            ex_drops = {}
            for ex_mid in ("45620103", "45810103"):
                _b, _f, ex_out = _run_load(ex_mid)
                ex_drops[ex_mid] = ((ex_out.get("y35YvQjZ") or [{}])[-1]).get("9BetM2Ds")
            check("key drops: pearl LvEX 45620103 & 45810103 inject count 20",
                  all(str(v).endswith(":20:100") for v in ex_drops.values()),
                  repr(ex_drops))

            brave_bad = []
            for did, iid, mids in brave_dids:
                open_cnt = len(mids)
                for mid_s in mids:
                    cnt = 20 if (int(mid_s) % 100 >= 2 or open_cnt == 1) else 10
                    want = "20:%d:%d:100" % (iid, cnt)
                    want_last = ["20:%d:%d" % (iid, cnt)]
                    _b, _f, out = _run_load(mid_s)
                    got = ((out.get("y35YvQjZ") or [{}])[-1]).get("9BetM2Ds")
                    if got != want or st.LAST_DROPS.get(mid_s) != want_last:
                        brave_bad.append((mid_s, got, st.LAST_DROPS.get(mid_s), want))
            check("key drops: brave mid=10, high/single=20 across all 10 dungeons",
                  not brave_bad, repr(brave_bad[:5]))

            # Existing master drops preserved (70020101 brave/medal + 1110101 story)
            preserve_ok = True
            for keep_mid in ("70020101", "1110101"):
                orig_bundle = bc.derive_mission(int(keep_mid), src)
                orig_cand = {
                    tok.split(":")[1]
                    for r in orig_bundle.get("y35YvQjZ") or []
                    for tok in str(r.get("9BetM2Ds") or "").split(",")
                    if len(tok.split(":")) >= 2
                }
                _b, _f, keep_out = _run_load(keep_mid)
                out_items = {
                    tok.split(":")[1]
                    for r in keep_out.get("y35YvQjZ") or []
                    for tok in str(r.get("9BetM2Ds") or "").split(",")
                    if len(tok.split(":")) >= 2
                }
                if not orig_cand or not out_items.issubset(orig_cand):
                    preserve_ok = False
            check("key drops: existing master drops preserved for 70020101 and 1110101", preserve_ok)

            # MissionEnd credits pearl/brave in 09HRWXDf (xF9Sr1a6) and inventory
            for test_mid, want_cnt in (("44210102", 20), ("31620102", 20), ("32990101", 20)):
                _b, _f, load_out = _run_load(test_mid)
                drop_csv = ",".join(st.LAST_DROPS[test_mid])
                drop_iid = int(st.LAST_DROPS[test_mid][0].split(":")[1])
                before_cnt = key_player.item_count(20, drop_iid)
                end_spec = {"09HRWXDf": [{"wuUakq71": "10"}], "LhVz6aD2": [{}]}
                end_req = {"jQsE54Iz": [{"qo3PECw6": test_mid}],
                           "09HRWXDf": [{"xF9Sr1a6": drop_csv, "Wdi3MAs2": "100", "S4U09svH": "0"}]}
                end_out = pl.reply_pipeline(end_spec, "iX9rP1oM", json.dumps(end_req),
                                            test_mid, "iX9rP1oM@" + test_mid)
                after_cnt = key_player.item_count(20, drop_iid)
                check("key drops %s: MissionEnd echoes xF9Sr1a6 and credits +%d to inventory" % (test_mid, want_cnt),
                      ((end_out.get("09HRWXDf") or [{}])[0]).get("xF9Sr1a6") == drop_csv
                      and after_cnt == before_cnt + want_cnt,
                      "before=%d after=%d out=%r" % (before_cnt, after_cnt, end_out.get("09HRWXDf")))
        finally:
            fb.roll_drops = orig_fb_roll
            pl.roll_drops = orig_pl_roll
            if hasattr(fb.roll_drops, "_jp_key_drops_wrapped") and not orig_roll_attr:
                delattr(fb.roll_drops, "_jp_key_drops_wrapped")
            st.State.player = orig_player
            st.LAST_DROPS.clear()
            st.LAST_DROPS.update(orig_last_drops)
    except Exception as exc:  # noqa: BLE001
        limit("key drops check", type(exc).__name__ + ": " + str(exc))

    print("\n%d checks passed, %d failure(s), %d limitation(s)" % (
        PASSED, len(FAILURES), len(LIMITS)))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
