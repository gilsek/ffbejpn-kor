#!/usr/bin/env python3
"""Compile Area 770 (음모의 대관식 / 陰謀の戴冠式 · CG Jake) Custom-Map Part B scenes (Stages 5-8, 9 scenes).

Scenes compiled (all on custom base map 29770100.cpk, submaps sm02, sm06, sm07, sm09..sm14):
  1. 397700501.cpk (sm06 volcanic_lava_cavern,       BGM 400307 -> silence -> 400305, 18 dialogues)
  2. 397700502.cpk (sm09 dark_cave_escape_tunnel,    BGM 400309,                      21 dialogues)
  3. 397700503.cpk (sm10 cave_exit_cliff_trail,      BGM 400308,                      16 dialogues, 3 horiz pans + 3 emotes)
  4. 397700601.cpk (sm11 meadow_road_junction,       BGM 400206,                      11 dialogues, 1 emote)
  5. 397700602.cpk (sm07 forest_crossroads_clearing, BGM 400305,                      31 dialogues, 2 horiz pans + 6 emotes + Emilia reveal)
  6. 397700603.cpk (sm02 aristocrat_mansion_parlor,  BGM 400104,                       9 dialogues)
  7. 397700702.cpk (sm07 forest_crossroads_clearing, BGM 400305,                      33 dialogues, white fade in/out flashback)
  8. 397700801.cpk (sm12 -> sm13,                    BGM 400105 -> 400306 -> 400101,  30 dialogues, coronation + corridor + battle stances)
  9. 397700802.cpk (sm12 -> sm13 -> sm14,            BGM 400105 -> 400101 -> 400204,  26 dialogues, finale + imperial celebration boulevard)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_770_custom_b_cpks.py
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
import video_scene_tracker as vst  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "770"
MAP_297701_CPK = OUT_DIR / "29770100.cpk"
JP_VIDEO_P2 = OUT_DIR / "videos" / "jp_part2_LOZtTA6Dltk.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8, all PNG slots >= 15 chars)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 3 event files + 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 event files + 3 PNG slots
TEMPLATE_8FILE = JP_PACK / "171010803.cpk"  # 3 event files + 5 PNG slots

# Unique CCTextureCache-safe custom PNG filenames (<= 16 chars, prefix c770b_)
FN_JAKE = "c770b_jake.png"    # 232x232 4x4 CG Jake walk sheet (from map_common.cpk/map_character17.png)
FN_SHERA = "c770b_shera.png"  # 232x232 4x4 White-cape crowned Emperor Shera walk sheet (from 849040101.cpk/npc100003220.png)
FN_SHKNL = "c770b_shknl.png"  # Kneeling Shera (555070501.cpk/npc100003211.png) and the crown bearer
FN_CLERIC = "c770b_cler.png"  # Down, left and up poses on the balcony (JP part 2)
FN_EMSAL = "c770b_emsal.png"  # 58x58 Emilia winking salute pose (from 555070501.cpk/npc100003311.png col2,row2)
FN_EMBAT = "c770b_embat.png"  # 58x58 Emilia dual-claw combat stance (from 555070501.cpk/npc100003311.png col0,row3)
FN_JKBAT = "c770b_jkbat.png"  # 116x116 CG Jake blue-cannon + pistol stance (from map_common.cpk/pc100000711.png)
FN_OZBAT = "c770b_ozbat.png"  # 58x58 Ozetta shield+mace combat stance (from jp_part2 t=1431.5..1437.0 sm13)

JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")

# Portrait crop geometry of jp_part2_LOZtTA6Dltk.mp4 resized to QA 406x720 viewport
CROP_X0, CROP_X1 = 432, 848
VIDEO_W, VIDEO_H = 406, 720
WORLD_W, WORLD_H = 640.0, 1136.0
VID_SCALE = VIDEO_W / WORLD_W  # 0.634375
ACTOR_SCALE = 1.86


# ---------------------------------------------------------------------------
# Asset extractors & deterministic sprite builders
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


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
    buf = io.BytesIO()
    im.crop((x0, y0, x0 + 58, y0 + 58)).save(buf, format="PNG")
    return buf.getvalue()


def build_4x4_walk_sheet_from_64x64(
    src_png_bytes: bytes,
    cols: tuple[int, ...] = (0, 1, 3, 4),
    row_offset: int = 16,
) -> bytes:
    """Repack Jake's idle, first stride, passing pose and opposite stride."""
    src = np.array(Image.open(io.BytesIO(src_png_bytes)).convert("RGBA"))
    if src.shape[:2] != (1600, 448):
        raise ValueError("Expected map_character17.png with seven 64px columns")
    out = np.zeros((232, 232, 4), dtype=np.uint8)
    for r in range(4):
        sy0 = (row_offset + r) * 64
        for ci, c in enumerate(cols):
            # Keep a 56px crop centered inside each 64px source cell.
            sx0 = c * 64 + 4
            cell = src[sy0 : sy0 + 64, sx0 : sx0 + 56]
            ys = np.where(cell[:, :, 3] > 20)[0]
            if len(ys) == 0:
                continue
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            ch = y1 - y0
            if ch <= 58:
                dy = max(0, 57 - ch)
                out[r * 58 + dy : r * 58 + dy + ch, ci * 58 + 1 : ci * 58 + 57] = cell[y0:y1, :]
            else:
                rs = cv2.resize(cell[y0:y1, :], (56, 58), interpolation=cv2.INTER_AREA)
                out[r * 58 : r * 58 + 58, ci * 58 + 1 : ci * 58 + 57] = rs
    return _png_bytes(out)


def build_shera_emperor_4x4(raw_3220: bytes) -> bytes:
    """Repack 232x174 npc100003220.png (down, up, right/left) into a standard 232x232 4x4 walk sheet."""
    src = np.array(Image.open(io.BytesIO(raw_3220)).convert("RGBA"))
    out = np.zeros((232, 232, 4), dtype=np.uint8)
    # Row 0: down (exact copy)
    out[0:58, 0:232] = src[0:58, 0:232]
    # Row 1: up (exact copy)
    out[58:116, 0:232] = src[58:116, 0:232]
    # Row 2 in src: col 0,1 = facing right, col 2 = facing left
    left_cell = src[116:174, 116:174]
    right_cell = src[116:174, 0:58]
    for ci in range(4):
        for r_idx, cell in ((2, left_cell), (3, right_cell)):
            if ci in (1, 3):
                shifted = np.zeros_like(cell)
                shifted[:-1, :] = cell[1:, :]
                out[r_idx * 58 : (r_idx + 1) * 58, ci * 58 : (ci + 1) * 58] = shifted
            else:
                out[r_idx * 58 : (r_idx + 1) * 58, ci * 58 : (ci + 1) * 58] = cell
    return _png_bytes(out)


def build_jake_battle_116x116(raw_pc0711: bytes) -> bytes:
    """Crop CG Jake's blue-cannon + pistol combat stance from pc100000711.png into a centered 116x116 cell."""
    src = np.array(Image.open(io.BytesIO(raw_pc0711)).convert("RGBA"))
    # Verified non-zero bbox in pc100000711.png: x=177..255, y=344..414 (78x70)
    sub = src[344:415, 176:256]
    out = np.zeros((116, 116, 4), dtype=np.uint8)
    h, w = sub.shape[:2]
    ox = (116 - w) // 2
    oy = (116 - h) // 2
    out[oy : oy + h, ox : ox + w] = sub
    return _png_bytes(out)


def _extract_video_sprite_cell(
    cap: cv2.VideoCapture,
    fps: float,
    submap_bgr: np.ndarray,
    timestamps: list[float],
    cam_x: float,
    cam_y: float,
    pos_x: float,
    pos_y: float,
    cell_w: int = 58,
    cell_h: int = 58,
    diff_thr: int = 26,
    min_cc_area: int = 20,
) -> np.ndarray:
    """Extract a clean (cell_h, cell_w, 4) RGBA sprite cell from JP video via submap background subtraction."""
    frs = []
    for t in timestamps:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(float(t) * fps)))
        ok, raw = cap.read()
        if ok and raw is not None:
            frs.append(cv2.resize(raw[:, CROP_X0:CROP_X1], (VIDEO_W, VIDEO_H), interpolation=cv2.INTER_AREA))
    med = np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)

    lw, tw = cam_x - WORLD_W / 2.0, cam_y - WORLD_H / 2.0
    M = np.float32([[VID_SCALE, 0, -lw * VID_SCALE], [0, VID_SCALE, -tw * VID_SCALE]])
    bg = cv2.warpAffine(submap_bgr, M, (VIDEO_W, VIDEO_H), flags=cv2.INTER_AREA)

    xs_w = pos_x + (np.arange(cell_w, dtype=np.float32) + 0.5) * ACTOR_SCALE
    ys_w = pos_y + (np.arange(cell_h, dtype=np.float32) + 0.5) * ACTOR_SCALE
    vx = (xs_w - lw) * VID_SCALE
    vy = (ys_w - tw) * VID_SCALE
    map_x, map_y = np.meshgrid(vx, vy)
    fc = cv2.remap(med, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    bc = cv2.remap(bg, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)

    diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
    mask = (diff > diff_thr).astype(np.uint8) * 255
    mask[0, :] = 0
    mask[-1, :] = 0
    mask[:, 0] = 0
    mask[:, -1] = 0

    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k3)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2)))
    n, lbl, st, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8))
    clean = np.zeros_like(mask)
    for ci in range(1, n):
        if st[ci, cv2.CC_STAT_AREA] >= min_cc_area:
            clean[lbl == ci] = 255
    contours, _ = cv2.findContours(clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(clean, contours, -1, 255, thickness=cv2.FILLED)

    rgb = cv2.cvtColor(fc, cv2.COLOR_BGR2RGB)
    return np.dstack([rgb, clean])


def _balcony_pose(cap: cv2.VideoCapture, second: float, x: int, y: int, outline) -> np.ndarray:
    """Isolate a recorded pose in the 416x720 JP viewport, excluding adjacent people."""
    cap.set(cv2.CAP_PROP_POS_MSEC, second * 1000)
    ok, frame = cap.read()
    if not ok or frame.shape[:2] != (720, 1280):
        raise ValueError(f"Cannot read the JP balcony at {second}s")
    cell = frame[y:y+70, CROP_X0+x:CROP_X0+x+70]
    rgba = cv2.cvtColor(cell, cv2.COLOR_BGR2RGBA)
    mask = np.zeros((70, 70), dtype=np.uint8)
    cv2.fillPoly(mask, [np.asarray(outline, dtype=np.int32)], 255)
    rgba[:, :, 3] = mask
    pose = cv2.resize(rgba, (58, 58), interpolation=cv2.INTER_AREA)
    pose[pose[:, :, 3] == 0] = 0
    return pose


def build_part_b_assets() -> dict[str, bytes]:
    """Deterministically build/extract the c770b_ custom sprites."""
    jake17_raw = extract_file_from_cpk(JP_PACK / "map_common.cpk", "map_character17.png")
    jake_4x4 = build_4x4_walk_sheet_from_64x64(jake17_raw)

    shera3220_raw = extract_file_from_cpk(JP_PACK / "849040101.cpk", "npc100003220.png")
    shera_emp_4x4 = build_shera_emperor_4x4(shera3220_raw)

    shera3211_raw = extract_file_from_cpk(JP_PACK / "555070501.cpk", "npc100003211.png")
    shera_knl_png = crop_58x58_cell(shera3211_raw, 0, 0)

    emilia3311_raw = extract_file_from_cpk(JP_PACK / "555070501.cpk", "npc100003311.png")
    emilia_sal_png = crop_58x58_cell(emilia3311_raw, 2, 2)
    emilia_bat_png = crop_58x58_cell(emilia3311_raw, 0, 3)

    pc0711_raw = extract_file_from_cpk(JP_PACK / "map_common.cpk", "pc100000711.png")
    jake_bat_png = build_jake_battle_116x116(pc0711_raw)

    # Extract Ozetta shield+mace battle stance from jp_part2 sm13 at t=1431.5..1437.0 (pos ~ (402, 574), cam=(552, 795))
    sm13_bgr, _ = vst.render_submap_reference(MAP_297701_CPK, JP_PACK / "map_common.cpk", target_map_id=13)
    cap = cv2.VideoCapture(str(JP_VIDEO_P2), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    if not cap.isOpened():
        raise FileNotFoundError(f"JP Part 2 video not found: {JP_VIDEO_P2}")
    try:
        # Holding the crown, greeting the crowd, and turning toward Shera.
        # The green-capped stock NPC has neither the robe nor the crown.
        crown = _balcony_pose(cap, 1268.5, 187, 218, [
            (25, 14), (30, 6), (36, 4), (41, 6), (45, 14), (44, 23), (40, 26),
            (43, 31), (46, 45), (51, 54), (50, 59), (44, 60), (43, 63),
            (28, 65), (23, 60), (25, 54), (29, 49), (29, 38), (26, 45),
            (21, 45), (16, 36), (16, 30), (21, 28), (26, 31), (30, 30),
            (33, 26), (29, 24),
        ])
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 58.709)
        oz_bat_cell = _extract_video_sprite_cell(
            cap, fps, sm13_bgr, [1431.5, 1433.5, 1435.5, 1437.0], 551.7, 795.0, 402.0, 574.0, diff_thr=24,
        )
        down = _balcony_pose(cap, 1457.3, 226, 181, [
            (26, 8), (30, 4), (37, 3), (42, 6), (44, 15), (43, 22),
            (40, 23), (45, 26), (46, 35), (51, 37), (51, 46), (49, 50),
            (53, 57), (45, 61), (39, 62), (36, 66), (28, 64), (26, 61),
            (19, 57), (20, 51), (22, 50), (21, 41), (25, 35), (25, 26),
            (28, 23), (25, 20),
        ])
        left = _balcony_pose(cap, 1474.2, 226, 181, [
            (25, 14), (29, 6), (36, 4), (42, 7), (45, 14), (44, 21),
            (40, 25), (43, 31), (46, 44), (51, 54), (50, 58), (45, 60),
            (44, 64), (27, 65), (23, 60), (24, 55), (28, 48), (25, 45),
            (25, 41), (28, 39), (28, 31), (32, 26), (28, 23),
        ])
        up = _balcony_pose(cap, 1485.5, 226, 181, [
            (25, 15), (27, 7), (32, 4), (37, 3), (43, 6), (45, 13),
            (43, 19), (40, 22), (44, 24), (48, 34), (49, 45), (47, 49),
            (52, 54), (52, 58), (45, 62), (39, 63), (36, 66), (30, 64),
            (24, 61), (19, 56), (23, 49), (21, 41), (23, 31), (27, 23),
            (29, 22),
        ])
    finally:
        cap.release()
    kneel = np.asarray(Image.open(io.BytesIO(shera_knl_png)).convert("RGBA"))

    return {
        FN_JAKE: jake_4x4,
        FN_SHERA: shera_emp_4x4,
        FN_SHKNL: _png_bytes(np.hstack((kneel, crown))),
        FN_CLERIC: _png_bytes(np.hstack((down, left, up))),
        FN_EMSAL: emilia_sal_png,
        FN_EMBAT: emilia_bat_png,
        FN_JKBAT: jake_bat_png,
        FN_OZBAT: _png_bytes(oz_bat_cell),
    }


# ---------------------------------------------------------------------------
# Dialogue & Actor helpers
# ---------------------------------------------------------------------------

def load_part_b_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("770_s5_s6_dialogues.json", "770_s7_s8_dialogues.json"):
        d = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in d["scenes"]:
            out[str(s["scene_id"])] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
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
    eid: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str = "down",
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
) -> dict[str, Any]:
    return {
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


def _obj_walk(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
) -> dict[str, Any]:
    """4x4 walk-sheet custom sprite (pg.dir stays 0 for Gate 1; set facing in steps via dir)."""
    return {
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
        "allow_dir_row": True,
        "anime_setting": 0,
        "anime_pattern": 4,
        "anime_frame": 20,
    }


def _pose(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
    revers: int = 0,
    image_x: int = 0,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": image_x,
        "image_y": 0,
        "size": size,
        "pos": pos,
        "dir": "down",
        "visible": visible,
        "scale": 186,
        "layer": layer,
        "revers": int(revers),
    }


# ---------------------------------------------------------------------------
# Curated Plaza (sm12) & Imperial Boulevard (sm14) Crowd Tables
# Visually matched against jp_part2 t=1443.5 / 1259.5 (sm12) and 1599..1617 (sm14)
# ---------------------------------------------------------------------------

SM12_CROWD: list[tuple[int, tuple[int, int], str]] = [
    # JP part 2 at 1259.15 s. Keep the event indices used by scene staging.
    (200100140, (404, 978), "down"),
    (200100140, (594, 978), "down"),
    (200101450, (284, 1036), "right"),
    # In 802 the blond spectator is one half-tile farther right (1445.0 s).
    (200101010, (344, 1094), "up"),
    (200101200, (464, 1094), "up"),
    (200101500, (494, 1066), "up"),
    (200101800, (554, 1094), "up"),
    (200101050, (614, 1122), "up"),
    (200101110, (678, 1094), "up"),
    (200101110, (312, 1152), "up"),
    (200101120, (404, 1124), "up"),
    (200101410, (434, 1182), "up"),
    (200101000, (524, 1152), "up"),
    (200101300, (584, 1182), "up"),
    (200101400, (650, 1182), "up"),
    # The inner and outer guards have different armour and facing.
    (200100240, (374, 1182), "up"),
    (200101610, (464, 1240), "up"),
    (200101450, (524, 1210), "up"),
    (200101150, (554, 1240), "up"),
    (200102200, (704, 1238), "up"),
    (200101030, (342, 1268), "up"),
    (200101900, (494, 1296), "up"),
    (200100140, (222, 1268), "right"),
    (200100140, (764, 1268), "left"),
    (200101510, (614, 1268), "up"),
    (200101120, (282, 1296), "up"),
    # The opening pan starts low enough to show the rear rows.
    (200103200, (312, 1354), "up"),
    (200101020, (404, 1326), "up"),
    (200101200, (222, 1384), "up"),
    (200101020, (282, 1414), "up"),
    (200101000, (464, 1354), "up"),
    (200101130, (644, 1384), "up"),
    (200102100, (372, 1384), "up"),
    (200101200, (554, 1412), "up"),
    (200101030, (614, 1442), "up"),
    (200100140, (434, 1442), "up"),
    (200101010, (494, 1470), "up"),
    (200101300, (346, 1442), "up"),
    (200101120, (734, 1500), "up"),
    (200101020, (644, 1528), "up"),
    (200103300, (312, 1528), "up"),
    (200101150, (434, 1530), "up"),
    (200101410, (554, 1588), "up"),
    (200103400, (764, 1558), "up"),
    (200102200, (342, 1588), "up"),
    (200102720, (402, 1616), "up"),
    (200102200, (674, 1644), "up"),
    (200101700, (494, 1646), "up"),
    (200101020, (614, 1732), "up"),
    (200101030, (374, 1760), "up"),
    (200100140, (674, 1762), "up"),
    (200103300, (464, 1732), "up"),
    # Additional spectators visible between rows and near the flowerbeds.
    (200101610, (584, 1354), "up"),
    (200101100, (674, 1326), "up"),
    (200101500, (706, 1414), "up"),
    (200101410, (734, 1442), "up"),
    (200101110, (674, 1472), "up"),
    (200101100, (192, 1442), "up"),
    (200101400, (252, 1472), "up"),
    (200101510, (222, 1500), "up"),
    (200101050, (374, 1500), "up"),
    (200102700, (794, 1470), "up"),
    (200102000, (584, 1500), "up"),
    (200101210, (614, 1558), "up"),
    (200101300, (464, 1588), "up"),
    (200100140, (646, 1616), "up"),
    (200101900, (198, 1586), "up"),
    (200101200, (222, 1674), "up"),
    (200103900, (343, 1673), "right"),
    (200101000, (404, 1702), "up"),
    (200101500, (554, 1704), "up"),
    (200101130, (588, 1674), "up"),
    (200101050, (766, 1674), "up"),
    (200101410, (524, 1760), "up"),
    (200101130, (584, 1790), "up"),
    (200101020, (342, 1790), "up"),
]

SM14_CROWD: list[tuple[int, tuple[int, int], str]] = [
    # Upper boulevard (t=1599..1602, y=260..850)
    (200101140, (372, 270), "up"),
    (200101210, (430, 260), "up"),
    (200101000, (575, 275), "up"),
    (200101130, (640, 315), "up"),
    (200101700, (315, 330), "up"),
    (200103400, (425, 345), "up"),
    (200103210, (690, 350), "up"),
    (200102200, (382, 435), "right"),
    (200101510, (608, 435), "up"),
    (200102740, (650, 560), "left"),
    (200101120, (688, 635), "left"),
    (200101010, (380, 650), "right"),
    (200101040, (358, 725), "down"),
    (200101050, (412, 815), "up"),
    (200102000, (632, 790), "down"),
    (200101500, (685, 835), "left"),
    # Middle boulevard (t=1603..1609, y=950..1550)
    (200104000, (412, 1005), "up"),       # Red Mage
    (200101450, (325, 1085), "down"),
    (200101120, (638, 1135), "up"),
    (200101130, (662, 1255), "up"),
    (200100140, (382, 1215), "down"),     # Zoldaad soldiers group
    (200100140, (345, 1285), "right"),
    (200100240, (425, 1285), "left"),
    (200100140, (380, 1296), "up"),
    (200103100, (658, 1515), "left"),     # Green-hat Bard
    # Lower boulevard (t=1610..1617, y=1580..2470)
    (200101700, (332, 1615), "up"),       # Old woman
    (200101600, (382, 1615), "up"),       # Old man
    (200101110, (609, 1714), "right"),    # Blue-dress woman
    (200101000, (670, 1711), "left"),     # Town man
    (200101210, (375, 1785), "down"),
    (200103200, (405, 1865), "up"),       # White-coat citizen
    (200101050, (628, 1935), "down"),
    (200103800, (688, 1985), "left"),     # White Mage
    (200101000, (319, 2065), "right"),    # White-shirt man
    (200102200, (392, 2120), "up"),       # Blue worker
    (200103300, (618, 2145), "down"),     # Green-shirt man
    (200100140, (342, 2195), "right"),    # Zoldaad soldier
    (200101040, (648, 2245), "up"),       # Blue-vest boy
    (200101450, (596, 2285), "down"),     # Blonde boy
    (200101700, (375, 2330), "down"),     # Bottom-left old woman
    (200101410, (439, 2380), "right"),    # Bottom-left boy
    (200103300, (630, 2400), "down"),     # Bottom-right green-shirt man
    (200101510, (405, 2440), "up"),       # Bottom-left blonde girl
    (200102200, (570, 2445), "up"),       # Bottom-right worker
    (200101110, (705, 2465), "up"),       # Bottom-right woman
]


# ---------------------------------------------------------------------------
# 1. Scene 397700501 — 불신하는 아멜리아 [sm06 volcanic_lava_cavern]
# ---------------------------------------------------------------------------

def build_scene_397700501_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 870)},
        "bgm": "la307_dungeon_castle1.acb",  # 400307
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
        "fade_out": False,
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("shera", 200001, 100003200, (493, 514), "down"),
            _npc("riley", 200002, 100011400, (407, 581), "down"),
            _npc("ozetta", 200003, 100011300, (608, 576), "down"),
            _npc("amelia", 200004, 100003300, (550, 755), "down"),
        ],
        "steps": [
            {"wait": 30},
            {"letterbox": True},
            {"wait": 6},
            # d1 (12.83..16.81s): Riley walks down to (427, 750) at 13.5..14.5s, then turns right at 14.55s
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 42},
                    {"move": "riley", "to_pos": (427, 750), "speed": 28},
                    {"wait": 62},
                    {"dir": "riley", "facing": "right"},
                ]
            },
            {"wait": 12},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 8},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 10},
            # d8 (44.71..46.96s): Shera steps down between Riley and Amelia, turns left at 46.2s; BGM fades out
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"bgm_fadeout": 60},
                    {"move": "shera", "to_pos": (493, 760), "speed": 33},
                    {"wait": 88},
                    {"dir": "shera", "facing": "left"},
                ]
            },
            {"wait": 12},
            _say(dmap, "210009"),
            {"wait": 8},
            {"dir": "amelia", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dmap, "210010"),
            {"wait": 12},
            # JP 59.8..61.4: Ozetta crosses left as the text opens, then
            # walks down. Let both legs finish before setting his final pose.
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"move": "ozetta", "to_pos": (492, 635), "axis_order": 1, "speed": 22},
                    {"wait": 32},
                    {"dir": "shera", "facing": "up"},
                    {"dir": "riley", "facing": "up"},
                    {"wait": 52},
                    {"dir": "ozetta", "facing": "down"},
                ]
            },
            {"wait": 10},
            # d12 (63.62..68.22s): Shera & Riley stay up ~0.9s then turn left/right at 64.55s
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 55},
                    {"dir": "shera", "facing": "left"},
                    {"dir": "riley", "facing": "right"},
                ]
            },
            {"wait": 14},
            # d13 (70.0s): BGM 400305 starts; Riley backs off left to (369, 750) facing left
            {"bgm": "la305_dungeon_grass1.acb", "fade": 60},
            {
                "parallel": [
                    {"move": "riley", "to_pos": (369, 750), "speed": 16},
                    _say(dmap, "210013"),
                ]
            },
            {"dir": "riley", "facing": "left", "sync": True},
            {"wait": 10},
            {"dir": "shera", "facing": "right", "sync": True},
            _say(dmap, "210014"),
            {"wait": 12},
            # d15 (80.38..83.96s): Riley stays left 0.4s then turns right at 80.78s
            {
                "parallel": [
                    _say(dmap, "210015"),
                    {"wait": 24},
                    {"dir": "riley", "facing": "right"},
                ]
            },
            {"wait": 10},
            {"dir": "shera", "facing": "left", "sync": True},
            # d16 (84.98..89.99s): Ozetta stays down 0.5s then turns left at 85.48s
            {
                "parallel": [
                    _say(dmap, "210016"),
                    {"wait": 30},
                    {"dir": "ozetta", "facing": "left"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210017"),
            {"wait": 14},
            _say(dmap, "210018"),
            {"wait": 12},
            {"letterbox": False},
            # POST (99.9..106.5s): Riley exits south first while others watch left, then all turn down & follow south
            {"move": "riley", "to_pos": (493, 860), "speed": 22},
            {"dir": "shera", "facing": "down", "sync": False},
            {"dir": "amelia", "facing": "down", "sync": False},
            {"dir": "ozetta", "facing": "down", "sync": True},
            {
                "parallel": [
                    {"move": "riley", "to_pos": (493, 1220), "speed": 18},
                    {"wait": 35},
                    {"move": "shera", "to_pos": (493, 1180), "speed": 16},
                    {"move": "amelia", "to_pos": (550, 1180), "speed": 16},
                    {"move": "ozetta", "to_pos": (492, 1100), "speed": 16},
                    {"wait": 90},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 20},
                ]
            },
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 397700502 — 오제타의 감각 [sm09 dark_cave_escape_tunnel]
# ---------------------------------------------------------------------------

def build_scene_397700502_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 790)},
        "bgm": "la309_dungeon_volcano1.acb",  # 400309
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("riley", 200001, 100011400, (492, 506), "up"),
            _npc("amelia", 200002, 100003300, (376, 630), "up"),
            _npc("shera", 200003, 100003200, (493, 606), "up"),
            _npc("ozetta", 200004, 100011300, (608, 656), "up"),
        ],
        "steps": [
            {"wait": 12},
            {"letterbox": True},
            {"wait": 6},
            _say(dmap, "210001"),
            {"wait": 12},
            _say(dmap, "210002"),
            # gap2-3 (115.1..123.7s): Riley scouts right tunnel (665, 505), pauses, walks left to (375, 506)
            {"move": "riley", "to_pos": (665, 505), "speed": 14},
            {"dir": "riley", "facing": "up", "sync": True},
            {"wait": 24},
            {"move": "riley", "to_pos": (375, 506), "speed": 16},
            {"dir": "riley", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 12},
            _say(dmap, "210004"),
            # Amelia steps up toward left tunnel, Ozetta halts them and steps up-left
            {"move": "amelia", "to_pos": (376, 568), "speed": 14},
            {"wait": 8},
            _say(dmap, "210005"),
            {"wait": 10},
            {
                "parallel": [
                    {"move": "ozetta", "to_pos": (579, 537), "speed": 15},
                    {"move": "amelia", "to_pos": (376, 600), "speed": 14},
                    {"move": "riley", "to_pos": (398, 505), "speed": 12},
                ]
            },
            {"dir": "ozetta", "facing": "left", "sync": False},
            {"dir": "riley", "facing": "right", "sync": False},
            {"dir": "amelia", "facing": "right", "sync": False},
            {"dir": "shera", "facing": "right", "sync": True},
            _say(dmap, "210006"),
            {"wait": 12},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 14},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 12},
            # d13..d14: Ozetta steps closer to Shera (579, 537) -> (550, 597) facing left
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 30},
                    {"move": "ozetta", "to_pos": (550, 597), "speed": 14},
                ]
            },
            {"dir": "ozetta", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dmap, "210014"),
            {"wait": 14},
            _say(dmap, "210015"),
            {"wait": 14},
            _say(dmap, "210016"),
            {"wait": 12},
            _say(dmap, "210017"),
            {"wait": 12},
            _say(dmap, "210018"),
            # gap18-19: Riley rushes to right tunnel entrance (644, 447)
            {"move": "riley", "to_pos": (644, 447), "speed": 18},
            {"dir": "riley", "facing": "up", "sync": True},
            {"wait": 8},
            # d19..gap19-20: Ozetta warns of monsters; Amelia & Ozetta reposition toward right tunnel
            {
                "parallel": [
                    _say(dmap, "210019"),
                    {"move": "amelia", "to_pos": (552, 509), "speed": 16},
                    {"wait": 40},
                    {"move": "ozetta", "to_pos": (608, 567), "speed": 14},
                ]
            },
            {"dir": "amelia", "facing": "right", "sync": False},
            {"dir": "ozetta", "facing": "left", "sync": False},
            {"dir": "shera", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dmap, "210020"),
            {"wait": 12},
            _say(dmap, "210021"),
            {"wait": 14},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 397700503 — 탈출 [sm10 cave_exit_cliff_trail, 3 horiz pans]
# ---------------------------------------------------------------------------

def build_scene_397700503_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (8, 14),
        "start_dir": "down",
        "camera": {"pos": (413, 789)},
        "bgm": "la308_dungeon_way1.acb",  # 400308
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
        "fade_out": False,
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("riley", 200001, 100011400, (250, 620), "right"),
            _npc("amelia", 200002, 100003300, (200, 583), "right"),
            _npc("shera", 200003, 100003200, (150, 608), "right"),
            _npc("ozetta", 200004, 100011300, (110, 635), "right"),
            _npc("fohlen", 200005, 100004500, (860, 530), "left", size=(80, 80)),
        ],
        "steps": [
            # PRE (218.6..220.6s): Party emerges from left cave mouth onto cliff clearing
            {
                "parallel": [
                    {"move": "riley", "to_pos": (542, 632), "speed": 22},
                    {"move": "amelia", "to_pos": (478, 583), "speed": 22},
                    {"move": "shera", "to_pos": (348, 608), "speed": 20},
                    {"move": "ozetta", "to_pos": (286, 635), "speed": 18},
                ]
            },
            {"dir": "riley", "facing": "right", "sync": False},
            {"dir": "amelia", "facing": "left", "sync": False},
            {"dir": "shera", "facing": "right", "sync": False},
            {"dir": "ozetta", "facing": "right", "sync": True},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 10},
            # d2 (224.36..227.84s): Riley stays right 0.6s then turns left at 225.0s
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 38},
                    {"dir": "riley", "facing": "left"},
                ]
            },
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 10},
            # d4 (233.6s): Offscreen Fohlen calls Shera
            _say(dmap, "210004"),
            # gap4-5 (235.16..236.40s): 3 simultaneous (!) emotes while Riley/Amelia stay facing left
            {
                "parallel": [
                    {"emote": "ozetta", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "shera", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "riley", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 10},
            {"dir": "riley", "facing": "right", "sync": False},
            {"dir": "amelia", "facing": "right", "sync": True},
            _say(dmap, "210005"),
            {"wait": 10},
            _say(dmap, "210006"),
            # gap6-7 (242.25..244.60s): Camera Pan #1 right (413->645, speed=49) while mounted Fohlen rides in
            {
                "parallel": [
                    {"camera": {"to_pos": (645, 793), "speed": 49}},
                    {"move": "fohlen", "to_pos": (698, 530), "speed": 38},
                    {"move": "ozetta", "to_pos": (395, 650), "speed": 18},
                    {"move": "shera", "to_pos": (435, 605), "speed": 18},
                    {"move": "amelia", "to_pos": (500, 605), "speed": 16},
                ]
            },
            {"dir": "fohlen", "facing": "left", "sync": False},
            {"dir": "ozetta", "facing": "right", "sync": False},
            {"dir": "shera", "facing": "right", "sync": False},
            {"dir": "amelia", "facing": "right", "sync": False},
            {"dir": "riley", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dmap, "210007"),
            {"wait": 10},
            _say(dmap, "210008"),
            {"wait": 10},
            # d9 (254.6s): Shera shows gem (glint SE)
            {"se": 4},
            _say(dmap, "210009"),
            {"wait": 10},
            _say(dmap, "210010"),
            {"wait": 10},
            _say(dmap, "210011"),
            {"wait": 8},
            # JP 262.4..262.9: Riley starts alone. Keep that head start
            # while the others file past the tree, without delaying the pan.
            {
                "parallel": [
                    {"bgm_fadeout": 60},
                    {"move": "riley", "to_pos": (1520, 605), "speed": 28},
                    {"wait": 20},
                    {"move": "amelia", "to_pos": (1460, 605), "speed": 28},
                    {"move": "shera", "to_pos": (1400, 605), "speed": 28},
                    {"move": "ozetta", "to_pos": (910, 626), "speed": 20},
                    {"wait": 250},
                    {"dir": "fohlen", "facing": "right"},
                    {"camera": {"to_pos": (760, 793), "speed": 26}},
                ]
            },
            {"dir": "fohlen", "facing": "right", "sync": False},
            {"dir": "ozetta", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dmap, "210012"),
            {"wait": 10},
            _say(dmap, "210013"),
            {"wait": 10},
            _say(dmap, "210014"),
            {"wait": 10},
            _say(dmap, "210015"),
            {"wait": 10},
            {"bgm": "la308_dungeon_way1.acb", "fade": 60},
            _say(dmap, "210016"),
            {"letterbox": False},
            # JP 285.3..289.4s: the pan covers 1042 px in 2.2 s.
            # Ozetta holds for 20 ticks, then moves at 120 px/s like the party.
            {
                "parallel": [
                    {"camera": {"to_pos": (1624, 789), "speed": 80}},
                    {"move": "fohlen", "to_pos": (1260, 530), "speed": 28},
                    {"wait": 20},
                    {"move": "ozetta", "to_pos": (1220, 626), "speed": 20},
                    {"wait": 50},
                    {"move": "riley", "to_pos": (1980, 605), "speed": 20},
                    {"move": "shera", "to_pos": (1920, 605), "speed": 20},
                    {"move": "amelia", "to_pos": (1860, 605), "speed": 20},
                    {"wait": 144},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 20},
                ]
            },
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 397700601 — 깊어지는 의혹 [sm11 meadow_road_junction]
# ---------------------------------------------------------------------------

def build_scene_397700601_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 788)},
        "bgm": "la206_town_bord1.acb",  # 400206
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("fohlen", 200001, 100004500, (403, 730), "up", size=(80, 80)),
            _npc("riley", 200002, 100011400, (432, 960), "up"),
            _npc("ozetta", 200003, 100011300, (426, 1080), "up"),
            _npc("shera", 200004, 100003200, (450, 820), "up"),
            _npc("amelia", 200005, 100003300, (480, 760), "up"),
        ],
        "steps": [
            # PRE (291.8..294.0s): Party walks north up the south dirt road; Fohlen arrives first & turns right
            {
                "parallel": [
                    {"move": "fohlen", "to_pos": (403, 474), "speed": 34},
                    {"move": "amelia", "to_pos": (638, 517), "speed": 26},
                    {"move": "shera", "to_pos": (583, 592), "speed": 26},
                    {"move": "riley", "to_pos": (344, 602), "speed": 28},
                    {"move": "ozetta", "to_pos": (410, 691), "speed": 30},
                    {"wait": 78},
                    {"dir": "fohlen", "facing": "right"},
                ]
            },
            {"dir": "fohlen", "facing": "right", "sync": False},
            {"dir": "riley", "facing": "up", "sync": False},
            {"dir": "ozetta", "facing": "up", "sync": False},
            {"dir": "shera", "facing": "left", "sync": False},
            {"dir": "amelia", "facing": "left", "sync": True},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 10},
            _say(dmap, "210003"),
            # gap3-4 (305.15..306.58s): Fohlen glances down (305.75..306.0s) then back right (306.25s)
            {"wait": 30},
            {"dir": "fohlen", "facing": "down", "sync": True},
            {"wait": 24},
            {"dir": "fohlen", "facing": "right", "sync": True},
            {"wait": 24},
            _say(dmap, "210004"),
            {"wait": 6},
            {"dir": "riley", "facing": "right", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 50},
                    {"dir": "fohlen", "facing": "down"},
                ]
            },
            {"wait": 6},
            # d6 (314.65..318.13s): Riley stays right 0.75s then turns down at 315.4s
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 45},
                    {"dir": "riley", "facing": "down"},
                ]
            },
            # gap6-7 (318.6..320.5s): (...) silence emote above Amelia
            {"emote": "amelia", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 6},
            # d7 (321.19..325.28s): Riley stays down 0.75s then turns up at 321.95s
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 45},
                    {"dir": "riley", "facing": "up"},
                ]
            },
            # gap7-8 (325.28..326.82s): Fohlen stays down ~0.8s then turns right at 326.1s
            {"wait": 48},
            {"dir": "fohlen", "facing": "right", "sync": True},
            {"wait": 36},
            {"dir": "riley", "facing": "right", "sync": False},
            {"dir": "ozetta", "facing": "right", "sync": True},
            _say(dmap, "210008"),
            # gap8-9..d9 (330.6..334.4s): Shera immediately turns up (330.7..332.7s), then right (332.8s)
            {"dir": "shera", "facing": "up", "sync": False},
            {"dir": "amelia", "facing": "right", "sync": True},
            {"move": "amelia", "to_pos": (694, 519), "speed": 14},
            {"dir": "shera", "facing": "right", "sync": True},
            {"wait": 30},
            _say(dmap, "210009"),
            {"move": "amelia", "to_pos": (920, 519), "speed": 16},
            {"hide": "amelia", "sync": True},
            {"wait": 10},
            {"dir": "shera", "facing": "left", "sync": True},
            _say(dmap, "210010"),
            {"wait": 10},
            _say(dmap, "210011"),
            {"wait": 12},
            {"letterbox": False},
            # POST (347.9..354.5s): Shera leaves first. The three followers
            # stop under the fade (240 px each in stage_770), before its
            # final sync can expose a second walk across the eastern bank.
            {"move": "shera", "to_pos": (920, 592), "speed": 18},
            {"hide": "shera", "sync": True},
            {
                "parallel": [
                    {"move": "fohlen", "to_pos": (920, 474), "speed": 18},
                    {"move": "riley", "to_pos": (920, 602), "speed": 18},
                    {"move": "ozetta", "to_pos": (920, 691), "speed": 18},
                    {"wait": 60},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 20},
                ]
            },
        ],
    }


# ---------------------------------------------------------------------------
# 5. Scene 397700602 — 합류 지점 [sm07 forest_crossroads_clearing]
# ---------------------------------------------------------------------------

def build_scene_397700602_spec(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        # JP part 2 at 357.1 s. The painted ground starts at x=226, so
        # x=487 exposed a 59 px black strip before the first pan.
        "camera": {"pos": (550, 800)},
        "bgm": "la305_dungeon_grass1.acb",  # 400305
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 6},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_EMSAL}],
        "extra_files": {FN_EMSAL: assets[FN_EMSAL]},
        "actors": [
            # Match the three visible walkers to that same frame.
            _npc("fohlen", 200001, 100004500, (378, 507), "right", size=(80, 80)),
            _npc("riley", 200002, 100011400, (261, 595), "right"),
            _npc("ozetta", 200003, 100011300, (266, 710), "right"),
            _npc("shera", 200004, 100003200, (320, 655), "right"),
            _npc("amelia", 200005, 100003300, (370, 725), "right"),
            # Right waiting raid unit + Emilia disguised as Amelia
            _npc("camille", 200006, 100004700, (1040, 598), "left"),
            _npc("ilias", 200007, 100004600, (1046, 722), "left"),
            _npc("emilia_disg", 200008, 100003300, (957, 659), "left"),
            _npc("emilia", 200009, 100003310, (859, 563), "up", visible=False),
            _pose("emilia_sal", 200010, 30001, (859, 563), visible=False),
        ],
        "steps": [
            # PRE (356.57..365.58s, 9.01s): Camera Pan #1 right (550->896, speed=16) + pause & (!) emotes
            {
                "parallel": [
                    {"camera": {"to_pos": (896, 800), "speed": 16}},
                    {"move": "fohlen", "to_pos": (685, 535), "speed": 16},
                    {"move": "riley", "to_pos": (625, 610), "speed": 16},
                    {"move": "ozetta", "to_pos": (630, 710), "speed": 16},
                    {"move": "shera", "to_pos": (695, 655), "speed": 16},
                    {"move": "amelia", "to_pos": (745, 725), "speed": 16},
                ]
            },
            {"wait": 95},
            # PRE 363.0..364.3s: 5 simultaneous (!) emotes (Fohlen, Riley, Ozetta, Camille, Ilias)
            {
                "parallel": [
                    {"emote": "fohlen", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "riley", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "ozetta", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "camille", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "ilias", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 85},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 10},
            _say(dmap, "210002"),
            # gap2-3: Disguised Emilia steps forward left to (911, 654)
            {"move": "emilia_disg", "to_pos": (911, 654), "speed": 14},
            {"dir": "emilia_disg", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dmap, "210003"),
            {"wait": 10},
            _say(dmap, "210004"),
            {"wait": 24},
            {"dir": "emilia_disg", "facing": "down", "sync": True},
            {"wait": 6},
            # d5 (387.66..393.07s): Disguised Emilia looks down (387.38..388.65s) then back left
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 65},
                    {"dir": "emilia_disg", "facing": "left"},
                ]
            },
            {"wait": 10},
            _say(dmap, "210006"),
            # gap6-7 (396.55..399.82s): Ilias steps left to (954, 721) facing left; turns up mid-d7 (400.55s)
            {"move": "ilias", "to_pos": (954, 721), "speed": 14},
            {"dir": "ilias", "facing": "left", "sync": True},
            {"wait": 10},
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 45},
                    {"dir": "ilias", "facing": "up"},
                ]
            },
            # gap7-8 (405.6..412.3s): Disguised Emilia walks up-center to (859, 563), party looks up, reveals true Emilia!
            {"bgm_fadeout": 60},
            {"move": "emilia_disg", "to_pos": (859, 563), "speed": 16},
            {"dir": "emilia_disg", "facing": "up", "sync": False},
            {"dir": "ozetta", "facing": "up", "sync": False},
            {"dir": "shera", "facing": "up", "sync": False},
            {"dir": "amelia", "facing": "up", "sync": True},
            {"wait": 12},
            {"swap_pose": ("emilia_disg", "emilia")},
            {"dir": "emilia", "facing": "up", "sync": True},
            {"wait": 24},
            {"swap_pose": ("emilia", "emilia_sal")},
            {"se": 4},
            {"wait": 12},
            _say(dmap, "210008"),
            {"bgm": "la305_dungeon_grass1.acb", "fade": 60},
            {"wait": 10},
            _say(dmap, "210009"),
            {"wait": 8},
            {"swap_pose": ("emilia_sal", "emilia")},
            {"dir": "emilia", "facing": "left", "sync": True},
            _say(dmap, "210010"),
            # gap10-11: Ilias steps up-left closer to center at (908, 655) facing up; Emilia stays left then turns down mid-d11
            {"move": "ilias", "to_pos": (908, 655), "speed": 14},
            {"dir": "ilias", "facing": "up", "sync": True},
            {"wait": 8},
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"wait": 85},
                    {"dir": "emilia", "facing": "down"},
                ]
            },
            # gap11-12 (435.9..439.5s): Party stays up ~1.2s (435.9..437.2s), then turns right as Emilia steps down
            {"wait": 65},
            {"dir": "ozetta", "facing": "right", "sync": False},
            {"dir": "shera", "facing": "right", "sync": False},
            {"dir": "amelia", "facing": "right", "sync": False},
            {"dir": "ilias", "facing": "left", "sync": True},
            {"move": "emilia", "to_pos": (868, 653), "speed": 16},
            {"dir": "emilia", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dmap, "210012"),
            # gap12-13 (443.66..445.71s): Emilia stays right ~1.0s then turns down
            {"wait": 60},
            {"dir": "emilia", "facing": "down", "sync": True},
            {"wait": 60},
            _say(dmap, "210013"),
            # gap13-14: Emilia skips down closer to Amelia at (850, 707)
            {"move": "emilia", "to_pos": (850, 707), "speed": 14},
            {"dir": "emilia", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dmap, "210014"),
            {"wait": 10},
            _say(dmap, "210015"),
            {"wait": 8},
            _say(dmap, "210016"),
            {"wait": 10},
            _say(dmap, "210017"),
            {"wait": 10},
            _say(dmap, "210018"),
            # gap18-19 (480.2..481.5s): Gloom/swirl emote above Riley
            {"emote": "riley", "kind": "gloom", "frames": 75, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            _say(dmap, "210019"),
            # gap19-20 (487.4..491.7s): Camille steps left toward center (857, 632); Emilia & Amelia look up mid-d20 (492.5s)
            {"move": "camille", "to_pos": (857, 632), "speed": 16},
            {"dir": "camille", "facing": "left", "sync": True},
            {"wait": 10},
            {
                "parallel": [
                    _say(dmap, "210020"),
                    {"wait": 50},
                    {"dir": "emilia", "facing": "up"},
                    {"dir": "amelia", "facing": "up"},
                ]
            },
            {"wait": 10},
            _say(dmap, "210021"),
            {"wait": 8},
            _say(dmap, "210022"),
            {"wait": 10},
            _say(dmap, "210023"),
            # gap23-24 (507.64..511.22s, 3.58s): wait 1.1s (up), Emilia/Amelia left, wait 1.1s, Shera down, wait 1.25s
            {"wait": 66},
            {"dir": "emilia", "facing": "left", "sync": False},
            {"dir": "amelia", "facing": "left", "sync": True},
            {"wait": 66},
            {"dir": "shera", "facing": "down", "sync": True},
            {"wait": 75},
            _say(dmap, "210024"),
            # gap24-25 (513.57..518.06s, 4.49s): wait 0.6s, then pan left (895->809, speed=8, 1.8s) + Ozetta up/Riley down, then wait 1.75s
            {"wait": 36},
            {"dir": "ozetta", "facing": "up", "sync": False},
            {"dir": "riley", "facing": "down", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (809, 800), "speed": 8}},
                    {"move": "shera", "to_pos": (735, 655), "speed": 8},
                ]
            },
            {"dir": "shera", "facing": "right", "sync": True},
            {"wait": 105},
            # d25 (518.06..522.87s): Amelia stays left 0.9s then turns up at 519.0s
            {
                "parallel": [
                    _say(dmap, "210025"),
                    {"wait": 55},
                    {"dir": "amelia", "facing": "up"},
                ]
            },
            {"wait": 10},
            _say(dmap, "210026"),
            {"wait": 10},
            _say(dmap, "210027"),
            {"wait": 10},
            {"dir": "shera", "facing": "down", "sync": True},
            _say(dmap, "210028"),
            {"wait": 10},
            _say(dmap, "210029"),
            {"wait": 10},
            _say(dmap, "210030"),
            {"wait": 10},
            {"dir": "shera", "facing": "right", "sync": True},
            _say(dmap, "210031"),
            {"wait": 16},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 397700603 — 음모의 대관식·전야 [sm02 aristocrat_mansion_parlor]
# ---------------------------------------------------------------------------

def build_scene_397700603_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 793)},
        "bgm": "la104_event_wrongness.acb",  # 400104
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 6},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("mercenary", 200001, 200107400, (373, 651), "right"),
            _npc("madal", 200002, 100011600, (672, 623), "up"),
        ],
        "steps": [
            # PRE (557.39..560.89s, 3.5s): Madal starts up (0.6s), turns down (1.8s), turns back up (1.1s)
            {"wait": 36},
            {"dir": "madal", "facing": "down", "sync": True},
            {"wait": 108},
            {"dir": "madal", "facing": "up", "sync": True},
            {"wait": 60},
            {"letterbox": True},
            # d1..d2: Madal paces north from (672, 623) to (672, 535) during d1
            {
                "parallel": [
                    {"move": "madal", "to_pos": (672, 535), "speed": 12},
                    _say(dmap, "210001"),
                ]
            },
            {"dir": "madal", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 10},
            _say(dmap, "210003"),
            # gap3-4 (574.27..575.91s): Madal stays up ~1.0s then turns left
            {"wait": 60},
            {"dir": "madal", "facing": "left", "sync": True},
            {"wait": 24},
            _say(dmap, "210004"),
            {"wait": 10},
            _say(dmap, "210005"),
            # gap5-6: Madal paces back down to (672, 623) staying facing down through d6..d7
            {"move": "madal", "to_pos": (672, 623), "speed": 12},
            {"dir": "madal", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210006"),
            {"wait": 8},
            _say(dmap, "210007"),
            # gap7-8 (594.61..596.65s): Madal stays down ~1.0s then turns left
            {"wait": 55},
            {"dir": "madal", "facing": "left", "sync": True},
            {"wait": 60},
            _say(dmap, "210008"),
            {"wait": 10},
            _say(dmap, "210009"),
            {"wait": 16},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }


# ---------------------------------------------------------------------------
# 7. Scene 397700702 — 황제로서 [sm07 flashback, WHITE fade in & WHITE fade out]
# ---------------------------------------------------------------------------

def build_scene_397700702_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (14, 14),
        "start_dir": "down",
        "camera": {"pos": (842, 793)},
        "bgm": "la305_dungeon_grass1.acb",  # 400305
        "bgm_fade": 60,
        "fade_in": {"rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("shera", 200001, 100003200, (652, 580), "right"),
            _npc("amelia", 200002, 100003300, (712, 518), "down"),
            _npc("emilia", 200003, 100003310, (790, 518), "down"),
            _npc("fohlen", 200004, 100004500, (910, 518), "left", size=(80, 80)),
            _npc("ilias", 200005, 100004600, (932, 622), "left"),
            _npc("camille", 200006, 100004700, (860, 675), "left"),
            _npc("ozetta", 200007, 100011300, (762, 680), "up"),
            _npc("riley", 200008, 100011400, (680, 680), "up"),
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 8},
            _say(dmap, "210002"),
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 8},
            _say(dmap, "210004"),
            {"wait": 10},
            _say(dmap, "210005"),
            {"wait": 10},
            # d6 (757.04s): Ilias turns up at +0.95s (758.0s)
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 55},
                    {"dir": "ilias", "facing": "up"},
                ]
            },
            {"wait": 10},
            # d7 (762.35s): Ilias turns left & Shera turns down at +0.95s (763.3s)
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 55},
                    {"dir": "ilias", "facing": "left"},
                    {"dir": "shera", "facing": "down"},
                ]
            },
            {"wait": 10},
            # d8 (767.87s): Shera & Riley turn right at +1.1s (768.97s)
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 66},
                    {"dir": "shera", "facing": "right"},
                    {"dir": "riley", "facing": "right"},
                ]
            },
            {"wait": 10},
            {"dir": "riley", "facing": "up", "sync": True},
            _say(dmap, "210009"),
            {"wait": 10},
            # d10 (777.99s): Ilias turns up at +0.95s (778.95s)
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"wait": 55},
                    {"dir": "ilias", "facing": "up"},
                ]
            },
            # gap10-11 (782.90..783.92s): Emilia turns left at 783.4s, back down mid-d11 (785.67s)
            {"wait": 30},
            {"dir": "emilia", "facing": "left", "sync": True},
            {"wait": 30},
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"wait": 105},
                    {"dir": "emilia", "facing": "down"},
                ]
            },
            {"wait": 10},
            # d12 (790.76s): Ilias turns left at +1.0s (791.76s)
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 60},
                    {"dir": "ilias", "facing": "left"},
                ]
            },
            {"wait": 10},
            # d13 (795.57s): Shera turns down at +0.95s (796.52s)
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 55},
                    {"dir": "shera", "facing": "down"},
                ]
            },
            {"wait": 10},
            _say(dmap, "210014"),
            {"wait": 10},
            _say(dmap, "210015"),
            {"wait": 8},
            _say(dmap, "210016"),
            # gap16-17 (814.37..817.44s): Shera turns right at 815.4s
            {"wait": 60},
            {"dir": "shera", "facing": "right", "sync": True},
            {"wait": 120},
            _say(dmap, "210017"),
            {"wait": 10},
            _say(dmap, "210018"),
            # gap18-19 (826.64..829.19s): Shera turns down at 828.15s
            {"wait": 90},
            {"dir": "shera", "facing": "down", "sync": True},
            {"wait": 60},
            _say(dmap, "210019"),
            {"wait": 8},
            _say(dmap, "210020"),
            # gap20-21 (838.29..840.33s): Shera turns right at 839.4s
            {"wait": 65},
            {"dir": "shera", "facing": "right", "sync": True},
            {"wait": 55},
            _say(dmap, "210021"),
            {"wait": 10},
            # d22 (845.65s): Amelia, Emilia, Camille, Riley turn at +1.55s (847.2s)
            {
                "parallel": [
                    _say(dmap, "210022"),
                    {"wait": 94},
                    {"dir": "riley", "facing": "right"},
                    {"dir": "amelia", "facing": "right"},
                    {"dir": "emilia", "facing": "right"},
                    {"dir": "camille", "facing": "up"},
                ]
            },
            # gap22-23 (849.94..852.08s): Camille turns left at 850.95s; Amelia & Emilia turn down mid-d23 (853.0s)
            {"wait": 60},
            {"dir": "camille", "facing": "left", "sync": True},
            {"wait": 66},
            {
                "parallel": [
                    _say(dmap, "210023"),
                    {"wait": 55},
                    {"dir": "amelia", "facing": "down"},
                    {"dir": "emilia", "facing": "down"},
                ]
            },
            {"wait": 10},
            {"dir": "riley", "facing": "up", "sync": True},
            _say(dmap, "210024"),
            {"wait": 10},
            _say(dmap, "210025"),
            {"wait": 8},
            _say(dmap, "210026"),
            {"wait": 12},
            _say(dmap, "210027"),
            {"wait": 10},
            # d28 (877.02s): Shera turns down at +0.95s (877.97s)
            {
                "parallel": [
                    _say(dmap, "210028"),
                    {"wait": 55},
                    {"dir": "shera", "facing": "down"},
                ]
            },
            {"wait": 10},
            # d29 (884.17s): Shera turns right at +1.0s (885.17s)
            {
                "parallel": [
                    _say(dmap, "210029"),
                    {"wait": 60},
                    {"dir": "shera", "facing": "right"},
                ]
            },
            {"wait": 10},
            # d30 (888.98s): Shera turns down at +1.0s (889.98s)
            {
                "parallel": [
                    _say(dmap, "210030"),
                    {"wait": 60},
                    {"dir": "shera", "facing": "down"},
                ]
            },
            {"wait": 10},
            # d31 (894.80s): Shera turns right at +1.1s (895.9s)
            {
                "parallel": [
                    _say(dmap, "210031"),
                    {"wait": 66},
                    {"dir": "shera", "facing": "right"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210032"),
            {"wait": 10},
            _say(dmap, "210033"),
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 8. Scene 397700801 — 나아가는 자, 받쳐 주는 자 [sm12 -> sm13]
# ---------------------------------------------------------------------------

def build_scene_397700801_doc(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = {**_tellers(scene_json), 100006: "제이크"}
    extra_res = [
        {"id": 30001, "name": FN_JAKE},
        {"id": 30002, "name": FN_SHKNL},
        {"id": 30003, "name": FN_JKBAT},
        {"id": 30004, "name": FN_EMBAT},
        {"id": 30005, "name": FN_OZBAT},
    ]

    # Part 1: sm12 Coronation Balcony & Cheering Plaza (dlgs 210001..210003, BGM 400105)
    p1_actors: list[dict[str, Any]] = [
        _pose("shera_knl", 200001, 30002, (435, 567), visible=True),
        _pose("cleric", 200002, 30002, (520, 568), image_x=58),
    ]
    for ci, (nid, pos, facing) in enumerate(SM12_CROWD, start=200003):
        p1_actors.append(_npc(f"crowd_{ci}", ci, nid, pos, facing))

    part1_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 1314)},
        "bgm": "la105_event_grandnavigation.acb",  # 400105
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 6},
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": p1_actors,
        "steps": [
            # PRE (1258.29..1265.77s, 7.48s): Smooth vertical pan up (1314->790, speed=12, 7.28s) + brief pause
            {"camera": {"to_pos": (552, 790), "speed": 12}},
            {"wait": 16},
            {"letterbox": True},
            {"wait": 6},
            _say(dmap, "210001"),
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 410},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
            {"raw_cmd": {"op": "move_map", "map_id": 13, "x": 10, "y": 14, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm13 Secret Stone Corridor (dlgs 210004..210030, BGM 400306 -> silence -> 400101)
    part2_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 1085)},
        "bgm": "la306_dungeon_sewer1.acb",  # 400306
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("rem_lead", 200001, 200100270, (504, 1520), "up"),
            _npc("rem_cow", 200002, 200100140, (462, 1620), "up"),
            _npc("rem_zea", 200003, 200100140, (544, 1620), "up"),
            _obj_walk("jake", 200004, 30001, (510, 396), visible=True),
            _npc("ozetta", 200005, 100011300, (461, 220), "down", visible=False),
            _npc("emilia", 200006, 100003310, (872, 485), "left", visible=True),
            _pose("ozetta_bat", 200007, 30005, (402, 575), visible=False),
            _pose("emilia_bat", 200008, 30004, (600, 574), visible=False),
            _pose("jake_bat", 200009, 30003, (462, 554), size=(116, 116), visible=False),
        ],
        "steps": [
            {"dir": "jake", "facing": "up", "sync": False},
            # Remnant trio sneaks up from bottom white doorway of secret corridor
            {
                "parallel": [
                    {"move": "rem_lead", "to_pos": (504, 951), "speed": 22},
                    {"wait": 18},
                    {"move": "rem_cow", "to_pos": (462, 1071), "speed": 24},
                    {"move": "rem_zea", "to_pos": (544, 1071), "speed": 24},
                ]
            },
            {"letterbox": True},
            {"wait": 6},
            _say(dmap, "210004"),
            {"wait": 10},
            _say(dmap, "210005"),
            {"wait": 10},
            _say(dmap, "210006"),
            {"wait": 10},
            _say(dmap, "210007"),
            # gap7-8 (1314.82..1319.12s, 4.30s): flankers glance outward (1315.25s), pause ~1.9s, then pan UP together (1085->795)
            {"bgm_fadeout": 60},
            {"dir": "rem_cow", "facing": "left", "sync": False},
            {"dir": "rem_zea", "facing": "right", "sync": True},
            {"wait": 115},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 795), "speed": 18}},
                    {"move": "rem_cow", "to_pos": (401, 781), "speed": 20},
                    {"move": "rem_zea", "to_pos": (601, 781), "speed": 20},
                ]
            },
            {"dir": "rem_lead", "facing": "up", "sync": False},
            {"dir": "rem_cow", "facing": "up", "sync": False},
            {"dir": "rem_zea", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dmap, "210008"),
            {"wait": 8},
            # d9 (1325.66s): Remnant leader steps up between the two flankers DURING d9
            {
                "parallel": [
                    {"move": "rem_lead", "to_pos": (502, 812), "speed": 16},
                    _say(dmap, "210009"),
                ]
            },
            {"dir": "rem_lead", "facing": "up", "sync": True},
            {"wait": 10},
            # d10 (1332.2s): Jake speaks (still facing up); BGM 400101 starts!
            {"bgm": "la101_event_initiate.acb", "fade": 60},
            _say(dmap, "210010"),
            {"wait": 10},
            _say(dmap, "210011"),
            {"wait": 10},
            _say(dmap, "210012"),
            {"dir": "jake", "facing": "down", "sync": True},
            {"wait": 8},
            # d13..d14 (1347.4..1353.0s): Jake walks down corridor steps to (510, 542) DURING d13
            {
                "parallel": [
                    {"move": "jake", "to_pos": (510, 542), "speed": 12},
                    _say(dmap, "210013"),
                ]
            },
            {"dir": "jake", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210014"),
            {"wait": 8},
            {"dir": "rem_cow", "facing": "right", "sync": True},
            _say(dmap, "210015"),
            {"wait": 10},
            _say(dmap, "210016"),
            # d17 (1365.82s): Ozetta runs down; rem_cow stays right until 1366.8s then turns up
            {"show": "ozetta", "sync": True},
            {
                "parallel": [
                    {"move": "ozetta", "to_pos": (461, 452), "speed": 20},
                    _say(dmap, "210017"),
                    {"wait": 60},
                    {"dir": "rem_cow", "facing": "up"},
                ]
            },
            {"dir": "ozetta", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210018"),
            # d19 (1374.2..1378.8s): Emilia runs in from RIGHT hallway (872->604, 1.3s), then turns down at 1375.8s
            {
                "parallel": [
                    {"move": "emilia", "to_pos": (604, 485), "speed": 34},
                    _say(dmap, "210019"),
                    {"wait": 90},
                    {"dir": "emilia", "facing": "down"},
                ]
            },
            # gap19-20 (1378.80..1379.92s): Ozetta stays down until 1379.6s then turns right
            {"wait": 45},
            {"dir": "ozetta", "facing": "right", "sync": True},
            {"wait": 18},
            _say(dmap, "210020"),
            # gap20-21 (1384.01..1385.14s): Emilia stays down until 1384.6s then turns left
            {"wait": 35},
            {"dir": "emilia", "facing": "left", "sync": True},
            {"wait": 24},
            _say(dmap, "210021"),
            {"wait": 10},
            # d22 (1390.76..1394.23s): Ozetta turns down mid-d22 (1392.1s)
            {
                "parallel": [
                    _say(dmap, "210022"),
                    {"wait": 80},
                    {"dir": "ozetta", "facing": "down"},
                ]
            },
            # gap22-23..d23 (1394.23..1401.08s): Jake turns right (1394.7..1396.8s), then turns up mid-d23 (1396.9s)
            {"wait": 20},
            {"dir": "jake", "facing": "right", "sync": True},
            {"wait": 30},
            {
                "parallel": [
                    _say(dmap, "210023"),
                    {"wait": 90},
                    {"dir": "jake", "facing": "up"},
                ]
            },
            {"wait": 8},
            _say(dmap, "210024"),
            {"wait": 10},
            _say(dmap, "210025"),
            {"wait": 8},
            # d26 (1409.87..1414.47s): Jake & Emilia stay up/left for 1.1s then turn down at 1411.0s
            {
                "parallel": [
                    _say(dmap, "210026"),
                    {"wait": 70},
                    {"dir": "jake", "facing": "down"},
                    {"dir": "emilia", "facing": "down"},
                ]
            },
            {"wait": 8},
            # JP 1416.26..1417.70: Ozetta moves left, then south during d27.
            # Raise the shield at 1418.23, before the dialogue closes.
            {
                "parallel": [
                    _say(dmap, "210027"),
                    {"wait": 40},
                    {"move": "ozetta", "to_pos": (402, 575), "axis_order": 1, "speed": 21},
                    {"wait": 119},
                    {"system_se": 4},
                    {"swap_pose": ("ozetta", "ozetta_bat")},
                ]
            },
            {"wait": 8},
            # JP 1420.74..1421.47: Emilia steps down and draws her claws at 1422.73.
            {
                "parallel": [
                    _say(dmap, "210028"),
                    {"wait": 20},
                    {"move": "emilia", "to_pos": (600, 574), "axis_order": 1, "speed": 21},
                    {"wait": 120},
                    {"system_se": 4},
                    {"swap_pose": ("emilia", "emilia_bat")},
                ]
            },
            {"wait": 8},
            # JP 1425.76..1426.73: Jake steps forward once during d29.
            # Keep his feet planted until the weapon swap at 1430.79.
            {
                "parallel": [
                    _say(dmap, "210029"),
                    {"wait": 15},
                    {"move": "jake", "to_pos": (495, 617), "axis_order": 1, "speed": 11},
                ]
            },
            {"wait": 22},
            {"system_se": 4},
            {"swap_pose": ("jake", "jake_bat")},
            {"wait": 45},
            _say(dmap, "210030"),
            {"wait": 16},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }

    _, txt1, tel_bytes, doc1 = ebc.compile_scene_spec(part1_spec)
    _, txt2, _, doc2 = ebc.compile_scene_spec(part2_spec)

    m12 = next(m for m in doc1["maps"] if m["map_id"] == 12)
    m12["events"][0]["pages"][0]["script"] = [
        c for c in m12["events"][0]["pages"][0]["script"] if c["op"] != "end_scene"
    ]
    m13 = next(m for m in doc2["maps"] if m["map_id"] == 13)

    merged_maps = []
    for m in doc1["maps"]:
        if m["map_id"] == 12:
            merged_maps.append(m12)
        elif m["map_id"] == 13:
            merged_maps.append(m13)
        else:
            merged_maps.append(m)

    all_lines = (
        [ln for ln in txt1.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt2.decode("utf-8").split("\r\n") if ln]
    )
    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": 12,
        "start_x": 10,
        "start_y": 14,
        "start_dir": ebc.DIR_DOWN,
        "extra_resources": extra_res,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
        "extra_files": {
            FN_JAKE: assets[FN_JAKE],
            FN_SHKNL: assets[FN_SHKNL],
            FN_JKBAT: assets[FN_JKBAT],
            FN_EMBAT: assets[FN_EMBAT],
            FN_OZBAT: assets[FN_OZBAT],
        },
    }


# ---------------------------------------------------------------------------
# 9. Scene 397700802 — 형의 등 [sm12 -> sm13 -> sm14 Finale]
# ---------------------------------------------------------------------------

def build_scene_397700802_doc(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = {**_tellers(scene_json), 100006: "제이크"}
    extra_res = [
        {"id": 30001, "name": FN_JAKE},
        {"id": 30002, "name": FN_SHERA},
        {"id": 30003, "name": FN_CLERIC},
    ]

    # --- Part 1: sm12 Coronation Balcony & Plaza (dlgs 210001..210007, BGM 400105) ---
    p1_actors: list[dict[str, Any]] = [
        _obj_walk("shera", 200001, 30002, (493, 582), visible=True),
        _pose("cleric", 200002, 30003, (583, 511)),
        _pose("cleric_left", 200090, 30003, (583, 511), visible=False, image_x=58),
        _pose("cleric_up", 200091, 30003, (583, 511), visible=False, image_x=116),
        _npc("messenger", 200003, 200100140, (464, 100), "down", visible=True),
    ]
    for ci, (nid, pos, facing) in enumerate(SM12_CROWD, start=200004):
        p1_actors.append(_npc(f"crowd_{ci}", ci, nid, pos, facing))

    part1_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 1236)},
        "bgm": "la105_event_grandnavigation.acb",  # 400105
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": p1_actors,
        "steps": [
            {"dir": "shera", "facing": "down", "sync": True},
            {"wait": 24},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 10},
            _say(dmap, "210002"),
            # The last 42 frames before d3 are the messenger emerging
            # under the arch (stage_770), in place of the old static wait.
            {"wait": 16},
            {"camera": {"to_pos": (552, 789), "speed": 16}},
            {"wait": 3},
            # Start the line first. The staging pass inserts a direction
            # sync immediately before dialogue, which would stall the run.
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"move": "messenger", "to_pos": (464, 477), "speed": 20},
                    {"wait": 55},
                    {"swap_pose": ("cleric", "cleric_left")},
                ]
            },
            {"dir": "shera", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dmap, "210004"),
            # JP 1466..1469: the messenger whispers, retreats to the arch
            # and faces the audience again before the fifth line.
            {"move": "messenger", "to_pos": (464, 540), "speed": 14},
            {"dir": "messenger", "facing": "right", "sync": True},
            {"wait": 120},
            {"move": "messenger", "to_pos": (464, 100), "speed": 22},
            {"dir": "messenger", "facing": "down", "sync": True},
            _say(dmap, "210005"),
            {"wait": 6},
            # d6 (1472.09..1476.28s): Shera turns right to the cleric.
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 55},
                    {"dir": "shera", "facing": "right"},
                ]
            },
            {"hide": "messenger", "sync": True},
            {"wait": 8},
            _say(dmap, "210007"),
            {"letterbox": False},
            # JP 1483.9..1486.3: the messenger leads Shera back into the
            # castle at 120 px/s. The crown bearer turns toward them.
            {"dir": "shera", "facing": "up", "sync": True},
            {
                "parallel": [
                    {"move": "messenger", "to_pos": (464, 228), "speed": 20},
                    {"move": "shera", "to_pos": (493, 100), "speed": 20},
                    {"wait": 45},
                    {"bgm_fadeout": 60},
                    {"wait": 30},
                    {"swap_pose": ("cleric_left", "cleric_up")},
                    {"wait": 75},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 20},
                ]
            },
            {"hide": "shera", "sync": True},
            {"raw_cmd": {"op": "move_map", "map_id": 13, "x": 10, "y": 14, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # --- Part 2: sm13 Secret Stone Corridor (dlgs 210008..210022, BGM 400101) ---
    part2_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 823)},
        "bgm": "la101_event_initiate.acb",  # 400101
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("ozetta", 200001, 100011300, (419, 660), "down"),
            _npc("emilia", 200002, 100003310, (579, 603), "down"),
            _obj_walk("jake", 200003, 30001, (507, 748), visible=True),
            _obj_walk("shera", 200004, 30002, (498, 280), visible=False),
            _npc("escort", 200005, 200100140, (522, 260), "down", visible=False),
        ],
        "steps": [
            {"dir": "jake", "facing": "up", "sync": True},
            {"wait": 16},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210008"),
            {"move": "ozetta", "to_pos": (419, 748), "speed": 14},
            {"dir": "ozetta", "facing": "right", "sync": False},
            {"dir": "jake", "facing": "left", "sync": True},
            _say(dmap, "210009"),
            {"wait": 10},
            _say(dmap, "210010"),
            {"wait": 8},
            {"dir": "jake", "facing": "up", "sync": True},
            _say(dmap, "210011"),
            {"wait": 8},
            # d12 (1516.34..1520.64s): Jake stays up 0.45s then turns down at 1516.8s
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 28},
                    {"dir": "jake", "facing": "down"},
                ]
            },
            # gap12-13 (1520.64..1522.99s, 2.35s): pause 0.85s (Ozetta still right), then pan DOWN & Jake walks to (505, 1004)
            {"wait": 52},
            {"dir": "ozetta", "facing": "down", "sync": False},
            {"dir": "emilia", "facing": "down", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 1115), "speed": 26}},
                    {"move": "jake", "to_pos": (505, 1004), "speed": 22},
                    {"move": "emilia", "to_pos": (579, 775), "speed": 18},
                ]
            },
            {"dir": "jake", "facing": "down", "sync": True},
            _say(dmap, "210013"),
            # gap13-14 (1526.67..1541.89s, 15.22s): exact 4-phase choreography
            # Phase 1 (3.27s = 196f): Jake pauses & (...) silence emote at (505, 1004)
            {"wait": 58},
            {"emote": "jake", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
            {"wait": 48},
            # Phase 2 (5.84s = 350f): Jake walks south offscreen
            {"move": "jake", "to_pos": (505, 1740), "speed": 21},
            {"hide": "jake", "sync": True},
            # Phase 3 (2.56s = 154f): Camera pans back UP (1115 -> 823)
            {"camera": {"to_pos": (552, 823), "speed": 19}},
            # Phase 4 (3.02s = 181f): Shera & escort arrive; Ozetta & Emilia turn up at 1540.0s
            {"show": "shera", "sync": False},
            {"show": "escort", "sync": True},
            {
                "parallel": [
                    {"move": "shera", "to_pos": (498, 642), "speed": 20},
                    {"move": "escort", "to_pos": (522, 422), "speed": 20},
                    {"wait": 95},
                    {"dir": "ozetta", "facing": "up"},
                    {"dir": "emilia", "facing": "up"},
                ]
            },
            {"dir": "shera", "facing": "down", "sync": True},
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 10},
            _say(dmap, "210015"),
            {"wait": 8},
            # d16 (1555.59..1560.19s): Emilia faces left 1.65s then turns down at 1557.25s
            {"dir": "emilia", "facing": "left", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210016"),
                    {"wait": 100},
                    {"dir": "emilia", "facing": "down"},
                ]
            },
            # gap16-17 (1560.19..1562.95s): (!) exclamation emote above Shera
            {"emote": "shera", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 8},
            # d17 (1562.95..1566.32s): Shera runs south & pan DOWN; Ozetta turns right (1563.5s) then down (1564.3s)
            {
                "parallel": [
                    _say(dmap, "210017"),
                    {"camera": {"to_pos": (552, 1115), "speed": 20}},
                    {"move": "shera", "to_pos": (498, 933), "speed": 20},
                    {"wait": 35},
                    {"dir": "ozetta", "facing": "right"},
                    {"wait": 45},
                    {"dir": "ozetta", "facing": "down"},
                ]
            },
            {"dir": "shera", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210018"),
            {"wait": 10},
            _say(dmap, "210019"),
            {"wait": 10},
            _say(dmap, "210020"),
            {"wait": 10},
            _say(dmap, "210021"),
            {"wait": 10},
            _say(dmap, "210022"),
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
            {"raw_cmd": {"op": "move_map", "map_id": 14, "x": 10, "y": 14, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # --- Part 3: sm14 Imperial Capital Celebration Boulevard (dlgs 210023..210026, BGM 400204) ---
    p3_actors: list[dict[str, Any]] = [
        _obj_walk("jake_end", 200001, 30001, (490, 416), visible=True),
    ]
    for ci, (nid, pos, facing) in enumerate(SM14_CROWD, start=200002):
        p3_actors.append(_npc(f"cit_{ci}", ci, nid, pos, facing))
    # JP 1604.5..1605.8: two children run north past Jake. They are not
    # part of the stationary crowd on the return pan.
    p3_actors.extend([
        _npc("child_green", 200047, 200101400, (552, 1344), "up", visible=False),
        _npc("child_blue", 200048, 200101440, (581, 1402), "up", visible=False),
    ])

    part3_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 790)},
        "bgm": "la204_town_metropolis.acb",  # 400204
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": p3_actors,
        "steps": [
            {"dir": "jake_end", "facing": "down", "sync": True},
            # JP 1598..1600: Jake enters during the fade, before the pan.
            {"parallel": [
                {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
                {"move": "jake_end", "to_pos": (490, 616), "speed": 15},
            ]},
            {"letterbox": True},
            # Through lines 23..26 he stays 174 map pixels above the camera.
            # Both tracks share the same speed. Keep moving for the full
            # Korean text reveal and hold (3.15s on line 24, 3.37s on 25).
            # Keep dialogue ahead of each pan so the staging direction
            # sync cannot finish the camera and Jake's walk before the line.
            {
                "parallel": [
                    _say(dmap, "210023"),
                    {"camera": {"to_pos": (552, 1055), "speed": 15}},
                    {"move": "jake_end", "to_pos": (490, 881), "speed": 15},
                ]
            },
            # gap23-24 (0.41s = 25f): keep panning +35px
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 1090), "speed": 15}},
                    {"move": "jake_end", "to_pos": (490, 916), "speed": 15},
                ]
            },
            {
                "parallel": [
                    _say(dmap, "210024"),
                    {"camera": {"to_pos": (552, 1375), "speed": 15}},
                    {"move": "jake_end", "to_pos": (490, 1201), "speed": 15},
                    {"show": "child_green"},
                    {"show": "child_blue"},
                    {"move": "child_green", "to_pos": (552, 580), "speed": 42},
                    {"move": "child_blue", "to_pos": (581, 638), "speed": 42},
                ]
            },
            {"hide": "child_green"},
            {"hide": "child_blue", "sync": True},
            # The localized line uses the first 30px of the original 45px gap.
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 1390), "speed": 15}},
                    {"move": "jake_end", "to_pos": (490, 1216), "speed": 15},
                ]
            },
            {
                "parallel": [
                    _say(dmap, "210025"),
                    {"camera": {"to_pos": (552, 1696), "speed": 15}},
                    {"move": "jake_end", "to_pos": (490, 1522), "speed": 15},
                ]
            },
            {
                "parallel": [
                    _say(dmap, "210026"),
                    {"camera": {"to_pos": (552, 1965), "speed": 15}},
                    {"move": "jake_end", "to_pos": (490, 1791), "speed": 15},
                ]
            },
            {"letterbox": False},
            # POST (1613.64..1622.33s, 8.69s): Jake exits south (3.23s = 194f), then pan UP (5.29s = 318f) -> fade out at end
            {"move": "jake_end", "to_pos": (490, 2550), "speed": 39},
            {"hide": "jake_end", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 790), "speed": 37}},
                    {"wait": 260},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
                ]
            },
        ],
    }

    _, txt1, tel_bytes, doc1 = ebc.compile_scene_spec(part1_spec)
    _, txt2, _, doc2 = ebc.compile_scene_spec(part2_spec)
    _, txt3, _, doc3 = ebc.compile_scene_spec(part3_spec)

    m12 = next(m for m in doc1["maps"] if m["map_id"] == 12)
    m12["events"][0]["pages"][0]["script"] = [
        c for c in m12["events"][0]["pages"][0]["script"] if c["op"] != "end_scene"
    ]
    m13 = next(m for m in doc2["maps"] if m["map_id"] == 13)
    m13["events"][0]["pages"][0]["script"] = [
        c for c in m13["events"][0]["pages"][0]["script"] if c["op"] != "end_scene"
    ]
    m14 = next(m for m in doc3["maps"] if m["map_id"] == 14)

    merged_maps = []
    for m in doc1["maps"]:
        if m["map_id"] == 12:
            merged_maps.append(m12)
        elif m["map_id"] == 13:
            merged_maps.append(m13)
        elif m["map_id"] == 14:
            merged_maps.append(m14)
        else:
            merged_maps.append(m)

    all_lines = (
        [ln for ln in txt1.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt2.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt3.decode("utf-8").split("\r\n") if ln]
    )
    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": 12,
        "start_x": 10,
        "start_y": 14,
        "start_dir": ebc.DIR_DOWN,
        "extra_resources": extra_res,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
        "extra_files": {
            FN_JAKE: assets[FN_JAKE],
            FN_SHERA: assets[FN_SHERA],
            FN_CLERIC: assets[FN_CLERIC],
        },
    }


# ---------------------------------------------------------------------------
# Roundtrip + TOC Sort + Gate 1 Transition + Zero-JP Verifier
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

    if not (scene_links.check(stem, doc) or has_end_scene):
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    if JP_CHAR_RE.search(raw_text):
        raise RuntimeError(f"{cpk_path.name}: Japanese character found in event_text!")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    raw_tel = files[f"{stem}_event_teller.txt"].decode("utf-8")
    if JP_CHAR_RE.search(raw_tel):
        raise RuntimeError(f"{cpk_path.name}: Japanese character found in event_teller!")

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
    ap.add_argument("--only", nargs="*", default=None, help="Optional scene stem(s) to rebuild")
    args = ap.parse_args()

    scenes_by_id = load_part_b_dialogues()
    assets = build_part_b_assets()
    sub_297701 = ebc.load_submaps_from_map_cpk(MAP_297701_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("397700501", build_scene_397700501_spec(scenes_by_id["397700501"]), TEMPLATE_3FILE, [], [6]),
        ("397700502", build_scene_397700502_spec(scenes_by_id["397700502"]), TEMPLATE_3FILE, [], [9]),
        ("397700503", build_scene_397700503_spec(scenes_by_id["397700503"]), TEMPLATE_3FILE, [], [10]),
        ("397700601", build_scene_397700601_spec(scenes_by_id["397700601"]), TEMPLATE_3FILE, [], [11]),
        ("397700602", build_scene_397700602_spec(scenes_by_id["397700602"], assets), TEMPLATE_4FILE, [FN_EMSAL], [7]),
        ("397700603", build_scene_397700603_spec(scenes_by_id["397700603"]), TEMPLATE_3FILE, [], [2]),
        ("397700702", build_scene_397700702_spec(scenes_by_id["397700702"]), TEMPLATE_3FILE, [], [7]),
        (
            "397700801",
            build_scene_397700801_doc(scenes_by_id["397700801"], assets),
            TEMPLATE_8FILE,
            [FN_JAKE, FN_SHKNL, FN_JKBAT, FN_EMBAT, FN_OZBAT],
            [12, 13],
        ),
        (
            "397700802",
            build_scene_397700802_doc(scenes_by_id["397700802"], assets),
            TEMPLATE_6FILE,
            [FN_JAKE, FN_SHERA, FN_CLERIC],
            [12, 13, 14],
        ),
    ]

    only_set = set(args.only) if args.only else None
    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, active_mids in jobs:
        if only_set is not None and stem not in only_set:
            continue
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, sub_297701, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 9 AREA-770 CUSTOM-B CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 transition flags).")


if __name__ == "__main__":
    main()
