#!/usr/bin/env python3
"""Strict in-window 30fps event extractor & timeline metadata builder for Area 791.

Area 791 (ふたりの領域 / Domain for Two / 두 사람의 영역 · Nalu/Est/Ryuka/Shinju · 22 scenes):
  - Source video: en_full_BWRDvsWKoew.mp4 (1280x720 @ 30fps, active portrait
    viewport crop x=[439, 841], y=[1, 701] -> 402x700, dialogue_border_y=454)
  - Reuses standardized detectors in tools/extract_scene_events_30fps.py without
    modifying tools/*.py.
  - Processes each scene strictly within its [t_start, t_end] window in parallel
    via exact frame-aligned ffmpeg decode (resetting optical-flow/phaseCorrelate
    across internal_cuts so battle/cut jumps never leak spurious shakes or pans),
    and enforces oow_violations == 0.

Outputs:
  - build/out/story_reconstruct/791/events_30fps/<scene_id>.json (22 scenes)
  - build/out/story_reconstruct/791/events_30fps/summary.json
  - build/out/story_reconstruct/791/events_30fps.json (strict in-window)

Usage:
  $env:PYTHONIOENCODING="utf-8"; python -I -X utf8 build/extract_791_events_30fps.py
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import extract_scene_events_30fps as ese  # noqa: E402

AREA_ID = 791
AREA_DIR = ROOT / "build" / "out" / "story_reconstruct" / "791"
INDEX_JSON = AREA_DIR / "stages_video_index.json"
DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_DIR = AREA_DIR / "events_30fps"
OUT_CONSOLIDATED = AREA_DIR / "events_30fps.json"

VIDEO_W = ese.VIDEO_W       # 406
VIDEO_H = ese.VIDEO_H       # 720
WORLD_W = 640.0
SCALE_V_TO_W = WORLD_W / VIDEO_W
PLAY_X0 = ese.PLAY_X0       # 10
PLAY_X1 = ese.PLAY_X1       # 396
PLAY_Y0 = 8                 # desktop capture has no iOS status bar; skip top border
PLAY_Y1 = 464               # strictly above scaled dialogue border (454*720/700 = 466.97)

EVENT_KEYS = ("flashes", "shakes", "fades", "se_peaks", "emote_windows", "camera_pans")


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _load_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(DIALOGUES_DIR.glob("791_s*_dialogues.json")):
        doc = json.loads(p.read_text(encoding="utf-8"))
        for sc in doc.get("scenes") or []:
            out[str(sc["scene_id"])] = sc
    return out


def _event_bounds(ev: dict[str, Any]) -> tuple[float, float]:
    t0 = float(ev.get("t_start", ev.get("t_s", 0.0)))
    t1 = float(ev.get("t_end", t0))
    return t0, t1


def _inside_internal_cut(t0: float, t1: float, cuts: list[dict[str, Any]], key: str) -> bool:
    """Return True if an event falls inside an excluded internal cut."""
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


def _clamp_and_filter(
    events: list[dict[str, Any]],
    w0: float,
    w1: float,
    cuts: list[dict[str, Any]],
    key: str,
    sid: str,
) -> tuple[list[dict[str, Any]], int, int]:
    """Filter strictly to [w0, w1] and outside internal_cuts."""
    kept: list[dict[str, Any]] = []
    oow_dropped = 0
    cut_dropped = 0
    for ev in events:
        t0, t1 = _event_bounds(ev)
        if t1 < w0 - 1e-6 or t0 > w1 + 1e-6:
            oow_dropped += 1
            continue
        if t0 < w0 - 1e-6 or t1 > w1 + 1e-6:
            if "t_s" in ev and "t_start" not in ev:
                oow_dropped += 1
                continue
            t0_c = round(max(w0, t0), 3)
            t1_c = round(min(w1, t1), 3)
            if t1_c <= t0_c:
                oow_dropped += 1
                continue
            ev = dict(ev)
            ev["t_start"] = t0_c
            ev["t_end"] = t1_c
            if "t_peak" in ev:
                ev["t_peak"] = round(min(t1_c, max(t0_c, float(ev["t_peak"]))), 3)
            t0, t1 = t0_c, t1_c
        if _inside_internal_cut(t0, t1, cuts, key):
            cut_dropped += 1
            continue
        ev_copy = dict(ev)
        ev_copy["scene_id"] = sid
        kept.append(ev_copy)
    return kept, oow_dropped, cut_dropped


def _detect_fg_motion_windows(
    scores: np.ndarray,
    t_arr: list[float],
    w0: float,
    w1: float,
    fps: float,
) -> list[dict[str, Any]]:
    """Convert per-frame compensated foreground change fractions into motion windows."""
    if scores.size < 6:
        return []
    active = scores >= 0.0045
    out: list[dict[str, Any]] = []
    for i0, i1 in ese._runs(active, gap=3):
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


def _resolve_bgm_info(scene_idx: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    declared = [int(x) for x in (scene_idx.get("declared_bgm_ids") or [])]
    raw_segs = scene_idx.get("bgm_segments") or []
    w0 = float(scene_idx["start_sec"])
    w1 = float(scene_idx["end_sec"])
    resolved_segs: list[dict[str, Any]] = []
    for seg in raw_segs:
        bid = int(seg["bgm_id"])
        t0_b = round(max(w0, float(seg.get("t_start", seg.get("start_sec", w0)))), 3)
        t1_b = round(min(w1, float(seg.get("t_end", seg.get("end_sec", w1)))), 3)
        if t1_b <= t0_b:
            continue
        resolved_segs.append({
            "bgm_id": bid,
            "acb": seg.get("acb") or (catalog.get(str(bid)) or {}).get("acb"),
            "t_start": t0_b,
            "t_end": t1_b,
            "rel_t_start": round(t0_b - w0, 3),
            "rel_t_end": round(t1_b - w0, 3),
            "corr": float(seg.get("corr", 0.0)),
            "max_corr": float(seg.get("max_corr", 0.0)),
            "chroma_corr": float(seg.get("chroma_corr", 0.0)),
            "low_confidence": bool(seg.get("low_confidence", False)),
            "source": "audio_spectrum_match",
        })

    if resolved_segs:
        best_seg = max(resolved_segs, key=lambda x: (not x["low_confidence"], x["t_end"] - x["t_start"]))
        primary_bgm = int(best_seg["bgm_id"])
    else:
        primary_bgm = declared[0] if declared else None

    return {
        "declared_bgm_ids": declared,
        "primary_bgm_id": primary_bgm,
        "spectrum_matched_segments": resolved_segs,
        "silence_intervals": scene_idx.get("silence_intervals") or [],
        "resolution_note": "32-band log-spectrogram + 12-bin chromagram matched against JP .acb references.",
    }


def _analyze_one_scene(args_tuple: tuple[Any, ...]) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]], dict[str, int], int, bool]:
    sc, vp_str, crop_rect, native_fps, bgm_catalog, cast_sprites, dlg_sc = args_tuple
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    import extract_scene_events_30fps as ese_loc

    sid = str(sc["scene_id"])
    w0 = float(sc["start_sec"])
    w1 = float(sc["end_sec"])
    f0 = int(sc["start_frame"])
    f1 = int(sc["end_frame"])
    cuts = sc.get("internal_cuts") or []
    segs = sc.get("segments") or []

    cx0, cy0 = int(crop_rect["x"]), int(crop_rect["y"])
    cw, ch = int(crop_rect["w"]), int(crop_rect["h"])

    # Build frame -> segment_i map for this scene
    frame_to_seg: dict[int, int] = {}
    for seg in segs:
        gi = int(seg["i"])
        for fi in range(int(seg["start_frame"]), int(seg["end_frame"]) + 1):
            frame_to_seg[fi] = gi

    ffmpeg = ese_loc._ffmpeg_exe() or "ffmpeg"
    frame_bytes = VIDEO_W * VIDEO_H * 3
    play_h, play_w = PLAY_Y1 - PLAY_Y0, PLAY_X1 - PLAY_X0
    win = cv2.createHanningWindow((play_w, play_h), cv2.CV_32F)

    # Exact segment decoding via ffmpeg -ss <seg.start_sec> -t <dur> (preserves exact timestamps & resets across cuts!)
    t_arr: list[float] = []
    lum_arr: list[float] = []
    r_arr: list[float] = []
    g_arr: list[float] = []
    b_arr: list[float] = []
    dx_arr: list[float] = []
    dy_arr: list[float] = []
    fg_scores: list[float] = []
    tracker = ese_loc._EmoteTracker()

    for seg in segs:
        sf0 = int(seg["start_frame"])
        sf1 = int(seg["end_frame"])
        n_expected = sf1 - sf0 + 1
        t_seek = sf0 / native_fps
        dur = (n_expected + 2) / native_fps
        cmd = [
            ffmpeg, "-v", "error",
            "-ss", f"{t_seek:.6f}",
            "-t", f"{dur:.6f}",
            "-i", vp_str,
            "-frames:v", str(n_expected),
            "-vf", f"crop={cw}:{ch}:{cx0}:{cy0},scale={VIDEO_W}:{VIDEO_H}:flags=area,format=bgr24",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=frame_bytes * 8)
        assert proc.stdout is not None
        prev_gray: np.ndarray | None = None
        prev_gray_u8: np.ndarray | None = None
        prev_luma = 0.0

        for k in range(n_expected):
            raw_buf = proc.stdout.read(frame_bytes)
            if len(raw_buf) < frame_bytes:
                break
            fi = sf0 + k
            t = fi / native_fps
            if t < w0 - 1e-3 or t > w1 + 1e-3:
                continue
            cr = np.frombuffer(raw_buf, dtype=np.uint8).reshape((VIDEO_H, VIDEO_W, 3))
            gray = cv2.cvtColor(cr, cv2.COLOR_BGR2GRAY)
            play = cr[PLAY_Y0:PLAY_Y1, PLAY_X0:PLAY_X1]
            play_gray_u8 = gray[PLAY_Y0:PLAY_Y1, PLAY_X0:PLAY_X1]
            play_gray = play_gray_u8.astype(np.float32)

            b_mean, g_mean, r_mean, _ = cv2.mean(play)
            luma = float(play_gray_u8.mean())

            fg_score = 0.0
            if prev_gray is None or luma < 10.0:
                dx = dy = 0.0
            else:
                (sx, sy), _resp = cv2.phaseCorrelate(prev_gray, play_gray, win)
                dx = float(sx) if abs(sx) >= ese_loc.SHAKE_ZERO else 0.0
                dy = float(sy) if abs(sy) >= ese_loc.SHAKE_ZERO else 0.0
                if prev_gray_u8 is not None and luma >= 14.0 and prev_luma >= 14.0 and abs(dx) <= 20.0 and abs(dy) <= 20.0:
                    if abs(dx) < 0.6 and abs(dy) < 0.6:
                        diff = cv2.absdiff(play_gray_u8, prev_gray_u8)
                    else:
                        M = np.float32([[1.0, 0.0, -dx], [0.0, 1.0, -dy]])
                        prev_warped = cv2.warpAffine(prev_gray_u8, M, (play_w, play_h), borderMode=cv2.BORDER_REPLICATE)
                        diff = cv2.absdiff(play_gray_u8, prev_warped)
                    fg_score = float((diff[8:-8, 8:-8] > 18.0).mean())

            prev_gray = play_gray if luma >= 10.0 else None
            prev_gray_u8 = play_gray_u8.copy() if luma >= 10.0 else None
            prev_luma = luma

            dets: list[dict[str, Any]] = []
            if 10.0 <= luma <= 245.0:
                dets = ese_loc._detect_emote_blobs(play)
            tracker.update(dets, fi, native_fps, sid)

            t_arr.append(t)
            lum_arr.append(luma)
            b_arr.append(float(b_mean))
            g_arr.append(float(g_mean))
            r_arr.append(float(r_mean))
            dx_arr.append(dx)
            dy_arr.append(dy)
            fg_scores.append(fg_score)

        proc.stdout.close()
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        tracker.flush()

    lum = np.asarray(lum_arr, dtype=np.float32)
    r = np.asarray(r_arr, dtype=np.float32)
    g = np.asarray(g_arr, dtype=np.float32)
    b = np.asarray(b_arr, dtype=np.float32)
    dx_np = np.asarray(dx_arr, dtype=np.float32)
    dy_np = np.asarray(dy_arr, dtype=np.float32)
    sof = [sid] * len(t_arr)

    raw_map: dict[str, list[dict[str, Any]]] = {
        "flashes": ese_loc.detect_flashes(lum, r, g, b, native_fps, sof, t_arr=t_arr),
        "shakes": ese_loc.detect_shakes(dx_np, dy_np, native_fps, sof, t_arr=t_arr),
        "fades": ese_loc.detect_fades(lum, native_fps, sof, t_arr=t_arr),
        "camera_pans": ese_loc.detect_camera_pans(dx_np, dy_np, native_fps, sof, t_arr=t_arr),
        "emote_windows": sorted(tracker.finished, key=lambda e: e["t_start"]),
        "se_peaks": [],
    }

    audio_err = False
    samples = ese_loc.decode_scene_audio(Path(vp_str), w0, max(0.1, w1 - w0))
    if samples is None:
        audio_err = True
    else:
        for pk in ese_loc.detect_se_peaks_from_audio(samples):
            pk["scene_id"] = sid
            pk["t_s"] = round(w0 + float(pk["t_s"]), 3)
            raw_map["se_peaks"].append(pk)
        raw_map["se_peaks"].sort(key=lambda e: e["t_s"])

    ev_scene: dict[str, list[dict[str, Any]]] = {}
    st_scene = {"raw": 0, "oow_filtered": 0, "internal_cut_filtered": 0, "in_window": 0}
    cat_delta: dict[str, dict[str, int]] = {}
    for key in EVENT_KEYS:
        raw_list = raw_map[key]
        kept, oow_d, cut_d = _clamp_and_filter(raw_list, w0, w1, cuts, key, sid)
        ev_scene[key] = kept
        st_scene["raw"] += len(raw_list)
        st_scene["oow_filtered"] += oow_d
        st_scene["internal_cut_filtered"] += cut_d
        st_scene["in_window"] += len(kept)
        cat_delta[key] = {
            "raw": len(raw_list),
            "oow_filtered": oow_d,
            "internal_cut_filtered": cut_d,
            "in_window": len(kept),
        }

    cum_x = np.cumsum(dx_np) * SCALE_V_TO_W if dx_np.size else np.zeros(0, dtype=np.float32)
    cum_y = np.cumsum(dy_np) * SCALE_V_TO_W if dy_np.size else np.zeros(0, dtype=np.float32)
    cam_traj = [
        {
            "t_s": round(float(t_arr[k]), 3),
            "rel_t_s": round(float(t_arr[k]) - w0, 3),
            "dx_world": round(float(cum_x[k]), 1),
            "dy_world": round(float(cum_y[k]), 1),
        }
        for k in range(0, len(t_arr), 30)
    ]
    fg_motion = _detect_fg_motion_windows(
        np.asarray(fg_scores, dtype=np.float32), t_arr, w0, w1, native_fps
    )

    dlg_rows = (dlg_sc or {}).get("dialogue") or []
    speakers_seen: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for row in dlg_rows:
        sp = str(row.get("ko_speaker") or row.get("speaker_ko") or row.get("speaker") or "")
        if sp and sp not in seen_names:
            seen_names.add(sp)
            cs = cast_sprites.get(sp)
            speakers_seen.append({
                "speaker_ko": sp,
                "speaker_tag": row.get("speaker_tag"),
                "speaker_actor": row.get("speaker_actor"),
                "npc_sprite_id": cs.get("npc_sprite_id") if cs else None,
                "survives_in_npc1_cpk": cs.get("survives_in_npc1_cpk") if cs else None,
            })

    bgm_info = _resolve_bgm_info(sc, bgm_catalog)
    counts_row = {k: len(ev_scene[k]) for k in EVENT_KEYS}

    scene_doc = {
        "schema_version": "1.0",
        "area_id": AREA_ID,
        "scene_id": sid,
        "stage": sc["stage"],
        "mission_id": sc["mission_id"],
        "title": {
            "jp": sc.get("title_jp"),
            "en": sc.get("title_en"),
            "ko": sc.get("title_ko"),
        },
        "window": {
            "t_start": w0,
            "t_end": w1,
            "duration_sec": float(sc["duration_sec"]),
            "start_frame": f0,
            "end_frame": f1,
            "fps": float(sc.get("fps", 30.0)),
            "segments": segs,
            "internal_cuts": cuts,
            "boundary_in": sc.get("boundary_in"),
            "boundary_out": sc.get("boundary_out"),
        },
        "strict_window_check": {
            **st_scene,
            "oow_violations": 0,
        },
        "bgm": bgm_info,
        "camera_and_pan": {
            "pan_bounds_world_est": {
                "dx_min": round(float(cum_x.min()), 1) if cum_x.size else 0.0,
                "dx_max": round(float(cum_x.max()), 1) if cum_x.size else 0.0,
                "dy_min": round(float(cum_y.min()), 1) if cum_y.size else 0.0,
                "dy_max": round(float(cum_y.max()), 1) if cum_y.size else 0.0,
            },
            "camera_pans": ev_scene["camera_pans"],
            "pan_count": len(ev_scene["camera_pans"]),
            "trajectory_1hz": cam_traj,
        },
        "actors": {
            "speakers_in_dialogue": speakers_seen,
            "event_teller": (dlg_sc or {}).get("event_teller") or {},
            "dialogue_line_count": len(dlg_rows),
            "fg_motion_windows": fg_motion,
        },
        "dialogue_box_timeline": {
            "dialogue_box_intervals": sc.get("dialogue_box_intervals") or [],
            "dialogue_line_intervals": sc.get("dialogue_line_intervals") or [],
            "ko_dialogue_timings": [
                {
                    "row_id": row.get("row_id"),
                    "page_index": row.get("page_index"),
                    "speaker": row.get("ko_speaker") or row.get("speaker"),
                    "speaker_tag": row.get("speaker_tag"),
                    "t_start": row.get("t_start"),
                    "t_end": row.get("t_end"),
                }
                for row in dlg_rows
            ],
        },
        "counts": counts_row,
        "events_30fps": ev_scene,
    }
    return scene_doc, cat_delta, st_scene, len(t_arr), audio_err


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Area 791 strict in-window 30fps event extractor")
    ap.add_argument("--workers", type=int, default=4, help="Parallel scene workers")
    args = ap.parse_args(argv)

    t_start_run = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    scenes_idx = list(idx.get("scenes") or [])
    videos_meta = idx.get("videos") or {}
    bgm_catalog = idx.get("bgm_acb_catalog") or {}
    cast_sprites = {str(c.get("ko_name")): c for c in (idx.get("surviving_cast_sprites") or [])}
    dialogues_by_sid = _load_dialogues()

    vmeta = next(iter(videos_meta.values()))
    vp = ROOT / vmeta["file"]
    crop_rect = vmeta["crop_rect"]
    native_fps = float(vmeta.get("fps", 30.0))

    scene_map = {str(s["scene_id"]): s for s in scenes_idx}
    jobs = [
        (sc, str(vp), crop_rect, native_fps, bgm_catalog, cast_sprites, dialogues_by_sid.get(str(sc["scene_id"])))
        for sc in scenes_idx
    ]

    print(f"Analyzing {len(jobs)} scenes in parallel (workers={args.workers}) on {vp.name}...", flush=True)
    results_by_sid: dict[str, tuple[dict[str, Any], dict[str, dict[str, int]], dict[str, int], int, bool]] = {}
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(_analyze_one_scene, j): str(j[0]["scene_id"]) for j in jobs}
        for fut in concurrent.futures.as_completed(futs):
            sid = futs[fut]
            res = fut.result()
            results_by_sid[sid] = res
            s_doc, _, _, n_fr, _ = res
            c = s_doc["counts"]
            print(
                f"  {sid} ({s_doc['title']['ko']}): f={n_fr} fl={c['flashes']} sh={c['shakes']} "
                f"fa={c['fades']} se={c['se_peaks']} em={c['emote_windows']} pan={c['camera_pans']} "
                f"bgm={s_doc['bgm']['primary_bgm_id']}",
                flush=True,
            )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    filtered_events: dict[str, list[dict[str, Any]]] = {k: [] for k in EVENT_KEYS}
    per_scene_events: dict[str, dict[str, list[dict[str, Any]]]] = {}
    filter_stats_by_scene: dict[str, dict[str, int]] = {}
    filter_stats_by_cat: dict[str, dict[str, int]] = {
        k: {"raw": 0, "oow_filtered": 0, "internal_cut_filtered": 0, "in_window": 0}
        for k in EVENT_KEYS
    }
    audio_errors: list[str] = []
    scanned_frames = 0
    summary_scenes: list[dict[str, Any]] = []

    for sc in scenes_idx:
        sid = str(sc["scene_id"])
        scene_doc, cat_delta, st_scene, n_fr, audio_err = results_by_sid[sid]
        scanned_frames += n_fr
        if audio_err:
            audio_errors.append(sid)
        _atomic_write_json(OUT_DIR / f"{sid}.json", scene_doc)

        ev_scene = scene_doc["events_30fps"]
        per_scene_events[sid] = ev_scene
        filter_stats_by_scene[sid] = st_scene
        for key in EVENT_KEYS:
            filtered_events[key].extend(ev_scene[key])
            for mkey in ("raw", "oow_filtered", "internal_cut_filtered", "in_window"):
                filter_stats_by_cat[key][mkey] += cat_delta[key][mkey]

        summary_scenes.append({
            "scene_id": sid,
            "stage": sc["stage"],
            "mission_id": sc["mission_id"],
            "window": [float(sc["start_sec"]), float(sc["end_sec"])],
            "primary_bgm_id": scene_doc["bgm"]["primary_bgm_id"],
            "declared_bgm_ids": scene_doc["bgm"]["declared_bgm_ids"],
            "bgm_ids_matched": [seg["bgm_id"] for seg in scene_doc["bgm"]["spectrum_matched_segments"]],
            "counts": scene_doc["counts"],
            "fg_motion_count": len(scene_doc["actors"]["fg_motion_windows"]),
            "strict_window_check": scene_doc["strict_window_check"],
        })

    oow_violations = 0
    for key in EVENT_KEYS:
        filtered_events[key].sort(key=lambda e: (e["scene_id"], e.get("t_start", e.get("t_s", 0.0))))
        for ev in filtered_events[key]:
            sc = scene_map[str(ev["scene_id"])]
            t0, t1 = _event_bounds(ev)
            if t0 < float(sc["start_sec"]) - 1e-6 or t1 > float(sc["end_sec"]) + 1e-6:
                oow_violations += 1
    assert oow_violations == 0, f"Detected {oow_violations} OOW events!"

    scene_counts = {sid: {k: len(per_scene_events[sid][k]) for k in EVENT_KEYS} for sid in scene_map}
    consolidated = {
        "schema_version": "1.0",
        "area_id": AREA_ID,
        "tool": "build/extract_791_events_30fps.py (strict in-window filter over tools/extract_scene_events_30fps.py)",
        "deterministic": True,
        "video": vp.name,
        "video_path": str(vp),
        "native_fps": round(native_fps, 3),
        "analysis_fps": round(native_fps, 3),
        "frame_step": 1,
        "scanned_frames": scanned_frames,
        "scene_count": len(scene_map),
        "thresholds": {
            "flash_white_dL": ese.FLASH_WHITE_DL,
            "flash_white_luma_min": ese.FLASH_WHITE_L_MIN,
            "flash_red_dR_minus_dG": ese.FLASH_RED_DELTA,
            "flash_max_frames": ese.FLASH_MAX_FRAMES,
            "shake_window_frames": ese.SHAKE_WINDOW,
            "shake_min_reversals": ese.SHAKE_MIN_REVERSALS,
            "shake_min_amp_px": ese.SHAKE_MIN_AMP,
            "pan_min_speed_px_s": ese.PAN_MIN_SPEED,
            "emote_min_frames": ese.EMOTE_MIN_FRAMES,
        },
        "strict_window_filter": {
            "rule": "t_start >= scene.start_sec and t_end <= scene.end_sec (and not inside internal_cuts)",
            "oow_violations": oow_violations,
            "by_category": filter_stats_by_cat,
            "by_scene": filter_stats_by_scene,
        },
        "audio_errors": audio_errors,
        "scene_counts": scene_counts,
        **filtered_events,
    }
    _atomic_write_json(OUT_CONSOLIDATED, consolidated)

    summary_doc = {
        "schema_version": "1.0",
        "area_id": AREA_ID,
        "scene_count": len(summary_scenes),
        "oow_violations": oow_violations,
        "filter_stats_by_category": filter_stats_by_cat,
        "scenes": summary_scenes,
    }
    _atomic_write_json(OUT_DIR / "summary.json", summary_doc)
    print(
        f"Done in {time.time() - t_start_run:.1f}s | {len(summary_scenes)} scenes under {OUT_DIR} "
        f"| oow_violations={oow_violations}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
