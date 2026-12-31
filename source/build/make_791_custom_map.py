#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29791100.cpk (22 submaps) for Area 791.

Area 791 (ふたりの領域 / Domain for Two / 두 사람의 영역 · Nalu/Est/Ryuka/Shinju · 22 scenes / 22 missions):
  - F_MISSION_MST maps all 22 story missions (7910101..7910808) 1:1 to custom map_id=297911
    (29791100.cpk), requiring 0 _SCENE_MAP_OVERRIDES entries.
  - Source video: en_full_BWRDvsWKoew.mp4 (1280x720 @ 30fps, active viewport x=[439,841],
    y=[1,701] -> 402x700; dialogue_border_y=454; scale_v = 402/640 = 0.628125 -> 640x1114 world).
  - Submaps in 29791100.cpk (unique prefix `c791_mc_`):
      sm00 night_cliff_ledge_a     : 10101_g0 (+ 10101_g1 red flash transition)
      sm01 night_cliff_waterfall   : 10101_g2
      sm02 night_cave_wall         : 10102_g0
      sm03 night_cliff_abyss_edge  : 10102_g1
      sm04 aldore_lab_pod_room     : 10201_g0 + 10501_g0
      sm05 aldore_lab_pod_corridor : 10202_g0 + 10801_g1
      sm06 aldore_lab_console_room : 10203_g0 + 10601_g0
      sm07 manor_red_foyer_stairs  : 10301_g0
      sm08 canyon_rocky_trail      : 10302_g0 + 10302_g1
      sm09 canyon_cliff_pass       : 10303_g0
      sm10 hideout_campfire_cavern : 10401_g0 + 10403_g0 + 10403_g1
      sm11 sandy_plateau_edge      : 10402_g0
      sm12 abyss_cliff_ledge       : 10502_g0 + 10502_g2
      sm13 aldore_prison_corridor  : 10502_g1
      sm14 canyon_rocky_summit     : 10503_g0
      sm15 dusk_ruins_plateau      : 10602_g0
      sm16 barren_mountain_ridge   : 10603_g0
      sm17 aldore_command_center   : 10701_g0 + 10801_g0
      sm18 facility_outer_gate     : 10701_g1 + 10702_g0 + 10702_g2
      sm19 dusk_ridge_battlefield  : 10702_g1
      sm20 white_pillar_corridor   : 10802_g0 + 10802_g1
      sm21 sandy_territory_ending  : 10803_g0 + 10803_g1

Outputs:
  - build/out/story_reconstruct/791/29791100.cpk (c791_mc_ prefix, Sorted=1, TOC/ITOC bijection)
  - build/out/story_reconstruct/791/custom_map_proof_sheet.png
  - build/out/story_reconstruct/791/map_build_summary.json

Usage:
  $env:PYTHONIOENCODING="utf-8"; python -I -X utf8 build/make_791_custom_map.py
"""
from __future__ import annotations

import argparse
import concurrent.futures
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

AREA_ID = 791
CUSTOM_MAP_ID = 297911
CUSTOM_MAP_CPK = "29791100.cpk"
TEXTURE_PREFIX = "c791_mc"

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "791"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
EVENTS_SUMMARY_JSON = OUT_DIR / "events_30fps" / "summary.json"
EVENTS_CONSOLIDATED_JSON = OUT_DIR / "events_30fps.json"
EVENTS_DIR = OUT_DIR / "events_30fps"
OUT_CPK = OUT_DIR / CUSTOM_MAP_CPK
OUT_PROOF = OUT_DIR / "custom_map_proof_sheet.png"
OUT_SUMMARY = OUT_DIR / "map_build_summary.json"

CROP_X = (439, 841)
CROP_Y = (1, 701)
EN_W = 402
EN_H = 700
WDLG_V = 454
SCALE_V = float(EN_W) / 640.0        # 0.628125
WORLD_SCALE = 640.0 / float(EN_W)    # 1.5920398
W_FR_W = 640
W_FR_H = int(round(EN_H * WORLD_SCALE))   # 1114
WDLG_W = int(round(WDLG_V * WORLD_SCALE)) # 723

TILE_PX = mbc.TILE_PX    # 58
BORDER_TILES = 4         # 232 world px outer padding

_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")

LOCK_X_SEGS = {"10102_g1", "10302_g0", "10302_g1", "10602_g0", "10701_g0", "10802_g0", "10802_g1"}
DARK_SEGS = {"10102_g0"}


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


def _is_dlg_w(fr_w: np.ndarray) -> bool:
    box = fr_w[745:1070, 32:-32]
    br = box[:, :, 0].astype(np.int16) - box[:, :, 2].astype(np.int16)
    return (float(br.mean()) > 22.0 and float((br > 20).mean()) > 0.50) or float(box.mean()) < 14.0


def _decode_and_track_one(args: tuple[Any, ...]) -> tuple[str, dict[str, Any]]:
    key, sid, t0, t1, f0, f1, vp_str = args
    dur = max(0.25, t1 - t0)
    fps_out = min(10.0, max(2.5, min(90.0 / dur, 4.0)))
    if dur < 4.0:
        fps_out = 8.0

    cw, ch = CROP_X[1] - CROP_X[0], CROP_Y[1] - CROP_Y[0]
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{t0:.4f}",
        "-t", f"{dur:.4f}",
        "-i", vp_str,
        "-vf", f"fps={fps_out:.4f},crop={cw}:{ch}:{CROP_X[0]}:{CROP_Y[0]},scale={W_FR_W}:{W_FR_H}:flags=lanczos,format=bgr24",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    raw = subprocess.check_output(cmd)
    fbytes = W_FR_W * W_FR_H * 3
    n = len(raw) // fbytes
    arr = np.frombuffer(raw[: n * fbytes], dtype=np.uint8).reshape((n, W_FR_H, W_FR_W, 3))

    dark_ok = key in DARK_SEGS
    lock_x = key in LOCK_X_SEGS
    samples: list[tuple[int, np.ndarray, bool, float, float]] = []
    for i in range(n):
        fr_w = arr[i].copy()
        pf = fr_w[90:690, 26:-26]
        m = float(pf.mean())
        sd = float(pf.std())
        p95 = float(np.percentile(pf, 95))
        rb = float(pf[:, :, 2].mean() - pf[:, :, 0].mean())
        if rb > 85.0 and float(pf[:, :, 1].mean()) < 25.0:
            continue
        if sd < 10.0:
            continue  # reject flat gray/white/black fade-in/fade-out screens
        if dark_ok:
            ok_lum = p95 >= 14.0 and m <= 190.0
        else:
            ok_lum = 18.0 <= m <= 215.0 and not (p95 >= 250.0 and m > 175.0)
        if not ok_lum:
            continue
        fi_est = int(round(f0 + (i + 0.5) * 30.0 / fps_out))
        nd = not _is_dlg_w(fr_w)
        samples.append((fi_est, fr_w, nd, m, rb))

    if not samples:
        raise RuntimeError(f"No valid frames decoded for {key}")

    med_m = float(np.median([s[3] for s in samples]))
    med_rb = float(np.median([s[4] for s in samples]))
    if dark_ok:
        kept = [s for s in samples if abs(s[4] - med_rb) <= 40.0 and s[3] <= max(145.0, 1.9 * med_m)]
    else:
        kept = [s for s in samples if 0.80 * med_m <= s[3] <= 1.25 * med_m and abs(s[4] - med_rb) <= 28.0]
    if len(kept) < max(3, len(samples) // 3):
        kept = samples

    top_w, bot_w = 10, WDLG_W - 14
    bh_w = bot_w - top_w
    boxes = (
        (60, 46, W_FR_W - 60, bh_w - 46),
        (W_FR_W // 2 - 125, bh_w // 2 - 125, W_FR_W // 2 + 125, bh_w // 2 + 125),
    )
    ref_w = kept[0][1]
    prev_w = kept[0][1]
    rx, ry = 0, 0
    tracked: list[tuple[int, np.ndarray, bool, int, int]] = [(kept[0][0], kept[0][1], kept[0][2], 0, 0)]

    for fi_est, fr_w, nd, _m, _rb in kept[1:]:
        diff = float(cv2.absdiff(fr_w[top_w:bot_w, 30:-30], prev_w[top_w:bot_w, 30:-30]).mean())
        prev_cx, prev_cy = tracked[-1][3], tracked[-1][4]
        if diff < 0.8:
            cx, cy = prev_cx, prev_cy
        else:
            best = (-1.0, 0, 0)
            for x0, y0, x1, y1 in boxes:
                tpl = ref_w[top_w + y0 : top_w + y1, x0:x1]
                roi = fr_w[top_w:bot_w, :]
                if roi.shape[0] < tpl.shape[0] or roi.shape[1] < tpl.shape[1]:
                    continue
                res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
                _, mv, _, loc = cv2.minMaxLoc(res)
                if mv > best[0]:
                    dx = 0 if lock_x else int(x0 - loc[0])
                    dy = int((top_w + y0) - (top_w + loc[1]))
                    best = (mv, dx, dy)
                if mv >= 0.80:
                    break
            if best[0] >= 0.50:
                cx, cy = rx + best[1], ry + best[2]
                if abs(best[1]) >= 10 or abs(best[2]) >= 10:
                    ref_w = fr_w
                    rx, ry = cx, cy
            else:
                cx, cy = prev_cx, prev_cy
        prev_w = fr_w
        tracked.append((fi_est, fr_w, nd, cx, cy))

    n_tot = len(tracked)
    sel_idx = set(range(0, n_tot, max(1, n_tot // 28)))
    sel_idx.add(n_tot - 1)
    nd_idx = [i for i, t in enumerate(tracked) if t[2]]
    if nd_idx:
        sel_idx.update(nd_idx[:: max(1, len(nd_idx) // 18)])
        sel_idx.add(nd_idx[-1])
    sel_idx.add(min(range(n_tot), key=lambda i: tracked[i][3]))
    sel_idx.add(max(range(n_tot), key=lambda i: tracked[i][3]))
    sel_idx.add(min(range(n_tot), key=lambda i: tracked[i][4]))
    sel_idx.add(max(range(n_tot), key=lambda i: tracked[i][4]))
    sel_list = [tracked[i] for i in sorted(sel_idx)[:48]]

    xs = [t[3] for t in sel_list]
    ys = [t[4] for t in sel_list]
    nds_sel = [t for t in sel_list if t[2]]
    ref_tup = nds_sel[len(nds_sel) // 2] if len(nds_sel) >= 2 else sel_list[len(sel_list) // 2]
    ref_vid = cv2.resize(ref_tup[1], (EN_W, EN_H), interpolation=cv2.INTER_AREA)

    return key, {
        "frames": sel_list,
        "pan_world": [min(xs), max(xs), min(ys), max(ys)],
        "ref_fr_vid": ref_vid,
        "ref_nd": bool(ref_tup[2]),
        "ref_frame_idx": int(ref_tup[0]),
        "nd_count": len(nd_idx),
    }


def decode_and_track_segments(
    video_path: Path,
    scenes: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    jobs = []
    for sc in scenes:
        sid = str(sc["scene_id"])
        for seg in sc["segments"]:
            key = f"{sid[-5:]}_g{seg['i']}"
            if key == "10101_g1":
                continue  # 0.97s solid red slash/flash transition on sm00
            jobs.append((
                key, sid,
                float(seg["start_sec"]), float(seg["end_sec"]),
                int(seg["start_frame"]), int(seg["end_frame"]),
                str(video_path),
            ))

    seg_tracks: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for key, res in pool.map(_decode_and_track_one, jobs):
            seg_tracks[key] = res
            pw = res["pan_world"]
            print(
                f"  [decode] {key}: kept={len(res['frames'])} nd={res['nd_count']} "
                f"pan_w=[{pw[0]}..{pw[1]}, {pw[2]}..{pw[3]}]",
                flush=True,
            )
    return seg_tracks


def build_world_placed(
    seg_track: dict[str, Any],
    off_x: int = 0,
    off_y: int = 0,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    pad_side = 4
    skip_x = 175
    pause_x = W_FR_W - 115
    ui_h = 104
    dlg_top = WDLG_W - 12

    for _fi, w_fr, nd, cx_w, cy_w in seg_track["frames"]:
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
    anchor: np.ndarray,
    other: np.ndarray,
) -> tuple[float, int, int]:
    oh, ow = other.shape[:2]
    mask = other.sum(axis=2) > 15
    rows = np.where(mask[:, 45 : ow - 45].mean(axis=1) > 0.85)[0]
    r0 = int(rows[0]) + 15 if len(rows) > 100 else 80
    r1 = int(rows[-1]) - 15 if len(rows) > 100 else oh - 80
    boxes = [
        (40, r0, ow - 40, min(r1, r0 + 360)),
        (40, max(r0, (r0 + r1) // 2 - 180), ow - 40, min(r1, (r0 + r1) // 2 + 180)),
        (40, max(r0, r1 - 360), ow - 40, r1),
    ]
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
    feather: int = 5,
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
    x0, y0, _x1, _y1 = dst_xyxy
    sx0, sy0 = src_xy
    _clone_rect(img, dst_xyxy, sx0 - x0, sy0 - y0, feather=feather)


def _fill_top_hud_notches(img: np.ndarray, cov: np.ndarray | None = None) -> None:
    """Fill unvisited top-left SKIP and top-right PAUSE cutouts cleanly from immediately below."""
    h, w = img.shape[:2]
    for x0, x1 in ((0, min(w, 178)), (max(0, w - 120), w)):
        blk = img[:108, x0:x1].sum(axis=2) < 12
        if cov is not None:
            blk |= ~cov[:108, x0:x1]
        if not blk.any():
            continue
        ys = np.where(blk.any(axis=1))[0]
        if len(ys):
            y_end = min(106, int(ys.max()) + 4)
            if y_end + 110 < h:
                _copy_patch(img, (x0, 0, x1, y_end), (x0, y_end + 4), feather=4)


def _tile_texture_region(
    img: np.ndarray,
    mask: np.ndarray,
    sample_xyxy: tuple[int, int, int, int],
) -> None:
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
    """Extend bottom region (where nd=0) seamlessly to target_h without black bars."""
    h, w = img.shape[:2]
    if h >= target_h and valid_y_end >= h:
        return img
    out_h = max(h, target_h)
    out = np.zeros((out_h, w, 3), dtype=np.uint8)
    out[:h] = img
    x0, y0, x1, y1 = sample_xyxy
    swatch = out[max(0, y0) : min(h, y1), max(0, x0) : min(w, x1)].copy()
    sh, sw = swatch.shape[:2]
    if sw >= w - 4:
        for yy in range(valid_y_end, out_h):
            sy = (yy - valid_y_end) % sh
            out[yy, :sw] = swatch[sy]
            if sw < w:
                out[yy, sw:] = swatch[sy, -1:]
    else:
        mask = np.zeros((out_h, w), dtype=bool)
        mask[valid_y_end:, :] = True
        _tile_texture_region(out, mask, sample_xyxy)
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
) -> np.ndarray:
    """Clean residual static actors, HUD corner notches, and extend nd=0 bottoms in 1:1 world coords."""
    out = raw_world.copy()
    h, w = out.shape[:2]

    # Top HUD corner notches (skip indoor/manor/corridor maps where top corners have genuine architecture/void)
    if submap_id not in (4, 5, 6, 7, 13, 17, 20):
        _fill_top_hud_notches(out, cov_world)

    if submap_id == 0:
        # sm00 night_cliff_ledge_a (632x707 -> 1114): 3 faint soldier ghosts + bottom extension
        _copy_patch(out, (190, 440, 255, 550), (110, 440), feather=5)
        _copy_patch(out, (440, 355, 505, 455), (340, 455), feather=5)
        _copy_patch(out, (475, 435, 540, 540), (370, 435), feather=5)
        out = _tile_fill_bottom(out, min(h - 10, 695), (0, 520, w, 685), target_h=W_FR_H)
    elif submap_id == 1:
        # sm01 night_cliff_waterfall (632x707 -> 1114): kneeling soldier + bottom extension
        _copy_patch(out, (262, 515, 326, 598), (150, 515), feather=5)
        out = _tile_fill_bottom(out, min(h - 10, 695), (0, 520, 250, 660), target_h=W_FR_H)
    elif submap_id == 2:
        # sm02 night_cave_wall (632x1189): faint center ghost
        _copy_patch(out, (280, 595, 345, 705), (185, 595), feather=5)
    elif submap_id == 3:
        # sm03 night_cliff_abyss_edge (632x707 -> 1114): Shinju + bottom extension
        _copy_patch(out, (282, 480, 350, 600), (165, 480), feather=5)
        out = _tile_fill_bottom(out, min(h - 10, 695), (0, 570, w, 685), target_h=W_FR_H)
    elif submap_id == 4:
        # sm04 aldore_lab_pod_room (632x1159): top corners + 2 soldiers near bottom table
        _copy_patch(out, (0, 0, 175, 102), (178, 0), feather=3)
        _copy_patch(out, (515, 0, w, 102), (390, 0), feather=3)
        _copy_patch(out, (300, 835, 378, 918), (175, 835), feather=5)
        _copy_patch(out, (250, 1005, 325, 1055), (185, 725), feather=4)
        _copy_patch(out, (250, 1052, 325, min(h, 1125)), (120, 1052), feather=5)
    elif submap_id == 5:
        # sm05 aldore_lab_pod_corridor (632x1171): tiny top hair tip at (275..330, 15..58)
        _copy_patch(out, (275, 10, 332, 62), (275, 115), feather=4)
    elif submap_id == 6:
        # sm06 aldore_lab_console_room (632x883 -> 1114): top notches + 2 soldiers + doorway bottom extension
        _copy_patch(out, (0, 0, 175, 96), (0, 98), feather=3)
        _copy_patch(out, (515, 0, w, 96), (515, 98), feather=3)
        _copy_patch(out, (272, 505, 350, 622), (145, 505), feather=5)
        _copy_patch(out, (268, 792, 345, 836), (268, 715), feather=4)
        # Extend doorway cleanly to 1114 keeping side outer voids black
        ext = np.zeros((W_FR_H, w, 3), dtype=np.uint8)
        ext[:h] = out
        door_swatch = out[610:700, 200:434].copy()
        sh, sw = door_swatch.shape[:2]
        for yy in range(h - 6, W_FR_H):
            ext[yy, 200:434] = door_swatch[(yy - (h - 6)) % sh]
        out = ext
    elif submap_id == 7:
        # sm07 manor_red_foyer_stairs (1009x1547): top dark ceiling molding + ghost on dark carpet
        _copy_patch(out, (0, 0, 178, 102), (180, 0), feather=4)
        _copy_patch(out, (515, 0, 640, 102), (390, 0), feather=4)
        _copy_patch(out, (348, 855, 395, 952), (415, 855), feather=5)
    elif submap_id == 8:
        # sm08 canyon_rocky_trail (651x1417): Nalu & Kual at (290..395, 410..538)
        _copy_patch(out, (288, 408, 398, 540), (410, 408), feather=6)
    elif submap_id == 10:
        # sm10 hideout_campfire_cavern (632x1106): faint orange actor/ghost on left edge of mat
        _copy_patch(out, (325, 418, 382, 502), (240, 418), feather=5)
    elif submap_id == 11:
        # sm11 sandy_plateau_edge (632x1106): 5 Kual tigers + Nalu
        _copy_patch(out, (118, 108, 204, 208), (30, 220), feather=5)
        _copy_patch(out, (182, 165, 268, 268), (30, 220), feather=5)
        _copy_patch(out, (292, 248, 388, 355), (490, 248), feather=5)
        _copy_patch(out, (412, 165, 498, 268), (520, 220), feather=5)
        _copy_patch(out, (478, 108, 562, 208), (520, 220), feather=5)
        _copy_patch(out, (292, 438, 382, 575), (140, 340), feather=6)
    elif submap_id == 12:
        # sm12 abyss_cliff_ledge (632x1106): Nalu & Kual
        _copy_patch(out, (262, 438, 410, 575), (262, 650), feather=6)
    elif submap_id == 13:
        # sm13 aldore_prison_corridor (632x707 -> 1114): top dark ceiling + Ryuka + bottom pink hair tip + floor extension
        _copy_patch(out, (0, 0, 178, 102), (180, 0), feather=4)
        _copy_patch(out, (515, 0, w, 102), (390, 0), feather=4)
        _copy_patch(out, (202, 330, 268, 448), (402, 330), feather=5)
        _copy_patch(out, (280, 675, 365, min(h, 712)), (175, 675), feather=4)
        out = _tile_fill_bottom(out, min(h - 10, 695), (0, 490, w, 580), target_h=W_FR_H)
    elif submap_id == 14:
        # sm14 canyon_rocky_summit (906x707 -> 1114): Shinju + Nalu/Kual + bottom extension preserving cliff
        _copy_patch(out, (282, 268, 358, 388), (400, 268), feather=5)
        _copy_patch(out, (262, 502, 368, 642), (420, 502), feather=6)
        ext = np.zeros((W_FR_H, w, 3), dtype=np.uint8)
        ext[:h] = out
        swatch = out[540:695, :].copy()
        sh = swatch.shape[0]
        for yy in range(h - 6, W_FR_H):
            ext[yy] = swatch[(yy - (h - 6)) % sh]
        out = ext
    elif submap_id == 15:
        # sm15 dusk_ruins_plateau (632x1256): top actor + lying soldiers + 8 soldiers + 3 center actors
        _copy_patch(out, (278, 55, 358, 140), (170, 55), feather=5)
        _copy_patch(out, (162, 138, 282, 198), (162, 75), feather=5)
        _copy_patch(out, (342, 232, 462, 292), (465, 232), feather=5)
        # 8 formation soldiers in two blocks (clean wave-sand at y=595..695)
        _copy_patch(out, (96, 388, 285, 598), (96, 595), feather=6)
        _copy_patch(out, (335, 388, 555, 598), (335, 595), feather=6)
        # 3 lower actors
        _copy_patch(out, (202, 692, 268, 818), (95, 692), feather=5)
        _copy_patch(out, (282, 728, 348, 848), (95, 728), feather=5)
        _copy_patch(out, (372, 702, 438, 822), (465, 702), feather=5)
    elif submap_id == 16:
        # sm16 barren_mountain_ridge (632x1222): yellow Kual + 2 soldiers + blue actor
        _copy_patch(out, (218, 288, 408, 368), (110, 390), feather=5)
        _copy_patch(out, (222, 718, 294, 838), (115, 718), feather=5)
        _copy_patch(out, (336, 718, 408, 838), (445, 718), feather=5)
        _copy_patch(out, (272, 812, 344, 898), (115, 812), feather=5)
    elif submap_id == 17:
        # sm17 aldore_command_center (632x765 -> 1114): top black ceiling + 2 actors + bottom floor extension
        _copy_patch(out, (278, 342, 352, 452), (195, 342), feather=5)
        _copy_patch(out, (278, 592, 352, 708), (155, 592), feather=5)
        out = _tile_fill_bottom(out, min(h - 10, 745), (0, 590, w, 715), target_h=W_FR_H)
    elif submap_id == 18:
        # sm18 facility_outer_gate (632x1147): top steel wall corners + Pecciotta + lying/faint soldier patches
        _copy_patch(out, (0, 0, 175, 102), (0, 106), feather=4)
        _copy_patch(out, (515, 0, w, 102), (455, 106), feather=4)
        _copy_patch(out, (182, 265, 292, 315), (295, 265), feather=4)
        _copy_patch(out, (415, 298, 515, 355), (175, 310), feather=4)
        _copy_patch(out, (465, 495, 582, 558), (140, 495), feather=5)
        _copy_patch(out, (282, 520, 348, 608), (160, 520), feather=5)
        _copy_patch(out, (112, 720, 232, 765), (112, 640), feather=5)
        _copy_patch(out, (375, 745, 442, 848), (240, 745), feather=5)
        _copy_patch(out, (125, 875, 190, 912), (240, 875), feather=5)
    elif submap_id == 19:
        # sm19 dusk_ridge_battlefield (632x707 -> 1114): Shinju + Ryuka + Pecciotta + bottom extension
        _copy_patch(out, (272, 248, 358, 368), (95, 248), feather=5)
        _copy_patch(out, (218, 368, 288, 478), (95, 368), feather=5)
        _copy_patch(out, (342, 382, 412, 478), (450, 382), feather=5)
        out = _tile_fill_bottom(out, min(h - 10, 695), (180, 510, 460, 620), target_h=W_FR_H)
    elif submap_id == 20:
        # sm20 white_pillar_corridor (632x1234): top corners + purple mech + Ryuka
        _copy_patch(out, (0, 0, 175, 102), (0, 106), feather=4)
        _copy_patch(out, (515, 0, w, 102), (455, 106), feather=4)
        _copy_patch(out, (222, 252, 408, 428), (222, 498), feather=6)
        _copy_patch(out, (298, 908, 378, 1032), (298, 1038), feather=5)
    elif submap_id == 21:
        # sm21 sandy_territory_ending (1217x1843): Ryuka + Nalu/Kual + bottom-right ghosts
        _copy_patch(out, (262, 608, 348, 738), (400, 608), feather=6)
        _copy_patch(out, (832, 568, 1028, 704), (620, 568), feather=6)
        _copy_patch(out, (822, 1632, 990, 1768), (640, 1632), feather=6)

    return out


# ---------------------------------------------------------------------------
# Evaluation (bg_ncc + bg_ssim against reference video frames)
# ---------------------------------------------------------------------------

def _masked_ssim(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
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

    y0_t = 66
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
    thr = float(np.percentile(diff, 75.0))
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


def _check_mst_overrides() -> dict[str, Any]:
    """Verify F_MISSION_MST & F_RESOURCE_MAP_MST for Area 791 (_SCENE_MAP_OVERRIDES=0)."""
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
                if str(r.get("uv60hgDW")) == str(AREA_ID) and str(r.get("q4f9IdMs") or "").strip():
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
                if rid in (str(CUSTOM_MAP_ID), "108514") or rid.startswith("39791"):
                    res_rows.append(r)
    jp_compat_p = ROOT / "build" / "engine_overlay" / "jp_compat.py"
    override_hits: list[str] = []
    if jp_compat_p.is_file():
        txt = jp_compat_p.read_text(encoding="utf-8")
        for m in re.finditer(r"['\"](39791\d+(?:\.cpk)?)['\"]", txt):
            override_hits.append(m.group(1))
    all_297911 = len(missions) == 22 and all(m["map_id"] == str(CUSTOM_MAP_ID) for m in missions)
    return {
        "mst_dir": str(mst_dir),
        "story_missions_found": len(missions),
        "all_declare_297911": all_297911,
        "f_resource_map_mst_existing_rows": res_rows,
        "jp_compat_scene_map_overrides_for_791": override_hits,
        "scene_map_overrides_needed": 0 if all_297911 else len(missions),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build Area 791 custom reconstructed map 29791100.cpk")
    ap.add_argument("--dump-raw", type=Path, default=None, help="Dump raw world PNGs and exit for inspection")
    args = ap.parse_args(argv)

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    scenes = list(idx.get("scenes") or [])
    vmeta = next(iter((idx.get("videos") or {}).values()))
    video_path = ROOT / vmeta["file"]

    print("[1/5] Parallel ffmpeg decoding Area 791 segments & 1:1 world pan tracking...", flush=True)
    seg_tracks = decode_and_track_segments(video_path, scenes)

    def stitch_group(seg_keys: list[str]) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
        anchor_key = seg_keys[0]
        base_pl = build_world_placed(seg_tracks[anchor_key])
        base_bgr, _, (bx, by) = stitch_frames_median(base_pl)
        all_pl = list(base_pl)
        align_info: dict[str, Any] = {}
        for sk in seg_keys[1:]:
            pl = build_world_placed(seg_tracks[sk])
            cb, _, (cx, cy) = stitch_frames_median(pl)
            mv, ox, oy = match_canvas_offset(base_bgr, cb)
            if mv < 0.45:
                merged_bgr, _, (mx, my) = stitch_frames_median(all_pl)
                mv, ox_m, oy_m = match_canvas_offset(merged_bgr, cb)
                ox = ox_m + mx - bx
                oy = oy_m + my - by
            dx = (bx + ox) - cx
            dy = (by + oy) - cy
            for fr, vm, px, py in pl:
                all_pl.append((fr, vm, px + dx, py + dy))
            align_info[sk] = {"ncc": round(mv, 4), "offset_world": [dx, dy]}
            print(f"    align {sk} -> {anchor_key}: ncc={mv:.4f} offset=({dx}, {dy})", flush=True)
        out_bgr, out_cov, _ = stitch_frames_median(all_pl)
        out_bgr, out_cov = crop_to_cov(out_bgr, out_cov)
        return out_bgr, out_cov, align_info

    SUBMAP_SPECS = [
        (0, "night_cliff_ledge_a", ["397910101"], ["10101_g0"], "Night rocky cliff ledge intro (397910101 seg0 + red flash seg1)"),
        (1, "night_cliff_waterfall", ["397910101"], ["10101_g2"], "Night rocky cliff waterfall overlook (397910101 seg2)"),
        (2, "night_cave_wall", ["397910102"], ["10102_g0"], "Dark rocky cavern ambush (397910102 seg0)"),
        (3, "night_cliff_abyss_edge", ["397910102"], ["10102_g1"], "Night rocky cliff abyss overhang (397910102 seg1)"),
        (4, "aldore_lab_pod_room", ["397910201", "397910501"], ["10201_g0", "10501_g0"], "Aldore laboratory 5-pod room (397910201 + 397910501)"),
        (5, "aldore_lab_pod_corridor", ["397910202", "397910801"], ["10202_g0", "10801_g1"], "Aldore laboratory pod corridor (397910202 + 397910801 seg1)"),
        (6, "aldore_lab_console_room", ["397910203", "397910601"], ["10203_g0", "10601_g0"], "Aldore laboratory console & pod room (397910203 + 397910601)"),
        (7, "manor_red_foyer_stairs", ["397910301"], ["10301_g0"], "Two-story manor red hallway & checkered foyer (397910301)"),
        (8, "canyon_rocky_trail", ["397910302"], ["10302_g0", "10302_g1"], "Canyon rocky trail vertical pan (397910302)"),
        (9, "canyon_cliff_pass", ["397910303"], ["10303_g0"], "Canyon rocky pass (397910303)"),
        (10, "hideout_campfire_cavern", ["397910401", "397910403"], ["10403_g1", "10403_g0", "10401_g0"], "Campfire hideout cavern (397910401 + 397910403)"),
        (11, "sandy_plateau_edge", ["397910402"], ["10402_g0"], "Sandy canyon floor & bushy plateau (397910402)"),
        (12, "abyss_cliff_ledge", ["397910502"], ["10502_g0", "10502_g2"], "Rocky cliff ledge overlooking abyss (397910502 seg0+seg2)"),
        (13, "aldore_prison_corridor", ["397910502"], ["10502_g1"], "Dark metallic Aldore prison cell corridor (397910502 seg1)"),
        (14, "canyon_rocky_summit", ["397910503"], ["10503_g0"], "Wide rocky canyon summit (397910503)"),
        (15, "dusk_ruins_plateau", ["397910602"], ["10602_g0"], "Dusk gray-tinted rocky plateau (397910602)"),
        (16, "barren_mountain_ridge", ["397910603"], ["10603_g0"], "Barren mountain ridge with red rock (397910603)"),
        (17, "aldore_command_center", ["397910701", "397910801"], ["10701_g0", "10801_g0"], "Aldore green-monitor command center (397910701 seg0 + 397910801 seg0)"),
        (18, "facility_outer_gate", ["397910701", "397910702"], ["10702_g0", "10702_g2", "10701_g1"], "Aldore facility outer gate & sandy ground (397910701 seg1 + 397910702 seg0,2)"),
        (19, "dusk_ridge_battlefield", ["397910702"], ["10702_g1"], "Dusk ridge battlefield (397910702 seg1)"),
        (20, "white_pillar_corridor", ["397910802"], ["10802_g1", "10802_g0"], "White pillar security corridor (397910802)"),
        (21, "sandy_territory_ending", ["397910803"], ["10803_g0", "10803_g1"], "Sandy territory clearing ending (397910803)"),
    ]

    print(f"[2/5] Compositing {len(SUBMAP_SPECS)} submap canvases in 1:1 world space...", flush=True)
    sm_raw = []
    for mid, slug, sids, seg_keys, note in SUBMAP_SPECS:
        bgr, cov, ainfo = stitch_group(seg_keys)
        sm_raw.append((mid, slug, sids, seg_keys, bgr, cov, ainfo, note))
        print(f"  sm{mid:02d} ({slug:25s}): size={bgr.shape[1]}x{bgr.shape[0]}w", flush=True)

    if args.dump_raw:
        args.dump_raw.mkdir(parents=True, exist_ok=True)
        for mid, slug, _, _, raw_w, cov_w, _, _ in sm_raw:
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_raw.png"), raw_w)
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_cov.png"), (cov_w.astype(np.uint8) * 255))
        print(f"Dumped {len(sm_raw)} raw submaps to {args.dump_raw} in {time.time()-t0:.1f}s")
        return 0

    print(f"[3/5] Cleaning actors/HUD edges & packing 58x58 tiles with prefix '{TEXTURE_PREFIX}_'...", flush=True)
    packer = mbc.TileAtlasPacker(prefix=TEXTURE_PREFIX, start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for mid, slug, sids, seg_keys, raw_w, cov_w, align_info, note in sm_raw:
        clean_w = clean_submap_world(mid, raw_w, cov_w)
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
        print(f"  sm{mid:02d} ({slug:25s}): content={ww}x{wh} tiles={tw:2d}x{th:2d} ({tw*TILE_PX}x{th*TILE_PX}w)", flush=True)

    chips, chip_pngs = packer.export_sheets()
    total_tiles = sum(packer._sheet_counts)
    total_entries = 3 + len(chip_pngs)
    print(f"  Packed {total_tiles} unique tiles into {len(chips)} sheets (prefix='{TEXTURE_PREFIX}_', entries={total_entries})", flush=True)

    print(f"[4/5] Compiling map.bin, packing {CUSTOM_MAP_CPK} & verifying CriWare integrity...", flush=True)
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
    assert mbc.compile_map_bin(reparsed) == map_bin, "Compiled map.bin failed roundtrip!"

    map_text_lines = "".join(
        f"{120002 + 2 * m['submap_id']},두 사람의 영역 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    assert "\r\n" in map_text_lines and "\n" not in map_text_lines.replace("\r\n", "")
    assert not _JP_RE.search(map_text_lines), "Japanese character in map_text!"
    for _, fn in chips:
        assert fn.startswith(f"{TEXTURE_PREFIX}_"), f"Invalid chip prefix: {fn}"
        assert not _JP_RE.search(fn), f"Japanese char in chip filename: {fn}"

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

    # Verify CriWare CPK unpack, Sorted=1, TOC/ITOC bijection, and valid RGBA PNG sheets
    raw_cpk = OUT_CPK.read_bytes()
    hdr, _, _ = ebc._cpk_inplace._table(raw_cpk, 0)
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
    assert mbc.compile_map_bin(parsed_unpacked) == map_bin, "Unpacked map.bin failed roundtrip!"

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

    print(f"[5/5] Verifying all {len(submaps_meta)} custom submaps & rendering proof sheet...", flush=True)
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
                "scene_id": f"3979{sk[:5]}",
                "full_ncc": ev["full_ncc"],
                "bg_ncc": ev["bg_ncc"],
                "bg_ssim": ev["bg_ssim"],
                "cam_world": ev["cam_world"],
                "pan_world": tr["pan_world"],
            }
            all_bg_nccs.append(ev["bg_ncc"])
            all_bg_ssims.append(ev["bg_ssim"])

            sid = f"3979{sk[:5]}"
            sc_entry = scene_assignments.setdefault(sid, {
                "scene_id": sid,
                "map_type": "custom",
                "map_id": CUSTOM_MAP_ID,
                "cpk": CUSTOM_MAP_CPK,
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
            f"  sm{mid:02d} ({slug:25s}): bg_ncc={m_meta['verify']['min_bg_ncc']:.4f}..{m_meta['verify']['avg_bg_ncc']:.4f} "
            f"bg_ssim={m_meta['verify']['min_bg_ssim']:.4f}",
            flush=True,
        )

        # Side-by-side row: Original Ref | Reconstructed Tile Render Crop | Full Stitched Submap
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
        cv2.putText(row, f"sm{mid:02d} {slug[:13]} ({prim_sk[-5:]})", (4, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            row,
            f"NCC={seg_scores[prim_sk]['bg_ncc']:.4f} SSIM={seg_scores[prim_sk]['bg_ssim']:.4f}",
            (tw_p + 4, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.34,
            (80, 255, 80) if m_meta["verify"]["min_bg_ncc"] >= 0.985 else (0, 165, 255),
            1,
            cv2.LINE_AA,
        )
        sids_lbl = ",".join(s[-3:] for s in m_meta["scenes"])
        cv2.putText(
            row,
            f"sc=[{sids_lbl}] {m_meta['world_w']}x{m_meta['world_h']}w pan=[{pw_r[0]}..{pw_r[1]},{pw_r[2]}..{pw_r[3]}]",
            (2 * tw_p + 6, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.34,
            (235, 235, 235),
            1,
            cv2.LINE_AA,
        )
        cv2.rectangle(row, (0, 0), (row.shape[1] - 1, row.shape[0] - 1), (55, 55, 55), 1)
        proof_rows.append(row)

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

    # Note 10101_g1 red-flash segment shares sm00 on scene 397910101
    if "397910101" in scene_assignments:
        scene_assignments["397910101"]["segments"].append({
            "segment": "10101_g1",
            "submap_id": 0,
            "slug": "night_cliff_ledge_a",
            "bg_ncc": None,
            "bg_ssim": None,
            "full_ncc": None,
            "note": "0.97s solid red slash/flash transition over sm00",
        })

    events_summary = json.loads(EVENTS_SUMMARY_JSON.read_text(encoding="utf-8")) if EVENTS_SUMMARY_JSON.is_file() else {}
    ev_by_sid = {str(s["scene_id"]): s for s in (events_summary.get("scenes") or [])}
    scenes_report: list[dict[str, Any]] = []
    for sc in scenes:
        sid = str(sc["scene_id"])
        sa = scene_assignments.get(sid)
        ev_s = ev_by_sid.get(sid) or {}
        ev_detail_p = EVENTS_DIR / f"{sid}.json"
        ev_detail = json.loads(ev_detail_p.read_text(encoding="utf-8")) if ev_detail_p.is_file() else {}
        bgm_info = ev_detail.get("bgm") or {}
        submap_ids = []
        for seg_row in (sa or {}).get("segments", []):
            if seg_row["submap_id"] not in submap_ids:
                submap_ids.append(seg_row["submap_id"])
        scenes_report.append({
            "scene_id": sid,
            "stage": sc["stage"],
            "mission_id": sc["mission_id"],
            "title": {
                "jp": sc.get("title_jp"),
                "en": sc.get("title_en"),
                "ko": sc.get("title_ko"),
            },
            "declared_map_ids": sc.get("declared_map_ids") or [],
            "map_id": CUSTOM_MAP_ID,
            "map_cpk": CUSTOM_MAP_CPK,
            "submap_ids": submap_ids,
            "map_assignment": sa,
            "declared_bgm_ids": ev_s.get("declared_bgm_ids", [int(x) for x in (sc.get("declared_bgm_ids") or [])]),
            "primary_bgm_id": ev_s.get("primary_bgm_id"),
            "bgm_ids_matched": ev_s.get("bgm_ids_matched", []),
            "bgm_resolution_note": bgm_info.get("resolution_note"),
            "events_30fps_counts": ev_s.get("counts"),
            "strict_window_check": ev_s.get("strict_window_check"),
        })

    mst_check = _check_mst_overrides()
    med_ncc = round(float(np.median(all_bg_nccs)), 4)
    med_ssim = round(float(np.median(all_bg_ssims)), 4)
    min_ncc = round(min(all_bg_nccs), 4)
    min_ssim = round(min(all_bg_ssims), 4)

    summary_doc = {
        "schema_version": "1.0",
        "area_id": AREA_ID,
        "area_name_jp": idx["area_title"]["jp"],
        "area_name_ko": idx["area_title"]["ko"],
        "area_name_en": idx["area_title"]["en"],
        "builder_script": "build/make_791_custom_map.py",
        "events_script": "build/extract_791_events_30fps.py",
        "custom_cpk": {
            "map_id": CUSTOM_MAP_ID,
            "cpk_name": CUSTOM_MAP_CPK,
            "path": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
            "proof_sheet": str(OUT_PROOF.relative_to(ROOT)).replace("\\", "/"),
            "size_bytes": OUT_CPK.stat().st_size,
            "chip_prefix": f"{TEXTURE_PREFIX}_",
            "unique_tile_count": total_tiles,
            "mapchip_sheet_count": len(chips),
            "chip_sheets": chip_png_stats,
            "template_cpk": tpl_path.name,
            "cpk_toc_sorted": bool(sorted_ok),
            "cpk_itoc_bijection": bool(bijection_ok),
            "map_bin_roundtrip_exact": True,
            "all_png_rgba_valid": True,
            "jp_chars_in_map_text": 0,
            "submap_count": len(submaps_meta),
            "median_bg_ncc": med_ncc,
            "median_bg_ssim": med_ssim,
            "min_bg_ncc": min_ncc,
            "min_bg_ssim": min_ssim,
        },
        "mst_and_override_check": mst_check,
        "scene_map_overrides_required": {},
        "events_30fps_summary": {
            "events_dir": "build/out/story_reconstruct/791/events_30fps/",
            "consolidated_json": "build/out/story_reconstruct/791/events_30fps.json",
            "scene_count": events_summary.get("scene_count", len(scenes_report)),
            "oow_violations": events_summary.get("oow_violations", 0),
            "filter_stats_by_category": events_summary.get("filter_stats_by_category"),
        },
        "events_30fps_oow_violations": events_summary.get("oow_violations", 0),
        "anomalies": [
            {
                "id": "397910101_g1_solid_red_flash",
                "detail": "Segment 10101_g1 (frames 205..234, 0.97s) is a pure solid-red slash/flash overlay (BGR~[1,0,254]) between 10101_g0 (sm00) and 10101_g2 (sm01). Excluded from background stitching and flagged as white/red flash in events_30fps.",
            },
            {
                "id": "397910101_10102_803_bgm_mismatch_vs_mst",
                "detail": "F_MISSION_MST declares 400322 for 397910101 (spectrum low-conf 400309 corr=0.593), 400306 for 397910102 (low-conf 400320/302/105), and 400105 for 397910803 (spectrum strongly matches 400305 la305_dungeon_grass1.acb at corr=0.892). Part 1/2 builders should cross-check declared vs spectrum BGM cues.",
            },
            {
                "id": "10502_g2_flashback_haze",
                "detail": "Segment 10502_g2 overlays flashback haze over the same cliff ledge as 10502_g0 (align NCC=0.9507); 10502_g0 provides clean median base texture for sm12.",
            },
            {
                "id": "nd0_bottom_extensions",
                "detail": "Submaps sm00, sm01, sm03, sm06, sm14, sm17, sm19 have 0 non-dialogue frames in the EN capture (dialogue box occluded y>=723w throughout). Bottom rows are seamlessly extended to 1114w to prevent black strips before/after dialogue.",
            },
        ],
        "submaps": submaps_meta,
        "scenes": scenes_report,
        "elapsed_sec": round(time.time() - t0, 2),
    }
    _atomic_write_json(OUT_SUMMARY, summary_doc)
    print(
        f"Done in {time.time() - t0:.1f}s | median bg_ncc={med_ncc:.4f} (min={min_ncc:.4f}) "
        f"| median bg_ssim={med_ssim:.4f} (min={min_ssim:.4f})",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
