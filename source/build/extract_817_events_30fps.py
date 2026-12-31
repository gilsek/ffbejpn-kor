#!/usr/bin/env python3
"""Strict in-window 30fps event & timeline extractor for Area 817 (19 scenes).

Reuses the standardized detectors in ``tools/extract_scene_events_30fps.py``
(without modifying it) while scanning each scene strictly within its
``[t_start, t_end]`` bounds so zero out-of-window battle/exploration events leak
across inter-stage gaps.

Outputs (under ``build/out/story_reconstruct/817/``):
  - ``events_30fps/<scene_id>.json`` (19 per-scene rich metadata files:
    strict window check, BGM spectrum matching, camera pan/trajectory,
    dialogue box & KO line turns, actor cast & foreground motion windows,
    flashes, shakes, fades, emotes, SE transients)
  - ``events_30fps/index.json`` (per-scene counts & OOW=0 verification)
  - ``events_30fps.json`` (merged ``extract_scene_events_30fps.py`` schema for
    ``tools/qa_full_timeline.py`` compatibility, 0 OOW events)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/extract_817_events_30fps.py
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import extract_scene_events_30fps as es30  # noqa: E402

AREA_DIR = ROOT / "build" / "out" / "story_reconstruct" / "817"
INDEX_JSON = AREA_DIR / "stages_video_index.json"
DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_DIR = AREA_DIR / "events_30fps"
OUT_MERGED = AREA_DIR / "events_30fps.json"

VIDEO_W = es30.VIDEO_W        # 406
VIDEO_H = es30.VIDEO_H        # 720
WORLD_W = 640.0
SCALE_V_TO_W = WORLD_W / VIDEO_W
PLAY_X0 = es30.PLAY_X0        # 10
PLAY_X1 = es30.PLAY_X1        # 396
PLAY_Y0 = 12                  # jp_s1..s8 has no iOS status bar
PLAY_Y1 = 456                 # strictly above JP dialogue border (~307*1.5 = 460.5)


def _atomic_write_json(path: Path, doc: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _load_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(DIALOGUES_DIR.glob("817_s*_dialogues.json")):
        raw = json.loads(p.read_text(encoding="utf-8"))
        for sc in raw.get("scenes") or []:
            out[str(sc["scene_id"])] = sc
    return out


def _clamp_events_strict(
    events: list[dict[str, Any]],
    w0: float,
    w1: float,
    scene_id: str,
) -> tuple[list[dict[str, Any]], int]:
    """Filter/clamp events so t_start >= w0 and t_end <= w1 strictly."""
    kept: list[dict[str, Any]] = []
    dropped = 0
    for ev in events:
        if "t_s" in ev and "t_start" not in ev:
            ts = round(float(ev["t_s"]), 3)
            if w0 - 1e-6 <= ts <= w1 + 1e-6:
                ts_c = round(min(w1, max(w0, ts)), 3)
                e2 = dict(ev)
                e2["t_s"] = ts_c
                e2["rel_t_s"] = round(ts_c - w0, 3)
                e2["scene_id"] = scene_id
                kept.append(e2)
            else:
                dropped += 1
            continue

        t0 = float(ev.get("t_start", 0.0))
        t1 = float(ev.get("t_end", t0))
        if t1 < w0 - 1e-6 or t0 > w1 + 1e-6:
            dropped += 1
            continue
        t0_c = round(max(w0, t0), 3)
        t1_c = round(min(w1, t1), 3)
        if t1_c < t0_c:
            dropped += 1
            continue
        e2 = dict(ev)
        e2["scene_id"] = scene_id
        e2["t_start"] = t0_c
        e2["t_end"] = t1_c
        e2["rel_t_start"] = round(t0_c - w0, 3)
        e2["rel_t_end"] = round(t1_c - w0, 3)
        if "t_peak" in e2:
            tp = round(min(t1_c, max(t0_c, float(e2["t_peak"]))), 3)
            e2["t_peak"] = tp
            e2["rel_t_peak"] = round(tp - w0, 3)
        kept.append(e2)
    return kept, dropped


def _detect_fg_motion_windows(
    play_grays: list[np.ndarray],
    dx_arr: np.ndarray,
    dy_arr: np.ndarray,
    t_arr: list[float],
    lum_arr: np.ndarray,
    w0: float,
    w1: float,
    fps: float,
) -> list[dict[str, Any]]:
    """Detect foreground actor walk/animation bursts after compensating for camera pan."""
    n = len(play_grays)
    if n < 6:
        return []
    scores = np.zeros(n, dtype=np.float32)
    h, w = play_grays[0].shape
    for i in range(1, n):
        if lum_arr[i] < 14.0 or lum_arr[i - 1] < 14.0:
            continue
        # Only evaluate motion when frame-to-frame camera jump is moderate
        dx, dy = float(dx_arr[i]), float(dy_arr[i])
        if abs(dx) > 20.0 or abs(dy) > 20.0:
            continue
        if abs(dx) < 0.6 and abs(dy) < 0.6:
            diff = cv2.absdiff(play_grays[i], play_grays[i - 1])
        else:
            M = np.float32([[1.0, 0.0, -dx], [0.0, 1.0, -dy]])
            prev_warped = cv2.warpAffine(play_grays[i - 1], M, (w, h), borderMode=cv2.BORDER_REPLICATE)
            diff = cv2.absdiff(play_grays[i], prev_warped)
        # Count pixels with noticeable foreground change (> 18 gray levels)
        scores[i] = float((diff[8:-8, 8:-8] > 18.0).mean())

    # Active actor motion: >= 0.45% of playfield moving, sustained >= 5 frames
    active = scores >= 0.0045
    out: list[dict[str, Any]] = []
    for i0, i1 in es30._runs(active, gap=3):
        frames = i1 - i0 + 1
        if frames < 5:
            continue
        t_a = round(max(w0, float(t_arr[i0])), 3)
        t_b = round(min(w1, float(t_arr[i1]) + 1.0 / fps), 3)
        if t_b <= t_a:
            continue
        out.append({
            "t_start": t_a,
            "t_end": t_b,
            "rel_t_start": round(t_a - w0, 3),
            "rel_t_end": round(t_b - w0, 3),
            "frames": int(frames),
            "peak_motion_frac": round(float(scores[i0 : i1 + 1].max()), 4),
        })
    return out


def analyze_scene_strict(
    scene: dict[str, Any],
    video_path: Path,
    video_meta: dict[str, Any],
    dlg_doc: dict[str, Any] | None,
    cast_sprites: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    sid = str(scene["scene_id"])
    w0 = float(scene["t_start"])
    w1 = float(scene["t_end"])
    f0 = int(scene["start_frame"])
    f1 = int(scene["end_frame"])
    crop_x = tuple(int(x) for x in video_meta["portrait_crop_x"])

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"cannot open video {video_path}")
    native_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    fps = native_fps

    # Sequential grab from 0 or f0? Wait: seek close before f0 then grab to f0 for GOP safety & speed.
    seek_f = max(0, f0 - 90)
    if seek_f > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, seek_f)
    frame_idx = seek_f
    while frame_idx < f0:
        if not cap.grab():
            break
        frame_idx += 1

    t_arr: list[float] = []
    lum_arr: list[float] = []
    r_arr: list[float] = []
    g_arr: list[float] = []
    b_arr: list[float] = []
    dx_arr: list[float] = []
    dy_arr: list[float] = []
    play_grays_u8: list[np.ndarray] = []
    scene_of_frame: list[str | None] = []

    tracker = es30._EmoteTracker()
    prev_gray: np.ndarray | None = None
    win = cv2.createHanningWindow((PLAY_X1 - PLAY_X0, PLAY_Y1 - PLAY_Y0), cv2.CV_32F)

    while frame_idx <= f1:
        ok, fr = cap.read()
        if not ok:
            break
        t = frame_idx / native_fps
        if t < w0 - 0.04 or t > w1 + 0.04:
            frame_idx += 1
            continue
        cr = fr[:, crop_x[0] : crop_x[1]]
        if cr.shape[1] != VIDEO_W or cr.shape[0] != VIDEO_H:
            cr = cv2.resize(cr, (VIDEO_W, VIDEO_H), interpolation=cv2.INTER_AREA)

        gray = cv2.cvtColor(cr, cv2.COLOR_BGR2GRAY)
        play = cr[PLAY_Y0:PLAY_Y1, PLAY_X0:PLAY_X1]
        play_gray_u8 = gray[PLAY_Y0:PLAY_Y1, PLAY_X0:PLAY_X1]
        play_gray = play_gray_u8.astype(np.float32)

        b_mean, g_mean, r_mean, _ = cv2.mean(play)
        luma = float(play_gray_u8.mean())

        if prev_gray is None or luma < 10.0:
            dx = dy = 0.0
        else:
            (sx, sy), _resp = cv2.phaseCorrelate(prev_gray, play_gray, win)
            dx = float(sx) if abs(sx) >= es30.SHAKE_ZERO else 0.0
            dy = float(sy) if abs(sy) >= es30.SHAKE_ZERO else 0.0
        prev_gray = play_gray if luma >= 10.0 else None

        dets: list[dict[str, Any]] = []
        if 10.0 <= luma <= 245.0:
            dets = es30._detect_emote_blobs(play)
        tracker.update(dets, frame_idx, native_fps, sid)

        t_arr.append(t)
        lum_arr.append(luma)
        b_arr.append(float(b_mean))
        g_arr.append(float(g_mean))
        r_arr.append(float(r_mean))
        dx_arr.append(dx)
        dy_arr.append(dy)
        play_grays_u8.append(play_gray_u8)
        scene_of_frame.append(sid)
        frame_idx += 1

    cap.release()
    tracker.flush(sid)

    lum = np.asarray(lum_arr, dtype=np.float32)
    r = np.asarray(r_arr, dtype=np.float32)
    g = np.asarray(g_arr, dtype=np.float32)
    b = np.asarray(b_arr, dtype=np.float32)
    dx_np = np.asarray(dx_arr, dtype=np.float32)
    dy_np = np.asarray(dy_arr, dtype=np.float32)

    raw_flashes = es30.detect_flashes(lum, r, g, b, fps, scene_of_frame, t_arr=t_arr)
    raw_shakes = es30.detect_shakes(dx_np, dy_np, fps, scene_of_frame, t_arr=t_arr)
    raw_fades = es30.detect_fades(lum, fps, scene_of_frame, t_arr=t_arr)
    raw_pans = es30.detect_camera_pans(dx_np, dy_np, fps, scene_of_frame, t_arr=t_arr)
    raw_emotes = sorted(tracker.finished, key=lambda e: e["t_start"])

    raw_se: list[dict[str, Any]] = []
    samples = es30.decode_scene_audio(video_path, w0, max(0.1, w1 - w0))
    if samples is not None:
        for pk in es30.detect_se_peaks_from_audio(samples):
            pk["scene_id"] = sid
            pk["t_s"] = round(w0 + float(pk["t_s"]), 3)
            raw_se.append(pk)
    raw_se.sort(key=lambda e: e["t_s"])

    # Strict in-window filtering & clamping
    flashes, d_fl = _clamp_events_strict(raw_flashes, w0, w1, sid)
    shakes, d_sh = _clamp_events_strict(raw_shakes, w0, w1, sid)
    fades, d_fa = _clamp_events_strict(raw_fades, w0, w1, sid)
    pans, d_pa = _clamp_events_strict(raw_pans, w0, w1, sid)
    emotes, d_em = _clamp_events_strict(raw_emotes, w0, w1, sid)
    se_peaks, d_se = _clamp_events_strict(raw_se, w0, w1, sid)

    for p in pans:
        p["dx_world"] = round(float(p["dx"]) * SCALE_V_TO_W, 2)
        p["dy_world"] = round(float(p["dy"]) * SCALE_V_TO_W, 2)
        p["speed_world_px_per_s"] = round(float(p["speed_px_per_s"]) * SCALE_V_TO_W, 2)

    # Camera cumulative trajectory sampled at 1Hz + pan bounds
    cum_x = np.cumsum(dx_np) * SCALE_V_TO_W
    cum_y = np.cumsum(dy_np) * SCALE_V_TO_W
    cam_traj = []
    for k in range(0, len(t_arr), 30):
        cam_traj.append({
            "t_s": round(float(t_arr[k]), 3),
            "rel_t_s": round(float(t_arr[k]) - w0, 3),
            "dx_world": round(float(cum_x[k]), 1),
            "dy_world": round(float(cum_y[k]), 1),
        })

    fg_motion = _detect_fg_motion_windows(play_grays_u8, dx_np, dy_np, t_arr, lum, w0, w1, fps)

    # BGM spectrum matching strictly bounded to [w0, w1]
    bgm_segs = []
    for bs in scene.get("bgm_segments") or []:
        t0_b = round(max(w0, float(bs["t_start"])), 3)
        t1_b = round(min(w1, float(bs["t_end"])), 3)
        if t1_b > t0_b:
            bgm_segs.append({
                "bgm_id": int(bs["bgm_id"]),
                "acb": bs["acb"],
                "t_start": t0_b,
                "t_end": t1_b,
                "rel_t_start": round(t0_b - w0, 3),
                "rel_t_end": round(t1_b - w0, 3),
                "corr": bs.get("corr"),
                "max_corr": bs.get("max_corr"),
                "chroma_corr": bs.get("chroma_corr"),
                "mfcc_corr": bs.get("mfcc_corr"),
                "low_confidence": bool(bs.get("low_confidence", False)),
            })

    # Dialogue box & line turns + cast actor metadata
    dlg_boxes = []
    for db in scene.get("dialogue_box_intervals") or []:
        t0_d = round(max(w0, float(db["start_sec"])), 3)
        t1_d = round(min(w1, float(db["end_sec"])), 3)
        if t1_d > t0_d:
            dlg_boxes.append({
                "t_start": t0_d,
                "t_end": t1_d,
                "rel_t_start": round(t0_d - w0, 3),
                "rel_t_end": round(t1_d - w0, 3),
                "start_frame": int(db["start_frame"]),
                "end_frame": int(db["end_frame"]),
            })

    dlg_lines_raw = []
    for dl in scene.get("dialogue_line_intervals") or []:
        t0_d = round(max(w0, float(dl["start_sec"])), 3)
        t1_d = round(min(w1, float(dl["end_sec"])), 3)
        if t1_d > t0_d:
            dlg_lines_raw.append({
                "i": int(dl["i"]),
                "t_start": t0_d,
                "t_end": t1_d,
                "rel_t_start": round(t0_d - w0, 3),
                "rel_t_end": round(t1_d - w0, 3),
            })

    cast_counts: dict[str, dict[str, Any]] = {}
    actor_turns: list[dict[str, Any]] = []
    sprite_by_ko = {sp["ko_name"]: sp for sp in cast_sprites}
    if dlg_doc:
        for row in dlg_doc.get("dialogue") or []:
            sp_ko = str(row.get("ko_speaker") or row.get("speaker") or "")
            sp_actor = str(row.get("speaker_actor") or "")
            sp_tag = str(row.get("speaker_tag") or "")
            rt0 = float(row.get("t_start", w0))
            rt1 = float(row.get("t_end", rt0))
            rt0_c = round(max(w0, rt0), 3)
            rt1_c = round(min(w1, max(rt0_c, rt1)), 3)
            actor_turns.append({
                "row_id": str(row.get("row_id")),
                "page_index": int(row.get("page_index", 0)),
                "speaker_actor": sp_actor,
                "speaker_tag": sp_tag,
                "speaker_ko": sp_ko,
                "t_start": rt0_c,
                "t_end": rt1_c,
                "rel_t_start": round(rt0_c - w0, 3),
                "rel_t_end": round(rt1_c - w0, 3),
            })
            key = f"{sp_tag}|{sp_ko}"
            if key not in cast_counts:
                sp_meta = sprite_by_ko.get(sp_ko)
                cast_counts[key] = {
                    "speaker_actor": sp_actor,
                    "speaker_tag": sp_tag,
                    "speaker_ko": sp_ko,
                    "speaker_jp": str(row.get("jp_speaker") or ""),
                    "npc_sprite_id": sp_meta["npc_sprite_id"] if sp_meta else None,
                    "line_count": 0,
                }
            cast_counts[key]["line_count"] += 1

    # Verify strict 0 OOW across all exported event arrays
    oow_violations = 0
    for lst in (flashes, shakes, fades, pans, emotes, bgm_segs, dlg_boxes, dlg_lines_raw):
        for ev in lst:
            if float(ev["t_start"]) < w0 - 1e-6 or float(ev["t_end"]) > w1 + 1e-6:
                oow_violations += 1
    for pk in se_peaks:
        if float(pk["t_s"]) < w0 - 1e-6 or float(pk["t_s"]) > w1 + 1e-6:
            oow_violations += 1
    assert oow_violations == 0, f"{sid}: {oow_violations} OOW events detected!"

    scene_doc = {
        "schema_version": "1.0",
        "area_id": 817,
        "scene_id": sid,
        "stage": int(scene["stage"]),
        "mission_id": str(scene["mission_id"]),
        "title": {
            "jp": scene["title_jp"],
            "en": scene["title_en"],
            "ko": scene["title_ko"],
        },
        "video": {
            "file": video_path.name,
            "path": str(scene["video_file"]),
            "fps": round(fps, 3),
            "portrait_crop_x": list(crop_x),
            "dialogue_border_y": int(video_meta.get("dialogue_border_y", 308)),
            "scanned_frames": len(t_arr),
        },
        "window": {
            "t_start": w0,
            "t_end": w1,
            "start_frame": f0,
            "end_frame": f1,
            "duration_sec": round(w1 - w0, 3),
            "oow_dropped_raw": d_fl + d_sh + d_fa + d_pa + d_em + d_se,
            "oow_violations": oow_violations,
            "strict_in_window_pass": True,
        },
        "counts": {
            "flashes": len(flashes),
            "shakes": len(shakes),
            "fades": len(fades),
            "se_peaks": len(se_peaks),
            "emote_windows": len(emotes),
            "camera_pans": len(pans),
            "fg_motion_windows": len(fg_motion),
            "bgm_segments": len(bgm_segs),
            "dialogue_boxes": len(dlg_boxes),
            "dialogue_lines_detected": len(dlg_lines_raw),
            "ko_dialogue_lines": len(actor_turns),
        },
        "bgm": {
            "declared_bgm_ids": [int(x) for x in (scene.get("declared_bgm_ids") or [])],
            "matching_method": "32-band log-spectrogram + 12-bin chromagram + 13-bin MFCC vs ffbejpdata .acb",
            "segments": bgm_segs,
        },
        "camera": {
            "pan_bounds_world_est": {
                "dx_min": round(float(cum_x.min()), 1) if cum_x.size else 0.0,
                "dx_max": round(float(cum_x.max()), 1) if cum_x.size else 0.0,
                "dy_min": round(float(cum_y.min()), 1) if cum_y.size else 0.0,
                "dy_max": round(float(cum_y.max()), 1) if cum_y.size else 0.0,
            },
            "camera_pans": pans,
            "trajectory_1hz": cam_traj,
        },
        "dialogue_box_timeline": {
            "box_intervals": dlg_boxes,
            "detected_line_intervals": dlg_lines_raw,
        },
        "actor_timeline": {
            "cast_speakers": list(cast_counts.values()),
            "dialogue_turns": actor_turns,
            "fg_motion_windows": fg_motion,
        },
        "flashes": flashes,
        "shakes": shakes,
        "fades": fades,
        "emote_windows": emotes,
        "se_peaks": se_peaks,
    }

    # Standard es30 event subset for merged events_30fps.json (keeping exact es30 keys)
    def _strip_rel(lst: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out_l = []
        for x in lst:
            y = {k: v for k, v in x.items() if not k.startswith("rel_") and k not in ("dx_world", "dy_world", "speed_world_px_per_s")}
            out_l.append(y)
        return out_l

    merged_sub = {
        "flashes": _strip_rel(flashes),
        "shakes": _strip_rel(shakes),
        "fades": _strip_rel(fades),
        "se_peaks": _strip_rel(se_peaks),
        "emote_windows": _strip_rel(emotes),
        "camera_pans": _strip_rel(pans),
    }
    return scene_doc, merged_sub


def main() -> int:
    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    dlgs = _load_dialogues()
    videos_meta = idx.get("videos") or {}
    cast_sprites = idx.get("surviving_cast_sprites") or []

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    merged: dict[str, Any] = {
        "schema_version": "1.0",
        "tool": "build/extract_817_events_30fps.py",
        "area_id": 817,
        "deterministic": True,
        "strict_in_window": True,
        "native_fps": 30.0,
        "analysis_fps": 30.0,
        "frame_step": 1,
        "scanned_frames": 0,
        "scene_count": 0,
        "thresholds": {
            "flash_white_dL": es30.FLASH_WHITE_DL,
            "flash_white_luma_min": es30.FLASH_WHITE_L_MIN,
            "flash_red_dR_minus_dG": es30.FLASH_RED_DELTA,
            "flash_max_frames": es30.FLASH_MAX_FRAMES,
            "shake_window_frames": es30.SHAKE_WINDOW,
            "shake_min_reversals": es30.SHAKE_MIN_REVERSALS,
            "shake_min_amp_px": es30.SHAKE_MIN_AMP,
            "pan_min_speed_px_s": es30.PAN_MIN_SPEED,
            "emote_min_frames": es30.EMOTE_MIN_FRAMES,
        },
        "audio_errors": [],
        "scene_counts": {},
        "flashes": [],
        "shakes": [],
        "fades": [],
        "se_peaks": [],
        "emote_windows": [],
        "camera_pans": [],
    }

    index_rows = []
    for scene in idx["scenes"]:
        sid = str(scene["scene_id"])
        vp = ROOT / str(scene["video_file"])
        vmeta = videos_meta[vp.name]
        s_doc, m_sub = analyze_scene_strict(scene, vp, vmeta, dlgs.get(sid), cast_sprites)

        _atomic_write_json(OUT_DIR / f"{sid}.json", s_doc)

        c = s_doc["counts"]
        merged["scanned_frames"] += s_doc["video"]["scanned_frames"]
        merged["scene_count"] += 1
        merged["scene_counts"][sid] = {
            "flashes": c["flashes"],
            "shakes": c["shakes"],
            "fades": c["fades"],
            "se_peaks": c["se_peaks"],
            "emote_windows": c["emote_windows"],
            "camera_pans": c["camera_pans"],
        }
        for k in ("flashes", "shakes", "fades", "se_peaks", "emote_windows", "camera_pans"):
            merged[k].extend(m_sub[k])

        index_rows.append({
            "scene_id": sid,
            "stage": s_doc["stage"],
            "title_ko": s_doc["title"]["ko"],
            "window": [s_doc["window"]["t_start"], s_doc["window"]["t_end"]],
            "oow_violations": s_doc["window"]["oow_violations"],
            "counts": c,
            "bgm_ids": [b["bgm_id"] for b in s_doc["bgm"]["segments"]],
            "file": f"build/out/story_reconstruct/817/events_30fps/{sid}.json",
        })
        print(
            f"  {sid} ({s_doc['title']['ko']}): frames={s_doc['video']['scanned_frames']} "
            f"fl={c['flashes']} sh={c['shakes']} fa={c['fades']} se={c['se_peaks']} "
            f"em={c['emote_windows']} pan={c['camera_pans']} fg={c['fg_motion_windows']} oow=0",
            flush=True,
        )

    for k in ("flashes", "shakes", "fades", "se_peaks", "emote_windows", "camera_pans"):
        merged[k].sort(key=lambda e: (e.get("scene_id") or "", e.get("t_start", e.get("t_s", 0.0))))

    index_doc = {
        "schema_version": "1.0",
        "area_id": 817,
        "scene_count": len(index_rows),
        "strict_in_window_pass": True,
        "total_oow_violations": sum(r["oow_violations"] for r in index_rows),
        "scenes": index_rows,
    }
    _atomic_write_json(OUT_DIR / "index.json", index_doc)
    _atomic_write_json(OUT_MERGED, merged)
    print(f"DONE extract_817_events_30fps in {time.time() - t0:.1f}s -> {OUT_DIR} & {OUT_MERGED}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
