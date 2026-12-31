#!/usr/bin/env python3
"""Standardized 30 fps raw-scene event detector for reconstructed FFBE story episodes.

Scans **every** native video frame (30 fps, or 60 fps decimated to 30 fps) plus the
scene audio waveform and writes a permanent, deterministic catalog of the raw
audio-visual events that builders must reproduce in the compiled ``*_event.bin``:

  1. ``flashes[]``      - sharp 1..N frame white / red screen flashes
  2. ``shakes[]``       - oscillating high-frequency viewport jitter
  3. ``fades[]``        - black fade out/in and white flashback fades
  4. ``se_peaks[]``     - salient non-BGM sound-effect transients
  5. ``emote_windows[]``- bright white rounded emote bubble clusters
  6. ``camera_pans[]``  - continuous integrated viewport pans

Usage
-----
    python -I -X utf8 tools/extract_scene_events_30fps.py --area 775
    python -I -X utf8 tools/extract_scene_events_30fps.py \
        --video path/to/jp_full.mp4 \
        --scenes path/to/stages_video_index.json \
        --out build/out/story_reconstruct/775/events_30fps.json

The output is written to ``build/out/story_reconstruct/<area>/events_30fps.json``
when ``--area`` is used, otherwise to ``--out``.

No extra pip dependencies are required: only OpenCV + NumPy are used for the
video analysis and the system ``ffmpeg`` binary is used to decode scene audio to
mono 16 kHz float PCM.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]

# Video-space geometry of the reconstructed 406x720 portrait viewport.
VIDEO_W = 406
VIDEO_H = 720
STATUS_BAR_H = 24
PLAY_Y0 = STATUS_BAR_H + 4   # below the iOS status bar
PLAY_Y1 = 470               # above the dialogue box
PLAY_X0 = 10
PLAY_X1 = 396

# Verified JP cutscene HUD: top-right circular pause [II] button.
HUD_PAUSE_X0 = 336
HUD_PAUSE_Y1 = 80

# --- Flash thresholds -------------------------------------------------------
FLASH_BASELINE_HALF = 60        # +-2.0 s rolling median baseline at 30 fps
FLASH_WHITE_DL = 45.0           # luminance jump over local baseline
FLASH_WHITE_L_MIN = 200.0       # absolute minimum luma for a white flash
FLASH_RED_DELTA = 30.0          # (dR - baseline) - (dG - baseline)
FLASH_RED_R_MIN = 110.0
FLASH_MAX_FRAMES = 30           # <= 1.0 s at 30 fps (sharp flash, not a fade)
FLASH_GROUP_GAP = 1

# --- Fade thresholds --------------------------------------------------------
FADE_BLACK_L = 12.0
FADE_WHITE_L = 240.0
FADE_NORMAL_L = 40.0
FADE_NORMAL_W = 200.0
FADE_RAMP_FRAMES = 5            # gradual ramp => fade, not a 1-frame flash
FADE_MIN_FRAMES = 8             # >= ~0.26 s extreme plateau

# --- Shake thresholds -------------------------------------------------------
SHAKE_ZERO = 0.6                # ignore sub-pixel phase-correlation noise
SHAKE_WINDOW = 15               # 0.5 s at 30 fps
SHAKE_MIN_REVERSALS = 3
SHAKE_MIN_AMP = 2.0

# --- Camera pan thresholds --------------------------------------------------
PAN_WINDOW = 15
PAN_MIN_SPEED = 40.0            # video px / second
PAN_MIN_CONSISTENCY = 0.70
PAN_MIN_MOVEMENT = 0.5          # fraction of non-zero displacements in window

# --- Emote thresholds -------------------------------------------------------
EMOTE_MASK_MIN = 195            # near-white (BGR all >=)
EMOTE_OUTLINE_DARK_MAX = 130    # dark bubble outline ring (any BGR <)
EMOTE_TRACK_MATCH_PX = 26.0
EMOTE_TRACK_MAX_MISS = 3
EMOTE_MIN_FRAMES = 8            # >= ~0.26 s
EMOTE_MAX_SEC = 5.0             # > 5.0 s => static map prop / bright tile, not emote

# --- Sound-effect transient thresholds --------------------------------------
SE_SR = 16000
SE_NFFT = 512
SE_HOP = 160                    # 10 ms
SE_BLOCK = 25                   # ~0.25 s harmonic median block
SE_MIN_SEP_SEC = 0.15
SE_PEAK_PERCENTILE = 99.5
SE_MIN_STRENGTH = 2.5


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

def _iso_now() -> str:
    return "deterministic"


def _load_scene_index(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {"videos": {}, "scenes": data}
    if not isinstance(data, dict) or "scenes" not in data:
        raise ValueError(f"{path}: expected object with 'scenes' list")
    return data


def _find_scene_index(area_dir: Path) -> Path | None:
    for cand in (
        area_dir / "stages_video_index.json",
        area_dir / "videos" / "stages2to8_video_index.json",
        area_dir / "stages2to8_video_index.json",
    ):
        if cand.is_file():
            return cand
    return None


def _resolve_video_path(raw: str, area_dir: Path) -> Path:
    p = Path(raw)
    if p.is_file():
        return p
    for cand in (ROOT / raw, area_dir / p.name, area_dir / "videos" / p.name):
        if cand.is_file():
            return cand
    raise FileNotFoundError(f"video not found: {raw}")


def _rolling_median(x: np.ndarray, half: int) -> np.ndarray:
    if x.size == 0:
        return x.astype(np.float32)
    half = max(1, int(half))
    pad = np.pad(x.astype(np.float32), (half, half), mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(pad, 2 * half + 1)
    return np.median(win, axis=1).astype(np.float32)


def _moving_sum(x: np.ndarray, window: int) -> np.ndarray:
    """Centered moving sum (same length, edge-padded)."""
    if x.size == 0:
        return x.astype(np.float32)
    window = max(1, int(window))
    pad = np.pad(x.astype(np.float32), (window // 2, window - 1 - window // 2), mode="edge")
    c = np.cumsum(pad, dtype=np.float64)
    out = c[window - 1:] - np.concatenate(([0.0], c[:-window]))
    return out[: x.size].astype(np.float32)


def _frame_time(t_arr: Any, idx: int, fps: float, end: bool = False) -> float:
    """Map a sample array index to absolute video seconds (0.000s drift-free)."""
    if t_arr is not None and 0 <= idx < len(t_arr):
        base = float(t_arr[idx])
        return round(base + (1.0 / fps if end else 0.0), 3)
    return round((idx + (1 if end else 0)) / fps, 3)


def _runs(mask: np.ndarray, gap: int = 0) -> list[tuple[int, int]]:
    """Return inclusive (start, end) index runs of True, merging gaps <= ``gap``."""
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return []
    runs: list[tuple[int, int]] = []
    start = prev = int(idx[0])
    for v in idx[1:]:
        v = int(v)
        if v - prev <= gap + 1:
            prev = v
            continue
        runs.append((start, prev))
        start = prev = v
    runs.append((start, prev))
    return runs


# ---------------------------------------------------------------------------
# 1. Screen flashes
# ---------------------------------------------------------------------------

def detect_flashes(
    lum: np.ndarray,
    r: np.ndarray,
    g: np.ndarray,
    b: np.ndarray,
    fps: float,
    scene_of_frame: list[str | None],
    t_arr: Any = None,
) -> list[dict[str, Any]]:
    if lum.size == 0:
        return []
    base_l = _rolling_median(lum, FLASH_BASELINE_HALF)
    base_r = _rolling_median(r, FLASH_BASELINE_HALF)
    base_g = _rolling_median(g, FLASH_BASELINE_HALF)
    d_l = lum - base_l
    d_rg = (r - base_r) - (g - base_g)

    white = (d_l >= FLASH_WHITE_DL) & (lum >= FLASH_WHITE_L_MIN)
    red = (d_rg >= FLASH_RED_DELTA) & (r >= FLASH_RED_R_MIN)

    out: list[dict[str, Any]] = []

    def _emit(mask: np.ndarray, kind: str, peak_dl_name: str, peak_dl: np.ndarray) -> None:
        for i0, i1 in _runs(mask, gap=FLASH_GROUP_GAP):
            frames = i1 - i0 + 1
            if frames > FLASH_MAX_FRAMES:
                continue
            si = scene_of_frame[i0] if i0 < len(scene_of_frame) else None
            if si is None:
                continue
            local = np.arange(i0, i1 + 1)
            p = int(local[int(np.argmax(peak_dl[local]))])
            out.append({
                "scene_id": si,
                "kind": kind,
                "t_start": _frame_time(t_arr, i0, fps),
                "t_end": _frame_time(t_arr, i1, fps, end=True),
                "t_peak": _frame_time(t_arr, p, fps),
                "frames": int(frames),
                "duration_sec": round(frames / fps, 3),
                "peak_dL": round(float(d_l[p]), 2),
                "peak_dR_minus_dG": round(float(d_rg[p]), 2),
                "peak_luma": round(float(lum[p]), 2),
                "peak_bgr": [round(float(b[p]), 1), round(float(g[p]), 1), round(float(r[p]), 1)],
            })

    _emit(white, "white_flash", "peak_dL", d_l)
    _emit(red, "red_flash", "peak_dR_minus_dG", d_rg)
    out.sort(key=lambda e: (e["scene_id"], e["t_start"], e["kind"]))
    return out


# ---------------------------------------------------------------------------
# 2. Black / white fades
# ---------------------------------------------------------------------------

def detect_fades(
    lum: np.ndarray,
    fps: float,
    scene_of_frame: list[str | None],
    t_arr: Any = None,
) -> list[dict[str, Any]]:
    if lum.size == 0:
        return []
    base = _rolling_median(lum, 90)

    def _scene_at(i: int) -> str | None:
        return scene_of_frame[i] if 0 <= i < len(scene_of_frame) else None

    def _edge_index(start: int, stop: int, step: int, normal_thr: float) -> int | None:
        i = start
        while i != stop:
            if lum[i] <= normal_thr:
                return i
            i += step
        return None

    out: list[dict[str, Any]] = []

    def _scan(mask: np.ndarray, extreme_thr: float, normal_thr: float, bright_kind: str) -> None:
        for i0, i1 in _runs(mask, gap=1):
            frames = i1 - i0 + 1
            if frames < FADE_MIN_FRAMES:
                continue
            si = _scene_at(i0)
            if si is None:
                continue
            def _is_ramp(val: float) -> bool:
                return val < normal_thr if bright_kind == "black" else val > normal_thr

            # Ramp in: last normal frame before the extreme plateau.
            back_limit = max(0, i0 - 60)
            j = i0 - 1
            while j >= back_limit and _is_ramp(float(lum[j])):
                j -= 1
            has_ramp_in = j >= back_limit and (i0 - j) >= FADE_RAMP_FRAMES
            # Ramp out: first normal frame after the extreme plateau.
            fwd_limit = min(lum.size - 1, i1 + 60)
            k = i1 + 1
            while k <= fwd_limit and _is_ramp(float(lum[k])):
                k += 1
            has_ramp_out = k <= fwd_limit and (k - i1) >= FADE_RAMP_FRAMES
            j = max(0, j)
            k = min(lum.size - 1, k)
            if has_ramp_in:
                out.append({
                    "scene_id": si,
                    "kind": f"{bright_kind}_fadein",
                    "t_start": _frame_time(t_arr, j, fps),
                    "t_peak": _frame_time(t_arr, i0, fps),
                    "t_end": _frame_time(t_arr, i1, fps, end=True),
                    "frames": int(frames),
                })
            if has_ramp_out:
                out.append({
                    "scene_id": si,
                    "kind": f"{bright_kind}_fadeout",
                    "t_start": _frame_time(t_arr, i0, fps),
                    "t_peak": _frame_time(t_arr, i1, fps, end=True),
                    "t_end": _frame_time(t_arr, k, fps),
                    "frames": int(frames),
                })

    _scan(lum <= FADE_BLACK_L, FADE_BLACK_L, FADE_NORMAL_L, "black")
    _scan(lum >= FADE_WHITE_L, FADE_WHITE_L, FADE_NORMAL_W, "white")
    out.sort(key=lambda e: (e["scene_id"], e["t_start"], e["kind"]))
    return out


# ---------------------------------------------------------------------------
# 3. Screen shakes
# ---------------------------------------------------------------------------

def detect_shakes(
    dx: np.ndarray,
    dy: np.ndarray,
    fps: float,
    scene_of_frame: list[str | None],
    t_arr: Any = None,
) -> list[dict[str, Any]]:
    n = dx.size
    if n < SHAKE_WINDOW:
        return []
    sx = np.where(np.abs(dx) >= SHAKE_ZERO, np.sign(dx), 0.0)
    sy = np.where(np.abs(dy) >= SHAKE_ZERO, np.sign(dy), 0.0)
    rev_x = np.zeros(n, dtype=np.float32)
    rev_y = np.zeros(n, dtype=np.float32)
    rev_x[1:] = ((sx[1:] != 0) & (sx[:-1] != 0) & (sx[1:] != sx[:-1])).astype(np.float32)
    rev_y[1:] = ((sy[1:] != 0) & (sy[:-1] != 0) & (sy[1:] != sy[:-1])).astype(np.float32)

    win_rev_x = _moving_sum(rev_x, SHAKE_WINDOW)
    win_rev_y = _moving_sum(rev_y, SHAKE_WINDOW)
    abs_x = np.abs(dx).astype(np.float32)
    abs_y = np.abs(dy).astype(np.float32)
    win_amp_x = np.lib.stride_tricks.sliding_window_view(
        np.pad(abs_x, (SHAKE_WINDOW // 2, SHAKE_WINDOW - 1 - SHAKE_WINDOW // 2), mode="edge"),
        SHAKE_WINDOW,
    ).max(axis=1)
    win_amp_y = np.lib.stride_tricks.sliding_window_view(
        np.pad(abs_y, (SHAKE_WINDOW // 2, SHAKE_WINDOW - 1 - SHAKE_WINDOW // 2), mode="edge"),
        SHAKE_WINDOW,
    ).max(axis=1)

    flagged = (
        ((win_rev_x >= SHAKE_MIN_REVERSALS) & (win_amp_x >= SHAKE_MIN_AMP))
        | ((win_rev_y >= SHAKE_MIN_REVERSALS) & (win_amp_y >= SHAKE_MIN_AMP))
    )
    out: list[dict[str, Any]] = []
    for i0, i1 in _runs(flagged, gap=2):
        si = scene_of_frame[i0] if i0 < len(scene_of_frame) else None
        if si is None:
            continue
        # Trim to frames that actually carry >= SHAKE_ZERO movement.
        active = np.arange(i0, i1 + 1)
        moving = active[(np.abs(dx[active]) >= SHAKE_ZERO) | (np.abs(dy[active]) >= SHAKE_ZERO)]
        if moving.size == 0:
            continue
        a0, a1 = int(moving[0]), int(moving[-1])
        seg = slice(a0, a1 + 1)
        rx = int(rev_x[seg].sum())
        ry = int(rev_y[seg].sum())
        ax = float(abs_x[seg].max())
        ay = float(abs_y[seg].max())
        if rx >= ry:
            axis = "x" if ry < SHAKE_MIN_REVERSALS else "xy"
        else:
            axis = "y" if rx < SHAKE_MIN_REVERSALS else "xy"
        out.append({
            "scene_id": si,
            "t_start": _frame_time(t_arr, a0, fps),
            "t_end": _frame_time(t_arr, a1, fps, end=True),
            "frames": int(a1 - a0 + 1),
            "axis": axis,
            "reversals_x": rx,
            "reversals_y": ry,
            "amp_x": round(ax, 2),
            "amp_y": round(ay, 2),
            "amp_px": round(max(ax, ay), 2),
        })
    out.sort(key=lambda e: (e["scene_id"], e["t_start"]))
    return out


# ---------------------------------------------------------------------------
# 4. Camera pans
# ---------------------------------------------------------------------------

def detect_camera_pans(
    dx: np.ndarray,
    dy: np.ndarray,
    fps: float,
    scene_of_frame: list[str | None],
    t_arr: Any = None,
) -> list[dict[str, Any]]:
    n = dx.size
    if n < PAN_WINDOW:
        return []
    sum_x = _moving_sum(dx, PAN_WINDOW)
    sum_y = _moving_sum(dy, PAN_WINDOW)
    speed = np.hypot(sum_x, sum_y) / (PAN_WINDOW / fps)

    sx = np.where(np.abs(dx) >= SHAKE_ZERO, np.sign(dx), 0.0)
    sy = np.where(np.abs(dy) >= SHAKE_ZERO, np.sign(dy), 0.0)
    nonzero = _moving_sum(((sx != 0) | (sy != 0)).astype(np.float32), PAN_WINDOW)
    pos_x = _moving_sum((sx > 0).astype(np.float32), PAN_WINDOW)
    neg_x = _moving_sum((sx < 0).astype(np.float32), PAN_WINDOW)
    pos_y = _moving_sum((sy > 0).astype(np.float32), PAN_WINDOW)
    neg_y = _moving_sum((sy < 0).astype(np.float32), PAN_WINDOW)
    consistency = np.maximum.reduce([pos_x, neg_x, pos_y, neg_y]) / np.maximum(1.0, nonzero)

    flagged = (
        (speed >= PAN_MIN_SPEED)
        & (consistency >= PAN_MIN_CONSISTENCY)
        & (nonzero >= PAN_MIN_MOVEMENT * PAN_WINDOW)
    )
    out: list[dict[str, Any]] = []
    for i0, i1 in _runs(flagged, gap=2):
        si = scene_of_frame[i0] if i0 < len(scene_of_frame) else None
        if si is None:
            continue
        total_x = float(dx[i0 : i1 + 1].sum())
        total_y = float(dy[i0 : i1 + 1].sum())
        dur = max(1e-3, (i1 + 1 - i0) / fps)
        out.append({
            "scene_id": si,
            "t_start": _frame_time(t_arr, i0, fps),
            "t_end": _frame_time(t_arr, i1, fps, end=True),
            "frames": int(i1 - i0 + 1),
            "dx": round(total_x, 2),
            "dy": round(total_y, 2),
            "speed_px_per_s": round(math.hypot(total_x, total_y) / dur, 2),
        })
    out.sort(key=lambda e: (e["scene_id"], e["t_start"]))
    return out


# ---------------------------------------------------------------------------
# 5. Emote bubble windows
# ---------------------------------------------------------------------------

class _EmoteTracker:
    """Simple nearest-centroid tracker for bright white emote bubbles."""

    def __init__(self) -> None:
        self.active: dict[int, dict[str, Any]] = {}
        self.next_id = 0
        self.finished: list[dict[str, Any]] = []

    def _finalize(self, track: dict[str, Any]) -> None:
        frames = track["end_frame"] - track["start_frame"] + 1
        max_frames = max(EMOTE_MIN_FRAMES, int(round(EMOTE_MAX_SEC * track["fps"])))
        if EMOTE_MIN_FRAMES <= frames <= max_frames:
            n = max(1, track["hits"])
            self.finished.append({
                "scene_id": track["scene_id"],
                "t_start": round(track["start_frame"] / track["fps"], 3),
                "t_end": round((track["end_frame"] + 1) / track["fps"], 3),
                "frames": int(frames),
                "cx": round(track["cx"] / n, 1),
                "cy": round(track["cy"] / n, 1),
                "w": int(round(track["w_max"])),
                "h": int(round(track["h_max"])),
                "fill": round(track["fill"] / n, 3),
            })

    def update(self, dets: list[dict[str, Any]], frame: int, fps: float, scene_id: str | None) -> None:
        if scene_id is None:
            self.flush(scene_id=None)
            return
        matched: set[int] = set()
        for det in dets:
            best_id = None
            best_d = EMOTE_TRACK_MATCH_PX
            for tid, tr in self.active.items():
                if tid in matched or tr["scene_id"] != scene_id:
                    continue
                d = math.hypot(det["cx"] - tr["cx"] / tr["hits"], det["cy"] - tr["cy"] / tr["hits"])
                if d <= best_d:
                    best_d = d
                    best_id = tid
            if best_id is None:
                best_id = self.next_id
                self.next_id += 1
                self.active[best_id] = {
                    "scene_id": scene_id,
                    "fps": fps,
                    "start_frame": frame,
                    "end_frame": frame,
                    "last_frame": frame,
                    "cx": 0.0,
                    "cy": 0.0,
                    "w_max": 0.0,
                    "h_max": 0.0,
                    "fill": 0.0,
                    "hits": 0,
                }
            tr = self.active[best_id]
            matched.add(best_id)
            tr["end_frame"] = frame
            tr["last_frame"] = frame
            tr["cx"] += det["cx"]
            tr["cy"] += det["cy"]
            tr["w_max"] = max(tr["w_max"], det["w"])
            tr["h_max"] = max(tr["h_max"], det["h"])
            tr["fill"] += det["fill"]
            tr["hits"] += 1
        # Retire tracks that have been missing too long.
        for tid in list(self.active):
            if tid in matched:
                continue
            tr = self.active[tid]
            if frame - tr["last_frame"] > EMOTE_TRACK_MAX_MISS:
                self._finalize(tr)
                del self.active[tid]

    def flush(self, scene_id: str | None = "__all__") -> None:
        for tid in list(self.active):
            tr = self.active[tid]
            if scene_id == "__all__" or tr["scene_id"] == scene_id:
                self._finalize(tr)
                del self.active[tid]


def _detect_emote_blobs(roi_bgr: np.ndarray) -> list[dict[str, Any]]:
    """Return white rounded-bubble candidates inside the gameplay ROI (full-ROI coords)."""
    if roi_bgr.size == 0:
        return []
    wmask = np.all(roi_bgr >= EMOTE_MASK_MIN, axis=2).astype(np.uint8)
    if int(wmask.sum()) < 140:
        return []
    # Exclude top-right pause HUD and the status-bar strip.
    h, w = wmask.shape[:2]
    hx = HUD_PAUSE_X0 - PLAY_X0
    hy = HUD_PAUSE_Y1 - PLAY_Y0
    wmask[: max(0, hy), max(0, hx):] = 0
    # Close small horizontal/vertical glyph splits (e.g. red ! or ? dividing the bubble).
    wclosed = cv2.morphologyEx(wmask, cv2.MORPH_CLOSE, np.ones((3, 5), np.uint8))

    n, _labels, stats, _cents = cv2.connectedComponentsWithStats(wclosed, connectivity=8)
    dets: list[dict[str, Any]] = []
    dark = np.any(roi_bgr < EMOTE_OUTLINE_DARK_MAX, axis=2)
    for lid in range(1, n):
        x = int(stats[lid, cv2.CC_STAT_LEFT])
        y = int(stats[lid, cv2.CC_STAT_TOP])
        bw = int(stats[lid, cv2.CC_STAT_WIDTH])
        bh = int(stats[lid, cv2.CC_STAT_HEIGHT])
        area = int(stats[lid, cv2.CC_STAT_AREA])
        if not (18 <= bw <= 32 and 16 <= bh <= 26):
            continue
        if area < 150:
            continue
        aspect = bw / max(1.0, float(bh))
        if not 0.80 <= aspect <= 1.50:
            continue
        raw_white = int(wmask[y : y + bh, x : x + bw].sum())
        fill = raw_white / max(1.0, float(bw * bh))
        if not 0.36 <= fill <= 0.85:
            continue
        # Dark outline ring just outside the white bubble.
        rx0, ry0 = max(0, x - 4), max(0, y - 4)
        rx1, ry1 = min(w, x + bw + 4), min(h, y + bh + 4)
        ring = dark[ry0:ry1, rx0:rx1].copy()
        ring[max(0, y - ry0) : min(ry1 - ry0, y + bh - ry0), max(0, x - rx0) : min(rx1 - rx0, x + bw - rx0)] = False
        if ring.size == 0:
            continue
        outline = float(ring.mean())
        if outline < 0.25:
            continue
        dets.append({
            "cx": x + bw / 2.0 + PLAY_X0,
            "cy": y + bh / 2.0 + PLAY_Y0,
            "w": float(bw),
            "h": float(bh),
            "fill": fill,
        })
    return dets


# ---------------------------------------------------------------------------
# 6. Non-BGM sound-effect transients
# ---------------------------------------------------------------------------

def _ffmpeg_exe() -> str | None:
    return shutil.which("ffmpeg")


def decode_scene_audio(video_path: Path, start_sec: float, duration_sec: float) -> np.ndarray | None:
    ffmpeg = _ffmpeg_exe()
    if ffmpeg is None or duration_sec <= 0:
        return None
    cmd = [
        ffmpeg,
        "-v", "error",
        "-ss", f"{max(0.0, start_sec):.3f}",
        "-t", f"{duration_sec:.3f}",
        "-i", str(video_path),
        "-vn",
        "-ac", "1",
        "-ar", str(SE_SR),
        "-f", "f32le",
        "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=max(60, int(duration_sec * 4)))
    except Exception:
        return None
    if proc.returncode != 0 or not proc.stdout:
        return None
    return np.frombuffer(proc.stdout, dtype="<f4").astype(np.float32)


def detect_se_peaks_from_audio(samples: np.ndarray) -> list[dict[str, Any]]:
    """Percussive-transient novelty on mono 16 kHz float audio (BGM harmonic suppressed)."""
    if samples is None or samples.size < SE_NFFT * 2:
        return []
    n_frames = 1 + (samples.size - SE_NFFT) // SE_HOP
    if n_frames < 4:
        return []
    window = np.hanning(SE_NFFT).astype(np.float32)

    # Chunked STFT to bound memory.
    mags: list[np.ndarray] = []
    chunk = 4096
    pos = 0
    while pos < n_frames:
        count = min(chunk, n_frames - pos)
        base = pos * SE_HOP
        stop = base + (count - 1) * SE_HOP + SE_NFFT
        seg = samples[base:stop]
        frames = np.lib.stride_tricks.sliding_window_view(seg, SE_NFFT)[::SE_HOP][:count]
        spec = np.abs(np.fft.rfft(frames * window, axis=1)).astype(np.float32)
        mags.append(spec)
        pos += count
    spec = np.concatenate(mags, axis=0)
    n_bins = spec.shape[1]

    # Steady harmonic BGM suppression: subtract a ~0.25 s block median per bin.
    nb = spec.shape[0] // SE_BLOCK
    if nb >= 1:
        blocks = spec[: nb * SE_BLOCK].reshape(nb, SE_BLOCK, n_bins)
        med = np.median(blocks, axis=1)
        med_full = np.repeat(med, SE_BLOCK, axis=0)
        if med_full.shape[0] < spec.shape[0]:
            med_full = np.vstack([med_full, np.repeat(med[-1:], spec.shape[0] - med_full.shape[0], axis=0)])
    else:
        med_full = np.repeat(np.median(spec, axis=0, keepdims=True), spec.shape[0], axis=0)
    residual = np.maximum(spec - med_full, 0.0)

    flux = np.zeros(spec.shape[0], dtype=np.float32)
    flux[1:] = np.maximum(residual[1:] - residual[:-1], 0.0).sum(axis=1)

    # Local baseline of novelty for normalized strength.
    local_med = _rolling_median(flux, max(5, SE_BLOCK))
    strength = flux / (local_med + 1e-4)

    thr = float(max(
        np.percentile(flux, SE_PEAK_PERCENTILE),
        float(flux.mean()) + 3.0 * float(flux.std()),
    ))
    if thr <= 0:
        return []

    # Local maxima above threshold.
    cand = np.flatnonzero(flux >= thr)
    peaks: list[int] = []
    for i in cand:
        i = int(i)
        if i == 0 or i + 1 >= flux.size:
            continue
        if flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]:
            peaks.append(i)

    min_sep_frames = max(1, int(round(SE_MIN_SEP_SEC * SE_SR / SE_HOP)))
    selected: list[int] = []
    for p in sorted(peaks, key=lambda x: -float(flux[x])):
        if all(abs(p - q) >= min_sep_frames for q in selected):
            selected.append(p)
    selected.sort()

    low_end = max(1, int(round(300 * SE_NFFT / SE_SR)))
    mid_end = max(low_end + 1, int(round(2000 * SE_NFFT / SE_SR)))

    out: list[dict[str, Any]] = []
    for p in selected:
        t_center = (p * SE_HOP + SE_NFFT / 2.0) / SE_SR
        row = residual[p]
        e_low = float(row[:low_end].sum())
        e_mid = float(row[low_end:mid_end].sum())
        e_high = float(row[mid_end:].sum())
        if e_high >= e_mid and e_high >= e_low:
            band = "high_chime"
        elif e_low >= e_mid:
            band = "low_impact"
        else:
            band = "mid_slash"
        out.append({
            "t_s": round(float(t_center), 3),
            "strength": round(float(strength[p]), 3),
            "flux": round(float(flux[p]), 3),
            "band": band,
        })
    return out


# ---------------------------------------------------------------------------
# Video scan
# ---------------------------------------------------------------------------

EVENT_KEYS = ("flashes", "shakes", "fades", "se_peaks", "emote_windows", "camera_pans")


def _event_bounds(ev: dict[str, Any]) -> tuple[float, float]:
    t0 = float(ev.get("t_start", ev.get("t_s", 0.0)))
    t1 = float(ev.get("t_end", t0))
    return t0, t1


def _inside_internal_cut(t0: float, t1: float, cuts: list[dict[str, Any]], key: str) -> bool:
    """Return True if an event falls strictly inside an excluded internal cut."""
    for c in cuts:
        c0 = float(c["start_sec"])
        c1 = float(c["end_sec"])
        if key == "fades":
            if t0 > c0 + 0.10 and t1 < c1 - 0.10:
                return True
        else:
            if t0 >= c0 - 0.05 and t1 <= c1 + 0.05:
                return True
    return False


def filter_events_in_window(
    raw_events: dict[str, list[dict[str, Any]]],
    scenes: list[dict[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Enforce strict per-scene [start_sec, end_sec] bounds and internal_cuts exclusion."""
    scene_map = {str(s["scene_id"]): s for s in scenes}
    filtered: dict[str, list[dict[str, Any]]] = {k: [] for k in EVENT_KEYS}
    stats_by_cat: dict[str, dict[str, int]] = {
        k: {"raw": 0, "unknown_scene": 0, "oow_filtered": 0, "internal_cut_filtered": 0, "in_window": 0}
        for k in EVENT_KEYS
    }
    stats_by_scene: dict[str, dict[str, int]] = {
        sid: {"raw": 0, "oow_filtered": 0, "internal_cut_filtered": 0, "in_window": 0}
        for sid in scene_map
    }
    unknown_scene = 0

    for key in EVENT_KEYS:
        for ev in raw_events.get(key) or []:
            sid = str(ev.get("scene_id") or "")
            sc = scene_map.get(sid)
            if sc is None:
                unknown_scene += 1
                stats_by_cat[key]["raw"] += 1
                stats_by_cat[key]["unknown_scene"] += 1
                continue
            w0 = float(sc["start_sec"])
            w1 = float(sc["end_sec"])
            cuts = sc.get("internal_cuts") or []
            t0, t1 = _event_bounds(ev)
            stats_by_scene[sid]["raw"] += 1
            stats_by_cat[key]["raw"] += 1
            if t0 < w0 - 1e-6 or t1 > w1 + 1e-6:
                stats_by_scene[sid]["oow_filtered"] += 1
                stats_by_cat[key]["oow_filtered"] += 1
                continue
            if _inside_internal_cut(t0, t1, cuts, key):
                stats_by_scene[sid]["internal_cut_filtered"] += 1
                stats_by_cat[key]["internal_cut_filtered"] += 1
                continue
            filtered[key].append(dict(ev))
            stats_by_scene[sid]["in_window"] += 1
            stats_by_cat[key]["in_window"] += 1

    oow_violations = 0
    for key in EVENT_KEYS:
        for ev in filtered[key]:
            sc = scene_map[str(ev["scene_id"])]
            t0, t1 = _event_bounds(ev)
            if t0 < float(sc["start_sec"]) - 1e-6 or t1 > float(sc["end_sec"]) + 1e-6:
                oow_violations += 1

    filter_meta = {
        "rule": "t_start >= scene.start_sec and t_end <= scene.end_sec (and not wholly inside internal_cuts)",
        "oow_violations": oow_violations,
        "unknown_scene": unknown_scene,
        "by_category": stats_by_cat,
        "by_scene": stats_by_scene,
    }
    return filtered, filter_meta


def _scene_timeline(scenes: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    ordered = sorted(scenes, key=lambda s: float(s["start_sec"]))
    ids = [str(s["scene_id"]) for s in ordered]
    starts = np.array([float(s["start_sec"]) for s in ordered], dtype=np.float64)
    ends = np.array([float(s["end_sec"]) for s in ordered], dtype=np.float64)
    return starts, ends, ids


def analyze_video(
    video_path: Path,
    scenes: list[dict[str, Any]],
    videos_meta: dict[str, Any] | None = None,
    fps_target: float = 30.0,
) -> dict[str, Any]:
    if not scenes:
        raise ValueError("no scenes to analyse")
    starts, ends, scene_ids = _scene_timeline(scenes)

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"cannot open video {video_path}")
    native_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = 1
    if native_fps > fps_target * 1.5:
        step = max(1, int(round(native_fps / fps_target)))
    effective_fps = native_fps / step

    crop_x: tuple[int, int] | None = None
    meta = (videos_meta or {}).get(video_path.name) or {}
    raw_crop = meta.get("portrait_crop_x")
    if isinstance(raw_crop, (list, tuple)) and len(raw_crop) == 2:
        crop_x = (int(raw_crop[0]), int(raw_crop[1]))

    f_first = max(0, int(math.floor(starts[0] * native_fps)))
    f_last = min(total_frames - 1, int(math.ceil(ends[-1] * native_fps))) if total_frames else int(math.ceil(ends[-1] * native_fps))

    t_arr: list[float] = []
    lum_arr: list[float] = []
    r_arr: list[float] = []
    g_arr: list[float] = []
    b_arr: list[float] = []
    dx_arr: list[float] = []
    dy_arr: list[float] = []
    scene_of_frame: list[str | None] = []

    tracker = _EmoteTracker()
    prev_gray: np.ndarray | None = None
    win = cv2.createHanningWindow((PLAY_X1 - PLAY_X0, PLAY_Y1 - PLAY_Y0), cv2.CV_32F)

    # Sequential read from frame 0 (using grab() before f_first / on skipped steps)
    # avoids H.264 GOP seek keyframe drift and guarantees 0.000s timestamp alignment.
    frame_idx = 0
    while frame_idx <= f_last:
        if frame_idx < f_first or (frame_idx - f_first) % step != 0:
            if not cap.grab():
                break
            frame_idx += 1
            continue
        ok, fr = cap.read()
        if not ok:
            break
        t = frame_idx / native_fps
        si_idx = int(np.searchsorted(starts, t, side="right") - 1)
        scene_id: str | None = None
        if 0 <= si_idx < len(starts) and t <= ends[si_idx] + 1e-6:
            scene_id = scene_ids[si_idx]

        fh, fw = fr.shape[:2]
        if crop_x is not None and fw > fh and 0 <= crop_x[0] < crop_x[1] <= fw:
            fr = fr[:, crop_x[0] : crop_x[1]]
        if fr.shape[1] != VIDEO_W or fr.shape[0] != VIDEO_H:
            fr = cv2.resize(fr, (VIDEO_W, VIDEO_H), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        play = fr[PLAY_Y0:PLAY_Y1, PLAY_X0:PLAY_X1]
        play_gray_u8 = gray[PLAY_Y0:PLAY_Y1, PLAY_X0:PLAY_X1]
        play_gray = play_gray_u8.astype(np.float32)

        b_mean, g_mean, r_mean, _ = cv2.mean(play)
        luma = float(play_gray_u8.mean())

        # Phase-correlation viewport shift vs the previous processed frame.
        if prev_gray is None or luma < 10.0:
            dx = dy = 0.0
        else:
            (sx, sy), _resp = cv2.phaseCorrelate(prev_gray, play_gray, win)
            dx = float(sx) if abs(sx) >= SHAKE_ZERO else 0.0
            dy = float(sy) if abs(sy) >= SHAKE_ZERO else 0.0
        prev_gray = play_gray if luma >= 10.0 else None

        # Emote bubble candidates (skip black / fully white frames).
        dets: list[dict[str, Any]] = []
        if scene_id is not None and 10.0 <= luma <= 245.0:
            dets = _detect_emote_blobs(play)
        tracker.update(dets, frame_idx, native_fps, scene_id)

        t_arr.append(t)
        lum_arr.append(luma)
        b_arr.append(float(b_mean))
        g_arr.append(float(g_mean))
        r_arr.append(float(r_mean))
        dx_arr.append(dx)
        dy_arr.append(dy)
        scene_of_frame.append(scene_id)
        frame_idx += 1

    cap.release()
    tracker.flush()

    lum = np.asarray(lum_arr, dtype=np.float32)
    r = np.asarray(r_arr, dtype=np.float32)
    g = np.asarray(g_arr, dtype=np.float32)
    b = np.asarray(b_arr, dtype=np.float32)
    dx = np.asarray(dx_arr, dtype=np.float32)
    dy = np.asarray(dy_arr, dtype=np.float32)
    fps = effective_fps

    flashes = detect_flashes(lum, r, g, b, fps, scene_of_frame, t_arr=t_arr)
    shakes = detect_shakes(dx, dy, fps, scene_of_frame, t_arr=t_arr)
    fades = detect_fades(lum, fps, scene_of_frame, t_arr=t_arr)
    pans = detect_camera_pans(dx, dy, fps, scene_of_frame, t_arr=t_arr)
    emote_windows = sorted(tracker.finished, key=lambda e: (e["scene_id"], e["t_start"]))

    se_peaks: list[dict[str, Any]] = []
    audio_errors: list[str] = []
    scene_lookup = {str(s["scene_id"]): s for s in scenes}
    for sid, info in sorted(scene_lookup.items(), key=lambda kv: float(kv[1]["start_sec"])):
        if info.get("video_file") and Path(str(info["video_file"])).name != video_path.name:
            continue
        start = float(info["start_sec"])
        end = float(info["end_sec"])
        samples = decode_scene_audio(video_path, start, end - start)
        if samples is None:
            audio_errors.append(sid)
            continue
        for peak in detect_se_peaks_from_audio(samples):
            peak["scene_id"] = sid
            peak["t_s"] = round(start + float(peak["t_s"]), 3)
            se_peaks.append(peak)
    se_peaks.sort(key=lambda e: (e["scene_id"], e["t_s"]))

    filtered_events, strict_filter_meta = filter_events_in_window(
        {
            "flashes": flashes,
            "shakes": shakes,
            "fades": fades,
            "se_peaks": se_peaks,
            "emote_windows": emote_windows,
            "camera_pans": pans,
        },
        scenes,
    )
    flashes = filtered_events["flashes"]
    shakes = filtered_events["shakes"]
    fades = filtered_events["fades"]
    se_peaks = filtered_events["se_peaks"]
    emote_windows = filtered_events["emote_windows"]
    pans = filtered_events["camera_pans"]

    scene_counts = {
        sid: {
            "flashes": sum(1 for e in flashes if e["scene_id"] == sid),
            "shakes": sum(1 for e in shakes if e["scene_id"] == sid),
            "fades": sum(1 for e in fades if e["scene_id"] == sid),
            "se_peaks": sum(1 for e in se_peaks if e["scene_id"] == sid),
            "emote_windows": sum(1 for e in emote_windows if e["scene_id"] == sid),
            "camera_pans": sum(1 for e in pans if e["scene_id"] == sid),
        }
        for sid in scene_ids
    }

    return {
        "schema_version": "1.0",
        "tool": "tools/extract_scene_events_30fps.py",
        "deterministic": True,
        "video": video_path.name,
        "video_path": str(video_path),
        "native_fps": round(native_fps, 3),
        "analysis_fps": round(effective_fps, 3),
        "frame_step": step,
        "scanned_frames": len(t_arr),
        "scene_count": len(scene_ids),
        "thresholds": {
            "flash_white_dL": FLASH_WHITE_DL,
            "flash_white_luma_min": FLASH_WHITE_L_MIN,
            "flash_red_dR_minus_dG": FLASH_RED_DELTA,
            "flash_max_frames": FLASH_MAX_FRAMES,
            "shake_window_frames": SHAKE_WINDOW,
            "shake_min_reversals": SHAKE_MIN_REVERSALS,
            "shake_min_amp_px": SHAKE_MIN_AMP,
            "pan_min_speed_px_s": PAN_MIN_SPEED,
            "emote_min_frames": EMOTE_MIN_FRAMES,
        },
        "strict_window_filter": strict_filter_meta,
        "audio_errors": audio_errors,
        "scene_counts": scene_counts,
        "flashes": flashes,
        "shakes": shakes,
        "fades": fades,
        "se_peaks": se_peaks,
        "emote_windows": emote_windows,
        "camera_pans": pans,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="Standardized 30fps raw scene event detector")
    ap.add_argument("--area", type=int, default=None, help="area id (reads <area>/stages_video_index.json)")
    ap.add_argument("--area-dir", type=Path, default=None, help="override area directory")
    ap.add_argument("--video", type=Path, default=None, help="video file (with --scenes and --out)")
    ap.add_argument("--scenes", type=Path, default=None, help="scene index JSON (with --video)")
    ap.add_argument("--out", type=Path, default=None, help="output events_30fps.json")
    ap.add_argument("--fps", type=float, default=30.0, help="analysis fps cap (default 30)")
    args = ap.parse_args(argv)

    if args.area is not None:
        area_dir = args.area_dir or (ROOT / "build" / "out" / "story_reconstruct" / str(args.area))
        index_path = args.scenes or _find_scene_index(area_dir)
        if index_path is None:
            print(f"no scene index found under {area_dir}", file=sys.stderr)
            return 2
        out = args.out or (area_dir / "events_30fps.json")
    else:
        if args.video is None or args.scenes is None or args.out is None:
            ap.error("either --area, or --video/--scenes/--out, is required")
        index_path = args.scenes
        out = args.out
        area_dir = args.video.parent

    data = _load_scene_index(index_path)
    scenes = list(data.get("scenes") or [])
    videos_meta = data.get("videos") or {}

    # Group scenes by their video file; each video is scanned once.
    by_video: dict[str, list[dict[str, Any]]] = {}
    for s in scenes:
        raw = str(s.get("video_file") or "")
        if not raw:
            continue
        vp = _resolve_video_path(raw, area_dir)
        by_video.setdefault(str(vp), []).append(s)

    if not by_video:
        print("no scenes with a resolvable video", file=sys.stderr)
        return 2

    merged: dict[str, Any] | None = None
    for vp_str, group in sorted(by_video.items()):
        vp = Path(vp_str)
        print(f"scanning {vp.name} ({len(group)} scenes)...", flush=True)
        result = analyze_video(vp, group, videos_meta, fps_target=args.fps)
        print(
            f"  frames={result['scanned_frames']} flashes={len(result['flashes'])} "
            f"shakes={len(result['shakes'])} fades={len(result['fades'])} "
            f"se={len(result['se_peaks'])} emotes={len(result['emote_windows'])} "
            f"pans={len(result['camera_pans'])}",
            flush=True,
        )
        if merged is None:
            merged = result
        else:
            for key in EVENT_KEYS:
                merged[key].extend(result[key])
            merged["scanned_frames"] += result["scanned_frames"]
            merged["scene_count"] += result["scene_count"]
            merged["scene_counts"].update(result["scene_counts"])
            merged["audio_errors"].extend(result["audio_errors"])
            mf = merged.get("strict_window_filter")
            rf = result.get("strict_window_filter")
            if isinstance(mf, dict) and isinstance(rf, dict):
                mf["oow_violations"] = int(mf.get("oow_violations", 0)) + int(rf.get("oow_violations", 0))
                mf["unknown_scene"] = int(mf.get("unknown_scene", 0)) + int(rf.get("unknown_scene", 0))
                for k in EVENT_KEYS:
                    for field in ("raw", "unknown_scene", "oow_filtered", "internal_cut_filtered", "in_window"):
                        mf["by_category"][k][field] += rf["by_category"][k][field]
                mf["by_scene"].update(rf["by_scene"])

    assert merged is not None
    for key in ("flashes", "shakes", "fades", "se_peaks", "emote_windows", "camera_pans"):
        merged[key].sort(key=lambda e: (e.get("scene_id") or "", e.get("t_start", e.get("t_s", 0.0))))
    if args.area is not None:
        merged["area_id"] = args.area

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
