#!/usr/bin/env python3
"""Compile the 4 exact-map mid-stage scenes of Story Event 796/866 (비정은 칠색) into live scene CPKs.

Scenes compiled (1:1 surviving original maps in ffbejpdata):
  1. 397960301.cpk (Stage 3, mission 7960301: 긴급 임무)
     -> 550110100.cpk submap #0 (map_id=501101, 17x36), BGM 400301 (la301_dungeon_temple1.acb)
  2. 397960603.cpk (Stage 6, mission 7960608: 진범)
     -> 550410100.cpk submap #0 (map_id=504101, 33x24; Part 1 cliff -> internal fade -> Part 2 elevator),
        BGMs 400313 (la313_dungeon_firmground1.acb) -> silence -> 400317 (la317_dungeon_ruins1.acb)
  3. 397960701.cpk (Stage 7, mission 7960701: 정을 버리는 강함)
     -> 429406400.cpk submap #4 (map_id=294064, 48x50; full circular elevator + upper railing),
        BGM 400317 (la317_dungeon_ruins1.acb)
  4. 397960702.cpk (Stage 7, mission 7960707: 배신자의 최후)
     -> 550410200.cpk submap #0 (map_id=504102, 13x26),
        BGM 400320 (la320_dungeon_fortress1.acb) -> silent execution climax

Note: Does NOT modify Ver766_B7LnP2TH.dat (merged by a separate final packaging pass).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_796_exact_mid_cpks.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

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
import cpk_inplace  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
from story_backgrounds import lift_796  # noqa: E402

S2_S3_JSON = ROOT / "translations" / "story-reconstruct" / "796_s2_s3_dialogues.json"
S6_S7_JSON = ROOT / "translations" / "story-reconstruct" / "796_s6_s7_dialogues.json"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796"

TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 3 event files, 0 PNG slots
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "131020101.cpk"  # pose and two scrolling shaft sheets

MAP_501101_CPK = JP_PACK / "550110100.cpk"  # submap 0 (17x36) for 397960301
MAP_504101_CPK = JP_PACK / "550410100.cpk"  # submap 0 (33x24) for 397960603
MAP_294064_CPK = JP_PACK / "429406400.cpk"  # submap 4 (48x50) for 397960701
MAP_504102_CPK = JP_PACK / "550410200.cpk"  # submap 0 (13x26) for 397960702

POSE_SHATAL_DOMINO_CPK = JP_PACK / "550611501.cpk"  # npc100015301.png (232x290), npc100015401.png (174x116)
POSE_HYOH_FULL_CPK = JP_PACK / "550611704.cpk"      # npc100006801.png (638x928)

TELLERS_KO: dict[str, tuple[int, str]] = {
    "샤탈": (300000, "샤탈"),
    "도미노": (300001, "도미노"),
    "효우": (300002, "효우"),
}


def extract_file_from_cpk(cpk_path: Path, filename: str) -> bytes:
    raw = cpk_path.read_bytes()
    pack = cpk.Cpk.load_bytes(raw, encoding="cp932")
    hdr, _, _ = cpk_inplace._table(raw, 0)
    toc, _, _ = cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    target = filename.lower()
    for r in range(toc.row_count):
        fn = toc.string_raw(r, "FileName").decode("cp932", "replace")
        if fn.lower() == target:
            return pack.file_bytes(r)
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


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
# 1. Scene 397960301 — 긴급 임무 (501101 submap 0, 17x36)
# ---------------------------------------------------------------------------

def build_scene_397960301_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_501101_CPK,
        "start_tile": (8, 22),
        "start_dir": "down",
        "camera": {"pos": (493, 1362)},  # 30fps CV-calibrated fixed camera (493.4, 1362.0; ncc=0.936)
        "bgm": "la301_dungeon_temple1.acb",  # 400301 (ACB chroma corr 0.9965)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,  # opens at 17.17s when Domino stops; closes at 79.90s
        "tellers": _scene_tellers(scene_json),
        "actors": [
            {
                "name": "shatal",
                "event_id": 200001,
                "npc_id": 100015300,
                "pos": (435, 1276),  # tile (7.5, 22.0); CV (435.1, 1276.4)
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "domino",
                "event_id": 200002,
                "npc_id": 100015400,
                "pos": (435, 812),  # enters from north offscreen -> walks +232px to 1044 @ speed=20 (116f)
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            {"wait": 24},
            # Domino enters from north (812 -> 1044 @ speed=20 = 116f ≈ 1.93s)
            {"move": "domino", "to_pos": (435, 1044), "speed": 20},
            {"wait": 10},
            {"letterbox": True},
            {"wait": 10},
            {"dir": "shatal", "facing": "up", "sync": True},
            _say(dmap, "210001", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210002", wait_tail=160),
            {"wait": 16},
            # Domino steps closer south in front of Shatal (1044 -> 1178 @ speed=20 = 67f ≈ 1.12s)
            {"move": "domino", "to_pos": (435, 1178), "speed": 20},
            {"wait": 16},
            _say(dmap, "210003", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210004", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210005", wait_tail=160),
            {"wait": 18},
            # Shatal faces down on 210006 and start of 210007 (JP t=44..50s), then turns back up mid-210007 (JP t=52s)
            {"dir": "shatal", "facing": "down", "sync": True},
            _say(dmap, "210006", wait_tail=140),
            {"wait": 18},
            {
                "parallel": [
                    _say(dmap, "210007", wait_tail=160),
                    {"wait": 90},
                    {"dir": "shatal", "facing": "up"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210008", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210009", wait_tail=160),
            {"wait": 18},
            _say(dmap, "210010", wait_tail=160),
            {"wait": 12},
            # Domino gloom(3) emote in gap#10->11 (t=75.4s)
            {"emote": "domino", "kind": "gloom", "frames": 60},
            {"wait": 12},
            _say(dmap, "210011", wait_tail=140),
            {"wait": 18},
            {"letterbox": False},
            {"wait": 50},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 397960603 — 진범 (504101 submap 0, 33x24; Part 1 cliff + Part 2 elevator)
# ---------------------------------------------------------------------------

def build_scene_397960603_spec(
    scene_json: dict[str, Any],
    shatal_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    # stage_796.json remaps the calibrated cast positions after the existing
    # staging edits. Camera and scenery share this in-bounds world origin.
    cx = lift_796.LEFT[603] + 320
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_504101_CPK,
        "start_tile": (20, 10),
        "start_dir": "up",
        "camera": {"pos": (cx, 568)},
        "bgm": "la313_dungeon_firmground1.acb",  # 400313 (ACB chroma corr 0.9811)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,  # opens at 873.6s; closes at 909.9s; reopens at 916.6s; closes at 949.2s
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc100015301.png"},
        ],
        "extra_files": {
            "npc100015301.png": shatal_sp_png,
        },
        "actors": [
            {
                "name": "hyoh",
                "event_id": 200001,
                "npc_id": 100006800,
                "pos": (1189, 464),  # cliff edge overlooking elevator shaft (CV-calibrated)
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "shatal",
                "event_id": 200002,
                "npc_id": 100015300,
                "pos": (1130, 551),  # CV (1130.3, 551.4)
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "domino",
                "event_id": 200003,
                "npc_id": 100015400,
                "pos": (1006, 277),  # Part 2: lower rim of circular elevator on 504101#0 (CV 1006.9, 276.9)
                "size": (58, 58),
                "dir": "up",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "shatal_prone",
                "event_id": 200004,
                "image_id": 30001,
                "image_x": 0,
                "image_y": 174,  # cell [0,3] face-down prone on elevator grate
                "size": (58, 58),
                "pos": (919, 30),
                "dir": "down",  # static image_id MUST keep dir=0
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "shatal_crouch",
                "event_id": 200005,
                "image_id": 30001,
                "image_x": 0,
                "image_y": 232,  # cell [0,4] crouching recovery on elevator grate
                "size": (58, 58),
                "pos": (919, 30),
                "dir": "down",  # static image_id MUST keep dir=0
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            # --- Part 1: Cliff edge (871.4s - 910.6s) ---
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210002", wait_tail=160),
            {"wait": 18},
            _say(dmap, "210003", wait_tail=160),
            {"wait": 18},
            _say(dmap, "210004", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210005", wait_tail=140),
            {"wait": 14},
            # Hyoh steps right behind Shatal (897.6s); Shatal stays facing up during 210006 before cliff leap
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (1130, 522), "speed": 15},
                    {"move": "hyoh", "to_pos": (1159, 493), "speed": 18},
                ]
            },
            _say(dmap, "210006", wait_tail=100),
            {"wait": 18},
            # Shatal faces the camera as Hyoh carries him over the ledge. Both
            # disappear into the dark shaft together before the scream.
            {"dir": "shatal", "facing": "down"},
            {"dir": "hyoh", "facing": "up"},
            {
                "parallel": [
                    {"move": "hyoh", "to_pos": (1159, 0), "speed": 110, "animate": False, "face_dir": False},
                    {"move": "shatal", "to_pos": (1130, 0), "speed": 110, "animate": False, "face_dir": False},
                ]
            },
            {"hide": "hyoh"},
            {"hide": "shatal", "sync": True},
            _say(dmap, "210007", wait_tail=160),
            {"wait": 24},
            # Internal 5.5s fade-to-black transition (910.4-916.0s) + BGM 400313 fadeout to silence
            {"letterbox": False},
            {"bgm_fadeout": 120},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"wait": 90},
            # --- Part 2: Circular elevator platform on 504101#0 (916.0s - 951.75s) ---
            # Replace the empty ledge during the blackout. Y=268 used to be
            # clamped to 568, pinning the prone pose to the status bar.
            {"hide": "ledge", "sync": False},
            *({"show": name, "sync": False} for name in lift_796.NAMES),
            {"camera": {"to_pos": (cx, 568), "speed": 0}},
            {"teleport": "shatal", "to_pos": (919, 30)},
            {"teleport": "hyoh", "to_pos": (1093, 30)},
            {"dir": "shatal", "facing": "down"},
            {"dir": "hyoh", "facing": "down"},
            {"dir": "domino", "facing": "up"},
            {"show": "shatal_prone"},
            {"show": "domino", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"wait": 16},
            {"letterbox": True},
            {"wait": 10},
            # Silent recovery beats (210008-210010)
            _say(dmap, "210008", wait_tail=100),
            {"wait": 20},
            _say(dmap, "210009", wait_tail=160),
            {"wait": 18},
            # Shatal pushes up into crouching pose at 926.6s (210010)
            {"swap_pose": ("shatal_prone", "shatal_crouch")},
            _say(dmap, "210010", wait_tail=160),
            {"wait": 24},
            {"camera": {"to_pos": (cx, 742), "speed": 35}},
            # Shatal stands up (932.6s), spots Domino -> BGM 400317 starts + '!' emote (934.2s)
            {"swap_pose": ("shatal_crouch", "shatal")},
            {"wait": 18},
            {"bgm": "la317_dungeon_ruins1.acb", "fade": 0},  # 400317 (ACB chroma corr 0.9865)
            {"emote": "shatal", "kind": "exclamation", "frames": 50},
            _say(dmap, "210011", wait_tail=160),
            {"wait": 18},
            _say(dmap, "210012", wait_tail=120),
            {"wait": 18},
            {
                "parallel": [
                    _say(dmap, "210013", wait_tail=160),
                    {"wait": 12},
                    {"show": "hyoh"},
                    {"move": "hyoh", "to_pos": (1005, 30), "speed": 14},
                    {"wait": 8},
                    {"dir": "shatal", "facing": "right"},
                ]
            },
            {"dir": "hyoh", "facing": "down", "sync": True},
            {"wait": 20},
            {"letterbox": False},
            {"wait": 45},
            {"bgm_fadeout": 60},
        ],
    }
    return lift_796.install(spec, 603, extract_file_from_cpk(MAP_504101_CPK, "mapchip_0213_001.png"))


# ---------------------------------------------------------------------------
# 3. Scene 397960701 — 정을 버리는 강함 (294064 / 429406400.cpk submap 4, 48x50)
# ---------------------------------------------------------------------------

def build_scene_397960701_spec(
    scene_json: dict[str, Any],
    hyoh_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    cx = lift_796.LEFT[701] + 320
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_294064_CPK,
        "start_tile": (5, 5),
        "start_dir": "down",
        # Continue from the previous shot without hitting the camera clamp.
        "camera": {"pos": (cx, 742)},
        "bgm": "la317_dungeon_ruins1.acb",  # 400317 (ACB chroma corr 0.9964)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,  # opens at 18.93s; closes at 110.0s
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc100006802.png"},
        ],
        "extra_files": {
            "npc100006802.png": hyoh_sp_png,
        },
        "actors": [
            {
                "name": "hyoh",
                "event_id": 200001,
                "npc_id": 100006800,
                "pos": (319, 145),  # CV (321.3, 145.3)
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "hyoh_saber_guard",
                "event_id": 200002,
                "image_id": 30001,
                "image_x": 232,  # slot [2,0] diagonal crimson plasma saber ready stance (CV sc=0.841)
                "image_y": 0,
                "size": (116, 116),
                "pos": (319, 232),  # exact CV (321.3, 232.0) on 429406400#4
                "dir": "down",  # static image_id MUST keep dir=0
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "shatal",
                "event_id": 200003,
                "npc_id": 100015300,
                "pos": (232, 232),
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "domino",
                "event_id": 200004,
                "npc_id": 100015400,
                "pos": (319, 435),
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001", wait_tail=100),
            {"wait": 18},
            _say(dmap, "210002", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210003", wait_tail=160),
            {"wait": 18},
            _say(dmap, "210004", wait_tail=160),
            {"wait": 18},
            _say(dmap, "210005", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210006", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210007", wait_tail=160),
            {"wait": 16},
            # Hyoh steps forward (145 -> 232) and ignites crimson saber during 210008 (48.2s); Shatal turns right toward Hyoh
            {
                "parallel": [
                    _say(dmap, "210008", wait_tail=160),
                    {"dir": "shatal", "facing": "right"},
                    {"move": "hyoh", "to_pos": (319, 232), "speed": 20},
                    {"wait": 24},
                    {"se": 101},
                    {"swap_pose": ("hyoh", "hyoh_saber_guard")},
                ]
            },
            {"wait": 16},
            # Domino silent '...' emote (52.0s)
            {"emote": "domino", "kind": "silence", "frames": 60},
            {"wait": 12},
            # Shatal dashes between Hyoh and Domino (54.2s) during 210009 (CV 293.0, 290.3) facing up toward Hyoh
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (290, 290), "speed": 35},
                    {"wait": 12},
                    {"dir": "shatal", "facing": "up"},
                    _say(dmap, "210009", wait_tail=160),
                ]
            },
            {"wait": 18},
            # Shatal stays facing up at start of 210010, then turns down toward Domino mid-210010
            {
                "parallel": [
                    _say(dmap, "210010", wait_tail=120),
                    {"wait": 24},
                    {"dir": "shatal", "facing": "down"},
                ]
            },
            {"wait": 14},
            # Hyoh sheathes saber before 210011; camera shifts down (+115px -> 542), Shatal steps to (290, 348) facing down
            {"swap_pose": ("hyoh_saber_guard", "hyoh")},
            {
                "parallel": [
                    {"camera": {"to_pos": (cx, 857), "speed": 20}},
                    {"move": "shatal", "to_pos": (290, 348), "speed": 18},
                    {"dir": "shatal", "facing": "down"},
                    _say(dmap, "210011", wait_tail=140),
                ]
            },
            {"wait": 18},
            _say(dmap, "210012", wait_tail=160),
            {"wait": 18},
            _say(dmap, "210013", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210014", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210015", wait_tail=160),
            {"wait": 18},
            _say(dmap, "210016", wait_tail=160),
            {"wait": 18},
            _say(dmap, "210017", wait_tail=160),
            {"wait": 18},
            # Shatal startled recoil step back north (348 -> 290, facing down) during 210018 (t=94.8s)
            {
                "parallel": [
                    _say(dmap, "210018", wait_tail=140),
                    {"move": "shatal", "to_pos": (290, 290), "speed": 24, "face_dir": False},
                ]
            },
            {"wait": 18},
            _say(dmap, "210019", wait_tail=160),
            {"wait": 18},
            # Shatal steps aside to (232, 290) and Hyoh steps forward to (319, 348) before Domino leaps off
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (232, 290), "speed": 24},
                    {"move": "hyoh", "to_pos": (319, 348), "speed": 24},
                ]
            },
            {"dir": "shatal", "facing": "down", "sync": True},
            # Domino leaps off the south edge of the elevator, past the viewport.
            {"dir": "domino", "facing": "down", "sync": True},
            {"move": "domino", "to_pos": (319, 1180), "speed": 120, "animate": False, "face_dir": False},
            {"hide": "domino", "sync": True},
            {"wait": 12},
            # Hyoh strides to south rim (319, 435) then leaps straight down past bottom viewport edge (319, 1180)
            {"move": "hyoh", "to_pos": (319, 435), "speed": 40},
            {"move": "hyoh", "to_pos": (319, 1180), "speed": 150, "animate": False, "face_dir": False},
            {"hide": "hyoh", "sync": True},
            {"wait": 24},
            _say(dmap, "210020", wait_tail=120),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 55},
            {"bgm_fadeout": 60},
        ],
    }
    return lift_796.install(spec, 701, extract_file_from_cpk(MAP_294064_CPK, "mapchip_0213_001.png"))


# ---------------------------------------------------------------------------
# 4. Scene 397960702 — 배신자의 최후 (504102 submap 0, 13x26)
# ---------------------------------------------------------------------------

def build_scene_397960702_spec(
    scene_json: dict[str, Any],
    hyoh_sp_png: bytes,
    domino_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_504102_CPK,
        "start_tile": (6, 12),
        "start_dir": "down",
        "camera": {"pos": (377, 746)},  # 30fps CV-calibrated fixed camera (376.7, 745.6; ncc=0.9554)
        "bgm": "la320_dungeon_fortress1.acb",  # 400320 (ACB chroma corr 0.9989)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "fade_out": {"rgb": (0, 0, 0), "speed": 5, "layer": 3, "hold": 15},  # rapid blackout right on slash
        "letterbox": False,  # opens at 533.17s; closes at 574.20s
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc100006802.png"},
            {"id": 30002, "name": "npc100015401.png"},
        ],
        "extra_files": {
            "npc100006802.png": hyoh_sp_png,
            "npc100015401.png": domino_sp_png,
        },
        "actors": [
            {
                "name": "domino_kneel",
                "event_id": 200001,
                "image_id": 30002,
                "image_x": 116,  # cell [2,0] defeated kneeling facing right (CV 233.6, 580.0; sc=0.834)
                "image_y": 0,
                "size": (58, 58),
                "pos": (232, 580),
                "dir": "down",  # static image_id MUST keep dir=0
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "hyoh",
                "event_id": 200002,
                "npc_id": 100006800,
                "pos": (464, 580),  # standing right facing left toward Domino (CV-calibrated x=464, tile 8)
                "size": (58, 58),
                "dir": "left",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "hyoh_lunge",
                "event_id": 200003,
                "image_id": 30001,
                "image_x": 348,  # slot [3,0] lunge left crimson saber (rev=0 verified vs jp_4)
                "image_y": 0,
                "size": (116, 116),
                "pos": (435 - 58, 580 - 58),  # (377, 522) after Hyoh steps left 464->435
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "hyoh_slash",
                "event_id": 200004,
                "image_id": 30001,
                "image_x": 348,  # slot [3,1] execution slash follow-through (rev=0 verified vs jp_4)
                "image_y": 116,
                "size": (116, 116),
                "pos": (406 - 58, 580 - 58),  # (348, 522) lunging half-tile further left on slash
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "shatal",
                "event_id": 200005,
                "npc_id": 100015300,
                "pos": (319, 870),  # runs in from south at 532.8-534.4s
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            {"wait": 14},
            # Shatal runs in from south (870 -> 754 @ speed=35 = 33f) shouting "도미노!!"
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (319, 754), "speed": 35},
                    {"wait": 16},
                    {"letterbox": True},
                    {"wait": 8},
                    _say(dmap, "210001", wait_tail=120),
                ]
            },
            {"wait": 18},
            _say(dmap, "210002", wait_tail=140),
            {"wait": 18},
            _say(dmap, "210003", wait_tail=140),
            {"wait": 12},
            # Shatal silence(5) '...' emote facing up in gap#3->4 (t=543.5..545.0s)
            {"emote": "shatal", "kind": "silence", "frames": 70},
            {"wait": 12},
            # Shatal walks closer to Domino (319,754 -> 261,696; exact CV 261.9, 696.6), glances right toward Hyoh then back up during 210004
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (261, 696), "speed": 18},
                    {"wait": 24},
                    {"dir": "shatal", "facing": "right"},
                    _say(dmap, "210004", wait_tail=160),
                    {"wait": 36},
                    {"dir": "shatal", "facing": "up"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210005", wait_tail=160),
            {"wait": 18},
            # BGM 400320 fades out into total silence right at end of 210006 (562.5-564.2s)
            _say(dmap, "210006", wait_tail=160),
            {"bgm_fadeout": 120},
            {"wait": 40},
            _say(dmap, "210007", wait_tail=160),
            {"wait": 14},
            # Hyoh steps half-tile left (464->435) as Shatal turns right toward Hyoh; Hyoh ignites crimson saber in silence (569.7s)
            {
                "parallel": [
                    {"move": "hyoh", "to_pos": (435, 580), "speed": 18},
                    {"dir": "shatal", "facing": "right"},
                ]
            },
            {"wait": 10},
            {"se": 101},
            {"swap_pose": ("hyoh", "hyoh_lunge")},
            {"wait": 14},
            # Shatal turns up toward Domino shouting "도미노!!" (210008, t=570.5s)
            {"dir": "shatal", "facing": "up", "sync": True},
            _say(dmap, "210008", wait_tail=120),
            {"wait": 50},
            # Execution slash follow-through (574.15s) + immediate rapid fade-to-black
            {"se": 101},
            {"swap_pose": ("hyoh_lunge", "hyoh_slash")},
            {"letterbox": False},
            {"wait": 14},
        ],
    }


def verify_cpk_roundtrip(
    cpk_path: Path,
    stem: str,
    base_map_cpk: Path,
    target_submap: int,
    expected_pngs: list[str],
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

    expected_submaps = ebc.load_submaps_from_map_cpk(base_map_cpk)
    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    mt = next(m for m in doc["maps"] if m["map_id"] == target_submap)
    ops = [c["op"] for c in mt["events"][0]["pages"][0]["script"]]
    if ops[-1] != "end_scene":
        raise RuntimeError(f"{cpk_path.name}: director script does not end with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    return {
        "cpk": str(cpk_path),
        "size": cpk_path.stat().st_size,
        "files": sorted(files),
        "submap_count": len(submaps),
        "target_submap": target_submap,
        "events_on_target": len(mt["events"]),
        "script_cmds": len(ops),
        "text_rows": len(text_lines),
        "roundtrip_byte_identical": True,
        "toc_sorted_1": True,
        "zero_ascii_commas": True,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    s2_s3 = json.loads(S2_S3_JSON.read_text(encoding="utf-8"))
    s6_s7 = json.loads(S6_S7_JSON.read_text(encoding="utf-8"))
    scenes_by_id: dict[int, dict[str, Any]] = {}
    for d in (s2_s3, s6_s7):
        for s in d["scenes"]:
            scenes_by_id[int(s["scene_id"])] = s

    hyoh_sp_png = extract_file_from_cpk(POSE_HYOH_FULL_CPK, "npc100006801.png")
    shatal_sp_png = extract_file_from_cpk(POSE_SHATAL_DOMINO_CPK, "npc100015301.png")
    domino_sp_png = extract_file_from_cpk(POSE_SHATAL_DOMINO_CPK, "npc100015401.png")

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs = [
        (
            "397960301",
            build_scene_397960301_spec(scenes_by_id[397960301]),
            TEMPLATE_3FILE,
            MAP_501101_CPK,
            0,
            [],
        ),
        (
            "397960603",
            build_scene_397960603_spec(scenes_by_id[397960603], shatal_sp_png),
            TEMPLATE_6FILE,
            MAP_504101_CPK,
            0,
            lift_796.filenames(603),
        ),
        (
            "397960701",
            build_scene_397960701_spec(scenes_by_id[397960701], hyoh_sp_png),
            TEMPLATE_6FILE,
            MAP_294064_CPK,
            4,
            lift_796.filenames(701),
        ),
        (
            "397960702",
            build_scene_397960702_spec(scenes_by_id[397960702], hyoh_sp_png, domino_sp_png),
            TEMPLATE_5FILE,
            MAP_504102_CPK,
            0,
            ["npc100006802.png", "npc100015401.png"],
        ),
    ]

    for stem, spec, tpl, base_map, submap_id, pngs in jobs:
        out_cpk = out_dir / f"{stem}.cpk"
        ebc.build_scene_cpk(stem, spec, out_cpk, template_cpk=tpl)
        rep = verify_cpk_roundtrip(out_cpk, stem, base_map, submap_id, pngs)
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
