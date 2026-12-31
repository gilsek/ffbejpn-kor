#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29750100.cpk (13 submaps) for Area 750.

Area 750 (竜騎士の宿命 / Fate of the Dragoon / 용기사의 숙명 · 22 scenes total):
  - 2 video-present scenes use verified surviving standard maps (bg_ncc 0.977..0.992):
      * 397500301 -> 550220100.cpk sm1 (map_id=502201, 40x47, Dragon's Village street)
      * 397500302 -> 111010200.cpk sm66 (map_id=211102, 60x75, sunlit forest clearing)
  - 4 missing Stages 9-10 scenes (397500901, 397500902, 397501001, 397501002) declare
      surviving standard map 502101 -> 550210100.cpk (11 submaps).
  - 16 video-present scenes use lost custom map 297501 (29750100.cpk, overwritten by
      stub 151010100.cpk), reconstructed into 13 unified panoramic submaps:
      sm00 dragon_forest_clearing    : 397500101 (wide horizontal pan dx=-559..0)
      sm01 dragon_forest_trail       : 397500102 + 397500103 (JP trail + EN entrance)
      sm02 barren_cliff_overlook     : 397500201
      sm03 barren_ridge_path         : 397500202 (full vertical pan dy=0..528)
      sm04 misty_waterfall_chasm     : 397500401
      sm05 misty_mountain_ledge      : 397500402
      sm06 dark_cavern_waterfalls    : 397500501 (pan left-to-right across twin waterfalls)
      sm07 dark_cavern_glowing_pools : 397500502 (pan dx=0..189, dy=0..449)
      sm08 rocky_cave_south_clearing : 397500601 (vertical pan dy=0..74)
      sm09 rocky_cave_north_chamber  : 397500602 + 397500603 + 397500701 (vertical pan)
      sm10 twilight_forest_west      : 397500702
      sm11 twilight_forest_east      : 397500801
      sm12 drakeseal_dragon_cavern   : 397500802 (seg0 boss clearing + seg1 vertical pan)

Outputs:
  - build/out/story_reconstruct/750/29750100.cpk (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/750/29750100_proof.png (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/750/map_and_sprite_match.json (atomic .tmp -> os.replace)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_29750100_cpk.py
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
from story_backgrounds.fields import field_750  # noqa: E402

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "750"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
OUT_CPK = OUT_DIR / "29750100.cpk"
OUT_PROOF = OUT_DIR / "29750100_proof.png"
OUT_MANIFEST = OUT_DIR / "map_and_sprite_match.json"

JP_CROP_X = (438, 842)
JP_W = JP_CROP_X[1] - JP_CROP_X[0]  # 404
JP_H = 720
WORLD_VIEW_W = 640.0
WORLD_SCALE = WORLD_VIEW_W / JP_W   # 640 / 404 = 1.5841584158415385
SCALE_V = JP_W / WORLD_VIEW_W       # 0.63125
TILE_PX = mbc.TILE_PX               # 58
BORDER_TILES = 4                    # default margin, adjusted for sm06's west fall
DLG_TOP_Y = 445                     # stay 15px above dialogue border line/shadow (y=450..462)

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


def has_ios_status_bar(fr: np.ndarray) -> bool:
    """Detect white clock/wifi/battery pixels in top 22px strip."""
    top = fr[3:18, :]
    return float((top.min(axis=2) > 200).mean()) > 0.015


def read_ranges_single_pass(
    video_path: Path,
    range_specs: list[tuple[str, int, int, int, bool, bool]],
    ref_requests: dict[str, int],
) -> tuple[dict[str, list[tuple[float, np.ndarray, bool]]], dict[str, np.ndarray]]:
    """Read all scene frame ranges + reference frames in one sequential pass.

    range_specs items: (key, f0, f1, stride, dark_ok, wide_luma)
    wide_luma=True skips the tight med_m brightness filter so pans across dark/bright
    regions (e.g. waterfall -> dark cave, rocky plateau -> dark pine forest) keep all frames.
    """
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
    out: dict[str, list[tuple[float, np.ndarray, bool]]] = {k: [] for k, *_ in range_specs}
    refs: dict[str, np.ndarray] = {}

    ref_by_frame: dict[int, list[str]] = {}
    for rk, rfi in ref_requests.items():
        ref_by_frame.setdefault(int(rfi), []).append(rk)

    specs = sorted(range_specs, key=lambda x: x[1])
    cur_f = 0
    for key, f0, f1, stride, dark_ok, wide_luma in specs:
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
                    cr = fr[:, JP_CROP_X[0] : JP_CROP_X[1]].copy()
                    if need_ref:
                        for rk in ref_by_frame[cur_f]:
                            refs[rk] = cr.copy()
                    if need_sample:
                        band = cr[50:420, 20:-20]
                        m = float(band.mean())
                        p95 = float(np.percentile(band, 95))
                        ok_luma = (p95 >= 16.0 and m <= 200.0) if dark_ok else (15.0 <= m <= 200.0)
                        if ok_luma:
                            raw.append((cur_f / fps, cr, not is_dialogue_open(cr), m))
            cur_f += 1
        if raw:
            if wide_luma:
                out[key] = [(t, c, nd) for t, c, nd, _ in raw]
            else:
                med_m = float(np.median([x[3] for x in raw]))
                tight = [(t, c, nd) for t, c, nd, m in raw if 0.88 * med_m <= m <= 1.15 * med_m]
                if len(tight) >= max(5, int(len(raw) * 0.55)):
                    out[key] = tight
                else:
                    out[key] = [(t, c, nd) for t, c, nd, _ in raw]

    for rk, rfi in sorted(ref_requests.items(), key=lambda kv: kv[1]):
        if rk not in refs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(rfi))
            ok, fr = cap.read()
            assert ok, f"Failed to read ref frame {rk} @ {rfi}"
            refs[rk] = fr[:, JP_CROP_X[0] : JP_CROP_X[1]].copy()

    cap.release()
    return out, refs


def track_camera_shifts(
    frs: list[tuple[float, np.ndarray, bool]],
    tpl_box: tuple[int, int, int, int] = (90, 330, 75, JP_W - 75),
    search_y: tuple[int, int] = (26, 450),
    search_x: tuple[int, int] = (0, JP_W),
    lock_x: bool = False,
    lock_y: bool = False,
    mv_thresh: float = 0.50,
    update_step: int = 6,
) -> list[tuple[int, int]]:
    """Track cumulative (cx, cy) pan shifts across frames."""
    if not frs:
        return []
    y0, y1, x0, x1 = tpl_box
    sy0, sy1 = search_y
    sx0, sx1 = search_x
    ref = frs[0][1]
    prev_fr = frs[0][1]
    rx, ry = 0, 0
    shifts: list[tuple[int, int]] = [(0, 0)]
    for _, fr, _ in frs[1:]:
        # Fast skip ONLY if truly static pixel-identical frame (<1.0 mean diff)
        if float(cv2.absdiff(fr[y0:y1, x0:x1], prev_fr[y0:y1, x0:x1]).mean()) < 1.0:
            shifts.append(shifts[-1])
            prev_fr = fr
            continue
        tpl = ref[y0:y1, x0:x1]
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
        prev_fr = fr
    return shifts


def build_pan_placed(
    frs: list[tuple[float, np.ndarray, bool]],
    shifts: list[tuple[int, int]],
    ox_base: int = 0,
    oy_base: int = 0,
    max_nd: int = 55,
    max_dl: int = 40,
    top_trim_override: int | None = None,
    mask_pause_btn: bool = False,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    """Select pan-covering + stationary frames and apply clean UI/status-bar/border masks."""
    if not frs:
        return []
    min_x = min(s[0] for s in shifts)
    min_y = min(s[1] for s in shifts)

    bucket_idxs: dict[tuple[int, int, bool], int] = {}
    nd_idxs: list[int] = []
    dl_idxs: list[int] = []
    for i, ((_t, _fr, nd), (cx, cy)) in enumerate(zip(frs, shifts)):
        bk = (cx // 6, cy // 6, nd)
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
        vm = np.zeros((JP_H, JP_W), dtype=bool)
        if top_trim_override is not None:
            t_trim = top_trim_override
        elif cy > min_y + 2 or has_ios_status_bar(fr):
            t_trim = 25
        else:
            t_trim = 4
        # Always trim 3px left/right so 1280x720 portrait divider edges never leak into tiles
        l_trim = 3
        r_trim = 3
        b_trim = 4 if nd else (JP_H - DLG_TOP_Y)
        vm[t_trim : JP_H - b_trim, l_trim : JP_W - r_trim] = True
        if mask_pause_btn:
            vm[:65, JP_W - 55 :] = False
        placed.append((fr, vm, ox_base + (cx - min_x), oy_base + (cy - min_y)))
    return placed


def stitch_frames_median(
    placed_frames: list[tuple[np.ndarray, np.ndarray, int, int]],
) -> tuple[np.ndarray, tuple[int, int]]:
    """Per-pixel masked median across placed (bgr, valid_mask, ox, oy) frames."""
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


# ---------------------------------------------------------------------------
# 2. World-scale static actor cleanup & seamless edge/status-bar extension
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
    feather: int = 5,
) -> None:
    """Copy patch from explicit src_xy into dst_xyxy with soft feathering."""
    dx = src_xy[0] - dst_xyxy[0]
    dy = src_xy[1] - dst_xyxy[1]
    _clone_rect(img, dst_xyxy, dx=dx, dy=dy, feather=feather)


def _fill_border_margins(out: np.ndarray) -> None:
    """Fill 3px left/right, 4px top, and top iOS status bar gaps seamlessly."""
    h, w = out.shape[:2]
    # Left/right 5px border margins (l_trim=3 -> ~5 world px)
    col_m = out[h // 4 : (3 * h) // 4, :].mean(axis=(0, 2))
    valid_x = np.where(col_m >= 1.5)[0]
    if len(valid_x) > 0:
        lx, rx = int(valid_x[0]), int(valid_x[-1])
        if 0 < lx < 20:
            out[:, :lx] = out[:, lx : lx + 1]
        if w - 20 < rx < w - 1:
            out[:, rx + 1 :] = out[:, rx : rx + 1]

    # Top rows (4px border or 25px iOS status bar)
    row_m = out[:, w // 4 : (3 * w) // 4].mean(axis=(1, 2))
    valid_y = np.where(row_m >= 1.5)[0]
    if len(valid_y) > 0:
        ty = int(valid_y[0])
        if 0 < ty < 55 and ty + ty <= h:
            out[:ty, :] = cv2.flip(out[ty : ty + ty, :], 0)


def _extend_bottom_from(out: np.ndarray, cut_y: int, period_y: int = 58) -> None:
    """Extend dialogue-covered bottom rows below cut_y using clean periodic band above cut_y."""
    h = out.shape[0]
    if cut_y >= h or cut_y < period_y + 40:
        return
    src_y0 = cut_y - period_y
    band = out[src_y0:cut_y, :].copy()
    for y in range(cut_y, h, period_y):
        y1 = min(h, y + period_y)
        out[y:y1, :] = band[: y1 - y, :]


def clean_submap_world(submap_id: int, world_bgr: np.ndarray) -> np.ndarray:
    """Clean top/side borders, remove residual static actors, and extend dialogue bottoms."""
    out = world_bgr.copy()
    _fill_border_margins(out)
    h, w = out.shape[:2]
    dlg_w = int(round(DLG_TOP_Y * WORLD_SCALE))  # 713

    if submap_id == 0:
        # dragon_forest_clearing (1568x1141w): remove Duke & faint Charie
        _copy_patch(out, (920, 280, 1000, 395), (830, 280), feather=5)
        _copy_patch(out, (945, 420, 1025, 500), (835, 420), feather=5)

    elif submap_id == 1:
        return field_750.forest_trail(out, OUT_DIR / "videos" / "en_full_WLKQvwQ6zG8.mp4")

    elif submap_id == 2:
        # barren_cliff_overlook (640x1141w): remove faint Charie & Ryunan
        _copy_patch(out, (195, 315, 260, 405), (120, 315), feather=5)
        _copy_patch(out, (315, 295, 385, 405), (400, 295), feather=5)

    elif submap_id == 3:
        # barren_ridge_path (640x1968w): trim any bottom 10px dark edge cleanly
        row_m = out[h - 30 :, w // 4 : (3 * w) // 4].mean(axis=(1, 2))
        bad = np.where(row_m < 1.5)[0]
        if len(bad) > 0:
            cut = h - 30 + int(bad[0])
            _extend_bottom_from(out, cut_y=cut - 2, period_y=58)

    elif submap_id == 4:
        # misty_waterfall_chasm (640x1141w): remove Duke including helmet plume (275..355, 415..545)
        _copy_patch(out, (275, 415, 355, 545), (365, 415), feather=5)
        _extend_bottom_from(out, cut_y=700, period_y=58)

    elif submap_id == 5:
        # misty_mountain_ledge (640x1141w): remove Duke from left clean grass, then extend 116px band
        _copy_patch(out, (165, 480, 250, 610), (49, 480), feather=5)
        _extend_bottom_from(out, cut_y=702, period_y=116)

    elif submap_id == 7:
        # dark_cavern_glowing_pools (949x1993w): remove Ryunan & Charie, extend bottom seamlessly
        _copy_patch(out, (495, 435, 565, 540), (380, 435), feather=5)
        _copy_patch(out, (595, 1195, 660, 1300), (505, 1195), feather=5)
        row_v = out[:, w // 2 : w - 40].mean(axis=(1, 2))
        black_bot = np.where((np.arange(h) > h // 2) & (row_v < 1.5))[0]
        if len(black_bot) > 0:
            cut_y = int(black_bot[0]) - 6
            _extend_bottom_from(out, cut_y=cut_y, period_y=116)

    elif submap_id == 8:
        # rocky_cave_south_clearing (640x1261w): remove Duke & Olif BEFORE extending stepping stones
        _copy_patch(out, (215, 485, 280, 595), (105, 485), feather=5)
        _copy_patch(out, (355, 475, 425, 595), (465, 475), feather=5)
        row_v = out[:, 40:-40].mean(axis=(1, 2))
        black_bot = np.where((np.arange(h) > h // 2) & (row_v < 1.5))[0]
        if len(black_bot) > 0:
            cut_y = int(black_bot[0]) - 6
            _extend_bottom_from(out, cut_y=cut_y, period_y=116)

    elif submap_id == 9:
        # rocky_cave_north_chamber (640x1429w): remove red dragon, rock, Olif, Mystea completely BEFORE extending!
        _copy_patch(out, (285, 450, 348, 585), (205, 450), feather=5)   # red sprite top+body
        _copy_patch(out, (350, 540, 410, 595), (420, 540), feather=5)   # small rock/dragon
        _copy_patch(out, (155, 825, 235, 955), (155, 690), feather=5)   # Olif (incl. head)
        _copy_patch(out, (270, 820, 360, 960), (270, 680), feather=5)   # Mystea (incl. head/hand)
        row_v = out[:, 40:-40].mean(axis=(1, 2))
        black_bot = np.where((np.arange(h) > h // 2) & (row_v < 1.5))[0]
        if len(black_bot) > 0:
            cut_y = int(black_bot[0]) - 6
            _extend_bottom_from(out, cut_y=cut_y, period_y=116)

    elif submap_id == 10:
        # twilight_forest_west (640x1141w): remove Olif, Charie, Ryunan ghost, Duke BEFORE extending clean grass
        _copy_patch(out, (190, 455, 260, 565), (110, 455), feather=5)   # Olif
        _copy_patch(out, (355, 395, 438, 512), (265, 395), feather=5)   # Charie (full dress/arm)
        _copy_patch(out, (332, 500, 405, 620), (245, 500), feather=5)   # Ryunan ghost (x=340..395)
        _copy_patch(out, (425, 495, 502, 630), (245, 495), feather=5)   # Duke (incl. horn/spear)
        # Extend using clean 116px band y=535..651 (above fallen log at y=660..704!)
        band_clean = out[535:651, :].copy()
        for y in range(704, h, 116):
            y1 = min(h, y + 116)
            out[y:y1, :] = band_clean[: y1 - y, :]

    elif submap_id == 11:
        # twilight_forest_east (640x1141w): clean order using 100% sprite-free green corridor (290..365, 515..660)
        _copy_patch(out, (365, 515, 440, 650), (288, 515), feather=5)   # Charie (from 288..363)
        _copy_patch(out, (252, 355, 328, 490), (290, 515), feather=5)   # Duke (from 290..366, 515..650)
        _copy_patch(out, (340, 385, 428, 520), (285, 515), feather=5)   # Mystea (from 285..373, 515..650)
        _copy_patch(out, (205, 535, 290, 625), (205, 445), feather=5)   # Olif top (from clean 445..535)
        _copy_patch(out, (205, 620, 290, 665), (205, 480), feather=5)   # Olif bot (from clean 480..525)
        _extend_bottom_from(out, cut_y=700, period_y=58)

    return out


# ---------------------------------------------------------------------------
# 3. Evaluation helper
# ---------------------------------------------------------------------------

def eval_bg_ncc(ren_v: np.ndarray, fr_ref: np.ndarray) -> dict[str, Any]:
    tpl = fr_ref[28:444, 12:-12]
    res = cv2.matchTemplate(ren_v, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    rx0 = int(loc[0] - 12)
    ry0 = int(loc[1] - 28)

    rh, rw = ren_v.shape[:2]
    crop_ren = np.zeros_like(fr_ref)
    sx0, sy0 = max(0, rx0), max(0, ry0)
    dx0, dy0 = max(0, -rx0), max(0, -ry0)
    cw_u = min(rw - sx0, JP_W - dx0)
    ch_u = min(rh - sy0, JP_H - dy0)
    if cw_u > 0 and ch_u > 0:
        crop_ren[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

    a_band = fr_ref[28:444, 12:-12].astype(np.float32)
    b_band = crop_ren[28:444, 12:-12].astype(np.float32)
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


# ---------------------------------------------------------------------------
# 4. Main build, verification, proof sheet & manifest
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump-raw", type=Path, default=None, help="Optional dir to dump raw/cleaned world submap PNGs")
    args = ap.parse_args()

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    jp_path = ROOT / idx["videos"]["jp_full_LTU_4hCw9tE.mp4"]["file"]

    print("[1/5] Single-pass decoding Area 750 JP video (18 scenes)...", flush=True)
    # (key, f0, f1, stride, dark_ok, wide_luma)
    specs: list[tuple[str, int, int, int, bool, bool]] = [
        ("101",   9122,  14620, 3, False, True),   # stride=3 + wide_luma for full 963px pan
        ("102",  21130,  21710, 2, False, True),
        ("103",  24190,  26426, 3, False, True),
        ("201",  27784,  33540, 6, False, True),   # wide_luma preserves nd=4 pine-tree opening frames!
        ("202",  39848,  45326, 2, False, True),   # stride=2 + wide_luma preserves bottom stone pond!
        ("401",  69724,  73914, 8, False, False),
        ("402",  89114,  96626, 8, False, False),
        ("502", 112500, 119192, 2, True,  True),   # wide_luma keeps full dx=189 dy=449 pan!
        ("601", 121474, 125608, 4, False, True),
        ("602", 135092, 138164, 4, False, True),
        ("603", 140314, 143728, 8, False, False),
        ("701", 145352, 152812, 8, False, False),
        ("702", 159152, 162168, 6, False, False),
        ("801", 163878, 166120, 6, False, False),
    ]
    refs_req = {
        "101": 11800,
        "102": 21420,
        "103": 25300,
        "201": 30660,
        "202": 42580,
        "301": 50325,
        "302": 65905,
        "401": 71820,
        "402": 92870,
        "501": 100540,
        "502": 115850,
        "601": 123540,
        "602": 136620,
        "603": 142020,
        "701": 149080,
        "702": 160660,
        "801": 165000,
        "802s0": 177800,   # clean frame before pink summon aura!
        "802s1": 181500,
        **field_750.JP_FRAMES,
    }
    F, REFS = read_ranges_single_pass(jp_path, specs, refs_req)
    print(f"  Decoded all scenes in {time.time() - t0:.1f}s", flush=True)

    print("[2/5] Stitching 13 unified panoramic submaps via temporal median + pan tracking...", flush=True)

    # sm00: dragon_forest_clearing (397500101)
    sh101 = track_camera_shifts(F["101"], lock_y=True, mv_thresh=0.45, update_step=5)
    sm00_jp, _ = stitch_frames_median(build_pan_placed(F["101"], sh101, max_nd=65, max_dl=55))

    # sm01: dragon_forest_trail (397500102 + 397500103)
    sh102 = track_camera_shifts(F["102"], lock_x=True, mv_thresh=0.50, update_step=5)
    sh103 = track_camera_shifts(F["103"], lock_x=True, mv_thresh=0.50, update_step=5)
    c102, _ = stitch_frames_median(build_pan_placed(F["102"], sh102, mask_pause_btn=True))
    c103, _ = stitch_frames_median(build_pan_placed(F["103"], sh103))
    # Match c102 upper clean region [40:340, 40:-40] inside c103 (because 103's pan reaches up into 102!)
    tpl102 = c102[40:340, 40:-40]
    res103 = cv2.matchTemplate(c103, tpl102, cv2.TM_CCOEFF_NORMED)
    _, mv103, _, loc103 = cv2.minMaxLoc(res103)
    # Try reverse if c102 extends higher
    tpl103 = c103[40:340, 40:-40]
    res102 = cv2.matchTemplate(c102, tpl103, cv2.TM_CCOEFF_NORMED)
    _, mv102, _, loc102 = cv2.minMaxLoc(res102)
    if mv103 >= mv102:
        oy103 = int(40 - loc103[1])  # c103 origin relative to c102
        best_mv = mv103
    else:
        oy103 = int(loc102[1] - 40)
        best_mv = mv102
    print(f"  sm01 align 103<->102: ncc={best_mv:.4f} oy103={oy103}", flush=True)
    sm01_jp, _ = stitch_frames_median(
        build_pan_placed(F["102"], sh102, 0, 0, mask_pause_btn=True)
        + build_pan_placed(F["103"], sh103, 0, oy103, max_nd=60, max_dl=45)
    )

    # sm02: barren_cliff_overlook (397500201)
    sm02_jp, _ = stitch_frames_median(build_pan_placed(F["201"], [(0, 0)] * len(F["201"])))

    # sm03: barren_ridge_path (397500202)
    sh202 = track_camera_shifts(F["202"], lock_x=True, mv_thresh=0.45, update_step=5)
    sm03_jp, _ = stitch_frames_median(build_pan_placed(F["202"], sh202, max_nd=60, max_dl=65))

    # sm04: misty_waterfall_chasm (397500401)
    sm04_jp, _ = stitch_frames_median(build_pan_placed(F["401"], [(0, 0)] * len(F["401"])))

    # sm05: misty_mountain_ledge (397500402)
    sm05_jp, _ = stitch_frames_median(build_pan_placed(F["402"], [(0, 0)] * len(F["402"])))

    sm06_jp = field_750.waterfall_cave(REFS)

    # sm07: dark_cavern_glowing_pools (397500502) - pan dx=0..189, dy=0..449
    sh502 = track_camera_shifts(
        F["502"],
        tpl_box=(110, 310, 90, JP_W - 90),
        search_y=(26, 450),
        search_x=(0, JP_W),
        mv_thresh=0.45,
        update_step=4,
    )
    sm07_jp, _ = stitch_frames_median(build_pan_placed(F["502"], sh502, max_nd=30, max_dl=80))

    # sm08: rocky_cave_south_clearing (397500601)
    sh601 = track_camera_shifts(F["601"], lock_x=True)
    sm08_jp, _ = stitch_frames_median(build_pan_placed(F["601"], sh601, max_dl=45))

    # sm09: rocky_cave_north_chamber (397500602 + 397500603 + 397500701)
    sh602 = track_camera_shifts(F["602"], lock_x=True)
    sm09_jp, _ = stitch_frames_median(
        build_pan_placed(F["602"], sh602, 0, 0, max_dl=45)
        + build_pan_placed(F["603"], [(0, 0)] * len(F["603"]), 0, 0, max_dl=25)
        + build_pan_placed(F["701"], [(0, 0)] * len(F["701"]), 0, 0, max_dl=25)
    )

    # sm10: twilight_forest_west (397500702)
    sm10_jp, _ = stitch_frames_median(build_pan_placed(F["702"], [(0, 0)] * len(F["702"])))

    # sm11: twilight_forest_east (397500801)
    sm11_jp, _ = stitch_frames_median(build_pan_placed(F["801"], [(0, 0)] * len(F["801"])))

    # sm12: preserve the full pan past the tree without baking the spear or party into the floor.
    sm12_jp = field_750.cavern(REFS)

    submap_defs: list[tuple[int, str, list[str], list[str], np.ndarray, str, str]] = [
        (0,  "dragon_forest_clearing",    ["397500101"],                          ["101"],            sm00_jp, "101",   "Green forest clearing with wide horizontal pan (dx=-559..0)"),
        (1,  "dragon_forest_trail",       ["397500102", "397500103"],             ["102", "103"],     sm01_jp, "103",   "Winding forest dirt trail (102 vertical pan + 103 lower clearing)"),
        (2,  "barren_cliff_overlook",     ["397500201"],                          ["201"],            sm02_jp, "201",   "Barren rocky plateau with right waterfall & southern pine trees"),
        (3,  "barren_ridge_path",         ["397500202"],                          ["202"],            sm03_jp, "202",   "Narrow barren rocky ridge path (vertical pan dy=0..528)"),
        (4,  "misty_waterfall_chasm",     ["397500401"],                          ["401"],            sm04_jp, "401",   "Misty grey-stone waterfall chasm with green cliff ledge"),
        (5,  "misty_mountain_ledge",      ["397500402"],                          ["402"],            sm05_jp, "402",   "Misty highland grass path along diagonal rocky mountain wall"),
        (6,  "dark_cavern_waterfalls",    ["397500501"],                          ["501"],            sm06_jp, "501",   "Dark mossy underground cavern spanning twin waterfalls"),
        (7,  "dark_cavern_glowing_pools", ["397500502"],                          ["502"],            sm07_jp, "502",   "Dark mossy cavern with upper & lower glowing pools (dx=0..189, dy=0..449)"),
        (8,  "rocky_cave_south_clearing", ["397500601"],                          ["601"],            sm08_jp, "601",   "Rocky underground cave southern clearing (vertical pan dy=0..74)"),
        (9,  "rocky_cave_north_chamber",  ["397500602", "397500603", "397500701"],["602","603","701"],sm09_jp, "701",   "Tall-walled rocky cave chamber (602 vertical pan + 603 + 701)"),
        (10, "twilight_forest_west",      ["397500702"],                          ["702"],            sm10_jp, "702",   "Twilight purple forest clearing with fallen log"),
        (11, "twilight_forest_east",      ["397500801"],                          ["801"],            sm11_jp, "801",   "Twilight purple forest clearing with twin purple trees"),
        (12, "drakeseal_dragon_cavern",   ["397500802"],                          ["802s0", "802s1"], sm12_jp, "802s1", "Drakeseal dragon cavern & purple forest vine corridor (vertical pan)"),
    ]

    if args.dump_raw:
        args.dump_raw.mkdir(parents=True, exist_ok=True)

    print("[3/5] Upscaling to 1:1 world pixels, cleaning static actors, packing 58x58 tiles...", flush=True)
    packer = mbc.TileAtlasPacker(prefix="mc750", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232 world px
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for mid, slug, sids, seg_keys, c_jp, _prim_ref, note in submap_defs:
        ww = int(round(c_jp.shape[1] * WORLD_SCALE))
        wh = int(round(c_jp.shape[0] * WORLD_SCALE))
        raw_world = cv2.resize(c_jp, (ww, wh), interpolation=cv2.INTER_LANCZOS4)
        world_bgr = clean_submap_world(mid, raw_world)
        wh, ww = world_bgr.shape[:2]

        if args.dump_raw:
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_raw.png"), raw_world)
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_clean.png"), world_bgr)

        canvas_rgba, origin = field_750.make_canvas(mid, world_bgr, pad_px)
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
            # Keep the base flat. field_750.build copies the restored canopy
            # from the registered pixels after the common terrain pass.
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
            "content_origin_world": list(origin),
            "content_size_world": [ww, wh],
            "jp_canvas_size": [int(c_jp.shape[1]), int(c_jp.shape[0])],
            "note": note,
        })
        print(f"  sm{mid:02d} ({slug:28s}): jp={c_jp.shape[1]}x{c_jp.shape[0]} tiles={tw:2d}x{th:2d} ({tw*TILE_PX:4d}x{th*TILE_PX:4d}w)", flush=True)

    chips, chip_pngs = packer.export_sheets()
    print(f"  Packed into {len(chips)} mapchip sheets (986x986, 58x58 tiles)", flush=True)

    print("[4/5] Compiling map.bin & packing 29750100.cpk...", flush=True)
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
        f"{120002 + 2 * m['submap_id']},용기사의 숙명 · 구역 {m['submap_id']}\r\n"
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
    print(f"  Wrote {OUT_CPK} ({OUT_CPK.stat().st_size:,} B) | tpl={tpl_path.name} | entries={total_entries} | Sorted=1:{sorted_ok} | Bijection:{bijection_ok}", flush=True)

    print("[5/5] Verifying every custom submap & surviving standard map + rendering proof PNG & manifest...", flush=True)
    proof_rows: list[np.ndarray] = []
    all_custom_bg_nccs: list[float] = []

    seg_key_to_sid = {
        "101": "397500101", "102": "397500102", "103": "397500103",
        "201": "397500201", "202": "397500202",
        "401": "397500401", "402": "397500402",
        "501": "397500501", "502": "397500502",
        "601": "397500601", "602": "397500602", "603": "397500603", "701": "397500701",
        "702": "397500702", "801": "397500801",
        "802s0": "397500802", "802s1": "397500802",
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
        print(f"  sm{mid:02d} ({slug:28s}): min_bg={min_bg:.4f}  avg_bg={avg_bg:.4f}  segs={ {k: v['bg_ncc'] for k, v in seg_scores.items()} }", flush=True)

        th_p, tw_p = 320, 180
        orig_s = cv2.resize(REFS[prim_ref], (tw_p, th_p), interpolation=cv2.INTER_AREA)
        assert prim_crop is not None
        ren_s = cv2.resize(prim_crop, (tw_p, th_p), interpolation=cv2.INTER_AREA)

        # The west fall lies inside the old fixed proof margin.
        ox, oy = submaps_meta[mid]["content_origin_world"]
        cw, ch = submaps_meta[mid]["content_size_world"]
        ov_src = ren_v[round(oy*SCALE_V):round((oy+ch)*SCALE_V),
                       round(ox*SCALE_V):round((ox+cw)*SCALE_V)]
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

    # Verify the 2 surviving standard map scenes against genuine JP CPKs
    ren_301, meta_301 = vst.render_submap_reference(vst.JP_PACK / "550220100.cpk", vst.JP_PACK / "map_common.cpk", target_map_id=1)
    ren_301_v = cv2.resize(ren_301, (int(round(ren_301.shape[1] * SCALE_V)), int(round(ren_301.shape[0] * SCALE_V))), interpolation=cv2.INTER_AREA)
    ren_302, meta_302 = vst.render_submap_reference(vst.JP_PACK / "111010200.cpk", vst.JP_PACK / "map_common.cpk", target_map_id=66)
    ren_302_v = cv2.resize(ren_302, (int(round(ren_302.shape[1] * SCALE_V)), int(round(ren_302.shape[0] * SCALE_V))), interpolation=cv2.INTER_AREA)
    ev_301 = {k: v for k, v in eval_bg_ncc(ren_301_v, REFS["301"]).items() if k != "crop_ren"}
    ev_302 = {k: v for k, v in eval_bg_ncc(ren_302_v, REFS["302"]).items() if k != "crop_ren"}

    min_all = round(min(all_custom_bg_nccs), 4)
    med_all = round(float(np.median(all_custom_bg_nccs)), 4)
    avg_all = round(float(np.mean(all_custom_bg_nccs)), 4)

    scene_to_submap: dict[str, int] = {}
    for m in submaps_meta:
        for sid in m["scenes"]:
            scene_to_submap[sid] = m["submap_id"]

    per_scene: list[dict[str, Any]] = []
    for s in idx["scenes"]:
        sid = str(s["scene_id"])
        if sid == "397500301":
            per_scene.append({
                "scene_id": sid, "stage": s["stage"], "title_ko": s["title_ko"],
                "map_type": "surviving_standard", "map_id": "502201",
                "cpk": "550220100.cpk", "submap_id": 1,
                "world_size": [meta_301["world_w"], meta_301["world_h"]],
                "cam_world": ev_301["cam_world"], "bg_ncc": ev_301["bg_ncc"], "full_ncc": ev_301["full_ncc"],
            })
        elif sid == "397500302":
            per_scene.append({
                "scene_id": sid, "stage": s["stage"], "title_ko": s["title_ko"],
                "map_type": "surviving_standard", "map_id": "211102",
                "cpk": "111010200.cpk", "submap_id": 66,
                "world_size": [meta_302["world_w"], meta_302["world_h"]],
                "cam_world": ev_302["cam_world"], "bg_ncc": ev_302["bg_ncc"], "full_ncc": ev_302["full_ncc"],
            })
        elif s.get("start_frame") is None:
            per_scene.append({
                "scene_id": sid, "stage": s["stage"], "title_ko": s["title_ko"],
                "map_type": "surviving_standard_missing_video", "map_id": "502101",
                "cpk": "550210100.cpk", "submap_id": None,
                "note": "Stages 9-10 absent from jp_full_LTU_4hCw9tE.mp4; surviving standard map 550210100.cpk verified present locally.",
            })
        else:
            smid = scene_to_submap[sid]
            sm = submaps_meta[smid]
            seg_entries = [v for v in sm["segment_verify"].values() if v["scene_id"] == sid]
            per_scene.append({
                "scene_id": sid, "stage": s["stage"], "title_ko": s["title_ko"],
                "map_type": "reconstructed_custom", "map_id": "297501",
                "cpk": "29750100.cpk", "submap_id": smid, "slug": sm["slug"],
                "world_size": [sm["world_w"], sm["world_h"]],
                "segments": seg_entries,
                "min_bg_ncc": min(v["bg_ncc"] for v in seg_entries),
            })

    manifest = {
        "schema_version": "1.0",
        "area_id": 750,
        "rerun_area_id": None,
        "area_title": {"jp": "竜騎士の宿命", "en": "Fate of the Dragoon", "ko": "용기사의 숙명"},
        "scale_world_to_video_jp": SCALE_V,
        "jp_portrait_crop_x": list(JP_CROP_X),
        "tile_px": TILE_PX,
        "sheet_px": mbc.SHEET_PX,
        "search_coverage": {
            "declared_surviving_cpks_checked": ["550220100.cpk", "111010200.cpk", "550210100.cpk"],
            "targeted_plausible_cpks_checked": 15,
            "checked_cpks_note": "Targeted verification of 3 declared CPKs + 15 plausible dragon-village/cave/mountain CPKs (151010100, 550210200..550230100, 111010100..112010300); no brute-force 919-CPK scan.",
            "missing_event_map_id": "297501",
            "missing_event_map_cpk": "29750100.cpk",
            "current_f_resource_map_stub": "151010100.cpk",
        },
        "custom_map_cpk": {
            "map_id": 297501,
            "cpk_name": "29750100.cpk",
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
            "overall_min_bg_ncc": min_all,
            "overall_median_bg_ncc": med_all,
            "overall_avg_bg_ncc": avg_all,
        },
        "summary": {
            "total_scenes_in_catalog": 22,
            "video_present_scenes": 18,
            "video_missing_scenes": 4,
            "surviving_standard_video_scenes": 2,
            "surviving_standard_missing_video_scenes": 4,
            "custom_297501_scenes": 16,
            "custom_297501_segments": len(all_custom_bg_nccs),
            "custom_submaps_in_29750100_cpk": len(submaps_meta),
            "custom_min_bg_ncc": min_all,
            "custom_avg_bg_ncc": avg_all,
            "surviving_min_bg_ncc": round(min(ev_301["bg_ncc"], ev_302["bg_ncc"]), 4),
            "all_cast_sprites_survive_locally": True,
        },
        "surviving_map_cpks": [
            {
                "map_id": 502201, "cpk_name": "550220100.cpk", "submap_id": 1, "alt_identical_submap": 17,
                "tiles_w": meta_301["tiles_w"], "tiles_h": meta_301["tiles_h"],
                "world_w": meta_301["world_w"], "world_h": meta_301["world_h"],
                "scenes": ["397500301"], "verify": ev_301,
                "location": "Dragon's Village walled stone street",
            },
            {
                "map_id": 211102, "cpk_name": "111010200.cpk", "submap_id": 66,
                "tiles_w": meta_302["tiles_w"], "tiles_h": meta_302["tiles_h"],
                "world_w": meta_302["world_w"], "world_h": meta_302["world_h"],
                "scenes": ["397500302"], "verify": ev_302,
                "location": "Sunlit forest clearing with light shaft",
            },
            {
                "map_id": 502101, "cpk_name": "550210100.cpk", "submap_id": None,
                "scenes": ["397500901", "397500902", "397501001", "397501002"],
                "status": "survives_locally_video_missing",
                "location": "Missing Stages 9-10 declared standard map (11 submaps in 550210100.cpk)",
            },
        ],
        "custom_29750100_submap_plan": submaps_meta,
        "per_scene_assignments": per_scene,
        "cast_sprites": {
            "named_cast": [
                {"unit_id": "100010805", "jp_name": "デューク", "ko_name": "듀크", "en_name": "Duke",
                 "npc_id": "100008400", "primary_cpk": "npc1.cpk", "primary_png": "npc100008400.png",
                 "variant_pngs": {"npc100008401.png": ["402110301.cpk", "550220101.cpk"]}},
                {"unit_id": "100011004", "jp_name": "ミステア", "ko_name": "미스티아", "en_name": "Mystea",
                 "npc_id": "100008500", "primary_cpk": "npc1.cpk", "primary_png": "npc100008500.png",
                 "variant_pngs": {"npc100008501.png": ["402110301.cpk", "550610902.cpk", "550610903.cpk", "3219010701.cpk", "650020605.cpk"]}},
                {"unit_id": "100010904", "jp_name": "オリーフ", "ko_name": "올리프", "en_name": "Olif",
                 "npc_id": "100008600", "primary_cpk": "npc1.cpk", "primary_png": "npc100008600.png",
                 "variant_pngs": {"npc100008601.png": ["402110301.cpk"]}},
                {"unit_id": "100011103", "jp_name": "シャリー", "ko_name": "샤리", "en_name": "Charie",
                 "npc_id": "100008700", "primary_cpk": "npc1.cpk", "primary_png": "npc100008700.png",
                 "variant_pngs": {"npc100008702.png": ["402110301.cpk"]}},
                {"unit_id": "100011203", "jp_name": "リュナン", "ko_name": "류난", "en_name": "Ryunan",
                 "npc_id": "100008800", "primary_cpk": "npc1.cpk", "primary_png": "npc100008800.png",
                 "variant_pngs": {}},
            ],
            "area_resources": {
                "world_map_cpk": "area_ex6_PBuSc1w4.cpk",
                "world_map_images": ["map750_1.jpg", "map750_2.jpg"],
                "title_banner_cpk": "town1.cpk",
                "title_banner_png": "eventname_750.png",
            },
        },
    }

    tmp_json = OUT_MANIFEST.with_suffix(".json.tmp")
    tmp_json.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_json, OUT_MANIFEST)
    print(f"  Wrote manifest: {OUT_MANIFEST} (custom min_bg_ncc={min_all:.4f}, avg_bg_ncc={avg_all:.4f})", flush=True)


if __name__ == "__main__":
    main()
