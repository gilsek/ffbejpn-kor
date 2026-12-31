#!/usr/bin/env python3
"""Compile Area 775 custom-map Part B scenes (397750601, 397750602, 397750701, 397750702, 397750801, 397750802).

Reads (read-only):
  - translations/story-reconstruct/775_s5_s6_dialogues.json
  - translations/story-reconstruct/775_s7_s8_dialogues.json
  - build/out/story_reconstruct/775/29775100.cpk (custom base map, 6 submaps 0..5)
  - build/out/story_reconstruct/775/videos/jp_full_kwwSIxxOpVY.mp4 (30fps JP reference)
  - Genuine JP assets in D:/Downloads/ffbejpdata/ffbejpdata/ (map_common.cpk, clean CPK templates)

Outputs (under build/out/story_reconstruct/775/):
  - 397750601.cpk (sm2 -> sm3, BGM 400107 -> 400307, 20 dialogues)
  - 397750602.cpk (sm1, BGM 400304, 11 dialogues)
  - 397750701.cpk (sm4, BGM 400310 -> 400107, 11 dialogues)
  - 397750702.cpk (sm1, BGM 400321, 10 dialogues)
  - 397750801.cpk (sm5, BGM 400304 -> 400321, 18 dialogues)
  - 397750802.cpk (sm5 -> sm1 flashback -> sm5, BGM 400107 -> 400321 -> 400315, 18 dialogues)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_775_custom_b_cpks.py
"""
from __future__ import annotations

import argparse
import io
import json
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
import event_bin_compiler as ebc  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
import video_scene_tracker as vst  # noqa: E402
from story_backgrounds import cell_775  # noqa: E402
from make_775_stdmap_cpks import (  # noqa: E402
    build_775_walk_sheet,
    extract_file_from_cpk,
    extract_video_special_poses,
    HELTICH_KNEEL_FILENAME,
    KILLIAN_AXE_FILENAME,
    native_pose,
    native_pose_bytes,
    ULRICA_DEAD_FILENAME,
)

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "775"
MAP_297751_CPK = OUT_DIR / "29775100.cpk"
JP_VIDEO = OUT_DIR / "videos" / "jp_full_kwwSIxxOpVY.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8, all PNG slots 16 chars)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 3 event files + 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots
TEMPLATE_8FILE = JP_PACK / "171010803.cpk"  # 3 event files + 5 PNG slots
TEMPLATE_9FILE = JP_PACK / "171010804.cpk"  # 3 event files + 6 PNG slots

# Unique CCTextureCache-safe PNG filenames (<= 16 chars; shared names are byte-identical to stdmap)
LID_S1_FILENAME = "lid_s1_775b.png"       # 348x232 6x4 walk sheet from map_character5.png
ULRICA_BRK_FILENAME = "ulr_brk_775b.png"  # Native Ulrica Berserker battle stance (801)
HELTICH_BAT_FILENAME = "hel_bat_775b.png" # Native Heltich casting/battle stance (801, 802)
LAZ_CON_FILENAME = "laz_con_775b.png"     # 58x58 Dr. Lazarov green oscilloscope console (801)
LID_DEV_FILENAME = "lid_dev_775b.png"     # 58x58 Lid prototype magic-absorbing device (802)

# Switch ID used by 397750802 for sm5 (Part 1) -> sm1 (Flashback) -> sm5 (Part 3)
FLASHBACK_SWITCH_ID = 19100029

# Portrait crop geometry of jp_full_kwwSIxxOpVY.mp4 (1280x720 @ 30fps)
CROP_X0, CROP_X1 = 432, 848
VID_SCALE = 0.65
WORLD_W, WORLD_H = 640.0, 1136.0
ACTOR_SCALE = 1.86

TELLERS_KO: dict[str, tuple[int, str]] = {
    "리드": (300000, "리드"),
    "울리카": (300002, "울리카"),
    "헬틱": (300003, "헬틱"),
    "에반": (300004, "에반"),
    "킬리언": (300005, "킬리언"),
    "라자로프 박사": (300008, "라자로프 박사"),
    "당황한 병사": (300009, "당황한 병사"),
    "???": (300010, "???"),
}


# ---------------------------------------------------------------------------
# Sprite extraction helpers (deterministic from JP video + 29775100.cpk)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def extract_part_b_sprites() -> dict[str, bytes]:
    """Extract Part-B unique special poses/props from sm5 video minus 29775100.cpk sm5 BG."""
    from story_backgrounds.linked_775 import capture_map
    sm5_bgr, _ = vst.render_submap_reference(capture_map(MAP_297751_CPK), JP_PACK / "map_common.cpk", target_map_id=5)
    cap = cv2.VideoCapture(str(JP_VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(f"JP reference video not found: {JP_VIDEO}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)

    def _med(ts: list[float] | np.ndarray) -> np.ndarray:
        frs = []
        for t in ts:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(float(t) * fps)))
            ok, raw = cap.read()
            if ok:
                frs.append(raw[:, CROP_X0:CROP_X1])
        return np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)

    def _warp(cx: float, cy: float) -> np.ndarray:
        lw, tw = cx - WORLD_W / 2.0, cy - WORLD_H / 2.0
        M = np.float32([[VID_SCALE, 0, -lw * VID_SCALE], [0, VID_SCALE, -tw * VID_SCALE]])
        return cv2.warpAffine(sm5_bgr, M, (CROP_X1 - CROP_X0, 720), flags=cv2.INTER_AREA)

    def _cut(
        med: np.ndarray,
        bg: np.ndarray,
        roi_v: tuple[int, int, int, int],
        out_w: int,
        out_h: int,
        diff_thr: int,
        largest_only: bool = True,
    ) -> np.ndarray:
        vx0, vy0, vx1, vy1 = roi_v
        fc = med[vy0:vy1, vx0:vx1]
        bc = bg[vy0:vy1, vx0:vx1]
        diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
        mask = (diff > diff_thr).astype(np.uint8) * 255
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
        n, lbl, st, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8))
        if n > 1 and largest_only:
            lg = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            mask = np.where(lbl == lg, 255, 0).astype(np.uint8)
        rgba_v = np.dstack([cv2.cvtColor(fc, cv2.COLOR_BGR2RGB), mask])
        inv_sc = 1.0 / (ACTOR_SCALE * VID_SCALE)
        sw = max(4, int(round(rgba_v.shape[1] * inv_sc)))
        sh = max(4, int(round(rgba_v.shape[0] * inv_sc)))
        src = cv2.resize(rgba_v, (sw, sh), interpolation=cv2.INTER_AREA)
        cell = np.zeros((out_h, out_w, 4), dtype=np.uint8)
        cw, ch = min(sw, out_w), min(sh, out_h)
        ox = (out_w - cw) // 2
        oy = (out_h - ch) // 2
        cell[oy : oy + ch, ox : ox + cw] = src[:ch, :cw]
        return cell

    bg_801l = _warp(552.3, 800.3)
    laz_con = _cut(_med(np.linspace(1400.0, 1416.0, 8)), bg_801l, (124, 274, 168, 322), 58, 58, diff_thr=26)

    bg_802 = _warp(1043.1, 835.7)
    lid_dev = _cut(_med([1514.6, 1515.0, 1515.5, 1516.0]), bg_802, (132, 250, 174, 294), 58, 58, diff_thr=22)

    cap.release()
    return {
        ULRICA_BRK_FILENAME: native_pose_bytes("ulrica_brk"),
        HELTICH_BAT_FILENAME: native_pose_bytes("heltich_bat"),
        LAZ_CON_FILENAME: _png_bytes(laz_con),
        LID_DEV_FILENAME: _png_bytes(lid_dev),
    }


def load_part_b_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("775_s5_s6_dialogues.json", "775_s7_s8_dialogues.json"):
        d = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in d["scenes"]:
            out[str(s["scene_id"])] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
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
    return {"say": f"<name={tid}><br>{ko}<wait={wait_tail}>", "text_id": int(row_id)}


def _npc(
    name: str,
    eid: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str,
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    anime_setting: int = 0,
    layer: int = 2,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "npc_id": npc_id,
        "pos": pos,
        "size": size,
        "dir": facing,
        "visible": visible,
        "scale": 186,
        "layer": layer,
    }
    if anime_setting:
        d["anime_setting"] = anime_setting
    return d


def _obj(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
    revers: int = 0,
    allow_dir_row: bool = False,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": 0,
        "image_y": 0,
        "size": size,
        "pos": pos,
        "dir": "down",
        "visible": visible,
        "scale": 186,
        "layer": layer,
    }
    if revers:
        d["revers"] = revers
    if allow_dir_row:
        d["allow_dir_row"] = True
        d["anime_setting"] = 0
        d["anime_pattern"] = 6
        d["anime_frame"] = 8
    return d


# ---------------------------------------------------------------------------
# 1. Scene 397750601 — 전장이 된 거리 [29775100 sm2 -> sm3, BGM 400107 -> 400307]
# ---------------------------------------------------------------------------

def build_scene_397750601_doc(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)
    panels = cell_775.sheets(JP_PACK, MAP_297751_CPK)
    resources = [{"id": 30001, "name": cell_775.BARS}, {"id": 30002, "name": cell_775.FLOOR}]

    # Part 1: sm2 military_crane_lab (dlgs 210001..210006)
    part1_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},  # CV: fixed (552.3, 800.3)
        "bgm": "la107_event_emergency.acb",  # 400107
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": False,  # manual black fade before move_map -> sm3
        "letterbox": False,
        "tellers": tellers,
        "actors": [
            _npc("soldier", 200001, 200100160, (377, 578), "down"),     # center (431, 632)
            _npc("killian", 200002, 100012200, (552, 578), "left"),     # center (606, 632) -> steps left to (494, 578) before d1
            _npc("res_bot", 200003, 200103200, (406, 752), "up"),       # center (460, 806)
            _npc("res_top", 200004, 200103200, (609, 468), "left"),     # center (663, 522)
        ],
        "steps": [
            {"wait": 81},
            # Opening (1017.8..1019.6s): soldier frantic panic spin (right -> left -> down -> up) while Killian steps in at 1019.25s
            {
                "parallel": [
                    {"emote": "soldier", "kind": "panic_sweat", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"dir": "soldier", "facing": "right"},
                    {"wait": 28},
                    {"dir": "soldier", "facing": "left"},
                    {"wait": 36},
                    {"dir": "soldier", "facing": "down"},
                    {"wait": 26},
                    {"dir": "soldier", "facing": "up"},
                    {"move": "killian", "to_pos": (494, 578), "speed": 24},
                ]
            },
            {"letterbox": True},
            {"wait": 4},
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 28},
                    {"dir": "soldier", "facing": "right"},
                ]
            },
            {"wait": 16},
            # d2 (1023.4..1029.2s): soldier begins facing right then turns down mid-dialogue (~1024.8s)
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 84},
                    {"dir": "soldier", "facing": "down"},
                ]
            },
            {"wait": 18},
            # d3 (1030.2..1034.1s): Killian steps left closer to soldier (548 -> 489)
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 12},
                    {"move": "killian", "to_pos": (435, 578), "speed": 15},
                ]
            },
            {"wait": 18},
            # d4 (1035.1..1041.3s): soldier turns right toward Killian
            {"dir": "soldier", "facing": "right", "sync": True},
            _say(dmap, "210004"),
            {"wait": 10},
            # Gap d4->d5 (1041.6..1042.6s): simultaneous (!) over Killian, res_bot, res_top
            {
                "parallel": [
                    {"emote": "killian", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "res_bot", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "res_top", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 12},
            _say(dmap, "210005"),
            {"wait": 14},
            # d6 (1048.7..1052.5s): soldier turns down in despair
            {"dir": "soldier", "facing": "down", "sync": True},
            _say(dmap, "210006"),
            {"wait": 4},
            # Post d6 (1052.7..1055.2s): Killian walks up around soldier & west while black cut fades out at 1053.8s
            {"move": "killian", "to_pos": (435, 520), "speed": 30},
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "killian", "to_pos": (120, 520), "speed": 32},
                    {"bgm_fadeout": 60},
                    {"wait": 24},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 18},
                ]
            },
            {"hide": "killian", "sync": True},
            {"raw_cmd": {"op": "move_map", "map_id": 3, "x": 10, "y": 14, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm3 prison_cell_block (dlgs 210007..210020)
    part2_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 830)},  # CV: fixed (552.3, 829.5)
        "extra_resources": resources,
        "bgm": "la307_dungeon_castle1.acb",  # 400307
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": False,  # manual fade-out overlapped with Heltich's west walk (1149.0..1150.0s)
        "letterbox": False,
        "tellers": tellers,
        "actors": [
            _npc("heltich_s3", 200001, 100004000, (464, 427), "down", size=(58, 116)),  # center (518, 535)
            _npc("killian_s3", 200002, 100012200, (464, 689), "up"),                     # center (518, 743)
            *cell_775.left_cell(),
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210007"),
            {"wait": 18},
            _say(dmap, "210008"),
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 18},
            _say(dmap, "210010"),
            {"wait": 18},
            _say(dmap, "210011"),
            {"wait": 16},
            # Gap d11->d12 (1086.4..1088.2s): silence (...) emote over Killian
            {"emote": "killian_s3", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 18},
            _say(dmap, "210012"),
            {"wait": 18},
            _say(dmap, "210013"),
            {"wait": 18},
            _say(dmap, "210014"),
            {"wait": 18},
            _say(dmap, "210015"),
            {"wait": 16},
            # Gap d15->d16 (1110.8..1117.0s): Killian walks to cell door, unlocks it, steps back; Heltich exits cell
            {"move": "killian_s3", "to_pos": (614, 689), "speed": 24},
            {"move": "killian_s3", "to_pos": (614, 621), "speed": 24},
            {"wait": 16},
            {"se": 101},
            {"hide": "closed_door", "sync": False},
            {"show": "opening_top", "sync": False},
            {"show": "opening_bottom", "sync": True},
            {
                "parallel": [
                    {"move": "killian_s3", "to_pos": (614, 718), "speed": 20, "face_dir": False},
                    {"wait": 24},
                    {"move": "heltich_s3", "to_pos": (614, 427), "speed": 18},
                ]
            },
            {"dir": "killian_s3", "facing": "up", "sync": True},
            {"move": "heltich_s3", "to_pos": (614, 521), "speed": 18},
            {"wait": 18},
            _say(dmap, "210016"),
            {"wait": 18},
            _say(dmap, "210017"),
            {"wait": 18},
            # d18 (1127.5..1133.8s): Heltich turns left at doorway (stays at y=521)
            {"dir": "heltich_s3", "facing": "left", "sync": True},
            _say(dmap, "210018"),
            {"wait": 16},
            _say(dmap, "210019"),
            {"wait": 18},
            _say(dmap, "210020"),
            {"wait": 12},
            {"letterbox": False},
            {"wait": 10},
            # Post d20 (1147.0..1150.0s): Heltich walks west at speed=20 (120px/s); Killian stays up 45f then turns left; fade out overlaps tail
            {
                "parallel": [
                    {"move": "heltich_s3", "to_pos": (120, 521), "speed": 20},
                    {"wait": 45},
                    {"dir": "killian_s3", "facing": "left"},
                    {"wait": 75},
                    {"bgm_fadeout": 60},
                    # Keep the exit covered through the end of Heltich's 494 px walk.
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
                ]
            },
            {"hide": "heltich_s3", "sync": True},
        ],
    }

    _, txt1, tel_bytes, doc1 = ebc.compile_scene_spec(part1_spec)
    _, txt2, _, doc2 = ebc.compile_scene_spec(part2_spec)

    m2 = next(m for m in doc1["maps"] if m["map_id"] == 2)
    m2["events"][0]["pages"][0]["script"] = [c for c in m2["events"][0]["pages"][0]["script"] if c["op"] != "end_scene"]
    m3 = next(m for m in doc2["maps"] if m["map_id"] == 3)

    merged_maps = [m2 if m["map_id"] == 2 else (m3 if m["map_id"] == 3 else m) for m in doc1["maps"]]
    all_lines = (
        [ln for ln in txt1.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt2.decode("utf-8").split("\r\n") if ln]
    )
    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": 2,
        "start_x": 10,
        "start_y": 14,
        "start_dir": ebc.DIR_DOWN,
        "extra_resources": resources,
        "extra_files": panels,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
    }


# ---------------------------------------------------------------------------
# 2. Scene 397750602 — 사라진 장치 [29775100 sm1, BGM 400304]
# ---------------------------------------------------------------------------

def build_scene_397750602_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 18),
        "start_dir": "up",
        "camera": {"pos": (582, 1039)},  # CV: fixed (581.5, 1038.8)
        "bgm": "la304_dungeon_tower1.acb",  # 400304
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": False,  # manual fade-out overlapped with Heltich's west walk (1149.0..1150.0s)
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("evan", 200001, 100002500, (552, 660), "up"),       # center (606, 714)
            _npc("killian", 200002, 100012200, (611, 1620), "up"),   # offscreen south (dy=+581)
        ],
        "steps": [
            {"wait": 36},
            # Pre-d1 (1154.9..1158.0s): Killian marches north into Evan's workshop
            {"move": "killian", "to_pos": (611, 834), "speed": 24},  # center (665, 888)
            {"wait": 12},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 12},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 20},
            _say(dmap, "210004"),
            {"wait": 18},
            _say(dmap, "210005"),
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 18},
            # Gap d6->d7 (1186.5s): brainwashed Evan turns down toward Killian
            {"dir": "evan", "facing": "down", "sync": True},
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 14},
            # Gap d7->d8 (1194.5s): Killian steps north 59px confronting Evan
            {"move": "killian", "to_pos": (611, 775), "speed": 18},  # center (665, 829)
            {"wait": 10},
            _say(dmap, "210008"),
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 85},
            # Gap d9->d10 + d10 + gap d10->d11 (1201.93..1213.40s = 232f + d10 + 364f):
            # Evan starts walking south at 1203.35s (speed=16 -> 600f to y=1620, finishes at 1213.35s)
            # while Killian tracks (up -> left @1204.5s -> down @1205.5s -> d10 -> steps south @1210.5s -> left @1212.33s)
            {
                "parallel": [
                    {"move": "evan", "to_pos": (552, 1620), "speed": 16},
                    {"wait": 69},
                    {"dir": "killian", "facing": "left"},
                    {"wait": 60},
                    {"dir": "killian", "facing": "down"},
                    {"wait": 18},
                    _say(dmap, "210010"),
                    {"wait": 282},
                    {"move": "killian", "to_pos": (611, 892), "speed": 19},  # center (665, 946)
                    {"wait": 110},
                    {"dir": "killian", "facing": "left"},
                    {"wait": 64},
                ]
            },
            {"hide": "evan", "sync": True},
            _say(dmap, "210011"),
            {"wait": 18},
            {"dir": "killian", "facing": "down", "sync": True},
            {"wait": 18},
            {"letterbox": False},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 397750701 — 체념 [29775100 sm4, BGM 400310 -> 400107]
# ---------------------------------------------------------------------------

def build_scene_397750701_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 14),
        "start_dir": "left",
        "camera": {"pos": (555, 800)},  # CV: (555.4, 800.3) -> pans right to (1131, 800) -> back to (555, 800)
        "bgm": "la310_dungeon_bog1.acb",  # 400310 -> switches to 400107 during eastern pan
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": False,  # manual fade-out overlapped with Heltich's west walk (1149.0..1150.0s)
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("heltich", 200001, 100004000, (468, 597), "left", size=(58, 116)),  # center (522, 705)
            _npc("ulrica", 200002, 100003900, (845, 712), "left"),                   # offscreen east (dx=+290)
            # 4 undead NPC types on the eastern craggy cliff path (shambling slowly west during pan)
            _npc("u_white", 200003, 200101000, (1106, 774), "left", anime_setting=1),   # center ~(1160->1126, 828)
            _npc("u_red", 200004, 200101200, (1176, 889), "left", anime_setting=1),     # center ~(1230->1188, 943)
            _npc("u_pink", 200005, 200101300, (1276, 776), "left", anime_setting=1),    # center ~(1330->1298, 830)
            _npc("u_knight", 200006, 200100120, (1346, 832), "left", anime_setting=1),  # center ~(1400->1360, 886)
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 18},
            _say(dmap, "210002"),
            # Gap d2->d3 (1234.5..1237.5s): Heltich turns right immediately; Ulrica runs in from offscreen east
            {"dir": "heltich", "facing": "right", "sync": True},
            {"move": "ulrica", "to_pos": (584, 712), "speed": 20},  # center (638, 766)
            {"wait": 16},
            # JP 1237.5..1254.2: Heltich steps half a tile closer for three lines.
            {"move": "heltich", "to_pos": (497, 597), "speed": 10},
            _say(dmap, "210003"),
            {"wait": 20},
            _say(dmap, "210004"),
            {"wait": 18},
            _say(dmap, "210005"),
            {"wait": 20},
            {"move": "heltich", "to_pos": (468, 597), "speed": 10},
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 16},
            # Gap d6->d7 (1260.5..1261.5s): (!) emote over Ulrica, Ulrica steps 29px left
            {"emote": "ulrica", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"move": "ulrica", "to_pos": (555, 712), "speed": 12},  # center (609, 766)
            {"wait": 12},
            _say(dmap, "210007"),
            {"wait": 18},
            _say(dmap, "210008"),
            {"wait": 16},
            # Gap d8->d9: Ulrica steps back 29px right (still facing left)
            {"move": "ulrica", "to_pos": (584, 712), "speed": 12, "face_dir": False},
            {"wait": 12},
            _say(dmap, "210009"),
            {"wait": 18},
            # d10 (1274.73s): groan from offscreen east -> Heltich immediately turns right
            {"dir": "heltich", "facing": "right", "sync": True},
            _say(dmap, "210010"),
            {"wait": 12},
            # Gap d10->d11 (1275.7..1287.3s): both (!), Ulrica turns right, hold before pan east at 1277.0s
            {
                "parallel": [
                    {"dir": "ulrica", "facing": "right"},
                    {"emote": "heltich", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "ulrica", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"wait": 109},
            {
                "parallel": [
                    {"camera": {"to_pos": (1131, 800), "speed": 20}},
                    {"wait": 148},
                    {"move": "u_white", "to_pos": (1072, 774), "speed": 3},
                    {"move": "u_red", "to_pos": (1134, 889), "speed": 3},
                    {"move": "u_pink", "to_pos": (1244, 776), "speed": 3},
                    {"move": "u_knight", "to_pos": (1306, 832), "speed": 3},
                ]
            },
            {"bgm": "la107_event_emergency.acb", "fade": 0},
            {"wait": 147},
            {"camera": {"to_pos": (555, 800), "speed": 40}},
            {"wait": 54},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210011"),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 397750702 — 형의 설계서 [29775100 sm1, BGM 400321]
# ---------------------------------------------------------------------------

def build_scene_397750702_spec(
    scene_json: dict[str, Any],
    lid_s1_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 29),
        "start_dir": "down",
        "camera": {"pos": (582, 1677)},  # CV: fixed (581.5, 1677.2)
        "bgm": "la321_dungeon_machine1.acb",  # 400321
        "bgm_fade": 60,
        "fade_in": False,  # set Lid facing right before fade-in so pg.dir stays 0 (Gate 1 compliant)
        "fade_out": False,  # the workshop dialog panel remains visible until black
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": LID_S1_FILENAME},
        ],
        "extra_files": {
            LID_S1_FILENAME: lid_s1_png,
        },
        "actors": [
            _obj("lid", 200001, 30001, (461, 1503), allow_dir_row=True),  # center (515, 1557)
            _npc("killian", 200002, 100012200, (581, 1501), "left"),      # center (635, 1555)
        ],
        "steps": [
            {"dir": "lid", "facing": "right", "sync": True},
            # JP 1295..1361: the text panel is already up when the workshop appears.
            {"letterbox": True},
            {"wait": 10},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"wait": 16},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 18},
            # d2 (1303.2..1307.6s): Killian starts facing left, then turns down mid-d2 (~1304.5s)
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 75},
                    {"dir": "killian", "facing": "down"},
                ]
            },
            {"wait": 16},
            # Gap d2->d3 (1309.1..1310.9s): silence (...) over Lid while Killian remains facing down
            {"emote": "lid", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            # d3 (1312.0..1317.2s): Killian turns left back toward Lid mid-d3 (~1313.0s)
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 60},
                    {"dir": "killian", "facing": "left"},
                ]
            },
            {"wait": 16},
            # Gap d3->d4: Lid turns up looking toward Evan's workshop door
            {"dir": "lid", "facing": "up", "sync": True},
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 18},
            _say(dmap, "210005"),
            {"wait": 18},
            # Gap d5->d6: Lid turns right back to Killian
            {"dir": "lid", "facing": "right", "sync": True},
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 14},
            # Gap d7->d8 (1339.0s): Killian steps left 29px urgently
            {"move": "killian", "to_pos": (552, 1501), "speed": 15},  # center (606, 1555)
            {"wait": 10},
            _say(dmap, "210008"),
            {"wait": 16},
            # Gap d8->d9: Lid turns down sadly
            {"dir": "lid", "facing": "down", "sync": True},
            {"wait": 14},
            _say(dmap, "210009"),
            {"wait": 18},
            # d10 (1352.0..1358.7s): Lid stays facing down at start, turns right mid-d10 (~1353.3s)
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"wait": 78},
                    {"dir": "lid", "facing": "right"},
                ]
            },
            {"wait": 16},
            # Post-d10 (1359.5..1360.8s): Killian stays left until 1360.4s then turns right toward the exit
            {"wait": 74},
            {"dir": "killian", "facing": "right", "sync": True},
            {"wait": 16},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"letterbox": False},
        ],
    }


# ---------------------------------------------------------------------------
# 5. Scene 397750801 — 힘의 한계 [29775100 sm5, BGM 400304 -> 400321]
# ---------------------------------------------------------------------------

def build_scene_397750801_spec(
    scene_json: dict[str, Any],
    ulr_dead_png: bytes,
    hel_kneel_png: bytes,
    ulr_brk_png: bytes,
    hel_bat_png: bytes,
    laz_con_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (20, 14),
        "start_dir": "left",
        "camera": {"pos": (1188, 800)},  # CV: (1187.7, 800.3) -> pan L (552, 800) -> pan R (1188, 800)
        "bgm": "la304_dungeon_tower1.acb",  # 400304 -> switches to 400321 when Lazarov enters
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": ULRICA_DEAD_FILENAME},
            {"id": 30002, "name": HELTICH_KNEEL_FILENAME},
            {"id": 30003, "name": ULRICA_BRK_FILENAME},
            {"id": 30004, "name": HELTICH_BAT_FILENAME},
            {"id": 30005, "name": LAZ_CON_FILENAME},
        ],
        "extra_files": {
            ULRICA_DEAD_FILENAME: ulr_dead_png,
            HELTICH_KNEEL_FILENAME: hel_kneel_png,
            ULRICA_BRK_FILENAME: ulr_brk_png,
            HELTICH_BAT_FILENAME: hel_bat_png,
            LAZ_CON_FILENAME: laz_con_png,
        },
        "actors": [
            # Right-side cast (Ulrica berserk -> collapsed offscreen during left scene)
            native_pose("ulrica_brk", 200001, 30003, (1090, 682), visible=True),
            native_pose("ulrica_dead", 200002, 30001, (1128, 653), visible=False, layer=1),
            _npc("ur0_killed", 200003, 200101200, (1106, 791), "up", visible=True, anime_setting=1),
            _npc("ur1_pink", 200004, 200101300, (1297, 575), "left", anime_setting=1),
            _npc("ur2_white", 200005, 200101000, (1414, 692), "left", anime_setting=1),
            _npc("ur3_red", 200006, 200101200, (1356, 876), "left", anime_setting=1),
            _npc("ur4_white", 200007, 200101000, (1297, 933), "left", anime_setting=1),
            _npc("ur5_pink", 200008, 200101300, (1245, 994), "up", anime_setting=1),
            _npc("ur6_white", 200009, 200101000, (1099, 964), "up", anime_setting=1),
            # Left-side cast (Heltich casting fire -> standing -> Lazarov + console)
            native_pose("heltich_bat", 200010, 30004, (586, 635), visible=True),
            _npc("heltich", 200011, 100004000, (610, 545), "left", size=(58, 116), visible=False),
            native_pose("heltich_kneel", 200012, 30002, (1129, 623), visible=False),
            native_pose("heltich_bat_end", 200013, 30004, (1048, 607), visible=False),
            _npc("lazarov", 200014, 100002200, (120, 631), "right", visible=True),  # offscreen west
            _obj("laz_console", 200015, 30005, (416, 636), size=(58, 58), visible=False, layer=1),
            # 2 fire-blasted undead in front of Heltich
            _npc("ul_f1_pink", 200016, 200101300, (320, 609), "right", anime_setting=1),
            _npc("ul_f2_white", 200017, 200101000, (378, 723), "right", anime_setting=1),
            # JP 1369.5..1371.5: the two front walkers advance to just above the text box.
            _npc("ul_b1_white", 200018, 200101000, (554, 907), "up", anime_setting=1),
            _npc("ul_b2_pink", 200019, 200101300, (666, 939), "up", anime_setting=1),
            _npc("ul_b3_white", 200020, 200101000, (724, 1044), "up", anime_setting=1),
            _npc("ul_b4_pink", 200021, 200101300, (492, 1081), "up", anime_setting=1),
            _npc("ul_b5_red", 200022, 200101200, (608, 1102), "up", anime_setting=1),
            _npc("ul_b6_red", 200023, 200101200, (442, 1188), "right", anime_setting=1),
            _npc("ul_b7_white", 200024, 200101000, (668, 1212), "up", anime_setting=1),
            # 3 late reinforcing undead entering from left during ending (start offscreen west of cam 1188)
            _npc("ur7_red", 200025, 200101200, (730, 555), "right", visible=False, anime_setting=1),
            _npc("ur8_pink", 200026, 200101300, (760, 675), "right", visible=False, anime_setting=1),
            _npc("ur9_white", 200027, 200101000, (700, 789), "right", visible=False, anime_setting=1),
        ],
        "steps": [
            # Opening on right: Ulrica fighting undead (1363.85..1365.00s) -> pan west to Heltich (speed=40, 159f)
            {"wait": 102},
            {"camera": {"to_pos": (552, 800), "speed": 40}},
            # Offscreen swap on right side (dx=+608 >= 270 -> 0 Gate 1 flags): Ulrica collapses & ur0_killed gone
            {"hide": "ulrica_brk", "sync": False},
            {"show": "ulrica_dead", "sync": False},
            {"hide": "ur0_killed", "sync": True},
            {"wait": 15},
            # Heltich casts Fire Pillar (1367.9..1369.2s) destroying ul_f1 & ul_f2, then bottom horde advances (1369.5..1371.5s)
            {"se": 3},
            {
                "raw_cmd": {
                    "op": "play_bishamon",
                    "group": "2008",
                    "effect_id": 2008,
                    "name": "bm_2008_fire2_void.bmb",
                    "x": 400,
                    "y": 700,
                    "layer": 7,
                    "loop": 0,
                    "scale": 120,
                    "flag": 0,
                }
            },
            {"shake": {"power": 3, "speed": 4, "duration": 1}},
            {"fade": "out", "rgb": (255, 190, 90), "speed": 16, "layer": 3, "hold": 4},
            {"wait": 22},
            {"hide": "ul_f1_pink", "sync": False},
            {"hide": "ul_f2_white", "sync": True},
            {"fade": "in", "rgb": (255, 190, 90), "speed": 12, "layer": 3, "hold": 4},
            {"wait": 24},
            {"shake": "stop"},
            {"wait": 50},
            {
                "parallel": [
                    {"move": "ul_b1_white", "to_pos": (554, 809), "speed": 7, "face_dir": False},
                    {"move": "ul_b2_pink", "to_pos": (666, 838), "speed": 7, "face_dir": False},
                    {"move": "ul_b5_red", "to_pos": (608, 975), "speed": 7},
                    {"move": "ul_b6_red", "to_pos": (524, 1188), "speed": 7},
                    {"wait": 84},
                    {"swap_pose": ("heltich_bat", "heltich")},
                ]
            },
            {"wait": 16},
            {"dir": "heltich", "facing": "down", "sync": True},
            {"letterbox": True},
            {"wait": 14},
            _say(dmap, "210001"),
            {"wait": 14},
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 60},
                    {"bgm_fadeout": 90},
                ]
            },
            {"wait": 12},
            # Gap d2->d3 (1381.3..1384.0s): Lazarov walks in from offscreen west; Heltich turns left; BGM -> 400321
            {"bgm": "la321_dungeon_machine1.acb", "fade": 0},
            {
                "parallel": [
                    {"move": "lazarov", "to_pos": (376, 631), "speed": 18},  # center (430, 685)
                    {"wait": 45},
                    {"dir": "heltich", "facing": "left"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 16},
            # d6 (1398.5s): Lazarov reveals green oscilloscope console at (416, 636) while holding at (376, 631)
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 6},
                    {"show": "laz_console"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            _say(dmap, "210008"),
            {"wait": 16},
            # d9 (1417.0..1418.5s): Heltich charges left up to console (610 -> 433) while Lazarov steps back (376 -> 318)
            {
                "parallel": [
                    _say(dmap, "210009"),
                    {"wait": 4},
                    {"move": "heltich", "to_pos": (433, 545), "speed": 24},
                    {"wait": 18},
                    {"move": "lazarov", "to_pos": (318, 631), "speed": 12, "face_dir": False},
                ]
            },
            {"wait": 16},
            # JP 1424.1: turn back toward Ulrica as Lazarov points out the girl.
            {"dir": "heltich", "facing": "right", "sync": True},
            _say(dmap, "210010"),
            # Gap d10->d11 (1426.47..1429.20s = 164f): pan east immediately back to collapsed Ulrica (speed=40, 159f)
            {"camera": {"to_pos": (1188, 800), "speed": 40}},
            {"wait": 5},
            _say(dmap, "210011"),
            {"wait": 18},
            _say(dmap, "210012"),
            {"wait": 12},
            # Gap d12->d13 (1439.5..1442.3s): Heltich runs east from left side to Ulrica & kneels at y=512
            {"teleport": "heltich", "to_pos": (760, 512), "sync": True},  # offscreen west (dx=-428)
            {"dir": "heltich", "facing": "right", "sync": True},
            {"wait": 16},
            {"move": "heltich", "to_pos": (1126, 512), "speed": 24},
            {"dir": "heltich", "facing": "down", "sync": True},
            {"swap_pose": ("heltich", "heltich_kneel")},
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 18},
            _say(dmap, "210014"),
            {"wait": 18},
            _say(dmap, "210015"),
            {"wait": 18},
            _say(dmap, "210016"),
            {"wait": 18},
            _say(dmap, "210017"),
            {"wait": 14},
            # Gap d17->d18 (1476.6..1477.6s): (!) emote over kneeling Heltich
            {"emote": "heltich_kneel", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210018"),
            {"wait": 30},
            {"letterbox": False},
            # Post-d18 (1484.0..1494.3s = 618f): 3 new undead march in from offscreen west;
            # Heltich stands down @1486.3s -> left @1486.9s -> down @1488.3s -> left @1489.8s -> battle stance @1491.3s
            {"show": "ur7_red", "sync": False},
            {"show": "ur8_pink", "sync": False},
            {"show": "ur9_white", "sync": True},
            {
                "parallel": [
                    {"move": "ur7_red", "to_pos": (900, 555), "speed": 6},
                    {"move": "ur8_pink", "to_pos": (929, 675), "speed": 6},
                    {"move": "ur9_white", "to_pos": (870, 789), "speed": 6},
                    {"wait": 100},
                    {"swap_pose": ("heltich_kneel", "heltich")},
                    {"dir": "heltich", "facing": "down"},
                    {"wait": 14},
                    {"dir": "heltich", "facing": "left"},
                    {"wait": 114},
                    {"dir": "heltich", "facing": "down"},
                    {"wait": 90},
                    {"dir": "heltich", "facing": "left"},
                    {"wait": 90},
                    {"swap_pose": ("heltich", "heltich_bat_end")},
                ]
            },
            {"wait": 150},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 397750802 — 원군 [29775100 sm5 -> sm1 flashback -> sm5]
# ---------------------------------------------------------------------------

def build_scene_397750802_doc(
    scene_json: dict[str, Any],
    lid_s1_png: bytes,
    ulr_dead_png: bytes,
    hel_kneel_png: bytes,
    kil_axe_png: bytes,
    hel_bat_png: bytes,
    lid_dev_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 30001, "name": LID_S1_FILENAME},
        {"id": 30002, "name": ULRICA_DEAD_FILENAME},
        {"id": 30003, "name": HELTICH_KNEEL_FILENAME},
        {"id": 30004, "name": KILLIAN_AXE_FILENAME},
        {"id": 30005, "name": HELTICH_BAT_FILENAME},
        {"id": 30006, "name": LID_DEV_FILENAME},
    ]

    # Shared submap 5 actors (event_id >= 200002 because 200000=dir_p3 and 200001=dir_p1)
    sm5_actors = [
        # JP 1498/1588: keep Ulrica visible behind Heltich throughout the flashback.
        native_pose("ulrica_dead", 200002, 30002, (1044, 571), visible=True, layer=1),
        native_pose("heltich_kneel", 200003, 30003, (1052, 665), visible=True, layer=2),
        native_pose("heltich_bat_r", 200004, 30005, (1032, 642), visible=False, layer=2, revers=1),
        _npc("killian", 200005, 100012200, (600, 631), "right", visible=True),  # offscreen west (dx=-443)
        native_pose("killian_axe", 200006, 30004, (895, 625), visible=False, layer=2),
        _obj("lid_device", 200007, 30006, (901, 631), size=(58, 58), visible=False, layer=2),
        # 5 surviving undead (remain after double white flash & in Part 3)
        _npc("us1_top", 200008, 200101000, (1013, 461), "down", anime_setting=1),
        _npc("us2_left", 200009, 200101000, (792, 691), "right", anime_setting=1),
        _npc("us3_right", 200010, 200101200, (1245, 691), "left", anime_setting=1),
        _npc("us4_bl", 200011, 200101300, (847, 861), "up", anime_setting=1),
        _npc("us5_br", 200012, 200100120, (1175, 861), "up", anime_setting=1),
        # 5 flash-vanishing undead (disappear during double white flash at 1512s)
        _npc("uf1_ul", 200013, 200101200, (848, 526), "down", anime_setting=1),
        _npc("uf2_ur", 200014, 200100120, (1176, 526), "down", anime_setting=1),
        _npc("uf3_fl1", 200015, 200101300, (695, 561), "right", anime_setting=1),
        _npc("uf4_fl2", 200016, 200101200, (694, 826), "right", anime_setting=1),
        _npc("uf5_bot", 200017, 200101000, (1011, 906), "up", anime_setting=1),
    ]

    # --- Part 1: sm5 plateau (switch == 0, dlgs 210001..210004, BGM 400107) ---
    part1_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (18, 14),
        "start_dir": "down",
        "camera": {"pos": (1043, 836)},  # CV: fixed (1043.1, 835.7)
        "bgm": "la107_event_emergency.acb",  # 400107
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": sm5_actors,
        "steps": [
            {"wait": 12},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 10},
            # Gap d2->d3 (1504.80..1508.60s = 228f): (!) over Heltich, Killian runs in from offscreen west (speed=40)
            {
                "parallel": [
                    {"emote": "heltich_kneel", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"wait": 78},
                    {"move": "killian", "to_pos": (955, 631), "speed": 40},  # center (1009, 685)
                ]
            },
            {"wait": 61},
            {"dir": "killian", "facing": "left", "sync": True},
            # d3 (1508.6..1511.4s): Killian places Lid's prototype device at (901, 631)
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 120},
                    {"show": "lid_device"},
                ]
            },
            {"wait": 42},
            # Gap d3->d4 (1511.40..1518.27s = 412f): DOUBLE WHITE FLASH -> 5 undead vanish during flash #2 -> slow fade in -> device pops at 1517.0s
            {"se": 101},
            # The two white cuts start 30 ticks apart. Keep white through
            # the wait so the scene cannot reappear before the reveal.
            {"fade": "out", "rgb": (255, 255, 255), "speed": 255, "layer": 3, "hold": 18},
            {"wait": 13},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 255, "layer": 3, "hold": 0},
            {"wait": 14},
            {"se": 101},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 255, "layer": 3, "hold": 20},
            {"wait": 14},
            {"hide": "uf1_ul", "sync": False},
            {"hide": "uf2_ur", "sync": False},
            {"hide": "uf3_fl1", "sync": False},
            {"hide": "uf4_fl2", "sync": False},
            {"hide": "uf5_bot", "sync": True},
            # JP 1512.8..1514.2. The compiler already waits for all 85
            # reveal ticks. Only the interval until the device pops remains.
            {"fade": "in", "rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 0},
            {"wait": 162},
            # Device short-circuits in small orange puff & disappears (1517.0s)
            {"se": 3},
            {
                "raw_cmd": {
                    "op": "play_bishamon",
                    "group": "2008",
                    "effect_id": 2008,
                    "name": "atk_fire1_orange.bmb",
                    "x": 955,
                    "y": 685,
                    "layer": 7,
                    "loop": 0,
                    "scale": 55,
                    "flag": 0,
                }
            },
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 6},
                    {"hide": "lid_device"},
                ]
            },
            {"wait": 16},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 30},
            {"wait": 10},
            {"raw_cmd": {"op": "move_map", "map_id": 1, "x": 10, "y": 29, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # --- Part 2: sm1 flashback (switch == 0, dlgs 210005..210015, BGM 400321) ---
    fb_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 29),
        "start_dir": "down",
        "camera": {"pos": (582, 1677)},  # CV: fixed (581.5, 1677.2)
        "bgm": "la321_dungeon_machine1.acb",  # 400321
        "bgm_fade": 60,
        "fade_in": False,  # set lid_fb facing right before fade-in (Gate 1 pg.dir==0)
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _obj("lid_fb", 200001, 30001, (461, 1503), allow_dir_row=True),  # center (515, 1557)
            _npc("killian_fb", 200002, 100012200, (581, 1501), "left"),      # center (635, 1555)
        ],
        "steps": [
            {"dir": "lid_fb", "facing": "right", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 30},
            _say(dmap, "210005"),
            {"wait": 14},
            # d6: Killian steps left 29px (635 -> 606)
            {"move": "killian_fb", "to_pos": (552, 1501), "speed": 15},
            _say(dmap, "210006"),
            # Gap d6->d7 (1532.5..1533.4s): Lid stays right until 1533.1s, then turns down
            {"wait": 24},
            {"dir": "lid_fb", "facing": "down", "sync": True},
            {"wait": 24},
            _say(dmap, "210007"),
            {"wait": 16},
            # d8 (1541.2..1547.9s): Lid stays down at start, turns right mid-d8 (~1542.5s)
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 75},
                    {"dir": "lid_fb", "facing": "right"},
                ]
            },
            {"wait": 12},
            # Gap d8->d9 (1548.5..1550.5s): Killian turns right & starts leaving (552->638); Lid steps right (461->491)
            {
                "parallel": [
                    {"move": "killian_fb", "to_pos": (638, 1501), "speed": 18},  # center (692, 1555)
                    {"wait": 18},
                    {"move": "lid_fb", "to_pos": (491, 1503), "speed": 16},      # center (545, 1557)
                ]
            },
            _say(dmap, "210009"),
            {"wait": 14},
            # Gap d9->d10 (1554.0..1556.0s): Killian turns left + (?) emote + steps left (638->611)
            {"dir": "killian_fb", "facing": "left", "sync": True},
            {"emote": "killian_fb", "kind": "question", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"move": "killian_fb", "to_pos": (611, 1501), "speed": 14},  # center (665, 1555)
            {"wait": 10},
            _say(dmap, "210010"),
            {"wait": 16},
            _say(dmap, "210011"),
            # Gap d11->d12 (1563.2..1564.4s): Lid stays right until 1564.1s, then turns down modestly
            {"wait": 24},
            {"dir": "lid_fb", "facing": "down", "sync": True},
            {"wait": 24},
            _say(dmap, "210012"),
            {"wait": 16},
            # d13: Lid turns right looking up at Killian
            {"dir": "lid_fb", "facing": "right", "sync": True},
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 14},
            # Gap d14->d15: Killian steps left 29px (611 -> 581)
            {"move": "killian_fb", "to_pos": (581, 1501), "speed": 15},  # center (635, 1555)
            _say(dmap, "210015"),
            {"wait": 16},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 30},
            {"letterbox": False},
            {"wait": 10},
            {"raw_cmd": {"op": "set_switch", "switch_id": FLASHBACK_SWITCH_ID, "enable": 1}},
            {"sync": True},
            {"raw_cmd": {"op": "move_map", "map_id": 5, "x": 18, "y": 14, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # --- Part 3: sm5 plateau return (switch == 1, dlgs 210016..210018, BGM 400315) ---
    part3_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (18, 14),
        "start_dir": "down",
        "camera": {"pos": (1043, 836)},  # CV: fixed (1043.1, 835.7)
        "bgm": "la315_dungeon_mountains1.acb",  # 400315
        "bgm_fade": 60,
        "fade_in": False,  # hide vanished undead & place Killian while faded_out, then fade in
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": sm5_actors,
        "steps": [
            # Setup post-flash battlefield state while screen is black (faded_out == True -> 0 Gate 1 flags)
            {"hide": "uf1_ul", "sync": False},
            {"hide": "uf2_ur", "sync": False},
            {"hide": "uf3_fl1", "sync": False},
            {"hide": "uf4_fl2", "sync": False},
            {"hide": "uf5_bot", "sync": False},
            {"hide": "lid_device", "sync": False},
            {"teleport": "killian", "to_pos": (955, 631), "sync": False},
            {"dir": "killian", "facing": "left", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 30},
            {"wait": 16},
            # Killian draws his double-blade axe stance (1586.2s)
            {"se": 3},
            {"swap_pose": ("killian", "killian_axe")},
            {"wait": 14},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210016"),
            {"wait": 18},
            # Gap d16->d17 (1593.0..1596.5s): Heltich rises from kneel into battle stance facing right
            {"swap_pose": ("heltich_kneel", "heltich_bat_r")},
            {"wait": 24},
            _say(dmap, "210017"),
            {"wait": 18},
            _say(dmap, "210018"),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 20},
            {"bgm_fadeout": 60},
            # Reset switch before end_scene so replays work cleanly
            {"raw_cmd": {"op": "set_switch", "switch_id": FLASHBACK_SWITCH_ID, "enable": 0}},
        ],
    }

    _, txt1, tel_bytes, doc1 = ebc.compile_scene_spec(part1_spec)
    _, txt_fb, _, doc_fb = ebc.compile_scene_spec(fb_spec)
    _, txt3, _, doc3 = ebc.compile_scene_spec(part3_spec)

    m5_p1 = next(m for m in doc1["maps"] if m["map_id"] == 5)
    dir_p1 = m5_p1["events"][0]
    dir_p1["event_id"] = 200001
    dir_p1["pages"][0]["switches"] = [{"switch_id": FLASHBACK_SWITCH_ID, "enable": 0}]
    dir_p1["pages"][0]["script"] = [c for c in dir_p1["pages"][0]["script"] if c["op"] != "end_scene"]

    m1_fb = next(m for m in doc_fb["maps"] if m["map_id"] == 1)
    dir_fb = m1_fb["events"][0]
    dir_fb["event_id"] = 200000
    dir_fb["pages"][0]["switches"] = [{"switch_id": FLASHBACK_SWITCH_ID, "enable": 0}]
    dir_fb["pages"][0]["script"] = [c for c in dir_fb["pages"][0]["script"] if c["op"] != "end_scene"]

    m5_p3 = next(m for m in doc3["maps"] if m["map_id"] == 5)
    dir_p3 = m5_p3["events"][0]
    dir_p3["event_id"] = 200000
    dir_p3["pages"][0]["switches"] = [{"switch_id": FLASHBACK_SWITCH_ID, "enable": 1}]

    merged_maps = []
    for m in doc1["maps"]:
        if m["map_id"] == 5:
            merged_maps.append({
                "map_id": 5,
                "width": m["width"],
                "height": m["height"],
                "events": [dir_p3, dir_p1] + m5_p1["events"][1:],
            })
        elif m["map_id"] == 1:
            merged_maps.append({
                "map_id": 1,
                "width": m["width"],
                "height": m["height"],
                "events": m1_fb["events"],
            })
        else:
            merged_maps.append(m)

    all_lines = (
        [ln for ln in txt1.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt_fb.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt3.decode("utf-8").split("\r\n") if ln]
    )
    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": 5,
        "start_x": 18,
        "start_y": 14,
        "start_dir": ebc.DIR_DOWN,
        "extra_resources": extra_res,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
        "extra_files": {
            LID_S1_FILENAME: lid_s1_png,
            ULRICA_DEAD_FILENAME: ulr_dead_png,
            HELTICH_KNEEL_FILENAME: hel_kneel_png,
            KILLIAN_AXE_FILENAME: kil_axe_png,
            HELTICH_BAT_FILENAME: hel_bat_png,
            LID_DEV_FILENAME: lid_dev_png,
        },
    }


# ---------------------------------------------------------------------------
# Roundtrip + TOC Sort + Gate 1 Transition Verifier
# ---------------------------------------------------------------------------

def verify_cpk_roundtrip(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
) -> dict[str, Any]:
    ebc.fix_cpk_toc_sort(cpk_path)
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpk_path}")
    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    if ebc.compile_event_bin(doc) != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_dims = {pfn: Image.open(io.BytesIO(files[pfn])).size for pfn in expected_pngs}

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

    if not has_end_scene:
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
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

    scenes_by_id = load_part_b_dialogues()

    # Build/extract sprite assets
    lid_s1_raw = extract_file_from_cpk(JP_PACK / "map_common.cpk", "map_character5.png")
    lid_s1_png = build_775_walk_sheet(lid_s1_raw, first_row=16)
    std_poses = extract_video_special_poses()  # byte-identical to stdmap CPKs -> zero TextureCache collision
    part_b_poses = extract_part_b_sprites()

    sub_297751 = ebc.load_submaps_from_map_cpk(MAP_297751_CPK)
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("397750601", build_scene_397750601_doc(scenes_by_id["397750601"]), TEMPLATE_5FILE,
         [cell_775.BARS, cell_775.FLOOR], [2, 3]),
        ("397750602", build_scene_397750602_spec(scenes_by_id["397750602"]), TEMPLATE_3FILE, [], [1]),
        ("397750701", build_scene_397750701_spec(scenes_by_id["397750701"]), TEMPLATE_3FILE, [], [4]),
        ("397750702", build_scene_397750702_spec(scenes_by_id["397750702"], lid_s1_png), TEMPLATE_4FILE, [LID_S1_FILENAME], [1]),
        (
            "397750801",
            build_scene_397750801_spec(
                scenes_by_id["397750801"],
                std_poses[ULRICA_DEAD_FILENAME],
                std_poses[HELTICH_KNEEL_FILENAME],
                part_b_poses[ULRICA_BRK_FILENAME],
                part_b_poses[HELTICH_BAT_FILENAME],
                part_b_poses[LAZ_CON_FILENAME],
            ),
            TEMPLATE_8FILE,
            [ULRICA_DEAD_FILENAME, HELTICH_KNEEL_FILENAME, ULRICA_BRK_FILENAME, HELTICH_BAT_FILENAME, LAZ_CON_FILENAME],
            [5],
        ),
        (
            "397750802",
            build_scene_397750802_doc(
                scenes_by_id["397750802"],
                lid_s1_png,
                std_poses[ULRICA_DEAD_FILENAME],
                std_poses[HELTICH_KNEEL_FILENAME],
                std_poses[KILLIAN_AXE_FILENAME],
                part_b_poses[HELTICH_BAT_FILENAME],
                part_b_poses[LID_DEV_FILENAME],
            ),
            TEMPLATE_9FILE,
            [
                LID_S1_FILENAME,
                ULRICA_DEAD_FILENAME,
                HELTICH_KNEEL_FILENAME,
                KILLIAN_AXE_FILENAME,
                HELTICH_BAT_FILENAME,
                LID_DEV_FILENAME,
            ],
            [5, 1],
        ),
    ]

    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, sub_297751, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 6 AREA-775 CUSTOM-B CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 transition flags).")


if __name__ == "__main__":
    main()
