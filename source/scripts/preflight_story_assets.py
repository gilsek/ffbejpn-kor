#!/usr/bin/env python3
"""3-second offline static preflight gate for reconstructed FFBE story assets.

Checks (zero adb, zero image decoding, 100% deterministic):
  1. Custom map 29*00.cpk chip_id convention (20001..29999) + MapDrawManager::getTextureIndex
     linear-search simulation ([map_common(MAP_COMMON_IDS)] + [map.bin chips] + [extra_resources])
     to catch EVENT_TYPE_OBJECT image_id hijacking.
  2. 39*.cpk event resource integrity (*_event.bin decompile, extra_resources PNG existence in CPK,
     EVENT_TYPE_OBJECT image_id in extra_resources or MAP_COMMON_IDS).
  3. jp_rm_noscene conflict check reflecting build/static_patch/src/jp_rm_noscene.c runtime logic
     (restored story missions still listed in jp_rm_noscene.json without jp_rm_restored_manual.txt /
     jp_rm_restored.txt coverage or with stub 999000101.cpk master mapping).

Usage:
    python -I -X utf8 scripts/preflight_story_assets.py [--root build/out/story_reconstruct] [--areas 806,828] [--json out.json]
"""
from __future__ import annotations

import argparse
from collections import deque
import fnmatch
import hashlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")

for _p in (
    ROOT / "tools",
    ROOT / "tools" / "vendor",
    MAIN_ROOT / "tools" / "vendor",
    ROOT / "build" / "engine_overlay",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import event_bin_compiler as ebc  # noqa: E402
import map_bin_compiler as mbc  # noqa: E402
from story_backgrounds import linked_775, scene_links  # noqa: E402

try:
    import qa_story_gate1 as g1  # noqa: E402
except ImportError:  # (C-2) QA-only module excluded from release
    class _MissingGate1:
        def __getattr__(self, name: str):
            raise ImportError("(C-2) tools/qa_story_gate1.py required")

    g1 = _MissingGate1()  # type: ignore[assignment]

DEFAULT_ROOT = ROOT / "build" / "out" / "story_reconstruct"
DEFAULT_NOSCENE_JSON = ROOT / "build" / "engine_overlay" / "jp_rm_noscene.json"
DEFAULT_SWITCH_MST_CANDIDATES = (
    ROOT / "build" / "out" / "v021_gl_events" / "static" / "mst_decoded" / "F_SWITCH_MST.ndjson",
    MAIN_ROOT / "build" / "out" / "v021_gl_events" / "static" / "mst_decoded" / "F_SWITCH_MST.ndjson",
)
STUB_SCENE_CPK = "999000101.cpk"
MIN_DYNAMIC_SWITCH_ID = 1_000_000
# Strictly pinned allowlist for event.coord_bounds. Only the exact tuple
# (cpk file name, cpk sha256, map_id, event_id, source, x, y) is accepted:
# stage_828.json:19-33 north offscreen exit (-188px rebase), real-device verified in
# StoryLab-267-a828r13.apk (4be712af8859, acceptance.py check 828 PASS)
COORD_BOUNDS_ALLOWLIST = frozenset({
    (
        "398280202.cpk",
        "e24f37d6c320aac7ab4b33c512d232456d43d362eabe5d089605f10278ccfc93",
        9,
        200000,
        "p0.actor_move@168",
        491,
        -106,
    ),
})


def _is_coord_bounds_allowlisted(
    cpk_name: str,
    cpk_sha256: str | None,
    map_id: int,
    event_id: Any,
    source: str,
    x: int,
    y: int,
) -> bool:
    if not cpk_name or not cpk_sha256:
        return False
    return (cpk_name, cpk_sha256, map_id, event_id, source, x, y) in COORD_BOUNDS_ALLOWLIST


def _discover_area_cpks(area_dir: Path) -> tuple[list[Path], str]:
    """Discover CPKs in an area directory: deploy_bundle/cpks first, else area_dir/cpks & area_dir."""
    dep_cpks = area_dir / "deploy_bundle" / "cpks"
    if dep_cpks.is_dir():
        found = sorted(p for p in dep_cpks.glob("*.cpk") if p.is_file())
        if found:
            return found, "deploy_bundle/cpks"

    by_name: dict[str, Path] = {}
    cpks_sub = area_dir / "cpks"
    if cpks_sub.is_dir():
        for p in sorted(cpks_sub.glob("*.cpk")):
            if p.is_file():
                by_name.setdefault(p.name, p)
    for p in sorted(area_dir.glob("*.cpk")):
        if p.is_file():
            by_name.setdefault(p.name, p)
    return [by_name[k] for k in sorted(by_name)], ("cpks/root" if cpks_sub.is_dir() else "root")


def _parse_restored_file(path: Path) -> tuple[bool, set[str]]:
    """Parse jp_rm_restored_manual.txt / jp_rm_restored.txt matching jp_rm_noscene.c is_mission_restored()."""
    has_all = False
    ids: set[str] = set()
    if not path.is_file():
        return has_all, ids
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.upper() == "ALL":
            has_all = True
        elif line.isascii() and line.isdigit():
            val = int(line)
            if 0 < val <= 0xFFFFFFFF:
                ids.add(str(val))
    return has_all, ids


def _load_ndjson_by_key(path: Path, key_field: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return out
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        row = json.loads(line)
        key = row.get(key_field)
        if key is not None:
            out[str(key)] = row
    return out


def _read_cpk_entry_bytes(cpk_obj: g1.CpkFile, entry: g1.CpkEntry) -> bytes:
    """Read and transparently decompress one CPK entry without touching module-global caches."""
    raw = cpk_obj.read_entry(entry)
    if entry.extract_size == entry.file_size and not raw.startswith(b"CRILAYLA"):
        return raw
    if raw.startswith(b"CRILAYLA"):
        return g1._crilayla_decompress(raw)
    try:
        from cricodecs import cpk as _crikit

        pack = _crikit.Cpk.load_bytes(cpk_obj.raw, encoding="cp932")
        for fi in pack.file_infos():
            if fi.filename == entry.filename:
                return pack.file_bytes(fi.toc_index)
    except Exception:  # noqa: BLE001
        pass
    return g1._crilayla_decompress(g1._decrypt_jp_cpk_payload(raw, entry.filename))


def _load_noscene_missions(noscene_json: Path | None = None) -> dict[str, Any]:
    path = noscene_json or DEFAULT_NOSCENE_JSON
    if not path.is_file():
        return {}
    doc = json.loads(path.read_text(encoding="utf-8"))
    missions = doc.get("missions") if isinstance(doc, dict) else None
    return missions if isinstance(missions, dict) else {}


def _load_switch_mst_ids(path: Path | None = None) -> set[int] | None:
    """Load registered switch IDs from F_SWITCH_MST.ndjson; None falls back to >= 1_000_000."""
    candidates = [path] if path is not None else list(DEFAULT_SWITCH_MST_CANDIDATES)
    for cand in candidates:
        if cand is None or not cand.is_file():
            continue
        ids: set[int] = set()
        for raw in cand.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line:
                continue
            row = json.loads(line)
            val = row.get("8vAYn3IX") if isinstance(row, dict) else None
            if val is None and isinstance(row, dict):
                val = row.get("switch_id") or row.get("id")
            if val is not None:
                ids.add(int(val))
        return ids
    return None


def _is_valid_switch_id(sid: int, valid_switches: set[int] | None) -> bool:
    if sid < MIN_DYNAMIC_SWITCH_ID:
        return False
    if valid_switches is not None:
        return sid in valid_switches
    return True


def _step_actor_move(
    sx: float,
    sy: float,
    tx: float,
    ty: float,
    speed: float,
    frames: int,
    axis_order: int = 0,
) -> tuple[float, float]:
    """Simulate FFBE MapEventData primary-axis actor movement for `frames` ticks."""
    x, y = float(sx), float(sy)
    if speed <= 0.0:
        return float(tx), float(ty)
    for _ in range(max(0, frames)):
        dx, dy = tx - x, ty - y
        if abs(dx) <= 1e-6 and abs(dy) <= 1e-6:
            return float(tx), float(ty)
        rem = float(speed)
        if axis_order == 1:
            if abs(dy) > 1e-6:
                step = min(abs(dy), rem)
                y = float(ty) if abs(dy) <= rem else y + math.copysign(step, dy)
                rem -= step
            if rem > 1e-6 and abs(dx) > 1e-6:
                step = min(abs(dx), rem)
                x = float(tx) if abs(dx) <= rem else x + math.copysign(step, dx)
        else:
            if abs(dx) > 1e-6:
                step = min(abs(dx), rem)
                x = float(tx) if abs(dx) <= rem else x + math.copysign(step, dx)
                rem -= step
            if rem > 1e-6 and abs(dy) > 1e-6:
                step = min(abs(dy), rem)
                y = float(ty) if abs(dy) <= rem else y + math.copysign(step, dy)
    return x, y


def _check_event_layer_range(doc: dict[str, Any]) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    for m in doc.get("maps") or []:
        mid = m.get("map_id")
        for ev in m.get("events") or []:
            eid = ev.get("event_id")
            for pi, pg in enumerate(ev.get("pages") or []):
                layer = pg.get("layer")
                if layer is not None and not (0 <= int(layer) <= 3):
                    violations.append({
                        "map_id": mid,
                        "event_id": eid,
                        "page": pi,
                        "layer": int(layer),
                    })
    return violations


def _check_event_switch_refs(
    doc: dict[str, Any],
    valid_switches: set[int] | None,
) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    for m in doc.get("maps") or []:
        mid = m.get("map_id")
        for ev in m.get("events") or []:
            eid = ev.get("event_id")
            for pi, pg in enumerate(ev.get("pages") or []):
                for sw in pg.get("switches") or []:
                    if not isinstance(sw, dict):
                        continue
                    sid = int(sw.get("switch_id") or 0)
                    if sid != 0 and not _is_valid_switch_id(sid, valid_switches):
                        violations.append({
                            "map_id": mid,
                            "event_id": eid,
                            "page": pi,
                            "source": "page_switch",
                            "switch_id": sid,
                        })
                for ci, cmd in enumerate(pg.get("script") or []):
                    op = cmd.get("op")
                    code = cmd.get("code")
                    if op == "set_switch" or code == 0x0A:
                        sid = int(cmd.get("switch_id") or 0)
                        if sid != 0 and not _is_valid_switch_id(sid, valid_switches):
                            violations.append({
                                "map_id": mid,
                                "event_id": eid,
                                "page": pi,
                                "source": f"set_switch@{ci}",
                                "switch_id": sid,
                            })
                    elif op == "if_switch" or code == 0x18:
                        for cond in cmd.get("conditions") or []:
                            if not isinstance(cond, dict):
                                continue
                            sid = int(cond.get("switch_id") or 0)
                            if sid != 0 and not _is_valid_switch_id(sid, valid_switches):
                                violations.append({
                                    "map_id": mid,
                                    "event_id": eid,
                                    "page": pi,
                                    "source": f"if_switch@{ci}",
                                    "switch_id": sid,
                                })
    return violations


def _check_event_coord_bounds(
    doc: dict[str, Any],
    submap_dims: dict[int, tuple[int, int, str]],
    cpk_name: str = "",
    cpk_sha256: str | None = None,
) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    for m in doc.get("maps") or []:
        raw_mid = m.get("map_id")
        mid = int(raw_mid) if raw_mid is not None else -1
        dims = submap_dims.get(mid)
        if dims:
            max_x: int | None = dims[0] * ebc.TILE_PX
            max_y: int | None = dims[1] * ebc.TILE_PX
            map_cpk: str | None = dims[2]
        else:
            mw = int(m.get("width") or 0)
            mh = int(m.get("height") or 0)
            if mw > 0 and mh > 0:
                max_x = mw * ebc.TILE_PX
                max_y = mh * ebc.TILE_PX
                map_cpk = "event.bin"
            else:
                max_x = None
                max_y = None
                map_cpk = None

        def _check_pt(eid: Any, source: str, x: int, y: int) -> None:
            if _is_coord_bounds_allowlisted(cpk_name, cpk_sha256, mid, eid, source, x, y):
                return
            if x < 0 or y < 0:
                violations.append({
                    "map_id": mid,
                    "event_id": eid,
                    "source": source,
                    "x": x,
                    "y": y,
                    "bounds": [0, max_x, 0, max_y] if max_x is not None and max_y is not None else None,
                    "map_cpk": map_cpk,
                    "reason": "negative_coord",
                })
            elif max_x is not None and max_y is not None and not (0 <= x < max_x and 0 <= y < max_y):
                violations.append({
                    "map_id": mid,
                    "event_id": eid,
                    "source": source,
                    "x": x,
                    "y": y,
                    "bounds": [0, max_x, 0, max_y],
                    "map_cpk": map_cpk,
                    "reason": "out_of_bounds",
                })

        for ev in m.get("events") or []:
            eid = ev.get("event_id")
            _check_pt(eid, "disp", int(ev.get("disp_x") or 0), int(ev.get("disp_y") or 0))
            for pi, pg in enumerate(ev.get("pages") or []):
                for ci, cmd in enumerate(pg.get("script") or []):
                    if (cmd.get("op") == "actor_move" or cmd.get("code") == 0x07) and int(cmd.get("relative") or 0) == 0:
                        _check_pt(eid, f"p{pi}.actor_move@{ci}", int(cmd.get("x") or 0), int(cmd.get("y") or 0))
    return violations


def _check_event_overlap_move(doc: dict[str, Any]) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    start_x = float(doc.get("start_x") or 0)
    start_y = float(doc.get("start_y") or 0)
    for m in doc.get("maps") or []:
        mid = m.get("map_id")
        init_pos: dict[tuple[int, int], tuple[float, float]] = {
            (ebc.ACTOR_PLAYER, 0): (start_x, start_y),
        }
        for ev in m.get("events") or []:
            raw_eid = ev.get("event_id")
            if raw_eid is not None:
                init_pos[(ebc.ACTOR_EVENT, int(raw_eid))] = (
                    float(ev.get("disp_x") or 0),
                    float(ev.get("disp_y") or 0),
                )
        for ev in m.get("events") or []:
            eid = ev.get("event_id")
            for pi, pg in enumerate(ev.get("pages") or []):
                pos = dict(init_pos)
                active: dict[tuple[int, int], dict[str, Any]] = {}
                for ci, cmd in enumerate(pg.get("script") or []):
                    op = cmd.get("op")
                    code = cmd.get("code")
                    if op == "sync" or code == 0x01 or op in ("dialogue", "fade", "move_map") or code in (0x08, 0x0E, 0x05):
                        for ak, st in active.items():
                            pos[ak] = (st["tx"], st["ty"])
                        active.clear()
                    elif op == "wait" or code == 0x02:
                        w = max(0, int(cmd.get("frames") or 0))
                        for st in active.values():
                            st["wait"] += w
                    elif op == "actor_move" or code == 0x07:
                        ref = cmd.get("actor") or {}
                        atype = int(ref.get("type", -1))
                        aid = 0 if atype == ebc.ACTOR_PLAYER else int(ref.get("id", -1))
                        ak = (atype, aid)
                        rel = int(cmd.get("relative") or 0)
                        axis_order = int(cmd.get("axis_order") or 0)
                        sp_raw = int(cmd.get("speed") or 0)
                        default_pos = (start_x, start_y) if (atype == ebc.ACTOR_PLAYER or aid == 0) else (0.0, 0.0)
                        cx, cy = pos.get(ak, default_pos)

                        if ak in active:
                            prev = active[ak]
                            pspd = prev["speed"]
                            if pspd > 0.0:
                                ix, iy = _step_actor_move(
                                    prev["sx"],
                                    prev["sy"],
                                    prev["tx"],
                                    prev["ty"],
                                    pspd,
                                    prev["wait"],
                                    axis_order=prev["axis_order"],
                                )
                                cx, cy = ix, iy
                            else:
                                cx, cy = prev["tx"], prev["ty"]

                        if rel != 0:
                            # Relative offsets (including JP axis_order 0/1 pairs) bypass X/Y contention and reset tracking.
                            pos[ak] = (cx + float(cmd.get("x") or 0), cy + float(cmd.get("y") or 0))
                            active.pop(ak, None)
                            continue

                        tx = float(cmd.get("x") or 0)
                        ty = float(cmd.get("y") or 0)
                        if ak in active:
                            prev = active[ak]
                            same_target = abs(prev["tx"] - tx) <= 1e-6 and abs(prev["ty"] - ty) <= 1e-6
                            pspd = prev["speed"]
                            if not same_target and pspd > 0.0:
                                exp_frames = (abs(prev["tx"] - prev["sx"]) + abs(prev["ty"] - prev["sy"])) / pspd
                                wait_frames = prev["wait"]
                                shortfall = exp_frames - wait_frames
                                if shortfall >= 1.0:
                                    rem_x = abs(prev["tx"] - cx) > 1e-6
                                    rem_y = abs(prev["ty"] - cy) > 1e-6
                                    if (rem_x and abs(ty - cy) > 1e-6) or (rem_y and abs(tx - cx) > 1e-6):
                                        violations.append({
                                            "map_id": mid,
                                            "event_id": eid,
                                            "page": pi,
                                            "actor": ref,
                                            "prev_cmd": prev["cmd_idx"],
                                            "next_cmd": ci,
                                            "exp_frames": round(exp_frames, 2),
                                            "wait_frames": wait_frames,
                                            "shortfall": round(shortfall, 2),
                                            "prev_target": [prev["tx"], prev["ty"]],
                                            "cur_pos": [round(cx, 2), round(cy, 2)],
                                            "next_target": [tx, ty],
                                        })

                        if sp_raw <= 0:
                            pos[ak] = (tx, ty)
                            active.pop(ak, None)
                        else:
                            active[ak] = {
                                "sx": cx,
                                "sy": cy,
                                "tx": tx,
                                "ty": ty,
                                "speed": sp_raw / 10.0,
                                "axis_order": axis_order,
                                "wait": 0,
                                "cmd_idx": ci,
                            }
    return violations


def _check_scene_termination(
    doc: dict[str, Any],
    valid_switches: set[int] | None,
    is_story_scene: bool = True,
    *,
    stem: str = "",
    scene_stems: set[str] | None = None,
) -> list[str]:
    # The inn and plaza hand off to another file within mission 7800807.
    # Check all three files are packaged. Each is also checked separately,
    # including the destination, fade, dialogue and auto-run requirements.
    if stem in g1.EPILOGUE_780:
        missing = g1.EPILOGUE_780.keys() - (scene_stems or set())
        if missing:
            return [f"7800807 missing scene(s): {sorted(missing)}"]
        try:
            g1.check_780_epilogue(stem, doc)
        except ValueError as exc:
            return [str(exc)]
    if stem in linked_775.ROUTES:
        pair = next(v[1].split(",")[:2] for v in linked_775.RESOURCES.values() if stem in v[1].split(",")[:2])
        missing = set(pair) - (scene_stems or set())
        if missing:
            return [f"775 missing scene(s): {sorted(missing)}"]
        try:
            linked_775.check_route(stem, doc)
        except ValueError as exc:
            return [str(exc)]
    if stem in scene_links.LINKS:
        following = scene_links.LINKS[stem][0]
        if following not in (scene_stems or set()):
            return [f"missing linked scene {following}"]
        try:
            scene_links.check(stem, doc)
        except ValueError as exc:
            return [str(exc)]
    maps_list = [
        m for m in (doc.get("maps") or [])
        if isinstance(m, dict) and m.get("map_id") is not None
    ]
    maps_by_id = {int(m["map_id"]): m for m in maps_list}
    if not maps_by_id:
        return ["no submaps in *_event.bin"]

    has_any_end_scene = any(
        (cmd.get("op") == "end_scene" or cmd.get("code") == 92)
        for m in maps_list
        for ev in m.get("events") or []
        for pg in ev.get("pages") or []
        for cmd in pg.get("script") or []
    )

    raw_start = doc.get("start_map")
    start_map = int(raw_start) if raw_start is not None else -1
    if start_map not in maps_by_id:
        start_map = int(maps_list[0]["map_id"])

    init_state = (start_map, frozenset())
    visited: set[tuple[int, frozenset[int]]] = {init_state}
    queue: deque[tuple[int, frozenset[int]]] = deque([init_state])
    reached_end = False
    orphan_targets: list[str] = []
    missing_targets: list[int] = []

    while queue:
        mid, sw_on = queue.popleft()
        m = maps_by_id.get(mid)
        if not m:
            continue
        for ev in m.get("events") or []:
            for pg in ev.get("pages") or []:
                is_auto = int(pg.get("start_term") or 0) == ebc.START_TERM_AUTO
                script = pg.get("script") or []
                if not script:
                    continue
                cond_ok = True
                for sw in pg.get("switches") or []:
                    if not isinstance(sw, dict):
                        continue
                    sid = int(sw.get("switch_id") or 0)
                    want = bool(sw.get("enable"))
                    if sid == 0:
                        continue
                    if not _is_valid_switch_id(sid, valid_switches):
                        if want:
                            cond_ok = False
                            break
                        continue
                    if want != (sid in sw_on):
                        cond_ok = False
                        break
                if not cond_ok:
                    continue

                cur_sw = set(sw_on)
                for cmd in script:
                    op = cmd.get("op")
                    code = cmd.get("code")
                    if op == "set_switch" or code == 0x0A:
                        sid = int(cmd.get("switch_id") or 0)
                        if sid != 0 and _is_valid_switch_id(sid, valid_switches):
                            if int(cmd.get("enable") or 0):
                                cur_sw.add(sid)
                            else:
                                cur_sw.discard(sid)
                    elif (op == "end_scene" or code == 92) and is_auto:
                        reached_end = True
                    elif op == "change_scene" and (stem in g1.EPILOGUE_780 or stem in linked_775.ROUTES or stem in scene_links.LINKS) and is_auto:
                        reached_end = True
                    elif op == "move_map" or code == 0x05:
                        tmap = int(cmd.get("map_id") or 0)
                        if tmap not in maps_by_id:
                            if is_story_scene and tmap not in missing_targets:
                                missing_targets.append(tmap)
                            continue
                        tm = maps_by_id[tmap]
                        t_autos = [
                            tpg
                            for tev in tm.get("events") or []
                            for tpg in tev.get("pages") or []
                            if int(tpg.get("start_term") or 0) == ebc.START_TERM_AUTO and tpg.get("script")
                        ]
                        if not t_autos:
                            if is_story_scene and is_auto:
                                orphan_targets.append(f"map{tmap}:no_auto_event")
                        elif all(
                            any(
                                isinstance(s, dict)
                                and int(s.get("switch_id") or 0) != 0
                                and not _is_valid_switch_id(int(s.get("switch_id") or 0), valid_switches)
                                for s in (tpg.get("switches") or [])
                            )
                            for tpg in t_autos
                        ):
                            orphan_targets.append(f"map{tmap}:unregistered_switch")

                        nxt = (tmap, frozenset(cur_sw))
                        if nxt not in visited and len(visited) < 256:
                            visited.add(nxt)
                            queue.append(nxt)

                if is_auto and frozenset(cur_sw) != sw_on:
                    same_nxt = (mid, frozenset(cur_sw))
                    if same_nxt not in visited and len(visited) < 256:
                        visited.add(same_nxt)
                        queue.append(same_nxt)

    reasons: list[str] = []
    if not reached_end and (is_story_scene or has_any_end_scene):
        reasons.append("no reachable end_scene (code==92) from start_map auto-run chain")
    if orphan_targets:
        reasons.append(f"move_map target orphan auto-run: {sorted(set(orphan_targets))}")
    if missing_targets:
        reasons.append(f"move_map target submap missing: {missing_targets}")
    return reasons


def _build_scene_to_bases_from_master(
    missions: dict[str, dict[str, Any]],
    resources: dict[str, dict[str, Any]],
    area_prefixes: tuple[str, ...],
) -> dict[str, list[str]]:
    """Pair each scene stem with base map CPK name(s) via F_MISSION_MST progress groups."""
    out: dict[str, list[str]] = {}
    for mid, mrow in missions.items():
        if not mid.startswith(area_prefixes):
            continue
        ids = [rid.strip() for rid in str(mrow.get("q4f9IdMs") or "").split(",") if rid.strip()]
        groups = g1._mission_groups(mid, mrow, resources)
        by_progress: dict[str, list[dict[str, Any]]] = {}
        for row in groups:
            by_progress.setdefault(str(row.get("0G7J2vfD")), []).append(row)
        for rows in by_progress.values():
            scene_rows = [r for r in rows if str(r.get("dX0SkK3j")) == "300"]
            map_rows = [r for r in rows if str(r.get("dX0SkK3j")) == "200"]
            if not scene_rows or not map_rows:
                continue
            bname = Path(str(map_rows[0].get("pJ56sAEo"))).name
            for sr in scene_rows:
                stem = Path(str(sr.get("pJ56sAEo"))).stem
                out.setdefault(stem, [])
                if bname not in out[stem]:
                    out[stem].append(bname)
        if not groups and ids:
            # Fallback if progress-index grouping wasn't matched cleanly
            maps, scenes, _ = g1._resolve_assets(ids, resources)
            if len(maps) == 1:
                bname = Path(str(maps[0].get("pJ56sAEo"))).name
                for sc in scenes:
                    stem = Path(str(sc.get("pJ56sAEo"))).stem
                    out.setdefault(stem, [])
                    if bname not in out[stem]:
                        out[stem].append(bname)
    return out


def preflight_area(
    area_dir: Path,
    noscene_missions: dict[str, Any] | None = None,
    valid_switches: set[int] | None = None,
    _switch_loaded: bool = False,
) -> dict[str, Any]:
    """Run all static preflight checks on a single area directory."""
    t0 = time.perf_counter()
    area_id = area_dir.name
    area_prefixes = ("796", "866") if area_id == "796" else (area_id,)
    findings: list[dict[str, Any]] = []
    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}

    def add(section: str, status: str, name: str, detail: str, **extra: Any) -> None:
        st = status.upper()
        counts[st] += 1
        item: dict[str, Any] = {"section": section, "status": st, "name": name, "detail": detail}
        if extra:
            item["data"] = extra
        findings.append(item)

    if not area_dir.is_dir():
        add("area", "FAIL", area_id, f"area directory does not exist: {area_dir}")
        return {
            "area_id": area_id,
            "area_dir": str(area_dir),
            "verdict": "FAIL",
            "summary": counts,
            "findings": findings,
            "elapsed_seconds": round(time.perf_counter() - t0, 4),
        }

    cpk_paths, cpk_source = _discover_area_cpks(area_dir)
    if not cpk_paths:
        add("area", "SKIP", area_id, f"no CPKs found in {area_dir}")
        return {
            "area_id": area_id,
            "area_dir": str(area_dir),
            "cpk_source": cpk_source,
            "verdict": "SKIP",
            "summary": counts,
            "findings": findings,
            "elapsed_seconds": round(time.perf_counter() - t0, 4),
        }

    custom_map_cpks = [p for p in cpk_paths if fnmatch.fnmatch(p.name, "29*00.cpk")]
    other_map_cpks = [p for p in cpk_paths if p not in custom_map_cpks and fnmatch.fnmatch(p.name, "*00.cpk")]
    scene_cpks = [p for p in cpk_paths if fnmatch.fnmatch(p.name, "39*.cpk")]

    # ---- 1. Map CPKs (29*00.cpk chip_id convention + map.bin parse) --------
    parsed_maps: dict[str, dict[str, Any]] = {}
    map_sigs: dict[tuple[tuple[int, int, int], ...], list[str]] = {}
    for mp in custom_map_cpks + other_map_cpks:
        try:
            m_obj = g1.CpkFile(mp)
        except Exception as exc:  # noqa: BLE001
            add("map.cpk", "FAIL", mp.name, f"unparseable CPK: {type(exc).__name__}: {exc}")
            continue
        m_entry = m_obj.entry("map.bin")
        if m_entry is None:
            add("map.bin", "FAIL", mp.name, "missing map.bin")
            continue
        try:
            mdoc = mbc.parse_map_bin(_read_cpk_entry_bytes(m_obj, m_entry))
        except Exception as exc:  # noqa: BLE001
            add("map.bin", "FAIL", mp.name, f"map.bin parse error: {type(exc).__name__}: {exc}")
            continue

        parsed_maps[mp.name] = mdoc
        sig = tuple(
            (int(s.get("map_id")), int(s.get("w") or 0), int(s.get("h") or 0))
            for s in mdoc.get("submaps") or []
            if isinstance(s, dict) and s.get("map_id") is not None
        )
        map_sigs.setdefault(sig, []).append(mp.name)

        if g1.is_custom_map_cpk(mp.name):
            chips = mdoc.get("chips") or []
            bad_chips = [
                {"chip_id": int(cid), "filename": str(cname)}
                for cid, cname in chips
                if not (g1.CUSTOM_CHIP_ID_MIN <= int(cid) <= g1.CUSTOM_CHIP_ID_MAX)
            ]
            if bad_chips:
                add(
                    "map.chip_id", "FAIL", mp.name,
                    f"custom map chip_id outside {g1.CUSTOM_CHIP_ID_MIN}..{g1.CUSTOM_CHIP_ID_MAX}: "
                    + ", ".join(f"{c['chip_id']}:{c['filename']}" for c in bad_chips[:8]),
                    violations=bad_chips,
                )
            else:
                add(
                    "map.chip_id", "PASS", mp.name,
                    f"{len(chips)} chip_id(s) within {g1.CUSTOM_CHIP_ID_MIN}..{g1.CUSTOM_CHIP_ID_MAX}",
                )

    # ---- Load master tables if present (for base-map pairing & noscene) ----
    bundle = area_dir / "deploy_bundle"
    mis_path = bundle / "F_MISSION_MST.ndjson"
    res_path = bundle / "F_RESOURCE_MAP_MST.ndjson"
    missions = _load_ndjson_by_key(mis_path, "qo3PECw6")
    resources = _load_ndjson_by_key(res_path, "Nnb20keZ")
    master_scene_bases = _build_scene_to_bases_from_master(missions, resources, area_prefixes) if (missions and resources) else {}
    area_switch_path = next(
        (p for p in (bundle / "F_SWITCH_MST.ndjson", area_dir / "F_SWITCH_MST.ndjson") if p.is_file()),
        None,
    )
    if area_switch_path is not None:
        area_valid_switches = _load_switch_mst_ids(area_switch_path)
    elif _switch_loaded:
        area_valid_switches = valid_switches
    else:
        area_valid_switches = _load_switch_mst_ids()

    # ---- 2. Scene CPKs (39*.cpk integrity + getTextureIndex simulation) ----
    scene_stems = {p.stem for p in scene_cpks}
    for sp in scene_cpks:
        stem = sp.stem
        try:
            s_obj = g1.CpkFile(sp)
        except Exception as exc:  # noqa: BLE001
            add("event.cpk", "FAIL", sp.name, f"unparseable CPK: {type(exc).__name__}: {exc}")
            continue

        ev_entry = next((e for e in s_obj.entries if e.filename.endswith("_event.bin")), None)
        if ev_entry is None:
            add("event.parse", "FAIL", sp.name, "missing *_event.bin entry")
            continue

        try:
            doc = ebc.decompile_event_bin(_read_cpk_entry_bytes(s_obj, ev_entry))
        except Exception as exc:  # noqa: BLE001
            add("event.parse", "FAIL", sp.name, f"event.bin parse error: {type(exc).__name__}: {exc}")
            continue
        add("event.parse", "PASS", sp.name, f"decompiled {ev_entry.filename} ({len(doc.get('maps') or [])} submaps)")

        # Check extra_resources PNGs exist inside this 39*.cpk
        extra_list = doc.get("extra_resources") or []
        extra_map = {int(x["id"]): str(x["name"]) for x in extra_list}
        missing_pngs = [
            f"{int(x['id'])}:{x['name']}"
            for x in extra_list
            if str(x.get("name") or "").lower().endswith(".png") and s_obj.entry(str(x["name"])) is None
        ]
        if missing_pngs:
            add(
                "event.extra_png", "FAIL", sp.name,
                f"extra_resources PNG(s) missing from {sp.name}: {missing_pngs[:8]}",
                missing=missing_pngs,
            )
        else:
            png_cnt = sum(1 for x in extra_list if str(x.get("name") or "").lower().endswith(".png"))
            add("event.extra_png", "PASS", sp.name, f"{png_cnt} extra_resources PNG(s) present in {sp.name}")

        # Resolve paired map.bin chips for getTextureIndex simulation
        paired_bases: list[str] = list(master_scene_bases.get(stem, []))
        ovr = g1._SCENE_MAP_OVERRIDES.get(sp.name)
        if ovr and ovr not in paired_bases:
            paired_bases.append(ovr)
        if not paired_bases:
            ev_sig = tuple(
                (int(m.get("map_id")), int(m.get("width") or 0), int(m.get("height") or 0))
                for m in doc.get("maps") or []
                if isinstance(m, dict) and m.get("map_id") is not None
            )
            paired_bases.extend(map_sigs.get(ev_sig, []))
        if not paired_bases and custom_map_cpks:
            paired_bases.extend(mp.name for mp in custom_map_cpks)

        map_chips: dict[int, tuple[str, str]] = {}
        for bname in paired_bases:
            mdoc = parsed_maps.get(bname)
            if not mdoc:
                continue
            for cid, cname in mdoc.get("chips") or []:
                map_chips.setdefault(int(cid), (bname, str(cname)))

        # Simulate MapDrawManager::getTextureIndex for all EVENT_TYPE_OBJECT pages
        tex_failures: list[dict[str, Any]] = []
        obj_checks = 0
        for m in doc.get("maps") or []:
            for ev in m.get("events") or []:
                if int(ev.get("event_type", -1)) != 0:
                    continue
                for pi, pg in enumerate(ev.get("pages") or []):
                    if int(pg.get("disp", 0)) < 1 or "image_id" not in pg:
                        continue
                    obj_checks += 1
                    eid = int(pg["image_id"])
                    res = g1.simulate_get_texture_index(eid, extra_map, map_chips)
                    if res["status"] == "FAIL":
                        tex_failures.append({
                            "map_id": m.get("map_id"),
                            "event_id": ev.get("event_id"),
                            "page": pi,
                            **res,
                        })

        if tex_failures:
            msgs = []
            for f in tex_failures[:8]:
                if f["reason"] in ("hijacked_by_map_common", "hijacked_by_map_chips"):
                    msgs.append(
                        f"map{f['map_id']} eve{f['event_id']} p{f['page']}: "
                        f"collision_id={f['image_id']} expected={f['expected']} matched_first={f['hijacked_by']}"
                    )
                else:
                    msgs.append(
                        f"map{f['map_id']} eve{f['event_id']} p{f['page']}: "
                        f"undeclared image_id={f['image_id']} (not in extra_resources or {g1.MAP_COMMON_IDS_LABEL})"
                    )
            add("event.texture_index", "FAIL", sp.name, "; ".join(msgs), violations=tex_failures)
        else:
            add(
                "event.texture_index", "PASS", sp.name,
                f"{obj_checks} EVENT_TYPE_OBJECT ref(s) resolved cleanly (paired_maps={paired_bases or ['none']})",
            )

        # ---- 2b. event.layer_range (pages[].layer in 0..3) ----------------
        layer_bad = _check_event_layer_range(doc)
        if layer_bad:
            add(
                "event.layer_range", "FAIL", sp.name,
                "; ".join(
                    f"map{v['map_id']} eve{v['event_id']} p{v['page']}: layer={v['layer']} (must be 0..3)"
                    for v in layer_bad[:8]
                ),
                violations=layer_bad,
            )
        else:
            add("event.layer_range", "PASS", sp.name, "all page layers within 0..3")

        # ---- 2c. event.switch_ref (switches / set_switch in F_SWITCH_MST or >= 1_000_000) ----
        sw_bad = _check_event_switch_refs(doc, area_valid_switches)
        if sw_bad:
            add(
                "event.switch_ref", "FAIL", sp.name,
                "; ".join(
                    f"map{v['map_id']} eve{v['event_id']} p{v['page']} {v['source']}: switch_id={v['switch_id']}"
                    for v in sw_bad[:8]
                ),
                violations=sw_bad,
            )
        else:
            add("event.switch_ref", "PASS", sp.name, "all non-zero switch_id refs valid")

        # ---- 2d. event.coord_bounds (29*00.cpk submap bounds + non-negative coords) ----
        submap_dims: dict[int, tuple[int, int, str]] = {}
        for bname in paired_bases:
            if g1.is_custom_map_cpk(bname) and bname in parsed_maps:
                for sm in parsed_maps[bname].get("submaps") or []:
                    if isinstance(sm, dict) and sm.get("map_id") is not None:
                        submap_dims.setdefault(int(sm["map_id"]), (int(sm.get("w") or 0), int(sm.get("h") or 0), bname))
        sp_sha = None
        if any(entry[0] == sp.name for entry in COORD_BOUNDS_ALLOWLIST):
            sp_sha = hashlib.sha256(sp.read_bytes()).hexdigest()
        coord_bad = _check_event_coord_bounds(doc, submap_dims, sp.name, sp_sha)
        if coord_bad:
            add(
                "event.coord_bounds", "FAIL", sp.name,
                "; ".join(
                    f"map{v['map_id']} eve{v['event_id']} {v['source']}: ({v['x']},{v['y']}) {v['reason']}"
                    + (f" bounds={v['bounds']}" if v["bounds"] else "")
                    for v in coord_bad[:8]
                ),
                violations=coord_bad,
            )
        else:
            add(
                "event.coord_bounds", "PASS", sp.name,
                f"all event/move coords in bounds ({len(submap_dims)} custom submap(s) checked)",
            )

        # ---- 2e. event.overlap_move (same-actor colliding moves in sync block) ----
        overlap_bad = _check_event_overlap_move(doc)
        if overlap_bad:
            add(
                "event.overlap_move", "FAIL", sp.name,
                "; ".join(
                    f"map{v['map_id']} eve{v['event_id']} p{v['page']} @{v['prev_cmd']}->{v['next_cmd']}: "
                    f"exp={v['exp_frames']}f wait={v['wait_frames']}f short={v['shortfall']}f "
                    f"to1={v['prev_target']} cur={v['cur_pos']} to2={v['next_target']}"
                    for v in overlap_bad[:8]
                ),
                violations=overlap_bad,
            )
        else:
            add("event.overlap_move", "PASS", sp.name, "no overlapping same-actor moves")

        # ---- 2f. event.scene_termination (reachable end_scene + no orphan move_map) ----
        term_bad = _check_scene_termination(
            doc, area_valid_switches, is_story_scene=fnmatch.fnmatch(sp.name, "39*.cpk"),
            stem=stem, scene_stems=scene_stems,
        )
        if term_bad:
            add("event.scene_termination", "FAIL", sp.name, "; ".join(term_bad), reasons=term_bad)
        else:
            detail = ("reachable 7800807 transition verified" if stem in g1.EPILOGUE_780
                      else "reachable linked 775 transition verified" if stem in linked_775.ROUTES
                      else "reachable linked scene transition verified" if stem in scene_links.LINKS
                      else "reachable end_scene (code==92) verified")
            add("event.scene_termination", "PASS", sp.name, detail)

    # ---- 3. jp_rm_noscene conflict check (jp_rm_noscene.c trigger rules) ----
    ns_map = noscene_missions if noscene_missions is not None else _load_noscene_missions()
    scene_cpk_names = {p.name for p in scene_cpks}

    area_ns = {
        str(mid): info
        for mid, info in ns_map.items()
        if str((info or {}).get("area") or "") in area_prefixes or str(mid).startswith(area_prefixes)
    }

    restored_ns: list[tuple[str, list[str], str]] = []
    for mid, info in sorted(area_ns.items()):
        ns_scenes = [str(s).strip() for s in ((info or {}).get("scenes") or ()) if str(s).strip()]
        matched_cpks = [f"{s}.cpk" for s in ns_scenes if f"{s}.cpk" in scene_cpk_names]
        if matched_cpks:
            restored_ns.append((mid, ns_scenes, "cpk"))
            continue
        mrow = missions.get(mid)
        if isinstance(mrow, dict) and mrow.get("q4f9IdMs"):
            m_sids = [
                x.strip()
                for x in str(mrow.get("q4f9IdMs") or "").split(",")
                if len(x.strip()) == 9 and x.strip()[0] in ("3", "4")
            ]
            if m_sids and any(
                str((resources.get(sid) or {}).get("pJ56sAEo") or "").strip() not in ("", STUB_SCENE_CPK)
                for sid in m_sids
            ):
                restored_ns.append((mid, m_sids, "master"))

    if not restored_ns:
        add("jp_rm_noscene", "PASS", area_id, f"0 restored story missions in jp_rm_noscene ({len(area_ns)} area entries)")
    else:
        manual_candidates = [
            bundle / "jp_rm_restored_manual.txt",
            area_dir / "jp_rm_restored_manual.txt",
            bundle / "jp_rm_restored.txt",
            area_dir / "jp_rm_restored.txt",
        ]
        existing_restored_files = [p for p in manual_candidates if p.is_file()]
        has_all = False
        covered_ids: set[str] = set()
        for rf in existing_restored_files:
            f_all, f_ids = _parse_restored_file(rf)
            has_all = has_all or f_all
            covered_ids |= f_ids

        conflicts: list[dict[str, Any]] = []
        for mid, sids, src in restored_ns:
            reasons: list[str] = []
            if not existing_restored_files:
                reasons.append("jp_rm_restored_manual.txt/jp_rm_restored.txt missing")
            elif not has_all and mid not in covered_ids:
                reasons.append("mission missing from jp_rm_restored_manual.txt/jp_rm_restored.txt (jp_rm_noscene.c will force 13009)")

            if missions and resources:
                mrow = missions.get(mid)
                if isinstance(mrow, dict) and mrow.get("q4f9IdMs"):
                    m_sids = [
                        x.strip()
                        for x in str(mrow.get("q4f9IdMs") or "").split(",")
                        if len(x.strip()) == 9 and x.strip()[0] in ("3", "4")
                    ]
                    bad_res = [
                        (sid, str((resources.get(sid) or {}).get("pJ56sAEo") or "<missing>"))
                        for sid in m_sids
                        if str((resources.get(sid) or {}).get("pJ56sAEo") or "").strip() in ("", STUB_SCENE_CPK)
                    ]
                    if bad_res:
                        reasons.append(f"master scene resource stub/missing: {bad_res}")

            if reasons:
                conflicts.append({"mission_id": mid, "source": src, "scenes": sids, "reasons": reasons})

        if conflicts:
            summary_msgs = [f"{c['mission_id']} ({'; '.join(c['reasons'])})" for c in conflicts[:8]]
            add(
                "jp_rm_noscene", "FAIL", area_id,
                f"{len(conflicts)}/{len(restored_ns)} restored jp_rm_noscene mission(s) unprotected: "
                + ", ".join(summary_msgs),
                conflicts=conflicts,
            )
        else:
            add(
                "jp_rm_noscene", "PASS", area_id,
                f"{len(restored_ns)} restored jp_rm_noscene mission(s) protected (all={has_all}, file={existing_restored_files[0].name})",
            )

    verdict = "FAIL" if counts["FAIL"] else ("PASS" if counts["PASS"] else "SKIP")
    return {
        "area_id": area_id,
        "area_dir": str(area_dir),
        "cpk_source": cpk_source,
        "verdict": verdict,
        "summary": counts,
        "findings": findings,
        "elapsed_seconds": round(time.perf_counter() - t0, 4),
    }


def run_preflight(
    root: Path = DEFAULT_ROOT,
    areas: list[str] | None = None,
    noscene_json: Path | None = None,
    switch_mst: Path | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    noscene_missions = _load_noscene_missions(noscene_json)
    valid_switches = _load_switch_mst_ids(switch_mst)
    if areas:
        area_dirs = [root / a.strip() for a in areas if a.strip()]
    elif root.is_dir():
        area_dirs = sorted(p for p in root.iterdir() if p.is_dir() and p.name.isdigit())
    else:
        area_dirs = []

    area_reports = [
        preflight_area(
            ad,
            noscene_missions=noscene_missions,
            valid_switches=valid_switches,
            _switch_loaded=True,
        )
        for ad in area_dirs
    ]
    total_counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    for ar in area_reports:
        for k in total_counts:
            total_counts[k] += ar["summary"][k]

    if not area_reports:
        verdict = "FAIL"
    elif total_counts["FAIL"]:
        verdict = "FAIL"
    else:
        verdict = "PASS"

    return {
        "tool": "preflight_story_assets",
        "root": str(root),
        "verdict": verdict,
        "summary": total_counts,
        "areas": area_reports,
        "elapsed_seconds": round(time.perf_counter() - t0, 4),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="3-second static preflight gate for reconstructed FFBE story assets")
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="story_reconstruct root directory")
    ap.add_argument("--areas", default="", help="comma-separated area ids (default: all numeric subdirs)")
    ap.add_argument("--json", dest="json_out", type=Path, default=None, help="optional JSON output path")
    ap.add_argument("--noscene-json", type=Path, default=DEFAULT_NOSCENE_JSON, help="path to jp_rm_noscene.json")
    args = ap.parse_args(argv)

    area_list = [a.strip() for a in args.areas.split(",") if a.strip()] if args.areas else None
    report = run_preflight(root=args.root, areas=area_list, noscene_json=args.noscene_json)

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    s = report["summary"]
    print(
        f"PREFLIGHT verdict={report['verdict']} areas={len(report['areas'])} "
        f"PASS={s['PASS']} FAIL={s['FAIL']} SKIP={s['SKIP']} elapsed={report['elapsed_seconds']}s"
    )
    for ar in report["areas"]:
        for f in ar["findings"]:
            if f["status"] == "FAIL":
                print(f"  [FAIL] area={ar['area_id']} {f['section']} {f['name']}: {f['detail']}")
    return 0 if report["verdict"] != "FAIL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
