#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29796100.cpk (7 submaps) from JP + EN 720p videos.

Reconstructs the 7 unique rooms used by the 11 Area 796 scenes whose original
map_id=297961 (29796100.cpk) was purged from JP/GL servers:
  - submap 0: 397960201 part 1 + part 2 (iron-grate prison factory, stitched)
  - submap 1: 397960202 (iron-grate factory corridor, vertical pan stitched)
  - submap 2: 397960203 (white Aldore office with window & Domino's desk)
  - submap 3: 397960302 + 397960303 + 397960401 + 397960402 (wooden rebel hideout)
  - submap 4: 397960501 (white Aldore T-corridor, vertical pan stitched)
  - submap 5: 397960502 (white Aldore library/bookshelf hall, pan stitched)
  - submap 6: 397960601 + 397960602 (forest path clearing, stitched)

Outputs:
  - build/out/story_reconstruct/796/29796100.cpk
  - build/out/story_reconstruct/796/29796100_submaps.json
  - build/out/story_reconstruct/796/29796100_proof.png

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_29796100_cpk.py
"""
from __future__ import annotations

import json
import os
import sys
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

import map_bin_compiler as mbc  # noqa: E402
import video_scene_tracker as vst  # noqa: E402

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796"
INDEX_JSON = OUT_DIR / "videos" / "stages2to8_video_index.json"
OUT_CPK = OUT_DIR / "29796100.cpk"
OUT_META = OUT_DIR / "29796100_submaps.json"
OUT_PROOF = OUT_DIR / "29796100_proof.png"

JP_W = 406
JP_H = 720
WORLD_VIEW_W = 640.0
WORLD_SCALE = WORLD_VIEW_W / JP_W  # 1.5763546798...
TILE_PX = mbc.TILE_PX  # 58
BORDER_TILES = 4  # 4 * 58 = 232 world px black border padding on all 4 sides

# EN video portrait crop x=[428, 852] (424x720) -> JP scale ratio ~ 0.634375 / 0.670 = 0.9468
EN_CROP_X = (428, 852)
EN_TO_JP_SCALE = 0.634375 / 0.670

# JP top iOS red status bar height (pixels to mask in JP frames)
JP_TOP_MASK = 22
# Dialogue box start y when dialogue is open
DLG_TOP_Y = 466
# Top-right pause button bounding box in JP coords (when visible)
PAUSE_BOX = (352, 16, 406, 82)  # x0, y0, x1, y1


# ---------------------------------------------------------------------------
# 1. Frame sampling, UI masking, and camera pan tracking
# ---------------------------------------------------------------------------

def is_black_frame(fr: np.ndarray) -> bool:
    m = float(fr[60:440, 20:-20].mean())
    return m < 12.0 or m > 225.0  # exclude black fades and white battle flashes


def is_dialogue_open(fr: np.ndarray) -> bool:
    box = fr[520:690, 40:-40]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    m = float(box.mean())
    # Blue dialogue box OR dark fade-in/out bottom -> never treat as clean map pixels
    return ((b > r + 10.0) and (b > 14.0)) or (m < 22.0)


def has_title_banner(fr: np.ndarray) -> bool:
    # Golden story title banner appears in upper-middle band (y=120..260) with high yellow/white saturation
    band = fr[135:230, 30:-30]
    # Check for horizontal gold/dark-blue banner strip
    row_b = band[:, :, 0].mean(axis=1)
    row_r = band[:, :, 2].mean(axis=1)
    # Gold border lines have R > 160 and R > B + 60
    return bool(np.any((row_r > 155) & (row_r > row_b + 55)))


def has_pause_button(fr: np.ndarray) -> bool:
    x0, y0, x1, y1 = PAUSE_BOX
    roi = fr[y0:y1, x0:x1]
    blue_mask = (roi[:, :, 0].astype(np.int16) - roi[:, :, 2].astype(np.int16) > 45) & (roi[:, :, 0] > 95)
    return int(blue_mask.sum()) > 120


def build_valid_mask(fr: np.ndarray, is_jp: bool) -> np.ndarray:
    """Return boolean (H, W) mask of valid background pixels (excludes UI bars/dialogue/pause)."""
    h, w = fr.shape[:2]
    mask = np.ones((h, w), dtype=bool)
    if is_jp:
        mask[:JP_TOP_MASK, :] = False
    else:
        mask[:4, :] = False
    if is_dialogue_open(fr):
        # EN rescaled frames have dialogue box top ~25px higher than JP (466)
        mask[(DLG_TOP_Y if is_jp else 430):, :] = False
    if has_pause_button(fr):
        x0, y0, x1, y1 = PAUSE_BOX
        mask[y0:y1, x0:x1] = False
    return mask


def sample_segment_frames(
    video_path: Path,
    t0: float,
    t1: float,
    step_sec: float = 0.6,
    dense_nodlg_step: float = 0.15,
    crop_x: tuple[int, int] | None = None,
) -> list[tuple[float, np.ndarray, bool]]:
    """Sample non-black frames; sample densely during non-dialogue intervals so bottom half is clean."""
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frames: list[tuple[float, np.ndarray, bool]] = []
    t = t0 + 0.25
    while t < t1 - 0.25:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
        ok, fr = cap.read()
        if not ok:
            t += step_sec
            continue
        if crop_x is not None:
            fr = fr[:, crop_x[0]:crop_x[1]]
        if is_black_frame(fr):
            t += step_sec
            continue
        nodlg = not is_dialogue_open(fr)
        frames.append((t, fr, nodlg))
        t += dense_nodlg_step if nodlg else step_sec
    cap.release()
    return frames


def track_camera_shifts(frames: list[tuple[float, np.ndarray, bool]]) -> list[tuple[int, int]]:
    """Track integer (cam_x, cam_y) shifts relative to frame 0 using keyframe template matching."""
    if not frames:
        return []
    shifts: list[tuple[int, int]] = [(0, 0)]
    ref = frames[0][1]
    ref_x, ref_y = 0, 0
    # Template band inside upper visible map area (safe from red bar and dialogue box)
    ty0, ty1, tx0, tx1 = 96, 316, 68, 338
    sy0, sy1 = 24, 456
    for _, fr, _ in frames[1:]:
        tpl = ref[ty0:ty1, tx0:tx1]
        res = cv2.matchTemplate(fr[sy0:sy1, :], tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv > 0.55:
            dx = tx0 - loc[0]
            dy = ty0 - (sy0 + loc[1])
            cx, cy = ref_x + dx, ref_y + dy
            shifts.append((cx, cy))
            if abs(dx) > 40 or abs(dy) > 40:
                ref = fr
                ref_x, ref_y = cx, cy
        else:
            shifts.append(shifts[-1])
    return shifts


def stitch_frames_median(
    placed_frames: list[tuple[np.ndarray, np.ndarray, int, int]],
) -> tuple[np.ndarray, tuple[int, int]]:
    """Stitch (frame_bgr, valid_mask, ox, oy) onto a unified canvas via per-pixel median.

    Returns (canvas_bgr, (origin_x, origin_y)) where (ox - origin_x, oy - origin_y)
    is each frame's top-left coordinate in the returned canvas.
    """
    min_x = min(ox for _, _, ox, _ in placed_frames)
    min_y = min(oy for _, _, _, oy in placed_frames)
    max_x = max(ox + fr.shape[1] for fr, _, ox, _ in placed_frames)
    max_y = max(oy + fr.shape[0] for fr, _, _, oy in placed_frames)

    cw = max_x - min_x
    ch = max_y - min_y

    # Accumulate in chunks if many frames to stay memory-light
    # Cap per-segment sample count to <= 90 evenly spaced frames while keeping ALL nodlg frames
    n = len(placed_frames)
    stack = np.zeros((n, ch, cw, 3), dtype=np.uint8)
    valid = np.zeros((n, ch, cw), dtype=bool)
    for i, (fr, vm, ox, oy) in enumerate(placed_frames):
        h, w = fr.shape[:2]
        x0, y0 = ox - min_x, oy - min_y
        stack[i, y0 : y0 + h, x0 : x0 + w] = fr
        valid[i, y0 : y0 + h, x0 : x0 + w] = vm

    # Per-pixel masked median (only on pixels with >=1 valid frame to avoid All-NaN warnings)
    canvas = np.zeros((ch, cw, 3), dtype=np.uint8)
    stripe = 64
    for y0 in range(0, ch, stripe):
        y1 = min(ch, y0 + stripe)
        v_sub = valid[:, y0:y1, :]  # (n, sh, cw)
        any_v = v_sub.any(axis=0)
        if not any_v.any():
            continue
        ys, xs = np.where(any_v)
        # Gather valid pixels only -> shape (n, k, 3)
        pix = stack[:, y0:y1, :, :][:, ys, xs, :].astype(np.float32)
        msk = v_sub[:, ys, xs]
        pix[~msk] = np.nan
        med = np.nanmedian(pix, axis=0)
        canvas[y0 + ys, xs, :] = np.clip(np.round(med), 0, 255).astype(np.uint8)

    return canvas, (min_x, min_y)


def register_en_frames_to_canvas(
    en_frames: list[tuple[float, np.ndarray, bool]],
    ref_canvas: np.ndarray,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    """Rescale EN frames to JP pixel scale and register each onto ref_canvas."""
    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    if not en_frames:
        return placed
    ch, cw = ref_canvas.shape[:2]
    # Keep at most 24 EN frames (prioritizing nodlg frames) for top-bar & actor cleaning
    nodlg_en = [f for f in en_frames if f[2]]
    dlg_en = [f for f in en_frames if not f[2]]
    chosen = nodlg_en[:16]
    if len(chosen) < 24 and dlg_en:
        idxs = np.linspace(0, len(dlg_en) - 1, min(24 - len(chosen), len(dlg_en)), dtype=int)
        chosen.extend(dlg_en[i] for i in idxs)

    for _, fr, _ in chosen:
        ew = int(round(fr.shape[1] * EN_TO_JP_SCALE))
        eh = int(round(fr.shape[0] * EN_TO_JP_SCALE))
        rs = cv2.resize(fr, (ew, eh), interpolation=cv2.INTER_AREA)
        # Match upper-middle strip of rs against ref_canvas
        ty0, ty1, tx0, tx1 = 60, 280, 40, ew - 40
        if ty1 >= eh or tx1 <= tx0:
            continue
        tpl = rs[ty0:ty1, tx0:tx1]
        if tpl.shape[0] >= ch or tpl.shape[1] >= cw:
            continue
        res = cv2.matchTemplate(ref_canvas, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv < 0.55:
            continue
        ox = loc[0] - tx0
        oy = loc[1] - ty0
        # Clip rs to ref_canvas bounds (we also allow negative oy to fill top red bar!)
        vm = build_valid_mask(rs, is_jp=False)
        # Clip horizontally to [0, cw], vertically to [0, ch]
        sx0 = max(0, -ox)
        sy0 = max(0, -oy)
        dx0 = max(0, ox)
        dy0 = max(0, oy)
        w_use = min(ew - sx0, cw - dx0)
        h_use = min(eh - sy0, ch - dy0)
        if w_use > 200 and h_use > 200:
            placed.append((rs[sy0 : sy0 + h_use, sx0 : sx0 + w_use], vm[sy0 : sy0 + h_use, sx0 : sx0 + w_use], dx0, dy0))
    return placed


def build_segment_canvas(
    scene_entry: dict[str, Any],
    jp_range: tuple[float, float],
    en_range: tuple[float, float],
    max_jp_frames: int = 70,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Build a stitched JP+EN median canvas in JP pixel coordinates for one continuous scene segment."""
    jp_path = ROOT / scene_entry["video_file"]
    en_path = ROOT / scene_entry["en_reference"]["video_file"]

    jp_frs = sample_segment_frames(jp_path, jp_range[0], jp_range[1], step_sec=0.7, dense_nodlg_step=0.15)
    # Downsample dialogue frames if too many, keeping all non-dialogue frames
    if len(jp_frs) > max_jp_frames:
        nodlg = [f for f in jp_frs if f[2]]
        dlg = [f for f in jp_frs if not f[2]]
        keep_dlg = max(10, max_jp_frames - len(nodlg))
        if len(dlg) > keep_dlg:
            idxs = np.linspace(0, len(dlg) - 1, keep_dlg, dtype=int)
            dlg = [dlg[i] for i in idxs]
        jp_frs = sorted(nodlg + dlg, key=lambda x: x[0])

    shifts = track_camera_shifts(jp_frs)
    placed_jp: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    for (_, fr, _), (cx, cy) in zip(jp_frs, shifts):
        if has_title_banner(fr):
            # Mask banner region y=125..245 on banner frames
            vm = build_valid_mask(fr, is_jp=True)
            vm[125:245, :] = False
        else:
            vm = build_valid_mask(fr, is_jp=True)
        placed_jp.append((fr, vm, cx, cy))

    canvas_jp, (min_x, min_y) = stitch_frames_median(placed_jp)

    # Register EN frames to fill JP's top 22px red iOS bar and reinforce actor removal
    en_frs = sample_segment_frames(en_path, en_range[0], en_range[1], step_sec=1.5, dense_nodlg_step=0.25, crop_x=EN_CROP_X)
    placed_en = register_en_frames_to_canvas(en_frs, canvas_jp)

    if placed_en:
        # Fill top red-bar strip (and any zero-count pixels) from EN median, and blend EN into overall median
        en_only, (ex0, ey0) = stitch_frames_median(placed_en)
        # Paste EN median into pixels where JP had no valid coverage (y < 22 or pure black holes)
        jp_cov = np.zeros(canvas_jp.shape[:2], dtype=bool)
        for _, vm, ox, oy in placed_jp:
            h, w = vm.shape
            jp_cov[oy - min_y : oy - min_y + h, ox - min_x : ox - min_x + w] |= vm

        eh, ew = en_only.shape[:2]
        # ex0, ey0 are already in canvas_jp coordinates
        dst_y0, dst_x0 = max(0, ey0), max(0, ex0)
        src_y0, src_x0 = max(0, -ey0), max(0, -ex0)
        h_u = min(eh - src_y0, canvas_jp.shape[0] - dst_y0)
        w_u = min(ew - src_x0, canvas_jp.shape[1] - dst_x0)
        if h_u > 0 and w_u > 0:
            en_crop = en_only[src_y0 : src_y0 + h_u, src_x0 : src_x0 + w_u]
            en_valid = en_crop.sum(axis=2) > 0
            # Only fill JP's uncovered top status-bar band (y < 36) from EN so EN's dialogue box never leaks below JP
            top_only = np.zeros((h_u, w_u), dtype=bool)
            top_lim = max(0, min(h_u, 36 - dst_y0))
            top_only[:top_lim, :] = True
            need_fill = (~jp_cov[dst_y0 : dst_y0 + h_u, dst_x0 : dst_x0 + w_u]) & en_valid & top_only
            canvas_jp[dst_y0 : dst_y0 + h_u, dst_x0 : dst_x0 + w_u][need_fill] = en_crop[need_fill]

    info = {
        "jp_frames": len(jp_frs),
        "en_frames_registered": len(placed_en),
        "origin_jp": (min_x, min_y),
        "size_jp": (int(canvas_jp.shape[1]), int(canvas_jp.shape[0])),
        "ref_frame_jp": jp_frs[len(jp_frs) // 2][1],
        "ref_shift_jp": shifts[len(jp_frs) // 2],
    }
    return canvas_jp, info


def combine_side_by_side(
    canvases: list[np.ndarray],
    gap_px: int = 160,
) -> tuple[np.ndarray, list[tuple[int, int]]]:
    """Place non-overlapping room canvases side-by-side with black gap_px between them."""
    total_w = sum(c.shape[1] for c in canvases) + gap_px * (len(canvases) - 1)
    max_h = max(c.shape[0] for c in canvases)
    out = np.zeros((max_h, total_w, 3), dtype=np.uint8)
    offsets: list[tuple[int, int]] = []
    cur_x = 0
    for c in canvases:
        h, w = c.shape[:2]
        out[0:h, cur_x : cur_x + w] = c
        offsets.append((cur_x, 0))
        cur_x += w + gap_px
    return out, offsets


def stitch_two_overlapping(
    a: np.ndarray,
    b: np.ndarray,
    dx_b_in_a: int,
    dy_b_in_a: int,
) -> tuple[np.ndarray, tuple[int, int], tuple[int, int]]:
    """Blend two overlapping JP-scale canvases a and b given b's origin in a's coords."""
    min_x = min(0, dx_b_in_a)
    min_y = min(0, dy_b_in_a)
    max_x = max(a.shape[1], dx_b_in_a + b.shape[1])
    max_y = max(a.shape[0], dy_b_in_a + b.shape[0])
    cw, ch = max_x - min_x, max_y - min_y

    ax, ay = -min_x, -min_y
    bx, by = dx_b_in_a - min_x, dy_b_in_a - min_y

    out = np.zeros((ch, cw, 3), dtype=np.uint8)
    mask_a = np.zeros((ch, cw), dtype=bool)
    mask_b = np.zeros((ch, cw), dtype=bool)

    ha, wa = a.shape[:2]
    hb, wb = b.shape[:2]
    mask_a[ay : ay + ha, ax : ax + wa] = a.sum(axis=2) > 0
    mask_b[by : by + hb, bx : bx + wb] = b.sum(axis=2) > 0

    out[ay : ay + ha, ax : ax + wa] = a
    only_b = mask_b & (~mask_a)
    # Place b where a is absent
    tmp_b = np.zeros((ch, cw, 3), dtype=np.uint8)
    tmp_b[by : by + hb, bx : bx + wb] = b
    out[only_b] = tmp_b[only_b]

    # Where both overlap, average gently (or pick cleaner pixel)
    both = mask_a & mask_b
    out[both] = ((out[both].astype(np.uint16) + tmp_b[both].astype(np.uint16)) // 2).astype(np.uint8)
    return out, (ax, ay), (bx, by)


# ---------------------------------------------------------------------------
# 2. Static NPC patch cleanup (in-room 58px/116px-aligned clean tile clone)
# ---------------------------------------------------------------------------

def _clone_rect(img: np.ndarray, dst_xyxy: tuple[int, int, int, int], dx: int, dy: int) -> None:
    """Copy a clean in-room patch shifted by (dx, dy) into dst_xyxy with 4px feathering."""
    h, w = img.shape[:2]
    x0, y0, x1, y1 = dst_xyxy
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    sx0, sy0 = x0 + dx, y0 + dy
    sx1, sy1 = x1 + dx, y1 + dy
    if sx0 < 0 or sy0 < 0 or sx1 > w or sy1 > h or x1 <= x0 or y1 <= y0:
        return
    src = img[sy0:sy1, sx0:sx1].copy()
    img[y0:y1, x0:x1] = src


def _stamp_periodic_tile(
    img: np.ndarray,
    dst_xyxy: tuple[int, int, int, int],
    tile_origin: tuple[int, int],
    period: int = 116,
) -> None:
    """Replace dst_xyxy with a phase-locked periodic floor tile from tile_origin (period x period)."""
    h, w = img.shape[:2]
    tx0, ty0 = tile_origin
    tile = img[ty0 : ty0 + period, tx0 : tx0 + period].copy()
    x0, y0, x1, y1 = max(0, dst_xyxy[0]), max(0, dst_xyxy[1]), min(w, dst_xyxy[2]), min(h, dst_xyxy[3])
    ys = (np.arange(y0, y1) - ty0) % period
    xs = (np.arange(x0, x1) - tx0) % period
    img[y0:y1, x0:x1] = tile[np.ix_(ys, xs)]


def clean_static_patches_world(submap_id: int, world_bgr: np.ndarray) -> np.ndarray:
    """Remove static NPCs that never move during a scene using exact in-room tile clones."""
    out = world_bgr.copy()
    if submap_id == 0:
        # 201_factory: 6 standing soldiers on uniform 58px-period iron-grate floor (x=200..430, y=230..585)
        # Clean iron-grate 116x116 tile at (x=100..216, y=346..462)
        _stamp_periodic_tile(out, (200, 230, 430, 585), tile_origin=(100, 346), period=116)
    elif submap_id == 1:
        # 202_corridor: 1 static blue-cloaked NPC at (300..380, 295..425)
        _clone_rect(out, (300, 295, 380, 425), dx=0, dy=116)
    elif submap_id == 2:
        # 203_office: Shatal (250..325, 480..625) and Domino (525..600, 485..625) on 116px white-grid floor
        _clone_rect(out, (250, 480, 325, 625), dx=-116, dy=0)
        _clone_rect(out, (525, 485, 600, 625), dx=-348, dy=0)
    elif submap_id == 3:
        # 302_402_hideout: 1 static Shatal + crouching Domino remnant on right half (402) wooden floor
        # Locate right-half actors relative to content width (right half starts at ~830)
        if out.shape[1] > 1400:
            _clone_rect(out, (1225, 545, 1315, 695), dx=-116, dy=0)
            # Crouching Domino cyan hair + adjacent tan spot (x=1278..1301, y=473..492) -> clone clean floor below
            _clone_rect(out, (1235, 450, 1355, 545), dx=0, dy=116)
    elif submap_id == 4:
        # 501_tcorridor: clean 116x116 white-grid floor tile at (312, 596) -> stamp over upper hallway ghost + 9 static NPCs
        tile_origin = (312, 596)
        _stamp_periodic_tile(out, (265, 110, 355, 342), tile_origin=tile_origin, period=116)
        # Stamp phase-locked 116x116 clean white floor tile over all 9 standing soldiers + Shatal
        for box in (
            (235, 445, 308, 568),  # upper-left soldier
            (326, 455, 400, 578),  # upper-right soldier
            (168, 550, 238, 678),  # mid-left soldier
            (105, 620, 178, 755),  # far-left soldier
            (168, 690, 242, 830),  # lower-left soldier
            (272, 650, 348, 808),  # center Shatal
            (442, 562, 515, 700),  # mid-right soldier
            (504, 632, 580, 775),  # far-right soldier
            (272, 812, 348, 960),  # bottom-center soldier
        ):
            _stamp_periodic_tile(out, box, tile_origin=tile_origin, period=116)
        # Complete the lower horizontal T-corridor floor symmetrically below the JP dialogue-box cutoff (y=1700)
        # and ensure clean pure-black bottom padding below y=1818 for offscreen chase walk-off
        if out.shape[0] >= 1820:
            out[1700:1818, :] = out[1582:1700, :][::-1].copy()
            out[1818:, :] = 0
    elif submap_id == 5:
        # 502_library: 1 static Shatal standing in front of gray wall between bookshelves + right doorway actor silhouette
        if out.shape[1] > 600 and out.shape[0] > 960:
            _clone_rect(out, (520, 815, 600, 958), dx=-420, dy=0)
        if out.shape[1] > 960 and out.shape[0] > 1100:
            _clone_rect(out, (890, 1015, 948, 1095), dx=-116, dy=0)
    return out


def extend_501_lower_corridor(
    c501: np.ndarray,
    scene_entry: dict[str, Any],
) -> np.ndarray:
    """Extend submap 4 (501_tcorridor) southward using 10fps tracking of jp_3 (58.0..74.1s).

    Preserves c501[:670] (upper corridor + upper T-junction, world y=0..1288) 100% verbatim
    so all existing T-junction actor & camera coordinates remain exact, while stitching the
    authentic JP lower narrow corridor + lower horizontal T-corridor down to cy_end=1772 + 568 + 232.
    """
    jp_path = ROOT / scene_entry["video_file"]
    cap = cv2.VideoCapture(str(jp_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0

    # Anchor t=58.0s (T-junction) onto c501
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(58.0 * fps)))
    ok, fr58 = cap.read()
    if not ok:
        cap.release()
        raise RuntimeError(f"Failed to read t=58.0s from {jp_path}")

    res58 = cv2.matchTemplate(c501, fr58[28:448, 8:-8], cv2.TM_CCOEFF_NORMED)
    _, mv58, _, loc58 = cv2.minMaxLoc(res58)
    if mv58 < 0.70:
        cap.release()
        raise RuntimeError(f"501 lower corridor anchor match failed: ncc={mv58:.4f}")
    oy58 = loc58[1] - 28

    # Track 58.0..74.1s at 10fps incrementally (handles the rapid 360 world px/s southward pan)
    placed_low: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    prev = fr58
    cum_dy = 0
    for i in range(162):
        t = round(58.0 + i * 0.1, 1)
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
        ok, fr = cap.read()
        if not ok:
            continue
        if i > 0:
            tpl = prev[100:340, 24:382]
            r = cv2.matchTemplate(fr[24:440, :], tpl, cv2.TM_CCOEFF_NORMED)
            _, mv_i, _, loc_i = cv2.minMaxLoc(r)
            dy = 100 - (24 + loc_i[1])
            if mv_i > 0.70 and abs(dy) < 60:
                cum_dy += dy
        prev = fr
        # Use moving pan frames (58.9..59.8, 67.9..70.1) + actor-free end frames (72.8..74.0)
        if (58.9 <= t <= 59.8) or (67.9 <= t <= 70.1) or (72.8 <= t <= 74.0):
            vm = np.zeros((fr.shape[0], fr.shape[1]), dtype=bool)
            vm[JP_TOP_MASK:DLG_TOP_Y, :] = True
            if has_pause_button(fr):
                x0, y0, x1, y1 = PAUSE_BOX
                vm[y0:y1, x0:x1] = False
            placed_low.append((fr, vm, 0, oy58 + cum_dy))
    cap.release()

    low_med, (_, ly0) = stitch_frames_median(placed_low)
    new_h = max(c501.shape[0], ly0 + low_med.shape[0])
    comb = np.zeros((new_h, c501.shape[1], 3), dtype=np.uint8)
    # Keep upper corridor + upper T-junction 100% verbatim
    seam_y = 670
    comb[:seam_y, :] = c501[:seam_y, :]
    src_start = max(0, seam_y - ly0)
    dst_start = max(seam_y, ly0)
    copy_h = min(low_med.shape[0] - src_start, new_h - dst_start)
    if copy_h > 0:
        comb[dst_start : dst_start + copy_h, :] = low_med[src_start : src_start + copy_h, :]
    print(f"  501 lower corridor extended: {c501.shape[1]}x{c501.shape[0]} -> {comb.shape[1]}x{comb.shape[0]} (cum_dy_jp=+{cum_dy})")
    return comb


# ---------------------------------------------------------------------------
# 3. Main reconstruction & CPK compilation
# ---------------------------------------------------------------------------

def main() -> None:
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    scenes = {s["scene_id"]: s for s in idx["scenes"]}

    print("[1/4] Reconstructing clean JP+EN canvases for all 12 segments...")
    seg_specs = {
        "201_p1": ("397960201", (339.5, 372.5), (170.03, 211.0)),
        "201_p2": ("397960201", (374.0, 423.6), (213.0, 278.6)),
        "202":    ("397960202", (569.53, 642.77), (279.1, 370.1)),
        "203":    ("397960203", (701.53, 868.97), (371.1, 552.33)),
        "302":    ("397960302", (254.87, 323.92), (631.13, 708.67)),
        "303":    ("397960303", (379.08, 431.7),  (709.03, 768.3)),
        "401":    ("397960401", (461.55, 550.62), (769.33, 870.37)),
        "402":    ("397960402", (781.68, 926.87), (871.27, 1035.7)),
        "501":    ("397960501", (13.82, 75.48),   (1036.07, 1109.17)),
        "502":    ("397960502", (298.32, 394.53), (1110.03, 1215.13)),
        "601":    ("397960601", (428.53, 502.47), (1216.03, 1291.33)),
        "602":    ("397960602", (682.32, 809.45), (1292.03, 1418.3)),
    }

    canvases: dict[str, np.ndarray] = {}
    infos: dict[str, dict[str, Any]] = {}
    for key, (sid, jrng, erng) in seg_specs.items():
        c, info = build_segment_canvas(scenes[sid], jrng, erng)
        canvases[key] = c
        infos[key] = info
        print(
            f"  {key:7s}: jp_size={info['size_jp']} "
            f"(jp_frs={info['jp_frames']}, en_reg={info['en_frames_registered']})"
        )

    print("[2/4] Assembling 7 submaps...")
    # Submap 0: 201_p1 + 201_p2 stitched (verify exact offset via template match)
    res_201 = cv2.matchTemplate(canvases["201_p1"][24:460, :], canvases["201_p2"][24:220, 200:390], cv2.TM_CCOEFF_NORMED)
    _, mv_201, _, loc_201 = cv2.minMaxLoc(res_201)
    dx_201 = loc_201[0] - 200
    dy_201 = (24 + loc_201[1]) - 24
    print(f"  201_p1 <-> 201_p2 stitch: ncc={mv_201:.4f} offset=({dx_201}, {dy_201})")
    if mv_201 > 0.65:
        sm0_jp, off_201p1, off_201p2 = stitch_two_overlapping(canvases["201_p1"], canvases["201_p2"], dx_201, dy_201)
    else:
        sm0_jp, (off_201p1, off_201p2) = combine_side_by_side([canvases["201_p1"], canvases["201_p2"]])

    # Submap 1: 202 (full vertical pan)
    sm1_jp = canvases["202"]

    # Submap 2: 203 (Aldore office)
    sm2_jp = canvases["203"]

    # Submap 3: 302 + 303 + 401 fused (exact same camera!) + 402
    # Fuse 302, 303, 401 pixel-wise median (all same shape/camera -> 100% actor-free!)
    h_hide = min(canvases["302"].shape[0], canvases["303"].shape[0], canvases["401"].shape[0])
    w_hide = min(canvases["302"].shape[1], canvases["303"].shape[1], canvases["401"].shape[1])
    hide_main = np.median(
        np.stack([
            canvases["302"][:h_hide, :w_hide],
            canvases["303"][:h_hide, :w_hide],
            canvases["401"][:h_hide, :w_hide],
        ], axis=0),
        axis=0,
    ).astype(np.uint8)
    # Place 402 side-by-side with black padding inside submap 3 (or stitched if >0.80 overlap)
    sm3_jp, (off_302, off_402) = combine_side_by_side([hide_main, canvases["402"]], gap_px=120)

    # Submap 4: 501 (Aldore T-corridor, vertical pan + authentic southward chase corridor extension)
    sm4_jp = extend_501_lower_corridor(canvases["501"], scenes["397960501"])

    # Submap 5: 502 (Aldore library/bookshelf hall, pan)
    sm5_jp = canvases["502"]

    # Submap 6: 601 + 602 (forest clearing, side-by-side with black gap)
    sm6_jp, (off_601, off_602) = combine_side_by_side([canvases["601"], canvases["602"]], gap_px=120)

    submap_defs = [
        (0, "201_factory",      ["397960201"], sm0_jp, infos["201_p1"]["ref_frame_jp"]),
        (1, "202_corridor",     ["397960202"], sm1_jp, infos["202"]["ref_frame_jp"]),
        (2, "203_office",       ["397960203"], sm2_jp, infos["203"]["ref_frame_jp"]),
        (3, "302_402_hideout",  ["397960302", "397960303", "397960401", "397960402"], sm3_jp, infos["302"]["ref_frame_jp"]),
        (4, "501_tcorridor",    ["397960501"], sm4_jp, infos["501"]["ref_frame_jp"]),
        (5, "502_library",      ["397960502"], sm5_jp, infos["502"]["ref_frame_jp"]),
        (6, "601_602_forest",   ["397960601", "397960602"], sm6_jp, infos["602"]["ref_frame_jp"]),
    ]

    print("[3/4] Upscaling to 1:1 world pixels (640px width), packing 58x58 tiles, compiling 29796100.cpk...")
    packer = mbc.TileAtlasPacker(prefix="mapchip_7960", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232px black border on all 4 sides
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for mid, slug, sids, c_jp, _ref_fr in submap_defs:
        ww = int(round(c_jp.shape[1] * WORLD_SCALE))
        wh = int(round(c_jp.shape[0] * WORLD_SCALE))
        world_bgr = cv2.resize(c_jp, (ww, wh), interpolation=cv2.INTER_LANCZOS4)
        world_bgr = clean_static_patches_world(mid, world_bgr)

        # Wrap with ample black border padding on all 4 sides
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
            "jp_canvas_size": [int(c_jp.shape[1]), int(c_jp.shape[0])],
        })
        print(f"  submap {mid} ({slug}): tiles={tw}x{th} ({tw*TILE_PX}x{th*TILE_PX} world px)")

    chips, chip_pngs = packer.export_sheets()
    print(f"  Packed into {len(chips)} mapchip sheets (986x986, 58x58 tiles): {[fn for _, fn in chips]}")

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

    # Verify lossless roundtrip of our compiled map.bin
    reparsed = mbc.parse_map_bin(map_bin)
    assert mbc.compile_map_bin(reparsed) == map_bin, "Compiled map.bin failed self-roundtrip!"

    map_text_lines = "".join(
        f"{120002 + 2 * m['submap_id']},비정은 칠색 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    tmp_cpk = OUT_CPK.with_suffix(".cpk.tmp")
    mbc.pack_map_cpk(
        tmp_cpk,
        map_bin=map_bin,
        chip_pngs=chip_pngs,
        map_text=map_text_lines.encode("utf-8"),
        map_teller=mbc.DEFAULT_MAP_TELLER,
    )
    os.replace(tmp_cpk, OUT_CPK)
    print(f"  Wrote {OUT_CPK} ({OUT_CPK.stat().st_size:,} bytes)")

    print("[4/4] Verifying 29796100.cpk via video_scene_tracker.render_submap_reference & generating proof...")
    scale_v = JP_W / WORLD_VIEW_W  # 406 / 640 = 0.634375
    proof_rows: list[np.ndarray] = []

    for mid, slug, sids, _c_jp, ref_fr in submap_defs:
        rendered_bgr, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        rw = int(round(rendered_bgr.shape[1] * scale_v))
        rh = int(round(rendered_bgr.shape[0] * scale_v))
        ren_v = cv2.resize(rendered_bgr, (rw, rh), interpolation=cv2.INTER_AREA)

        # Match upper background band (y=28..448) of original video frame against rendered submap
        tpl = ref_fr[28:448, 8:-8]
        res = cv2.matchTemplate(ren_v, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv_full, _, loc = cv2.minMaxLoc(res)

        # Extract aligned rendered crop matching the full 406x720 viewport
        rx0 = loc[0] - 8
        ry0 = loc[1] - 28
        crop_ren = np.zeros_like(ref_fr)
        sx0, sy0 = max(0, rx0), max(0, ry0)
        dx0, dy0 = max(0, -rx0), max(0, -ry0)
        cw_u = min(rw - sx0, JP_W - dx0)
        ch_u = min(rh - sy0, JP_H - dy0)
        crop_ren[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

        # Compute non-actor NCC on upper band (excluding top 20% highest-diff actor pixels)
        a_band = ref_fr[28:448, 8:-8].astype(np.float32)
        b_band = crop_ren[28:448, 8:-8].astype(np.float32)
        diff = np.abs(a_band - b_band).mean(axis=2)
        thr = float(np.percentile(diff, 80.0))
        bg_mask = diff <= thr
        va = a_band[bg_mask]
        vb = b_band[bg_mask]
        va_c = va - va.mean()
        vb_c = vb - vb.mean()
        ncc_bg = float((va_c * vb_c).sum() / (np.linalg.norm(va_c) * np.linalg.norm(vb_c) + 1e-9))

        submaps_meta[mid]["verify_full_ncc"] = round(float(mv_full), 4)
        submaps_meta[mid]["verify_non_actor_ncc"] = round(ncc_bg, 4)
        submaps_meta[mid]["verify_cam_world"] = [round(rx0 / scale_v, 1), round(ry0 / scale_v, 1)]
        print(f"  submap {mid} ({slug:16s}): full_ncc={mv_full:.4f}  non_actor_ncc={ncc_bg:.4f}")

        # Build side-by-side proof tile (Original | Rendered | Full Submap Thumbnail)
        th_p = 360
        tw_p = 203
        orig_s = cv2.resize(ref_fr, (tw_p, th_p), interpolation=cv2.INTER_AREA)
        ren_s = cv2.resize(crop_ren, (tw_p, th_p), interpolation=cv2.INTER_AREA)
        # Full submap overview scaled to height th_p
        ov_w = max(120, min(420, int(round(ren_v.shape[1] * (th_p / ren_v.shape[0])))))
        ov_s = cv2.resize(ren_v, (ov_w, th_p), interpolation=cv2.INTER_AREA)
        ov_pad = np.zeros((th_p, 420, 3), dtype=np.uint8)
        ov_pad[:, :ov_w] = ov_s

        row = np.hstack([orig_s, ren_s, ov_pad])
        cv2.putText(row, f"sm{mid} {slug} ORIG", (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        cv2.putText(
            row,
            f"RENDER bgNCC={ncc_bg:.3f}",
            (tw_p + 6, 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (80, 255, 80) if ncc_bg >= 0.90 else (0, 120, 255),
            2,
        )
        cv2.putText(
            row,
            f"FULL {rmeta['tiles_w']}x{rmeta['tiles_h']} ({rmeta['world_w']}x{rmeta['world_h']})",
            (2 * tw_p + 6, 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (255, 220, 100),
            2,
        )
        proof_rows.append(row)

    proof_img = np.vstack(proof_rows)
    ok_enc, enc_buf = cv2.imencode(".png", proof_img)
    assert ok_enc, "Failed to encode proof PNG"
    tmp_proof = OUT_PROOF.with_suffix(".png.tmp")
    tmp_proof.write_bytes(enc_buf.tobytes())
    os.replace(tmp_proof, OUT_PROOF)
    tmp_meta = OUT_META.with_suffix(".json.tmp")
    tmp_meta.write_text(
        json.dumps(
            {
                "cpk": str(OUT_CPK.relative_to(ROOT)),
                "map_id": 297961,
                "tile_px": TILE_PX,
                "sheet_px": mbc.SHEET_PX,
                "sheets": [fn for _, fn in chips],
                "submaps": submaps_meta,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    os.replace(tmp_meta, OUT_META)
    print(f"Saved proof: {OUT_PROOF}")
    print(f"Saved meta:  {OUT_META}")


if __name__ == "__main__":
    main()
