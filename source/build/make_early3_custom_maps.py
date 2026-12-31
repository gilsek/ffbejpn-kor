#!/usr/bin/env python3
"""
Build custom reconstructed CPK maps, verify surviving standard maps, generate
visual proof sheets, and emit map_build_summary.json for the final 3 early
exploration story events (Areas 711, 717, 719).

Run with:
  $env:PYTHONIOENCODING="utf-8"; python -I -X utf8 build/make_early3_custom_maps.py
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path
import subprocess
from typing import Any

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import event_bin_compiler as ebc
import map_bin_compiler as mbc
import video_scene_tracker as vst

JP_PACK = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")
STD_711_CPK = JP_PACK / "711010100.cpk"
STD_141_CPK = JP_PACK / "141020100.cpk"

TILE_PX = mbc.TILE_PX  # 58
BORDER_TILES = 4
W_FR_W = 640


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _atomic_write_png(path: Path, img_bgr: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".png", img_bgr)
    if not ok:
        raise RuntimeError(f"Failed to encode PNG: {path}")
    tmp = path.with_suffix(".tmp.png")
    tmp.write_bytes(buf.tobytes())
    tmp.replace(path)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


# ---------------------------------------------------------------------------
# map.bin renderer (tile layers + objs onto RGBA canvas, BGRA/RGBA compatible)
# ---------------------------------------------------------------------------

def render_mbc_submap(
    map_cpk: Path,
    common_cpk: Path | None = None,
    target_map_id: int = 0,
) -> tuple[np.ndarray, dict[str, Any], dict[str, Any]]:
    files = vst._load_plain_cpk_files(map_cpk)
    doc = mbc.parse_map_bin(files["map.bin"])
    chip_map = {int(cid): fn for cid, fn in doc["chips"]}
    import io
    chip_imgs: dict[int, Image.Image] = {}
    for cid, fn in chip_map.items():
        raw = files.get(fn)
        if raw is None and common_cpk is not None and common_cpk.exists():
            cfiles = vst._load_plain_cpk_files(common_cpk)
            raw = cfiles.get(fn)
        if raw is not None:
            chip_imgs[cid] = Image.open(io.BytesIO(raw)).convert("RGBA")

    sm = next((s for s in doc["submaps"] if int(s["map_id"]) == int(target_map_id)), None)
    if sm is None:
        raise KeyError(f"Submap {target_map_id} not found in {map_cpk}")

    w, h = int(sm["w"]), int(sm["h"])
    canvas = Image.new("RGBA", (w * TILE_PX, h * TILE_PX), (0, 0, 0, 255))

    def _blit_layer(grid: list[tuple[int, int]] | None) -> None:
        if grid is None:
            return
        for idx, (cid, tid) in enumerate(grid):
            if cid < 0 or tid < 0:
                continue
            sheet = chip_imgs.get(int(cid))
            if sheet is None:
                continue
            cols = max(1, sheet.width // TILE_PX)
            sx = (int(tid) % cols) * TILE_PX
            sy = (int(tid) // cols) * TILE_PX
            if sx + TILE_PX > sheet.width or sy + TILE_PX > sheet.height:
                continue
            tile = sheet.crop((sx, sy, sx + TILE_PX, sy + TILE_PX))
            dx = (idx % w) * TILE_PX
            dy = (idx // w) * TILE_PX
            canvas.alpha_composite(tile, (dx, dy))

    _blit_layer(sm.get("base_layer"))
    for layer in sm.get("layers", []):
        _blit_layer(layer)

    objs = sorted(sm.get("objs", []), key=lambda o: (int(o.get("z_layer", 0)), int(o.get("py", 0))))
    for obj in objs:
        if not int(obj.get("has_img", 0)):
            continue
        sheet = chip_imgs.get(int(obj["chip_id"]))
        if sheet is None:
            continue
        sx, sy, pw, ph = int(obj["sx"]), int(obj["sy"]), int(obj["pw"]), int(obj["ph"])
        if pw <= 0 or ph <= 0:
            continue
        crop = sheet.crop((sx, sy, sx + pw, sy + ph))
        apct = int(obj.get("alpha_pct", 100))
        if apct < 100:
            r, g, b, a = crop.split()
            a = a.point(lambda p: int(p * apct / 100))
            crop = Image.merge("RGBA", (r, g, b, a))
        canvas.alpha_composite(crop, (int(obj["px"]), int(obj["py"])))

    arr_rgba = np.array(canvas, dtype=np.uint8)
    return arr_rgba, doc, sm


# ---------------------------------------------------------------------------
# Video decoding, UI/flash/vignette detectors, and camera tracking
# ---------------------------------------------------------------------------

def load_area_index(area_id: str) -> dict[str, Any]:
    return json.loads((ROOT / f"build/out/story_reconstruct/{area_id}/stages_video_index.json").read_text(encoding="utf-8"))


def decode_world_frames(
    vid_meta: dict[str, Any],
    t0: float,
    t1: float,
    fps: float = 6.0,
) -> tuple[list[np.ndarray], list[float], int, int]:
    vp = ROOT / vid_meta["video_path"]
    c = vid_meta["crop_rect"]
    scale = float(vid_meta["scale_world_to_video"])
    w_w = W_FR_W
    w_h = int(round(c["h"] / scale))
    w_dlg_y = int(round(int(vid_meta["dialogue_border_y"]) / scale))
    cw, ch, cx, cy = int(c["w"]), int(c["h"]), int(c["x"]), int(c["y"])
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}",
        "-i", str(vp),
        "-vf", f"crop={cw}:{ch}:{cx}:{cy},fps={fps},scale={w_w}:{w_h}:flags=lanczos",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    raw = subprocess.check_output(cmd)
    nb = w_w * w_h * 3
    n = len(raw) // nb
    frames: list[np.ndarray] = []
    times: list[float] = []
    for i in range(n):
        fr = np.frombuffer(raw[i * nb : (i + 1) * nb], np.uint8).reshape((w_h, w_w, 3)).copy()
        frames.append(fr)
        times.append(t0 + (i + 0.5) / fps)
    return frames, times, w_h, w_dlg_y


def _is_top_dlg_candidate(fr: np.ndarray, w_dlg_y: int) -> bool:
    patch = fr[28 : max(32, w_dlg_y - 16), 44 : W_FR_W - 44]
    b = float(patch[:, :, 0].mean())
    r = float(patch[:, :, 2].mean())
    # Blue dialogue box OR subtle fade-in/out toward blue
    return (b > r + 8.0) and (b > 30.0) and (r < 110.0)


def _is_ios_popup(fr: np.ndarray) -> bool:
    patch = fr[8:44, 140:500]
    b = float(patch[:, :, 0].mean())
    r = float(patch[:, :, 2].mean())
    return float(patch.mean()) > 158.0 and abs(b - r) < 18.0


def _is_white_or_black_flash(fr: np.ndarray) -> bool:
    mid = fr[240:-140, 80:-80]
    m = float(mid.mean())
    return m > 195.0 or m < 10.0


def _has_minimap(fr: np.ndarray) -> bool:
    # Small blue exploration minimap box in top-left corner when dialogue is hidden
    patch = fr[22:165, 22:165]
    b = float(patch[:, :, 0].mean())
    r = float(patch[:, :, 2].mean())
    return (b > r + 24.0) and (b > 48.0)


def _has_white_vignette(fr: np.ndarray) -> bool:
    m_l = float(fr[240:-240, 0:24].mean())
    m_r = float(fr[240:-240, -24:].mean())
    c_mid = float(fr[260:-260, 120:-120].mean())
    return (m_l > 125.0 and m_r > 125.0 and min(m_l, m_r) > c_mid + 20.0)


def stitch_interval(
    vid_meta: dict[str, Any],
    t0: float,
    t1: float,
    fps: float = 6.0,
    lock_x: bool = False,
    lock_y: bool = False,
    mask_hud: bool = True,
    force_vignette: bool | None = None,
    vig_crop: int = 60,
    mask_top_bar_always: int = 0,
    search_margin: int = 96,
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    frames, times, w_h, w_dlg_y = decode_world_frames(vid_meta, t0, t1, fps=fps)
    if not frames:
        raise RuntimeError(f"Empty frame decode for [{t0}..{t1}]")

    dlg_raw = [_is_top_dlg_candidate(f, w_dlg_y) for f in frames]
    usable: list[tuple[int, np.ndarray, float, bool, bool, bool]] = []
    for i, f in enumerate(frames):
        if _is_white_or_black_flash(f) or _is_ios_popup(f):
            continue
        nd_stable = (not dlg_raw[i]) and (i == 0 or not dlg_raw[i - 1]) and (i == len(frames) - 1 or not dlg_raw[i + 1])
        vig = _has_white_vignette(f) if force_vignette is None else force_vignette
        mm = (not dlg_raw[i]) and _has_minimap(f)
        usable.append((i, f, times[i], nd_stable, vig, mm))

    if not usable:
        raise RuntimeError(f"No usable frames in [{t0}..{t1}]")

    y_trk0 = max(w_dlg_y + 28, 232)
    y_trk1 = w_h - 150
    x_trk0 = 88 if any(u[4] for u in usable) else 64
    x_trk1 = W_FR_W - x_trk0

    positions = [(0, 0)]
    min_corrs = []
    for k in range(1, len(usable)):
        prev_f = usable[k - 1][1]
        cur_f = usable[k][1]
        m = search_margin
        tpl = prev_f[y_trk0 + m : y_trk1 - m, x_trk0 + m : x_trk1 - m]
        srch = cur_f[y_trk0:y_trk1, x_trk0:x_trk1]
        res = cv2.matchTemplate(srch, tpl, cv2.TM_CCOEFF_NORMED)
        _, maxv, _, maxloc = cv2.minMaxLoc(res)
        min_corrs.append(float(maxv))
        dx = 0 if lock_x else int(m - maxloc[0])
        dy = 0 if lock_y else int(m - maxloc[1])
        if maxv < 0.40:
            dx, dy = 0, 0
        positions.append((positions[-1][0] + dx, positions[-1][1] + dy))

    xs = [p[0] for p in positions]
    ys = [p[1] for p in positions]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    cw = (max_x - min_x) + W_FR_W
    ch = (max_y - min_y) + w_h

    # Subsample cleanly to <= 48 frames (plus extremes) for low RAM and fast median compositing
    idxs = list(range(len(usable)))
    max_keep = 48
    if len(idxs) > max_keep:
        step = len(idxs) / float(max_keep)
        picked = sorted({int(round(j * step)) for j in range(max_keep) if int(round(j * step)) < len(idxs)})
        ext = {xs.index(min_x), xs.index(max_x), ys.index(min_y), ys.index(max_y)}
        idxs = sorted(set(picked) | ext)

    n_k = len(idxs)
    out = np.zeros((ch, cw, 3), dtype=np.uint8)
    cov = np.zeros((ch, cw), dtype=bool)
    # Process in 128-row horizontal strips so peak RAM stays tiny (< 120 MB) even on large pans
    strip_h = 128
    for y_s in range(0, ch, strip_h):
        y_e = min(ch, y_s + strip_h)
        sh = y_e - y_s
        stack = np.full((n_k, sh, cw, 3), np.nan, dtype=np.float32)
        for out_i, ui in enumerate(idxs):
            _, f, _, nd_stable, vig, mm = usable[ui]
            ox = positions[ui][0] - min_x
            oy = positions[ui][1] - min_y
            # Intersection with [y_s, y_e)
            iy0 = max(y_s, oy)
            iy1 = min(y_e, oy + w_h)
            if iy1 <= iy0:
                continue
            fy0, fy1 = iy0 - oy, iy1 - oy
            vm = np.ones((w_h, W_FR_W), dtype=bool)
            if not nd_stable:
                vm[: w_dlg_y + 14, :] = False
            if mask_top_bar_always > 0:
                vm[:mask_top_bar_always, :] = False
            if mm:
                vm[:245, :245] = False
            if mask_hud:
                vm[w_h - 115 :, W_FR_W - 235 :] = False
            if vig:
                vm[:vig_crop, :] = False
                vm[-vig_crop:, :] = False
                vm[:, :vig_crop] = False
                vm[:, -vig_crop:] = False
            else:
                vm[:4, :] = False
                vm[-4:, :] = False
            vm_slice = vm[fy0:fy1, :]
            sub = stack[out_i, iy0 - y_s : iy1 - y_s, ox : ox + W_FR_W]
            sub[vm_slice] = f[fy0:fy1, :][vm_slice]

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.nanmedian(stack, axis=0)
        scov = np.any(~np.isnan(stack[:, :, :, 0]), axis=0)
        sout = np.zeros((sh, cw, 3), dtype=np.uint8)
        sout[scov] = np.clip(med[scov], 0, 255).astype(np.uint8)
        out[y_s:y_e] = sout
        cov[y_s:y_e] = scov
    info = {
        "t0": t0,
        "t1": t1,
        "frames_decoded": len(frames),
        "frames_usable": len(usable),
        "frames_stitched": len(idxs),
        "pan_range_x": [int(min_x), int(max_x)],
        "pan_range_y": [int(min_y), int(max_y)],
        "min_track_corr": round(min(min_corrs), 4) if min_corrs else 1.0,
    }
    return out, cov, info


def merge_canvases(
    parts: list[tuple[np.ndarray, np.ndarray, dict[str, Any]]],
    anchor_idx: int = 0,
) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    """
    Merge multiple stitched partial canvases of the SAME room onto anchor_idx's grid.
    Earlier-priority parts in priority order (anchor first, non-vignette before vignette)
    keep their clean pixels; later parts extend only uncovered pixels (cov == False) or fill missing gaps!
    """
    if len(parts) == 1:
        a, c, inf = parts[0]
        return a.copy(), c.copy(), [dict(inf, offset=[0, 0], merge_corr=1.0)]

    anc_img, anc_cov, anc_inf = parts[anchor_idx]
    ah, aw = anc_img.shape[:2]

    placements: list[tuple[int, int, int, float]] = []
    for idx, (img, cov, _) in enumerate(parts):
        if idx == anchor_idx:
            placements.append((idx, 0, 0, 1.0))
            continue
        ys, xs = np.where(cov)
        y0, y1 = int(ys.min()) + 20, int(ys.max()) - 20
        x0, x1 = int(xs.min()) + 20, int(xs.max()) - 20
        best = (-1.0, 0, 0)
        for frac in (0.25, 0.5, 0.75):
            cy = int(y0 + (y1 - y0) * frac)
            by0 = max(y0, cy - 110)
            by1 = min(y1, cy + 110)
            bx0 = max(x0, x0 + (x1 - x0) // 8)
            bx1 = min(x1, x1 - (x1 - x0) // 8)
            if by1 <= by0 + 40 or bx1 <= bx0 + 60:
                continue
            tpl = img[by0:by1, bx0:bx1]
            if tpl.shape[0] > ah or tpl.shape[1] > aw:
                continue
            res = cv2.matchTemplate(anc_img, tpl, cv2.TM_CCOEFF_NORMED)
            _, mx, _, loc = cv2.minMaxLoc(res)
            if mx > best[0]:
                best = (float(mx), int(loc[0] - bx0), int(loc[1] - by0))
        placements.append((idx, best[1], best[2], best[0]))

    xs_min = min([ox for _, ox, _, _ in placements] + [0])
    ys_min = min([oy for _, _, oy, _ in placements] + [0])
    xs_max = max([ox + parts[i][0].shape[1] for i, ox, _, _ in placements])
    ys_max = max([oy + parts[i][0].shape[0] for i, _, oy, _ in placements])

    out_w = xs_max - xs_min
    out_h = ys_max - ys_min
    out = np.zeros((out_h, out_w, 3), dtype=np.uint8)
    out_cov = np.zeros((out_h, out_w), dtype=bool)
    align_infos: list[dict[str, Any]] = []

    # Place anchor first, then extend uncovered areas from remaining parts
    ordered = [placements[anchor_idx]] + [p for p in placements if p[0] != anchor_idx]
    for idx, ox, oy, corr in ordered:
        img, cov, inf = parts[idx]
        px, py = ox - xs_min, oy - ys_min
        ih, iw = img.shape[:2]
        roi = out[py : py + ih, px : px + iw]
        rcov = out_cov[py : py + ih, px : px + iw]
        add_m = cov & (~rcov)
        if np.any(rcov & cov):
            # Affine gain/bias color match when extending a flashback or darker part
            ov_a = roi[rcov & cov].astype(np.float32)
            ov_b = img[rcov & cov].astype(np.float32)
            adj = img.astype(np.float32)
            for ch_i in range(3):
                ma, sa = float(ov_a[:, ch_i].mean()), float(ov_a[:, ch_i].std())
                mb, sb = float(ov_b[:, ch_i].mean()), float(ov_b[:, ch_i].std())
                if sb > 1.0:
                    adj[:, :, ch_i] = (adj[:, :, ch_i] - mb) * (sa / sb) + ma
            adj_u8 = np.clip(adj, 0, 255).astype(np.uint8)
        else:
            adj_u8 = img
        roi[add_m] = adj_u8[add_m]
        rcov[add_m] = True
        align_infos.append(dict(inf, offset=[int(px), int(py)], merge_corr=round(corr, 4)))

    return out, out_cov, align_infos


def crop_to_cov(img: np.ndarray, cov: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ys, xs = np.where(cov)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    return img[y0:y1, x0:x1].copy(), cov[y0:y1, x0:x1].copy()


# ---------------------------------------------------------------------------
# Basic non-destructive cleanup helpers
# ---------------------------------------------------------------------------

def _clone_rect(img: np.ndarray, dst_xyxy: tuple[int, int, int, int], dx: int, dy: int, feather: int = 4) -> None:
    x0, y0, x1, y1 = dst_xyxy
    h, w = img.shape[:2]
    x0c, y0c = max(0, x0), max(0, y0)
    x1c, y1c = min(w, x1), min(h, y1)
    if x1c <= x0c or y1c <= y0c:
        return
    sx0, sy0 = x0c + dx, y0c + dy
    sx1, sy1 = x1c + dx, y1c + dy
    if sx0 < 0 or sy0 < 0 or sx1 > w or sy1 > h:
        return
    src = img[sy0:sy1, sx0:sx1].astype(np.float32)
    dst = img[y0c:y1c, x0c:x1c].astype(np.float32)
    rh, rw = y1c - y0c, x1c - x0c
    alpha = np.ones((rh, rw, 1), dtype=np.float32)
    if feather > 0 and rh > 2 * feather and rw > 2 * feather:
        wy = np.ones(rh, dtype=np.float32)
        wx = np.ones(rw, dtype=np.float32)
        ramp = np.linspace(0.0, 1.0, feather + 2, dtype=np.float32)[1:-1]
        wy[:feather] = ramp
        wy[-feather:] = ramp[::-1]
        wx[:feather] = ramp
        wx[-feather:] = ramp[::-1]
        alpha[:, :, 0] = np.minimum(wy[:, None], wx[None, :])
    blended = src * alpha + dst * (1.0 - alpha)
    img[y0c:y1c, x0c:x1c] = np.clip(blended, 0, 255).astype(np.uint8)


def _fill_uncovered_edges(img: np.ndarray, cov: np.ndarray) -> None:
    """Fill uncovered HUD/vignette margin pixels cleanly from nearest covered row/column."""
    h, w = img.shape[:2]
    if np.all(cov):
        return
    # Replicate-pad horizontally first, then vertically for small corner gaps (HUD / vignette crop corners)
    for y in range(h):
        xs = np.where(cov[y])[0]
        if len(xs) == 0:
            continue
        x_lo, x_hi = int(xs[0]), int(xs[-1])
        if x_lo > 0 and x_lo < 90:
            img[y, :x_lo] = img[y, x_lo]
            cov[y, :x_lo] = True
        if x_hi < w - 1 and (w - 1 - x_hi) < 250:
            # Mirror small patch near HUD/right corner when possible, else edge clamp
            gap = (w - 1) - x_hi
            src_start = max(x_lo, x_hi - gap + 1)
            span = x_hi - src_start + 1
            if span > 0:
                img[y, x_hi + 1 : x_hi + 1 + span] = img[y, src_start : x_hi + 1][:, :]
                cov[y, x_hi + 1 : x_hi + 1 + span] = True
            if x_hi + 1 + span < w:
                img[y, x_hi + 1 + span :] = img[y, x_hi]
                cov[y, x_hi + 1 + span :] = True
    # Fill remaining vertical uncovered holes via mirror from above/below
    for x in range(w):
        ys = np.where(cov[:, x])[0]
        if len(ys) == 0:
            continue
        y_lo, y_hi = int(ys[0]), int(ys[-1])
        if y_lo > 0:
            img[:y_lo, x] = img[y_lo, x]
            cov[:y_lo, x] = True
        if y_hi < h - 1:
            img[y_hi + 1 :, x] = img[y_hi, x]
            cov[y_hi + 1 :, x] = True


# ---------------------------------------------------------------------------
# Submap cleanup overrides (JP donor rooms + cross-submap & local tile patches)
# ---------------------------------------------------------------------------

_JP_DONOR_CACHE: dict[tuple[str, int], np.ndarray] = {}


def _get_jp_donor(cpk_name: str, submap_id: int) -> np.ndarray:
    """Render and cache a clean surviving JP standard submap as BGR uint8."""
    key = (cpk_name, int(submap_id))
    if key not in _JP_DONOR_CACHE:
        bgr, _ = vst.render_submap_reference(JP_PACK / cpk_name, JP_PACK / "map_common.cpk", int(submap_id))
        _JP_DONOR_CACHE[key] = bgr
    return _JP_DONOR_CACHE[key]


def _patch_from_donor(
    dst: np.ndarray,
    donor: np.ndarray,
    tpl_box: tuple[int, int, int, int],
    boxes: list[tuple[int, int, int, int]] | None = None,
    feather: int = 6,
    color_match: bool = True,
    min_ncc: float = 0.40,
    gain_bounds: tuple[float, float] = (0.70, 1.45),
    allow_black: bool = True,
) -> bool:
    """Align `donor` onto `dst` via `tpl_box` and feather-patch `boxes` (with optional affine color match)."""
    tx0, ty0, tx1, ty1 = tpl_box
    tpl = dst[ty0:ty1, tx0:tx1]
    if tpl.shape[0] > donor.shape[0] or tpl.shape[1] > donor.shape[1]:
        return False
    res = cv2.matchTemplate(donor, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    if mv < min_ncc:
        return False
    ox = int(loc[0] - tx0)
    oy = int(loc[1] - ty0)
    h, w = dst.shape[:2]
    dh, dw = donor.shape[:2]

    sx0, sy0 = max(0, ox), max(0, oy)
    sx1, sy1 = min(dw, ox + w), min(dh, oy + h)
    dx0, dy0 = sx0 - ox, sy0 - oy
    dx1, dy1 = sx1 - ox, sy1 - oy
    if dx1 <= dx0 or dy1 <= dy0:
        return False

    aligned = dst.copy()
    aligned_valid = np.zeros((h, w), dtype=bool)
    aligned[dy0:dy1, dx0:dx1] = donor[sy0:sy1, sx0:sx1]
    if allow_black:
        aligned_valid[dy0:dy1, dx0:dx1] = True
    else:
        aligned_valid[dy0:dy1, dx0:dx1] = (donor[sy0:sy1, sx0:sx1].max(axis=2) > 4)

    if color_match:
        shared = aligned_valid & (dst.max(axis=2) > 10)
        if int(shared.sum()) > 1000:
            ih0, ih1 = int(h * 0.15), int(h * 0.85)
            iw0, iw1 = int(w * 0.15), int(w * 0.85)
            ish = np.zeros_like(shared)
            ish[ih0:ih1, iw0:iw1] = shared[ih0:ih1, iw0:iw1]
            use_m = ish if int(ish.sum()) > 1000 else shared
            va = dst[use_m].astype(np.float32)
            vb = aligned[use_m].astype(np.float32)
            adj = aligned.astype(np.float32)
            for ci in range(3):
                ma, sa = float(va[:, ci].mean()), float(va[:, ci].std())
                mb, sb = float(vb[:, ci].mean()), float(vb[:, ci].std())
                if sb > 1.5:
                    g = float(np.clip(sa / sb, gain_bounds[0], gain_bounds[1]))
                    b = ma - g * mb
                    adj[:, :, ci] = adj[:, :, ci] * g + b
            aligned = np.clip(adj, 0, 255).astype(np.uint8)

    if boxes is None:
        boxes = [(0, 0, w, h)]
    for x0, y0, x1, y1 in boxes:
        x0c, y0c = max(0, x0), max(0, y0)
        x1c, y1c = min(w, x1), min(h, y1)
        if x1c <= x0c or y1c <= y0c:
            continue
        p_valid = aligned_valid[y0c:y1c, x0c:x1c]
        if not np.any(p_valid):
            continue
        src_p = aligned[y0c:y1c, x0c:x1c].astype(np.float32)
        dst_p = dst[y0c:y1c, x0c:x1c].astype(np.float32)
        ph, pw = y1c - y0c, x1c - x0c
        if feather > 0 and ph > 2 * feather and pw > 2 * feather:
            yy = np.minimum(np.arange(ph), np.arange(ph)[::-1])[:, None] + 1
            xx = np.minimum(np.arange(pw), np.arange(pw)[::-1])[None, :] + 1
            alpha = np.clip(np.minimum(yy, xx) / float(feather), 0.0, 1.0)
        else:
            alpha = np.ones((ph, pw), dtype=np.float32)
        alpha = np.where(p_valid, alpha, 0.0)[:, :, None]
        dst[y0c:y1c, x0c:x1c] = np.clip(src_p * alpha + dst_p * (1.0 - alpha), 0, 255).astype(np.uint8)
    return True


def _devignette_edges(img: np.ndarray, top: int = 0, bottom: int = 0, left: int = 0, right: int = 0) -> None:
    """Invert additive white flashback vignette along outer margins without erasing interior wall/pipe detail."""
    h, w = img.shape[:2]
    f = img.astype(np.float32)
    if top > 0 and top + 20 < h:
        ref_row = np.percentile(f[top : top + 24, left : w - right], 35, axis=(0, 1))
        for y in range(top):
            row_m = np.percentile(f[y, left : w - right], 35, axis=0)
            den = np.maximum(255.0 - ref_row, 20.0)
            a = float(np.clip(np.median((row_m - ref_row) / den), 0.0, 0.90))
            if a > 0.015:
                f[y] = np.clip((f[y] - 255.0 * a) / max(1.0 - a, 0.10), 0, 255)
    if bottom > 0 and bottom + 20 < h:
        ref_row = np.percentile(f[h - bottom - 24 : h - bottom, left : w - right], 35, axis=(0, 1))
        for y in range(h - bottom, h):
            row_m = np.percentile(f[y, left : w - right], 35, axis=0)
            den = np.maximum(255.0 - ref_row, 20.0)
            a = float(np.clip(np.median((row_m - ref_row) / den), 0.0, 0.90))
            if a > 0.015:
                f[y] = np.clip((f[y] - 255.0 * a) / max(1.0 - a, 0.10), 0, 255)
    if left > 0 and left + 20 < w:
        ref_col = np.percentile(f[top : h - bottom, left : left + 24], 35, axis=(0, 1))
        for x in range(left):
            col_m = np.percentile(f[top : h - bottom, x], 35, axis=0)
            den = np.maximum(255.0 - ref_col, 20.0)
            a = float(np.clip(np.median((col_m - ref_col) / den), 0.0, 0.90))
            if a > 0.015:
                f[:, x] = np.clip((f[:, x] - 255.0 * a) / max(1.0 - a, 0.10), 0, 255)
    if right > 0 and right + 20 < w:
        ref_col = np.percentile(f[top : h - bottom, w - right - 24 : w - right], 35, axis=(0, 1))
        for x in range(w - right, w):
            col_m = np.percentile(f[top : h - bottom, x], 35, axis=0)
            den = np.maximum(255.0 - ref_col, 20.0)
            a = float(np.clip(np.median((col_m - ref_col) / den), 0.0, 0.90))
            if a > 0.015:
                f[:, x] = np.clip((f[:, x] - 255.0 * a) / max(1.0 - a, 0.10), 0, 255)
    img[:] = np.clip(f, 0, 255).astype(np.uint8)


def clean_submap_world(
    canon_key: str,
    raw_bgr: np.ndarray,
    cov: np.ndarray,
    extra: dict[str, np.ndarray] | None = None,
) -> tuple[np.ndarray, str]:
    img = raw_bgr.copy()
    c = cov.copy()
    _fill_uncovered_edges(img, c)
    note = "clean_edge_fill"
    h, w = img.shape[:2]

    if canon_key == "711_hall_pool":
        _clone_rect(img, (240, 270, 500, 560), dx=0, dy=240, feather=10)
        note = "actor_paint_711_pool"
    elif canon_key == "711_hall_falls":
        # Fina (230..295, 292..408): upper head on dark rock edge, lower body on mossy ledge
        _clone_rect(img, (230, 292, 295, 348), dx=-50, dy=0, feather=6)
        _clone_rect(img, (230, 345, 295, 408), dx=60, dy=0, feather=6)
        # Lasswell (175..240, 396..522): upper on blue water edge, lower on mossy grass
        _clone_rect(img, (175, 396, 240, 468), dx=-55, dy=0, feather=6)
        _clone_rect(img, (175, 465, 240, 522), dx=0, dy=95, feather=6)
        # Rain (295..369, 420..524): clone from now-clean (220..294, 420..524) up to waterfall edge
        _clone_rect(img, (295, 420, 369, 524), dx=-75, dy=0, feather=6)
        note = "actor_paint_711_falls"
    elif canon_key == "717_volcano_entry":
        _clone_rect(img, (250, 440, 385, 658), dx=-140, dy=0, feather=10)
        note = "actor_paint_717_entry"
    elif canon_key == "717_tavern_bar":
        if _patch_from_donor(img, _get_jp_donor("142020200.cpk", 21), (80, 50, 440, 320), boxes=[(0, 0, w, h)], feather=0, color_match=False):
            note = "jp_donor_142020200_sm21"
        else:
            _clone_rect(img, (255, 365, 390, 465), dx=-90, dy=0, feather=8)
            note = "actor_paint_717_tavern"
    elif canon_key == "717_volcano_island":
        _clone_rect(img, (280, 415, 372, 540), dx=-115, dy=0, feather=8)
        _clone_rect(img, (0, 0, w, 222), dx=0, dy=224, feather=8)
        note = "actor_paint_717_island"
    elif canon_key == "717_volcano_undead":
        if extra and "volcano_island" in extra and _patch_from_donor(img, extra["volcano_island"], (75, 455, 445, 610), boxes=[(0, 0, w, h)], feather=0, color_match=True):
            note = "cross_donor_volcano_island"
        else:
            _clone_rect(img, (240, 295, 380, 790), dx=-140, dy=0, feather=10)
            note = "actor_paint_717_undead"
    elif canon_key == "717_volcano_shore":
        # Clean Lasswell's sky head + sword hilt and Rain's hair tip in sky saddle, then patch exact rock silhouette from 141010600 sm01
        _clone_rect(img, (186, 350, 232, 396), dx=0, dy=-46, feather=6)
        _clone_rect(img, (172, 378, 192, 400), dx=0, dy=-35, feather=4)
        _clone_rect(img, (295, 404, 324, 428), dx=0, dy=-35, feather=4)
        donor_sh = _get_jp_donor("141010600.cpk", 1)
        tpl = img[290:620, 360:620]
        res = cv2.matchTemplate(donor_sh, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, loc = cv2.minMaxLoc(res)
        if mv >= 0.40:
            ox, oy = int(loc[0] - 360), int(loc[1] - 290)
            sx0, sy0 = max(0, ox), max(0, oy)
            sx1, sy1 = min(donor_sh.shape[1], ox + w), min(donor_sh.shape[0], oy + h)
            dx0, dy0 = sx0 - ox, sy0 - oy
            dx1, dy1 = sx1 - ox, sy1 - oy
            aligned = img.copy()
            aligned[dy0:dy1, dx0:dx1] = donor_sh[sy0:sy1, sx0:sx1]
            va = img[430:510, 235:282].astype(np.float32)
            vb = aligned[430:510, 235:282].astype(np.float32)
            adj = aligned.astype(np.float32)
            for ci in range(3):
                ma, sa = float(va[:, :, ci].mean()), float(va[:, :, ci].std())
                mb, sb = float(vb[:, :, ci].mean()), float(vb[:, :, ci].std())
                if sb > 1.5:
                    g = float(np.clip(sa / sb, 0.70, 1.45))
                    adj[:, :, ci] = adj[:, :, ci] * g + (ma - g * mb)
            adj_u8 = np.clip(adj, 0, 255).astype(np.uint8)
            for bx0, by0, bx1, by1 in [(105, 385, 235, 526), (282, 406, 370, 526)]:
                src_p = adj_u8[by0:by1, bx0:bx1].astype(np.float32)
                dst_p = img[by0:by1, bx0:bx1].astype(np.float32)
                raw_d = aligned[by0:by1, bx0:bx1]
                # In 141010600 sm01, flat orange horizon sky has R >= 160, whereas dark cliff rock has R < 160
                rock_m = raw_d[:, :, 2] < 160
                ph, pw = by1 - by0, bx1 - bx0
                yy = np.minimum(np.arange(ph), np.arange(ph)[::-1])[:, None] + 1
                xx = np.minimum(np.arange(pw), np.arange(pw)[::-1])[None, :] + 1
                alpha = np.clip(np.minimum(yy, xx) / 6.0, 0.0, 1.0)
                alpha = np.where(rock_m, alpha, 0.0)[:, :, None]
                img[by0:by1, bx0:bx1] = np.clip(src_p * alpha + dst_p * (1.0 - alpha), 0, 255).astype(np.uint8)
            note = "jp_donor_141010600_sm01"
        else:
            _clone_rect(img, (105, 402, 170, 526), dx=-62, dy=0, feather=6)
            _clone_rect(img, (170, 402, 235, 456), dx=-65, dy=0, feather=6)
            _clone_rect(img, (284, 410, 368, 526), dx=-84, dy=0, feather=6)
            note = "actor_paint_717_shore"
    elif canon_key == "717_volcano_caldera":
        _clone_rect(img, (255, 592, 325, 698), dx=0, dy=115, feather=6)
        _clone_rect(img, (198, 502, 258, 608), dx=0, dy=195, feather=6)
        _clone_rect(img, (320, 508, 372, 555), dx=-65, dy=10, feather=6)
        _clone_rect(img, (320, 550, 388, 602), dx=0, dy=130, feather=6)
        note = "actor_paint_717_caldera"
    elif canon_key == "717_green_tube_hall":
        _clone_rect(img, (212, 335, 248, 415), dx=-50, dy=0, feather=4)
        # Mirror symmetric left pipe over bottom-right HUD corner step
        mw = 170
        img[715:, w - mw :] = cv2.flip(img[715:, :mw], 1)
        _devignette_edges(img, top=36, bottom=64, left=36, right=36)
        note = "devignette_717_green_tube"
    elif canon_key == "717_dark_cave":
        _clone_rect(img, (205, 340, 295, 472), dx=0, dy=145, feather=8)
        _clone_rect(img, (330, 335, 425, 472), dx=0, dy=150, feather=8)
        _clone_rect(img, (265, 200, 355, 326), dx=0, dy=280, feather=8)
        _clone_rect(img, (145, 550, 192, 598), dx=0, dy=-65, feather=6)
        note = "actor_paint_717_darkcave"
    elif canon_key == "717_throne_flashback":
        _devignette_edges(img, top=80, bottom=60, left=40, right=40)
        th_l = img[55:155, 85:180].copy()
        th_r = img[55:155, 340:435].copy()
        if _patch_from_donor(img, _get_jp_donor("142010300.cpk", 0), (80, 180, 440, 740), boxes=[(0, 0, w, h)], feather=0, color_match=True):
            # Feather-blend the two side thrones back in, matching their carpet border to donor carpet
            for bx0, by0, bx1, by1, th in [(85, 55, 180, 155, th_l), (340, 55, 435, 155, th_r)]:
                dst_p = img[by0:by1, bx0:bx1].astype(np.float32)
                src_p = th.astype(np.float32)
                # Match bottom 12px carpet strip brightness/color cleanly
                for ci in range(3):
                    ma, sa = float(dst_p[-12:, :, ci].mean()), float(dst_p[-12:, :, ci].std())
                    mb, sb = float(src_p[-12:, :, ci].mean()), float(src_p[-12:, :, ci].std())
                    if sb > 1.5:
                        g = float(np.clip(sa / sb, 0.75, 1.35))
                        src_p[:, :, ci] = np.clip(src_p[:, :, ci] * g + (ma - g * mb), 0, 255)
                ph, pw = by1 - by0, bx1 - bx0
                yy = np.minimum(np.arange(ph), np.arange(ph)[::-1])[:, None] + 1
                xx = np.minimum(np.arange(pw), np.arange(pw)[::-1])[None, :] + 1
                alpha = np.clip(np.minimum(yy, xx) / 10.0, 0.0, 1.0)[:, :, None]
                img[by0:by1, bx0:bx1] = np.clip(src_p * alpha + dst_p * (1.0 - alpha), 0, 255).astype(np.uint8)
            note = "jp_donor_142010300_sm00"
        else:
            _clone_rect(img, (250, 460, 390, 680), dx=0, dy=200, feather=8)
            note = "actor_paint_717_throne"
    elif canon_key == "717_guarded_stairs":
        if _patch_from_donor(img, _get_jp_donor("142010300.cpk", 17), (180, 260, 460, 740), boxes=[(220, 190, 420, 740)], feather=8, color_match=True):
            note = "jp_donor_142010300_sm17"
        else:
            _clone_rect(img, (240, 275, 400, 500), dx=0, dy=220, feather=10)
            note = "actor_paint_717_stairs"
    elif canon_key == "717_red_crystal":
        _clone_rect(img, (148, 652, 192, 724), dx=-44, dy=0, feather=5)
        _clone_rect(img, (184, 652, 210, 724), dx=26, dy=0, feather=4)
        _clone_rect(img, (148, 718, 210, 785), dx=62, dy=0, feather=5)
        # Align orange diamond grate phase cleanly from clean left half of grate
        tpl_gr = img[635:658, 312:366]
        res_gr = cv2.matchTemplate(img[635:658, 228:310], tpl_gr, cv2.TM_CCOEFF_NORMED)
        _, _, _, loc_gr = cv2.minMaxLoc(res_gr)
        dx_gr = (228 + int(loc_gr[0])) - 312
        _clone_rect(img, (308, 658, 374, 726), dx=dx_gr, dy=0, feather=4)
        _clone_rect(img, (305, 716, 376, 785), dx=-76, dy=0, feather=4)
        img[:135, :] = 0
        _clone_rect(img, (0, 130, w, 178), dx=0, dy=48, feather=4)
        note = "actor_paint_717_crystal"
    elif canon_key == "717_lava_corridor":
        if _patch_from_donor(img, _get_jp_donor("141010800.cpk", 20), (160, 140, 480, 580), boxes=[(125, 95, 515, 880)], feather=8, color_match=True):
            note = "jp_donor_141010800_sm20"
        else:
            _clone_rect(img, (205, 495, 445, 710), dx=0, dy=-150, feather=10)
            note = "actor_paint_717_corridor"
    elif canon_key == "717_lava_arch":
        _clone_rect(img, (250, 415, 385, 540), dx=-130, dy=0, feather=8)
        note = "actor_paint_717_arch"
    elif canon_key == "719_ruined_lab":
        if extra and "lab4_raw" in extra:
            _patch_from_donor(img, extra["lab4_raw"], (150, 500, 420, 700), boxes=[(70, 355, 145, 485), (310, 360, 385, 480), (285, 770, 456, 818)], feather=8, color_match=True)
        _clone_rect(img, (0, 352, 18, 488), dx=22, dy=0, feather=4)
        _devignette_edges(img, top=32, bottom=40, left=28, right=28)
        note = "cross_donor_719_lab"
    elif canon_key == "719_ruined_lab_f4":
        if extra and "lab1" in extra:
            _patch_from_donor(img, extra["lab1"], (250, 100, 440, 500), boxes=[(175, 180, 248, 298), (178, 298, 260, 415)], feather=8, color_match=True)
        if extra and "lab5_raw" in extra:
            _patch_from_donor(img, extra["lab5_raw"], (180, 50, 460, 260), boxes=[(475, 248, 548, 372)], feather=8, color_match=True)
        _devignette_edges(img, top=32, bottom=56, left=28, right=28)
        note = "cross_donor_719_lab_f4"
    elif canon_key == "719_ruined_lab_f5":
        if extra and "lab4" in extra:
            _patch_from_donor(img, extra["lab4"], (200, 100, 440, 420), boxes=[(72, 195, 142, 340), (312, 292, 388, 418), (190, 506, 268, 636)], feather=8, color_match=True)
        _devignette_edges(img, top=32, bottom=56, left=28, right=28)
        note = "cross_donor_719_lab_f5"
    elif canon_key == "719_red_carpet_south":
        if _patch_from_donor(img, _get_jp_donor("141010300.cpk", 13), (100, 120, 540, 880), boxes=[(0, 0, w, h)], feather=0, color_match=True):
            note = "jp_donor_141010300_sm13"
        else:
            _clone_rect(img, (210, 285, 440, 540), dx=0, dy=155, feather=10)
            note = "actor_paint_719_carpet_south"
    elif canon_key == "719_dark_stairs":
        if _patch_from_donor(img, _get_jp_donor("141010300.cpk", 16), (120, 120, 520, 400), boxes=[(80, 120, 560, 760)], feather=8, color_match=True):
            note = "jp_donor_141010300_sm16"
        else:
            _clone_rect(img, (215, 428, 302, 525), dx=-95, dy=0, feather=6)
            _clone_rect(img, (352, 428, 422, 532), dx=80, dy=0, feather=6)
            note = "actor_paint_719_darkstairs"
    elif canon_key == "719_rebel_briefing":
        if _patch_from_donor(img, _get_jp_donor("141020100.cpk", 5), (60, 320, 436, 760), boxes=[(0, 0, w, h)], feather=0, color_match=False):
            note = "jp_donor_141020100_sm05"
    elif canon_key == "719_red_carpet_upper":
        if _patch_from_donor(img, _get_jp_donor("141010300.cpk", 11), (80, 100, 560, 950), boxes=[(0, 0, w, h)], feather=0, color_match=True):
            note = "jp_donor_141010300_sm11"
    elif canon_key == "719_luxury_cabin":
        # Clean from bright seam-free aisle x=788..860 (no armchair shadows, no vertical pan lines)
        _clone_rect(img, (720, 500, 792, 656), dx=72, dy=0, feather=6)
        _clone_rect(img, (280, 400, 340, 535), dx=510, dy=0, feather=6)
        _clone_rect(img, (330, 400, 372, 535), dx=460, dy=0, feather=6)
        _clone_rect(img, (640, 400, 710, 535), dx=150, dy=0, feather=6)
        _clone_rect(img, (700, 400, 752, 535), dx=90, dy=0, feather=6)
        _clone_rect(img, (860, 428, 938, 598), dx=-105, dy=0, feather=6)
        _clone_rect(img, (260, 540, 282, 708), dx=30, dy=0, feather=3)
        _clone_rect(img, (440, 540, 462, 708), dx=-35, dy=0, feather=3)
        note = "actor_paint_719_cabin"
    elif canon_key == "719_imperial_dining":
        _clone_rect(img, (292, 300, 348, 424), dx=-85, dy=0, feather=6)
        _clone_rect(img, (138, 405, 218, 535), dx=85, dy=0, feather=6)
        _clone_rect(img, (408, 405, 488, 535), dx=-85, dy=0, feather=6)
        _clone_rect(img, (288, 535, 348, 658), dx=-85, dy=0, feather=6)
        note = "actor_paint_719_dining"
    elif canon_key == "719_narrow_stairs":
        if _patch_from_donor(img, _get_jp_donor("142010300.cpk", 10), (180, 120, 460, 820), boxes=[(180, 330, 460, 1080), (20, 820, 620, 1080)], feather=8, color_match=True):
            note = "jp_donor_142010300_sm10"
        else:
            _clone_rect(img, (230, 265, 415, 540), dx=0, dy=210, feather=10)
            note = "actor_paint_719_narrowstairs"
    elif canon_key == "719_magitek_tubes":
        if _patch_from_donor(img, _get_jp_donor("142010300.cpk", 1), (80, 120, 560, 560), boxes=[(0, 100, w, 640), (0, 740, w, h)], feather=8, color_match=True):
            note = "jp_donor_142010300_sm01"
        else:
            _clone_rect(img, (0, 146, w, 202), dx=0, dy=-56, feather=4)
            _clone_rect(img, (288, 230, 348, 326), dx=0, dy=330, feather=6)
            _clone_rect(img, (205, 405, 435, 520), dx=0, dy=135, feather=6)
            _clone_rect(img, (292, 1228, 358, 1332), dx=0, dy=-670, feather=6)
            _devignette_edges(img, top=0, bottom=128, left=38, right=38)
            note = "actor_paint_719_magitektubes"
    elif canon_key == "719_magitek_tubes_lower":
        if _patch_from_donor(img, _get_jp_donor("142010300.cpk", 1), (80, 150, 380, 750), boxes=[(0, 0, w, h)], feather=0, color_match=True):
            note = "jp_donor_142010300_sm01"
        else:
            _clone_rect(img, (192, 502, 258, 598), dx=0, dy=105, feather=6)
            _clone_rect(img, (198, 295, 248, 350), dx=0, dy=262, feather=5)
            _devignette_edges(img, top=32, bottom=32, left=28, right=28)
            note = "actor_paint_719_magitektubes_lower"
    elif canon_key == "719_pipe_cell":
        if _patch_from_donor(img, _get_jp_donor("142010300.cpk", 2), (160, 200, 480, 600), boxes=[(150, 300, 490, 900)], feather=8, color_match=True):
            note = "jp_donor_142010300_sm02"
        else:
            _clone_rect(img, (222, 622, 298, 728), dx=0, dy=115, feather=6)
            _clone_rect(img, (352, 622, 418, 728), dx=0, dy=115, feather=6)
            note = "actor_paint_719_pipecell"
    elif canon_key == "719_throne_room":
        if _patch_from_donor(img, _get_jp_donor("142010300.cpk", 0), (140, 560, 500, 1180), boxes=[(250, 180, 390, 340), (140, 330, 500, 1280)], feather=8, color_match=True, min_ncc=0.40):
            note = "jp_donor_142010300_sm00"
        else:
            _clone_rect(img, (170, 535, 470, 770), dx=0, dy=225, feather=10)
            _clone_rect(img, (220, 310, 425, 535), dx=0, dy=225, feather=10)
            note = "actor_paint_719_throne"

    return img, note


# ---------------------------------------------------------------------------
# CPK building + padding
# ---------------------------------------------------------------------------

def pad_and_pack_submaps(
    submap_specs: list[dict[str, Any]],
    out_cpk: Path,
    chip_prefix: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """
    submap_specs: list of {submap_id, slug, clean_bgr, ...}
    Pads each clean_bgr onto a multiple-of-58 grid with BORDER_TILES (4 tiles = 232px)
    black margin, packs into TileAtlasPacker, compiles map.bin + round-trip check,
    packs CriWare CPK, and validates TOC Sorted + ITOC bijection + non-zero alpha.
    """
    packer = mbc.TileAtlasPacker(prefix=chip_prefix, start_chip_id=20001)
    sm_docs: list[dict[str, Any]] = []
    packed_meta: list[dict[str, Any]] = []

    for spec in submap_specs:
        sm_id = int(spec["submap_id"])
        clean_bgr: np.ndarray = spec["clean_bgr"]
        ch, cw = clean_bgr.shape[:2]
        inner_tw = int(np.ceil(cw / TILE_PX))
        inner_th = int(np.ceil(ch / TILE_PX))
        tot_tw = inner_tw + 2 * BORDER_TILES
        tot_th = inner_th + 2 * BORDER_TILES
        pad_w = tot_tw * TILE_PX
        pad_h = tot_th * TILE_PX
        org_x = BORDER_TILES * TILE_PX
        org_y = BORDER_TILES * TILE_PX

        canvas_rgba = np.zeros((pad_h, pad_w, 4), dtype=np.uint8)
        canvas_rgba[:, :, 3] = 255
        clean_rgb = cv2.cvtColor(clean_bgr, cv2.COLOR_BGR2RGB)
        canvas_rgba[org_y : org_y + ch, org_x : org_x + cw, :3] = clean_rgb

        tw, th, base_cells = packer.add_canvas(canvas_rgba)
        assert tw == tot_tw and th == tot_th
        cells = tw * th
        sm_docs.append(
            {
                "map_id": sm_id,
                "name_id": 120002 + 2 * sm_id,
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
            }
        )
        packed_meta.append(
            {
                "submap_id": sm_id,
                "slug": spec["slug"],
                "tiles_w": tw,
                "tiles_h": th,
                "world_w": pad_w,
                "world_h": pad_h,
                "content_origin_world": [org_x, org_y],
                "content_size_world": [cw, ch],
                "padded_canvas_bgr": canvas_rgba[:, :, :3][:, :, ::-1].copy(),
            }
        )

    chips, chip_pngs = packer.export_sheets()
    # Assert zero transparent/zero-alpha failure
    chip_sheet_meta = []
    for fn, png_bytes in sorted(chip_pngs.items()):
        arr = np.array(Image.open(ebc._io_bytes(png_bytes) if hasattr(ebc, "_io_bytes") else __import__("io").BytesIO(png_bytes)).convert("RGBA"))
        nz_alpha = int(np.count_nonzero(arr[:, :, 3]))
        assert nz_alpha > 0, f"Empty alpha in chip sheet {fn}"
        chip_sheet_meta.append({"file": fn, "shape": [int(arr.shape[0]), int(arr.shape[1])], "nonzero_alpha_px": nz_alpha})

    doc = {
        "version": mbc.DEFAULT_VERSION,
        "start_map": 0,
        "start_x": BORDER_TILES + 2,
        "start_y": BORDER_TILES + 2,
        "start_dir": 2,
        "unk_h": 0,
        "chips": chips,
        "bgms": list(mbc.DEFAULT_BGMS),
        "submaps": sm_docs,
    }
    map_bin = mbc.compile_map_bin(doc)
    rt = mbc.parse_map_bin(map_bin)
    assert len(rt["submaps"]) == len(sm_docs), "map.bin round-trip submap count mismatch"
    assert len(rt["chips"]) == len(chips), "map.bin round-trip chip count mismatch"

    total_entries = 3 + len(chip_pngs)
    tmpl = mbc._find_map_template_cpk(total_entries, JP_PACK)
    if out_cpk.exists():
        out_cpk.unlink()
    mbc.pack_map_cpk(
        out_cpk,
        map_bin=map_bin,
        chip_pngs=chip_pngs,
        map_text=mbc.DEFAULT_MAP_TEXT,
        map_teller=mbc.DEFAULT_MAP_TELLER,
        template_cpk=tmpl,
    )

    # CriWare Sorted=1 & TOC/ITOC bijection verification
    toc_sorted = bool(ebc.verify_cpk_toc_sorted(out_cpk))
    assert toc_sorted, f"CriWare TOC Sorted != 1 for {out_cpk}"
    raw_cpk = out_cpk.read_bytes()
    hdr_utf, _, _ = ebc._cpk_inplace._table(raw_cpk, 0)
    hdr_row = hdr_utf.row(0)
    assert int(hdr_row["Sorted"]) == 1, f"Header Sorted != 1 for {out_cpk}"
    toc_utf, _, _ = ebc._cpk_inplace._table(raw_cpk, int(hdr_row["TocOffset"]))
    itoc_utf, _, _ = ebc._cpk_inplace._table(raw_cpk, int(hdr_row["ItocOffset"]))
    toc_ids = {int(toc_utf.row(i)["ID"]) for i in range(toc_utf.row_count)}
    itoc_ids = {int(itoc_utf.row(i)["ID"]) for i in range(itoc_utf.row_count)}
    itoc_bijection = (
        len(toc_ids) == toc_utf.row_count == itoc_utf.row_count == total_entries
        and toc_ids == itoc_ids
    )
    assert itoc_bijection, f"ITOC/TOC bijection failed for {out_cpk}: toc={toc_utf.row_count} itoc={itoc_utf.row_count} expected={total_entries}"

    cpk_info = {
        "path": str(out_cpk.relative_to(ROOT)).replace("\\", "/"),
        "size_bytes": out_cpk.stat().st_size,
        "chip_prefix": chip_prefix,
        "unique_tile_count": len(packer._tile_to_loc),
        "mapchip_sheet_count": len(chip_pngs),
        "chip_sheets": chip_sheet_meta,
        "template_cpk": tmpl.name,
        "cpk_toc_sorted": toc_sorted,
        "cpk_itoc_bijection": itoc_bijection,
        "submap_count": len(sm_docs),
    }
    return cpk_info, packed_meta


# ---------------------------------------------------------------------------
# Evaluation metrics (NCC & SSIM against source video frames)
# ---------------------------------------------------------------------------

def _masked_ssim(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
    ag = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY).astype(np.float64)
    bg = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY).astype(np.float64)
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    mu_a = cv2.GaussianBlur(ag, (11, 11), 1.5)
    mu_b = cv2.GaussianBlur(bg, (11, 11), 1.5)
    mu_aa = cv2.GaussianBlur(ag * ag, (11, 11), 1.5) - mu_a * mu_a
    mu_bb = cv2.GaussianBlur(bg * bg, (11, 11), 1.5) - mu_b * mu_b
    mu_ab = cv2.GaussianBlur(ag * bg, (11, 11), 1.5) - mu_a * mu_b
    num = (2 * mu_a * mu_b + c1) * (2 * mu_ab + c2)
    den = (mu_a * mu_a + mu_b * mu_b + c1) * (np.maximum(mu_aa, 0) + np.maximum(mu_bb, 0) + c2)
    ssim_map = num / np.maximum(den, 1e-8)
    m = mask.copy()
    m[:6, :] = False; m[-6:, :] = False; m[:, :6] = False; m[:, -6:] = False
    if not np.any(m):
        return 0.0
    return float(ssim_map[m].mean())


def eval_bg_metrics(
    ren_bgr: np.ndarray,
    ref_world_bgr: np.ndarray,
    w_dlg_y: int,
    is_nd: bool,
    is_vignette: bool = False,
    tone_match: bool = False,
    content_box: tuple[int, int, int, int] | None = None,
    tpl_y0: int | None = None,
) -> tuple[dict[str, float], np.ndarray, tuple[int, int]]:
    """
    Matches `ref_world_bgr` (W_FR_W x w_h) inside `ren_bgr`, aligns cleanly,
    masks HUD + top dialogue (if not nd) + vignette (if flashback) + outer 4-tile black padding,
    and computes both raw full-viewport NCC/SSIM and actor-excluded bg_ncc/bg_ssim.
    """
    rh, rw = ren_bgr.shape[:2]
    fh, fw = ref_world_bgr.shape[:2]

    y0 = tpl_y0 if tpl_y0 is not None else max(w_dlg_y + 40, 240)
    y1 = fh - 160
    x0 = 112 if is_vignette else 64
    x1 = fw - (112 if is_vignette else 64)
    tpl = ref_world_bgr[y0:y1, x0:x1]

    if content_box is not None:
        bx, by, bw, bh = content_box
        search_img = ren_bgr[by : by + bh, bx : bx + bw]
        base_x, base_y = bx, by
    else:
        search_img = ren_bgr
        base_x, base_y = 0, 0
    sh, sw = search_img.shape[:2]

    pad_t = max(0, (tpl.shape[0] + 16) - sh)
    pad_l = max(0, (tpl.shape[1] + 16) - sw)
    if pad_t > 0 or pad_l > 0:
        ren_s = cv2.copyMakeBorder(search_img, pad_t // 2, pad_t - pad_t // 2, pad_l // 2, pad_l - pad_l // 2, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    else:
        ren_s = search_img
    res = cv2.matchTemplate(ren_s, tpl, cv2.TM_CCOEFF_NORMED)
    _, _, _, loc = cv2.minMaxLoc(res)
    ox = int(base_x + loc[0] - x0 - (pad_l // 2))
    oy = int(base_y + loc[1] - y0 - (pad_t // 2))

    view = np.zeros_like(ref_world_bgr)
    in_b = np.zeros((fh, fw), dtype=bool)
    sx0, sy0 = max(0, ox), max(0, oy)
    sx1, sy1 = min(rw, ox + fw), min(rh, oy + fh)
    if sx1 > sx0 and sy1 > sy0:
        dx0, dy0 = sx0 - ox, sy0 - oy
        dx1, dy1 = sx1 - ox, sy1 - oy
        view[dy0:dy1, dx0:dx1] = ren_bgr[sy0:sy1, sx0:sx1]
        if content_box is not None:
            bx, by, bw, bh = content_box
            cx0, cy0 = max(sx0, bx), max(sy0, by)
            cx1, cy1 = min(sx1, bx + bw), min(sy1, by + bh)
            if cx1 > cx0 and cy1 > cy0:
                in_b[cy0 - oy : cy1 - oy, cx0 - ox : cx1 - ox] = True
        else:
            in_b[dy0:dy1, dx0:dx1] = True

    vm = in_b.copy()
    if not is_nd:
        vm[: w_dlg_y + 14, :] = False
    vm[fh - 115 :, fw - 235 :] = False
    if is_vignette:
        vm[:108, :] = False; vm[-115:, :] = False; vm[:, :108] = False; vm[:, -108:] = False
    else:
        vm[:4, :] = False; vm[-4:, :] = False
    nonblk = (view.max(axis=2) > 4) | (ref_world_bgr.max(axis=2) > 4)
    vm &= nonblk

    ref_eval = ref_world_bgr.copy()
    if tone_match and np.any(vm):
        va = view[vm].astype(np.float32)
        rb = ref_eval[vm].astype(np.float32)
        adj = ref_eval.astype(np.float32)
        for ci in range(3):
            ma, sa = float(va[:, ci].mean()), float(va[:, ci].std())
            mb, sb = float(rb[:, ci].mean()), float(rb[:, ci].std())
            if sb > 1.0:
                adj[:, :, ci] = (adj[:, :, ci] - mb) * (sa / sb) + ma
        ref_eval = np.clip(adj, 0, 255).astype(np.uint8)

    def _ncc(a: np.ndarray, b: np.ndarray, m: np.ndarray) -> float:
        if not np.any(m):
            return 0.0
        va = a[m].astype(np.float64)
        vb = b[m].astype(np.float64)
        va -= va.mean()
        vb -= vb.mean()
        den = float(np.sqrt((va * va).sum() * (vb * vb).sum()))
        return float((va * vb).sum() / den) if den > 1e-8 else 0.0

    full_ncc = _ncc(view, ref_eval, vm)
    full_ssim = _masked_ssim(view, ref_eval, vm)

    # Actor/FX mask: outlier pixels (> 38 abs diff) up to 16% of valid pixels
    diff = np.abs(view.astype(np.int16) - ref_eval.astype(np.int16)).max(axis=2)
    outlier = (diff > 38) & vm
    frac_out = float(outlier.sum()) / max(1, int(vm.sum()))
    if frac_out <= 0.16:
        k3 = np.ones((5, 5), np.uint8)
        bg_mask = vm & (cv2.dilate(outlier.astype(np.uint8), k3) == 0)
    else:
        bg_mask = vm
    bg_ncc = _ncc(view, ref_eval, bg_mask)
    bg_ssim = _masked_ssim(view, ref_eval, bg_mask)

    return {
        "bg_ncc": round(bg_ncc, 4),
        "bg_ssim": round(bg_ssim, 4),
        "full_ncc": round(full_ncc, 4),
        "full_ssim": round(full_ssim, 4),
        "actor_outlier_frac": round(frac_out, 4),
    }, view, (ox, oy)


# ---------------------------------------------------------------------------
# Proof sheet composer: [Orig Video | Recon Tile Render | Full Map]
# ---------------------------------------------------------------------------

def build_proof_sheet(rows: list[tuple[str, np.ndarray, np.ndarray, np.ndarray, str]], title: str) -> np.ndarray:
    col_w = 420
    row_h = 460
    pad = 16
    hdr_h = 56
    W = pad * 4 + col_w * 3
    H = hdr_h + len(rows) * (row_h + pad) + pad
    sheet = np.full((H, W, 3), 24, dtype=np.uint8)
    cv2.putText(sheet, title, (pad, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (230, 240, 255), 2)

    def _fit(im: np.ndarray, bw: int, bh: int) -> np.ndarray:
        ih, iw = im.shape[:2]
        sc = min(bw / max(1, iw), bh / max(1, ih))
        nw, nh = max(1, int(round(iw * sc))), max(1, int(round(ih * sc)))
        rs = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_AREA if sc < 1 else cv2.INTER_LINEAR)
        box = np.zeros((bh, bw, 3), dtype=np.uint8)
        ox = (bw - nw) // 2
        oy = (bh - nh) // 2
        box[oy : oy + nh, ox : ox + nw] = rs
        return box

    for i, (label, orig, view, full_map, mtxt) in enumerate(rows):
        y0 = hdr_h + i * (row_h + pad)
        cv2.putText(sheet, f"{label}  |  {mtxt}", (pad, y0 + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.56, (160, 235, 255), 1)
        sub_h = row_h - 32
        p1 = _fit(orig, col_w, sub_h)
        p2 = _fit(view, col_w, sub_h)
        p3 = _fit(full_map, col_w, sub_h)
        for ci, (pane, cap) in enumerate([(p1, "Orig Video"), (p2, "Recon Tile Render"), (p3, "Full Map (Padded)")]):
            x0 = pad + ci * (col_w + pad)
            sheet[y0 + 30 : y0 + 30 + sub_h, x0 : x0 + col_w] = pane
            cv2.putText(sheet, cap, (x0 + 8, y0 + 50), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 180), 1)
    return sheet


# ---------------------------------------------------------------------------
# Verify standard 711 + build 711 / 717 / 719
# ---------------------------------------------------------------------------

def decode_single_world(vid_meta: dict[str, Any], t_sec: float) -> tuple[np.ndarray, int, int]:
    frs, _, w_h, w_dlg_y = decode_world_frames(vid_meta, max(0.0, t_sec - 0.1), t_sec + 0.15, fps=6.0)
    return frs[len(frs) // 2], w_h, w_dlg_y


def _load_oow(area_id: str) -> int:
    s = json.loads((ROOT / f"build/out/story_reconstruct/{area_id}/events_30fps/summary.json").read_text(encoding="utf-8"))
    return int(s["oow_violations"])


def build_area_711(wiring: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    t0_area = time.time()
    idx = load_area_index("711")
    vmeta = idx["videos"]["jp_full_ZRwLoZxZmL0.mp4"]

    # 1) Verify surviving 711010100.cpk scenes using vst.render_submap_reference (includes map_common.cpk props/layers)
    std_matches: list[dict[str, Any]] = []
    std_specs = [
        ("397110101_g1", 33.8, 7, None),
        ("397110101_g2", 58.4, 38, None),
        ("397110101_g3", 125.0, 7, None),
        ("397110201_g0", 198.2, 39, None),
        ("397110201_g1", 234.0, 9, None),
        ("397110301_g0", 238.0, 18, 420),
        ("397110401_g0", 331.0, 29, None),
        ("397110501_g0", 372.4, 37, None),
    ]
    std_renders: dict[int, np.ndarray] = {}
    common_cpk = JP_PACK / "map_common.cpk"
    for label, t_ref, sm_id, tpl_y0 in std_specs:
        if sm_id not in std_renders:
            std_renders[sm_id], _ = vst.render_submap_reference(STD_711_CPK, common_cpk, sm_id)
        ref_w, _, w_dlg_y = decode_single_world(vmeta, t_ref)
        is_nd = not _is_top_dlg_candidate(ref_w, w_dlg_y)
        is_vig = _has_white_vignette(ref_w)
        m, _, _ = eval_bg_metrics(std_renders[sm_id], ref_w, w_dlg_y, is_nd=is_nd, is_vignette=is_vig, tone_match=is_vig, tpl_y0=tpl_y0)
        std_matches.append({"segment": label, "t_ref": t_ref, "std_cpk": "711010100.cpk", "std_submap_id": sm_id, **m})

    # 2) Build custom 29711900.cpk (Hall of Memories pool/falls + lossless sm07/sm38 from 711010100.cpk)
    p_pool_a = stitch_interval(vmeta, 2.3, 31.8, fps=6.0, lock_x=True)
    p_pool_b = stitch_interval(vmeta, 36.3, 43.2, fps=6.0, lock_x=True)
    raw_pool, cov_pool, align_pool = merge_canvases([p_pool_a, p_pool_b], anchor_idx=0)
    raw_pool, cov_pool = crop_to_cov(raw_pool, cov_pool)
    clean_pool, note_pool = clean_submap_world("711_hall_pool", raw_pool, cov_pool)

    p_falls = stitch_interval(vmeta, 115.6, 120.2, fps=6.0, lock_x=True)
    raw_falls, cov_falls = crop_to_cov(p_falls[0], p_falls[1])
    clean_falls, note_falls = clean_submap_world("711_hall_falls", raw_falls, cov_falls)

    submap_specs = [
        {"submap_id": 0, "slug": "hall_of_memories_pool", "clean_bgr": clean_pool, "align_info": align_pool, "note": note_pool, "t_ref": 10.0},
        {"submap_id": 1, "slug": "hall_of_memories_falls", "clean_bgr": clean_falls, "align_info": [p_falls[2]], "note": note_falls, "t_ref": 117.0},
        {"submap_id": 2, "slug": "water_cave_portal_std", "clean_bgr": std_renders[7], "align_info": [{"source": "711010100.cpk sm07"}], "note": "lossless_std_copy", "t_ref": 125.0},
        {"submap_id": 3, "slug": "amour_town_bridge_std", "clean_bgr": std_renders[38], "align_info": [{"source": "711010100.cpk sm38"}], "note": "lossless_std_copy", "t_ref": 58.4},
    ]

    out_cpk = out_dir / "29711900.cpk"
    cpk_info, packed_meta = pad_and_pack_submaps(submap_specs, out_cpk, "c711_mc")

    proof_rows = []
    submap_reports = []
    nccs, ssims = [], []
    for spec, pmeta in zip(submap_specs, packed_meta):
        sm_id = spec["submap_id"]
        ren_rgba, _, _ = render_mbc_submap(out_cpk, None, sm_id)
        ren_bgr = cv2.cvtColor(ren_rgba[:, :, :3], cv2.COLOR_RGB2BGR)
        ref_w, _, w_dlg_y = decode_single_world(vmeta, spec["t_ref"])
        is_nd = not _is_top_dlg_candidate(ref_w, w_dlg_y)
        is_vig = _has_white_vignette(ref_w)
        cbox = (pmeta["content_origin_world"][0], pmeta["content_origin_world"][1], pmeta["content_size_world"][0], pmeta["content_size_world"][1])
        metrics, view, offset = eval_bg_metrics(ren_bgr, ref_w, w_dlg_y, is_nd=is_nd, is_vignette=is_vig, tone_match=is_vig, content_box=cbox)
        nccs.append(metrics["bg_ncc"]); ssims.append(metrics["bg_ssim"])
        mtxt = f"bg_ncc={metrics['bg_ncc']:.4f} full_ncc={metrics['full_ncc']:.4f} ssim={metrics['bg_ssim']:.4f}"
        proof_rows.append((f"29711900 sm{sm_id:02d} {spec['slug']}", ref_w, view, pmeta["padded_canvas_bgr"], mtxt))
        submap_reports.append({
            "submap_id": sm_id,
            "slug": spec["slug"],
            "tiles_w": pmeta["tiles_w"],
            "tiles_h": pmeta["tiles_h"],
            "world_w": pmeta["world_w"],
            "world_h": pmeta["world_h"],
            "content_origin_world": pmeta["content_origin_world"],
            "content_size_world": pmeta["content_size_world"],
            "align_info": spec["align_info"],
            "note": spec["note"],
            "verify": {"t_ref": spec["t_ref"], "offset": list(offset), **metrics},
        })

    cpk_info["median_bg_ncc"] = round(float(np.median(nccs)), 4)
    cpk_info["median_bg_ssim"] = round(float(np.median(ssims)), 4)
    cpk_info["min_bg_ncc"] = round(float(min(nccs)), 4)
    cpk_info["min_bg_ssim"] = round(float(min(ssims)), 4)

    proof_img = build_proof_sheet(proof_rows, f"Area 711 (29711900.cpk, prefix=c711_mc_) | median_bg_ncc={cpk_info['median_bg_ncc']:.4f}")
    _atomic_write_png(out_dir / "custom_map_proof_sheet.png", proof_img)

    summary = {
        "schema_version": "1.0",
        "area_id": "711",
        "area_name_ko": "기억의 회랑",
        "area_name_jp": "記憶の回廊",
        "custom_cpks": [cpk_info],
        "surviving_standard_map_verification": {"cpk": "711010100.cpk", "matches": std_matches},
        "scene_map_overrides_required": {"397110101.cpk": "29711900.cpk"},
        "submaps": submap_reports,
        "events_30fps_oow_violations": _load_oow("711"),
        "elapsed_sec": round(time.time() - t0_area, 2),
    }
    _atomic_write_json(out_dir / "map_build_summary.json", summary)
    return summary


def build_area_717(wiring: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    t0_area = time.time()
    idx = load_area_index("717")
    vmeta = idx["videos"]["jp_full_3k8lOK2mzro.mp4"]

    # Render surviving 141020100.cpk sm00 via vst.render_submap_reference
    bgr_141, _ = vst.render_submap_reference(STD_141_CPK, JP_PACK / "map_common.cpk", 0)

    # Canonical clean submaps
    # Floor 1 (397170101)
    p_1a = stitch_interval(vmeta, 8.8, 21.4, fps=6.0)
    c_1a, cv_1a = crop_to_cov(*p_1a[:2]); cl_1a, n_1a = clean_submap_world("717_volcano_entry", c_1a, cv_1a)

    p_1tav = stitch_interval(vmeta, 25.4, 49.5, fps=6.0, force_vignette=True)
    c_1tav, cv_1tav = crop_to_cov(*p_1tav[:2]); cl_1tav, n_1tav = clean_submap_world("717_tavern_bar", c_1tav, cv_1tav)

    p_1isl = stitch_interval(vmeta, 62.4, 64.5, fps=6.0, lock_x=True)
    c_1isl, cv_1isl = crop_to_cov(*p_1isl[:2]); cl_1isl, n_1isl = clean_submap_world("717_volcano_island", c_1isl, cv_1isl)

    p_1und = stitch_interval(vmeta, 50.4, 61.2, fps=6.0, force_vignette=True)
    c_1und, cv_1und = crop_to_cov(*p_1und[:2]); cl_1und, n_1und = clean_submap_world("717_volcano_undead", c_1und, cv_1und, extra={"volcano_island": cl_1isl})

    p_1sho = stitch_interval(vmeta, 65.8, 80.0, fps=6.0, lock_x=True)
    c_1sho, cv_1sho = crop_to_cov(*p_1sho[:2]); cl_1sho, n_1sho = clean_submap_world("717_volcano_shore", c_1sho, cv_1sho)

    p_1cal = stitch_interval(vmeta, 80.8, 105.4, fps=8.0, lock_x=True, search_margin=110)
    c_1cal, cv_1cal = crop_to_cov(*p_1cal[:2]); cl_1cal, n_1cal = clean_submap_world("717_volcano_caldera", c_1cal, cv_1cal)

    # Floor 2 (397170201)
    p_2tub = stitch_interval(vmeta, 109.5, 205.8, fps=6.0, lock_y=True, force_vignette=True, vig_crop=88)
    c_2tub, cv_2tub = crop_to_cov(*p_2tub[:2]); cl_2tub, n_2tub = clean_submap_world("717_green_tube_hall", c_2tub, cv_2tub)

    p_2d1 = stitch_interval(vmeta, 208.9, 212.5, fps=6.0, lock_x=True)
    p_2d2 = stitch_interval(vmeta, 213.1, 219.6, fps=6.0, lock_x=True)
    p_2d3 = stitch_interval(vmeta, 220.2, 221.7, fps=6.0, lock_x=True)
    raw_2d, cov_2d, al_2d = merge_canvases([p_2d1, p_2d2, p_2d3], anchor_idx=0)
    raw_2d, cov_2d = crop_to_cov(raw_2d, cov_2d); cl_2d, n_2d = clean_submap_world("717_dark_cave", raw_2d, cov_2d)

    # Floor 3 (397170301)
    p_3thr = stitch_interval(vmeta, 224.5, 261.4, fps=6.0, lock_x=True, force_vignette=True)
    c_3thr, cv_3thr = crop_to_cov(*p_3thr[:2]); cl_3thr, n_3thr = clean_submap_world("717_throne_flashback", c_3thr, cv_3thr)

    p_3st = stitch_interval(vmeta, 263.0, 269.6, fps=6.0, lock_x=True)
    c_3st, cv_3st = crop_to_cov(*p_3st[:2]); cl_3st, n_3st = clean_submap_world("717_guarded_stairs", c_3st, cv_3st)

    # Floor 4 & 5 shared Red Crystal chamber + Floor 4 corridors + Floor 5 crate storage
    p_crys_a = stitch_interval(vmeta, 273.0, 303.2, fps=6.0, lock_x=True)
    p_crys_b = stitch_interval(vmeta, 389.8, 405.4, fps=6.0, lock_x=True)
    raw_crys, cov_crys, al_crys = merge_canvases([p_crys_a, p_crys_b], anchor_idx=0)
    raw_crys, cov_crys = crop_to_cov(raw_crys, cov_crys); cl_crys, n_crys = clean_submap_world("717_red_crystal", raw_crys, cov_crys)

    p_4cor = stitch_interval(vmeta, 305.0, 311.6, fps=6.0, lock_x=True)
    c_4cor, cv_4cor = crop_to_cov(*p_4cor[:2]); cl_4cor, n_4cor = clean_submap_world("717_lava_corridor", c_4cor, cv_4cor)

    p_4arc = stitch_interval(vmeta, 312.14, 312.34, fps=12.0, lock_x=True)
    c_4arc, cv_4arc = crop_to_cov(*p_4arc[:2]); cl_4arc, n_4arc = clean_submap_world("717_lava_arch", c_4arc, cv_4arc)

    floor_plans = [
        (1, "29717100.cpk", "c717_mc_f1", [
            {"submap_id": 0, "slug": "volcano_entry_ridge", "clean_bgr": cl_1a, "align_info": [p_1a[2]], "note": n_1a, "t_ref": 14.0},
            {"submap_id": 1, "slug": "tavern_inn_bar", "clean_bgr": cl_1tav, "align_info": [p_1tav[2]], "note": n_1tav, "t_ref": 44.0},
            {"submap_id": 2, "slug": "volcano_undead_trail", "clean_bgr": cl_1und, "align_info": [p_1und[2]], "note": n_1und, "t_ref": 52.0},
            {"submap_id": 3, "slug": "volcano_island_ledge", "clean_bgr": cl_1isl, "align_info": [p_1isl[2]], "note": n_1isl, "t_ref": 64.0},
            {"submap_id": 4, "slug": "volcano_lava_shore", "clean_bgr": cl_1sho, "align_info": [p_1sho[2]], "note": n_1sho, "t_ref": 67.0},
            {"submap_id": 5, "slug": "volcano_caldera_falls", "clean_bgr": cl_1cal, "align_info": [p_1cal[2]], "note": n_1cal, "t_ref": 96.5},
        ]),
        (2, "29717200.cpk", "c717_mc_f2", [
            {"submap_id": 0, "slug": "magitek_green_tube_hall", "clean_bgr": cl_2tub, "align_info": [p_2tub[2]], "note": n_2tub, "t_ref": 120.0},
            {"submap_id": 1, "slug": "dark_cave_pillar_entrance", "clean_bgr": cl_2d, "align_info": al_2d, "note": n_2d, "t_ref": 215.0},
        ]),
        (3, "29717300.cpk", "c717_mc_f3", [
            {"submap_id": 0, "slug": "zoldaad_throne_room", "clean_bgr": cl_3thr, "align_info": [p_3thr[2]], "note": n_3thr, "t_ref": 235.0},
            {"submap_id": 1, "slug": "castle_guarded_staircase", "clean_bgr": cl_3st, "align_info": [p_3st[2]], "note": n_3st, "t_ref": 266.0},
        ]),
        (4, "29717400.cpk", "c717_mc_f4", [
            {"submap_id": 0, "slug": "red_crystal_magitek_chamber", "clean_bgr": cl_crys, "align_info": al_crys, "note": n_crys, "t_ref": 280.0},
            {"submap_id": 1, "slug": "lava_castle_corridor", "clean_bgr": cl_4cor, "align_info": [p_4cor[2]], "note": n_4cor, "t_ref": 309.5},
            {"submap_id": 2, "slug": "lava_arch_corridor", "clean_bgr": cl_4arc, "align_info": [p_4arc[2]], "note": n_4arc, "t_ref": 312.2},
        ]),
        (5, "29717500.cpk", "c717_mc_f5", [
            {"submap_id": 0, "slug": "zoldaad_crate_storage_std", "clean_bgr": bgr_141, "align_info": [{"source": "141020100.cpk sm00"}], "note": "lossless_std_copy", "t_ref": 330.0},
            {"submap_id": 1, "slug": "red_crystal_magitek_chamber", "clean_bgr": cl_crys, "align_info": al_crys, "note": n_crys, "t_ref": 395.0},
        ]),
    ]

    cpk_infos = []
    submap_reports = []
    proof_rows = []
    all_nccs, all_ssims = [], []

    for floor_idx, cpk_name, prefix, specs in floor_plans:
        out_cpk = out_dir / cpk_name
        cpk_info, packed_meta = pad_and_pack_submaps(specs, out_cpk, prefix)
        f_nccs, f_ssims = [], []
        for spec, pmeta in zip(specs, packed_meta):
            sm_id = spec["submap_id"]
            ren_rgba, _, _ = render_mbc_submap(out_cpk, None, sm_id)
            ren_bgr = cv2.cvtColor(ren_rgba[:, :, :3], cv2.COLOR_RGB2BGR)
            ref_w, _, w_dlg_y = decode_single_world(vmeta, spec["t_ref"])
            is_nd = not _is_top_dlg_candidate(ref_w, w_dlg_y)
            is_vig = _has_white_vignette(ref_w)
            cbox = (pmeta["content_origin_world"][0], pmeta["content_origin_world"][1], pmeta["content_size_world"][0], pmeta["content_size_world"][1])
            metrics, view, offset = eval_bg_metrics(ren_bgr, ref_w, w_dlg_y, is_nd=is_nd, is_vignette=is_vig, tone_match=is_vig, content_box=cbox)
            f_nccs.append(metrics["bg_ncc"]); f_ssims.append(metrics["bg_ssim"])
            all_nccs.append(metrics["bg_ncc"]); all_ssims.append(metrics["bg_ssim"])
            mtxt = f"bg_ncc={metrics['bg_ncc']:.4f} full_ncc={metrics['full_ncc']:.4f} ssim={metrics['bg_ssim']:.4f}"
            proof_rows.append((f"{cpk_name} sm{sm_id:02d} {spec['slug']}", ref_w, view, pmeta["padded_canvas_bgr"], mtxt))
            submap_reports.append({
                "cpk": cpk_name,
                "floor": floor_idx,
                "submap_id": sm_id,
                "slug": spec["slug"],
                "tiles_w": pmeta["tiles_w"],
                "tiles_h": pmeta["tiles_h"],
                "world_w": pmeta["world_w"],
                "world_h": pmeta["world_h"],
                "content_origin_world": pmeta["content_origin_world"],
                "content_size_world": pmeta["content_size_world"],
                "align_info": spec["align_info"],
                "note": spec["note"],
                "verify": {"t_ref": spec["t_ref"], "offset": list(offset), **metrics},
            })
        cpk_info["floor"] = floor_idx
        cpk_info["median_bg_ncc"] = round(float(np.median(f_nccs)), 4)
        cpk_info["median_bg_ssim"] = round(float(np.median(f_ssims)), 4)
        cpk_info["min_bg_ncc"] = round(float(min(f_nccs)), 4)
        cpk_info["min_bg_ssim"] = round(float(min(f_ssims)), 4)
        cpk_infos.append(cpk_info)

    med_all = round(float(np.median(all_nccs)), 4)
    proof_img = build_proof_sheet(proof_rows, f"Area 717 (29717100..29717500.cpk, prefix=c717_mc_f*) | overall median_bg_ncc={med_all:.4f}")
    _atomic_write_png(out_dir / "custom_map_proof_sheet.png", proof_img)

    summary = {
        "schema_version": "1.0",
        "area_id": "717",
        "area_name_ko": "제국의 그늘",
        "area_name_jp": "帝国の翳り",
        "custom_cpks": cpk_infos,
        "overall_median_bg_ncc": med_all,
        "overall_median_bg_ssim": round(float(np.median(all_ssims)), 4),
        "overall_min_bg_ncc": round(float(min(all_nccs)), 4),
        "overall_min_bg_ssim": round(float(min(all_ssims)), 4),
        "surviving_standard_map_verification": {"cpk": "141020100.cpk", "matched_floor": 5, "slug": "zoldaad_crate_storage_std"},
        "submaps": submap_reports,
        "events_30fps_oow_violations": _load_oow("717"),
        "elapsed_sec": round(time.time() - t0_area, 2),
    }
    _atomic_write_json(out_dir / "map_build_summary.json", summary)
    return summary


def build_area_719(wiring: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    t0_area = time.time()
    idx = load_area_index("719")
    vmeta = idx["videos"]["jp_full_t7RjeOkwd3Y.mp4"]

    # Build canonical cross-scene shared rooms (clean separation where layout/tone differs!)
    # 1a/1b/1c) zoldaad_ruined_lab (901_g0) + f4 (904_g1) + f5 (905_g0) cross-cleaned cleanly
    p_lab1 = stitch_interval(vmeta, 20.4, 37.5, fps=6.0, force_vignette=True, vig_crop=92)
    c_lab, cv_lab = crop_to_cov(*p_lab1[:2])

    p_lab4 = stitch_interval(vmeta, 369.2, 425.4, fps=6.0, lock_y=True, force_vignette=True, vig_crop=92, search_margin=100)
    c_lab4, cv_lab4 = crop_to_cov(*p_lab4[:2])
    c_lab4_filled = c_lab4.copy()
    _fill_uncovered_edges(c_lab4_filled, cv_lab4.copy())

    p_lab5 = stitch_interval(vmeta, 438.0, 474.4, fps=6.0, lock_y=True, force_vignette=True, vig_crop=92, search_margin=100)
    c_lab5, cv_lab5 = crop_to_cov(*p_lab5[:2])
    c_lab5_filled = c_lab5.copy()
    _fill_uncovered_edges(c_lab5_filled, cv_lab5.copy())

    cl_lab, n_lab = clean_submap_world("719_ruined_lab", c_lab, cv_lab, extra={"lab4_raw": c_lab4_filled})
    cl_lab4, n_lab4 = clean_submap_world("719_ruined_lab_f4", c_lab4, cv_lab4, extra={"lab1": cl_lab, "lab5_raw": c_lab5_filled})
    cl_lab5, n_lab5 = clean_submap_world("719_ruined_lab_f5", c_lab5, cv_lab5, extra={"lab1": cl_lab, "lab4": cl_lab4})

    # 2a/2b) red_carpet_south_hall (901_g1) and red_carpet_upper_hall (902_g1)
    p_rc1 = stitch_interval(vmeta, 40.0, 56.3, fps=6.0)
    c_rc1, cv_rc1 = crop_to_cov(*p_rc1[:2]); cl_rc1, n_rc1 = clean_submap_world("719_red_carpet_south", c_rc1, cv_rc1)

    p_rc2 = stitch_interval(vmeta, 125.3, 148.2, fps=6.0)
    c_rc2, cv_rc2 = crop_to_cov(*p_rc2[:2]); cl_rc2, n_rc2 = clean_submap_world("719_red_carpet_upper", c_rc2, cv_rc2)

    # 3) dark_stone_stairs_hall (901_g2, non-vignette)
    p_ds = stitch_interval(vmeta, 57.2, 65.9, fps=6.0)
    c_ds, cv_ds = crop_to_cov(*p_ds[:2]); cl_ds, n_ds = clean_submap_world("719_dark_stairs", c_ds, cv_ds)

    # 4) rebel_briefing_table_room (902_g0, flashback vignette + vertical pan -333)
    p_reb = stitch_interval(vmeta, 67.5, 124.2, fps=6.0, force_vignette=True, vig_crop=72, search_margin=100)
    c_reb, cv_reb = crop_to_cov(*p_reb[:2]); cl_reb, n_reb = clean_submap_world("719_rebel_briefing", c_reb, cv_reb)

    # 5) luxury_cabin_windows (902_g2, non-vignette, fast horizontal pan -325 -> fps=8.0, lock_y=True)
    p_cab = stitch_interval(vmeta, 148.9, 173.9, fps=8.0, lock_y=True, search_margin=110)
    c_cab, cv_cab = crop_to_cov(*p_cab[:2]); cl_cab, n_cab = clean_submap_world("719_luxury_cabin", c_cab, cv_cab)

    # 6) imperial_dining_hall (903_g0 split around white flash [249.2..251.3], non-vignette anchor second part + 96px vig_crop!)
    p_din_b = stitch_interval(vmeta, 251.4, 269.5, fps=6.0, force_vignette=False)
    p_din_a = stitch_interval(vmeta, 175.5, 249.0, fps=6.0, force_vignette=True, vig_crop=96, search_margin=100)
    raw_din, cov_din, al_din = merge_canvases([p_din_b, p_din_a], anchor_idx=0)
    raw_din, cov_din = crop_to_cov(raw_din, cov_din); cl_din, n_din = clean_submap_world("719_imperial_dining", raw_din, cov_din)

    # 7) narrow_castle_stairs (903_g1, non-vignette, ios popup auto-filtered)
    p_ns = stitch_interval(vmeta, 270.3, 296.7, fps=6.0, lock_x=True)
    c_ns, cv_ns = crop_to_cov(*p_ns[:2]); cl_ns, n_ns = clean_submap_world("719_narrow_stairs", c_ns, cv_ns)

    # 8a/8b) magitek_corridor_lower (903_g2) & magitek_corridor_tubes (905_g3 + 904_g0 with 90px vig_crop)
    p_mt3 = stitch_interval(vmeta, 297.2, 311.4, fps=6.0, lock_x=True, force_vignette=True, vig_crop=88)
    c_mt3, cv_mt3 = crop_to_cov(*p_mt3[:2]); cl_mt3, n_mt3 = clean_submap_world("719_magitek_tubes_lower", c_mt3, cv_mt3)

    p_mt5 = stitch_interval(vmeta, 494.8, 510.5, fps=6.0, lock_x=True, force_vignette=False, mask_top_bar_always=48)
    c_mt5, cv_mt5 = crop_to_cov(*p_mt5[:2])
    _fill_uncovered_edges(c_mt5, cv_mt5)
    # Extend canvas height to 1400 so 142010300 sm01 covers both upper green tubes and lower white silos cleanly
    raw_mt = np.zeros((1400, c_mt5.shape[1], 3), dtype=np.uint8)
    raw_mt[: c_mt5.shape[0], :] = c_mt5
    cov_mt = np.zeros((1400, c_mt5.shape[1]), dtype=bool)
    cov_mt[: c_mt5.shape[0], :] = True
    al_mt = [p_mt5[2], {"extended_for_142010300_sm01": [1400, int(c_mt5.shape[1])]}]
    cl_mt, n_mt = clean_submap_world("719_magitek_tubes", raw_mt, cov_mt)

    # 9) small_stone_pipe_cell (904_g0b, non-vignette)
    p_cell = stitch_interval(vmeta, 351.9, 368.1, fps=6.0)
    c_cell, cv_cell = crop_to_cov(*p_cell[:2]); cl_cell, n_cell = clean_submap_world("719_pipe_cell", c_cell, cv_cell)

    # 10) zoldaad_throne_room (905_g1 + 905_g4, both non-vignette!)
    p_th1 = stitch_interval(vmeta, 474.9, 492.7, fps=6.0, lock_x=True)
    p_th2 = stitch_interval(vmeta, 512.4, 549.4, fps=6.0, lock_x=True)
    raw_th, cov_th, al_th = merge_canvases([p_th1, p_th2], anchor_idx=0)
    raw_th, cov_th = crop_to_cov(raw_th, cov_th); cl_th, n_th = clean_submap_world("719_throne_room", raw_th, cov_th)

    floor_plans = [
        (1, "29719100.cpk", "c719_mc_f1", [
            {"submap_id": 0, "slug": "zoldaad_ruined_lab", "clean_bgr": cl_lab, "align_info": [p_lab1[2]], "note": n_lab, "t_ref": 26.0},
            {"submap_id": 1, "slug": "red_carpet_south_hall", "clean_bgr": cl_rc1, "align_info": [p_rc1[2]], "note": n_rc1, "t_ref": 46.0},
            {"submap_id": 2, "slug": "dark_stone_stairs_hall", "clean_bgr": cl_ds, "align_info": [p_ds[2]], "note": n_ds, "t_ref": 61.0},
        ]),
        (2, "29719200.cpk", "c719_mc_f2", [
            {"submap_id": 0, "slug": "rebel_briefing_table_room", "clean_bgr": cl_reb, "align_info": [p_reb[2]], "note": n_reb, "t_ref": 85.0},
            {"submap_id": 1, "slug": "red_carpet_upper_hall", "clean_bgr": cl_rc2, "align_info": [p_rc2[2]], "note": n_rc2, "t_ref": 132.0},
            {"submap_id": 2, "slug": "luxury_cabin_windows", "clean_bgr": cl_cab, "align_info": [p_cab[2]], "note": n_cab, "t_ref": 160.0},
        ]),
        (3, "29719300.cpk", "c719_mc_f3", [
            {"submap_id": 0, "slug": "imperial_dining_hall", "clean_bgr": cl_din, "align_info": al_din, "note": n_din, "t_ref": 258.0},
            {"submap_id": 1, "slug": "narrow_castle_stairs", "clean_bgr": cl_ns, "align_info": [p_ns[2]], "note": n_ns, "t_ref": 274.0},
            {"submap_id": 2, "slug": "magitek_corridor_lower", "clean_bgr": cl_mt3, "align_info": [p_mt3[2]], "note": n_mt3, "t_ref": 302.0},
        ]),
        (4, "29719400.cpk", "c719_mc_f4", [
            {"submap_id": 0, "slug": "magitek_corridor_tubes", "clean_bgr": cl_mt, "align_info": al_mt, "note": n_mt, "t_ref": 340.0},
            {"submap_id": 1, "slug": "small_stone_pipe_cell", "clean_bgr": cl_cell, "align_info": [p_cell[2]], "note": n_cell, "t_ref": 356.0},
            {"submap_id": 2, "slug": "zoldaad_ruined_lab_east", "clean_bgr": cl_lab4, "align_info": [p_lab4[2]], "note": n_lab4, "t_ref": 382.0},
        ]),
        (5, "29719500.cpk", "c719_mc_f5", [
            {"submap_id": 0, "slug": "zoldaad_ruined_lab_exit", "clean_bgr": cl_lab5, "align_info": [p_lab5[2]], "note": n_lab5, "t_ref": 445.0},
            {"submap_id": 1, "slug": "zoldaad_throne_room", "clean_bgr": cl_th, "align_info": al_th, "note": n_th, "t_ref": 525.0},
            {"submap_id": 2, "slug": "magitek_corridor_tubes", "clean_bgr": cl_mt, "align_info": al_mt, "note": n_mt, "t_ref": 502.0},
        ]),
    ]

    cpk_infos = []
    submap_reports = []
    proof_rows = []
    all_nccs, all_ssims = [], []

    for floor_idx, cpk_name, prefix, specs in floor_plans:
        out_cpk = out_dir / cpk_name
        cpk_info, packed_meta = pad_and_pack_submaps(specs, out_cpk, prefix)
        f_nccs, f_ssims = [], []
        for spec, pmeta in zip(specs, packed_meta):
            sm_id = spec["submap_id"]
            ren_rgba, _, _ = render_mbc_submap(out_cpk, None, sm_id)
            ren_bgr = cv2.cvtColor(ren_rgba[:, :, :3], cv2.COLOR_RGB2BGR)
            ref_w, _, w_dlg_y = decode_single_world(vmeta, spec["t_ref"])
            is_nd = not _is_top_dlg_candidate(ref_w, w_dlg_y)
            is_vig = _has_white_vignette(ref_w)
            cbox = (pmeta["content_origin_world"][0], pmeta["content_origin_world"][1], pmeta["content_size_world"][0], pmeta["content_size_world"][1])
            metrics, view, offset = eval_bg_metrics(ren_bgr, ref_w, w_dlg_y, is_nd=is_nd, is_vignette=is_vig, tone_match=is_vig, content_box=cbox)
            f_nccs.append(metrics["bg_ncc"]); f_ssims.append(metrics["bg_ssim"])
            all_nccs.append(metrics["bg_ncc"]); all_ssims.append(metrics["bg_ssim"])
            mtxt = f"bg_ncc={metrics['bg_ncc']:.4f} full_ncc={metrics['full_ncc']:.4f} ssim={metrics['bg_ssim']:.4f}"
            proof_rows.append((f"{cpk_name} sm{sm_id:02d} {spec['slug']}", ref_w, view, pmeta["padded_canvas_bgr"], mtxt))
            submap_reports.append({
                "cpk": cpk_name,
                "floor": floor_idx,
                "submap_id": sm_id,
                "slug": spec["slug"],
                "tiles_w": pmeta["tiles_w"],
                "tiles_h": pmeta["tiles_h"],
                "world_w": pmeta["world_w"],
                "world_h": pmeta["world_h"],
                "content_origin_world": pmeta["content_origin_world"],
                "content_size_world": pmeta["content_size_world"],
                "align_info": spec["align_info"],
                "note": spec["note"],
                "verify": {"t_ref": spec["t_ref"], "offset": list(offset), **metrics},
            })
        cpk_info["floor"] = floor_idx
        cpk_info["median_bg_ncc"] = round(float(np.median(f_nccs)), 4)
        cpk_info["median_bg_ssim"] = round(float(np.median(f_ssims)), 4)
        cpk_info["min_bg_ncc"] = round(float(min(f_nccs)), 4)
        cpk_info["min_bg_ssim"] = round(float(min(f_ssims)), 4)
        cpk_infos.append(cpk_info)

    med_all = round(float(np.median(all_nccs)), 4)
    proof_img = build_proof_sheet(proof_rows, f"Area 719 (29719100..29719500.cpk, prefix=c719_mc_f*) | overall median_bg_ncc={med_all:.4f}")
    _atomic_write_png(out_dir / "custom_map_proof_sheet.png", proof_img)

    summary = {
        "schema_version": "1.0",
        "area_id": "719",
        "area_name_ko": "빛과 어둠의 제국",
        "area_name_jp": "光と影の帝国",
        "custom_cpks": cpk_infos,
        "overall_median_bg_ncc": med_all,
        "overall_median_bg_ssim": round(float(np.median(all_ssims)), 4),
        "overall_min_bg_ncc": round(float(min(all_nccs)), 4),
        "overall_min_bg_ssim": round(float(min(all_ssims)), 4),
        "submaps": submap_reports,
        "events_30fps_oow_violations": _load_oow("719"),
        "elapsed_sec": round(time.time() - t0_area, 2),
    }
    _atomic_write_json(out_dir / "map_build_summary.json", summary)
    return summary


def check_global_chip_uniqueness(new_cpks: list[Path]) -> dict[str, Any]:
    """Assert zero PNG chip filename collisions across all newly built CPKs and all existing CPKs."""
    seen: dict[str, str] = {}
    new_set = {p.resolve() for p in new_cpks}
    # Scan existing CPKs in build/out/story_reconstruct (excluding deploy_bundle duplicates vs main) + JP_PACK
    existing = [p for p in (ROOT / "build/out/story_reconstruct").rglob("*.cpk") if p.resolve() not in new_set and "deploy_bundle" not in p.parts]
    for p in existing:
        for fn in vst._load_plain_cpk_files(p):
            if fn.endswith(".png"):
                seen.setdefault(fn, str(p.relative_to(ROOT)))
    collisions = []
    new_pngs = 0
    for p in new_cpks:
        for fn in vst._load_plain_cpk_files(p):
            if fn.endswith(".png"):
                new_pngs += 1
                if fn in seen:
                    collisions.append({"file": fn, "new": str(p.relative_to(ROOT)), "existing": seen[fn]})
                else:
                    seen[fn] = str(p.relative_to(ROOT))
    assert not collisions, f"Chip PNG collisions detected: {collisions[:5]}"
    return {"checked_existing_cpks": len(existing), "new_png_count": new_pngs, "collisions": 0}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="711,717,719", help="Comma-separated areas to rebuild")
    args = ap.parse_args()
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    t0 = time.time()
    wiring = json.loads((ROOT / "build/out/story_reconstruct/711/early_exploration_wiring.json").read_text(encoding="utf-8"))

    if "711" in only:
        print("[1/3] Building Area 711 (verify 711010100.cpk + build 29711900.cpk)...", flush=True)
        s711 = build_area_711(wiring, ROOT / "build/out/story_reconstruct/711")
        print("  711 custom:", s711["custom_cpks"][0]["median_bg_ncc"], "min:", s711["custom_cpks"][0]["min_bg_ncc"], flush=True)

    if "717" in only:
        print("[2/3] Building Area 717 (29717100..29717500.cpk)...", flush=True)
        s717 = build_area_717(wiring, ROOT / "build/out/story_reconstruct/717")
        print("  717 overall median:", s717["overall_median_bg_ncc"], "min:", s717["overall_min_bg_ncc"], flush=True)

    if "719" in only:
        print("[3/3] Building Area 719 (29719100..29719500.cpk)...", flush=True)
        s719 = build_area_719(wiring, ROOT / "build/out/story_reconstruct/719")
        print("  719 overall median:", s719["overall_median_bg_ncc"], "min:", s719["overall_min_bg_ncc"], flush=True)

    all_new_cpks = (
        [ROOT / "build/out/story_reconstruct/711/29711900.cpk"]
        + [ROOT / f"build/out/story_reconstruct/717/29717{k}00.cpk" for k in range(1, 6)]
        + [ROOT / f"build/out/story_reconstruct/719/29719{k}00.cpk" for k in range(1, 6)]
    )
    if all(p.exists() for p in all_new_cpks):
        uniq = check_global_chip_uniqueness(all_new_cpks)
        print(f"Global uniqueness check PASS: {uniq} total_elapsed={time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
