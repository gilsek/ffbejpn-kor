#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29780100.cpk (20 submaps) for Area 780.

Area 780 (交差する運命 / Where Destinies Intersect / 교차하는 운명 · Nichol/Lexa/Elbis/Merald/Charie/Duke/Olif/Galas · 22 scenes / 20 missions):
  - 2 scenes (397800803, 397800804) match surviving JP standard maps (see per-scene bg_ncc in the build summary):
      * 397800803 -> 550220100.cpk sm01 (map_id=502201, Dragon's Village Plaza)
      * 397800804 -> 550450100.cpk sm00 (map_id=504501, Madam's Manor Grand Hall)
    Both are embedded without exploration events for the transition from the inn in sm17.
  - 2 scenes (397800301, 397800501) declare only 297801 in F_MISSION_MST, while matching
    550220100.cpk sm16 (Dragon's Village indoor study room, bg_ncc ~0.973); embedded cleanly as sm07.
  - Remaining 18 scenes (25 segments) are reconstructed at 1:1 world pixel scale from EN 720p
    frames (scale_v = 428/640 = 0.66875) using frame-accurate pan tracking and median compositing:
      sm00 canyon_dead_tree_path       : 397800101 (g0+g1)
      sm01 canyon_split_grass           : 397800102 + 397800801_g0
      sm02 canyon_cliff_edge            : 397800103_g0
      sm03 canyon_cliff_drop            : 397800103_g1 (vertical cliff pan lock_x=True)
      sm04 dark_forest_winding_trail    : 397800201
      sm05 dark_forest_cliff_clearing   : 397800202
      sm06 dark_forest_ridge_wall       : 397800203
      sm07 dragons_village_indoor       : 397800301 + 397800501 (from 550220100.cpk sm16)
      sm08 forest_edge_waterfall_cliff  : 397800302 + 397800401 (g0+g1)
      sm09 seaside_flower_ridge_right   : 397800402 (g0+g1, portal removed via g1)
      sm10 seaside_cliff_peninsula_left : 397800403
      sm11 ruins_corridor_open_gate     : 397800502
      sm12 ruins_altar_sanctum          : 397800601 (g0+g1) + 397800602_g0 (orb removed)
      sm13 ruins_corridor_sealed_gate   : 397800602_g1
      sm14 dark_forest_west_path        : 397800701
      sm15 dark_forest_narrow_clearing  : 397800702 + 397800703
      sm16 coastal_peninsula_calm_bay   : 397800801_g1
      sm17 desert_town_inn_plaza        : 397800802
      sm18 dragons_village_plaza        : 397800803
      sm19 manor_grand_hall             : 397800804

Outputs:
  - build/out/story_reconstruct/780/29780100.cpk (c780_ prefix, atomic write, Sorted=1 + ITOC bijection)
  - build/out/story_reconstruct/780/custom_map_proof_sheet.png
  - build/out/story_reconstruct/780/map_build_summary.json

Usage:
  $env:PYTHONIOENCODING="utf-8"; python -I -X utf8 build/make_780_custom_map.py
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
from story_backgrounds.epilogue_780 import install_epilogue, verify_epilogue  # noqa: E402

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "780"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
EVENTS_SUMMARY_JSON = OUT_DIR / "events_30fps" / "summary.json"
OUT_CPK = OUT_DIR / "29780100.cpk"
OUT_PROOF = OUT_DIR / "custom_map_proof_sheet.png"
OUT_SUMMARY = OUT_DIR / "map_build_summary.json"

CROP_X = (428, 852)
EN_W = 424
EN_H = 720
WDLG_V = 466
SCALE_V = 428.0 / 640.0        # 0.66875 verified vs JP CPK tiles
WORLD_SCALE = 640.0 / 428.0    # ~1.4953271
W_FR_W = int(round(EN_W * WORLD_SCALE))   # 634
W_FR_H = int(round(EN_H * WORLD_SCALE))   # 1077
WDLG_W = int(round(WDLG_V * WORLD_SCALE)) # 697

TILE_PX = mbc.TILE_PX          # 58
BORDER_TILES = 4               # 232 world px border padding around submaps

_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")

# Segments that need lock_x during pan tracking (purely vertical cliff fall)
LOCK_X_SEGS = {"00103_g1", "00203_g0", "00801_g1", "00802_g0"}
LOCK_Y_SEGS = {"00402_g0", "00701_g0"}


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _atomic_write_png(path: Path, img: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.png")
    ok = cv2.imwrite(str(tmp), img)
    if not ok:
        raise RuntimeError(f"cv2.imwrite failed for {tmp}")
    os.replace(tmp, path)


def _is_dlg(fr_vid: np.ndarray) -> bool:
    box = fr_vid[490:680, 30:-30]
    b, r = float(box[:, :, 0].mean()), float(box[:, :, 2].mean())
    return (b > r + 12.0 and b > 18.0) or float(box.mean()) < 12.0


def _is_fade(fr_vid: np.ndarray) -> bool:
    return float(fr_vid[60:450, 20:-20].mean()) < 16.0


def decode_and_track_segments(
    video_path: Path,
    scenes: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, tuple[np.ndarray, bool]]]:
    """Single-pass decode over all 27 custom segments + dense world-res pan tracking.

    Returns:
      seg_tracks: {seg_key: {frames: [(fidx, fr_vid_uint8, nd, cx_w, cy_w)], pan_world: [min_x, max_x, min_y, max_y], ref_fr, ref_nd}}
      std_refs: {scene_id: (ref_vid_uint8, is_nd)} for standard-map verification (803, 804)
    """
    specs: list[tuple[str, str, int, int, list[tuple[int, int]]]] = []
    std_specs: dict[str, tuple[int, int]] = {}
    for sc in scenes:
        sid = str(sc["scene_id"])
        dlgs = [(int(d["start_frame"]), int(d["end_frame"])) for d in (sc.get("dialogue_box_intervals") or [])]
        if sid in ("397800803", "397800804"):
            seg0 = sc["segments"][0]
            std_specs[sid] = (int(seg0["start_frame"]), int(seg0["end_frame"]))
            continue
        for seg in sc["segments"]:
            key = f"{sid[-5:]}_g{seg['i']}"
            f0, f1 = int(seg["start_frame"]), int(seg["end_frame"])
            specs.append((key, sid, f0, f1, dlgs))
    specs.sort(key=lambda x: x[2])

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open {video_path}")

    # Collect ordered decode ranges merging custom specs + std specs
    all_jobs: list[tuple[str, int, int, list[tuple[int, int]], bool]] = [
        (k, f0, f1, dlgs, False) for k, _, f0, f1, dlgs in specs
    ]
    for sid, (f0, f1) in std_specs.items():
        all_jobs.append((sid, f0, f1, [], True))
    all_jobs.sort(key=lambda x: x[1])

    seg_tracks: dict[str, dict[str, Any]] = {}
    std_refs: dict[str, tuple[np.ndarray, bool]] = {}

    x_left, x_right = CROP_X
    cur = 0
    for key, f0, f1, dlgs, is_std in all_jobs:
        while cur < f0:
            if not cap.grab():
                break
            cur += 1

        if is_std:
            # Sample ~15 frames cleanly for verification reference (prefer brightest / middle frame)
            stride = max(1, (f1 - f0) // 15)
            cands: list[tuple[float, np.ndarray, bool]] = []
            while cur <= f1:
                if not cap.grab():
                    break
                if (cur - f0) % stride == 0:
                    ok, fr = cap.retrieve()
                    if ok:
                        cr = fr[:, x_left:x_right].copy()
                        m = float(cr[60:450, 20:-20].mean())
                        if m >= 16.0:
                            cands.append((m, cr, not _is_dlg(cr)))
                cur += 1
            if cands:
                # Pick a clean bright frame (prefer non-dialogue if any, else median brightness)
                nds = [c for c in cands if c[2]]
                pool = nds if nds else cands
                pool.sort(key=lambda x: x[0])
                chosen = pool[len(pool) // 2]
                std_refs[key] = (chosen[1], chosen[2])
            continue

        # Custom segment: fast adaptive stride (~180 samples) + continuity-clamped pan tracking + 1px world refinement
        seg_len = max(1, f1 - f0 + 1)
        step = max(2, min(4, seg_len // 180))
        want_frames = set(range(f0, f1 + 1, step))
        # Ensure dense coverage of any non-dialogue windows inside this segment
        cur_nd_scan = f0
        for df0, df1 in dlgs:
            if df1 < f0 or df0 > f1:
                continue
            if cur_nd_scan < df0:
                a_nd, b_nd = cur_nd_scan, min(f1, df0 - 1)
                step_nd = max(2, (b_nd - a_nd + 1) // 14)
                want_frames.update(range(a_nd, b_nd + 1, step_nd))
            cur_nd_scan = max(cur_nd_scan, df1 + 1)
        if cur_nd_scan <= f1:
            step_nd = max(2, (f1 - cur_nd_scan + 1) // 14)
            want_frames.update(range(cur_nd_scan, f1 + 1, step_nd))

        ref_v: np.ndarray | None = None
        prev_v: np.ndarray | None = None
        rx, ry = 0, 0
        lock_x = key in LOCK_X_SEGS
        lock_y = key in LOCK_Y_SEGS
        top_v = 4
        bot_v = WDLG_V - 8
        bh_v = bot_v - top_v
        is_periodic = key == "00103_g1"
        boxes = (
            (40, 32, EN_W - 40, bh_v - 32),
            (EN_W // 2 - 80, bh_v // 2 - 80, EN_W // 2 + 80, bh_v // 2 + 80),
        )
        tracked: list[tuple[int, np.ndarray, bool, int, int, float]] = []

        while cur <= f1:
            if not cap.grab():
                break
            if cur in want_frames:
                ok, fr = cap.retrieve()
                if ok:
                    cr = fr[:, x_left:x_right].copy()
                    m = float(cr[60:450, 20:-20].mean())
                    if m >= 16.0:
                        nd = not _is_dlg(cr)
                        if ref_v is None:
                            ref_v = cr
                            prev_v = cr
                            rx, ry = 0, 0
                            tracked.append((cur, cr, nd, 0, 0, m))
                        else:
                            assert prev_v is not None
                            diff = float(cv2.absdiff(cr[top_v:bot_v, 20:-20], prev_v[top_v:bot_v, 20:-20]).mean())
                            prev_cx, prev_cy = tracked[-1][3], tracked[-1][4]
                            if diff < 0.75:
                                cx, cy = prev_cx, prev_cy
                            else:
                                best = (-1.0, 0, 0)
                                for x0, y0, x1, y1 in boxes:
                                    tpl = ref_v[top_v + y0 : top_v + y1, x0:x1]
                                    if is_periodic:
                                        exp_dy = prev_cy - ry
                                        sy0 = max(top_v, top_v + y0 - exp_dy - 48)
                                        sy1 = min(bot_v, top_v + y1 - exp_dy + 48)
                                        roi = cr[sy0:sy1, :]
                                        off_y = sy0
                                    else:
                                        roi = cr[top_v:bot_v, :]
                                        off_y = top_v
                                    if roi.shape[0] < tpl.shape[0] or roi.shape[1] < tpl.shape[1]:
                                        continue
                                    res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
                                    _, mv, _, loc = cv2.minMaxLoc(res)
                                    if mv > best[0]:
                                        dx = 0 if lock_x else int(x0 - loc[0])
                                        dy = 0 if lock_y else int((top_v + y0) - (off_y + loc[1]))
                                        best = (mv, dx, dy)
                                    if mv >= 0.76:
                                        break
                                jump_ok = (not is_periodic) or (abs((rx + best[1]) - prev_cx) <= 55 and abs((ry + best[2]) - prev_cy) <= 55)
                                if best[0] >= 0.55 and jump_ok:
                                    cx, cy = rx + best[1], ry + best[2]
                                    if abs(best[1]) >= 6 or abs(best[2]) >= 6:
                                        ref_v = cr
                                        rx, ry = cx, cy
                                else:
                                    cx, cy = prev_cx, prev_cy
                            prev_v = cr
                            tracked.append((cur, cr, nd, cx, cy, m))
            cur += 1

        if not tracked:
            raise RuntimeError(f"No valid frames decoded for {key}")

        # Reject dim fade-in/fade-out frames far from segment median brightness
        med_m = float(np.median([t[5] for t in tracked]))
        kept = [t for t in tracked if 0.85 * med_m <= t[5] <= 1.15 * med_m]
        if len(kept) < 6:
            kept = tracked

        # Subsample up to 48 frames preserving full pan sweep + non-dialogue diversity
        n_total = len(kept)
        sel_idx = set(range(0, n_total, max(1, n_total // 28)))
        sel_idx.add(n_total - 1)
        nd_indices = [i for i, t in enumerate(kept) if t[2]]
        if nd_indices:
            nd_step = max(1, len(nd_indices) // 20)
            sel_idx.update(nd_indices[::nd_step])
            sel_idx.add(nd_indices[-1])
        sel_idx.add(min(range(n_total), key=lambda i: kept[i][3]))
        sel_idx.add(max(range(n_total), key=lambda i: kept[i][3]))
        sel_idx.add(min(range(n_total), key=lambda i: kept[i][4]))
        sel_idx.add(max(range(n_total), key=lambda i: kept[i][4]))

        # Refine selected frames to 1px world-coordinate precision relative to anchor
        sel_raw = [kept[i] for i in sorted(sel_idx)[:48]]
        sel_list: list[tuple[int, np.ndarray, bool, int, int]] = []
        w_anchor = cv2.resize(sel_raw[0][1], (W_FR_W, W_FR_H), interpolation=cv2.INTER_LANCZOS4)
        ax_w, ay_w = int(round(sel_raw[0][3] * WORLD_SCALE)), int(round(sel_raw[0][4] * WORLD_SCALE))
        sel_list.append((sel_raw[0][0], sel_raw[0][1], bool(sel_raw[0][2]), ax_w, ay_w))
        w_cur_ref = w_anchor
        rx_w, ry_w = ax_w, ay_w
        top_w, bot_w = 8, WDLG_W - 12
        for fidx, cr, nd, cx_v, cy_v, _m in sel_raw[1:]:
            est_x = int(round(cx_v * WORLD_SCALE))
            est_y = int(round(cy_v * WORLD_SCALE))
            if est_x == rx_w and est_y == ry_w:
                sel_list.append((fidx, cr, bool(nd), est_x, est_y))
                continue
            w_fr = cv2.resize(cr, (W_FR_W, W_FR_H), interpolation=cv2.INTER_LANCZOS4)
            # Local +/-14px refinement against w_cur_ref if sufficient overlap
            dx_est, dy_est = est_x - rx_w, est_y - ry_w
            x0 = max(30, 30 + dx_est)
            x1 = min(W_FR_W - 30, W_FR_W - 30 + dx_est)
            y0 = max(top_w + 16, top_w + 16 + dy_est)
            y1 = min(bot_w - 16, bot_w - 16 + dy_est)
            cx_w, cy_w = est_x, est_y
            if x1 - x0 >= 120 and y1 - y0 >= 120:
                # extract central crop of ref and search around est shift in w_fr
                tx0, tx1 = max(24, x0 - dx_est), min(W_FR_W - 24, x1 - dx_est)
                ty0, ty1 = max(top_w + 10, y0 - dy_est), min(bot_w - 10, y1 - dy_est)
                tpl = w_cur_ref[ty0:ty1, tx0:tx1]
                sx0 = max(0, tx0 - dx_est - 12)
                sx1 = min(W_FR_W, tx1 - dx_est + 12)
                sy0 = max(top_w, ty0 - dy_est - 12)
                sy1 = min(bot_w, ty1 - dy_est + 12)
                roi = w_fr[sy0:sy1, sx0:sx1]
                if roi.shape[0] >= tpl.shape[0] and roi.shape[1] >= tpl.shape[1]:
                    res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
                    _, mv, _, loc = cv2.minMaxLoc(res)
                    if mv >= 0.65:
                        cx_w = rx_w + (0 if lock_x else int(tx0 - (sx0 + loc[0])))
                        cy_w = ry_w + (0 if lock_y else int(ty0 - (sy0 + loc[1])))
            if abs(cx_w - rx_w) >= 24 or abs(cy_w - ry_w) >= 24:
                w_cur_ref = w_fr
                rx_w, ry_w = cx_w, cy_w
            sel_list.append((fidx, cr, bool(nd), cx_w, cy_w))

        xs = [t[3] for t in sel_list]
        ys = [t[4] for t in sel_list]
        # Reference verification frames: pick a clean non-dialogue frame if present, else median-brightness dialogue frame
        nds_sel = [t for t in sel_list if t[2]]
        ref_tuple = nds_sel[len(nds_sel) // 2] if nds_sel else sel_list[len(sel_list) // 2]

        seg_tracks[key] = {
            "frames": sel_list,
            "pan_world": [min(xs), max(xs), min(ys), max(ys)],
            "ref_fr_vid": ref_tuple[1],
            "ref_nd": bool(ref_tuple[2]),
            "ref_frame_idx": int(ref_tuple[0]),
            "nd_count": len(nd_indices),
        }
        print(
            f"  [decode] {key}: kept={len(sel_list)}/{n_total} nd={len(nd_indices)} "
            f"pan_w=[{min(xs)}..{max(xs)}, {min(ys)}..{max(ys)}]",
            flush=True,
        )

    cap.release()
    return seg_tracks, std_refs


def build_world_placed(
    seg_track: dict[str, Any],
    off_x: int = 0,
    off_y: int = 0,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    """Convert tracked segment video frames into placed 1:1 world-resolution patches."""
    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    # Precompute UI masks in 1:1 world coordinates
    pad_side = 6   # ~4 video px feathered border trim
    skip_x = 150   # ~100 video px SKIP button width
    pause_x = W_FR_W - 102
    ui_h = 78      # ~52 video px top HUD bar height
    dlg_top = WDLG_W - 10

    for _fidx, fr_vid, nd, cx_w, cy_w in seg_track["frames"]:
        w_fr = cv2.resize(fr_vid, (W_FR_W, W_FR_H), interpolation=cv2.INTER_LANCZOS4)
        vm = np.zeros((W_FR_H, W_FR_W), dtype=bool)
        b_trim = pad_side if nd else (W_FR_H - dlg_top)
        vm[pad_side : W_FR_H - b_trim, pad_side : W_FR_W - pad_side] = True
        vm[:ui_h, :skip_x] = False
        vm[:ui_h, pause_x:] = False
        placed.append((w_fr, vm, cx_w + off_x, cy_w + off_y))
    return placed


def stitch_frames_median(
    placed: list[tuple[np.ndarray, np.ndarray, int, int]],
) -> tuple[np.ndarray, np.ndarray, tuple[int, int]]:
    """Exact uint8 per-pixel median composite across placed patches."""
    min_x = min(ox for _, _, ox, _ in placed)
    min_y = min(oy for _, _, _, oy in placed)
    max_x = max(ox + fr.shape[1] for fr, _, ox, _ in placed)
    max_y = max(oy + fr.shape[0] for fr, _, _, oy in placed)
    cw, ch = max_x - min_x, max_y - min_y
    n = len(placed)
    stack = np.full((n, ch, cw, 3), 255, dtype=np.uint8)
    valid = np.zeros((n, ch, cw), dtype=bool)
    for i, (fr, vm, ox, oy) in enumerate(placed):
        h, w = fr.shape[:2]
        x0, y0 = ox - min_x, oy - min_y
        stack[i, y0 : y0 + h, x0 : x0 + w][vm] = fr[vm]
        valid[i, y0 : y0 + h, x0 : x0 + w] = vm
    canvas = np.zeros((ch, cw, 3), dtype=np.uint8)
    cnt = valid.sum(axis=0)
    cov = cnt > 0
    ys, xs = np.where(cov)
    if len(ys):
        pix = stack[:, ys, xs, :]
        pix.sort(axis=0)
        c = cnt[ys, xs]
        k_idx = np.arange(len(c))
        hi = pix[c // 2, k_idx, :]
        lo = pix[np.maximum(0, (c - 1) // 2), k_idx, :]
        canvas[ys, xs, :] = ((lo.astype(np.uint16) + hi.astype(np.uint16) + 1) >> 1).astype(np.uint8)
    return canvas, cov, (min_x, min_y)


def match_canvas_offset(
    anchor: np.ndarray,
    other: np.ndarray,
    box: tuple[int, int, int, int] | None = None,
) -> tuple[float, int, int]:
    """Find (ncc, ox, oy) placing `other` onto `anchor`'s pixel grid."""
    oh, ow = other.shape[:2]
    ah, aw = anchor.shape[:2]
    if box is None:
        mask = other.sum(axis=2) > 15
        rows = np.where(mask[:, 45 : ow - 45].mean(axis=1) > 0.85)[0]
        r0 = int(rows[0]) + 15 if len(rows) > 100 else 80
        r1 = int(rows[-1]) - 15 if len(rows) > 100 else oh - 80
        boxes = [
            (40, r0, ow - 40, min(r1, r0 + 360)),
            (40, max(r0, (r0 + r1) // 2 - 180), ow - 40, min(r1, (r0 + r1) // 2 + 180)),
            (40, max(r0, r1 - 360), ow - 40, r1),
        ]
    else:
        boxes = [box]
    pad = 240
    ap = cv2.copyMakeBorder(anchor, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    best = (-1.0, 0, 0)
    for x0, y0, x1, y1 in boxes:
        if x1 - x0 < 60 or y1 - y0 < 60 or y1 > oh or x1 > ow:
            continue
        tpl = other[y0:y1, x0:x1]
        res = cv2.matchTemplate(ap, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv > best[0]:
            best = (float(mv), int(loc[0] - pad - x0), int(loc[1] - pad - y0))
    return best


def crop_to_cov(img: np.ndarray, cov: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ys, xs = np.where(cov)
    if len(ys) == 0:
        return img, cov
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    return img[y0:y1, x0:x1].copy(), cov[y0:y1, x0:x1].copy()


# ---------------------------------------------------------------------------
# World-scale actor / UI cleanup helpers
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


def _fill_top_hud_notches(img: np.ndarray, cov: np.ndarray | None = None) -> None:
    """Fill unvisited top-left SKIP and top-right PAUSE cutouts cleanly from immediately below."""
    h, w = img.shape[:2]
    # Scan top rows where black pixels exist inside corner HUD zones
    for x0, x1 in ((0, min(w, 175)), (max(0, w - 125), w)):
        blk = (img[:95, x0:x1].sum(axis=2) < 12)
        if cov is not None:
            blk |= ~cov[:95, x0:x1]
        if not blk.any():
            continue
        ys = np.where(blk.any(axis=1))[0]
        if len(ys):
            y_end = int(ys.max()) + 4
            if y_end + 85 < h:
                _copy_patch(img, (x0, 0, x1, y_end), (x0, y_end + 4), feather=4)


def _tile_texture_region(
    img: np.ndarray,
    mask: np.ndarray,
    sample_xyxy: tuple[int, int, int, int],
) -> None:
    """Fill boolean mask in img cleanly using a uniform non-mirrored background texture swatch."""
    h, w = img.shape[:2]
    x0, y0, x1, y1 = sample_xyxy
    swatch = img[max(0, y0) : min(h, y1), max(0, x0) : min(w, x1)].copy()
    sh, sw = swatch.shape[:2]
    if sh < 8 or sw < 8 or not mask.any():
        return
    tiled = np.tile(swatch, (h // sh + 2, w // sw + 2, 1))[:h, :w]
    img[mask] = tiled[mask]


def _tile_fill_bottom(
    img: np.ndarray,
    valid_y_end: int,
    sample_xyxy: tuple[int, int, int, int],
    target_h: int = W_FR_H,
) -> np.ndarray:
    """Extend bottom region (where nd=0) seamlessly to target_h without stripe or mirror artifacts."""
    h, w = img.shape[:2]
    if h >= target_h and valid_y_end >= h:
        return img
    out_h = max(h, target_h)
    out = np.zeros((out_h, w, 3), dtype=np.uint8)
    out[:h] = img
    # If swatch spans full width (or nearly), stack cleanly with smooth crossfade + gentle blur below dlg border
    x0, y0, x1, y1 = sample_xyxy
    swatch = out[max(0, y0) : min(h, y1), max(0, x0) : min(w, x1)].copy()
    sh, sw = swatch.shape[:2]
    if sw >= w - 4:
        # Full-width strip: tile vertically across full width without any horizontal seam
        for yy in range(valid_y_end, out_h):
            sy = (yy - valid_y_end) % sh
            out[yy, :sw] = swatch[sy]
            if sw < w:
                out[yy, sw:] = swatch[sy, -1:]
    else:
        mask = np.zeros((out_h, w), dtype=bool)
        mask[valid_y_end:, :] = True
        _tile_texture_region(out, mask, sample_xyxy)
    # Soften repetitive texture mildly inside the lower occluded region (behind dialogue box)
    if valid_y_end + 8 < out_h:
        out[valid_y_end + 4 :] = cv2.GaussianBlur(out[valid_y_end + 4 :], (7, 7), 1.8)
    f = 10
    if valid_y_end > f and valid_y_end + f < out_h:
        for k in range(f):
            a = float(k + 1) / float(f + 1)
            out[valid_y_end + k] = np.clip(
                np.round((1.0 - a) * out[valid_y_end - 1 - k] + a * out[valid_y_end + k]), 0, 255
            ).astype(np.uint8)
    return out


def clean_submap_world(
    submap_id: int,
    raw_world: np.ndarray,
    cov_world: np.ndarray,
    clean_cache: dict[int, np.ndarray] | None = None,
) -> np.ndarray:
    """Clean residual static actors, HUD corner notches, and unvisited border voids in 1:1 world coords."""
    out = raw_world.copy()
    h, w = out.shape[:2]
    if submap_id not in (0, 5, 7, 8, 9, 10, 12, 16):
        _fill_top_hud_notches(out, cov_world)

    if submap_id == 0:
        # sm00 canyon_dead_tree_path (622x1065): corner cliff/trees + Charie/Lexa in middle trail
        _copy_patch(out, (0, 0, 118, 82), (0, 84), feather=4)
        _copy_patch(out, (118, 0, 160, 82), (165, 0), feather=4)
        _copy_patch(out, (505, 0, w, 82), (390, 82), feather=4)
        _copy_patch(out, (205, 405, 246, 512), (205, 298), feather=4)
        _copy_patch(out, (242, 405, 300, 524), (335, 270), feather=4)
        _copy_patch(out, (298, 405, 348, 524), (335, 560), feather=4)
    elif submap_id == 1:
        # sm01 canyon_split_grass (858x1177): corner cliffs, 3 actors on left moss bend, bottom-left beige rock
        _copy_patch(out, (0, 0, 160, 85), (0, 90), feather=4)
        _copy_patch(out, (730, 0, w, 85), (730, 90), feather=4)
        _copy_patch(out, (92, 310, 152, 360), (235, 310), feather=4)
        _copy_patch(out, (90, 355, 168, 412), (255, 418), feather=4)
        _copy_patch(out, (148, 365, 208, 408), (210, 365), feather=4)
        _copy_patch(out, (148, 408, 208, 468), (275, 418), feather=4)
        _copy_patch(out, (115, 425, 178, 518), (275, 425), feather=4)
        yy_grid = np.arange(h)[:, None]
        uncov_bot = ((~cov_world) | (out.sum(axis=2) < 10)) & (yy_grid >= 650)
        _tile_texture_region(out, uncov_bot, (560, 470, 690, 620))
        uncov_top = ((~cov_world) | (out.sum(axis=2) < 10)) & (yy_grid < 650)
        _tile_texture_region(out, uncov_top, (280, 90, 420, 210))
    elif submap_id == 2:
        # sm02 canyon_cliff_edge (622x1065): buried rubble knights + standing Elbis + bottom dot
        _copy_patch(out, (235, 215, 390, 315), (235, 112), feather=4)
        _copy_patch(out, (282, 355, 344, 444), (346, 325), feather=4)
        _copy_patch(out, (278, 438, 344, 470), (212, 438), feather=4)
    elif submap_id == 4:
        # sm04 dark_forest_winding_trail (868x1765): top knight squad + Lexa + uniform dark canopy corners
        _copy_patch(out, (285, 0, 368, 72), (185, 0), feather=4)
        _copy_patch(out, (195, 55, 435, 225), (195, 226), feather=4)
        _copy_patch(out, (295, 860, 355, 985), (360, 860), feather=4)
        uncov = (~cov_world) | (out.sum(axis=2) < 10)
        _tile_texture_region(out, uncov, (120, 490, 340, 640))
    elif submap_id == 5:
        # sm05 dark_forest_cliff_clearing (1142x1684): top edges, soldiers/party, shoe/spark dots, dark canopy
        _copy_patch(out, (0, 0, 155, 160), (0, 165), feather=4)
        _copy_patch(out, (160, 0, 675, 92), (160, 95), feather=4)
        _copy_patch(out, (990, 0, w, 92), (990, 95), feather=4)
        _copy_patch(out, (335, 295, 395, 410), (415, 245), feather=5)
        _copy_patch(out, (245, 365, 308, 445), (170, 285), feather=5)
        _copy_patch(out, (245, 415, 295, 472), (185, 415), feather=5)
        _copy_patch(out, (235, 470, 360, 625), (390, 470), feather=5)
        _copy_patch(out, (680, 980, 810, 1190), (545, 980), feather=5)
        _copy_patch(out, (795, 1105, 850, 1170), (855, 1105), feather=4)
        uncov = (~cov_world) | (out.sum(axis=2) < 10)
        _tile_texture_region(out, uncov, (680, 1560, 860, 1675))
    elif submap_id == 6:
        # sm06 dark_forest_ridge_wall (622x1072): 2 soldiers + 5 party actors
        _copy_patch(out, (220, 270, 285, 388), (145, 270), feather=5)
        _copy_patch(out, (335, 270, 400, 388), (405, 270), feather=5)
        _copy_patch(out, (220, 735, 345, 845), (395, 735), feather=6)
        _copy_patch(out, (185, 828, 255, 945), (110, 828), feather=6)
        _copy_patch(out, (370, 852, 435, 965), (440, 852), feather=6)
        _copy_patch(out, (278, 910, 342, 1025), (185, 910), feather=6)
    elif submap_id == 8:
        # sm08 forest_edge_waterfall_cliff (651x796 -> 1077): calm blue top-left water, Charie, solid forest bottom
        _copy_patch(out, (0, 0, 185, 162), (190, 165), feather=5)
        _copy_patch(out, (505, 0, w, 85), (380, 0), feather=4)
        _copy_patch(out, (0, 735, 42, 796), (48, 735), feather=3)
        _copy_patch(out, (255, 415, 370, 505), (145, 415), feather=5)
        out = _tile_fill_bottom(out, min(h - 10, 785), (45, 695, 225, 770), target_h=W_FR_H)
    elif submap_id == 9:
        # sm09 seaside_flower_ridge_right (711x710 -> 1077): top corners, portal, actors, seamless full-width bottom
        _copy_patch(out, (0, 0, 155, 84), (160, 0), feather=4)
        _copy_patch(out, (515, 0, w, 105), (515, 108), feather=4)
        _copy_patch(out, (295, 185, 405, 245), (215, 245), feather=5)
        _copy_patch(out, (280, 318, 362, 415), (400, 308), feather=5)
        _copy_patch(out, (250, 425, 308, 540), (170, 425), feather=5)
        _copy_patch(out, (340, 468, 402, 578), (415, 468), feather=5)
        _copy_patch(out, (625, 515, min(w, 690), 628), (555, 515), feather=5)
        out = _tile_fill_bottom(out, min(h - 18, 675), (0, 638, w, 672), target_h=W_FR_H)
    elif submap_id == 10:
        # sm10 seaside_cliff_peninsula_left (622x681 -> 1077): top corners, Nichol + Elbis, seamless full-width bottom
        _copy_patch(out, (0, 0, 152, 82), (0, 86), feather=4)
        _copy_patch(out, (512, 0, w, 82), (382, 0), feather=4)
        _copy_patch(out, (515, 405, 575, 540), (365, 390), feather=5)
        _copy_patch(out, (450, 505, 512, 628), (338, 505), feather=5)
        out = _tile_fill_bottom(out, min(h - 18, 660), (0, 624, w, 658), target_h=W_FR_H)
    elif submap_id == 11:
        # sm11 ruins_corridor_open_gate (622x1065): completely wipe 3 yellow edge diamonds
        _copy_patch(out, (0, 562, 48, 650), (0, 472), feather=3)
        _copy_patch(out, (578, 562, w, 650), (578, 472), feather=3)
        _copy_patch(out, (578, 900, w, 990), (578, 808), feather=3)
    elif submap_id == 12:
        # sm12 ruins_altar_sanctum (624x1124): top-left diagonal roof notch, yellow cursors, ghosts/actors/hat (zero overlap!)
        _copy_patch(out, (104, 0, 156, 80), (158, 0), feather=3)
        _copy_patch(out, (292, 58, 332, 108), (292, 112), feather=3)
        _copy_patch(out, (58, 502, 88, 558), (58, 445), feather=3)
        _copy_patch(out, (542, 502, 574, 558), (542, 445), feather=3)
        _copy_patch(out, (295, 195, 332, 240), (220, 195), feather=3)
        _copy_patch(out, (262, 272, 314, 338), (200, 352), feather=3)
        _copy_patch(out, (314, 272, 366, 338), (200, 352), feather=3)
        _copy_patch(out, (245, 470, 312, 540), (382, 470), feather=4)
        _copy_patch(out, (312, 470, 385, 540), (382, 470), feather=4)
        _copy_patch(out, (245, 520, 315, 594), (168, 520), feather=4)
        _copy_patch(out, (315, 520, 385, 594), (395, 520), feather=4)
    elif submap_id == 13:
        # sm13 ruins_corridor_sealed_gate (622x1065): sealed gate top + clean sm11 stone corridor floor
        _fill_top_hud_notches(out, cov_world)
        if clean_cache and 11 in clean_cache and clean_cache[11].shape == out.shape:
            sm11_clean = clean_cache[11]
            blend_h = 8
            out[208:] = sm11_clean[208:]
            for k in range(blend_h):
                a = float(k + 1) / float(blend_h + 1)
                out[208 + k] = np.clip(np.round((1.0 - a) * raw_world[208 + k] + a * sm11_clean[208 + k]), 0, 255).astype(np.uint8)
        else:
            _copy_patch(out, (268, 200, 350, 295), (185, 295), feather=4)
    elif submap_id == 14:
        # sm14 dark_forest_west_path (677x1065): Charie on dirt bend
        _copy_patch(out, (220, 365, 285, 475), (290, 365), feather=6)
    elif submap_id == 15:
        # sm15 dark_forest_narrow_clearing (622x1065): source strictly from clean clearing y>=665 so 0 dots remain
        _copy_patch(out, (205, 275, 298, 345), (205, 195), feather=5)
        _copy_patch(out, (315, 275, 415, 345), (315, 195), feather=5)
        _copy_patch(out, (298, 360, 368, 492), (370, 290), feather=5)
        _copy_patch(out, (190, 422, 260, 560), (220, 665), feather=5)
        _copy_patch(out, (255, 462, 345, 600), (220, 665), feather=5)
        _copy_patch(out, (345, 452, 428, 585), (362, 315), feather=5)
        _copy_patch(out, (315, 530, 405, 660), (220, 665), feather=5)
    elif submap_id == 16:
        # sm16 coastal_peninsula_calm_bay (622x1535): blue water top corners + 3 shifted actors
        _copy_patch(out, (0, 0, 155, 86), (160, 0), feather=4)
        _copy_patch(out, (505, 0, w, 86), (385, 0), feather=4)
        _copy_patch(out, (285, 375, 348, 502), (195, 375), feather=5)
        _copy_patch(out, (218, 485, 278, 596), (145, 485), feather=5)
        _copy_patch(out, (335, 450, 398, 596), (415, 450), feather=5)
    elif submap_id == 17:
        # sm17 desert_town_inn_plaza (622x1545): pink girl + bottom-right 3 NPCs
        _copy_patch(out, (405, 588, 458, 682), (330, 588), feather=7)
        _copy_patch(out, (455, 1108, 518, 1292), (315, 1108), feather=8)
        _copy_patch(out, (375, 1170, 435, 1278), (260, 1170), feather=8)
    return out


# ---------------------------------------------------------------------------
# Evaluation (bg_ncc + bg_ssim against reference video frames)
# ---------------------------------------------------------------------------

def _masked_ssim(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
    """Compute Wang et al. luminance-contrast-structure SSIM over background pixels."""
    a_g = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY).astype(np.float32)
    b_g = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY).astype(np.float32)
    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2
    mu_a = cv2.GaussianBlur(a_g, (11, 11), 1.5)
    mu_b = cv2.GaussianBlur(b_g, (11, 11), 1.5)
    mu_a2 = mu_a * mu_a
    mu_b2 = mu_b * mu_b
    mu_ab = mu_a * mu_b
    sig_a2 = cv2.GaussianBlur(a_g * a_g, (11, 11), 1.5) - mu_a2
    sig_b2 = cv2.GaussianBlur(b_g * b_g, (11, 11), 1.5) - mu_b2
    sig_ab = cv2.GaussianBlur(a_g * b_g, (11, 11), 1.5) - mu_ab
    num = (2.0 * mu_ab + c1) * (2.0 * sig_ab + c2)
    den = (mu_a2 + mu_b2 + c1) * (sig_a2 + sig_b2 + c2)
    ssim_map = num / (den + 1e-9)
    vals = ssim_map[mask]
    return float(vals.mean()) if vals.size else 0.0


def eval_bg_metrics(
    ren_world_bgr: np.ndarray,
    ref_vid_bgr: np.ndarray,
    is_nd: bool,
) -> dict[str, Any]:
    """Match ref_vid_bgr against rendered world map (scaled to video res) & compute bg_ncc + bg_ssim."""
    rw = int(round(ren_world_bgr.shape[1] * SCALE_V))
    rh = int(round(ren_world_bgr.shape[0] * SCALE_V))
    ren_v = cv2.resize(ren_world_bgr, (rw, rh), interpolation=cv2.INTER_AREA)

    y0_t = 54
    y1_t = (EN_H - 8) if is_nd else (WDLG_V - 8)
    tpl = ref_vid_bgr[y0_t:y1_t, 12:-12]
    pad = 160
    rp = cv2.copyMakeBorder(ren_v, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    res = cv2.matchTemplate(rp, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    rx0 = (loc[0] - pad) - 12
    ry0 = (loc[1] - pad) - y0_t

    fh, fw = ref_vid_bgr.shape[:2]
    crop = np.zeros_like(ref_vid_bgr)
    sx0, sy0 = max(0, rx0), max(0, ry0)
    dx0, dy0 = max(0, -rx0), max(0, -ry0)
    cw_u = min(rw - sx0, fw - dx0)
    ch_u = min(rh - sy0, fh - dy0)
    if cw_u > 0 and ch_u > 0:
        crop[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

    a_band = ref_vid_bgr[y0_t:y1_t, 12:-12].astype(np.float32)
    b_band = crop[y0_t:y1_t, 12:-12].astype(np.float32)
    diff = np.abs(a_band - b_band).mean(axis=2)
    pct = 75.0
    thr = float(np.percentile(diff, pct))
    bg_mask = diff <= thr
    va = a_band[bg_mask]
    vb = b_band[bg_mask]
    va_c = va - va.mean()
    vb_c = vb - vb.mean()
    ncc_bg = float((va_c * vb_c).sum() / (np.linalg.norm(va_c) * np.linalg.norm(vb_c) + 1e-9))
    ssim_bg = _masked_ssim(ref_vid_bgr[y0_t:y1_t, 12:-12], crop[y0_t:y1_t, 12:-12], bg_mask)

    return {
        "full_ncc": round(float(mv), 4),
        "bg_ncc": round(ncc_bg, 4),
        "bg_ssim": round(ssim_bg, 4),
        "cam_world": [round(rx0 * WORLD_SCALE, 1), round(ry0 * WORLD_SCALE, 1)],
        "crop_ren_vid": crop,
        "eval_y_range": [y0_t, y1_t],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build Area 780 custom reconstructed map 29780100.cpk")
    ap.add_argument("--dump-raw", type=Path, default=None, help="Dump raw & cleaned world PNGs for inspection")
    args = ap.parse_args(argv)

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    scenes = list(idx.get("scenes") or [])
    vmeta = next(iter((idx.get("videos") or {}).values()))
    video_path = Path(vmeta["file"])
    if not video_path.is_absolute():
        video_path = ROOT / video_path

    print("[1/5] Single-pass decoding Area 780 segments & dense world-scale pan tracking...", flush=True)
    seg_tracks, std_refs = decode_and_track_segments(video_path, scenes)

    print("[2/5] Compositing 18 submap canvases in 1:1 world space...", flush=True)

    def stitch_single(seg_key: str) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
        pl = build_world_placed(seg_tracks[seg_key])
        bgr, cov, _ = stitch_frames_median(pl)
        bgr, cov = crop_to_cov(bgr, cov)
        return bgr, cov, {"pan_world": seg_tracks[seg_key]["pan_world"]}

    def stitch_aligned(seg_keys: list[str], box_hints: dict[str, tuple[int, int, int, int]] | None = None) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
        anchor_key = seg_keys[0]
        base_pl = build_world_placed(seg_tracks[anchor_key])
        base_bgr, base_cov, (bx, by) = stitch_frames_median(base_pl)
        all_pl = list(base_pl)
        align_info: dict[str, Any] = {}
        for sk in seg_keys[1:]:
            pl = build_world_placed(seg_tracks[sk])
            cb, _, (cx, cy) = stitch_frames_median(pl)
            hint = (box_hints or {}).get(sk)
            mv, ox, oy = match_canvas_offset(base_bgr, cb, box=hint)
            if mv < 0.45:
                merged_bgr, _, (mx, my) = stitch_frames_median(all_pl)
                mv, ox_m, oy_m = match_canvas_offset(merged_bgr, cb, box=hint)
                ox = ox_m + mx - bx
                oy = oy_m + my - by
            # shift pl so its min (cx, cy) aligns at (bx + ox, by + oy)
            dx = (bx + ox) - cx
            dy = (by + oy) - cy
            for fr, vm, px, py in pl:
                all_pl.append((fr, vm, px + dx, py + dy))
            align_info[sk] = {"ncc": round(mv, 4), "offset_world": [dx, dy]}
            print(f"    align {sk} -> {anchor_key}: ncc={mv:.4f} offset_world=({dx}, {dy})", flush=True)
        out_bgr, out_cov, _ = stitch_frames_median(all_pl)
        out_bgr, out_cov = crop_to_cov(out_bgr, out_cov)
        return out_bgr, out_cov, align_info

    # sm00..sm15 raw assembly
    sm_raw: list[tuple[int, str, list[str], list[str], np.ndarray, np.ndarray, dict[str, Any], str]] = []

    c00, v00, a00 = stitch_aligned(["00101_g0", "00101_g1"])
    sm_raw.append((0, "canyon_dead_tree_path", ["397800101"], ["00101_g0", "00101_g1"], c00, v00, a00, "Canyon upper trail with dead trees (397800101 g0+g1)"))

    c01, v01, a01 = stitch_aligned(["00801_g0", "00102_g0"])
    sm_raw.append((1, "canyon_split_grass", ["397800102", "397800801"], ["00801_g0", "00102_g0"], c01, v01, a01, "Canyon split-grass bend (397800102 + 397800801 seg0)"))

    c02, v02, a02 = stitch_single("00103_g0")
    sm_raw.append((2, "canyon_cliff_edge", ["397800103"], ["00103_g0"], c02, v02, a02, "Canyon cliff overlook ledge (397800103 seg0)"))

    c03, v03, a03 = stitch_single("00103_g1")
    sm_raw.append((3, "canyon_cliff_drop", ["397800103"], ["00103_g1"], c03, v03, a03, "Canyon vertical cliff wall fall pan (397800103 seg1)"))

    c04, v04, a04 = stitch_single("00201_g0")
    sm_raw.append((4, "dark_forest_winding_trail", ["397800201"], ["00201_g0"], c04, v04, a04, "Dark forest winding clearing full diagonal pan (397800201)"))

    c05, v05, a05 = stitch_single("00202_g0")
    sm_raw.append((5, "dark_forest_cliff_clearing", ["397800202"], ["00202_g0"], c05, v05, a05, "Dark forest cliff-side clearing horizontal pan (397800202)"))

    c06, v06, a06 = stitch_single("00203_g0")
    sm_raw.append((6, "dark_forest_ridge_wall", ["397800203"], ["00203_g0"], c06, v06, a06, "Dark forest earth ridge wall vertical pan (397800203)"))

    # sm07: Genuine JP surviving indoor room 550220100.cpk sm16 (matches 397800301 & 397800501 at 0.973)
    sm16_bgr, sm16_meta = vst.render_submap_reference(vst.JP_PACK / "550220100.cpk", vst.JP_PACK / "map_common.cpk", target_map_id=16)
    sm16_cov = sm16_bgr.sum(axis=2) > 0
    sm_raw.append((7, "dragons_village_indoor", ["397800301", "397800501"], ["00301_g0", "00501_g0"], sm16_bgr, sm16_cov, {"jp_donor": "550220100.cpk sm16"}, "Dragon's Village indoor room from 550220100.cpk sm16 (397800301 + 397800501)"))

    c08, v08, a08 = stitch_aligned(["00302_g0", "00401_g0", "00401_g1"])
    sm_raw.append((8, "forest_edge_waterfall_cliff", ["397800302", "397800401"], ["00302_g0", "00401_g0", "00401_g1"], c08, v08, a08, "Grassy cliff edge overlooking waterfall & forest (397800302 + 397800401)"))

    c09, v09, a09 = stitch_aligned(["00402_g1", "00402_g0"])
    sm_raw.append((9, "seaside_flower_ridge_right", ["397800402"], ["00402_g1", "00402_g0"], c09, v09, a09, "Seaside rocky ridge east with waterfall (397800402 g0+g1)"))

    c10, v10, a10 = stitch_single("00403_g0")
    sm_raw.append((10, "seaside_cliff_peninsula_left", ["397800403"], ["00403_g0"], c10, v10, a10, "Seaside grassy ledge west with twin waterfalls (397800403)"))

    c11, v11, a11 = stitch_single("00502_g0")
    sm_raw.append((11, "ruins_corridor_open_gate", ["397800502"], ["00502_g0"], c11, v11, a11, "Ancient ruins stone corridor with open northern doorway (397800502)"))

    c12, v12, a12 = stitch_aligned(["00601_g0", "00602_g0", "00601_g1"])
    sm_raw.append((12, "ruins_altar_sanctum", ["397800601", "397800602"], ["00601_g0", "00602_g0", "00601_g1"], c12, v12, a12, "Ancient ruins magic-circle sanctum (397800601 + 397800602 seg0)"))

    c13, v13, a13 = stitch_single("00602_g1")
    sm_raw.append((13, "ruins_corridor_sealed_gate", ["397800602"], ["00602_g1"], c13, v13, a13, "Ancient ruins stone corridor with sealed relief gate (397800602 seg1)"))

    c14, v14, a14 = stitch_single("00701_g0")
    sm_raw.append((14, "dark_forest_west_path", ["397800701"], ["00701_g0"], c14, v14, a14, "Dark forest rocky western clearing (397800701)"))

    c15, v15, a15 = stitch_aligned(["00702_g0", "00703_g0"])
    sm_raw.append((15, "dark_forest_narrow_clearing", ["397800702", "397800703"], ["00702_g0", "00703_g0"], c15, v15, a15, "Dark forest vertical narrow clearing (397800702 + 397800703)"))

    c16, v16, a16 = stitch_single("00801_g1")
    sm_raw.append((16, "coastal_peninsula_calm_bay", ["397800801"], ["00801_g1"], c16, v16, a16, "Coastal grassy path leading to calm bay (397800801 seg1)"))

    c17, v17, a17 = stitch_single("00802_g0")
    sm_raw.append((17, "desert_town_inn_plaza", ["397800802"], ["00802_g0"], c17, v17, a17, "Desert town street with INN sign & wooden stage (397800802)"))

    if args.dump_raw:
        args.dump_raw.mkdir(parents=True, exist_ok=True)
        for mid, slug, _, _, raw_w, _, _, _ in sm_raw:
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_raw.png"), raw_w)

    print("[3/5] Cleaning actors/HUD edges & packing 58x58 tiles with prefix 'c780_mc_'...", flush=True)
    packer = mbc.TileAtlasPacker(prefix="c780_mc", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []
    clean_cache: dict[int, np.ndarray] = {}

    for mid, slug, sids, seg_keys, raw_w, cov_w, align_info, note in sm_raw:
        clean_w = clean_submap_world(mid, raw_w, cov_w, clean_cache=clean_cache)
        clean_cache[mid] = clean_w
        if args.dump_raw:
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_clean.png"), clean_w)

        ww, wh = clean_w.shape[1], clean_w.shape[0]
        full_w = ww + 2 * pad_px
        full_h = wh + 2 * pad_px
        canvas_rgba = np.zeros((full_h, full_w, 4), dtype=np.uint8)
        canvas_rgba[:, :, 3] = 255
        canvas_rgba[pad_px : pad_px + wh, pad_px : pad_px + ww, :3] = cv2.cvtColor(clean_w, cv2.COLOR_BGR2RGB)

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
            "align_info": align_info,
            "note": note,
        })
        print(f"  sm{mid:02d} ({slug:30s}): content={ww}x{wh} tiles={tw:2d}x{th:2d} ({tw*TILE_PX}x{th*TILE_PX}w)", flush=True)

    chips, chip_pngs = packer.export_sheets()
    total_tiles = sum(packer._sheet_counts)
    print(f"  Packed {total_tiles} unique tiles into {len(chips)} reconstructed sheets.", flush=True)

    print("[4/5] Compiling map.bin, packing 29780100.cpk & verifying CriWare integrity...", flush=True)
    first_w = int(submaps_doc[0]["w"])
    first_h = int(submaps_doc[0]["h"])
    map_doc = {
        "version": mbc.DEFAULT_VERSION,
        "start_map": 0,
        "start_x": min(BORDER_TILES + 2, max(0, first_w - 1)),
        "start_y": min(BORDER_TILES + 2, max(0, first_h - 1)),
        "start_dir": 0,
        "unk_h": 0,
        "chips": chips,
        "bgms": mbc.DEFAULT_BGMS,
        "submaps": submaps_doc,
    }

    map_text_lines = "".join(
        f"{120002 + 2 * m['submap_id']},교차하는 운명 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    assert "\r\n" in map_text_lines and "\n" not in map_text_lines.replace("\r\n", "")
    assert not _JP_RE.search(map_text_lines), "Japanese character in map_text!"
    for _, fn in chips:
        assert fn.startswith("c780_mc_"), f"Invalid chip prefix: {fn}"
        assert not _JP_RE.search(fn), f"Japanese char in chip filename: {fn}"

    map_text = install_epilogue(map_doc, chip_pngs, map_text_lines.encode("utf-8"))
    total_entries = 3 + len(chip_pngs)
    map_bin = mbc.compile_map_bin(map_doc)
    reparsed = mbc.parse_map_bin(map_bin)
    assert mbc.compile_map_bin(reparsed) == map_bin, "Compiled map.bin failed roundtrip!"
    tpl_path = mbc._find_map_template_cpk(total_entries, ebc.DEFAULT_JP_PACK)
    tmp_cpk = OUT_CPK.with_suffix(".cpk.tmp")
    mbc.pack_map_cpk(
        tmp_cpk,
        map_bin=map_bin,
        chip_pngs=chip_pngs,
        map_text=map_text,
        map_teller=mbc.DEFAULT_MAP_TELLER,
        template_cpk=tpl_path,
    )
    os.replace(tmp_cpk, OUT_CPK)

    # Verify CriWare CPK unpack, Sorted=1, TOC/ITOC bijection, and valid RGBA PNG sheets
    hdr, _, _ = ebc._cpk_inplace._table(OUT_CPK.read_bytes(), 0)
    raw_cpk = OUT_CPK.read_bytes()
    toc, _, _ = ebc._cpk_inplace._table(raw_cpk, hdr.value(0, "TocOffset"))
    itoc, _, _ = ebc._cpk_inplace._table(raw_cpk, hdr.value(0, "ItocOffset"))
    toc_ids = [toc.value(r, "ID") for r in range(toc.row_count)]
    itoc_ids: list[int] = []
    if itoc.find_column("ID") >= 0 and itoc.find_column("TocIndex") >= 0:
        itoc_pairs = [(itoc.value(r, "ID"), itoc.value(r, "TocIndex")) for r in range(itoc.row_count)]
        bijection_ok = (
            len(itoc_pairs) == toc.row_count
            and all(0 <= ti < toc.row_count and toc_ids[ti] == fid for fid, ti in itoc_pairs)
            and len({ti for _, ti in itoc_pairs}) == toc.row_count
            and len({fid for fid, _ in itoc_pairs}) == toc.row_count
        )
    else:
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

    cpk_obj = _cpk.load(str(OUT_CPK))
    unpacked_entries = {e.filename: cpk_obj.file_bytes(i) for i, e in enumerate(cpk_obj.file_infos())}
    assert "map.bin" in unpacked_entries, "map.bin missing after CPK unpack"
    parsed_unpacked = mbc.parse_map_bin(unpacked_entries["map.bin"])
    epilogue = verify_epilogue(parsed_unpacked, unpacked_entries)
    chip_png_stats: list[dict[str, Any]] = []
    for _, chip_name in parsed_unpacked["chips"]:
        png_name = chip_name + ("" if chip_name.endswith(".png") else ".png")
        assert png_name in unpacked_entries, f"Missing {png_name} in unpacked CPK!"
        arr = cv2.imdecode(np.frombuffer(unpacked_entries[png_name], np.uint8), cv2.IMREAD_UNCHANGED)
        assert arr is not None and arr.ndim == 3 and arr.shape[2] == 4, f"Invalid RGBA shape for {png_name}"
        nz_alpha = int((arr[:, :, 3] > 0).sum())
        assert nz_alpha > 0, f"Zero alpha in {png_name}"
        chip_png_stats.append({"file": png_name, "shape": [int(arr.shape[1]), int(arr.shape[0])], "nonzero_alpha_px": nz_alpha})

    print(
        f"  Wrote {OUT_CPK} ({OUT_CPK.stat().st_size:,} B) | tpl={tpl_path.name} | "
        f"chips={len(chip_png_stats)} | Sorted=1:{sorted_ok} | Bijection:{bijection_ok}",
        flush=True,
    )

    print("[5/5] Verifying all 18 custom submaps & 2 surviving standard scenes + rendering proof sheet...", flush=True)
    proof_rows: list[np.ndarray] = []
    scene_assignments: dict[str, dict[str, Any]] = {}
    all_bg_nccs: list[float] = []
    all_bg_ssims: list[float] = []

    for m_meta in submaps_meta:
        mid = int(m_meta["submap_id"])
        slug = m_meta["slug"]
        rendered_bgr, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        seg_scores: dict[str, Any] = {}
        prim_ref: np.ndarray | None = None
        prim_crop: np.ndarray | None = None
        prim_sk = m_meta["segments"][0]

        for sk in m_meta["segments"]:
            tr = seg_tracks[sk]
            ev = eval_bg_metrics(rendered_bgr, tr["ref_fr_vid"], tr["ref_nd"])
            if prim_ref is None:
                prim_ref = tr["ref_fr_vid"]
                prim_crop = ev["crop_ren_vid"]
                prim_sk = sk
            seg_scores[sk] = {
                "scene_id": f"3978{sk[:5]}",
                "full_ncc": ev["full_ncc"],
                "bg_ncc": ev["bg_ncc"],
                "bg_ssim": ev["bg_ssim"],
                "cam_world": ev["cam_world"],
                "pan_world": tr["pan_world"],
            }
            all_bg_nccs.append(ev["bg_ncc"])
            all_bg_ssims.append(ev["bg_ssim"])

            sid = f"3978{sk[:5]}"
            sc_entry = scene_assignments.setdefault(sid, {
                "scene_id": sid,
                "map_type": "custom",
                "map_id": 297801,
                "cpk": "29780100.cpk",
                "segments": [],
            })
            sc_entry["segments"].append({
                "segment": sk,
                "submap_id": mid,
                "slug": slug,
                "bg_ncc": ev["bg_ncc"],
                "bg_ssim": ev["bg_ssim"],
                "full_ncc": ev["full_ncc"],
                "pan_world": tr["pan_world"],
            })

        m_meta["verify"] = {
            "min_bg_ncc": min(v["bg_ncc"] for v in seg_scores.values()),
            "avg_bg_ncc": round(sum(v["bg_ncc"] for v in seg_scores.values()) / len(seg_scores), 4),
            "min_bg_ssim": min(v["bg_ssim"] for v in seg_scores.values()),
            "avg_bg_ssim": round(sum(v["bg_ssim"] for v in seg_scores.values()) / len(seg_scores), 4),
            "world_size": [int(rmeta["world_w"]), int(rmeta["world_h"])],
            "segment_scores": seg_scores,
        }
        print(
            f"  sm{mid:02d} ({slug:30s}): bg_ncc={m_meta['verify']['min_bg_ncc']:.4f}..{m_meta['verify']['avg_bg_ncc']:.4f} "
            f"bg_ssim={m_meta['verify']['min_bg_ssim']:.4f}",
            flush=True,
        )

        # Render compact side-by-side row: Original Ref | Reconstructed Crop | Full Submap Overview
        assert prim_ref is not None and prim_crop is not None
        th_p, tw_p = 310, 182
        orig_s = cv2.resize(prim_ref, (tw_p, th_p), interpolation=cv2.INTER_AREA)
        ren_s = cv2.resize(prim_crop, (tw_p, th_p), interpolation=cv2.INTER_AREA)
        ov_src = rendered_bgr[pad_px : rendered_bgr.shape[0] - pad_px, pad_px : rendered_bgr.shape[1] - pad_px]
        ov_pw = 460
        sc_ov = min((th_p - 28) / max(1, ov_src.shape[0]), (ov_pw - 12) / max(1, ov_src.shape[1]))
        ow, oh = max(40, int(round(ov_src.shape[1] * sc_ov))), max(40, int(round(ov_src.shape[0] * sc_ov)))
        ov_s = cv2.resize(ov_src, (ow, oh), interpolation=cv2.INTER_AREA)
        ov_pad = np.zeros((th_p, ov_pw, 3), dtype=np.uint8)
        y_off = 26 + (th_p - 26 - oh) // 2
        x_off = (ov_pw - ow) // 2
        ov_pad[y_off : y_off + oh, x_off : x_off + ow] = ov_s

        row = np.hstack([orig_s, ren_s, ov_pad])
        row[:26, :] = (row[:26, :].astype(np.uint16) // 3).astype(np.uint8)
        pw_r = seg_scores[prim_sk]["pan_world"]
        cv2.putText(row, f"sm{mid:02d} {slug[:12]} ({prim_sk[-5:]})", (4, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            row,
            f"NCC={seg_scores[prim_sk]['bg_ncc']:.4f} SSIM={seg_scores[prim_sk]['bg_ssim']:.4f}",
            (tw_p + 4, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.35,
            (80, 255, 80) if m_meta["verify"]["min_bg_ncc"] >= 0.985 else (0, 165, 255),
            1,
            cv2.LINE_AA,
        )
        sids_lbl = ",".join(s[-3:] for s in m_meta["scenes"])
        cv2.putText(
            row,
            f"scenes=[{sids_lbl}] {m_meta['world_w']}x{m_meta['world_h']}w pan=[{pw_r[0]}..{pw_r[1]},{pw_r[2]}..{pw_r[3]}]",
            (2 * tw_p + 6, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.35,
            (235, 235, 235),
            1,
            cv2.LINE_AA,
        )
        proof_rows.append(row)

    # Arrange 16 proof rows cleanly into an 8x2 grid (side-by-side columns) for sharp readability
    if len(proof_rows) % 2 == 1:
        proof_rows.append(np.zeros_like(proof_rows[0]))
    half = len(proof_rows) // 2
    grid_rows = []
    sep = np.full((proof_rows[0].shape[0], 8, 3), 40, dtype=np.uint8)
    for i in range(half):
        grid_rows.append(np.hstack([proof_rows[i], sep, proof_rows[i + half]]))
    sheet = np.vstack(grid_rows)
    _atomic_write_png(OUT_PROOF, sheet)
    print(f"  Saved {OUT_PROOF} ({sheet.shape[1]}x{sheet.shape[0]})", flush=True)

    # Verify surviving standard map scenes: 397800803 -> 550220100 sm01, 397800804 -> 550450100 sm00
    std_verify_specs = [
        ("397800803", 502201, "550220100.cpk", 1, "Dragon's Village Plaza (standard map 502201)"),
        ("397800804", 504501, "550450100.cpk", 0, "Madam's Manor Grand Hall (standard map 504501)"),
    ]
    for sid, map_id, cpk_name, sm_idx, desc in std_verify_specs:
        ref_fr, ref_nd = std_refs[sid]
        std_bgr, std_meta = vst.render_submap_reference(vst.JP_PACK / cpk_name, vst.JP_PACK / "map_common.cpk", target_map_id=sm_idx)
        ev = eval_bg_metrics(std_bgr, ref_fr, ref_nd)
        scene_assignments[sid] = {
            "scene_id": sid,
            "map_type": "custom",
            "map_id": 297801,
            "cpk": OUT_CPK.name,
            "submap_id": 18 if sid == "397800803" else 19,
            "source": {"map_id": map_id, "cpk": cpk_name, "submap_id": sm_idx},
            "bg_ncc": ev["bg_ncc"],
            "bg_ssim": ev["bg_ssim"],
            "full_ncc": ev["full_ncc"],
            "world_size": [int(std_meta["world_w"]), int(std_meta["world_h"])],
            "cam_world": ev["cam_world"],
            "description": desc,
        }
        print(f"  [STD] {sid} -> {cpk_name} sm{sm_idx:02d} (map_id={map_id}): bg_ncc={ev['bg_ncc']:.4f} bg_ssim={ev['bg_ssim']:.4f}", flush=True)

    # Integrate 30fps event summary if available
    events_summary = None
    if EVENTS_SUMMARY_JSON.is_file():
        events_summary = json.loads(EVENTS_SUMMARY_JSON.read_text(encoding="utf-8"))

    ev_by_sid = {str(s["scene_id"]): s for s in (events_summary.get("scenes") if events_summary else [])}
    scenes_report: list[dict[str, Any]] = []
    for sc in scenes:
        sid = str(sc["scene_id"])
        sa = scene_assignments.get(sid)
        ev_s = ev_by_sid.get(sid)
        # BGM summary
        bgm_segs = sc.get("bgm_segments") or []
        if sid == "397800804":
            primary_bgm = 400308
            bgm_note = "Muted EN source after ~2312s; resolved 400308 (la308_dungeon_way1.acb) via F_MISSION_MST 7800807 & Stage 8 continuity"
        elif bgm_segs:
            best_b = max(bgm_segs, key=lambda x: (not bool(x.get("low_confidence")), float(x.get("end_sec", 0.0)) - float(x.get("start_sec", 0.0))))
            primary_bgm = int(best_b["bgm_id"])
            bgm_note = "audio_spectrum_match"
        else:
            decl = sc.get("declared_bgm_ids") or []
            primary_bgm = int(decl[0]) if decl else None
            bgm_note = "declared_bgm_ids"

        scenes_report.append({
            "scene_id": sid,
            "stage": sc["stage"],
            "mission_id": sc["mission_id"],
            "map_assignment": sa,
            "primary_bgm_id": primary_bgm,
            "bgm_note": bgm_note,
            "events_30fps_counts": ev_s["counts"] if ev_s else None,
            "strict_window_check": ev_s["strict_window_check"] if ev_s else None,
        })

    summary_doc = {
        "schema_version": "1.0",
        "area_id": 780,
        "area_name_ko": "교차하는 운명",
        "area_name_en": "Where Destinies Intersect",
        "custom_cpk": {
            "path": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
            "size_bytes": OUT_CPK.stat().st_size,
            "chip_prefix": "c780_",
            "reconstructed_tile_prefix": "c780_mc_",
            "unique_tile_count": total_tiles,
            "mapchip_sheet_count": len(chips),
            "chip_sheets": chip_png_stats,
            "template_cpk": tpl_path.name,
            "cpk_toc_sorted": bool(sorted_ok),
            "cpk_itoc_bijection": bool(bijection_ok),
        "submap_count": len(submaps_doc),
            "median_bg_ncc": round(float(np.median(all_bg_nccs)), 4),
            "median_bg_ssim": round(float(np.median(all_bg_ssims)), 4),
            "min_bg_ncc": round(min(all_bg_nccs), 4),
            "min_bg_ssim": round(min(all_bg_ssims), 4),
        },
        "scene_map_overrides_required": {},
        "epilogue_maps": epilogue,
        "anomalies": [
            {
                "id": "7800807_standard_vs_custom_verification",
                "detail": (
                    "7800807 uses the inn (sm17), Dragon's Village (sm18), and the manor (sm19) "
                    "on 297801. Only story actors are active in the two imported locations."
                ),
            },
            {
                "id": "397800804_muted_audio",
                "detail": (
                    "EN source video is muted after ~2312s (397800804 window 2317..2344s contains only 2 tiny UI blips). "
                    "BGM 400308 (la308_dungeon_way1.acb) is verified via F_MISSION_MST 7800807 and adjacent Stage 8 scenes."
                ),
            },
            {
                "id": "397800301_501_shared_std_interior",
                "detail": (
                    "397800301 and 397800501 match surviving standard map 550220100.cpk sm16 (bg_ncc=0.973), "
                    "even though missions 7800301 & 7800501 declare only 297801; clean sm16 room embedded into 29780100.cpk sm07."
                ),
            },
        ],
        "submaps": submaps_meta,
        "scenes": scenes_report,
        "events_30fps_oow_violations": events_summary.get("oow_violations") if events_summary else None,
        "elapsed_sec": round(time.time() - t0, 2),
    }
    _atomic_write_json(OUT_SUMMARY, summary_doc)
    print(
        f"Done in {time.time() - t0:.1f}s | median bg_ncc={summary_doc['custom_cpk']['median_bg_ncc']:.4f} "
        f"| median bg_ssim={summary_doc['custom_cpk']['median_bg_ssim']:.4f}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
