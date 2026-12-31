#!/usr/bin/env python3
"""Compile Stages 2-3 (5 scenes) of Story Event 796/866 (비정은 칠색) into live scene CPKs.

Reads:
  - translations/story-reconstruct/796_s2_s3_dialogues.json (70 dialogues across 201, 202, 203, 302, 303)
  - build/out/story_reconstruct/796/29796100.cpk (reconstructed 7-submap CPK)
  - Canonical special-pose sheets (identical SHA256 across all 22 Event 796 CPKs):
      * npc200100401.png from D:/Downloads/ffbejpdata/ffbejpdata/550611501.cpk (116x174)
      * npc100015301.png from D:/Downloads/ffbejpdata/ffbejpdata/550611501.cpk (232x290)
      * npc100015401.png from D:/Downloads/ffbejpdata/ffbejpdata/550611501.cpk (174x116)
      * npc100011801.png from D:/Downloads/ffbejpdata/ffbejpdata/550411101.cpk (232x116)
      * npc100011701.png from D:/Downloads/ffbejpdata/ffbejpdata/550420301.cpk (174x58)
  - Clean CPK templates:
      * 111010201.cpk (3-file: 3 event files + 0 PNG slots)
      * 111010101.cpk (4-file: 3 event files + 1 PNG slot)
      * 122010204.cpk (5-file: 3 event files + 2 PNG slots)
      * 131020101.cpk (6-file: 3 event files + 3 PNG slots)
      * 132010902.cpk (7-file: 3 event files + 4 PNG slots)

Outputs (under build/out/story_reconstruct/796/):
  - 397960201.cpk (mission 7960201 / 8660201: 일반병 샤탈, submap 0)
  - 397960202.cpk (mission 7960206 / 8660206: 마음씨 고운 병사, submap 1)
  - 397960203.cpk (mission 7960208 / 8660208: 엘리트 사관, submap 2)
  - 397960302.cpk (mission 7960306 / 8660306: 아지트 돌입, submap 3)
  - 397960303.cpk (mission 7960308 / 8660308: 멋진 퇴각, submap 3)
  (Does NOT touch 397960301.cpk.)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_796_stage2_3_cpks.py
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

DIALOGUES_JSON = ROOT / "translations" / "story-reconstruct" / "796_s2_s3_dialogues.json"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796"
MAP_29796100_CPK = OUT_DIR / "29796100.cpk"

TEMPLATE_3FILE = JP_PACK / "111010201.cpk"  # 3 event files + 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "131020101.cpk"  # 3 event files + 3 PNG slots
TEMPLATE_7FILE = JP_PACK / "132010902.cpk"  # 3 event files + 4 PNG slots

POSE_550611501_CPK = JP_PACK / "550611501.cpk"  # npc200100401.png, npc100015301.png, npc100015401.png
POSE_550411101_CPK = JP_PACK / "550411101.cpk"  # npc100011801.png
POSE_550420301_CPK = JP_PACK / "550420301.cpk"  # npc100011701.png

TARGET_SCENE_IDS = (397960201, 397960202, 397960203, 397960302, 397960303)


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
    raw_t = scene_json.get("event_teller") or {}
    return {int(k): str(v["ko"]) for k, v in raw_t.items()}


def _say(dmap: dict[str, dict[str, Any]], row_id: str, wait_tail: int | None = None) -> dict[str, Any]:
    row = dmap[row_id]
    tag = str(row["speaker_tag"])
    ko = ebc.sanitize_ko_text(str(row["ko_text"])).replace("\n", "<br>")
    if wait_tail is None:
        wait_tail = 160 if ko.count("<br>") >= 2 else 140
    return {
        "say": f"{tag}<br>{ko}<wait={wait_tail}>",
        "text_id": int(row_id),
    }


# ---------------------------------------------------------------------------
# Scene 397960201 — 일반병 샤탈 (29796100 submap 0: 201_factory, 20x31)
# ---------------------------------------------------------------------------

def build_scene_397960201_spec(
    scene_json: dict[str, Any],
    soldier_sp_png: bytes,
    shatal_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_29796100_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},  # CV-calibrated (552.0, 800.0); pans to (552, 974) across internal fade
        "bgm": "la321_dungeon_machine1.acb",  # 400321 (EN corr 0.9243)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc200100401.png"},
            {"id": 30002, "name": "npc100015301.png"},
        ],
        "extra_files": {
            "npc200100401.png": soldier_sp_png,
            "npc100015301.png": shatal_sp_png,
        },
        "actors": [
            # Briefing squad (Part 1, cam=(552,800))
            {"name": "leader", "event_id": 200001, "npc_id": 200100400, "pos": (494, 483), "size": (58, 58), "dir": "down", "visible": True, "scale": 186},
            {"name": "sol_tl", "event_id": 200002, "npc_id": 200100400, "pos": (407, 483), "size": (58, 58), "dir": "down", "visible": True, "scale": 186},
            {"name": "sol_tr", "event_id": 200003, "npc_id": 200100400, "pos": (582, 483), "size": (58, 58), "dir": "down", "visible": True, "scale": 186},
            {"name": "shatal", "event_id": 200004, "npc_id": 100015300, "pos": (465, 599), "size": (58, 58), "dir": "up", "visible": True, "scale": 186},
            {"name": "sol_mid", "event_id": 200005, "npc_id": 200100400, "pos": (523, 599), "size": (58, 58), "dir": "up", "visible": True, "scale": 186},
            {"name": "sol_bl", "event_id": 200006, "npc_id": 200100400, "pos": (436, 656), "size": (58, 58), "dir": "up", "visible": True, "scale": 186},
            {"name": "sol_br", "event_id": 200007, "npc_id": 200100400, "pos": (552, 656), "size": (58, 58), "dir": "up", "visible": True, "scale": 186},
            # Rifle aim pose for sol_tl at (348, 598) [CV: (348, 598), revers=0 aims left]
            {
                "name": "sol_tl_rifle",
                "event_id": 200008,
                "image_id": 30001,
                "image_x": 58,
                "image_y": 58,
                "size": (58, 58),
                "pos": (348, 598),
                "dir": "down",
                "revers": 0,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            # Shatal playful shrug pose at (465, 714) [CV: (465.3, 714.5), revers=1 faces right]
            {
                "name": "shatal_shrug",
                "event_id": 200009,
                "image_id": 30002,
                "image_x": 116,
                "image_y": 0,
                "size": (58, 58),
                "pos": (465, 714),
                "dir": "down",
                "revers": 1,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            {"wait": 20},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 12},
            # Squad turns south right after #01 (JP t=344.5s); sol_mid steps down to (494, 772) for #02
            {"dir": "shatal", "facing": "down", "sync": False},
            {"dir": "sol_bl", "facing": "down", "sync": False},
            {"dir": "sol_br", "facing": "down", "sync": True},
            {"wait": 30},
            {"move": "sol_mid", "to_pos": (494, 772), "speed": 25},
            {"dir": "sol_mid", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210002"),
            {"wait": 4},
            # sol_tl runs left-down to (349, 599) and aims rifle left; entire squad (incl. leader) turns left for #03
            {"move": "sol_tl", "to_pos": (349, 599), "speed": 52},
            {"swap_pose": ("sol_tl", "sol_tl_rifle")},
            {"dir": "leader", "facing": "left", "sync": False},
            {"dir": "shatal", "facing": "left", "sync": False},
            {"dir": "sol_tr", "facing": "left", "sync": False},
            {"dir": "sol_bl", "facing": "left", "sync": False},
            {"dir": "sol_br", "facing": "left", "sync": False},
            {"dir": "sol_mid", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 24},
            # sol_tl lowers rifle and returns to (523, 599) facing left; whole squad stays left until mid-#04 (JP t=362.2s)
            {"swap_pose": ("sol_tl_rifle", "sol_tl")},
            {"move": "sol_tl", "to_pos": (523, 599), "speed": 32},
            {"dir": "sol_tl", "facing": "left", "sync": True},
            {"wait": 10},
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 45},
                    {"dir": "leader", "facing": "down"},
                    {"dir": "sol_tl", "facing": "up"},
                    {"dir": "shatal", "facing": "up"},
                    {"dir": "sol_bl", "facing": "up"},
                    {"dir": "sol_br", "facing": "up"},
                    {"dir": "sol_mid", "facing": "up"},
                ]
            },
            {"wait": 16},
            {"dir": "sol_tr", "facing": "down", "sync": True},
            _say(dmap, "210005"),
            {"wait": 14},
            # Squad disperses south offscreen before internal 1.0s fade-to-black cut (JP 369.5..373.9s)
            {
                "parallel": [
                    {"move": "sol_mid", "delta_pos": (0, 420), "speed": 38},
                    {"move": "sol_bl", "delta_pos": (0, 420), "speed": 38},
                    {"move": "sol_br", "delta_pos": (0, 420), "speed": 38},
                    {"move": "shatal", "delta_pos": (0, 420), "speed": 38},
                    {"move": "sol_tl", "delta_pos": (0, 420), "speed": 38},
                ]
            },
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 20},
            {"hide": "leader", "sync": False},
            {"hide": "sol_tr", "sync": False},
            {"hide": "sol_bl", "sync": False},
            {"hide": "sol_br", "sync": False},
            {"hide": "sol_mid", "sync": False},
            # Reposition Shatal + 1 patrol soldier (sol_tl) above north viewport edge (cam_y=974, top~406)
            {"teleport": "shatal", "to_pos": (465, 350), "sync": False},
            {"teleport": "sol_tl", "to_pos": (523, 350), "sync": False},
            {"dir": "shatal", "facing": "down", "sync": False},
            {"dir": "sol_tl", "facing": "down", "sync": False},
            {"camera": {"to_pos": (552, 974), "speed": 0}},  # CV-calibrated (552.0, 973.5)
            {"fade": "in", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 20},
            # Part 2: 2-man patrol walks south from north edge to (465, 714) & (523, 714)
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (465, 714), "speed": 30},
                    {"move": "sol_tl", "to_pos": (523, 714), "speed": 30},
                ]
            },
            {"dir": "shatal", "facing": "right", "sync": False},
            {"dir": "sol_tl", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 10},
            # #11: Shatal sweatdrop emote then playful shrug pose at (465, 714)
            {"emote": "shatal", "kind": "sweat", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            {"swap_pose": ("shatal", "shatal_shrug")},
            _say(dmap, "210011"),
            {"wait": 12},
            {"swap_pose": ("shatal_shrug", "shatal")},
            # Shatal walks left to (349, 714) and turns right to joke (#12)
            {"move": "shatal", "to_pos": (349, 714), "speed": 24},
            {"dir": "shatal", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210012"),
            {"wait": 45},
            # Partner ignores him and walks south offscreen (y=1460 -> dy=486 >= 470); Shatal stays right until #13 starts (JP t=412..413s)
            {
                "parallel": [
                    {"move": "sol_tl", "to_pos": (523, 1460), "speed": 26},
                    {"wait": 24},
                    {"dir": "shatal", "facing": "down"},
                    _say(dmap, "210013"),
                ]
            },
            {"hide": "sol_tl", "sync": True},
            {"wait": 12},
            _say(dmap, "210014"),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960202 — 마음씨 고운 병사 (29796100 submap 1: 202_corridor, 20x35)
# ---------------------------------------------------------------------------

def build_scene_397960202_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_29796100_CPK,
        "start_tile": (9, 20),
        "start_dir": "up",
        "camera": {"pos": (552, 1207)},  # CV-calibrated (552.0, 1206.9) -> pans north to (552, 801)
        "bgm": "la304_dungeon_tower1.acb",  # 400304 (EN corr 0.9238)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "actors": [
            {"name": "shatal", "event_id": 200001, "npc_id": 100015300, "pos": (523, 1740), "size": (58, 58), "dir": "up", "visible": True, "scale": 186},
            {"name": "intruder", "event_id": 200002, "npc_id": 200105030, "pos": (524, 542), "size": (58, 58), "dir": "up", "visible": True, "scale": 186},
        ],
        "steps": [
            {"wait": 120},
            # Shatal walks north up the long corridor (1740 -> 1130 @ speed=15), then camera pans north simultaneously
            {"move": "shatal", "to_pos": (523, 1130), "speed": 15},
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (523, 831), "speed": 15},
                    {"camera": {"to_pos": (552, 801), "speed": 17}},  # CV-calibrated (552.0, 800.9, 4.0s pan)
                ]
            },
            {"dir": "intruder", "facing": "down", "sync": True},
            {"wait": 30},
            {"emote": "intruder", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 90},
            {"letterbox": True},
            {"emote": "shatal", "kind": "exclamation", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 60},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            {"wait": 14},
            {"emote": "intruder", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 14},
            {"emote": "intruder", "kind": "anger", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            # Intruder steps forward (542 -> 571) before final challenge #11
            {"move": "intruder", "to_pos": (524, 571), "speed": 15},
            {"dir": "intruder", "facing": "down", "sync": True},
            _say(dmap, "210011"),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960203 — 엘리트 사관 (29796100 submap 2: 203_office, 20x28)
# ---------------------------------------------------------------------------

def build_scene_397960203_spec(scene_json: dict[str, Any], shatal_sp_png: bytes) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_29796100_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},  # CV-calibrated fixed camera (552.0, 799.8)
        "bgm": "la303_dungeon_cave1.acb",  # 400303 (EN corr 0.9194)
        "bgm_fade": 60,
        "extra_resources": [{"id": 30001, "name": "npc100015301.png"}],
        "extra_files": {"npc100015301.png": shatal_sp_png},
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "actors": [
            {"name": "domino", "event_id": 200001, "npc_id": 100015400, "pos": (727, 743), "size": (58, 58), "dir": "down", "visible": True, "scale": 186},
            {"name": "soldier", "event_id": 200002, "npc_id": 200100400, "pos": (525, 743), "size": (58, 58), "dir": "right", "visible": True, "scale": 186},
            {"name": "shatal", "event_id": 200003, "npc_id": 100015300, "pos": (160, 743), "size": (58, 58), "dir": "right", "visible": False, "scale": 186},
            {"name": "shatal_sheepish", "event_id": 200004, "image_id": 30001, "image_x": 0, "image_y": 116,
             "pos": (465, 743), "size": (58, 58), "dir": "down", "visible": False, "scale": 186, "layer": 2},
        ],
        "steps": [
            {"wait": 20},
            {"letterbox": True},
            {"wait": 10},
            # Domino opens facing down (JP t=702.5..702.8s), then turns left toward soldier mid-#01 (t=703.2s)
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 40},
                    {"dir": "domino", "facing": "left"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            {"wait": 14},
            # Soldier turns left, pauses briefly, then exits straight left offscreen (x=160) before #06
            {"dir": "soldier", "facing": "left", "sync": True},
            {"wait": 24},
            {"move": "soldier", "to_pos": (160, 743), "speed": 28},
            {"hide": "soldier", "sync": True},
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 16},
            # Shatal enters from left edge offscreen (160, 743) to (465, 743) facing right across desk
            {"show": "shatal", "sync": True},
            {"move": "shatal", "to_pos": (465, 743), "speed": 20},
            {"dir": "shatal", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            # Shatal awkwardly looks down at start of #11 (JP t=762.0s), then turns back right (t=763.0s)
            {"dir": "shatal", "facing": "down", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"wait": 50},
                    {"dir": "shatal", "facing": "right"},
                ]
            },
            {"wait": 16},
            # JP 770.2..786.4: hand behind head for both lines, then face Domino.
            {"swap_pose": ("shatal", "shatal_sheepish")},
            _say(dmap, "210012"),
            {"wait": 16},
            _say(dmap, "210013"),
            {"wait": 16},
            {"swap_pose": ("shatal_sheepish", "shatal")},
            _say(dmap, "210014"),
            {"wait": 16},
            _say(dmap, "210015"),
            {"wait": 16},
            _say(dmap, "210016"),
            {"wait": 16},
            {"dir": "domino", "facing": "right", "sync": True},
            _say(dmap, "210017"),
            {"wait": 16},
            {"dir": "domino", "facing": "left", "sync": True},
            _say(dmap, "210018"),
            {"wait": 16},
            _say(dmap, "210019"),
            {"wait": 16},
            {"dir": "shatal", "facing": "up", "sync": True},
            _say(dmap, "210020"),
            {"wait": 16},
            # Domino sighs facing down at start of #21 (JP t=830.5s), then turns back left (t=831.5s)
            {"dir": "domino", "facing": "down", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210021"),
                    {"wait": 55},
                    {"dir": "domino", "facing": "left"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210022"),
            {"wait": 16},
            _say(dmap, "210023"),
            {"wait": 16},
            _say(dmap, "210024"),
            {"wait": 16},
            {"dir": "shatal", "facing": "down", "sync": True},
            _say(dmap, "210025"),
            {"wait": 16},
            _say(dmap, "210026"),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960302 — 아지트 돌입 (29796100 submap 3: 302_402_hideout, 36x28)
# ---------------------------------------------------------------------------

def build_scene_397960302_spec(
    scene_json: dict[str, Any],
    soldier_sp_png: bytes,
    shatal_sp_png: bytes,
    domino_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_29796100_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (552, 800)},  # CV-calibrated fixed camera (552.2, 799.9)
        "bgm": "la304_dungeon_tower1.acb",  # 400304 (JP corr 0.9550, EN 0.9339)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc200100401.png"},
            {"id": 30002, "name": "npc100015301.png"},
            {"id": 30003, "name": "npc100015401.png"},
        ],
        "extra_files": {
            "npc200100401.png": soldier_sp_png,
            "npc100015301.png": shatal_sp_png,
            "npc100015401.png": domino_sp_png,
        },
        "actors": [
            {"name": "domino", "event_id": 200001, "npc_id": 100015400, "pos": (494, 1410), "size": (58, 58), "dir": "up", "visible": False, "scale": 186},
            {"name": "shatal", "event_id": 200002, "npc_id": 100015300, "pos": (552, 1410), "size": (58, 58), "dir": "up", "visible": False, "scale": 186},
            {"name": "sol_l", "event_id": 200003, "npc_id": 200100400, "pos": (465, 1410), "size": (58, 58), "dir": "up", "visible": False, "scale": 186},
            {"name": "sol_r", "event_id": 200004, "npc_id": 200100400, "pos": (581, 1410), "size": (58, 58), "dir": "up", "visible": False, "scale": 186},
            {"name": "pranis", "event_id": 200005, "npc_id": 100011800, "pos": (495, 220), "size": (58, 58), "dir": "down", "visible": False, "scale": 186},
            {"name": "ishil", "event_id": 200006, "npc_id": 100011700, "pos": (553, 220), "size": (58, 58), "dir": "down", "visible": False, "scale": 186},
            # Rifle aim poses: left soldier aims left (revers=0), right soldier aims right (revers=1)
            {
                "name": "sol_l_rifle",
                "event_id": 200007,
                "image_id": 30001,
                "image_x": 58,
                "image_y": 58,
                "size": (58, 58),
                "pos": (407, 713),
                "dir": "down",
                "revers": 0,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "sol_r_rifle",
                "event_id": 200008,
                "image_id": 30001,
                "image_x": 58,
                "image_y": 58,
                "size": (58, 58),
                "pos": (638, 656),
                "dir": "down",
                "revers": 1,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            # Domino battle stance facing up at (436, 518) [CV: (434.9, 517.0), cell (58,0)]
            {
                "name": "domino_spear",
                "event_id": 200009,
                "image_id": 30003,
                "image_x": 58,
                "image_y": 0,
                "size": (58, 116),
                "pos": (436, 518),
                "dir": "down",
                "revers": 0,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            # Shatal beam blade stance at (610, 567) [CV: (609.6, 566.5)]
            {
                "name": "shatal_beam",
                "event_id": 200010,
                "image_id": 30002,
                "image_x": 174,
                "image_y": 116,
                "size": (58, 116),
                "pos": (610, 567),
                "dir": "down",
                "revers": 0,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            {"wait": 20},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 4},
            # Squad rushes into empty hideout from south (preserving y=1410 offscreen margin)
            {"show": "domino", "sync": False},
            {"show": "shatal", "sync": False},
            {"show": "sol_l", "sync": False},
            {"show": "sol_r", "sync": True},
            {
                "parallel": [
                    {"move": "domino", "to_pos": (437, 512), "speed": 60},
                    {"move": "shatal", "to_pos": (611, 541), "speed": 60},
                    {"move": "sol_l", "to_pos": (407, 713), "speed": 60},
                    {"move": "sol_r", "to_pos": (638, 656), "speed": 60},
                ]
            },
            {"swap_pose": ("sol_l", "sol_l_rifle")},
            {"swap_pose": ("sol_r", "sol_r_rifle")},
            # Hold Domino right & Shatal left across empty hideout (JP t=264.0..267.3s)
            {"dir": "domino", "facing": "right", "sync": False},
            {"dir": "shatal", "facing": "left", "sync": True},
            {"wait": 160},
            # Brief look-around right before #02 (JP t=267.5..269.5s)
            {"dir": "domino", "facing": "down", "sync": False},
            {"dir": "shatal", "facing": "up", "sync": True},
            {"wait": 35},
            {"dir": "domino", "facing": "up", "sync": False},
            {"dir": "shatal", "facing": "down", "sync": True},
            {"wait": 35},
            {"dir": "domino", "facing": "down", "sync": False},
            {"dir": "shatal", "facing": "down", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 70},
                    {"dir": "shatal", "facing": "left"},
                ]
            },
            {"wait": 14},
            {"emote": "domino", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 12},
            # Both soldiers lower rifles and scout south offscreen
            {"swap_pose": ("sol_l_rifle", "sol_l")},
            {"swap_pose": ("sol_r_rifle", "sol_r")},
            {
                "parallel": [
                    {"move": "sol_l", "to_pos": (465, 1410), "speed": 25},
                    {"move": "sol_r", "to_pos": (581, 1410), "speed": 25},
                ]
            },
            {"hide": "sol_l", "sync": False},
            {"hide": "sol_r", "sync": True},
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 10},
            # Alarmed by offscreen ambush, Domino & Shatal step south
            {
                "parallel": [
                    {"move": "domino", "to_pos": (437, 628), "speed": 24},
                    {"move": "shatal", "to_pos": (611, 657), "speed": 24},
                ]
            },
            {"dir": "domino", "facing": "right", "sync": False},
            {"dir": "shatal", "facing": "left", "sync": True},
            _say(dmap, "210005"),
            {"wait": 12},
            # Pranis & Ishil enter from north; Domino & Shatal stay right/left at #06 start (JP t=294.25s), then turn up (t=295.0s)
            {"show": "pranis", "sync": False},
            {"show": "ishil", "sync": True},
            {
                "parallel": [
                    {"move": "ishil", "to_pos": (553, 483), "speed": 44},
                    {"move": "pranis", "to_pos": (495, 483), "speed": 38},
                ]
            },
            {"dir": "pranis", "facing": "down", "sync": False},
            {"dir": "ishil", "facing": "down", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 40},
                    {"dir": "domino", "facing": "up"},
                    {"dir": "shatal", "facing": "up"},
                ]
            },
            {"wait": 12},
            {"move": "shatal", "to_pos": (611, 686), "speed": 15, "face_dir": False},
            {"dir": "shatal", "facing": "up", "sync": True},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 14},
            # Domino draws weapon (#10), then Shatal ignites pink beam blade (#11)
            {"se": 101},
            {"swap_pose": ("domino", "domino_spear")},
            _say(dmap, "210010"),
            {"wait": 14},
            {"se": 101},
            {"swap_pose": ("shatal", "shatal_beam")},
            _say(dmap, "210011"),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960303 — 멋진 퇴각 (29796100 submap 3: 302_402_hideout, 36x28)
# ---------------------------------------------------------------------------

def build_scene_397960303_spec(
    scene_json: dict[str, Any],
    shatal_sp_png: bytes,
    domino_sp_png: bytes,
    pranis_sp_png: bytes,
    ishil_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_29796100_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (552, 800)},  # CV-calibrated fixed camera (552.2, 799.9)
        "bgm": "la317_dungeon_ruins1.acb",  # 400317 (JP corr 0.9305, EN 0.9181)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc100015301.png"},
            {"id": 30002, "name": "npc100015401.png"},
            {"id": 30003, "name": "npc100011801.png"},
            {"id": 30004, "name": "npc100011701.png"},
        ],
        "extra_files": {
            "npc100015301.png": shatal_sp_png,
            "npc100015401.png": domino_sp_png,
            "npc100011801.png": pranis_sp_png,
            "npc100011701.png": ishil_sp_png,
        },
        "actors": [
            # Base NPCs (hidden during opening weapon clash)
            {"name": "shatal", "event_id": 200001, "npc_id": 100015300, "pos": (494, 528), "size": (58, 58), "dir": "down", "visible": False, "scale": 186},
            {"name": "domino", "event_id": 200002, "npc_id": 100015400, "pos": (610, 731), "size": (58, 58), "dir": "up", "visible": False, "scale": 186},
            {"name": "pranis", "event_id": 200003, "npc_id": 100011800, "pos": (437, 625), "size": (58, 58), "dir": "up", "visible": False, "scale": 186},
            {"name": "ishil", "event_id": 200004, "npc_id": 100011700, "pos": (582, 599), "size": (58, 58), "dir": "up", "visible": False, "scale": 186},
            # Opening battle stances (all 4 visible at scene start)
            {
                "name": "shatal_beam",
                "event_id": 200005,
                "image_id": 30001,
                "image_x": 174,
                "image_y": 116,
                "size": (58, 116),
                "pos": (494, 640),  # CV: (493.7, 640.2)
                "dir": "down",
                "revers": 0,
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "domino_spear",
                "event_id": 200006,
                "image_id": 30002,
                "image_x": 58,
                "image_y": 0,
                "size": (58, 116),
                "pos": (610, 673),  # CV: cell (58,0,58,116) NCC=0.9096 at JP t=390.8s
                "dir": "down",
                "revers": 0,
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "pranis_sword",
                "event_id": 200007,
                "image_id": 30003,
                "image_x": 0,
                "image_y": 0,
                "size": (116, 58),
                "pos": (434, 626),  # CV: (433.9, 626.5)
                "dir": "down",
                "revers": 0,
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "ishil_bow",
                "event_id": 200008,
                "image_id": 30004,
                "image_x": 0,
                "image_y": 0,
                "size": (58, 58),
                "pos": (581, 598),  # CV: (580.5, 597.7)
                "dir": "down",
                "revers": 0,
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            # Domino knocked to kneeling pose at (319, 713) [CV: (319.2, 713.3), revers=0 NCC=0.878]
            {
                "name": "domino_kneel",
                "event_id": 200009,
                "image_id": 30002,
                "image_x": 116,
                "image_y": 0,
                "size": (58, 58),
                "pos": (319, 713),
                "dir": "down",
                "revers": 0,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            # Crimson diagonal slash VFX right after fade-in (JP 379.9s; group 2124 atk_slash2_red.bmb)
            {"se": 3},
            {
                "raw_cmd": {
                    "op": "play_bishamon",
                    "group": "2124",
                    "effect_id": 2124,
                    "name": "atk_slash2_red.bmb",
                    "x": 520,
                    "y": 670,
                    "layer": 7,
                    "loop": 0,
                    "scale": 100,
                    "flag": 0,
                }
            },
            {"shake": {"power": 3, "speed": 4, "duration": 1}},
            {"wait": 16},
            {"shake": "stop"},
            {"wait": 12},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 10},
            # Pranis leaps north to archway (470, 422), Shatal dashes north to (494, 422); Ishil lowers bow looking up
            {
                "parallel": [
                    {"move": "pranis_sword", "to_pos": (470, 422), "speed": 55, "animate": False, "face_dir": False},
                    {"move": "shatal_beam", "to_pos": (494, 422), "speed": 48, "animate": False, "face_dir": False},
                ]
            },
            {"swap_pose": ("ishil_bow", "ishil")},
            {"dir": "ishil", "facing": "up", "sync": True},
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 12},
            # Ishil steps beside Shatal at (539, 527) facing left and recognizes him (#04)
            {"move": "ishil", "to_pos": (539, 527), "speed": 20},
            {"dir": "ishil", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210004"),
            {"wait": 16},
            # Shatal reacts with ! emote while blade is still raised, then both rebels disengage southward
            {"emote": "shatal_beam", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            {"teleport": "pranis", "to_pos": (470, 450), "sync": True},
            {"swap_pose": ("pranis_sword", "pranis")},
            {
                "parallel": [
                    {"move": "pranis", "to_pos": (437, 625), "speed": 34},
                    {"move": "ishil", "to_pos": (510, 627), "speed": 32},
                ]
            },
            {"teleport": "shatal", "to_pos": (494, 528), "sync": True},
            {"swap_pose": ("shatal_beam", "shatal")},
            {"dir": "ishil", "facing": "up", "sync": False},
            {"dir": "pranis", "facing": "up", "sync": False},
            {"dir": "shatal", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210005"),
            {"wait": 12},
            # Both rebels stay facing up during #06 (JP t=413.5..414.5s)
            _say(dmap, "210006"),
            {"wait": 8},
            # Rebels slip past Domino, knocking her back to kneeling at (319, 713)
            {"teleport": "domino", "to_pos": (610, 731), "sync": True},
            {"swap_pose": ("domino_spear", "domino")},
            {
                "parallel": [
                    {"move": "domino", "to_pos": (320, 714), "speed": 55, "face_dir": False},
                    {"move": "pranis", "to_pos": (466, 725), "speed": 48},
                    {"move": "ishil", "to_pos": (435, 656), "speed": 48},
                ]
            },
            {"se": 3},
            {"teleport": "domino_kneel", "to_pos": (319, 713), "sync": True},
            {"swap_pose": ("domino", "domino_kneel")},
            {"teleport": "ishil_bow", "to_pos": (435, 656), "sync": True},
            {"swap_pose": ("ishil", "ishil_bow")},
            {"dir": "pranis", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210007"),
            {"wait": 8},
            # Pranis & Ishil escape south offscreen (preserving y=1410 offscreen margin)
            {"swap_pose": ("ishil_bow", "ishil")},
            {
                "parallel": [
                    {"move": "pranis", "to_pos": (466, 1410), "speed": 65},
                    {"move": "ishil", "to_pos": (435, 1410), "speed": 65},
                ]
            },
            {"hide": "pranis", "sync": False},
            {"hide": "ishil", "sync": True},
            # Domino stands up at (320, 714) facing right (JP t=424.25s); Shatal stays down at #08 start (t=425.0s), turns left mid-#08 (t=427.5s)
            {"teleport": "domino", "to_pos": (320, 714), "sync": True},
            {"swap_pose": ("domino_kneel", "domino")},
            {"dir": "domino", "facing": "right", "sync": True},
            {"wait": 8},
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 120},
                    {"dir": "shatal", "facing": "left"},
                ]
            },
            {"wait": 8},
            # Domino runs right while Shatal still faces left (JP t=428.5s), then south offscreen as Shatal turns down (t=429.5s)
            {"move": "domino", "to_pos": (494, 714), "speed": 28},
            {"dir": "shatal", "facing": "down", "sync": False},
            {"move": "domino", "to_pos": (494, 1410), "speed": 38},
            {"hide": "domino", "sync": True},
            {"dir": "shatal", "facing": "down", "sync": True},
            {"wait": 24},
            {"letterbox": False},
            {"wait": 30},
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
    obj_ids: set[int] = set()
    for ev in tm["events"][1:]:
        pg = ev["pages"][0]
        if ev["event_type"] == ebc.EVENT_TYPE_OBJECT and "image_id" in pg:
            obj_ids.add(ev["event_id"])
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
        if c["op"] == "actor_dir" and c.get("actor", {}).get("id") in obj_ids:
            raise RuntimeError(f"{cpk_path.name}: actor_dir emitted on static image_id object: {c}")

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

    soldier_sp_png = extract_file_from_cpk(POSE_550611501_CPK, "npc200100401.png")
    shatal_sp_png = extract_file_from_cpk(POSE_550611501_CPK, "npc100015301.png")
    domino_sp_png = extract_file_from_cpk(POSE_550611501_CPK, "npc100015401.png")
    pranis_sp_png = extract_file_from_cpk(POSE_550411101_CPK, "npc100011801.png")
    ishil_sp_png = extract_file_from_cpk(POSE_550420301_CPK, "npc100011701.png")

    sub_29796100 = ebc.load_submaps_from_map_cpk(MAP_29796100_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs = [
        (
            "397960201",
            build_scene_397960201_spec(scenes_by_id[397960201], soldier_sp_png, shatal_sp_png),
            TEMPLATE_5FILE,
            ["npc200100401.png", "npc100015301.png"],
            sub_29796100,
            0,
        ),
        (
            "397960202",
            build_scene_397960202_spec(scenes_by_id[397960202]),
            TEMPLATE_3FILE,
            [],
            sub_29796100,
            1,
        ),
        (
            "397960203",
            build_scene_397960203_spec(scenes_by_id[397960203], shatal_sp_png),
            TEMPLATE_4FILE,
            ["npc100015301.png"],
            sub_29796100,
            2,
        ),
        (
            "397960302",
            build_scene_397960302_spec(scenes_by_id[397960302], soldier_sp_png, shatal_sp_png, domino_sp_png),
            TEMPLATE_6FILE,
            ["npc200100401.png", "npc100015301.png", "npc100015401.png"],
            sub_29796100,
            3,
        ),
        (
            "397960303",
            build_scene_397960303_spec(scenes_by_id[397960303], shatal_sp_png, domino_sp_png, pranis_sp_png, ishil_sp_png),
            TEMPLATE_7FILE,
            ["npc100015301.png", "npc100015401.png", "npc100011801.png", "npc100011701.png"],
            sub_29796100,
            3,
        ),
    ]

    total_rows = 0
    for stem, spec, tpl, pngs, exp_submaps, tmid in jobs:
        if not spec.get("tellers"):
            _bin_bytes, text_bytes, _tel_bytes, doc = ebc.compile_scene_spec(spec)
            doc["event_text"] = text_bytes
            doc["event_teller"] = b""
            if spec.get("extra_files"):
                doc["extra_files"] = spec["extra_files"]
            cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        else:
            cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, exp_submaps, tmid)
        total_rows += rep["text_rows"]
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    expected_total = sum(len(scenes_by_id[sid]["dialogue"]) for sid in TARGET_SCENE_IDS)
    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 5 STAGE 2-3 CPKs VERIFIED ({total_rows}/{expected_total} dialogues).")


if __name__ == "__main__":
    main()
