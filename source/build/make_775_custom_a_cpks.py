#!/usr/bin/env python3
"""Compile Area 775 custom-map Part A scenes (397750103, 397750104, 397750201, 397750302, 397750401, 397750402, 397750501).

Reads (read-only):
  - translations/story-reconstruct/775_s1_s2_dialogues.json
  - translations/story-reconstruct/775_s3_s4_dialogues.json
  - translations/story-reconstruct/775_s5_s6_dialogues.json
  - build/out/story_reconstruct/775/29775100.cpk (custom base map, 6 submaps 0..5)
  - build/out/story_reconstruct/775/videos/jp_full_kwwSIxxOpVY.mp4 (30fps JP reference)
  - Genuine JP assets in D:/Downloads/ffbejpdata/ffbejpdata/ (map_common.cpk, clean CPK templates)

Outputs (under build/out/story_reconstruct/775/):
  - 397750103.cpk (sm0 dead_tree_valley, BGM 400302 -> 400304, 14 dialogues)
  - 397750104.cpk (sm0 dead_tree_valley, BGM 400301, 7 dialogues)
  - 397750201.cpk (sm1 evan_workshop_and_reddoor, BGM 400303, 12 dialogues)
  - 397750302.cpk (sm2 military_crane_lab, BGM 400321, 12 dialogues)
  - 397750401.cpk (sm1 evan_workshop_and_reddoor, BGM 400321 -> 400304, 18 dialogues)
  - 397750402.cpk (sm3 prison_cell_block left cell, BGM 400306, 20 dialogues)
  - 397750501.cpk (sm3 right cell BGM 400311 -> telop '며칠 후' -> sm1 BGM 400205, 13 dialogues)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_775_custom_a_cpks.py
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
from PIL import Image, ImageDraw, ImageFont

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
    native_pose,
    KILLIAN_AXE_FILENAME,
)
from make_775_custom_b_cpks import (  # noqa: E402
    LID_S1_FILENAME,
    TEMPLATE_9FILE,
)

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "775"
MAP_297751_CPK = OUT_DIR / "29775100.cpk"
JP_VIDEO = OUT_DIR / "videos" / "jp_full_kwwSIxxOpVY.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8, all PNG slots 16 chars)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 3 event files + 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots
TEMPLATE_7FILE = JP_PACK / "132010902.cpk"  # 3 event files + 4 PNG slots

# Unique CCTextureCache-safe PNG filenames (<= 16 chars; shared names are byte-identical to stdmap/custom_b)
CAGE_201_FILENAME = "cg201_775a.png"      # 116x116 workbench pouch + green device (201)
CAGE_401_FILENAME = "cg401_775a.png"      # 116x116 workbench notes + scroll + green device (401)
CAGE_501_FULL_FILENAME = "cg501f_775a.png"  # 116x116 workbench blueprints + green device (501)
CAGE_501_BARE_FILENAME = "cg501b_775a.png"  # 116x116 workbench blueprints only after Evan hides device (501)
TELOP_501_FILENAME = "telop_775a.png"     # 640x96 crisp white '며칠 후' black-screen intermission telop (501)

TELOP_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
    Path(r"C:\Windows\Fonts\malgun.ttf"),
    Path(r"C:\Windows\Fonts\NotoSansKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
)

# Portrait crop geometry of jp_full_kwwSIxxOpVY.mp4 (1280x720 @ 30fps)
CROP_X0, CROP_X1 = 432, 848
VID_SCALE = 0.65
WORLD_W, WORLD_H = 640.0, 1136.0
ACTOR_SCALE = 1.86

# Fixed world anchor for 116x116 workbench overlay on sm1 (116 * 1.86 = 215.76 world px -> [310..526] x [536..752])
CAGE_WORLD_X0, CAGE_WORLD_Y0 = 310, 536

TELLERS_KO: dict[str, tuple[int, str]] = {
    "리드": (300000, "리드"),
    "울리카": (300002, "울리카"),
    "헬틱": (300003, "헬틱"),
    "에반": (300004, "에반"),
    "킬리언": (300005, "킬리언"),
    "???": (300010, "???"),
    "무기 개발자": (300011, "무기 개발자"),
    "병사": (300012, "병사"),
}


# ---------------------------------------------------------------------------
# Sprite & telop builders (deterministic from JP video + 29775100.cpk)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def render_telop_ko_bytes(text: str = "며칠 후") -> bytes:
    """Render 640x96 clean white Gothic Korean telop matching JP black-screen '数日後'."""
    w, h, s = 640, 96, 2
    sw, sh = w * s, h * s
    font_path = next((p for p in TELOP_FONT_CANDIDATES if p.is_file()), None)
    if font_path is None:
        raise FileNotFoundError("No Korean TTF font found for telop rendering")
    font = ImageFont.truetype(str(font_path), 40 * s)

    img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (sw - tw) // 2 - bb[0]
    ty = (sh - th) // 2 - bb[1]
    # Subtle dark edge for readability + crisp white text
    for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
        draw.text((tx + ox, ty + oy), text, font=font, fill=(0, 0, 0, 180))
    draw.text((tx, ty), text, font=font, fill=(248, 248, 248, 255))
    out_img = img.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    out_img.save(buf, format="PNG")
    return buf.getvalue()


def extract_part_a_sprites() -> dict[str, bytes]:
    """Extract Part-A sm1 workbench overlays (201, 401, 501 full & bare) aligned to (CAGE_WORLD_X0, CAGE_WORLD_Y0)."""
    from story_backgrounds.linked_775 import capture_map
    sm1_bgr, _ = vst.render_submap_reference(capture_map(MAP_297751_CPK), JP_PACK / "map_common.cpk", target_map_id=1)
    cap = cv2.VideoCapture(str(JP_VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(f"JP reference video not found: {JP_VIDEO}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)

    def _med(ts: list[float]) -> np.ndarray:
        frs = []
        for t in ts:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(float(t) * fps)))
            ok, raw = cap.read()
            if ok:
                frs.append(raw[:, CROP_X0:CROP_X1])
        return np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)

    def _extract_cage_116(
        ts: list[float],
        cam_x: float,
        cam_y: float,
        interior_world: tuple[float, float, float, float],
        diff_thr: int = 34,
        min_cc_area: int = 45,
    ) -> np.ndarray:
        med = _med(ts)
        lw, tw = cam_x - WORLD_W / 2.0, cam_y - WORLD_H / 2.0
        M = np.float32([[VID_SCALE, 0, -lw * VID_SCALE], [0, VID_SCALE, -tw * VID_SCALE]])
        bg = cv2.warpAffine(sm1_bgr, M, (CROP_X1 - CROP_X0, 720), flags=cv2.INTER_AREA)

        # Sample the exact 116x116 sprite world rectangle [CAGE_WORLD_X0..+215.76] x [CAGE_WORLD_Y0..+215.76]
        span_w = 116.0 * ACTOR_SCALE
        # Map sprite pixel (sx, sy) -> video pixel (vx, vy)
        xs_w = CAGE_WORLD_X0 + (np.arange(116, dtype=np.float32) + 0.5) * ACTOR_SCALE
        ys_w = CAGE_WORLD_Y0 + (np.arange(116, dtype=np.float32) + 0.5) * ACTOR_SCALE
        vx = (xs_w - lw) * VID_SCALE
        vy = (ys_w - tw) * VID_SCALE
        map_x, map_y = np.meshgrid(vx, vy)
        fc = cv2.remap(med, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        bc = cv2.remap(bg, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)

        diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
        mask = (diff > diff_thr).astype(np.uint8) * 255
        # Restrict strictly to workbench interior so cage grating frame noise is excluded
        ix0, iy0, ix1, iy1 = interior_world
        wx_grid, wy_grid = np.meshgrid(xs_w, ys_w)
        in_box = (wx_grid >= ix0) & (wx_grid <= ix1) & (wy_grid >= iy0) & (wy_grid <= iy1)
        mask = np.where(in_box, mask, 0).astype(np.uint8)

        k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k3)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k3)
        n, lbl, st, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8))
        clean = np.zeros_like(mask)
        for ci in range(1, n):
            if st[ci, cv2.CC_STAT_AREA] >= min_cc_area:
                clean[lbl == ci] = 255
        # Fill interior holes inside solid white paper/console rectangles
        contours, _ = cv2.findContours(clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(clean, contours, -1, 255, thickness=cv2.FILLED)

        rgb = cv2.cvtColor(fc, cv2.COLOR_BGR2RGB)
        return np.dstack([rgb, clean])

    cg201 = _extract_cage_116([272.0, 275.0, 280.0, 285.0, 292.0], 638.5, 835.7, (358, 650, 480, 742), diff_thr=34, min_cc_area=40)
    cg401 = _extract_cage_116([625.0, 630.0, 635.0, 645.0, 652.0], 581.5, 1009.5, (365, 595, 485, 742), diff_thr=34, min_cc_area=40)
    cg501f = _extract_cage_116([917.5, 919.5, 921.5, 924.0, 926.5], 552.3, 800.3, (365, 540, 485, 746), diff_thr=34, min_cc_area=35)
    cg501b = _extract_cage_116([940.0, 944.0, 948.0, 952.0, 954.5], 552.3, 800.3, (365, 540, 485, 746), diff_thr=34, min_cc_area=35)

    cap.release()
    return {
        CAGE_201_FILENAME: _png_bytes(cg201),
        CAGE_401_FILENAME: _png_bytes(cg401),
        CAGE_501_FULL_FILENAME: _png_bytes(cg501f),
        CAGE_501_BARE_FILENAME: _png_bytes(cg501b),
        TELOP_501_FILENAME: render_telop_ko_bytes("며칠 후"),
    }


def load_part_a_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("775_s1_s2_dialogues.json", "775_s3_s4_dialogues.json", "775_s5_s6_dialogues.json"):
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
# 1. Scene 397750103 — 군의 남자 [29775100 sm0, BGM 400302 -> 400304]
# ---------------------------------------------------------------------------

def build_scene_397750103_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},  # CV: fixed (552.3, 800.3)
        "bgm": "la302_dungeon_forest1.acb",  # 400302 -> switches to 400304 at 215s
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            # Heltich (58x116): opaque center offset (+53, +156); visual center (517, 475) -> pos (464, 319)
            _npc("heltich", 200001, 100004000, (464, 319), "down", size=(58, 116)),
            # Ulrica (58x58): visual center (606, 771) -> pos (553, 718)
            _npc("ulrica", 200002, 100003900, (553, 718), "down"),
            # Killian (58x58): spawns offscreen east (dx=+348 >= 300), walks to visual center (670, 600) -> pos (617, 547)
            _npc("killian", 200003, 100012200, (900, 547), "left"),
        ],
        "steps": [
            {"wait": 90},
            # Opening (131.1..133.2s): silence (...) emote over Ulrica
            {"emote": "ulrica", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 60},
            {"letterbox": True},
            {"wait": 10},
            # d1 (134.0..139.3s): Heltich walks right+down from (464, 319) to (492, 408) [visual (545, 564)]
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"move": "heltich", "to_pos": (492, 319), "speed": 15},
                    {"wait": 18},
                    {"move": "heltich", "to_pos": (492, 408), "speed": 15},
                ]
            },
            {"wait": 14},
            # Gap d1->d2 (139.7..141.5s): (!) emote over Ulrica, Ulrica turns up toward Heltich
            {"emote": "ulrica", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            {"dir": "ulrica", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 10},
            # Gap d3->d4 (152.3..155.8s): (!) over Heltich, Heltich turns right; Ulrica turns right as Killian approaches
            {"wait": 24},
            {"emote": "heltich", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            {"dir": "heltich", "facing": "right", "sync": True},
            {"wait": 24},
            {
                "parallel": [
                    {"move": "killian", "to_pos": (617, 547), "speed": 26},
                    {"wait": 28},
                    {"dir": "ulrica", "facing": "right"},
                ]
            },
            {"wait": 10},
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 30},
                    {"dir": "ulrica", "facing": "up"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210005"),
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 18},
            # d7 (173.6..177.6s): Killian looks down toward Ulrica, then turns left back to Heltich at d8
            {"dir": "killian", "facing": "down", "sync": True},
            _say(dmap, "210007"),
            {"wait": 18},
            {"dir": "killian", "facing": "left", "sync": True},
            _say(dmap, "210008"),
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 16},
            # d10 (189.5..193.6s): Heltich turns down early (~190.1s), Killian turns down mid-line (~191.0s)
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"wait": 40},
                    {"dir": "heltich", "facing": "down"},
                    {"wait": 55},
                    {"dir": "killian", "facing": "down"},
                ]
            },
            {"wait": 14},
            # d11 (195.6..200.9s): Ulrica backs away south 58px facing up
            {
                "parallel": [
                    {"move": "ulrica", "to_pos": (553, 776), "speed": 15, "face_dir": False},
                    _say(dmap, "210011"),
                ]
            },
            {"wait": 16},
            # d12 (201.9..206.0s): Killian turns left; Heltich turns right ~1s into d12; BGM 400302 fades out
            {"dir": "killian", "facing": "left", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 60},
                    {"dir": "heltich", "facing": "right"},
                    {"wait": 30},
                    {"bgm_fadeout": 60},
                ]
            },
            {"wait": 12},
            # d13 (206.6..211.5s): Heltich turns down ~0.6s into d13 then walks south to Ulrica's side (492, 555)
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 36},
                    {"dir": "heltich", "facing": "down"},
                    {"wait": 55},
                    {"move": "heltich", "to_pos": (492, 555), "speed": 20},
                ]
            },
            {"wait": 18},
            # Gap d13->d14 (212.5..214.8s): monster roar SFX + simultaneous (!) over all three, BGM -> 400304
            {"se": 3},
            {
                "parallel": [
                    {"emote": "heltich", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "ulrica", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "killian", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 65},
            {"dir": "ulrica", "facing": "down", "sync": True},
            {"wait": 16},
            {"dir": "killian", "facing": "down", "sync": True},
            {"bgm": "la304_dungeon_tower1.acb", "fade": 0},
            {"wait": 6},
            _say(dmap, "210014"),
            {"wait": 18},
            {"letterbox": False},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 397750104 — 도망치는 두 사람 [29775100 sm0, BGM 400301]
# ---------------------------------------------------------------------------

def build_scene_397750104_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 20),
        "start_dir": "down",
        "camera": {"pos": (552, 1179)},  # CV: fixed (552.3, 1178.8)
        "bgm": "la301_dungeon_temple1.acb",  # 400301
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            # Ulrica (58x58): visual (489, 1062) -> pos (436, 1009)
            _npc("ulrica", 200001, 100003900, (436, 1009), "down"),
            # Heltich (58x116): visual (608, 998) -> pos (555, 842)
            _npc("heltich", 200002, 100004000, (555, 842), "left", size=(58, 116)),
            # The camera starts at y=610. Keep the entire 108-pixel sprite north of it.
            _npc("killian", 200003, 100012200, (493, 486), "down", visible=False),
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 14},
            # Gap d1->d2 (228.5..229.8s): (!) emote over Ulrica, Ulrica turns right toward Heltich
            {"emote": "ulrica", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 36},
            {"dir": "ulrica", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            # d4 + Gap d4->d5 (237.9..248.5s): Heltich starts running east near end of d4, Ulrica follows; Killian enters from north
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 115},
                    {"move": "heltich", "to_pos": (900, 842), "speed": 30},
                    {"wait": 28},
                    {"move": "ulrica", "to_pos": (900, 1009), "speed": 32},
                ]
            },
            {"hide": "heltich", "sync": False},
            {"hide": "ulrica", "sync": True},
            # Start the walk earlier by its extra offscreen distance (114 px at 156 px/s).
            {"wait": 46},
            {"show": "killian", "sync": False},
            {"move": "killian", "to_pos": (493, 955), "speed": 26},
            {"wait": 16},
            # d5 (248.5..253.9s): Killian starts down -> glances left -> glances right -> back down
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 24},
                    {"dir": "killian", "facing": "left"},
                    {"wait": 48},
                    {"dir": "killian", "facing": "right"},
                    {"wait": 55},
                    {"dir": "killian", "facing": "down"},
                ]
            },
            {"wait": 16},
            # d6 (254.6..258.5s): Killian turns down pondering
            {"dir": "killian", "facing": "down", "sync": True},
            _say(dmap, "210006"),
            {"wait": 16},
            # d7 (259.1..265.6s): Killian turns right toward the path to Dilmagia
            {"dir": "killian", "facing": "right", "sync": True},
            _say(dmap, "210007"),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 397750201 — 소문난 기술자 [29775100 sm1, BGM 400303]
# ---------------------------------------------------------------------------

def build_scene_397750201_spec(
    scene_json: dict[str, Any],
    lid_s1_png: bytes,
    cage_201_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (11, 14),
        "start_dir": "down",
        "camera": {"pos": (638, 836)},  # CV: fixed (638.5, 835.7)
        "bgm": "la303_dungeon_cave1.acb",  # 400303
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": False,
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": LID_S1_FILENAME},
            {"id": 30002, "name": CAGE_201_FILENAME},
        ],
        "extra_files": {
            LID_S1_FILENAME: lid_s1_png,
            CAGE_201_FILENAME: cage_201_png,
        },
        "actors": [
            # Workbench prop (pouch + mysterious green-screen device)
            _obj("cage_prop", 200001, 30002, (CAGE_WORLD_X0, CAGE_WORLD_Y0), size=(116, 116), visible=True, layer=1),
            # Evan (58x58): visual (548, 688) -> pos (495, 635)
            _npc("evan", 200002, 100002500, (495, 635), "right"),
            # Ulrica (58x58): visual (606, 626) -> pos (553, 573)
            _npc("ulrica", 200003, 100003900, (553, 573), "down"),
            # Heltich (58x116): visual (666, 686) -> pos (613, 530)
            _npc("heltich", 200004, 100004000, (613, 530), "left", size=(58, 116)),
            # JP 270s: the doorway is visible before the panel rises. Lid enters only after d6.
            _obj("lid", 200005, 30001, (557, 1310), visible=False, allow_dir_row=True),
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 14},
            # Gap d4->d5 (289.3..290.6s): silence (...) emote over Evan
            {"emote": "evan", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            _say(dmap, "210005"),
            {"wait": 16},
            _say(dmap, "210006"),
            # Gap d6->d7 (298.4..300.8s): Lid sprints through offscreen margin to y=1050 then walks north to (557, 809)
            {"show": "lid", "sync": False},
            {"move": "lid", "to_pos": (557, 1050), "speed": 150},
            {"move": "lid", "to_pos": (557, 809), "speed": 32},
            {"wait": 36},
            {"dir": "evan", "facing": "down", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 24},
                    {"dir": "heltich", "facing": "down"},
                ]
            },
            {"wait": 12},
            # Gap d7->d8 (306.0..308.4s): (!) emote over Lid, Lid turns left & runs over to workbench at (384, 809) facing up
            {"dir": "lid", "facing": "left", "sync": True},
            {"emote": "lid", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 36},
            {"move": "lid", "to_pos": (384, 809), "speed": 24},
            {"dir": "lid", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210008"),
            {"wait": 14},
            # d9 (313.4..317.3s): Evan steps south 29px toward Lid (495, 664) [visual (548, 717)]
            {
                "parallel": [
                    {"move": "evan", "to_pos": (495, 664), "speed": 14},
                    _say(dmap, "210009"),
                ]
            },
            {"wait": 12},
            # Gap d9->d10 (318.0..319.3s): anger emote over Lid (Lid remains facing up through d10, turns down mid-d11)
            {"emote": "lid", "kind": "anger", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 36},
            _say(dmap, "210010"),
            {"wait": 16},
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"wait": 60},
                    {"dir": "lid", "facing": "down"},
                ]
            },
            {"wait": 16},
            # Gap d11->d12 (331.4..334.6s): Lid walks offscreen west (dx=-438 <= -300); Heltich turns left, Evan turns right in d12
            {"move": "lid", "to_pos": (200, 809), "speed": 26},
            {"hide": "lid", "sync": True},
            {"wait": 24},
            {"dir": "heltich", "facing": "left", "sync": True},
            {"wait": 12},
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 24},
                    {"dir": "evan", "facing": "right"},
                ]
            },
            {"wait": 20},
            {"wait": 16},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"letterbox": False},
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 397750302 — 개발장의 전언 [29775100 sm2, BGM 400321]
# ---------------------------------------------------------------------------

def build_scene_397750302_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 14),
        "start_dir": "right",
        "camera": {"pos": (552, 806)},  # CV: fixed (552.3, 806.5)
        "bgm": "la321_dungeon_machine1.acb",  # 400321
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": False,  # manual fade-out runs in parallel with Killian's exit for exact post-dlg pacing
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            # Killian (58x58): visual (459, 693) -> pos (406, 640)
            _npc("killian", 200001, 100012200, (406, 640), "right"),
            # Researcher top (58x58): visual (577, 638) -> pos (524, 585)
            _npc("res_top", 200002, 200103200, (524, 585), "left"),
            # Researcher bottom (58x58): visual (548, 755) -> pos (495, 702)
            _npc("res_bot", 200003, 200103200, (495, 702), "left"),
            # The full 58px sprite at 186% must clear the west edge (x=232).
            _npc("soldier", 200004, 200100160, (118, 500), "right"),
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 12},
            # Gap d3->d4 (564.3..568.8s): researchers return to stations; soldier enters late from west at y=500 then steps south to (407, 524)
            {
                "parallel": [
                    {"wait": 12},
                    # JP 565s: clear the bench to the north before walking east.
                    # The 108px sprite ends at y=632, above the rear edge at y=640.
                    {"move": "res_top", "to_pos": (524, 524), "speed": 21},
                    {"wait": 16},
                    {"move": "res_bot", "to_pos": (553, 702), "speed": 15},
                    {"wait": 16},
                    {"move": "res_top", "to_pos": (611, 524), "speed": 22},
                    # Keep the soldier's entrance on the same tick.
                    {"wait": 69},
                    {"move": "soldier", "to_pos": (407, 500), "speed": 24},
                ]
            },
            {"move": "soldier", "to_pos": (407, 524), "speed": 20},
            {"dir": "res_top", "facing": "down", "sync": False},
            {"dir": "res_bot", "facing": "right", "sync": False},
            {"dir": "soldier", "facing": "down", "sync": True},
            {"wait": 8},
            # d4 (568.8..571.6s): Killian turns up toward soldier right as soldier addresses him
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 24},
                    {"dir": "killian", "facing": "up"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210005"),
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            # d8 (585.3..589.5s): soldier turns left mid-line ("あっ、でも……") recalling the rumor
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 70},
                    {"dir": "soldier", "facing": "left"},
                ]
            },
            {"wait": 16},
            {"dir": "soldier", "facing": "down", "sync": True},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            _say(dmap, "210011"),
            {"wait": 14},
            # Gap d11->d12 (605.5..608.0s): silence (...) emote over Killian
            {"emote": "killian", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dmap, "210012"),
            {"wait": 14},
            {"letterbox": False},
            {"wait": 14},
            # Post d12 (613.8..617.0s): soldier steps north aside to y=430, Killian waits then walks up & exits west in parallel with fade-out
            {"move": "soldier", "to_pos": (407, 430), "speed": 18},
            {"dir": "soldier", "facing": "down", "sync": True},
            {"wait": 165},
            {"move": "killian", "to_pos": (406, 524), "speed": 22},
            {
                "parallel": [
                    {"move": "killian", "to_pos": (190, 524), "speed": 20},
                    {"wait": 20},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
                ]
            },
            {"hide": "killian", "sync": True},
        ],
    }


# ---------------------------------------------------------------------------
# 5. Scene 397750401 — 예기치 못한 재회 [29775100 sm1, BGM 400321 -> 400304]
# ---------------------------------------------------------------------------

def build_scene_397750401_spec(
    scene_json: dict[str, Any],
    kil_axe_png: bytes,
    cage_401_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 17),
        "start_dir": "down",
        "camera": {"pos": (582, 1010)},  # CV: fixed (581.5, 1009.5)
        "bgm": "la321_dungeon_machine1.acb",  # 400321 -> 400304 at 709s
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": False,
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": KILLIAN_AXE_FILENAME},
            {"id": 30002, "name": CAGE_401_FILENAME},
        ],
        "extra_files": {
            KILLIAN_AXE_FILENAME: kil_axe_png,
            CAGE_401_FILENAME: cage_401_png,
        },
        "actors": [
            # Workbench notes + scroll + green device
            _obj("cage_prop", 200001, 30002, (CAGE_WORLD_X0, CAGE_WORLD_Y0), size=(116, 116), visible=True, layer=1),
            # Evan (58x58): visual (537, 861) -> pos (484, 808)
            _npc("evan", 200002, 100002500, (484, 808), "down"),
            # Heltich (58x116): visual (490, 998) -> pos (437, 842)
            _npc("heltich", 200003, 100004000, (437, 842), "up", size=(58, 116)),
            # Ulrica (58x58): visual (575, 1032) -> pos (522, 979)
            _npc("ulrica", 200004, 100003900, (522, 979), "up"),
            # The lower entrance is visible before the panel rises (JP 623..624s).
            _npc("killian", 200005, 100012200, (610, 1480), "up", visible=False),
            # The native drawing includes the axe to the left of Killian's body.
            native_pose("killian_axe", 200006, 30001, (436, 797), visible=False),
        ],
        "steps": [
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            # Gap d1->d2 (630.5s): Evan turns up looking back at the workbench device
            {"dir": "evan", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210002"),
            # Gap d2->d3 (637.0..642.1s): Killian sprints through offscreen margin to y=1140 then walks north+left to (583, 837)
            {"show": "killian", "sync": False},
            {"move": "killian", "to_pos": (610, 1140), "speed": 65},
            {"move": "killian", "to_pos": (610, 837), "speed": 26},
            {"move": "killian", "to_pos": (583, 837), "speed": 24},
            {"wait": 10},
            # d3 (642.1..648.7s): Evan turns right noticing Killian; Killian turns down greeting Heltich & Ulrica
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 45},
                    {"dir": "evan", "facing": "right"},
                    {"wait": 35},
                    {"dir": "killian", "facing": "down"},
                ]
            },
            {"wait": 14},
            # d4 (649.6..652.5s): Killian turns left mid-line (~650.3s) answering Evan
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 42},
                    {"dir": "killian", "facing": "left"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 12},
            # Gap d5->d6 (656.2..658.4s): Heltich steps north 34px -> (437, 808) & faces right
            {"move": "heltich", "to_pos": (437, 808), "speed": 15},
            {"dir": "heltich", "facing": "right", "sync": True},
            {"wait": 10},
            # d6 (658.5..661.3s): Evan turns down toward Heltich mid-line (~659.4s)
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 55},
                    {"dir": "evan", "facing": "down"},
                ]
            },
            {"wait": 14},
            # d7 (662.3..665.7s): Evan turns right (~662.8s); Killian turns down (~663.5s)
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 30},
                    {"dir": "evan", "facing": "right"},
                    {"wait": 40},
                    {"dir": "killian", "facing": "down"},
                ]
            },
            {"wait": 12},
            # JP 669–741s: Evan stops on the floor in front of the workbench, clear of the device.
            {"move": "evan", "to_pos": (399, 808), "speed": 20},
            {"move": "evan", "to_pos": (399, 724), "speed": 20},
            {"wait": 10},
            # d8 (669.3..672.5s): Killian turns left (~669.8s) & Heltich turns up (~670.3s) watching Evan at workbench
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 30},
                    {"dir": "killian", "facing": "left"},
                    {"wait": 30},
                    {"dir": "heltich", "facing": "up"},
                ]
            },
            {"wait": 4},
            # Gap d8->d9 (672.6..679.5s): Killian walks up & left swiftly to inspect device (469, 689), then (...) & pauses
            {"move": "killian", "to_pos": (583, 689), "speed": 36},
            {"move": "killian", "to_pos": (469, 689), "speed": 32},
            {"wait": 12},
            {"emote": "killian", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 110},
            _say(dmap, "210009"),
            {"wait": 14},
            # d10 (686.9..690.6s): Killian turns down mid-line (~687.8s)
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"wait": 55},
                    {"dir": "killian", "facing": "down"},
                ]
            },
            {"wait": 12},
            # Gap d10->d11 (690.6..694.0s): Killian walks right+down to (495, 778); Evan turns right briefly (~692.2s) then down (~693.1s)
            {"move": "killian", "to_pos": (495, 689), "speed": 18},
            {
                "parallel": [
                    {"move": "killian", "to_pos": (495, 778), "speed": 18},
                    {"wait": 16},
                    {"dir": "evan", "facing": "right"},
                    {"wait": 22},
                    {"dir": "evan", "facing": "down"},
                ]
            },
            {"wait": 10},
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"wait": 120},
                    {"bgm_fadeout": 60},
                ]
            },
            {"wait": 16},
            _say(dmap, "210012"),
            {"wait": 12},
            # Gap d12->d13 (706.0..710.4s): Killian steps down slightly & draws double-blade axe; triple (!) over Evan/Heltich/Ulrica; BGM -> 400304
            {"move": "killian", "to_pos": (495, 802), "speed": 16},
            {"se": 3},
            {"swap_pose": ("killian", "killian_axe")},
            {"bgm": "la304_dungeon_tower1.acb", "fade": 0},
            {
                "parallel": [
                    {"emote": "evan", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "heltich", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "ulrica", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 20},
            _say(dmap, "210013"),
            {"wait": 16},
            # d14 (716.1..719.7s): Heltich turns down toward berserk Ulrica mid-line
            {
                "parallel": [
                    _say(dmap, "210014"),
                    {"wait": 50},
                    {"dir": "heltich", "facing": "down"},
                ]
            },
            {"wait": 12},
            # Gap d14->d15 (719.8..722.0s): Heltich steps right to (466, 808) [visual (519, 964)] facing down toward Ulrica
            {"move": "heltich", "to_pos": (466, 808), "speed": 16},
            {"dir": "heltich", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210015"),
            {"wait": 14},
            # d16 (727.5..730.0s): Heltich stays down at start, then turns up confronting Killian mid-line
            {
                "parallel": [
                    _say(dmap, "210016"),
                    {"wait": 70},
                    {"dir": "heltich", "facing": "up"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210017"),
            {"wait": 12},
            # Gap d17->d18 (736.5..738.6s): Heltich steps down to Ulrica (466, 842) facing up watching Killian
            {"move": "heltich", "to_pos": (466, 842), "speed": 16},
            {"dir": "heltich", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210018"),
            {"wait": 8},
            {"letterbox": False},
            {"wait": 12},
            # JP 741.6..744.6: Heltich steps around Ulrica, then they leave
            # together. Fade as they pass through the doorway.
            {"move": "heltich", "to_pos": (466, 900), "speed": 30},
            {"parallel": [
                {"move": "heltich", "to_pos": (582, 900), "speed": 30},
                {"wait": 10},
                {"move": "ulrica", "to_pos": (551, 979), "speed": 30, "face_dir": False},
                {"dir": "ulrica", "facing": "up"},
            ]},
            {"parallel": [
                {"move": "ulrica", "to_pos": (551, 1500), "speed": 30,
                 "face_dir": False, "reverse_anim": True},
                {"move": "heltich", "to_pos": (582, 1421), "speed": 30},
                {"wait": 58},
                {"bgm_fadeout": 60},
                {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            ]},
            {"hide": "heltich", "sync": False},
            {"hide": "ulrica", "sync": True},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 397750402 — 힘의 이념 [29775100 sm3 left cell, BGM 400306]
# ---------------------------------------------------------------------------

def build_scene_397750402_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 14),
        "start_dir": "up",
        "camera": {"pos": (552, 800)},  # CV: fixed (552.3, 800.3)
        "bgm": "la306_dungeon_sewer1.acb",  # 400306
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": cell_775.BARS}],
        "extra_files": cell_775.sheets(JP_PACK),
        "actors": [
            # Heltich (58x116) inside left cell: visual (518, 456) -> pos (465, 300)
            _npc("heltich", 200001, 100004000, (465, 300), "down", size=(58, 116)),
            # Killian (58x58) outside left cell: visual (547, 747) -> pos (494, 694)
            _npc("killian", 200002, 100012200, (494, 694), "up"),
            *cell_775.closed_cell(),
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            # d3 (759.7..763.9s): Killian turns left brooding
            {"dir": "killian", "facing": "left", "sync": True},
            _say(dmap, "210003"),
            {"wait": 14},
            # d4 (764.8..770.9s): Heltich paces right inside cell to (524, 300) [visual (577, 456)] facing right
            {
                "parallel": [
                    {"move": "heltich", "to_pos": (524, 300), "speed": 15},
                    _say(dmap, "210004"),
                ]
            },
            # d5 (771.9..774.9s): Killian turns up right at 771.4s
            {"wait": 20},
            {"dir": "killian", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dmap, "210005"),
            # d6 (775.9s): Heltich turns down right at 775.4s
            {"wait": 20},
            {"dir": "heltich", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 14},
            # d10 (796.5..800.9s): Killian paces left outside cell to (379, 694) [visual (432, 747)] staying facing left through d11
            {
                "parallel": [
                    {"move": "killian", "to_pos": (379, 694), "speed": 18},
                    _say(dmap, "210010"),
                ]
            },
            {"wait": 16},
            _say(dmap, "210011"),
            {"wait": 14},
            {"dir": "killian", "facing": "up", "sync": True},
            _say(dmap, "210012"),
            {"wait": 16},
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 16},
            # Gap d14->d15 (821.4..823.0s): Heltich turns left, pauses (~821.8..822.6s), then walks left to (377, 300)
            {"dir": "heltich", "facing": "left", "sync": True},
            {"wait": 45},
            {"move": "heltich", "to_pos": (377, 300), "speed": 26},
            # d15 (823.0..827.7s): Heltich remains facing left until ~824.5s then turns down
            {
                "parallel": [
                    _say(dmap, "210015"),
                    {"wait": 90},
                    {"dir": "heltich", "facing": "down"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210016"),
            {"wait": 14},
            # d17 (833.4..839.6s): Killian steps north closer to glass (379, 652) [visual (432, 705)]
            {
                "parallel": [
                    {"move": "killian", "to_pos": (379, 652), "speed": 15},
                    _say(dmap, "210017"),
                ]
            },
            {"wait": 14},
            # d18 (840.6..846.3s): Heltich walks south right up to cell glass (377, 419) [visual (430, 575)] mid-line
            {
                "parallel": [
                    _say(dmap, "210018"),
                    {"wait": 75},
                    {"move": "heltich", "to_pos": (377, 419), "speed": 14},
                ]
            },
            {"wait": 16},
            _say(dmap, "210019"),
            {"wait": 14},
            # d20 (855.1..861.5s): Killian turns his back and steps back south (379, 694) facing DOWN
            {
                "parallel": [
                    {"move": "killian", "to_pos": (379, 694), "speed": 15},
                    _say(dmap, "210020"),
                ]
            },
            {"wait": 30},
            {"letterbox": False},
            {"wait": 12},
            # Post d20 (862.2..864.3s): Killian walks steadily offscreen west (dx=-402 <= -300) exiting at ~863.9s
            {
                "parallel": [
                    {"move": "killian", "to_pos": (150, 694), "speed": 22},
                    {"wait": 40},
                    {"bgm_fadeout": 60},
                ]
            },
            {"hide": "killian", "sync": True},
            {"wait": 24},
        ],
    }


# ---------------------------------------------------------------------------
# 7. Scene 397750501 — 깊어지는 의심 [29775100 sm3 right cell -> '며칠 후' -> sm1]
# ---------------------------------------------------------------------------

def build_scene_397750501_doc(
    scene_json: dict[str, Any],
    lid_s1_png: bytes,
    cage_501_full_png: bytes,
    cage_501_bare_png: bytes,
    telop_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 30001, "name": LID_S1_FILENAME},
        {"id": 30002, "name": CAGE_501_FULL_FILENAME},
        {"id": 30003, "name": CAGE_501_BARE_FILENAME},
        {"id": 30004, "name": TELOP_501_FILENAME},
        {"id": 30005, "name": cell_775.BARS},
        {"id": 30006, "name": cell_775.FLOOR},
    ]

    # Part 1: sm3 right prison cell (dlgs 210001..210007, BGM 400311)
    part1_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (20, 14),
        "start_dir": "up",
        "camera": {"pos": (1192, 800)},  # CV: fixed (1192.3, 800.3)
        "bgm": "la311_dungeon_ashes1.acb",  # 400311
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": False,  # manual fade-out + '며칠 후' telop + move_map -> sm1
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            # Ulrica (58x58) inside right cell: visual (1188, 515) -> pos (1135, 462)
            _npc("ulrica", 200001, 100003900, (1135, 462), "down"),
            # Evan (58x58) outside right cell: visual (1185, 747) -> pos (1132, 694)
            _npc("evan", 200002, 100002500, (1132, 694), "up"),
            *cell_775.right_cell(),
            # Keep both black tiles anchored inside the camera margin. A single
            # oversized tile starting far to the left is culled on SubTester.
            dict(_obj("black_plate", 200005, 30005, (867, 226), visible=False), scale=1120),
            dict(_obj("black_lower", 200007, 30005, (867, 790), visible=False), scale=1120),
            dict(_obj("intertitle", 200006, 30004, (872, 752), size=(640, 96), visible=False, layer=3),
                 scale=100),
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            # d3 (879.1s): Ulrica turns left wistfully
            {"dir": "ulrica", "facing": "left", "sync": True},
            _say(dmap, "210003"),
            {"wait": 16},
            # d4..d5 (884.5..896.5s): Ulrica faces down speaking earnestly
            {"dir": "ulrica", "facing": "down", "sync": True},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            # d6 (897.7s): Ulrica looks away left at 897.1s
            {"wait": 18},
            {"dir": "ulrica", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dmap, "210006"),
            {"wait": 14},
            # Gap d6->d7 (902.5..905.0s): Ulrica turns down briefly, then walks up to back of cell (1135, 329) [visual (1188, 382)]
            {"dir": "ulrica", "facing": "down", "sync": True},
            {"wait": 18},
            {
                "parallel": [
                    {"move": "ulrica", "to_pos": (1135, 329), "speed": 14},
                    _say(dmap, "210007"),
                ]
            },
            {"wait": 20},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            # Change the whole shot while faded out. The next map owns its fade-in.
            {"show": "black_plate", "sync": False},
            {"show": "black_lower", "sync": False},
            {"hide": "ulrica", "sync": False},
            {"hide": "evan", "sync": False},
            {"hide": "right_bars_1", "sync": False},
            {"hide": "right_bars_2", "sync": False},
            {"hide": "right_bars_3", "sync": True},
            {"wait": 24},
            {"show": "intertitle", "sync": True},
            {"wait": 330},
            {"hide": "intertitle", "sync": True},
            {"wait": 24},
            {"raw_cmd": {"op": "move_map", "map_id": 1, "x": 10, "y": 14, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm1 Evan's workshop (dlgs 210008..210013, BGM 400205)
    part2_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297751_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},  # CV: fixed (552.3, 800.3)
        "bgm": "la205_town_desertedmetropolis1.acb",  # 400205
        "bgm_fade": 60,
        "fade_in": False,  # set lid facing left before fade-in so pg.dir stays 0 (Gate 1 compliant)
        "fade_out": False,  # manual fade-out runs in parallel with Evan's walk-out so timing matches JP 955.6..959.6s
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            # Workbench props: full (blueprints + green device) -> swapped to bare (blueprints only) when Evan rushes up
            _obj("cage_full", 200001, 30002, (CAGE_WORLD_X0, CAGE_WORLD_Y0), size=(116, 116), visible=True, layer=1),
            _obj("cage_bare", 200002, 30003, (CAGE_WORLD_X0, CAGE_WORLD_Y0), size=(116, 116), visible=False, layer=1),
            # Lid (58x58 6x4 walk sheet): visual (522, 631) -> pos (469, 578)
            _obj("lid", 200003, 30001, (469, 578), allow_dir_row=True),
            # JP 917s: Evan is absent until he calls Lid after d8.
            _npc("evan", 200004, 100002500, (551, 1290), "up", visible=False),
        ],
        "steps": [
            {"dir": "lid", "facing": "left", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"wait": 24},
            # d8 (918.6..922.6s): (?) emote over Lid while inspecting the device
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 70},
                    {"emote": "lid", "kind": "question", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 14},
            # Gap d8->d9 + d9 (924.2..928.1s): Evan rushes in from offscreen south; Lid stays left until Evan shouts "리드!"
            {"show": "evan", "sync": False},
            {"move": "evan", "to_pos": (551, 748), "speed": 30},
            {"dir": "lid", "facing": "down", "sync": True},
            {
                "parallel": [
                    {"emote": "evan", "kind": "anger", "frames": 60, "offset_x": 0, "offset_y": -10},
                    _say(dmap, "210009"),
                ]
            },
            # Gap d9->d10 (928.1..932.3s): Evan sprints up & left to workbench snatching the device as Lid backs up, then steps up to (466, 592)
            {"move": "evan", "to_pos": (551, 635), "speed": 42},
            {
                "parallel": [
                    {"move": "evan", "to_pos": (466, 635), "speed": 42},
                    {"move": "lid", "to_pos": (469, 522), "speed": 26, "face_dir": False},
                ]
            },
            {"dir": "evan", "facing": "up", "sync": False},
            {"swap_pose": ("cage_full", "cage_bare")},
            {"wait": 40},
            {"move": "evan", "to_pos": (466, 592), "speed": 18},
            {"wait": 14},
            _say(dmap, "210010"),
            # Gap d10->d11 + d11 (936.3..939.5s): Evan steps right (936.5..937.4s), then Evan & Lid finish moving into position as d11 opens
            {"wait": 18},
            {"move": "evan", "to_pos": (551, 592), "speed": 18},
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"move": "evan", "to_pos": (551, 748), "speed": 20},
                    {"move": "lid", "to_pos": (527, 522), "speed": 18},
                    {"wait": 34},
                    {"move": "lid", "to_pos": (527, 611), "speed": 20},
                    {"wait": 46},
                    {"dir": "lid", "facing": "down"},
                ]
            },
            {"wait": 14},
            # d12 (944.9..950.3s): Evan turns up addressing Lid sternly
            {"dir": "evan", "facing": "up", "sync": True},
            _say(dmap, "210012"),
            {"wait": 14},
            # d13 (950.9..955.3s): Evan stays up ~0.8s then turns down away from Lid
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 50},
                    {"dir": "evan", "facing": "down"},
                ]
            },
            {"letterbox": False},
            # Post d13 (955.4..959.6s): Evan walks south offscreen at exact speed=20 in parallel with final fade-out
            {
                "parallel": [
                    {"move": "evan", "to_pos": (551, 1290), "speed": 20},
                    {"wait": 135},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
                ]
            },
            {"hide": "evan", "sync": True},
        ],
    }

    _, txt1, tel_bytes, doc1 = ebc.compile_scene_spec(part1_spec)
    _, txt2, _, doc2 = ebc.compile_scene_spec(part2_spec)

    m3 = next(m for m in doc1["maps"] if m["map_id"] == 3)
    m3["events"][0]["pages"][0]["script"] = [c for c in m3["events"][0]["pages"][0]["script"] if c["op"] != "end_scene"]
    m1 = next(m for m in doc2["maps"] if m["map_id"] == 1)

    merged_maps = [m3 if m["map_id"] == 3 else (m1 if m["map_id"] == 1 else m) for m in doc1["maps"]]
    all_lines = (
        [ln for ln in txt1.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt2.decode("utf-8").split("\r\n") if ln]
    )
    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": 3,
        "start_x": 20,
        "start_y": 14,
        "start_dir": ebc.DIR_UP,
        "extra_resources": extra_res,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
        "extra_files": {
            LID_S1_FILENAME: lid_s1_png,
            CAGE_501_FULL_FILENAME: cage_501_full_png,
            CAGE_501_BARE_FILENAME: cage_501_bare_png,
            TELOP_501_FILENAME: telop_png,
            **cell_775.sheets(JP_PACK, MAP_297751_CPK),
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

    scenes_by_id = load_part_a_dialogues()

    # Build/extract sprite assets (shared names are byte-identical to stdmap / custom_b)
    lid_s1_raw = extract_file_from_cpk(JP_PACK / "map_common.cpk", "map_character5.png")
    lid_s1_png = build_775_walk_sheet(lid_s1_raw, first_row=16)
    std_poses = extract_video_special_poses()
    part_a_poses = extract_part_a_sprites()

    sub_297751 = ebc.load_submaps_from_map_cpk(MAP_297751_CPK)
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("397750103", build_scene_397750103_spec(scenes_by_id["397750103"]), TEMPLATE_3FILE, [], [0]),
        ("397750104", build_scene_397750104_spec(scenes_by_id["397750104"]), TEMPLATE_3FILE, [], [0]),
        (
            "397750201",
            build_scene_397750201_spec(scenes_by_id["397750201"], lid_s1_png, part_a_poses[CAGE_201_FILENAME]),
            TEMPLATE_5FILE,
            [LID_S1_FILENAME, CAGE_201_FILENAME],
            [1],
        ),
        ("397750302", build_scene_397750302_spec(scenes_by_id["397750302"]), TEMPLATE_3FILE, [], [2]),
        (
            "397750401",
            build_scene_397750401_spec(
                scenes_by_id["397750401"],
                std_poses[KILLIAN_AXE_FILENAME],
                part_a_poses[CAGE_401_FILENAME],
            ),
            TEMPLATE_5FILE,
            [KILLIAN_AXE_FILENAME, CAGE_401_FILENAME],
            [1],
        ),
        ("397750402", build_scene_397750402_spec(scenes_by_id["397750402"]), TEMPLATE_4FILE, [cell_775.BARS], [3]),
        (
            "397750501",
            build_scene_397750501_doc(
                scenes_by_id["397750501"],
                lid_s1_png,
                part_a_poses[CAGE_501_FULL_FILENAME],
                part_a_poses[CAGE_501_BARE_FILENAME],
                part_a_poses[TELOP_501_FILENAME],
            ),
            TEMPLATE_9FILE,
            [LID_S1_FILENAME, CAGE_501_FULL_FILENAME, CAGE_501_BARE_FILENAME, TELOP_501_FILENAME,
             cell_775.BARS, cell_775.FLOOR],
            [3, 1],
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
    print(f"ALL 7 AREA-775 CUSTOM-A CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 transition flags).")


if __name__ == "__main__":
    main()
