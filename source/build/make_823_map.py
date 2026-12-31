#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29823100.cpk (11 submaps) for Area 823.

Area 823 (불꽃의 대장장이 / 炎の鍛冶職人 / Blacksmith of the Flame · Ignacio, 19 scenes):
  - Targeted scan across all 306 Season 1 & Season 2 surviving map CPKs
    (11*..17*, 5501*..5508*) confirmed 0 true 1:1 drop-in standard map matches
    (550230100.cpk sm1 shares the cliff silhouette with sm10 but bakes a giant
    green Esper magic circle and 3 stone pedestals onto the ground).
  - All 19 scenes (28 segments) use custom map 29823100.cpk (map_id=298231),
    declared across all 19 missions in F_MISSION_MST, clustered into 11 unified
    panoramic submaps:
      sm00 ignacio_forge_stage1     : 398230101 + 398230102 + 398230103 + 398230201
      sm01 visectrum_town_plaza     : 398230202 + 398230301
      sm02 visectrum_forge_terrace  : 398230302 (p0) + 398230303
      sm03 training_volcano         : 398230302 (p1)
      sm04 training_snowfield       : 398230302 (p2)
      sm05 training_waterfall       : 398230302 (p3)
      sm06 autumn_village_outskirts : 398230401 (p0..p3) + 398230402
      sm07 autumn_cliff_trail       : 398230501
      sm08 ruined_training_grounds  : 398230502
      sm09 colosseum_arena          : 398230601 + 398230602 + 398230701 + 398230702 + 398230703
      sm10 moonlit_snowy_cliff      : 398230801 + 398230802

Resolution & Pixel-Parity Note:
  - en_L7e2iFoQwm8.mp4 (1920x1080, active 818x1080) has verified non-square pixel
    aspect (tile_w=74.00px, tile_h=65.80px -> 640x952 square-tile world space),
    giving sharper than 1:1 native 58x58px tile artwork.
  - Where EN's 3:2 dialogue box covers world y >= 595, JP 480p (280x480 -> 640x1097)
    or EN 720p (420x720 -> 640x1097) seamlessly fills the lower ~105px strip
    after per-channel gain/bias matching on the overlap.

Outputs:
  - build/out/story_reconstruct/823/29823100.cpk (unique c823_ prefix)
  - build/out/story_reconstruct/823/custom_map_proof.png
  - build/out/story_reconstruct/823/map_plan.json

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_823_map.py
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

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "823"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
OUT_CPK = OUT_DIR / "29823100.cpk"
OUT_PROOF = OUT_DIR / "custom_map_proof.png"
OUT_PLAN = OUT_DIR / "map_plan.json"

WORLD_VIEW_W = 640
EN_WORLD_H = 952     # Verified 1:1 square-tile height for en_L7e2iFoQwm8.mp4 (818x1080 -> 640x952)
JP_WORLD_H = 1097    # Verified 1:1 square-tile height for jp_s2..s8 (280x480 -> 640x1097)
DLG_TOP_EN = 595     # EN dialogue border is at y=609 in 952h
DLG_TOP_JP = 696     # JP dialogue border is at y=706 in 1097h
TILE_PX = mbc.TILE_PX  # 58
BORDER_TILES = 4     # 232 world px black border on all 4 sides

_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")


# ---------------------------------------------------------------------------
# 1. Video decoding, pan tracking, and masked median stitching
# ---------------------------------------------------------------------------

def is_dlg_en(fr: np.ndarray) -> bool:
    box = fr[640:900, 40:-40]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    m = float(box.mean())
    return ((b > r + 10.0) and (b > 14.0)) or (m < 15.0)


def is_dlg_jp(fr: np.ndarray) -> bool:
    box = fr[740:1030, 40:-40]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    m = float(box.mean())
    return ((b > r + 10.0) and (b > 14.0)) or (m < 15.0)


def read_en_segments(
    video_path: Path,
    crop_x: tuple[int, int],
    range_specs: list[tuple[str, int, int, int, bool]],
    ref_requests: dict[str, int],
) -> tuple[dict[str, list[tuple[int, np.ndarray, bool]]], dict[str, np.ndarray]]:
    """Read all EN 1080p segments + reference frames in one sequential pass."""
    cap = cv2.VideoCapture(str(video_path))
    out: dict[str, list[tuple[int, np.ndarray, bool]]] = {k: [] for k, *_ in range_specs}
    refs: dict[str, np.ndarray] = {}

    ref_by_frame: dict[int, list[str]] = {}
    for rk, rfi in ref_requests.items():
        ref_by_frame.setdefault(int(rfi), []).append(rk)

    def norm_en(fr: np.ndarray) -> np.ndarray:
        cr = fr[:, crop_x[0] : crop_x[1]]
        return cv2.resize(cr, (WORLD_VIEW_W, EN_WORLD_H), interpolation=cv2.INTER_AREA)

    cur_f = 0
    for key, f0, f1, stride, dark_ok in sorted(range_specs, key=lambda x: x[1]):
        if f0 > cur_f + 350:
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
            need_ref = cur_f in ref_by_frame
            need_sample = (cur_f - f0) % stride == 0
            if need_ref or need_sample:
                ok, fr = cap.retrieve()
                if ok:
                    wfr = norm_en(fr)
                    if need_ref:
                        for rk in ref_by_frame[cur_f]:
                            refs[rk] = wfr.copy()
                    if need_sample:
                        pf = wfr[82:560, 20:-20]
                        m = float(pf.mean())
                        p95 = float(np.percentile(pf, 95))
                        rb = float(pf[:, :, 2].mean() - pf[:, :, 0].mean())
                        if dark_ok:
                            ok_luma = p95 >= 14.0 and m <= 190.0 and not (p95 >= 252.0 and m > 145.0)
                        else:
                            ok_luma = 16.0 <= m <= 190.0 and not (p95 >= 252.0 and m > 145.0)
                        if ok_luma:
                            raw.append((cur_f, wfr, not is_dlg_en(wfr), m, rb))
            cur_f += 1
        if raw:
            med_m = float(np.median([x[3] for x in raw]))
            med_rb = float(np.median([x[4] for x in raw]))
            if dark_ok:
                kept = [(fn, c, nd) for fn, c, nd, m, rb in raw if abs(rb - med_rb) <= 38.0 and m <= max(135.0, 1.85 * med_m)]
                out[key] = kept if len(kept) >= max(4, len(raw) // 3) else [(fn, c, nd) for fn, c, nd, _, _ in raw]
            else:
                tight_rb = [(fn, c, nd) for fn, c, nd, m, rb in raw if 0.85 * med_m <= m <= 1.12 * med_m and abs(rb - med_rb) <= 22.0]
                tight = [(fn, c, nd) for fn, c, nd, m, _ in raw if 0.85 * med_m <= m <= 1.18 * med_m]
                if len(tight_rb) >= max(4, int(len(raw) * 0.45)):
                    out[key] = tight_rb
                elif len(tight) >= max(4, int(len(raw) * 0.45)):
                    out[key] = tight
                else:
                    wide = [(fn, c, nd) for fn, c, nd, m, _ in raw if 0.65 * med_m <= m <= 1.40 * med_m]
                    out[key] = wide if len(wide) >= max(3, len(raw) // 3) else [(fn, c, nd) for fn, c, nd, _, _ in raw]

    for rk, rfi in sorted(ref_requests.items(), key=lambda kv: kv[1]):
        if rk not in refs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(rfi))
            ok, fr = cap.read()
            assert ok, f"Failed to read EN ref frame {rk} @ {rfi}"
            refs[rk] = norm_en(fr)
    cap.release()
    return out, refs


def read_jp_ranges(
    video_path: Path,
    crop_x: tuple[int, int],
    range_specs: list[tuple[str, int, int, int, bool]],
    ref_requests: dict[str, int],
) -> tuple[dict[str, list[tuple[int, np.ndarray, bool]]], dict[str, np.ndarray]]:
    """Read JP 480p segments + reference frames in one pass, upscaled to 640x1097."""
    cap = cv2.VideoCapture(str(video_path))
    out: dict[str, list[tuple[int, np.ndarray, bool]]] = {k: [] for k, *_ in range_specs}
    refs: dict[str, np.ndarray] = {}

    ref_by_frame: dict[int, list[str]] = {}
    for rk, rfi in ref_requests.items():
        ref_by_frame.setdefault(int(rfi), []).append(rk)

    def norm_jp(fr: np.ndarray) -> np.ndarray:
        cr = fr[:, crop_x[0] : crop_x[1]]
        return cv2.resize(cr, (WORLD_VIEW_W, JP_WORLD_H), interpolation=cv2.INTER_LANCZOS4)

    cur_f = 0
    for key, f0, f1, stride, dark_ok in sorted(range_specs, key=lambda x: x[1]):
        if f0 > cur_f + 350:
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
            need_ref = cur_f in ref_by_frame
            need_sample = (cur_f - f0) % stride == 0
            if need_ref or need_sample:
                ok, fr = cap.retrieve()
                if ok:
                    wfr = norm_jp(fr)
                    if need_ref:
                        for rk in ref_by_frame[cur_f]:
                            refs[rk] = wfr.copy()
                    if need_sample:
                        pf = wfr[70:660, 20:-20]
                        m = float(pf.mean())
                        p95 = float(np.percentile(pf, 95))
                        rb = float(pf[:, :, 2].mean() - pf[:, :, 0].mean())
                        if dark_ok:
                            ok_luma = p95 >= 14.0 and m <= 190.0 and not (p95 >= 252.0 and m > 145.0)
                        else:
                            ok_luma = 16.0 <= m <= 190.0 and not (p95 >= 252.0 and m > 145.0)
                        if ok_luma:
                            raw.append((cur_f, wfr, not is_dlg_jp(wfr), m, rb))
            cur_f += 1
        if raw:
            med_m = float(np.median([x[3] for x in raw]))
            med_rb = float(np.median([x[4] for x in raw]))
            if dark_ok:
                kept = [(fn, c, nd) for fn, c, nd, m, rb in raw if abs(rb - med_rb) <= 38.0 and m <= max(135.0, 1.85 * med_m)]
                out[key] = kept if len(kept) >= max(4, len(raw) // 3) else [(fn, c, nd) for fn, c, nd, _, _ in raw]
            else:
                tight_rb = [(fn, c, nd) for fn, c, nd, m, rb in raw if 0.85 * med_m <= m <= 1.12 * med_m and abs(rb - med_rb) <= 20.0]
                tight = [(fn, c, nd) for fn, c, nd, m, _ in raw if 0.85 * med_m <= m <= 1.15 * med_m]
                if len(tight_rb) >= max(4, int(len(raw) * 0.45)):
                    out[key] = tight_rb
                elif len(tight) >= max(4, int(len(raw) * 0.45)):
                    out[key] = tight
                else:
                    out[key] = [(fn, c, nd) for fn, c, nd, _, _ in raw]

    for rk, rfi in sorted(ref_requests.items(), key=lambda kv: kv[1]):
        if rk not in refs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(rfi))
            ok, fr = cap.read()
            assert ok, f"Failed to read JP ref frame {rk} @ {rfi} in {video_path.name}"
            refs[rk] = norm_jp(fr)
    cap.release()
    return out, refs


def track_camera_shifts(
    frs: list[tuple[int, np.ndarray, bool]],
    search_pad: int = 200,
    lock_x: bool = False,
    lock_y: bool = False,
    tpl_box: tuple[int, int, int, int] = (90, 500, 200, 440),
) -> list[tuple[int, int] | None]:
    if not frs:
        return []
    y0, y1, x0, x1 = tpl_box
    ref0 = frs[0][1]
    ref = ref0
    rx, ry = 0, 0
    shifts: list[tuple[int, int] | None] = [(0, 0)]
    for _, fr, _ in frs[1:]:
        tpl = ref[y0:y1, x0:x1]
        sx0 = x0 if lock_x else max(0, x0 - search_pad)
        sx1 = x1 if lock_x else min(WORLD_VIEW_W, x1 + search_pad)
        sy0 = y0 if lock_y else max(0, y0 - search_pad)
        sy1 = y1 if lock_y else min(585, y1 + search_pad)
        res = cv2.matchTemplate(fr[sy0:sy1, sx0:sx1], tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv > 0.50:
            dx = 0 if lock_x else (x0 - (sx0 + loc[0]))
            dy = 0 if lock_y else (y0 - (sy0 + loc[1]))
            cx, cy = rx + dx, ry + dy
            shifts.append((cx, cy))
            if abs(dx) > 10 or abs(dy) > 10:
                ref = fr
                rx, ry = cx, cy
        else:
            # Handle camera snap back to anchor (e.g. 398230202 t=453s); else skip unanchored transition frame
            res0 = cv2.matchTemplate(fr[sy0:sy1, sx0:sx1], ref0[y0:y1, x0:x1], cv2.TM_CCOEFF_NORMED)
            _, mv0, _, loc0 = cv2.minMaxLoc(res0)
            if mv0 > 0.62:
                dx0 = 0 if lock_x else (x0 - (sx0 + loc0[0]))
                dy0 = 0 if lock_y else (y0 - (sy0 + loc0[1]))
                shifts.append((dx0, dy0))
                ref = fr
                rx, ry = dx0, dy0
            else:
                shifts.append(None)
    return shifts


def make_vm_en(
    nodlg: bool,
    top_trim: int = 4,
    left_trim: int = 4,
    right_trim: int = 4,
    bottom_trim: int = 4,
) -> np.ndarray:
    vm = np.zeros((EN_WORLD_H, WORLD_VIEW_W), dtype=bool)
    y1 = (EN_WORLD_H - bottom_trim) if nodlg else DLG_TOP_EN
    vm[top_trim:y1, left_trim : WORLD_VIEW_W - right_trim] = True
    vm[0:82, 0:158] = False              # EN SKIP button
    vm[0:82, WORLD_VIEW_W - 92 :] = False  # EN Pause || button
    return vm


def make_vm_jp(nodlg: bool, top_trim: int = 46) -> np.ndarray:
    vm = np.zeros((JP_WORLD_H, WORLD_VIEW_W), dtype=bool)
    y1 = (JP_WORLD_H - 6) if nodlg else DLG_TOP_JP
    vm[top_trim:y1, 6 : WORLD_VIEW_W - 6] = True
    vm[0:92, WORLD_VIEW_W - 96 :] = False  # JP Pause || button
    return vm


def build_pan_placed(
    frs: list[tuple[int, np.ndarray, bool]],
    shifts: list[tuple[int, int] | None],
    ox_base: int = 0,
    oy_base: int = 0,
    max_frames: int = 30,
    top_trim_override: int | None = None,
    is_jp: bool = False,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    valid_pairs = [(i, sh) for i, sh in enumerate(shifts) if sh is not None]
    if not valid_pairs:
        return []
    bucket_idxs: dict[tuple[int, int, bool], int] = {}
    for i, (cx, cy) in valid_pairs:
        nd = frs[i][2]
        bk = (cx // 16, cy // 16, nd)
        if bk not in bucket_idxs:
            bucket_idxs[bk] = i
    chosen = set(bucket_idxs.values())
    if len(valid_pairs) > max_frames:
        for k_idx in np.linspace(0, len(valid_pairs) - 1, max_frames, dtype=int):
            chosen.add(valid_pairs[int(k_idx)][0])
    else:
        chosen.update(i for i, _ in valid_pairs)

    min_x = min(sh[0] for _, sh in valid_pairs)
    min_y = min(sh[1] for _, sh in valid_pairs)
    max_x = max(sh[0] for _, sh in valid_pairs)
    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    for i in sorted(chosen):
        sh = shifts[i]
        if sh is None:
            continue
        _, fr, nd = frs[i]
        cx, cy = sh
        if is_jp:
            vm = make_vm_jp(nd, top_trim=top_trim_override if top_trim_override is not None else 46)
        else:
            tt = top_trim_override if top_trim_override is not None else (4 if cy == min_y else 6)
            vm = make_vm_en(
                nd,
                top_trim=tt,
                left_trim=4 if cx == min_x else 6,
                right_trim=4 if cx == max_x else 6,
            )
        placed.append((fr, vm, ox_base + (cx - min_x), oy_base + (cy - min_y)))
    return placed


def stitch_frames_median(
    placed_frames: list[tuple[np.ndarray, np.ndarray, int, int]],
) -> tuple[np.ndarray, np.ndarray, tuple[int, int]]:
    """Per-pixel masked median (exact uint8 sort) -> returns (canvas_bgr, valid_mask, (min_x, min_y))."""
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
    cnt_map = valid.sum(axis=0)
    cov = cnt_map > 0
    ys, xs = np.where(cov)
    if len(ys) > 0:
        pix = stack[:, ys, xs, :]  # (n, K, 3) uint8, invalid=255
        pix.sort(axis=0)
        c = cnt_map[ys, xs]
        k_idx = np.arange(len(c))
        hi = pix[c // 2, k_idx, :]
        lo = pix[np.maximum(0, (c - 1) // 2), k_idx, :]
        canvas[ys, xs, :] = ((lo.astype(np.uint16) + hi.astype(np.uint16) + 1) >> 1).astype(np.uint8)

    return canvas, cov, (min_x, min_y)


def match_canvas_offset(
    base: np.ndarray,
    add: np.ndarray,
    box: tuple[int, int, int, int] | None = None,
    pad: int = 500,
) -> tuple[float, int, int]:
    ah, aw = add.shape[:2]
    if box is None:
        x0, y0, x1, y1 = 70, 90, aw - 70, min(530, ah - 20)
    else:
        x0, y0, x1, y1 = box
    tpl = add[y0:y1, x0:x1]
    bp = cv2.copyMakeBorder(base, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    res = cv2.matchTemplate(bp, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    return float(mv), int(loc[0] - pad - x0), int(loc[1] - pad - y0)


def fill_missing_from_jp(
    en_bgr: np.ndarray,
    en_cov: np.ndarray,
    jp_bgr: np.ndarray,
    jp_cov: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Align jp_bgr onto en_bgr and fill ONLY pixels where en_cov is False."""
    jys, jxs = np.where(jp_cov)
    if len(jys) == 0:
        return en_bgr, en_cov
    jy_a, jy_b = int(jys.min()), int(jys.max()) + 1
    jx_a, jx_b = int(jxs.min()), int(jxs.max()) + 1
    jp_bgr = jp_bgr[jy_a:jy_b, jx_a:jx_b]
    jp_cov = jp_cov[jy_a:jy_b, jx_a:jx_b]

    # Match upper playfield of jp_bgr against en_bgr
    y0 = min(60, jp_bgr.shape[0] // 5)
    y1 = min(460, jp_bgr.shape[0] - 40)
    x0, x1 = 40, jp_bgr.shape[1] - 40
    if y1 <= y0 + 20 or x1 <= x0 + 20:
        return en_bgr, en_cov
    tpl = jp_bgr[y0:y1, x0:x1]
    bp = cv2.copyMakeBorder(en_bgr, 300, 300, 200, 200, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    res = cv2.matchTemplate(bp, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    ox = int(loc[0] - 200 - x0)
    oy = int(loc[1] - 300 - y0)
    if mv < 0.45:
        return en_bgr, en_cov

    # Compute expanded bounds covering both en_bgr and jp_bgr
    min_x = min(0, ox)
    min_y = min(0, oy)
    max_x = max(en_bgr.shape[1], ox + jp_bgr.shape[1])
    max_y = max(en_bgr.shape[0], oy + jp_bgr.shape[0])
    cw, ch = max_x - min_x, max_y - min_y

    out = np.zeros((ch, cw, 3), dtype=np.uint8)
    out_cov = np.zeros((ch, cw), dtype=bool)
    ex0, ey0 = -min_x, -min_y
    out[ey0 : ey0 + en_bgr.shape[0], ex0 : ex0 + en_bgr.shape[1]] = en_bgr
    out_cov[ey0 : ey0 + en_bgr.shape[0], ex0 : ex0 + en_bgr.shape[1]] = en_cov

    jx0, jy0 = ox - min_x, oy - min_y
    jh, jw = jp_bgr.shape[:2]

    # Color-match JP onto EN over shared pixels
    en_region = out[jy0 : jy0 + jh, jx0 : jx0 + jw]
    shared = out_cov[jy0 : jy0 + jh, jx0 : jx0 + jw] & jp_cov
    jp_adj = jp_bgr.astype(np.float32)
    if shared.sum() > 2000:
        for ch_i in range(3):
            a_vals = en_region[:, :, ch_i][shared].astype(np.float32)
            b_vals = jp_adj[:, :, ch_i][shared]
            std_b = float(b_vals.std())
            if std_b > 2.0:
                gain = float(np.clip(a_vals.std() / std_b, 0.75, 1.35))
                bias = float(a_vals.mean() - gain * b_vals.mean())
                jp_adj[:, :, ch_i] = np.clip(jp_adj[:, :, ch_i] * gain + bias, 0, 255)

    fill_mask = jp_cov & (~out_cov[jy0 : jy0 + jh, jx0 : jx0 + jw])
    if fill_mask.any():
        dst = out[jy0 : jy0 + jh, jx0 : jx0 + jw]
        dst[fill_mask] = np.clip(np.round(jp_adj[fill_mask]), 0, 255).astype(np.uint8)
        out[jy0 : jy0 + jh, jx0 : jx0 + jw] = dst
        out_cov[jy0 : jy0 + jh, jx0 : jx0 + jw] |= fill_mask
    return out, out_cov


def crop_to_cov(img: np.ndarray, cov: np.ndarray) -> np.ndarray:
    ys, xs = np.where(cov)
    if len(ys) == 0:
        return img
    return img[int(ys.min()) : int(ys.max()) + 1, int(xs.min()) : int(xs.max()) + 1].copy()


# ---------------------------------------------------------------------------
# 2. World-scale actor/ghost cleanup helpers
# ---------------------------------------------------------------------------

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
    feather: int = 4,
) -> None:
    x0, y0, x1, y1 = dst_xyxy
    sx0, sy0 = src_xy
    _clone_rect(img, (x0, y0, x1, y1), sx0 - x0, sy0 - y0, feather=feather)


def clean_submap_world(submap_id: int, img: np.ndarray) -> np.ndarray:
    """Remove static/residual actors and corner UI cutouts in 1:1 world pixel space."""
    out = img.copy()
    if submap_id == 0:
        # sm00: ignacio_forge_stage1 (1122x751 -> crop pure bottom black void below doorway y=930)
        _copy_patch(out, (452, 280, 535, 420), (190, 280), feather=4)
        _copy_patch(out, (434, 280, 454, 308), (434, 245), feather=3)
        _copy_patch(out, (340, 670, 400, 715), (240, 670), feather=4)
        if out.shape[0] > 936:
            out = out[:936, :, :].copy()
    elif submap_id == 1:
        # sm01: visectrum_town_plaza (655x1519)
        _copy_patch(out, (1424, 0, 1519, 86), (1120, 0), feather=4)
        _copy_patch(out, (545, 0, 640, 68), (410, 0), feather=4)
        _copy_patch(out, (640, 0, 760, 68), (1120, 0), feather=4)
        _copy_patch(out, (760, 0, 818, 84), (760, 84), feather=4)
        _copy_patch(out, (818, 0, 880, 84), (818, 84), feather=4)
        # Wayhem (top-left alley) + PNK-2 + 2 guards + Ignacio ghost on road
        _copy_patch(out, (280, 138, 318, 225), (345, 138), feather=3)
        _copy_patch(out, (318, 138, 356, 225), (350, 138), feather=3)
        _copy_patch(out, (335, 195, 410, 275), (415, 195), feather=4)
        _copy_patch(out, (225, 280, 278, 355), (280, 280), feather=4)
        _copy_patch(out, (345, 285, 392, 355), (285, 285), feather=4)
        _copy_patch(out, (265, 350, 365, 495), (140, 350), feather=5)
        # Center crossroad ghost
        _copy_patch(out, (915, 365, 995, 475), (915, 250), feather=5)
        # Awning vendor & soldier
        _copy_patch(out, (620, 215, 670, 314), (545, 215), feather=4)
        _copy_patch(out, (756, 268, 814, 336), (815, 268), feather=4)
        _copy_patch(out, (756, 336, 814, 372), (680, 336), feather=4)
        # Right-side stall heroes & NPCs
        _copy_patch(out, (1150, 180, 1205, 280), (1380, 180), feather=4)
        _copy_patch(out, (1280, 118, 1340, 225), (1182, 118), feather=4)
        _copy_patch(out, (1248, 215, 1312, 315), (1192, 215), feather=4)
        _copy_patch(out, (1338, 240, 1400, 338), (1200, 240), feather=4)
        # Bottom street NPCs
        _copy_patch(out, (345, 560, 455, 655), (235, 560), feather=4)
        _copy_patch(out, (645, 475, 705, 575), (535, 475), feather=4)
        _copy_patch(out, (790, 495, 850, 605), (710, 495), feather=4)
        _copy_patch(out, (645, 590, 695, 630), (540, 590), feather=3)
        _copy_patch(out, (1145, 500, 1205, 605), (1055, 500), feather=4)
        _copy_patch(out, (1285, 540, 1345, 622), (1210, 540), feather=4)
    elif submap_id == 2:
        # sm02: visectrum_forge_terrace (1045x632)
        _copy_patch(out, (540, 0, 632, 48), (15, 0), feather=4)
        _copy_patch(out, (250, 210, 330, 355), (368, 210), feather=4)
        _copy_patch(out, (330, 210, 366, 355), (382, 210), feather=4)
        # Lower archway Ignacio
        _copy_patch(out, (252, 668, 366, 785), (252, 785), feather=5)
        _copy_patch(out, (265, 644, 345, 670), (265, 625), feather=3)
        _copy_patch(out, (540, 1000, 632, 1045), (540, 955), feather=4)
    elif submap_id == 3:
        # sm03: training_volcano (653x634)
        _copy_patch(out, (540, 0, 634, 48), (440, 0), feather=4)
        _copy_patch(out, (0, 0, 14, 100), (16, 0), feather=3)
    elif submap_id == 4:
        # sm04: training_snowfield (654x632)
        _copy_patch(out, (540, 0, 632, 48), (445, 0), feather=4)
        _copy_patch(out, (0, 0, 12, 70), (14, 0), feather=3)
    elif submap_id == 5:
        # sm05: training_waterfall (653x633)
        _copy_patch(out, (540, 0, 633, 48), (440, 0), feather=4)
    elif submap_id == 6:
        # sm06: autumn_village_outskirts (1553x632)
        _copy_patch(out, (0, 0, 152, 70), (0, 72), feather=4)
        _copy_patch(out, (540, 0, 632, 68), (540, 70), feather=4)
        _copy_patch(out, (220, 135, 282, 238), (285, 135), feather=4)
        _copy_patch(out, (368, 155, 422, 255), (422, 155), feather=4)
        _copy_patch(out, (175, 335, 265, 385), (175, 270), feather=4)
        _copy_patch(out, (285, 280, 340, 395), (420, 280), feather=4)
        _copy_patch(out, (365, 380, 470, 445), (205, 445), feather=4)
        _copy_patch(out, (280, 475, 335, 565), (205, 475), feather=4)
    elif submap_id == 7:
        # sm07: autumn_cliff_trail (1045x719)
        _copy_patch(out, (628, 0, 719, 55), (628, 56), feather=4)
        _copy_patch(out, (385, 10, 465, 85), (140, 10), feather=4)
        _copy_patch(out, (280, 175, 340, 265), (140, 175), feather=4)
        _copy_patch(out, (385, 110, 475, 270), (140, 110), feather=4)
    elif submap_id == 8:
        # sm08: ruined_training_grounds (1045x632)
        _copy_patch(out, (540, 0, 632, 50), (445, 0), feather=4)
        _copy_patch(out, (275, 50, 335, 160), (175, 50), feather=4)
        _copy_patch(out, (250, 260, 355, 415), (115, 260), feather=4)
    elif submap_id == 9:
        # sm09: colosseum_arena (825x1178)
        _copy_patch(out, (65, 0, 185, 45), (200, 45), feather=4)
        _copy_patch(out, (435, 95, 575, 165), (260, 95), feather=4)
    elif submap_id == 10:
        # sm10: moonlit_snowy_cliff (1811x632)
        _copy_patch(out, (0, 0, 156, 84), (158, 0), feather=4)
        _copy_patch(out, (542, 0, 632, 84), (450, 0), feather=4)
        _copy_patch(out, (275, 790, 345, 900), (200, 790), feather=4)
        _copy_patch(out, (250, 940, 375, 1090), (250, 1105), feather=5)
        _copy_patch(out, (460, 1695, 545, 1790), (365, 1695), feather=4)
    elif submap_id == 11:
        # sm11: colosseum_lobby (690x632)
        _copy_patch(out, (0, 0, 152, 68), (340, 0), feather=4)
        _copy_patch(out, (540, 0, 632, 86), (200, 0), feather=4)
        _copy_patch(out, (340, 220, 395, 320), (275, 220), feather=4)
        _copy_patch(out, (405, 275, 455, 385), (110, 265), feather=4)
    return out


# ---------------------------------------------------------------------------
# 3. Verification helper (bg_ncc against clean reference frame)
# ---------------------------------------------------------------------------

def eval_bg_ncc(
    ren_v: np.ndarray,
    ref_fr: np.ndarray,
    is_en: bool = True,
) -> dict[str, Any]:
    if is_en:
        y0_t, y1_t = 82, 585
    else:
        y0_t, y1_t = 48, 690
    tpl = ref_fr[y0_t:y1_t, 10:-10]
    pad = 120
    rp = cv2.copyMakeBorder(ren_v, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    res = cv2.matchTemplate(rp, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    rx0 = (loc[0] - pad) - 10
    ry0 = (loc[1] - pad) - y0_t
    rw, rh = ren_v.shape[1], ren_v.shape[0]
    fh, fw = ref_fr.shape[:2]
    crop = np.zeros_like(ref_fr)
    sx0, sy0 = max(0, rx0), max(0, ry0)
    dx0, dy0 = max(0, -rx0), max(0, -ry0)
    cw_u = min(rw - sx0, fw - dx0)
    ch_u = min(rh - sy0, fh - dy0)
    if cw_u > 0 and ch_u > 0:
        crop[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

    a_band = ref_fr[y0_t:y1_t, 10:-10].astype(np.float32)
    b_band = crop[y0_t:y1_t, 10:-10].astype(np.float32)
    diff = np.abs(a_band - b_band).mean(axis=2)
    thr = float(np.percentile(diff, 78.0))
    bg_mask = diff <= thr
    va = a_band[bg_mask]
    vb = b_band[bg_mask]
    va_c = va - va.mean()
    vb_c = vb - vb.mean()
    ncc_bg = float((va_c * vb_c).sum() / (np.linalg.norm(va_c) * np.linalg.norm(vb_c) + 1e-9))
    return {
        "full_ncc": round(float(mv), 4),
        "bg_ncc": round(ncc_bg, 4),
        "cam_world": [round(float(rx0), 1), round(float(ry0), 1)],
        "crop_ren": crop,
    }


# ---------------------------------------------------------------------------
# 4. Main reconstruction, CPK compilation, verification & manifest export
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump-raw", type=Path, default=None, help="Optional dir to dump raw stitched PNGs for cleanup tuning")
    args = ap.parse_args()

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    sc_by_id = {s["scene_id"]: s for s in idx["scenes"]}

    en_meta = idx["videos"]["en_L7e2iFoQwm8.mp4"]
    en_path = ROOT / en_meta["file"]
    en_cx = (int(en_meta["portrait_crop_x"][0]), int(en_meta["portrait_crop_x"][1]))
    en_fps = float(en_meta["fps"])

    print("[1/5] Single-pass decoding EN 1080p segments + JP 480p bottom-fill & refs...")

    pan_scenes = {
        "398230101", "398230102", "398230201", "398230202",
        "398230401", "398230402", "398230501", "398230601",
        "398230602", "398230702", "398230703", "398230801", "398230802",
    }

    # Fallback EN internal cuts when stages_video_index.json lacks manual cut annotations.
    en_fallback_cuts: dict[str, list[dict[str, float]]] = {
        "398230302": [
            {"start_sec": 665.20, "end_sec": 668.20},
            {"start_sec": 674.70, "end_sec": 675.90},
            {"start_sec": 682.70, "end_sec": 684.50},
        ],
        "398230401": [
            {"start_sec": 803.40, "end_sec": 804.20},
            {"start_sec": 850.25, "end_sec": 851.25},
            {"start_sec": 890.49, "end_sec": 892.29},
        ],
        "398230601": [
            {"start_sec": 1283.38, "end_sec": 1287.59},
        ],
        "398230703": [
            {"start_sec": 1584.55, "end_sec": 1585.15},
            {"start_sec": 1606.97, "end_sec": 1607.97},
        ],
    }

    # Build EN segment specs (splitting around internal_cuts; skipping 398230101 intro title card <9.2s)
    en_specs: list[tuple[str, int, int, int, bool]] = []
    en_refs_req: dict[str, int] = {}
    for s in idx["scenes"]:
        sid = s["scene_id"]
        er = s.get("en_reference") or s
        a0, b0 = float(er["start_sec"]), float(er["end_sec"])
        cuts = er.get("internal_cuts") or en_fallback_cuts.get(sid, [])
        bounds: list[tuple[float, float]] = []
        cur = a0
        for c in cuts:
            bounds.append((cur, float(c["start_sec"])))
            cur = float(c["end_sec"])
        bounds.append((cur, b0))
        for i, (sa, sb) in enumerate(bounds):
            key = sid if len(bounds) == 1 else f"{sid}_p{i}"
            if sid == "398230101":
                sa = max(sa, 9.2)
            f0 = int(round(sa * en_fps))
            f1 = int(round(sb * en_fps))
            stride = min(10, max(2, (f1 - f0) // 110)) if sid in pan_scenes else max(2, (f1 - f0) // 85)
            dark_ok = sid in ("398230202", "398230302", "398230303", "398230801", "398230802")
            en_specs.append((key, f0, f1, stride, dark_ok))
            # Pick ref frame avoiding white flashes (302_p2 35% flash; 802 flash at ~1740s)
            rf = int(round((sa + 0.35 * (sb - sa)) * en_fps))
            if key == "398230302_p2":
                rf = int(round((sa + 0.65 * (sb - sa)) * en_fps))
            elif sid == "398230802":
                rf = int(round((sa + 0.25 * (sb - sa)) * en_fps))
            en_refs_req[key] = rf

    F_en, REFS_en = read_en_segments(en_path, en_cx, en_specs, en_refs_req)

    # Decode JP 480p videos (for bottom-fill y=595..700 & JP bg_ncc verification!)
    F_jp: dict[str, list[tuple[int, np.ndarray, bool]]] = {}
    REFS_jp: dict[str, np.ndarray] = {}
    by_jp_vid: dict[str, list[dict[str, Any]]] = {}
    for s in idx["scenes"]:
        if s["stage"] == 1:
            continue
        by_jp_vid.setdefault(s["video_file"], []).append(s)
    for vrel, group in sorted(by_jp_vid.items()):
        vp = ROOT / vrel
        vmeta = idx["videos"][vp.name]
        jcx = (int(vmeta["portrait_crop_x"][0]), int(vmeta["portrait_crop_x"][1]))
        jfps = float(vmeta["fps"])
        jspecs: list[tuple[str, int, int, int, bool]] = []
        jrefs: dict[str, int] = {}
        for s in group:
            sid = s["scene_id"]
            segs = s.get("segments") or [{"i": 0, "start_frame": s["start_frame"], "end_frame": s["end_frame"]}]
            for seg in segs:
                key = sid if len(segs) == 1 else f"{sid}_p{seg['i']}"
                f0, f1 = int(seg["start_frame"]), int(seg["end_frame"])
                stride = min(14, max(2, (f1 - f0) // 45)) if sid in pan_scenes else max(2, (f1 - f0) // 40)
                dark_ok = sid in ("398230202", "398230302", "398230303", "398230801", "398230802")
                jspecs.append((key, f0, f1, stride, dark_ok))
                rf = int(f0 + 0.35 * (f1 - f0))
                if sid == "398230802":
                    rf = int(f0 + 0.25 * (f1 - f0))
                jrefs[key] = rf
        fj, rj = read_jp_ranges(vp, jcx, jspecs, jrefs)
        F_jp.update(fj)
        REFS_jp.update(rj)

    # Also read EN 720p clean ref + bottom fill for Stage 1 (en_hoGuJY9k3Xg.mp4)
    en7_meta = idx["videos"]["en_hoGuJY9k3Xg.mp4"]
    en7_cx = (int(en7_meta["portrait_crop_x"][0]), int(en7_meta["portrait_crop_x"][1]))
    f_s1_720, _ = read_jp_ranges(
        ROOT / en7_meta["file"],
        en7_cx,
        [("101", 120, 3400, 90, False), ("103", 4600, 8000, 90, False)],
        {},
    )
    print(f"  Decoded all EN + JP videos in {time.time() - t0:.1f}s")

    print("[2/5] Stitching 11 unified panoramic submaps (EN 1080p crisp + JP 480p bottom-fill)...")

    def _jp_frames(key: str) -> list[tuple[int, np.ndarray, bool]]:
        if key in F_jp:
            return F_jp[key]
        parts = [k for k in F_jp if k.startswith(f"{key}_p") and F_jp[k]]
        if not parts:
            raise KeyError(key)
        # Pick the longest contiguous JP segment to avoid tracking across internal cuts.
        best_key = max(parts, key=lambda k: len(F_jp[k]))
        return F_jp[best_key]

    def seg_placed(key: str, lock_x: bool = False, lock_y: bool = False, pad: int = 180, max_frames: int = 30, is_jp: bool = False):
        frs = _jp_frames(key) if is_jp else F_en[key]
        sh = track_camera_shifts(frs, search_pad=pad, lock_x=lock_x, lock_y=lock_y)
        return build_pan_placed(frs, sh, max_frames=max_frames, is_jp=is_jp)

    def align_and_merge_en(en_segs: list[tuple[Any, ...]], jp_segs: list[tuple[str, bool, bool, int]] | None = None):
        # Stitch first segment as anchor, then align subsequent segments onto it!
        s0 = en_segs[0]
        base_placed = seg_placed(s0[0], lock_x=s0[1], lock_y=s0[2], pad=s0[3])
        base_bgr, _, _ = stitch_frames_median(base_placed)
        all_placed = list(base_placed)
        for seg_spec in en_segs[1:]:
            key, lx, ly, pad = seg_spec[0], seg_spec[1], seg_spec[2], seg_spec[3]
            mbox = seg_spec[4] if len(seg_spec) > 4 else None
            pl = seg_placed(key, lock_x=lx, lock_y=ly, pad=pad)
            cb, _, _ = stitch_frames_median(pl)
            mv, ox, oy = match_canvas_offset(base_bgr, cb, box=mbox)
            if mv >= 0.45:
                for fr, vm, px, py in pl:
                    all_placed.append((fr, vm, px + ox, py + oy))
            else:
                print(f"  [WARN] low align {key} -> anchor: ncc={mv:.3f}, trying against merged")
                merged_bgr, _, (mx, my) = stitch_frames_median(all_placed)
                mv2, ox2, oy2 = match_canvas_offset(merged_bgr, cb, box=mbox)
                for fr, vm, px, py in pl:
                    all_placed.append((fr, vm, px + ox2 + mx, py + oy2 + my))
        en_bgr, en_cov, _ = stitch_frames_median(all_placed)
        out = en_bgr
        out_cov = en_cov
        if jp_segs:
            for jkey, lx, ly, pad in jp_segs:
                jpl = seg_placed(jkey, lock_x=lx, lock_y=ly, pad=pad, is_jp=True)
                jb, jc, _ = stitch_frames_median(jpl)
                out, out_cov = fill_missing_from_jp(out, out_cov, jb, jc)
        return crop_to_cov(out, out_cov)

    # sm00: ignacio_forge_stage1 (101 + 102 + 103 + 201)
    # 201 is lower room anchor (anvil -> counter -> doorway -> black floor margin).
    # 102 is upper workshop room (top bench, glowing furnace, anvil, bottom counter+sacks -> ox=-61, oy=-355 onto 201).
    p201 = seg_placed("398230201", lock_x=True)
    c201, cov201, _ = stitch_frames_median(p201)
    c201 = crop_to_cov(c201, cov201)
    p101 = seg_placed("398230101", lock_x=True)
    c101, cov101, _ = stitch_frames_median(p101)
    c101 = crop_to_cov(c101, cov101)
    p103 = seg_placed("398230103", lock_x=True, lock_y=True)
    c103, cov103, _ = stitch_frames_median(p103)
    c103 = crop_to_cov(c103, cov103)
    p102 = seg_placed("398230102", lock_y=True)
    c102, cov102, _ = stitch_frames_median(p102)
    c102 = crop_to_cov(c102, cov102)
    mv103, ox103, oy103 = match_canvas_offset(c201, c103, box=(400, 120, 620, 480))
    mv101, ox101, oy101 = match_canvas_offset(c201, c101, box=(400, 120, 620, 480))
    mv102, ox102, oy102 = match_canvas_offset(c201, c102, box=(400, 480, 620, 585))
    print(f"  sm00 aligns: 103->201 ncc={mv103:.3f} ({ox103},{oy103}) | 101->201 ncc={mv101:.3f} ({ox101},{oy101}) | 102->201 ncc={mv102:.3f} ({ox102},{oy102})")
    p_sm00 = list(p201)
    for pl, (ox, oy) in [(p103, (ox103, oy103)), (p101, (ox101, oy101)), (p102, (ox102, oy102))]:
        for fr, vm, px, py in pl:
            p_sm00.append((fr, vm, px + ox, py + oy))
    sm00_en, sm00_cov, _ = stitch_frames_median(p_sm00)
    sm00 = crop_to_cov(sm00_en, sm00_cov)

    # sm01: visectrum_town_plaza (202 + 301)
    sm01 = align_and_merge_en(
        [("398230202", False, True, 160), ("398230301", True, True, 60)],
        [("398230202", False, True, 160), ("398230301", True, True, 60)],
    )

    # sm02: visectrum_forge_terrace (302_p0 + 303)
    sm02 = align_and_merge_en(
        [("398230303", True, True, 60), ("398230302_p0", True, True, 60)],
        [("398230303", True, True, 60), ("398230302_p0", True, True, 60)],
    )

    # sm03: training_volcano (302_p1)
    sm03 = align_and_merge_en(
        [("398230302_p1", True, True, 60)],
        [("398230302_p1", True, True, 60)],
    )

    # sm04: training_snowfield (302_p2)
    sm04 = align_and_merge_en(
        [("398230302_p2", True, True, 60)],
        [("398230302_p2", True, True, 60)],
    )

    # sm05: training_waterfall (302_p3)
    sm05 = align_and_merge_en(
        [("398230302_p3", True, True, 60)],
        [("398230302_p3", True, True, 60)],
    )

    # sm06: autumn_village_outskirts (401_p0..p3 + 402)
    sm06 = align_and_merge_en(
        [
            ("398230401_p1", True, False, 120),
            ("398230401_p0", True, False, 120),
            ("398230401_p2", True, False, 120),
            ("398230401_p3", True, False, 120),
            ("398230402", True, False, 120),
        ],
        [("398230401_p1", True, False, 120), ("398230402", True, False, 120)],
    )

    # sm07: autumn_cliff_trail (501)
    sm07 = align_and_merge_en(
        [("398230501", False, True, 100)],
        [("398230501", False, True, 100)],
    )

    # sm08: ruined_training_grounds (502)
    sm08 = align_and_merge_en(
        [("398230502", True, True, 60)],
        [("398230502", True, True, 60)],
    )

    # sm09: colosseum_arena (anchor on 702 wide canvas; align 601/602/701/703_p0/703_p2 cleanly onto it)
    sm09 = align_and_merge_en(
        [
            ("398230702", False, False, 200),
            ("398230601_p0", True, False, 160),
            ("398230601_p1", True, False, 120),
            ("398230602", False, True, 200),
            ("398230701", True, True, 60),
            ("398230703_p0", False, False, 140),
            ("398230703_p2", False, False, 200, (60, 30, 520, 320)),
        ],
        [("398230602", False, True, 200), ("398230703_p2", False, False, 200)],
    )

    # sm10: moonlit_snowy_cliff (801 + 802)
    sm10 = align_and_merge_en(
        [("398230801", True, False, 160), ("398230802", True, False, 160)],
        [("398230801", True, False, 160), ("398230802", True, False, 160)],
    )

    # sm11: colosseum_lobby (703_p1 inner marble stairs & wooden doors)
    sm11 = align_and_merge_en(
        [("398230703_p1", True, True, 60)],
        [("398230703_p1", True, True, 60)],
    )

    submap_defs: list[tuple[int, str, list[str], list[str], np.ndarray, str, str]] = [
        (0,  "ignacio_forge_stage1",     ["398230101", "398230102", "398230103", "398230201"], ["398230101", "398230102", "398230103", "398230201"], sm00, "398230103", "Ignacio's Stage 1/2 Forge Workshop (upper furnace/workroom, anvil, counter, entrance)"),
        (1,  "visectrum_town_plaza",     ["398230202", "398230301"],                           ["398230202", "398230301"],                           sm01, "398230202", "Visectrum warrior city market plaza (~1520px horizontal pan)"),
        (2,  "visectrum_forge_terrace",  ["398230302", "398230303"],                           ["398230302_p0", "398230303"],                        sm02, "398230303", "Visectrum forge interior with quenching pool and arched stone terrace"),
        (3,  "training_volcano",         ["398230302"],                                        ["398230302_p1"],                                     sm03, "398230302_p1", "Volcanic lava ridge (Ignacio training montage 1)"),
        (4,  "training_snowfield",       ["398230302"],                                        ["398230302_p2"],                                     sm04, "398230302_p2", "Daytime snowy pine mountain trail (Ignacio training montage 2)"),
        (5,  "training_waterfall",       ["398230302"],                                        ["398230302_p3"],                                     sm05, "398230302_p3", "Dark cavern waterfall (Ignacio training montage 3)"),
        (6,  "autumn_village_outskirts", ["398230401", "398230402"],                           ["398230401_p0", "398230401_p1", "398230401_p2", "398230401_p3", "398230402"], sm06, "398230402", "Visectrum autumn village outskirts road with cottages & stone arch"),
        (7,  "autumn_cliff_trail",       ["398230501"],                                        ["398230501"],                                        sm07, "398230501", "Rocky autumn cliffside trail with dead trees"),
        (8,  "ruined_training_grounds",  ["398230502"],                                        ["398230502"],                                        sm08, "398230502", "Cracked dirt training clearing with wooden posts"),
        (9,  "colosseum_arena",          ["398230601", "398230602", "398230701", "398230702", "398230703"], ["398230601_p0", "398230601_p1", "398230602", "398230701", "398230702", "398230703_p0", "398230703_p2"], sm09, "398230602", "Visectrum Colosseum guard corridor & battle arena"),
        (10, "moonlit_snowy_cliff",      ["398230801", "398230802"],                           ["398230801", "398230802"],                           sm10, "398230802", "Moonlit nocturnal snowy mountain cliff with pine trees"),
        (11, "colosseum_lobby",          ["398230703"],                                        ["398230703_p1"],                                     sm11, "398230703_p1", "Visectrum Colosseum stone pillar & marble stair waiting lobby"),
    ]

    if args.dump_raw is not None:
        args.dump_raw.mkdir(parents=True, exist_ok=True)
        for mid, slug, _, _, canvas, _, _ in submap_defs:
            cv2.imwrite(str(args.dump_raw / f"raw_sm{mid:02d}_{slug}.png"), canvas)
            print(f"  Dumped raw_sm{mid:02d}_{slug}.png: {canvas.shape}")
        return

    print("[3/5] Cleaning static actors, padding 4-tile border, packing 58x58 tiles (c823_ prefix)...")
    packer = mbc.TileAtlasPacker(prefix="c823_mc", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232 world px
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for mid, slug, sids, seg_keys, world_raw, _prim_ref, note in submap_defs:
        world_bgr = clean_submap_world(mid, world_raw)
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
            "note": note,
        })
        print(f"  sm{mid:02d} ({slug:26s}): content={ww:4d}x{wh:4d}w -> tiles={tw:2d}x{th:2d} ({tw*TILE_PX:4d}x{th*TILE_PX:4d}w)")

    chips, chip_pngs = packer.export_sheets()
    print(f"  Packed into {len(chips)} mapchip sheets (986x986, 58x58 tiles, prefix=c823_mc)")

    print("[4/5] Compiling map.bin & packing 29823100.cpk (Sorted=1 + TOC/ITOC bijection + 0 JP chars)...")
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
        f"{120002 + 2 * m['submap_id']},불꽃의 대장장이 · 구역 {m['submap_id']}\r\n"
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

    print("[5/5] Verifying every submap against EN 1080p & JP 480p + rendering proof PNG & map_plan.json...")
    proof_rows: list[np.ndarray] = []
    all_bg_nccs: list[float] = []
    seg_results: dict[str, dict[str, Any]] = {}

    for mid, slug, sids, seg_keys, _raw, prim_ref, note in submap_defs:
        ren_world, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        seg_scores: dict[str, dict[str, Any]] = {}
        prim_crop: np.ndarray | None = None
        for sk in seg_keys:
            ev_en = eval_bg_ncc(ren_world, REFS_en[sk], is_en=True)
            if sk == prim_ref:
                prim_crop = ev_en["crop_ren"]
            rec: dict[str, Any] = {
                "submap_id": mid,
                "slug": slug,
                "bg_ncc_en": ev_en["bg_ncc"],
                "full_ncc_en": ev_en["full_ncc"],
                "cam_world_en": ev_en["cam_world"],
            }
            if sk in REFS_jp:
                ev_jp = eval_bg_ncc(ren_world, REFS_jp[sk], is_en=False)
                rec["bg_ncc_jp"] = ev_jp["bg_ncc"]
                rec["full_ncc_jp"] = ev_jp["full_ncc"]
                rec["cam_world_jp"] = ev_jp["cam_world"]
            seg_scores[sk] = rec
            seg_results[sk] = rec
            all_bg_nccs.append(ev_en["bg_ncc"])

        min_bg = min(v["bg_ncc_en"] for v in seg_scores.values())
        avg_bg = round(sum(v["bg_ncc_en"] for v in seg_scores.values()) / len(seg_scores), 4)
        submaps_meta[mid]["verify_min_bg_ncc"] = min_bg
        submaps_meta[mid]["verify_avg_bg_ncc"] = avg_bg
        submaps_meta[mid]["segment_verify"] = seg_scores
        print(f"  sm{mid:02d} ({slug:26s}): min_bg_en={min_bg:.4f} avg={avg_bg:.4f}")

        # Proof row: [Video Ref Frame | Stitched Map Crop | Full Submap Overview]
        th_p, tw_p = 320, 215
        orig_s = cv2.resize(REFS_en[prim_ref][:600, :], (tw_p, th_p), interpolation=cv2.INTER_AREA)
        assert prim_crop is not None
        ren_s = cv2.resize(prim_crop[:600, :], (tw_p, th_p), interpolation=cv2.INTER_AREA)

        ov_src = ren_world[pad_px : ren_world.shape[0] - pad_px, pad_px : ren_world.shape[1] - pad_px]
        ov_panel_w = 520
        scale_ov = min(th_p / ov_src.shape[0], ov_panel_w / ov_src.shape[1])
        ov_w = max(60, int(round(ov_src.shape[1] * scale_ov)))
        ov_h = max(60, int(round(ov_src.shape[0] * scale_ov)))
        ov_s = cv2.resize(ov_src, (ov_w, ov_h), interpolation=cv2.INTER_AREA)
        ov_pad = np.zeros((th_p, ov_panel_w, 3), dtype=np.uint8)
        y_off = (th_p - ov_h) // 2
        x_off = (ov_panel_w - ov_w) // 2
        ov_pad[y_off : y_off + ov_h, x_off : x_off + ov_w] = ov_s

        row = np.hstack([orig_s, ren_s, ov_pad])
        row[:26, :] = (row[:26, :].astype(np.uint16) // 3).astype(np.uint8)
        cv2.putText(row, f"sm{mid:02d} {slug} ({prim_ref})", (4, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            row,
            f"29823100.cpk bgNCC={seg_scores[prim_ref]['bg_ncc_en']:.4f}",
            (tw_p + 4, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.36,
            (80, 255, 80) if min_bg >= 0.97 else (0, 165, 255),
            1,
            cv2.LINE_AA,
        )
        cv2.putText(
            row,
            f"FULL {rmeta['tiles_w']}x{rmeta['tiles_h']} ({rmeta['world_w']}x{rmeta['world_h']}) scenes={','.join(x[-3:] for x in sids)}",
            (2 * tw_p + 4, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.36,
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

    # Build clean map_plan.json covering all 19 scenes
    scene_to_segkeys: dict[str, list[str]] = {}
    for sk in seg_results:
        sid = sk.split("_")[0]
        scene_to_segkeys.setdefault(sid, []).append(sk)

    scenes_plan: list[dict[str, Any]] = []
    for s in idx["scenes"]:
        sid = s["scene_id"]
        sks = sorted(scene_to_segkeys[sid])
        sids_sub = [seg_results[sk]["submap_id"] for sk in sks]
        nccs_en = [seg_results[sk]["bg_ncc_en"] for sk in sks]
        nccs_jp = [seg_results[sk]["bg_ncc_jp"] for sk in sks if "bg_ncc_jp" in seg_results[sk]]
        uniq_subs = []
        for m_id in sids_sub:
            if m_id not in uniq_subs:
                uniq_subs.append(m_id)
        scenes_plan.append({
            "scene_id": sid,
            "stage": s["stage"],
            "mission_id": s["mission_id"],
            "title_jp": s["title_jp"],
            "title_ko": s["title_ko"],
            "title_en": s["title_en"],
            "declared_map_id": "298231",
            "map_cpk": "29823100.cpk",
            "map_id": 298231,
            "submap_id": uniq_subs[0] if len(uniq_subs) == 1 else uniq_subs,
            "submap_ids": uniq_subs,
            "is_custom": True,
            "bg_ncc": round(min(nccs_en), 4),
            "bg_ncc_en_min": round(min(nccs_en), 4),
            "bg_ncc_jp_min": round(min(nccs_jp), 4) if nccs_jp else None,
            "segments": {sk: seg_results[sk] for sk in sks},
            "notes": (
                f"Multi-submap scene ({' -> '.join(f'sm{m_id:02d}' for m_id in sids_sub)}) inside 29823100.cpk"
                if len(uniq_subs) > 1
                else f"Custom submap sm{uniq_subs[0]:02d} ({submaps_meta[uniq_subs[0]]['slug']})"
            ),
        })

    min_all = round(min(all_bg_nccs), 4)
    med_all = round(float(np.median(all_bg_nccs)), 4)
    avg_all = round(float(np.mean(all_bg_nccs)), 4)

    plan = {
        "schema_version": "1.0",
        "area_id": 823,
        "area_title": idx["area_title"],
        "custom_map_id": 298231,
        "custom_map_cpk": "29823100.cpk",
        "cpk_path": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
        "proof_image": str(OUT_PROOF.relative_to(ROOT)).replace("\\", "/"),
        "builder_script": "build/make_823_map.py",
        "texture_prefix": "c823_mc",
        "f_mission_mst_override_needed": False,
        "scene_map_overrides_needed": False,
        "f_resource_map_note": "All 19 missions in F_MISSION_MST declare map_id=298231 (currently stubbed to 151010100.cpk in F_RESOURCE_MAP_MST; 1:1 scene-per-mission, so 0 _SCENE_MAP_OVERRIDES entries are needed when 29823100.cpk is bound to 298231).",
        "standard_map_scan_summary": "Scanned 306 surviving Season 1 & Season 2 CPKs (11*..17*, 5501*..5508*). 0 true 1:1 surviving matches; 550230100.cpk sm1 shares cliff silhouette with sm10 but bakes a green Tetra Sylphid magic circle & pedestals.",
        "cpk_verification": {
            "size_bytes": OUT_CPK.stat().st_size,
            "template_cpk": tpl_path.name,
            "total_entries": total_entries,
            "sheet_count": len(chips),
            "sheets": [fn for _, fn in chips],
            "toc_sorted": sorted_ok,
            "toc_itoc_bijection": bijection_ok,
            "jp_chars_in_map_text": 0,
        },
        "summary": {
            "total_scenes": len(scenes_plan),
            "surviving_standard_scenes": 0,
            "custom_scenes": len(scenes_plan),
            "custom_submaps": len(submaps_meta),
            "min_bg_ncc_en": min_all,
            "median_bg_ncc_en": med_all,
            "avg_bg_ncc_en": avg_all,
        },
        "submaps": submaps_meta,
        "scenes": scenes_plan,
    }

    tmp_plan = OUT_PLAN.with_suffix(".json.tmp")
    tmp_plan.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_plan, OUT_PLAN)
    print(f"DONE in {time.time() - t0:.1f}s | {len(submap_defs)} submaps | min_bg_ncc={min_all:.4f} med={med_all:.4f} avg={avg_all:.4f}")


if __name__ == "__main__":
    main()
