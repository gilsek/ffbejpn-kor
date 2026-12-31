#!/usr/bin/env python3
"""Compile Stage 6a (forest trail) of Story Event 796/866 (비정은 칠색) into live scene CPKs.

Reads:
  - translations/story-reconstruct/796_s6_s7_dialogues.json (35 dialogues: 14 in 601 + 21 in 602)
  - build/out/story_reconstruct/796/29796100.cpk (custom Stage 2-6 stitched map, submap 6: 601_602_forest 34x39)
  - Clean 3-file CPK template: D:/Downloads/ffbejpdata/ffbejpdata/737060701.cpk (no special pose PNGs needed)

Outputs (under build/out/story_reconstruct/796/):
  - 397960601.cpk (mission 7960601 / 8660601: 촐랑이와 냉혹한 검사, submap 6 left trail)
  - 397960602.cpk (mission 7960606 / 8660606: 설치한 덫, submap 6 right trail)

Verified BGM & Emotes (per s2_6_assets_and_bgm.json + 30fps CV tracking against jp_3_Eh-jIjWNl_I.mp4):
  - 397960601: 400322 (la322_dungeon_ghostship1.acb) -> 90f fadeout -> 400308 (la308_dungeon_way1.acb)
               -> 90f fadeout -> 400302 (la302_dungeon_forest1.acb);
               Shatal emotes: silence(5) @462.5s, note(2) @464.6s (after landing), sweat(8) @496.8s.
  - 397960602: 400206 (la206_town_bord1.acb) continuous;
               Shatal emote: question(6) @800.3s (with comedic look-around).

Note: Does NOT touch 397960603.cpk, 397960701.cpk, 397960702.cpk, or Ver766_B7LnP2TH.dat.

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_796_stage6a_cpks.py
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
JP_PACK = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")

for _p in (
    ROOT / "tools",
    ROOT / "tools" / "vendor",
    MAIN_ROOT / "tools" / "vendor",
    ROOT / "build",
    ROOT / "build" / "engine_overlay",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from cricodecs import cpk  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402

DIALOGUES_JSON = ROOT / "translations" / "story-reconstruct" / "796_s6_s7_dialogues.json"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796"
MAP_297961_CPK = OUT_DIR / "29796100.cpk"
TEMPLATE_3FILE = ebc.DEFAULT_TEMPLATE_CPK  # 737060701.cpk (3 event files, 0 extra PNGs)

SUBMAP_FOREST_ID = 6  # 601_602_forest (34x39 tiles, content_origin_world=[232, 232])

TELLERS_KO: dict[str, tuple[int, str]] = {
    "샤탈": (300000, "샤탈"),
    "효우": (300002, "효우"),
}


def _dialogue_map(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _scene_tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    used: dict[int, str] = {}
    for row in scene_json["dialogue"]:
        spk = str(row["ko_speaker"])
        tid, label = TELLERS_KO[spk]
        used[tid] = label
    return used


def _say(dmap: dict[str, dict[str, Any]], row_id: str, wait_tail: int = 160) -> dict[str, Any]:
    row = dmap[row_id]
    spk = str(row["ko_speaker"])
    tid, _ = TELLERS_KO[spk]
    ko = ebc.sanitize_ko_text(str(row["ko_text"])).replace("\n", "<br>")
    return {
        "say": f"<name={tid}><br>{ko}<wait={wait_tail}>",
        "text_id": int(row_id),
    }


# ---------------------------------------------------------------------------
# Scene 397960601 — 촐랑이와 냉혹한 검사 (29796100.cpk submap 6, left trail)
# ---------------------------------------------------------------------------

def build_scene_397960601_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": SUBMAP_FOREST_ID,
        "base_map_cpk": MAP_297961_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},  # CV: (551.7, 799.7), content_origin_world=[232, 232]
        "bgm": "la322_dungeon_ghostship1.acb",  # 400322 (JP corr=0.9107, EN corr=0.8653)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,  # Open the dialogue panel during the walk-in, not on the establishing shot.
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [],
        "extra_files": {},
        "actors": [
            {
                "name": "hyoh",
                "event_id": 200001,
                "npc_id": 100006800,
                "pos": (640, 547),  # CV t=429.50: (640.0, 547.0); walks left/down to (407, 634)
                "size": (58, 58),
                "dir": "left",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "shatal",
                "event_id": 200002,
                "npc_id": 100015300,
                "pos": (785, 549),  # CV t=429.50: (785.0, 548.5); walks left/down to (582, 604)
                "size": (58, 58),
                "dir": "left",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            # Walk-in from upper-right trail to clearing (429.5..434.0s)
            {
                "parallel": [
                    {"move": "hyoh", "to_pos": (407, 634), "speed": 28, "axis_order": 0},
                    {"move": "shatal", "to_pos": (582, 604), "speed": 26, "axis_order": 0},
                    {"wait": 55},
                    {"letterbox": True},
                    {"wait": 10},
                    _say(dmap, "210001"),
                    {"wait": 120},
                    {"dir": "hyoh", "facing": "right"},
                ]
            },
            {"dir": "hyoh", "facing": "right", "sync": True},
            {"wait": 24},
            {"dir": "shatal", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210002"),
            {"wait": 16},
            {"dir": "shatal", "facing": "left", "sync": True},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            {"wait": 16},
            # Shatal steps 1 tile left to (523, 604) [CV: (523.3, 603.7)] & BGM 400322 fades out (90f)
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (523, 604), "speed": 15},
                    {"bgm_fadeout": 90},
                    _say(dmap, "210006"),
                ]
            },
            {"dir": "shatal", "facing": "left", "sync": True},
            # Silence beat + Shatal ellipsis (...) emote [CV: 461.5..463.0s]
            {"wait": 24},
            {"emote": "shatal", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            # BGM 400308 (la308_dungeon_way1.acb) kicks in as Shatal turns down, hops (604->517->604),
            # and pops music-note (♪) emote [CV: 463.8..465.5s]
            {"dir": "shatal", "facing": "down", "sync": True},
            {"bgm": "la308_dungeon_way1.acb", "fade": 0},
            # An emote in the upward move's sync group freezes Shatal at the apex
            # behind the bubble. The JP note appears over the next line, on the ground.
            {"move": "shatal", "to_pos": (523, 517), "speed": 48, "face_dir": False, "animate": False},
            {"move": "shatal", "to_pos": (523, 604), "speed": 48, "face_dir": False, "animate": False},
            {
                "parallel": [
                    {"emote": "shatal", "kind": "note", "frames": 80, "offset_x": 0, "offset_y": -10},
                    _say(dmap, "210007"),
                ]
            },
            {"wait": 16},
            _say(dmap, "210008"),
            {"dir": "shatal", "facing": "up", "sync": True},
            {"wait": 16},
            # Shatal faces up sniffling during gap#8->9 & 210009; Hyoh turns down & silently walks south to (407, 1126)
            # while BGM 400308 fades out (90f) [CV: 473.5..480.2s]
            {
                "parallel": [
                    _say(dmap, "210009"),
                    {"dir": "hyoh", "facing": "down"},
                    {"wait": 24},
                    {"bgm_fadeout": 90},
                    {"move": "hyoh", "to_pos": (407, 1126), "speed": 20},
                ]
            },
            {"wait": 24},
            # Comedic silence: Shatal starts 210010 still facing up, then turns left asking for a handkerchief
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"wait": 45},
                    {"dir": "shatal", "facing": "left"},
                ]
            },
            {"wait": 18},
            # Camera pans south (552, 800) -> (552, 1090) [CV: (551.7, 1089.8)], BGM 400302 starts,
            # Shatal chases down to (407, 894) [CV: (406.7, 893.8)] during 210011
            {"bgm": "la302_dungeon_forest1.acb", "fade": 0},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 1090), "speed": 35}},
                    {"move": "shatal", "to_pos": (407, 894), "speed": 40, "axis_order": 0},
                    _say(dmap, "210011"),
                ]
            },
            {"dir": "shatal", "facing": "down", "sync": True},
            {"wait": 16},
            # Hyoh replies (210012) and resumes walking south then right along lower forest path
            _say(dmap, "210012"),
            {"wait": 12},
            {
                "parallel": [
                    {"move": "hyoh", "to_pos": (407, 1416), "speed": 22},
                    {"wait": 30},
                    {"move": "shatal", "to_pos": (407, 952), "speed": 18},
                    _say(dmap, "210013"),
                ]
            },
            {"dir": "shatal", "facing": "down", "sync": True},
            {"wait": 14},
            # Shatal sweat(8) emote at 496.8s during 210014 while Hyoh turns right along (407->755, 1416)
            {
                "parallel": [
                    {"emote": "shatal", "kind": "sweat", "frames": 80, "offset_x": 0, "offset_y": -10},
                    {"move": "hyoh", "to_pos": (755, 1416), "speed": 24},
                    _say(dmap, "210014"),
                ]
            },
            # Exit: Hyoh walks down offscreen at x=755; Shatal chases straight south down the path
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "hyoh", "to_pos": (755, 1700), "speed": 24},
                    {"move": "shatal", "to_pos": (407, 1416), "speed": 30},
                ]
            },
            {"hide": "hyoh", "sync": True},
            {"wait": 20},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960602 — 설치한 덫 (29796100.cpk submap 6, right trail)
# ---------------------------------------------------------------------------

def build_scene_397960602_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": SUBMAP_FOREST_ID,
        "base_map_cpk": MAP_297961_CPK,
        "start_tile": (23, 24),
        "start_dir": "up",
        "camera": {"pos": (1381, 1430)},  # CV t=682.82: (1380.9, 1430.3)
        "bgm": "la206_town_bord1.acb",  # 400206 continuous (JP corr=0.9704, EN corr=0.9407)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,  # Pan up the trail first, then open the panel at line 1.
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [],
        "extra_files": {},
        "actors": [
            {
                "name": "hyoh",
                "event_id": 200001,
                "npc_id": 100006800,
                "pos": (1381, 1265),  # Walks north to (1381, 605) [CV: (1380.9, 605.3)]
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "shatal",
                "event_id": 200002,
                "npc_id": 100015300,
                "pos": (1323, 1488),  # CV t=682.82: (1322.6, 1488.1); walks north to (1323, 720)
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            # Walk-in north up right forest trail (682.8..689.0s); camera pans (1381, 1430) -> (1381, 800)
            {
                "parallel": [
                    {"camera": {"to_pos": (1381, 800), "speed": 15}},
                    {"move": "hyoh", "to_pos": (1381, 605), "speed": 18},
                    {"move": "shatal", "to_pos": (1323, 720), "speed": 18},
                ]
            },
            {"dir": "hyoh", "facing": "up", "sync": False},
            {"dir": "shatal", "facing": "up", "sync": True},
            {"letterbox": True},
            {"wait": 16},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 12},
            # Shatal gloom(3) emote at 703.8s (gap#4->5)
            {"emote": "shatal", "kind": "gloom", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210005"),
            {"wait": 12},
            # Hyoh silence(5) '...' emote at 710.1s (gap#5->6) before turning left for 210006
            {"emote": "hyoh", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            # Hyoh turns slightly left toward Shatal while explaining the trap (210006..210008)
            {"dir": "hyoh", "facing": "left", "sync": True},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            # Shatal startled step back to (1323, 807) [CV: (1322.6, 807.1)] during 210008
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (1323, 807), "speed": 28, "face_dir": False},
                    _say(dmap, "210008"),
                ]
            },
            {"wait": 16},
            {"dir": "hyoh", "facing": "up", "sync": True},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            # Shatal walks north right up beside Hyoh to (1323, 634) [CV: (1322.6, 633.7)] during 210011
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (1323, 634), "speed": 22},
                    _say(dmap, "210011"),
                ]
            },
            {"wait": 16},
            {"dir": "shatal", "facing": "right", "sync": True},
            _say(dmap, "210012"),
            {"wait": 16},
            # Shatal continues facing right toward Hyoh (210012..210018)
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 16},
            _say(dmap, "210015"),
            {"wait": 16},
            _say(dmap, "210016"),
            {"wait": 16},
            {"dir": "hyoh", "facing": "left", "sync": True},
            _say(dmap, "210017"),
            {"wait": 16},
            # Shatal stays facing right during 210018, then turns down facing camera for 210019
            _say(dmap, "210018"),
            {"wait": 16},
            {"dir": "shatal", "facing": "down", "sync": True},
            # While Shatal boasts facing down (210019), Hyoh silently walks north & left offscreen
            # CV: (1381, 605) -> (1381, 344) -> (1266, 344) -> (1266, 170)
            {
                "parallel": [
                    _say(dmap, "210019"),
                    {"move": "hyoh", "to_pos": (1266, 344), "speed": 40, "axis_order": 1},
                    {"wait": 96},
                    {"move": "hyoh", "to_pos": (1266, 170), "speed": 40},
                ]
            },
            {"hide": "hyoh", "sync": True},
            {"wait": 14},
            # Shatal turns up before 210020, then pops question(6) emote [CV: 799.5..800.3s]
            {"dir": "shatal", "facing": "up", "sync": True},
            _say(dmap, "210020"),
            {"wait": 12},
            {
                "parallel": [
                    {"emote": "shatal", "kind": "question", "frames": 80, "offset_x": 0, "offset_y": -10},
                    {"wait": 45},
                    {"dir": "shatal", "facing": "right"},
                    {"wait": 30},
                    {"dir": "shatal", "facing": "down"},
                    {"wait": 30},
                    {"dir": "shatal", "facing": "left"},
                    {"wait": 30},
                    {"dir": "shatal", "facing": "right"},
                    {"wait": 30},
                    {"dir": "shatal", "facing": "up"},
                ]
            },
            _say(dmap, "210021"),
            {"wait": 16},
            {"letterbox": False},
            # Exit: Shatal runs up->left->up chasing Hyoh offscreen north
            # CV: (1323, 634) -> (1323, 575) -> (1208, 575) -> (1208, 170)
            {"move": "shatal", "to_pos": (1323, 575), "speed": 28},
            {"move": "shatal", "to_pos": (1208, 575), "speed": 28},
            {"move": "shatal", "to_pos": (1208, 170), "speed": 28},
            {"wait": 20},
            {"bgm_fadeout": 60},
        ],
    }


def verify_cpk_roundtrip(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    target_map_id: int,
) -> dict[str, Any]:
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpk_path}")
    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    rebuilt = ebc.compile_event_bin(doc)
    if rebuilt != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_dims: dict[str, tuple[int, int]] = {}
    for pfn in expected_pngs:
        im = Image.open(io.BytesIO(files[pfn]))
        png_dims[pfn] = im.size

    tm = next(m for m in doc["maps"] if m["map_id"] == target_map_id)
    for ev in tm["events"][1:]:
        pg = ev["pages"][0]
        if ev["event_type"] == ebc.EVENT_TYPE_OBJECT and "image_id" in pg:
            if pg["dir"] != 0:
                raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} static image_id has dir={pg['dir']} != 0")
            fn = res_by_id[pg["image_id"]]
            pw, ph = png_dims[fn]
            ix, iy, w, h = pg["image_x"], pg["image_y"], ev["width"], ev["height"]
            if ix < 0 or iy < 0 or ix + w > pw or iy + h > ph:
                raise RuntimeError(
                    f"{cpk_path.name}: ev {ev['event_id']} rect ({ix},{iy},{w},{h}) exceeds {fn} ({pw},{ph})"
                )

    script = tm["events"][0]["pages"][0]["script"]
    ops = [c["op"] for c in script]
    if ops[-1] != "end_scene":
        raise RuntimeError(f"{cpk_path.name}: director script does not end with end_scene")
    for c in script:
        if c["op"] == "bgm_fadeout" and c.get("fade_frames", 0) < 60:
            raise RuntimeError(f"{cpk_path.name}: bgm_fadeout < 60f: {c}")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    return {
        "cpk": str(cpk_path),
        "size": cpk_path.stat().st_size,
        "files": sorted(files),
        "submaps": len(submaps),
        "target_map": target_map_id,
        "events": len(tm["events"]),
        "script_cmds": len(ops),
        "text_rows": len(text_lines),
        "bgms": [c["name"] for c in script if c["op"] == "bgm"],
        "bgm_fadeouts": [c["fade_frames"] for c in script if c["op"] == "bgm_fadeout"],
        "emotes": [(c["actor"], c["emote_id"]) for c in script if c["op"] == "emote"],
    }


def verify_keyframe_accuracy(out_dir: Path) -> float:
    """Verify compiled camera & actor keyframe coordinates against 30fps CV ground truth (<= 2.0px)."""
    # (stem, label, kind, target_id_or_index, cv_x, cv_y)
    # kind: 'cam' (ith camera cmd), 'ev' (event disp_x/disp_y), 'move' (ith actor_move for actor_id)
    checks = [
        # 397960601
        ("397960601", "601 cam_start", "cam", 0, 551.7, 799.7),
        ("397960601", "601 cam_pan_south", "cam", -1, 551.7, 1089.8),
        ("397960601", "601 hyoh_init", "ev", 200001, 640.0, 547.0),
        ("397960601", "601 shatal_init", "ev", 200002, 785.0, 548.5),
        ("397960601", "601 hyoh_stop1", "move", (200001, 0), 406.7, 633.7),
        ("397960601", "601 shatal_stop1", "move", (200002, 0), 581.7, 603.7),
        ("397960601", "601 shatal_step_left", "move", (200002, 1), 523.3, 603.7),
        ("397960601", "601 shatal_hop_peak", "move", (200002, 2), 523.3, 517.0),
        ("397960601", "601 hyoh_walk_south", "move", (200001, 1), 406.7, 1125.5),
        ("397960601", "601 shatal_chase", "move", (200002, 4), 406.7, 893.8),
        ("397960601", "601 shatal_step_south", "move", (200002, 5), 406.7, 952.1),
        # 397960602
        ("397960602", "602 cam_start", "cam", 0, 1380.9, 1430.3),
        ("397960602", "602 cam_north", "cam", -1, 1380.9, 799.7),
        ("397960602", "602 shatal_init", "ev", 200002, 1322.6, 1488.1),
        ("397960602", "602 hyoh_stop", "move", (200001, 0), 1380.9, 605.3),
        ("397960602", "602 shatal_stop1", "move", (200002, 0), 1322.6, 720.4),
        ("397960602", "602 shatal_recoil", "move", (200002, 1), 1322.6, 807.1),
        ("397960602", "602 shatal_beside", "move", (200002, 2), 1322.6, 633.7),
        ("397960602", "602 shatal_exit_turn", "move", (200002, 4), 1207.5, 575.3),
    ]
    docs: dict[str, dict[str, Any]] = {}
    max_err = 0.0
    for stem, label, kind, target, cvx, cvy in checks:
        if stem not in docs:
            _, raw = ebc.extract_event_bin_from_cpk(out_dir / f"{stem}.cpk")
            docs[stem] = ebc.decompile_event_bin(raw)
        tm = next(m for m in docs[stem]["maps"] if m["map_id"] == SUBMAP_FOREST_ID)
        script = tm["events"][0]["pages"][0]["script"]
        if kind == "cam":
            cams = [c for c in script if c["op"] == "camera"]
            px, py = cams[target]["x"], cams[target]["y"]
        elif kind == "ev":
            ev = next(e for e in tm["events"] if e["event_id"] == target)
            px, py = ev["disp_x"], ev["disp_y"]
        else:
            aid, idx = target
            moves = [c for c in script if c["op"] == "actor_move" and c["actor"]["id"] == aid and c["speed"] > 0]
            px, py = moves[idx]["x"], moves[idx]["y"]
        dx, dy = abs(px - cvx), abs(py - cvy)
        err = max(dx, dy)
        max_err = max(max_err, err)
        if err > 2.0:
            raise RuntimeError(f"FAIL {label}: compiled=({px},{py}) cv=({cvx},{cvy}) err={err:.2f}px > 2.0px")
        print(f"  OK {label:22s}: compiled=({px:4d},{py:4d})  cv=({cvx:6.1f},{cvy:6.1f})  err=({dx:.1f},{dy:.1f})px")
    return max_err


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    data = json.loads(DIALOGUES_JSON.read_text(encoding="utf-8"))
    scenes_by_id = {int(s["scene_id"]): s for s in data["scenes"]}

    sub_297961 = ebc.load_submaps_from_map_cpk(MAP_297961_CPK)
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs = [
        ("397960601", build_scene_397960601_spec(scenes_by_id[397960601]), TEMPLATE_3FILE, []),
        ("397960602", build_scene_397960602_spec(scenes_by_id[397960602]), TEMPLATE_3FILE, []),
    ]

    total_rows = 0
    for stem, spec, tpl, pngs in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, sub_297961, SUBMAP_FOREST_ID)
        total_rows += rep["text_rows"]
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    expected_total = len(scenes_by_id[397960601]["dialogue"]) + len(scenes_by_id[397960602]["dialogue"])
    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")

    print("\n--- Keyframe Coordinate Accuracy (<= 2.0px) ---")
    max_err = verify_keyframe_accuracy(out_dir)
    print(f"\nALL 2 STAGE 6a CPKs VERIFIED ({total_rows}/{expected_total} dialogues, max_err={max_err:.2f}px).")


if __name__ == "__main__":
    main()
