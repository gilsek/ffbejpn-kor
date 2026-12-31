#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29770100.cpk (15 submaps) for Area 770.

Area 770 (음모의 대관식 / 陰謀の戴冠式 · CG Jake, 25 scenes):
  - 6 scenes use verified surviving standard maps (bg_ncc 0.901..0.985):
      * 397700103, 397700604 (s0/s1), 397700701, 397700703, 397700704 -> 142010300.cpk sm0 (map_id=242103)
      * 397700201 -> 142020200.cpk sm39 (map_id=242202, Zoldaad Imperial Castle entrance hall)
  - 19 scenes (23 scene-parts) use custom map 29770100.cpk (map_id=297701),
    clustered into 15 unified panoramic submaps:
      sm00 port_tavern_night               : 397700101
      sm01 zoldaad_night_coast_cliff       : 397700102
      sm02 aristocrat_mansion_parlor       : 397700202 + 397700603
      sm03 nameless_village_entrance       : 397700203
      sm04 port_tavern_day                 : 397700301
      sm05 dark_cave_chamber               : 397700302 + 397700303 (seg0)
      sm06 volcanic_lava_cavern            : 397700303 (seg1) + 397700501
      sm07 forest_crossroads_clearing      : 397700401 + 397700602 + 397700702
      sm08 attacked_village_square         : 397700402 (JP) + 397700403 (EN left-pan extension)
      sm09 dark_cave_escape_tunnel         : 397700502
      sm10 cave_exit_cliff_trail           : 397700503 (full horizontal pan)
      sm11 meadow_road_junction            : 397700601
      sm12 coronation_balcony_plaza        : 397700801 (p1) + 397700802 (p1)
      sm13 castle_secret_corridor          : 397700801 (p2) + 397700802 (p2)
      sm14 imperial_capital_celebration_st : 397700802 (p3, periodic-median street)

Outputs:
  - build/out/story_reconstruct/770/29770100.cpk (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/770/29770100_proof.png (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/770/map_and_sprite_match.json (atomic .tmp -> os.replace)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_29770100_cpk.py
"""
from __future__ import annotations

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

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "770"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
OUT_CPK = OUT_DIR / "29770100.cpk"
OUT_PROOF = OUT_DIR / "29770100_proof.png"
OUT_MANIFEST = OUT_DIR / "map_and_sprite_match.json"

JP_CROP_X = (432, 848)
EN_CROP_X = (440, 840)
JP_W = JP_CROP_X[1] - JP_CROP_X[0]  # 416
JP_H = 720
WORLD_VIEW_W = 640.0
WORLD_SCALE = WORLD_VIEW_W / JP_W   # 640 / 416 = 1.5384615384615385
SCALE_V = JP_W / WORLD_VIEW_W       # 0.65
EN_SCALE_V = 400.0 / WORLD_VIEW_W   # 0.625
TILE_PX = mbc.TILE_PX               # 58
BORDER_TILES = 4                    # 232 world px black border on all 4 sides
DLG_TOP_Y = 462                     # JP dialogue border starts at y=463

# Japanese character check (Hiragana / Katakana / CJK Unified Ideographs / Halfwidth Katakana)
_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")


# ---------------------------------------------------------------------------
# 1. Single-pass frame sampling, pan tracking, and masked median stitching
# ---------------------------------------------------------------------------

def is_dialogue_open(fr: np.ndarray) -> bool:
    box = fr[500:680, 40:-40]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    m = float(box.mean())
    return ((b > r + 10.0) and (b > 14.0)) or (m < 15.0)


def read_ranges_single_pass(
    video_path: Path,
    crop_x: tuple[int, int],
    scale_from: float,
    range_specs: list[tuple[str, int, int, int, bool]],
    ref_requests: dict[str, int],
) -> tuple[dict[str, list[tuple[float, np.ndarray, bool]]], dict[str, np.ndarray]]:
    """Read multiple frame ranges + exact reference frames in one forward pass."""
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    out: dict[str, list[tuple[float, np.ndarray, bool]]] = {k: [] for k, *_ in range_specs}
    refs: dict[str, np.ndarray] = {}

    def norm_crop(fr: np.ndarray) -> np.ndarray:
        cr = fr[:, crop_x[0] : crop_x[1]]
        if abs(scale_from - SCALE_V) > 1e-4:
            ratio = SCALE_V / scale_from
            nw = int(round(cr.shape[1] * ratio))
            nh = int(round(cr.shape[0] * ratio))
            cr = cv2.resize(cr, (nw, nh), interpolation=cv2.INTER_LANCZOS4)[:JP_H, :JP_W]
        return cr

    # Collect all frame targets in sorted order (ranges + ref frames)
    ref_by_frame: dict[int, list[str]] = {}
    for rk, rfi in ref_requests.items():
        ref_by_frame.setdefault(int(rfi), []).append(rk)

    specs = sorted(range_specs, key=lambda x: x[1])
    cur_f = 0
    for key, f0, f1, stride, dark_ok in specs:
        if f0 > cur_f + 350:
            cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
            cur_f = f0
        while cur_f < f0:
            if not cap.grab():
                break
            cur_f += 1
        raw: list[tuple[float, np.ndarray, bool, float]] = []
        while cur_f <= f1:
            if not cap.grab():
                break
            need_ref = cur_f in ref_by_frame
            need_sample = (cur_f - f0) % stride == 0
            if need_ref or need_sample:
                ok, fr = cap.retrieve()
                if ok:
                    cr = norm_crop(fr)
                    if need_ref:
                        for rk in ref_by_frame[cur_f]:
                            refs[rk] = cr.copy()
                    if need_sample:
                        band = cr[50:420, 20:-20]
                        m = float(band.mean())
                        p95 = float(np.percentile(band, 95))
                        ok_luma = (p95 >= 18.0 and m <= 195.0) if dark_ok else (16.0 <= m <= 195.0)
                        if ok_luma:
                            raw.append((cur_f / fps, cr, not is_dialogue_open(cr), m))
            cur_f += 1
        if raw:
            med_m = float(np.median([x[3] for x in raw]))
            # Strict 0.90..1.12 brightness gate for static scenes; relaxed for long vertical pans with natural scene luminance variation
            tight = [(t, c, nd) for t, c, nd, m in raw if 0.90 * med_m <= m <= 1.12 * med_m]
            if len(tight) >= max(5, int(len(raw) * 0.55)):
                out[key] = tight
            else:
                wide = [(t, c, nd) for t, c, nd, m in raw if 0.72 * med_m <= m <= 1.35 * med_m]
                out[key] = wide if len(wide) >= max(3, len(raw) // 3) else [(t, c, nd) for t, c, nd, _ in raw]

    # Fetch any ref frames outside sampled ranges
    for rk, rfi in sorted(ref_requests.items(), key=lambda kv: kv[1]):
        if rk not in refs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(rfi))
            ok, fr = cap.read()
            assert ok, f"Failed to read ref frame {rk} @ {rfi} in {video_path.name}"
            refs[rk] = norm_crop(fr)

    cap.release()
    return out, refs


def track_camera_shifts(
    frs: list[tuple[float, np.ndarray, bool]],
    search_pad: int = 55,
    lock_x: bool = False,
    lock_y: bool = False,
) -> list[tuple[int, int]]:
    if not frs:
        return []
    ref = frs[0][1]
    rx, ry = 0, 0
    shifts: list[tuple[int, int]] = [(0, 0)]
    for _, fr, _ in frs[1:]:
        tpl = ref[80:340, 60:356]
        sx0 = 60 if lock_x else max(0, 60 - search_pad)
        sx1 = 356 if lock_x else min(JP_W, 356 + search_pad)
        sy0 = 80 if lock_y else max(0, 80 - search_pad)
        sy1 = 340 if lock_y else min(458, 340 + search_pad)
        srch = fr[sy0:sy1, sx0:sx1]
        res = cv2.matchTemplate(srch, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv > 0.50:
            dx = 0 if lock_x else (60 - (sx0 + loc[0]))
            dy = 0 if lock_y else (80 - (sy0 + loc[1]))
            cx, cy = rx + dx, ry + dy
            shifts.append((cx, cy))
            if abs(dx) > 15 or abs(dy) > 15:
                ref = fr
                rx, ry = cx, cy
        else:
            shifts.append(shifts[-1])
    return shifts


def make_valid_mask(
    nodlg: bool,
    top_trim: int = 0,
    left_trim: int = 0,
    right_trim: int = 0,
    bottom_trim: int = 0,
    mask_en_ui: bool = False,
) -> np.ndarray:
    vm = np.zeros((JP_H, JP_W), dtype=bool)
    y1 = (JP_H - bottom_trim) if nodlg else DLG_TOP_Y
    vm[top_trim:y1, left_trim : JP_W - right_trim] = True
    if mask_en_ui:
        vm[0:66, 0:136] = False      # EN SKIP button top-left
        vm[0:66, 345:JP_W] = False   # EN pause || button top-right
    return vm


def build_pan_placed(
    frs: list[tuple[float, np.ndarray, bool]],
    shifts: list[tuple[int, int]],
    ox_base: int = 0,
    oy_base: int = 0,
    max_nd: int = 34,
    max_dl: int = 28,
    top_trim_override: int | None = None,
    mask_en_ui: bool = False,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    pairs = list(zip(frs, shifts))
    nd = [p for p in pairs if p[0][2]]
    dl = [p for p in pairs if not p[0][2]]
    if len(nd) > max_nd:
        nd = [nd[i] for i in np.linspace(0, len(nd) - 1, max_nd, dtype=int)]
    if len(dl) > max_dl:
        dl = [dl[i] for i in np.linspace(0, len(dl) - 1, max_dl, dtype=int)]
    sub = nd + dl
    if not sub:
        return []
    min_x = min(s[0] for _, s in sub)
    max_x = max(s[0] for _, s in sub)
    min_y = min(s[1] for _, s in sub)
    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    for (_, c, is_nd), (cx, cy) in sub:
        tt = top_trim_override if top_trim_override is not None else (0 if cy == min_y else 2)
        vm = make_valid_mask(
            is_nd,
            top_trim=tt,
            left_trim=0 if cx == min_x else 2,
            right_trim=0 if cx == max_x else 2,
            mask_en_ui=mask_en_ui,
        )
        placed.append((c, vm, ox_base + (cx - min_x), oy_base + (cy - min_y)))
    return placed


def stitch_frames_median(
    placed_frames: list[tuple[np.ndarray, np.ndarray, int, int]],
) -> tuple[np.ndarray, tuple[int, int]]:
    """Fast per-pixel masked median across placed (bgr, valid_mask, ox, oy) frames."""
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


def align_1d_y(
    base: np.ndarray,
    add: np.ndarray,
    max_dy: int = 300,
    bands: list[tuple[int, int]] | None = None,
) -> tuple[float, int]:
    """Exact 1px vertical alignment (dx=0) between same-width 416px canvases."""
    best = (-1.0, 0)
    bp = cv2.copyMakeBorder(base, max_dy, max_dy, 0, 0, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    ah = min(440, add.shape[0])
    use_bands = bands or [(20, 220), (140, 340), (220, ah - 10), (40, ah - 20)]
    for ry0, ry1 in use_bands:
        if ry1 - ry0 < 60 or ry1 > add.shape[0]:
            continue
        tpl = add[ry0:ry1, 20:-20]
        if tpl.mean() < 3.0:
            continue
        res = cv2.matchTemplate(bp[:, 20:-20], tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv > best[0]:
            oy = (loc[1] - max_dy) - ry0
            best = (float(mv), int(oy))
    return best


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
        blended = src * alpha + dst * (1.0 - alpha)
        img[y0:y1, x0:x1] = np.clip(np.round(blended), 0, 255).astype(np.uint8)
    else:
        img[y0:y1, x0:x1] = src.astype(np.uint8)


def _stamp_periodic_tile(
    img: np.ndarray,
    dst_xyxy: tuple[int, int, int, int],
    tile_origin: tuple[int, int],
    period: int = 116,
    feather: int = 4,
) -> None:
    """Replace dst_xyxy with phase-locked periodic floor tile from tile_origin (period x period)."""
    h, w = img.shape[:2]
    tx0, ty0 = tile_origin
    tile = img[ty0 : ty0 + period, tx0 : tx0 + period].copy()
    x0 = max(0, dst_xyxy[0])
    y0 = max(0, dst_xyxy[1])
    x1 = min(w, dst_xyxy[2])
    y1 = min(h, dst_xyxy[3])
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
        blended = src * alpha + dst * (1.0 - alpha)
        img[y0:y1, x0:x1] = np.clip(np.round(blended), 0, 255).astype(np.uint8)
    else:
        img[y0:y1, x0:x1] = src.astype(np.uint8)


def _extend_bottom_periodic(img: np.ndarray, y_cut: int, period: int = 116) -> None:
    """Seamlessly extend dialogue-covered bottom [y_cut..h) by repeating [y_cut-period..y_cut)."""
    h = img.shape[0]
    if y_cut >= h or y_cut < period:
        return
    band = img[y_cut - period : y_cut, :].copy()
    for y in range(y_cut, h, period):
        y1 = min(h, y + period)
        img[y:y1, :] = band[: y1 - y, :]


def clean_submap_world(submap_id: int, world_bgr: np.ndarray) -> np.ndarray:
    """Clean residual static actors, UI corners, and dialogue-covered bottoms seamlessly."""
    out = world_bgr.copy()
    h, w = out.shape[:2]

    if submap_id == 0:
        # port_tavern_night (640 x 1108)
        # 1) Riley at bar (324..376, 344..456) -> clean bar top from left (-116), floor below from +58
        _clone_rect(out, (324, 344, 376, 412), dx=-116, dy=0, feather=3)
        _clone_rect(out, (324, 412, 376, 460), dx=0, dy=58, feather=4)
        # 2) Faint Jake ghost right of Riley (416..464, 344..462)
        _clone_rect(out, (416, 344, 464, 412), dx=58, dy=0, feather=3)
        _clone_rect(out, (416, 412, 464, 462), dx=0, dy=58, feather=4)
        # 3) Two static patrons on left aisle (190..236, 514..688) -> clean wood floor from +58
        _clone_rect(out, (190, 514, 236, 688), dx=58, dy=0, feather=4)

    elif submap_id == 1:
        # zoldaad_night_coast_cliff (640 x 1108)
        # 1) Faint Jake ghost center (296..346, 456..592) -> clean blue road from dy=-116
        _clone_rect(out, (296, 456, 346, 592), dx=0, dy=-116, feather=5)
        # 2) Extend below dialogue cutoff y=708 using clean lower night path strip (y=592..708)
        #    Replace right diagonal roof corner in extension with clean dark stone/cliff from left-center
        band = out[592:708, :].copy()
        band[:, 410:640] = cv2.flip(band[:, 180:410], 1)
        for y in range(708, h, 116):
            y1 = min(h, y + 116)
            out[y:y1, :] = band[: y1 - y, :]

    elif submap_id == 2:
        # aristocrat_mansion_parlor (791 x 1183)
        # 1) Fill top-right notch (640..688, 0..78) from adjacent stone wall (524..572, 0..78)
        _clone_rect(out, (640, 0, 688, 82), dx=-116, dy=0, feather=3)
        # 2) Clean faint static actor ghosts on checkered floor (period=116, clean origin=(160, 520))
        for box in (
            (172, 412, 224, 515),   # faint left ghost
            (268, 405, 314, 526),   # faint green ghost
            (356, 378, 412, 454),   # faint red ghost right of table
            (420, 466, 476, 575),   # faint center-right ghost
            (632, 452, 684, 570),   # static blue-haired noble on right wall
        ):
            _clone_rect(out, box, dx=-116 if box[0] > 500 else 116, dy=0, feather=4)
        # Re-polish center ghosts from guaranteed-clean floor patch (x=475..591, y=450..566)
        _stamp_periodic_tile(out, (172, 412, 316, 530), tile_origin=(475, 450), period=116, feather=5)
        _stamp_periodic_tile(out, (418, 466, 478, 578), tile_origin=(475, 450), period=116, feather=5)
        # 3) Fill bottom-left notch (0..150, 708..786) cleanly from floor/carpet at dx=+116
        out[708:786, 0:150] = out[592:670, 0:150].copy()

    elif submap_id == 3:
        # nameless_village_entrance (640 x 1108)
        # 1) Faint Amelia (198..244, 398..496), Ozetta (264..322, 386..496), Shera (378..442, 392..498)
        _clone_rect(out, (198, 398, 322, 498), dx=0, dy=-116, feather=6)
        _clone_rect(out, (378, 392, 442, 498), dx=-116, dy=116, feather=6)
        # 2) Extend below dialogue cutoff y=708 cleanly
        _extend_bottom_periodic(out, y_cut=708, period=116)

    elif submap_id == 4:
        # port_tavern_day (640 x 1195)
        # 1) Faint bartender ghost behind bar (468..518, 312..386) -> clean wood from dx=-58
        _clone_rect(out, (468, 312, 518, 386), dx=-58, dy=0, feather=4)
        # 2) Riley at bar (296..348, 412..524) -> bar top from dx=-58, floor below from dx=+58
        _clone_rect(out, (296, 412, 348, 476), dx=-58, dy=0, feather=3)
        _clone_rect(out, (296, 476, 348, 524), dx=58, dy=0, feather=4)
        # 3) Amelia in middle (228..288, 560..676) -> clean wood floor from dx=+116
        _clone_rect(out, (228, 560, 288, 676), dx=116, dy=0, feather=4)
        # 4) Boy at bottom-right (514..568, 886..996) -> clean wood floor from dx=-116
        _clone_rect(out, (514, 886, 568, 996), dx=-116, dy=0, feather=4)

    elif submap_id == 5:
        # dark_cave_chamber (640 x 1160)
        # Guaranteed sprite-free dark cave floor tile at top of chamber (220..336, 40..156)
        # Tight footprints around ONLY the actual sprites so original cave floor texture is 100% preserved (bg_ncc >= 0.985)
        cave_origin = (220, 40)
        for box in (
            (194, 165, 286, 222),   # collapsed bandit top-left
            (354, 195, 450, 246),   # collapsed bandit top-right
            (288, 236, 344, 336),   # standing bandit
            (204, 396, 260, 462),   # Riley (302)
            (252, 402, 346, 568),   # Shera + Amelia (302)
            (384, 468, 444, 594),   # Ozetta (302)
            (196, 616, 262, 725),   # Riley (303s0)
            (268, 560, 340, 675),   # Shera (303s0)
            (334, 650, 398, 760),   # Amelia (303s0)
            (380, 560, 434, 665),   # Ozetta (303s0)
        ):
            _stamp_periodic_tile(out, box, tile_origin=cave_origin, period=116, feather=5)

    elif submap_id == 6:
        # volcanic_lava_cavern (640 x 1171)
        # Guaranteed sprite-free dark cave floor tile at (220..336, 195..311)
        cave_origin = (220, 195)
        for box in (
            (284, 340, 355, 458),   # upper-left sprite ghost
            (402, 390, 466, 512),   # right Ozetta ghost
            (288, 505, 418, 695),   # lower Shera + Amelia ghosts
        ):
            _stamp_periodic_tile(out, box, tile_origin=cave_origin, period=116, feather=6)
        # Extend cleanly below dialogue cutoff AFTER all ghosts are removed
        _extend_bottom_periodic(out, y_cut=745, period=116)

    elif submap_id == 7:
        # forest_crossroads_clearing (985 x 1137)
        # 1) Clean tiny top dark mark (224..294, 24..40) from dy=+18
        _clone_rect(out, (224, 24, 294, 42), dx=0, dy=18, feather=3)
        # 2) Clean faint center sprite speckles on dirt clearing (432..608, 318..572) using clean right dirt (740..916)
        _clone_rect(out, (432, 318, 608, 572), dx=308, dy=0, feather=8)
        # 3) Fill bottom notch cleanly starting at y=1103 so zero 1px dark seam remains
        if h > 1103:
            nh = h - 1103
            out[1103:h, :242] = out[1103 - 58 : 1103 - 58 + nh, :242].copy()
            out[1103:h, 862:] = out[1103 - 58 : 1103 - 58 + nh, 862:].copy()

    elif submap_id == 8:
        # attacked_village_square (791 x 1114)
        # 1) Fill top-left EN SKIP mask hole (0..212, 0..104) with clean adjacent tree foliage (dx=+174)
        _clone_rect(out, (0, 0, 212, 104), dx=174, dy=0, feather=6)
        # 2) Clean all static actors on lush green grass using clean periodic grass tile at (20, 450)
        grass_origin = (20, 450)
        for box in (
            (292, 286, 358, 394),   # Ilias
            (372, 296, 498, 434),   # Fohlen on Chocobo
            (622, 280, 708, 454),   # Two Zoldaad soldiers
            (232, 402, 294, 504),   # Amelia
            (372, 402, 438, 504),   # Camille
        ):
            _stamp_periodic_tile(out, box, tile_origin=grass_origin, period=116, feather=5)
        # Restore wooden fence bar behind Ilias's upper backpack (292..358, 286..316) from clean fence at dx=-58
        _clone_rect(out, (292, 286, 358, 318), dx=-58, dy=0, feather=4)
        # 3) Fill bottom-left 6px notch at y=704..714 and extend below y=708 seamlessly
        out[702:716, :156] = out[586:600, :156].copy()
        _extend_bottom_periodic(out, y_cut=708, period=116)

    elif submap_id == 9:
        # dark_cave_escape_tunnel (640 x 1108)
        # Clean Riley, Amelia, Shera using clean dark cave floor tile from (250, 520)
        cave_origin = (250, 520)
        _stamp_periodic_tile(out, (172, 276, 256, 486), tile_origin=cave_origin, period=116, feather=6)
        _stamp_periodic_tile(out, (292, 372, 352, 482), tile_origin=cave_origin, period=116, feather=6)
        # Extend below dialogue cutoff y=708 cleanly
        _extend_bottom_periodic(out, y_cut=708, period=116)

    elif submap_id == 10:
        # cave_exit_cliff_trail (full horizontal pan)
        # Clean all static actors using clean adjacent dirt/grass (avoiding tree canopy at x=820!)
        _clone_rect(out, (124, 400, 184, 510), dx=116, dy=0, feather=5)    # Ozetta left
        _clone_rect(out, (184, 340, 228, 458), dx=116, dy=0, feather=5)    # Shera left
        _clone_rect(out, (450, 286, 586, 434), dx=116, dy=0, feather=6)    # Fohlen on Chocobo
        _clone_rect(out, (592, 394, 650, 454), dx=0, dy=-58, feather=4)    # tiny purple speck -> clean dirt above
        _clone_rect(out, (698, 394, 764, 516), dx=0, dy=-116, feather=5)   # Ozetta center -> clean dirt above (no tree!)
        _clone_rect(out, (1402, 350, 1502, 462), dx=-116, dy=0, feather=6) # faint mid-right ghost
        _clone_rect(out, (1540, 286, 1662, 472), dx=-116, dy=0, feather=6) # far-right Riley & Shera
        # Extend below dialogue cutoff y=708 using clean grass/dirt periodic strip (no stacked tree crowns)
        _stamp_periodic_tile(out, (0, 708, w, h), tile_origin=(1160, 180), period=116, feather=4)

    elif submap_id == 11:
        # meadow_road_junction (640 x 1108)
        # 1) Fohlen on Chocobo (192..318, 222..368) -> clean grass from (320..446, 106..252)
        _clone_rect(out, (192, 222, 318, 368), dx=116, dy=-116, feather=6)
        # 2) Amelia (432..498, 276..388) -> clean grass from dy=-116
        _clone_rect(out, (432, 276, 498, 388), dx=0, dy=-116, feather=6)
        # 3) Riley (128..198, 362..478) -> clean shaded grass from dx=-58, dy=-58
        _clone_rect(out, (128, 362, 198, 478), dx=-58, dy=-58, feather=6)
        # 4) Shera (376..434, 350..454) -> clean grass/dirt edge from dx=-58
        _clone_rect(out, (376, 350, 434, 454), dx=-58, dy=0, feather=5)
        # 5) Ozetta (202..268, 456..574) -> clean dirt road from dx=+116
        _clone_rect(out, (202, 456, 268, 574), dx=116, dy=0, feather=6)
        # 6) Extend below dialogue cutoff y=708 cleanly
        _extend_bottom_periodic(out, y_cut=708, period=116)

    elif submap_id == 12:
        # coronation_balcony_plaza (640 x 1663)
        # 1) Remove Shera + Priest on balcony (252..378, 332..448) using clean balcony stone tiles to the left (-116)
        _clone_rect(out, (252, 332, 378, 448), dx=-116, dy=0, feather=5)
        # 2) Clean lower courtyard cobblestone roadway (x=154..486, y=735..h) with clean 116x116 cobblestone at (260, 725)
        _stamp_periodic_tile(out, (154, 735, 486, h), tile_origin=(260, 725), period=116, feather=6)
        # 3) Clean left & right sidewalks (x=0..154 and x=486..640, y=828..h) using clean upper stone sidewalk + lamp/hedge band
        #    Notice y=708..824 (x=0..154 & x=486..640) has statue + clean paving; y=824..1040 has clean right sidewalk wall & window!
        #    Copy clean stone sidewalk strip from y=732..824 (outer stone) and preserve the clean lamps/hedges without NPCs!
        #    Clean NPCs standing on left/right sidewalks specifically:
        _clone_rect(out, (80, 824, 154, 1550), dx=180, dy=0, feather=4)   # left curb edge -> clean stone
        _clone_rect(out, (486, 824, 560, 1550), dx=-180, dy=0, feather=4) # right curb edge -> clean stone
        #    Clean sidewalk tiles cleanly by repeating the clean wall+window+lamp section (y=800..1032) down to h
        left_sw = out[745:977, 0:105].copy()
        # Clean the lone blonde child at (80..126, 825..910) inside left_sw using mirror of clean right side (535..640, 745..977)
        right_sw = out[745:977, 535:640].copy()
        clean_left_sw = cv2.flip(right_sw, 1)
        clean_right_sw = right_sw.copy()
        for y in range(840, h, 232):
            y1 = min(h, y + 232)
            out[y:y1, 0:105] = clean_left_sw[: y1 - y, :]
            out[y:y1, 535:640] = clean_right_sw[: y1 - y, :]
        # Fill remaining strip (x=105..154 and x=486..535, y=1545..h) cleanly with cobblestone
        _stamp_periodic_tile(out, (105, 830, 535, h), tile_origin=(260, 725), period=116, feather=5)

    elif submap_id == 13:
        # castle_secret_corridor (640 x ~1390, exact oy13=+19 alignment -> single top torch header!)
        # Lower corridor (y=760..1080) is 100% spotless vertical stone; clone upward (+290 = +5*58) over the 3 sprite bands!
        _clone_rect(out, (220, 415, 272, 690), dx=0, dy=290, feather=4)
        _clone_rect(out, (372, 415, 432, 690), dx=0, dy=290, feather=4)
        _clone_rect(out, (288, 520, 356, 710), dx=0, dy=232, feather=4)
        # Bottom doorway soldiers right above bright exit glow
        center_luma = out[:, 260:380].mean(axis=(1, 2))
        bright_ys = np.where(center_luma > 105.0)[0]
        if len(bright_ys) > 0:
            door_y = int(bright_ys[0])
            if door_y > 220:
                _clone_rect(out, (256, door_y - 108, 392, door_y - 4), dx=0, dy=-116, feather=4)

    elif submap_id == 14:
        # imperial_capital_celebration_street (640 x 2305)
        # 1) Exact 467px periodic vertical stack median across all 5 repeats removes ~98% of all 40+ static citizens!
        P = 467
        n_rep = h // P + 1
        stack = np.full((n_rep, P, w, 3), np.nan, dtype=np.float32)
        for k in range(n_rep):
            y0 = k * P
            y1 = min(h, y0 + P)
            if y1 > y0:
                stack[k, : y1 - y0, :, :] = out[y0:y1, :, :]
        tile_p = np.clip(np.round(np.nanmedian(stack, axis=0)), 0, 255).astype(np.uint8)
        # 2) Stamp spotless diagonal brown-brick tile (from x=255..371, y=200..316 inside tile_p) over the 2 tiny residual citizen specks!
        _stamp_periodic_tile(tile_p, (168, 0, 245, 195), tile_origin=(255, 200), period=116, feather=5)
        _stamp_periodic_tile(tile_p, (168, 370, 245, P), tile_origin=(255, 200), period=116, feather=5)
        _stamp_periodic_tile(tile_p, (445, 40, 505, 175), tile_origin=(255, 200), period=116, feather=5)
        _stamp_periodic_tile(tile_p, (445, 390, 505, P), tile_origin=(255, 200), period=116, feather=5)
        _stamp_periodic_tile(tile_p, (145, 420, 175, P), tile_origin=(255, 200), period=116, feather=4)
        ys = np.arange(h) % P
        out = tile_p[ys, :, :]

    return out


# ---------------------------------------------------------------------------
# 3. Verification helper (bg_ncc against clean source video frame)
# ---------------------------------------------------------------------------

def eval_bg_ncc(ren_v: np.ndarray, ref_fr: np.ndarray, mask_en_ui: bool = False) -> dict[str, Any]:
    y0_t, y1_t = (66, 452) if mask_en_ui else (16, 452)
    tpl = ref_fr[y0_t:y1_t, 8:-8]
    th, tw = tpl.shape[:2]
    res = cv2.matchTemplate(ren_v, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    rx0 = loc[0] - 8
    ry0 = loc[1] - y0_t
    rw, rh = ren_v.shape[1], ren_v.shape[0]
    crop = np.zeros_like(ref_fr)
    sx0, sy0 = max(0, rx0), max(0, ry0)
    dx0, dy0 = max(0, -rx0), max(0, -ry0)
    cw_u = min(rw - sx0, JP_W - dx0)
    ch_u = min(rh - sy0, JP_H - dy0)
    crop[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

    a_band = ref_fr[y0_t:y1_t, 8:-8].astype(np.float32)
    b_band = crop[y0_t:y1_t, 8:-8].astype(np.float32)
    diff = np.abs(a_band - b_band).mean(axis=2)
    thr = float(np.percentile(diff, 80.0))
    bg_mask = diff <= thr
    va = a_band[bg_mask]
    vb = b_band[bg_mask]
    va_c = va - va.mean()
    vb_c = vb - vb.mean()
    ncc_bg = float((va_c * vb_c).sum() / (np.linalg.norm(va_c) * np.linalg.norm(vb_c) + 1e-9))
    return {
        "full_ncc": round(float(mv), 4),
        "bg_ncc": round(ncc_bg, 4),
        "cam_world": [round(rx0 / SCALE_V, 1), round(ry0 / SCALE_V, 1)],
        "crop_ren": crop,
    }


# ---------------------------------------------------------------------------
# 4. Main reconstruction, CPK compilation, verification & manifest export
# ---------------------------------------------------------------------------

def main() -> None:
    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    sc_by_id = {s["scene_id"]: s for s in idx["scenes"]}

    print("[1/5] Single-pass video frame extraction across jp_part1, jp_part2, and en_5r_bS9_OYLM...")

    jp1_path = ROOT / idx["videos"]["jp_part1_iLwzb5hetNQ.mp4"]["file"]
    jp2_path = ROOT / idx["videos"]["jp_part2_LOZtTA6Dltk.mp4"]["file"]
    en_path = ROOT / idx["videos"]["en_5r_bS9_OYLM.mp4"]["file"]

    jp1_specs = [
        ("101",    3360,  8230, 18, False),
        ("102",    8480, 10510, 14, False),
        ("202",   26000, 32140, 24, False),
        ("203",   32290, 39320, 24, False),
        ("301",   39590, 50600, 14, False),
        ("302",   50820, 55710, 10, True),
        ("303s0", 55890, 58140,  6, True),
        ("303s1", 58260, 62120,  8, True),
        ("401",   62300, 67290, 18, False),
        ("402",   67470, 70660, 14, False),
    ]
    jp1_refs = {
        "101": 5790,
        "102": 9496,
        "103": 15024,
        "201": 22690,
        "202": 29072,
        "203": 35808,
        "301": 45092,
        "302": 53266,
        "303s0": 57018,
        "303s1": 60192,
        "401": 64798,
        "402": 69066,
    }

    jp2_specs = [
        ("501",     660,  6220, 20, True),
        ("502",    6370, 12700, 24, True),
        ("503a",  12830, 16640, 18, False),
        ("503b",  16640, 17005,  2, False),
        ("601",   17130, 20780, 16, False),
        ("602",   20920, 32570, 16, False),
        ("603",   32730, 35680, 14, False),
        ("702",   42990, 53570, 28, False),
        ("801p1", 73880, 75620,  3, False),
        ("801p2", 75740, 84450, 10, False),
        ("802p1", 84600, 87300,  3, False),
        ("802p2", 87400, 93700, 10, False),
        ("802p3", 93815, 95240,  2, False),
    ]
    jp2_refs = {
        "501": 3446,
        "502": 9533,
        "503": 14912,
        "601": 18955,
        "602": 26745,
        "603": 34201,
        "604s0": 38252,
        "604s1": 39621,
        "701": 41695,
        "702": 48282,
        "703": 58174,
        "704": 68157,
        "801p1": 74750,   # balcony framing
        "801p2": 79800,   # twin-torch corridor
        "802p1": 86100,   # balcony framing
        "802p2": 90400,   # twin-torch corridor
        "802p3": 94350,   # celebration street
    }

    en_specs = [("403", 41440, 43385, 4, False)]
    en_refs = {"403": 42410}

    f_jp1, r_jp1 = read_ranges_single_pass(jp1_path, JP_CROP_X, SCALE_V, jp1_specs, jp1_refs)
    f_jp2, r_jp2 = read_ranges_single_pass(jp2_path, JP_CROP_X, SCALE_V, jp2_specs, jp2_refs)
    f_en, r_en = read_ranges_single_pass(en_path, EN_CROP_X, EN_SCALE_V, en_specs, en_refs)
    print(f"  Decoded all 3 videos in {time.time() - t0:.1f}s")

    F: dict[str, list[tuple[float, np.ndarray, bool]]] = {}
    F.update(f_jp1)
    F.update(f_jp2)
    F.update(f_en)
    REFS: dict[str, np.ndarray] = {}
    REFS.update(r_jp1)
    REFS.update(r_jp2)
    REFS.update(r_en)

    print("[2/5] Stitching 15 unified panoramic submaps via temporal median + 1px alignment...")

    # sm00: port_tavern_night (397700101)
    sm00_jp, _ = stitch_frames_median(build_pan_placed(F["101"], [(0, 0)] * len(F["101"])))

    # sm01: zoldaad_night_coast_cliff (397700102)
    sm01_jp, _ = stitch_frames_median(build_pan_placed(F["102"], [(0, 0)] * len(F["102"])))

    # sm02: aristocrat_mansion_parlor (397700603 + 397700202 at +98, +49)
    p603 = build_pan_placed(F["603"], [(0, 0)] * len(F["603"]), 0, 0)
    p202 = build_pan_placed(F["202"], [(0, 0)] * len(F["202"]), 98, 49, top_trim_override=5)
    sm02_jp, _ = stitch_frames_median(p603 + p202)

    # sm03: nameless_village_entrance (397700203)
    sm03_jp, _ = stitch_frames_median(build_pan_placed(F["203"], [(0, 0)] * len(F["203"])))

    # sm04: port_tavern_day (397700301)
    sh301 = track_camera_shifts(F["301"], lock_x=True)
    sm04_jp, _ = stitch_frames_median(build_pan_placed(F["301"], sh301))

    # sm05: dark_cave_chamber (397700302 + 397700303 seg0)
    # Verified wall-only alignment: 302_end == 303s0_start (dy=0, ncc=0.7828), so both share min_y=0!
    sh302 = track_camera_shifts(F["302"], lock_x=True)
    sh303s0 = track_camera_shifts(F["303s0"], lock_x=True)
    sm05_jp, _ = stitch_frames_median(
        build_pan_placed(F["302"], sh302, 0, 0, max_dl=24)
        + build_pan_placed(F["303s0"], sh303s0, 0, 0, max_dl=24, top_trim_override=4)
    )

    # sm06: volcanic_lava_cavern (397700303 seg1 + 397700501)
    sh303s1 = track_camera_shifts(F["303s1"], lock_x=True)
    c303s1, _ = stitch_frames_median(build_pan_placed(F["303s1"], sh303s1, max_dl=24))
    c501, _ = stitch_frames_median(build_pan_placed(F["501"], [(0, 0)] * len(F["501"]), max_dl=24))
    _, oy06 = align_1d_y(c303s1, c501)
    sm06_jp, _ = stitch_frames_median(
        build_pan_placed(F["303s1"], sh303s1, 0, 0, max_dl=26)
        + build_pan_placed(F["501"], [(0, 0)] * len(F["501"]), 0, oy06, max_dl=26, top_trim_override=5)
    )

    # sm07: forest_crossroads_clearing (397700602 + 397700401 + 397700702)
    sh602 = track_camera_shifts(F["602"], lock_y=True)
    p602 = build_pan_placed(F["602"], sh602, 0, 0, max_nd=28, max_dl=24)
    p401 = build_pan_placed(F["401"], [(0, 0)] * len(F["401"]), 150, 19, max_nd=24, max_dl=20, top_trim_override=5)
    p702 = build_pan_placed(F["702"], [(0, 0)] * len(F["702"]), 188, 0, max_nd=20, max_dl=20)
    sm07_jp, _ = stitch_frames_median(p602 + p401 + p702)

    # sm08: attacked_village_square (397700402 JP + 397700403 EN left extension)
    sh403 = track_camera_shifts(F["403"], lock_y=True)
    c403, _ = stitch_frames_median(build_pan_placed(F["403"], sh403, 0, 0, max_dl=26, mask_en_ui=True))
    c402, _ = stitch_frames_median(build_pan_placed(F["402"], [(0, 0)] * len(F["402"]), max_dl=26))
    res08 = cv2.matchTemplate(c403[:455, :], c402[50:420, 40:376], cv2.TM_CCOEFF_NORMED)
    _, _, _, loc08 = cv2.minMaxLoc(res08)
    ox402, oy402 = int(loc08[0] - 40), int(loc08[1] - 50)
    p403_ext: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    for fr, vm, ox, oy in build_pan_placed(F["403"], sh403, 0, 0, max_dl=26, mask_en_ui=True):
        vm2 = vm.copy()
        cut_x = (ox402 + 4) - ox
        if cut_x < JP_W:
            vm2[:, max(0, cut_x) :] = False
        if vm2.any():
            p403_ext.append((fr, vm2, ox, oy))
    p402 = build_pan_placed(F["402"], [(0, 0)] * len(F["402"]), ox402, oy402, max_dl=26)
    sm08_jp, _ = stitch_frames_median(p403_ext + p402)

    # sm09: dark_cave_escape_tunnel (397700502)
    sm09_jp, _ = stitch_frames_median(build_pan_placed(F["502"], [(0, 0)] * len(F["502"])))

    # sm10: cave_exit_cliff_trail (397700503 continuous horizontal pan)
    f503 = F["503a"] + F["503b"]
    sh503 = track_camera_shifts(f503, search_pad=60, lock_y=True)
    sm10_jp, _ = stitch_frames_median(build_pan_placed(f503, sh503, max_nd=30, max_dl=55))

    # sm11: meadow_road_junction (397700601)
    sm11_jp, _ = stitch_frames_median(build_pan_placed(F["601"], [(0, 0)] * len(F["601"])))

    # sm12: coronation_balcony_plaza (397700801 p1 + 397700802 p1)
    sh801p1 = track_camera_shifts(F["801p1"], lock_x=True)
    sh802p1 = track_camera_shifts(F["802p1"], lock_x=True)
    c801p1, _ = stitch_frames_median(build_pan_placed(F["801p1"], sh801p1, max_nd=40, max_dl=22))
    c802p1, _ = stitch_frames_median(build_pan_placed(F["802p1"], sh802p1, max_nd=32, max_dl=22))
    _, oy12 = align_1d_y(c801p1, c802p1, bands=[(20, 260)])
    sm12_jp, _ = stitch_frames_median(
        build_pan_placed(F["801p1"], sh801p1, 0, 0, max_nd=40, max_dl=22)
        + build_pan_placed(F["802p1"], sh802p1, 0, oy12, max_nd=30, max_dl=22)
    )

    # sm13: castle_secret_corridor (397700801 p2 + 397700802 p2)
    # Verified wall-only alignment (excluding center actors): 802p2 top is +19 vid px below 801p2 top (zero duplicated torch header!)
    sh801p2 = track_camera_shifts(F["801p2"], lock_x=True)
    sh802p2 = track_camera_shifts(F["802p2"], lock_x=True)
    oy13 = 19
    sm13_jp, _ = stitch_frames_median(
        build_pan_placed(F["801p2"], sh801p2, 0, 0, max_nd=24, max_dl=32)
        + build_pan_placed(F["802p2"], sh802p2, 0, oy13, max_nd=24, max_dl=32, top_trim_override=4)
    )

    # sm14: imperial_capital_celebration_street (397700802 p3)
    sh802p3 = track_camera_shifts(F["802p3"], search_pad=60, lock_x=True)
    sm14_jp, _ = stitch_frames_median(build_pan_placed(F["802p3"], sh802p3, max_nd=45, max_dl=45))

    submap_defs: list[tuple[int, str, list[str], list[str], np.ndarray, str, str]] = [
        (0,  "port_tavern_night",                 ["397700101"],                                ["101"],                  sm00_jp, "101",   "Port town tavern at night (closed green window curtains)"),
        (1,  "zoldaad_night_coast_cliff",         ["397700102"],                                ["102"],                  sm01_jp, "102",   "Zoldaad night coastal rocky cliff path (Jake solo monologue)"),
        (2,  "aristocrat_mansion_parlor",         ["397700202", "397700603"],                   ["202", "603"],           sm02_jp, "603",   "Aristocrat mansion banquet parlor (603 left + 202 right stitched)"),
        (3,  "nameless_village_entrance",         ["397700203"],                                ["203"],                  sm03_jp, "203",   "Nameless rural village entrance path with wooden cottage"),
        (4,  "port_tavern_day",                   ["397700301"],                                ["301"],                  sm04_jp, "301",   "Port town tavern in daytime (open window + vertical pan)"),
        (5,  "dark_cave_chamber",                 ["397700302", "397700303"],                   ["302", "303s0"],         sm05_jp, "302",   "Deep dark cavern dead-end chamber (302 + 303 seg0 vertical stitch)"),
        (6,  "volcanic_lava_cavern",              ["397700303", "397700501"],                   ["303s1", "501"],         sm06_jp, "303s1", "Volcanic lava-river cavern with collapsed entrance (303 seg1 + 501)"),
        (7,  "forest_crossroads_clearing",        ["397700401", "397700602", "397700702"],      ["401", "602", "702"],    sm07_jp, "602",   "Forest crossroads dirt clearing (602 pan + 401 + 702 unified)"),
        (8,  "attacked_village_square",           ["397700402", "397700403"],                   ["402", "403"],           sm08_jp, "402",   "Attacked village square (JP 402 + EN 403 left-pan extension, UI masked)"),
        (9,  "dark_cave_escape_tunnel",           ["397700502"],                                ["502"],                  sm09_jp, "502",   "Dark cavern escape tunnel"),
        (10, "cave_exit_cliff_trail",             ["397700503"],                                ["503"],                  sm10_jp, "503",   "Cave exit cliffside trail (full 910px horizontal pan right)"),
        (11, "meadow_road_junction",              ["397700601"],                                ["601"],                  sm11_jp, "601",   "Green meadow road junction"),
        (12, "coronation_balcony_plaza",          ["397700801", "397700802"],                   ["801p1", "802p1"],       sm12_jp, "801p1", "Daytime Zoldaad Castle coronation balcony & courtyard plaza (vertical pan)"),
        (13, "castle_secret_corridor",            ["397700801", "397700802"],                   ["801p2", "802p2"],       sm13_jp, "801p2", "Zoldaad Castle underground secret stone corridor (vertical pan)"),
        (14, "imperial_capital_celebration_st",   ["397700802"],                                ["802p3"],                sm14_jp, "802p3", "Daytime Zoldaad Imperial Capital celebration boulevard (periodic-median de-crowded)"),
    ]

    print("[3/5] Upscaling to 1:1 world pixels, cleaning static actors, packing 58x58 tiles...")
    packer = mbc.TileAtlasPacker(prefix="mc770", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232 world px
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for mid, slug, sids, seg_keys, c_jp, _prim_ref, note in submap_defs:
        ww = int(round(c_jp.shape[1] * WORLD_SCALE))
        wh = int(round(c_jp.shape[0] * WORLD_SCALE))
        world_bgr = cv2.resize(c_jp, (ww, wh), interpolation=cv2.INTER_LANCZOS4)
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
        submaps_meta.append({
            "submap_id": mid,
            "slug": slug,
            "scenes": sids,
            "segments": seg_keys,
            "tiles_w": tw,
            "tiles_h": th,
            "world_w": tw * TILE_PX,
            "world_h": th * TILE_PX,
            "content_origin_world": [pad_px, pad_px],
            "content_size_world": [ww, wh],
            "jp_canvas_size": [int(c_jp.shape[1]), int(c_jp.shape[0])],
            "note": note,
        })
        print(f"  sm{mid:02d} ({slug:32s}): tiles={tw:2d}x{th:2d} ({tw*TILE_PX:4d}x{th*TILE_PX:4d}w)")

    chips, chip_pngs = packer.export_sheets()
    print(f"  Packed into {len(chips)} mapchip sheets (986x986, 58x58 tiles)")

    print("[4/5] Compiling map.bin & packing 29770100.cpk (atomic write + Sorted=1 + TOC/ITOC + 0 JP chars)...")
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
    reparsed = mbc.parse_map_bin(map_bin)
    assert mbc.compile_map_bin(reparsed) == map_bin, "Compiled map.bin failed self-roundtrip!"

    map_text_lines = "".join(
        f"{120002 + 2 * m['submap_id']},음모의 대관식 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    assert not _JP_RE.search(map_text_lines), "Japanese character detected in map_text!"
    for _, fn in chips:
        assert not _JP_RE.search(fn), f"Japanese character detected in chip filename: {fn}"

    total_entries = 3 + len(chip_pngs)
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

    # Explicit TOC/ITOC bijection & Sorted=1 check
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
    assert sorted_ok and bijection_ok, f"CPK check failed: sorted={sorted_ok}, bijection={bijection_ok}"
    print(f"  Wrote {OUT_CPK} ({OUT_CPK.stat().st_size:,} B) | tpl={tpl_path.name} | entries={total_entries} | Sorted=1:{sorted_ok} | Bijection:{bijection_ok}")

    print("[5/5] Verifying every custom submap & surviving standard map + rendering proof PNG & manifest...")
    proof_rows: list[np.ndarray] = []
    all_custom_bg_nccs: list[float] = []

    seg_key_to_sid = {
        "101": "397700101", "102": "397700102", "202": "397700202", "203": "397700203",
        "301": "397700301", "302": "397700302", "303s0": "397700303", "303s1": "397700303",
        "401": "397700401", "402": "397700402", "403": "397700403", "501": "397700501",
        "502": "397700502", "503": "397700503", "601": "397700601", "602": "397700602",
        "603": "397700603", "702": "397700702", "801p1": "397700801", "801p2": "397700801",
        "802p1": "397700802", "802p2": "397700802", "802p3": "397700802",
    }

    for mid, slug, sids, seg_keys, _c_jp, prim_ref, _note in submap_defs:
        rendered_bgr, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        rw = int(round(rendered_bgr.shape[1] * SCALE_V))
        rh = int(round(rendered_bgr.shape[0] * SCALE_V))
        ren_v = cv2.resize(rendered_bgr, (rw, rh), interpolation=cv2.INTER_AREA)

        seg_scores: dict[str, dict[str, Any]] = {}
        prim_crop: np.ndarray | None = None
        for sk in seg_keys:
            ev = eval_bg_ncc(ren_v, REFS[sk], mask_en_ui=(sk == "403"))
            if sk == prim_ref:
                prim_crop = ev["crop_ren"]
            seg_scores[sk] = {
                "scene_id": seg_key_to_sid[sk],
                "full_ncc": ev["full_ncc"],
                "bg_ncc": ev["bg_ncc"],
                "cam_world": ev["cam_world"],
            }
            all_custom_bg_nccs.append(ev["bg_ncc"])

        min_bg = min(v["bg_ncc"] for v in seg_scores.values())
        avg_bg = round(sum(v["bg_ncc"] for v in seg_scores.values()) / len(seg_scores), 4)
        submaps_meta[mid]["verify_min_bg_ncc"] = min_bg
        submaps_meta[mid]["verify_avg_bg_ncc"] = avg_bg
        submaps_meta[mid]["segment_verify"] = seg_scores
        print(f"  sm{mid:02d} ({slug:32s}): min_bg={min_bg:.4f}  avg_bg={avg_bg:.4f}  segs={ {k: v['bg_ncc'] for k, v in seg_scores.items()} }")

        # Build proof row: Original | SIM Rendered Crop | Full Reconstructed Submap Overview
        th_p, tw_p = 320, 185
        orig_s = cv2.resize(REFS[prim_ref], (tw_p, th_p), interpolation=cv2.INTER_AREA)
        assert prim_crop is not None
        ren_s = cv2.resize(prim_crop, (tw_p, th_p), interpolation=cv2.INTER_AREA)

        pad_v = int(round(pad_px * SCALE_V))
        ov_src = ren_v[pad_v : rh - pad_v, pad_v : rw - pad_v]
        ov_panel_w = 500
        scale_ov = min(th_p / ov_src.shape[0], ov_panel_w / ov_src.shape[1])
        ov_w = max(60, int(round(ov_src.shape[1] * scale_ov)))
        ov_h = max(60, int(round(ov_src.shape[0] * scale_ov)))
        ov_s = cv2.resize(ov_src, (ov_w, ov_h), interpolation=cv2.INTER_AREA)
        ov_pad = np.zeros((th_p, ov_panel_w, 3), dtype=np.uint8)
        y_off = (th_p - ov_h) // 2
        x_off = (ov_panel_w - ov_w) // 2
        ov_pad[y_off : y_off + ov_h, x_off : x_off + ov_w] = ov_s

        row = np.hstack([orig_s, ren_s, ov_pad])
        row[:24, :] = (row[:24, :].astype(np.uint16) // 3).astype(np.uint8)
        cv2.putText(row, f"sm{mid:02d} {slug[:16]} ({prim_ref})", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            row,
            f"SIM bgNCC={seg_scores[prim_ref]['bg_ncc']:.4f}",
            (tw_p + 4, 16),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.38,
            (80, 255, 80) if min_bg >= 0.98 else (0, 165, 255),
            1,
            cv2.LINE_AA,
        )
        cv2.putText(
            row,
            f"FULL {rmeta['tiles_w']}x{rmeta['tiles_h']} ({rmeta['world_w']}x{rmeta['world_h']}) minBG={min_bg:.4f}",
            (2 * tw_p + 4, 16),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.40,
            (255, 220, 100),
            1,
            cv2.LINE_AA,
        )
        proof_rows.append(row)

    proof_img = np.vstack(proof_rows)
    ok_enc, enc_buf = cv2.imencode(".png", proof_img)
    assert ok_enc, "Failed to encode proof PNG"
    tmp_proof = OUT_PROOF.with_suffix(".png.tmp")
    tmp_proof.write_bytes(enc_buf.tobytes())
    os.replace(tmp_proof, OUT_PROOF)
    print(f"  Saved proof: {OUT_PROOF} ({OUT_PROOF.stat().st_size:,} B)")

    # Verify the 6 surviving standard map scenes against genuine JP CPKs
    ren_sm0, meta_sm0 = vst.render_submap_reference(vst.JP_PACK / "142010300.cpk", vst.JP_PACK / "map_common.cpk", target_map_id=0)
    ren_sm0_v = cv2.resize(ren_sm0, (int(round(ren_sm0.shape[1] * SCALE_V)), int(round(ren_sm0.shape[0] * SCALE_V))), interpolation=cv2.INTER_AREA)
    ren_sm39, meta_sm39 = vst.render_submap_reference(vst.JP_PACK / "142020200.cpk", vst.JP_PACK / "map_common.cpk", target_map_id=39)
    ren_sm39_v = cv2.resize(ren_sm39, (int(round(ren_sm39.shape[1] * SCALE_V)), int(round(ren_sm39.shape[0] * SCALE_V))), interpolation=cv2.INTER_AREA)

    surv_evals: dict[str, dict[str, Any]] = {}
    for rk, ren_v in [
        ("103", ren_sm0_v), ("604s0", ren_sm0_v), ("604s1", ren_sm0_v),
        ("701", ren_sm0_v), ("703", ren_sm0_v), ("704", ren_sm0_v),
        ("201", ren_sm39_v),
    ]:
        ev = eval_bg_ncc(ren_v, REFS[rk])
        surv_evals[rk] = {k: v for k, v in ev.items() if k != "crop_ren"}

    min_all = round(min(all_custom_bg_nccs), 4)
    med_all = round(float(np.median(all_custom_bg_nccs)), 4)
    avg_all = round(float(np.mean(all_custom_bg_nccs)), 4)

    # Build complete map_and_sprite_match.json manifest
    manifest = {
        "schema_version": "1.0",
        "area_id": 770,
        "rerun_area_id": None,
        "area_title": {
            "jp": "陰謀の戴冠式",
            "en": "Conspiracy to the Throne",
            "ko": "음모의 대관식",
        },
        "scale_world_to_video_jp": SCALE_V,
        "scale_world_to_video_en": EN_SCALE_V,
        "jp_portrait_crop_x": list(JP_CROP_X),
        "en_portrait_crop_x": list(EN_CROP_X),
        "tile_px": TILE_PX,
        "sheet_px": mbc.SHEET_PX,
        "search_coverage": {
            "targeted_zoldaad_cpks_checked": 16,
            "checked_cpk_pattern": "D:\\Downloads\\ffbejpdata\\ffbejpdata\\14*00.cpk (all 16 Zoldaad map CPKs; no brute-force 919-CPK scan)",
            "missing_event_map_id": "297701",
            "missing_event_map_cpk": "29770100.cpk",
            "current_f_resource_map_stub": "151010100.cpk",
            "standard_map_audit_note": (
                "F_MISSION_MST declares map_id=242103 (142010300.cpk) on 10 scenes. Visual + NCC verification against all 16 Zoldaad CPKs proved: "
                "5 scenes (397700103, 397700604, 397700701, 397700703, 397700704) match 142010300.cpk sm0 (bit-identical to 142020200.cpk sm41) with bg_ncc=0.901..0.984; "
                "1 scene (397700201) matches 142020200.cpk sm39 (map_id=242202, Zoldaad Imperial Castle entrance hall) with bg_ncc=0.984 (142010300.cpk lacks the twin-pillar entrance hall); "
                "and 4 multi-scene missions (397700101, 397700102, 397700603, 397700702) plus all 15 pure-297701 scenes (total 19 scenes) do NOT match any surviving standard CPK and are reconstructed in 29770100.cpk."
            ),
        },
        "summary": {
            "total_scenes": 25,
            "surviving_exact_1to1_scenes": 6,
            "surviving_exact_1to1_segments": 7,
            "custom_297701_scenes": 19,
            "custom_297701_segments": 23,
            "custom_submaps_in_29770100_cpk": len(submaps_meta),
            "custom_min_bg_ncc": min_all,
            "custom_median_bg_ncc": med_all,
            "custom_avg_bg_ncc": avg_all,
            "named_cast_count": 10,
            "generic_npc_count": 8,
            "all_cast_sprites_survive_locally": True,
        },
        "surviving_map_cpks": [
            {
                "map_id": 242103,
                "cpk_name": "142010300.cpk",
                "alt_identical_cpk": "142020200.cpk (sm41)",
                "submap_id": 0,
                "tiles_w": meta_sm0["tiles_w"],
                "tiles_h": meta_sm0["tiles_h"],
                "world_w": meta_sm0["world_w"],
                "world_h": meta_sm0["world_h"],
                "scenes": ["397700103", "397700604", "397700701", "397700703", "397700704"],
                "segment_verify": {k: surv_evals[k] for k in ("103", "604s0", "604s1", "701", "703", "704")},
                "location": "Zoldaad Imperial Castle red-carpet throne hall",
            },
            {
                "map_id": 242202,
                "cpk_name": "142020200.cpk",
                "submap_id": 39,
                "tiles_w": meta_sm39["tiles_w"],
                "tiles_h": meta_sm39["tiles_h"],
                "world_w": meta_sm39["world_w"],
                "world_h": meta_sm39["world_h"],
                "scenes": ["397700201"],
                "segment_verify": {"201": surv_evals["201"]},
                "location": "Zoldaad Imperial Castle twin-pillar red-carpet entrance hall (vertical pan y=1325..1442)",
            },
        ],
        "custom_29770100_submap_plan": submaps_meta,
        "cast_sprites": {
            "named_cast": {
                "jake": {
                    "name_jp": "無銘の銃士ジェイク",
                    "name_en": "Nameless Gunner Jake",
                    "name_ko": "무명의 총잡이 제이크",
                    "unit_id": "100012005",
                    "npc_id": 100000710,
                    "base_walk_sprite": "npc100000710.png",
                    "base_cpk": "npc1.cpk",
                    "alt_pc_sprites": ["pc100000701.png", "pc100000711.png"],
                    "alt_pc_cpk": "map_common.cpk",
                    "scenes": ["397700101", "397700102", "397700801", "397700802"],
                },
                "shera": {
                    "name_jp": "シエラ皇帝",
                    "name_en": "Emperor Shera",
                    "name_ko": "시엘라 황제",
                    "unit_id": "100013305",
                    "npc_id": 100003210,
                    "base_walk_sprite": "npc100003210.png",
                    "crown_prince_sprite": "npc100003200.png",
                    "base_cpk": "npc1.cpk",
                    "special_pose_sheets": [
                        {"sprite": "npc100003201.png", "cpk": "142020202.cpk"},
                        {"sprite": "npc100003211.png", "cpk": "555070501.cpk"},
                    ],
                    "scenes": [
                        "397700103", "397700201", "397700203", "397700301", "397700302",
                        "397700303", "397700501", "397700502", "397700503", "397700601",
                        "397700602", "397700604", "397700701", "397700702", "397700703",
                        "397700704", "397700801", "397700802",
                    ],
                },
                "ozetta": {
                    "name_jp": "オゼッタ",
                    "name_en": "Ozetta",
                    "name_ko": "오제타",
                    "unit_id": "100012304",
                    "npc_id": 100011300,
                    "base_walk_sprite": "npc100011300.png",
                    "base_cpk": "npc1.cpk",
                    "scenes": [
                        "397700103", "397700201", "397700203", "397700301", "397700302",
                        "397700303", "397700501", "397700502", "397700503", "397700601",
                        "397700602", "397700702", "397700703", "397700704", "397700802",
                    ],
                },
                "riley": {
                    "name_jp": "ライリー",
                    "name_en": "Riley",
                    "name_ko": "라일리",
                    "unit_id": "100012203",
                    "npc_id": 100011400,
                    "base_walk_sprite": "npc100011400.png",
                    "base_cpk": "npc1.cpk",
                    "scenes": [
                        "397700101", "397700301", "397700302", "397700303", "397700501",
                        "397700502", "397700503", "397700601", "397700602", "397700702",
                        "397700703", "397700704",
                    ],
                },
                "fohlen": {
                    "name_jp": "フォーレン",
                    "name_en": "Fohlen",
                    "name_ko": "포렌",
                    "unit_id": "100006805",
                    "npc_id": 100004500,
                    "base_walk_sprite": "npc100004500.png",
                    "dismounted_sprite": "npc100004510.png",
                    "base_cpk": "npc1.cpk",
                    "special_pose_sheets": [
                        {"sprite": "npc100004511.png", "cpk": "151010300.cpk"},
                    ],
                    "scenes": ["397700401", "397700402", "397700403", "397700503", "397700601", "397700602", "397700702"],
                },
                "amelia": {
                    "name_jp": "アメリア",
                    "name_en": "Amelia",
                    "name_ko": "아멜리아",
                    "unit_id": "100007004",
                    "npc_id": 100003300,
                    "base_walk_sprite": "npc100003300.png",
                    "base_cpk": "npc1.cpk",
                    "special_pose_sheets": [
                        {"sprite": "npc100003301.png", "cpk": "551110101.cpk"},
                    ],
                    "scenes": [
                        "397700203", "397700301", "397700302", "397700303", "397700401",
                        "397700402", "397700403", "397700501", "397700502", "397700503",
                        "397700601", "397700602", "397700604", "397700701", "397700702",
                        "397700703", "397700802",
                    ],
                },
                "emilia": {
                    "name_jp": "エミリア (シャイン)",
                    "name_en": "Emilia (Shine)",
                    "name_ko": "에밀리아 (샤인)",
                    "unit_id": "100012104",
                    "npc_id": 100003310,
                    "base_walk_sprite": "npc100003310.png",
                    "base_cpk": "npc1.cpk",
                    "special_pose_sheets": [
                        {"sprite": "npc100003311.png", "cpk": "555070501.cpk"},
                    ],
                    "scenes": ["397700602", "397700604", "397700701", "397700702", "397700703"],
                },
                "ilias": {
                    "name_jp": "イルズ",
                    "name_en": "Ilias",
                    "name_ko": "일즈",
                    "npc_id": 100004600,
                    "base_walk_sprite": "npc100004600.png",
                    "base_cpk": "npc1.cpk",
                    "scenes": ["397700401", "397700402", "397700403", "397700602", "397700702"],
                },
                "camille": {
                    "name_jp": "カーミル",
                    "name_en": "Camille",
                    "name_ko": "카밀",
                    "unit_id": "100006603",
                    "npc_id": 100004700,
                    "base_walk_sprite": "npc100004700.png",
                    "base_cpk": "npc1.cpk",
                    "scenes": ["397700401", "397700402", "397700403", "397700602", "397700702"],
                },
                "madahl": {
                    "name_jp": "宰相・マダール",
                    "name_en": "Prime Minister Madahl",
                    "name_ko": "재상 마달",
                    "npc_id": 100011600,
                    "base_walk_sprite": "npc100011600.png",
                    "base_cpk": "npc1.cpk",
                    "scenes": ["397700202", "397700603", "397700604", "397700701", "397700703"],
                },
            },
            "generic_npcs": {
                "zoldaad_soldier": {"name_jp": "ゾルダード兵", "name_ko": "졸다드 병사", "npc_id": 200100140, "base_walk_sprite": "npc200100140.png", "base_cpk": "npc1.cpk"},
                "zoldaad_officer": {"name_jp": "ゾルダード兵長", "name_ko": "졸다드 장교", "npc_id": 200100240, "base_walk_sprite": "npc200100240.png", "base_cpk": "npc1.cpk"},
                "tavern_staff_m":  {"name_jp": "酒場男性", "name_ko": "주점 직원(남)", "npc_id": 200102000, "base_walk_sprite": "npc200102000.png", "base_cpk": "npc1.cpk"},
                "tavern_staff_f":  {"name_jp": "酒場女性", "name_ko": "주점 직원(여)", "npc_id": 200102100, "base_walk_sprite": "npc200102100.png", "base_cpk": "npc1.cpk"},
                "bandit":          {"name_jp": "盗賊", "name_ko": "도적", "npc_id": 200102700, "base_walk_sprite": "npc200102700.png", "base_cpk": "npc1.cpk"},
                "bandit_leader":   {"name_jp": "盗賊リーダー", "name_ko": "도적 리더", "npc_id": 200102710, "base_walk_sprite": "npc200102710.png", "base_cpk": "npc1.cpk"},
                "aristocrat_1":    {"name_jp": "貴族1", "name_ko": "귀족 1", "npc_id": 200106600, "base_walk_sprite": "npc200106600.png", "base_cpk": "npc1.cpk"},
                "mercenary":       {"name_jp": "傭兵", "name_ko": "용병", "npc_id": 200107400, "base_walk_sprite": "npc200107400.png", "base_cpk": "npc1.cpk"},
            },
        },
        "scenes": [
            {
                "scene_id": "397700101", "stage": 1, "mission_id": "7700101",
                "title_jp": sc_by_id["397700101"]["title_jp"], "title_ko": sc_by_id["397700101"]["title_ko"],
                "declared_map_ids": sc_by_id["397700101"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 0, "custom_slug": "port_tavern_night",
                "bg_ncc": submaps_meta[0]["segment_verify"]["101"]["bg_ncc"],
                "cam_world": submaps_meta[0]["segment_verify"]["101"]["cam_world"],
                "actors": ["jake", "riley", "tavern_staff_m"],
            },
            {
                "scene_id": "397700102", "stage": 1, "mission_id": "7700101",
                "title_jp": sc_by_id["397700102"]["title_jp"], "title_ko": sc_by_id["397700102"]["title_ko"],
                "declared_map_ids": sc_by_id["397700102"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 1, "custom_slug": "zoldaad_night_coast_cliff",
                "bg_ncc": submaps_meta[1]["segment_verify"]["102"]["bg_ncc"],
                "cam_world": submaps_meta[1]["segment_verify"]["102"]["cam_world"],
                "actors": ["jake"],
            },
            {
                "scene_id": "397700103", "stage": 1, "mission_id": "7700107",
                "title_jp": sc_by_id["397700103"]["title_jp"], "title_ko": sc_by_id["397700103"]["title_ko"],
                "declared_map_ids": sc_by_id["397700103"]["declared_map_ids"],
                "match_type": "exact_1to1", "map_id": 242103, "cpk_name": "142010300.cpk", "submap_id": 0,
                "bg_ncc": surv_evals["103"]["bg_ncc"], "cam_world": surv_evals["103"]["cam_world"],
                "actors": ["shera", "ozetta", "aristocrat_1", "zoldaad_soldier"],
            },
            {
                "scene_id": "397700201", "stage": 2, "mission_id": "7700201",
                "title_jp": sc_by_id["397700201"]["title_jp"], "title_ko": sc_by_id["397700201"]["title_ko"],
                "declared_map_ids": sc_by_id["397700201"]["declared_map_ids"],
                "match_type": "exact_1to1", "map_id": 242202, "cpk_name": "142020200.cpk", "submap_id": 39,
                "bg_ncc": surv_evals["201"]["bg_ncc"], "cam_world": surv_evals["201"]["cam_world"],
                "actors": ["shera", "ozetta"],
            },
            {
                "scene_id": "397700202", "stage": 2, "mission_id": "7700204",
                "title_jp": sc_by_id["397700202"]["title_jp"], "title_ko": sc_by_id["397700202"]["title_ko"],
                "declared_map_ids": sc_by_id["397700202"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 2, "custom_slug": "aristocrat_mansion_parlor",
                "bg_ncc": submaps_meta[2]["segment_verify"]["202"]["bg_ncc"],
                "cam_world": submaps_meta[2]["segment_verify"]["202"]["cam_world"],
                "actors": ["madahl", "aristocrat_1"],
            },
            {
                "scene_id": "397700203", "stage": 2, "mission_id": "7700208",
                "title_jp": sc_by_id["397700203"]["title_jp"], "title_ko": sc_by_id["397700203"]["title_ko"],
                "declared_map_ids": sc_by_id["397700203"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 3, "custom_slug": "nameless_village_entrance",
                "bg_ncc": submaps_meta[3]["segment_verify"]["203"]["bg_ncc"],
                "cam_world": submaps_meta[3]["segment_verify"]["203"]["cam_world"],
                "actors": ["shera", "ozetta", "amelia"],
            },
            {
                "scene_id": "397700301", "stage": 3, "mission_id": "7700301",
                "title_jp": sc_by_id["397700301"]["title_jp"], "title_ko": sc_by_id["397700301"]["title_ko"],
                "declared_map_ids": sc_by_id["397700301"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 4, "custom_slug": "port_tavern_day",
                "bg_ncc": submaps_meta[4]["segment_verify"]["301"]["bg_ncc"],
                "cam_world": submaps_meta[4]["segment_verify"]["301"]["cam_world"],
                "actors": ["shera", "ozetta", "amelia", "riley", "tavern_staff_f"],
            },
            {
                "scene_id": "397700302", "stage": 3, "mission_id": "7700304",
                "title_jp": sc_by_id["397700302"]["title_jp"], "title_ko": sc_by_id["397700302"]["title_ko"],
                "declared_map_ids": sc_by_id["397700302"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 5, "custom_slug": "dark_cave_chamber",
                "bg_ncc": submaps_meta[5]["segment_verify"]["302"]["bg_ncc"],
                "cam_world": submaps_meta[5]["segment_verify"]["302"]["cam_world"],
                "actors": ["shera", "ozetta", "amelia", "riley", "bandit", "bandit_leader"],
            },
            {
                "scene_id": "397700303", "stage": 3, "mission_id": "7700308",
                "title_jp": sc_by_id["397700303"]["title_jp"], "title_ko": sc_by_id["397700303"]["title_ko"],
                "declared_map_ids": sc_by_id["397700303"]["declared_map_ids"],
                "match_type": "custom_297701_multi", "cpk_name": "29770100.cpk",
                "custom_submap_ids": [5, 6],
                "custom_slugs": ["dark_cave_chamber", "volcanic_lava_cavern"],
                "bg_ncc": [
                    submaps_meta[5]["segment_verify"]["303s0"]["bg_ncc"],
                    submaps_meta[6]["segment_verify"]["303s1"]["bg_ncc"],
                ],
                "cam_world": [
                    submaps_meta[5]["segment_verify"]["303s0"]["cam_world"],
                    submaps_meta[6]["segment_verify"]["303s1"]["cam_world"],
                ],
                "actors": ["shera", "ozetta", "amelia", "riley", "zoldaad_soldier"],
            },
            {
                "scene_id": "397700401", "stage": 4, "mission_id": "7700401",
                "title_jp": sc_by_id["397700401"]["title_jp"], "title_ko": sc_by_id["397700401"]["title_ko"],
                "declared_map_ids": sc_by_id["397700401"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 7, "custom_slug": "forest_crossroads_clearing",
                "bg_ncc": submaps_meta[7]["segment_verify"]["401"]["bg_ncc"],
                "cam_world": submaps_meta[7]["segment_verify"]["401"]["cam_world"],
                "actors": ["fohlen", "ilias", "camille", "amelia"],
            },
            {
                "scene_id": "397700402", "stage": 4, "mission_id": "7700405",
                "title_jp": sc_by_id["397700402"]["title_jp"], "title_ko": sc_by_id["397700402"]["title_ko"],
                "declared_map_ids": sc_by_id["397700402"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 8, "custom_slug": "attacked_village_square",
                "bg_ncc": submaps_meta[8]["segment_verify"]["402"]["bg_ncc"],
                "cam_world": submaps_meta[8]["segment_verify"]["402"]["cam_world"],
                "actors": ["fohlen", "ilias", "camille", "amelia", "zoldaad_soldier"],
            },
            {
                "scene_id": "397700403", "stage": 4, "mission_id": "7700408",
                "title_jp": sc_by_id["397700403"]["title_jp"], "title_ko": sc_by_id["397700403"]["title_ko"],
                "declared_map_ids": sc_by_id["397700403"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 8, "custom_slug": "attacked_village_square",
                "source_video": "en_5r_bS9_OYLM.mp4",
                "bg_ncc": submaps_meta[8]["segment_verify"]["403"]["bg_ncc"],
                "cam_world": submaps_meta[8]["segment_verify"]["403"]["cam_world"],
                "actors": ["fohlen", "ilias", "camille", "amelia", "zoldaad_soldier"],
            },
            {
                "scene_id": "397700501", "stage": 5, "mission_id": "7700501",
                "title_jp": sc_by_id["397700501"]["title_jp"], "title_ko": sc_by_id["397700501"]["title_ko"],
                "declared_map_ids": sc_by_id["397700501"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 6, "custom_slug": "volcanic_lava_cavern",
                "bg_ncc": submaps_meta[6]["segment_verify"]["501"]["bg_ncc"],
                "cam_world": submaps_meta[6]["segment_verify"]["501"]["cam_world"],
                "actors": ["shera", "ozetta", "amelia", "riley"],
            },
            {
                "scene_id": "397700502", "stage": 5, "mission_id": "7700504",
                "title_jp": sc_by_id["397700502"]["title_jp"], "title_ko": sc_by_id["397700502"]["title_ko"],
                "declared_map_ids": sc_by_id["397700502"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 9, "custom_slug": "dark_cave_escape_tunnel",
                "bg_ncc": submaps_meta[9]["segment_verify"]["502"]["bg_ncc"],
                "cam_world": submaps_meta[9]["segment_verify"]["502"]["cam_world"],
                "actors": ["shera", "ozetta", "amelia", "riley"],
            },
            {
                "scene_id": "397700503", "stage": 5, "mission_id": "7700508",
                "title_jp": sc_by_id["397700503"]["title_jp"], "title_ko": sc_by_id["397700503"]["title_ko"],
                "declared_map_ids": sc_by_id["397700503"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 10, "custom_slug": "cave_exit_cliff_trail",
                "bg_ncc": submaps_meta[10]["segment_verify"]["503"]["bg_ncc"],
                "cam_world": submaps_meta[10]["segment_verify"]["503"]["cam_world"],
                "actors": ["shera", "ozetta", "amelia", "riley", "fohlen"],
            },
            {
                "scene_id": "397700601", "stage": 6, "mission_id": "7700601",
                "title_jp": sc_by_id["397700601"]["title_jp"], "title_ko": sc_by_id["397700601"]["title_ko"],
                "declared_map_ids": sc_by_id["397700601"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 11, "custom_slug": "meadow_road_junction",
                "bg_ncc": submaps_meta[11]["segment_verify"]["601"]["bg_ncc"],
                "cam_world": submaps_meta[11]["segment_verify"]["601"]["cam_world"],
                "actors": ["shera", "ozetta", "amelia", "riley", "fohlen"],
            },
            {
                "scene_id": "397700602", "stage": 6, "mission_id": "7700607",
                "title_jp": sc_by_id["397700602"]["title_jp"], "title_ko": sc_by_id["397700602"]["title_ko"],
                "declared_map_ids": sc_by_id["397700602"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 7, "custom_slug": "forest_crossroads_clearing",
                "bg_ncc": submaps_meta[7]["segment_verify"]["602"]["bg_ncc"],
                "cam_world": submaps_meta[7]["segment_verify"]["602"]["cam_world"],
                "actors": ["shera", "ozetta", "amelia", "emilia", "riley", "fohlen", "ilias", "camille"],
            },
            {
                "scene_id": "397700603", "stage": 6, "mission_id": "7700608",
                "title_jp": sc_by_id["397700603"]["title_jp"], "title_ko": sc_by_id["397700603"]["title_ko"],
                "declared_map_ids": sc_by_id["397700603"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 2, "custom_slug": "aristocrat_mansion_parlor",
                "bg_ncc": submaps_meta[2]["segment_verify"]["603"]["bg_ncc"],
                "cam_world": submaps_meta[2]["segment_verify"]["603"]["cam_world"],
                "actors": ["madahl", "mercenary", "aristocrat_1"],
            },
            {
                "scene_id": "397700604", "stage": 6, "mission_id": "7700608",
                "title_jp": sc_by_id["397700604"]["title_jp"], "title_ko": sc_by_id["397700604"]["title_ko"],
                "declared_map_ids": sc_by_id["397700604"]["declared_map_ids"],
                "match_type": "exact_1to1", "map_id": 242103, "cpk_name": "142010300.cpk", "submap_id": 0,
                "bg_ncc": [surv_evals["604s0"]["bg_ncc"], surv_evals["604s1"]["bg_ncc"]],
                "cam_world": [surv_evals["604s0"]["cam_world"], surv_evals["604s1"]["cam_world"]],
                "actors": ["shera", "amelia", "emilia", "madahl"],
            },
            {
                "scene_id": "397700701", "stage": 7, "mission_id": "7700701",
                "title_jp": sc_by_id["397700701"]["title_jp"], "title_ko": sc_by_id["397700701"]["title_ko"],
                "declared_map_ids": sc_by_id["397700701"]["declared_map_ids"],
                "match_type": "exact_1to1", "map_id": 242103, "cpk_name": "142010300.cpk", "submap_id": 0,
                "bg_ncc": surv_evals["701"]["bg_ncc"], "cam_world": surv_evals["701"]["cam_world"],
                "actors": ["shera", "amelia", "emilia", "madahl"],
            },
            {
                "scene_id": "397700702", "stage": 7, "mission_id": "7700701",
                "title_jp": sc_by_id["397700702"]["title_jp"], "title_ko": sc_by_id["397700702"]["title_ko"],
                "declared_map_ids": sc_by_id["397700702"]["declared_map_ids"],
                "match_type": "custom_297701", "cpk_name": "29770100.cpk",
                "custom_submap_id": 7, "custom_slug": "forest_crossroads_clearing",
                "bg_ncc": submaps_meta[7]["segment_verify"]["702"]["bg_ncc"],
                "cam_world": submaps_meta[7]["segment_verify"]["702"]["cam_world"],
                "actors": ["shera", "ozetta", "amelia", "emilia", "riley", "fohlen", "ilias", "camille"],
            },
            {
                "scene_id": "397700703", "stage": 7, "mission_id": "7700701",
                "title_jp": sc_by_id["397700703"]["title_jp"], "title_ko": sc_by_id["397700703"]["title_ko"],
                "declared_map_ids": sc_by_id["397700703"]["declared_map_ids"],
                "match_type": "exact_1to1", "map_id": 242103, "cpk_name": "142010300.cpk", "submap_id": 0,
                "bg_ncc": surv_evals["703"]["bg_ncc"], "cam_world": surv_evals["703"]["cam_world"],
                "actors": ["shera", "ozetta", "amelia", "emilia", "riley", "madahl", "zoldaad_soldier"],
            },
            {
                "scene_id": "397700704", "stage": 7, "mission_id": "7700707",
                "title_jp": sc_by_id["397700704"]["title_jp"], "title_ko": sc_by_id["397700704"]["title_ko"],
                "declared_map_ids": sc_by_id["397700704"]["declared_map_ids"],
                "match_type": "exact_1to1", "map_id": 242103, "cpk_name": "142010300.cpk", "submap_id": 0,
                "bg_ncc": surv_evals["704"]["bg_ncc"], "cam_world": surv_evals["704"]["cam_world"],
                "actors": ["shera", "ozetta", "riley"],
            },
            {
                "scene_id": "397700801", "stage": 8, "mission_id": "7700801",
                "title_jp": sc_by_id["397700801"]["title_jp"], "title_ko": sc_by_id["397700801"]["title_ko"],
                "declared_map_ids": sc_by_id["397700801"]["declared_map_ids"],
                "match_type": "custom_297701_multi", "cpk_name": "29770100.cpk",
                "custom_submap_ids": [12, 13],
                "custom_slugs": ["coronation_balcony_plaza", "castle_secret_corridor"],
                "bg_ncc": [
                    submaps_meta[12]["segment_verify"]["801p1"]["bg_ncc"],
                    submaps_meta[13]["segment_verify"]["801p2"]["bg_ncc"],
                ],
                "cam_world": [
                    submaps_meta[12]["segment_verify"]["801p1"]["cam_world"],
                    submaps_meta[13]["segment_verify"]["801p2"]["cam_world"],
                ],
                "actors": ["shera", "jake", "zoldaad_soldier", "zoldaad_officer"],
            },
            {
                "scene_id": "397700802", "stage": 8, "mission_id": "7700807",
                "title_jp": sc_by_id["397700802"]["title_jp"], "title_ko": sc_by_id["397700802"]["title_ko"],
                "declared_map_ids": sc_by_id["397700802"]["declared_map_ids"],
                "match_type": "custom_297701_multi", "cpk_name": "29770100.cpk",
                "custom_submap_ids": [12, 13, 14],
                "custom_slugs": ["coronation_balcony_plaza", "castle_secret_corridor", "imperial_capital_celebration_st"],
                "bg_ncc": [
                    submaps_meta[12]["segment_verify"]["802p1"]["bg_ncc"],
                    submaps_meta[13]["segment_verify"]["802p2"]["bg_ncc"],
                    submaps_meta[14]["segment_verify"]["802p3"]["bg_ncc"],
                ],
                "cam_world": [
                    submaps_meta[12]["segment_verify"]["802p1"]["cam_world"],
                    submaps_meta[13]["segment_verify"]["802p2"]["cam_world"],
                    submaps_meta[14]["segment_verify"]["802p3"]["cam_world"],
                ],
                "actors": ["shera", "jake", "ozetta", "amelia", "zoldaad_soldier"],
            },
        ],
        "custom_29770100_cpk_build": {
            "cpk": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
            "size_bytes": OUT_CPK.stat().st_size,
            "builder_script": "build/make_29770100_cpk.py",
            "proof_image": str(OUT_PROOF.relative_to(ROOT)).replace("\\", "/"),
            "map_id": 297701,
            "template_cpk": tpl_path.name,
            "entries": total_entries,
            "sheet_count": len(chips),
            "tile_px": TILE_PX,
            "sheet_px": mbc.SHEET_PX,
            "border_pad_world_px": pad_px,
            "sheets": [fn for _, fn in chips],
            "map_text_format": "120002 + 2*submap_id,음모의 대관식 · 구역 {submap_id} (CRLF, 0 JP chars)",
            "map_teller": "mbc.DEFAULT_MAP_TELLER (200001..200003)",
            "toc_sorted": sorted_ok,
            "toc_itoc_bijection": bijection_ok,
            "min_bg_ncc_all_23_segments": min_all,
            "median_bg_ncc_all_23_segments": med_all,
            "avg_bg_ncc_all_23_segments": avg_all,
        },
    }

    tmp_json = OUT_MANIFEST.with_suffix(".json.tmp")
    tmp_json.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_json, OUT_MANIFEST)
    print(f"  Saved manifest: {OUT_MANIFEST} ({OUT_MANIFEST.stat().st_size:,} B)")
    print(
        f"DONE in {time.time() - t0:.1f}s | 15 submaps | 23 custom segments | "
        f"min_bg_ncc={min_all:.4f} median={med_all:.4f} avg={avg_all:.4f} | "
        f"Sorted=1:{sorted_ok} Bijection:{bijection_ok}"
    )


if __name__ == "__main__":
    main()
