#!/usr/bin/env python3
"""Compile all 6 surviving-standard-map scenes of Story Event 770 (陰謀の戴冠式 / 음모의 대관식).

Reads:
  - translations/story-reconstruct/770_s1_s2_dialogues.json
  - translations/story-reconstruct/770_s5_s6_dialogues.json
  - translations/story-reconstruct/770_s7_s8_dialogues.json
  - Genuine JP surviving standard map CPKs in D:/Downloads/ffbejpdata/ffbejpdata/:
      - 142010300.cpk (Map 242103, submap 0: 397700103, 397700604, 397700701, 397700703, 397700704)
      - 142020200.cpk (Map 242202, submap 39: 397700201 — Zoldaad Castle twin-pillar entrance hall)
  - Genuine JP special pose sheets (cropped to clean 58x58 cells, prefixed c770std_ for CCTextureCache safety):
      - 555070501.cpk -> npc100003211.png (col=1, row=1 -> c770std_shera.png: Shera collapsed)
      - 551110101.cpk -> npc100003301.png (col=2, row=1 -> c770std_emil.png: Emilia/Shine knife stance)
      - 142010205.cpk -> npc200100141.png (col=1, row=0 -> c770std_sold.png: Zoldaad soldier kneeling)
  - Clean CPK templates (Sorted=1, CpkMode=2, Align=8):
      - 737060701.cpk (3-file), 111010101.cpk (4-file), 122010204.cpk (5-file), 111020220.cpk (6-file)
  - JP part 2 for the black opening of 397700604 and Riley's pouch in 397700703.

Outputs (under build/out/story_reconstruct/770/):
  - 397700103.cpk (mission 7700107: 교활한 귀족들)
  - 397700201.cpk (mission 7700201: 호위 대장 — uses map_id=242202 / 142020200.cpk sm39)
  - 397700604.cpk (mission 7700608 2/2: 음모의 대관식·전야)
  - 397700701.cpk (mission 7700701 1/3: 황제로서)
  - 397700703.cpk (mission 7700701 3/3: 황제로서)
  - 397700704.cpk (mission 7700707: 음모의 끝)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_770_stdmap_cpks.py
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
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
import qa_story_gate1 as gate1  # noqa: E402
from story_backgrounds import scene_links  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "770"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 3 event files + 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 event files + 3 PNG slots

# Surviving standard JP base map CPKs
MAP_242103_CPK = JP_PACK / "142010300.cpk"  # submap 0 (33x43): 103, 604, 701, 703, 704
MAP_242202_CPK = JP_PACK / "142020200.cpk"  # submap 39 (27x50): 201

# Unique CCTextureCache-safe custom pose PNGs (<= 16 chars, prefix c770std_)
SHERA_DOWN_FILENAME = "c770std_shera.png"
EMILIA_KNIFE_FILENAME = "c770std_emil.png"
SOLDIER_KNEEL_FILENAME = "c770std_sold.png"
RILEY_HOLD_FILENAME = "c770std_hold.png"
MONOLOGUE_FILENAME = "c770std_dark.png"

JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")


# ---------------------------------------------------------------------------
# Asset extractors & dialogue helpers
# ---------------------------------------------------------------------------

def extract_file_from_cpk(cpk_path: Path, filename: str) -> bytes:
    raw = cpk_path.read_bytes()
    pack = cpk.Cpk.load_bytes(raw, encoding="cp932")
    hdr, _, _ = cpk_inplace._table(raw, 0)
    toc, _, _ = cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    target = filename.lower()
    for r in range(toc.row_count):
        fn = toc.string_raw(r, "FileName").decode("cp932", "replace")
        if fn.lower() == target:
            data = pack.file_bytes(r)
            try:
                Image.open(io.BytesIO(data)).verify()
                return data
            except Exception:
                return extract_cpk_files(cpk_path, {fn})[fn]
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def crop_58x58_cell(png_bytes: bytes, col: int, row: int) -> bytes:
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    x0, y0 = col * 58, row * 58
    cell = im.crop((x0, y0, x0 + 58, y0 + 58))
    buf = io.BytesIO()
    cell.save(buf, format="PNG")
    return buf.getvalue()


def build_special_pose_assets() -> dict[str, bytes]:
    shera_sheet = extract_file_from_cpk(JP_PACK / "555070501.cpk", "npc100003211.png")
    emilia_sheet = extract_file_from_cpk(JP_PACK / "551110101.cpk", "npc100003301.png")
    soldier_sheet = extract_file_from_cpk(JP_PACK / "142010205.cpk", "npc200100141.png")
    return {
        SHERA_DOWN_FILENAME: crop_58x58_cell(shera_sheet, col=1, row=1),
        EMILIA_KNIFE_FILENAME: crop_58x58_cell(emilia_sheet, col=2, row=1),
        SOLDIER_KNEEL_FILENAME: crop_58x58_cell(soldier_sheet, col=1, row=0),
    }


def _riley_pouch_pose() -> bytes:
    """Keep the backpack and stance from npc1, replacing only the raised hand and pouch."""
    sheet = extract_file_from_cpk(JP_PACK / "npc1.cpk", "npc100011400.png")
    pose = Image.open(io.BytesIO(sheet)).convert("RGBA").crop((0, 174, 58, 232))
    path = OUT_DIR / "videos" / "jp_part2_LOZtTA6Dltk.mp4"
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])

    def sample(seconds: tuple[float, ...]) -> np.ndarray:
        samples = []
        for second in seconds:
            cap.set(cv2.CAP_PROP_POS_MSEC, second * 1000)
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"Missing Riley frame in {path} at {second}s")
            view = cv2.resize(frame[:, 432:848], (406, 720), interpolation=cv2.INTER_AREA)
            # Registered against the right-facing, stationary 58x58 NPC cell.
            samples.append(view[308:378, 55:125])
        median = np.median(samples, axis=0).astype(np.uint8)
        return cv2.resize(median, (58, 58), interpolation=cv2.INTER_AREA)

    try:
        lowered = sample((992.5, 999.56, 1000.5))
        raised = sample((994.15, 995.35, 996.2, 997.3, 998.03))
    finally:
        cap.release()
    mask = np.zeros((58, 58), dtype=np.uint8)
    diff = cv2.absdiff(raised, lowered).max(axis=2)
    mask[12:32, 32:49] = (diff[12:32, 32:49] > 12) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    if not 140 <= cv2.countNonZero(mask) <= 260:
        raise ValueError("Expected the extended arm and pouch at 994–998 s")
    pose.paste(Image.fromarray(cv2.cvtColor(raised, cv2.COLOR_BGR2RGB)), mask=Image.fromarray(mask))
    out = io.BytesIO()
    pose.save(out, format="PNG")
    return out.getvalue()


def _monologue_frame() -> bytes:
    """Use the uninterrupted dark field after line 5, before the 649 s reveal."""
    path = OUT_DIR / "videos" / "jp_part2_LOZtTA6Dltk.mp4"
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        cap.set(cv2.CAP_PROP_POS_MSEC, 646000)
        ok, frame = cap.read()
    finally:
        cap.release()
    if not ok:
        raise ValueError(f"Cannot read the monologue in {path}")
    crop = frame[10:710, 440:840]
    if crop.shape != (700, 400, 3) or crop.max() > 4:
        raise ValueError("Expected the dark JP field before the palace reveal")
    out = io.BytesIO()
    Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGBA)).save(out, format="PNG")
    return out.getvalue()


def load_all_770_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(DIALOGUES_DIR.glob("770_s*_dialogues.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        scenes = d.get("scenes", {})
        it = scenes.items() if isinstance(scenes, dict) else [(str(s["scene_id"]), s) for s in scenes]
        for sid, s in it:
            out[str(sid)] = s
    return out


def _dialogue_map(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _scene_tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    tellers: dict[int, str] = {}
    for tid_str, info in (scene_json.get("event_teller") or {}).items():
        ko = str(info["ko"]) if isinstance(info, dict) else str(info)
        tellers[int(tid_str)] = ko
    return tellers


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    """Embed verified Korean ko_event_text verbatim."""
    row = dmap[row_id]
    return {
        "say": str(row["ko_event_text"]),
        "text_id": int(row_id),
    }


def _npc(
    name: str,
    event_id: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str = "down",
    visible: bool = True,
    layer: int = 2,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": event_id,
        "npc_id": npc_id,
        "pos": pos,
        "size": (58, 58),
        "dir": facing,
        "visible": visible,
        "scale": 186,
        "layer": layer,
    }


def _pose_obj(
    name: str,
    event_id: int,
    image_id: int,
    pos: tuple[int, int],
    visible: bool = True,
    layer: int = 2,
    revers: int = 0,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": event_id,
        "image_id": image_id,
        "image_x": 0,
        "image_y": 0,
        "size": (58, 58),
        "pos": pos,
        "dir": "down",  # EVENT_TYPE_OBJECT MUST stay dir=0 (Gate 1 rule)
        "visible": visible,
        "scale": 186,
        "layer": layer,
        "revers": int(revers),
    }


# ---------------------------------------------------------------------------
# 1. Scene 397700103 — 교활한 귀족들 [142010300.cpk sm0, 33x43]
# ---------------------------------------------------------------------------

def build_scene_397700103_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_242103_CPK,
        "start_tile": (16, 23),
        "start_dir": "down",
        "camera": {"pos": (957, 1355)},  # refined from Run 1 (+10.5 video px -> -16 world y)
        "bgm": "la108_event_army.acb",  # 400108 (JP corr 0.989)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "tellers": _scene_tellers(scene_json),
        "actors": [
            _npc("madahl", 200001, 100011600, (839, 1104), "right"),
            _npc("shera", 200002, 100003200, (958, 1105), "left"),
            _npc("crafty", 200003, 200106600, (898, 1217), "up"),
            _npc("sly", 200004, 200106610, (1012, 1217), "up"),
        ],
        "steps": [
            {"wait": 12},
            _say(dmap, "210001"),  # Madahl: 시엘라 님...
            {"wait": 18},
            _say(dmap, "210002"),  # Crafty: 하하하...
            {"wait": 24},
            # d3..d4 (191.1s): Shera turns down right as d3 opens
            {
                "parallel": [
                    {"dir": "shera", "facing": "down"},
                    _say(dmap, "210003"),
                ]
            },
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),  # Madahl
            {"wait": 24},
            # d6 (207.4s): Crafty turns down dismissively ("흥…….") right as d6 opens
            {
                "parallel": [
                    {"dir": "crafty", "facing": "down"},
                    _say(dmap, "210006"),
                ]
            },
            {"wait": 30},
            # Gap d6->d7 (210.5..211.0s): Madahl steps 1 tile left (839->783) onto stone floor & keeps facing LEFT during d7..d9
            {"move": "madahl", "to_pos": (783, 1104), "speed": 20},
            {"dir": "crafty", "facing": "up"},
            {"dir": "shera", "facing": "left", "sync": True},
            {"wait": 4},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 16},
            # d10 (228.8s): Madahl turns right toward Shera
            {
                "parallel": [
                    {"dir": "madahl", "facing": "right"},
                    _say(dmap, "210010"),
                ]
            },
            {"wait": 16},
            _say(dmap, "210011"),
            {"wait": 18},
            _say(dmap, "210012"),
            {"wait": 18},
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 14},
            # Gap d14->d15 (256.3..257.3s): Madahl steps 1 tile back right (783->839), keeps facing right
            {"move": "madahl", "to_pos": (839, 1104), "speed": 20},
            {"dir": "madahl", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dmap, "210015"),
            {"wait": 16},
            _say(dmap, "210016"),
            {"wait": 16},
            _say(dmap, "210017"),
            {"wait": 20},
            # 30fps emote window (271.34..273.24s): Shera silence (...)
            {"emote": "shera", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            _say(dmap, "210018"),
            {"wait": 18},
            _say(dmap, "210019"),
            {"wait": 24},
            # d20 (285.6s): Madahl & Shera turn down right as d20 opens
            {
                "parallel": [
                    {"dir": "madahl", "facing": "down"},
                    {"dir": "shera", "facing": "down"},
                    _say(dmap, "210020"),
                ]
            },
            {"wait": 16},
            _say(dmap, "210021"),
            {"wait": 16},
            _say(dmap, "210022"),
            {"wait": 18},
            # Gap d22->d23 (302..305.5s): both aristocrats walk south offscreen (dy=+525 >= 470)
            {
                "parallel": [
                    {"move": "crafty", "to_pos": (898, 1880), "speed": 22},
                    {"move": "sly", "to_pos": (1012, 1880), "speed": 22},
                ]
            },
            {"hide": "crafty"},
            {"hide": "sly", "sync": True},
            {"wait": 20},
            # d23: Madahl turns right & Shera turns left for farewell
            {
                "parallel": [
                    {"dir": "madahl", "facing": "right"},
                    {"dir": "shera", "facing": "left"},
                    _say(dmap, "210023"),
                ]
            },
            {"wait": 18},
            # Gap d23->d24 (310.5..315s): Madahl walks south offscreen; Shera turns down after wait=75
            {
                "parallel": [
                    {"move": "madahl", "to_pos": (839, 1880), "speed": 18},
                    {"wait": 75},
                    {"dir": "shera", "facing": "down"},
                ]
            },
            {"hide": "madahl", "sync": True},
            {"wait": 20},
            _say(dmap, "210024"),
            {"wait": 16},
            _say(dmap, "210025"),
            {"wait": 20},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 397700201 — 호위 대장 [142020200.cpk sm39, 27x50, map_id=242202]
# ---------------------------------------------------------------------------

def build_scene_397700201_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 39,
        "base_map_cpk": MAP_242202_CPK,
        "start_tile": (13, 32),
        "start_dir": "down",
        "camera": {"pos": (783, 1894)},  # pans south to (783, 2010) at t=361.49..362.39s
        "bgm": "la202_town_imperialcapital.acb",  # 400202 (JP corr 0.983)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": False,  # manual fade-out runs in parallel with exit walk
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "actors": [
            # Spawn well above top edge (cam_y=1894 -> top=1326; y=1200 + 108 = 1308 < 1326 -> 100% offscreen)
            _npc("shera", 200001, 100003200, (754, 1200), "down"),
            _npc("ozetta", 200002, 100011300, (696, 1200), "down"),
        ],
        "steps": [
            {"wait": 5},
            # 327.7..330.0s: Shera walks south into entrance hall
            {"move": "shera", "to_pos": (754, 1746), "speed": 30},
            {"wait": 4},
            {"letterbox": True},
            {"wait": 4},
            _say(dmap, "210001"),  # ???: 시엘라 님! 시엘라 님~!
            # 333.9..337.3s: Shera immediately turns up; Ozetta runs south from north
            {"wait": 4},
            {"dir": "shera", "facing": "up", "sync": True},
            {"wait": 24},
            {"move": "ozetta", "to_pos": (696, 1507), "speed": 30},
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 2},
            # Gap d6->d7 (360.8..362.5s): Ozetta walks south beside Shera; camera pans (783, 1894)->(783, 2010) starting ~361.5s
            {
                "parallel": [
                    {"move": "ozetta", "to_pos": (696, 1746), "speed": 28},
                    {"wait": 24},
                    {"camera": {"to_pos": (783, 2010), "speed": 24}},
                    {"wait": 34},
                    {"dir": "shera", "facing": "left"},
                ]
            },
            {"dir": "ozetta", "facing": "right", "sync": True},
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 24},
            # 30fps emote window (376.70..378.63s): Ozetta silence (...)
            {"emote": "ozetta", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 18},
            _say(dmap, "210011"),
            {"wait": 16},
            _say(dmap, "210012"),
            {"wait": 16},
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            # Gap d14->d15 (412.3..414.4s): Shera nods (up -> down -> left)
            {"wait": 2},
            {"dir": "shera", "facing": "up", "sync": True},
            {"wait": 10},
            {"dir": "shera", "facing": "down", "sync": True},
            {"wait": 12},
            {"dir": "shera", "facing": "left", "sync": True},
            {"wait": 40},
            _say(dmap, "210015"),
            {"wait": 16},
            _say(dmap, "210016"),
            {"wait": 18},
            # Gap d16->d17 (424..425.7s): Ozetta walks south 2 tiles and turns up, Shera turns down
            {"move": "ozetta", "to_pos": (696, 1862), "speed": 20},
            {"dir": "ozetta", "facing": "up"},
            {"dir": "shera", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210017"),
            {"wait": 10},
            {"letterbox": False},
            {"wait": 8},
            # Post-dialogue (430..433.5s): Ozetta walks south offscreen, Shera follows as screen fades out
            {
                "parallel": [
                    {"move": "ozetta", "to_pos": (696, 2600), "speed": 22},
                    {"wait": 42},
                    {"move": "shera", "to_pos": (754, 2600), "speed": 22},
                    {"wait": 130},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
                ]
            },
            {"hide": "ozetta"},
            {"hide": "shera", "sync": True},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 397700604 — 음모의 대관식·전야 [142010300.cpk sm0, 33x43]
# ---------------------------------------------------------------------------

def build_scene_397700604_spec(
    scene_json: dict[str, Any],
    shera_down_png: bytes,
    emilia_knife_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_242103_CPK,
        "start_tile": (16, 21),
        "start_dir": "down",
        "camera": {"pos": (954, 1254)},  # seg0 reveal cam; snaps to (957, 1428) during 2nd fade
        "bgm": "la104_event_wrongness.acb",  # 400104 (JP corr 0.935)
        "bgm_fade": 60,
        "fade_in": False,  # starts on genuine ~41s black screen with d1..d5 monologue
        "fade_out": False,  # seamless cut into 397700701 (bgm_change_only)
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": SHERA_DOWN_FILENAME},
            {"id": 30002, "name": EMILIA_KNIFE_FILENAME},
            {"id": 30003, "name": MONOLOGUE_FILENAME},
        ],
        "extra_files": {
            SHERA_DOWN_FILENAME: shera_down_png,
            EMILIA_KNIFE_FILENAME: emilia_knife_png,
            MONOLOGUE_FILENAME: _monologue_frame(),
        },
        "actors": [
            _pose_obj("shera_down", 200001, 30001, (792, 1192), visible=False),
            # Shera stands up facing left (689.5..693.0s), then turns down right before 701
            _npc("shera", 200002, 100003200, (789, 1195), "left", visible=False),
            _pose_obj("emilia_knife", 200003, 30002, (898, 1190), visible=False),
            # Madahl spawns offscreen right (x=1300 > 1277)
            _npc("madahl", 200004, 100011600, (1300, 1218), "left", visible=True),
            # A timed fade alone expires while the player is reading. This
            # non-colliding layer covers the camera until the fifth advance.
            dict(_pose_obj("monologue", 200005, 30003, (582, 603), visible=True, layer=3),
                 size=(400, 700)),
        ],
        "steps": [
            # Internal Fade #1 (608.12..649.00s): black screen monologue d1..d5
            {"fade": "out", "rgb": (0, 0, 0), "speed": 64, "layer": 3, "hold": 1},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 12},
            _say(dmap, "210001"),  # 자 시간이다.
            {"wait": 30},
            _say(dmap, "210002"),  # 크크큭…….
            {"wait": 24},
            _say(dmap, "210003"),  # 내일 대관식은...
            {"wait": 24},
            _say(dmap, "210004"),  # 그리고 민중이...
            {"wait": 24},
            _say(dmap, "210005"),  # 졸다드의 혈맥은...
            {"wait": 20},
            {"letterbox": False},
            # Exact 19.8s gap#5->6 frame budget (643.1..662.9s = 1188f):
            # 643.1..649.0 (354f) black hold -> 649.0..654.1 (306f) seg0 reveal -> 654.1..655.8 (102f) black cut -> 655.8..658.8 (180f) seg1 -> 658.8..662.9 (246f) Madahl walk
            {"wait": 320},
            # Seg 0 reveal (649.00..654.12s): full-screen silent reveal of collapsed Shera + knife Emilia (~5.1s)
            {"show": "shera_down", "sync": False},
            {"show": "emilia_knife", "sync": False},
            {"hide": "monologue", "sync": False},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"wait": 265},
            # Internal Fade #2 (654.12..655.75s): brief black cut -> snap cam to (957, 1428) + letterbox
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 20},
            {"camera": {"to_pos": (957, 1428), "speed": 0}},
            {"letterbox": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 15},
            {"wait": 165},
            # 658.8..662.5s: Madahl walks in from right edge to stand beside Emilia
            {"move": "madahl", "to_pos": (984, 1218), "speed": 14},
            {"wait": 18},
            _say(dmap, "210006"),  # 잘했다 샤인...
            {"wait": 18},
            # Gap d6->d7 (667.5..670.3s): Madahl walks down then left below Emilia, faces LEFT at collapsed Shera
            {"move": "madahl", "to_pos": (984, 1286), "speed": 18},
            {"move": "madahl", "to_pos": (869, 1286), "speed": 18},
            {"dir": "madahl", "facing": "left", "sync": True},
            {"wait": 14},
            _say(dmap, "210007"),  # 시엘라여 염려할 것 없다...
            # Gap d7->d8 (676.6s): Madahl turns down immediately, then walks south to (869, 1363) during d8
            {"wait": 8},
            {"dir": "madahl", "facing": "down", "sync": True},
            {"wait": 16},
            {
                "parallel": [
                    _say(dmap, "210008"),  # 우매한 백성에겐...
                    {"wait": 35},
                    {"move": "madahl", "to_pos": (869, 1363), "speed": 12},
                ]
            },
            {"dir": "madahl", "facing": "down", "sync": True},
            {"wait": 16},
            _say(dmap, "210009"),  # 후후 푸하하…… 하하하하하하하!
            {"wait": 55},
            # 689.5..694.0s: Shera stands up facing left, then turns down right before seamless cut into 397700701
            {"swap_pose": ("shera_down", "shera")},
            {"wait": 155},
            {"dir": "shera", "facing": "down", "sync": True},
            {"bgm_fadeout": 60},
            {"wait": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 397700701 — 황제로서 (1/3) [142010300.cpk sm0, 33x43]
# ---------------------------------------------------------------------------

def build_scene_397700701_spec(
    scene_json: dict[str, Any],
    emilia_knife_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_242103_CPK,
        "start_tile": (16, 24),
        "start_dir": "down",
        "camera": {"pos": (957, 1428)},
        "bgm": None,  # starts in silence (694.0..697.5s); BGM 400317 kicks in at Madahl's exclamation
        "fade_in": {"rgb": (0, 0, 0), "speed": 64, "layer": 3, "hold": 1},
        "fade_out": False,  # white fade-out into flashback 397700702
        "letterbox": True,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": EMILIA_KNIFE_FILENAME},
        ],
        "extra_files": {
            EMILIA_KNIFE_FILENAME: emilia_knife_png,
        },
        "actors": [
            _npc("shera", 200001, 100003200, (789, 1195), "down"),
            _pose_obj("emilia_knife", 200002, 30001, (898, 1190), visible=True),
            # Disguised Emilia uses red-ribbon maid sprite npc100003300 matching JP video 1:1
            _npc("emilia", 200003, 100003300, (905, 1189), "down", visible=False),
            _npc("madahl", 200004, 100011600, (869, 1363), "down"),
        ],
        "steps": [
            {"wait": 8},
            _say(dmap, "210001"),  # 시엘라: ……역시 그게 당신의 본성이었군요.
            {"wait": 12},
            # 30fps emote (697.75..699.02s) + SE (697.6s) + BGM 400317 start:
            # Madahl shows (!) WHILE STILL FACING DOWN, then spins UP at 699.6s!
            {"bgm": "la317_dungeon_ruins1.acb", "fade": 0},
            {"emote": "madahl", "kind": "exclamation", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 18},
            {"dir": "madahl", "facing": "up", "sync": True},
            {"wait": 16},
            _say(dmap, "210002"),  # 마다르: 뭐 뭐라고!? ...
            {"wait": 45},
            # 709.6s: Emilia lowers toy knife -> normal standing sprite facing down
            {"swap_pose": ("emilia_knife", "emilia")},
            {"wait": 24},
            _say(dmap, "210003"),  # 에밀리아: 미안해 아저씨.
            {"wait": 16},
            _say(dmap, "210004"),  # 에밀리아: 칼은 장난감이고 피도 가짜야...
            {"wait": 16},
            _say(dmap, "210005"),  # 마다르: 이 이럴 수가...
            {"wait": 24},
            # 30fps white fade-out (726.09..732.15s) into flashback 397700702
            {
                "parallel": [
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 40},
                ]
            },
        ],
    }


# ---------------------------------------------------------------------------
# 5. Scene 397700703 — 황제로서 (3/3) [142010300.cpk sm0, 33x43]
# ---------------------------------------------------------------------------

def build_scene_397700703_spec(scene_json: dict[str, Any], soldier_kneel_png: bytes) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_242103_CPK,
        "start_tile": (16, 24),
        "start_dir": "down",
        "camera": {"pos": (957, 1428)},  # pans south to (957, 1574) at t=1026.3..1029.8s
        "bgm": "la317_dungeon_ruins1.acb",  # 400317 -> switches to 400304 at t=1026.5s
        "bgm_fade": 60,
        "fade_in": {"rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 30},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": SOLDIER_KNEEL_FILENAME},
            {"id": 30002, "name": RILEY_HOLD_FILENAME},
        ],
        "extra_files": {SOLDIER_KNEEL_FILENAME: soldier_kneel_png, RILEY_HOLD_FILENAME: _riley_pouch_pose()},
        "actors": [
            _npc("shera", 200001, 100003200, (789, 1195), "down"),
            _npc("emilia", 200002, 100003300, (905, 1189), "down"),
            _npc("madahl", 200003, 100011600, (869, 1363), "up"),
            # Amelia enters from offscreen north (y=740 + 108 = 848 < 860)
            _npc("amelia", 200004, 100003300, (978, 740), "down"),
            # Ozetta + 2 Zoldaad officers enter from offscreen right (x >= 1300 > 1277)
            _npc("ozetta", 200005, 100011300, (1300, 1311), "left"),
            _npc("guard_r1", 200006, 200100140, (1358, 1247), "left"),
            _npc("guard_r2", 200007, 200100140, (1358, 1305), "left"),
            # Riley enters from offscreen left (x=528 + 108 = 636 < 637; y=1332 so he stays on exact tile!)
            _npc("riley", 200008, 100011400, (528, 1332), "right"),
            # 7 enemy mercenaries spawn offscreen south (y >= 1920, dy >= 492 wrt cam 1428), march in fast with Madahl
            _npc("merc_c", 200009, 200100240, (898, 1920), "up"),
            _npc("merc_l1", 200010, 200100140, (724, 1950), "up"),
            _npc("merc_l2", 200011, 200100140, (780, 1980), "up"),
            _npc("merc_l3", 200012, 200100140, (841, 1950), "up"),
            _npc("merc_r1", 200013, 200100140, (956, 1950), "up"),
            _npc("merc_r2", 200014, 200100140, (1013, 1980), "up"),
            _npc("merc_r3", 200015, 200100140, (1072, 1950), "up"),
            _pose_obj("kneel_r1", 200016, 30001, (1131, 1247), visible=False, revers=1),
            _pose_obj("kneel_r2", 200017, 30001, (1131, 1305), visible=False, revers=1),
            _pose_obj("riley_holding", 200018, 30002, (729, 1332), visible=False),
        ],
        "steps": [
            {"wait": 16},
            _say(dmap, "210001"),  # 시엘라: 포기하십시오. 마다르.
            {"wait": 16},
            _say(dmap, "210002"),  # 마다르: 마 말도 안 돼...
            {"wait": 16},
            _say(dmap, "210003"),  # 에밀리아: 두 배를 더 주는 큰손이...
            {"wait": 16},
            # Gap d3->d4 (938.5..943.6s): Emilia watches Amelia walk down (up), greets her (right), then faces down
            {
                "parallel": [
                    {"dir": "emilia", "facing": "up"},
                    {"move": "amelia", "to_pos": (978, 1189), "speed": 26},
                    {"wait": 128},
                    {"dir": "emilia", "facing": "right"},
                    {"wait": 26},
                    {"dir": "emilia", "facing": "down"},
                ]
            },
            {"wait": 8},
            _say(dmap, "210004"),  # 아멜리아: 시엘라 님을 지키기 위해서라면...
            {"wait": 8},
            # Gap d4->d5 (949..950.5s): Madahl steps right below the twins; Shera turns RIGHT toward them
            {"move": "madahl", "to_pos": (956, 1363), "speed": 26},
            {"dir": "madahl", "facing": "up"},
            {"dir": "shera", "facing": "right", "sync": True},
            {"wait": 18},
            _say(dmap, "210005"),  # 마다르: 똑같이 생긴 얼굴...
            {"wait": 18},
            _say(dmap, "210006"),  # 마다르: 하 하지만 폭파로...
            {"wait": 16},
            _say(dmap, "210007"),  # 오제타: 폭파를 꾸미던 녀석들이라면...
            {"wait": 14},
            # Gap d7->d8 (967..973.5s): Madahl turns RIGHT toward Ozetta; Ozetta + 2 officers walk in from right
            {"dir": "madahl", "facing": "right", "sync": True},
            {
                "parallel": [
                    {"move": "ozetta", "to_pos": (1081, 1311), "speed": 22},
                    {"move": "guard_r1", "to_pos": (1131, 1247), "speed": 22},
                    {"move": "guard_r2", "to_pos": (1131, 1305), "speed": 22},
                ]
            },
            {"dir": "ozetta", "facing": "left"},
            {"swap_pose": ("guard_r1", "kneel_r1")},
            {"swap_pose": ("guard_r2", "kneel_r2")},
            {"wait": 12},
            _say(dmap, "210008"),  # 마다르: 뭐라고!?
            {"wait": 16},
            _say(dmap, "210009"),  # 에밀리아: 당연하지?
            {"wait": 14},
            # Gap d9->d10 (982.0s): Madahl turns UP before d10
            {"dir": "madahl", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dmap, "210010"),  # 마다르: 그럼 방금 그 폭발음은 뭐냐!
            {"wait": 10},
            # d11 (987s): Madahl turns LEFT toward incoming Riley
            {"dir": "madahl", "facing": "left", "sync": True},
            _say(dmap, "210011"),  # 마다르: 마도 아머대라면...
            # Gap d11->d12 (989.8..991.5s): Riley enters fast from left immediately after d11
            {"move": "riley", "to_pos": (729, 1332), "speed": 62},
            {"dir": "riley", "facing": "right", "sync": True},
            {"wait": 38},
            # JP 991.79..999.86: lift at 993.66 as the line finishes,
            # lower at 998.40, then pause before offering another sound.
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 112},
                    {"swap_pose": ("riley", "riley_holding")},
                    {"wait": 21},
                    {"se": 101},  # Open at 994.01.
                    {"wait": 109},
                    {"se": 380},  # The recorded blast at 995.83.
                    {"wait": 154},
                    {"swap_pose": ("riley_holding", "riley")},
                    {"wait": 19},
                    {"se": 101},  # Close at 998.71.
                ]
            },
            {"wait": 69},
            _say(dmap, "210013"),  # 라일리: 원한다면 다른 소리도...
            {"wait": 16},
            # d14 (1003.5..1009.4s): Shera turns back down around 1005.2s mid-dialogue
            {
                "parallel": [
                    _say(dmap, "210014"),  # 마다르: 이 이럴 수가...
                    {"wait": 90},
                    {"dir": "shera", "facing": "down"},
                ]
            },
            {"wait": 16},
            # Gap d14->d15 (1009.5..1011.0s): Madahl walks left back to center
            {"move": "madahl", "to_pos": (898, 1363), "speed": 18},
            {"dir": "madahl", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dmap, "210015"),  # 마다르: 네놈…… 네놈 네놈 네놈들!!!
            {"wait": 18},
            _say(dmap, "210016"),  # 마다르: 나설 차례다 용병 놈들아!
            {"wait": 14},
            # Gap d16->d17 (1022..1036.5s):
            # 1) BGM 400317 fades out; Madahl runs south; Riley and Ozetta turn down at 1024.2s.
            {"bgm_fadeout": 60},
            {
                "parallel": [
                    {"move": "madahl", "to_pos": (899, 1568), "speed": 22},
                    {"wait": 46},
                    {"dir": "riley", "facing": "down"},
                    {"dir": "ozetta", "facing": "down"},
                ]
            },
            {"dir": "madahl", "facing": "up", "sync": True},
            # 2) Battle BGM 400304 starts + camera pans south (957, 1428)->(957, 1574) immediately at 1026.3s
            {"bgm": "la304_dungeon_tower1.acb", "fade": 0},
            {
                "parallel": [
                    {"camera": {"to_pos": (957, 1574), "speed": 21}},
                    {"move": "merc_c", "to_pos": (898, 1451), "speed": 90},
                    {"move": "merc_l1", "to_pos": (724, 1479), "speed": 90},
                    {"move": "merc_l2", "to_pos": (780, 1509), "speed": 90},
                    {"move": "merc_l3", "to_pos": (841, 1481), "speed": 90},
                    {"move": "merc_r1", "to_pos": (956, 1481), "speed": 90},
                    {"move": "merc_r2", "to_pos": (1013, 1509), "speed": 90},
                    {"move": "merc_r3", "to_pos": (1072, 1480), "speed": 90},
                    {"wait": 65},
                    {"move": "shera", "to_pos": (898, 1195), "speed": 28},
                    {"move": "ozetta", "to_pos": (1071, 1332), "speed": 16},
                ]
            },
            # 3) Heroic march down stairs: Shera descends first, then Emilia & Amelia follow
            {
                "parallel": [
                    {"move": "shera", "to_pos": (898, 1311), "speed": 26},
                    {"wait": 50},
                    {"move": "emilia", "to_pos": (828, 1305), "speed": 26},
                    {"move": "amelia", "to_pos": (964, 1306), "speed": 26},
                ]
            },
            {"dir": "shera", "facing": "down"},
            {"dir": "emilia", "facing": "down"},
            {"dir": "amelia", "facing": "down"},
            {"dir": "ozetta", "facing": "down"},
            {"dir": "riley", "facing": "down", "sync": True},
            {"wait": 16},
            _say(dmap, "210017"),  # 시엘라: 재상 마다르...
            {"wait": 16},
            _say(dmap, "210018"),  # 시엘라: 스스로 잘못을 인정하고...
            # JP 1045.9..1046.4: Madahl closes the last half tile only
            # after Shera's second appeal. The next scene opens here.
            {"wait": 30},
            {"move": "madahl", "to_pos": (899, 1536), "speed": 12},
            {"wait": 24},
            _say(dmap, "210019"),  # 마다르: 이제 와서 그럴 수 있을 것 같으냐!
            {"wait": 18},
            _say(dmap, "210020"),  # 시엘라: ……유감입니다.
            {"wait": 18},
            _say(dmap, "210021"),  # 시엘라: 그렇다면 저는 황제로서!
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 397700704 — 음모의 끝 [142010300.cpk sm0, 33x43]
# ---------------------------------------------------------------------------

def build_scene_397700704_spec(
    scene_json: dict[str, Any],
    soldier_kneel_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_242103_CPK,
        "start_tile": (16, 28),
        "start_dir": "down",
        "camera": {"pos": (957, 1654)},
        "bgm": "la202_town_imperialcapital.acb",  # 400202 (JP corr 0.984)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": SOLDIER_KNEEL_FILENAME},
        ],
        "extra_files": {
            SOLDIER_KNEEL_FILENAME: soldier_kneel_png,
        },
        "actors": [
            # Upper hero line
            _npc("shera", 200001, 100003200, (898, 1344), "down"),
            # Emilia starts disguised (red ribbon 100003300), swaps to true blue ribbon 100003310 at d8
            _npc("emilia_red", 200002, 100003300, (816, 1364), "down", visible=True),
            _npc("emilia_blue", 200003, 100003310, (816, 1364), "down", visible=False),
            _npc("amelia", 200004, 100003300, (985, 1364), "down"),
            _npc("riley", 200005, 100011400, (728, 1390), "down"),
            _npc("ozetta", 200006, 100011300, (1071, 1389), "down"),
            # JP 1069..1115: the right flank stays kneeling until Camille arrives.
            _npc("guard_r1", 200007, 200100140, (1160, 1247), "down", visible=False),
            _npc("guard_r2", 200008, 200100140, (1160, 1305), "down", visible=False),
            _pose_obj("kneel_r1", 200026, 30001, (1160, 1247), visible=True, revers=1),
            _pose_obj("kneel_r2", 200027, 30001, (1160, 1305), visible=True, revers=1),
            # Defeated Madahl
            _npc("madahl", 200009, 100011600, (898, 1568), "up"),
            # 7 kneeling defeated mercenaries (exact revers matching JP dbg_704_kneel.png!)
            _pose_obj("mk_c", 200010, 30001, (880, 1495), visible=True, revers=1),
            _pose_obj("mk_l1", 200011, 30001, (687, 1510), visible=True, revers=0),
            _pose_obj("mk_l2", 200012, 30001, (765, 1568), visible=True, revers=1),
            _pose_obj("mk_l3", 200013, 30001, (825, 1532), visible=True, revers=1),
            _pose_obj("mk_r1", 200014, 30001, (985, 1545), visible=True, revers=0),
            _pose_obj("mk_r2", 200015, 30001, (1035, 1570), visible=True, revers=1),
            _pose_obj("mk_r3", 200016, 30001, (1095, 1545), visible=True, revers=0),
            # Standing mercenary twins (hidden until stand-up)
            _npc("ms_c", 200017, 200100240, (880, 1495), "down", visible=False),
            _npc("ms_l1", 200018, 200100140, (687, 1510), "down", visible=False),
            _npc("ms_l2", 200019, 200100140, (765, 1568), "down", visible=False),
            _npc("ms_l3", 200020, 200100140, (825, 1532), "down", visible=False),
            _npc("ms_r1", 200021, 200100140, (985, 1545), "down", visible=False),
            _npc("ms_r2", 200022, 200100140, (1035, 1570), "down", visible=False),
            _npc("ms_r3", 200023, 200100140, (1095, 1545), "down", visible=False),
            # Fohlen (dismounted) & Camille spawn offscreen south (y=2130, dy=+476 >= 470)
            _npc("fohlen", 200024, 100004510, (857, 2130), "up"),
            _npc("camille", 200025, 100004700, (954, 2130), "up"),
        ],
        "steps": [
            {"wait": 30},
            _say(dmap, "210001"),  # 마다르: 끝이야……. 모든 것이…….
            {"wait": 24},
            # Gap d1->d2 (1073.5..1076.0s): Fohlen & Camille walk up from south
            {
                "parallel": [
                    {"move": "fohlen", "to_pos": (857, 1652), "speed": 28},
                    {"move": "camille", "to_pos": (954, 1651), "speed": 28},
                ]
            },
            {"dir": "fohlen", "facing": "up"},
            {"dir": "camille", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dmap, "210002"),  # 포렌: 시엘라 님!
            {"wait": 16},
            _say(dmap, "210003"),  # 카밀: 다만 도망친 녀석들도...
            {"wait": 16},
            _say(dmap, "210004"),  # 시엘라: 도망친 자들은...
            {"wait": 16},
            _say(dmap, "210005"),  # 포렌: 옛!
            # Gap d5->d6 (1092.4..1105.1s = 762f, exit target y=2126 [dy=+472 >= 470]):
            # 1092.4..1094.0: Fohlen walks up beside Madahl
            {"wait": 40},
            {"move": "fohlen", "to_pos": (841, 1568), "speed": 15},
            # 1094.0..1095.4: Fohlen faces RIGHT at Madahl (85f)
            {"dir": "fohlen", "facing": "right", "sync": True},
            {"wait": 85},
            # 1095.4..1097.6: Fohlen faces LEFT at left mercenaries (130f)
            {"dir": "fohlen", "facing": "left", "sync": True},
            {"wait": 130},
            # 1097.6..1099.5: Fohlen faces UP (115f), then left+center mercenaries stand up and march south staggered
            {"dir": "fohlen", "facing": "up", "sync": True},
            {"wait": 115},
            {"swap_pose": ("mk_l1", "ms_l1")},
            {"swap_pose": ("mk_l2", "ms_l2")},
            {"swap_pose": ("mk_l3", "ms_l3")},
            {"swap_pose": ("mk_c", "ms_c")},
            {
                "parallel": [
                    {"move": "camille", "to_pos": (1030, 1650), "speed": 14},
                    {"wait": 45},
                    {"move": "ms_l1", "to_pos": (687, 2126), "speed": 28},
                    {"move": "ms_l2", "to_pos": (765, 2126), "speed": 26},
                    {"wait": 25},
                    {"move": "ms_l3", "to_pos": (825, 2126), "speed": 25},
                    {"wait": 35},
                    {"move": "ms_c", "to_pos": (880, 2126), "speed": 27},
                    {"move": "fohlen", "to_pos": (841, 2126), "speed": 24},
                    {"move": "madahl", "to_pos": (898, 2126), "speed": 24},
                ]
            },
            {"dir": "camille", "facing": "up"},
            {"hide": "ms_l1"},
            {"hide": "ms_l2"},
            {"hide": "ms_l3"},
            {"hide": "ms_c"},
            {"hide": "fohlen"},
            {"hide": "madahl", "sync": True},
            {"wait": 5},
            # d6 (1105.1..1108.4s): Riley turns right around 1106.1s
            {
                "parallel": [
                    _say(dmap, "210006"),  # 카밀: 자 일어나...
                    {"wait": 60},
                    {"dir": "riley", "facing": "right"},
                ]
            },
            # Gap d6->d7 (1108.5..1130.4s = 1314f):
            # 1108.5..1109.5 (60f): right mercenaries stand up immediately after Camille's line
            {"wait": 60},
            {"swap_pose": ("mk_r1", "ms_r1")},
            {"swap_pose": ("mk_r2", "ms_r2")},
            {"swap_pose": ("mk_r3", "ms_r3")},
            # 1109.5..1111.5 (120f): brief pause before Camille walks to right-flank guards
            {"wait": 120},
            # 1111.5..1112.5: Camille walks east to x=1160
            {"move": "camille", "to_pos": (1160, 1650), "speed": 22},
            # Camille walks north. Shera turns with Amelia and Ozetta at JP 1114.22.
            {
                "parallel": [
                    {"move": "camille", "to_pos": (1160, 1390), "speed": 22},
                    {"wait": 30},
                    {"dir": "emilia_red", "facing": "right"},
                    {"wait": 72},
                    {"dir": "shera", "facing": "right"},
                    {"dir": "amelia", "facing": "right"},
                    {"dir": "ozetta", "facing": "right"},
                ]
            },
            # 1114.5..1117.5: Camille faces up talking to right guards; guard_r1 steps down to join guard_r2
            {"dir": "camille", "facing": "up", "sync": True},
            {"wait": 60},
            {"swap_pose": ("kneel_r1", "guard_r1")},
            {"swap_pose": ("kneel_r2", "guard_r2")},
            {"wait": 90},
            # 1117.5..1125.9: Camille leads guard_r2 & guard_r1 south along x=1160;
            # Shera, Ozetta and Amelia turn down at JP 1120.70 (+140f after guard_r2 start);
            # ms_r1..2 start at 1121.6s (+60f), ms_r3 & Emilia down at 1122.3s (+45f); Riley down at 1123.85s (+95f)
            {
                "parallel": [
                    {"move": "camille", "to_pos": (1160, 2126), "speed": 18},
                    {"wait": 45},
                    {"move": "guard_r2", "to_pos": (1160, 2126), "speed": 18},
                    {"move": "guard_r1", "to_pos": (1160, 2126), "speed": 18},
                    {"wait": 140},
                    {"dir": "shera", "facing": "down"},
                    {"dir": "ozetta", "facing": "down"},
                    {"dir": "amelia", "facing": "down"},
                    {"wait": 60},
                    {"move": "ms_r1", "to_pos": (985, 2126), "speed": 26},
                    {"move": "ms_r2", "to_pos": (1035, 2126), "speed": 25},
                    {"wait": 45},
                    {"move": "ms_r3", "to_pos": (1095, 2126), "speed": 26},
                    {"dir": "emilia_red", "facing": "down"},
                    {"wait": 95},
                    {"dir": "riley", "facing": "down"},
                ]
            },
            {"hide": "ms_r1"},
            {"hide": "ms_r2"},
            {"hide": "ms_r3"},
            {"hide": "guard_r1"},
            {"hide": "guard_r2"},
            {"hide": "camille", "sync": True},
            {"wait": 265},
            _say(dmap, "210007"),  # 라일리: 일단락……된 건가.
            # Gap d7->d8 (1133.4..1137.1s = 225f): Emilia swaps to blue ribbon (still down until 1136.3s, then RIGHT!)
            {"wait": 90},
            {"swap_pose": ("emilia_red", "emilia_blue")},
            {"wait": 85},
            {"dir": "emilia_blue", "facing": "right", "sync": True},
            {"wait": 45},
            {
                "parallel": [
                    _say(dmap, "210008"),  # 에밀리아: 그럼 수고했어~...
                    {"wait": 70},
                    {"dir": "amelia", "facing": "left"},
                    {"dir": "shera", "facing": "left"},
                    {"dir": "ozetta", "facing": "left"},
                    {"dir": "riley", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210009"),  # 아멜리아: 몸은 부디 조심해.
            {"wait": 16},
            _say(dmap, "210010"),  # 에밀리아: 하하 뭐야 그게...
            # Gap d10->d11 (1151.0..1160.1s = 546f): Emilia starts walking south at ~1152.3s; party turns down at 1153.3s;
            # Riley turns right at 1159.4s!
            {"wait": 65},
            {
                "parallel": [
                    {"move": "emilia_blue", "to_pos": (816, 2126), "speed": 18},
                    {"wait": 70},
                    {"dir": "shera", "facing": "down"},
                    {"dir": "amelia", "facing": "down"},
                    {"dir": "ozetta", "facing": "down"},
                    {"dir": "riley", "facing": "down"},
                ]
            },
            {"hide": "emilia_blue", "sync": True},
            {"wait": 40},
            {"dir": "riley", "facing": "right", "sync": True},
            {"wait": 35},
            # d11 (1160.1s): Amelia & Ozetta look left toward Riley
            {
                "parallel": [
                    {"dir": "amelia", "facing": "left"},
                    {"dir": "ozetta", "facing": "left"},
                    _say(dmap, "210011"),  # 라일리: 나도 가 볼게...
                ]
            },
            # Gap d11->d12 (1163.5..1170.7s = 432f): Riley walks L-shape (south -> right onto carpet -> south), turns up
            # Amelia turns down at 1167.5s, Ozetta turns down at 1168.8s
            {"wait": 50},
            {"move": "riley", "to_pos": (749, 1506), "speed": 14},
            {
                "parallel": [
                    {"move": "riley", "to_pos": (856, 1506), "speed": 22},
                    {"wait": 40},
                    {"dir": "shera", "facing": "down"},  # JP 1167.44, before Riley stops
                    {"dir": "amelia", "facing": "down"},
                ]
            },
            {
                "parallel": [
                    {"move": "riley", "to_pos": (856, 1622), "speed": 15},
                    {"wait": 42},
                    {"dir": "ozetta", "facing": "down"},
                ]
            },
            {"dir": "riley", "facing": "up", "sync": True},
            {"wait": 45},
            _say(dmap, "210012"),  # 라일리: 황제 나리 넌 훌륭한 황제가 될 거야...
            # Gap d12->d13 (1175.0..1182.6s = 456f): thumbs emote (1175.6..1176.8s), hold to 1178.1s, then Riley exits south;
            # Ozetta turns left at 1181.9s!
            {"wait": 25},
            {"emote": "riley", "kind": "thumbs", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 80},
            {"move": "riley", "to_pos": (856, 2126), "speed": 22},
            {"hide": "riley", "sync": True},
            {"wait": 12},
            {"dir": "ozetta", "facing": "left", "sync": True},
            {"wait": 45},
            {
                "parallel": [
                    _say(dmap, "210013"),  # 오제타: 저는 유격대 여러분을...
                    {"wait": 55},
                    {"dir": "shera", "facing": "right"},  # JP 1183.62
                    {"dir": "amelia", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210014"),  # 오제타: 시엘라 님. 빌헬름 장군이...
            # Gap d14->d15 (1190.6..1192.85s = 135f): Ozetta turns down at ~1192.2s, holds through d15 start until 1193.7s then left!
            {"wait": 85},
            {"dir": "ozetta", "facing": "down", "sync": True},
            {"wait": 45},
            {
                "parallel": [
                    _say(dmap, "210015"),  # 오제타: 어 저…… 주제넘은 말씀을...
                    {"wait": 55},
                    {"dir": "ozetta", "facing": "left"},
                ]
            },
            # Gap d15->d16 (1196.3..1203.9s = 456f): sweat emote (1196.8..1197.3s), Ozetta exits south (speed=20);
            # Amelia stays right until 1198.8s -> down -> left at 1202.8s!
            {"wait": 20},
            {"emote": "ozetta", "kind": "panic_sweat", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"wait": 38},
            {
                "parallel": [
                    {"move": "ozetta", "to_pos": (1071, 2126), "speed": 18},
                    {"wait": 115},
                    {"dir": "shera", "facing": "down"},  # JP 1198.78
                    {"dir": "amelia", "facing": "down"},
                ]
            },
            {"hide": "ozetta", "sync": True},
            {"wait": 10},
            {"dir": "amelia", "facing": "left", "sync": True},
            {"wait": 75},
            # He looks at Amelia during her question, then drops his gaze in the pause.
            {
                "parallel": [
                    _say(dmap, "210016"),  # 아멜리아: 시엘라 님. 무척 피곤하시겠습니다...
                    {"wait": 55},  # JP 1204.81
                    {"dir": "shera", "facing": "right"},
                ]
            },
            {"wait": 60},
            {"dir": "shera", "facing": "down"},  # JP 1210.02
            {"wait": 20},
            _say(dmap, "210017"),  # 시엘라: 대관식…….
            {"wait": 16},
            _say(dmap, "210018"),  # 아멜리아: 무슨 걱정거리라도……?
            {"wait": 18},
            {
                "parallel": [
                    _say(dmap, "210019"),  # 시엘라: 그는…… 제이크의 행방은...
                    {"wait": 36},  # JP 1220.24
                    {"dir": "shera", "facing": "right"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210020"),  # 아멜리아: 죄송합니다...
            {"wait": 16},
            _say(dmap, "210021"),  # 시엘라: 그렇군요…….
            {"wait": 60},
            {"dir": "shera", "facing": "down"},  # JP 1235.16
            {"wait": 16},
            _say(dmap, "210022"),  # 시엘라: 그는 우리에게 도움이 필요할 때면...
            {"wait": 12},
            _say(dmap, "210023"),  # 시엘라: 이번엔 그럴 필요가...
            {"wait": 20},
            # Gap d23->d24 (1242.5..1246.5s): Shera walks south down red carpet; Amelia turns down watching him
            {
                "parallel": [
                    {"move": "shera", "to_pos": (898, 1484), "speed": 15},
                    {"wait": 60},
                    {"dir": "amelia", "facing": "down"},
                ]
            },
            {"dir": "shera", "facing": "down", "sync": True},
            {"wait": 16},
            _say(dmap, "210024"),  # 시엘라: 대관식을 보여 주지 못하는 건...
            {"wait": 16},
            _say(dmap, "210025"),  # 아멜리아: 시엘라 님…….
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Roundtrip + CriWare TOC + Gate 1 transition verifier
# ---------------------------------------------------------------------------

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
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} EVENT_TYPE_OBJECT dir={pg['dir']} != 0")
                fn = res_by_id[pg["image_id"]]
                pw, ph = png_dims[fn]
                ix, iy, w, h = pg["image_x"], pg["image_y"], ev["width"], ev["height"]
                if ix < 0 or iy < 0 or ix + w > pw or iy + h > ph:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} rect ({ix},{iy},{w},{h}) exceeds {fn} ({pw},{ph})")
            script = pg["script"]
            if script:
                total_cmds += len(script)
                if script[-1]["op"] == "end_scene":
                    has_end_scene = True
                for c in script:
                    if c["op"] == "bgm_fadeout" and c.get("fade_frames", 0) < 60:
                        raise RuntimeError(f"{cpk_path.name}: bgm_fadeout < 60f: {c}")

    if not (scene_links.check(stem, doc) or has_end_scene):
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    raw_teller = files[f"{stem}_event_teller.txt"].decode("utf-8")
    if JP_CHAR_RE.search(raw_text) or JP_CHAR_RE.search(raw_teller):
        raise RuntimeError(f"{cpk_path.name}: Japanese character leaked in event_text or event_teller")

    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    trans_flags, trans_checked = gate1._check_scene_transitions(doc)
    if trans_flags:
        raise RuntimeError(f"{cpk_path.name}: {len(trans_flags)} transition flag(s): {trans_flags}")

    return {
        "cpk": str(cpk_path),
        "size": cpk_path.stat().st_size,
        "files": sorted(files),
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "transition_flags": len(trans_flags),
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    scenes_by_id = load_all_770_dialogues()
    poses = build_special_pose_assets()

    sub_242103 = ebc.load_submaps_from_map_cpk(MAP_242103_CPK)
    sub_242202 = ebc.load_submaps_from_map_cpk(MAP_242202_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[tuple[int, int, int]], list[int]]] = [
        (
            "397700103",
            build_scene_397700103_spec(scenes_by_id["397700103"]),
            TEMPLATE_3FILE,
            [],
            sub_242103,
            [0],
        ),
        (
            "397700201",
            build_scene_397700201_spec(scenes_by_id["397700201"]),
            TEMPLATE_3FILE,
            [],
            sub_242202,
            [39],
        ),
        (
            "397700604",
            build_scene_397700604_spec(
                scenes_by_id["397700604"],
                poses[SHERA_DOWN_FILENAME],
                poses[EMILIA_KNIFE_FILENAME],
            ),
            TEMPLATE_6FILE,
            [SHERA_DOWN_FILENAME, EMILIA_KNIFE_FILENAME, MONOLOGUE_FILENAME],
            sub_242103,
            [0],
        ),
        (
            "397700701",
            build_scene_397700701_spec(
                scenes_by_id["397700701"],
                poses[EMILIA_KNIFE_FILENAME],
            ),
            TEMPLATE_4FILE,
            [EMILIA_KNIFE_FILENAME],
            sub_242103,
            [0],
        ),
        (
            "397700703",
            build_scene_397700703_spec(scenes_by_id["397700703"], poses[SOLDIER_KNEEL_FILENAME]),
            TEMPLATE_5FILE,
            [SOLDIER_KNEEL_FILENAME, RILEY_HOLD_FILENAME],
            sub_242103,
            [0],
        ),
        (
            "397700704",
            build_scene_397700704_spec(
                scenes_by_id["397700704"],
                poses[SOLDIER_KNEEL_FILENAME],
            ),
            TEMPLATE_4FILE,
            [SOLDIER_KNEEL_FILENAME],
            sub_242103,
            [0],
        ),
    ]

    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, exp_submaps, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, exp_submaps, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 6 AREA-770 STDMAP CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 transition flags).")


if __name__ == "__main__":
    main()
