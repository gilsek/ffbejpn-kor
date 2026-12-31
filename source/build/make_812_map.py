#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29812100.cpk (15 submaps) for Area 812.

Area 812: 華麗なるジークハルト / Sieghard, the Magnificent / 화려한 지크하르트
(Sworn Six Series · Sieghard, 22 scenes 398120101..398120802).
F_MISSION_MST points all 22 missions of Area 812 to custom map_id=298121 (29812100.cpk),
currently stubbed to 151010100.cpk in F_RESOURCE_MAP_MST. Targeted scan of 87 surviving
Season 1-3 map CPKs confirmed 0 surviving standard maps match any of the 22 scenes
(best_ncc=0.25..0.69).

Reconstructs 15 unified, actor-free, UI-free panoramic submaps in 29812100.cpk
using unique internal sheet prefix `c812_mc_` (zero CCTextureCache collision):
  sm00 campsite_night              : 398120101 g0 + 398120802 g1
  sm01 opera_banquet_parlor        : 398120101 g1 + 398120604 g0 + 398120701 g2
  sm02 backstage_dressing_room     : 398120102 g0 (pre-curtain)
  sm03 opera_foyer_arch_hall       : 398120201 g0 + 398120301 g0 + 398120401 g0 + 398120503 g0
  sm04 backstage_tavern_lounge     : 398120202 g0 (wide horizontal pan)
  sm05 town_canal_bridge_plaza     : 398120202 g1 + 398120203 g0/g1 + 398120502 g0..g3
  sm06 night_cobblestone_street    : 398120302 g0 + 398120303 g0
  sm07 night_forest_cliff          : 398120402 g0
  sm08 opera_grand_staircase_lobby : 398120501 g0
  sm09 beige_palace_training_hall  : 398120601 g0 + 398120602 g0 + 398120603 g0 + 398120701 g0
  sm10 spotlight_void_stage        : 398120701 g1
  sm11 ancestral_pipe_organ_hall   : 398120702 g0 + 398120703 g0 (pre-curtain)
  sm12 autumn_rocky_canyon         : 398120801 g0
  sm13 palace_windowed_corridor    : 398120802 g0
  sm14 red_theater_curtain         : 398120102 end + 398120604 end + 398120703 end

Outputs (under build/out/story_reconstruct/812/):
  - 29812100.cpk (atomic .tmp -> os.replace)
  - custom_map_proof.png (atomic .tmp -> os.replace)
  - map_plan.json (atomic .tmp -> os.replace)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_812_map.py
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

from cricodecs import cpk as _cpk  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
import map_bin_compiler as mbc  # noqa: E402
import video_scene_tracker as vst  # noqa: E402

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "812"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
CATALOG_JSON = ROOT / "build" / "out" / "story_reconstruct" / "master_17_episodes_catalog.json"
OUT_CPK = OUT_DIR / "29812100.cpk"
OUT_PROOF = OUT_DIR / "custom_map_proof.png"
OUT_PLAN = OUT_DIR / "map_plan.json"

WORLD_VIEW_W = 640.0
TILE_PX = mbc.TILE_PX  # 58
BORDER_TILES = 4       # 232 world px black border on all 4 sides

# Primary JP 720p livestream (Stages 1-5): 388x672 cropped
JP_CROP_X = (436, 824)
JP_CROP_Y = (44, 716)
JP_W = JP_CROP_X[1] - JP_CROP_X[0]  # 388
JP_H = JP_CROP_Y[1] - JP_CROP_Y[0]  # 672
SCALE_V_JP = JP_W / WORLD_VIEW_W    # 0.60625
WORLD_SCALE_JP = WORLD_VIEW_W / JP_W
JP_DLG_TOP = 420                    # raw 476 -> cropped 432 (-12px shadow margin)

# JP 480p (Stages 6 & 8): 278x478 cropped
JP480_CROP_X = (286, 564)
JP480_CROP_Y = (1, 479)
JP480_W = 278
JP480_H = 478
SCALE_V_480 = JP480_W / WORLD_VIEW_W  # 0.434375
JP480_DLG_TOP = 296                   # raw 308/309 -> -12px shadow margin

# EN 720p native vertical (All 22 scenes): 720x1238 cropped (1.125x world px!)
EN_CROP_X = (0, 720)
EN_CROP_Y = (42, 1280)
EN_W = 720
EN_H = 1238
SCALE_V_EN = EN_W / WORLD_VIEW_W      # 1.125
WORLD_SCALE_EN = WORLD_VIEW_W / EN_W  # 0.888888...
EN_DLG_TOP = 740                      # raw 798 -> cropped 756 (-16px shadow margin)

_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")


# ---------------------------------------------------------------------------
# 1. Single-pass frame decoding, UI masking, pan tracking & median stitching
# ---------------------------------------------------------------------------

def is_dialogue_open(fr: np.ndarray, dlg_y: int) -> bool:
    h = fr.shape[0]
    y0 = min(h - 20, dlg_y + 28)
    y1 = min(h - 4, dlg_y + int(round(h * 0.22)))
    if y1 <= y0:
        return False
    box = fr[y0:y1, 24:-24]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    m = float(box.mean())
    return ((b > r + 12.0) and (b > 18.0)) or (m < 12.0)


def has_pause_button_jp(fr: np.ndarray) -> bool:
    w = fr.shape[1]
    roi = fr[6:48, w - 42 : w]
    blue_mask = (roi[:, :, 0].astype(np.int16) - roi[:, :, 2].astype(np.int16) > 35) & (roi[:, :, 0] > 80)
    return int(blue_mask.sum()) > 30


def read_video_ranges(
    video_path: Path,
    crop_x: tuple[int, int],
    crop_y: tuple[int, int],
    dlg_y: int,
    range_specs: list[tuple[str, int, int, int, float, float, float, bool]],
    ref_requests: dict[str, int],
    to_world: bool = True,
) -> tuple[dict[str, list[tuple[int, np.ndarray, bool]]], dict[str, np.ndarray]]:
    """Decode all requested frame ranges + reference frames in one forward pass."""
    cap = cv2.VideoCapture(str(video_path))
    assert cap.isOpened(), f"Failed to open {video_path}"
    out: dict[str, list[tuple[int, np.ndarray, bool]]] = {k: [] for k, *_ in range_specs}
    refs: dict[str, np.ndarray] = {}

    ref_by_frame: dict[int, list[str]] = {}
    for rk, rfi in ref_requests.items():
        ref_by_frame.setdefault(int(rfi), []).append(rk)

    cx0, cx1 = crop_x
    cy0, cy1 = crop_y
    cw = cx1 - cx0
    ch = cy1 - cy0
    w_scale = WORLD_VIEW_W / cw
    wh = int(round(ch * w_scale))
    wdlg = int(round(dlg_y * w_scale))

    def norm_fr(fr: np.ndarray, for_ref: bool = False) -> np.ndarray:
        cr = fr[cy0:cy1, cx0:cx1].copy()
        if to_world and not for_ref:
            interp = cv2.INTER_AREA if cw > WORLD_VIEW_W else cv2.INTER_LANCZOS4
            cr = cv2.resize(cr, (int(WORLD_VIEW_W), wh), interpolation=interp)
        return cr

    specs = sorted(range_specs, key=lambda x: x[1])
    cur_f = 0
    for key, f0, f1, stride, min_m, max_m, min_sd, wide_luma in specs:
        if f0 > cur_f + 350:
            cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
            cur_f = f0
        while cur_f < f0:
            if not cap.grab():
                break
            cur_f += 1
        raw: list[tuple[int, np.ndarray, bool, float]] = []
        while cur_f <= f1:
            if not cap.grab():
                break
            need_ref = cur_f in ref_by_frame
            need_sample = (cur_f - f0) % stride == 0
            if need_ref or need_sample:
                ok, fr = cap.retrieve()
                if ok:
                    if need_ref:
                        cr_ref = norm_fr(fr, for_ref=True)
                        for rk in ref_by_frame[cur_f]:
                            refs[rk] = cr_ref.copy()
                    if need_sample:
                        cr_raw = fr[cy0:cy1, cx0:cx1]
                        is_nd = not is_dialogue_open(cr_raw, dlg_y)
                        cr_s = norm_fr(fr, for_ref=False)
                        top_b = int(round(40 if to_world else 40 / w_scale))
                        bot_b = (wdlg - 16) if to_world else (dlg_y - 12)
                        band = cr_s[top_b:bot_b, 20:-20]
                        m = float(band.mean())
                        sd = float(band.std())
                        if min_m <= m <= max_m and sd >= min_sd:
                            raw.append((cur_f, cr_s, is_nd, m))
            cur_f += 1
        if raw:
            if wide_luma:
                out[key] = [(fi, c, nd) for fi, c, nd, _ in raw]
            else:
                med_m = float(np.median([x[3] for x in raw]))
                tight = [(fi, c, nd) for fi, c, nd, m in raw if 0.88 * med_m <= m <= 1.14 * med_m]
                out[key] = tight if len(tight) >= max(5, int(len(raw) * 0.45)) else [(fi, c, nd) for fi, c, nd, _ in raw]

    for rk, rfi in sorted(ref_requests.items(), key=lambda kv: kv[1]):
        if rk not in refs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(rfi))
            ok, fr = cap.read()
            assert ok, f"Failed to read ref frame {rk} @ {rfi} in {video_path.name}"
            refs[rk] = norm_fr(fr, for_ref=True)

    cap.release()
    return out, refs


def track_camera_shifts_world(
    frs: list[tuple[int, np.ndarray, bool]],
    wdlg: int,
    is_en: bool = False,
    lock_x: bool = False,
    lock_y: bool = False,
    mv_thresh: float = 0.42,
    update_step: int = 5,
) -> list[tuple[int, int]]:
    """Track cumulative (cx, cy) pan shifts in 640px-wide world coordinates."""
    if not frs:
        return []
    w = frs[0][1].shape[1]
    top_y = 6 if is_en else 36
    bot_y = wdlg - 10
    bh = bot_y - top_y
    ref = frs[0][1]
    prev = frs[0][1]
    rx, ry = 0, 0
    shifts: list[tuple[int, int]] = [(0, 0)]

    boxes = (
        (60, 48, w - 60, bh - 48),
        (w // 2 - 120, bh // 2 - 120, w // 2 + 120, bh // 2 + 120),
    )
    for _, fr, _ in frs[1:]:
        if float(cv2.absdiff(fr[top_y:bot_y, 20:-20], prev[top_y:bot_y, 20:-20]).mean()) < 0.9:
            shifts.append(shifts[-1])
            prev = fr
            continue
        best = (-1.0, 0, 0)
        for x0, y0, x1, y1 in boxes:
            if y1 <= y0 + 40 or x1 <= x0 + 40:
                continue
            tpl = ref[top_y + y0 : top_y + y1, x0:x1]
            res = cv2.matchTemplate(fr[top_y:bot_y, :], tpl, cv2.TM_CCOEFF_NORMED)
            _, mv, _, loc = cv2.minMaxLoc(res)
            if mv > best[0]:
                dx = 0 if lock_x else int(x0 - loc[0])
                dy = 0 if lock_y else int(y0 - loc[1])
                best = (mv, dx, dy)
            if mv >= 0.72:
                break
        if best[0] >= mv_thresh:
            cx, cy = rx + best[1], ry + best[2]
            shifts.append((cx, cy))
            if abs(best[1]) >= update_step or abs(best[2]) >= update_step:
                ref = fr
                rx, ry = cx, cy
        else:
            shifts.append(shifts[-1])
        prev = fr
    return shifts


def build_pan_placed_world(
    frs: list[tuple[int, np.ndarray, bool]],
    shifts: list[tuple[int, int]],
    wdlg: int,
    is_en: bool = False,
    ox_base: int = 0,
    oy_base: int = 0,
    max_nd: int = 55,
    max_dl: int = 45,
    force_top_trim: int | None = None,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    """Select pan-covering + stationary frames in world coords and mask UI overlays."""
    if not frs:
        return []
    h, w = frs[0][1].shape[:2]
    min_x = min(s[0] for s in shifts)
    max_x = max(s[0] for s in shifts)
    min_y = min(s[1] for s in shifts)
    max_y = max(s[1] for s in shifts)

    bucket_idxs: dict[tuple[int, int, bool], int] = {}
    nd_idxs: list[int] = []
    dl_idxs: list[int] = []
    for i, ((_fi, _fr, nd), (cx, cy)) in enumerate(zip(frs, shifts)):
        bk = (cx // 8, cy // 8, nd)
        if bk not in bucket_idxs:
            bucket_idxs[bk] = i
        if nd:
            nd_idxs.append(i)
        else:
            dl_idxs.append(i)

    chosen: set[int] = set(bucket_idxs.values())
    if len(nd_idxs) > max_nd:
        for idx in np.linspace(0, len(nd_idxs) - 1, max_nd, dtype=int):
            chosen.add(nd_idxs[int(idx)])
    else:
        chosen.update(nd_idxs)
    if len(dl_idxs) > max_dl:
        for idx in np.linspace(0, len(dl_idxs) - 1, max_dl, dtype=int):
            chosen.add(dl_idxs[int(idx)])
    else:
        chosen.update(dl_idxs)

    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    for i in sorted(chosen):
        _, fr, nd = frs[i]
        cx, cy = shifts[i]
        vm = np.zeros((h, w), dtype=bool)
        if force_top_trim is not None:
            t_trim = force_top_trim
        elif is_en:
            t_trim = 4 if cy == min_y else 6
        else:
            t_trim = 28 if (cy > min_y + 3) else 4
        l_trim = 4 if cx == min_x else 6
        r_trim = 4 if cx == max_x else 6
        b_trim = (6 if cy == max_y else 8) if nd else (h - wdlg)
        vm[t_trim : h - b_trim, l_trim : w - r_trim] = True

        if is_en:
            # EN Mobizen 720x1238 -> world 640x1100: SKIP top-left, Mobizen circle/camera top-right, watermark bottom
            vm[0:84, 0:158] = False
            vm[0:280, 475:w] = False
            if nd:
                vm[h - 68 : h, 260:w] = False
        else:
            # JP livestream pause button top-right & status bar top 26px
            vm[0:32, 0:w] = False if (cy > min_y + 3) else vm[0:32, 0:w]
            vm[0:74, w - 68 : w] = False

        placed.append((fr, vm, ox_base + (cx - min_x), oy_base + (cy - min_y)))
    return placed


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


def align_canvases_bg(
    base: np.ndarray,
    other: np.ndarray,
    bands: list[tuple[int, int]] | None = None,
) -> tuple[float, int, int]:
    """Find best (ox, oy) aligning `other` onto `base` canvas using multiple bands."""
    bh, bw = base.shape[:2]
    oh, ow = other.shape[:2]
    if bands is None:
        bands = [(80, min(oh - 80, 420)), (160, min(oh - 60, 560))]
    best = (-1.0, 0, 0)
    for y0, y1 in bands:
        if y1 - y0 < 100 or oh < y1:
            continue
        x0, x1 = 48, ow - 48
        if x1 - x0 < 160:
            continue
        tpl = other[y0:y1, x0:x1]
        if tpl.shape[0] > bh or tpl.shape[1] > bw:
            continue
        res = cv2.matchTemplate(base, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv > best[0]:
            best = (float(mv), int(loc[0] - x0), int(loc[1] - y0))
    return best


# ---------------------------------------------------------------------------
# 2. World-space post-stitch cleanup helpers
# ---------------------------------------------------------------------------

def _clone_rect(img: np.ndarray, box: tuple[int, int, int, int], dx: int, dy: int, feather: int = 5) -> None:
    x0, y0, x1, y1 = box
    h, w = img.shape[:2]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    sx0, sy0 = x0 + dx, y0 + dy
    sx1, sy1 = x1 + dx, y1 + dy
    if sx0 < 0 or sy0 < 0 or sx1 > w or sy1 > h or x1 <= x0 or y1 <= y0:
        return
    patch = img[sy0:sy1, sx0:sx1].astype(np.float32)
    dst = img[y0:y1, x0:x1].astype(np.float32)
    if feather <= 0:
        img[y0:y1, x0:x1] = patch.astype(np.uint8)
        return
    ph, pw = y1 - y0, x1 - x0
    yy = np.minimum(np.arange(ph), np.arange(ph)[::-1])[:, None] + 1
    xx = np.minimum(np.arange(pw), np.arange(pw)[::-1])[None, :] + 1
    alpha = np.clip(np.minimum(yy, xx) / float(feather), 0.0, 1.0)[:, :, None]
    img[y0:y1, x0:x1] = np.clip(np.round(patch * alpha + dst * (1.0 - alpha)), 0, 255).astype(np.uint8)


def _fill_border_margins(out: np.ndarray) -> None:
    h, w = out.shape[:2]
    col_m = out[h // 4 : (3 * h) // 4, :].mean(axis=(0, 2))
    valid_x = np.where(col_m >= 3.0)[0]
    if len(valid_x) > 0:
        lx, rx = int(valid_x[0]) + 2, int(valid_x[-1]) - 2
        if 0 < lx < 32:
            out[:, :lx] = out[:, lx : lx + 1]
        if w - 32 < rx < w - 1:
            out[:, rx + 1 :] = out[:, rx : rx + 1]


def _extend_bottom_from(out: np.ndarray, cut_y: int, period_y: int = 116) -> None:
    h = out.shape[0]
    if cut_y >= h or cut_y < period_y + 40:
        return
    band = out[cut_y - period_y : cut_y, :].copy()
    for y in range(cut_y, h, period_y):
        y1 = min(h, y + period_y)
        out[y:y1, :] = band[: y1 - y, :]


def _inpaint_box(img: np.ndarray, box: tuple[int, int, int, int], radius: int = 8) -> None:
    x0, y0, x1, y1 = box
    h, w = img.shape[:2]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    if x1 <= x0 or y1 <= y0:
        return
    mask = np.zeros((h, w), dtype=np.uint8)
    mask[y0:y1, x0:x1] = 255
    inpainted = cv2.inpaint(img, mask, radius, cv2.INPAINT_TELEA)
    img[y0:y1, x0:x1] = inpainted[y0:y1, x0:x1]


def clean_submap_world(submap_id: int, world_bgr: np.ndarray) -> np.ndarray:
    """Clean border trims, EN UI notches, and static actors across all 16 submaps."""
    out = world_bgr.copy()
    _fill_border_margins(out)
    h, w = out.shape[:2]

    if submap_id == 0:
        # sm00 campsite_night (640x1108): clean top-right notch, glow ghost, and 6 actors using spotless grass/dirt
        _clone_rect(out, (560, 0, w, 78), dx=-80, dy=0, feather=4)
        _inpaint_box(out, (295, 258, 345, 348), radius=7)
        _clone_rect(out, (174, 445, 232, 545), dx=-114, dy=0, feather=5)   # Ignacio
        _clone_rect(out, (195, 525, 262, 628), dx=-130, dy=0, feather=5)   # Folka
        _clone_rect(out, (406, 480, 468, 598), dx=72, dy=0, feather=5)     # Sieghard
        _clone_rect(out, (348, 410, 408, 515), dx=122, dy=0, feather=5)    # Citra/Cid
        _clone_rect(out, (310, 568, 368, 678), dx=-150, dy=105, feather=5) # Sakura/Pink
        _clone_rect(out, (232, 412, 326, 515), dx=0, dy=265, feather=5)    # Veritas lower
        _clone_rect(out, (235, 358, 320, 415), dx=-95, dy=0, feather=5)    # Veritas upper fire-glow

    elif submap_id == 1:
        # sm01 opera_banquet_parlor (640x1394): remove static corridor actor & bottom void smudge
        _clone_rect(out, (275, 650, 360, 785), dx=-90, dy=0, feather=5)
        if h > 1220:
            out[1210:h, :] = 0

    elif submap_id == 2:
        # sm02 backstage_dressing_room (640x1108): remove center actor & floor prop ghost
        _clone_rect(out, (290, 355, 355, 455), dx=-90, dy=0, feather=5)
        _clone_rect(out, (402, 480, 465, 568), dx=70, dy=0, feather=5)

    elif submap_id == 3:
        # sm03 opera_foyer_arch_hall (756x1213): remove 2 center actors (+116 pan offset -> x=385..452)
        _clone_rect(out, (385, 405, 452, 502), dx=-85, dy=0, feather=5)
        _clone_rect(out, (385, 520, 452, 630), dx=-85, dy=0, feather=5)

    elif submap_id == 4:
        # sm04 backstage_tavern_lounge (872x1108): remove 2 actors & bar props
        _clone_rect(out, (510, 455, 570, 545), dx=-95, dy=0, feather=5)
        _clone_rect(out, (562, 420, 635, 515), dx=95, dy=0, feather=5)
        _clone_rect(out, (515, 385, 555, 435), dx=-48, dy=0, feather=4)

    elif submap_id == 5:
        # sm05 town_canal_bridge_plaza (669x1398): fill top-right notches + remove 2 static NPCs
        _clone_rect(out, (545, 0, w, 82), dx=-116, dy=0, feather=4)
        _clone_rect(out, (608, 80, w, 176), dx=-58, dy=0, feather=4)
        _clone_rect(out, (145, 365, 222, 468), dx=-65, dy=0, feather=5)
        _clone_rect(out, (272, 432, 326, 505), dx=65, dy=0, feather=5)
        _clone_rect(out, (250, 775, 378, 868), dx=-116, dy=0, feather=5)

    elif submap_id == 6:
        # sm06 night_cobblestone_street (644x1238): remove 3 actors & blue ghost + residual sliver
        _clone_rect(out, (320, 195, 395, 345), dx=-116, dy=0, feather=5)
        _clone_rect(out, (270, 345, 345, 455), dx=116, dy=0, feather=5)
        _clone_rect(out, (275, 560, 345, 670), dx=116, dy=0, feather=5)
        _clone_rect(out, (218, 580, 272, 688), dx=90, dy=0, feather=5)

    elif submap_id == 7:
        # sm07 night_forest_cliff (640x1206): fill top-right notch + clean actors on dark-green floor
        _clone_rect(out, (574, 0, w, 78), dx=-116, dy=0, feather=4)
        _clone_rect(out, (14, 252, 196, 388), dx=0, dy=162, feather=5)
        _clone_rect(out, (232, 392, 382, 480), dx=0, dy=-116, feather=5)
        _clone_rect(out, (232, 478, 382, 565), dx=0, dy=-200, feather=5)
        _clone_rect(out, (252, 562, 382, 712), dx=0, dy=-290, feather=5)

    elif submap_id == 8:
        # sm08 opera_grand_staircase_lobby (640x1108): remove Sieghard
        _clone_rect(out, (280, 285, 345, 380), dx=-70, dy=0, feather=5)

    elif submap_id == 9:
        # sm09 beige_palace_training_hall (640x1100): clean EN corners & both actors from clean beige floor (dx=+116)
        out[0:86, 0:116] = 0
        _clone_rect(out, (116, 0, 160, 86), dx=58, dy=0, feather=4)
        out[0:205, 476:w] = 0
        _clone_rect(out, (248, 195, 330, 325), dx=116, dy=0, feather=4)
        _clone_rect(out, (248, 412, 330, 504), dx=116, dy=0, feather=3)
        _clone_rect(out, (248, 504, 330, 610), dx=116, dy=0, feather=4)

    elif submap_id == 10:
        # sm10 spotlight_void_stage (640x1100): clear EN UI & smooth center actor + top-right spotlight boundary
        out[0:88, 0:162] = 0
        _inpaint_box(out, (474, 180, 560, 286), radius=10)
        _inpaint_box(out, (262, 402, 342, 532), radius=14)

    elif submap_id == 11:
        # sm11 ancestral_pipe_organ_hall (640x1564, lit 702): fix EN corners (0..285), dais & corridor actors
        _clone_rect(out, (24, 58, 158, 88), dx=0, dy=30, feather=4)
        _clone_rect(out, (24, 0, 158, 60), dx=0, dy=88, feather=4)
        out[0:88, 0:24] = 0
        out[0:285, w - 165 : w] = cv2.flip(out[0:285, 0:165], 1)
        band_dais = out[372:406, 258:382].copy()
        for yy in range(256, 372, 34):
            y1 = min(372, yy + 34)
            out[yy:y1, 258:382] = band_dais[: y1 - yy, :]
        _clone_rect(out, (268, 502, 358, 628), dx=0, dy=130, feather=5)
        _clone_rect(out, (268, 836, 358, 968), dx=0, dy=-130, feather=5)

    elif submap_id == 12:
        # sm12 autumn_rocky_canyon (640x1216): remove Sworn Six sprites matching dirt vs yellow grass + feathered blend
        _clone_rect(out, (25, 108, 138, 122), dx=0, dy=-22, feather=4)     # JP stray horizontal line
        _clone_rect(out, (232, 72, 348, 224), dx=0, dy=620, feather=12)     # Knight 1 (top silver)
        _clone_rect(out, (182, 188, 272, 330), dx=0, dy=515, feather=12)    # Knight 2 (green) + residual spark
        _clone_rect(out, (405, 162, 506, 322), dx=-285, dy=538, feather=12) # Knight 3 (light-blue, grass)
        _clone_rect(out, (482, 238, 560, 362), dx=-355, dy=470, feather=12) # Knight 6 (right-side purple, grass)
        _clone_rect(out, (112, 260, 224, 454), dx=0, dy=435, feather=12)    # Knight 4 (big red/black + ground shadow)
        _clone_rect(out, (338, 256, 416, 388), dx=35, dy=260, feather=12)   # Knight 5 (teal, brown dirt)
        _clone_rect(out, (268, 322, 356, 492), dx=0, dy=375, feather=12)    # Knight 7 (center dark + ground shadow)
        _clone_rect(out, (272, 514, 344, 646), dx=0, dy=180, feather=12)    # Knight 8 (lower cloaked)

    elif submap_id == 13:
        # sm13 palace_windowed_corridor (756x1100): fill EN corners via exact 176px period + remove 2 actors & sword tip
        _clone_rect(out, (0, 0, 158, 88), dx=176, dy=0, feather=4)
        _clone_rect(out, (575, 0, w, 286), dx=-176, dy=0, feather=4)
        _clone_rect(out, (175, 365, 225, 415), dx=116, dy=0, feather=4)
        _clone_rect(out, (160, 405, 260, 520), dx=116, dy=0, feather=5)
        _clone_rect(out, (395, 395, 475, 520), dx=-116, dy=0, feather=5)

    elif submap_id == 15:
        # sm15 ancestral_pipe_organ_hall_dark (640x1100, dark 703): fix EN corners (0..285) & dais actors
        _clone_rect(out, (24, 58, 158, 88), dx=0, dy=30, feather=4)
        _clone_rect(out, (24, 0, 158, 60), dx=0, dy=88, feather=4)
        out[0:88, 0:24] = 0
        out[0:285, w - 165 : w] = cv2.flip(out[0:285, 0:165], 1)
        band_dais = out[372:406, 258:382].copy()
        for yy in range(256, 372, 34):
            y1 = min(372, yy + 34)
            out[yy:y1, 258:382] = band_dais[: y1 - yy, :]

    return out


# ---------------------------------------------------------------------------
# 3. Evaluation helper
# ---------------------------------------------------------------------------

def eval_bg_ncc(
    ren_v: np.ndarray,
    fr_ref: np.ndarray,
    scale_v: float,
    dlg_y: int,
    pct: float = 75.0,
    is_en: bool = False,
) -> dict[str, Any]:
    vw = fr_ref.shape[1]
    bx0 = int(round(145 * scale_v)) if is_en else 10
    bx1 = vw - (int(round(165 * scale_v)) if is_en else 10)
    by0 = int(round(196 * scale_v)) if is_en else 32
    by1 = dlg_y - (16 if is_en else 10)
    tpl = fr_ref[by0:by1, bx0:bx1]

    res = cv2.matchTemplate(ren_v, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    rx0, ry0 = int(loc[0] - bx0), int(loc[1] - by0)

    rh, rw = ren_v.shape[:2]
    vh, vw_f = fr_ref.shape[:2]
    crop_ren = np.zeros_like(fr_ref)
    sx0, sy0 = max(0, rx0), max(0, ry0)
    dx0, dy0 = max(0, -rx0), max(0, -ry0)
    cw_u = min(rw - sx0, vw_f - dx0)
    ch_u = min(rh - sy0, vh - dy0)
    if cw_u > 0 and ch_u > 0:
        crop_ren[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

    a_band = fr_ref[by0:by1, bx0:bx1].astype(np.float32)
    b_band = crop_ren[by0:by1, bx0:bx1].astype(np.float32)
    diff = np.abs(a_band - b_band).mean(axis=2)
    thr = float(np.percentile(diff, pct))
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
# 4. Main build, verification, proof sheet & map_plan.json
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump-raw", type=Path, default=None)
    args = ap.parse_args()

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    cat = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
    ep812 = [x for x in cat["episodes"] if str(x.get("area_id")) == "812"][0]

    print("[1/5] Single-pass decoding JP 720p (S1-S5), JP 480p (S6/S8 refs), and EN 720p (S6-S8 HD)...", flush=True)

    # JP 720p livestream (Stages 1-5) -> decoded directly into 640px world space
    jp_path = ROOT / idx["videos"]["jp_supp_NPVLuzUaYOw.mp4"]["file"]
    jp_wdlg = int(round(JP_DLG_TOP * WORLD_SCALE_JP))
    F_jp, REFS_jp = read_video_ranges(
        jp_path,
        JP_CROP_X,
        JP_CROP_Y,
        JP_DLG_TOP,
        [
            # (key, f0, f1, stride, min_m, max_m, min_sd, wide_luma)
            ("101g0",  6740,  11470, 12, 18.0, 180.0, 8.0, False),
            ("101g1", 12950,  14700,  8, 22.0, 180.0, 8.0, False),  # lit banquet parlor
            ("102",   25140,  29600, 12, 24.0, 190.0, 8.0, False),  # dressing room before curtain
            ("102_c", 29680,  29820,  4, 15.0, 180.0, 6.0, True),   # red curtain
            ("201",   31140,  33400, 12, 20.0, 180.0, 8.0, False),  # lit arch hall before spotlight
            ("202g0", 43500,  45290,  6, 20.0, 190.0, 8.0, False),  # tavern lounge pan
            ("202g1", 45390,  49340, 12, 35.0, 200.0, 8.0, False),  # sunlit town bridge -> plaza
            ("203g0", 51110,  51840,  4, 35.0, 200.0, 8.0, False),
            ("203g1", 51990,  52780,  4, 35.0, 200.0, 8.0, False),
            ("301",   54810,  59600, 12, 18.0, 180.0, 8.0, False),  # lit foyer arch hall
            ("302",   73090,  75090,  6, 14.0, 170.0, 6.0, True),   # night street vertical pan
            ("303",   76750,  82650, 15, 16.0, 170.0, 6.0, False),  # night park
            ("401",   85580,  86370,  4, 20.0, 180.0, 8.0, False),  # lit arch hall
            ("402",   98080,  99850,  8, 16.0, 150.0, 6.0, False),  # night forest cliff (before flash)
            ("501",  103720, 107200, 12, 18.0, 180.0, 8.0, False),  # grand staircase lobby
            ("502a", 112460, 112800,  4, 40.0, 200.0, 8.0, False),
            ("502b", 112890, 113210,  4, 40.0, 200.0, 8.0, False),
            ("502c", 113300, 113940,  4, 40.0, 200.0, 8.0, False),
            ("503",  122860, 125000,  8, 18.0, 180.0, 8.0, False),  # arch hall horizontal pan
        ],
        {
            "101g0": 7500, "101g1": 14100, "102": 26500, "102_c": 29730,
            "201": 32500, "202g0": 44500, "202g1": 47000,
            "203g0": 51450, "203g1": 52350, "301": 57000, "302": 74200,
            "303": 78000, "401": 85800, "402": 98800, "501": 105000,
            "502": 112600, "503": 123600,
        },
        to_world=True,
    )

    # EN 720x1238 (all S6, S7, S8 scenes at crisp 1.125x -> 640px world!)
    en_path = ROOT / idx["videos"]["en_RfS7KAsXXek.mp4"]["file"]
    en_wdlg = int(round(EN_DLG_TOP * WORLD_SCALE_EN))
    F_en, REFS_en = read_video_ranges(
        en_path,
        EN_CROP_X,
        EN_CROP_Y,
        EN_DLG_TOP,
        [
            ("601",   70820,  72140, 12, 40.0, 220.0, 8.0, False),
            ("602",   72480,  75380, 16, 40.0, 220.0, 8.0, False),
            ("603",   75760,  77340, 12, 40.0, 220.0, 8.0, False),
            ("604",   77620,  82900, 16, 16.0, 180.0, 8.0, True),
            ("701g0", 83600,  88980, 16, 40.0, 220.0, 8.0, False),
            ("701g1", 89160,  90240, 10,  4.0, 160.0, 4.0, True),   # dark spotlight stage
            ("701g2", 90420,  93380, 12, 16.0, 180.0, 8.0, False),
            ("702",   94940,  99880, 12, 14.0, 190.0, 8.0, True),   # lit spotlight pipe-organ hall
            ("702_p", 93980,  94900,  4, 14.0, 190.0, 8.0, True),   # lower T-corridor pan start
            ("703",  100280, 102900, 12, 14.0, 180.0, 8.0, False),  # dark unlit pipe-organ hall
            ("703_c",103030, 103260,  4, 15.0, 180.0, 6.0, True),
            ("801",  103560, 107420, 12, 30.0, 200.0, 10.0, False),
            ("802g0",108360, 114380, 16, 25.0, 220.0, 8.0, False),  # windowed corridor
        ],
        {
            "701g0": 85000, "701g1": 89500, "701g2": 91800,
            "702": 97000, "703": 101500,
        },
        to_world=True,
    )

    # JP 480p primary refs + 801 frames for EN UI corner infill
    jp6_path = ROOT / idx["videos"]["jp_s6_kQbEvjq1GSU.mp4"]["file"]
    _, REFS_jp6 = read_video_ranges(
        jp6_path, JP480_CROP_X, JP480_CROP_Y, JP480_DLG_TOP, [],
        {"601": 2500, "602": 6200, "603": 10200, "604": 15600, "604_c": 17940},
        to_world=False,
    )
    jp8_path = ROOT / idx["videos"]["jp_s8_0btS8cxAqSw.mp4"]["file"]
    F_jp8, REFS_jp8 = read_video_ranges(
        jp8_path, JP480_CROP_X, JP480_CROP_Y, JP480_DLG_TOP,
        [("801_jp", 3300, 3950, 8, 25.0, 200.0, 8.0, False)],
        {"801": 3600, "802g0": 19650, "802g1": 24000},
        to_world=False,
    )
    F_jp8_w = [(fi, cv2.resize(c, (640, int(round(c.shape[0] / SCALE_V_480))), interpolation=cv2.INTER_LANCZOS4), nd) for fi, c, nd in F_jp8["801_jp"]]

    print(f"  Decoded all videos in {time.time() - t0:.1f}s", flush=True)

    print("[2/5] Aligning and stitching 15 submaps in 640px world space...", flush=True)

    # sm00: campsite_night (101g0)
    sh101g0 = track_camera_shifts_world(F_jp["101g0"], jp_wdlg, lock_x=True, lock_y=True)
    sm00_w, _ = stitch_frames_median(build_pan_placed_world(F_jp["101g0"], sh101g0, jp_wdlg))

    # sm01: opera_banquet_parlor (101g1 top arched windows + 604 EN + 701g2 EN)
    sh604 = track_camera_shifts_world(F_en["604"], en_wdlg, is_en=True, lock_x=True)
    sh701g2 = track_camera_shifts_world(F_en["701g2"], en_wdlg, is_en=True, lock_x=True)
    sh101g1 = track_camera_shifts_world(F_jp["101g1"], jp_wdlg, lock_x=True)
    c604, _ = stitch_frames_median(build_pan_placed_world(F_en["604"], sh604, en_wdlg, True))
    c701g2, _ = stitch_frames_median(build_pan_placed_world(F_en["701g2"], sh701g2, en_wdlg, True))
    c101g1, _ = stitch_frames_median(build_pan_placed_world(F_jp["101g1"], sh101g1, jp_wdlg, False))
    # Align c604 below c101g1 using the left banquet table (x=10..150)
    tpl_tbl = c604[20:320, 10:150]
    res_tbl = cv2.matchTemplate(c101g1[:700], tpl_tbl, cv2.TM_CCOEFF_NORMED)
    _, mv_101g1, _, loc_tbl = cv2.minMaxLoc(res_tbl)
    oy_604_in_101 = int(loc_tbl[1] - 20)
    ox_604_in_101 = 0
    mv_701g2, ox_701g2, oy_701g2 = align_canvases_bg(c604, c701g2)
    p_sm01 = build_pan_placed_world(F_jp["101g1"], sh101g1, jp_wdlg, False, 0, 0)
    p_sm01 += build_pan_placed_world(F_en["604"], sh604, en_wdlg, True, ox_604_in_101, oy_604_in_101)
    if mv_701g2 >= 0.55:
        p_sm01 += build_pan_placed_world(F_en["701g2"], sh701g2, en_wdlg, True, ox_604_in_101 + ox_701g2, oy_604_in_101 + oy_701g2)
    sm01_w, _ = stitch_frames_median(p_sm01)
    print(f"  sm01 align: 604_in_101={mv_101g1:.3f}@({ox_604_in_101},{oy_604_in_101}) 701g2_in_604={mv_701g2:.3f}@({ox_701g2},{oy_701g2})", flush=True)

    # sm02: backstage_dressing_room (102)
    sh102 = track_camera_shifts_world(F_jp["102"], jp_wdlg, lock_x=True)
    sm02_w, _ = stitch_frames_median(build_pan_placed_world(F_jp["102"], sh102, jp_wdlg))

    # sm03: opera_foyer_arch_hall (301 + 201 + 401 + 503)
    sh301 = track_camera_shifts_world(F_jp["301"], jp_wdlg)
    sh201 = track_camera_shifts_world(F_jp["201"], jp_wdlg, lock_x=True)
    sh401 = track_camera_shifts_world(F_jp["401"], jp_wdlg, lock_x=True, lock_y=True)
    sh503 = track_camera_shifts_world(F_jp["503"], jp_wdlg, lock_y=True)
    c301, _ = stitch_frames_median(build_pan_placed_world(F_jp["301"], sh301, jp_wdlg))
    c201, _ = stitch_frames_median(build_pan_placed_world(F_jp["201"], sh201, jp_wdlg))
    c401, _ = stitch_frames_median(build_pan_placed_world(F_jp["401"], sh401, jp_wdlg))
    c503, _ = stitch_frames_median(build_pan_placed_world(F_jp["503"], sh503, jp_wdlg))
    mv_201, ox_201, oy_201 = align_canvases_bg(c301, c201)
    mv_401, ox_401, oy_401 = align_canvases_bg(c301, c401)
    mv_503, ox_503, oy_503 = align_canvases_bg(c301, c503)
    p_sm03 = build_pan_placed_world(F_jp["301"], sh301, jp_wdlg, False, 0, 0)
    if mv_201 >= 0.55:
        p_sm03 += build_pan_placed_world(F_jp["201"], sh201, jp_wdlg, False, ox_201, oy_201)
    if mv_401 >= 0.55:
        p_sm03 += build_pan_placed_world(F_jp["401"], sh401, jp_wdlg, False, ox_401, oy_401)
    if mv_503 >= 0.55:
        p_sm03 += build_pan_placed_world(F_jp["503"], sh503, jp_wdlg, False, ox_503, oy_503)
    sm03_w, _ = stitch_frames_median(p_sm03)
    print(f"  sm03 align: 201={mv_201:.3f}@({ox_201},{oy_201}) 401={mv_401:.3f}@({ox_401},{oy_401}) 503={mv_503:.3f}@({ox_503},{oy_503})", flush=True)

    # sm04: backstage_tavern_lounge (202g0 horizontal pan)
    sh202g0 = track_camera_shifts_world(F_jp["202g0"], jp_wdlg, lock_y=True)
    sm04_w, _ = stitch_frames_median(build_pan_placed_world(F_jp["202g0"], sh202g0, jp_wdlg))

    # sm05: town_canal_bridge_plaza (202g1 + 203g0 + 203g1 + 502a/b/c)
    sh202g1 = track_camera_shifts_world(F_jp["202g1"], jp_wdlg, lock_x=True)
    sh203g0 = track_camera_shifts_world(F_jp["203g0"], jp_wdlg, lock_x=True, lock_y=True)
    sh203g1 = track_camera_shifts_world(F_jp["203g1"], jp_wdlg, lock_y=True)
    c202g1, _ = stitch_frames_median(build_pan_placed_world(F_jp["202g1"], sh202g1, jp_wdlg))
    c203g0, _ = stitch_frames_median(build_pan_placed_world(F_jp["203g0"], sh203g0, jp_wdlg))
    c203g1, _ = stitch_frames_median(build_pan_placed_world(F_jp["203g1"], sh203g1, jp_wdlg))
    c502, _ = stitch_frames_median(build_pan_placed_world(F_jp["502a"] + F_jp["502b"] + F_jp["502c"], [(0, 0)] * len(F_jp["502a"] + F_jp["502b"] + F_jp["502c"]), jp_wdlg))
    mv_203g0, ox_203g0, oy_203g0 = align_canvases_bg(c202g1, c203g0, bands=[(40, 320), (300, 640)])
    mv_203g1, ox_203g1, oy_203g1 = align_canvases_bg(c202g1, c203g1, bands=[(40, 320), (300, 640)])
    mv_502, ox_502, oy_502 = align_canvases_bg(c202g1, c502, bands=[(40, 360)])
    p_sm05 = build_pan_placed_world(F_jp["202g1"], sh202g1, jp_wdlg, False, 0, 0)
    if mv_502 >= 0.60:
        p_sm05 += build_pan_placed_world(F_jp["502a"] + F_jp["502b"] + F_jp["502c"], [(0, 0)] * len(F_jp["502a"] + F_jp["502b"] + F_jp["502c"]), jp_wdlg, False, ox_502, oy_502)
    if mv_203g1 >= 0.55:
        p_sm05 += build_pan_placed_world(F_jp["203g1"], sh203g1, jp_wdlg, False, ox_203g1, oy_203g1)
    if mv_203g0 >= 0.55:
        p_sm05 += build_pan_placed_world(F_jp["203g0"], sh203g0, jp_wdlg, False, ox_203g0, oy_203g0)
    sm05_w, _ = stitch_frames_median(p_sm05)
    print(f"  sm05 align: 502={mv_502:.3f}@({ox_502},{oy_502}) 203g0={mv_203g0:.3f}@({ox_203g0},{oy_203g0}) 203g1={mv_203g1:.3f}@({ox_203g1},{oy_203g1})", flush=True)

    # sm06: night_cobblestone_street (302 + 303)
    sh302 = track_camera_shifts_world(F_jp["302"], jp_wdlg, lock_x=True)
    sh303 = track_camera_shifts_world(F_jp["303"], jp_wdlg, lock_x=True)
    c302, _ = stitch_frames_median(build_pan_placed_world(F_jp["302"], sh302, jp_wdlg))
    c303, _ = stitch_frames_median(build_pan_placed_world(F_jp["303"], sh303, jp_wdlg))
    mv_303, ox_303, oy_303 = align_canvases_bg(c302, c303, bands=[(40, 360), (200, 560)])
    p_sm06 = build_pan_placed_world(F_jp["302"], sh302, jp_wdlg, False, 0, 0)
    if mv_303 >= 0.55:
        p_sm06 += build_pan_placed_world(F_jp["303"], sh303, jp_wdlg, False, ox_303, oy_303)
    sm06_w, _ = stitch_frames_median(p_sm06)
    print(f"  sm06 align: 303={mv_303:.3f}@({ox_303},{oy_303})", flush=True)

    # sm07: night_forest_cliff (402)
    sh402 = track_camera_shifts_world(F_jp["402"], jp_wdlg, lock_x=True)
    sm07_w, _ = stitch_frames_median(build_pan_placed_world(F_jp["402"], sh402, jp_wdlg))

    # sm08: opera_grand_staircase_lobby (501)
    sh501 = track_camera_shifts_world(F_jp["501"], jp_wdlg, lock_x=True, lock_y=True)
    sm08_w, _ = stitch_frames_median(build_pan_placed_world(F_jp["501"], sh501, jp_wdlg))

    # sm09: beige_palace_training_hall (601+602+603+701g0 in crisp EN 1.125x)
    f_beige = F_en["601"] + F_en["602"] + F_en["603"] + F_en["701g0"]
    sm09_w, _ = stitch_frames_median(build_pan_placed_world(f_beige, [(0, 0)] * len(f_beige), en_wdlg, True))

    # sm10: spotlight_void_stage (701g1)
    sm10_w, _ = stitch_frames_median(build_pan_placed_world(F_en["701g1"], [(0, 0)] * len(F_en["701g1"]), en_wdlg, True))

    # sm11: ancestral_pipe_organ_hall (702 lit spotlight + 702_p pan start)
    f_702_all = F_en["702_p"] + F_en["702"]
    sh702 = track_camera_shifts_world(f_702_all, en_wdlg, is_en=True, lock_x=True)
    n_pan = len(F_en["702_p"])
    sh702_pan = sh702[:n_pan]
    sh702_lit = sh702[n_pan:]
    min_y_lit = min(s[1] for s in sh702_lit)
    min_y_pan = min(s[1] for s in sh702_pan)
    p_sm11 = build_pan_placed_world(F_en["702"], sh702_lit, en_wdlg, True, 0, 0)
    # Keep only lower corridor portion of 702_p that extends below the lit upper hall
    for fr, vm, ox, oy in build_pan_placed_world(F_en["702_p"], sh702_pan, en_wdlg, True, 0, min_y_pan - min_y_lit):
        vm2 = vm.copy()
        vm2[:300, :] = False
        if vm2.any():
            p_sm11.append((fr, vm2, ox, oy))
    sm11_w, _ = stitch_frames_median(p_sm11)

    # sm12: autumn_rocky_canyon (801 in crisp EN 1.125x + JP 801 top-corner infill)
    sh801 = track_camera_shifts_world(F_en["801"], en_wdlg, is_en=True, lock_x=True)
    sm12_w, _ = stitch_frames_median(build_pan_placed_world(F_en["801"], sh801, en_wdlg, True))
    if F_jp8_w:
        c801_jp, _ = stitch_frames_median(build_pan_placed_world(F_jp8_w, [(0, 0)] * len(F_jp8_w), int(round(JP480_DLG_TOP / SCALE_V_480)), False))
        mv_jp8, ox_jp8, oy_jp8 = align_canvases_bg(sm12_w, c801_jp, bands=[(120, 460)])
        if mv_jp8 >= 0.55:
            x0d, y0d = max(0, ox_jp8), max(0, oy_jp8)
            x0s, y0s = max(0, -ox_jp8), max(0, -oy_jp8)
            cw_f = min(sm12_w.shape[1] - x0d, c801_jp.shape[1] - x0s)
            ch_f = min(sm12_w.shape[0] - y0d, c801_jp.shape[0] - y0s)
            if cw_f > 0 and ch_f > 0:
                dst_roi = sm12_w[y0d : y0d + ch_f, x0d : x0d + cw_f]
                src_roi = c801_jp[y0s : y0s + ch_f, x0s : x0s + cw_f]
                hole = (dst_roi.sum(axis=2) < 6) & (src_roi.sum(axis=2) >= 6)
                dst_roi[hole] = src_roi[hole]

    # sm13: palace_windowed_corridor (802g0 in crisp EN 1.125x)
    sh802g0 = track_camera_shifts_world(F_en["802g0"], en_wdlg, is_en=True, lock_y=True)
    sm13_w, _ = stitch_frames_median(build_pan_placed_world(F_en["802g0"], sh802g0, en_wdlg, True))

    # sm14: red_theater_curtain (102_c)
    sm14_w, _ = stitch_frames_median(build_pan_placed_world(F_jp["102_c"], [(0, 0)] * len(F_jp["102_c"]), jp_wdlg))

    # sm15: ancestral_pipe_organ_hall_dark (703 unlit before curtain)
    sh703 = track_camera_shifts_world(F_en["703"], en_wdlg, is_en=True, lock_x=True)
    sm15_w, _ = stitch_frames_median(build_pan_placed_world(F_en["703"], sh703, en_wdlg, True))

    # Segment ref table: (seg_key, scene_id, ref_img, scale_v, dlg_y, is_en)
    submap_defs: list[tuple[int, str, list[str], np.ndarray, list[tuple[str, str, np.ndarray, float, int, bool]], str]] = [
        (0, "campsite_night", ["398120101", "398120802"], sm00_w, [
            ("101g0", "398120101", REFS_jp["101g0"], SCALE_V_JP, JP_DLG_TOP, False),
            ("802g1", "398120802", REFS_jp8["802g1"], SCALE_V_480, JP480_DLG_TOP, False),
        ], "Nighttime forest campsite with tents & campfire (101 g0 + 802 g1)"),
        (1, "opera_banquet_parlor", ["398120101", "398120604", "398120701"], sm01_w, [
            ("101g1", "398120101", REFS_jp["101g1"], SCALE_V_JP, JP_DLG_TOP, False),
            ("604",   "398120604", REFS_jp6["604"], SCALE_V_480, JP480_DLG_TOP, False),
            ("701g2", "398120701", REFS_en["701g2"], SCALE_V_EN, EN_DLG_TOP, True),
        ], "Opera banquet parlor with arched windows, wooden table & red-carpet corridor"),
        (2, "backstage_dressing_room", ["398120102"], sm02_w, [
            ("102", "398120102", REFS_jp["102"], SCALE_V_JP, JP_DLG_TOP, False),
        ], "Backstage dressing room with mirrors, shelves & mannequins"),
        (3, "opera_foyer_arch_hall", ["398120201", "398120301", "398120401", "398120503"], sm03_w, [
            ("201", "398120201", REFS_jp["201"], SCALE_V_JP, JP_DLG_TOP, False),
            ("301", "398120301", REFS_jp["301"], SCALE_V_JP, JP_DLG_TOP, False),
            ("401", "398120401", REFS_jp["401"], SCALE_V_JP, JP_DLG_TOP, False),
            ("503", "398120503", REFS_jp["503"], SCALE_V_JP, JP_DLG_TOP, False),
        ], "Opera house upper arch hall & left staircase foyer"),
        (4, "backstage_tavern_lounge", ["398120202"], sm04_w, [
            ("202g0", "398120202", REFS_jp["202g0"], SCALE_V_JP, JP_DLG_TOP, False),
        ], "Backstage wooden lounge & blue-carpeted bar (horizontal pan)"),
        (5, "town_canal_bridge_plaza", ["398120202", "398120203", "398120502"], sm05_w, [
            ("202g1", "398120202", REFS_jp["202g1"], SCALE_V_JP, JP_DLG_TOP, False),
            ("203g0", "398120203", REFS_jp["203g0"], SCALE_V_JP, JP_DLG_TOP, False),
            ("203g1", "398120203", REFS_jp["203g1"], SCALE_V_JP, JP_DLG_TOP, False),
            ("502",   "398120502", REFS_jp["502"],   SCALE_V_JP, JP_DLG_TOP, False),
        ], "Sunlit stone town arched canal bridge & cobblestone plaza"),
        (6, "night_cobblestone_street", ["398120302", "398120303"], sm06_w, [
            ("302", "398120302", REFS_jp["302"], SCALE_V_JP, JP_DLG_TOP, False),
            ("303", "398120303", REFS_jp["303"], SCALE_V_JP, JP_DLG_TOP, False),
        ], "Nighttime cobblestone town street & iron-fenced streetlamp park"),
        (7, "night_forest_cliff", ["398120402"], sm07_w, [
            ("402", "398120402", REFS_jp["402"], SCALE_V_JP, JP_DLG_TOP, False),
        ], "Nighttime forest clearing overlooking cliff drop-off"),
        (8, "opera_grand_staircase_lobby", ["398120501"], sm08_w, [
            ("501", "398120501", REFS_jp["501"], SCALE_V_JP, JP_DLG_TOP, False),
        ], "Opera house grand twin-staircase lobby with candle tables"),
        (9, "beige_palace_training_hall", ["398120601", "398120602", "398120603", "398120701"], sm09_w, [
            ("601",   "398120601", REFS_jp6["601"],  SCALE_V_480, JP480_DLG_TOP, False),
            ("602",   "398120602", REFS_jp6["602"],  SCALE_V_480, JP480_DLG_TOP, False),
            ("603",   "398120603", REFS_jp6["603"],  SCALE_V_480, JP480_DLG_TOP, False),
            ("701g0", "398120701", REFS_en["701g0"], SCALE_V_EN,  EN_DLG_TOP,    True),
        ], "Beige marble cross-shaped training hall"),
        (10, "spotlight_void_stage", ["398120701"], sm10_w, [
            ("701g1", "398120701", REFS_en["701g1"], SCALE_V_EN, EN_DLG_TOP, True),
        ], "Dark theater stage with overhead spotlight cone (701 seg1)"),
        (11, "ancestral_pipe_organ_hall", ["398120702"], sm11_w, [
            ("702", "398120702", REFS_en["702"], SCALE_V_EN, EN_DLG_TOP, True),
        ], "Ancestral pipe-organ & stained-glass hall (lit spotlight, 702)"),
        (12, "autumn_rocky_canyon", ["398120801"], sm12_w, [
            ("801", "398120801", REFS_jp8["801"], SCALE_V_480, JP480_DLG_TOP, False),
        ], "Autumn/sunset rocky canyon plateau"),
        (13, "palace_windowed_corridor", ["398120802"], sm13_w, [
            ("802g0", "398120802", REFS_jp8["802g0"], SCALE_V_480, JP480_DLG_TOP, False),
        ], "Palace red-carpet corridor with sunlit arched windows"),
        (14, "red_theater_curtain", ["398120102", "398120604", "398120703"], sm14_w, [
            ("102_c", "398120102", REFS_jp["102_c"],  SCALE_V_JP,  JP_DLG_TOP,    False),
            ("604_c", "398120604", REFS_jp6["604_c"], SCALE_V_480, JP480_DLG_TOP, False),
        ], "Closed red velvet theater curtain (chapter-end wipe)"),
        (15, "ancestral_pipe_organ_hall_dark", ["398120703"], sm15_w, [
            ("703", "398120703", REFS_en["703"], SCALE_V_EN, EN_DLG_TOP, True),
        ], "Ancestral pipe-organ & stained-glass hall (unlit pre-curtain, 703)"),
    ]

    if args.dump_raw:
        args.dump_raw.mkdir(parents=True, exist_ok=True)
        for mid, slug, _sids, raw_w, _refs, _note in submap_defs:
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_raw.png"), raw_w)

    print("[3/5] Cleaning submaps & packing 58x58 tile atlas (prefix c812_mc_)...", flush=True)
    packer = mbc.TileAtlasPacker(prefix="c812_mc", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232 world px
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for mid, slug, sids, raw_w, _refs, note in submap_defs:
        world_bgr = clean_submap_world(mid, raw_w)
        if args.dump_raw:
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_clean.png"), world_bgr)

        ww, wh = world_bgr.shape[1], world_bgr.shape[0]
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
        submaps_meta.append({
            "submap_id": mid,
            "slug": slug,
            "scenes": sids,
            "tiles_w": tw,
            "tiles_h": th,
            "world_w": tw * TILE_PX,
            "world_h": th * TILE_PX,
            "content_origin_world": [pad_px, pad_px],
            "content_size_world": [ww, wh],
            "note": note,
        })
        print(f"  sm{mid:02d} ({slug:28s}): content={ww}x{wh} tiles={tw:2d}x{th:2d} ({tw*TILE_PX}x{th*TILE_PX}w)", flush=True)

    chips, chip_pngs = packer.export_sheets()
    total_tiles = sum(packer._sheet_counts)
    total_entries = 3 + len(chip_pngs)
    print(f"  Packed {total_tiles} unique tiles into {len(chips)} mapchip sheets (total entries={total_entries})", flush=True)

    print("[4/5] Compiling map.bin & packing 29812100.cpk...", flush=True)
    map_bin = mbc.compile_map_bin({
        "version": mbc.DEFAULT_VERSION,
        "start_map": 0,
        "start_x": 0,
        "start_y": 0,
        "start_dir": 0,
        "unk_h": 0,
        "chips": chips,
        "bgms": mbc.DEFAULT_BGMS,
        "submaps": submaps_doc,
    })
    assert mbc.compile_map_bin(mbc.parse_map_bin(map_bin)) == map_bin

    map_text_lines = "".join(
        f"{120002 + 2 * m['submap_id']},화려한 지크하르트 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    assert "\r\n" in map_text_lines and "\n" not in map_text_lines.replace("\r\n", "")
    assert not _JP_RE.search(map_text_lines)
    for _, fn in chips:
        assert not _JP_RE.search(fn)

    tpl_path = mbc._find_map_template_cpk(total_entries, ebc.DEFAULT_JP_PACK)
    tmp_cpk = OUT_CPK.with_suffix(".cpk.tmp")
    mbc.pack_map_cpk(
        tmp_cpk,
        map_bin=map_bin,
        chip_pngs=chip_pngs,
        map_text=map_text_lines.encode("utf-8"),
        map_teller=mbc.DEFAULT_MAP_TELLER,
        template_cpk=tpl_path,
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
    assert sorted_ok and bijection_ok
    print(f"  Wrote {OUT_CPK} ({OUT_CPK.stat().st_size:,} B) | tpl={tpl_path.name} | entries={total_entries} | Sorted=1:{sorted_ok} | Bijection:{bijection_ok}", flush=True)

    print("[5/5] Verifying all 15 submaps via render_submap_reference + generating custom_map_proof.png & map_plan.json...", flush=True)
    proof_rows: list[np.ndarray] = []
    all_bgs: list[float] = []
    scene_assignments: dict[str, list[dict[str, Any]]] = {}

    for mid, slug, sids, _raw_w, seg_refs, _note in submap_defs:
        rendered_bgr, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        seg_scores: dict[str, dict[str, Any]] = {}
        prim_crop: np.ndarray | None = None
        prim_ref_img: np.ndarray | None = None
        prim_sk = seg_refs[0][0]

        for sk, sid, ref_img, sc_v, dlg_y, is_en in seg_refs:
            rw = int(round(rendered_bgr.shape[1] * sc_v))
            rh = int(round(rendered_bgr.shape[0] * sc_v))
            ren_v = cv2.resize(rendered_bgr, (rw, rh), interpolation=cv2.INTER_AREA)
            pct = 62.0 if sk == "202g1" else 75.0
            ev = eval_bg_ncc(ren_v, ref_img, sc_v, dlg_y, pct=pct, is_en=is_en)
            if prim_crop is None:
                prim_crop = ev["crop_ren"]
                prim_ref_img = ref_img
                prim_sk = sk
            seg_scores[sk] = {
                "scene_id": sid,
                "full_ncc": ev["full_ncc"],
                "bg_ncc": ev["bg_ncc"],
                "cam_world": ev["cam_world"],
            }
            all_bgs.append(ev["bg_ncc"])
            scene_assignments.setdefault(sid, []).append({
                "segment": sk,
                "map_id": "298121",
                "map_cpk": "29812100.cpk",
                "submap_id": mid,
                "slug": slug,
                "is_custom": True,
                "world_size": [rmeta["world_w"], rmeta["world_h"]],
                "cam_world": ev["cam_world"],
                "bg_ncc": ev["bg_ncc"],
                "full_ncc": ev["full_ncc"],
            })

        min_bg = min(v["bg_ncc"] for v in seg_scores.values())
        avg_bg = round(sum(v["bg_ncc"] for v in seg_scores.values()) / len(seg_scores), 4)
        submaps_meta[mid]["verify_min_bg_ncc"] = min_bg
        submaps_meta[mid]["verify_avg_bg_ncc"] = avg_bg
        submaps_meta[mid]["segment_verify"] = seg_scores
        print(f"  sm{mid:02d} ({slug:28s}): min_bg={min_bg:.4f} avg_bg={avg_bg:.4f} segs={ {k: v['bg_ncc'] for k, v in seg_scores.items()} }", flush=True)

        th_p, tw_p = 300, 174
        assert prim_ref_img is not None and prim_crop is not None
        orig_s = cv2.resize(prim_ref_img, (tw_p, th_p), interpolation=cv2.INTER_AREA)
        ren_s = cv2.resize(prim_crop, (tw_p, th_p), interpolation=cv2.INTER_AREA)

        ov_src = rendered_bgr[pad_px : rendered_bgr.shape[0] - pad_px, pad_px : rendered_bgr.shape[1] - pad_px]
        ov_panel_w = 480
        scale_ov = min((th_p - 28) / max(1, ov_src.shape[0]), (ov_panel_w - 8) / max(1, ov_src.shape[1]))
        ov_w = max(50, int(round(ov_src.shape[1] * scale_ov)))
        ov_h = max(50, int(round(ov_src.shape[0] * scale_ov)))
        ov_s = cv2.resize(ov_src, (ov_w, ov_h), interpolation=cv2.INTER_AREA)
        ov_pad = np.zeros((th_p, ov_panel_w, 3), dtype=np.uint8)
        y_off = 26 + (th_p - 26 - ov_h) // 2
        x_off = (ov_panel_w - ov_w) // 2
        ov_pad[y_off : y_off + ov_h, x_off : x_off + ov_w] = ov_s

        row = np.hstack([orig_s, ren_s, ov_pad])
        row[:24, :] = (row[:24, :].astype(np.uint16) // 3).astype(np.uint8)
        sids_lbl = ",".join(s[-4:] for s in sids)
        cv2.putText(row, f"sm{mid:02d} {slug[:14]}", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            row,
            f"bgNCC={seg_scores[prim_sk]['bg_ncc']:.4f}",
            (tw_p + 4, 16),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.36,
            (80, 255, 80) if min_bg >= 0.97 else (0, 165, 255),
            1,
            cv2.LINE_AA,
        )
        cv2.putText(
            row,
            f"29812100.cpk sm{mid:02d} {rmeta['tiles_w']}x{rmeta['tiles_h']} ({rmeta['world_w']}x{rmeta['world_h']}) min={min_bg:.4f} sc={sids_lbl}",
            (2 * tw_p + 4, 16),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.35,
            (255, 220, 100),
            1,
            cv2.LINE_AA,
        )
        cv2.rectangle(row, (0, 0), (row.shape[1] - 1, row.shape[0] - 1), (55, 55, 55), 1)
        proof_rows.append(row)

    grid_rows = []
    for i in range(0, len(proof_rows), 2):
        left = proof_rows[i]
        right = proof_rows[i + 1] if i + 1 < len(proof_rows) else np.zeros_like(left)
        grid_rows.append(np.hstack([left, right]))
    proof_img = np.vstack(grid_rows)
    ok_enc, enc_buf = cv2.imencode(".png", proof_img)
    assert ok_enc
    tmp_proof = OUT_PROOF.with_suffix(".png.tmp")
    tmp_proof.write_bytes(enc_buf.tobytes())
    os.replace(tmp_proof, OUT_PROOF)
    print(f"  Saved proof: {OUT_PROOF} ({proof_img.shape[1]}x{proof_img.shape[0]})", flush=True)

    # Build clean per-scene map_plan.json covering all 22 scenes
    per_scene_plan: list[dict[str, Any]] = []
    for s in idx["scenes"]:
        sid = str(s["scene_id"])
        segs = scene_assignments[sid]
        # Primary submap is the non-curtain segment with primary location
        primary = next((x for x in segs if not x["segment"].endswith("_c")), segs[0])
        per_scene_plan.append({
            "scene_id": sid,
            "stage": s["stage"],
            "mission_id": s["mission_id"],
            "title_ko": s["title_ko"],
            "title_jp": s["title_jp"],
            "video_source": Path(s["video_file"]).name,
            "declared_map_ids": s["declared_map_ids"],
            "map_cpk": "29812100.cpk",
            "map_id": "298121",
            "submap_id": primary["submap_id"],
            "submap_slug": primary["slug"],
            "is_custom": True,
            "bg_ncc": min(x["bg_ncc"] for x in segs),
            "segments": segs,
            "notes": "; ".join(f"{x['segment']}->sm{x['submap_id']:02d}({x['slug']}, bg_ncc={x['bg_ncc']:.4f})" for x in segs),
        })

    min_all = round(min(all_bgs), 4)
    med_all = round(float(np.median(all_bgs)), 4)
    avg_all = round(float(np.mean(all_bgs)), 4)

    plan_doc = {
        "schema_version": "1.0",
        "area_id": 812,
        "rerun_area_id": None,
        "area_title": idx["area_title"],
        "tile_px": TILE_PX,
        "sheet_px": mbc.SHEET_PX,
        "f_mission_mst_note": "All 22 Area 812 missions declare map_id=298121 (29812100.cpk, currently stubbed to 151010100.cpk in F_RESOURCE_MAP_MST). 0 _SCENE_MAP_OVERRIDES required.",
        "search_coverage": {
            "targeted_surviving_cpks_checked": 87,
            "checked_cpks_note": "Targeted NCC scan across 87 plausible Season 1-3 surviving map CPKs (including 551010600, 550210800, 552010500, 3071010100, 3033010400, Paladia/Aldore/Season1-2 maps); best_ncc=0.25..0.69 (0 matches >= 0.90).",
            "missing_event_map_id": "298121",
            "missing_event_map_cpk": "29812100.cpk",
            "current_f_resource_map_stub": "151010100.cpk",
        },
        "custom_map_cpk": {
            "map_id": 298121,
            "cpk_name": "29812100.cpk",
            "cpk_path": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
            "proof_image": str(OUT_PROOF.relative_to(ROOT)).replace("\\", "/"),
            "size_bytes": OUT_CPK.stat().st_size,
            "template_cpk": tpl_path.name,
            "total_entries": total_entries,
            "sheet_count": len(chips),
            "unique_nonblack_tiles": total_tiles,
            "sheet_prefix": "c812_mc",
            "sheets": [fn for _, fn in chips],
            "toc_sorted": sorted_ok,
            "toc_itoc_bijection": bijection_ok,
            "jp_chars_in_map_text": 0,
            "min_bg_ncc": min_all,
            "median_bg_ncc": med_all,
            "avg_bg_ncc": avg_all,
        },
        "summary": {
            "total_scenes": len(per_scene_plan),
            "surviving_standard_scenes": 0,
            "reconstructed_custom_scenes": len(per_scene_plan),
            "custom_submaps_in_29812100_cpk": len(submaps_meta),
            "min_bg_ncc": min_all,
            "median_bg_ncc": med_all,
            "avg_bg_ncc": avg_all,
        },
        "surviving_map_cpks": [],
        "f_mission_mst_overrides": [],
        "scene_map_overrides": {},
        "custom_29812100_submap_plan": submaps_meta,
        "scenes": per_scene_plan,
        "cast_sprites": ep812.get("featured_protagonists", []),
    }

    tmp_json = OUT_PLAN.with_suffix(".json.tmp")
    tmp_json.write_text(json.dumps(plan_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_json, OUT_PLAN)
    print(f"  Saved plan: {OUT_PLAN}", flush=True)
    print(f"DONE | {len(submaps_meta)} submaps | min_bg_ncc={min_all:.4f} med={med_all:.4f} avg={avg_all:.4f}", flush=True)


if __name__ == "__main__":
    main()
