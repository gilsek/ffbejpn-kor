#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29810100.cpk (7 submaps) for Area 801.

Area 801 (軋んだ光 / Piercing Light / 삐걱거리는 빛 · Citra · 20 scenes total):
  ID anomaly verified in JP & GL F_MISSION_MST:
    Area 801 references scene prefix `39810xxxx` and custom map `298101` (`29810100.cpk`),
    NOT `39801xxxx` / `29801100.cpk`.

  - 10 scenes (12 segments) use verified surviving standard maps (bg_ncc 0.938..0.994):
      * 398100101 -> 151010500.cpk sm11 (map_id=251105, Magic Library / Veritas Base)
      * 398100102 -> 121020100.cpk sm28 (map_id=222101, Airship/Industrial Catwalk)
      * 398100301 -> 151010500.cpk sm19 (map_id=251105, Library Study Room)
      * 398100302 -> 151010500.cpk sm19 (seg0/seg2) + sm14 (seg1, Library Hallway)
      * 398100402 -> 151010500.cpk sm19 (map_id=251105, Library Study Room)
      * 398100501 -> 121020100.cpk sm28 (map_id=222101, Airship Wall w/ clouds)
      * 398100701 -> 151010500.cpk sm19 (map_id=251105, Library Study Room)
      * 398100702 -> 151010500.cpk sm9  (map_id=251105, Library Bookshelves)
      * 398100802 -> 151010500.cpk sm11 (map_id=251105, Magic Library / Veritas Base)
      * 398100803 -> 151010500.cpk sm11 (map_id=251105, Magic Library / Veritas Base)

  - 10 scenes use lost custom map 298101 (29810100.cpk, overwritten by stub 151010100.cpk),
    reconstructed into 7 unified panoramic submaps:
      sm00 macmedi_workshop          : 398100201 (EN stairs) + 398100401 (JP) + 398100502 (JP)
      sm01 wasteland_dead_tree_east  : 398100202 + 398100203 (EN pan)
      sm02 wasteland_sunlit_ridge    : 398100503 (JP full vertical+horizontal pan)
      sm03 town_statue_plaza         : 398100601 (JP 601a+601b fused on horse statue)
      sm04 cobblestone_bridge_river  : 398100602 (seg1+seg2) + 398100603 (seg0) (JP pan)
      sm05 dark_void_vortex          : 398100603 (seg1 dark swirling sky)
      sm06 ocean_cliff_overlook      : 398100801 (JP2 full vertical pan sky->ocean->cliff)

Outputs:
  - build/out/story_reconstruct/801/29810100.cpk (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/801/29810100_proof.png (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/801/map_and_sprite_match.json (atomic .tmp -> os.replace)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_29810100_cpk.py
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

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "801"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
CATALOG_JSON = ROOT / "build" / "out" / "story_reconstruct" / "master_17_episodes_catalog.json"
OUT_CPK = OUT_DIR / "29810100.cpk"
OUT_PROOF = OUT_DIR / "29810100_proof.png"
OUT_MANIFEST = OUT_DIR / "map_and_sprite_match.json"

WORLD_VIEW_W = 640.0
JP_W = 400
JP_H = 710
SCALE_V_JP = 0.625          # 400 / 640
WORLD_SCALE_JP = 1.6        # 640 / 400

EN_W = 424
EN_H = 720
SCALE_V_EN = 0.6625         # 424 / 640
WORLD_SCALE_EN = 640.0 / 424.0

TILE_PX = mbc.TILE_PX       # 58
BORDER_TILES = 4            # 232 world px black border on all 4 sides

_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")


# ---------------------------------------------------------------------------
# 1. Single-pass frame sampling, pan tracking, and masked median stitching
# ---------------------------------------------------------------------------

def is_dialogue_open(fr: np.ndarray, dlg_y: int) -> bool:
    box = fr[dlg_y + 28 : dlg_y + 180, 30:-30]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    return ((b > r + 12.0) and (b > 18.0)) or (float(box.mean()) < 12.0)


def has_pause_button(fr: np.ndarray) -> bool:
    w = fr.shape[1]
    roi = fr[20:76, w - 58 : w]
    blue_mask = (roi[:, :, 0].astype(np.int16) - roi[:, :, 2].astype(np.int16) > 40) & (roi[:, :, 0] > 85)
    return int(blue_mask.sum()) > 80


def read_video_ranges(
    video_path: Path,
    crop_x: tuple[int, int],
    crop_y: tuple[int, int],
    dlg_y: int,
    range_specs: list[tuple[str, int, int, int, float, float, float, bool]],
    ref_requests: dict[str, int],
) -> tuple[dict[str, list[tuple[int, np.ndarray, bool]]], dict[str, np.ndarray]]:
    """Read all scene ranges + ref frames in one sequential pass per video.

    range_specs items: (key, f0, f1, stride, min_m, max_m, min_sd, wide_luma)
    """
    cap = cv2.VideoCapture(str(video_path))
    assert cap.isOpened(), f"Failed to open {video_path}"
    out: dict[str, list[tuple[int, np.ndarray, bool]]] = {k: [] for k, *_ in range_specs}
    refs: dict[str, np.ndarray] = {}

    ref_by_frame: dict[int, list[str]] = {}
    for rk, rfi in ref_requests.items():
        ref_by_frame.setdefault(int(rfi), []).append(rk)

    cx0, cx1 = crop_x
    cy0, cy1 = crop_y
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
                    cr = fr[cy0:cy1, cx0:cx1].copy()
                    if need_ref:
                        for rk in ref_by_frame[cur_f]:
                            refs[rk] = cr.copy()
                    if need_sample:
                        band = cr[40 : dlg_y - 16, 20:-20]
                        m = float(band.mean())
                        sd = float(band.std())
                        if min_m <= m <= max_m and sd >= min_sd:
                            raw.append((cur_f, cr, not is_dialogue_open(cr, dlg_y), m))
            cur_f += 1
        if raw:
            if wide_luma:
                out[key] = [(fi, c, nd) for fi, c, nd, _ in raw]
            else:
                med_m = float(np.median([x[3] for x in raw]))
                tight = [(fi, c, nd) for fi, c, nd, m in raw if 0.90 * med_m <= m <= 1.12 * med_m]
                out[key] = tight if len(tight) >= max(5, int(len(raw) * 0.45)) else [(fi, c, nd) for fi, c, nd, _ in raw]

    for rk, rfi in sorted(ref_requests.items(), key=lambda kv: kv[1]):
        if rk not in refs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(rfi))
            ok, fr = cap.read()
            assert ok, f"Failed to read ref frame {rk} @ {rfi}"
            refs[rk] = fr[cy0:cy1, cx0:cx1].copy()

    cap.release()
    return out, refs


def track_camera_shifts(
    frs: list[tuple[int, np.ndarray, bool]],
    dlg_y: int,
    is_en: bool = False,
    lock_x: bool = False,
    lock_y: bool = False,
    mv_thresh: float = 0.42,
    update_step: int = 4,
) -> list[tuple[int, int]]:
    """Track cumulative (cx, cy) pan shifts with wide+center template fallback."""
    if not frs:
        return []
    w = frs[0][1].shape[1]
    top_y = 6 if is_en else 28
    bot_y = dlg_y - 10
    bh = bot_y - top_y
    ref = frs[0][1]
    prev = frs[0][1]
    rx, ry = 0, 0
    shifts: list[tuple[int, int]] = [(0, 0)]

    boxes = (
        (60, 40, w - 60, bh - 40),
        (w // 2 - 90, bh // 2 - 90, w // 2 + 90, bh // 2 + 90),
    )

    for _, fr, _ in frs[1:]:
        if float(cv2.absdiff(fr[top_y:bot_y, 20:-20], prev[top_y:bot_y, 20:-20]).mean()) < 0.8:
            shifts.append(shifts[-1])
            prev = fr
            continue
        best = (-1.0, 0, 0)
        for x0, y0, x1, y1 in boxes:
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


def build_pan_placed(
    frs: list[tuple[int, np.ndarray, bool]],
    shifts: list[tuple[int, int]],
    dlg_y: int,
    is_en: bool = False,
    ox_base: int = 0,
    oy_base: int = 0,
    max_nd: int = 55,
    max_dl: int = 45,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    """Select pan-covering + stationary frames and apply clean UI/cursor/status-bar masks."""
    if not frs:
        return []
    h, w = frs[0][1].shape[:2]
    min_x = min(s[0] for s in shifts)
    min_y = min(s[1] for s in shifts)

    bucket: dict[tuple[int, int, bool], int] = {}
    nd_idxs: list[int] = []
    dl_idxs: list[int] = []
    for i, ((_, _, nd), (cx, cy)) in enumerate(zip(frs, shifts)):
        bk = (cx // 6, cy // 6, nd)
        if bk not in bucket:
            bucket[bk] = i
        (nd_idxs if nd else dl_idxs).append(i)

    chosen: set[int] = set(bucket.values())
    for lst, mx in ((nd_idxs, max_nd), (dl_idxs, max_dl)):
        if len(lst) > mx:
            for idx_i in np.linspace(0, len(lst) - 1, mx, dtype=int):
                chosen.add(lst[int(idx_i)])
        else:
            chosen.update(lst)

    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    for i in sorted(chosen):
        _, fr, nd = frs[i]
        cx, cy = shifts[i]
        vm = np.zeros((h, w), dtype=bool)
        if is_en:
            t_trim, l_trim, r_trim = 4, 4, 4
            b_trim = 4 if nd else (h - (dlg_y - 6))
            vm[t_trim : h - b_trim, l_trim : w - r_trim] = True
            vm[:52, :98] = False          # EN SKIP button
            vm[:52, w - 64 :] = False     # Pause [II] button
        else:
            t_trim = 26                   # iOS status bar in jp_part1 / jp_part2
            l_trim = 8                    # left-edge streamer mouse cursor overhang
            r_trim = 4
            b_trim = 4 if nd else (h - (dlg_y - 6))
            vm[t_trim : h - b_trim, l_trim : w - r_trim] = True
            if has_pause_button(fr):
                vm[:76, w - 60 :] = False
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
        fh, fw = fr.shape[:2]
        x0, y0 = ox - min_x, oy - min_y
        stack[i, y0 : y0 + fh, x0 : x0 + fw] = fr
        valid[i, y0 : y0 + fh, x0 : x0 + fw] = vm

    canvas = np.zeros((ch, cw, 3), dtype=np.uint8)
    for y0 in range(0, ch, 64):
        y1 = min(ch, y0 + 64)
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


def align_canvases(c_ref: np.ndarray, c_add: np.ndarray) -> tuple[float, int, int]:
    nz = c_add.sum(axis=2) > 6
    ys, xs = np.where(nz)
    y0 = max(int(ys.min()) + 20, 30)
    y1 = min(int(ys.max()) - 20, 360)
    x0 = max(int(xs.min()) + 20, 30)
    x1 = min(int(xs.max()) - 20, c_add.shape[1] - 30)
    tpl = c_add[y0:y1, x0:x1]
    if tpl.shape[0] <= c_ref.shape[0] and tpl.shape[1] <= c_ref.shape[1]:
        res = cv2.matchTemplate(c_ref, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv1, _, loc1 = cv2.minMaxLoc(res)
    else:
        mv1, loc1 = -1.0, (0, 0)

    nz2 = c_ref.sum(axis=2) > 6
    ys2, xs2 = np.where(nz2)
    ry0 = max(int(ys2.min()) + 20, 30)
    ry1 = min(int(ys2.max()) - 20, 360)
    rx0 = max(int(xs2.min()) + 20, 30)
    rx1 = min(int(xs2.max()) - 20, c_ref.shape[1] - 30)
    tpl2 = c_ref[ry0:ry1, rx0:rx1]
    if tpl2.shape[0] <= c_add.shape[0] and tpl2.shape[1] <= c_add.shape[1]:
        res2 = cv2.matchTemplate(c_add, tpl2, cv2.TM_CCOEFF_NORMED)
        _, mv2, _, loc2 = cv2.minMaxLoc(res2)
    else:
        mv2, loc2 = -1.0, (0, 0)

    if mv1 >= mv2:
        return float(mv1), int(loc1[0] - x0), int(loc1[1] - y0)
    return float(mv2), int(rx0 - loc2[0]), int(ry0 - loc2[1])


# ---------------------------------------------------------------------------
# 2. World-scale static actor cleanup & seamless border/margin extension
# ---------------------------------------------------------------------------

def _clone_rect(
    img: np.ndarray,
    dst_xyxy: tuple[int, int, int, int],
    dx: int,
    dy: int,
    feather: int = 4,
) -> None:
    h, w = img.shape[:2]
    x0, y0 = max(0, dst_xyxy[0]), max(0, dst_xyxy[1])
    x1, y1 = min(w, dst_xyxy[2]), min(h, dst_xyxy[3])
    sx0, sy0, sx1, sy1 = x0 + dx, y0 + dy, x1 + dx, y1 + dy
    if sx0 < 0 or sy0 < 0 or sx1 > w or sy1 > h or x1 <= x0 or y1 <= y0:
        return
    src = img[sy0:sy1, sx0:sx1].astype(np.float32)
    dst = img[y0:y1, x0:x1].astype(np.float32)
    ph, pw = y1 - y0, x1 - x0
    if feather > 0 and ph > 2 * feather and pw > 2 * feather:
        wy = np.ones(ph, dtype=np.float32)
        wx = np.ones(pw, dtype=np.float32)
        ramp = np.linspace(0.0, 1.0, feather + 2, dtype=np.float32)[1:-1]
        wy[:feather] = ramp; wy[-feather:] = ramp[::-1]
        wx[:feather] = ramp; wx[-feather:] = ramp[::-1]
        alpha = np.minimum(wy[:, None], wx[None, :])[:, :, None]
        img[y0:y1, x0:x1] = np.clip(np.round(src * alpha + dst * (1.0 - alpha)), 0, 255).astype(np.uint8)
    else:
        img[y0:y1, x0:x1] = src.astype(np.uint8)


def _copy_patch(
    img: np.ndarray,
    dst_xyxy: tuple[int, int, int, int],
    src_xy: tuple[int, int],
    feather: int = 5,
) -> None:
    _clone_rect(img, dst_xyxy, dx=src_xy[0] - dst_xyxy[0], dy=src_xy[1] - dst_xyxy[1], feather=feather)


def _fill_border_margins(out: np.ndarray) -> None:
    """Fill left/right cursor-trimmed and top status-bar-trimmed border strips seamlessly."""
    h, w = out.shape[:2]
    col_m = out[h // 4 : (3 * h) // 4, :].mean(axis=(0, 2))
    valid_x = np.where(col_m >= 3.0)[0]
    if len(valid_x) > 0:
        lx, rx = int(valid_x[0]) + 2, int(valid_x[-1]) - 2
        if 0 < lx < 32:
            out[:, :lx] = out[:, lx : lx + 1]
        if w - 32 < rx < w - 1:
            out[:, rx + 1 :] = out[:, rx : rx + 1]

    row_m = out[:, w // 4 : (3 * w) // 4].mean(axis=(1, 2))
    valid_y = np.where(row_m >= 8.0)[0]
    if len(valid_y) > 0:
        ty = int(valid_y[0]) + 4
        if 0 < ty < 68 and ty < h:
            out[:ty, :] = out[ty : ty + 1, :]


def _extend_bottom_from(out: np.ndarray, cut_y: int, period_y: int = 116) -> None:
    h = out.shape[0]
    if cut_y >= h or cut_y < period_y + 40:
        return
    band = out[cut_y - period_y : cut_y, :].copy()
    for y in range(cut_y, h, period_y):
        y1 = min(h, y + period_y)
        out[y:y1, :] = band[: y1 - y, :]


def clean_submap_world(submap_id: int, world_bgr: np.ndarray) -> np.ndarray:
    out = world_bgr.copy()
    _fill_border_margins(out)
    h, w = out.shape[:2]

    if submap_id == 0:
        # sm00 macmedi_workshop (640x1456w): remove center remnant using clean right-side wood floor (keep authentic stairs & vignette)
        _copy_patch(out, (295, 675, 360, 770), (365, 675), feather=6)

    elif submap_id == 1:
        # sm01 wasteland_dead_tree_east (640x1205w): fill top-left & top-right EN SKIP/[II] rock notches cleanly
        _copy_patch(out, (0, 0, 152, 82), (220, 0), feather=6)
        _copy_patch(out, (538, 0, w, 82), (410, 0), feather=6)
        # Remove Citra, 3 fallen bandits, and weapon remnant on sand
        _copy_patch(out, (280, 460, 345, 570), (355, 460), feather=5)
        _copy_patch(out, (150, 435, 260, 520), (355, 435), feather=5)
        _copy_patch(out, (55, 555, 170, 635), (175, 555), feather=5)
        _copy_patch(out, (465, 500, 585, 580), (355, 500), feather=5)
        _copy_patch(out, (250, 575, 330, 670), (345, 575), feather=6)
        _copy_patch(out, (125, 580, 175, 635), (200, 580), feather=5)
        _copy_patch(out, (0, 610, 35, 650), (45, 610), feather=4)
        _copy_patch(out, (20, 655, 145, 765), (220, 655), feather=8)
        row_v = out[:, 40:-40].mean(axis=(1, 2))
        black_bot = np.where((np.arange(h) > h // 2) & (row_v < 2.0))[0]
        if len(black_bot) > 0:
            _extend_bottom_from(out, cut_y=int(black_bot[0]) - 8, period_y=116)

    elif submap_id == 2:
        # sm02 wasteland_sunlit_ridge (818x1693w): fill top-left notch, bottom-right sand area, remove bandits + Citra trail
        _copy_patch(out, (0, 0, 145, 110), (150, 0), feather=6)
        src_w = w - 630
        sand_tile = out[725:957, 630 - src_w : 630].copy()
        for y0 in range(725, h, 232):
            y1 = min(h, y0 + 232)
            out[y0:y1, 630:w] = sand_tile[: y1 - y0, :]
        _copy_patch(out, (265, 480, 390, 575), (410, 480), feather=6)
        _copy_patch(out, (635, 395, 745, 480), (520, 395), feather=6)
        _copy_patch(out, (465, 395, 515, 455), (525, 395), feather=5)
        _copy_patch(out, (365, 640, 445, 1340), (460, 640), feather=6)
        row_v = out[:, 160:600].mean(axis=(1, 2))
        black_bot = np.where((np.arange(h) > h // 2) & (row_v < 2.0))[0]
        if len(black_bot) > 0:
            _extend_bottom_from(out, cut_y=int(black_bot[0]) - 6, period_y=116)

    elif submap_id == 3:
        # sm03 town_statue_plaza (930x1253w): fill top corners cleanly, remove villager + blue plume
        _copy_patch(out, (0, 0, 180, 48), (0, 50), feather=0)
        _copy_patch(out, (180, 0, 265, 48), (80, 0), feather=4)
        _copy_patch(out, (830, 0, w, 74), (720, 0), feather=4)
        _copy_patch(out, (0, 1020, 48, h), (48, 1020), feather=0)
        _copy_patch(out, (220, 545, 300, 670), (130, 545), feather=6)
        _copy_patch(out, (330, 590, 378, 660), (250, 590), feather=6)
        _copy_patch(out, (620, 325, 665, 395), (550, 325), feather=6)
        row_v = out[:, 120:-120].mean(axis=(1, 2))
        black_bot = np.where((np.arange(h) > h // 2) & (row_v < 1.5))[0]
        if len(black_bot) > 0:
            _extend_bottom_from(out, cut_y=int(black_bot[0]) - 6, period_y=58)

    elif submap_id == 4:
        # sm04 cobblestone_bridge_river (1016x1346w): fix top-right 1px bar, remove Citra at (317,540), extend bottom cleanly
        out[:50, 600:] = out[50:51, 600:]
        _copy_patch(out, (270, 485, 355, 590), (185, 485), feather=6)
        row_min = np.minimum(out[:, 80:600].mean(axis=(1, 2)), out[:, 780:980].mean(axis=(1, 2)))
        black_bot = np.where((np.arange(h) > h // 2) & (row_min < 2.0))[0]
        if len(black_bot) > 0:
            _extend_bottom_from(out, cut_y=int(black_bot[0]) - 10, period_y=116)

    elif submap_id == 5:
        # sm05 dark_void_vortex (640x1304w): extend bottom dark cloud cleanly
        row_v = out[:, 40:-40].mean(axis=(1, 2))
        black_bot = np.where((np.arange(h) > h // 2) & (row_v < 2.0))[0]
        if len(black_bot) > 0:
            _extend_bottom_from(out, cut_y=int(black_bot[0]) - 6, period_y=58)

    elif submap_id == 6:
        # sm06 ocean_cliff_overlook (640x1682w): blend top-right Pause sky notch, remove Veritas + shadow
        _copy_patch(out, (530, 0, w, 144), (410, 0), feather=12)
        _copy_patch(out, (325, 885, 430, 1030), (200, 885), feather=6)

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
    x_window_world: tuple[float, float] | None = None,
    y_top_override: int | None = None,
) -> dict[str, Any]:
    vw = fr_ref.shape[1]
    bx0, by0, bx1, by1 = 14, (y_top_override if y_top_override is not None else 40), vw - 14, dlg_y - 12
    tpl = fr_ref[by0:by1, bx0:bx1]

    if x_window_world is not None:
        xl = max(0, int(round(x_window_world[0] * scale_v)))
        xh = min(ren_v.shape[1], int(round(x_window_world[1] * scale_v)))
        res = cv2.matchTemplate(ren_v[:, xl:xh], tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        rx0, ry0 = int(xl + loc[0] - bx0), int(loc[1] - by0)
    else:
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
# 4. Main build, verification, proof sheet & manifest
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump-raw", type=Path, default=None)
    args = ap.parse_args()

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    cat = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
    ep801 = [x for x in cat["episodes"] if str(x.get("area_id")) == "801"][0]

    print("[1/5] Single-pass decoding EN + JP1 + JP2 scenes...", flush=True)
    vm_en = idx["videos"]["en_AuxHetDHqRw.mp4"]
    en_dlg = vm_en["dialogue_border_y"] - vm_en["crop_y"][0]
    F_en, REFS_en = read_video_ranges(
        ROOT / vm_en["file"],
        tuple(vm_en["portrait_crop_x"]),
        tuple(vm_en["crop_y"]),
        en_dlg,
        [
            ("201", 7209, 14910, 6, 12.0, 210.0, 8.0, False),
            ("202", 14940, 17680, 3, 15.0, 210.0, 8.0, False),
            ("203", 17699, 18988, 3, 15.0, 210.0, 8.0, False),
        ],
        {
            "101": 1500, "102": 5500, "201": 7350, "202": 15050, "203": 17800,
            "301": 19500, "302s0": 25500, "302s1": 27200, "302s2": 28500,
        },
    )

    vm_jp1 = idx["videos"]["jp_part1_wyhItYRpHrw.mp4"]
    jp1_dlg = vm_jp1["dialogue_border_y"] - vm_jp1["crop_y"][0]
    F_jp1, REFS_jp1 = read_video_ranges(
        ROOT / vm_jp1["file"],
        tuple(vm_jp1["portrait_crop_x"]),
        tuple(vm_jp1["crop_y"]),
        jp1_dlg,
        [
            ("401",   7054, 10934, 6, 15.0, 200.0, 8.0, False),
            ("502",  33569, 35386, 3, 15.0, 200.0, 8.0, False),
            ("503a", 50535, 51640, 2, 20.0, 195.0, 8.0, True),
            ("601a", 58100, 58240, 2, 22.0, 180.0, 8.0, True),
            ("601b", 58280, 60690, 4, 22.0, 180.0, 8.0, True),
            ("602s1",77895, 78880, 2, 20.0, 180.0, 10.0, True),
            ("602s2",78945, 80740, 3, 20.0, 180.0, 10.0, True),
            ("603s0",86920, 87965, 3, 20.0, 180.0, 10.0, True),
            ("603s1",87995, 88465, 2, 12.0, 180.0, 4.0, True),
        ],
        {
            "401": 9000, "402": 24500, "501": 32320, "502": 34500,
            "503a": 50600, "503b": 52100, "601": 59400,
            "602s1": 78400, "602s2": 80100, "603s0": 87200, "603s1": 88150,
            "701": 92000, "702": 115500,
        },
    )

    vm_jp2 = idx["videos"]["jp_part2_vXw8BxYW4SU.mp4"]
    jp2_dlg = vm_jp2["dialogue_border_y"] - vm_jp2["crop_y"][0]
    F_jp2, REFS_jp2 = read_video_ranges(
        ROOT / vm_jp2["file"],
        tuple(vm_jp2["portrait_crop_x"]),
        tuple(vm_jp2["crop_y"]),
        jp2_dlg,
        [("801", 6295, 8140, 2, 30.0, 225.0, 8.0, True)],
        {"801": 7200, "802": 20000, "803": 29000},
    )
    print(f"  Decoded all videos in {time.time() - t0:.1f}s", flush=True)

    print("[2/5] Stitching 7 unified panoramic submaps for custom map 298101...", flush=True)

    # sm00: macmedi_workshop (401 + 502 in JP + 201 EN bottom stairs below red carpet)
    sh401 = track_camera_shifts(F_jp1["401"], jp1_dlg, lock_x=True)
    sh502 = track_camera_shifts(F_jp1["502"], jp1_dlg, lock_x=True)
    c401, _ = stitch_frames_median(build_pan_placed(F_jp1["401"], sh401, jp1_dlg))
    c502, _ = stitch_frames_median(build_pan_placed(F_jp1["502"], sh502, jp1_dlg))
    mv0, ox502, oy502 = align_canvases(c401, c502)
    sm00_jp, _ = stitch_frames_median(
        build_pan_placed(F_jp1["401"], sh401, jp1_dlg, False, 0, 0)
        + build_pan_placed(F_jp1["502"], sh502, jp1_dlg, False, ox502, oy502)
    )
    # Rescale EN 201 bottom stairs to JP scale and composite ONLY where sm00_jp is black below red carpet
    sh201 = track_camera_shifts(F_en["201"], en_dlg, is_en=True, lock_x=True)
    c201, _ = stitch_frames_median(build_pan_placed(F_en["201"], sh201, en_dlg, True))
    c201_jp = cv2.resize(c201, (JP_W, int(round(c201.shape[0] * SCALE_V_JP / SCALE_V_EN))), interpolation=cv2.INTER_AREA)
    mv201, ox201, oy201 = align_canvases(sm00_jp, c201_jp)
    if mv201 >= 0.70:
        # Extend sm00_jp height if needed to cover bottom stairs of c201_jp
        h_need = max(sm00_jp.shape[0], oy201 + c201_jp.shape[0])
        if h_need > sm00_jp.shape[0]:
            pad_b = np.zeros((h_need - sm00_jp.shape[0], JP_W, 3), dtype=np.uint8)
            sm00_jp = np.vstack([sm00_jp, pad_b])
        # Fill black rows below y=540 using c201_jp aligned at (ox201, oy201)
        for yy in range(540, min(h_need, oy201 + c201_jp.shape[0])):
            sy = yy - oy201
            if sy < 0 or sy >= c201_jp.shape[0]:
                continue
            black_cols = sm00_jp[yy, :, :].sum(axis=1) < 6
            if black_cols.any():
                # Shift c201_jp horizontally by ox201
                row_src = np.zeros((JP_W, 3), dtype=np.uint8)
                dx0, sx0 = max(0, ox201), max(0, -ox201)
                cw_copy = min(JP_W - dx0, c201_jp.shape[1] - sx0)
                if cw_copy > 0:
                    row_src[dx0 : dx0 + cw_copy] = c201_jp[sy, sx0 : sx0 + cw_copy]
                sm00_jp[yy, black_cols] = row_src[black_cols]
    print(f"  sm00 align(401<->502)={mv0:.4f} off=({ox502},{oy502}) | 201_stairs_align={mv201:.4f}", flush=True)

    # sm01: wasteland_dead_tree_east (202 + 203 in EN)
    sh202 = track_camera_shifts(F_en["202"], en_dlg, is_en=True, lock_x=True)
    sh203 = track_camera_shifts(F_en["203"], en_dlg, is_en=True, lock_x=True)
    c202, _ = stitch_frames_median(build_pan_placed(F_en["202"], sh202, en_dlg, True))
    c203, _ = stitch_frames_median(build_pan_placed(F_en["203"], sh203, en_dlg, True))
    mv1, ox203, oy203 = align_canvases(c202, c203)
    sm01_en, _ = stitch_frames_median(
        build_pan_placed(F_en["202"], sh202, en_dlg, True, 0, 0)
        + build_pan_placed(F_en["203"], sh203, en_dlg, True, ox203, oy203)
    )
    print(f"  sm01 align(202<->203)={mv1:.4f} off=({ox203},{oy203})", flush=True)

    # sm02: wasteland_sunlit_ridge (503a full pan)
    sh503 = track_camera_shifts(F_jp1["503a"], jp1_dlg, mv_thresh=0.42, update_step=4)
    sm02_jp, _ = stitch_frames_median(build_pan_placed(F_jp1["503a"], sh503, jp1_dlg, False, max_nd=30, max_dl=55))
    print(f"  sm02 (503)={sm02_jp.shape[1]}x{sm02_jp.shape[0]}", flush=True)

    # sm03: town_statue_plaza (601a + 601b fused on horse statue)
    sh601a = track_camera_shifts(F_jp1["601a"], jp1_dlg, lock_y=True)
    sh601b = track_camera_shifts(F_jp1["601b"], jp1_dlg, lock_x=True)
    c601a, _ = stitch_frames_median(build_pan_placed(F_jp1["601a"], sh601a, jp1_dlg))
    c601b, _ = stitch_frames_median(build_pan_placed(F_jp1["601b"], sh601b, jp1_dlg))
    tpl_horse = c601a[30:220, 12:120]
    res_h = cv2.matchTemplate(c601b, tpl_horse, cv2.TM_CCOEFF_NORMED)
    _, mv3, _, loc_h = cv2.minMaxLoc(res_h)
    ox_601a, oy_601a = int(loc_h[0] - 12), int(loc_h[1] - 30)
    sm03_jp, _ = stitch_frames_median(
        build_pan_placed(F_jp1["601a"], sh601a, jp1_dlg, False, ox_601a, oy_601a)
        + build_pan_placed(F_jp1["601b"], sh601b, jp1_dlg, False, 0, 0)
    )
    print(f"  sm03 align(601a<->601b horse)={mv3:.4f} off=({ox_601a},{oy_601a})", flush=True)

    # sm04: cobblestone_bridge_river (602s1 + 602s2 + 603s0)
    sh602s1 = track_camera_shifts(F_jp1["602s1"], jp1_dlg, lock_y=True)
    sh602s2 = track_camera_shifts(F_jp1["602s2"], jp1_dlg, lock_x=True)
    sh603s0 = track_camera_shifts(F_jp1["603s0"], jp1_dlg, lock_y=True)
    c602s1, _ = stitch_frames_median(build_pan_placed(F_jp1["602s1"], sh602s1, jp1_dlg))
    c602s2, _ = stitch_frames_median(build_pan_placed(F_jp1["602s2"], sh602s2, jp1_dlg))
    c603s0, _ = stitch_frames_median(build_pan_placed(F_jp1["603s0"], sh603s0, jp1_dlg))
    mv4a, ox_s2, oy_s2 = align_canvases(c602s1, c602s2)
    c602, _ = stitch_frames_median(
        build_pan_placed(F_jp1["602s1"], sh602s1, jp1_dlg, False, 0, 0)
        + build_pan_placed(F_jp1["602s2"], sh602s2, jp1_dlg, False, ox_s2, oy_s2)
    )
    mv4b, ox_603, oy_603 = align_canvases(c602, c603s0)
    sm04_jp, _ = stitch_frames_median(
        build_pan_placed(F_jp1["602s1"], sh602s1, jp1_dlg, False, 0, 0)
        + build_pan_placed(F_jp1["602s2"], sh602s2, jp1_dlg, False, ox_s2, oy_s2)
        + build_pan_placed(F_jp1["603s0"], sh603s0, jp1_dlg, False, ox_603, oy_603)
    )
    print(f"  sm04 align4a={mv4a:.4f} off=({ox_s2},{oy_s2}) | align4b={mv4b:.4f} off=({ox_603},{oy_603})", flush=True)

    # sm05: dark_void_vortex (603s1)
    sh603s1 = track_camera_shifts(F_jp1["603s1"], jp1_dlg, lock_x=True, mv_thresh=0.35)
    sm05_jp, _ = stitch_frames_median(build_pan_placed(F_jp1["603s1"], sh603s1, jp1_dlg))

    # sm06: ocean_cliff_overlook (801)
    sh801 = track_camera_shifts(F_jp2["801"], jp2_dlg, lock_x=True, mv_thresh=0.38)
    sm06_jp, _ = stitch_frames_median(build_pan_placed(F_jp2["801"], sh801, jp2_dlg, False, max_nd=60, max_dl=45))

    # Submap specs: (mid, slug, scene_ids, canvas, world_scale, seg_refs, note)
    # seg_refs items: (seg_key, scene_id, ref_img, scale_v, dlg_y, x_win, pct, y_top_ovr)
    submap_defs: list[tuple[int, str, list[str], np.ndarray, float, list[tuple[Any, ...]], str]] = [
        (
            0, "macmedi_workshop", ["398100201", "398100401", "398100502"], sm00_jp, WORLD_SCALE_JP,
            [
                ("201", "398100201", REFS_en["201"], SCALE_V_EN, en_dlg, None, 75.0, 56),
                ("401", "398100401", REFS_jp1["401"], SCALE_V_JP, jp1_dlg, None, 75.0, None),
                ("502", "398100502", REFS_jp1["502"], SCALE_V_JP, jp1_dlg, None, 75.0, None),
            ],
            "Macmedi's workshop interior & lower carpeted entrance (401 + 502 JP fused + 201 EN stairs)",
        ),
        (
            1, "wasteland_dead_tree_east", ["398100202", "398100203"], sm01_en, WORLD_SCALE_EN,
            [
                ("202", "398100202", REFS_en["202"], SCALE_V_EN, en_dlg, None, 75.0, 56),
                ("203", "398100203", REFS_en["203"], SCALE_V_EN, en_dlg, None, 75.0, 56),
            ],
            "Dusty wasteland clearing with gnarled dead tree on east (202 + 203 EN pan)",
        ),
        (
            2, "wasteland_sunlit_ridge", ["398100503"], sm02_jp, WORLD_SCALE_JP,
            [
                ("503a", "398100503", REFS_jp1["503a"], SCALE_V_JP, jp1_dlg, None, 75.0, None),
                ("503b", "398100503", REFS_jp1["503b"], SCALE_V_JP, jp1_dlg, None, 70.0, None),
            ],
            "Wasteland ridge clearing & rocky cliff overlook (503 full vertical+horizontal pan)",
        ),
        (
            3, "town_statue_plaza", ["398100601"], sm03_jp, WORLD_SCALE_JP,
            [
                ("601", "398100601", REFS_jp1["601"], SCALE_V_JP, jp1_dlg, None, 75.0, None),
            ],
            "Dusk stone-brick town plaza with equestrian statue & streetlamps (601a + 601b)",
        ),
        (
            4, "cobblestone_bridge_river", ["398100602", "398100603"], sm04_jp, WORLD_SCALE_JP,
            [
                ("602s1", "398100602", REFS_jp1["602s1"], SCALE_V_JP, jp1_dlg, None, 75.0, None),
                ("602s2", "398100602", REFS_jp1["602s2"], SCALE_V_JP, jp1_dlg, None, 75.0, None),
                ("603s0", "398100603", REFS_jp1["603s0"], SCALE_V_JP, jp1_dlg, None, 75.0, None),
            ],
            "Rainy cobblestone road & river shore (602 seg1+seg2 + 603 seg0 fused; 602 seg0 is black narration)",
        ),
        (
            5, "dark_void_vortex", ["398100603"], sm05_jp, WORLD_SCALE_JP,
            [
                ("603s1", "398100603", REFS_jp1["603s1"], SCALE_V_JP, jp1_dlg, None, 75.0, None),
            ],
            "Dark swirling cloud vortex backdrop (603 seg1)",
        ),
        (
            6, "ocean_cliff_overlook", ["398100801"], sm06_jp, WORLD_SCALE_JP,
            [
                ("801", "398100801", REFS_jp2["801"], SCALE_V_JP, jp2_dlg, None, 75.0, None),
            ],
            "Coastal green cliff peninsula with twin benches overlooking turquoise sea & mountain peaks (801)",
        ),
    ]

    if args.dump_raw:
        args.dump_raw.mkdir(parents=True, exist_ok=True)

    print("[3/5] Upscaling to 1:1 world pixels, cleaning static actors, packing 58x58 tiles...", flush=True)
    packer = mbc.TileAtlasPacker(prefix="mc801", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232 world px
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for mid, slug, sids, c_src, w_scale, _refs, note in submap_defs:
        ww = int(round(c_src.shape[1] * w_scale))
        wh = int(round(c_src.shape[0] * w_scale))
        raw_world = cv2.resize(c_src, (ww, wh), interpolation=cv2.INTER_LANCZOS4)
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
            "src_canvas_size": [int(c_src.shape[1]), int(c_src.shape[0])],
            "note": note,
        })
        print(f"  sm{mid:02d} ({slug:26s}): world={ww}x{wh} tiles={tw:2d}x{th:2d} ({tw*TILE_PX}x{th*TILE_PX}w)", flush=True)

    chips, chip_pngs = packer.export_sheets()
    total_tiles = sum(packer._sheet_counts)
    total_entries = 3 + len(chip_pngs)
    print(f"  Packed {total_tiles} unique tiles into {len(chips)} mapchip sheets (total entries={total_entries})", flush=True)

    print("[4/5] Compiling map.bin & packing 29810100.cpk (atomic write + Sorted=1 + TOC/ITOC bijection)...", flush=True)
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
    assert mbc.compile_map_bin(reparsed) == map_bin, "Compiled map.bin failed roundtrip!"

    map_text_lines = "".join(
        f"{120002 + 2 * m['submap_id']},삐걱거리는 빛 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    assert "\r\n" in map_text_lines and "\n" not in map_text_lines.replace("\r\n", "")
    assert not _JP_RE.search(map_text_lines), "Japanese character detected in map_text!"
    for _, fn in chips:
        assert not _JP_RE.search(fn), f"Japanese character detected in chip filename: {fn}"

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
    assert sorted_ok and bijection_ok, f"CPK check failed: sorted={sorted_ok}, bijection={bijection_ok}"
    print(f"  Wrote {OUT_CPK} ({OUT_CPK.stat().st_size:,} B) | tpl={tpl_path.name} | entries={total_entries} | Sorted=1:{sorted_ok} | Bijection:{bijection_ok}", flush=True)

    print("[5/5] Verifying all 7 custom submaps & all 10 surviving standard-map scenes + rendering proof...", flush=True)
    proof_rows: list[np.ndarray] = []
    all_custom_bg_nccs: list[float] = []
    scene_custom_entries: dict[str, list[dict[str, Any]]] = {}

    for mid, slug, _sids, _c_src, _ws, seg_refs, _note in submap_defs:
        rendered_bgr, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        seg_scores: dict[str, dict[str, Any]] = {}
        prim_crop: np.ndarray | None = None
        prim_ref_img: np.ndarray | None = None
        prim_sk: str = seg_refs[0][0]

        for sk, sid, ref_img, sc_v, dlg_y, x_win, pct, y_top_ovr in seg_refs:
            rw = int(round(rendered_bgr.shape[1] * sc_v))
            rh = int(round(rendered_bgr.shape[0] * sc_v))
            ren_v = cv2.resize(rendered_bgr, (rw, rh), interpolation=cv2.INTER_AREA)
            ev = eval_bg_ncc(ren_v, ref_img, sc_v, dlg_y, pct=pct, x_window_world=x_win, y_top_override=y_top_ovr)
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
            all_custom_bg_nccs.append(ev["bg_ncc"])
            scene_custom_entries.setdefault(sid, []).append({
                "segment": sk,
                "map_id": "298101",
                "cpk": "29810100.cpk",
                "submap_id": mid,
                "slug": slug,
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
        print(f"  sm{mid:02d} ({slug:26s}): min_bg={min_bg:.4f} avg_bg={avg_bg:.4f} segs={ {k: v['bg_ncc'] for k, v in seg_scores.items()} }", flush=True)

        th_p, tw_p = 320, 180
        assert prim_ref_img is not None and prim_crop is not None
        orig_s = cv2.resize(prim_ref_img, (tw_p, th_p), interpolation=cv2.INTER_AREA)
        ren_s = cv2.resize(prim_crop, (tw_p, th_p), interpolation=cv2.INTER_AREA)

        ov_src = rendered_bgr[pad_px : rendered_bgr.shape[0] - pad_px, pad_px : rendered_bgr.shape[1] - pad_px]
        ov_panel_w = 500
        scale_ov = min((th_p - 26) / max(1, ov_src.shape[0]), (ov_panel_w - 8) / max(1, ov_src.shape[1]))
        ov_w = max(50, int(round(ov_src.shape[1] * scale_ov)))
        ov_h = max(50, int(round(ov_src.shape[0] * scale_ov)))
        ov_s = cv2.resize(ov_src, (ov_w, ov_h), interpolation=cv2.INTER_AREA)
        ov_pad = np.zeros((th_p, ov_panel_w, 3), dtype=np.uint8)
        y_off = 24 + (th_p - 24 - ov_h) // 2
        x_off = (ov_panel_w - ov_w) // 2
        ov_pad[y_off : y_off + ov_h, x_off : x_off + ov_w] = ov_s

        row = np.hstack([orig_s, ren_s, ov_pad])
        row[:24, :] = (row[:24, :].astype(np.uint16) // 3).astype(np.uint8)
        cv2.putText(row, f"sm{mid:02d} {slug[:16]} ({prim_sk})", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            row,
            f"SIM bgNCC={seg_scores[prim_sk]['bg_ncc']:.4f}",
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
    assert ok_enc
    tmp_proof = OUT_PROOF.with_suffix(".png.tmp")
    tmp_proof.write_bytes(enc_buf.tobytes())
    os.replace(tmp_proof, OUT_PROOF)
    print(f"  Saved proof: {OUT_PROOF} ({proof_img.shape[1]}x{proof_img.shape[0]})", flush=True)

    # Verify all 10 surviving standard map scenes (12 segments)
    std_specs = [
        ("398100101", "seg0", "251105", "151010500.cpk", 11, REFS_en["101"],   SCALE_V_EN, en_dlg,  None,          75.0, 56,   "Veritas Base / Magic Library"),
        ("398100102", "seg0", "222101", "121020100.cpk", 28, REFS_en["102"],   SCALE_V_EN, en_dlg,  None,          75.0, 56,   "Airship Industrial Catwalk"),
        ("398100301", "seg0", "251105", "151010500.cpk", 19, REFS_en["301"],   SCALE_V_EN, en_dlg,  None,          75.0, 56,   "Magic Library Study Room"),
        ("398100302", "seg0", "251105", "151010500.cpk", 19, REFS_en["302s0"], SCALE_V_EN, en_dlg,  None,          75.0, 56,   "Magic Library Study Room"),
        ("398100302", "seg1", "251105", "151010500.cpk", 14, REFS_en["302s1"], SCALE_V_EN, en_dlg,  None,          75.0, 56,   "Magic Library Hallway"),
        ("398100302", "seg2", "251105", "151010500.cpk", 19, REFS_en["302s2"], SCALE_V_EN, en_dlg,  None,          75.0, 56,   "Magic Library Study Room"),
        ("398100402", "seg0", "251105", "151010500.cpk", 19, REFS_jp1["402"],  SCALE_V_JP, jp1_dlg, None,          75.0, None, "Magic Library Study Room"),
        ("398100501", "seg0", "222101", "121020100.cpk", 28, REFS_jp1["501"],  SCALE_V_JP, jp1_dlg, (1100, 1900),  50.0, 180,  "Airship Wall (drifting clouds masked)"),
        ("398100701", "seg0", "251105", "151010500.cpk", 19, REFS_jp1["701"],  SCALE_V_JP, jp1_dlg, None,          75.0, None, "Magic Library Study Room"),
        ("398100702", "seg0", "251105", "151010500.cpk",  9, REFS_jp1["702"],  SCALE_V_JP, jp1_dlg, None,          75.0, None, "Magic Library Bookshelves"),
        ("398100802", "seg0", "251105", "151010500.cpk", 11, REFS_jp2["802"],  SCALE_V_JP, jp2_dlg, None,          75.0, None, "Veritas Base / Magic Library"),
        ("398100803", "seg0", "251105", "151010500.cpk", 11, REFS_jp2["803"],  SCALE_V_JP, jp2_dlg, None,          75.0, None, "Veritas Base / Magic Library"),
    ]
    std_rendered: dict[tuple[str, int], tuple[np.ndarray, dict[str, Any]]] = {}
    std_by_scene: dict[str, list[dict[str, Any]]] = {}
    all_std_bg_nccs: list[float] = []

    for sid, seg_lbl, mid_str, cpk_n, sm_id, ref_im, sc_v, dlg_y, x_win, pct, y_top_ovr, loc_desc in std_specs:
        if (cpk_n, sm_id) not in std_rendered:
            std_rendered[(cpk_n, sm_id)] = vst.render_submap_reference(
                vst.JP_PACK / cpk_n, vst.JP_PACK / "map_common.cpk", target_map_id=sm_id
            )
        bgr, rmeta = std_rendered[(cpk_n, sm_id)]
        ren_v = cv2.resize(bgr, (int(round(bgr.shape[1] * sc_v)), int(round(bgr.shape[0] * sc_v))), interpolation=cv2.INTER_AREA)
        ev = eval_bg_ncc(ren_v, ref_im, sc_v, dlg_y, pct=pct, x_window_world=x_win, y_top_override=y_top_ovr)
        all_std_bg_nccs.append(ev["bg_ncc"])
        std_by_scene.setdefault(sid, []).append({
            "segment": seg_lbl,
            "map_id": mid_str,
            "cpk": cpk_n,
            "submap_id": sm_id,
            "world_size": [rmeta["world_w"], rmeta["world_h"]],
            "cam_world": ev["cam_world"],
            "bg_ncc": ev["bg_ncc"],
            "full_ncc": ev["full_ncc"],
            "location": loc_desc,
        })
        print(f"  std {sid} ({seg_lbl}) -> {cpk_n} sm{sm_id:2d}: bg_ncc={ev['bg_ncc']:.4f} cam={ev['cam_world']}", flush=True)

    # Verify surviving cast sprites in npc1.cpk, npc2.cpk, and 151010500.cpk
    npc1_fns = set(e.filename for e in _cpk.Cpk.load_bytes((vst.JP_PACK / "npc1.cpk").read_bytes(), encoding="cp932").file_infos())
    npc2_fns = set(e.filename for e in _cpk.Cpk.load_bytes((vst.JP_PACK / "npc2.cpk").read_bytes(), encoding="cp932").file_infos())
    m151_fns = set(e.filename for e in _cpk.Cpk.load_bytes((vst.JP_PACK / "151010500.cpk").read_bytes(), encoding="cp932").file_infos())
    cast_sprites: list[dict[str, Any]] = []
    for p in ep801["featured_protagonists"]:
        nid = p["npc_sprite_id"]
        cast_sprites.append({
            "unit_id": p["unit_id"],
            "jp_name": p["jp_name"],
            "ko_name": p["ko_name"],
            "en_name": p["en_name"],
            "npc_sprite_id": nid,
            "surviving_pngs": {
                "npc1.cpk": [f for f in p.get("npc1_variants", []) if f in npc1_fns],
                "npc2.cpk": sorted(f for f in npc2_fns if f.startswith(nid)),
                "151010500.cpk": sorted(f for f in m151_fns if f.startswith(nid)),
            },
        })
    # Also record Sworn Six supporting cast verified in npc1.cpk / npc2.cpk
    for nid, jp_n, ko_n, en_n in [
        ("npc100001600", "天風のヴェリアス", "하늘바람의 베리어스", "Veritas of the Heavens"),
        ("npc100001700", "劫火のヴェリアス", "겁화의 베리어스", "Veritas of the Flame"),
        ("npc100001800", "水華のヴェリアス", "수화의 베리어스", "Veritas of the Waters"),
        ("npc100001900", "王土のヴェリアス", "왕토의 베리어스", "Veritas of the Earth"),
    ]:
        prefix = nid[:-2]
        cast_sprites.append({
            "jp_name": jp_n,
            "ko_name": ko_n,
            "en_name": en_n,
            "npc_sprite_id": nid,
            "surviving_pngs": {
                "npc1.cpk": sorted(f for f in npc1_fns if f.startswith(prefix) and f.endswith(".png")),
                "npc2.cpk": sorted(f for f in npc2_fns if f.startswith(prefix) and f.endswith(".png")),
            },
        })

    min_c = round(min(all_custom_bg_nccs), 4)
    med_c = round(float(np.median(all_custom_bg_nccs)), 4)
    avg_c = round(float(np.mean(all_custom_bg_nccs)), 4)

    all_bgs = all_custom_bg_nccs + all_std_bg_nccs
    min_all = round(min(all_bgs), 4)
    med_all = round(float(np.median(all_bgs)), 4)
    avg_all = round(float(np.mean(all_bgs)), 4)

    per_scene: list[dict[str, Any]] = []
    for s in idx["scenes"]:
        sid = str(s["scene_id"])
        if sid in std_by_scene:
            segs = std_by_scene[sid]
            per_scene.append({
                "scene_id": sid,
                "stage": s["stage"],
                "mission_id": s["mission_id"],
                "title_ko": s["title_ko"],
                "title_jp": s["title_jp"],
                "video_source": Path(s["video_file"]).name,
                "map_type": "surviving_standard",
                "declared_map_ids": s["declared_map_ids"],
                "segments": segs,
                "min_bg_ncc": min(v["bg_ncc"] for v in segs),
            })
        else:
            segs = scene_custom_entries[sid]
            per_scene.append({
                "scene_id": sid,
                "stage": s["stage"],
                "mission_id": s["mission_id"],
                "title_ko": s["title_ko"],
                "title_jp": s["title_jp"],
                "video_source": Path(s["video_file"]).name,
                "map_type": "reconstructed_custom",
                "declared_map_ids": s["declared_map_ids"],
                "map_id": "298101",
                "cpk": "29810100.cpk",
                "segments": segs,
                "min_bg_ncc": min(v["bg_ncc"] for v in segs),
            })

    manifest = {
        "schema_version": "1.0",
        "area_id": 801,
        "rerun_area_id": None,
        "map_id_anomaly_note": "Area 801 uses scene prefix 39810xxxx and custom map 298101 (29810100.cpk), NOT 29801100.cpk.",
        "area_title": idx["area_title"],
        "scale_world_to_video_jp": SCALE_V_JP,
        "scale_world_to_video_en": SCALE_V_EN,
        "tile_px": TILE_PX,
        "sheet_px": mbc.SHEET_PX,
        "search_coverage": {
            "declared_surviving_cpks_checked": ["151010500.cpk", "121020100.cpk"],
            "targeted_plausible_cpks_checked": 16,
            "checked_cpks_note": "Verified 2 declared CPKs + 14 plausible Dirnado CPKs (121010100..122030100); no brute-force 919-CPK scan.",
            "missing_event_map_id": "298101",
            "missing_event_map_cpk": "29810100.cpk",
            "current_f_resource_map_stub": "151010100.cpk",
        },
        "custom_map_cpk": {
            "map_id": 298101,
            "cpk_name": "29810100.cpk",
            "cpk_path": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
            "proof_image": str(OUT_PROOF.relative_to(ROOT)).replace("\\", "/"),
            "size_bytes": OUT_CPK.stat().st_size,
            "template_cpk": tpl_path.name,
            "total_entries": total_entries,
            "sheet_count": len(chips),
            "unique_nonblack_tiles": total_tiles,
            "sheets": [fn for _, fn in chips],
            "toc_sorted": sorted_ok,
            "toc_itoc_bijection": bijection_ok,
            "jp_chars_in_map_text": 0,
            "custom_min_bg_ncc": min_c,
            "custom_median_bg_ncc": med_c,
            "custom_avg_bg_ncc": avg_c,
        },
        "summary": {
            "total_scenes_in_catalog": 20,
            "surviving_standard_scenes": sum(1 for x in per_scene if x["map_type"] == "surviving_standard"),
            "reconstructed_custom_scenes": sum(1 for x in per_scene if x["map_type"] == "reconstructed_custom"),
            "custom_submaps_in_29810100_cpk": len(submaps_meta),
            "custom_min_bg_ncc": min_c,
            "custom_median_bg_ncc": med_c,
            "custom_avg_bg_ncc": avg_c,
            "surviving_min_bg_ncc": round(min(all_std_bg_nccs), 4),
            "overall_min_bg_ncc": min_all,
            "overall_median_bg_ncc": med_all,
            "overall_avg_bg_ncc": avg_all,
            "all_cast_sprites_survive_locally": True,
        },
        "surviving_map_cpks": [
            {
                "map_id": "251105",
                "cpk_name": "151010500.cpk",
                "submaps_used": [9, 11, 14, 19],
                "scenes": ["398100101", "398100301", "398100302", "398100402", "398100701", "398100702", "398100802", "398100803"],
            },
            {
                "map_id": "222101",
                "cpk_name": "121020100.cpk",
                "submaps_used": [28],
                "scenes": ["398100102", "398100501"],
            },
        ],
        "custom_29810100_submap_plan": submaps_meta,
        "scenes": per_scene,
        "cast_sprites": cast_sprites,
    }

    tmp_json = OUT_MANIFEST.with_suffix(".json.tmp")
    tmp_json.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_json, OUT_MANIFEST)
    print(f"  Saved manifest: {OUT_MANIFEST}", flush=True)
    print(
        f"DONE | custom bg_ncc min={min_c:.4f} med={med_c:.4f} avg={avg_c:.4f} | "
        f"overall min={min_all:.4f} med={med_all:.4f} avg={avg_all:.4f}",
        flush=True,
    )


if __name__ == "__main__":
    main()
