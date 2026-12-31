#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29878100.cpk (27 submaps) for Area 878.

Area 878: 暁やみを走れ / Running Through Daybreak / 새벽 어둠을 달려라
(Aldore King Rain Story Event, 17 scenes 398780101..398780802, 41 fade-separated segments).
F_MISSION_MST points all 17 missions of Area 878 to custom map_id=298781 (29878100.cpk).

Reconstructs all 27 distinct locations via multi-frame actor-rejecting median stitching
from native portrait JP video `jp_full_yrKZLKCSN0Q.mp4` (608x1080 -> 608x1044 after
36px iOS red status bar crop; world scale 640 / 608 = 1.05263158, nearly 1:1 native px):
  - sm00 aldore_palace_throne_hall   : S01 (398780101p1) + S41 (398780802p3)
  - sm01 aldore_factory_exterior     : S02 (398780101p2)
  - sm02 aldore_slum_street          : S03 (398780101p3)
  - sm03 aldore_factory_ruins        : S04 (398780102p1)
  - sm04 aldore_interrogation_room   : S05 (398780201p1)
  - sm05 prison_cell_block           : S06 (398780201p2) + S09 (398780202p3) + S10 (398780301p1) + S13 (398780301p4)
  - sm06 prison_outer_yard           : S07 (398780202p1) + S11 (398780301p2)
  - sm07 prison_inner_courtyard      : S08 (398780202p2) + S12 (398780301p3)
  - sm08 prison_escape_dungeon_south : S14 (398780302p1)
  - sm09 prison_sewer_canal          : S15 (398780302p2)
  - sm10 prison_cliff_wall           : S17 (398780303p1)
  - sm11 misty_ravine_path           : S18 (398780303p2)
  - sm12 daybreak_canyon_cliff       : S19 (398780401p1) + S20 (398780401p2) (+ S18 flashback)
  - sm13 ruined_campfire_shelter     : S21 (398780402p1)
  - sm14 rebel_brick_hideout         : S22 (398780501p1) + S23 (398780501p2)
  - sm15 aldore_back_alley_north     : S24 (398780502p1) (+ S38 flashback)
  - sm16 prison_camp_north_gate      : S26 (398780502p3) + S33 (398780701p2) + S39 (398780802p1)
  - sm17 prison_camp_south_plaza     : S36 (398780701p5) + S37 (398780702p1) + S38 (398780801p1) + S40 (398780802p2)
  - sm18 prison_gatehouse_depot      : S27 (398780601p1)
  - sm19 canyon_camp_west_path       : S28 (398780601p2)
  - sm20 canyon_camp_east_wall       : S29 (398780601p3)
  - sm21 canyon_camp_tunnel_gate     : S30 (398780602p1)
  - sm22 canyon_work_camp_terrace    : S31 (398780602p2) + S34 (398780701p3)
  - sm23 canyon_camp_north_pass      : S35 (398780701p4)
  - sm24 canyon_camp_road_gate       : S32 (398780701p1)
  - sm25 prison_escape_dungeon_boss  : S16 (398780302p3)
  - sm26 aldore_back_alley_south     : S25 (398780502p2)

Outputs:
  - build/out/story_reconstruct/878/29878100.cpk (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/878/29878100_proof.png (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/878/map_and_sprite_match.json (atomic .tmp -> os.replace)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_29878100_cpk.py
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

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
import video_scene_tracker as vst  # noqa: E402

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "878"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
OUT_CPK = OUT_DIR / "29878100.cpk"
OUT_PROOF = OUT_DIR / "29878100_proof.png"
OUT_MATCH_JSON = OUT_DIR / "map_and_sprite_match.json"

# Native portrait YRK video (608x1080) with 36px iOS red status bar cropped from top -> 608x1044
YRK_TOP_CROP = 36
YRK_W = 608
YRK_H = 1080 - YRK_TOP_CROP  # 1044
WORLD_VIEW_W = 640.0
WORLD_SCALE = WORLD_VIEW_W / YRK_W  # 640 / 608 = 1.0526315789473684
SCALE_V = YRK_W / WORLD_VIEW_W      # 0.95
TILE_PX = mbc.TILE_PX               # 58
BORDER_TILES = 4                    # 4 * 58 = 232 world px black border on all 4 sides
DLG_Y = 648                         # dialogue border at raw y=690 -> cropped y=654 (6px margin)
PAUSE_BOX = (520, 0, 608, 86)       # top-right pause button bounding box in cropped coords

# Exact 41 fade-separated YRK segments across all 17 scenes (1-indexed S01..S41).
# S10 skips pre-scene mission menu (<19575); S16 stops before final spell explosion (>27200);
# S18 excludes mid-scene daylight flashback (filtered by brightness); S38 starts after white-vignette flashback (64200).
YRK_SEGMENTS: list[dict[str, Any]] = [
    {"seg": 1,  "scene": "398780101", "part": 1, "frames": (0, 5125)},
    {"seg": 2,  "scene": "398780101", "part": 2, "frames": (5225, 5490)},
    {"seg": 3,  "scene": "398780101", "part": 3, "frames": (5540, 6925)},
    {"seg": 4,  "scene": "398780102", "part": 1, "frames": (7410, 8120), "ref_frac": 0.15},
    {"seg": 5,  "scene": "398780201", "part": 1, "frames": (8490, 11285)},
    {"seg": 6,  "scene": "398780201", "part": 2, "frames": (11380, 12585)},
    {"seg": 7,  "scene": "398780202", "part": 1, "frames": (13125, 13280), "static": True},
    {"seg": 8,  "scene": "398780202", "part": 2, "frames": (13340, 13670), "static": True},
    {"seg": 9,  "scene": "398780202", "part": 3, "frames": (13730, 17835)},
    {"seg": 10, "scene": "398780301", "part": 1, "frames": (19575, 20130)},
    {"seg": 11, "scene": "398780301", "part": 2, "frames": (20195, 20920)},
    {"seg": 12, "scene": "398780301", "part": 3, "frames": (20970, 22120), "static": True},
    {"seg": 13, "scene": "398780301", "part": 4, "frames": (22215, 24620)},
    {"seg": 14, "scene": "398780302", "part": 1, "frames": (25395, 26125)},
    {"seg": 15, "scene": "398780302", "part": 2, "frames": (26225, 26605), "horiz_only": True, "stride": 3},
    {"seg": 16, "scene": "398780302", "part": 3, "frames": (26710, 27190)},
    {"seg": 17, "scene": "398780303", "part": 1, "frames": (27885, 30365)},
    {"seg": 18, "scene": "398780303", "part": 2, "frames": (30460, 31360), "max_bright": 90.0},
    {"seg": 19, "scene": "398780401", "part": 1, "frames": (32810, 34435)},
    {"seg": 20, "scene": "398780401", "part": 2, "frames": (34470, 35175), "static": True},
    {"seg": 21, "scene": "398780402", "part": 1, "frames": (35580, 39400), "static": True},
    {"seg": 22, "scene": "398780501", "part": 1, "frames": (40215, 42245)},
    {"seg": 23, "scene": "398780501", "part": 2, "frames": (42335, 43050)},
    {"seg": 24, "scene": "398780502", "part": 1, "frames": (43525, 44335)},
    {"seg": 25, "scene": "398780502", "part": 2, "frames": (44375, 45110)},
    {"seg": 26, "scene": "398780502", "part": 3, "frames": (45215, 45630)},
    {"seg": 27, "scene": "398780601", "part": 1, "frames": (46765, 47315), "static": True},
    {"seg": 28, "scene": "398780601", "part": 2, "frames": (47345, 48035), "static": True},
    {"seg": 29, "scene": "398780601", "part": 3, "frames": (48065, 49340), "static": True},
    {"seg": 30, "scene": "398780602", "part": 1, "frames": (49905, 52115)},
    {"seg": 31, "scene": "398780602", "part": 2, "frames": (52275, 54055)},
    {"seg": 32, "scene": "398780701", "part": 1, "frames": (55000, 55560), "static": True},
    {"seg": 33, "scene": "398780701", "part": 2, "frames": (55640, 55890), "static": True},
    {"seg": 34, "scene": "398780701", "part": 3, "frames": (55990, 56355)},
    {"seg": 35, "scene": "398780701", "part": 4, "frames": (56430, 56985), "static": True},
    {"seg": 36, "scene": "398780701", "part": 5, "frames": (57100, 59560)},
    {"seg": 37, "scene": "398780702", "part": 1, "frames": (60360, 61635)},
    {"seg": 38, "scene": "398780801", "part": 1, "frames": (64200, 65710)},
    {"seg": 39, "scene": "398780802", "part": 1, "frames": (67440, 67695), "static": True},
    {"seg": 40, "scene": "398780802", "part": 2, "frames": (67810, 69065)},
    {"seg": 41, "scene": "398780802", "part": 3, "frames": (69195, 74890)},
]

# 24 unified custom submaps covering 100% of all 41 segments across all 17 scenes.
SUBMAP_SPECS: list[dict[str, Any]] = [
    {"id": 0,  "slug": "aldore_palace_throne_hall", "segs": [1, 41],           "note": "Aldore King Rain throne room & wide pillared palace hall (vertical + horizontal pan)."},
    {"id": 1,  "slug": "aldore_factory_exterior",   "segs": [2],               "note": "Industrial Aldore smokestack factory exterior (horizontal pan)."},
    {"id": 2,  "slug": "aldore_slum_street",        "segs": [3],               "note": "Dark Aldore streetlamp road & horizontal cross-street (vertical pan)."},
    {"id": 3,  "slug": "aldore_factory_ruins",      "segs": [4],               "note": "Industrial pipe-lined brick alley where Diezell surrenders."},
    {"id": 4,  "slug": "aldore_interrogation_room", "segs": [5],               "note": "White Aldore interrogation room + dark lower hallway (vertical + horizontal pan)."},
    {"id": 5,  "slug": "prison_cell_block",         "segs": [6, 9, 10, 13],    "note": "Unified underground iron-bar prison corridor & 2-bed cell block (4 segments fused)."},
    {"id": 6,  "slug": "prison_outer_yard",         "segs": [7, 11],           "note": "Outdoor sandy prison yard with dark brick wall & wooden crates."},
    {"id": 7,  "slug": "prison_inner_courtyard",    "segs": [8, 12],           "note": "Prison mess/inner courtyard with long tables & iron bars."},
    {"id": 8,  "slug": "prison_escape_dungeon_s",   "segs": [14],              "note": "Underground brick escape dungeon south chamber with water pool & rubble."},
    {"id": 9,  "slug": "prison_sewer_canal",        "segs": [15],              "note": "Horizontal brick walkway above underground sewer canal (horizontal pan)."},
    {"id": 10, "slug": "prison_cliff_wall",         "segs": [17],              "note": "Dark rocky cliff ledge overlooking tall vertical-grate prison perimeter wall."},
    {"id": 11, "slug": "misty_ravine_path",         "segs": [18],              "note": "Nighttime misty rocky ravine trail (excludes mid-scene daylight flashback on sm12)."},
    {"id": 12, "slug": "daybreak_canyon_cliff",     "segs": [19, 20],          "note": "Bright sandy cliff overlooking blue sky/clouds seamlessly stitched to lower canyon gap."},
    {"id": 13, "slug": "ruined_campfire_shelter",   "segs": [21],              "note": "Ruined stone shelter room with glowing campfire."},
    {"id": 14, "slug": "rebel_brick_hideout",       "segs": [22, 23],          "note": "Multi-level brick rebel hideout (exterior stairs down to lower brick basement)."},
    {"id": 15, "slug": "aldore_back_alley_north",   "segs": [24],              "note": "North-south Aldore streetlamp alley (north section, also S38 flashback)."},
    {"id": 16, "slug": "prison_camp_north_gate",    "segs": [26, 39, 33],      "note": "Prison camp northern concrete gate arch, truss towers & central stone gate."},
    {"id": 17, "slug": "prison_camp_south_plaza",   "segs": [36, 37, 38, 40],  "note": "Prison camp main southern courtyard, sandbags, wooden fence & cliff drop-off."},
    {"id": 18, "slug": "prison_gatehouse_depot",    "segs": [27],              "note": "Concrete prison gatehouse exterior & crate depot."},
    {"id": 19, "slug": "canyon_camp_west_path",     "segs": [28],              "note": "Diagonal rocky canyon work-camp path with wooden fences & wheelbarrow."},
    {"id": 20, "slug": "canyon_camp_east_wall",     "segs": [29],              "note": "East canyon work-camp path bordered by wooden fence, crates & concrete wall."},
    {"id": 21, "slug": "canyon_camp_tunnel_gate",   "segs": [30],              "note": "Canyon cliff tunnel entrance & wooden fence work area (horizontal pan)."},
    {"id": 22, "slug": "canyon_work_camp_terrace",  "segs": [34, 31],          "note": "Wide panoramic canyon work-camp terrace with sandbags, fences & cliff path."},
    {"id": 23, "slug": "canyon_camp_north_pass",    "segs": [35],              "note": "Vertical sandy canyon pass flanked by rocky cliffs & concrete tower."},
    {"id": 24, "slug": "canyon_camp_road_gate",     "segs": [32],              "note": "Canyon work-camp rocky passage & southern paved road gate."},
    {"id": 25, "slug": "prison_escape_dungeon_boss","segs": [16],              "note": "Underground brick escape dungeon northern magitek boss chamber."},
    {"id": 26, "slug": "aldore_back_alley_south",   "segs": [25],              "note": "North-south Aldore streetlamp alley (south section with metal bridge)."},
]


# ---------------------------------------------------------------------------
# 1. UI masking, pan tracking, and masked median stitching
# ---------------------------------------------------------------------------

def is_dialogue_open(fr_c: np.ndarray) -> bool:
    box = fr_c[700:960, 50:558]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    if b > r + 14.0 and b > 22.0:
        return True
    line_max = float(fr_c[650:662, 100:508].mean(axis=(1, 2)).max())
    return bool(line_max > 130.0 and b > r + 6.0)


def has_pause_button(fr_c: np.ndarray) -> bool:
    x0, y0, x1, y1 = PAUSE_BOX
    roi = fr_c[y0:y1, x0:x1]
    blue_mask = (roi[:, :, 0].astype(np.int16) - roi[:, :, 2].astype(np.int16) > 40) & (roi[:, :, 0] > 85)
    return int(blue_mask.sum()) > 120


def has_title_banner(fr_c: np.ndarray) -> bool:
    band = fr_c[160:360, 40:-40]
    row_b = band[:, :, 0].mean(axis=1)
    row_r = band[:, :, 2].mean(axis=1)
    return bool(np.any((row_r > 155) & (row_r > row_b + 55)))


def is_white_vignette_flashback(fr_c: np.ndarray) -> bool:
    top_edge = float(fr_c[8:36, 40:568].mean())
    left_edge = float(fr_c[40:600, 4:28].mean())
    right_edge = float(fr_c[40:600, 580:604].mean())
    return top_edge > 160.0 and left_edge > 160.0 and right_edge > 160.0


def build_valid_mask(
    fr_c: np.ndarray,
    nodlg: bool,
    top_trim: int = 0,
    left_trim: int = 0,
    right_trim: int = 0,
) -> np.ndarray:
    vm = np.zeros((YRK_H, YRK_W), dtype=bool)
    y1 = YRK_H if nodlg else DLG_Y
    vm[top_trim:y1, left_trim : YRK_W - right_trim] = True
    if has_pause_button(fr_c):
        x0, y0, x1, y1p = PAUSE_BOX
        vm[y0:y1p, x0:x1] = False
    return vm


def stitch_frames_median(
    placed_frames: list[tuple[np.ndarray, np.ndarray, int, int]],
) -> tuple[np.ndarray, tuple[int, int]]:
    min_x = min(ox for _, _, ox, _ in placed_frames)
    min_y = min(oy for _, _, _, oy in placed_frames)
    max_x = max(ox + fr.shape[1] for fr, _, ox, _ in placed_frames)
    max_y = max(oy + fr.shape[0] for fr, _, _, oy in placed_frames)
    cw, ch = max_x - min_x, max_y - min_y
    n = len(placed_frames)
    stack = np.zeros((n, ch, cw, 3), dtype=np.uint8)
    valid = np.zeros((n, ch, cw), dtype=bool)
    for i, (fr, vm, ox, oy) in enumerate(placed_frames):
        h, w = fr.shape[:2]
        x0, y0 = ox - min_x, oy - min_y
        stack[i, y0 : y0 + h, x0 : x0 + w] = fr
        valid[i, y0 : y0 + h, x0 : x0 + w] = vm

    canvas = np.zeros((ch, cw, 3), dtype=np.uint8)
    stripe = 64
    for y0 in range(0, ch, stripe):
        y1 = min(ch, y0 + stripe)
        vs = valid[:, y0:y1, :]
        av = vs.any(axis=0)
        if not av.any():
            continue
        ys, xs = np.where(av)
        pix = stack[:, y0:y1, :, :][:, ys, xs, :].astype(np.float32)
        pix[~vs[:, ys, xs]] = np.nan
        med = np.nanmedian(pix, axis=0)
        canvas[y0 + ys, xs, :] = np.clip(np.round(med), 0, 255).astype(np.uint8)
    return canvas, (min_x, min_y)


def stitch_single_segment(
    cap: cv2.VideoCapture,
    spec: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Read, track, and median-stitch one YRK segment. Returns (canvas, ref_frame, info)."""
    f0, f1 = spec["frames"]
    is_static = bool(spec.get("static", False))
    horiz_only = bool(spec.get("horiz_only", False))
    max_bright = float(spec.get("max_bright", 210.0))
    if is_static and (f1 - f0) > 120:
        f0 += 15
        f1 -= 15
    stride = int(spec.get("stride", 10 if (is_static and (f1 - f0) > 1200) else (6 if (f1 - f0) > 800 else 4)))

    cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
    raw: list[tuple[int, np.ndarray, bool, float]] = []
    for fi in range(f0, f1 + 1):
        if not cap.grab():
            break
        if (fi - f0) % stride != 0:
            continue
        ok, fr = cap.retrieve()
        if not ok:
            break
        fc = fr[YRK_TOP_CROP:, :]
        m = float(fc[40:600, 30:578].mean())
        if m < 8.0 or m > max_bright:
            continue
        if is_white_vignette_flashback(fc):
            continue
        nd = not is_dialogue_open(fc)
        raw.append((fi, fc, nd, m))

    assert raw, f"No clean frames found for S{spec['seg']:02d} ({f0}..{f1})"
    med_m = float(np.median([x[3] for x in raw]))
    lo_mul, hi_mul = (0.90, 1.12) if is_static else (0.72, 1.35)
    clean = [
        (fi, fc, nd)
        for fi, fc, nd, m in raw
        if max(8.0, lo_mul * med_m) <= m <= min(max_bright, hi_mul * med_m)
    ]
    if len(clean) < 3:
        clean = [(fi, fc, nd) for fi, fc, nd, _ in raw]

    # Pick clean representative reference frame
    ref_frac = float(spec.get("ref_frac", 0.5))
    ref_frame = clean[int(round((len(clean) - 1) * ref_frac))][1].copy()

    if is_static:
        selected = [(it, (0, 0)) for it in clean]
        if len(selected) > 40:
            nd_s = [x for x in selected if x[0][2]]
            dl_s = [x for x in selected if not x[0][2]]
            if len(nd_s) > 25:
                nd_s = [nd_s[i] for i in np.linspace(0, len(nd_s) - 1, 25, dtype=int)]
            if len(dl_s) > 15:
                dl_s = [dl_s[i] for i in np.linspace(0, len(dl_s) - 1, 15, dtype=int)]
            selected = nd_s + dl_s
        placed = [(fc, build_valid_mask(fc, nd), 0, 0) for (_, fc, nd), _ in selected]
        canvas, _ = stitch_frames_median(placed)
        return canvas, ref_frame, {
            "used_frames": len(placed),
            "nodlg_frames": sum(1 for (_, _, nd), _ in selected if nd),
            "span": [0, 0],
        }

    # Pan-tracked segment with 2x coarse match + 1px full-resolution local refinement
    shifts = [(0, 0)]
    ref_full = clean[0][1][16:636, :]  # 620 x 608 full-res upper band
    ref_sm = cv2.resize(ref_full, (304, 310), interpolation=cv2.INTER_AREA)
    rx, ry = 0, 0
    keep_idx = [0]

    def refine_1px(cur_full: np.ndarray, dx_c: int, dy_c: int) -> tuple[int, int]:
        # Full-res template: center 360x360 inside 620x608 ref_full (y=120..480, x=110..470)
        tx0, ty0, tx1, ty1 = 110, 120, 470, 480
        tpl_f = ref_full[ty0:ty1, tx0:tx1]
        # Expected top-left of tpl_f in cur_full is (tx0 - dx_c, ty0 - dy_c)
        ex0, ey0 = tx0 - dx_c, ty0 - dy_c
        pad = 6
        sx0 = max(0, ex0 - pad)
        sy0 = max(0, ey0 - pad)
        sx1 = min(cur_full.shape[1], ex0 + (tx1 - tx0) + pad)
        sy1 = min(cur_full.shape[0], ey0 + (ty1 - ty0) + pad)
        if sx1 - sx0 >= (tx1 - tx0) and sy1 - sy0 >= (ty1 - ty0):
            rf = cv2.matchTemplate(cur_full[sy0:sy1, sx0:sx1], tpl_f, cv2.TM_CCOEFF_NORMED)
            _, _, _, lf = cv2.minMaxLoc(rf)
            return int(tx0 - (sx0 + lf[0])), 0 if horiz_only else int(ty0 - (sy0 + lf[1]))
        return dx_c, 0 if horiz_only else dy_c

    for k in range(1, len(clean)):
        cur_full = clean[k][1][16:636, :]
        sm = cv2.resize(cur_full, (304, 310), interpolation=cv2.INTER_AREA)
        tpl = ref_sm[55:255, 44:244]
        res = cv2.matchTemplate(sm, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        matched = False
        if mv >= 0.48:
            dx, dy = refine_1px(cur_full, (44 - loc[0]) * 2, (55 - loc[1]) * 2)
            matched = True
        else:
            tpl2 = ref_sm[75:235, 64:224]
            res2 = cv2.matchTemplate(sm, tpl2, cv2.TM_CCOEFF_NORMED)
            _, mv2, _, loc2 = cv2.minMaxLoc(res2)
            if mv2 >= 0.55:
                dx, dy = refine_1px(cur_full, (64 - loc2[0]) * 2, (75 - loc2[1]) * 2)
                matched = True
        if matched:
            cx, cy = rx + dx, ry + dy
            shifts.append((cx, cy))
            keep_idx.append(k)
            if abs(dx) > 40 or abs(dy) > 40:
                ref_full = cur_full
                ref_sm = sm
                rx, ry = cx, cy

    items = [(clean[k], sh) for k, sh in zip(keep_idx, shifts)]
    min_sx = min(sh[0] for _, sh in items)
    min_sy = min(sh[1] for _, sh in items)
    max_sx = max(sh[0] for _, sh in items)
    max_sy = max(sh[1] for _, sh in items)
    items = [(fr_t, (sh[0] - min_sx, sh[1] - min_sy)) for fr_t, sh in items]

    # Uniform temporal subsampling (keeps stationary frames dominant for razor-sharp median)
    # while explicitly preserving the 4 pan-extreme frames so 100% of camera span is kept.
    if len(items) <= 55:
        selected = items
    else:
        ext_indices = {
            min(range(len(items)), key=lambda i: items[i][1][0]),
            max(range(len(items)), key=lambda i: items[i][1][0]),
            min(range(len(items)), key=lambda i: items[i][1][1]),
            max(range(len(items)), key=lambda i: items[i][1][1]),
        }
        lin_indices = set(int(i) for i in np.linspace(0, len(items) - 1, 55, dtype=int))
        keep_sel = sorted(ext_indices | lin_indices)
        selected = [items[i] for i in keep_sel]

    span_x = max_sx - min_sx
    span_y = max_sy - min_sy
    placed = [
        (
            fc,
            build_valid_mask(
                fc,
                nd,
                top_trim=0 if cy == 0 else 2,
                left_trim=0 if cx == 0 else 2,
                right_trim=0 if cx == span_x else 2,
            ),
            cx,
            cy,
        )
        for (_, fc, nd), (cx, cy) in selected
    ]
    canvas, _ = stitch_frames_median(placed)
    return canvas, ref_frame, {
        "used_frames": len(placed),
        "nodlg_frames": sum(1 for (_, _, nd), _ in selected if nd),
        "span": [int(span_x), int(span_y)],
    }


def find_canvas_offset(ref_img: np.ndarray, add_img: np.ndarray) -> tuple[float, int, int]:
    """Find 1px-refined (dx, dy) offset of add_img in ref_img coordinates."""
    hr, wr = ref_img.shape[:2]
    ha, wa = add_img.shape[:2]
    sr = cv2.resize(ref_img, (wr // 2, hr // 2), interpolation=cv2.INTER_AREA)
    sa = cv2.resize(add_img, (wa // 2, ha // 2), interpolation=cv2.INTER_AREA)
    hrs, wrs = sr.shape[:2]
    has, was = sa.shape[:2]
    best = (-1.0, 0, 0)

    pw, ph = min(180, was - 16, wrs - 16), min(180, has - 16, hrs - 16)
    for fy in (0.10, 0.33, 0.56, 0.80):
        for fx in (0.15, 0.50, 0.85):
            x0 = max(4, min(was - pw - 4, int(fx * (was - pw))))
            y0 = max(4, min(has - ph - 4, int(fy * (has - ph))))
            p = sa[y0 : y0 + ph, x0 : x0 + pw]
            if (p.sum(axis=2) > 6).mean() < 0.88:
                continue
            res = cv2.matchTemplate(sr, p, cv2.TM_CCOEFF_NORMED)
            _, mv, _, loc = cv2.minMaxLoc(res)
            if mv > best[0]:
                best = (mv, (loc[0] - x0) * 2, (loc[1] - y0) * 2)

    for fy in (0.10, 0.33, 0.56, 0.80):
        for fx in (0.15, 0.50, 0.85):
            x0 = max(4, min(wrs - pw - 4, int(fx * (wrs - pw))))
            y0 = max(4, min(hrs - ph - 4, int(fy * (hrs - ph))))
            p = sr[y0 : y0 + ph, x0 : x0 + pw]
            if (p.sum(axis=2) > 6).mean() < 0.88:
                continue
            res = cv2.matchTemplate(sa, p, cv2.TM_CCOEFF_NORMED)
            _, mv, _, loc = cv2.minMaxLoc(res)
            if mv > best[0]:
                best = (mv, -(loc[0] - x0) * 2, -(loc[1] - y0) * 2)

    dx0, dy0 = best[1], best[2]
    ox0, oy0 = max(0, dx0), max(0, dy0)
    ox1, oy1 = min(wr, dx0 + wa), min(hr, dy0 + ha)
    if ox1 - ox0 > 120 and oy1 - oy0 > 120:
        margin = 16
        ax0, ay0 = ox0 - dx0 + margin, oy0 - dy0 + margin
        ax1, ay1 = ox1 - dx0 - margin, oy1 - dy0 - margin
        if ax1 - ax0 > 80 and ay1 - ay0 > 80:
            tpl = add_img[ay0:ay1, ax0:ax1]
            rx0, ry0 = max(0, ox0 + margin - 8), max(0, oy0 + margin - 8)
            rx1, ry1 = min(wr, ox1 - margin + 8), min(hr, oy1 - margin + 8)
            if rx1 - rx0 >= tpl.shape[1] and ry1 - ry0 >= tpl.shape[0]:
                res = cv2.matchTemplate(ref_img[ry0:ry1, rx0:rx1], tpl, cv2.TM_CCOEFF_NORMED)
                _, mv_f, _, loc_f = cv2.minMaxLoc(res)
                if mv_f >= best[0] - 0.05:
                    return (float(mv_f), int((rx0 + loc_f[0]) - ax0), int((ry0 + loc_f[1]) - ay0))
    return (float(best[0]), int(dx0), int(dy0))


def fuse_segment_canvases(
    seg_ids: list[int],
    canvases: dict[int, np.ndarray],
) -> np.ndarray:
    """Incrementally align and pixel-wise median-fuse multiple segment canvases."""
    if len(seg_ids) == 1:
        c = canvases[seg_ids[0]].copy()
    else:
        placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
        im0 = canvases[seg_ids[0]]
        placed.append((im0, im0.sum(axis=2) > 4, 0, 0))
        cur = im0.copy()
        cur_ox, cur_oy = 0, 0

        for sid in seg_ids[1:]:
            im = canvases[sid]
            mv, dx, dy = find_canvas_offset(cur, im)
            placed.append((im, im.sum(axis=2) > 4, cur_ox + dx, cur_oy + dy))
            cur, (cur_ox, cur_oy) = stitch_frames_median(placed)
            print(f"      fused S{sid:02d} (ncc={mv:.4f}, offset=({dx:+d},{dy:+d})) -> {cur.shape[1]}x{cur.shape[0]}")
        c = cur

    # Trim pure-black outer margins cleanly
    nz = c.sum(axis=2) > 4
    ys, xs = np.where(nz)
    if len(ys) > 0:
        c = c[int(ys.min()) : int(ys.max()) + 1, int(xs.min()) : int(xs.max()) + 1]
    return c


# ---------------------------------------------------------------------------
# 2. World-scale static actor cleanup & seamless edge extension
# ---------------------------------------------------------------------------

def _clone_rect(
    img: np.ndarray,
    dst_xyxy: tuple[int, int, int, int],
    dx: int,
    dy: int,
    feather: int = 4,
) -> None:
    """Copy clean in-room patch shifted by (dx, dy) into dst_xyxy with soft edge feathering."""
    h, w = img.shape[:2]
    x0, y0, x1, y1 = dst_xyxy
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    sx0, sy0 = x0 + dx, y0 + dy
    sx1, sy1 = x1 + dx, y1 + dy
    if sx0 < 0 or sy0 < 0 or sx1 > w or sy1 > h or x1 <= x0 or y1 <= y0:
        return
    src = img[sy0:sy1, sx0:sx1].astype(np.float32)
    dst = img[y0:y1, x0:x1].astype(np.float32)
    ph, pw = y1 - y0, x1 - x0
    if feather > 0 and ph > 2 * feather and pw > 2 * feather:
        wy = np.ones(ph, dtype=np.float32)
        wx = np.ones(pw, dtype=np.float32)
        ramp = np.linspace(0.0, 1.0, feather + 2, dtype=np.float32)[1:-1]
        wy[:feather] = ramp
        wy[-feather:] = ramp[::-1]
        wx[:feather] = ramp
        wx[-feather:] = ramp[::-1]
        alpha = np.minimum(wy[:, None], wx[None, :])[:, :, None]
        img[y0:y1, x0:x1] = np.clip(np.round(src * alpha + dst * (1.0 - alpha)), 0, 255).astype(np.uint8)
    else:
        img[y0:y1, x0:x1] = src.astype(np.uint8)


def _stamp_periodic_tile(
    img: np.ndarray,
    dst_xyxy: tuple[int, int, int, int],
    tile_origin: tuple[int, int],
    period: int = 116,
    feather: int = 4,
) -> None:
    h, w = img.shape[:2]
    tx0, ty0 = tile_origin
    if tx0 < 0 or ty0 < 0 or tx0 + period > w or ty0 + period > h:
        return
    tile = img[ty0 : ty0 + period, tx0 : tx0 + period].copy()
    x0, y0 = max(0, dst_xyxy[0]), max(0, dst_xyxy[1])
    x1, y1 = min(w, dst_xyxy[2]), min(h, dst_xyxy[3])
    if x1 <= x0 or y1 <= y0:
        return
    ys = (np.arange(y0, y1) - ty0) % period
    xs = (np.arange(x0, x1) - tx0) % period
    src = tile[np.ix_(ys, xs)].astype(np.float32)
    dst = img[y0:y1, x0:x1].astype(np.float32)
    ph, pw = y1 - y0, x1 - x0
    if feather > 0 and ph > 2 * feather and pw > 2 * feather:
        wy = np.ones(ph, dtype=np.float32)
        wx = np.ones(pw, dtype=np.float32)
        ramp = np.linspace(0.0, 1.0, feather + 2, dtype=np.float32)[1:-1]
        wy[:feather] = ramp
        wy[-feather:] = ramp[::-1]
        wx[:feather] = ramp
        wx[-feather:] = ramp[::-1]
        alpha = np.minimum(wy[:, None], wx[None, :])[:, :, None]
        img[y0:y1, x0:x1] = np.clip(np.round(src * alpha + dst * (1.0 - alpha)), 0, 255).astype(np.uint8)
    else:
        img[y0:y1, x0:x1] = src.astype(np.uint8)


def clean_submap_world(submap_id: int, world_bgr: np.ndarray) -> np.ndarray:
    """Clean static NPCs baked into median canvases using exact in-room tile clones."""
    out = world_bgr.copy()
    h, w = out.shape[:2]

    if submap_id == 0:
        # aldore_palace_throne_hall: remove standing Rain below throne & faint Diezell/Maisie in lower hall
        _clone_rect(out, (465, 355, 560, 458), dx=-95, dy=0, feather=4)
        _clone_rect(out, (425, 955, 600, 1090), dx=0, dy=-116, feather=4)

    elif submap_id == 2:
        # aldore_slum_street: faint standing/fallen figures on dark brick alley
        _clone_rect(out, (255, 200, 395, 290), dx=0, dy=-80, feather=4)
        _clone_rect(out, (275, 285, 420, 405), dx=0, dy=116, feather=4)

    elif submap_id == 3:
        # aldore_factory_ruins: static Diezell on cobblestone road
        _clone_rect(out, (295, 310, 365, 430), dx=0, dy=116, feather=4)

    elif submap_id == 4:
        # aldore_interrogation_room: 2 guards + seated Diezell behind white table + chair remnant + left floor fill
        _clone_rect(out, (200, 190, 270, 310), dx=-58, dy=0, feather=3)
        _clone_rect(out, (600, 190, 670, 310), dx=-116, dy=0, feather=3)
        _clone_rect(out, (390, 240, 470, 325), dx=-116, dy=0, feather=3)
        _clone_rect(out, (400, 415, 465, 480), dx=-116, dy=0, feather=3)
        # Fill bottom-left grey hallway tile gap seamlessly (x=0..118, y=800..h)
        if w > 240 and h > 820:
            _clone_rect(out, (0, 800, 120, h), dx=116, dy=0, feather=0)

    elif submap_id == 6:
        # prison_outer_yard: static guards/Diezell/Maisie + faint sand ghosts
        _clone_rect(out, (70, 245, 145, 395), dx=-58, dy=0, feather=3)
        _clone_rect(out, (145, 245, 225, 395), dx=-116, dy=0, feather=3)
        _clone_rect(out, (345, 255, 395, 365), dx=-116, dy=0, feather=3)
        _clone_rect(out, (405, 215, 485, 370), dx=116, dy=0, feather=3)
        _stamp_periodic_tile(out, (285, 495, 500, 655), tile_origin=(100, 700), period=116, feather=5)

    elif submap_id == 7:
        # prison_inner_courtyard: top guard + 2 center prisoners + 3 bottom prisoners
        _clone_rect(out, (280, 50, 345, 175), dx=-116, dy=0, feather=3)
        _clone_rect(out, (255, 280, 435, 388), dx=-116, dy=0, feather=3)
        _clone_rect(out, (170, 775, 245, 895), dx=-116, dy=0, feather=3)
        _clone_rect(out, (405, 775, 480, 895), dx=116, dy=0, feather=3)
        _clone_rect(out, (515, 995, 595, h), dx=-116, dy=0, feather=3)

    elif submap_id == 8:
        # prison_escape_dungeon_s (S14): static Diezell at upper-center floor
        _clone_rect(out, (250, 315, 345, 445), dx=0, dy=116, feather=4)

    elif submap_id == 25:
        # prison_escape_dungeon_boss (S16): static Diezell + top golden magitek boss
        _clone_rect(out, (275, 455, 365, 585), dx=0, dy=116, feather=4)
        _clone_rect(out, (225, 50, 370, 170), dx=0, dy=174, feather=4)

    elif submap_id == 10:
        # prison_cliff_wall: Diezell on upper cliff + faint pair on white parapet
        _clone_rect(out, (295, 230, 380, 380), dx=-116, dy=0, feather=4)
        _clone_rect(out, (295, 575, 380, 650), dx=-116, dy=0, feather=3)

    elif submap_id == 12:
        # daybreak_canyon_cliff: tiny faint figure in lower canyon
        if h > 1600:
            _clone_rect(out, (290, 1340, 370, 1460), dx=0, dy=116, feather=4)

    elif submap_id == 13:
        # ruined_campfire_shelter: static Diezell at x=265..350 below campfire (preserves campfire intact!)
        _clone_rect(out, (265, 365, 348, 500), dx=-174, dy=0, feather=4)

    elif submap_id == 16:
        # prison_camp_north_gate: static Diezell near top + 2 faint figures in center courtyard
        _clone_rect(out, (275, 160, 365, 295), dx=0, dy=116, feather=4)
        _clone_rect(out, (175, 540, 265, 680), dx=0, dy=116, feather=4)
        _clone_rect(out, (385, 470, 470, 605), dx=0, dy=116, feather=4)

    elif submap_id == 17:
        # prison_camp_south_plaza: faint guards, prisoners & Rain on uniform sandy courtyard
        _clone_rect(out, (265, 45, 685, 195), dx=0, dy=116, feather=4)
        _clone_rect(out, (455, 445, 615, 590), dx=-116, dy=0, feather=4)
        _clone_rect(out, (455, 745, 545, 885), dx=-116, dy=0, feather=4)
        _clone_rect(out, (125, 865, 215, 1010), dx=116, dy=0, feather=4)
        _clone_rect(out, (195, 960, 375, 1140), dx=174, dy=-116, feather=4)

    elif submap_id == 18:
        # prison_gatehouse_depot: 4 static prisoners
        _clone_rect(out, (215, 450, 295, 580), dx=-116, dy=0, feather=3)
        _clone_rect(out, (465, 405, 545, 540), dx=58, dy=0, feather=3)
        _clone_rect(out, (180, 645, 265, 780), dx=-116, dy=0, feather=3)
        _clone_rect(out, (15, 875, 100, 1020), dx=116, dy=0, feather=3)

    elif submap_id == 19:
        # canyon_camp_west_path: standing prisoner + faint mid-path figure
        _clone_rect(out, (155, 380, 240, 485), dx=58, dy=0, feather=3)
        _clone_rect(out, (275, 270, 350, 390), dx=58, dy=58, feather=3)

    elif submap_id == 20:
        # canyon_camp_east_wall: 4 static prisoners (tight silhouettes preserving crates & fence posts)
        _clone_rect(out, (118, 355, 168, 445), dx=-58, dy=0, feather=3)
        _clone_rect(out, (206, 405, 258, 495), dx=-116, dy=0, feather=3)
        _clone_rect(out, (425, 345, 474, 445), dx=-58, dy=0, feather=3)

    elif submap_id == 23:
        # canyon_camp_north_pass: 2 standing guards on vertical sandy pass
        _clone_rect(out, (225, 380, 415, 515), dx=0, dy=-116, feather=4)

    return out


# ---------------------------------------------------------------------------
# 3. Main pipeline: stitch -> clean -> compile CPK -> verify -> proof + JSON
# ---------------------------------------------------------------------------

def main() -> None:
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    yrk_path = ROOT / idx["videos"]["jp_full_yrKZLKCSN0Q.mp4"]["file"]
    cap = cv2.VideoCapture(str(yrk_path))
    assert cap.isOpened(), f"Failed to open YRK video: {yrk_path}"

    seg_by_id = {s["seg"]: s for s in YRK_SEGMENTS}

    print("[1/4] Stitching all 41 YRK segments (608x1044 after 36px iOS bar crop)...")
    seg_canvases: dict[int, np.ndarray] = {}
    ref_frames: dict[int, np.ndarray] = {}
    seg_stitch_info: dict[int, dict[str, Any]] = {}
    for spec in YRK_SEGMENTS:
        si = spec["seg"]
        c, ref_fr, info = stitch_single_segment(cap, spec)
        seg_canvases[si] = c
        ref_frames[si] = ref_fr
        seg_stitch_info[si] = info
        print(
            f"  S{si:02d} ({spec['scene']}p{spec['part']}): "
            f"{c.shape[1]:4d}x{c.shape[0]:4d} (used={info['used_frames']:2d}, nodlg={info['nodlg_frames']:2d}, span={info['span'][0]}x{info['span'][1]})"
        )
    cap.release()

    print(f"[2/4] Fusing {len(SUBMAP_SPECS)} custom submaps, upscaling 1:1 (640px viewport width), cleaning static NPCs, packing tiles...")
    packer = mbc.TileAtlasPacker(prefix="mc878", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232px black border on all 4 sides
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for sp in SUBMAP_SPECS:
        mid = sp["id"]
        slug = sp["slug"]
        sids = sp["segs"]
        print(f"  sm{mid:02d} {slug:26s} <- {['S%02d' % s for s in sids]}")
        c_yrk = fuse_segment_canvases(sids, seg_canvases)

        ww = int(round(c_yrk.shape[1] * WORLD_SCALE))
        wh = int(round(c_yrk.shape[0] * WORLD_SCALE))
        world_bgr = cv2.resize(c_yrk, (ww, wh), interpolation=cv2.INTER_LANCZOS4)
        world_bgr = clean_submap_world(mid, world_bgr)

        full_w = ww + 2 * pad_px
        full_h = wh + 2 * pad_px
        canvas_rgba = np.zeros((full_h, full_w, 4), dtype=np.uint8)
        canvas_rgba[:, :, 3] = 255
        canvas_rgba[pad_px : pad_px + wh, pad_px : pad_px + ww, :3] = cv2.cvtColor(world_bgr, cv2.COLOR_BGR2RGB)

        tw, th, base_cells = packer.add_canvas(canvas_rgba)
        cells = tw * th
        submaps_doc.append({
            "map_id": mid,
            "name_id": 120002 + 2 * mid,
            "w": tw,
            "h": th,
            "mtype": 0,
            "layers": [None, None, None, None],
            "base_layer": base_cells,
            "hit_grid": bytes(cells),
            "attr_grid": bytes(cells),
            "attr1": [],
            "attr2": [],
            "objs": [],
            "ev_cnt": 0,
            "ev_raw": b"",
        })

        scene_list = sorted({seg_by_id[s]["scene"] for s in sids})
        submaps_meta.append({
            "submap_id": mid,
            "slug": slug,
            "scenes": scene_list,
            "segments": [f"S{s:02d}" for s in sids],
            "tiles_w": tw,
            "tiles_h": th,
            "world_w": tw * TILE_PX,
            "world_h": th * TILE_PX,
            "content_origin_world": [pad_px, pad_px],
            "content_size_world": [ww, wh],
            "yrk_canvas_size": [int(c_yrk.shape[1]), int(c_yrk.shape[0])],
            "note": sp["note"],
        })
        print(f"    -> yrk={c_yrk.shape[1]}x{c_yrk.shape[0]} world={ww}x{wh} tiles={tw:2d}x{th:2d} ({tw*TILE_PX}x{th*TILE_PX})")

    chips, chip_pngs = packer.export_sheets()
    total_tiles = sum(packer._sheet_counts)
    total_entries = 3 + len(chip_pngs)
    print(f"  Packed {total_tiles} unique non-black 58x58 tiles into {len(chips)} mapchip sheets (total CPK entries={total_entries})")

    print("[3/4] Compiling map.bin & packing 29878100.cpk (atomic write + Sorted=1 + TOC/ITOC bijection)...")
    first_w = int(submaps_doc[0]["w"])
    first_h = int(submaps_doc[0]["h"])
    map_bin = mbc.compile_map_bin({
        "version": mbc.DEFAULT_VERSION,
        "start_map": 0,
        "start_x": min(BORDER_TILES + 2, max(0, first_w - 1)),
        "start_y": min(BORDER_TILES + 2, max(0, first_h - 1)),
        "start_dir": 0,
        "unk_h": 0,
        "chips": chips,
        "bgms": mbc.DEFAULT_BGMS,
        "submaps": submaps_doc,
    })

    reparsed = mbc.parse_map_bin(map_bin)
    assert mbc.compile_map_bin(reparsed) == map_bin, "Compiled map.bin failed self-roundtrip!"

    map_text_lines = "".join(
        f"{120002 + 2 * m['submap_id']},새벽 어둠을 달려라 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    assert "\r\n" in map_text_lines and "\n" not in map_text_lines.replace("\r\n", ""), "map_text must be CRLF"
    for ln in map_text_lines.split("\r\n")[:-1]:
        assert re.match(r"^\d+,", ln), f"Bad map_text line: {ln!r}"

    tpl_cpk = (ebc.DEFAULT_JP_PACK / "112010300.cpk") if total_entries == 11 else mbc._find_map_template_cpk(total_entries, ebc.DEFAULT_JP_PACK)
    print(f"  Using genuine JP map template: {tpl_cpk.name} ({total_entries} entries)")

    tmp_cpk = OUT_CPK.with_suffix(".cpk.tmp")
    mbc.pack_map_cpk(
        tmp_cpk,
        map_bin=map_bin,
        chip_pngs=chip_pngs,
        map_text=map_text_lines.encode("utf-8"),
        map_teller=mbc.DEFAULT_MAP_TELLER,
        template_cpk=tpl_cpk,
    )
    os.replace(tmp_cpk, OUT_CPK)

    # Explicit TOC/ITOC bijection + Sorted=1 verification
    raw_cpk = OUT_CPK.read_bytes()
    hdr, _, _ = ebc._cpk_inplace._table(raw_cpk, 0)
    toc, _, _ = ebc._cpk_inplace._table(raw_cpk, hdr.value(0, "TocOffset"))
    itoc, _, _ = ebc._cpk_inplace._table(raw_cpk, hdr.value(0, "ItocOffset"))
    toc_ids = [toc.value(r, "ID") for r in range(toc.row_count)]
    if itoc.find_column("ID") >= 0 and itoc.find_column("TocIndex") >= 0:
        itoc_pairs = [(itoc.value(r, "ID"), itoc.value(r, "TocIndex")) for r in range(itoc.row_count)]
        bijection_ok = (
            len(itoc_pairs) == toc.row_count
            and all(0 <= ti < toc.row_count and toc_ids[ti] == fid for fid, ti in itoc_pairs)
            and len({ti for _, ti in itoc_pairs}) == toc.row_count
            and len({fid for fid, _ in itoc_pairs}) == toc.row_count
        )
    else:
        itoc_ids: list[int] = []
        for col in ("DataL", "DataH"):
            if itoc.find_column(col) >= 0:
                sub_blob = itoc.value(0, col)
                if sub_blob:
                    sub_tbl = ebc._cpk_inplace.UtfTable.parse(sub_blob)
                    for rr in range(sub_tbl.row_count):
                        itoc_ids.append(sub_tbl.value(rr, "ID"))
        bijection_ok = (len(toc_ids) == len(itoc_ids)) and (set(toc_ids) == set(itoc_ids))
    sorted_ok = ebc.verify_cpk_toc_sorted(OUT_CPK)
    cpk_size = OUT_CPK.stat().st_size
    print(f"  Wrote {OUT_CPK} ({cpk_size:,} bytes) | entries={total_entries} | Sorted=1:{sorted_ok} | TOC/ITOC bijection:{bijection_ok}")
    assert sorted_ok and bijection_ok, f"CPK check failed: sorted={sorted_ok}, bijection={bijection_ok}"

    print(f"[4/4] Verifying all {len(SUBMAP_SPECS)} submaps & all {len(YRK_SEGMENTS)} segments via render_submap_reference + rendering proof PNG...")
    proof_tiles: list[np.ndarray] = []
    scene_to_submaps: dict[str, list[dict[str, Any]]] = {}

    for sp in SUBMAP_SPECS:
        mid = sp["id"]
        slug = sp["slug"]
        sids = sp["segs"]
        rendered_bgr, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        rw = int(round(rendered_bgr.shape[1] * SCALE_V))
        rh = int(round(rendered_bgr.shape[0] * SCALE_V))
        ren_v = cv2.resize(rendered_bgr, (rw, rh), interpolation=cv2.INTER_AREA)

        seg_scores: dict[str, dict[str, Any]] = {}
        best_crop_for_proof: tuple[np.ndarray, np.ndarray, int] | None = None
        for si in sids:
            fr_s = ref_frames[si]
            # Upper background band excluding pause button (x=12..516, y=16..636)
            bx0, by0, bx1, by1 = 12, 16, 516, 636
            tpl_s = fr_s[by0:by1, bx0:bx1]
            res_s = cv2.matchTemplate(ren_v, tpl_s, cv2.TM_CCOEFF_NORMED)
            _, mv_s, _, loc_s = cv2.minMaxLoc(res_s)
            rx0_s = loc_s[0] - bx0
            ry0_s = loc_s[1] - by0

            crop_s = np.zeros_like(fr_s)
            sx0, sy0 = max(0, rx0_s), max(0, ry0_s)
            dx0, dy0 = max(0, -rx0_s), max(0, -ry0_s)
            cw_u = min(rw - sx0, YRK_W - dx0)
            ch_u = min(rh - sy0, YRK_H - dy0)
            if cw_u > 0 and ch_u > 0:
                crop_s[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

            a_band = fr_s[by0:by1, bx0:bx1].astype(np.float32)
            b_band = crop_s[by0:by1, bx0:bx1].astype(np.float32)
            diff = np.abs(a_band - b_band).mean(axis=2)
            thr = float(np.percentile(diff, 80.0))
            bg_mask = diff <= thr
            va = a_band[bg_mask]
            vb = b_band[bg_mask]
            va_c = va - va.mean()
            vb_c = vb - vb.mean()
            ncc_bg_s = float((va_c * vb_c).sum() / (np.linalg.norm(va_c) * np.linalg.norm(vb_c) + 1e-9))

            sc_id = seg_by_id[si]["scene"]
            cam_w = [round(rx0_s / SCALE_V, 1), round(ry0_s / SCALE_V, 1)]
            seg_scores[f"S{si:02d}"] = {
                "scene_id": sc_id,
                "part": seg_by_id[si]["part"],
                "yrk_frames": list(seg_by_id[si]["frames"]),
                "full_ncc": round(float(mv_s), 4),
                "bg_ncc": round(ncc_bg_s, 4),
                "cam_world": cam_w,
            }
            scene_to_submaps.setdefault(sc_id, []).append({
                "part": seg_by_id[si]["part"],
                "segment": f"S{si:02d}",
                "yrk_frames": list(seg_by_id[si]["frames"]),
                "map_id": 298781,
                "cpk": "29878100.cpk",
                "submap_id": mid,
                "submap_slug": slug,
                "cam_world": cam_w,
                "bg_ncc": round(ncc_bg_s, 4),
            })
            if best_crop_for_proof is None:
                best_crop_for_proof = (fr_s, crop_s, si)

        min_bg = min(v["bg_ncc"] for v in seg_scores.values())
        avg_bg = round(sum(v["bg_ncc"] for v in seg_scores.values()) / len(seg_scores), 4)
        submaps_meta[mid]["verify_min_bg_ncc"] = min_bg
        submaps_meta[mid]["verify_avg_bg_ncc"] = avg_bg
        submaps_meta[mid]["segment_verify"] = seg_scores
        print(
            f"  sm{mid:02d} ({slug:26s}): min_bg_ncc={min_bg:.4f}  avg_bg_ncc={avg_bg:.4f}  "
            f"segs={ {k: v['bg_ncc'] for k, v in seg_scores.items()} }"
        )

        # Build compact proof tile (2-column layout -> 12 rows x 2 cols = 24 submaps)
        assert best_crop_for_proof is not None
        fr_p, crop_ren, prim_si = best_crop_for_proof
        th_p = 260
        tw_p = 152
        orig_s = cv2.resize(fr_p, (tw_p, th_p), interpolation=cv2.INTER_AREA)
        ren_s = cv2.resize(crop_ren, (tw_p, th_p), interpolation=cv2.INTER_AREA)

        pad_v = int(round(pad_px * SCALE_V))
        ov_src = ren_v[pad_v : rh - pad_v, pad_v : rw - pad_v]
        ov_panel_w = 340
        scale_ov = min((th_p - 24) / max(1, ov_src.shape[0]), (ov_panel_w - 4) / max(1, ov_src.shape[1]))
        ov_w = max(40, int(round(ov_src.shape[1] * scale_ov)))
        ov_h = max(40, int(round(ov_src.shape[0] * scale_ov)))
        ov_s = cv2.resize(ov_src, (ov_w, ov_h), interpolation=cv2.INTER_AREA)
        ov_pad = np.zeros((th_p, ov_panel_w, 3), dtype=np.uint8)
        y_off = 24 + (th_p - 24 - ov_h) // 2
        x_off = (ov_panel_w - ov_w) // 2
        ov_pad[y_off : y_off + ov_h, x_off : x_off + ov_w] = ov_s

        tile = np.hstack([orig_s, ren_s, ov_pad])
        tile[:22, :] = (tile[:22, :].astype(np.uint16) // 3).astype(np.uint8)
        cv2.putText(tile, f"sm{mid:02d} {slug[:14]} S{prim_si:02d}", (4, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            tile,
            f"bgNCC={seg_scores[f'S{prim_si:02d}']['bg_ncc']:.4f}",
            (tw_p + 4, 15),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.36,
            (80, 255, 80) if min_bg >= 0.985 else (0, 165, 255),
            1,
            cv2.LINE_AA,
        )
        cv2.putText(
            tile,
            f"{rmeta['tiles_w']}x{rmeta['tiles_h']} ({rmeta['world_w']}x{rmeta['world_h']}) minBG={min_bg:.4f}",
            (2 * tw_p + 4, 15),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.38,
            (255, 220, 100),
            1,
            cv2.LINE_AA,
        )
        # Subtle 1px divider border around tile
        cv2.rectangle(tile, (0, 0), (tile.shape[1] - 1, tile.shape[0] - 1), (50, 50, 50), 1)
        proof_tiles.append(tile)

    # Assemble 2-column grid (12 rows x 2 cols = 24 tiles, ~1288 x 3120 px)
    rows_img = []
    for i in range(0, len(proof_tiles), 2):
        left = proof_tiles[i]
        right = proof_tiles[i + 1] if i + 1 < len(proof_tiles) else np.zeros_like(left)
        rows_img.append(np.hstack([left, right]))
    proof_img = np.vstack(rows_img)
    ok_enc, enc_buf = cv2.imencode(".png", proof_img)
    assert ok_enc, "Failed to encode proof PNG"
    tmp_proof = OUT_PROOF.with_suffix(".png.tmp")
    tmp_proof.write_bytes(enc_buf.tobytes())
    os.replace(tmp_proof, OUT_PROOF)
    print(f"Saved proof: {OUT_PROOF} ({proof_img.shape[1]}x{proof_img.shape[0]})")

    # Sort scene_to_submaps entries by part number
    for sc_id in scene_to_submaps:
        scene_to_submaps[sc_id].sort(key=lambda x: x["part"])

    # Note flashback cross-references on S18 (sm12) and S38 (sm15)
    flashback_refs = [
        {"scene_id": "398780303", "segment": "S18", "flashback_submap_id": 12, "flashback_slug": "daybreak_canyon_cliff", "yrk_frames": [31370, 32010], "note": "Brief daylight canyon cliff flashback inside misty ravine."},
        {"scene_id": "398780801", "segment": "S38", "flashback_submap_id": 15, "flashback_slug": "aldore_back_alley", "yrk_frames": [63175, 64150], "note": "White-vignette back-alley flashback before prison courtyard confrontation."},
    ]

    overall_min_bg = min(m["verify_min_bg_ncc"] for m in submaps_meta)
    overall_avg_bg = round(sum(m["verify_avg_bg_ncc"] for m in submaps_meta) / len(submaps_meta), 4)

    match_doc = {
        "schema_version": "1.0",
        "area_id": 878,
        "rerun_area_id": None,
        "area_title": idx["area_title"],
        "scale_world_to_video_jp_yrk": SCALE_V,
        "scale_world_to_video_jp_gjc": 0.6625,
        "tile_px": TILE_PX,
        "sheet_px": mbc.SHEET_PX,
        "primary_video_source": "build/out/story_reconstruct/878/videos/jp_full_yrKZLKCSN0Q.mp4",
        "secondary_video_source": "build/out/story_reconstruct/878/videos/jp_full_GJcRGTKrptE.mp4",
        "custom_map_cpk": {
            "map_id": 298781,
            "cpk_name": "29878100.cpk",
            "cpk_path": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
            "proof_image": str(OUT_PROOF.relative_to(ROOT)).replace("\\", "/"),
            "size_bytes": cpk_size,
            "template_cpk": tpl_cpk.name,
            "total_entries": total_entries,
            "sheet_count": len(chips),
            "unique_nonblack_tiles": total_tiles,
            "sheets": [fn for _, fn in chips],
            "toc_sorted": sorted_ok,
            "toc_itoc_bijection": bijection_ok,
            "overall_min_bg_ncc": overall_min_bg,
            "overall_avg_bg_ncc": overall_avg_bg,
        },
        "summary": {
            "total_scenes": len(idx["scenes"]),
            "total_fade_segments": len(YRK_SEGMENTS),
            "f_mission_mst_declared_map_ids": ["298781"],
            "custom_submaps_in_29878100_cpk": len(submaps_meta),
            "surviving_cast_sprite_groups": len(idx.get("surviving_cast_sprites", {})),
        },
        "surviving_map_cpks": [],
        "custom_29878100_submap_plan": submaps_meta,
        "scene_map_assignments": {
            s["scene_id"]: {
                "stage": s["stage"],
                "mission_id": s["mission_id"],
                "title_ko": s["title_ko"],
                "title_jp": s["title_jp"],
                "declared_map_id": s["declared_map_id"],
                "segments": scene_to_submaps.get(s["scene_id"], []),
            }
            for s in idx["scenes"]
        },
        "flashback_cross_references": flashback_refs,
        "cast_sprites": idx.get("surviving_cast_sprites", {}),
    }

    tmp_json = OUT_MATCH_JSON.with_suffix(".json.tmp")
    tmp_json.write_text(json.dumps(match_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_json, OUT_MATCH_JSON)
    print(f"Saved match JSON: {OUT_MATCH_JSON}")
    print(f"DONE | {len(SUBMAP_SPECS)} submaps | sheets={len(chips)} | overall_min_bg_ncc={overall_min_bg:.4f} | overall_avg_bg_ncc={overall_avg_bg:.4f}")


if __name__ == "__main__":
    main()
