#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29820100.cpk (22 submaps) for Area 806.

Area 806: 不思議の森の獅子 / Lion of the Mysterious Woods / 신비한 숲의 사자
(Elephim & Leopold Story Event, 20 scenes 398060101..398060804).

CRITICAL ID ANOMALY:
  F_MISSION_MST points ALL 20 missions of Area 806 to custom map_id=298201 (29820100.cpk),
  NOT 29806100.cpk, while scene IDs use normal prefix 39806xxxx.

Reconstructs 22 unified, sprite-free, UI-free, notch-free panoramic submaps from:
  - 18 native JP HD scenes in jp_V7hTxfFaFS4.mp4 (886x1920 -> 886x1526 after stripping
    top 222px iOS notch/status bar & bottom 172px bezel; world scale 640/886 = 0.72234763)
  - 2 EN-fallback scenes (398060202, 398060502) in en_wICf9BVZyr8.mp4 (1280x720 -> 420x720;
    bridging continuous vertical pans between native JP HD scenes with JP-priority compositing):
      sm00 mansion_study_room           : 398060101p0 + 398060804p6
      sm01 academy_courtyard_street     : 398060101p1a
      sm02 mountain_stair_trail         : 398060101p1b
      sm03 canyon_suspension_bridge     : 398060101p1c
      sm04 forest_entry_trail           : 398060101p1d
      sm05 dark_purple_stream_woods     : 398060101p2
      sm06 dark_purple_clearing         : 398060102 + 398060302
      sm07 spirit_spring_woods          : 398060201 + 398060202(EN bridge) + 398060203
      sm08 fairy_queen_sanctuary        : 398060301
      sm09 mediena_forest_clearing      : 398060401 (diagonal pan)
      sm10 village_edge_road            : 398060402 (horizontal pan; + 398060701p1 flashback)
      sm11 lost_woods_west              : 398060501 (vertical pan) + 398060503p0b
      sm12 lost_woods_chase             : 398060502(EN bridge) + 398060503p0a
      sm13 lost_woods_north_clearing    : 398060503p1 + 398060601
      sm14 forelsket_cottage_exterior   : 398060602p0 + 398060701p0 + 398060701p1
      sm15 forelsket_cottage_dining     : 398060602p1
      sm16 forelsket_cottage_kitchen    : 398060701p2
      sm17 autumn_woods_clearing        : 398060702 + 398060801 (clean pre-portal; serves 702..803)
      sm18 restored_green_woods_a       : 398060804p0a (pre-crater)
      sm19 royal_palace_courtyard       : 398060804p3 + 398060804p4
      sm20 royal_town_street            : 398060804p2 + 398060804p5 (horizontal pan)
      sm21 restored_green_woods_b       : 398060804p0b (post-flash)

Outputs:
  - build/out/story_reconstruct/806/29820100.cpk (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/806/29820100_proof.png (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/806/map_and_sprite_match.json (atomic .tmp -> os.replace)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_29820100_cpk.py
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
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

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "806"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
CATALOG_JSON = ROOT / "build" / "out" / "story_reconstruct" / "master_17_episodes_catalog.json"
OUT_CPK = OUT_DIR / "29820100.cpk"
OUT_PROOF = OUT_DIR / "29820100_proof.png"
OUT_MATCH_JSON = OUT_DIR / "map_and_sprite_match.json"

# Native vertical HD JP video (886x1920): crop y=[222, 1748] -> 886x1526
JP_Y0 = 222
JP_Y1 = 1748
JP_W = 886
JP_H = JP_Y1 - JP_Y0  # 1526
JP_DLG_TOP = 962       # raw dialogue border 1204 -> cropped 982 (20px shadow margin)

# EN fallback video (1280x720): crop x=[431, 851] -> 420x720
EN_X0 = 431
EN_X1 = 851
EN_W = EN_X1 - EN_X0   # 420
EN_H = 720
EN_DLG_TOP = 434       # raw dialogue border 442 (8px shadow margin)

WORLD_VIEW_W = 640.0
WORLD_SCALE_JP = WORLD_VIEW_W / JP_W   # 640 / 886 = 0.7223476298
SCALE_V_JP = JP_W / WORLD_VIEW_W       # 1.384375
SCALE_V_EN = EN_W / WORLD_VIEW_W       # 0.65625
EN_TO_JP_SCALE = JP_W / EN_W           # 2.1095238095

TILE_PX = mbc.TILE_PX                  # 58
BORDER_TILES = 4                       # 4 * 58 = 232 world px black padding

_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")


# ---------------------------------------------------------------------------
# 1. Segment definitions across all 20 scenes
# ---------------------------------------------------------------------------

# (seg_key, scene_id, part_label, f0, f1, stride, dark_ok, mode, dense_pan_win, ref_frame)
JP_SEG_SPECS: list[dict[str, Any]] = [
    {"key": "101p0",  "scene": "398060101", "part": "0",  "f0": 1250,   "f1": 5010,   "stride": 12, "dark_ok": False, "pan": False, "ref": 2500},
    {"key": "101p1a", "scene": "398060101", "part": "1a", "f0": 5085,   "f1": 6560,   "stride": 5,  "dark_ok": False, "pan": False, "ref": 5200, "force_nd_until": 5285, "narr": True},
    {"key": "101p1b", "scene": "398060101", "part": "1b", "f0": 6625,   "f1": 7260,   "stride": 4,  "dark_ok": False, "pan": False, "ref": 6700, "narr": True},
    {"key": "101p1c", "scene": "398060101", "part": "1c", "f0": 7330,   "f1": 7855,   "stride": 4,  "dark_ok": False, "pan": False, "ref": 7450, "narr": True},
    {"key": "101p1d", "scene": "398060101", "part": "1d", "f0": 7925,   "f1": 8440,   "stride": 4,  "dark_ok": False, "pan": False, "ref": 8050, "narr": True},
    {"key": "101p2",  "scene": "398060101", "part": "2",  "f0": 8520,   "f1": 9620,   "stride": 6,  "dark_ok": True,  "pan": False, "ref": 8650, "narr": True},
    {"key": "102",    "scene": "398060102", "part": "0",  "f0": 11200,  "f1": 19030,  "stride": 12, "dark_ok": True,  "pan": False, "ref": 12000, "narr": True},
    {"key": "201",    "scene": "398060201", "part": "0",  "f0": 19220,  "f1": 26400,  "stride": 8,  "dark_ok": False, "pan": False, "ref": 25000, "narr": True},
    {"key": "203",    "scene": "398060203", "part": "0",  "f0": 30360,  "f1": 37000,  "stride": 10, "dark_ok": False, "pan": False, "ref": 32500, "narr": True},
    {"key": "301",    "scene": "398060301", "part": "0",  "f0": 37330,  "f1": 43700,  "stride": 10, "dark_ok": False, "pan": False, "ref": 40500, "narr": True},
    {"key": "302",    "scene": "398060302", "part": "0",  "f0": 46180,  "f1": 63020,  "stride": 14, "dark_ok": True,  "pan": False, "ref": 52000, "narr": True},
    {"key": "401",    "scene": "398060401", "part": "0",  "f0": 63220,  "f1": 71840,  "stride": 14, "dark_ok": False, "pan": True,  "dense": (65600, 66200, 2), "ref": 64200, "narr": True},
    {"key": "402",    "scene": "398060402", "part": "0",  "f0": 76560,  "f1": 84440,  "stride": 10, "dark_ok": False, "pan": True,  "dense": (83100, 84440, 4), "ref": 78000, "narr": True},
    {"key": "501",    "scene": "398060501", "part": "0",  "f0": 84580,  "f1": 92350,  "stride": 10, "dark_ok": False, "pan": True,  "dense": (85600, 86800, 3), "ref": 89000, "narr": True},
    {"key": "503p0a", "scene": "398060503", "part": "0a", "f0": 96935,  "f1": 97435,  "stride": 4,  "dark_ok": False, "pan": False, "ref": 96955, "narr": True},
    {"key": "503p0b", "scene": "398060503", "part": "0b", "f0": 97505,  "f1": 98155,  "stride": 4,  "dark_ok": False, "pan": False, "ref": 97550, "narr": True},
    {"key": "503p1",  "scene": "398060503", "part": "1",  "f0": 98230,  "f1": 105140, "stride": 8,  "dark_ok": False, "pan": False, "ref": 101000, "narr": True},
    {"key": "601",    "scene": "398060601", "part": "0",  "f0": 105330, "f1": 108140, "stride": 6,  "dark_ok": False, "pan": False, "ref": 106500, "narr": True},
    {"key": "602p0",  "scene": "398060602", "part": "0",  "f0": 110330, "f1": 111890, "stride": 2,  "dark_ok": False, "pan": False, "ref": 111000},
    {"key": "602p1",  "scene": "398060602", "part": "1",  "f0": 112000, "f1": 120300, "stride": 4,  "dark_ok": False, "pan": False, "ref": 115500},
    {"key": "701p0",  "scene": "398060701", "part": "0",  "f0": 120420, "f1": 122280, "stride": 2,  "dark_ok": False, "pan": False, "ref": 121200},
    {"key": "701p1",  "scene": "398060701", "part": "1",  "f0": 123340, "f1": 123900, "stride": 2,  "dark_ok": False, "pan": False, "ref": 123600},
    {"key": "701p2",  "scene": "398060701", "part": "2",  "f0": 123980, "f1": 124620, "stride": 2,  "dark_ok": False, "pan": False, "ref": 124300},
    {"key": "702",    "scene": "398060702", "part": "0",  "f0": 128880, "f1": 135950, "stride": 10, "dark_ok": False, "pan": False, "ref": 133000, "narr": True},
    {"key": "801",    "scene": "398060801", "part": "0",  "f0": 136080, "f1": 140300, "stride": 10, "dark_ok": False, "pan": False, "ref": 138000, "narr": True},
    {"key": "802",    "scene": "398060802", "part": "0",  "f0": 142150, "f1": 146180, "stride": 4,  "dark_ok": False, "pan": False, "ref": 143000},
    {"key": "803",    "scene": "398060803", "part": "0",  "f0": 147380, "f1": 151830, "stride": 4,  "dark_ok": False, "pan": False, "ref": 149500},
    {"key": "804p0a", "scene": "398060804", "part": "0a", "f0": 153040, "f1": 155050, "stride": 6,  "dark_ok": False, "pan": False, "ref": 154000, "narr": True},
    {"key": "804p0b", "scene": "398060804", "part": "0b", "f0": 155650, "f1": 160350, "stride": 4,  "dark_ok": False, "pan": False, "ref": 158000},
    {"key": "804p2",  "scene": "398060804", "part": "2",  "f0": 162340, "f1": 162870, "stride": 4,  "dark_ok": False, "pan": False, "ref": 162700, "narr": True},
    {"key": "804p3",  "scene": "398060804", "part": "3",  "f0": 162950, "f1": 164180, "stride": 8,  "dark_ok": False, "pan": False, "ref": 163500},
    {"key": "804p4",  "scene": "398060804", "part": "4",  "f0": 164300, "f1": 164590, "stride": 5,  "dark_ok": False, "pan": False, "ref": 164450},
    {"key": "804p5",  "scene": "398060804", "part": "5",  "f0": 164670, "f1": 170110, "stride": 10, "dark_ok": False, "pan": True,  "lock_y": True, "roof_anchor": True, "skip": (166450, 167150), "dense": (166200, 167600, 3), "ref": 167500, "narr": True},
    {"key": "804p6",  "scene": "398060804", "part": "6",  "f0": 170200, "f1": 173750, "stride": 10, "dark_ok": False, "pan": False, "ref": 171500},
]

EN_SEG_SPECS: list[dict[str, Any]] = [
    {"key": "202_en", "scene": "398060202", "part": "0", "f0": 18012, "f1": 21102, "stride": 2, "ref": 18350},
    {"key": "502_en", "scene": "398060502", "part": "0", "f0": 61164, "f1": 64392, "stride": 2, "ref": 61500},
]

SUBMAP_SPECS: list[dict[str, Any]] = [
    {"id": 0,  "slug": "mansion_study_room",         "segs": ["101p0", "804p6"],                      "note": "Red-carpeted study room & lower wooden hallway."},
    {"id": 1,  "slug": "academy_courtyard_street",   "segs": ["101p1a"],                              "note": "Courtyard hedge planters, stone terrace & brick street."},
    {"id": 2,  "slug": "mountain_stair_trail",       "segs": ["101p1b"],                              "note": "Misty mountain cliff with wooden stairs & waterfall."},
    {"id": 3,  "slug": "canyon_suspension_bridge",   "segs": ["101p1c"],                              "note": "Deep canyon chasm spanned by long wooden suspension bridge."},
    {"id": 4,  "slug": "forest_entry_trail",         "segs": ["101p1d"],                              "note": "Sunlit dirt forest entrance flanked by rocky mounds & wooden stakes."},
    {"id": 5,  "slug": "dark_purple_stream_woods",   "segs": ["101p2"],                               "note": "Dark violet woods with glowing blue forest stream."},
    {"id": 6,  "slug": "dark_purple_clearing",       "segs": ["102", "302"],                          "note": "Dark violet clearing with glowing magic circle (Mediena's woods)."},
    {"id": 7,  "slug": "spirit_spring_woods",        "segs": ["201", "202_en", "203"],                "note": "Unified forest clearing -> dark woods bridge -> Spirit Spring."},
    {"id": 8,  "slug": "fairy_queen_sanctuary",      "segs": ["301"],                                 "note": "Sunlit flower-ring sanctuary with mossy arch & butterflies."},
    {"id": 9,  "slug": "mediena_forest_clearing",    "segs": ["401"],                                 "note": "Forest crossroad panning diagonally into sunlit pink-flower clearing."},
    {"id": 10, "slug": "village_edge_road",          "segs": ["402"],                                 "note": "Brick village outskirts road & forest exit (also 701p1 flashback)."},
    {"id": 11, "slug": "lost_woods_west",            "segs": ["501", "503p0b"],                       "note": "Dense green forest clearing & northern tree-stump path."},
    {"id": 12, "slug": "lost_woods_chase",           "segs": ["503p0a", "502_en"],                    "note": "Winding forest chase trail (EN pan bridged with native JP HD end)."},
    {"id": 13, "slug": "lost_woods_north_clearing",  "segs": ["503p1", "601"],                        "note": "Rock-walled forest clearing where Leopold departs."},
    {"id": 14, "slug": "forelsket_cottage_exterior", "segs": ["602p0", "701p0", "701p1"],             "note": "Forelsket's brick cottage, garden & pond."},
    {"id": 15, "slug": "forelsket_cottage_dining",   "segs": ["602p1"],                               "note": "Cottage interior dining room with red rug & feast table."},
    {"id": 16, "slug": "forelsket_cottage_kitchen",  "segs": ["701p2"],                               "note": "Cottage interior alchemy kitchen with cauldron & study floor."},
    {"id": 17, "slug": "autumn_woods_clearing",      "segs": ["702", "801"], "eval_extra": ["802", "803"], "note": "Golden autumn forest clearing (clean pre-portal background; covers 702..803)."},
    {"id": 18, "slug": "restored_green_woods_a",     "segs": ["804p0a"],                              "note": "Restored lush green woods clearing (pre-flash)."},
    {"id": 19, "slug": "royal_palace_courtyard",     "segs": ["804p3", "804p4"],                      "note": "Grand royal palace courtyard with hedges, arches & streetlamps."},
    {"id": 20, "slug": "royal_town_street",          "segs": ["804p2", "804p5"],                      "note": "Wide brick shop street (horizontal pan across town square)."},
    {"id": 21, "slug": "restored_green_woods_b",     "segs": ["804p0b"],                              "note": "Restored lush green woods clearing (post-flash)."},
]


# ---------------------------------------------------------------------------
# 2. UI / Narrator detection, pan tracking & median stitching
# ---------------------------------------------------------------------------

def is_blue_dialogue_jp(cr: np.ndarray) -> bool:
    box = cr[1250:1450, 80:806]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    hstd = float((box.astype(np.float32) - box.mean(axis=1, keepdims=True)).std())
    return bool(r < 18.0 and (b - r) > 22.0 and hstd < 12.0)


def is_narrator_jp(cr: np.ndarray) -> bool:
    # White narrator text inside y=1010..1330 on darkened bar
    has_white = int((cr[1010:1330, 80:806].min(axis=2) > 205).sum()) > 220
    if has_white:
        return True
    # Require BOTH top dark drop at y=982 AND bottom bright rise at y=1345 (eliminates dark roofs/ponds)
    above = cr[964:976, 100:786].mean(axis=(0, 2))
    below = cr[988:1000, 100:786].mean(axis=(0, 2))
    top_drop = float(((above > 18.0) & (below < above * 0.65)).mean())
    b_in = cr[1325:1337, 100:786].mean(axis=(0, 2))
    b_out = cr[1355:1367, 100:786].mean(axis=(0, 2))
    bot_rise = float(((b_out > 18.0) & (b_in < b_out * 0.68)).mean())
    return top_drop > 0.72 and bot_rise > 0.55


def is_dlg_or_narr_jp(cr: np.ndarray, check_narr: bool = True) -> bool:
    if is_blue_dialogue_jp(cr):
        return True
    return is_narrator_jp(cr) if check_narr else False


def is_dlg_en(cr_en: np.ndarray) -> bool:
    box = cr_en[460:680, 40:380]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    return bool(r < 12.0 and (b - r) > 25.0)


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


def stitch_jp_segment(frs: list[tuple[int, np.ndarray, bool]], spec: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
    assert frs, f"No clean frames for {spec['key']}"
    is_pan = bool(spec.get("pan", False))

    if not is_pan:
        nd = [x for x in frs if x[2]]
        dl = [x for x in frs if not x[2]]
        if len(nd) <= 2 and len(dl) >= 8:
            # Avoid isolated half-faded transition frames leaking partial dialogue boxes
            dl = frs
            nd = []
        # Prefer pure clean no-dialogue/no-narrator frames for bottom region
        if len(nd) > 28:
            nd = [nd[i] for i in np.linspace(0, len(nd) - 1, 28, dtype=int)]
        if len(dl) > 16:
            dl = [dl[i] for i in np.linspace(0, len(dl) - 1, 16, dtype=int)]
        sel = nd + dl
        placed = []
        for _, cr, is_nd in sel:
            vm = np.zeros((JP_H, JP_W), dtype=bool)
            y1 = (JP_H - 4) if is_nd else JP_DLG_TOP
            vm[4:y1, 2 : JP_W - 2] = True
            placed.append((cr, vm, 0, 0))
        c, _ = stitch_frames_median(placed)
        return c, {"used_frames": len(placed), "nodlg_frames": len(nd), "span": [0, 0]}

    # Pan tracking with 2x coarse + 1px full-res refinement
    shifts = [(0, 0)]
    roof_anchor = bool(spec.get("roof_anchor", False))
    ref_full = frs[0][1][20:940, :]
    if roof_anchor:
        ay0, ay1, ax0, ax1 = 40, 300, 180, 706
        tx0, ty0, tx1, ty1 = 160, 20, 726, 300
    else:
        ay0, ay1, ax0, ax1 = 240, 580, 260, 626
        tx0, ty0, tx1, ty1 = 220, 200, 666, 620
    ref_tpl_sm = cv2.resize(frs[0][1][ay0:ay1, ax0:ax1], ((ax1 - ax0) // 2, (ay1 - ay0) // 2), interpolation=cv2.INTER_AREA)
    rx, ry = 0, 0
    keep = [0]

    for k in range(1, len(frs)):
        cur_full = frs[k][1][20:940, :]
        cur_sm = cv2.resize(cur_full, (443, 460), interpolation=cv2.INTER_AREA)
        res = cv2.matchTemplate(cur_sm, ref_tpl_sm, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv >= 0.42:
            dx_c = (ax0 // 2 - loc[0]) * 2
            dy_c = ((ay0 - 20) // 2 - loc[1]) * 2
            # 1px refine
            tpl_f = ref_full[ty0:ty1, tx0:tx1]
            ex0, ey0 = tx0 - dx_c, ty0 - dy_c
            sx0, sy0 = max(0, ex0 - 8), max(0, ey0 - 8)
            sx1, sy1 = min(cur_full.shape[1], ex0 + (tx1 - tx0) + 8), min(cur_full.shape[0], ey0 + (ty1 - ty0) + 8)
            if sx1 - sx0 >= (tx1 - tx0) and sy1 - sy0 >= (ty1 - ty0):
                rf = cv2.matchTemplate(cur_full[sy0:sy1, sx0:sx1], tpl_f, cv2.TM_CCOEFF_NORMED)
                _, mv_f, _, lf = cv2.minMaxLoc(rf)
                if mv_f >= 0.40:
                    dx, dy = int(tx0 - (sx0 + lf[0])), int(ty0 - (sy0 + lf[1]))
                else:
                    dx, dy = dx_c, dy_c
            else:
                dx, dy = dx_c, dy_c
            if bool(spec.get("lock_y", False)):
                dy = 0
            cx, cy = rx + dx, ry + dy
            shifts.append((cx, cy))
            keep.append(k)
            if abs(dx) >= 24 or abs(dy) >= 24:
                ref_full = cur_full
                ref_tpl_sm = cv2.resize(frs[k][1][ay0:ay1, ax0:ax1], ((ax1 - ax0) // 2, (ay1 - ay0) // 2), interpolation=cv2.INTER_AREA)
                rx, ry = cx, cy

    items = [(frs[k], sh) for k, sh in zip(keep, shifts)]
    min_sx = min(s[0] for _, s in items)
    min_sy = min(s[1] for _, s in items)
    max_sx = max(s[0] for _, s in items)
    max_sy = max(s[1] for _, s in items)
    items = [(f, (s[0] - min_sx, s[1] - min_sy)) for f, s in items]

    # Preserve spatial buckets + pan extremes + all clean nodlg frames (up to 65 total)
    buckets: dict[tuple[int, int, bool], int] = {}
    nd_idxs: list[int] = []
    dl_idxs: list[int] = []
    for i, ((_fi, _cr, is_nd), (cx, cy)) in enumerate(items):
        bk = (cx // 16, cy // 16, is_nd)
        if bk not in buckets:
            buckets[bk] = i
        (nd_idxs if is_nd else dl_idxs).append(i)
    chosen = set(buckets.values())
    chosen.update({
        min(range(len(items)), key=lambda i: items[i][1][0]),
        max(range(len(items)), key=lambda i: items[i][1][0]),
        min(range(len(items)), key=lambda i: items[i][1][1]),
        max(range(len(items)), key=lambda i: items[i][1][1]),
    })
    if len(nd_idxs) > 35:
        chosen.update(nd_idxs[int(i)] for i in np.linspace(0, len(nd_idxs) - 1, 35, dtype=int))
    else:
        chosen.update(nd_idxs)
    if len(dl_idxs) > 25:
        chosen.update(dl_idxs[int(i)] for i in np.linspace(0, len(dl_idxs) - 1, 25, dtype=int))
    else:
        chosen.update(dl_idxs)

    span_x = max_sx - min_sx
    span_y = max_sy - min_sy
    selected = [items[i] for i in sorted(chosen)]
    placed = []
    for (_, cr, is_nd), (cx, cy) in selected:
        vm = np.zeros((JP_H, JP_W), dtype=bool)
        tt = 4 if cy == 0 else 6
        bt = 4 if cy == span_y else 6
        lt = 2 if cx == 0 else 4
        rt = 2 if cx == span_x else 4
        y1 = (JP_H - bt) if is_nd else JP_DLG_TOP
        vm[tt:y1, lt : JP_W - rt] = True
        placed.append((cr, vm, cx, cy))
    c, _ = stitch_frames_median(placed)
    return c, {
        "used_frames": len(placed),
        "nodlg_frames": sum(1 for (_, _, nd), _ in selected if nd),
        "span": [int(span_x), int(span_y)],
    }


def stitch_en_segment(video_path: Path, spec: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    cap = cv2.VideoCapture(str(video_path))
    assert cap.isOpened(), f"Cannot open EN video: {video_path}"
    f0, f1, stride = spec["f0"], spec["f1"], spec["stride"]
    cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
    frs: list[tuple[int, np.ndarray, bool]] = []
    ref_frame: np.ndarray | None = None
    for fi in range(f0, f1 + 1):
        if not cap.grab():
            break
        need_ref = (fi == spec["ref"])
        need_samp = ((fi - f0) % stride == 0)
        if need_ref or need_samp:
            ok, fr = cap.retrieve()
            if not ok:
                break
            cr = fr[0:EN_H, EN_X0:EN_X1].copy()
            if need_ref:
                ref_frame = cr.copy()
            if need_samp and float(cr[40:420, 20:-20].mean()) > 8.0:
                frs.append((fi, cr, not is_dlg_en(cr)))
    if ref_frame is None:
        cap.set(cv2.CAP_PROP_POS_FRAMES, spec["ref"])
        ok, fr = cap.read()
        assert ok
        ref_frame = fr[0:EN_H, EN_X0:EN_X1].copy()
    cap.release()

    ref = frs[0][1][110:290, 40:380]
    rx, ry = 0, 0
    shifts = [(0, 0)]
    keep = [0]
    for k in range(1, len(frs)):
        cur = frs[k][1][10:434, :]
        res = cv2.matchTemplate(cur, ref, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv >= 0.40:
            dx = 40 - loc[0]
            dy = 100 - loc[1]
            cx, cy = rx + dx, ry + dy
            shifts.append((cx, cy))
            keep.append(k)
            if abs(dx) >= 12 or abs(dy) >= 12:
                ref = frs[k][1][110:290, 40:380]
                rx, ry = cx, cy

    items = [(frs[k], sh) for k, sh in zip(keep, shifts)]
    min_sx = min(s[0] for _, s in items)
    min_sy = min(s[1] for _, s in items)
    max_sx = max(s[0] for _, s in items)
    max_sy = max(s[1] for _, s in items)
    items = [(f, (s[0] - min_sx, s[1] - min_sy)) for f, s in items]

    buckets: dict[tuple[int, int, bool], int] = {}
    nd_idxs: list[int] = []
    dl_idxs: list[int] = []
    for i, ((_fi, _cr, is_nd), (cx, cy)) in enumerate(items):
        bk = (cx // 10, cy // 10, is_nd)
        if bk not in buckets:
            buckets[bk] = i
        (nd_idxs if is_nd else dl_idxs).append(i)
    chosen = set(buckets.values())
    if len(nd_idxs) > 35:
        chosen.update(nd_idxs[int(i)] for i in np.linspace(0, len(nd_idxs) - 1, 35, dtype=int))
    else:
        chosen.update(nd_idxs)
    if len(dl_idxs) > 25:
        chosen.update(dl_idxs[int(i)] for i in np.linspace(0, len(dl_idxs) - 1, 25, dtype=int))
    else:
        chosen.update(dl_idxs)

    selected = [items[i] for i in sorted(chosen)]
    placed = []
    for (_, cr, is_nd), (cx, cy) in selected:
        vm = np.zeros((EN_H, EN_W), dtype=bool)
        y1 = (EN_H - 4) if is_nd else EN_DLG_TOP
        vm[4:y1, 3 : EN_W - 3] = True
        vm[0:72, 0:120] = False       # EN OPEN/SKIP button
        vm[0:72, 350:EN_W] = False    # EN pause || button
        placed.append((cr, vm, cx, cy))
    c_en, _ = stitch_frames_median(placed)
    c_jp = cv2.resize(
        c_en,
        (int(round(c_en.shape[1] * EN_TO_JP_SCALE)), int(round(c_en.shape[0] * EN_TO_JP_SCALE))),
        interpolation=cv2.INTER_LANCZOS4,
    )
    return c_jp, ref_frame, {
        "used_frames": len(placed),
        "nodlg_frames": sum(1 for (_, _, nd), _ in selected if nd),
        "span_en": [int(max_sx - min_sx), int(max_sy - min_sy)],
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

    pw, ph = min(220, was - 16, wrs - 16), min(220, has - 16, hrs - 16)
    for fy in (0.10, 0.35, 0.60, 0.85):
        for fx in (0.15, 0.50, 0.85):
            x0 = max(4, min(was - pw - 4, int(fx * (was - pw))))
            y0 = max(4, min(has - ph - 4, int(fy * (has - ph))))
            p = sa[y0 : y0 + ph, x0 : x0 + pw]
            if (p.sum(axis=2) > 6).mean() < 0.85:
                continue
            res = cv2.matchTemplate(sr, p, cv2.TM_CCOEFF_NORMED)
            _, mv, _, loc = cv2.minMaxLoc(res)
            if mv > best[0]:
                best = (mv, (loc[0] - x0) * 2, (loc[1] - y0) * 2)

    for fy in (0.10, 0.35, 0.60, 0.85):
        for fx in (0.15, 0.50, 0.85):
            x0 = max(4, min(wrs - pw - 4, int(fx * (wrs - pw))))
            y0 = max(4, min(hrs - ph - 4, int(fy * (hrs - ph))))
            p = sr[y0 : y0 + ph, x0 : x0 + pw]
            if (p.sum(axis=2) > 6).mean() < 0.85:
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
            rx0, ry0 = max(0, ox0 + margin - 10), max(0, oy0 + margin - 10)
            rx1, ry1 = min(wr, ox1 - margin + 10), min(hr, oy1 - margin + 10)
            if rx1 - rx0 >= tpl.shape[1] and ry1 - ry0 >= tpl.shape[0]:
                res = cv2.matchTemplate(ref_img[ry0:ry1, rx0:rx1], tpl, cv2.TM_CCOEFF_NORMED)
                _, mv_f, _, loc_f = cv2.minMaxLoc(res)
                if mv_f >= best[0] - 0.05:
                    return (float(mv_f), int((rx0 + loc_f[0]) - ax0), int((ry0 + loc_f[1]) - ay0))
    return (float(best[0]), int(dx0), int(dy0))


def fuse_segments(mid: int, seg_keys: list[str], canvases: dict[str, np.ndarray]) -> np.ndarray:
    """Align segments (JP-priority over EN bridge canvases) and median-fuse same-res layers."""
    en_keys = [k for k in seg_keys if k.endswith("_en")]
    jp_keys = [k for k in seg_keys if not k.endswith("_en")]

    if len(seg_keys) == 1:
        c = canvases[seg_keys[0]].copy()
    elif en_keys:
        # Anchor on EN bridge, align every JP canvas to it (with vertical region hint for 201), composite JP HD on top
        anchor_k = en_keys[0]
        anchor = canvases[anchor_k]
        placed_all: list[tuple[str, np.ndarray, int, int]] = [(anchor_k, anchor, 0, 0)]
        for jk in jp_keys:
            im = canvases[jk]
            if jk == "201" and anchor.shape[0] > 1600:
                y_sub = 950
                tpl = im[40:700, 60:826]
                res = cv2.matchTemplate(anchor[y_sub:, :], tpl, cv2.TM_CCOEFF_NORMED)
                _, mv, _, loc = cv2.minMaxLoc(res)
                dx = int(loc[0] - 60)
                dy = int(y_sub + loc[1] - 40)
            elif jk == "203" and anchor.shape[0] > 1600:
                mv, dx, dy = find_canvas_offset(anchor[:1200, :], im)
            else:
                mv, dx, dy = find_canvas_offset(anchor, im)
            placed_all.append((jk, im, dx, dy))
            print(f"      aligned {jk} to {anchor_k} (ncc={mv:.4f}, offset=({dx:+d},{dy:+d}))", flush=True)
        min_x = min(ox for _, _, ox, _ in placed_all)
        min_y = min(oy for _, _, _, oy in placed_all)
        max_x = max(ox + im.shape[1] for _, im, ox, _ in placed_all)
        max_y = max(oy + im.shape[0] for _, im, _, oy in placed_all)
        cw, ch = max_x - min_x, max_y - min_y
        c = np.zeros((ch, cw, 3), dtype=np.uint8)
        # First lay down EN bridge
        for k, im, ox, oy in placed_all:
            if k.endswith("_en"):
                x0, y0 = ox - min_x, oy - min_y
                c[y0 : y0 + im.shape[0], x0 : x0 + im.shape[1]] = im
        # Then composite JP HD cleanly on top with 8px edge feather
        for k, im, ox, oy in placed_all:
            if not k.endswith("_en"):
                x0, y0 = ox - min_x, oy - min_y
                h, w = im.shape[:2]
                nz = im.sum(axis=2) > 4
                wy = np.ones(h, dtype=np.float32)
                wx = np.ones(w, dtype=np.float32)
                ramp = np.linspace(0.0, 1.0, 10, dtype=np.float32)[1:-1]
                wy[:8] = ramp; wy[-8:] = ramp[::-1]
                wx[:8] = ramp; wx[-8:] = ramp[::-1]
                alpha = np.minimum(wy[:, None], wx[None, :])
                alpha[~nz] = 0.0
                # If destination underneath is still black, use alpha=1.0
                dst = c[y0 : y0 + h, x0 : x0 + w]
                dst_empty = dst.sum(axis=2) <= 4
                alpha[dst_empty & nz] = 1.0
                a3 = alpha[:, :, None]
                c[y0 : y0 + h, x0 : x0 + w] = np.clip(
                    np.round(im.astype(np.float32) * a3 + dst.astype(np.float32) * (1.0 - a3)), 0, 255
                ).astype(np.uint8)
    else:
        placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
        im0 = canvases[jp_keys[0]]
        placed.append((im0, im0.sum(axis=2) > 4, 0, 0))
        cur = im0.copy()
        cur_ox, cur_oy = 0, 0
        for jk in jp_keys[1:]:
            im = canvases[jk]
            if mid == 20 and jk == "804p5":
                # Narrow ~204px overlap at upper shop facade (pedestrian-free roofs/flowerpots band)
                tpl = cur[40:260, :180]
                res = cv2.matchTemplate(im[40:260, :], tpl, cv2.TM_CCOEFF_NORMED)
                _, mv, _, loc = cv2.minMaxLoc(res)
                dx, dy = -int(loc[0]), -int(loc[1])
            else:
                mv, dx, dy = find_canvas_offset(cur, im)
            placed.append((im, im.sum(axis=2) > 4, cur_ox + dx, cur_oy + dy))
            cur, (cur_ox, cur_oy) = stitch_frames_median(placed)
            print(f"      fused {jk} (ncc={mv:.4f}, offset=({dx:+d},{dy:+d})) -> {cur.shape[1]}x{cur.shape[0]}", flush=True)
        c = cur

    nz = c.sum(axis=2) > 4
    ys, xs = np.where(nz)
    if len(ys) > 0:
        c = c[int(ys.min()) : int(ys.max()) + 1, int(xs.min()) : int(xs.max()) + 1]
    return c


# ---------------------------------------------------------------------------
# 3. Static actor cleanup (populated after pass-1 visual inspection)
# ---------------------------------------------------------------------------

def _outer_feather_apply(
    dst_img: np.ndarray,
    dst_xyxy: tuple[int, int, int, int],
    patch: np.ndarray,
    feather: int = 5,
) -> None:
    h, w = dst_img.shape[:2]
    x0, y0, x1, y1 = max(0, dst_xyxy[0]), max(0, dst_xyxy[1]), min(w, dst_xyxy[2]), min(h, dst_xyxy[3])
    ph, pw = y1 - y0, x1 - x0
    if ph <= 0 or pw <= 0:
        return
    src = patch[:ph, :pw].astype(np.float32)
    dst = dst_img[y0:y1, x0:x1].astype(np.float32)
    if feather > 0 and ph > 2 * feather and pw > 2 * feather:
        wy = np.ones(ph, dtype=np.float32)
        wx = np.ones(pw, dtype=np.float32)
        ramp = np.linspace(0.0, 1.0, feather + 2, dtype=np.float32)[1:-1]
        wy[:feather] = ramp; wy[-feather:] = ramp[::-1]
        wx[:feather] = ramp; wx[-feather:] = ramp[::-1]
        alpha = np.minimum(wy[:, None], wx[None, :])[:, :, None]
        dst_img[y0:y1, x0:x1] = np.clip(np.round(src * alpha + dst * (1.0 - alpha)), 0, 255).astype(np.uint8)
    else:
        dst_img[y0:y1, x0:x1] = np.clip(src, 0, 255).astype(np.uint8)


def _clone_rect(
    img: np.ndarray,
    dst_xyxy: tuple[int, int, int, int],
    dx: int,
    dy: int,
    feather: int = 4,
) -> None:
    h, w = img.shape[:2]
    x0, y0, x1, y1 = max(0, dst_xyxy[0]), max(0, dst_xyxy[1]), min(w, dst_xyxy[2]), min(h, dst_xyxy[3])
    sx0, sy0, sx1, sy1 = x0 + dx, y0 + dy, x1 + dx, y1 + dy
    if sx0 < 0 or sy0 < 0 or sx1 > w or sy1 > h or x1 <= x0 or y1 <= y0:
        return
    _outer_feather_apply(img, (x0, y0, x1, y1), img[sy0:sy1, sx0:sx1].copy(), feather=feather)


def _copy_patch(
    img: np.ndarray,
    dst_xyxy: tuple[int, int, int, int],
    src_xy: tuple[int, int],
    feather: int = 4,
) -> None:
    _clone_rect(img, dst_xyxy, dx=src_xy[0] - dst_xyxy[0], dy=src_xy[1] - dst_xyxy[1], feather=feather)


def clean_submap_world(submap_id: int, world_bgr: np.ndarray) -> np.ndarray:
    """Remove static actors/portals baked into median canvases using exact in-room tile clones."""
    raw = world_bgr
    out = world_bgr.copy()

    if submap_id == 0:
        # mansion_study_room: 2 seated girls on red carpet (preserve open book at y=434..475)
        _copy_patch(out, (238, 370, 392, 433), (238, 480), feather=2)
    elif submap_id == 1:
        # academy_courtyard_street: static Magna on cobblestone terrace (below curb y=525)
        _clone_rect(out, (282, 526, 350, 632), dx=-116, dy=0, feather=4)
    elif submap_id == 5:
        # dark_purple_stream_woods: static Mediena/Leopold on violet path
        _copy_patch(out, (275, 475, 345, 585), (275, 370), feather=5)
    elif submap_id == 6:
        # dark_purple_clearing: Mediena + Elephim's tall spire (x=225..310) & frog cleanly
        _copy_patch(out, (275, 240, 355, 360), (175, 240), feather=5)
        _copy_patch(out, (225, 440, 375, 586), (225, 290), feather=6)
        g6 = raw[600:642, 160:215]  # strict clean shaded blue grass x < 215
        p6b = np.hstack([g6, g6, g6])[:, :145]
        _outer_feather_apply(out, (230, 586, 375, 628), p6b, feather=6)
    elif submap_id == 7:
        # spirit_spring_woods: orange fairy in flower meadow & Leopold frog in lower clearing
        _copy_patch(out, (244, 514, 304, 588), (265, 600), feather=6)
        if out.shape[0] > 1400:
            _copy_patch(out, (278, 1318, 350, 1388), (210, 1280), feather=6)
    elif submap_id == 8:
        # fairy_queen_sanctuary: Fairy Queen + 2 butterflies + frog
        _copy_patch(out, (275, 245, 355, 355), (185, 245), feather=6)
        lb = np.zeros((96, 74, 3), dtype=np.uint8)
        lb[0:42, :] = raw[250:292, 175:249]
        lb[42:96, 0:54] = raw[496:550, 162:216]
        lb[42:96, 54:74] = raw[540:594, 370:390]
        _outer_feather_apply(out, (220, 404, 294, 500), lb, feather=5)
        rb = np.zeros((96, 72, 3), dtype=np.uint8)
        for y in range(96):
            sx = int(round(np.interp(y, [0, 95], [70, 5])))
            row_g = raw[300 + (y % 40), 210:282].astype(np.float32)
            row_d = raw[505 + min(y, 50), 365:437].astype(np.float32)
            w = np.clip((np.arange(72, dtype=np.float32) - (sx - 4.0)) / 8.0, 0.0, 1.0)[:, None]
            rb[y] = np.clip(np.round(row_g * (1.0 - w) + row_d * w), 0, 255).astype(np.uint8)
        _outer_feather_apply(out, (335, 404, 407, 500), rb, feather=5)
        _copy_patch(out, (285, 500, 348, 570), (360, 500), feather=6)
    elif submap_id == 9:
        # mediena_forest_clearing: small shadow dot on lower-right dirt
        _clone_rect(out, (1000, 732, 1060, 770), dx=-72, dy=0, feather=4)
    elif submap_id == 11:
        # lost_woods_west: ghosted Leopold & Magna
        _copy_patch(out, (205, 435, 280, 585), (275, 285), feather=8)
        _copy_patch(out, (330, 435, 400, 560), (280, 285), feather=8)
    elif submap_id == 12:
        # lost_woods_chase: glowing white orb on forest path
        orb_p = np.zeros((58, 66, 3), dtype=np.uint8)
        orb_p[:, 0:30] = raw[570:628, 228:258]
        orb_p[:, 30:66] = raw[550:608, 300:336]
        _outer_feather_apply(out, (272, 370, 338, 428), orb_p, feather=6)
    elif submap_id == 13:
        # lost_woods_north_clearing: faint Forelsket & Leopold
        p13 = np.zeros((160, 140, 3), dtype=np.uint8)
        p13[0:85, :] = raw[160:245, 305:445]
        p13[85:160, :] = raw[495:570, 260:400]
        _outer_feather_apply(out, (238, 288, 378, 448), p13, feather=8)
    elif submap_id == 14:
        # forelsket_cottage_exterior: faint Magna near pond
        _copy_patch(out, (408, 588, 448, 665), (468, 515), feather=5)
    elif submap_id == 15:
        # forelsket_cottage_dining: static Leopold + faint Magna
        _clone_rect(out, (270, 195, 360, 295), dx=-116, dy=0, feather=4)
        _clone_rect(out, (270, 540, 340, 660), dx=-116, dy=0, feather=4)
    elif submap_id == 16:
        # forelsket_cottage_kitchen: faint Magna left + static Forelsket right
        p_m = raw[185:288, 56:112].copy()
        p_m[0:12, :] = raw[185:197, 25:81]
        p_m[12:57, 0:24] = raw[197:242, 128:152]
        mir = raw[197:242, 100:132][:, ::-1]
        p_m[12:57, 24:56] = mir[:, :32]
        p_m[57:103, :] = raw[242:288, 130:186]
        _outer_feather_apply(out, (56, 185, 112, 288), p_m, feather=3)
        p_f = raw[165:288, 280:345].copy()
        p_f[0:30, 0:46] = raw[165:195, 26:72]
        p_f[0:30, 46:65] = raw[165:195, 130:149]
        p_f[30:77, :] = np.hstack([out[195:242, 68:121], raw[195:242, 345:357]])
        p_f[77:123, :] = raw[242:288, 210:275]
        _outer_feather_apply(out, (280, 165, 345, 288), p_f, feather=3)
    elif submap_id == 17:
        # autumn_woods_clearing: double-ghosted Leopold + Magna (zero tiling!)
        ph, pw = 270, 112
        p17 = np.zeros((ph, pw, 3), dtype=np.uint8)
        for y in range(ph):
            ay = 365 + y
            sx = float(np.interp(ay, [365, 425, 495, 565, 635], [278, 294, 318, 314, 316])) - 254.0
            row_g = np.zeros((pw, 3), dtype=np.float32)
            row_g[:80] = raw[ay, 174:254]
            row_g[80:] = raw[ay, 174 : 174 + (pw - 80)]
            row_d = np.zeros((pw, 3), dtype=np.float32)
            row_d[40:] = raw[ay, 366 : 366 + (pw - 40)]
            row_d[:40] = raw[ay, 366:406]
            w = np.clip((np.arange(pw, dtype=np.float32) - (sx - 6.0)) / 12.0, 0.0, 1.0)[:, None]
            p17[y] = np.clip(np.round(row_g * (1.0 - w) + row_d * w), 0, 255).astype(np.uint8)
        _outer_feather_apply(out, (254, 365, 366, 635), p17, feather=8)
    elif submap_id == 18:
        # restored_green_woods_a: clean blue portal (incl halo) + Mediena
        ph, pw = 236, 180  # (228..408, 156..392)
        p_top = np.zeros((ph, pw, 3), dtype=np.uint8)
        g_src = raw[345:581, 155:245]
        d_src = raw[370:500, 315:405]
        ratios = np.array([float(raw[156 + y, 190:228].mean()) / (float(g_src[y, 35:73].mean()) + 1e-5) for y in range(ph)], dtype=np.float32)
        ratios_sm = cv2.GaussianBlur(ratios[:, None], (1, 31), 8.0)[:, 0]
        ratios_sm = np.clip(0.50 + 0.50 * ratios_sm, 0.72, 1.04)
        for y in range(ph):
            ay = 156 + y
            row_g = np.vstack([g_src[y], g_src[y]]).astype(np.float32)
            row_g = np.clip(row_g * ratios_sm[y], 0, 255)
            if y < 140:
                p_top[y] = row_g.astype(np.uint8)
            else:
                dy = y - 140
                row_d = np.vstack([d_src[dy], d_src[dy]]).astype(np.float32)
                sx = float(np.interp(ay, [296, 344, 392], [156, 120, 96]))
                w = np.clip((np.arange(pw, dtype=np.float32) - (sx - 8.0)) / 16.0, 0.0, 1.0)[:, None]
                p_top[y] = np.clip(np.round(row_g * (1.0 - w) + row_d * w), 0, 255).astype(np.uint8)
        _outer_feather_apply(out, (228, 156, 408, 392), p_top, feather=12)

        mh, mw = 135, 110
        p_med = np.zeros((mh, mw, 3), dtype=np.uint8)
        for y in range(mh):
            ay = 545 + y
            row_g = np.zeros((mw, 3), dtype=np.float32)
            row_g[:70] = raw[ay, 165:235]
            row_g[70:] = raw[ay, 165 : 165 + (mw - 70)]
            row_d = np.zeros((mw, 3), dtype=np.float32)
            row_d[43:] = raw[ay, 378:445]
            row_d[:43] = raw[ay, 378:421]
            w = np.clip((np.arange(mw, dtype=np.float32) - 36.0) / 14.0, 0.0, 1.0)[:, None]
            p_med[y] = np.clip(np.round(row_g * (1.0 - w) + row_d * w), 0, 255).astype(np.uint8)
        _outer_feather_apply(out, (272, 545, 382, 680), p_med, feather=8)
    elif submap_id == 19:
        # royal_palace_courtyard: exact 29/58px tile multiples (0 seams, curbs intact!)
        st = raw[394:406, 264:282]
        st_row = np.hstack([st] * 7)[:, :113]
        _outer_feather_apply(out, (263, 394, 376, 406), st_row, feather=0)
        _outer_feather_apply(out, (263, 406, 376, 418), st_row, feather=0)
        curb_h = raw[568:577, 228:257]
        curb_row = np.hstack([curb_h] * 4)[:, :113]
        _outer_feather_apply(out, (263, 418, 376, 427), curb_row, feather=0)
        _clone_rect(out, (263, 496, 274, 570), dx=0, dy=-58, feather=1)
        _clone_rect(out, (362, 496, 376, 570), dx=0, dy=-58, feather=1)
        _clone_rect(out, (274, 427, 362, 636), dx=0, dy=406, feather=1)
        _clone_rect(out, (172, 496, 200, 582), dx=58, dy=0, feather=1)
        _clone_rect(out, (198, 496, 226, 582), dx=29, dy=0, feather=1)
        _clone_rect(out, (172, 582, 226, 625), dx=0, dy=348, feather=2)
        _clone_rect(out, (142, 582, 204, 676), dx=58, dy=0, feather=2)
        _clone_rect(out, (402, 496, 430, 582), dx=-174, dy=0, feather=1)
        _clone_rect(out, (430, 496, 456, 582), dx=-203, dy=0, feather=1)
        _clone_rect(out, (402, 582, 456, 625), dx=0, dy=348, feather=2)
        _clone_rect(out, (424, 562, 486, 676), dx=-232, dy=0, feather=2)
    elif submap_id == 20:
        # royal_town_street: faint intersection figure + 3 static pedestrians (exact 58px multiples!)
        _clone_rect(out, (595, 390, 655, 480), dx=-116, dy=0, feather=4)
        _clone_rect(out, (955, 220, 1005, 245), dx=100, dy=0, feather=2)
        _clone_rect(out, (955, 245, 1005, 286), dx=174, dy=0, feather=2)
        _clone_rect(out, (955, 286, 1005, 326), dx=-116, dy=0, feather=2)
        _clone_rect(out, (1025, 445, 1075, 592), dx=-116, dy=0, feather=3)
        _clone_rect(out, (1245, 430, 1300, 554), dx=-116, dy=0, feather=3)
    elif submap_id == 21:
        # restored_green_woods_b: clean 70px non-overlapping side slabs strictly above crater
        ph, pw = 127, 140
        p21 = np.zeros((ph, pw, 3), dtype=np.uint8)
        for y in range(ph):
            ay = 278 + y
            row_g = np.zeros((pw, 3), dtype=np.float32)
            row_g[:70] = raw[ay, 172:242]
            row_g[70:] = raw[ay, 172:242]
            row_d = np.zeros((pw, 3), dtype=np.float32)
            ay_d = min(ay, 386)
            row_d[70:] = raw[ay_d, 382:452]
            row_d[:70] = raw[ay_d, 382:452]
            sx = float(np.interp(ay, [278, 320, 405], [52, 42, 34]))
            w = np.clip((np.arange(pw, dtype=np.float32) - (sx - 8.0)) / 16.0, 0.0, 1.0)[:, None]
            p21[y] = np.clip(np.round(row_g * (1.0 - w) + row_d * w), 0, 255).astype(np.uint8)
        _outer_feather_apply(out, (242, 278, 382, 405), p21, feather=6)

    return out


# ---------------------------------------------------------------------------
# 4. Evaluation helper
# ---------------------------------------------------------------------------

def eval_bg_ncc(ren_v: np.ndarray, fr_ref: np.ndarray, is_en: bool = False) -> dict[str, Any]:
    if is_en:
        # Exclude EN top-left OPEN/SKIP, top-right pause, and bottom dialogue box
        bx0, by0, bx1, by1 = 8, 74, EN_W - 8, EN_DLG_TOP
        scale_v = SCALE_V_EN
    else:
        bx0, by0, bx1, by1 = 12, 8, JP_W - 12, JP_DLG_TOP
        scale_v = SCALE_V_JP

    tpl = fr_ref[by0:by1, bx0:bx1]
    res = cv2.matchTemplate(ren_v, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    rx0 = int(loc[0] - bx0)
    ry0 = int(loc[1] - by0)

    fh, fw = fr_ref.shape[:2]
    rh, rw = ren_v.shape[:2]
    crop_ren = np.zeros_like(fr_ref)
    sx0, sy0 = max(0, rx0), max(0, ry0)
    dx0, dy0 = max(0, -rx0), max(0, -ry0)
    cw_u = min(rw - sx0, fw - dx0)
    ch_u = min(rh - sy0, fh - dy0)
    if cw_u > 0 and ch_u > 0:
        crop_ren[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

    a_band = fr_ref[by0:by1, bx0:bx1].astype(np.float32)
    b_band = crop_ren[by0:by1, bx0:bx1].astype(np.float32)
    diff = np.abs(a_band - b_band).mean(axis=2)
    thr = float(np.percentile(diff, 80.0))
    bg_mask = diff <= thr
    va, vb = a_band[bg_mask], b_band[bg_mask]
    va_c, vb_c = va - va.mean(), vb - vb.mean()
    ncc_bg = float((va_c * vb_c).sum() / (np.linalg.norm(va_c) * np.linalg.norm(vb_c) + 1e-9))
    return {
        "full_ncc": round(float(mv), 4),
        "bg_ncc": round(ncc_bg, 4),
        "cam_world": [round(rx0 / scale_v, 1), round(ry0 / scale_v, 1)],
        "crop_ren": crop_ren,
    }


# ---------------------------------------------------------------------------
# 5. Main pipeline
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump-raw", type=Path, default=None, help="Optional dir to dump raw/cleaned world submap PNGs")
    args = ap.parse_args()

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    cat = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
    ep806 = next(e for e in cat["episodes"] if str(e["area_id"]) == "806")

    jp_path = ROOT / idx["videos"]["jp_V7hTxfFaFS4.mp4"]["file"]
    en_path = ROOT / idx["videos"]["en_wICf9BVZyr8.mp4"]["file"]

    print("[1/5] Single-pass decoding all 34 JP segments (886x1526) + 2 EN bridge segments (420x720)...", flush=True)
    jp_cap = cv2.VideoCapture(str(jp_path))
    assert jp_cap.isOpened(), f"Failed to open JP video: {jp_path}"

    seg_canvases: dict[str, np.ndarray] = {}
    ref_frames: dict[str, np.ndarray] = {}
    seg_info: dict[str, dict[str, Any]] = {}
    seg_meta_by_key: dict[str, dict[str, Any]] = {s["key"]: s for s in JP_SEG_SPECS}

    cur_f = 0
    for sp in sorted(JP_SEG_SPECS, key=lambda x: x["f0"]):
        key = sp["key"]
        f0, f1 = sp["f0"], sp["f1"]
        stride = sp["stride"]
        dark_ok = sp["dark_ok"]
        dense = sp.get("dense")
        ref_fi = sp["ref"]

        if f0 > cur_f + 400:
            jp_cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
            cur_f = f0
        while cur_f < f0:
            if not jp_cap.grab():
                break
            cur_f += 1

        raw: list[tuple[int, np.ndarray, bool, float]] = []
        while cur_f <= f1:
            if not jp_cap.grab():
                break
            skip_win = sp.get("skip")
            in_skip = bool(skip_win and skip_win[0] <= cur_f <= skip_win[1])
            need_ref = (cur_f == ref_fi)
            if in_skip:
                need_samp = False
            elif dense and dense[0] <= cur_f <= dense[1]:
                need_samp = ((cur_f - dense[0]) % dense[2] == 0)
            else:
                need_samp = ((cur_f - f0) % stride == 0)
            if need_ref or need_samp:
                ok, fr = jp_cap.retrieve()
                if ok:
                    cr = fr[JP_Y0:JP_Y1, 0:JP_W].copy()
                    if need_ref:
                        ref_frames[key] = cr.copy()
                    if need_samp:
                        band = cr[60:940, 40:-40]
                        m = float(band.mean())
                        p95 = float(np.percentile(band, 95))
                        ok_l = (p95 >= 14.0 and m <= 200.0) if dark_ok else (12.0 <= m <= 200.0)
                        if ok_l:
                            force_nd = sp.get("force_nd_until")
                            if force_nd is not None and cur_f <= int(force_nd):
                                is_nd = True
                            else:
                                is_nd = not is_dlg_or_narr_jp(cr, check_narr=bool(sp.get("narr", False)))
                            raw.append((cur_f, cr, is_nd, m))
            cur_f += 1

        if key not in ref_frames:
            jp_cap.set(cv2.CAP_PROP_POS_FRAMES, ref_fi)
            ok, fr = jp_cap.read()
            assert ok, f"Missing ref frame for {key}@{ref_fi}"
            ref_frames[key] = fr[JP_Y0:JP_Y1, 0:JP_W].copy()

        # Filter transient brightness outliers (flashes/fades) for static segments
        if not sp["pan"] and raw:
            med_m = float(np.median([x[3] for x in raw]))
            lo, hi = (0.75 * med_m, 1.30 * med_m)
            tight = [(fi, cr, nd) for fi, cr, nd, m in raw if max(8.0, lo) <= m <= min(200.0, hi)]
            frs_clean = tight if len(tight) >= max(4, int(len(raw) * 0.5)) else [(fi, cr, nd) for fi, cr, nd, _ in raw]
        else:
            frs_clean = [(fi, cr, nd) for fi, cr, nd, _ in raw]

        c, info = stitch_jp_segment(frs_clean, sp)
        seg_canvases[key] = c
        seg_info[key] = info
        print(
            f"  {key:8s} ({sp['scene']} p{sp['part']:2s}): {c.shape[1]:4d}x{c.shape[0]:4d} "
            f"(used={info['used_frames']:2d}, nd={info['nodlg_frames']:2d}, span={info['span']})",
            flush=True,
        )
    jp_cap.release()

    for sp in EN_SEG_SPECS:
        key = sp["key"]
        seg_meta_by_key[key] = sp
        c_jp, ref_en, info = stitch_en_segment(en_path, sp)
        seg_canvases[key] = c_jp
        ref_frames[key] = ref_en
        seg_info[key] = info
        print(
            f"  {key:8s} ({sp['scene']} EN): {c_jp.shape[1]:4d}x{c_jp.shape[0]:4d} "
            f"(used={info['used_frames']:2d}, nd={info['nodlg_frames']:2d}, span_en={info['span_en']})",
            flush=True,
        )
    print(f"  Decoded & stitched all segments in {time.time() - t0:.1f}s", flush=True)

    if args.dump_raw:
        args.dump_raw.mkdir(parents=True, exist_ok=True)

    print(f"[2/5] Fusing {len(SUBMAP_SPECS)} custom submaps, upscaling to world 1:1 (640px width), packing tiles...", flush=True)
    packer = mbc.TileAtlasPacker(prefix="mc806", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232 world px
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for sp in SUBMAP_SPECS:
        mid = sp["id"]
        slug = sp["slug"]
        skeys = sp["segs"]
        eval_keys = skeys + sp.get("eval_extra", [])
        print(f"  sm{mid:02d} {slug:28s} <- {skeys} (eval={eval_keys})", flush=True)
        c_jp = fuse_segments(mid, skeys, seg_canvases)

        ww = int(round(c_jp.shape[1] * WORLD_SCALE_JP))
        wh = int(round(c_jp.shape[0] * WORLD_SCALE_JP))
        raw_world = cv2.resize(c_jp, (ww, wh), interpolation=cv2.INTER_LANCZOS4)
        world_bgr = clean_submap_world(mid, raw_world)

        if args.dump_raw:
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_raw.png"), raw_world)
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_clean.png"), world_bgr)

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

        scene_list = sorted({seg_meta_by_key[k]["scene"] for k in eval_keys})
        submaps_meta.append({
            "submap_id": mid,
            "slug": slug,
            "scenes": scene_list,
            "segments": eval_keys,
            "tiles_w": tw,
            "tiles_h": th,
            "world_w": tw * TILE_PX,
            "world_h": th * TILE_PX,
            "content_origin_world": [pad_px, pad_px],
            "content_size_world": [ww, wh],
            "jp_canvas_size": [int(c_jp.shape[1]), int(c_jp.shape[0])],
            "note": sp["note"],
        })
        print(f"    -> jp={c_jp.shape[1]}x{c_jp.shape[0]} world={ww}x{wh} tiles={tw:2d}x{th:2d} ({tw*TILE_PX}x{th*TILE_PX})", flush=True)

    chips, chip_pngs = packer.export_sheets()
    total_tiles = sum(packer._sheet_counts)
    total_entries = 3 + len(chip_pngs)
    print(f"  Packed {total_tiles} unique non-black 58x58 tiles into {len(chips)} sheets (total CPK entries={total_entries})", flush=True)

    print("[3/5] Compiling map.bin & packing 29820100.cpk (Sorted=1 + TOC/ITOC bijection)...", flush=True)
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
    assert mbc.compile_map_bin(reparsed) == map_bin, "map.bin roundtrip mismatch!"

    map_text_lines = "".join(
        f"{120002 + 2 * m['submap_id']},신비한 숲의 사자 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    assert not _JP_RE.search(map_text_lines), "Japanese character detected in map_text!"
    for _, fn in chips:
        assert not _JP_RE.search(fn), f"Japanese character detected in chip filename: {fn}"

    tpl_cpk = mbc._find_map_template_cpk(total_entries, ebc.DEFAULT_JP_PACK)
    print(f"  Using genuine JP template: {tpl_cpk.name} ({total_entries} entries)", flush=True)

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
    assert sorted_ok and bijection_ok, f"CPK check failed: sorted={sorted_ok}, bijection={bijection_ok}"
    print(f"  Wrote {OUT_CPK} ({cpk_size:,} B) | Sorted=1:{sorted_ok} | Bijection:{bijection_ok}", flush=True)

    print("[4/5] Verifying every submap & all 20 scenes via render_submap_reference + building proof PNG...", flush=True)
    proof_tiles: list[np.ndarray] = []
    scene_to_submaps: dict[str, list[dict[str, Any]]] = {}
    all_bg_nccs: list[float] = []

    for sp in SUBMAP_SPECS:
        mid = sp["id"]
        slug = sp["slug"]
        skeys = sp["segs"]
        eval_keys = skeys + sp.get("eval_extra", [])
        rendered_bgr, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        ren_jp = cv2.resize(
            rendered_bgr,
            (int(round(rendered_bgr.shape[1] * SCALE_V_JP)), int(round(rendered_bgr.shape[0] * SCALE_V_JP))),
            interpolation=cv2.INTER_AREA,
        )
        ren_en = cv2.resize(
            rendered_bgr,
            (int(round(rendered_bgr.shape[1] * SCALE_V_EN)), int(round(rendered_bgr.shape[0] * SCALE_V_EN))),
            interpolation=cv2.INTER_AREA,
        )

        seg_scores: dict[str, dict[str, Any]] = {}
        best_crop_for_proof: tuple[np.ndarray, np.ndarray, str] | None = None
        for sk in eval_keys:
            is_en = sk.endswith("_en")
            fr_s = ref_frames[sk]
            ev = eval_bg_ncc(ren_en if is_en else ren_jp, fr_s, is_en=is_en)
            sc_id = seg_meta_by_key[sk]["scene"]
            part_lbl = seg_meta_by_key[sk]["part"]
            seg_scores[sk] = {
                "scene_id": sc_id,
                "part": part_lbl,
                "source_lang": "en" if is_en else "jp",
                "frames": [seg_meta_by_key[sk]["f0"], seg_meta_by_key[sk]["f1"]],
                "full_ncc": ev["full_ncc"],
                "bg_ncc": ev["bg_ncc"],
                "cam_world": ev["cam_world"],
            }
            all_bg_nccs.append(ev["bg_ncc"])
            scene_to_submaps.setdefault(sc_id, []).append({
                "part": part_lbl,
                "segment_key": sk,
                "source_lang": "en" if is_en else "jp",
                "frames": [seg_meta_by_key[sk]["f0"], seg_meta_by_key[sk]["f1"]],
                "map_id": 298201,
                "cpk": "29820100.cpk",
                "submap_id": mid,
                "submap_slug": slug,
                "cam_world": ev["cam_world"],
                "world_bounds": [submaps_meta[mid]["world_w"], submaps_meta[mid]["world_h"]],
                "bg_ncc": ev["bg_ncc"],
                "full_ncc": ev["full_ncc"],
            })
            if best_crop_for_proof is None or not is_en:
                if best_crop_for_proof is None or best_crop_for_proof[2].endswith("_en"):
                    best_crop_for_proof = (fr_s, ev["crop_ren"], sk)

        min_bg = min(v["bg_ncc"] for v in seg_scores.values())
        avg_bg = round(sum(v["bg_ncc"] for v in seg_scores.values()) / len(seg_scores), 4)
        submaps_meta[mid]["verify_min_bg_ncc"] = min_bg
        submaps_meta[mid]["verify_avg_bg_ncc"] = avg_bg
        submaps_meta[mid]["segment_verify"] = seg_scores
        print(
            f"  sm{mid:02d} ({slug:28s}): min_bg={min_bg:.4f} avg_bg={avg_bg:.4f} "
            f"segs={ {k: v['bg_ncc'] for k, v in seg_scores.items()} }",
            flush=True,
        )

        assert best_crop_for_proof is not None
        fr_p, crop_ren, prim_k = best_crop_for_proof
        th_p, tw_p = 260, 152
        orig_s = cv2.resize(fr_p, (tw_p, th_p), interpolation=cv2.INTER_AREA)
        ren_s = cv2.resize(crop_ren, (tw_p, th_p), interpolation=cv2.INTER_AREA)

        pad_v = int(round(pad_px * SCALE_V_JP))
        ov_src = ren_jp[pad_v : ren_jp.shape[0] - pad_v, pad_v : ren_jp.shape[1] - pad_v]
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
        cv2.putText(tile, f"sm{mid:02d} {slug[:15]} {prim_k}", (4, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            tile,
            f"bgNCC={seg_scores[prim_k]['bg_ncc']:.4f}",
            (tw_p + 4, 15),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.36,
            (80, 255, 80) if min_bg >= 0.98 else (0, 165, 255),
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
        cv2.rectangle(tile, (0, 0), (tile.shape[1] - 1, tile.shape[0] - 1), (50, 50, 50), 1)
        proof_tiles.append(tile)

    rows_img = []
    for i in range(0, len(proof_tiles), 2):
        left = proof_tiles[i]
        right = proof_tiles[i + 1] if i + 1 < len(proof_tiles) else np.zeros_like(left)
        rows_img.append(np.hstack([left, right]))
    proof_img = np.vstack(rows_img)
    ok_enc, enc_buf = cv2.imencode(".png", proof_img)
    assert ok_enc
    tmp_proof = OUT_PROOF.with_suffix(".png.tmp")
    tmp_proof.write_bytes(enc_buf.tobytes())
    os.replace(tmp_proof, OUT_PROOF)
    print(f"  Saved proof: {OUT_PROOF} ({proof_img.shape[1]}x{proof_img.shape[0]})", flush=True)

    print("[5/5] Writing map_and_sprite_match.json...", flush=True)
    min_all = round(min(all_bg_nccs), 4)
    med_all = round(float(np.median(all_bg_nccs)), 4)
    avg_all = round(float(np.mean(all_bg_nccs)), 4)

    cast_sprites = {
        "named_cast": [
            {
                "unit_id": p["unit_id"],
                "jp_name": p["jp_name"],
                "ko_name": p["ko_name"],
                "en_name": p["en_name"],
                "npc_id": p["npc_id"],
                "primary_cpk": "npc1.cpk",
                "primary_png": p["primary_sprite_png"],
                "npc1_variants": p["npc1_variants"],
                "story_cpk_sprite_variants": p["story_cpk_sprite_variants"],
            }
            for p in ep806.get("featured_protagonists", [])
        ],
        "additional_npcs": [
            {
                "jp_name": p["jp_name"],
                "npc_id": p["npc_id"],
                "primary_cpk": "npc1.cpk",
                "primary_png": p["primary_sprite_png"],
                "npc1_variants": p["npc1_variants"],
            }
            for p in ep806.get("additional_rm_map_npcs", [])
        ],
        "area_resources": {
            "world_map_cpk": idx.get("area_resource_cpk", "map_area_806.cpk"),
            "world_map_images": idx.get("area_map_images", []),
            "title_banner_cpk": "town1.cpk",
            "title_banner_png": "eventname_806.png",
        },
    }

    flashback_refs = [
        {
            "scene_id": "398060701",
            "part": "1 (flashback)",
            "flashback_submap_id": 10,
            "flashback_slug": "village_edge_road",
            "jp_frames": [122346, 123250],
            "note": "White-vignette flashback to Leopold & Magna conversation on village_edge_road.",
        },
        {
            "scene_id": "398060804",
            "part": "1 (narrator black screen)",
            "flashback_submap_id": 0,
            "flashback_slug": "mansion_study_room",
            "jp_frames": [161630, 162222],
            "note": "Pure black interlude narration between restored_green_woods and royal_town_street.",
        },
    ]

    match_doc = {
        "schema_version": "1.0",
        "area_id": 806,
        "rerun_area_id": None,
        "map_id_anomaly_note": idx.get("map_id_anomaly_note", "Area 806 uses custom map 298201 (29820100.cpk)."),
        "area_title": idx["area_title"],
        "scale_world_to_video_jp": SCALE_V_JP,
        "scale_world_to_video_en": SCALE_V_EN,
        "jp_crop_y": [JP_Y0, JP_Y1],
        "en_portrait_crop_x": [EN_X0, EN_X1],
        "tile_px": TILE_PX,
        "sheet_px": mbc.SHEET_PX,
        "primary_video_source": idx["videos"]["jp_V7hTxfFaFS4.mp4"]["file"],
        "fallback_video_source": idx["videos"]["en_wICf9BVZyr8.mp4"]["file"],
        "custom_map_cpk": {
            "map_id": 298201,
            "cpk_name": "29820100.cpk",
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
            "jp_chars_in_map_text": 0,
            "overall_min_bg_ncc": min_all,
            "overall_median_bg_ncc": med_all,
            "overall_avg_bg_ncc": avg_all,
        },
        "summary": {
            "total_scenes": len(idx["scenes"]),
            "scenes_jp_hd": 18,
            "scenes_en_fallback": 2,
            "f_mission_mst_declared_map_ids": ["298201"],
            "custom_submaps_in_29820100_cpk": len(submaps_meta),
            "all_cast_sprites_survive_locally": True,
        },
        "surviving_map_cpks": [],
        "custom_29820100_submap_plan": submaps_meta,
        "scene_map_assignments": {
            s["scene_id"]: {
                "stage": s["stage"],
                "mission_id": s["mission_id"],
                "title_ko": s["title_ko"],
                "title_jp": s["title_jp"],
                "declared_map_ids": s["declared_map_ids"],
                "source_video": Path(s["video_file"]).name,
                "segments": scene_to_submaps.get(s["scene_id"], []),
                "min_bg_ncc": min(x["bg_ncc"] for x in scene_to_submaps[s["scene_id"]]),
            }
            for s in idx["scenes"]
        },
        "flashback_cross_references": flashback_refs,
        "cast_sprites": cast_sprites,
    }

    tmp_json = OUT_MATCH_JSON.with_suffix(".json.tmp")
    tmp_json.write_text(json.dumps(match_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_json, OUT_MATCH_JSON)
    print(f"  Saved manifest: {OUT_MATCH_JSON}")
    print(f"DONE | {len(SUBMAP_SPECS)} submaps | sheets={len(chips)} | min={min_all:.4f} | med={med_all:.4f} | avg={avg_all:.4f}")


if __name__ == "__main__":
    main()
