#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29828100.cpk (19 submaps) for Area 828.

Area 828 (천궁을 누비는 꿈 / 天穹翔ける夢 / Taking to the Skies · Cid, 18 scenes):
  - All 18 story missions (8280101..8280807) declare map_id=298281 (29828100.cpk)
    in F_MISSION_MST (stubbed to 151010100.cpk in F_RESOURCE_MAP_MST), 1:1 scene-per-mission,
    requiring 0 _SCENE_MAP_OVERRIDES entries.
  - Video sources:
      * 16 JP 480p scenes (Stages 1-3, 5-8): upright 280x480 portrait crops.
      * 2 EN 720p Stage 4 scenes (398280401, 398280402): upright en_desktop_QBGUaK-Odrc.mp4
        418x716 portrait crops (NEVER 90-deg rotated en_mobile_5N9xJzzu13Y.mp4).
      * EN 720p (en_desktop_QBGUaK-Odrc.mp4) covers 17/18 scenes at 5-13x higher sharpness
        than JP 480p and is used as crisp primary texture source where available, with JP 480p
        filling 398280202 (JP-only), 398280701 p0/p1 (skipped in EN compilation), and top-left
        [<<SKIP] / top-right [||] corners.

Submaps in 29828100.cpk (unique prefix c828_mc_):
  sm00 museum_portrait_gallery       : 398280101(p0) + 398280803(p2)
  sm01 dwarf_molten_forge_workroom   : 398280102 + 398280201
  sm02 dwarf_three_furnace_corridor  : 398280101(p5) + 398280301 + 398280401(p0b) + 398280502
                                       + 398280601 + 398280602 + 398280701(p1..p3) + 398280702
  sm03 airship_hangar_dock           : 398280401(p0a) + 398280701(p0)
  sm04 dwarf_stone_hall              : 398280401(p1) + 398280402
  sm05 dwarf_workshop_office         : 398280302(p0)
  sm06 port_town_harbor_pier         : 398280302(p1)
  sm07 town_shop_interior            : 398280202(p0)
  sm08 village_banner_road           : 398280202(p1)
  sm09 forest_camp_trail             : 398280303
  sm10 village_well_clearing         : 398280501
  sm11 airship_tower_hall            : 398280801(p0)
  sm12 airship_bridge_cabin          : 398280801(p1) + 398280802(p0)
  sm13 airship_aft_deck_sky          : 398280802(p1)
  sm14 airship_fore_deck_sky         : 398280803(p0a)
  sm15 mountain_cliff_valley         : 398280803(p1)
  sm16 sky_clouds_void               : 398280802(p2a) + 398280803(p0b)
  sm17 green_wind_vortex             : 398280802(p2b)
  sm18 ending_black_void             : 398280803(p3) + 398280101(p1..p4)

Outputs (under build/out/story_reconstruct/828/):
  - 29828100.cpk
  - custom_map_proof_sheet.png
  - map_build_summary.json

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_828_custom_map.py
"""
from __future__ import annotations

import argparse
import concurrent.futures
import io
import json
import os
import re
import subprocess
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

AREA_ID = 828
CUSTOM_MAP_ID = 298281
CUSTOM_MAP_CPK = "29828100.cpk"
TEXTURE_PREFIX = "c828_mc"

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "828"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
EVENTS_SUMMARY_JSON = OUT_DIR / "events_30fps" / "summary.json"
OUT_CPK = OUT_DIR / CUSTOM_MAP_CPK
OUT_PROOF = OUT_DIR / "custom_map_proof_sheet.png"
OUT_SUMMARY = OUT_DIR / "map_build_summary.json"

WORLD_VIEW_W = 640
WORLD_VIEW_H = 1096
DLG_TOP_EN = 668     # EN 447/716 -> 684.2 in 1096h (-16px shadow margin)
DLG_TOP_JP = 688     # JP 309/480 -> 705.5 in 1096h (-17px shadow margin)
TILE_PX = mbc.TILE_PX  # 58
BORDER_TILES = 4       # 232 world px black border on all 4 sides

_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")


# ---------------------------------------------------------------------------
# 1. Fast ffmpeg segment decoding, masking, pan tracking & median stitching
# ---------------------------------------------------------------------------

def _is_dlg(fr: np.ndarray, is_en: bool) -> bool:
    y0 = 720 if is_en else 740
    y1 = 980 if is_en else 1015
    box = fr[y0:y1, 40:-40]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    m = float(box.mean())
    return ((b > r + 10.0) and (b > 14.0)) or (m < 15.0)


def _is_flashback_border(fr: np.ndarray) -> bool:
    """Detect sepia/white vignette border used in flashback overlays (e.g. 402, 602_p1)."""
    left_m = float(fr[140:460, 4:14].mean())
    right_m = float(fr[140:460, -14:-4].mean())
    return min(left_m, right_m) > 130.0


def decode_ffmpeg_segment(
    video_path: Path,
    crop_x: tuple[int, int],
    crop_y: tuple[int, int],
    t0: float,
    t1: float,
    fps_out: float,
    is_en: bool,
    dark_ok: bool = False,
    allow_bright: bool = False,
    skip_windows: list[tuple[float, float]] | None = None,
    no_flashback: bool = False,
) -> list[tuple[float, np.ndarray, bool]]:
    """Decode [t0, t1] directly to 640x1096 BGR frames via ffmpeg."""
    if "en_mobile" in video_path.name:
        raise ValueError(f"Refusing rotated video {video_path.name}")
    cx0, cx1 = crop_x
    cy0, cy1 = crop_y
    cw, ch = cx1 - cx0, cy1 - cy0
    dur = max(0.3, t1 - t0)
    interp = "area" if cw > WORLD_VIEW_W else "lanczos"
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{max(0.0, t0):.3f}",
        "-t", f"{dur:.3f}",
        "-i", str(video_path),
        "-vf", f"fps={fps_out:.4f},crop={cw}:{ch}:{cx0}:{cy0},scale={WORLD_VIEW_W}:{WORLD_VIEW_H}:flags={interp},format=bgr24",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    raw = subprocess.check_output(cmd)
    fbytes = WORLD_VIEW_W * WORLD_VIEW_H * 3
    n = len(raw) // fbytes
    arr = np.frombuffer(raw[: n * fbytes], dtype=np.uint8).reshape((n, WORLD_VIEW_H, WORLD_VIEW_W, 3))

    raw_items: list[tuple[float, np.ndarray, bool, float, float]] = []
    for i in range(n):
        ts = t0 + (i + 0.5) / fps_out
        if skip_windows and any(a <= ts <= b for a, b in skip_windows):
            continue
        fr = arr[i].copy()
        if no_flashback and (not allow_bright) and _is_flashback_border(fr):
            continue
        pf = fr[80:600, 24:-24]
        m = float(pf.mean())
        p95 = float(np.percentile(pf, 95))
        rb = float(pf[:, :, 2].mean() - pf[:, :, 0].mean())
        if allow_bright:
            ok_luma = m >= 20.0 and m <= 235.0
        elif dark_ok:
            ok_luma = p95 >= 14.0 and m <= 195.0 and not (p95 >= 250.0 and m > 150.0)
        else:
            ok_luma = 16.0 <= m <= 195.0 and not (p95 >= 250.0 and m > 150.0)
        if ok_luma:
            raw_items.append((ts, fr, not _is_dlg(fr, is_en), m, rb))

    if not raw_items:
        return []
    if allow_bright:
        return [(ts, fr, nd) for ts, fr, nd, _, _ in raw_items]
    med_m = float(np.median([x[3] for x in raw_items]))
    med_rb = float(np.median([x[4] for x in raw_items]))
    if dark_ok:
        kept = [(ts, fr, nd) for ts, fr, nd, m, rb in raw_items if abs(rb - med_rb) <= 42.0 and m <= max(145.0, 1.9 * med_m)]
        return kept if len(kept) >= max(3, len(raw_items) // 3) else [(ts, fr, nd) for ts, fr, nd, _, _ in raw_items]
    tight = [(ts, fr, nd) for ts, fr, nd, m, rb in raw_items if 0.80 * med_m <= m <= 1.22 * med_m and abs(rb - med_rb) <= 28.0]
    if len(tight) >= max(4, int(len(raw_items) * 0.40)):
        return tight
    wide = [(ts, fr, nd) for ts, fr, nd, m, _ in raw_items if 0.65 * med_m <= m <= 1.40 * med_m]
    return wide if len(wide) >= max(3, len(raw_items) // 3) else [(ts, fr, nd) for ts, fr, nd, _, _ in raw_items]


def grab_ref_frame(
    video_path: Path,
    crop_x: tuple[int, int],
    crop_y: tuple[int, int],
    t_sec: float,
) -> np.ndarray:
    if "en_mobile" in video_path.name:
        raise ValueError(f"Refusing rotated video {video_path.name}")
    cx0, cx1 = crop_x
    cy0, cy1 = crop_y
    cw, ch = cx1 - cx0, cy1 - cy0
    interp = "area" if cw > WORLD_VIEW_W else "lanczos"
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{max(0.0, t_sec):.3f}",
        "-i", str(video_path),
        "-frames:v", "1",
        "-vf", f"crop={cw}:{ch}:{cx0}:{cy0},scale={WORLD_VIEW_W}:{WORLD_VIEW_H}:flags={interp},format=bgr24",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    raw = subprocess.check_output(cmd)
    fbytes = WORLD_VIEW_W * WORLD_VIEW_H * 3
    assert len(raw) >= fbytes, f"Failed to grab ref frame @ {t_sec}s in {video_path.name}"
    return np.frombuffer(raw[:fbytes], dtype=np.uint8).reshape((WORLD_VIEW_H, WORLD_VIEW_W, 3)).copy()


def track_camera_shifts(
    frs: list[tuple[float, np.ndarray, bool]],
    search_pad: int = 280,
    lock_x: bool = False,
    lock_y: bool = False,
    tpl_box: tuple[int, int, int, int] = (96, 540, 120, 520),
    update_step: int = 8,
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
        sy1 = y1 if lock_y else min(655, y1 + search_pad)
        res = cv2.matchTemplate(fr[sy0:sy1, sx0:sx1], tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv > 0.48:
            dx = 0 if lock_x else (x0 - (sx0 + loc[0]))
            dy = 0 if lock_y else (y0 - (sy0 + loc[1]))
            cx, cy = rx + dx, ry + dy
            shifts.append((cx, cy))
            if abs(dx) >= update_step or abs(dy) >= update_step:
                ref = fr
                rx, ry = cx, cy
        else:
            # Try smaller core template (160:460, 160:480) for fast diagonal pans
            cy0, cy1, cx0, cx1 = 160, 460, 160, 480
            csx0 = cx0 if lock_x else max(0, cx0 - search_pad)
            csx1 = cx1 if lock_x else min(WORLD_VIEW_W, cx1 + search_pad)
            csy0 = cy0 if lock_y else max(0, cy0 - search_pad)
            csy1 = cy1 if lock_y else min(655, cy1 + search_pad)
            res_c = cv2.matchTemplate(fr[csy0:csy1, csx0:csx1], ref[cy0:cy1, cx0:cx1], cv2.TM_CCOEFF_NORMED)
            _, mvc, _, loc_c = cv2.minMaxLoc(res_c)
            if mvc > 0.56:
                dx = 0 if lock_x else (cx0 - (csx0 + loc_c[0]))
                dy = 0 if lock_y else (cy0 - (csy0 + loc_c[1]))
                cx, cy = rx + dx, ry + dy
                shifts.append((cx, cy))
                ref = fr
                rx, ry = cx, cy
                continue
            res0 = cv2.matchTemplate(fr[sy0:sy1, sx0:sx1], ref0[y0:y1, x0:x1], cv2.TM_CCOEFF_NORMED)
            _, mv0, _, loc0 = cv2.minMaxLoc(res0)
            if mv0 > 0.58:
                dx0 = 0 if lock_x else (x0 - (sx0 + loc0[0]))
                dy0 = 0 if lock_y else (y0 - (sy0 + loc0[1]))
                shifts.append((dx0, dy0))
                ref = fr
                rx, ry = dx0, dy0
            else:
                shifts.append(None)
    return shifts


def make_vm(nodlg: bool, is_en: bool, top_trim: int = 8, left_trim: int = 6, right_trim: int = 6, bottom_trim: int = 8) -> np.ndarray:
    vm = np.zeros((WORLD_VIEW_H, WORLD_VIEW_W), dtype=bool)
    dlg_top = DLG_TOP_EN if is_en else DLG_TOP_JP
    y1 = (WORLD_VIEW_H - bottom_trim) if nodlg else dlg_top
    vm[top_trim:y1, left_trim : WORLD_VIEW_W - right_trim] = True
    if is_en:
        vm[0:84, 0:160] = False                 # EN [<<SKIP]
        vm[0:84, WORLD_VIEW_W - 94 :] = False   # EN [||]
    else:
        vm[0:94, WORLD_VIEW_W - 96 :] = False   # JP [||]
    return vm


def build_pan_placed(
    frs: list[tuple[float, np.ndarray, bool]],
    shifts: list[tuple[int, int] | None],
    is_en: bool,
    ox_base: int = 0,
    oy_base: int = 0,
    max_frames: int = 38,
    top_trim_override: int | None = None,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    valid_pairs = [(i, sh) for i, sh in enumerate(shifts) if sh is not None]
    if not valid_pairs:
        return []
    bucket_idxs: dict[tuple[int, int, bool], int] = {}
    for i, (cx, cy) in valid_pairs:
        nd = frs[i][2]
        bk = (cx // 36, cy // 36, nd)
        if bk not in bucket_idxs:
            bucket_idxs[bk] = i
    chosen = set(bucket_idxs.values())
    if len(valid_pairs) > max_frames:
        for k_idx in np.linspace(0, len(valid_pairs) - 1, min(max_frames, len(valid_pairs)), dtype=int):
            chosen.add(valid_pairs[int(k_idx)][0])
    else:
        chosen.update(i for i, _ in valid_pairs)

    min_x = min(sh[0] for _, sh in valid_pairs)
    min_y = min(sh[1] for _, sh in valid_pairs)
    max_x = max(sh[0] for _, sh in valid_pairs)
    max_y = max(sh[1] for _, sh in valid_pairs)
    cap_frames = max_frames + 12
    if len(chosen) > cap_frames:
        must_keep: set[int] = set()
        for target_pt in (min_x, max_x):
            for i, (cx, _) in valid_pairs:
                if cx == target_pt:
                    must_keep.add(i)
                    break
        for target_pt in (min_y, max_y):
            for i, (_, cy) in valid_pairs:
                if cy == target_pt:
                    must_keep.add(i)
                    break
        sc = sorted(chosen)
        pick = [sc[int(k)] for k in np.linspace(0, len(sc) - 1, cap_frames, dtype=int)]
        chosen = must_keep | set(pick)
    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    for i in sorted(chosen):
        sh = shifts[i]
        if sh is None:
            continue
        _, fr, nd = frs[i]
        cx, cy = sh
        tt = top_trim_override if top_trim_override is not None else (6 if cy == min_y else 8)
        vm = make_vm(
            nd,
            is_en=is_en,
            top_trim=tt,
            left_trim=4 if cx == min_x else 6,
            right_trim=4 if cx == max_x else 6,
        )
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
    canvas = np.zeros((ch, cw, 3), dtype=np.uint8)
    cov = np.zeros((ch, cw), dtype=bool)
    stripe = 128

    for sy in range(0, ch, stripe):
        ey = min(ch, sy + stripe)
        sh_h = ey - sy
        stack = np.full((n, sh_h, cw, 3), 255, dtype=np.uint8)
        valid = np.zeros((n, sh_h, cw), dtype=bool)
        for i, (fr, vm, ox, oy) in enumerate(placed_frames):
            h, w = fr.shape[:2]
            x0, y0 = ox - min_x, oy - min_y
            iy0 = max(sy, y0)
            iy1 = min(ey, y0 + h)
            if iy1 <= iy0:
                continue
            fy0, fy1 = iy0 - y0, iy1 - y0
            dy0, dy1 = iy0 - sy, iy1 - sy
            m_sub = vm[fy0:fy1, :]
            roi = stack[i, dy0:dy1, x0 : x0 + w]
            roi[m_sub] = fr[fy0:fy1, :][m_sub]
            valid[i, dy0:dy1, x0 : x0 + w] = m_sub

        cnt_map = valid.sum(axis=0)
        scov = cnt_map > 0
        cov[sy:ey, :] = scov
        ys, xs = np.where(scov)
        if len(ys) > 0:
            pix = stack[:, ys, xs, :]
            pix.sort(axis=0)
            c = cnt_map[ys, xs]
            k_idx = np.arange(len(c))
            hi = pix[c // 2, k_idx, :]
            lo = pix[np.maximum(0, (c - 1) // 2), k_idx, :]
            canvas[sy + ys, xs, :] = ((lo.astype(np.uint16) + hi.astype(np.uint16) + 1) >> 1).astype(np.uint8)
    return canvas, cov, (min_x, min_y)


def match_canvas_offset(
    base: np.ndarray,
    base_cov: np.ndarray,
    add: np.ndarray,
    add_cov: np.ndarray,
    pad: int = 600,
    lock_ox: bool = False,
) -> tuple[float, int, int]:
    """Match non-black covered bands of `add` onto `base`."""
    ah, aw = add.shape[:2]
    best = (-1.0, 0, 0)
    bp = cv2.copyMakeBorder(base, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    for y0 in range(30, max(40, ah - 180), 140):
        y1 = min(ah - 20, y0 + 260)
        x0, x1 = 48, min(aw - 48, 592)
        if y1 - y0 < 70 or x1 - x0 < 120:
            continue
        if add_cov[y0:y1, x0:x1].mean() < 0.85:
            continue
        tpl = add[y0:y1, x0:x1]
        if tpl.std() < 10.0:
            continue
        if lock_ox:
            # Restrict horizontal search to +-16px around x0 + pad
            sx0 = max(0, pad + x0 - 16)
            sx1 = min(bp.shape[1], pad + x1 + 16)
            res = cv2.matchTemplate(bp[:, sx0:sx1], tpl, cv2.TM_CCOEFF_NORMED)
            _, mv, _, loc = cv2.minMaxLoc(res)
            ox = int(sx0 + loc[0] - pad - x0)
            oy = int(loc[1] - pad - y0)
        else:
            res = cv2.matchTemplate(bp, tpl, cv2.TM_CCOEFF_NORMED)
            _, mv, _, loc = cv2.minMaxLoc(res)
            ox = int(loc[0] - pad - x0)
            oy = int(loc[1] - pad - y0)
        bx0, by0 = max(0, ox), max(0, oy)
        bx1, by1 = min(base.shape[1], ox + aw), min(base.shape[0], oy + ah)
        if bx1 > bx0 + 80 and by1 > by0 + 80 and mv > best[0]:
            best = (float(mv), ox, oy)
    return best


def fill_missing_from_other(
    base_bgr: np.ndarray,
    base_cov: np.ndarray,
    other_bgr: np.ndarray,
    other_cov: np.ndarray,
    min_mv: float = 0.45,
) -> tuple[np.ndarray, np.ndarray]:
    """Align `other_bgr` onto `base_bgr` and fill ONLY pixels where `base_cov` is False."""
    jys, jxs = np.where(other_cov)
    if len(jys) == 0:
        return base_bgr, base_cov
    jy_a, jy_b = int(jys.min()), int(jys.max()) + 1
    jx_a, jx_b = int(jxs.min()), int(jxs.max()) + 1
    other_bgr = other_bgr[jy_a:jy_b, jx_a:jx_b]
    other_cov = other_cov[jy_a:jy_b, jx_a:jx_b]

    mv, ox, oy = match_canvas_offset(base_bgr, base_cov, other_bgr, other_cov, pad=400)
    if mv < min_mv:
        return base_bgr, base_cov

    min_x = min(0, ox)
    min_y = min(0, oy)
    max_x = max(base_bgr.shape[1], ox + other_bgr.shape[1])
    max_y = max(base_bgr.shape[0], oy + other_bgr.shape[0])
    cw, ch = max_x - min_x, max_y - min_y

    out = np.zeros((ch, cw, 3), dtype=np.uint8)
    out_cov = np.zeros((ch, cw), dtype=bool)
    ex0, ey0 = -min_x, -min_y
    out[ey0 : ey0 + base_bgr.shape[0], ex0 : ex0 + base_bgr.shape[1]] = base_bgr
    out_cov[ey0 : ey0 + base_bgr.shape[0], ex0 : ex0 + base_bgr.shape[1]] = base_cov

    jx0, jy0 = ox - min_x, oy - min_y
    jh, jw = other_bgr.shape[:2]
    en_region = out[jy0 : jy0 + jh, jx0 : jx0 + jw]
    shared = out_cov[jy0 : jy0 + jh, jx0 : jx0 + jw] & other_cov
    other_adj = other_bgr.astype(np.float32)
    if shared.sum() > 2000:
        for ch_i in range(3):
            a_vals = en_region[:, :, ch_i][shared].astype(np.float32)
            b_vals = other_adj[:, :, ch_i][shared]
            std_b = float(b_vals.std())
            if std_b > 2.0:
                gain = float(np.clip(a_vals.std() / std_b, 0.75, 1.35))
                bias = float(a_vals.mean() - gain * b_vals.mean())
                other_adj[:, :, ch_i] = np.clip(other_adj[:, :, ch_i] * gain + bias, 0, 255)

    fill_mask = other_cov & (~out_cov[jy0 : jy0 + jh, jx0 : jx0 + jw])
    if fill_mask.any():
        dst = out[jy0 : jy0 + jh, jx0 : jx0 + jw]
        dst[fill_mask] = np.clip(np.round(other_adj[fill_mask]), 0, 255).astype(np.uint8)
        out[jy0 : jy0 + jh, jx0 : jx0 + jw] = dst
        out_cov[jy0 : jy0 + jh, jx0 : jx0 + jw] |= fill_mask
    return out, out_cov


def crop_to_cov(img: np.ndarray, cov: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ys, xs = np.where(cov)
    if len(ys) == 0:
        return img, cov
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    return img[y0:y1, x0:x1].copy(), cov[y0:y1, x0:x1].copy()


# ---------------------------------------------------------------------------
# 2. World-space actor & UI corner cleanup
# ---------------------------------------------------------------------------

def _clone_rect(img: np.ndarray, dst_xyxy: tuple[int, int, int, int], dx: int, dy: int, feather: int = 4) -> None:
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


def _copy_patch(img: np.ndarray, dst_xyxy: tuple[int, int, int, int], src_xy: tuple[int, int], feather: int = 4) -> None:
    x0, y0, _, _ = dst_xyxy
    sx0, sy0 = src_xy
    _clone_rect(img, dst_xyxy, sx0 - x0, sy0 - y0, feather=feather)


def _fill_uncovered_edges(img: np.ndarray, cov: np.ndarray) -> np.ndarray:
    """Fill small uncovered UI corners / 4px outer trims via nearest valid neighbor or patch."""
    out = img.copy()
    if cov.all():
        return out
    hole = ~cov
    # Dilate-fill small edge/corner holes (< 120px) cleanly using inpaint TELEA as fallback for tiny gaps
    # (Specific UI/actor regions are explicitly cloned in clean_submap_world first.)
    if hole.any():
        mask = hole.astype(np.uint8) * 255
        out = cv2.inpaint(out, mask, 5, cv2.INPAINT_TELEA)
    return out


def clean_submap_world(submap_id: int, img: np.ndarray, cov: np.ndarray) -> np.ndarray:
    """Remove residual static actors, void smears, and UI corners in 1:1 world pixel space."""
    out = _fill_uncovered_edges(img, cov)
    h, w = out.shape[:2]
    if submap_id == 0:
        # sm00 museum_portrait_gallery: black void outside T-hallway + faint carpet ghost + Evan + corridor sprites + Lid
        if h > 625 and w > 665:
            out[625:, 665:] = 0
        if h > 1030 and w > 170:
            out[1030:, :168] = 0
        _copy_patch(out, (450, 440, 540, 515), (650, 440), feather=4)
        _copy_patch(out, (1520, 415, 1605, 515), (1120, 415), feather=4)
        _copy_patch(out, (465, 815, 545, 990), (465, 1020), feather=4)
        _copy_patch(out, (475, 1220, 550, 1345), (475, 1020), feather=4)
    elif submap_id == 1:
        # sm01 dwarf_molten_forge_workroom: black void right of chain + 4 static sprites matched to local terrain
        if h > 735 and w > 655:
            out[735:, 655:] = 0
        _copy_patch(out, (198, 440, 248, 528), (120, 440), feather=4)
        _copy_patch(out, (252, 372, 322, 445), (365, 372), feather=4)
        _copy_patch(out, (302, 420, 362, 495), (375, 420), feather=4)
        _copy_patch(out, (258, 488, 322, 565), (160, 488), feather=4)
    elif submap_id == 2:
        # sm02 dwarf_three_furnace_forge: dwarves & Cid cloned from clean dark rocky floor (y=820) + lower black void
        _copy_patch(out, (220, 260, 290, 360), (220, 820), feather=4)
        _copy_patch(out, (335, 280, 405, 380), (335, 820), feather=4)
        _copy_patch(out, (255, 395, 315, 492), (255, 820), feather=4)
        _copy_patch(out, (108, 422, 170, 505), (175, 820), feather=4)
        _copy_patch(out, (90, 488, 152, 570), (175, 820), feather=4)
        _copy_patch(out, (488, 385, 548, 470), (410, 820), feather=4)
        _copy_patch(out, (515, 470, 578, 558), (410, 820), feather=4)
        if h > 1515:
            out[1515:, :] = 0
    elif submap_id == 3:
        # sm03 dwarf_underground_corridor: outer rock void + forge mouth dwarves + corridor crowd + Cid + bottom passage
        if w > 645 and h > 175:
            out[:172, 645:] = 0
        if w > 645 and h > 1540:
            out[1540:, 645:] = 0
        _copy_patch(out, (260, 240, 315, 290), (255, 200), feather=4)
        _copy_patch(out, (335, 245, 395, 310), (325, 315), feather=4)
        _copy_patch(out, (175, 405, 232, 470), (175, 340), feather=4)
        _copy_patch(out, (390, 395, 448, 455), (320, 395), feather=4)
        _copy_patch(out, (285, 400, 330, 470), (285, 1200), feather=4)
        _copy_patch(out, (205, 635, 415, 1015), (205, 1100), feather=4)
        if w > 830 and h > 690:
            _copy_patch(out, (765, 575, 818, 675), (640, 575), feather=4)
        if h > 1930:
            _copy_patch(out, (148, 1880, 195, 1925), (210, 1880), feather=4)
            _copy_patch(out, (285, 1815, 345, 1920), (355, 1815), feather=4)
            _copy_patch(out, (475, 1830, 540, 1925), (385, 1830), feather=4)
    elif submap_id == 4:
        # sm04 airship_hangar_dock: top-right corner + 6 static guards on wood deck / right grate
        if w > 542 and h > 96:
            out[:96, 542:] = 0
        _copy_patch(out, (168, 345, 228, 445), (238, 345), feather=4)
        _copy_patch(out, (452, 295, 515, 392), (370, 295), feather=4)
        _copy_patch(out, (55, 480, 118, 580), (128, 480), feather=4)
        _copy_patch(out, (348, 465, 412, 562), (265, 465), feather=4)
        _copy_patch(out, (455, 480, 520, 582), (265, 480), feather=4)
        _copy_patch(out, (610, 440, w, 540), (610, 320), feather=4)
    elif submap_id == 5:
        # sm05 dwarf_stone_hall: 4 static dwarves
        _copy_patch(out, (212, 174, 298, 282), (304, 174), feather=4)
        _copy_patch(out, (54, 328, 118, 422), (122, 328), feather=4)
        _copy_patch(out, (458, 324, 522, 422), (392, 324), feather=4)
        _copy_patch(out, (258, 372, 342, 472), (168, 372), feather=4)
    elif submap_id == 6:
        # sm06 dwarf_workshop_office: top outer wall smears + Nagflar + dwarves + bottom black
        out[:185, :182] = 0
        if w > 740 and h > 300:
            _copy_patch(out, (735, 0, w, 125), (735, 160), feather=4)
        _copy_patch(out, (455, 420, 520, 505), (385, 420), feather=4)
        _copy_patch(out, (460, 565, 520, 635), (370, 565), feather=4)
        _copy_patch(out, (172, 755, 224, 855), (245, 755), feather=4)
        if h > 1075:
            out[1075:, :] = 0
    elif submap_id == 7:
        # sm07 port_town_harbor_pier: static actors on wood pier & shop interiors
        _copy_patch(out, (55, 65, 110, 170), (125, 65), feather=4)
        _copy_patch(out, (344, 75, 398, 188), (230, 100), feather=4)
        _copy_patch(out, (300, 445, 358, 540), (215, 445), feather=4)
        _copy_patch(out, (445, 455, 505, 550), (370, 455), feather=4)
        _copy_patch(out, (245, 645, 290, 688), (180, 645), feather=4)
        _copy_patch(out, (510, 995, 565, 1105), (435, 995), feather=4)
    elif submap_id == 8:
        # sm08 town_shop_interior: shopkeeper & Nagflar
        _copy_patch(out, (278, 252, 352, 382), (202, 252), feather=4)
        _copy_patch(out, (278, 384, 352, 488), (202, 384), feather=4)
    elif submap_id == 9:
        # sm09 village_banner_road: 2 sprites on dirt road
        _copy_patch(out, (284, 458, 362, 566), (284, 348), feather=4)
        _copy_patch(out, (284, 738, 362, 852), (284, 628), feather=4)
    elif submap_id == 10:
        # sm10 forest_camp_trail: static actors + uncovered outer foliage corners
        _copy_patch(out, (195, 430, 260, 520), (270, 430), feather=4)
        _copy_patch(out, (780, 620, 845, 760), (690, 620), feather=4)
        _copy_patch(out, (315, 825, 375, 915), (390, 825), feather=4)
        if h > 1600 and w > 1400:
            _copy_patch(out, (0, 1200, 185, 1520), (200, 1200), feather=6)
            _copy_patch(out, (1120, 1340, w, min(h, 2000)), (480, 1340), feather=6)
    elif submap_id == 11:
        # sm11 village_well_clearing: upper ghost + left villagers + lower Cid/kids (all from clean dirt/grass)
        _copy_patch(out, (275, 200, 340, 295), (275, 100), feather=4)
        _copy_patch(out, (55, 550, 120, 670), (45, 815), feather=4)
        _copy_patch(out, (58, 675, 125, 800), (45, 815), feather=4)
        _copy_patch(out, (278, 1465, 345, 1575), (278, 1280), feather=4)
        _copy_patch(out, (110, 1525, 180, 1650), (210, 1525), feather=4)
        _copy_patch(out, (55, 1585, 125, 1715), (210, 1585), feather=4)
    elif submap_id == 12:
        # sm12 airship_tower_hall: top-right [||] stone+lawn infill + 7 static actors (Guard 2 before Guard 1)
        _copy_patch(out, (538, 0, 588, 96), (538, 220), feather=4)
        _copy_patch(out, (588, 0, w, 96), (588, 550), feather=4)
        _copy_patch(out, (335, 105, 405, 205), (408, 105), feather=4)
        _copy_patch(out, (245, 55, 315, 160), (320, 55), feather=4)
        _copy_patch(out, (220, 165, 290, 265), (148, 165), feather=4)
        _copy_patch(out, (308, 265, 378, 390), (385, 265), feather=4)
        _copy_patch(out, (110, 355, 178, 450), (30, 355), feather=4)
        _copy_patch(out, (55, 465, 120, 565), (130, 465), feather=4)
        _copy_patch(out, (205, 385, 268, 490), (410, 385), feather=4)
        _copy_patch(out, (315, 400, 385, 505), (410, 400), feather=4)
    elif submap_id == 13:
        # sm13 airship_bridge_cabin: 5 actors on red carpet
        _copy_patch(out, (242, 262, 334, 378), (156, 262), feather=4)
        _copy_patch(out, (342, 212, 422, 328), (424, 212), feather=4)
        _copy_patch(out, (154, 452, 232, 558), (232, 452), feather=4)
        _copy_patch(out, (272, 478, 362, 588), (196, 368), feather=4)
        _copy_patch(out, (412, 448, 492, 558), (332, 368), feather=4)
    elif submap_id == 14:
        # sm14 airship_aft_deck_sky: top-right [||] infill + Cid ghost
        _copy_patch(out, (536, 0, w, 95), (536, 98), feather=4)
        _copy_patch(out, (295, 315, 338, 408), (210, 315), feather=4)
    elif submap_id == 15:
        # sm15 airship_fore_deck_sky: 11 static guards on grates & deck planks
        _copy_patch(out, (145, 540, 210, 648), (145, 655), feather=4)
        _copy_patch(out, (425, 540, 488, 648), (425, 655), feather=4)
        _copy_patch(out, (250, 680, 385, 795), (250, 540), feather=4)
        _copy_patch(out, (82, 720, 148, 825), (82, 835), feather=4)
        _copy_patch(out, (485, 720, 550, 825), (485, 835), feather=4)
        _copy_patch(out, (198, 795, 262, 900), (198, 540), feather=4)
        _copy_patch(out, (368, 795, 435, 900), (368, 540), feather=4)
        _copy_patch(out, (142, 895, 208, 1005), (142, 750), feather=4)
        _copy_patch(out, (428, 895, 495, 1005), (428, 750), feather=4)
        _copy_patch(out, (282, 955, 348, 1065), (282, 540), feather=4)
    elif submap_id == 16:
        # sm16 mountain_cliff_valley: Lid standing in front of easel
        _copy_patch(out, (350, 395, 396, 442), (382, 395), feather=4)
        _copy_patch(out, (350, 442, 396, 495), (250, 442), feather=4)
    elif submap_id == 17:
        # sm17 sky_clouds_void: Veritas in center cloud + faint ghost + extend bottom sky cleanly to 1096h
        _copy_patch(out, (268, 398, 362, 526), (166, 398), feather=6)
        _copy_patch(out, (282, 556, 350, 642), (186, 556), feather=5)
        if h < WORLD_VIEW_H:
            pad_b = np.zeros((WORLD_VIEW_H, w, 3), dtype=np.uint8)
            pad_b[:h, :] = out
            band_h = min(300, h - 100)
            src_band = out[h - band_h : h, :][::-1]
            y_cur = h
            while y_cur < WORLD_VIEW_H:
                take = min(band_h, WORLD_VIEW_H - y_cur)
                pad_b[y_cur : y_cur + take, :] = src_band[:take, :]
                src_band = src_band[::-1]
                y_cur += take
            out = pad_b
    elif submap_id == 18:
        # sm18 green_wind_vortex: Veritas in center + extend vertical streaks cleanly to 1096h
        _copy_patch(out, (268, 378, 372, 520), (164, 378), feather=6)
        if h < WORLD_VIEW_H:
            pad_b = np.zeros((WORLD_VIEW_H, w, 3), dtype=np.uint8)
            pad_b[:h, :] = out
            band_h = min(400, h - 100)
            src_band = out[h - band_h : h, :]
            y_cur = h
            while y_cur < WORLD_VIEW_H:
                take = min(band_h, WORLD_VIEW_H - y_cur)
                pad_b[y_cur : y_cur + take, :] = src_band[:take, :]
                y_cur += take
            out = pad_b
    return out


# ---------------------------------------------------------------------------
# 3. SSIM & Background NCC verification
# ---------------------------------------------------------------------------

def _compute_masked_ssim(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
    """Wang et al. (2004) 11x11 Gaussian SSIM evaluated over background pixels."""
    a_g = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY).astype(np.float64)
    b_g = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY).astype(np.float64)
    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2
    mu1 = cv2.GaussianBlur(a_g, (11, 11), 1.5)
    mu2 = cv2.GaussianBlur(b_g, (11, 11), 1.5)
    mu1_sq = mu1 * mu1
    mu2_sq = mu2 * mu2
    mu1_mu2 = mu1 * mu2
    sigma1_sq = cv2.GaussianBlur(a_g * a_g, (11, 11), 1.5) - mu1_sq
    sigma2_sq = cv2.GaussianBlur(b_g * b_g, (11, 11), 1.5) - mu2_sq
    sigma12 = cv2.GaussianBlur(a_g * b_g, (11, 11), 1.5) - mu1_mu2
    num = (2.0 * mu1_mu2 + c1) * (2.0 * sigma12 + c2)
    den = (mu1_sq + mu2_sq + c1) * (sigma1_sq + sigma2_sq + c2)
    ssim_map = num / (den + 1e-12)
    # Erode mask slightly so 11x11 window avoids actor boundaries
    m_er = cv2.erode(mask.astype(np.uint8), np.ones((7, 7), dtype=np.uint8)) > 0
    vals = ssim_map[m_er] if m_er.sum() > 200 else ssim_map[mask]
    return float(vals.mean()) if vals.size else 1.0


def eval_bg_metrics(
    ren_world: np.ndarray,
    ref_fr: np.ndarray,
    is_en: bool,
    pct: float = 75.0,
) -> dict[str, Any]:
    y0_t = 86 if is_en else 96
    y1_t = (DLG_TOP_EN - 8) if is_en else (DLG_TOP_JP - 8)
    x0_t, x1_t = 12, WORLD_VIEW_W - 12
    tpl = ref_fr[y0_t:y1_t, x0_t:x1_t]
    if float(tpl.std()) < 1.5 and float(tpl.mean()) < 4.0:
        # Pure black void (e.g. sm18 ending_black_void)
        crop = np.zeros_like(ref_fr)
        return {
            "full_ncc": 1.0,
            "bg_ncc": 1.0,
            "bg_ssim": 1.0,
            "cam_world": [BORDER_TILES * TILE_PX, BORDER_TILES * TILE_PX],
            "crop_ren": crop,
        }

    pad = 160
    rp = cv2.copyMakeBorder(ren_world, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    res = cv2.matchTemplate(rp, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    rx0 = (loc[0] - pad) - x0_t
    ry0 = (loc[1] - pad) - y0_t

    rw, rh = ren_world.shape[1], ren_world.shape[0]
    fh, fw = ref_fr.shape[:2]
    crop = np.zeros_like(ref_fr)
    sx0, sy0 = max(0, rx0), max(0, ry0)
    dx0, dy0 = max(0, -rx0), max(0, -ry0)
    cw_u = min(rw - sx0, fw - dx0)
    ch_u = min(rh - sy0, fh - dy0)
    if cw_u > 0 and ch_u > 0:
        crop[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_world[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

    a_band = ref_fr[y0_t:y1_t, x0_t:x1_t].astype(np.float32)
    b_band = crop[y0_t:y1_t, x0_t:x1_t].astype(np.float32)
    diff = np.abs(a_band - b_band).mean(axis=2)
    thr = float(np.percentile(diff, pct))
    bg_mask = diff <= thr
    va = a_band[bg_mask]
    vb = b_band[bg_mask]
    if float(va.std()) < 1.0 and float(vb.std()) < 1.0:
        ncc_bg = 1.0
    else:
        va_c = va - va.mean()
        vb_c = vb - vb.mean()
        ncc_bg = float((va_c * vb_c).sum() / (np.linalg.norm(va_c) * np.linalg.norm(vb_c) + 1e-9))

    ssim_bg = _compute_masked_ssim(
        ref_fr[y0_t:y1_t, x0_t:x1_t],
        crop[y0_t:y1_t, x0_t:x1_t],
        bg_mask,
    )
    return {
        "full_ncc": round(float(mv), 4),
        "bg_ncc": round(float(ncc_bg), 4),
        "bg_ssim": round(float(ssim_bg), 4),
        "cam_world": [round(float(rx0), 1), round(float(ry0), 1)],
        "crop_ren": crop,
    }


# ---------------------------------------------------------------------------
# 4. Segment catalog & submap stitching
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump-raw", type=Path, default=None, help="Dump raw stitched canvases to dir for visual tuning")
    args = ap.parse_args()

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    vids = idx["videos"]
    sc_by_id = {s["scene_id"]: s for s in idx["scenes"]}

    en_vm = vids["en_desktop_QBGUaK-Odrc.mp4"]
    en_path = ROOT / en_vm["file"]
    en_cx = (int(en_vm["portrait_crop_x"][0]), int(en_vm["portrait_crop_x"][1]))
    en_cy = (int(en_vm["crop_y"][0]), int(en_vm["crop_y"][1]))

    def jp_info(sid: str) -> tuple[Path, tuple[int, int], tuple[int, int]]:
        sc = sc_by_id[sid]
        vp = ROOT / sc["video_file"]
        vm = vids[vp.name]
        return vp, (int(vm["portrait_crop_x"][0]), int(vm["portrait_crop_x"][1])), (int(vm["crop_y"][0]), int(vm["crop_y"][1]))

    print("[1/5] Decoding crisp EN 720p + JP 480p segments via ffmpeg...", flush=True)

    # Decode map: key -> (frs, is_en)
    decode_jobs: list[tuple[str, Path, tuple[int, int], tuple[int, int], float, float, float, bool, bool, bool, list[tuple[float, float]] | None, bool]] = []

    def dec_en(key: str, t0_s: float, t1_s: float, fps_o: float, dark_ok: bool = False, allow_bright: bool = False, skip: list[tuple[float, float]] | None = None, no_flashback: bool = False) -> None:
        decode_jobs.append((key, en_path, en_cx, en_cy, t0_s, t1_s, fps_o, True, dark_ok, allow_bright, skip, no_flashback))

    def dec_jp(key: str, sid: str, t0_s: float, t1_s: float, fps_o: float, dark_ok: bool = False, allow_bright: bool = False, skip: list[tuple[float, float]] | None = None, no_flashback: bool = False) -> None:
        vp, cx, cy = jp_info(sid)
        decode_jobs.append((key, vp, cx, cy, t0_s, t1_s, fps_o, False, dark_ok, allow_bright, skip, no_flashback))

    # Scene 101
    dec_en("101_p0_en", 1.1, 89.0, 2.5, dark_ok=True)
    dec_jp("101_p0_jp", "398280101", 94.5, 181.0, 2.0, dark_ok=True)
    dec_en("101_p5_en", 121.0, 186.2, 1.2, dark_ok=True)
    dec_jp("101_p5_jp", "398280101", 209.8, 268.5, 0.8, dark_ok=True)

    # Scene 102 & 201
    dec_en("102_en", 308.6, 482.8, 1.0, dark_ok=True)
    dec_jp("102_jp", "398280102", 686.7, 898.4, 0.8, dark_ok=True)
    dec_en("201_en", 483.2, 567.4, 1.5, dark_ok=True)
    dec_jp("201_jp", "398280201", 54.1, 177.1, 0.8, dark_ok=True)

    # Scene 202 (JP-only)
    dec_jp("202_p0_jp", "398280202", 557.9, 582.8, 1.5, dark_ok=False)
    dec_jp("202_p1_jp", "398280202", 583.7, 759.0, 1.5, dark_ok=False)

    # Scene 301, 302, 303
    dec_en("301_top_en", 644.7, 780.0, 0.8, dark_ok=True)
    dec_en("301_bot_en", 795.0, 838.1, 1.2, dark_ok=True)
    dec_jp("301_jp", "398280301", 52.4, 241.4, 0.8, dark_ok=True)
    dec_en("302_p0_en", 900.1, 951.5, 2.0, dark_ok=False)
    dec_jp("302_p0_jp", "398280302", 583.9, 636.7, 1.5, dark_ok=False)
    dec_en("302_p1_en", 953.0, 999.0, 2.0, dark_ok=False)
    dec_jp("302_p1_jp", "398280302", 638.9, 690.1, 1.5, dark_ok=False)
    dec_en("303_en", 1000.1, 1118.6, 5.0, dark_ok=True)
    dec_jp("303_jp", "398280303", 805.9, 938.2, 2.5, dark_ok=True)

    # Scene 401 & 402 (EN primary)
    dec_en("401_p0a_en", 1119.5, 1129.0, 3.0, dark_ok=False)
    dec_en("401_p0b_en", 1131.5, 1177.7, 1.2, dark_ok=True)
    dec_en("401_p1_en", 1178.6, 1354.2, 1.0, dark_ok=True)
    dec_en("402_en", 1386.1, 1574.0, 1.0, dark_ok=True, skip=[(1536.0, 1545.5)], no_flashback=True)

    # Scene 501 & 502
    dec_en("501_en", 1576.0, 1696.7, 1.5, dark_ok=False)
    dec_jp("501_jp", "398280501", 55.7, 194.0, 1.0, dark_ok=False)
    dec_en("502_en", 1748.6, 1867.9, 1.0, dark_ok=True)
    dec_jp("502_jp", "398280502", 652.5, 778.7, 0.8, dark_ok=True)

    # Scene 601 & 602
    dec_en("601_en", 1870.4, 2128.0, 1.0, dark_ok=True)
    dec_jp("601_jp", "398280601", 76.5, 369.6, 0.8, dark_ok=True)
    dec_en("602_p0_en", 2186.0, 2295.5, 0.8, dark_ok=True)
    dec_jp("602_p0_jp", "398280602", 850.5, 969.7, 0.8, dark_ok=True)
    dec_en("602_p1_en", 2296.0, 2357.0, 1.0, dark_ok=True, no_flashback=True)
    dec_jp("602_p1_jp", "398280602", 970.5, 1032.0, 0.8, dark_ok=True, no_flashback=True)

    # Scene 701 & 702
    dec_jp("701_p0_jp", "398280701", 65.9, 75.9, 2.0, dark_ok=False)
    dec_jp("701_p1_jp", "398280701", 76.2, 96.0, 4.0, dark_ok=True)
    dec_en("701_p2_en", 2401.2, 2458.0, 1.2, dark_ok=True)
    dec_jp("701_p2_jp", "398280701", 96.5, 178.0, 0.8, dark_ok=True)
    dec_en("701_p3_en", 2479.0, 2490.8, 1.5, dark_ok=True)
    dec_jp("701_p3_jp", "398280701", 178.4, 193.4, 1.2, dark_ok=True)
    dec_en("702_en", 2586.5, 2666.8, 1.2, dark_ok=True)
    dec_jp("702_jp", "398280702", 727.9, 805.7, 0.8, dark_ok=True)

    # Scene 801, 802, 803
    dec_en("801_p0_en", 2667.8, 2747.5, 1.0, dark_ok=False)
    dec_jp("801_p0_jp", "398280801", 66.2, 155.9, 0.8, dark_ok=False)
    dec_en("801_p1_en", 2748.0, 2835.1, 1.0, dark_ok=True)
    dec_jp("801_p1_jp", "398280801", 156.3, 247.1, 0.8, dark_ok=True)
    dec_en("802_p0_en", 2880.0, 2894.0, 2.0, dark_ok=True)
    dec_jp("802_p0_jp", "398280802", 506.1, 520.7, 1.5, dark_ok=True)
    dec_en("802_p1_en", 2894.5, 2912.5, 2.0, dark_ok=False)
    dec_jp("802_p1_jp", "398280802", 521.3, 534.0, 2.0, dark_ok=False)
    dec_jp("802_p2a_jp", "398280802", 536.2, 541.5, 3.0, dark_ok=True, allow_bright=True)
    dec_en("802_p2b_en", 2917.8, 2929.5, 2.0, dark_ok=False)
    dec_jp("802_p2b_jp", "398280802", 544.0, 557.8, 2.0, dark_ok=False)
    dec_en("803_p0a_en", 3032.8, 3085.0, 1.2, dark_ok=False)
    dec_jp("803_p0a_jp", "398280803", 795.7, 843.2, 1.0, dark_ok=False)
    dec_jp("803_p0b_jp", "398280803", 845.0, 847.6, 3.0, dark_ok=True, allow_bright=True)
    dec_en("803_p1_en", 3091.5, 3104.5, 2.0, dark_ok=False)
    dec_jp("803_p1_jp", "398280803", 850.3, 862.5, 1.5, dark_ok=False)
    dec_en("803_p2_en", 3106.0, 3227.0, 1.0, dark_ok=False)
    dec_jp("803_p2_jp", "398280803", 864.2, 990.5, 0.8, dark_ok=False)

    segs: dict[str, tuple[list[tuple[float, np.ndarray, bool]], bool]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = {
            pool.submit(
                decode_ffmpeg_segment, vp, cx, cy, t0_s, t1_s, fps_o, is_en, dark_ok, allow_bright, skip, nfb
            ): (key, is_en)
            for key, vp, cx, cy, t0_s, t1_s, fps_o, is_en, dark_ok, allow_bright, skip, nfb in decode_jobs
        }
        for fut in concurrent.futures.as_completed(futs):
            key, is_en = futs[fut]
            segs[key] = (fut.result(), is_en)

    print(f"  Decoded {len(segs)} segment streams in {time.time() - t0:.1f}s", flush=True)

    # Helper to stitch one segment
    def stitch_one(key: str, lock_x: bool = False, lock_y: bool = False, max_frames: int = 36) -> tuple[np.ndarray, np.ndarray, list[tuple[np.ndarray, np.ndarray, int, int]]]:
        frs, is_en = segs[key]
        assert frs, f"No frames decoded for {key}"
        tbox = (96, 540, 240, 580) if key.startswith("302_p1") else (96, 540, 120, 520)
        sh = track_camera_shifts(frs, lock_x=lock_x, lock_y=lock_y, tpl_box=tbox)
        pl = build_pan_placed(frs, sh, is_en=is_en, max_frames=max_frames)
        bgr, cov, _ = stitch_frames_median(pl)
        return bgr, cov, pl

    def stitch_group(
        primary_specs: list[tuple[str, bool, bool]],
        infill_specs: list[tuple[str, bool, bool]] | None = None,
        lock_ox: bool = False,
        pad: int = 300,
    ) -> tuple[np.ndarray, np.ndarray]:
        k0, lx0, ly0 = primary_specs[0]
        base_bgr, base_cov, base_pl = stitch_one(k0, lock_x=lx0, lock_y=ly0)
        all_pl = list(base_pl)
        cur_bgr, cur_cov = base_bgr.copy(), base_cov.copy()
        cur_ox, cur_oy = 0, 0
        for k, lx, ly in primary_specs[1:]:
            cb, cc, pl = stitch_one(k, lock_x=lx, lock_y=ly)
            mv, ox, oy = match_canvas_offset(base_bgr, base_cov, cb, cc, pad=pad, lock_ox=lock_ox)
            if mv >= 0.72:
                ax, ay = ox, oy
            else:
                mv2, ox2, oy2 = match_canvas_offset(cur_bgr, cur_cov, cb, cc, pad=pad, lock_ox=lock_ox)
                if mv >= 0.45 and mv >= mv2:
                    ax, ay = ox, oy
                elif mv2 >= 0.45:
                    ax, ay = ox2 + cur_ox, oy2 + cur_oy
                    print(f"    [chain] {k} -> cur ncc={mv2:.3f} ({ax},{ay})", flush=True)
                else:
                    print(f"    [WARN] skipping {k} (ncc={mv:.3f}/{mv2:.3f})", flush=True)
                    continue
            for fr, vm, px, py in pl:
                all_pl.append((fr, vm, px + ax, py + ay))
            # Fast incremental composite for chaining subsequent segments without re-sorting all_pl
            min_nx = min(cur_ox, ax)
            min_ny = min(cur_oy, ay)
            max_nx = max(cur_ox + cur_bgr.shape[1], ax + cb.shape[1])
            max_ny = max(cur_oy + cur_bgr.shape[0], ay + cb.shape[0])
            nw, nh = max_nx - min_nx, max_ny - min_ny
            nbgr = np.zeros((nh, nw, 3), dtype=np.uint8)
            ncov = np.zeros((nh, nw), dtype=bool)
            cx0, cy0 = cur_ox - min_nx, cur_oy - min_ny
            nbgr[cy0 : cy0 + cur_bgr.shape[0], cx0 : cx0 + cur_bgr.shape[1]] = cur_bgr
            ncov[cy0 : cy0 + cur_bgr.shape[0], cx0 : cx0 + cur_bgr.shape[1]] = cur_cov
            bx0, by0 = ax - min_nx, ay - min_ny
            roi = nbgr[by0 : by0 + cb.shape[0], bx0 : bx0 + cb.shape[1]]
            rcov = ncov[by0 : by0 + cb.shape[0], bx0 : bx0 + cb.shape[1]]
            add_m = cc & (~rcov)
            roi[add_m] = cb[add_m]
            rcov |= cc
            cur_bgr, cur_cov, cur_ox, cur_oy = nbgr, ncov, min_nx, min_ny
        out_bgr, out_cov, _ = stitch_frames_median(all_pl)
        if infill_specs:
            for ik, ilx, ily in infill_specs:
                ib, ic, _ = stitch_one(ik, lock_x=ilx, lock_y=ily, max_frames=20)
                out_bgr, out_cov = fill_missing_from_other(out_bgr, out_cov, ib, ic)
        return crop_to_cov(out_bgr, out_cov)

    print("[2/5] Stitching 20 submaps (720p EN primary + 480p JP infill)...", flush=True)

    # sm00..sm19 definitions
    sm00_raw, sm00_cov = stitch_group([("101_p0_en", False, False), ("803_p2_en", True, True)], [("101_p0_jp", False, False), ("803_p2_jp", True, True)])
    sm01_raw, sm01_cov = stitch_group([("102_en", True, False), ("201_en", False, False)], [("102_jp", True, False), ("201_jp", False, False)])
    sm02_raw, sm02_cov = stitch_group(
        [
            ("301_bot_en", True, True),
            ("301_top_en", True, True),
            ("602_p0_en", True, True),
            ("602_p1_en", True, False),
            ("601_en", True, False),
            ("502_en", True, False),
            ("101_p5_en", True, False),
            ("701_p3_en", True, True),
        ],
        [("601_jp", True, False)],
        lock_ox=True,
        pad=320,
    )
    sm03_raw, sm03_cov = stitch_group(
        [
            ("702_en", False, False),
            ("701_p1_jp", True, False),
            ("401_p0b_en", False, False),
            ("701_p2_en", False, False),
        ],
        [("702_jp", False, False), ("701_p2_jp", False, False)],
        pad=260,
    )
    sm04_raw, sm04_cov = stitch_group([("401_p0a_en", True, False)], [("701_p0_jp", True, True)])
    sm05_raw, sm05_cov = stitch_group([("401_p1_en", True, True), ("402_en", False, False)])
    sm06_raw, sm06_cov = stitch_group([("302_p0_en", False, False)], [("302_p0_jp", False, False)])
    sm07_raw, sm07_cov = stitch_group([("302_p1_en", True, False)], [("302_p1_jp", True, False)])
    sm08_raw, sm08_cov = stitch_group([("202_p0_jp", True, True)])
    sm09_raw, sm09_cov = stitch_group([("202_p1_jp", True, False)])
    sm10_raw, sm10_cov = stitch_group([("303_en", False, False)], [("303_jp", False, False)])
    sm11_raw, sm11_cov = stitch_group([("501_en", False, False)], [("501_jp", False, False)])
    sm12_raw, sm12_cov = stitch_group([("801_p0_en", True, True)], [("801_p0_jp", True, True)])
    sm13_raw, sm13_cov = stitch_group([("801_p1_en", False, False), ("802_p0_en", False, False)], [("801_p1_jp", False, False), ("802_p0_jp", False, False)])
    sm14_raw, sm14_cov = stitch_group([("802_p1_en", True, False)], [("802_p1_jp", True, False)])
    sm15_raw, sm15_cov = stitch_group([("803_p0a_en", True, True)], [("803_p0a_jp", True, True)])
    sm16_raw, sm16_cov = stitch_group([("803_p1_en", True, True)], [("803_p1_jp", True, True)])
    sm17_raw, sm17_cov = stitch_group([("803_p0b_jp", True, True), ("802_p2a_jp", True, True)])
    sm18_raw, sm18_cov = stitch_group([("802_p2b_en", True, True)], [("802_p2b_jp", True, True)])
    sm19_raw = np.zeros((WORLD_VIEW_H, WORLD_VIEW_W, 3), dtype=np.uint8)
    sm19_cov = np.ones((WORLD_VIEW_H, WORLD_VIEW_W), dtype=bool)

    # Build submap table:
    # (mid, slug, scene_ids, (raw_bgr, raw_cov), list of (ref_key, scene_id, vp, cx, cy, t_sec, is_en, pct), note)
    submap_specs: list[tuple[int, str, list[str], tuple[np.ndarray, np.ndarray], list[tuple[str, str, Path, tuple[int, int], tuple[int, int], float, bool, float]], str]] = [
        (0, "museum_portrait_gallery", ["398280101", "398280803"], (sm00_raw, sm00_cov), [
            ("101_p0_jp", "398280101", *jp_info("398280101"), 130.0, False, 75.0),
            ("101_p0_en", "398280101", en_path, en_cx, en_cy, 45.0, True, 75.0),
            ("803_p2_jp", "398280803", *jp_info("398280803"), 920.0, False, 75.0),
            ("803_p2_en", "398280803", en_path, en_cx, en_cy, 3160.0, True, 75.0),
        ], "Portrait gallery museum hall with Cid painting & banquet table"),
        (1, "dwarf_molten_forge_workroom", ["398280102", "398280201"], (sm01_raw, sm01_cov), [
            ("102_jp", "398280102", *jp_info("398280102"), 760.0, False, 75.0),
            ("102_en", "398280102", en_path, en_cx, en_cy, 380.0, True, 75.0),
            ("201_jp", "398280201", *jp_info("398280201"), 110.0, False, 75.0),
            ("201_en", "398280201", en_path, en_cx, en_cy, 525.0, True, 75.0),
        ], "Dwarf upper molten gold forge & stone workroom"),
        (2, "dwarf_three_furnace_forge", ["398280101", "398280301", "398280502", "398280601", "398280602", "398280701"], (sm02_raw, sm02_cov), [
            ("101_p5_jp", "398280101", *jp_info("398280101"), 235.0, False, 75.0),
            ("301_jp",    "398280301", *jp_info("398280301"), 130.0, False, 75.0),
            ("502_jp",    "398280502", *jp_info("398280502"), 715.0, False, 75.0),
            ("601_jp",    "398280601", *jp_info("398280601"), 220.0, False, 75.0),
            ("601_en",    "398280601", en_path, en_cx, en_cy, 2000.0, True, 75.0),
            ("602_p0_jp", "398280602", *jp_info("398280602"), 900.0, False, 75.0),
            ("602_p1_jp", "398280602", *jp_info("398280602"), 1000.0, False, 75.0),
            ("701_p3_jp", "398280701", *jp_info("398280701"), 185.0, False, 75.0),
        ], "Dwarf underground workroom, twin molten furnaces & three-furnace hall"),
        (3, "dwarf_underground_corridor", ["398280401", "398280701", "398280702"], (sm03_raw, sm03_cov), [
            ("401_p0b_en","398280401", en_path, en_cx, en_cy, 1150.0, True, 75.0),
            ("701_p2_jp", "398280701", *jp_info("398280701"), 135.0, False, 75.0),
            ("702_jp",    "398280702", *jp_info("398280702"), 765.0, False, 75.0),
            ("702_en",    "398280702", en_path, en_cx, en_cy, 2625.0, True, 75.0),
        ], "Dwarf horizontal tunnel, long vertical corridor & hangar overlook"),
        (4, "airship_hangar_dock", ["398280401", "398280701"], (sm04_raw, sm04_cov), [
            ("401_p0a_en", "398280401", en_path, en_cx, en_cy, 1122.0, True, 75.0),
            ("701_p0_jp",  "398280701", *jp_info("398280701"), 70.0, False, 75.0),
        ], "Underground wooden airship dock & scaffold deck"),
        (5, "dwarf_stone_hall", ["398280401", "398280402"], (sm05_raw, sm05_cov), [
            ("401_p1_en", "398280401", en_path, en_cx, en_cy, 1240.0, True, 75.0),
            ("402_en",    "398280402", en_path, en_cx, en_cy, 1460.0, True, 75.0),
        ], "Dwarf stone assembly hall with benches & twin doorways (EN S4 primary)"),
        (6, "dwarf_workshop_office", ["398280302"], (sm06_raw, sm06_cov), [
            ("302_p0_jp", "398280302", *jp_info("398280302"), 610.0, False, 75.0),
            ("302_p0_en", "398280302", en_path, en_cx, en_cy, 925.0, True, 75.0),
        ], "Cid's workshop bench & red-carpeted office"),
        (7, "port_town_harbor_pier", ["398280302"], (sm07_raw, sm07_cov), [
            ("302_p1_jp", "398280302", *jp_info("398280302"), 665.0, False, 75.0),
            ("302_p1_en", "398280302", en_path, en_cx, en_cy, 975.0, True, 75.0),
        ], "Port town wooden pier with blue awning & docked ships"),
        (8, "town_shop_interior", ["398280202"], (sm08_raw, sm08_cov), [
            ("202_p0_jp", "398280202", *jp_info("398280202"), 570.0, False, 75.0),
        ], "Town general shop interior (JP-only 398280202 p0)"),
        (9, "village_banner_road", ["398280202"], (sm09_raw, sm09_cov), [
            ("202_p1_jp", "398280202", *jp_info("398280202"), 660.0, False, 75.0),
        ], "Village dirt road with white banners & cottages (JP-only 398280202 p1)"),
        (10, "forest_camp_trail", ["398280303"], (sm10_raw, sm10_cov), [
            ("303_jp", "398280303", *jp_info("398280303"), 860.0, False, 75.0),
            ("303_en", "398280303", en_path, en_cx, en_cy, 1050.0, True, 75.0),
        ], "Forest clearing trail with campfire cottage & dense trees"),
        (11, "village_well_clearing", ["398280501"], (sm11_raw, sm11_cov), [
            ("501_jp", "398280501", *jp_info("398280501"), 130.0, False, 75.0),
            ("501_en", "398280501", en_path, en_cx, en_cy, 1640.0, True, 75.0),
        ], "Village outskirts clearing with stone well & cottages"),
        (12, "airship_tower_hall", ["398280801"], (sm12_raw, sm12_cov), [
            ("801_p0_jp", "398280801", *jp_info("398280801"), 110.0, False, 75.0),
            ("801_p0_en", "398280801", en_path, en_cx, en_cy, 2705.0, True, 75.0),
        ], "Wooden tower hall with stairs & green lawn side archways"),
        (13, "airship_bridge_cabin", ["398280801", "398280802"], (sm13_raw, sm13_cov), [
            ("801_p1_jp", "398280801", *jp_info("398280801"), 200.0, False, 75.0),
            ("801_p1_en", "398280801", en_path, en_cx, en_cy, 2790.0, True, 75.0),
            ("802_p0_jp", "398280802", *jp_info("398280802"), 512.0, False, 75.0),
        ], "Airship red-carpeted bridge cabin"),
        (14, "airship_aft_deck_sky", ["398280802"], (sm14_raw, sm14_cov), [
            ("802_p1_jp", "398280802", *jp_info("398280802"), 528.0, False, 75.0),
            ("802_p1_en", "398280802", en_path, en_cx, en_cy, 2905.0, True, 75.0),
        ], "Airship aft railing overlooking blue sky & clouds"),
        (15, "airship_fore_deck_sky", ["398280803"], (sm15_raw, sm15_cov), [
            ("803_p0a_jp", "398280803", *jp_info("398280803"), 815.0, False, 75.0),
            ("803_p0a_en", "398280803", en_path, en_cx, en_cy, 3060.0, True, 75.0),
        ], "Airship fore deck beneath blue sky & clouds"),
        (16, "mountain_cliff_valley", ["398280803"], (sm16_raw, sm16_cov), [
            ("803_p1_jp", "398280803", *jp_info("398280803"), 856.0, False, 75.0),
            ("803_p1_en", "398280803", en_path, en_cx, en_cy, 3098.0, True, 75.0),
        ], "Green mountain cliff overlooking deep ravine & forest valley"),
        (17, "sky_clouds_void", ["398280802", "398280803"], (sm17_raw, sm17_cov), [
            ("802_p2a_jp", "398280802", *jp_info("398280802"), 538.0, False, 75.0),
            ("803_p0b_jp", "398280803", *jp_info("398280803"), 846.0, False, 75.0),
        ], "Open sky cloudscape for aerial Veritas appearances"),
        (18, "green_wind_vortex", ["398280802"], (sm18_raw, sm18_cov), [
            ("802_p2b_jp", "398280802", *jp_info("398280802"), 550.0, False, 75.0),
            ("802_p2b_en", "398280802", en_path, en_cx, en_cy, 2924.0, True, 75.0),
        ], "Green vertical wind vortex flight backdrop"),
        (19, "ending_black_void", ["398280803", "398280101"], (sm19_raw, sm19_cov), [
            ("803_p3_jp", "398280803", *jp_info("398280803"), 1002.0, False, 75.0),
        ], "Black void backdrop for ending 'fin' card & voiceover cuts"),
    ]

    if args.dump_raw is not None:
        args.dump_raw.mkdir(parents=True, exist_ok=True)
        for mid, slug, _, (raw_bgr, raw_cov), _, _ in submap_specs:
            filled = _fill_uncovered_edges(raw_bgr, raw_cov)
            cv2.imwrite(str(args.dump_raw / f"raw_sm{mid:02d}_{slug}.png"), filled)
            print(f"  Dumped raw_sm{mid:02d}_{slug}.png: {filled.shape[1]}x{filled.shape[0]} cov={raw_cov.mean():.3f}", flush=True)
        return

    print("[3/5] Cleaning static actors, adding 4-tile pan border, packing 58x58 tiles (c828_mc_)...", flush=True)
    packer = mbc.TileAtlasPacker(prefix=TEXTURE_PREFIX, start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232 world px
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for mid, slug, sids, (raw_bgr, raw_cov), _, note in submap_specs:
        world_bgr = clean_submap_world(mid, raw_bgr, raw_cov)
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
            "tiles_w": tw,
            "tiles_h": th,
            "world_w": tw * TILE_PX,
            "world_h": th * TILE_PX,
            "content_origin_world": [pad_px, pad_px],
            "content_size_world": [ww, wh],
            "pan_bounds_world": {
                "x_min": pad_px,
                "x_max": max(pad_px, pad_px + ww - WORLD_VIEW_W),
                "y_min": pad_px,
                "y_max": max(pad_px, pad_px + wh - WORLD_VIEW_H),
            },
            "note": note,
        })
        print(f"  sm{mid:02d} ({slug:28s}): content={ww:4d}x{wh:4d}w -> tiles={tw:2d}x{th:2d} ({tw*TILE_PX:4d}x{th*TILE_PX:4d}w)", flush=True)

    chips, chip_pngs = packer.export_sheets()
    total_unique_tiles = sum(packer._sheet_counts)
    print(f"  Packed {total_unique_tiles} unique tiles into {len(chips)} sheets (prefix={TEXTURE_PREFIX}_)", flush=True)

    # Verify every c828_mc_*.png exists with valid 986x986 RGBA and non-zero alpha
    for _, fname in chips:
        assert fname.startswith(f"{TEXTURE_PREFIX}_") and fname.endswith(".png"), f"Unexpected chip filename {fname}"
        assert fname in chip_pngs, f"Missing PNG bytes for {fname}"
        im = Image.open(io.BytesIO(chip_pngs[fname]))
        assert im.mode == "RGBA" and im.size == (mbc.SHEET_PX, mbc.SHEET_PX), f"Invalid RGBA/size for {fname}: {im.mode} {im.size}"
        arr_a = np.asarray(im)[:, :, 3]
        assert int(arr_a.max()) > 0, f"Zero alpha in {fname}"

    print("[4/5] Compiling map.bin & packing 29828100.cpk (Sorted=1 + TOC/ITOC bijection + 0 JP chars)...", flush=True)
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
    assert mbc.compile_map_bin(reparsed) == map_bin, "Compiled map.bin failed lossless roundtrip!"

    map_text_lines = "".join(
        f"{120002 + 2 * m['submap_id']},천궁을 누비는 꿈 · 구역 {m['submap_id']}\r\n"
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

    # Unpack & verify CPK + map.bin + all c828_mc_*.png
    raw_cpk = OUT_CPK.read_bytes()
    pack_chk = _cpk.Cpk.load_bytes(raw_cpk, encoding="cp932")
    unpacked = {e.filename: pack_chk.file_bytes(e.toc_index) for e in pack_chk.file_infos()}
    mbc.parse_map_bin(unpacked["map.bin"])
    for _, fn in chips:
        assert fn in unpacked and len(unpacked[fn]) > 0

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

    print("[5/5] Verifying every submap against clean video frames + rendering proof sheet & map_build_summary.json...", flush=True)
    proof_rows: list[np.ndarray] = []
    all_nccs: list[float] = []
    all_ssims: list[float] = []
    scene_seg_scores: dict[str, list[dict[str, Any]]] = {}

    for mid, slug, sids, _, ref_specs, note in submap_specs:
        ren_world, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        seg_scores: dict[str, dict[str, Any]] = {}
        prim_ref: np.ndarray | None = None
        prim_crop: np.ndarray | None = None
        prim_key = ref_specs[0][0]

        for rk, sid, vp, rcx, rcy, rt, r_is_en, pct in ref_specs:
            ref_fr = grab_ref_frame(vp, rcx, rcy, rt)
            ev = eval_bg_metrics(ren_world, ref_fr, is_en=r_is_en, pct=pct)
            # Prefer EN ref for visual proof panel when available, else first ref
            if prim_ref is None or r_is_en:
                prim_ref = ref_fr
                prim_crop = ev["crop_ren"]
                prim_key = rk
            rec = {
                "submap_id": mid,
                "slug": slug,
                "scene_id": sid,
                "source_lang": "en_720p" if r_is_en else "jp_480p",
                "bg_ncc": ev["bg_ncc"],
                "bg_ssim": ev["bg_ssim"],
                "full_ncc": ev["full_ncc"],
                "cam_world": ev["cam_world"],
            }
            seg_scores[rk] = rec
            scene_seg_scores.setdefault(sid, []).append(rec)
            all_nccs.append(ev["bg_ncc"])
            all_ssims.append(ev["bg_ssim"])

        min_ncc = min(v["bg_ncc"] for v in seg_scores.values())
        med_ncc = round(float(np.median([v["bg_ncc"] for v in seg_scores.values()])), 4)
        min_ssim = min(v["bg_ssim"] for v in seg_scores.values())
        med_ssim = round(float(np.median([v["bg_ssim"] for v in seg_scores.values()])), 4)
        submaps_meta[mid]["min_bg_ncc"] = min_ncc
        submaps_meta[mid]["median_bg_ncc"] = med_ncc
        submaps_meta[mid]["min_bg_ssim"] = min_ssim
        submaps_meta[mid]["median_bg_ssim"] = med_ssim
        submaps_meta[mid]["segment_verify"] = seg_scores
        print(f"  sm{mid:02d} ({slug:28s}): med_ncc={med_ncc:.4f} med_ssim={med_ssim:.4f} min_ncc={min_ncc:.4f} min_ssim={min_ssim:.4f}", flush=True)

        # Proof row: [Original Video Frame | Reconstructed Submap Crop | Full Submap Overview]
        th_p, tw_p = 310, 195
        assert prim_ref is not None and prim_crop is not None
        orig_s = cv2.resize(prim_ref[:660, :], (tw_p, th_p), interpolation=cv2.INTER_AREA)
        ren_s = cv2.resize(prim_crop[:660, :], (tw_p, th_p), interpolation=cv2.INTER_AREA)

        ov_src = ren_world[pad_px : ren_world.shape[0] - pad_px, pad_px : ren_world.shape[1] - pad_px]
        ov_panel_w = 500
        scale_ov = min((th_p - 30) / max(1, ov_src.shape[0]), (ov_panel_w - 8) / max(1, ov_src.shape[1]))
        ov_w = max(50, int(round(ov_src.shape[1] * scale_ov)))
        ov_h = max(50, int(round(ov_src.shape[0] * scale_ov)))
        ov_s = cv2.resize(ov_src, (ov_w, ov_h), interpolation=cv2.INTER_AREA)
        ov_pad = np.zeros((th_p, ov_panel_w, 3), dtype=np.uint8)
        y_off = 28 + (th_p - 28 - ov_h) // 2
        x_off = (ov_panel_w - ov_w) // 2
        ov_pad[y_off : y_off + ov_h, x_off : x_off + ov_w] = ov_s

        row = np.hstack([orig_s, ren_s, ov_pad])
        row[:26, :] = (row[:26, :].astype(np.uint16) // 3).astype(np.uint8)
        pb = submaps_meta[mid]["pan_bounds_world"]
        sids_lbl = ",".join(s[-3:] for s in sids)
        ps = seg_scores[prim_key]
        cv2.putText(row, f"sm{mid:02d} {slug[:16]} ({prim_key})", (4, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.34, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            row,
            f"NCC={ps['bg_ncc']:.4f} SSIM={ps['bg_ssim']:.4f}",
            (tw_p + 4, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.34,
            (80, 255, 80) if ps["bg_ncc"] >= 0.98 else (0, 165, 255),
            1,
            cv2.LINE_AA,
        )
        cv2.putText(
            row,
            f"sm{mid:02d} {rmeta['world_w']}x{rmeta['world_h']} panX=[{pb['x_min']},{pb['x_max']}] panY=[{pb['y_min']},{pb['y_max']}] sc={sids_lbl}",
            (2 * tw_p + 4, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.33,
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
    assert ok_enc, "Failed to encode proof sheet PNG"
    tmp_proof = OUT_PROOF.with_suffix(".png.tmp")
    tmp_proof.write_bytes(enc_buf.tobytes())
    os.replace(tmp_proof, OUT_PROOF)

    # Load 30fps strict event summary if available
    ev_by_sid: dict[str, dict[str, Any]] = {}
    ev_oow: int | None = None
    if EVENTS_SUMMARY_JSON.is_file():
        ev_sum = json.loads(EVENTS_SUMMARY_JSON.read_text(encoding="utf-8"))
        ev_oow = int(ev_sum.get("oow_violations", 0))
        for es in ev_sum.get("scenes") or []:
            ev_by_sid[str(es["scene_id"])] = es

    scenes_summary: list[dict[str, Any]] = []
    for sc in idx["scenes"]:
        sid = str(sc["scene_id"])
        recs = scene_seg_scores.get(sid) or []
        uniq_subs: list[int] = []
        for r in recs:
            if r["submap_id"] not in uniq_subs:
                uniq_subs.append(r["submap_id"])
        ev_sc = ev_by_sid.get(sid) or {}
        scenes_summary.append({
            "scene_id": sid,
            "stage": sc["stage"],
            "mission_id": sc["mission_id"],
            "title_ko": sc.get("title_ko"),
            "title_jp": sc.get("title_jp"),
            "title_en": sc.get("title_en"),
            "declared_map_id": str(CUSTOM_MAP_ID),
            "map_id": CUSTOM_MAP_ID,
            "map_cpk": CUSTOM_MAP_CPK,
            "submap_index": uniq_subs[0] if uniq_subs else None,
            "submap_indices": uniq_subs,
            "scene_map_override_needed": False,
            "declared_bgm_ids": sc.get("declared_bgm_ids") or [],
            "primary_bgm_id": ev_sc.get("primary_bgm_id"),
            "events_30fps_counts": ev_sc.get("counts"),
            "strict_window_check": ev_sc.get("strict_window_check"),
            "bg_ncc_median": round(float(np.median([r["bg_ncc"] for r in recs])), 4) if recs else None,
            "bg_ssim_median": round(float(np.median([r["bg_ssim"] for r in recs])), 4) if recs else None,
        })

    med_ncc_all = round(float(np.median(all_nccs)), 4)
    med_ssim_all = round(float(np.median(all_ssims)), 4)
    # Primary native-source scores (EN 720p where available; JP 480p for JP-only segments)
    prim_nccs: list[float] = []
    prim_ssims: list[float] = []
    for sm in submaps_meta:
        sv = sm["segment_verify"]
        has_en_set = {rec["scene_id"] for rec in sv.values() if rec["source_lang"] == "en_720p"}
        for rk, rec in sv.items():
            if rec["source_lang"] == "en_720p" or (rec["scene_id"] not in has_en_set) or ("701_p" in rk and "701_p3" not in rk) or ("802_p2a" in rk) or ("803_p0b" in rk) or ("803_p3" in rk):
                prim_nccs.append(rec["bg_ncc"])
                prim_ssims.append(rec["bg_ssim"])
    med_ncc_prim = round(float(np.median(prim_nccs)), 4)
    med_ssim_prim = round(float(np.median(prim_ssims)), 4)
    summary_doc = {
        "schema_version": "1.0",
        "area_id": AREA_ID,
        "area_title": idx["area_title"],
        "custom_map_id": CUSTOM_MAP_ID,
        "custom_map_cpk": CUSTOM_MAP_CPK,
        "cpk_path": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
        "proof_sheet_path": str(OUT_PROOF.relative_to(ROOT)).replace("\\", "/"),
        "builder_script": "build/make_828_custom_map.py",
        "texture_prefix": f"{TEXTURE_PREFIX}_",
        "mst_verification": {
            "f_mission_mst_story_missions": 18,
            "all_missions_declare_map_id": str(CUSTOM_MAP_ID),
            "f_resource_map_mst_stub": "151010100.cpk",
            "scene_map_overrides_count": 0,
            "note": "Verified directly against F_MISSION_MST.ndjson and F_RESOURCE_MAP_MST.ndjson: all 18 missions (8280101..8280807) have 1:1 scene-per-mission and declare map_id=298281; 0 _SCENE_MAP_OVERRIDES required.",
        },
        "cpk_verification": {
            "size_bytes": OUT_CPK.stat().st_size,
            "template_cpk": tpl_path.name,
            "total_entries": total_entries,
            "unique_tile_count": total_unique_tiles,
            "unique_c828_mc_png_count": len(chips),
            "c828_mc_pngs": [fn for _, fn in chips],
            "toc_sorted": sorted_ok,
            "toc_itoc_bijection": bijection_ok,
            "jp_chars_in_map_text": 0,
            "map_bin_roundtrip_exact": True,
        },
        "quality_summary": {
            "submap_count": len(submaps_meta),
            "scene_count": len(scenes_summary),
            "median_bg_ncc": med_ncc_all,
            "min_bg_ncc": round(min(all_nccs), 4),
            "median_bg_ssim": med_ssim_all,
            "min_bg_ssim": round(min(all_ssims), 4),
            "primary_source_median_bg_ncc": med_ncc_prim,
            "primary_source_median_bg_ssim": med_ssim_prim,
            "events_30fps_oow_violations": ev_oow,
        },
        "submaps": submaps_meta,
        "scenes": scenes_summary,
    }
    tmp_sum = OUT_SUMMARY.with_suffix(".json.tmp")
    tmp_sum.write_text(json.dumps(summary_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_sum, OUT_SUMMARY)
    print(f"DONE in {time.time() - t0:.1f}s | {len(submaps_meta)} submaps | med_ncc={med_ncc_all:.4f} med_ssim={med_ssim_all:.4f}", flush=True)


if __name__ == "__main__":
    main()
