#!/usr/bin/env python3
"""Compile Stages 4-5 of Story Event 796/866 (비정은 칠색 / 떠오르는 의혹 · 배신자) into live scene CPKs.

Reads:
  - translations/story-reconstruct/796_s4_s5_dialogues.json (66 dialogues across 397960401..397960502)
  - build/out/story_reconstruct/796/29796100.cpk (reconstructed 7-submap CPK: submaps 3, 4, 5)
  - D:/Downloads/ffbejpdata/ffbejpdata/550611501.cpk:
      - npc200100401.png (116x174: collapsed (0,0,58,58), kneel (58,0,58,58))
      - npc100015301.png (232x290: dogeza (0,0,58,58), crouch (58,0,58,58), recoil (116,0,58,58))
      - npc100015401.png (174x116: kneel (116,0,58,58))
  - Clean CPK templates: 737060701.cpk (3-file), 111010101.cpk (4-file), 122010204.cpk (5-file)

Outputs (under build/out/story_reconstruct/796/):
  - 397960401.cpk (mission 7960401 / 8660401: 밝힐 수 없는 속마음, submap 3 left)
  - 397960402.cpk (mission 7960407 / 8660407: 경고, submap 3 right)
  - 397960501.cpk (mission 7960501 / 8660501: 용의자, submap 4)
  - 397960502.cpk (mission 7960507 / 8660507: 절체절명, submap 5 + submap 3 flashback via move_map)

Usage:
  python -I -X utf8 build/make_796_stage4_5_cpks.py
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

DIALOGUES_JSON = ROOT / "translations" / "story-reconstruct" / "796_s4_s5_dialogues.json"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796"
MAP_297961_CPK = OUT_DIR / "29796100.cpk"

TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 3 event files, 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots

POSE_SOURCE_CPK = JP_PACK / "550611501.cpk"  # npc200100401.png, npc100015301.png, npc100015401.png
FLASHBACK_SWITCH_ID = 19100019  # Native FFBE cutscene flashback return switch (verified in 550210208.cpk)

TELLERS_KO: dict[str, tuple[int, str]] = {
    "샤탈": (300000, "샤탈"),
    "도미노": (300001, "도미노"),
    "효우": (300002, "효우"),
    "???": (300003, "???"),
    "알도르 병사": (300004, "알도르 병사"),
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


def _dialogue_by_index(scene_json: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {int(row["index"]): row for row in scene_json["dialogue"]}


def _scene_tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    used: dict[int, str] = {}
    for row in scene_json["dialogue"]:
        spk = str(row["ko_speaker"])
        tid, label = TELLERS_KO[spk]
        used[tid] = label
    return used


def _say(dmap: dict[int, dict[str, Any]], idx: int, wait_tail: int = 160) -> dict[str, Any]:
    row = dmap[idx]
    spk = str(row["ko_speaker"])
    tid, _ = TELLERS_KO[spk]
    ko = ebc.sanitize_ko_text(str(row["ko_text"])).replace("\n", "<br>")
    return {
        "say": f"<name={tid}><br>{ko}<wait={wait_tail}>",
        "text_id": 210000 + idx,
    }


# ---------------------------------------------------------------------------
# Scene 397960401 — 밝힐 수 없는 속마음 (29796100 submap 3 left sub-zone)
# ---------------------------------------------------------------------------

def build_scene_397960401_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dialogue_by_index(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297961_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},  # CV-calibrated fixed camera (552.2, 799.9, NCC 0.943)
        "bgm": "la303_dungeon_cave1.acb",  # 400303 (JP corr 0.9710)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "actors": [
            {
                "name": "shatal",
                "event_id": 200001,
                "npc_id": 100015300,
                "pos": (495, 599),  # CV: (494.5, 598.6) -> steps down to (495, 627)
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "domino",
                "event_id": 200002,
                "npc_id": 100015400,
                "pos": (495, 1320),  # Enters from bottom corridor to (495, 715) [CV: (494.6, 714.8)]
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            {"wait": 28},
            {"move": "domino", "to_pos": (495, 715), "speed": 15},
            {"dir": "domino", "facing": "up", "sync": True},
            {"wait": 16},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, 1),
            {"wait": 18},
            # Shatal steps slightly closer to Domino (599 -> 627) [CV: (494.5, 627.4)]
            {"move": "shatal", "to_pos": (495, 627), "speed": 14},
            _say(dmap, 2),
            {"wait": 18},
            # Shatal turns away (up) during #3, #4, and #5 (jp_2 t=479.3..489.5s)
            {"dir": "shatal", "facing": "up", "sync": True},
            _say(dmap, 3),
            {"wait": 24},
            _say(dmap, 4),
            {"wait": 18},
            _say(dmap, 5),
            {"wait": 18},
            {"dir": "shatal", "facing": "down", "sync": True},
            _say(dmap, 6),
            {"wait": 14},
            # Ellipsis emote over Shatal (t=496.5s)
            {"emote": "shatal", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            _say(dmap, 7),
            {"wait": 18},
            _say(dmap, 8),
            {"wait": 18},
            # Domino turns away briefly (down) mid-#9 (~1.75s in, jp_2 t=513.5..518.0s)
            {
                "parallel": [
                    _say(dmap, 9),
                    {"wait": 105},
                    {"dir": "domino", "facing": "down"},
                ]
            },
            {"wait": 18},
            {"dir": "domino", "facing": "up", "sync": True},
            _say(dmap, 10),
            {"wait": 18},
            _say(dmap, 11),
            {"wait": 18},
            _say(dmap, 12),
            {"wait": 18},
            _say(dmap, 13),
            {"wait": 18},
            _say(dmap, 14),
            {"wait": 14},
            # Ellipsis emote over Domino (t=546.55s) before correcting idiom
            {"emote": "domino", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            _say(dmap, 15),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960402 — 경고 (29796100 submap 3 right sub-zone)
# ---------------------------------------------------------------------------

def build_scene_397960402_spec(
    scene_json: dict[str, Any],
    shatal_sp_png: bytes,
    domino_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_by_index(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297961_CPK,
        "start_tile": (25, 13),
        "start_dir": "up",
        "camera": {"pos": (1498, 800)},  # CV-calibrated (1498.4, 799.9, NCC 0.951)
        "bgm": "la206_town_bord1.acb",  # 400206 (JP corr 0.9355)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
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
            {
                "name": "shatal",
                "event_id": 200001,
                "npc_id": 100015300,
                "pos": (1441, 778),  # CV: (1440.8, 778.4)
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
            # Shatal startled recoil facing left toward Hyoh at (1499, 778) [CV: (1499.2, 778.2), revers=0]
            {
                "name": "shatal_recoil",
                "event_id": 200002,
                "image_id": 30001,
                "image_x": 116,
                "image_y": 0,
                "size": (58, 58),
                "pos": (1499, 778),
                "dir": "down",
                "revers": 0,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "domino",
                "event_id": 200003,
                "npc_id": 100015400,
                "pos": (1354, 490),  # CV: (1353.7, 489.7) searching shelves
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
            # Domino crouching to inspect papers at (1499, 518) [CV: (1498.8, 518.5), revers=0]
            {
                "name": "domino_kneel",
                "event_id": 200004,
                "image_id": 30002,
                "image_x": 116,
                "image_y": 0,
                "size": (58, 58),
                "pos": (1499, 518),
                "dir": "down",
                "revers": 0,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "hyoh",
                "event_id": 200005,
                "npc_id": 100006800,
                "pos": (1093, 550),  # Descends left stairs -> (1093, 720) -> (1267, 720) [CV: (1266.9, 720.4)]
                "size": (58, 58),
                "dir": "down",
                "visible": False,
                "scale": 186,
            },
        ],
        "steps": [
            {"wait": 45},
            # Domino inspects upper shelves (jp_2 t=782..791.5s, ~9.7s pre-dlg)
            {"move": "domino", "to_pos": (1354, 518), "speed": 10},
            {"move": "domino", "to_pos": (1412, 518), "speed": 10},
            {"move": "domino", "to_pos": (1412, 490), "speed": 10},
            {"wait": 60},
            {"move": "domino", "to_pos": (1412, 518), "speed": 10},
            {"move": "domino", "to_pos": (1499, 518), "speed": 10},
            {"wait": 20},
            {"swap_pose": ("domino", "domino_kneel")},
            {"wait": 15},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, 1),
            {"wait": 18},
            _say(dmap, 2),
            {"wait": 14},
            # Domino stands at (1499, 518) then walks down to (1470, 691) DURING #3 (jp_2 t=801.5..804.8s)
            {"swap_pose": ("domino_kneel", "domino")},
            {"wait": 10},
            {
                "parallel": [
                    _say(dmap, 3),
                    {"move": "domino", "to_pos": (1470, 518), "speed": 10},
                    {"wait": 30},
                    {"move": "domino", "to_pos": (1470, 691), "speed": 10},
                    {"dir": "domino", "facing": "down"},
                ]
            },
            {"wait": 18},
            _say(dmap, 4),
            {"wait": 18},
            _say(dmap, 5),
            {"wait": 16},
            # BGM 400206 fades out over 90f (1.5s) during offscreen "???" line #6
            {
                "parallel": [
                    {"bgm_fadeout": 90},
                    _say(dmap, 6),
                ]
            },
            {"wait": 60},  # silence before Hyoh's BGM & pan
            # Camera pans left (1498 -> 1382), BGM 400307 starts, Hyoh descends stairs while Shatal still stands
            {"bgm": "la307_dungeon_castle1.acb", "fade": 0},
            {
                "parallel": [
                    {"camera": {"to_pos": (1382, 800), "speed": 20}},
                    {"dir": "domino", "facing": "left"},
                    {"wait": 30},
                    {"dir": "shatal", "facing": "left"},
                ]
            },
            {"show": "hyoh", "sync": True},
            {"move": "hyoh", "to_pos": (1093, 720), "speed": 16},
            # Hyoh steps right into room AND Shatal recoils right during #7 (jp_2 t=823.5..825.5s)
            {
                "parallel": [
                    _say(dmap, 7),
                    {"move": "hyoh", "to_pos": (1267, 720), "speed": 16},
                    {"dir": "hyoh", "facing": "right"},
                    {"move": "shatal", "to_pos": (1499, 778), "speed": 40, "face_dir": False},
                    {"swap_pose": ("shatal", "shatal_recoil")},
                ]
            },
            {"wait": 18},
            _say(dmap, 8),
            {"wait": 18},
            # Shatal recovers from recoil stance to standing at (1499, 778) facing UP toward Domino during #9 (jp_2 t=832..835s)
            {"swap_pose": ("shatal_recoil", "shatal")},
            {"dir": "shatal", "facing": "up", "sync": True},
            _say(dmap, 9),
            {"wait": 18},
            {"move": "shatal", "to_pos": (1441, 778), "speed": 15},
            {"dir": "shatal", "facing": "left", "sync": True},
            _say(dmap, 10),
            {"wait": 18},
            _say(dmap, 11),
            {"wait": 18},
            _say(dmap, 12),
            {"wait": 18},
            _say(dmap, 13),
            {"wait": 14},
            # Hyoh turns LEFT before #14 and begins walking toward stairs during #14 (jp_2 t=861.2..866.5s)
            {"dir": "hyoh", "facing": "left", "sync": True},
            {
                "parallel": [
                    _say(dmap, 14),
                    {"wait": 30},
                    {"move": "hyoh", "to_pos": (1093, 720), "speed": 22},
                ]
            },
            # Hyoh ascends left stairs and camera pans back right to (1498, 800) in parallel (jp_2 t=865..867s)
            {
                "parallel": [
                    {"move": "hyoh", "to_pos": (1093, 550), "speed": 26},
                    {"camera": {"to_pos": (1498, 800), "speed": 24}},
                ]
            },
            {"hide": "hyoh", "sync": True},
            {"emote": "shatal", "kind": "sweat", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            _say(dmap, 15),
            {"wait": 18},
            _say(dmap, 16),
            {"wait": 14},
            # Domino silence emote (878.2s), then Shatal turns UP toward Domino right before #17 (jp_2 t=879.8..886s)
            {"emote": "domino", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            {"dir": "shatal", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, 17),
            {"wait": 16},
            # Domino steps to (1441, 691) facing down toward Shatal (886.8s) [CV: (1440.8, 690.8)]
            {"move": "domino", "to_pos": (1441, 691), "speed": 15},
            {"dir": "domino", "facing": "down", "sync": False},
            {"dir": "shatal", "facing": "up", "sync": True},
            _say(dmap, 18),
            {"wait": 18},
            _say(dmap, 19),
            {"wait": 14},
            {"emote": "shatal", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            _say(dmap, 20),
            {"wait": 14},
            {"emote": "domino", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            # Camera stays at (1498, 800) & Domino stays at (1441, 691) through #21 and #22 (jp_2 t=902..911s)
            _say(dmap, 21),
            {"wait": 18},
            _say(dmap, 22),
            # Camera pans left (1498 -> 1382) & Domino walks left to (1325, 720) at gap#22->23 right before #23 (jp_2 t=912.0..914s)
            {
                "parallel": [
                    {"camera": {"to_pos": (1382, 800), "speed": 24}},
                    {"move": "domino", "to_pos": (1441, 720), "speed": 22},
                    {"dir": "shatal", "facing": "left"},
                ]
            },
            {"move": "domino", "to_pos": (1325, 720), "speed": 22},
            {"dir": "domino", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dmap, 23),
            # Domino exits up left stairs (jp_2 t=916.5..919.5s) while camera remains panned left at (1382, 800)
            {"move": "domino", "to_pos": (1093, 720), "speed": 30},
            {"move": "domino", "to_pos": (1093, 550), "speed": 30},
            {"hide": "domino", "sync": True},
            {"wait": 30},
            _say(dmap, 24),
            {"wait": 24},
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397960501 — 용의자 (29796100 submap 4: 501_tcorridor)
# ---------------------------------------------------------------------------

def build_scene_397960501_spec(
    scene_json: dict[str, Any],
    soldier_sp_png: bytes,
    shatal_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_by_index(scene_json)
    # 9 Aldore Soldiers encircling Shatal at (494, 934) [CV-verified at t=41.4s & t=46.2s]
    soldiers_cfg = [
        # (name, eid, spawn_pos, ring_pos, close_pos, ring_dir)
        ("s_tl",  200003, (454, 420), (454, 674),  (454, 703),  "down"),
        ("s_tr",  200004, (552, 420), (552, 703),  (552, 732),  "down"),
        ("s_lu",  200005, (140, 789), (380, 789),  (409, 789),  "right"),
        ("s_ru",  200006, (964, 818), (668, 818),  (639, 818),  "left"),
        ("s_lm",  200007, (140, 876), (322, 876),  (350, 876),  "right"),
        ("s_rm",  200008, (964, 905), (726, 905),  (697, 905),  "left"),
        ("s_ld",  200009, (140, 963), (380, 963),  (409, 963),  "right"),
        ("s_rd",  200010, (964, 992), (610, 992),  (581, 992),  "left"),
        ("s_bot", 200011, (494, 1730), (494, 1108), (494, 1050), "up"),
    ]
    actors: list[dict[str, Any]] = [
        {
            "name": "shatal",
            "event_id": 200001,
            "npc_id": 100015300,
            "pos": (494, 382),  # CV: (494.3, 382.4) -> walks south to (494, 934)
            "size": (58, 58),
            "dir": "down",
            "visible": True,
            "scale": 186,
        },
        # Shatal brief landing crouch at (494, 1252) after breaking past bottom soldier (t=53.2..54.0s)
        {
            "name": "shatal_crouch",
            "event_id": 200002,
            "image_id": 30002,
            "image_x": 58,
            "image_y": 0,
            "size": (58, 58),
            "pos": (494, 1252),
            "dir": "down",
            "revers": 1,
            "visible": False,
            "scale": 186,
            "layer": 2,
        },
    ]
    for name, eid, spawn_pos, _, _, rdir in soldiers_cfg:
        actors.append({
            "name": name,
            "event_id": eid,
            "npc_id": 200100400,
            "pos": spawn_pos,
            "size": (58, 58),
            "dir": rdir,
            "visible": False,
            "scale": 186,
        })
    # Bottom soldier knocked flat (collapsed) and recovery (kneeling) at (436, 1108) [CV: (436.5, 1107.9)]
    actors.append({
        "name": "s_bot_collapsed",
        "event_id": 200012,
        "image_id": 30001,
        "image_x": 0,
        "image_y": 0,
        "size": (58, 58),
        "pos": (436, 1108),
        "dir": "down",
        "revers": 0,
        "visible": False,
        "scale": 186,
        "layer": 2,
    })
    actors.append({
        "name": "s_bot_kneel",
        "event_id": 200013,
        "image_id": 30001,
        "image_x": 58,
        "image_y": 0,
        "size": (58, 58),
        "pos": (436, 1108),
        "dir": "down",
        "revers": 0,
        "visible": False,
        "scale": 186,
        "layer": 2,
    })
    # Bottom soldier rises to injured standing/alert pose (0,58) at dlg#10 (jp_3 t=64.0s)
    actors.append({
        "name": "s_bot_stand",
        "event_id": 200014,
        "image_id": 30001,
        "image_x": 0,
        "image_y": 58,
        "size": (58, 58),
        "pos": (436, 1108),
        "dir": "down",
        "revers": 0,
        "visible": False,
        "scale": 186,
        "layer": 2,
    })
    # Flanking soldiers s_ld & s_rd draw weapons into alert pose (0,58) at gap#8->9 (jp_3 t=57.5..67.5s)
    actors.append({
        "name": "s_ld_alert",
        "event_id": 200015,
        "image_id": 30001,
        "image_x": 0,
        "image_y": 58,
        "size": (58, 58),
        "pos": (409, 963),
        "dir": "down",
        "revers": 0,
        "visible": False,
        "scale": 186,
        "layer": 2,
    })
    actors.append({
        "name": "s_rd_alert",
        "event_id": 200016,
        "image_id": 30001,
        "image_x": 0,
        "image_y": 58,
        "size": (58, 58),
        "pos": (581, 992),
        "dir": "down",
        "revers": 0,
        "visible": False,
        "scale": 186,
        "layer": 2,
    })

    steps: list[dict[str, Any]] = [
        # 7.6s opening silence (13.82..21.4s): Shatal walks south down corridor while camera pans down
        {"wait": 45},
        {
            "parallel": [
                {"move": "shatal", "to_pos": (494, 934), "speed": 15},
                {"camera": {"to_pos": (552, 1130), "speed": 15}},
            ]
        },
        {"wait": 30},
        # 9 Aldore Soldiers rush in from all 4 sides, BGM 400304 starts, exclamation (!) over Shatal!
        {"bgm": "la304_dungeon_tower1.acb", "fade": 0},
        {
            "parallel": [
                *[{"show": name} for name, *_ in soldiers_cfg],
                *[{"move": name, "to_pos": ring_pos, "speed": 42 if name == "s_bot" else 28} for name, _, _, ring_pos, _, _ in soldiers_cfg],
                {"wait": 16},
                {"emote": "shatal", "kind": "exclamation", "frames": 80, "offset_x": 0, "offset_y": -10},
            ]
        },
        {"wait": 12},
        {"letterbox": True},
        {"wait": 10},
        # Shatal looks around in confusion (left -> right -> up -> down) during #1 (jp_3 t=25.5 up, 26.3 down)
        {
            "parallel": [
                _say(dmap, 1),
                {"dir": "shatal", "facing": "left"},
                {"wait": 16},
                {"dir": "shatal", "facing": "right"},
                {"wait": 16},
                {"dir": "shatal", "facing": "up"},
                {"wait": 50},
                {"dir": "shatal", "facing": "down"},
            ]
        },
        {"wait": 18},
        {"dir": "shatal", "facing": "up", "sync": True},
        _say(dmap, 2),
        {"wait": 18},
        {"dir": "shatal", "facing": "down", "sync": True},
        _say(dmap, 3),
        {"wait": 18},
        _say(dmap, 4),
        {"wait": 18},
        _say(dmap, 5),
        {"wait": 16},
        # All 9 soldiers step inward 29px during #6
        {
            "parallel": [
                _say(dmap, 6),
                *[{"move": name, "to_pos": close_pos, "speed": 12} for name, _, _, _, close_pos, _ in soldiers_cfg],
            ]
        },
        {"wait": 16},
        _say(dmap, 7),
        {"wait": 10},
        # Shatal dashes south (934 -> 1252), knocks bottom soldier sideways to (436, 1108) collapsed,
        # lands briefly in crouch pose, then stands facing down; camera pans down to (552, 1303)
        {"se": 3},
        {
            "parallel": [
                {"camera": {"to_pos": (552, 1303), "speed": 30}},
                {"move": "shatal", "to_pos": (494, 1252), "speed": 50},
                {"wait": 8},
                {"swap_pose": ("s_bot", "s_bot_collapsed")},
                *[{"dir": name, "facing": "down"} for name, *_ in soldiers_cfg if name != "s_bot"],
            ]
        },
        {"swap_pose": ("shatal", "shatal_crouch")},
        {"wait": 10},
        {"swap_pose": ("shatal_crouch", "shatal")},
        {"dir": "shatal", "facing": "down", "sync": True},
        {"wait": 45},
        # Shatal turns UP toward soldiers right before #8 ("待ってって言ってるだろ！？", jp_3 t=55.2..56.5s)
        {"dir": "shatal", "facing": "up", "sync": True},
        {"wait": 6},
        _say(dmap, 8),
        {"wait": 12},
        # Pan up to (552, 1130) as knocked soldier gets up to kneeling pose & s_ld/s_rd draw weapons in parallel (jp_3 57.1..58.8s)
        {
            "parallel": [
                {"camera": {"to_pos": (552, 1130), "speed": 55}},
                {"swap_pose": ("s_bot_collapsed", "s_bot_kneel")},
                {"swap_pose": ("s_ld", "s_ld_alert")},
                {"swap_pose": ("s_rd", "s_rd_alert")},
            ]
        },
        {"wait": 90},
        # Authentic JP pan south (1130 -> 1422, +292 world px, jp_3 58.9..59.7s) framing Shatal & kneeling soldier
        {"camera": {"to_pos": (552, 1422), "speed": 60}},
        {"wait": 10},
        _say(dmap, 9),
        {"wait": 16},
        # Bottom soldier rises from kneel (58,0) to injured standing pose (0,58) for #10 (jp_3 t=64.0s)
        {"swap_pose": ("s_bot_kneel", "s_bot_stand")},
        _say(dmap, 10),
        {"wait": 12},
        # Authentic JP fade-free continuous southward chase pan (1422 -> 1772, +350 world px, jp_3 67.8..69.8s):
        # Shatal turns south and sprints straight down the lower corridor offscreen (y=2400 -> dy=+628 > 600)
        # while the remaining 6 soldiers naturally scroll off the top of the screen (y<=1108 < 1204)
        # and the 3 chasing soldiers (s_tl, s_tr, s_lu) stage offscreen above y=1140 after cam settles at 1772.
        {
            "parallel": [
                _say(dmap, 11),
                {"dir": "shatal", "facing": "down"},
                {"move": "shatal", "to_pos": (494, 2400), "speed": 60},
                {"wait": 12},
                {"camera": {"to_pos": (552, 1772), "speed": 60}},
                {"wait": 45},
                {"move": "s_tl", "to_pos": (454, 1140), "speed": 60},
                {"move": "s_tr", "to_pos": (552, 1140), "speed": 60},
                {"move": "s_lu", "to_pos": (524, 1140), "speed": 60},
            ]
        },
        {"hide": "shatal", "sync": True},
        # 3 chasing soldiers sprint staggered through the lower corridor & T-junction offscreen (jp_3 70.0..73.0s)
        {
            "parallel": [
                {"move": "s_tl", "to_pos": (454, 2400), "speed": 55},
                {"wait": 12},
                {"move": "s_tr", "to_pos": (552, 2400), "speed": 55},
                {"wait": 16},
                {"move": "s_lu", "to_pos": (524, 2400), "speed": 55},
            ]
        },
        {"hide": "s_tl", "sync": False},
        {"hide": "s_tr", "sync": False},
        {"hide": "s_lu", "sync": True},
        {"wait": 45},
        {"letterbox": False},
        {"wait": 20},
        {"bgm_fadeout": 60},
    ]

    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_297961_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 793)},  # CV-calibrated opening camera (552.0, 793.8)
        "bgm": None,  # 7.6s opening silence before 400304 starts at 21.4s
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
        "actors": actors,
        "steps": steps,
    }


# ---------------------------------------------------------------------------
# Scene 397960502 — 절체절명 (29796100 submap 5 + submap 3 flashback via move_map)
# ---------------------------------------------------------------------------

def build_scene_397960502_doc(
    scene_json: dict[str, Any],
    shatal_sp_png: bytes,
) -> dict[str, Any]:
    """Build multi-submap event_bin doc for 397960502:
      - submap 5 ev 200001 (switch 19100019 == 0): Part 1 (patrol, study hide, bump Hyoh, recoil) -> white flash -> move_map(3)
      - submap 3 ev 200000 (switch 19100019 == 0): Stage 4 hideout flashback (memories_shadow/anime) -> white flash -> set_switch=1 -> move_map(5)
      - submap 5 ev 200000 (switch 19100019 == 1): Part 2 (dogeza, Hyoh exit + 90f BGM fadeout + 18.1s silence, question emote, kneel, reset switch, end_scene)
    """
    dmap = _dialogue_by_index(scene_json)
    tellers = _scene_tellers(scene_json)
    extra_res = [{"id": 30001, "name": "npc100015301.png"}]

    # Shared actors on submap 5 (event_ids 200002..200010 so 200000/200001 are the two directors)
    map5_actors: list[dict[str, Any]] = [
        {
            "name": "shatal",
            "event_id": 200002,
            "npc_id": 100015300,
            "pos": (757, 1096),  # CV: (757.3, 1096.1) hiding between bookshelves
            "size": (58, 58),
            "dir": "down",
            "visible": True,
            "scale": 186,
        },
        {
            "name": "shatal_recoil",
            "event_id": 200003,
            "image_id": 30001,
            "image_x": 116,
            "image_y": 0,
            "size": (58, 58),
            "pos": (1041, 1211),  # CV-aligned recoil pos facing right toward Hyoh (revers=1)
            "dir": "down",
            "revers": 1,
            "visible": False,
            "scale": 186,
            "layer": 2,
        },
        {
            "name": "shatal_dogeza",
            "event_id": 200004,
            "image_id": 30001,
            "image_x": 0,
            "image_y": 0,
            "size": (58, 58),
            "pos": (1077, 1211),  # CV: (1001.4, 1211.0), revers=1 facing right
            "dir": "down",
            "revers": 1,
            "visible": False,
            "scale": 186,
            "layer": 2,
        },
        {
            "name": "shatal_kneel",
            "event_id": 200005,
            "image_id": 30001,
            "image_x": 58,
            "image_y": 0,
            "size": (58, 58),
            "pos": (1107, 1211),  # CV: (1030.5, 1210.9), revers=1 facing right
            "dir": "down",
            "revers": 1,
            "visible": False,
            "scale": 186,
            "layer": 2,
        },
        {
            "name": "hyoh",
            "event_id": 200006,
            "npc_id": 100006800,
            "pos": (1164, 1211),  # CV: (1088.4, 1210.6) already standing in doorway (offscreen right at cam_x=730)
            "size": (58, 58),
            "dir": "left",
            "visible": True,
            "scale": 186,
        },
        # 4 patrolling Aldore Soldiers in upper corridor (299.5..303.0s)
        {"name": "patrol_1", "event_id": 200007, "npc_id": 200100400, "pos": (460, 460), "size": (58, 58), "dir": "right", "visible": True, "scale": 186},
        {"name": "patrol_2", "event_id": 200008, "npc_id": 200100400, "pos": (390, 518), "size": (58, 58), "dir": "right", "visible": True, "scale": 186},
        {"name": "patrol_3", "event_id": 200009, "npc_id": 200100400, "pos": (320, 460), "size": (58, 58), "dir": "right", "visible": True, "scale": 186},
        {"name": "patrol_4", "event_id": 200010, "npc_id": 200100400, "pos": (250, 518), "size": (58, 58), "dir": "right", "visible": True, "scale": 186},
    ]

    # --- Part 1 (submap 5, switch 19100019 == 0) ---
    part1_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297961_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (554, 800)},  # CV: (553.8, 799.9) upper patrol corridor
        "bgm": "la317_dungeon_ruins1.acb",  # 400317 (JP corr 0.8987)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": map5_actors,
        "steps": [
            # Patrolling soldiers run right along upper corridor then turn north up hallway (299.2..302.5s)
            {
                "parallel": [
                    {"camera": {"to_pos": (815, 800), "speed": 20}},
                    {"move": "patrol_1", "to_pos": (786, 460), "speed": 30},
                    {"move": "patrol_2", "to_pos": (728, 518), "speed": 30},
                    {"move": "patrol_3", "to_pos": (786, 460), "speed": 28},
                    {"move": "patrol_4", "to_pos": (728, 518), "speed": 28},
                ]
            },
            {
                "parallel": [
                    {"move": "patrol_1", "to_pos": (786, 200), "speed": 30},
                    {"move": "patrol_2", "to_pos": (728, 200), "speed": 30},
                    {"move": "patrol_3", "to_pos": (786, 200), "speed": 30},
                    {"move": "patrol_4", "to_pos": (728, 200), "speed": 30},
                ]
            },
            {"hide": "patrol_1", "sync": False},
            {"hide": "patrol_2", "sync": False},
            {"hide": "patrol_3", "sync": False},
            {"hide": "patrol_4", "sync": True},
            {"wait": 16},
            # Camera pans down across black wall into study room (730, 800 -> 730, 1320;
            # JP pre-pan framing keeps Hyoh at x=1088 completely offscreen right: dx=+358 > 349)
            {"camera": {"to_pos": (815, 1320), "speed": 48}},
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            # Shatal walks out from between bookshelves to (757, 1211) during #1
            {
                "parallel": [
                    _say(dmap, 1),
                    {"move": "shatal", "to_pos": (757, 1211), "speed": 12},
                ]
            },
            {"wait": 18},
            _say(dmap, 2),
            {"wait": 18},
            _say(dmap, 3),
            {"wait": 18},
            # BGM 400317 fades out over 90f (320.7..322.2s) -> 9.4s silence;
            # Shatal walks east toward doorway while camera pans right (730 -> 1030, ~290px JP pan), smoothly revealing Hyoh!
            {
                "parallel": [
                    _say(dmap, 4),
                    {"bgm_fadeout": 90},
                    {"move": "shatal", "to_pos": (1120, 1211), "speed": 15},
                    {"wait": 24},
                    {"camera": {"to_pos": (1105, 1319), "speed": 18}},
                ]
            },
            {"se": 3},
            {"wait": 24},
            _say(dmap, 5),
            {"wait": 18},
            # Shatal leaps back left to (1041, 1211) into recoil_shrug facing right (revers=1), BGM 400304 starts!
            {"bgm": "la304_dungeon_tower1.acb", "fade": 0},
            {
                "parallel": [
                    {"move": "shatal", "to_pos": (1041, 1211), "speed": 45, "face_dir": False},
                    {"wait": 8},
                    {"swap_pose": ("shatal", "shatal_recoil")},
                    _say(dmap, 6),
                ]
            },
            {"wait": 18},
            # White flash into Stage 4 hideout flashback (jp_3 t=337.32..338.92s)
            {"letterbox": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 40},
            {"system_se": 105},
            {"wait": 15},
            {"raw_cmd": {"op": "move_map", "map_id": 3, "x": 23, "y": 13, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # --- Flashback (submap 3 right sub-zone, switch 19100019 == 0) ---
    fb_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297961_CPK,
        "start_tile": (23, 13),
        "start_dir": "down",
        "camera": {"pos": (1382, 800)},  # CV-verified flashback camera (1382.3, 799.8, NCC 0.898)
        "bgm": None,  # Keep 400304 playing continuously through flashback
        "fade_in": False,  # We emit memories_shadow SSBP first, then white fade-in
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "actors": [
            {"name": "hyoh_fb", "event_id": 200001, "npc_id": 100006800, "pos": (1267, 720), "size": (58, 58), "dir": "right", "visible": True, "scale": 186},
            {"name": "domino_fb", "event_id": 200002, "npc_id": 100015400, "pos": (1470, 691), "size": (58, 58), "dir": "left", "visible": True, "scale": 186},
            {"name": "shatal_fb", "event_id": 200003, "npc_id": 100015300, "pos": (1441, 778), "size": (58, 58), "dir": "left", "visible": True, "scale": 186},
        ],
        "steps": [
            # Native FFBE white vignette flashback border (verified in 550210208.cpk)
            {
                "raw_cmd": {
                    "op": "play_ssbp",
                    "effect_id": 1222,
                    "ssbp_file": "map_effect.ssbp",
                    "project": "map_effect",
                    "anim": "memories_shadow/anime",
                    "x": 320,
                    "y": 568,
                    "layer": 7,
                    "loop": 1,
                    "flag": 2,
                }
            },
            {"sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 40},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, 7),
            {"wait": 24},
            # White flash back out of flashback (346.72..348.32s)
            {"letterbox": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 60},
            {"system_se": 105},
            {"wait": 45},
            {"raw_cmd": {"op": "set_switch", "switch_id": FLASHBACK_SWITCH_ID, "enable": 1}},
            {"sync": True},
            {"raw_cmd": {"op": "stop_ssbp", "effect_id": 1222}},
            {"raw_cmd": {"op": "move_map", "map_id": 5, "x": 17, "y": 22, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # --- Part 2 (submap 5, switch 19100019 == 1) ---
    # Override initial visibility for return from flashback: shatal_recoil & hyoh visible, others hidden
    part2_actors = []
    for a in map5_actors:
        a2 = dict(a)
        a2["visible"] = a["name"] in ("shatal_recoil", "hyoh")
        part2_actors.append(a2)

    part2_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297961_CPK,
        "start_tile": (17, 22),
        "start_dir": "down",
        "camera": {"pos": (1105, 1319)},  # Gate2-calibrated return/climax camera (matches JP t=350..394s)
        "bgm": None,  # 400304 still playing
        "fade_in": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": part2_actors,
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, 8),
            {"wait": 18},
            _say(dmap, 9),
            {"wait": 14},
            # Shatal drops into prostrate dogeza at (1077, 1211) during #10
            {"swap_pose": ("shatal_recoil", "shatal_dogeza")},
            _say(dmap, 10),
            {"wait": 18},
            _say(dmap, 11),
            {"wait": 18},
            _say(dmap, 12),
            {"wait": 18},
            _say(dmap, 13),
            {"wait": 18},
            # Hyoh turns south and walks out of room; BGM 400304 fades out over 90f (374.9..376.4s).
            # Camera stays fixed at (1030, 1319) [CV: (1029.4, 1317.8) through t=394.5s].
            {"dir": "hyoh", "facing": "down", "sync": True},
            {"wait": 12},
            {
                "parallel": [
                    {"bgm_fadeout": 90},
                    {"move": "hyoh", "to_pos": (1164, 1930), "speed": 24},
                ]
            },
            {"hide": "hyoh", "sync": True},
            # JP 381.6..388.2: both silent lines precede the question bubble.
            # Shatal remains face down until he realizes Hyoh has left.
            {"wait": 60},
            _say(dmap, 14, wait_tail=70),
            {"wait": 48},
            _say(dmap, 15, wait_tail=60),
            {"wait": 56},
            {"emote": "shatal_dogeza", "kind": "question", "frames": 80, "offset_x": 0, "offset_y": 35},
            {"wait": 24},
            {"swap_pose": ("shatal_dogeza", "shatal_kneel")},
            {"wait": 60},
            _say(dmap, 16),
            {"wait": 30},
            {"letterbox": False},
            {"wait": 45},
            # Cleanly reset flashback switch before end_scene so replays work
            {"raw_cmd": {"op": "set_switch", "switch_id": FLASHBACK_SWITCH_ID, "enable": 0}},
        ],
    }

    _, txt1, tel_bytes, doc1 = ebc.compile_scene_spec(part1_spec)
    _, txt_fb, _, doc_fb = ebc.compile_scene_spec(fb_spec)
    _, txt2, _, doc2 = ebc.compile_scene_spec(part2_spec)

    # Strip trailing end_scene from Part 1 and Flashback (they transition via move_map)
    m5_p1 = next(m for m in doc1["maps"] if m["map_id"] == 5)
    dir_p1 = m5_p1["events"][0]
    dir_p1["event_id"] = 200001
    dir_p1["pages"][0]["switches"] = [{"switch_id": FLASHBACK_SWITCH_ID, "enable": 0}]
    dir_p1["pages"][0]["script"] = [c for c in dir_p1["pages"][0]["script"] if c["op"] != "end_scene"]

    m3_fb = next(m for m in doc_fb["maps"] if m["map_id"] == 3)
    dir_fb = m3_fb["events"][0]
    dir_fb["event_id"] = 200000
    dir_fb["pages"][0]["switches"] = [{"switch_id": FLASHBACK_SWITCH_ID, "enable": 0}]
    dir_fb["pages"][0]["script"] = [c for c in dir_fb["pages"][0]["script"] if c["op"] != "end_scene"]

    m5_p2 = next(m for m in doc2["maps"] if m["map_id"] == 5)
    dir_p2 = m5_p2["events"][0]
    dir_p2["event_id"] = 200000
    dir_p2["pages"][0]["switches"] = [{"switch_id": FLASHBACK_SWITCH_ID, "enable": 1}]

    # Merge into unified multi-submap doc
    merged_maps = []
    for m in doc1["maps"]:
        if m["map_id"] == 5:
            # Director Part 2 (200000), Director Part 1 (200001), followed by shared map5 actor events
            merged_maps.append({
                "map_id": 5,
                "width": m["width"],
                "height": m["height"],
                "events": [dir_p2, dir_p1] + m5_p1["events"][1:],
            })
        elif m["map_id"] == 3:
            merged_maps.append({
                "map_id": 3,
                "width": m["width"],
                "height": m["height"],
                "events": m3_fb["events"],
            })
        else:
            merged_maps.append(m)

    # Merge event_text rows in order (1..6, 7, 8..16)
    all_text_lines = (
        [ln for ln in txt1.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt_fb.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt2.decode("utf-8").split("\r\n") if ln]
    )
    merged_text_bytes = ("\r\n".join(all_text_lines) + "\r\n").encode("utf-8")

    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": 5,
        "start_x": 9,
        "start_y": 13,
        "start_dir": ebc.DIR_DOWN,
        "extra_resources": extra_res,
        "maps": merged_maps,
        "event_text": merged_text_bytes,
        "event_teller": tel_bytes,
        "extra_files": {"npc100015301.png": shatal_sp_png},
    }


def verify_cpk_roundtrip(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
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

    total_events = 0
    total_cmds = 0
    has_end_scene = False
    for mid in active_map_ids:
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
        total_events += len(tm["events"])
        for ev in tm["events"]:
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
            script = pg["script"]
            if script:
                total_cmds += len(script)
                if script[-1]["op"] == "end_scene":
                    has_end_scene = True
                for c in script:
                    if c["op"] == "bgm_fadeout" and c.get("fade_frames", 0) < 60:
                        raise RuntimeError(f"{cpk_path.name}: bgm_fadeout < 60f: {c}")

    if not has_end_scene:
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    return {
        "cpk": str(cpk_path),
        "size": cpk_path.stat().st_size,
        "files": sorted(files),
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    data = json.loads(DIALOGUES_JSON.read_text(encoding="utf-8"))
    scenes_by_id = {int(s["scene_id"]): s for s in data["scenes"]}

    soldier_sp_png = extract_file_from_cpk(POSE_SOURCE_CPK, "npc200100401.png")
    shatal_sp_png = extract_file_from_cpk(POSE_SOURCE_CPK, "npc100015301.png")
    domino_sp_png = extract_file_from_cpk(POSE_SOURCE_CPK, "npc100015401.png")

    sub_297961 = ebc.load_submaps_from_map_cpk(MAP_297961_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs = [
        (
            "397960401",
            build_scene_397960401_spec(scenes_by_id[397960401]),
            TEMPLATE_3FILE,
            [],
            sub_297961,
            [3],
        ),
        (
            "397960402",
            build_scene_397960402_spec(scenes_by_id[397960402], shatal_sp_png, domino_sp_png),
            TEMPLATE_5FILE,
            ["npc100015301.png", "npc100015401.png"],
            sub_297961,
            [3],
        ),
        (
            "397960501",
            build_scene_397960501_spec(scenes_by_id[397960501], soldier_sp_png, shatal_sp_png),
            TEMPLATE_5FILE,
            ["npc200100401.png", "npc100015301.png"],
            sub_297961,
            [4],
        ),
        (
            "397960502",
            build_scene_397960502_doc(scenes_by_id[397960502], shatal_sp_png),
            TEMPLATE_4FILE,
            ["npc100015301.png"],
            sub_297961,
            [5, 3],
        ),
    ]

    total_rows = 0
    for stem, spec, tpl, pngs, exp_submaps, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, exp_submaps, active_mids)
        total_rows += rep["text_rows"]
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    expected_total = sum(len(s["dialogue"]) for s in data["scenes"])
    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 4 STAGE 4-5 CPKs VERIFIED ({total_rows}/{expected_total} dialogues).")


if __name__ == "__main__":
    main()
