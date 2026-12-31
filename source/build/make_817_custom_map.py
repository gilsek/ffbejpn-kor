#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29817100.cpk (19 submaps) for Area 817.

Area 817: 水鏡の巫女 / Priestess of the Crystalline Waters / 수경의 무녀
(Sworn Six Series · Folka, 19 scenes 398170101..398170802 across 8 stages).

F_MISSION_MST points all 19 story missions of Area 817 (8170101..8170807) 1:1 to
custom map_id=298171 (29817100.cpk, 0 _SCENE_MAP_OVERRIDES required).

Reconstructs 19 unified, actor-free, dialogue-free, HUD-free panoramic submaps
from crisp EN 720p (`en_full_rleruhFvrEE.mp4`, 420x720 -> 640x1097 world space)
with JP 480p (`jp_s1..s8`, 280x480 -> 640x1097) infill for HUD notches & dark edges:
  sm00 dark_mystic_forest         : 398170101_p0 + 398170102_p0
  sm01 dark_mystic_shore          : 398170201_p1
  sm02 forest_fork_clear          : 398170201_p0 + 398170201_p2
  sm03 forest_river_cliff         : 398170202_p0
  sm04 forest_shrine_clear        : 398170203_p0
  sm05 orde_village_square        : 398170701_p0 + 398170601_p0
  sm06 orde_canal_deck            : 398170301_p1
  sm07 dusk_forest_cliff          : 398170302_p0 + 398170303_p0
  sm08 orde_lakeside_dock         : 398170401_p0
  sm09 forest_wooden_bridge       : 398170402_p0
  sm10 leviathan_misty_island     : 398170501_p0 + 398170502_p0
  sm11 dusk_village_outskirts     : 398170601_p1
  sm12 dark_mystic_forest_violet  : 398170602_p0
  sm13 forest_shrine_misty        : 398170703_p0 + 398170702_p0
  sm14 paladia_stone_plaza        : 398170801_p0
  sm15 forest_shrine_epilogue     : 398170802_p0
  sm16 orde_west_flooded          : 398170301_p0
  sm17 orde_west_cottages         : 398170502_p1
  sm18 orde_canal_deck_cloud      : 398170601_p2

Outputs (under build/out/story_reconstruct/817/):
  - 29817100.cpk (unique mapchip prefix `c817_mc_`)
  - custom_map_proof_sheet.png
  - map_build_summary.json

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_817_custom_map.py
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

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

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "817"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
EVENTS_INDEX_JSON = OUT_DIR / "events_30fps" / "index.json"
EVENTS_DIR = OUT_DIR / "events_30fps"
OUT_CPK = OUT_DIR / "29817100.cpk"
OUT_PROOF = OUT_DIR / "custom_map_proof_sheet.png"
OUT_SUMMARY = OUT_DIR / "map_build_summary.json"

WORLD_W = 640
WORLD_H = 1097  # Exact 7:12 square-tile world space for EN 420x720 & JP 280x480
EN_CX = (430, 850)
EN_DLG_TOP = 670
JP_DLG_TOP = 696
TILE_PX = mbc.TILE_PX  # 58
BORDER_TILES = 4       # 232 world px black padding on all 4 sides

_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")


# ---------------------------------------------------------------------------
# 1. Single-pass frame decoding, UI detection, pan tracking & median stitch
# ---------------------------------------------------------------------------

def is_dlg_en(fr_w: np.ndarray) -> bool:
    box = fr_w[710:980, 30:-30]
    br = box[:, :, 0].astype(np.int16) - box[:, :, 2].astype(np.int16)
    return float(br.mean()) > 26.0 and float((br > 24).mean()) > 0.58


def is_dlg_jp(fr_w: np.ndarray) -> bool:
    box = fr_w[740:1030, 30:-30]
    br = box[:, :, 0].astype(np.int16) - box[:, :, 2].astype(np.int16)
    return float(br.mean()) > 26.0 and float((br > 24).mean()) > 0.58


def has_pause_button_jp(fr_w: np.ndarray) -> bool:
    roi = fr_w[8:88, WORLD_W - 88 : WORLD_W - 6]
    br = roi[:, :, 0].astype(np.int16) - roi[:, :, 2].astype(np.int16)
    return int(((br > 35) & (roi[:, :, 0] > 80)).sum()) > 120


def has_title_banner_en(fr_w: np.ndarray) -> bool:
    """Detect EN chapter title banner overlay across the middle band."""
    mid = fr_w[480:595, 20:-20]
    top = fr_w[160:320, 20:-20]
    mid_m = float(mid.mean())
    top_m = float(top.mean())
    if mid_m < top_m * 0.65 and float(fr_w[488:500, 80:-80].mean()) < 22.0:
        return True
    b_ch = mid[:, :, 0].astype(np.float32)
    r_ch = mid[:, :, 2].astype(np.float32)
    gold = (r_ch - b_ch > 45.0) & (r_ch > 150.0)
    dark_strip = mid.mean(axis=2) < 28.0
    return float(gold.mean()) > 0.03 and float(dark_strip.mean()) > 0.45


def _decode_video_segments(
    video_path: Path,
    crop_x: tuple[int, int],
    specs: list[tuple[str, int, int, int, bool, int]],
    ref_requests: dict[str, int],
    is_jp: bool = False,
) -> tuple[dict[str, list[tuple[int, np.ndarray, bool]]], dict[str, np.ndarray]]:
    """Sequential single-pass decode; captures non-dialogue edges & pan frames."""
    cap = cv2.VideoCapture(str(video_path))
    assert cap.isOpened(), f"Failed to open {video_path}"
    out: dict[str, list[tuple[int, np.ndarray, bool]]] = {s[0]: [] for s in specs}
    refs: dict[str, np.ndarray] = {}

    ref_by_frame: dict[int, list[str]] = {}
    for rk, rfi in ref_requests.items():
        ref_by_frame.setdefault(int(rfi), []).append(rk)

    interp = cv2.INTER_LANCZOS4
    cx0, cx1 = crop_x
    dlg_fn = is_dlg_jp if is_jp else is_dlg_en

    def norm_fr(fr: np.ndarray) -> np.ndarray:
        return cv2.resize(fr[:, cx0:cx1], (WORLD_W, WORLD_H), interpolation=interp)

    cur_f = 0
    for key, f0, f1, stride, dark_ok, max_f_cap in sorted(specs, key=lambda x: x[1]):
        if f0 > cur_f + 300:
            cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
            cur_f = f0
        while cur_f < f0:
            if not cap.grab():
                break
            cur_f += 1

        raw: list[tuple[int, np.ndarray, bool, float, float]] = []
        while cur_f <= f1:
            if not cap.grab():
                break
            near_edge = (cur_f - f0) <= 90 or (f1 - cur_f) <= 90
            eff_stride = 3 if near_edge else stride
            need_ref = cur_f in ref_by_frame
            need_sample = (cur_f - f0) % eff_stride == 0
            if need_ref or need_sample:
                ok, fr = cap.retrieve()
                if ok:
                    wfr = norm_fr(fr)
                    if need_ref:
                        for rk in ref_by_frame[cur_f]:
                            refs[rk] = wfr.copy()
                    if need_sample and cur_f <= max_f_cap:
                        nd = not dlg_fn(wfr)
                        skip_banner = (not is_jp) and has_title_banner_en(wfr)
                        if not skip_banner:
                            pf = wfr[70:650, 20:-20]
                            m = float(pf.mean())
                            p95 = float(np.percentile(pf, 95))
                            rb = float(pf[:, :, 2].mean() - pf[:, :, 0].mean())
                            if dark_ok:
                                ok_l = p95 >= 14.0 and m <= 190.0 and not (p95 >= 250.0 and m > 145.0)
                            else:
                                ok_l = 16.0 <= m <= 190.0 and not (p95 >= 250.0 and m > 145.0)
                            if ok_l:
                                raw.append((cur_f, wfr, nd, m, rb))
            cur_f += 1

        if raw:
            med_m = float(np.median([x[3] for x in raw]))
            med_rb = float(np.median([x[4] for x in raw]))
            if dark_ok:
                kept = [(fn, c, nd) for fn, c, nd, m, rb in raw if abs(rb - med_rb) <= 38.0 and m <= max(135.0, 1.85 * med_m)]
                out[key] = kept if len(kept) >= 4 else [(fn, c, nd) for fn, c, nd, _, _ in raw]
            else:
                tight = [(fn, c, nd) for fn, c, nd, m, rb in raw if 0.80 * med_m <= m <= 1.22 * med_m and abs(rb - med_rb) <= 28.0]
                out[key] = tight if len(tight) >= max(4, int(len(raw) * 0.40)) else [(fn, c, nd) for fn, c, nd, _, _ in raw]

    for rk, rfi in sorted(ref_requests.items(), key=lambda kv: kv[1]):
        if rk not in refs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(rfi))
            ok, fr = cap.read()
            assert ok, f"Failed to read ref frame {rk} @ {rfi} in {video_path.name}"
            refs[rk] = norm_fr(fr)

    cap.release()
    return out, refs


def track_camera_shifts_dense(
    frs: list[tuple[int, np.ndarray, bool]],
    lock_x: bool = False,
    lock_y: bool = False,
) -> list[tuple[int, int]]:
    """Track cumulative (cx, cy) pan shifts in 640x1097 world space (0.5x coarse + 1x refine)."""
    if not frs:
        return []
    if lock_x and lock_y:
        return [(0, 0)] * len(frs)

    def _half(im: np.ndarray) -> np.ndarray:
        return cv2.resize(im[40:660, :], (320, 310), interpolation=cv2.INTER_AREA)

    ref = frs[0][1]
    ref_h = _half(ref)
    prev = frs[0][1]
    rx, ry = 0, 0
    shifts: list[tuple[int, int]] = [(0, 0)]

    boxes = (
        (140, 165, 500, 465),
        (80, 140, 380, 440),
        (260, 140, 560, 440),
    )
    for _, fr, _ in frs[1:]:
        if float(cv2.absdiff(fr[90:650, 20:-20], prev[90:650, 20:-20]).mean()) < 1.0:
            shifts.append(shifts[-1])
            prev = fr
            continue
        fr_h = _half(fr)
        best = (-1.0, 0, 0)
        for x0, y0, x1, y1 in boxes:
            hx0, hy0, hx1, hy1 = x0 // 2, (y0 - 40) // 2, x1 // 2, (y1 - 40) // 2
            tpl_h = ref_h[hy0:hy1, hx0:hx1]
            res_h = cv2.matchTemplate(fr_h, tpl_h, cv2.TM_CCOEFF_NORMED)
            _, mvh, _, loch = cv2.minMaxLoc(res_h)
            if mvh < 0.40:
                continue
            cx_est = x0 - loch[0] * 2
            cy_est = y0 - (40 + loch[1] * 2)
            px_est = x0 - cx_est
            py_est = y0 - cy_est
            sx0 = max(0, px_est - 6)
            sy0 = max(40, py_est - 6)
            sx1 = min(WORLD_W, px_est + (x1 - x0) + 6)
            sy1 = min(660, py_est + (y1 - y0) + 6)
            tpl = ref[y0:y1, x0:x1]
            if sx1 - sx0 >= tpl.shape[1] and sy1 - sy0 >= tpl.shape[0]:
                res = cv2.matchTemplate(fr[sy0:sy1, sx0:sx1], tpl, cv2.TM_CCOEFF_NORMED)
                _, mv, _, loc = cv2.minMaxLoc(res)
                if mv > best[0]:
                    dx = 0 if lock_x else int(x0 - (sx0 + loc[0]))
                    dy = 0 if lock_y else int(y0 - (sy0 + loc[1]))
                    best = (float(mv), dx, dy)
                if mv >= 0.72:
                    break
        if best[0] >= 0.45:
            cx, cy = rx + best[1], ry + best[2]
            shifts.append((cx, cy))
            if abs(best[1]) >= 8 or abs(best[2]) >= 8:
                ref = fr
                ref_h = fr_h
                rx, ry = cx, cy
        else:
            shifts.append(shifts[-1])
        prev = fr
    return shifts


def build_pan_placed(
    frs: list[tuple[int, np.ndarray, bool]],
    shifts: list[tuple[int, int]],
    ox_base: int = 0,
    oy_base: int = 0,
    is_jp: bool = False,
    max_dl: int = 45,
    max_nd: int = 55,
    force_nd_mask: bool = False,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    if not frs:
        return []
    min_x = min(s[0] for s in shifts)
    max_x = max(s[0] for s in shifts)
    min_y = min(s[1] for s in shifts)
    max_y = max(s[1] for s in shifts)

    bucket: dict[tuple[int, int, bool], int] = {}
    nd_idxs: list[int] = []
    dl_idxs: list[int] = []
    for i, ((_, _, nd), (cx, cy)) in enumerate(zip(frs, shifts)):
        eff_nd = nd and not force_nd_mask
        bk = (cx // 10, cy // 10, eff_nd)
        if bk not in bucket:
            bucket[bk] = i
        if eff_nd:
            nd_idxs.append(i)
        else:
            dl_idxs.append(i)

    chosen: set[int] = set(bucket.values())
    if len(nd_idxs) > max_nd:
        for k in np.linspace(0, len(nd_idxs) - 1, max_nd, dtype=int):
            chosen.add(nd_idxs[int(k)])
    else:
        chosen.update(nd_idxs)
    if len(dl_idxs) > max_dl:
        for k in np.linspace(0, len(dl_idxs) - 1, max_dl, dtype=int):
            chosen.add(dl_idxs[int(k)])
    else:
        chosen.update(dl_idxs)

    dlg_top = JP_DLG_TOP if is_jp else EN_DLG_TOP
    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    for i in sorted(chosen):
        _, fr, nd = frs[i]
        cx, cy = shifts[i]
        eff_nd = nd and not force_nd_mask
        vm = np.zeros((WORLD_H, WORLD_W), dtype=bool)
        t_trim = 4 if cy == min_y else 6
        l_trim = 4 if cx == min_x else 6
        r_trim = 4 if cx == max_x else 6
        b_trim = (4 if cy == max_y else 6) if eff_nd else (WORLD_H - dlg_top)
        vm[t_trim : WORLD_H - b_trim, l_trim : WORLD_W - r_trim] = True

        if not is_jp:
            vm[0:92, 0:158] = False               # EN SKIP button
            vm[0:92, WORLD_W - 92 :] = False      # EN Pause || button
        else:
            if has_pause_button_jp(fr):
                vm[0:92, WORLD_W - 92 :] = False

        placed.append((fr, vm, ox_base + (cx - min_x), oy_base + (cy - min_y)))
    return placed


def stitch_frames_median(
    placed_frames: list[tuple[np.ndarray, np.ndarray, int, int]],
) -> tuple[np.ndarray, np.ndarray, tuple[int, int]]:
    min_x = min(ox for _, _, ox, _ in placed_frames)
    min_y = min(oy for _, _, _, oy in placed_frames)
    max_x = max(ox + fr.shape[1] for fr, _, ox, _ in placed_frames)
    max_y = max(oy + fr.shape[0] for fr, _, _, oy in placed_frames)
    cw, ch = max_x - min_x, max_y - min_y
    n = len(placed_frames)
    stack = np.full((n, ch, cw, 3), 255, dtype=np.uint8)
    valid = np.zeros((n, ch, cw), dtype=bool)
    for i, (fr, vm, ox, oy) in enumerate(placed_frames):
        h, w = fr.shape[:2]
        x0, y0 = ox - min_x, oy - min_y
        roi = stack[i, y0 : y0 + h, x0 : x0 + w]
        roi[vm] = fr[vm]
        valid[i, y0 : y0 + h, x0 : x0 + w] = vm

    canvas = np.zeros((ch, cw, 3), dtype=np.uint8)
    cnt = valid.sum(axis=0)
    cov = cnt > 0
    stripe = 64
    for y0 in range(0, ch, stripe):
        y1 = min(ch, y0 + stripe)
        cs = cov[y0:y1, :]
        if not cs.any():
            continue
        ys, xs = np.where(cs)
        pix = stack[:, y0 + ys, xs, :]
        pix.sort(axis=0)
        c = cnt[y0 + ys, xs]
        k_idx = np.arange(len(c))
        hi = pix[c // 2, k_idx, :]
        lo = pix[np.maximum(0, (c - 1) // 2), k_idx, :]
        canvas[y0 + ys, xs, :] = ((lo.astype(np.uint16) + hi.astype(np.uint16) + 1) >> 1).astype(np.uint8)
    return canvas, cov, (min_x, min_y)


def match_canvas_offset(
    base: np.ndarray,
    other: np.ndarray,
    bands: list[tuple[int, int]] | None = None,
) -> tuple[float, int, int]:
    oh, ow = other.shape[:2]
    if bands is None:
        bands = [(80, min(oh - 60, 440)), (160, min(oh - 60, 620))]
    bp = cv2.copyMakeBorder(base, 800, 800, 600, 600, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    best = (-1.0, 0, 0)
    for y0, y1 in bands:
        if y1 - y0 < 90 or ow < 160:
            continue
        x0, x1 = 56, ow - 56
        tpl = other[y0:y1, x0:x1]
        res = cv2.matchTemplate(bp, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv > best[0]:
            best = (float(mv), int(loc[0] - 600 - x0), int(loc[1] - 800 - y0))
    return best


def fill_missing_from_other(
    base_bgr: np.ndarray,
    base_cov: np.ndarray,
    other_bgr: np.ndarray,
    other_cov: np.ndarray,
    expand: bool = True,
    gain_bounds: tuple[float, float] = (0.92, 1.09),
) -> tuple[np.ndarray, np.ndarray]:
    """Align other_bgr onto base_bgr and fill ONLY uncovered pixels (base_cov==False)."""
    jys, jxs = np.where(other_cov)
    if len(jys) == 0:
        return base_bgr, base_cov
    jy_a, jy_b = int(jys.min()), int(jys.max()) + 1
    jx_a, jx_b = int(jxs.min()), int(jxs.max()) + 1
    other_bgr = other_bgr[jy_a:jy_b, jx_a:jx_b]
    other_cov = other_cov[jy_a:jy_b, jx_a:jx_b]

    y0 = min(70, other_bgr.shape[0] // 5)
    y1 = min(460, other_bgr.shape[0] - 40)
    x0, x1 = 44, other_bgr.shape[1] - 44
    if y1 <= y0 + 20 or x1 <= x0 + 20:
        return base_bgr, base_cov
    tpl = other_bgr[y0:y1, x0:x1]
    bp = cv2.copyMakeBorder(base_bgr, 300, 300, 200, 200, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    res = cv2.matchTemplate(bp, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    ox = int(loc[0] - 200 - x0)
    oy = int(loc[1] - 300 - y0)
    if mv < 0.45:
        return base_bgr, base_cov

    if expand:
        min_x, min_y = min(0, ox), min(0, oy)
        max_x = max(base_bgr.shape[1], ox + other_bgr.shape[1])
        max_y = max(base_bgr.shape[0], oy + other_bgr.shape[0])
    else:
        min_x, min_y = 0, 0
        max_x, max_y = base_bgr.shape[1], base_bgr.shape[0]
    cw, ch = max_x - min_x, max_y - min_y

    out = np.zeros((ch, cw, 3), dtype=np.uint8)
    out_cov = np.zeros((ch, cw), dtype=bool)
    ex0, ey0 = -min_x, -min_y
    out[ey0 : ey0 + base_bgr.shape[0], ex0 : ex0 + base_bgr.shape[1]] = base_bgr
    out_cov[ey0 : ey0 + base_bgr.shape[0], ex0 : ex0 + base_bgr.shape[1]] = base_cov

    jx0, jy0 = ox - min_x, oy - min_y
    # Clip source slice if expand==False
    sx0, sy0 = max(0, -jx0), max(0, -jy0)
    dx0, dy0 = max(0, jx0), max(0, jy0)
    fw = min(other_bgr.shape[1] - sx0, cw - dx0)
    fh = min(other_bgr.shape[0] - sy0, ch - dy0)
    if fw <= 0 or fh <= 0:
        return out, out_cov

    o_sub = other_bgr[sy0 : sy0 + fh, sx0 : sx0 + fw]
    oc_sub = other_cov[sy0 : sy0 + fh, sx0 : sx0 + fw]
    en_region = out[dy0 : dy0 + fh, dx0 : dx0 + fw]
    shared = out_cov[dy0 : dy0 + fh, dx0 : dx0 + fw] & oc_sub
    o_adj = o_sub.astype(np.float32)
    if shared.sum() > 2000:
        for ch_i in range(3):
            a_vals = en_region[:, :, ch_i][shared].astype(np.float32)
            b_vals = o_adj[:, :, ch_i][shared]
            std_b = float(b_vals.std())
            if std_b > 2.0:
                gain = float(np.clip(a_vals.std() / std_b, gain_bounds[0], gain_bounds[1]))
                bias = float(a_vals.mean() - gain * b_vals.mean())
                o_adj[:, :, ch_i] = np.clip(o_adj[:, :, ch_i] * gain + bias, 0, 255)

    fill_mask = oc_sub & (~out_cov[dy0 : dy0 + fh, dx0 : dx0 + fw])
    if fill_mask.any():
        dst = out[dy0 : dy0 + fh, dx0 : dx0 + fw]
        dst[fill_mask] = np.clip(np.round(o_adj[fill_mask]), 0, 255).astype(np.uint8)
        out_cov[dy0 : dy0 + fh, dx0 : dx0 + fw] |= fill_mask
    return out, out_cov


def crop_to_cov(img: np.ndarray, cov: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ys, xs = np.where(cov)
    if len(ys) == 0:
        return img, cov
    return (
        img[int(ys.min()) : int(ys.max()) + 1, int(xs.min()) : int(xs.max()) + 1].copy(),
        cov[int(ys.min()) : int(ys.max()) + 1, int(xs.min()) : int(xs.max()) + 1].copy(),
    )


# ---------------------------------------------------------------------------
# 2. World-space post-stitch cleanup (static actors, corners, UI notches)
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


def _patch_boxes_from_aligned_donor(
    out: np.ndarray,
    donor: np.ndarray,
    tpl_box: tuple[int, int, int, int],
    boxes: list[tuple[int, int, int, int]],
    feather: int = 6,
    min_ncc: float = 0.65,
    color_match: bool = True,
    gain_bounds: tuple[float, float] = (0.75, 1.35),
) -> bool:
    """Align donor onto out via tpl_box and feather-patch each box in out."""
    tx0, ty0, tx1, ty1 = tpl_box
    tpl = out[ty0:ty1, tx0:tx1]
    res = cv2.matchTemplate(donor, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    if mv < min_ncc:
        return False
    ox = int(loc[0] - tx0)
    oy = int(loc[1] - ty0)
    h, w = out.shape[:2]
    dh, dw = donor.shape[:2]

    gain = [1.0, 1.0, 1.0]
    bias = [0.0, 0.0, 0.0]
    if color_match:
        sx0, sy0 = max(0, ox), max(0, oy)
        sx1, sy1 = min(dw, w + ox), min(dh, h + oy)
        dx0, dy0 = sx0 - ox, sy0 - oy
        dx1, dy1 = sx1 - ox, sy1 - oy
        if dx1 > dx0 and dy1 > dy0:
            a_reg = out[dy0:dy1, dx0:dx1]
            b_reg = donor[sy0:sy1, sx0:sx1]
            shared = (a_reg.sum(axis=2) > 12) & (b_reg.sum(axis=2) > 12)
            if int(shared.sum()) > 1000:
                for ch_i in range(3):
                    av = a_reg[:, :, ch_i][shared].astype(np.float32)
                    bv = b_reg[:, :, ch_i][shared].astype(np.float32)
                    sb = float(bv.std())
                    if sb > 2.0:
                        g = float(np.clip(av.std() / sb, gain_bounds[0], gain_bounds[1]))
                        gain[ch_i] = g
                        bias[ch_i] = float(av.mean() - g * bv.mean())

    for x0, y0, x1, y1 in boxes:
        x0c, y0c = max(0, x0), max(0, y0)
        x1c, y1c = min(w, x1), min(h, y1)
        sx0, sy0 = x0c + ox, y0c + oy
        sx1, sy1 = x1c + ox, y1c + oy
        if sx0 < 0 or sy0 < 0 or sx1 > dw or sy1 > dh or x1c <= x0c or y1c <= y0c:
            continue
        patch = donor[sy0:sy1, sx0:sx1].astype(np.float32)
        if color_match:
            pad = 18
            lx0, ly0 = max(0, x0c - pad), max(0, y0c - pad)
            lx1, ly1 = min(w, x1c + pad), min(h, y1c + pad)
            lsx0, lsy0 = lx0 + ox, ly0 + oy
            lsx1, lsy1 = lx1 + ox, ly1 + oy
            if lsx0 >= 0 and lsy0 >= 0 and lsx1 <= dw and lsy1 <= dh:
                la = out[ly0:ly1, lx0:lx1].astype(np.float32)
                lb = donor[lsy0:lsy1, lsx0:lsx1].astype(np.float32)
                ring = np.ones((ly1 - ly0, lx1 - lx0), dtype=bool)
                ring[y0c - ly0 : y1c - ly0, x0c - lx0 : x1c - lx0] = False
                ring &= (la.sum(axis=2) > 12) & (lb.sum(axis=2) > 12)
                if int(ring.sum()) > 200:
                    for ch_i in range(3):
                        av = la[:, :, ch_i][ring]
                        bv = lb[:, :, ch_i][ring]
                        sb = float(bv.std())
                        if sb > 1.5:
                            g = float(np.clip(av.std() / sb, gain_bounds[0], gain_bounds[1]))
                            b = float(av.mean() - g * bv.mean())
                            patch[:, :, ch_i] = np.clip(patch[:, :, ch_i] * g + b, 0, 255)
                        else:
                            patch[:, :, ch_i] = np.clip(patch[:, :, ch_i] + (av.mean() - bv.mean()), 0, 255)
                else:
                    for ch_i in range(3):
                        patch[:, :, ch_i] = np.clip(patch[:, :, ch_i] * gain[ch_i] + bias[ch_i], 0, 255)
            else:
                for ch_i in range(3):
                    patch[:, :, ch_i] = np.clip(patch[:, :, ch_i] * gain[ch_i] + bias[ch_i], 0, 255)

        dst = out[y0c:y1c, x0c:x1c].astype(np.float32)
        if feather <= 0:
            out[y0c:y1c, x0c:x1c] = np.clip(np.round(patch), 0, 255).astype(np.uint8)
        else:
            ph, pw = y1c - y0c, x1c - x0c
            yy = np.minimum(np.arange(ph), np.arange(ph)[::-1])[:, None] + 1
            xx = np.minimum(np.arange(pw), np.arange(pw)[::-1])[None, :] + 1
            alpha = np.clip(np.minimum(yy, xx) / float(feather), 0.0, 1.0)[:, :, None]
            out[y0c:y1c, x0c:x1c] = np.clip(np.round(patch * alpha + dst * (1.0 - alpha)), 0, 255).astype(np.uint8)
    return True


def _fill_border_margins(out: np.ndarray) -> None:
    h, w = out.shape[:2]
    col_m = out[h // 4 : (3 * h) // 4, :].mean(axis=(0, 2))
    vx = np.where(col_m >= 3.0)[0]
    if len(vx) > 0:
        lx, rx = int(vx[0]) + 1, int(vx[-1]) - 1
        if 0 < lx < 20:
            out[:, :lx] = out[:, lx : lx + 1]
        if w - 20 < rx < w - 1:
            out[:, rx + 1 :] = out[:, rx : rx + 1]


def _extend_band(out: np.ndarray, src_y0: int, src_y1: int, dst_y0: int, dst_y1: int) -> None:
    """Tile vertical background strip seamlessly without black edges."""
    h = out.shape[0]
    src_y0, src_y1 = max(0, src_y0), min(h, src_y1)
    dst_y0, dst_y1 = max(0, dst_y0), min(h, dst_y1)
    band = out[src_y0:src_y1, :].copy()
    bh = band.shape[0]
    if bh <= 0 or dst_y1 <= dst_y0:
        return
    for y in range(dst_y0, dst_y1, bh):
        y2 = min(dst_y1, y + bh)
        out[y:y2, :] = band[: y2 - y, :]


def clean_submap_world(
    submap_id: int,
    world_bgr: np.ndarray,
    extra: dict[str, np.ndarray] | None = None,
) -> np.ndarray:
    """Clean static actors, UI corner notches, and unvisited diagonal corners."""
    out = world_bgr.copy()
    _fill_border_margins(out)
    h, w = out.shape[:2]

    if submap_id == 0:
        # sm00 dark_mystic_forest (1011x1561): clean Kihana BEFORE filling top-right unvisited corner, then villagers & Folka
        _clone_rect(out, (255, 310, 340, 445), dx=-105, dy=0, feather=6)     # Kihana (center clearing)
        _clone_rect(out, (540, 0, w, 490), dx=-420, dy=0, feather=8)         # top-right unvisited corner (now Kihana-free)
        # Villagers rows 1-4 (clone from clean upper blue-teal forest grass y=310..490)
        _clone_rect(out, (135, 500, 198, 605), dx=0, dy=-140, feather=6)     # left blonde
        _clone_rect(out, (245, 510, 360, 680), dx=0, dy=-200, feather=6)     # center offerings & tiny props
        _clone_rect(out, (410, 495, 488, 610), dx=0, dy=-150, feather=6)     # blue-hooded right
        _clone_rect(out, (105, 585, 175, 705), dx=165, dy=-220, feather=6)   # left red-shirt
        _clone_rect(out, (190, 600, 260, 720), dx=0, dy=-220, feather=6)     # green-hat
        _clone_rect(out, (360, 600, 430, 715), dx=0, dy=-220, feather=6)     # brown villager
        _clone_rect(out, (445, 585, 515, 700), dx=-140, dy=-220, feather=6)  # blue/gold villager
        _clone_rect(out, (528, 635, 600, 745), dx=-160, dy=-240, feather=6)  # yellow hat
        _clone_rect(out, (130, 690, 295, 860), dx=0, dy=-380, feather=6)     # 3 villagers + girl
        _clone_rect(out, (280, 815, 330, 910), dx=0, dy=-450, feather=6)     # faint figure below center
        _clone_rect(out, (320, 715, 405, 845), dx=0, dy=-360, feather=6)     # brown armor guy
        _clone_rect(out, (415, 695, 540, 815), dx=-135, dy=-340, feather=6)  # old wizard + girl
        _clone_rect(out, (140, 915, 220, 1040), dx=85, dy=0, feather=6)      # bottom-left dark figure
        _clone_rect(out, (875, 835, 960, 960), dx=-95, dy=0, feather=6)      # Folka on right shore

    elif submap_id == 1:
        # sm01 dark_mystic_shore (633x1094): clean top-right notch (if any), faint left crowd, Yubel & Folka
        _clone_rect(out, (535, 0, w, 96), dx=-110, dy=0, feather=5)
        _clone_rect(out, (0, 25, 240, 355), dx=235, dy=0, feather=8)
        _clone_rect(out, (80, 390, 145, 505), dx=95, dy=0, feather=6)      # Yubel
        _clone_rect(out, (480, 385, 575, 505), dx=-110, dy=0, feather=6)    # Folka

    elif submap_id == 2:
        # sm02 forest_fork_clear (807x1095): fill top-right & bottom-right cliff, clean Yubel & Folka
        _clone_rect(out, (695, 0, w, 96), dx=-120, dy=0, feather=5)
        _clone_rect(out, (625, 680, w, h), dx=-185, dy=0, feather=6)
        # Yubel at (250..315, 405..520): sunlit green grass from right clearing (x=395..465, y=410..530)
        _clone_rect(out, (250, 402, 318, 522), dx=145, dy=4, feather=8)
        # Folka at (690..765, 460..580): clean horizontal grass/dirt horizon directly to left
        _clone_rect(out, (688, 458, 768, 582), dx=-130, dy=0, feather=6)

    elif submap_id == 3:
        # sm03 forest_river_cliff: clean top corner notches & faint Folka ghost on grass bank above rocks
        _clone_rect(out, (0, 0, 160, 95), dx=165, dy=0, feather=4)
        _clone_rect(out, (535, 0, w, 95), dx=-110, dy=0, feather=4)
        _clone_rect(out, (292, 320, 338, 402), dx=46, dy=0, feather=5)      # Folka body on grass
        _clone_rect(out, (302, 396, 330, 412), dx=0, dy=15, feather=4)      # Folka boots at rock edge

    elif submap_id == 4:
        # sm04 forest_shrine_clear: fill missing corners & shadow Folka ghost cleanly from color-matched sm15
        if extra and "sm15" in extra:
            sm15_img = extra["sm15"]
            base_cov = out.sum(axis=2) > 8
            other_cov = sm15_img.sum(axis=2) > 8
            out, _ = fill_missing_from_other(out, base_cov, sm15_img, other_cov, expand=False, gain_bounds=(0.80, 1.30))
            _patch_boxes_from_aligned_donor(
                out,
                sm15_img,
                tpl_box=(350, 300, 750, 440),
                boxes=[(540, 440, 610, 525)],
                feather=6,
                min_ncc=0.70,
            )
        else:
            _clone_rect(out, (0, 0, 165, 95), dx=170, dy=0, feather=5)
            _clone_rect(out, (780, 0, w, 100), dx=-120, dy=0, feather=5)
            _clone_rect(out, (0, 775, 265, h), dx=270, dy=0, feather=6)

    elif submap_id == 5:
        # sm05 orde_village_square (981x1349): clean actors FIRST, then fill unvisited corners
        _clone_rect(out, (800, 0, w, 110), dx=0, dy=115, feather=6)
        _clone_rect(out, (905, 930, w, h), dx=-130, dy=0, feather=6)
        _clone_rect(out, (195, 490, 265, 605), dx=-85, dy=0, feather=5)     # Kihana
        _clone_rect(out, (315, 500, 370, 608), dx=-60, dy=0, feather=5)     # faint ghost
        _clone_rect(out, (635, 495, 705, 600), dx=145, dy=0, feather=5)     # ghost on laundry sheet
        _clone_rect(out, (660, 650, 735, 778), dx=-85, dy=0, feather=5)     # villager on path (+ shadow)
        _clone_rect(out, (0, 680, 296, h), dx=640, dy=-25, feather=8)       # fill left corner AFTER actor cleanup

    elif submap_id == 6:
        # sm06 orde_canal_deck (633x814, 398170301_p1): clean Kihana on deck & bottom villagers
        _clone_rect(out, (0, 0, 162, 95), dx=0, dy=98, feather=4)
        _clone_rect(out, (535, 0, w, 95), dx=-110, dy=0, feather=4)
        _clone_rect(out, (275, 325, 345, 445), dx=-85, dy=0, feather=5)     # Kihana on wooden deck
        _clone_rect(out, (220, 600, 285, 725), dx=-85, dy=0, feather=5)     # left villager
        _clone_rect(out, (340, 600, 410, 725), dx=85, dy=0, feather=5)      # right villager
        _clone_rect(out, (310, 665, 380, 785), dx=85, dy=0, feather=5)      # center-right girl
        _clone_rect(out, (250, 730, 325, h), dx=-80, dy=-80, feather=5)     # bottom-left villager

    elif submap_id == 7:
        # sm07 dusk_forest_cliff (633x1388): clean top-right notch, mid-trail ghost (keep rune monument at x=355..405), and 3 bottom actors
        _clone_rect(out, (535, 0, w, 95), dx=-110, dy=0, feather=4)
        _clone_rect(out, (270, 665, 355, 785), dx=-95, dy=0, feather=6)     # faint left mid-trail ghost
        _clone_rect(out, (280, 840, 355, 1014), dx=-90, dy=0, feather=6)    # Folka + left bottom actor
        _clone_rect(out, (350, 840, 428, 1014), dx=85, dy=0, feather=6)     # right bottom actor

    elif submap_id == 8:
        # sm08 orde_lakeside_dock (633x1092): clean top notches, Yubel in doorway (from sm06) & Folka on dock
        _clone_rect(out, (0, 0, 162, 95), dx=0, dy=98, feather=4)
        _clone_rect(out, (535, 0, w, 95), dx=-110, dy=0, feather=4)
        _clone_rect(out, (275, 485, 355, 600), dx=-95, dy=0, feather=5)     # Folka on dock
        if extra and "sm06" in extra:
            _patch_boxes_from_aligned_donor(
                out,
                extra["sm06"],
                tpl_box=(220, 300, 410, 420),
                boxes=[(278, 395, 350, 495)],
                feather=5,
                min_ncc=0.75,
                color_match=False,
            )

    elif submap_id == 9:
        # sm09 forest_wooden_bridge (633x1093): clean top notches, faint left ghosts & Yubel on dirt path
        _clone_rect(out, (0, 0, 162, 95), dx=165, dy=0, feather=4)
        _clone_rect(out, (535, 0, w, 95), dx=-110, dy=0, feather=4)
        _clone_rect(out, (275, 365, 335, 442), dx=0, dy=-180, feather=5)    # faint Folka/Ichor ghosts
        _clone_rect(out, (330, 340, 400, 452), dx=0, dy=-180, feather=5)    # Yubel on dirt path
        _clone_rect(out, (350, 444, 390, 458), dx=-42, dy=0, feather=4)     # Yubel shadow on dirt/grass edge

    elif submap_id == 10:
        # sm10 leviathan_misty_island (656x1158): clean corners, Folka, Yubel & faint bottom ghosts
        _clone_rect(out, (0, 0, 75, 105), dx=85, dy=0, feather=5)
        _clone_rect(out, (555, 0, w, 105), dx=-130, dy=0, feather=5)
        _clone_rect(out, (0, 1085, 85, h), dx=95, dy=0, feather=5)
        _clone_rect(out, (290, 595, 430, 745), dx=0, dy=-90, feather=6)     # Folka & Yubel
        _clone_rect(out, (290, 745, 415, 875), dx=0, dy=-150, feather=6)    # faint ghosts below

    elif submap_id == 11:
        # sm11 dusk_village_outskirts (633x1095): fill top-right notch, clean Yubel & Folka, fill bottom below y=670
        _clone_rect(out, (535, 0, w, 95), dx=-110, dy=0, feather=4)
        _clone_rect(out, (225, 380, 290, 490), dx=-75, dy=0, feather=5)     # Yubel
        _clone_rect(out, (335, 410, 410, 526), dx=80, dy=0, feather=5)      # Folka + shadow
        filled_from_sm05 = False
        if extra and "sm05" in extra:
            sm05_img = extra["sm05"]
            sm05_sub = (sm05_img[720:, 260:950].astype(np.float32) * 0.30).astype(np.uint8)
            tpl = out[510:660, 110:270]
            res = cv2.matchTemplate(sm05_sub, tpl, cv2.TM_CCOEFF_NORMED)
            _, mv, _, loc = cv2.minMaxLoc(res)
            if mv >= 0.45:
                ox_m = int(loc[0] - 110)
                oy_m = int(loc[1] - 510)
                y_start = 668
                for yy in range(y_start, h):
                    sy = yy + oy_m
                    if 0 <= sy < sm05_sub.shape[0]:
                        sx0 = max(0, ox_m)
                        sx1 = min(sm05_sub.shape[1], ox_m + w)
                        if sx1 > sx0:
                            out[yy, sx0 - ox_m : sx1 - ox_m] = sm05_sub[sy, sx0:sx1]
                            filled_from_sm05 = True
        if not filled_from_sm05:
            _extend_band(out, 550, 668, 668, h)
        else:
            # Fill left water edge (x=0..88) and bottom edge (y=886..h) seamlessly
            out[668:892, :88] = out[444:668, :88]
            _extend_band(out, 760, 886, 886, h)

    elif submap_id == 12:
        # sm12 dark_mystic_forest_violet (633x1095): top-right notch, 8 villagers + ghost, extend dark violet ground
        _clone_rect(out, (535, 0, w, 95), dx=-110, dy=0, feather=4)
        # Bottom 2 actors first from clean bottom y=598..685
        _clone_rect(out, (250, 515, 322, 602), dx=0, dy=83, feather=6)      # bottom girl lower half
        _clone_rect(out, (250, 490, 322, 525), dx=0, dy=110, feather=6)     # bottom girl upper half
        _clone_rect(out, (335, 455, 415, 575), dx=110, dy=110, feather=6)   # bottom dark knight
        # Middle row from now-clean y=545..685 and clean outer sides
        _clone_rect(out, (168, 415, 232, 525), dx=-70, dy=0, feather=6)     # left blue-dress girl
        _clone_rect(out, (432, 360, 492, 485), dx=75, dy=0, feather=6)      # right villager
        _clone_rect(out, (275, 350, 455, 485), dx=0, dy=200, feather=6)     # Folka + center-right villagers
        # Top row from clean sides & upper forest / now-clean violet ground
        _clone_rect(out, (165, 300, 230, 410), dx=-75, dy=0, feather=6)     # top-left elder woman
        _clone_rect(out, (225, 275, 290, 328), dx=0, dy=-105, feather=6)    # elder man upper
        _clone_rect(out, (225, 325, 285, 388), dx=0, dy=265, feather=6)     # elder man lower + shadow
        _clone_rect(out, (305, 290, 455, 328), dx=0, dy=-105, feather=6)    # blonde girl + right ghosts upper
        _clone_rect(out, (305, 325, 455, 362), dx=0, dy=265, feather=6)     # blonde girl + right ghosts lower
        _extend_band(out, 595, 686, 686, h)

    elif submap_id == 13:
        # sm13 forest_shrine_misty (633x1095): top notches & all 4 actors (Folka, center ghost, path ghost, Ichor)
        _clone_rect(out, (0, 0, 162, 95), dx=165, dy=0, feather=4)
        _clone_rect(out, (535, 0, w, 95), dx=-110, dy=0, feather=4)
        patched_13 = False
        if extra and "sm15" in extra:
            patched_13 = _patch_boxes_from_aligned_donor(
                out,
                extra["sm15"],
                tpl_box=(380, 300, 600, 650),
                boxes=[
                    (275, 265, 342, 368),  # Folka near upper ridge
                    (282, 452, 338, 528),  # faint center ghost
                    (338, 642, 390, 748),  # faint red/green path ghost
                    (238, 722, 300, 814),  # dark knight (Ichor + bottom edge)
                ],
                feather=6,
                min_ncc=0.75,
            )
        if not patched_13:
            _clone_rect(out, (282, 452, 338, 528), dx=-60, dy=0, feather=5)
            _clone_rect(out, (238, 722, 300, 804), dx=-60, dy=0, feather=5)
            _clone_rect(out, (338, 642, 390, 748), dx=0, dy=-80, feather=5)
            _clone_rect(out, (275, 265, 342, 368), dx=-65, dy=0, feather=5)

    elif submap_id == 14:
        # sm14 paladia_stone_plaza (633x1093): top notches & Folka ghost on symmetric center stone walkway
        _clone_rect(out, (0, 0, 162, 95), dx=165, dy=0, feather=4)
        _clone_rect(out, (535, 0, w, 95), dx=-110, dy=0, feather=4)
        _clone_rect(out, (285, 290, 350, 370), dx=0, dy=-105, feather=5)    # symmetric stone pavement directly above
        _clone_rect(out, (285, 368, 350, 405), dx=0, dy=405, feather=4)     # identical top blue frame from bottom square
        _clone_rect(out, (292, 404, 342, 442), dx=-52, dy=0, feather=4)     # identical top white mosaic tile

    elif submap_id == 15:
        # sm15 forest_shrine_epilogue (893x1220): fill top/bottom unvisited corners & faint ghost
        _clone_rect(out, (0, 0, 175, 105), dx=180, dy=0, feather=5)
        _clone_rect(out, (780, 0, w, 120), dx=-120, dy=0, feather=5)
        _clone_rect(out, (0, 1085, 225, h), dx=235, dy=0, feather=6)
        _clone_rect(out, (265, 505, 325, 585), dx=-65, dy=0, feather=5)

    elif submap_id == 16:
        # sm16 orde_west_flooded (633x698, 398170301_p0): clean villager & ghost, extend bottom from clean sm17
        _clone_rect(out, (280, 425, 355, 505), dx=-75, dy=0, feather=5)     # villager lower half (grass)
        _clone_rect(out, (280, 375, 330, 435), dx=-24, dy=-25, feather=4)   # villager upper half (laundry sheet)
        _clone_rect(out, (326, 375, 355, 428), dx=0, dy=-35, feather=4)     # clean right edge of sheet
        _clone_rect(out, (352, 375, 372, 435), dx=25, dy=0, feather=4)      # clean grass right of sheet
        _clone_rect(out, (340, 415, 362, 435), dx=26, dy=0, feather=4)      # clean bottom-right hem shadow
        _clone_rect(out, (520, 465, 595, 535), dx=-75, dy=0, feather=5)     # faint ghost below well
        if extra and "sm17" in extra:
            sm17_img = extra["sm17"]
            ext = np.zeros((1095, w, 3), dtype=np.uint8)
            ext[:h, :] = out
            tpl = out[505:675, 20:260]
            res = cv2.matchTemplate(sm17_img, tpl, cv2.TM_CCOEFF_NORMED)
            _, mv, _, loc = cv2.minMaxLoc(res)
            if mv >= 0.65:
                ox_m = int(loc[0] - 20)
                oy_m = int(loc[1] - 505)
                for yy in range(h - 4, 1095):
                    sy = yy + oy_m
                    if 0 <= sy < sm17_img.shape[0]:
                        sx0 = max(0, ox_m)
                        sx1 = min(sm17_img.shape[1], ox_m + w)
                        if sx1 > sx0:
                            ext[yy, sx0 - ox_m : sx1 - ox_m] = sm17_img[sy, sx0:sx1]
                out = ext
            else:
                out = ext
                _extend_band(out, 550, h - 4, h - 4, 1095)

    elif submap_id == 17:
        # sm17 orde_west_cottages (691x884, 398170502_p1): fill top-left corner & clean ALL actors cleanly
        _clone_rect(out, (0, 0, 72, 192), dx=75, dy=0, feather=6)           # top-left water/grass corner
        if extra and "sm16" in extra:
            _patch_boxes_from_aligned_donor(
                out,
                extra["sm16"],
                tpl_box=(200, 150, 500, 320),
                boxes=[
                    (378, 142, 448, 266),  # top man on grass lane (+ shadow)
                    (488, 210, 565, 340),  # elder woman on grass lane (+ shadow)
                ],
                feather=6,
                min_ncc=0.70,
                color_match=True,
                gain_bounds=(0.90, 1.35),
            )
        else:
            _clone_rect(out, (378, 142, 448, 266), dx=75, dy=-40, feather=5)
            _clone_rect(out, (488, 210, 565, 340), dx=70, dy=-90, feather=5)
        # Man by stone fence (boots extend to y=482)
        _clone_rect(out, (295, 350, 326, 440), dx=0, dy=-85, feather=4)
        _clone_rect(out, (322, 350, 362, 445), dx=55, dy=0, feather=4)
        _clone_rect(out, (295, 440, 362, 482), dx=75, dy=0, feather=4)
        # Right girl + shadow (down to y=505), barrel man, faint path ghosts
        _clone_rect(out, (552, 365, 622, 505), dx=-80, dy=0, feather=5)
        _clone_rect(out, (218, 478, 278, 600), dx=-75, dy=0, feather=5)
        _clone_rect(out, (298, 485, 415, 592), dx=115, dy=-10, feather=5)
        # Lower center crowd (Kihana, Folka, Yubel, black mage) using natural shaded grass (x=372..465, y=305..385)
        _clone_rect(out, (265, 545, 335, 855), dx=-70, dy=15, feather=5)
        _clone_rect(out, (330, 545, 412, 635), dx=45, dy=-240, feather=6)
        _clone_rect(out, (330, 630, 412, 720), dx=45, dy=-325, feather=6)
        _clone_rect(out, (330, 715, 412, 800), dx=45, dy=-410, feather=6)
        _clone_rect(out, (330, 795, 412, 855), dx=45, dy=-475, feather=6)
        _clone_rect(out, (405, 545, 468, 635), dx=-32, dy=-240, feather=6)
        _clone_rect(out, (405, 630, 468, 720), dx=-32, dy=-325, feather=6)
        _clone_rect(out, (405, 715, 468, 800), dx=-32, dy=-410, feather=6)
        _clone_rect(out, (405, 795, 468, 855), dx=-32, dy=-475, feather=6)
        # Purple bush figure & faint green girl beside right cottage (AFTER lower center crowd is clean)
        _clone_rect(out, (500, 590, 538, 644), dx=0, dy=-55, feather=4)
        _clone_rect(out, (475, 640, 538, 702), dx=-55, dy=15, feather=4)

    elif submap_id == 18:
        # sm18 orde_canal_deck_cloud (633x815, 398170601_p2): clean Kihana & bottom path shadow
        _clone_rect(out, (270, 385, 350, 505), dx=-85, dy=0, feather=5)     # Kihana on wooden deck
        _clone_rect(out, (275, 660, 345, 785), dx=-70, dy=0, feather=5)     # center path actor

    return out


# ---------------------------------------------------------------------------
# 3. Evaluation (SSIM & NCC on background pixels)
# ---------------------------------------------------------------------------

def _compute_masked_ssim(a_bgr: np.ndarray, b_bgr: np.ndarray, mask: np.ndarray) -> float:
    ga = cv2.cvtColor(a_bgr, cv2.COLOR_BGR2GRAY).astype(np.float64)
    gb = cv2.cvtColor(b_bgr, cv2.COLOR_BGR2GRAY).astype(np.float64)
    k = (11, 11)
    sig = 1.5
    mu1 = cv2.GaussianBlur(ga, k, sig)
    mu2 = cv2.GaussianBlur(gb, k, sig)
    mu1_sq = mu1 * mu1
    mu2_sq = mu2 * mu2
    mu1_mu2 = mu1 * mu2
    sig1_sq = np.maximum(0.0, cv2.GaussianBlur(ga * ga, k, sig) - mu1_sq)
    sig2_sq = np.maximum(0.0, cv2.GaussianBlur(gb * gb, k, sig) - mu2_sq)
    sig12 = cv2.GaussianBlur(ga * gb, k, sig) - mu1_mu2
    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2
    num = (2.0 * mu1_mu2 + c1) * (2.0 * sig12 + c2)
    den = (mu1_sq + mu2_sq + c1) * (sig1_sq + sig2_sq + c2)
    ssim_map = num / np.maximum(den, 1e-9)
    er = cv2.erode(mask.astype(np.uint8), np.ones((9, 9), np.uint8), iterations=1) > 0
    if int(er.sum()) < 500:
        er = mask
    return float(ssim_map[er].mean())


def eval_bg_metrics(
    ren_world: np.ndarray,
    ref_world: np.ndarray,
    is_en: bool = True,
    pct: float = 75.0,
) -> dict[str, Any]:
    dlg_top = EN_DLG_TOP if is_en else JP_DLG_TOP
    y0, y1 = 100, min(dlg_top - 24, 580)
    x0, x1 = 44, WORLD_W - 44
    tpl = ref_world[y0:y1, x0:x1]
    res = cv2.matchTemplate(ren_world, tpl, cv2.TM_CCOEFF_NORMED)
    _, _, _, loc = cv2.minMaxLoc(res)
    cam_x = int(loc[0] - x0)
    cam_y = int(loc[1] - y0)

    cx0 = max(0, cam_x)
    cy0 = max(0, cam_y)
    cx1 = min(ren_world.shape[1], cam_x + WORLD_W)
    cy1 = min(ren_world.shape[0], cam_y + WORLD_H)
    rx0 = cx0 - cam_x
    ry0 = cy0 - cam_y
    cw = cx1 - cx0
    ch = cy1 - cy0

    crop_ren = np.zeros_like(ref_world)
    crop_ren[ry0 : ry0 + ch, rx0 : rx0 + cw] = ren_world[cy0:cy1, cx0:cx1]

    vm = np.zeros((WORLD_H, WORLD_W), dtype=bool)
    vm[ry0 + 12 : min(ry0 + ch, dlg_top - 8), rx0 + 10 : rx0 + cw - 10] = True
    if is_en:
        vm[0:92, 0:160] = False
        vm[0:92, WORLD_W - 94 :] = False
    else:
        if has_pause_button_jp(ref_world):
            vm[0:92, WORLD_W - 94 :] = False
    vm &= (crop_ren.sum(axis=2) > 6)

    a = crop_ren.astype(np.float32)
    b = ref_world.astype(np.float32)
    diff = np.abs(a - b).mean(axis=2)
    thr = float(np.percentile(diff[vm], pct)) if vm.any() else 255.0
    bg = vm & (diff <= thr)

    def _ncc(m: np.ndarray) -> float:
        if int(m.sum()) < 200:
            return 0.0
        va = a[m] - a[m].mean()
        vb = b[m] - b[m].mean()
        return float((va * vb).sum() / (np.linalg.norm(va) * np.linalg.norm(vb) + 1e-9))

    return {
        "full_ncc": round(_ncc(vm), 4),
        "bg_ncc": round(_ncc(bg), 4),
        "bg_ssim": round(_compute_masked_ssim(crop_ren, ref_world, bg), 4),
        "cam_world": [cam_x, cam_y],
        "crop_ren": crop_ren,
    }


def _check_mst_overrides() -> dict[str, Any]:
    """Verify F_MISSION_MST & F_RESOURCE_MAP_MST for Area 817 (_SCENE_MAP_OVERRIDES=0)."""
    mst_dir = ROOT / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded"
    if not mst_dir.is_dir():
        mst_dir = MAIN_ROOT / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded"
    missions: list[dict[str, Any]] = []
    if (mst_dir / "F_MISSION_MST.ndjson").is_file():
        with (mst_dir / "F_MISSION_MST.ndjson").open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if str(r.get("uv60hgDW")) == "817" and str(r.get("q4f9IdMs") or "").strip():
                    res = [x.strip() for x in str(r["q4f9IdMs"]).split(",") if x.strip()]
                    missions.append({
                        "mission_id": str(r["qo3PECw6"]),
                        "map_id": res[0] if res else None,
                        "scene_id": res[1] if len(res) > 1 else None,
                        "bgm_ids": [int(x) for x in res[2:] if x.isdigit()],
                    })
    res_rows: list[dict[str, Any]] = []
    if (mst_dir / "F_RESOURCE_MAP_MST.ndjson").is_file():
        with (mst_dir / "F_RESOURCE_MAP_MST.ndjson").open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                rid = str(r.get("Nnb20keZ") or "")
                if rid in ("298171", "108519") or rid.startswith("39817"):
                    res_rows.append(r)
    jp_compat_p = ROOT / "build" / "engine_overlay" / "jp_compat.py"
    override_hits = []
    if jp_compat_p.is_file():
        txt = jp_compat_p.read_text(encoding="utf-8")
        for m in re.finditer(r"['\"](39817\d+\.cpk)['\"]", txt):
            override_hits.append(m.group(1))
    all_298171 = len(missions) == 19 and all(m["map_id"] == "298171" for m in missions)
    return {
        "mst_dir": str(mst_dir),
        "story_missions_found": len(missions),
        "all_declare_298171": all_298171,
        "f_resource_map_mst_existing_rows": res_rows,
        "jp_compat_scene_map_overrides_for_817": override_hits,
        "scene_map_overrides_needed": 0 if all_298171 else len(missions),
    }


# ---------------------------------------------------------------------------
# 4. Main pipeline
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="Build 29817100.cpk custom map for Area 817")
    ap.add_argument("--dump-raw", type=Path, default=None, help="Dump raw stitched submaps and exit")
    args = ap.parse_args()

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    en_path = ROOT / idx["videos"]["en_full_rleruhFvrEE.mp4"]["file"]

    en_specs: list[tuple[str, int, int, int, bool, int]] = []
    en_refs_req: dict[str, int] = {}
    jp_specs_by_vid: dict[str, list[tuple[str, int, int, int, bool, int]]] = {}
    jp_refs_by_vid: dict[str, dict[str, int]] = {}
    jp_cx_by_vid: dict[str, tuple[int, int]] = {}

    pan_keys = {
        "398170101_p0", "398170102_p0", "398170201_p2", "398170203_p0",
        "398170301_p1", "398170302_p0", "398170303_p0", "398170402_p0",
        "398170501_p0", "398170502_p1", "398170601_p0", "398170601_p2",
        "398170701_p0", "398170703_p0", "398170801_p0", "398170802_p0",
    }
    dark_keys = {
        "398170101_p0", "398170102_p0", "398170201_p1",
        "398170302_p0", "398170303_p0", "398170601_p1", "398170602_p0",
    }

    for s in idx["scenes"]:
        sid = str(s["scene_id"])
        en = s["en_reference"]
        cuts = en.get("internal_cuts") or []
        bounds = [float(en["t_start"])]
        for c in cuts:
            bounds.append(float(c["start_sec"]))
            bounds.append(float(c["end_sec"]))
        bounds.append(float(en["t_end"]))
        parts = [(bounds[i], bounds[i + 1]) for i in range(0, len(bounds), 2) if bounds[i + 1] - bounds[i] > 0.5]
        for pi, (ta, tb) in enumerate(parts):
            key = f"{sid}_p{pi}"
            f0 = int(round((ta + 0.25) * 30.0))
            f1 = int(round((tb - 0.25) * 30.0))
            if f1 <= f0:
                f0, f1 = int(round(ta * 30.0)), int(round(tb * 30.0))
            stride = 5 if key in pan_keys else max(5, (f1 - f0) // 50)
            en_specs.append((key, f0, f1, stride, key in dark_keys, f1))
            frac = 0.45 if sid == "398170101" else (0.12 if sid == "398170501" else 0.35)
            en_refs_req[key] = int(round((ta + frac * (tb - ta)) * 30.0))

        # Decode JP for every segment (for top-corner HUD notch infill + JP verification)
        vfile = str(s["video_file"])
        vmeta = idx["videos"][Path(vfile).name]
        jp_cx_by_vid[vfile] = (int(vmeta["portrait_crop_x"][0]), int(vmeta["portrait_crop_x"][1]))
        jsegs = s.get("segments") or [{"i": 0, "start_frame": s["start_frame"], "end_frame": s["end_frame"]}]
        for jseg in jsegs:
            key = f"{sid}_p{jseg['i']}"
            jf0, jf1 = int(jseg["start_frame"]) + 6, int(jseg["end_frame"]) - 6
            if jf1 <= jf0:
                jf0, jf1 = int(jseg["start_frame"]), int(jseg["end_frame"])
            jstride = 10 if key in pan_keys else max(8, (jf1 - jf0) // 25)
            jp_specs_by_vid.setdefault(vfile, []).append((key, jf0, jf1, jstride, key in dark_keys, jf1))
            frac = 0.45 if sid == "398170101" else (0.12 if sid == "398170501" else 0.35)
            jp_refs_by_vid.setdefault(vfile, {})[key] = int(round(jf0 + frac * (jf1 - jf0)))

    print("[1/5] Decoding EN 720p & JP 480p segments...", flush=True)
    F_en, REFS_en = _decode_video_segments(en_path, EN_CX, en_specs, en_refs_req, is_jp=False)
    F_jp: dict[str, list[tuple[int, np.ndarray, bool]]] = {}
    REFS_jp: dict[str, np.ndarray] = {}
    for vfile, jspecs in sorted(jp_specs_by_vid.items()):
        fj, rj = _decode_video_segments(ROOT / vfile, jp_cx_by_vid[vfile], jspecs, jp_refs_by_vid[vfile], is_jp=True)
        F_jp.update(fj)
        REFS_jp.update(rj)
    print(f"  Decoded {len(F_en)} EN + {len(F_jp)} JP segments in {time.time() - t0:.1f}s", flush=True)

    print("[2/5] Aligning & median-stitching 19 panoramic submaps...", flush=True)

    pan_bounds_by_seg: dict[str, dict[str, int]] = {}

    def _seg_placed(key: str, lx: bool = False, ly: bool = False, is_jp: bool = False):
        frs = F_jp[key] if is_jp else F_en[key]
        sh = track_camera_shifts_dense(frs, lock_x=lx, lock_y=ly)
        if not is_jp and sh:
            pan_bounds_by_seg[key] = {
                "dx_min": int(min(s[0] for s in sh)),
                "dx_max": int(max(s[0] for s in sh)),
                "dy_min": int(min(s[1] for s in sh)),
                "dy_max": int(max(s[1] for s in sh)),
            }
        return build_pan_placed(frs, sh, is_jp=is_jp)

    def stitch_group(
        en_segs: list[tuple[str, bool, bool, list[tuple[int, int]] | None]],
        jp_segs: list[tuple[str, bool, bool]] | None = None,
    ) -> np.ndarray:
        k0, lx0, ly0, _ = en_segs[0]
        base_pl = _seg_placed(k0, lx=lx0, ly=ly0, is_jp=False)
        base_bgr, _, _ = stitch_frames_median(base_pl)
        all_pl = list(base_pl)
        for key, lx, ly, bands in en_segs[1:]:
            pl = _seg_placed(key, lx=lx, ly=ly, is_jp=False)
            cb, _, _ = stitch_frames_median(pl)
            mv, ox, oy = match_canvas_offset(base_bgr, cb, bands=bands)
            print(f"    align {key} -> {k0}: ncc={mv:.3f} @ ({ox},{oy})", flush=True)
            if mv >= 0.45:
                for fr, vm, px, py in pl:
                    all_pl.append((fr, vm, px + ox, py + oy))
        en_bgr, en_cov, _ = stitch_frames_median(all_pl)
        out, out_cov = en_bgr, en_cov
        if jp_segs:
            for jk, jlx, jly in jp_segs:
                jpl = _seg_placed(jk, lx=jlx, ly=jly, is_jp=True)
                jb, jc, _ = stitch_frames_median(jpl)
                out, out_cov = fill_missing_from_other(out, out_cov, jb, jc, expand=True)
        cropped, _ = crop_to_cov(out, out_cov)
        return cropped

    sm00 = stitch_group([("398170102_p0", False, False, [(40, 340)]), ("398170101_p0", True, False, [(40, 340)])],
                        [("398170102_p0", False, False), ("398170101_p0", True, False)])
    sm01 = stitch_group([("398170201_p1", True, True, None)], [("398170201_p1", True, True)])
    sm02 = stitch_group([("398170201_p2", False, True, None), ("398170201_p0", True, True, None)],
                        [("398170201_p2", False, True), ("398170201_p0", True, True)])
    sm03 = stitch_group([("398170202_p0", False, True, None)], [("398170202_p0", False, True)])
    sm04 = stitch_group([("398170203_p0", False, False, None)], [("398170203_p0", False, False)])
    sm05 = stitch_group([("398170701_p0", False, True, None), ("398170601_p0", False, True, [(80, 440)])],
                        [("398170701_p0", False, True), ("398170601_p0", False, True)])
    sm06 = stitch_group([("398170301_p1", True, False, None)], [("398170301_p1", True, False)])
    sm07 = stitch_group([("398170302_p0", True, False, None), ("398170303_p0", True, False, None)],
                        [("398170302_p0", True, False), ("398170303_p0", True, False)])
    sm08 = stitch_group([("398170401_p0", True, True, None)], [("398170401_p0", True, True)])
    sm09 = stitch_group([("398170402_p0", True, False, None)], [("398170402_p0", True, False)])

    # sm10: Leviathan misty island (pre-Leviathan water + full island pan + JP bottom/notch infill)
    f501 = F_en["398170501_p0"]
    f501_pre = [x for x in f501 if x[0] <= int(1432 * 30)]
    sh501_pre = track_camera_shifts_dense(f501_pre, lock_x=False, lock_y=False)
    sh501_all = track_camera_shifts_dense(f501, lock_x=False, lock_y=False)
    pan_bounds_by_seg["398170501_p0"] = {
        "dx_min": int(min(s[0] for s in sh501_all)),
        "dx_max": int(max(s[0] for s in sh501_all)),
        "dy_min": int(min(s[1] for s in sh501_all)),
        "dy_max": int(max(s[1] for s in sh501_all)),
    }
    _ = _seg_placed("398170502_p0", lx=True, ly=True)
    pl501_pre = build_pan_placed(f501_pre, sh501_pre, is_jp=False)
    pl501_all = build_pan_placed(f501, sh501_all, is_jp=False)
    b501_pre, _, _ = stitch_frames_median(pl501_pre)
    pl501_bot = []
    for fr, vm, ox, oy in pl501_all:
        vm2 = vm.copy()
        vm2[:340, :] = False
        if vm2.any():
            pl501_bot.append((fr, vm2, ox, oy))
    c501_bot, _, _ = stitch_frames_median(pl501_bot)
    mv_b, ox_b, oy_b = match_canvas_offset(b501_pre, c501_bot, bands=[(360, 650)])
    pl_sm10 = list(pl501_pre)
    for fr, vm, ox, oy in pl501_bot:
        pl_sm10.append((fr, vm, ox + ox_b, oy + oy_b))
    sm10_en, sm10_cov, _ = stitch_frames_median(pl_sm10)
    jpl501 = _seg_placed("398170501_p0", is_jp=True)
    jb501, jc501, _ = stitch_frames_median(jpl501)
    sm10_en, sm10_cov = fill_missing_from_other(sm10_en, sm10_cov, jb501, jc501, expand=True)
    sm10, _ = crop_to_cov(sm10_en, sm10_cov)

    sm11 = stitch_group([("398170601_p1", True, True, None)], [("398170601_p1", True, True)])
    sm12 = stitch_group([("398170602_p0", True, True, None)], [("398170602_p0", True, True)])
    sm13 = stitch_group([("398170703_p0", True, False, None), ("398170702_p0", True, True, None)],
                        [("398170703_p0", True, False), ("398170702_p0", True, True)])
    sm14 = stitch_group([("398170801_p0", True, False, None)], [("398170801_p0", True, False)])
    sm15 = stitch_group([("398170802_p0", False, False, None)], [("398170802_p0", False, False)])
    sm16 = stitch_group([("398170301_p0", True, True, None)], [("398170301_p0", True, True)])
    sm17 = stitch_group([("398170502_p1", False, False, None)], [("398170502_p1", False, False)])
    sm18 = stitch_group([("398170601_p2", True, False, None)], [("398170601_p2", True, False)])

    # Segment ref tuple: (submap_id, slug, scenes, seg_keys, canvas, prim_sk, note)
    submap_defs: list[tuple[int, str, list[str], list[str], np.ndarray, str, str]] = [
        (0,  "dark_mystic_forest",        ["398170101", "398170102"], ["398170101_p0", "398170102_p0"], sm00, "398170102_p0", "Dark blue-violet mystic forest clearing & shore"),
        (1,  "dark_mystic_shore",         ["398170201"],              ["398170201_p1"], sm01, "398170201_p1", "Dark misty forest shoreline (Yubel & Folka cut)"),
        (2,  "forest_fork_clear",         ["398170201"],              ["398170201_p0", "398170201_p2"], sm02, "398170201_p2", "Sunlit forest dirt fork with cliff drop-off"),
        (3,  "forest_river_cliff",        ["398170202"],              ["398170202_p0"], sm03, "398170202_p0", "Rocky riverbank & grassy trail"),
        (4,  "forest_shrine_clear",       ["398170203"],              ["398170203_p0"], sm04, "398170203_p0", "Sunlit forest shrine clearing"),
        (5,  "orde_village_square",       ["398170601", "398170701"], ["398170701_p0", "398170601_p0"], sm05, "398170701_p0", "Orde Village square, red-roofed inn, laundry & well"),
        (6,  "orde_canal_deck",           ["398170301"],              ["398170301_p1"], sm06, "398170301_p1", "Orde red-roofed house with wooden deck & canal ladder"),
        (7,  "dusk_forest_cliff",         ["398170302", "398170303"], ["398170302_p0", "398170303_p0"], sm07, "398170303_p0", "Dusk/night rocky cliff & flood river edge"),
        (8,  "orde_lakeside_dock",        ["398170401"],              ["398170401_p0"], sm08, "398170401_p0", "Orde lakeside wooden pier & dock house"),
        (9,  "forest_wooden_bridge",      ["398170402"],              ["398170402_p0"], sm09, "398170402_p0", "Grassy forest road with wooden plank bridge"),
        (10, "leviathan_misty_island",    ["398170501", "398170502"], ["398170501_p0", "398170502_p0"], sm10, "398170501_p0", "Misty sea peninsula (Leviathan sanctuary)"),
        (11, "dusk_village_outskirts",    ["398170601"],              ["398170601_p1"], sm11, "398170601_p1", "Dusk/night village outskirts road by water"),
        (12, "dark_mystic_forest_violet", ["398170602"],              ["398170602_p0"], sm12, "398170602_p0", "Violet-lit mystic forest clearing"),
        (13, "forest_shrine_misty",       ["398170702", "398170703"], ["398170702_p0", "398170703_p0"], sm13, "398170703_p0", "Misty forest shrine clearing (Stage 7 farewell)"),
        (14, "paladia_stone_plaza",       ["398170801"],              ["398170801_p0"], sm14, "398170801_p0", "Sunlit Paladia stone plaza with dragon statues"),
        (15, "forest_shrine_epilogue",    ["398170802"],              ["398170802_p0"], sm15, "398170802_p0", "Forest shrine clearing epilogue wide panorama"),
        (16, "orde_west_flooded",         ["398170301"],              ["398170301_p0"], sm16, "398170301_p0", "Flooded Orde Village west yard (laundry, well & floodwater)"),
        (17, "orde_west_cottages",        ["398170502"],              ["398170502_p1"], sm17, "398170502_p1", "Orde Village west cottages after flood recedes"),
        (18, "orde_canal_deck_cloud",     ["398170601"],              ["398170601_p2"], sm18, "398170601_p2", "Orde canal deck with drifting cloud shadow"),
    ]

    if args.dump_raw is not None:
        args.dump_raw.mkdir(parents=True, exist_ok=True)
        for mid, slug, _sids, _sks, canvas, _prim, _note in submap_defs:
            cv2.imwrite(str(args.dump_raw / f"raw_sm{mid:02d}_{slug}.png"), canvas)
        return 0

    print("[3/5] Cleaning static actors & packing 58x58 tile atlas (prefix c817_mc_)...", flush=True)
    packer = mbc.TileAtlasPacker(prefix="c817_mc", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232 world px
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []
    cleaned_canvases: dict[int, np.ndarray] = {}

    # Clean donors first (sm15 -> sm04, sm13; sm05 -> sm11; sm06 -> sm08; sm16_top -> sm17 -> sm16)
    sm16_top_clean = clean_submap_world(16, sm16)
    extra_donors = {
        "sm15": clean_submap_world(15, sm15),
        "sm05": clean_submap_world(5, sm05),
        "sm06": clean_submap_world(6, sm06),
        "sm17": clean_submap_world(17, sm17, extra={"sm16": sm16_top_clean}),
    }

    for mid, slug, sids, seg_keys, raw_w, _prim, note in submap_defs:
        if mid == 15:
            world_bgr = extra_donors["sm15"]
        elif mid == 5:
            world_bgr = extra_donors["sm05"]
        elif mid == 17:
            world_bgr = extra_donors["sm17"]
        else:
            world_bgr = clean_submap_world(mid, raw_w, extra=extra_donors)
        cleaned_canvases[mid] = world_bgr

        wh, ww = world_bgr.shape[:2]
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

        # Compute combined pan bounds across segments of this submap
        seg_pans = {sk: pan_bounds_by_seg.get(sk, {"dx_min": 0, "dx_max": 0, "dy_min": 0, "dy_max": 0}) for sk in seg_keys}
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
            "pan_bounds_by_segment": seg_pans,
            "note": note,
        })
        print(f"  sm{mid:02d} ({slug:26s}): content={ww}x{wh}w tiles={tw:2d}x{th:2d} ({tw*TILE_PX}x{th*TILE_PX}w)", flush=True)

    chips, chip_pngs = packer.export_sheets()
    total_tiles = sum(packer._sheet_counts)
    total_entries = 3 + len(chip_pngs)
    print(f"  Packed {total_tiles} unique tiles into {len(chips)} sheets (prefix=c817_mc_, entries={total_entries})", flush=True)

    print("[4/5] Compiling map.bin, packing 29817100.cpk, and verifying integrity...", flush=True)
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
        f"{120002 + 2 * m['submap_id']},수경의 무녀 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    assert "\r\n" in map_text_lines and "\n" not in map_text_lines.replace("\r\n", "")
    assert not _JP_RE.search(map_text_lines)
    for _, fn in chips:
        assert fn.startswith("c817_mc_") and not _JP_RE.search(fn)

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

    # Full CPK unpack & PNG RGBA validation
    raw_cpk = OUT_CPK.read_bytes()
    pack = _cpk.Cpk.load_bytes(raw_cpk, encoding="cp932")
    unpacked = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    assert "map.bin" in unpacked and "map_text.txt" in unpacked and "map_teller.txt" in unpacked
    parsed_back = mbc.parse_map_bin(unpacked["map.bin"])
    assert len(parsed_back["submaps"]) == len(submap_defs)
    verified_pngs = 0
    for _, fn in parsed_back["chips"]:
        assert fn in unpacked, f"Missing referenced PNG in CPK: {fn}"
        im_pil = Image.open(io.BytesIO(unpacked[fn]))
        assert im_pil.mode == "RGBA" and im_pil.size == (mbc.SHEET_PX, mbc.SHEET_PX), f"Bad PNG {fn}: {im_pil.mode} {im_pil.size}"
        arr_a = np.asarray(im_pil)[:, :, 3]
        assert int(arr_a.max()) > 0, f"Zero alpha in {fn}"
        verified_pngs += 1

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
    print(f"  Verified {OUT_CPK.name} ({OUT_CPK.stat().st_size:,} B) | {verified_pngs} c817_mc_*.png RGBA OK | Sorted={sorted_ok} | Bijection={bijection_ok}", flush=True)

    print("[5/5] Evaluating SSIM/NCC against EN & JP frames + rendering custom_map_proof_sheet.png...", flush=True)
    proof_rows: list[np.ndarray] = []
    all_nccs: list[float] = []
    all_ssims: list[float] = []
    seg_results: dict[str, dict[str, Any]] = {}

    for mid, slug, sids, seg_keys, _raw_w, prim_sk, note in submap_defs:
        ren_world, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        seg_scores: dict[str, dict[str, Any]] = {}
        prim_crop: np.ndarray | None = None
        for sk in seg_keys:
            ev_en = eval_bg_metrics(ren_world, REFS_en[sk], is_en=True, pct=75.0)
            ev_jp = eval_bg_metrics(ren_world, REFS_jp[sk], is_en=False, pct=75.0)
            if sk == prim_sk:
                prim_crop = ev_en["crop_ren"]
            rec = {
                "submap_id": mid,
                "slug": slug,
                "bg_ncc_en": ev_en["bg_ncc"],
                "bg_ssim_en": ev_en["bg_ssim"],
                "full_ncc_en": ev_en["full_ncc"],
                "cam_world_en": ev_en["cam_world"],
                "bg_ncc_jp": ev_jp["bg_ncc"],
                "bg_ssim_jp": ev_jp["bg_ssim"],
                "full_ncc_jp": ev_jp["full_ncc"],
                "cam_world_jp": ev_jp["cam_world"],
                "pan_bounds_world": pan_bounds_by_seg.get(sk, {"dx_min": 0, "dx_max": 0, "dy_min": 0, "dy_max": 0}),
            }
            seg_scores[sk] = rec
            seg_results[sk] = rec
            all_nccs.append(ev_en["bg_ncc"])
            all_ssims.append(ev_en["bg_ssim"])

        min_ncc = round(min(v["bg_ncc_en"] for v in seg_scores.values()), 4)
        min_ssim = round(min(v["bg_ssim_en"] for v in seg_scores.values()), 4)
        avg_ncc = round(sum(v["bg_ncc_en"] for v in seg_scores.values()) / len(seg_scores), 4)
        avg_ssim = round(sum(v["bg_ssim_en"] for v in seg_scores.values()) / len(seg_scores), 4)
        submaps_meta[mid]["unique_tile_count"] = int(len(set(submaps_doc[mid]["base_layer"])))
        submaps_meta[mid]["verify_min_bg_ncc"] = min_ncc
        submaps_meta[mid]["verify_avg_bg_ncc"] = avg_ncc
        submaps_meta[mid]["verify_min_bg_ssim"] = min_ssim
        submaps_meta[mid]["verify_avg_bg_ssim"] = avg_ssim
        submaps_meta[mid]["segment_verify"] = seg_scores
        print(f"  sm{mid:02d} ({slug:26s}): min_ncc={min_ncc:.4f} min_ssim={min_ssim:.4f}", flush=True)

        # Proof row: [Original Video Ref Frame | Reconstructed Submap Tile Render | Full Submap Overview]
        th_p, tw_p = 320, 187
        orig_s = cv2.resize(REFS_en[prim_sk][:665, :], (tw_p, th_p), interpolation=cv2.INTER_AREA)
        assert prim_crop is not None
        ren_s = cv2.resize(prim_crop[:665, :], (tw_p, th_p), interpolation=cv2.INTER_AREA)

        ov_src = ren_world[pad_px : ren_world.shape[0] - pad_px, pad_px : ren_world.shape[1] - pad_px]
        ov_panel_w = 500
        scale_ov = min((th_p - 30) / max(1, ov_src.shape[0]), (ov_panel_w - 8) / max(1, ov_src.shape[1]))
        ov_w = max(60, int(round(ov_src.shape[1] * scale_ov)))
        ov_h = max(60, int(round(ov_src.shape[0] * scale_ov)))
        ov_s = cv2.resize(ov_src, (ov_w, ov_h), interpolation=cv2.INTER_AREA)
        ov_pad = np.zeros((th_p, ov_panel_w, 3), dtype=np.uint8)
        y_off = 28 + (th_p - 28 - ov_h) // 2
        x_off = (ov_panel_w - ov_w) // 2
        ov_pad[y_off : y_off + ov_h, x_off : x_off + ov_w] = ov_s

        row = np.hstack([orig_s, ren_s, ov_pad])
        row[:26, :] = (row[:26, :].astype(np.uint16) // 3).astype(np.uint8)
        pb = seg_scores[prim_sk]["pan_bounds_world"]
        pan_str = f"pan=[{pb['dx_min']}..{pb['dx_max']},{pb['dy_min']}..{pb['dy_max']}]"
        sids_lbl = ",".join(x[-4:] for x in sids)

        cv2.putText(row, f"sm{mid:02d} {slug[:16]}", (4, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            row,
            f"NCC={seg_scores[prim_sk]['bg_ncc_en']:.4f} SSIM={seg_scores[prim_sk]['bg_ssim_en']:.4f}",
            (tw_p + 4, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.34,
            (80, 255, 80) if min(min_ncc, min_ssim) >= 0.985 else (0, 185, 255),
            1,
            cv2.LINE_AA,
        )
        cv2.putText(
            row,
            f"sm{mid:02d} {rmeta['tiles_w']}x{rmeta['tiles_h']} ({rmeta['world_w']}x{rmeta['world_h']}) {pan_str} sc={sids_lbl}",
            (2 * tw_p + 4, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.34,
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
    print(f"  Saved proof sheet: {OUT_PROOF} ({proof_img.shape[1]}x{proof_img.shape[0]})", flush=True)

    # Load strict 30fps events index & per-scene files for map_build_summary.json
    ev_index = json.loads(EVENTS_INDEX_JSON.read_text(encoding="utf-8")) if EVENTS_INDEX_JSON.is_file() else {}
    ev_by_sid = {r["scene_id"]: r for r in (ev_index.get("scenes") or [])}

    scene_to_segkeys: dict[str, list[str]] = {}
    for sk in seg_results:
        scene_to_segkeys.setdefault(sk.split("_")[0], []).append(sk)

    scenes_summary: list[dict[str, Any]] = []
    for s in idx["scenes"]:
        sid = str(s["scene_id"])
        sks = sorted(scene_to_segkeys[sid])
        sub_ids_seq = [seg_results[sk]["submap_id"] for sk in sks]
        uniq_subs = []
        for m_id in sub_ids_seq:
            if m_id not in uniq_subs:
                uniq_subs.append(m_id)
        ev_row = ev_by_sid.get(sid, {})
        ev_file = EVENTS_DIR / f"{sid}.json"
        ev_detail = json.loads(ev_file.read_text(encoding="utf-8")) if ev_file.is_file() else {}
        scenes_summary.append({
            "scene_id": sid,
            "stage": int(s["stage"]),
            "mission_id": str(s["mission_id"]),
            "title_jp": s["title_jp"],
            "title_ko": s["title_ko"],
            "title_en": s["title_en"],
            "declared_map_ids": s["declared_map_ids"],
            "map_id": 298171,
            "map_cpk": "29817100.cpk",
            "scene_map_override_needed": False,
            "submap_index": uniq_subs[0] if len(uniq_subs) == 1 else uniq_subs,
            "submap_indices": uniq_subs,
            "bg_ncc_en_min": round(min(seg_results[sk]["bg_ncc_en"] for sk in sks), 4),
            "bg_ssim_en_min": round(min(seg_results[sk]["bg_ssim_en"] for sk in sks), 4),
            "bg_ncc_jp_min": round(min(seg_results[sk]["bg_ncc_jp"] for sk in sks), 4),
            "bg_ssim_jp_min": round(min(seg_results[sk]["bg_ssim_jp"] for sk in sks), 4),
            "bgm_ids_declared": [int(x) for x in (s.get("declared_bgm_ids") or [])],
            "bgm_ids_matched": ev_row.get("bgm_ids", []),
            "events_30fps_counts": ev_row.get("counts", {}),
            "strict_window": ev_detail.get("window", {"oow_violations": ev_row.get("oow_violations", 0), "strict_in_window_pass": True}),
            "segments": {sk: seg_results[sk] for sk in sks},
        })

    mst_check = _check_mst_overrides()
    med_ncc = round(float(np.median(all_nccs)), 4)
    med_ssim = round(float(np.median(all_ssims)), 4)
    min_ncc_all = round(min(all_nccs), 4)
    min_ssim_all = round(min(all_ssims), 4)
    avg_ncc_all = round(float(np.mean(all_nccs)), 4)
    avg_ssim_all = round(float(np.mean(all_ssims)), 4)

    summary_doc = {
        "schema_version": "1.0",
        "area_id": 817,
        "rerun_area_id": None,
        "area_title": idx["area_title"],
        "builder_script": "build/make_817_custom_map.py",
        "events_script": "build/extract_817_events_30fps.py",
        "custom_map_cpk": {
            "map_id": 298171,
            "cpk_name": "29817100.cpk",
            "cpk_path": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
            "proof_image": str(OUT_PROOF.relative_to(ROOT)).replace("\\", "/"),
            "size_bytes": OUT_CPK.stat().st_size,
            "template_cpk": tpl_path.name,
            "total_entries": total_entries,
            "sheet_prefix": "c817_mc_",
            "unique_c817_mc_png_count": verified_pngs,
            "sheets": [fn for _, fn in chips],
            "unique_nonblack_tiles": total_tiles,
            "toc_sorted": sorted_ok,
            "toc_itoc_bijection": bijection_ok,
            "map_bin_roundtrip_ok": True,
            "all_png_rgba_valid": True,
            "jp_chars_in_map_text": 0,
            "min_bg_ncc": min_ncc_all,
            "median_bg_ncc": med_ncc,
            "avg_bg_ncc": avg_ncc_all,
            "min_bg_ssim": min_ssim_all,
            "median_bg_ssim": med_ssim,
            "avg_bg_ssim": avg_ssim_all,
        },
        "mst_and_override_check": mst_check,
        "events_30fps_summary": {
            "events_dir": "build/out/story_reconstruct/817/events_30fps/",
            "merged_events_json": "build/out/story_reconstruct/817/events_30fps.json",
            "scene_count": ev_index.get("scene_count", len(scenes_summary)),
            "strict_in_window_pass": ev_index.get("strict_in_window_pass", True),
            "total_oow_violations": ev_index.get("total_oow_violations", 0),
        },
        "submaps": submaps_meta,
        "scenes": scenes_summary,
    }

    tmp_sum = OUT_SUMMARY.with_suffix(".json.tmp")
    tmp_sum.write_text(json.dumps(summary_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_sum, OUT_SUMMARY)
    print(
        f"DONE in {time.time() - t0:.1f}s | {len(submap_defs)} submaps | "
        f"med_ncc={med_ncc:.4f} (min={min_ncc_all:.4f}) | med_ssim={med_ssim:.4f} (min={min_ssim_all:.4f}) | "
        f"sheets={verified_pngs} | tiles={total_tiles}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
