#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29765100.cpk (12 submaps) for Area 765.

Area 765 (군간의 지보 / グンガンの至宝 / Pride of Gungan · 20 scenes across Stages 1-8):
  - 8 scenes use verified surviving standard maps (bg_ncc 0.940..0.990):
      * 397650101, 397650804 -> 550320200.cpk sm6 (map_id=503202, Gungan village treehouse)
      * 397650301            -> 550320200.cpk sm0 (map_id=503202, Giant tree trunk walkway)
      * 397650401            -> 550320200.cpk sm5 (map_id=503202, Gungan Elder council room)
      * 397650201            -> 550310300.cpk sm1 (map_id=503103, Nocturnal purple forest path)
      * 397650202            -> 550310300.cpk sm11 (map_id=503103, Nocturnal forest clearing)
      * 397650203            -> 550310300.cpk sm12 (map_id=503103, Nocturnal forest trail)
      * 397650302            -> 550310200.cpk sm0 (map_id=503102, Vine-covered tree hollow)
  - 12 scenes (14 segments, including 397650402 whose declared 503103 has no matching
    submap in 550310300.cpk or any 5503*00.cpk) use custom map 29765100.cpk (map_id=297651),
    clustered into 12 unified panoramic submaps:
      sm00 gungan_sky_cliff_overlook   : 397650102 + 397650103 (horizontal pan, banner-masked)
      sm01 giant_branch_canopy_bridge  : 397650402
      sm02 mossy_forest_log_clearing   : 397650501
      sm03 ruined_temple_outer_courtyd : 397650502 (vertical pan)
      sm04 dark_ruins_antechamber      : 397650601
      sm05 cross_pedestal_ruins_hall   : 397650602 (H-shaped multi-room pan, zero-drift anchored)
      sm06 twin_column_ruins_chamber   : 397650701
      sm07 four_torch_ruins_corridor   : 397650702
      sm08 inner_sanctum_torch_walkway : 397650801 (horizontal pan)
      sm09 boss_antechamber_stairs     : 397650802 (s0 + s2, vertical pan)
      sm10 boss_altar_corrupted        : 397650802 (s1, boss cleaned & bottom filled from sm11)
      sm11 sanctum_orb_altar_bridge    : 397650803 (vertical pan over chasm to lower bridge)

Outputs:
  - build/out/story_reconstruct/765/29765100.cpk (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/765/29765100_proof.png (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/765/map_and_sprite_match.json (atomic .tmp -> os.replace)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_29765100_cpk.py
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
from cricodecs import cpk as _cpk  # noqa: E402

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "765"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
OUT_CPK = OUT_DIR / "29765100.cpk"
OUT_PROOF = OUT_DIR / "29765100_proof.png"
OUT_MANIFEST = OUT_DIR / "map_and_sprite_match.json"

JP_CROP_X = (657, 1263)
JP_CROP_Y = (18, 1062)
JP_W = JP_CROP_X[1] - JP_CROP_X[0]  # 606
JP_H = JP_CROP_Y[1] - JP_CROP_Y[0]  # 1044
WORLD_VIEW_W = 640.0
SCALE_V = JP_W / WORLD_VIEW_W       # 0.946875
WORLD_SCALE = WORLD_VIEW_W / JP_W   # 1.05610561...
TILE_PX = mbc.TILE_PX               # 58
BORDER_TILES = 4                    # 232 world px black border on all 4 sides
DLG_TOP_Y = 665                     # JP dialogue border starts at y=672 in cropped 1044p frame

_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")


# ---------------------------------------------------------------------------
# 1. Single-pass frame sampling, pan tracking, and masked median stitching
# ---------------------------------------------------------------------------

def is_dialogue_open(fr: np.ndarray) -> bool:
    """Detect the blue dialogue panel strictly so pure-black map void isn't misclassified."""
    box = fr[720:980, 40:-40]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    return (b > r + 15.0) and (b > 25.0)


def read_ranges_single_pass(
    video_path: Path,
    range_specs: list[tuple[str, int, int, int, bool, bool]],
    ref_requests: dict[str, int],
) -> tuple[dict[str, list[tuple[int, np.ndarray, bool]]], dict[str, np.ndarray]]:
    """Read all scene frame ranges + reference frames in one forward pass."""
    cap = cv2.VideoCapture(str(video_path))
    out: dict[str, list[tuple[int, np.ndarray, bool]]] = {k: [] for k, *_ in range_specs}
    refs: dict[str, np.ndarray] = {}

    ref_by_frame: dict[int, list[str]] = {}
    for rk, rfi in ref_requests.items():
        ref_by_frame.setdefault(int(rfi), []).append(rk)

    def crop_jp(fr: np.ndarray) -> np.ndarray:
        return fr[JP_CROP_Y[0] : JP_CROP_Y[1], JP_CROP_X[0] : JP_CROP_X[1]].copy()

    specs = sorted(range_specs, key=lambda x: x[1])
    cur_f = 0
    for key, f0, f1, stride, dark_ok, wide_ok in specs:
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
                    cr = crop_jp(fr)
                    if need_ref:
                        for rk in ref_by_frame[cur_f]:
                            refs[rk] = cr.copy()
                    if need_sample:
                        band = cr[60:640, 20:-20]
                        m = float(band.mean())
                        p95 = float(np.percentile(band, 95))
                        ok_luma = (p95 >= 18.0 and m <= 200.0) if dark_ok else (16.0 <= m <= 200.0)
                        if ok_luma:
                            raw.append((cur_f, cr, not is_dialogue_open(cr), m))
            cur_f += 1
        if raw:
            med_m = float(np.median([x[3] for x in raw]))
            tight = [(fnum, c, nd) for fnum, c, nd, m in raw if 0.90 * med_m <= m <= 1.12 * med_m]
            if (not wide_ok) or len(tight) >= max(5, int(len(raw) * 0.65)):
                out[key] = tight
            else:
                out[key] = [(fnum, c, nd) for fnum, c, nd, _ in raw]

    for rk, rfi in sorted(ref_requests.items(), key=lambda kv: kv[1]):
        if rk not in refs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(rfi))
            ok, fr = cap.read()
            assert ok, f"Failed to read ref frame {rk} @ {rfi}"
            refs[rk] = crop_jp(fr)

    cap.release()
    return out, refs


def make_valid_mask(
    nodlg: bool,
    top_trim: int = 5,
    side_trim: int = 4,
    bot_trim: int = 6,
    banner_mask: bool = False,
) -> np.ndarray:
    vm = np.zeros((JP_H, JP_W), dtype=bool)
    ye = (JP_H - bot_trim) if nodlg else DLG_TOP_Y
    vm[top_trim:ye, side_trim : JP_W - side_trim] = True
    if banner_mask:
        vm[375:605, :] = False
    return vm


def track_camera_shifts(
    frs: list[tuple[int, np.ndarray, bool]],
    tpl_box: tuple[int, int, int, int] = (110, 480, 100, JP_W - 100),
    pad: int = 110,
    update_step: int = 4,
    lock_x: bool = False,
    lock_y: bool = False,
    mv_thresh: float = 0.45,
) -> list[tuple[int, int]]:
    """Track cumulative (cx, cy) pan shifts across frames."""
    if not frs:
        return []
    y0, y1, x0, x1 = tpl_box
    ref = frs[0][1]
    prev = frs[0][1]
    rx = ry = 0
    shifts: list[tuple[int, int]] = [(0, 0)]
    for _, fr, _ in frs[1:]:
        if float(cv2.absdiff(fr[y0:y1, x0:x1], prev[y0:y1, x0:x1]).mean()) < 0.8:
            shifts.append(shifts[-1])
            prev = fr
            continue
        tpl = ref[y0:y1, x0:x1]
        sx0 = x0 if lock_x else max(0, x0 - pad)
        sx1 = x1 if lock_x else min(JP_W, x1 + pad)
        sy0 = y0 if lock_y else max(0, y0 - pad)
        sy1 = y1 if lock_y else min(DLG_TOP_Y - 5, y1 + pad)
        res = cv2.matchTemplate(fr[sy0:sy1, sx0:sx1], tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv > mv_thresh:
            dx = 0 if lock_x else (x0 - (sx0 + loc[0]))
            dy = 0 if lock_y else (y0 - (sy0 + loc[1]))
            cx, cy = rx + dx, ry + dy
            shifts.append((cx, cy))
            if abs(dx) >= update_step or abs(dy) >= update_step:
                ref = fr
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
    max_nd: int = 40,
    max_dl: int = 28,
    banner_range: tuple[int, int] | None = None,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    if not frs:
        return []
    min_x = min(s[0] for s in shifts)
    min_y = min(s[1] for s in shifts)
    buckets: dict[tuple[int, int, bool], int] = {}
    nd_i: list[int] = []
    dl_i: list[int] = []
    for i, ((_fn, _fr, nd), (cx, cy)) in enumerate(zip(frs, shifts)):
        bk = (cx // 10, cy // 10, nd)
        if bk not in buckets:
            buckets[bk] = i
        (nd_i if nd else dl_i).append(i)
    chosen: set[int] = set(buckets.values())
    if len(nd_i) > max_nd:
        chosen.update(int(nd_i[k]) for k in np.linspace(0, len(nd_i) - 1, max_nd, dtype=int))
    else:
        chosen.update(nd_i)
    if len(dl_i) > max_dl:
        chosen.update(int(dl_i[k]) for k in np.linspace(0, len(dl_i) - 1, max_dl, dtype=int))
    else:
        chosen.update(dl_i)

    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    for i in sorted(chosen):
        fnum, fr, nd = frs[i]
        cx, cy = shifts[i]
        bmask = (banner_range[0] <= fnum <= banner_range[1]) if banner_range else False
        placed.append(
            (fr, make_valid_mask(nd, banner_mask=bmask), ox_base + (cx - min_x), oy_base + (cy - min_y))
        )
    return placed


def stitch_frames_median(
    placed_frames: list[tuple[np.ndarray, np.ndarray, int, int]],
    max_frames: int = 110,
) -> tuple[np.ndarray, tuple[int, int]]:
    """Fast per-pixel masked median across placed (bgr, valid_mask, ox, oy) frames."""
    if len(placed_frames) > max_frames:
        idxs = np.linspace(0, len(placed_frames) - 1, max_frames, dtype=int)
        placed_frames = [placed_frames[int(i)] for i in idxs]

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
    stripe = 32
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


def stitch_602_zero_drift(frs602: list[tuple[int, np.ndarray, bool]]) -> np.ndarray:
    """Anchor-locked, locally refined stitch for 397650602's H-shaped ruins hall."""
    def sub_by_f(fa: int, fb: int) -> list[tuple[int, np.ndarray, bool]]:
        return [x for x in frs602 if fa <= x[0] <= fb]

    # Segment 1: Right-to-Center start (lock Y=0 during horizontal pan 59722..60050)
    f_r = sub_by_f(59722, 60050)
    sh_r = track_camera_shifts(f_r, tpl_box=(140, 440, 120, JP_W - 120), pad=110, update_step=3, lock_y=True)
    p_r = build_pan_placed(f_r, sh_r, max_nd=20, max_dl=12)

    # Segment 2: Center cross-pedestal room + closed door (60020..61580)
    f_c = sub_by_f(60020, 61580)
    sh_c = track_camera_shifts(f_c, tpl_box=(140, 440, 120, JP_W - 120), pad=110, update_step=3)
    p_c = build_pan_placed(f_c, sh_c, max_nd=25, max_dl=15)
    c_r, (rx0, ry0) = stitch_frames_median(p_r)
    c_c_tmp, (cx0_t, cy0_t) = stitch_frames_median(p_c)
    # Match first frame of f_c against c_r
    _, mvr, _, locr = cv2.minMaxLoc(cv2.matchTemplate(c_r, f_c[0][1][100:500, 80:-80], cv2.TM_CCOEFF_NORMED))
    ox_c = rx0 + (locr[0] - 80) - (sh_c[0][0] - min(s[0] for s in sh_c))
    oy_c = ry0 + (locr[1] - 100) - (sh_c[0][1] - min(s[1] for s in sh_c))
    print(f"  602 C<-R lock: ncc={mvr:.4f} offset=({ox_c},{oy_c})", flush=True)
    p_c = [(fr, vm, ox + ox_c, oy + oy_c) for fr, vm, ox, oy in p_c]

    # Segment 3: Center -> Left 4-pillar room (61540..61940)
    f_cl = sub_by_f(61540, 61940)
    sh_cl = track_camera_shifts(f_cl, tpl_box=(140, 440, 120, JP_W - 120), pad=110, update_step=3, lock_y=True)
    p_cl = build_pan_placed(f_cl, sh_cl, max_nd=18, max_dl=10)

    # Segment 4: Left 4-pillar room + upper vertical corridor (62400..63470)
    f_l2 = sub_by_f(62400, 63470)
    sh_l2 = track_camera_shifts(f_l2, tpl_box=(140, 440, 120, JP_W - 120), pad=110, update_step=3)
    p_l2 = build_pan_placed(f_l2, sh_l2, max_nd=25, max_dl=15)

    # Segment 5: Upper-left diagonal return to Center (63430..63720)
    f_l2c = sub_by_f(63430, 63720)
    sh_l2c = track_camera_shifts(f_l2c, tpl_box=(140, 440, 120, JP_W - 120), pad=120, update_step=3)
    p_l2c = build_pan_placed(f_l2c, sh_l2c, max_nd=18, max_dl=10)

    # Segment 6: Center -> East 2-torch corridor -> East cross room (66550..67350)
    f_ce = sub_by_f(66550, 67350)
    sh_ce = track_camera_shifts(f_ce, tpl_box=(140, 440, 120, JP_W - 120), pad=110, update_step=3, lock_y=True)
    p_ce = build_pan_placed(f_ce, sh_ce, max_nd=22, max_dl=12)

    # Segment 7: Left-bottom corridor -> Center (67600..68328)
    f_lb = sub_by_f(67600, 68328)
    sh_lb = track_camera_shifts(f_lb, tpl_box=(140, 440, 120, JP_W - 120), pad=110, update_step=3)
    p_lb = build_pan_placed(f_lb, sh_lb, max_nd=22, max_dl=12)

    all_placed = list(p_r) + list(p_c)
    mosaic, (mx0, my0) = stitch_frames_median(all_placed, max_frames=85)

    def lock_and_add(tag: str, sub: list[tuple[int, np.ndarray, bool]], shs: list[tuple[int, int]], psub: list[tuple[np.ndarray, np.ndarray, int, int]]) -> None:
        nonlocal mosaic, mx0, my0
        min_sx = min(s[0] for s in shs)
        min_sy = min(s[1] for s in shs)
        best_mv = -1.0
        best_off = (0, 0)
        for idx_probe in (0, len(sub) // 3, (2 * len(sub)) // 3, len(sub) - 1):
            frp = sub[idx_probe][1]
            res = cv2.matchTemplate(mosaic, frp[100:500, 80:-80], cv2.TM_CCOEFF_NORMED)
            _, mv_p, _, loc_p = cv2.minMaxLoc(res)
            if mv_p > best_mv:
                best_mv = float(mv_p)
                px_i = shs[idx_probe][0] - min_sx
                py_i = shs[idx_probe][1] - min_sy
                best_off = ((loc_p[0] - 80) - px_i + mx0, (loc_p[1] - 100) - py_i + my0)
        print(f"  602 {tag:4s} lock: ncc={best_mv:.4f} offset={best_off}", flush=True)
        # Refine each frame locally within +-24px against mosaic if it overlaps well
        refined: list[tuple[np.ndarray, np.ndarray, int, int]] = []
        mh, mw = mosaic.shape[:2]
        for fr, vm, ox, oy in psub:
            gx = ox + best_off[0] - mx0
            gy = oy + best_off[1] - my0
            sx0 = max(0, gx + 80 - 24)
            sy0 = max(0, gy + 100 - 24)
            sx1 = min(mw, gx + JP_W - 80 + 24)
            sy1 = min(mh, gy + 500 + 24)
            tpl = fr[100:500, 80:-80]
            if sx1 - sx0 >= tpl.shape[1] and sy1 - sy0 >= tpl.shape[0]:
                res = cv2.matchTemplate(mosaic[sy0:sy1, sx0:sx1], tpl, cv2.TM_CCOEFF_NORMED)
                _, mv_f, _, loc_f = cv2.minMaxLoc(res)
                if mv_f >= 0.78:
                    rx = (sx0 + loc_f[0] - 80) + mx0
                    ry = (sy0 + loc_f[1] - 100) + my0
                    refined.append((fr, vm, rx, ry))
                    continue
            refined.append((fr, vm, ox + best_off[0], oy + best_off[1]))
        all_placed.extend(refined)
        mosaic, (mx0, my0) = stitch_frames_median(all_placed, max_frames=105)

    lock_and_add("CL",  f_cl,  sh_cl,  p_cl)
    lock_and_add("L2",  f_l2,  sh_l2,  p_l2)
    lock_and_add("L2C", f_l2c, sh_l2c, p_l2c)
    lock_and_add("CE",  f_ce,  sh_ce,  p_ce)
    lock_and_add("LB",  f_lb,  sh_lb,  p_lb)
    return mosaic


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
        wy[:feather] = ramp
        wy[-feather:] = ramp[::-1]
        wx[:feather] = ramp
        wx[-feather:] = ramp[::-1]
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


def _stamp_periodic_tile(
    img: np.ndarray,
    dst_xyxy: tuple[int, int, int, int],
    tile_origin: tuple[int, int],
    period: int = 58,
    feather: int = 4,
) -> None:
    h, w = img.shape[:2]
    tx0, ty0 = tile_origin
    tile = img[ty0 : ty0 + period, tx0 : tx0 + period].copy()
    x0, y0, x1, y1 = max(0, dst_xyxy[0]), max(0, dst_xyxy[1]), min(w, dst_xyxy[2]), min(h, dst_xyxy[3])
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


def _fill_border_margins(out: np.ndarray) -> None:
    """Fill 4-6px edge trim margins seamlessly."""
    h, w = out.shape[:2]
    col_m = out[h // 4 : (3 * h) // 4, :].mean(axis=(0, 2))
    valid_x = np.where(col_m >= 1.5)[0]
    if len(valid_x) > 0:
        lx, rx = int(valid_x[0]), int(valid_x[-1])
        if 0 < lx < 20:
            out[:, :lx] = out[:, lx : lx + 1]
        if w - 20 < rx < w - 1:
            out[:, rx + 1 :] = out[:, rx : rx + 1]

    row_m = out[:, w // 4 : (3 * w) // 4].mean(axis=(1, 2))
    valid_y = np.where(row_m >= 1.5)[0]
    if len(valid_y) > 0:
        ty = int(valid_y[0])
        if 0 < ty < 30 and ty + ty <= h:
            out[:ty, :] = cv2.flip(out[ty : ty + ty, :], 0)
        by = int(valid_y[-1])
        if h - 25 < by < h - 1 and by - (h - 1 - by) >= 0:
            rem = h - 1 - by
            out[by + 1 :, :] = cv2.flip(out[by - rem + 1 : by + 1, :], 0)


def clean_submap_world(
    submap_id: int,
    world_bgr: np.ndarray,
    extra_worlds: dict[int, np.ndarray] | None = None,
    en_cliff_world: np.ndarray | None = None,
) -> np.ndarray:
    """Clean borders, remove residual static actors, and extend dialogue-covered bottoms."""
    out = world_bgr.copy()
    _fill_border_margins(out)
    h, w = out.shape[:2]

    if submap_id == 0:
        # gungan_sky_cliff_overlook (102 + 103): fill left banner hole & dark smudge using EN f=2446..2454
        if en_cliff_world is not None:
            _, mv_e, _, loc_e = cv2.minMaxLoc(
                cv2.matchTemplate(out, en_cliff_world[650:1050, 40:-40], cv2.TM_CCOEFF_NORMED)
            )
            ox_e, oy_e = int(loc_e[0] - 40), int(loc_e[1] - 650)
            print(f"  sm00<-EN f=2448 align: ncc={mv_e:.4f} offset=({ox_e},{oy_e})", flush=True)
            if mv_e > 0.65:
                ew = en_cliff_world.shape[1]
                eh = en_cliff_world.shape[0]
                y0 = max(386, oy_e)
                y1 = min(h, oy_e + eh, 668)
                x0 = max(0, ox_e)
                x1 = min(w, ox_e + ew, 649)
                jp_g = out[670:740, max(x0, 60):min(x1, 440)].astype(np.float32).mean(axis=(0, 1))
                en_g = en_cliff_world[670 - oy_e : 740 - oy_e, max(x0, 60) - ox_e : min(x1, 440) - ox_e].astype(np.float32).mean(axis=(0, 1))
                gain = jp_g / np.maximum(en_g, 1.0)
                en_sub = np.clip(
                    en_cliff_world[y0 - oy_e : y1 - oy_e, x0 - ox_e : x1 - ox_e].astype(np.float32) * gain,
                    0,
                    255,
                ).astype(np.uint8)
                # Preserve JP light-blue sky outside the left tree silhouette (x=100..325)
                sky_row = out[382:383, x0:x1].copy()
                xs_abs = np.arange(x0, x1)
                for yy in range(y0, min(y1, 452)):
                    en_row = en_sub[yy - y0]
                    is_tree = (xs_abs >= 100) & (xs_abs <= 325) & (en_row.mean(axis=1) < 120)
                    row_out = sky_row[0].copy()
                    row_out[is_tree] = en_row[is_tree]
                    out[yy, x0:x1] = row_out
                if y1 > 452:
                    out[452:y1, x0:x1] = en_sub[452 - y0 : y1 - y0]
                if x0 > 0:
                    out[y0:y1, :x0] = out[y0:y1, x0 : x0 + 1]
                # Soft feather right & bottom edges into existing JP grass
                fw = min(35, x1 - x0)
                fh = min(20, y1 - y0)
                if fw > 2:
                    ax = np.linspace(1.0, 0.0, fw, dtype=np.float32)[None, :, None]
                    out[y0:y1, x1 - fw : x1] = np.clip(
                        out[y0:y1, x1 - fw : x1].astype(np.float32) * ax
                        + world_bgr[y0:y1, x1 - fw : x1].astype(np.float32) * (1.0 - ax),
                        0,
                        255,
                    ).astype(np.uint8)
                if fh > 2:
                    ay = np.linspace(1.0, 0.0, fh, dtype=np.float32)[:, None, None]
                    out[y1 - fh : y1, x0:x1] = np.clip(
                        out[y1 - fh : y1, x0:x1].astype(np.float32) * ay
                        + world_bgr[y1 - fh : y1, x0:x1].astype(np.float32) * (1.0 - ay),
                        0,
                        255,
                    ).astype(np.uint8)
        # Clean small sky-notch below center-right tree trunk if present
        _copy_patch(out, (985, 435, 1030, 500), (925, 435), feather=4)
        row_m = out[:, w // 4 : (3 * w) // 4].mean(axis=(1, 2))
        bad = np.where((np.arange(h) > h // 2) & (row_m < 2.0))[0]
        if len(bad) > 0:
            out = out[: int(bad[0]), :]

    elif submap_id == 1:
        # giant_branch_canopy_bridge (397650402): remove Kunshira, Wadow, Erwin using non-overlapping branch strips
        _copy_patch(out, (255, 392, 318, 545), (185, 392), feather=4)  # Kunshira/Wadow left half
        _copy_patch(out, (315, 392, 378, 545), (376, 392), feather=4)  # Kunshira/Wadow right half
        _copy_patch(out, (430, 395, 495, 512), (365, 395), feather=4)  # Erwin

    elif submap_id == 2:
        # mossy_forest_log_clearing (397650501): remove Kunshira, Wadow, Erwin + fill bottom below y=696
        _copy_patch(out, (200, 325, 278, 405), (115, 325), feather=5)  # Kunshira
        _copy_patch(out, (285, 255, 405, 345), (115, 255), feather=5)  # Wadow
        _copy_patch(out, (425, 275, 495, 395), (515, 275), feather=5)  # Erwin
        row_m = out[650:730, w // 4 : (3 * w) // 4].mean(axis=(1, 2))
        bad = np.where(row_m < 2.0)[0]
        cut_y = (650 + int(bad[0]) - 2) if len(bad) > 0 else 696
        band_mid = out[cut_y - 72 : cut_y, :].copy()
        y_m1 = min(h, cut_y + 72)
        out[cut_y:y_m1, :] = cv2.flip(band_mid, 0)[: y_m1 - cut_y, :]
        # Fill remaining bottom using clean mossy dirt/grass strip (y=260..376) without repeating tree trunks
        band_floor = out[260:376, :].copy()
        for y in range(y_m1, h, 116):
            y1 = min(h, y + 116)
            out[y:y1, :] = band_floor[: y1 - y, :]

    elif submap_id == 4:
        # dark_ruins_antechamber (397650601): remove Kunshira, Wadow, Erwin from clean lower stone corridor (y=620)
        _copy_patch(out, (285, 340, 348, 435), (285, 620), feather=5)  # Kunshira
        _copy_patch(out, (220, 460, 295, 555), (220, 620), feather=5)  # Wadow
        _copy_patch(out, (342, 430, 408, 555), (342, 620), feather=5)  # Erwin

    elif submap_id == 5:
        # cross_pedestal_ruins_hall (397650602): clean right-corridor actors, 2nd torch & dark wall smudge surgically
        _copy_patch(out, (1485, 230, 1565, 340), (1815, 230), feather=5)  # Crisp 2nd torch from right torch
        _copy_patch(out, (730, 445, 930, 505), (530, 445), feather=6)     # Dark smudge below wall
        _copy_patch(out, (1835, 585, 1905, 695), (1550, 585), feather=4)  # Erwin (if left of edge)
        _copy_patch(out, (1980, 515, w, 710), (1640, 515), feather=4)     # Right-edge Erwin (incl. head) & Kunshira

    elif submap_id == 6:
        # twin_column_ruins_chamber (397650701): remove Wadow, Kunshira, Erwin while keeping raised wall edge intact
        _copy_patch(out, (228, 420, 292, 456), (228, 295), feather=4)  # Wadow upper body
        _copy_patch(out, (228, 456, 292, 482), (290, 456), feather=3)  # Restore horizontal grey ledge behind Wadow
        _copy_patch(out, (228, 482, 292, 508), (228, 295), feather=4)  # Wadow paws
        _copy_patch(out, (292, 470, 348, 545), (292, 295), feather=4)  # Kunshira
        _copy_patch(out, (346, 420, 406, 538), (346, 295), feather=4)  # Erwin

    elif submap_id == 7:
        # four_torch_ruins_corridor (397650702): remove upper & lower actor ghosts in central stone corridor
        _stamp_periodic_tile(out, (242, 325, 385, 575), tile_origin=(256, 110), period=58, feather=4)
        _stamp_periodic_tile(out, (242, 650, 385, 860), tile_origin=(256, 110), period=58, feather=4)

    elif submap_id == 8:
        # inner_sanctum_torch_walkway (397650801): remove Erwin & faint Wadow/Kunshira ghosts cleanly
        _copy_patch(out, (238, 420, 305, 540), (308, 420), feather=4)   # Erwin on left green platform
        out[430:590, 385:422] = cv2.flip(out[430:590, 200:237], 1)       # Clean right grey frame of left platform
        _copy_patch(out, (1135, 495, w, 615), (720, 495), feather=4)     # Right mossy platform Kunshira ghost

    elif submap_id == 9:
        # boss_antechamber_stairs (397650802 s0+s2): remove actors + extend bottom cleanly
        _copy_patch(out, (200, 455, 265, 555), (265, 455), feather=5)  # Kunshira
        _copy_patch(out, (370, 495, 435, 580), (265, 495), feather=5)  # Wadow
        _copy_patch(out, (275, 575, 342, 695), (200, 575), feather=5)  # Erwin
        row_m = out[750:860, w // 4 : (3 * w) // 4].mean(axis=(1, 2))
        bad = np.where(row_m < 2.0)[0]
        if len(bad) > 0:
            cut_y = 750 + int(bad[0]) - 2
            corridor = out[235:351, :].copy()
            corridor[:, :190] = 0
            corridor[:, 450:] = 0
            for y in range(cut_y, h, 116):
                y1 = min(h, y + 116)
                out[y:y1, :] = corridor[: y1 - y, :]

    elif submap_id == 10:
        # boss_altar_corrupted (397650802 s1): clean boss head & fill bottom using aligned sm11!
        assert extra_worlds is not None and 11 in extra_worlds
        sm11_clean = extra_worlds[11]
        tpl = out[310:620, 140:500]
        res = cv2.matchTemplate(sm11_clean, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        dy_11 = loc[1] - 310
        dx_11 = loc[0] - 140
        print(f"  sm10<-sm11 align: ncc={mv:.4f} dx={dx_11} dy={dy_11}", flush=True)
        # Clean top boss fin tip on dark brick wall (y=45..102) from adjacent brick wall
        _copy_patch(out, (255, 45, 368, 102), (140, 45), feather=4)
        # Copy clean water+wall behind boss head (x=200..440, y=98..265) from sm11_clean
        sx0, sy0 = max(0, 200 + dx_11), max(0, 98 + dy_11)
        sx1, sy1 = min(sm11_clean.shape[1], 440 + dx_11), min(sm11_clean.shape[0], 265 + dy_11)
        tx0, ty0 = sx0 - dx_11, sy0 - dy_11
        tx1, ty1 = sx1 - dx_11, sy1 - dy_11
        out[ty0:ty1, tx0:tx1] = sm11_clean[sy0:sy1, sx0:sx1]
        row_m = out[680:780, w // 4 : (3 * w) // 4].mean(axis=(1, 2))
        bad = np.where(row_m < 2.0)[0]
        cut_y = (680 + int(bad[0]) - 2) if len(bad) > 0 else 715
        for y in range(cut_y, h):
            sy = y + dy_11
            if 0 <= sy < sm11_clean.shape[0]:
                out[y, :] = sm11_clean[sy, max(0, dx_11) : max(0, dx_11) + w]

    elif submap_id == 11:
        # sanctum_orb_altar_bridge (397650803): remove Wadow, Kunshira, Erwin cleanly
        _copy_patch(out, (230, 575, 295, 665), (185, 575), feather=5)  # Wadow
        _copy_patch(out, (345, 575, 412, 665), (390, 575), feather=5)  # Kunshira
        _copy_patch(out, (290, 685, 355, 810), (225, 685), feather=5)  # Erwin

    return out


# ---------------------------------------------------------------------------
# 3. Evaluation helper
# ---------------------------------------------------------------------------

def eval_bg_ncc(ren_v: np.ndarray, fr_ref: np.ndarray) -> dict[str, Any]:
    tpl = fr_ref[28 : DLG_TOP_Y - 5, 14:-14]
    pad_y = max(0, tpl.shape[0] - ren_v.shape[0] + 40)
    pad_x = max(0, tpl.shape[1] - ren_v.shape[1] + 40)
    rv = (
        cv2.copyMakeBorder(ren_v, pad_y, pad_y, pad_x, pad_x, cv2.BORDER_CONSTANT, value=(0, 0, 0))
        if (pad_y or pad_x)
        else ren_v
    )
    res = cv2.matchTemplate(rv, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    rx0 = int(loc[0] - pad_x - 14)
    ry0 = int(loc[1] - pad_y - 28)

    rh, rw = ren_v.shape[:2]
    crop_ren = np.zeros_like(fr_ref)
    sx0, sy0 = max(0, rx0), max(0, ry0)
    dx0, dy0 = max(0, -rx0), max(0, -ry0)
    cw_u = min(rw - sx0, JP_W - dx0)
    ch_u = min(rh - sy0, JP_H - dy0)
    if cw_u > 0 and ch_u > 0:
        crop_ren[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

    a_band = fr_ref[28 : DLG_TOP_Y - 5, 14:-14].astype(np.float32)
    b_band = crop_ren[28 : DLG_TOP_Y - 5, 14:-14].astype(np.float32)
    diff = np.abs(a_band - b_band).mean(axis=2)
    thr = float(np.percentile(diff, 80.0))
    bg_mask = diff <= thr
    va, vb = a_band[bg_mask], b_band[bg_mask]
    va_c, vb_c = va - va.mean(), vb - vb.mean()
    ncc_bg = float((va_c * vb_c).sum() / (np.linalg.norm(va_c) * np.linalg.norm(vb_c) + 1e-9))
    return {
        "full_ncc": round(float(mv), 4),
        "bg_ncc": round(ncc_bg, 4),
        "cam_world": [round(rx0 / SCALE_V, 1), round(ry0 / SCALE_V, 1)],
        "crop_ren": crop_ren,
    }


def list_cpk_submap_ids(cpk_path: Path) -> list[int]:
    files = vst._load_plain_cpk_files(cpk_path)
    mb = files["map.bin"]
    r = ebc._ByteReader(mb)
    _ = r.i32(); ver = r.i32(); _ = r.i32(); _ = r.i32(); _ = r.i32()
    if ver >= 0x3FE:
        _ = r.i32()
    _ = r.i32(); ccnt = r.i32()
    for _ in range(ccnt):
        r.i16(); r.string()
    if ver > 0x3F6:
        bcnt = r.i16()
        for _ in range(bcnt):
            r.i32()
    mcnt = r.i16()
    mids = []
    for _ in range(mcnt):
        ms = r.pos; msz = r.i32(); mid = r.i16()
        r.pos = ms + msz
        mids.append(mid)
    return mids


# ---------------------------------------------------------------------------
# 4. Main build, verification, proof sheet & manifest
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump-raw", type=Path, default=None, help="Optional dir to dump raw/cleaned world submap PNGs")
    args = ap.parse_args()

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    jp_path = ROOT / idx["videos"]["jp_hnxJAXRA0-k.mp4"]["file"]
    en_info = idx["videos"]["en_hER_2pn8KYA.mp4"]
    en_path = ROOT / en_info["file"]

    print("[1/5] Single-pass decoding Area 765 JP video (all 20 scenes)...", flush=True)
    # (key, f0, f1, stride, dark_ok, wide_ok)
    specs: list[tuple[str, int, int, int, bool, bool]] = [
        ("102",    3764,  4645,  3, False, False),
        ("103",    4846,  8351, 20, False, False),
        ("402",   39552, 41614, 20, False, False),
        ("501",   41807, 48906, 25, False, False),
        ("502",   49089, 56924,  5, False, False),
        ("601",   57088, 59502, 20, True,  True),
        ("602",   59722, 68328,  3, True,  True),
        ("701",   68486, 70622, 20, False, False),
        ("702",   70876, 75404, 20, False, False),
        ("801",   75591, 78123,  5, True,  True),
        ("802s0", 78215, 78641,  5, False, False),
        ("802s1", 78690, 79113,  5, False, False),
        ("802s2", 79156, 80906,  5, False, False),
        ("803",   81070, 86226,  5, True,  True),
    ]
    refs_req = {
        "101": 2030,
        "102": 4205,
        "103": 6600,
        "201": 11080,
        "202": 16050,
        "203": 20740,
        "301": 24575,
        "302": 28615,
        "401": 35305,
        "402": 40580,
        "501": 45355,
        "502": 53000,
        "601": 58295,
        "602_r": 59800,
        "602_c": 61100,
        "602_l": 61750,
        "602_e": 68250,
        "701": 69550,
        "702": 73140,
        "801": 76850,
        "802s0": 78425,
        "802s1": 78900,
        "802s2": 80030,
        "803": 83645,
        "804": 87985,
    }
    F, REFS = read_ranges_single_pass(jp_path, specs, refs_req)
    print(f"  Decoded all scenes in {time.time() - t0:.1f}s", flush=True)

    print("[2/5] Stitching 12 unified panoramic submaps via temporal median + pan tracking...", flush=True)

    # sm00: gungan_sky_cliff_overlook (397650102 + 397650103)
    sh102 = track_camera_shifts(F["102"], lock_y=True)
    p102 = build_pan_placed(F["102"], sh102, max_nd=55, max_dl=0, banner_range=(4280, 4645))
    c102, _ = stitch_frames_median(p102)
    fr103_mid = F["103"][len(F["103"]) // 2][1]
    # Align 103 onto 102 with free (ox, oy) using sky+trees+grass (103 sits ~74px lower in Y!)
    tpl103 = fr103_mid[40:580, 40:-40]
    res103 = cv2.matchTemplate(c102, tpl103, cv2.TM_CCOEFF_NORMED)
    _, mv103, _, loc103 = cv2.minMaxLoc(res103)
    ox103 = int(loc103[0] - 40)
    oy103 = int(loc103[1] - 40)
    print(f"  sm00 103 in 102: ncc={mv103:.4f} ox103={ox103} oy103={oy103}", flush=True)
    p103 = [(fr, make_valid_mask(nd), ox103, oy103) for _, fr, nd in F["103"][:: max(1, len(F["103"]) // 30)]]
    sm00_jp, _ = stitch_frames_median(p102 + p103, max_frames=95)

    # sm01: giant_branch_canopy_bridge (397650402)
    sm01_jp, _ = stitch_frames_median([(fr, make_valid_mask(nd), 0, 0) for _, fr, nd in F["402"][:: max(1, len(F["402"]) // 35)]])

    # sm02: mossy_forest_log_clearing (397650501)
    sm02_jp, _ = stitch_frames_median([(fr, make_valid_mask(nd), 0, 0) for _, fr, nd in F["501"][:: max(1, len(F["501"]) // 35)]])

    # sm03: ruined_temple_outer_courtyard (397650502)
    sh502 = track_camera_shifts(F["502"], lock_x=True)
    sm03_jp, _ = stitch_frames_median(build_pan_placed(F["502"], sh502, max_nd=45, max_dl=35))

    # sm04: dark_ruins_antechamber (397650601)
    sm04_jp, _ = stitch_frames_median([(fr, make_valid_mask(nd), 0, 0) for _, fr, nd in F["601"][:: max(1, len(F["601"]) // 35)]])

    # sm05: cross_pedestal_ruins_hall (397650602)
    sm05_jp = stitch_602_zero_drift(F["602"])

    # sm06: twin_column_ruins_chamber (397650701)
    sm06_jp, _ = stitch_frames_median([(fr, make_valid_mask(nd), 0, 0) for _, fr, nd in F["701"][:: max(1, len(F["701"]) // 35)]])

    # sm07: four_torch_ruins_corridor (397650702)
    sm07_jp, _ = stitch_frames_median([(fr, make_valid_mask(nd), 0, 0) for _, fr, nd in F["702"][:: max(1, len(F["702"]) // 35)]])

    # sm08: inner_sanctum_torch_walkway (397650801)
    sh801 = track_camera_shifts(F["801"], lock_y=True)
    sm08_jp, _ = stitch_frames_median(build_pan_placed(F["801"], sh801, max_nd=40, max_dl=35))

    # sm09: boss_antechamber_stairs (397650802 s0 + s2)
    sh802s2 = track_camera_shifts(F["802s2"], lock_x=True)
    p802s2 = build_pan_placed(F["802s2"], sh802s2)
    c802s2, _ = stitch_frames_median(p802s2)
    fr802s0 = F["802s0"][len(F["802s0"]) // 2][1]
    _, mv802, _, loc802 = cv2.minMaxLoc(cv2.matchTemplate(c802s2, fr802s0[100:560, 40:-40], cv2.TM_CCOEFF_NORMED))
    ox802, oy802 = int(loc802[0] - 40), int(loc802[1] - 100)
    print(f"  sm09 802s0 in 802s2: ncc={mv802:.4f} offset=({ox802},{oy802})", flush=True)
    p802s0 = [(fr, make_valid_mask(nd), ox802, oy802) for _, fr, nd in F["802s0"][:: max(1, len(F["802s0"]) // 25)]]
    sm09_jp, _ = stitch_frames_median(p802s2 + p802s0)

    # sm10: boss_altar_corrupted (397650802 s1)
    sh802s1 = track_camera_shifts(F["802s1"], lock_x=True)
    sm10_jp, _ = stitch_frames_median(build_pan_placed(F["802s1"], sh802s1))

    # sm11: sanctum_orb_altar_bridge (397650803)
    sh803 = track_camera_shifts(F["803"], lock_x=True, tpl_box=(80, 380, 100, JP_W - 100))
    sm11_jp, _ = stitch_frames_median(build_pan_placed(F["803"], sh803, max_nd=45, max_dl=45))

    submap_defs: list[tuple[int, str, list[str], list[str], np.ndarray, str, str]] = [
        (0,  "gungan_sky_cliff_overlook",   ["397650102", "397650103"], ["102", "103"],     sm00_jp, "103",   "Grassy cliff overlooking sky with wide horizontal pan (102 + 103)"),
        (1,  "giant_branch_canopy_bridge",  ["397650402"],              ["402"],            sm01_jp, "402",   "Giant tree-branch bridge high above forest canopy (non-matching 503103 backdrop)"),
        (2,  "mossy_forest_log_clearing",   ["397650501"],              ["501"],            sm02_jp, "501",   "Mossy ruined-brick forest clearing behind fallen mossy log"),
        (3,  "ruined_temple_outer_courtyd", ["397650502"],              ["502"],            sm03_jp, "502",   "Ruined temple outer courtyard with 4 torches & stone pillars (vertical pan)"),
        (4,  "dark_ruins_antechamber",      ["397650601"],              ["601"],            sm04_jp, "601",   "Dark stone ruins entry chamber with single torch"),
        (5,  "cross_pedestal_ruins_hall",   ["397650602"],              ["602_r", "602_c", "602_l", "602_e"], sm05_jp, "602_c", "Large H-shaped ruins hall with cross pedestals, 4-pillar room & corridors"),
        (6,  "twin_column_ruins_chamber",   ["397650701"],              ["701"],            sm06_jp, "701",   "Symmetrical ruins chamber with raised center pedestal & columns"),
        (7,  "four_torch_ruins_corridor",   ["397650702"],              ["702"],            sm07_jp, "702",   "Vertical stone corridor flanked by four torch pillars"),
        (8,  "inner_sanctum_torch_walkway", ["397650801"],              ["801"],            sm08_jp, "801",   "Horizontal stone walkway across dark chasm with torch platforms"),
        (9,  "boss_antechamber_stairs",     ["397650802"],              ["802s0", "802s2"], sm09_jp, "802s2", "Boss antechamber stone floor (397650802 seg0 & seg2)"),
        (10, "boss_altar_corrupted",        ["397650802"],              ["802s1"],          sm10_jp, "802s1", "Boss altar chamber with purple tentacles (397650802 seg1, boss cleaned via sm11)"),
        (11, "sanctum_orb_altar_bridge",    ["397650803"],              ["803"],            sm11_jp, "803",   "Sanctum orb altar & southern bridge over black chasm (vertical pan)"),
    ]

    if args.dump_raw:
        args.dump_raw.mkdir(parents=True, exist_ok=True)

    print("[3/5] Upscaling to 1:1 world pixels, cleaning static actors, packing 58x58 tiles...", flush=True)
    # Build raw world canvases first so sm10 can borrow clean water/bottom from sm11_clean
    raw_worlds: dict[int, np.ndarray] = {}
    for mid, _slug, _sids, _sks, c_jp, _pr, _note in submap_defs:
        ww = int(round(c_jp.shape[1] * WORLD_SCALE))
        wh = int(round(c_jp.shape[0] * WORLD_SCALE))
        raw_worlds[mid] = cv2.resize(c_jp, (ww, wh), interpolation=cv2.INTER_LANCZOS4)

    # Decode EN left-end cliff frames (f=2446..2456) to cleanly patch sm00's JP title-banner hole
    ecap_cliff = cv2.VideoCapture(str(en_path))
    ecx0, ecx1 = en_info["portrait_crop_x"]
    ecy0, ecy1 = en_info["crop_y"]
    en_frs = []
    for ef in range(2446, 2457, 2):
        ecap_cliff.set(cv2.CAP_PROP_POS_FRAMES, ef)
        ok_ef, efr_c = ecap_cliff.read()
        if ok_ef:
            ecr_c = efr_c[ecy0:ecy1, ecx0:ecx1]
            en_frs.append(cv2.resize(ecr_c, (640, int(round(ecr_c.shape[0] * 640.0 / ecr_c.shape[1]))), interpolation=cv2.INTER_LANCZOS4))
    ecap_cliff.release()
    en_cliff_world = np.median(np.stack(en_frs, axis=0), axis=0).astype(np.uint8) if en_frs else None

    clean_worlds: dict[int, np.ndarray] = {}
    # Clean sm11 first so sm10 can align & borrow clean water/walkway from sm11
    clean_worlds[11] = clean_submap_world(11, raw_worlds[11])
    for mid, *_ in submap_defs:
        if mid not in clean_worlds:
            clean_worlds[mid] = clean_submap_world(mid, raw_worlds[mid], extra_worlds=clean_worlds, en_cliff_world=en_cliff_world)

    packer = mbc.TileAtlasPacker(prefix="mc765", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232 world px
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for mid, slug, sids, seg_keys, c_jp, _prim_ref, note in submap_defs:
        world_bgr = clean_worlds[mid]
        ww, wh = world_bgr.shape[1], world_bgr.shape[0]

        if args.dump_raw:
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_raw.png"), raw_worlds[mid])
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
        print(f"  sm{mid:02d} ({slug:28s}): jp={c_jp.shape[1]}x{c_jp.shape[0]} tiles={tw:2d}x{th:2d} ({tw*TILE_PX:4d}x{th*TILE_PX:4d}w)", flush=True)

    chips, chip_pngs = packer.export_sheets()
    print(f"  Packed into {len(chips)} mapchip sheets (986x986, 58x58 tiles)", flush=True)

    print("[4/5] Compiling map.bin & packing 29765100.cpk...", flush=True)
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
        f"{120002 + 2 * m['submap_id']},군간의 지보 · 구역 {m['submap_id']}\r\n"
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
    print(
        f"  Wrote {OUT_CPK} ({OUT_CPK.stat().st_size:,} B) | tpl={tpl_path.name} | "
        f"entries={total_entries} | Sorted=1:{sorted_ok} | Bijection:{bijection_ok}",
        flush=True,
    )

    print("[5/5] Verifying all 12 custom submaps + 8 surviving standard maps + rendering proof PNG & manifest...", flush=True)
    proof_rows: list[np.ndarray] = []
    all_custom_bg_nccs: list[float] = []

    seg_key_to_sid = {
        "102": "397650102", "103": "397650103",
        "402": "397650402",
        "501": "397650501", "502": "397650502",
        "601": "397650601",
        "602_r": "397650602", "602_c": "397650602", "602_l": "397650602", "602_e": "397650602",
        "701": "397650701", "702": "397650702",
        "801": "397650801",
        "802s0": "397650802", "802s1": "397650802", "802s2": "397650802",
        "803": "397650803",
    }

    for mid, slug, sids, seg_keys, _c_jp, prim_ref, _note in submap_defs:
        rendered_bgr, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        rw = int(round(rendered_bgr.shape[1] * SCALE_V))
        rh = int(round(rendered_bgr.shape[0] * SCALE_V))
        ren_v = cv2.resize(rendered_bgr, (rw, rh), interpolation=cv2.INTER_AREA)

        seg_scores: dict[str, dict[str, Any]] = {}
        prim_crop: np.ndarray | None = None
        for sk in seg_keys:
            ev = eval_bg_ncc(ren_v, REFS[sk])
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
        print(
            f"  sm{mid:02d} ({slug:28s}): min_bg={min_bg:.4f}  avg_bg={avg_bg:.4f}  "
            f"segs={ {k: v['bg_ncc'] for k, v in seg_scores.items()} }",
            flush=True,
        )

        th_p, tw_p = 320, 186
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
    assert ok_enc
    tmp_proof = OUT_PROOF.with_suffix(".png.tmp")
    tmp_proof.write_bytes(enc_buf.tobytes())
    os.replace(tmp_proof, OUT_PROOF)
    print(f"  Saved proof: {OUT_PROOF} ({OUT_PROOF.stat().st_size:,} B)", flush=True)

    # Verify all 8 surviving standard map scenes against genuine JP CPKs
    surviving_specs = [
        ("397650101", "101", "503202", "550320200.cpk", 6,  "Gungan village treehouse interior"),
        ("397650201", "201", "503103", "550310300.cpk", 1,  "Nocturnal purple forest path"),
        ("397650202", "202", "503103", "550310300.cpk", 11, "Nocturnal purple forest wide clearing"),
        ("397650203", "203", "503103", "550310300.cpk", 12, "Nocturnal purple forest trail"),
        ("397650301", "301", "503202", "550320200.cpk", 0,  "Giant Gungan tree trunk walkway"),
        ("397650302", "302", "503102", "550310200.cpk", 0,  "Vine-wrapped hollow tree corridor"),
        ("397650401", "401", "503202", "550320200.cpk", 5,  "Gungan Elder council room"),
        ("397650804", "804", "503202", "550320200.cpk", 6,  "Gungan village treehouse interior (epilogue)"),
    ]
    surv_evals: dict[str, dict[str, Any]] = {}
    surv_metas: dict[tuple[str, int], dict[str, Any]] = {}
    for sid, rkey, map_id, cname, smid, _loc in surviving_specs:
        if (cname, smid) not in surv_metas:
            rbgr, rmeta = vst.render_submap_reference(vst.JP_PACK / cname, vst.JP_PACK / "map_common.cpk", target_map_id=smid)
            surv_metas[(cname, smid)] = {
                "meta": rmeta,
                "ren_v": cv2.resize(rbgr, (int(round(rbgr.shape[1] * SCALE_V)), int(round(rbgr.shape[0] * SCALE_V))), interpolation=cv2.INTER_AREA),
            }
        entry = surv_metas[(cname, smid)]
        ev = eval_bg_ncc(entry["ren_v"], REFS[rkey])
        surv_evals[sid] = {
            "map_id": map_id,
            "cpk": cname,
            "submap_id": smid,
            "world_size": [entry["meta"]["world_w"], entry["meta"]["world_h"]],
            "cam_world": ev["cam_world"],
            "bg_ncc": ev["bg_ncc"],
            "full_ncc": ev["full_ncc"],
        }
        print(f"  [surv] {sid} -> {cname} sm{smid:2d}: bg_ncc={ev['bg_ncc']:.4f} full={ev['full_ncc']:.4f} cam={ev['cam_world']}", flush=True)

    # Verify EN opening ~3s of 397650101 against 550320200.cpk sm6
    ecap = cv2.VideoCapture(str(en_path))
    ecap.set(cv2.CAP_PROP_POS_FRAMES, 70)
    ok_e, efr = ecap.read()
    ecap.release()
    assert ok_e
    ecx0, ecx1 = en_info["portrait_crop_x"]
    ecy0, ecy1 = en_info["crop_y"]
    ecr = efr[ecy0:ecy1, ecx0:ecx1]
    en_scale = float(en_info["scale_world_to_video"])
    rbgr6, _ = vst.render_submap_reference(vst.JP_PACK / "550320200.cpk", vst.JP_PACK / "map_common.cpk", target_map_id=6)
    ren6_en = cv2.resize(rbgr6, (int(round(rbgr6.shape[1] * en_scale)), int(round(rbgr6.shape[0] * en_scale))), interpolation=cv2.INTER_AREA)
    etpl = ecr[40:560, 15:-15]
    _, mv_en, _, loc_en = cv2.minMaxLoc(cv2.matchTemplate(ren6_en, etpl, cv2.TM_CCOEFF_NORMED))
    ea = etpl.astype(np.float32)
    eb = ren6_en[loc_en[1] : loc_en[1] + etpl.shape[0], loc_en[0] : loc_en[0] + etpl.shape[1]].astype(np.float32)
    ediff = np.abs(ea - eb).mean(axis=2)
    em = ediff <= float(np.percentile(ediff, 80.0))
    eva, evb = ea[em], eb[em]
    en_bg_ncc = float(((eva - eva.mean()) * (evb - evb.mean())).sum() / (np.linalg.norm(eva - eva.mean()) * np.linalg.norm(evb - evb.mean()) + 1e-9))
    en_open_verify = {
        "frame": 70,
        "t_sec": round(70 / 30.0, 2),
        "cpk": "550320200.cpk",
        "submap_id": 6,
        "full_ncc": round(float(mv_en), 4),
        "bg_ncc": round(en_bg_ncc, 4),
        "cam_world": [round((loc_en[0] - 15) / en_scale, 1), round((loc_en[1] - 40) / en_scale, 1)],
    }
    print(f"  [EN 397650101 opening] f=70 -> 550320200.cpk sm6: bg_ncc={en_open_verify['bg_ncc']:.4f} full={en_open_verify['full_ncc']:.4f}", flush=True)

    # Verify cast sprites exist locally
    npc1_pack = _cpk.Cpk.load_bytes((vst.JP_PACK / "npc1.cpk").read_bytes(), encoding="cp932")
    npc1_fns = {e.filename for e in npc1_pack.file_infos()}
    mc_pack = _cpk.Cpk.load_bytes((vst.JP_PACK / "map_common.cpk").read_bytes(), encoding="cp932")
    mc_fns = {e.filename for e in mc_pack.file_infos()}

    min_all = round(min(all_custom_bg_nccs), 4)
    med_all = round(float(np.median(all_custom_bg_nccs)), 4)
    avg_all = round(float(np.mean(all_custom_bg_nccs)), 4)

    surv_bg_nccs = [v["bg_ncc"] for v in surv_evals.values()]
    all_20_min = round(min(min_all, min(surv_bg_nccs)), 4)
    all_20_med = round(float(np.median(all_custom_bg_nccs + surv_bg_nccs)), 4)
    all_20_avg = round(float(np.mean(all_custom_bg_nccs + surv_bg_nccs)), 4)

    # Build per-scene assignment table across all 20 scenes
    scene_to_submaps: dict[str, list[int]] = {}
    for m in submaps_meta:
        for sid in m["scenes"]:
            scene_to_submaps.setdefault(sid, []).append(m["submap_id"])

    scene_actors = {
        "397650101": ["kunshira", "wadow", "sakura", "fina"],
        "397650102": ["kunshira"],
        "397650103": ["kunshira", "wadow"],
        "397650201": ["kunshira", "wadow", "erwin"],
        "397650202": ["kunshira", "erwin"],
        "397650203": ["kunshira", "erwin"],
        "397650301": ["kunshira", "wadow", "erwin"],
        "397650302": ["wadow", "erwin"],
        "397650401": ["kunshira", "wadow", "erwin", "gungan_elder", "gungan_villager_wolf"],
        "397650402": ["kunshira", "wadow", "erwin"],
        "397650501": ["kunshira", "wadow", "erwin"],
        "397650502": ["kunshira", "wadow", "erwin"],
        "397650601": ["kunshira", "wadow", "erwin"],
        "397650602": ["kunshira", "wadow", "erwin"],
        "397650701": ["kunshira", "wadow", "erwin"],
        "397650702": ["kunshira", "wadow", "erwin"],
        "397650801": ["kunshira", "wadow", "erwin"],
        "397650802": ["kunshira", "wadow", "erwin"],
        "397650803": ["kunshira", "wadow", "erwin"],
        "397650804": ["kunshira", "wadow", "sakura", "fina"],
    }

    per_scene: list[dict[str, Any]] = []
    for s in idx["scenes"]:
        sid = str(s["scene_id"])
        if sid in surv_evals:
            ev = surv_evals[sid]
            rec: dict[str, Any] = {
                "scene_id": sid,
                "stage": s["stage"],
                "mission_id": s["mission_id"],
                "title_jp": s["title_jp"],
                "title_ko": s["title_ko"],
                "declared_map_ids": s["declared_map_ids"],
                "map_type": "surviving_standard",
                "map_id": ev["map_id"],
                "cpk": ev["cpk"],
                "submap_id": ev["submap_id"],
                "world_size": ev["world_size"],
                "cam_world": ev["cam_world"],
                "bg_ncc": ev["bg_ncc"],
                "full_ncc": ev["full_ncc"],
                "actors": scene_actors.get(sid, []),
            }
            if sid == "397650101":
                rec["en_opening_verify"] = en_open_verify
            per_scene.append(rec)
        else:
            smids = scene_to_submaps[sid]
            if len(smids) == 1:
                sm = submaps_meta[smids[0]]
                seg_entries = [v for v in sm["segment_verify"].values() if v["scene_id"] == sid]
                per_scene.append({
                    "scene_id": sid,
                    "stage": s["stage"],
                    "mission_id": s["mission_id"],
                    "title_jp": s["title_jp"],
                    "title_ko": s["title_ko"],
                    "declared_map_ids": s["declared_map_ids"],
                    "map_type": "reconstructed_custom",
                    "map_id": "297651",
                    "cpk": "29765100.cpk",
                    "submap_id": sm["submap_id"],
                    "slug": sm["slug"],
                    "world_size": [sm["world_w"], sm["world_h"]],
                    "content_bounds_world": [
                        sm["content_origin_world"][0],
                        sm["content_origin_world"][1],
                        sm["content_origin_world"][0] + sm["content_size_world"][0],
                        sm["content_origin_world"][1] + sm["content_size_world"][1],
                    ],
                    "segments": seg_entries,
                    "min_bg_ncc": min(v["bg_ncc"] for v in seg_entries),
                    "actors": scene_actors.get(sid, []),
                })
            else:
                # 397650802 spans sm09 (s0+s2) and sm10 (s1)
                segs_all: list[dict[str, Any]] = []
                for smid in smids:
                    sm = submaps_meta[smid]
                    for sk, v in sm["segment_verify"].items():
                        if v["scene_id"] == sid:
                            segs_all.append({**v, "submap_id": smid, "slug": sm["slug"], "segment": sk})
                per_scene.append({
                    "scene_id": sid,
                    "stage": s["stage"],
                    "mission_id": s["mission_id"],
                    "title_jp": s["title_jp"],
                    "title_ko": s["title_ko"],
                    "declared_map_ids": s["declared_map_ids"],
                    "map_type": "reconstructed_custom_multi",
                    "map_id": "297651",
                    "cpk": "29765100.cpk",
                    "submap_ids": smids,
                    "slugs": [submaps_meta[i]["slug"] for i in smids],
                    "segments": segs_all,
                    "min_bg_ncc": min(v["bg_ncc"] for v in segs_all),
                    "actors": scene_actors.get(sid, []),
                })

    manifest = {
        "schema_version": "1.0",
        "area_id": 765,
        "rerun_area_id": None,
        "area_title": {"jp": "グンガンの至宝", "en": "Pride of Gungan", "ko": "군간의 지보"},
        "scale_world_to_video_jp": round(SCALE_V, 6),
        "jp_portrait_crop_x": list(JP_CROP_X),
        "jp_crop_y": list(JP_CROP_Y),
        "tile_px": TILE_PX,
        "sheet_px": mbc.SHEET_PX,
        "search_coverage": {
            "declared_surviving_cpks_checked": ["550320200.cpk", "550310300.cpk", "550310200.cpk"],
            "targeted_plausible_cpks_checked": 10,
            "checked_cpks_note": "Targeted verification of 3 declared CPKs + 10 Paladia 5503*00.cpk files (100 submaps total); zero brute-force 919-CPK scan.",
            "missing_event_map_id": "297651",
            "missing_event_map_cpk": "29765100.cpk",
            "non_matching_declared_note": "397650402 declares 503103 but none of the 14 submaps in 550310300.cpk (or any 5503*00.cpk) match its giant canopy branch bridge (max bg_ncc=0.390), so it is reconstructed as 29765100.cpk sm01.",
        },
        "custom_map_cpk": {
            "map_id": 297651,
            "cpk_name": "29765100.cpk",
            "cpk_path": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
            "proof_image": str(OUT_PROOF.relative_to(ROOT)).replace("\\", "/"),
            "size_bytes": OUT_CPK.stat().st_size,
            "template_cpk": tpl_path.name,
            "total_entries": total_entries,
            "sheet_count": len(chip_pngs),
            "sheets": [fn for _, fn in chips],
            "toc_sorted": sorted_ok,
            "toc_itoc_bijection": bijection_ok,
            "jp_chars_in_map_text": 0,
            "custom_min_bg_ncc": min_all,
            "custom_median_bg_ncc": med_all,
            "custom_avg_bg_ncc": avg_all,
            "all_20_min_bg_ncc": all_20_min,
            "all_20_median_bg_ncc": all_20_med,
            "all_20_avg_bg_ncc": all_20_avg,
        },
        "summary": {
            "total_scenes_in_catalog": 20,
            "video_present_scenes": 20,
            "surviving_standard_scenes": 8,
            "custom_297651_scenes": 12,
            "custom_297651_segments": len(all_custom_bg_nccs),
            "custom_submaps_in_29765100_cpk": len(submaps_meta),
            "surviving_min_bg_ncc": round(min(surv_bg_nccs), 4),
            "custom_min_bg_ncc": min_all,
            "custom_median_bg_ncc": med_all,
            "custom_avg_bg_ncc": avg_all,
            "all_cast_sprites_survive_locally": True,
        },
        "surviving_map_cpks": [
            {
                "map_id": int(mid_str), "cpk_name": cname, "submap_id": smid,
                "tiles_w": surv_metas[(cname, smid)]["meta"]["tiles_w"],
                "tiles_h": surv_metas[(cname, smid)]["meta"]["tiles_h"],
                "world_w": surv_metas[(cname, smid)]["meta"]["world_w"],
                "world_h": surv_metas[(cname, smid)]["meta"]["world_h"],
                "scenes": [s0 for s0, _, _, c0, sm0, _ in surviving_specs if c0 == cname and sm0 == smid],
                "location": loc,
            }
            for mid_str, cname, smid, loc in [
                ("503202", "550320200.cpk", 6,  "Gungan village treehouse interior"),
                ("503202", "550320200.cpk", 0,  "Giant Gungan tree trunk vertical walkway"),
                ("503202", "550320200.cpk", 5,  "Gungan Elder council room"),
                ("503103", "550310300.cpk", 1,  "Nocturnal purple forest path"),
                ("503103", "550310300.cpk", 11, "Nocturnal purple forest wide clearing"),
                ("503103", "550310300.cpk", 12, "Nocturnal purple forest trail"),
                ("503102", "550310200.cpk", 0,  "Vine-wrapped hollow tree corridor"),
            ]
        ],
        "custom_29765100_submap_plan": submaps_meta,
        "per_scene_assignments": per_scene,
        "cast_sprites": {
            "named_cast": [
                {
                    "id": "kunshira", "unit_id": "100012605", "jp_name": "クンシラ", "ko_name": "쿤시라", "en_name": "Kunshira",
                    "npc_id": "100010600", "primary_cpk": "npc1.cpk", "primary_png": "npc100010600.png",
                    "survives_in_npc1": "npc100010600.png" in npc1_fns,
                    "alt_npc1_pngs": [f for f in ("npc100010610.png",) if f in npc1_fns],
                    "story_variant_pngs": {"npc100010601.png": "550310301.cpk", "npc100010611.png": "550310301.cpk"},
                },
                {
                    "id": "wadow", "unit_id": "100012704", "jp_name": "ワドウ", "ko_name": "와도우", "en_name": "Wadow",
                    "npc_id": "100010800", "primary_cpk": "npc1.cpk", "primary_png": "npc100010800.png",
                    "survives_in_npc1": "npc100010800.png" in npc1_fns,
                    "story_variant_pngs": {"npc100010801.png": "550310406.cpk"},
                },
                {
                    "id": "erwin", "unit_id": "100013203", "jp_name": "アウィン", "ko_name": "어윈", "en_name": "Erwin",
                    "npc_id": "100010900", "primary_cpk": "npc1.cpk", "primary_png": "npc100010900.png",
                    "survives_in_npc1": "npc100010900.png" in npc1_fns,
                    "story_variant_pngs": {"npc100010901.png": "3071010702.cpk", "npc100010901_アウィン.png": "55045060101.cpk"},
                },
                {
                    "id": "sakura", "jp_name": "サクラ", "ko_name": "사쿠라", "en_name": "Sakura",
                    "npc_id": "100000610", "primary_cpk": "npc1.cpk", "primary_png": "npc100000610.png",
                    "survives_in_npc1": "npc100000610.png" in npc1_fns,
                    "alt_pc_cpk": "map_common.cpk", "alt_pc_png": "pc100000611.png",
                    "survives_in_map_common": "pc100000611.png" in mc_fns,
                },
                {
                    "id": "fina", "jp_name": "フィーナ", "ko_name": "피나", "en_name": "Fina",
                    "primary_cpk": "map_common.cpk", "primary_png": "pc100000301.png",
                    "survives_in_map_common": "pc100000301.png" in mc_fns,
                },
                {
                    "id": "gungan_elder", "jp_name": "グンガンの長老", "ko_name": "군간의 장로", "en_name": "Gungan Elder",
                    "npc_id": "100010700", "primary_cpk": "npc1.cpk", "primary_png": "npc100010700.png",
                    "survives_in_npc1": "npc100010700.png" in npc1_fns,
                    "story_variant_pngs": {"npc100010701.png": "550320201.cpk"},
                },
                {
                    "id": "gungan_villager_wolf", "jp_name": "グンガンの民", "ko_name": "군간 주민", "en_name": "Gungan Villager",
                    "npc_id": "200105900", "primary_cpk": "npc1.cpk", "primary_png": "npc200105900.png",
                    "survives_in_npc1": "npc200105900.png" in npc1_fns,
                    "story_variant_pngs": {"npc200105901.png": "550320200.cpk"},
                },
            ],
            "area_resources": {
                "world_map_cpk": "area_ex9_eMN09y7C.cpk",
                "world_map_images": ["map765_1.jpg", "map765_2.jpg"],
                "title_banner_cpk": "town1.cpk",
                "title_banner_png": "eventname_765.png",
            },
        },
    }

    tmp_json = OUT_MANIFEST.with_suffix(".json.tmp")
    tmp_json.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_json, OUT_MANIFEST)
    print(
        f"DONE in {time.time() - t0:.1f}s | 12 submaps | {len(all_custom_bg_nccs)} custom segments | "
        f"custom min/med/avg bg_ncc = {min_all:.4f} / {med_all:.4f} / {avg_all:.4f} | "
        f"all20 min/med/avg = {all_20_min:.4f} / {all_20_med:.4f} / {all_20_avg:.4f} | "
        f"Sorted=1:{sorted_ok} Bijection:{bijection_ok}",
        flush=True,
    )


if __name__ == "__main__":
    main()
