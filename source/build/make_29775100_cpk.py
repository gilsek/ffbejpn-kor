#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29775100.cpk (6 submaps) from JP 720p video.

Reconstructs all 6 distinct custom rooms/areas used by the 13 Area 775 scenes
whose original map_id=297751 (29775100.cpk) was purged from JP/GL servers:
  - submap 0 (dead_tree_valley):
      397750103 [S02] + 397750104 [S03] (vertically stitched at dy=+246 vid px)
  - submap 1 (evan_workshop_and_reddoor):
      397750201 [S04] + 397750401 [S09] + 397750501p2 [S12] + 397750602 [S16]
      + 397750702 [S18] + 397750802p2 [S21] (unified 6-segment factory/workshop map,
      empty crane cage from S16, full 720px lower corridor from S21)
  - submap 2 (military_crane_lab):
      397750302 [S08] + 397750601p1 [S14] (fused multi-frame median + seamless floor extension)
  - submap 3 (prison_cell_block):
      397750402 [S10] + 397750601p2 [S15] (left cell) + 397750501p1 [S11] (right cell,
      horizontally adjacent at dx=+416 vid px forming symmetric 2-cell prison block)
  - submap 4 (craggy_cliff_path):
      397750701 [S17] (full horizontal pan stitched, ~792x720 vid px)
  - submap 5 (craggy_cliff_plateau):
      397750801 [S19] + 397750802p1 [S20] + 397750802p3 [S22]
      (full horizontal pan + S20/S22 bottom extension, ~829x743 vid px)

Outputs:
  - build/out/story_reconstruct/775/29775100.cpk (atomic .tmp -> os.replace)
  - build/out/story_reconstruct/775/29775100_proof.png (atomic .tmp -> os.replace)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_29775100_cpk.py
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

import event_bin_compiler as ebc  # noqa: E402
import map_bin_compiler as mbc  # noqa: E402
import video_scene_tracker as vst  # noqa: E402
from cricodecs import cpk as _cpk  # noqa: E402

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "775"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
OUT_CPK = OUT_DIR / "29775100.cpk"
OUT_PROOF = OUT_DIR / "29775100_proof.png"

# Exact clean 416x720 JP portrait crop inside 1280x720 video (cols 430-431 & 848-849 are black divider lines)
JP_CROP_X = (432, 848)
JP_W = JP_CROP_X[1] - JP_CROP_X[0]  # 416
JP_H = 720
WORLD_VIEW_W = 640.0
WORLD_SCALE = WORLD_VIEW_W / JP_W  # 640 / 416 = 1.5384615384615385
SCALE_V = JP_W / WORLD_VIEW_W      # 0.65
TILE_PX = mbc.TILE_PX              # 58
BORDER_TILES = 4                   # 4 * 58 = 232 world px black border on all 4 sides
DLG_TOP_Y = 462                    # dialogue border starts at y=464 in JP video


# ---------------------------------------------------------------------------
# 1. Sequential frame sampling, UI masking, pan tracking, and median stitch
# ---------------------------------------------------------------------------

def is_dialogue_open(fr: np.ndarray) -> bool:
    box = fr[500:680, 40:-40]
    b = float(box[:, :, 0].mean())
    r = float(box[:, :, 2].mean())
    m = float(box.mean())
    return ((b > r + 10.0) and (b > 14.0)) or (m < 15.0)


def read_segment_frames(
    cap: cv2.VideoCapture,
    fps: float,
    f0: int,
    f1: int,
    stride: int = 3,
) -> list[tuple[float, np.ndarray, bool]]:
    """Sequentially read non-fade, non-flash JP portrait frames for [f0, f1]."""
    cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
    raw: list[tuple[float, np.ndarray, bool, float]] = []
    for fi in range(f0, f1 + 1):
        ok = cap.grab()
        if not ok:
            break
        if (fi - f0) % stride != 0:
            continue
        ok, fr = cap.retrieve()
        if not ok:
            break
        crop = fr[:, JP_CROP_X[0] : JP_CROP_X[1]]
        m = float(crop[60:420, 20:-20].mean())
        if m < 18.0 or m > 195.0:
            continue
        nd = not is_dialogue_open(crop)
        raw.append((fi / fps, crop, nd, m))
    if not raw:
        return []
    med_m = float(np.median([x[3] for x in raw]))
    clean = [(t, c, nd) for t, c, nd, m in raw if 0.88 * med_m <= m <= 1.15 * med_m]
    return clean if clean else [(t, c, nd) for t, c, nd, _ in raw]


def downsample_frames(
    frs: list[tuple[float, np.ndarray, bool]],
    max_dlg: int = 40,
    max_nodlg: int = 55,
) -> list[tuple[float, np.ndarray, bool]]:
    nd = [f for f in frs if f[2]]
    dl = [f for f in frs if not f[2]]
    if len(nd) > max_nodlg:
        nd = [nd[i] for i in np.linspace(0, len(nd) - 1, max_nodlg, dtype=int)]
    if len(dl) > max_dlg:
        dl = [dl[i] for i in np.linspace(0, len(dl) - 1, max_dlg, dtype=int)]
    return sorted(nd + dl, key=lambda x: x[0])


def make_valid_mask(
    nodlg: bool,
    top_trim: int = 0,
    left_trim: int = 0,
    right_trim: int = 0,
    bottom_trim: int = 0,
) -> np.ndarray:
    vm = np.zeros((JP_H, JP_W), dtype=bool)
    y1 = (JP_H - bottom_trim) if nodlg else DLG_TOP_Y
    vm[top_trim:y1, left_trim : JP_W - right_trim] = True
    return vm


def track_camera_shifts(frs: list[tuple[float, np.ndarray, bool]]) -> list[tuple[int, int]]:
    if not frs:
        return []
    ref = frs[0][1]
    rx, ry = 0, 0
    shifts: list[tuple[int, int]] = [(0, 0)]
    for _, fr, _ in frs[1:]:
        tpl = ref[80:340, 60:356]
        res = cv2.matchTemplate(fr[20:440, :], tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv > 0.65:
            dx = 60 - loc[0]
            dy = 80 - (20 + loc[1])
            cx, cy = rx + dx, ry + dy
            shifts.append((cx, cy))
            if abs(dx) > 20 or abs(dy) > 20:
                ref = fr
                rx, ry = cx, cy
        else:
            shifts.append(shifts[-1])
    return shifts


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


def clean_submap_world(submap_id: int, world_bgr: np.ndarray) -> np.ndarray:
    """Clean residual static actors and extend dialogue-covered bottoms seamlessly."""
    out = world_bgr.copy()
    h, w = out.shape[:2]

    if submap_id == 0:
        # dead_tree_valley (640 x 1486)
        # 1) Heltich (272..348, 258..395) -> diagonal grass clone following shadow boundary
        _clone_rect(out, (272, 258, 348, 395), dx=-58, dy=58, feather=5)
        # 2) Killian (404..468, 298..395) -> diagonal sunny grass clone
        _clone_rect(out, (404, 298, 468, 395), dx=58, dy=-58, feather=5)
        # 3) Extend S03 bottom below dialogue cutoff (y=1086..1486) via 58px-aligned periodic vertical continuation
        #    y=1086..1486 <- copy from y=1086-406 .. 1086 (dy=-406 = -7*58)
        for y in range(1086, h, 232):
            y1 = min(h, y + 232)
            src_y0 = 796
            out[y:y1, :] = out[src_y0 : src_y0 + (y1 - y), :].copy()

    elif submap_id == 1:
        # evan_workshop_and_reddoor (726 x 1985)
        # 1) Tiny residual prop speck inside empty crane cage (198..252, 422..508)
        _clone_rect(out, (198, 422, 252, 508), dx=0, dy=-116, feather=3)
        # 2) Tiny red pixel speck on blue steel floor (346..374, 418..446)
        _clone_rect(out, (346, 418, 374, 446), dx=-58, dy=0, feather=3)
        # 3) Faint actor ghost on brown hallway floor (315..388, 750..872)
        _clone_rect(out, (315, 750, 388, 872), dx=-58, dy=0, feather=4)
        # 4) Lid standing on lower red-lamp corridor (252..324, 1262..1386)
        _clone_rect(out, (252, 1262, 324, 1386), dx=-116, dy=0, feather=4)
        # 5) Killian faint remnant at white cross-arrow intersection (378..448, 1300..1386)
        _clone_rect(out, (378, 1300, 448, 1350), dx=0, dy=-58, feather=3)
        _clone_rect(out, (378, 1350, 405, 1386), dx=-116, dy=0, feather=3)
        _clone_rect(out, (420, 1350, 448, 1386), dx=58, dy=0, feather=3)
        # Clear tiny shadow under Killian's feet right on vertical shaft (405..420, 1364..1386)
        _clone_rect(out, (405, 1364, 420, 1386), dx=0, dy=-58, feather=2)

    elif submap_id == 2:
        # military_crane_lab (640 x 1114)
        # 1) Top-right researcher (404..468, 218..338) -> clean grate fence + steel floor to the left
        _clone_rect(out, (404, 218, 468, 338), dx=-116, dy=0, feather=4)
        # 2) Left soldier/Killian + lower researcher (176..272, 312..628) -> clean steel floor to the right
        _clone_rect(out, (176, 312, 272, 628), dx=116, dy=0, feather=4)
        # 3) Seamlessly extend below JP dialogue cutoff (y=708..1114) using exact 116px vertical repeat
        #    Keep left catwalk + left dark grate shaft + right catwalk, and fill center/right floor
        #    (x=404..585) with clean steel grating floor (x=288..404) so the crane platform never repeats!
        band = out[476:592, :].copy()
        steel_tile = out[476:592, 288:404].copy()  # 116x116 pure steel grating floor
        band[:, 404:520] = steel_tile
        band[:, 520:585] = steel_tile[:, :65]
        for y in range(708, h, 116):
            y1 = min(h, y + 116)
            out[y:y1, :] = band[: y1 - y, :]

    elif submap_id == 3:
        # prison_cell_block (1280 x 1137) - S10/S15 left cell [0..640], S11 right cell [640..1280]
        # Left cell [0..640] is 100% actor-free and exact horizontal mirror of right cell [640..1280].
        # Copy horizontally flipped clean left-cell patch over Ulrica (x~995) & Evan (x~995) + bottom notch.
        left_flipped = cv2.flip(out[:, :640], 1)
        for (x0, y0, x1, y1) in (
            (880, 180, 990, 355),    # Ulrica behind bars in right cell
            (910, 440, 995, 585),    # Evan in right hallway
            (640, 1106, 1280, h),    # Bottom 29px notch on right half (from S15 dy=+19)
        ):
            lx0, lx1 = x0 - 640, x1 - 640
            src = left_flipped[y0:y1, lx0:lx1].astype(np.float32)
            dst = out[y0:y1, x0:x1].astype(np.float32)
            ph, pw = y1 - y0, x1 - x0
            if ph > 10 and pw > 10 and y0 < 1100:
                f = 4
                wy = np.ones(ph, dtype=np.float32)
                wx = np.ones(pw, dtype=np.float32)
                r = np.linspace(0.0, 1.0, f + 2, dtype=np.float32)[1:-1]
                wy[:f] = r; wy[-f:] = r[::-1]
                wx[:f] = r; wx[-f:] = r[::-1]
                alpha = np.minimum(wy[:, None], wx[None, :])[:, :, None]
                out[y0:y1, x0:x1] = np.clip(np.round(src * alpha + dst * (1.0 - alpha)), 0, 255).astype(np.uint8)
            else:
                out[y0:y1, x0:x1] = src.astype(np.uint8)

    elif submap_id == 4:
        # craggy_cliff_path (1218 x 1108)
        # Clean 116x116 periodic plateau ground tile at (560, 444)
        tile_origin = (560, 444)
        for box in (
            (268, 445, 336, 582),   # Heltich
            (378, 460, 434, 582),   # Ulrica
            (870, 515, 926, 648),   # undead white
            (954, 642, 1018, 768),  # undead red-vest
            (1070, 522, 1134, 650), # undead pink
            (1134, 574, 1198, 708), # undead dark soldier
        ):
            _stamp_periodic_tile(out, box, tile_origin=tile_origin, period=116, feather=5)

    elif submap_id == 5:
        # craggy_cliff_plateau (1275 x 1143)
        # Clean 116x116 periodic plateau ground tile at (540, 310)
        tile_origin = (540, 310)
        for box in (
            (398, 405, 474, 540),    # Heltich
            (580, 460, 648, 578),    # faint center ghost
            (824, 432, 924, 510),    # faint Ulrica/Heltich remnant 1
            (914, 502, 998, 572),    # faint remnant 2
            (1098, 355, 1152, 462),  # upper-right pink undead
            (1208, 462, 1275, 580),  # far-right white undead
            (1148, 632, 1212, 748),  # far-right red-vest undead
            (1100, 700, 1162, 804),  # lower-right white ghost
            (1042, 758, 1098, 868),  # lower-right pink undead
            (898, 722, 958, 838),    # mid-right white undead
            (634, 694, 712, 738),    # center-left shadow
            (964, 694, 1034, 738),   # center-right shadow
            (352, 594, 408, 698),    # left-cluster white 1
            (462, 612, 518, 718),    # left-cluster pink 1
            (352, 722, 408, 834),    # left-cluster white 2
            (462, 756, 518, 868),    # left-cluster pink 2
            (522, 812, 582, 924),    # left-cluster white 3
            (292, 852, 352, 968),    # left-cluster pink 3
            (408, 872, 468, 988),    # left-cluster red-vest 1
            (232, 958, 294, 1072),   # left-cluster red-vest 2
            (462, 992, 524, 1106),   # left-cluster white 4
        ):
            _stamp_periodic_tile(out, box, tile_origin=tile_origin, period=116, feather=5)
        # Fill bottom 35px notches (y=1108..1143) on left (x=0..498) & right (x=1122..1275) where only S20/S22 reached
        if h > 1108:
            nh = h - 1108
            out[1108:h, :498] = out[1108 - 58 : 1108 - 58 + nh, :498].copy()
            out[1108:h, 1122:] = out[1108 - 58 : 1108 - 58 + nh, 1122:].copy()

    return out


# ---------------------------------------------------------------------------
# 3. Main reconstruction, CPK compilation, verification & proof generation
# ---------------------------------------------------------------------------

def main() -> None:
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    jp_path = ROOT / idx["videos"]["jp_full_kwwSIxxOpVY.mp4"]["file"]
    cap = cv2.VideoCapture(str(jp_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0

    segs: dict[int, tuple[str, dict[str, Any]]] = {}
    gi = 0
    for s in idx["scenes"]:
        for seg in s["segments"]:
            si = int(seg.get("seg_index", gi))
            segs[si] = (str(s["scene_id"]), seg)
            gi += 1

    def seg_frames(seg: dict[str, Any]) -> tuple[int, int]:
        if "jp_frames" in seg:
            return int(seg["jp_frames"][0]), int(seg["jp_frames"][1])
        return int(seg["start_frame"]), int(seg["end_frame"])

    def load_seg(si: int, stride: int = 6, max_dlg: int = 35, max_nodlg: int = 50) -> list[tuple[float, np.ndarray, bool]]:
        _, seg = segs[si]
        f0, f1 = seg_frames(seg)
        frs = read_segment_frames(cap, fps, f0, f1, stride=stride)
        return downsample_frames(frs, max_dlg=max_dlg, max_nodlg=max_nodlg)

    def grab_ref_frame(si: int, frac: float = 0.5) -> np.ndarray:
        _, seg = segs[si]
        f0, f1 = seg_frames(seg)
        fi = int(round(f0 + (f1 - f0) * frac))
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, fr = cap.read()
        assert ok, f"Failed to read reference frame for S{si:02d}"
        return fr[:, JP_CROP_X[0] : JP_CROP_X[1]]

    print("[1/4] Stitching all 6 custom submaps from 17 JP video segments...")

    # --- Submap 0: dead_tree_valley (S02 + S03 at dy=+246) ---
    f02 = load_seg(2, stride=6, max_dlg=45)
    f03 = load_seg(3, stride=6, max_dlg=45)
    p_sm0 = (
        [(c, make_valid_mask(nd, top_trim=0), 0, 0) for _, c, nd in f02]
        + [(c, make_valid_mask(nd, top_trim=3), 0, 246) for _, c, nd in f03]
    )
    sm0_jp, _ = stitch_frames_median(p_sm0)
    print(f"  sm0 dead_tree_valley:          jp={sm0_jp.shape[1]}x{sm0_jp.shape[0]} (S02={len(f02)}, S03={len(f03)})")

    # --- Submap 1: evan_workshop_and_reddoor (S12, S04, S09, S16, S18, S21) ---
    sm1_offsets = {12: (0, 0), 4: (56, 23), 9: (19, 136), 16: (19, 155), 18: (19, 570), 21: (19, 570)}
    p_sm1: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    sm1_counts: dict[int, int] = {}
    for si, (ox, oy) in sm1_offsets.items():
        frs = load_seg(si, stride=6, max_dlg=25, max_nodlg=30)
        sm1_counts[si] = len(frs)
        for _, c, nd in frs:
            vm = make_valid_mask(
                nd,
                top_trim=0 if oy == 0 else 3,
                left_trim=0 if ox == 0 else 2,
                right_trim=0 if ox == 56 else 2,
            )
            # Mask crane cage interior on S04/S09/S12 so S16's clean empty cage wins
            if si in (4, 9, 12):
                cx_a, cx_b = max(0, 38 - ox), min(JP_W, 138 - ox)
                cy_a, cy_b = max(0, 185 - oy), min(JP_H, 355 - oy)
                if cx_b > cx_a and cy_b > cy_a:
                    vm[cy_a:cy_b, cx_a:cx_b] = False
            p_sm1.append((c, vm, ox, oy))
    sm1_jp, _ = stitch_frames_median(p_sm1)
    print(f"  sm1 evan_workshop_and_reddoor: jp={sm1_jp.shape[1]}x{sm1_jp.shape[0]} {sm1_counts}")

    # --- Submap 2: military_crane_lab (S08 + S14 at dy=-4) ---
    f08 = load_seg(8, stride=6, max_dlg=45)
    f14 = load_seg(14, stride=6, max_dlg=45)
    p_sm2 = (
        [(c, make_valid_mask(nd, top_trim=2), 0, 4) for _, c, nd in f08]
        + [(c, make_valid_mask(nd, top_trim=0), 0, 0) for _, c, nd in f14]
    )
    sm2_jp, _ = stitch_frames_median(p_sm2)
    print(f"  sm2 military_crane_lab:        jp={sm2_jp.shape[1]}x{sm2_jp.shape[0]} (S08={len(f08)}, S14={len(f14)})")

    # --- Submap 3: prison_cell_block (S10 + S15 at dy=+19, S11 at dx=+416) ---
    f10 = load_seg(10, stride=6, max_dlg=30, max_nodlg=35)
    f15 = load_seg(15, stride=6, max_dlg=30, max_nodlg=35)
    f11 = load_seg(11, stride=6, max_dlg=30, max_nodlg=35)
    p_sm3 = (
        [(c, make_valid_mask(nd, top_trim=0), 0, 0) for _, c, nd in f10]
        + [(c, make_valid_mask(nd, top_trim=3), 0, 19) for _, c, nd in f15]
        + [(c, make_valid_mask(nd, top_trim=0), 416, 0) for _, c, nd in f11]
    )
    sm3_jp, _ = stitch_frames_median(p_sm3)
    print(f"  sm3 prison_cell_block:         jp={sm3_jp.shape[1]}x{sm3_jp.shape[0]} (S10={len(f10)}, S15={len(f15)}, S11={len(f11)})")

    # --- Submap 4: craggy_cliff_path (S17 full horizontal pan) ---
    _, seg17 = segs[17]
    f17_0, f17_1 = seg_frames(seg17)
    f17_all = read_segment_frames(cap, fps, f17_0, f17_1, stride=3)
    sh17 = track_camera_shifts(f17_all)
    min_x17 = min(s[0] for s in sh17)
    max_x17 = max(s[0] for s in sh17)
    pairs17 = [(f, (s[0] - min_x17, s[1])) for f, s in zip(f17_all, sh17)]
    nd17 = [p for p in pairs17 if p[0][2]]
    dl17 = [p for p in pairs17 if not p[0][2]]
    if len(nd17) > 55:
        nd17 = [nd17[i] for i in np.linspace(0, len(nd17) - 1, 55, dtype=int)]
    if len(dl17) > 45:
        dl17 = [dl17[i] for i in np.linspace(0, len(dl17) - 1, 45, dtype=int)]
    p_sm4 = [
        (
            c,
            make_valid_mask(
                nd,
                top_trim=0,
                left_trim=0 if cx == 0 else 2,
                right_trim=0 if cx == (max_x17 - min_x17) else 2,
            ),
            cx,
            cy,
        )
        for (_, c, nd), (cx, cy) in nd17 + dl17
    ]
    sm4_jp, _ = stitch_frames_median(p_sm4)
    print(f"  sm4 craggy_cliff_path:         jp={sm4_jp.shape[1]}x{sm4_jp.shape[0]} (S17={len(p_sm4)})")

    # --- Submap 5: craggy_cliff_plateau (S19 full horizontal pan + S20 + S22) ---
    _, seg19 = segs[19]
    f19_0, f19_1 = seg_frames(seg19)
    f19_all = read_segment_frames(cap, fps, f19_0, f19_1, stride=3)
    sh19 = track_camera_shifts(f19_all)
    min_x19 = min(s[0] for s in sh19)
    max_x19 = max(s[0] for s in sh19)
    pairs19 = [(f, (s[0] - min_x19, s[1])) for f, s in zip(f19_all, sh19)]
    nd19 = [p for p in pairs19 if p[0][2]]
    dl19 = [p for p in pairs19 if not p[0][2]]
    if len(nd19) > 55:
        nd19 = [nd19[i] for i in np.linspace(0, len(nd19) - 1, 55, dtype=int)]
    if len(dl19) > 45:
        dl19 = [dl19[i] for i in np.linspace(0, len(dl19) - 1, 45, dtype=int)]
    f20 = load_seg(20, stride=6, max_dlg=25, max_nodlg=25)
    f22 = load_seg(22, stride=6, max_dlg=25, max_nodlg=25)
    p_sm5 = (
        [
            (
                c,
                make_valid_mask(
                    nd,
                    top_trim=0,
                    left_trim=0 if cx == 0 else 2,
                    right_trim=0 if cx == (max_x19 - min_x19) else 2,
                ),
                cx,
                cy,
            )
            for (_, c, nd), (cx, cy) in nd19 + dl19
        ]
        + [(c, make_valid_mask(nd, top_trim=3, left_trim=2, right_trim=2), 319, 23) for _, c, nd in f20]
        + [(c, make_valid_mask(nd, top_trim=3, left_trim=2, right_trim=2), 319, 23) for _, c, nd in f22]
    )
    sm5_jp, _ = stitch_frames_median(p_sm5)
    print(f"  sm5 craggy_cliff_plateau:      jp={sm5_jp.shape[1]}x{sm5_jp.shape[0]} (S19={len(nd19)+len(dl19)}, S20={len(f20)}, S22={len(f22)})")

    # Reference frames for every custom segment (used for comprehensive NCC verification + proof)
    ref_frames: dict[int, np.ndarray] = {
        si: grab_ref_frame(si, 0.5)
        for si in (2, 3, 4, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22)
    }
    cap.release()

    submap_defs = [
        (0, "dead_tree_valley",          ["397750103", "397750104"], [2, 3], sm0_jp, ref_frames[2]),
        (1, "evan_workshop_and_reddoor", ["397750201", "397750401", "397750501", "397750602", "397750702", "397750802"], [4, 9, 12, 16, 18, 21], sm1_jp, ref_frames[9]),
        (2, "military_crane_lab",        ["397750302", "397750601"], [8, 14], sm2_jp, ref_frames[8]),
        (3, "prison_cell_block",         ["397750402", "397750501", "397750601"], [10, 11, 15], sm3_jp, ref_frames[10]),
        (4, "craggy_cliff_path",         ["397750701"], [17], sm4_jp, ref_frames[17]),
        (5, "craggy_cliff_plateau",      ["397750801", "397750802"], [19, 20, 22], sm5_jp, ref_frames[19]),
    ]

    print("[2/4] Upscaling to 1:1 world pixels (640px viewport width), cleaning static actors, packing 58x58 tiles...")
    packer = mbc.TileAtlasPacker(prefix="mapchip_7750", start_chip_id=20001)
    pad_px = BORDER_TILES * TILE_PX  # 232px black border on all 4 sides
    submaps_doc: list[dict[str, Any]] = []
    submaps_meta: list[dict[str, Any]] = []

    for mid, slug, sids, seg_ids, c_jp, _ref_fr in submap_defs:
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
            "segments": [f"S{i:02d}" for i in seg_ids],
            "tiles_w": tw,
            "tiles_h": th,
            "world_w": tw * TILE_PX,
            "world_h": th * TILE_PX,
            "content_origin_world": [pad_px, pad_px],
            "content_size_world": [ww, wh],
            "jp_canvas_size": [int(c_jp.shape[1]), int(c_jp.shape[0])],
        })
        print(f"  submap {mid} ({slug:26s}): tiles={tw:2d}x{th:2d} ({tw*TILE_PX:4d}x{th*TILE_PX:4d} world px)")

    chips, chip_pngs = packer.export_sheets()
    print(f"  Packed into {len(chips)} mapchip sheets (986x986, 58x58 tiles): {[fn for _, fn in chips]}")

    print("[3/4] Compiling map.bin & packing 29775100.cpk (atomic write + TOC/ITOC bijection check)...")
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
        f"{120002 + 2 * m['submap_id']},환영의 설계서 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    # Verify CRLF + ^\d+, format
    for ln in map_text_lines.splitlines():
        assert ln and ln.split(",", 1)[0].isdigit(), f"Bad map_text line: {ln!r}"

    # Prefer genuine 11-file JP template 112010300.cpk when 8 sheets (11 entries total), else auto-select genuine template
    total_entries = 3 + len(chip_pngs)
    tpl_cpk = (ebc.DEFAULT_JP_PACK / "112010300.cpk") if total_entries == 11 else None
    tmp_cpk = OUT_CPK.with_suffix(".cpk.tmp")
    mbc.pack_map_cpk(
        tmp_cpk,
        map_bin=map_bin,
        chip_pngs=chip_pngs,
        map_text=map_text_lines.encode("utf-8"),
        map_teller=mbc.DEFAULT_MAP_TELLER,
        template_cpk=tpl_cpk,
    )
    os.replace(tmp_cpk, OUT_CPK)

    # Verify TOC/ITOC bijection explicitly (supports both flat [ID, TocIndex] and DataL/DataH ITOC formats)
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
    print(f"  Wrote {OUT_CPK} ({OUT_CPK.stat().st_size:,} bytes) | entries={total_entries} | Sorted=1:{sorted_ok} | TOC/ITOC bijection:{bijection_ok}")
    assert sorted_ok and bijection_ok, f"CPK check failed: sorted={sorted_ok}, bijection={bijection_ok}"

    print("[4/4] Verifying every submap & every segment via render_submap_reference + rendering proof PNG...")
    proof_rows: list[np.ndarray] = []

    for mid, slug, sids, seg_ids, _c_jp, ref_fr in submap_defs:
        rendered_bgr, rmeta = vst.render_submap_reference(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        rw = int(round(rendered_bgr.shape[1] * SCALE_V))
        rh = int(round(rendered_bgr.shape[0] * SCALE_V))
        ren_v = cv2.resize(rendered_bgr, (rw, rh), interpolation=cv2.INTER_AREA)

        seg_scores: dict[str, dict[str, Any]] = {}
        for si in seg_ids:
            fr_s = ref_frames[si]
            tpl_s = fr_s[16:452, 8:-8]
            res_s = cv2.matchTemplate(ren_v, tpl_s, cv2.TM_CCOEFF_NORMED)
            _, mv_s, _, loc_s = cv2.minMaxLoc(res_s)
            rx0_s = loc_s[0] - 8
            ry0_s = loc_s[1] - 16
            crop_s = np.zeros_like(fr_s)
            sx0, sy0 = max(0, rx0_s), max(0, ry0_s)
            dx0, dy0 = max(0, -rx0_s), max(0, -ry0_s)
            cw_u = min(rw - sx0, JP_W - dx0)
            ch_u = min(rh - sy0, JP_H - dy0)
            crop_s[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

            a_band = fr_s[16:452, 8:-8].astype(np.float32)
            b_band = crop_s[16:452, 8:-8].astype(np.float32)
            diff = np.abs(a_band - b_band).mean(axis=2)
            thr = float(np.percentile(diff, 80.0))
            bg_mask = diff <= thr
            va = a_band[bg_mask]
            vb = b_band[bg_mask]
            va_c = va - va.mean()
            vb_c = vb - vb.mean()
            ncc_bg_s = float((va_c * vb_c).sum() / (np.linalg.norm(va_c) * np.linalg.norm(vb_c) + 1e-9))
            seg_scores[f"S{si:02d}"] = {
                "scene_id": segs[si][0],
                "full_ncc": round(float(mv_s), 4),
                "bg_ncc": round(ncc_bg_s, 4),
                "cam_world": [round(rx0_s / SCALE_V, 1), round(ry0_s / SCALE_V, 1)],
            }

        # Proof row uses the primary reference frame for this submap
        prim_si = seg_ids[0] if mid != 1 else 9
        fr_p = ref_frames[prim_si]
        tpl_p = fr_p[16:452, 8:-8]
        res_p = cv2.matchTemplate(ren_v, tpl_p, cv2.TM_CCOEFF_NORMED)
        _, mv_p, _, loc_p = cv2.minMaxLoc(res_p)
        rx0 = loc_p[0] - 8
        ry0 = loc_p[1] - 16
        crop_ren = np.zeros_like(fr_p)
        sx0, sy0 = max(0, rx0), max(0, ry0)
        dx0, dy0 = max(0, -rx0), max(0, -ry0)
        cw_u = min(rw - sx0, JP_W - dx0)
        ch_u = min(rh - sy0, JP_H - dy0)
        crop_ren[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

        min_bg = min(v["bg_ncc"] for v in seg_scores.values())
        avg_bg = round(sum(v["bg_ncc"] for v in seg_scores.values()) / len(seg_scores), 4)
        submaps_meta[mid]["verify_min_bg_ncc"] = min_bg
        submaps_meta[mid]["verify_avg_bg_ncc"] = avg_bg
        submaps_meta[mid]["segment_verify"] = seg_scores
        print(
            f"  submap {mid} ({slug:26s}): min_bg_ncc={min_bg:.4f}  avg_bg_ncc={avg_bg:.4f}  "
            f"segs={ {k: v['bg_ncc'] for k, v in seg_scores.items()} }"
        )

        # Build proof row: JP Original | SIM Rendered Crop | Full Reconstructed Submap Overview (content area)
        th_p = 360
        tw_p = 208
        orig_s = cv2.resize(fr_p, (tw_p, th_p), interpolation=cv2.INTER_AREA)
        ren_s = cv2.resize(crop_ren, (tw_p, th_p), interpolation=cv2.INTER_AREA)

        # Crop out black padding border for overview so actual map art fills the overview panel
        pad_v = int(round(pad_px * SCALE_V))
        ov_src = ren_v[pad_v : rh - pad_v, pad_v : rw - pad_v]
        ov_panel_w = 520
        scale_ov = min(th_p / ov_src.shape[0], ov_panel_w / ov_src.shape[1])
        ov_w = max(80, int(round(ov_src.shape[1] * scale_ov)))
        ov_h = max(80, int(round(ov_src.shape[0] * scale_ov)))
        ov_s = cv2.resize(ov_src, (ov_w, ov_h), interpolation=cv2.INTER_AREA)
        ov_pad = np.zeros((th_p, ov_panel_w, 3), dtype=np.uint8)
        y_off = (th_p - ov_h) // 2
        x_off = (ov_panel_w - ov_w) // 2
        ov_pad[y_off : y_off + ov_h, x_off : x_off + ov_w] = ov_s

        row = np.hstack([orig_s, ren_s, ov_pad])
        # Semi-transparent dark header strip so labels never collide or blend into map art
        row[:26, :] = (row[:26, :].astype(np.uint16) // 3).astype(np.uint8)
        cv2.putText(row, f"sm{mid} {slug[:15]} (S{prim_si:02d})", (5, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            row,
            f"SIM bgNCC={seg_scores[f'S{prim_si:02d}']['bg_ncc']:.4f}",
            (tw_p + 5, 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            (80, 255, 80) if min_bg >= 0.985 else (0, 165, 255),
            1,
            cv2.LINE_AA,
        )
        cv2.putText(
            row,
            f"FULL {rmeta['tiles_w']}x{rmeta['tiles_h']} ({rmeta['world_w']}x{rmeta['world_h']}) minBG={min_bg:.4f}",
            (2 * tw_p + 5, 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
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
    print(f"Saved proof: {OUT_PROOF}")
    print("SUBMAPS_META_JSON_START")
    print(json.dumps({
        "cpk": str(OUT_CPK.relative_to(ROOT)),
        "map_id": 297751,
        "tile_px": TILE_PX,
        "sheet_px": mbc.SHEET_PX,
        "sheets": [fn for _, fn in chips],
        "toc_sorted": sorted_ok,
        "toc_itoc_bijection": bijection_ok,
        "submaps": submaps_meta,
    }, indent=2, ensure_ascii=False))
    print("SUBMAPS_META_JSON_END")


if __name__ == "__main__":
    main()
