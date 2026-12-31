#!/usr/bin/env python3
"""Compile Stage 8 of Story Event 796/866 (비정은 칠색 / 너를 위해) into live scene CPKs.

Reads:
  - translations/story-reconstruct/796_s8_dialogues.json (70 dialogues across 397960801..397960805)
  - translations/story-reconstruct/nazuu_kneel_back.png (back-view kneeling Nazuu for 397960804)
  - D:/Downloads/ffbejpdata/ffbejpdata/550410200.cpk (天窓の砂漠: submap 0 for 801, submap 1 for 802)
  - D:/Downloads/ffbejpdata/ffbejpdata/550410300.cpk (虹色の清流: submap 0 for 803 & 805)
  - D:/Downloads/ffbejpdata/ffbejpdata/550510600.cpk (皇帝の間: submap 2 for 804)
  - D:/Downloads/ffbejpdata/ffbejpdata/550611501.cpk (npc100015301.png Shatal & npc100015401.png Domino special poses)
  - D:/Downloads/ffbejpdata/ffbejpdata/550611704.cpk (npc100006801.png full Hyoh crimson saber pose sheet)
  - Clean CPK templates: 111010101.cpk (4-file), 122010204.cpk (5-file), 131020101.cpk (6-file)

Outputs (under build/out/story_reconstruct/796/):
  - 397960801.cpk (mission 7960801 / 8660801: 끊어 내는 망설임)
  - 397960802.cpk (mission 7960806 / 8660806: 선택할 각오)
  - 397960803.cpk (mission 7960808 part 1/3: 앞으로의 두 사람 - 청류 습격)
  - 397960804.cpk (mission 7960808 part 2/3: 앞으로의 두 사람 - 황제의 방 보고)
  - 397960805.cpk (mission 7960808 part 3/3: 앞으로의 두 사람 - 에필로그)

Note: Does NOT modify Ver766_B7LnP2TH.dat (merged by a separate final packaging pass).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_796_stage8_cpks.py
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
import cpk_inplace  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
from story_backgrounds import guard_796, scene_links  # noqa: E402

DIALOGUES_JSON = ROOT / "translations" / "story-reconstruct" / "796_s8_dialogues.json"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796"

TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "131020101.cpk"  # 3 event files + 3 PNG slots

MAP_504102_CPK = JP_PACK / "550410200.cpk"  # submap 0 (13x26) for 801, submap 1 (13x22) for 802
MAP_504103_CPK = JP_PACK / "550410300.cpk"  # submap 0 (16x32) for 803 & 805
MAP_505106_CPK = JP_PACK / "550510600.cpk"  # submap 2 (13x34) for 804

POSE_SHATAL_DOMINO_CPK = JP_PACK / "550611501.cpk"  # npc100015301.png (232x290), npc100015401.png (174x116)
POSE_HYOH_FULL_CPK = JP_PACK / "550611704.cpk"      # npc100006801.png (638x928, superset of all saber poses)
NAZUU_KNEEL_BACK_PNG = ROOT / "translations" / "story-reconstruct" / "nazuu_kneel_back.png"
NAZUU_KNEEL_FILENAME = "npc100007402.png"           # 16 chars; avoids TextureCache collision with npc100007401.png

# Speaker teller IDs (consistent across all Stage 8 scenes)
TELLERS_KO: dict[str, tuple[int, str]] = {
    "샤탈": (300000, "샤탈"),
    "도미노": (300001, "도미노"),
    "효우": (300002, "효우"),
    "10투성의 나주": (300003, "10투성의 나주"),
    "알도르 황제": (300004, "알도르 황제"),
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
# Scene 397960801 — 끊어 내는 망설임 (504102 submap 0, 13x26)
# ---------------------------------------------------------------------------

def build_scene_397960801_spec(
    scene_json: dict[str, Any],
    hyoh_sp_png: bytes,
    shatal_sp_png: bytes,
    domino_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    sheet, waves, impact = guard_796.guard(shatal_sp_png)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_504102_CPK,
        "start_tile": (6, 12),
        "start_dir": "down",
        "camera": {"pos": (377, 746)},  # CV-calibrated fixed camera (376.9, 746.1)
        "bgm": "la319_dungeon_thunder_mountains1.acb",  # 400319 (ACB corr 0.878)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,  # opens at 15.37s right before 210001; closes at 41.43s after 210007
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc100006802.png"},
            {"id": 30002, "name": guard_796.SHEET},
            {"id": 30003, "name": "npc100015401.png"},
        ],
        "extra_files": {
            "npc100006802.png": hyoh_sp_png,
            guard_796.SHEET: sheet,
            "npc100015401.png": domino_sp_png,
        },
        "actors": [
            # Domino base & kneeling pose at (232, 580) [CV: (232.4, 579.8)]
            {
                "name": "domino",
                "event_id": 200001,
                "npc_id": 100015400,
                "pos": (232, 580),
                "size": (58, 58),
                "dir": "down",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "domino_kneel",
                "event_id": 200002,
                "image_id": 30003,
                "image_x": 116,
                "image_y": 0,
                "size": (58, 58),
                "pos": (232, 580),
                "dir": "down",
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            # Shatal base at (319, 580) & shield guard at (271, 509) [CV: (271.2, 509.3)]
            {
                "name": "shatal",
                "event_id": 200003,
                "npc_id": 100015300,
                "pos": (319, 580),
                "size": (58, 58),
                "dir": "right",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "shatal_shield",
                "event_id": 200004,
                "image_id": 30002,
                "image_x": 58,
                "image_y": 116,
                "size": (116, 116),
                "pos": (271, 509),
                "dir": "down",
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            # Hyoh base at (493, 580), saber lunge at (340, 512) [CV: (340.4, 511.8)], ready left at (427, 531) [CV: (427.4, 531.2)]
            {
                "name": "hyoh",
                "event_id": 200005,
                "npc_id": 100006800,
                "pos": (493, 580),
                "size": (58, 58),
                "dir": "left",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "hyoh_lunge",
                "event_id": 200006,
                "image_id": 30001,
                "image_x": 348,
                "image_y": 464,
                "size": (116, 116),
                "pos": (340, 512),
                "dir": "down",
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "hyoh_ready_left",
                "event_id": 200007,
                "image_id": 30001,
                "image_x": 348,
                "image_y": 0,
                "size": (116, 116),
                "pos": (427, 531),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            *waves,
        ],
        "steps": [
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            # Mid-clash: Shatal blocking Hyoh's crimson saber in front of kneeling Domino
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            # During 210003 ("타아아앗!"), Shatal repels Hyoh back to (493, 580) (JP t=22.6s -> wait 36f)
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 36},
                    {"se": 101},
                    {"shake": {"power": 3, "speed": 4, "duration": 1}},
                    {"swap_pose": ("shatal_shield", "shatal")},
                    {"swap_pose": ("hyoh_lunge", "hyoh")},
                    {"move": "shatal", "to_pos": (377, 580), "speed": 40},
                    {"wait": 18},
                    {"shake": "stop"},
                    {"move": "shatal", "to_pos": (319, 580), "speed": 25, "face_dir": False},
                ]
            },
            {"dir": "shatal", "facing": "right", "sync": True},
            {"wait": 18},
            # The shield pulse precedes the saber during 210004 (JP 28.2..30.0 s).
            {
                "parallel": [
                    _say(dmap, "210004"),
                    *impact,
                ]
            },
            {"wait": 16},
            # During 210005 ("도망치는 실력만큼은 안 진다고! 가자, 도미노!"), Shatal steps to Domino (261,609), Domino stands
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 24},
                    {"swap_pose": ("shatal_shield", "shatal")},
                    {"move": "shatal", "to_pos": (261, 609), "speed": 25},
                    {"dir": "shatal", "facing": "up"},
                    {"wait": 18},
                    {"swap_pose": ("domino_kneel", "domino")},
                ]
            },
            {"wait": 14},
            # During 210006, Domino & Shatal sprint south offscreen (y=1240/1269 -> dy=494/523 >= 470, speed=55)
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 24},
                    {"dir": "shatal", "facing": "down"},
                    {"move": "domino", "to_pos": (232, 1240), "speed": 55},
                    {"move": "shatal", "to_pos": (261, 1269), "speed": 55},
                    {"wait": 60},
                    {"swap_pose": ("hyoh_ready_left", "hyoh")},
                    {"dir": "hyoh", "facing": "down"},
                ]
            },
            {"hide": "domino", "sync": False},
            {"hide": "shatal", "sync": True},
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 10},
            # Post-dialogue: Hyoh turns left & walks to center (319, 580) then pursues south at speed=12 (JP t=41.4..44.3s)
            {"move": "hyoh", "to_pos": (319, 580), "speed": 12},
            {
                "parallel": [
                    {"move": "hyoh", "delta_pos": (0, 261), "speed": 12},
                    {"wait": 75},
                    {"bgm_fadeout": 60},
                ]
            },
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960802 — 선택할 각오 (504102 submap 1, 13x22)
# ---------------------------------------------------------------------------

def build_scene_397960802_spec(
    scene_json: dict[str, Any],
    hyoh_sp_png: bytes,
    shatal_sp_png: bytes,
    domino_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_504102_CPK,
        "start_tile": (6, 11),
        "start_dir": "down",
        "camera": {"pos": (377, 659)},  # CV-calibrated fixed camera (376.7, 658.6, 0.951 NCC)
        "bgm": "la310_dungeon_bog1.acb",  # 400310 (ACB corr 0.874)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,  # opens at 267.27s after walk-in; closes at 351.20s for climax
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc100006802.png"},
            {"id": 30002, "name": "npc100015301.png"},
            {"id": 30003, "name": "npc100015401.png"},
        ],
        "extra_files": {
            "npc100006802.png": hyoh_sp_png,
            "npc100015301.png": shatal_sp_png,
            "npc100015401.png": domino_sp_png,
        },
        "actors": [
            {
                "name": "shatal",
                "event_id": 200001,
                "npc_id": 100015300,
                "pos": (290, 232),  # walks south to (290, 580) [CV: (290.4, 579.4)]
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "domino",
                "event_id": 200002,
                "npc_id": 100015400,
                "pos": (348, 222),  # walks south to (348, 580) [CV: (348.5, 579.5)]
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "hyoh",
                "event_id": 200003,
                "npc_id": 100006800,
                "pos": (319, 58),  # enters from north canyon to (319, 348) [CV: x=319.6]
                "size": (58, 58),
                "dir": "down",
                "visible": False,
                "scale": 186,
            },
            # Shatal armed battle stance facing up-right at (290, 416) [CV: (290.6, 415.7)]
            {
                "name": "shatal_weapon",
                "event_id": 200004,
                "image_id": 30002,
                "image_x": 174,
                "image_y": 116,
                "size": (58, 116),
                "pos": (290, 416),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            # Domino armed battle dagger stance facing up-left at (348, 474) [JP: (58,0) rev=1]
            {
                "name": "domino_dagger",
                "event_id": 200005,
                "image_id": 30003,
                "image_x": 58,
                "image_y": 0,
                "size": (58, 116),
                "pos": (348, 474),
                "dir": "down",
                "revers": 1,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            # Hyoh crimson saber raised facing south at (271, 290) [CV: (271.0, 289.5)]
            {
                "name": "hyoh_saber",
                "event_id": 200006,
                "image_id": 30001,
                "image_x": 116,
                "image_y": 0,
                "size": (116, 116),
                "pos": (271, 290),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            # Walk-in from north passage into sunlit sand clearing (261.7..267.2s)
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (290, 580), "speed": 28},
                    {"move": "domino", "to_pos": (348, 522), "speed": 28},
                ]
            },
            {"dir": "shatal", "facing": "up", "sync": False},
            {"dir": "domino", "facing": "up", "sync": True},
            {"wait": 45},
            {"move": "domino", "to_pos": (348, 580), "speed": 18},
            {"dir": "shatal", "facing": "right", "sync": False},
            {"dir": "domino", "facing": "left", "sync": True},
            {"wait": 14},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 18},
            # During 210002 (t~273.4s), Shatal turns up looking back north
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 120},
                    {"dir": "shatal", "facing": "up"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 20},
            # During 210004 (t~280.3s), Domino turns up and Shatal steps north to (290, 522) facing up
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 12},
                    {"dir": "domino", "facing": "up"},
                    {"move": "shatal", "to_pos": (290, 522), "speed": 18},
                    {"dir": "shatal", "facing": "up"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210005"),
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            # During 210008 (t~297.8s), Shatal steps back south to (290, 580) and both face each other
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 12},
                    {"move": "shatal", "to_pos": (290, 580), "speed": 22},
                    {"dir": "shatal", "facing": "right"},
                    {"dir": "domino", "facing": "left"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210009"),
            # BGM fadeout (400310 -> silence -> 400302 at 312.2s, ACB corr 0.877)
            {"bgm_fadeout": 60},
            {"wait": 65},
            {"bgm": "la302_dungeon_forest1.acb", "fade": 0},
            {"wait": 15},
            # During 210010 (t~312.0s), Shatal turns down sheepishly
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"wait": 280},
                    {"dir": "shatal", "facing": "down"},
                ]
            },
            {"wait": 16},
            {"dir": "shatal", "facing": "right", "sync": True},
            # Domino gloom emote (emo_moya1, verified visually at t=320.0s in jp_5) during 210011
            {
                "parallel": [
                    {"emote": "domino", "kind": "gloom", "frames": 80, "offset_x": 0, "offset_y": -10},
                    {"wait": 16},
                    _say(dmap, "210011"),
                ]
            },
            {"wait": 18},
            _say(dmap, "210012"),
            {"wait": 18},
            _say(dmap, "210013"),
            {"wait": 18},
            # During 210014: simultaneous smile (emo_smile, ID 13) on BOTH Shatal & Domino at t=337.2s,
            # then BGM fades out (339.7s) and both turn up (~340.1s) sensing Hyoh approaching from north
            {
                "parallel": [
                    _say(dmap, "210014"),
                    {"wait": 20},
                    {"emote": "shatal", "kind": "smile", "frames": 80, "offset_x": 0, "offset_y": -10, "sync": False},
                    {"emote": "domino", "kind": "smile", "frames": 80, "offset_x": 0, "offset_y": -10, "sync": False},
                    {"wait": 175},
                    {"bgm_fadeout": 60},
                    {"dir": "shatal", "facing": "up"},
                    {"dir": "domino", "facing": "up"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210015"),
            {"wait": 20},
            # Climax (351.2..358.2s): letterbox closes, BGM shifts to 400320 (ACB corr 0.802),
            # Shatal & Domino spin north & snap into armed battle stances, Hyoh walks in and ignites saber
            {"letterbox": False},
            {"bgm": "la320_dungeon_fortress1.acb", "fade": 0},
            {"move": "shatal", "to_pos": (290, 522), "speed": 30},
            {"dir": "domino", "facing": "up", "sync": True},
            {"se": 101},
            {"swap_pose": ("shatal", "shatal_weapon")},
            {"swap_pose": ("domino", "domino_dagger")},
            {"wait": 24},
            {"show": "hyoh", "sync": True},
            {"move": "hyoh", "to_pos": (319, 348), "speed": 15},
            {"wait": 24},
            {"se": 101},
            {"swap_pose": ("hyoh", "hyoh_saber")},
            {"wait": 75},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960803 — 앞으로의 두 사람 1/3 (504103 submap 0, 16x32)
# ---------------------------------------------------------------------------

def build_scene_397960803_spec(
    scene_json: dict[str, Any],
    hyoh_sp_png: bytes,
    shatal_sp_png: bytes,
    domino_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_504103_CPK,
        "start_tile": (7, 13),
        "start_dir": "down",
        "camera": {"pos": (406, 804)},  # CV-calibrated fixed camera (406.0, 804.5)
        "bgm": "la303_dungeon_cave1.acb",  # 400303 (ACB corr 0.958)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,  # opens at 451.17s; closes at 598.73s
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc100006802.png"},
            {"id": 30002, "name": "npc100015301.png"},
            {"id": 30003, "name": "npc100015401.png"},
        ],
        "extra_files": {
            "npc100006802.png": hyoh_sp_png,
            "npc100015301.png": shatal_sp_png,
            "npc100015401.png": domino_sp_png,
        },
        "actors": [
            # Domino: runs in from south (261, 870) -> kneels at (261, 754) rev=1, later moves up to (261, 667)
            {
                "name": "domino",
                "event_id": 200001,
                "npc_id": 100015400,
                "pos": (261, 870),
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "domino_kneel_start",
                "event_id": 200002,
                "image_id": 30003,
                "image_x": 116,
                "image_y": 0,
                "size": (58, 58),
                "pos": (261, 754),
                "dir": "down",
                "revers": 1,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "domino_kneel_hit",
                "event_id": 200003,
                "image_id": 30003,
                "image_x": 116,
                "image_y": 0,
                "size": (58, 58),
                "pos": (261, 667),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "domino_collapsed",
                "event_id": 200004,
                "image_id": 30003,
                "image_x": 116,
                "image_y": 58,
                "size": (58, 58),
                "pos": (261, 667),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            # Shatal: runs in from south (406, 754) -> crouches at (406, 638), stands & talks, collapses at (406, 638)
            {
                "name": "shatal",
                "event_id": 200005,
                "npc_id": 100015300,
                "pos": (406, 754),
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "shatal_crouch",
                "event_id": 200006,
                "image_id": 30002,
                "image_x": 0,
                "image_y": 232,
                "size": (58, 58),
                "pos": (406, 638),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "shatal_collapsed",
                "event_id": 200007,
                "image_id": 30002,
                "image_x": 0,
                "image_y": 174,
                "size": (58, 58),
                "pos": (406, 638),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            # Hyoh: appears behind them at (348, 522) [CV: (348.3, 521.9)], saber back-right at (295, 416) [CV: (295.1, 415.9)]
            {
                "name": "hyoh",
                "event_id": 200008,
                "npc_id": 100006800,
                "pos": (348, 522),
                "size": (58, 58),
                "dir": "up",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "hyoh_saber_back",
                "event_id": 200009,
                "image_id": 30001,
                "image_x": 0,
                # The upper 59 rows of the old rectangle contain an unrelated
                # crouching pose. Preserve the lower pose's 186% screen anchor.
                "image_y": 175,
                "size": (116, 57),
                "pos": (295, 526),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            # Pre-dialogue run-in from south (448.9..451.1s), collapsing to kneel/crouch
            {
                "parallel": [
                    {"move": "domino", "to_pos": (261, 754), "speed": 14},
                    {"move": "shatal", "to_pos": (406, 638), "speed": 14},
                ]
            },
            {"dir": "domino", "facing": "right", "sync": False},
            {"dir": "shatal", "facing": "left", "sync": False},
            {"swap_pose": ("domino", "domino_kneel_start")},
            {"swap_pose": ("shatal", "shatal_crouch")},
            {"wait": 16},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 18},
            # BGM fades out (400303 -> silence at 458.87s)
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 40},
                    {"bgm_fadeout": 60},
                ]
            },
            {"wait": 40},
            # Relieved conversation BGM: verified by ACB correlation (0.865..0.914) as la201_town_village.acb (400201)
            {"bgm": "la201_town_village.acb", "fade": 0},
            # During 210003 (t~467.0s), Shatal stands up at (406,638) then steps down to (406,696) facing left
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 175},
                    {"swap_pose": ("shatal_crouch", "shatal")},
                    {"wait": 45},
                    {"move": "shatal", "to_pos": (406, 696), "speed": 18},
                    {"dir": "shatal", "facing": "left"},
                ]
            },
            {"wait": 18},
            # During 210004 (t~474.0s), Domino stands up facing right
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 24},
                    {"swap_pose": ("domino_kneel_start", "domino")},
                ]
            },
            {"wait": 18},
            # During 210005 (t=478.37..479.37s), simultaneous smile (emo_smile, ID 13) on BOTH Domino & Shatal
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 24},
                    {"emote": "domino", "kind": "smile", "frames": 80, "offset_x": 0, "offset_y": -10, "sync": False},
                    {"emote": "shatal", "kind": "smile", "frames": 80, "offset_x": 0, "offset_y": -10, "sync": False},
                ]
            },
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            # During 210008 (t~495s), Domino walks up to (261, 667) and stays facing up through dlg#8..10
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 20},
                    {"move": "domino", "to_pos": (261, 667), "speed": 15},
                    {"dir": "domino", "facing": "up"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 18},
            _say(dmap, "210010"),
            {"wait": 18},
            # During 210011 (t~512.2s), Domino turns right toward Shatal to apologize
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"wait": 45},
                    {"dir": "domino", "facing": "right"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210012"),
            {"wait": 18},
            # During 210013 (t~521.5s), Shatal walks up to (406, 638) facing up (rainbow river) through dlg#13..15
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 30},
                    {"move": "shatal", "to_pos": (406, 638), "speed": 15},
                    {"dir": "shatal", "facing": "up"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210014"),
            {"wait": 18},
            _say(dmap, "210015"),
            {"wait": 18},
            # During 210016 (t~537.5s), Shatal turns left toward Domino through dlg#16..19
            {
                "parallel": [
                    _say(dmap, "210016"),
                    {"wait": 45},
                    {"dir": "shatal", "facing": "left"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210017"),
            {"wait": 18},
            _say(dmap, "210018"),
            {"wait": 18},
            _say(dmap, "210019"),
            {"wait": 18},
            # During 210020 (t~567.5s), Shatal turns down thoughtfully through dlg#20..22
            {
                "parallel": [
                    _say(dmap, "210020"),
                    {"wait": 15},
                    {"dir": "shatal", "facing": "down"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210021"),
            {"wait": 18},
            # Ambush near end of 210022 ("그래서, 어떡할 거야? 샤타――", t~583.8s):
            # BGM cuts, vertical purple slash strikes Domino, she drops to kneeling right as dlg#22 ends
            {
                "parallel": [
                    _say(dmap, "210022"),
                    {"wait": 330},
                    {"bgm_fadeout": 60},
                    {"se": 3},
                    {
                        "raw_cmd": {
                            "op": "play_bishamon",
                            "group": "2108",
                            "effect_id": 2108,
                            "name": "atk_slash6_vertical_purple.bmb",
                            "x": 315,
                            "y": 696,
                            "layer": 7,
                            "loop": 0,
                            "scale": 100,
                            "flag": 0,
                        }
                    },
                    {"shake": {"power": 4, "speed": 5, "duration": 1}},
                    {"wait": 18},
                    {"shake": "stop"},
                    {"swap_pose": ("domino", "domino_kneel_hit")},
                ]
            },
            {"wait": 10},
            # During 210023 (t=583.97..586.97s): Shatal immediately turns left toward Domino,
            # and Domino collapses flat at t~584.7s
            {"dir": "shatal", "facing": "left", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210023"),
                    {"wait": 36},
                    {"swap_pose": ("domino_kneel_hit", "domino_collapsed")},
                ]
            },
            {"wait": 18},
            # Full-screen crimson red flash (587.0..587.8s): Hyoh appears behind Shatal
            {"letterbox": False},
            {"se": 3},
            {"fade": "out", "rgb": (255, 0, 0), "speed": 20, "layer": 3, "hold": 16},
            {"show": "hyoh", "sync": True},
            {"fade": "in", "rgb": (255, 0, 0), "speed": 20, "layer": 3, "hold": 0},
            {"letterbox": True},
            {"wait": 12},
            # During 210024 (t=587.87..592.07s): Shatal staggers standing -> crouch (588.8s) -> collapsed (589.8s)
            # while Hyoh ignites saber behind him
            {
                "parallel": [
                    _say(dmap, "210024"),
                    {"wait": 55},
                    {"swap_pose": ("shatal", "shatal_crouch")},
                    {"swap_pose": ("hyoh", "hyoh_saber_back")},
                    {"wait": 55},
                    {"swap_pose": ("shatal_crouch", "shatal_collapsed")},
                ]
            },
            {"wait": 24},
            # Hyoh extinguishes saber & stands silently facing up over both bodies
            {"se": 101},
            {"swap_pose": ("hyoh_saber_back", "hyoh")},
            {"wait": 20},
            _say(dmap, "210025"),
            {"wait": 30},
            # Post-dialogue camera pans north toward rainbow river (804 -> 684) before fadeout
            {"camera": {"to_pos": (406, 684), "speed": 10}},
            {"wait": 30},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960804 — 앞으로의 두 사람 2/3 (505106 submap 2, Aldore Throne Room 13x34)
# ---------------------------------------------------------------------------

def build_scene_397960804_spec(
    scene_json: dict[str, Any],
    nazuu_kneel_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": ebc.ALDORE_THRONE_MAP_ID,
        "base_map_cpk": MAP_505106_CPK,
        "start_tile": (6, 10),
        "start_dir": "up",
        "camera": {"pos": (377, 572)},  # Exact Stage 1 CAM_V1_Y=572 [CV: (376.7, 572.5)]
        "bgm": "la307_dungeon_castle1.acb",  # 400307 (ACB corr 0.887)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,  # dialogue frame active from scene open through 649s
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": NAZUU_KNEEL_FILENAME},
        ],
        "extra_files": {
            NAZUU_KNEEL_FILENAME: nazuu_kneel_png,
        },
        "actors": [
            {
                "name": "emperor",
                "event_id": 200001,
                "npc_id": 100013000,
                "pos": (319, 203),  # Exact Stage 1 Emperor behind curtain
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "nazuu",
                "event_id": 200002,
                "npc_id": 100007400,
                "pos": (261, 474),  # CV-calibrated (260.8, 473.8)
                "size": (58, 116),
                "dir": "up",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "nazuu_kneel",
                "event_id": 200003,
                "image_id": 30001,
                "image_x": 0,
                "image_y": 0,
                "size": (58, 116),
                "pos": (261, 474),
                "dir": "down",
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "hyoh",
                "event_id": 200004,
                "npc_id": 100006800,
                "pos": (377, 580),  # Right side of red carpet at Stage 1 HYOH_Y=580
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            {"wait": 30},
            _say(dmap, "210001"),
            {"wait": 18},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 16},
            # Nazuu stands up, turns south, walks offscreen (y=1060 -> dy=488 >= 470) DURING 210004 (618.0..622.2s)
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 10},
                    {"swap_pose": ("nazuu_kneel", "nazuu")},
                    {"wait": 18},
                    {"dir": "nazuu", "facing": "down"},
                    {"wait": 12},
                    {"move": "nazuu", "to_pos": (261, 1060), "speed": 24},
                ]
            },
            {"hide": "nazuu", "sync": True},
            {"wait": 18},
            _say(dmap, "210005"),
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 18},
            # JP 635.8..640.4: the panel stays empty through the southward pan.
            # The first glyphs of 210007 appear only after Hyoh has stopped.
            {"dir": "hyoh", "facing": "down", "sync": True},
            {"wait": 12},
            {
                "parallel": [
                    {"move": "hyoh", "to_pos": (377, 899), "speed": 15},
                    {"camera": {"to_pos": (377, 978), "speed": 15}},
                ]
            },
            {"wait": 60},
            _say(dmap, "210007"),
            {"wait": 18},
            _say(dmap, "210008"),
            {"wait": 24},
            # Hyoh resumes walking south (899 -> 1134) with camera pan (978 -> 1213) & letterbox close -> fade out
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "hyoh", "to_pos": (377, 1134), "speed": 15},
                    {"camera": {"to_pos": (377, 1213), "speed": 15}},
                    {"wait": 100},
                    {"bgm_fadeout": 60},
                ]
            },
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960805 — 앞으로의 두 사람 3/3 (504103 submap 0, 16x32)
# ---------------------------------------------------------------------------

def build_scene_397960805_spec(
    scene_json: dict[str, Any],
    shatal_sp_png: bytes,
    domino_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_504103_CPK,
        "start_tile": (7, 13),
        "start_dir": "down",
        "camera": {"pos": (406, 688)},  # Opens panned north toward rainbow river, then pans down to (406, 804)
        # Opens in quiet ambient silence (-45 dB); la201_town_village.acb starts at 690.87s
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,  # dialogue frame active at fade-in; closes at 739.50s
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc100015301.png"},
            {"id": 30002, "name": "npc100015401.png"},
        ],
        "extra_files": {
            "npc100015301.png": shatal_sp_png,
            "npc100015401.png": domino_sp_png,
        },
        "actors": [
            # Domino: collapsed -> kneel -> standing right at (261, 667) [CV: (261.3, 666.6)]
            {
                "name": "domino",
                "event_id": 200001,
                "npc_id": 100015400,
                "pos": (261, 667),
                "size": (58, 58),
                "dir": "right",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "domino_collapsed",
                "event_id": 200002,
                "image_id": 30002,
                "image_x": 116,
                "image_y": 58,
                "size": (58, 58),
                "pos": (261, 667),
                "dir": "down",
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "domino_kneel",
                "event_id": 200003,
                "image_id": 30002,
                "image_x": 116,
                "image_y": 0,
                "size": (58, 58),
                "pos": (261, 667),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            # Shatal: collapsed -> crouch -> standing at (406, 638) -> (406, 667) -> (348, 667) [CV: (348.4, 666.6)]
            {
                "name": "shatal",
                "event_id": 200004,
                "npc_id": 100015300,
                "pos": (406, 638),
                "size": (58, 58),
                "dir": "left",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "shatal_collapsed",
                "event_id": 200005,
                "image_id": 30001,
                "image_x": 0,
                "image_y": 174,
                "size": (58, 58),
                "pos": (406, 638),
                "dir": "down",
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "shatal_crouch",
                "event_id": 200006,
                "image_id": 30001,
                "image_x": 0,
                "image_y": 232,
                "size": (58, 58),
                "pos": (406, 638),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            # Pre-dialogue camera pans south from rainbow river (406, 688) -> (406, 804)
            {"camera": {"to_pos": (406, 804), "speed": 14}},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 18},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 18},
            _say(dmap, "210004"),
            {"wait": 18},
            # Both remain lying flat (domino_collapsed & shatal_collapsed (0,174)) through ALL of 210005
            _say(dmap, "210005"),
            {"wait": 18},
            # During 210006 (689.57..697.07s): Domino pushes up to kneel (690.3s), then Shatal to crouch (691.0s)
            # as epilogue BGM (400201, ACB corr 0.973) begins
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 45},
                    {"bgm": "la201_town_village.acb", "fade": 60},
                    {"swap_pose": ("domino_collapsed", "domino_kneel")},
                    {"wait": 40},
                    {"swap_pose": ("shatal_collapsed", "shatal_crouch")},
                ]
            },
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            _say(dmap, "210008"),
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 18},
            # Shatal jumps to his feet mid-210010 (~711.1s, "아아아! 정말이지!")
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"wait": 85},
                    {"swap_pose": ("shatal_crouch", "shatal")},
                ]
            },
            {"wait": 14},
            # During 210011: Shatal steps down +29px to (406, 667) facing down, holds facing down, then turns left
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"move": "shatal", "to_pos": (406, 667), "speed": 15},
                    {"wait": 110},
                    {"dir": "shatal", "facing": "left"},
                ]
            },
            {"wait": 18},
            # During 210012 (~721.8s): Domino stands up facing right
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 135},
                    {"swap_pose": ("domino_kneel", "domino")},
                ]
            },
            {"wait": 16},
            # During 210013 (~725.2s): Shatal walks left to (348, 667) facing left
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 140},
                    {"move": "shatal", "to_pos": (348, 667), "speed": 15},
                    {"dir": "shatal", "facing": "left"},
                ]
            },
            {"wait": 18},
            # Shatal's confession (210014) -> exclamation (!) emote over Domino [CV: 731.5..732.1s]
            {
                "parallel": [
                    _say(dmap, "210014"),
                    {"wait": 115},
                    {"emote": "domino", "kind": "exclamation", "frames": 80, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 18},
            _say(dmap, "210015"),
            {"wait": 20},
            # Letterbox closes, musical note (♪) emote over Shatal [CV: 739.7..740.8s],
            # then camera pans north toward rainbow river (804 -> 704) starting ~741.8s with slow BGM fadeout
            {"letterbox": False},
            {"emote": "shatal", "kind": "note", "frames": 90, "offset_x": 0, "offset_y": -10},
            {"wait": 110},
            {
                "parallel": [
                    {"camera": {"to_pos": (406, 704), "speed": 10}},
                    {"bgm_fadeout": 60},
                ]
            },
            {"wait": 30},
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
    # Validate every image_id actor has dir=0 and fits inside PNG bounds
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
    if not scene_links.check(stem, doc) and ops[-1] != "end_scene":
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
        "submaps": submaps,
        "target_map": target_map_id,
        "events": len(tm["events"]),
        "script_cmds": len(ops),
        "text_rows": len(text_lines),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    data = json.loads(DIALOGUES_JSON.read_text(encoding="utf-8"))
    scenes_by_id = {int(s["scene_id"]): s for s in data["scenes"]}

    hyoh_sp_png = extract_file_from_cpk(POSE_HYOH_FULL_CPK, "npc100006801.png")
    shatal_sp_png = extract_file_from_cpk(POSE_SHATAL_DOMINO_CPK, "npc100015301.png")
    domino_sp_png = extract_file_from_cpk(POSE_SHATAL_DOMINO_CPK, "npc100015401.png")
    if not NAZUU_KNEEL_BACK_PNG.is_file():
        raise FileNotFoundError(f"Missing Nazuu back-view kneel PNG: {NAZUU_KNEEL_BACK_PNG}")
    nazuu_kneel_png = NAZUU_KNEEL_BACK_PNG.read_bytes()

    sub_504102 = ebc.load_submaps_from_map_cpk(MAP_504102_CPK)
    sub_504103 = ebc.load_submaps_from_map_cpk(MAP_504103_CPK)
    sub_505106 = ebc.load_submaps_from_map_cpk(MAP_505106_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs = [
        (
            "397960801",
            build_scene_397960801_spec(scenes_by_id[397960801], hyoh_sp_png, shatal_sp_png, domino_sp_png),
            TEMPLATE_6FILE,
            ["npc100006802.png", guard_796.SHEET, "npc100015401.png"],
            sub_504102,
            0,
        ),
        (
            "397960802",
            build_scene_397960802_spec(scenes_by_id[397960802], hyoh_sp_png, shatal_sp_png, domino_sp_png),
            TEMPLATE_6FILE,
            ["npc100006802.png", "npc100015301.png", "npc100015401.png"],
            sub_504102,
            1,
        ),
        (
            "397960803",
            build_scene_397960803_spec(scenes_by_id[397960803], hyoh_sp_png, shatal_sp_png, domino_sp_png),
            TEMPLATE_6FILE,
            ["npc100006802.png", "npc100015301.png", "npc100015401.png"],
            sub_504103,
            0,
        ),
        (
            "397960804",
            build_scene_397960804_spec(scenes_by_id[397960804], nazuu_kneel_png),
            TEMPLATE_4FILE,
            [NAZUU_KNEEL_FILENAME],
            sub_505106,
            2,
        ),
        (
            "397960805",
            build_scene_397960805_spec(scenes_by_id[397960805], shatal_sp_png, domino_sp_png),
            TEMPLATE_5FILE,
            ["npc100015301.png", "npc100015401.png"],
            sub_504103,
            0,
        ),
    ]

    total_rows = 0
    for stem, spec, tpl, pngs, exp_submaps, tmid in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, exp_submaps, tmid)
        total_rows += rep["text_rows"]
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    expected_total = sum(len(s["dialogue"]) for s in data["scenes"])
    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 5 STAGE 8 CPKs VERIFIED ({total_rows}/{expected_total} dialogues).")


if __name__ == "__main__":
    main()
