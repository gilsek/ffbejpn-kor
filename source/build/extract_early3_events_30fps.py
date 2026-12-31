#!/usr/bin/env python3
"""Strict in-window 30fps event extractor & timeline metadata builder for Areas 711, 717, 719.

Final 3 early exploration story events (Y4VoF8yu=2, top-mounted dialogue box UI):
  - Area 711 (記憶の回廊 / 기억의 회랑, 5 scenes: 397110101..397110501)
      * jp_full_ZRwLoZxZmL0.mp4 : 1280x720 @ 59.94fps -> 30fps, crop x=[429,851], y=[0,720] (422x720), top dlg_border_y=130
  - Area 717 (帝国の翳り / 제국의 그늘, 5 scenes: 397170101..397170501)
      * jp_full_3k8lOK2mzro.mp4 : 1920x1080 @ 59.94fps -> 30fps, crop x=[645,1275], y=[0,1080] (630x1080), top dlg_border_y=200
  - Area 719 (光と影の帝国 / 빛과 어둠의 제국, 5 scenes: 397190101..397190501)
      * jp_full_t7RjeOkwd3Y.mp4 : 1920x1080 @ 59.94fps -> 30fps, crop x=[656,1270], y=[0,1080] (614x1080), top dlg_border_y=194

Reuses standardized detectors in tools/extract_scene_events_30fps.py without modifying tools/*.py.
Playfield Y bounds are anchored BELOW the top-mounted dialogue panel (play_y0 = scaled_dlg_y + 8)
and ABOVE the bottom-right [マップ切替 | メニュー] HUD buttons (play_y1 = VIDEO_H - 64).
Processes each scene strictly within its [start_sec, end_sec] window via exact frame-aligned
ffmpeg decode (resetting phaseCorrelate across internal_cuts) and enforces oow_violations == 0.

Outputs per area (<area> in {711, 717, 719}):
  - build/out/story_reconstruct/<area>/events_30fps/<scene_id>.json
  - build/out/story_reconstruct/<area>/events_30fps/summary.json
  - build/out/story_reconstruct/<area>/events_30fps.json

Usage:
  $env:PYTHONIOENCODING="utf-8"; python -I -X utf8 build/extract_early3_events_30fps.py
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

AREAS = (711, 717, 719)
DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"

VIDEO_W = ese.VIDEO_W       # 406
VIDEO_H = ese.VIDEO_H       # 720
WORLD_W = 640.0
SCALE_V_TO_W = WORLD_W / VIDEO_W
PLAY_X0 = ese.PLAY_X0       # 10
PLAY_X1 = ese.PLAY_X1       # 396

EVENT_KEYS = ("flashes", "shakes", "fades", "se_peaks", "emote_windows", "camera_pans")


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _load_dialogues(area_id: int) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    p = DIALOGUES_DIR / f"{area_id}_dialogues.json"
    if not p.is_file():
        return out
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
            "mfcc_corr": float(seg.get("mfcc_corr", 0.0)),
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
        "resolution_note": "32-band log-spectrogram + 12-bin chromagram + 13-bin MFCC matched against JP .acb references.",
    }


def _compute_top_ui_play_y_bounds(crop_rect: dict[str, Any], dlg_border_y: int) -> tuple[int, int]:
    """Map top-mounted dialogue_border_y into standardized 406x720 playfield Y bounds."""
    cy = int(crop_rect["y"])
    ch = int(crop_rect["h"])
    rel_dlg_y = (dlg_border_y - cy) if (cy > 0 and dlg_border_y > cy) else dlg_border_y
    scaled_dlg_y = int(round(rel_dlg_y * float(VIDEO_H) / float(ch)))
    play_y0 = max(120, min(320, scaled_dlg_y + 8))
    play_y1 = VIDEO_H - 64
    return play_y0, play_y1


def _analyze_one_scene(args_tuple: tuple[Any, ...]) -> tuple[dict[str, Any], dict[str, dict[str, int]], dict[str, int], int, bool]:
    area_id, sc, vp_str, crop_rect, dlg_border_y, native_fps, bgm_catalog, cast_sprites, dlg_sc = args_tuple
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
    play_y0, play_y1 = _compute_top_ui_play_y_bounds(crop_rect, dlg_border_y)

    step = 1
    if native_fps > 30.0 * 1.5:
        step = max(1, int(round(native_fps / 30.0)))
    effective_fps = native_fps / float(step)

    ffmpeg = ese_loc._ffmpeg_exe() or "ffmpeg"
    frame_bytes = VIDEO_W * VIDEO_H * 3
    play_h, play_w = play_y1 - play_y0, PLAY_X1 - PLAY_X0
    win = cv2.createHanningWindow((play_w, play_h), cv2.CV_32F)

    t_arr: list[float] = []
    lum_arr: list[float] = []
    r_arr: list[float] = []
    g_arr: list[float] = []
    b_arr: list[float] = []
    dx_arr: list[float] = []
    dy_arr: list[float] = []
    fg_scores: list[float] = []
    all_emotes: list[dict[str, Any]] = []

    for seg in segs:
        sf0 = int(seg["start_frame"])
        sf1 = int(seg["end_frame"])
        n_expected = sf1 - sf0 + 1
        n_samples_exp = (n_expected + step - 1) // step
        t_seek = sf0 / native_fps
        dur = (n_expected + 2) / native_fps
        if step > 1:
            vf = (
                f"crop={cw}:{ch}:{cx0}:{cy0},"
                f"select=not(mod(n\\,{step})),"
                f"scale={VIDEO_W}:{VIDEO_H}:flags=area,format=bgr24"
            )
        else:
            vf = f"crop={cw}:{ch}:{cx0}:{cy0},scale={VIDEO_W}:{VIDEO_H}:flags=area,format=bgr24"
        cmd = [
            ffmpeg, "-v", "error",
            "-ss", f"{t_seek:.6f}",
            "-t", f"{dur:.6f}",
            "-i", vp_str,
            "-frames:v", str(n_samples_exp),
            "-vf", vf,
            "-fps_mode", "passthrough",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=frame_bytes * 8)
        assert proc.stdout is not None
        prev_gray: np.ndarray | None = None
        prev_gray_u8: np.ndarray | None = None
        prev_luma = 0.0
        tracker = ese_loc._EmoteTracker()

        for m in range(n_samples_exp):
            raw_buf = proc.stdout.read(frame_bytes)
            if len(raw_buf) < frame_bytes:
                break
            fi = sf0 + m * step
            t = fi / native_fps
            if t < w0 - 0.05 or t > w1 + 0.05:
                continue
            cr = np.frombuffer(raw_buf, dtype=np.uint8).reshape((VIDEO_H, VIDEO_W, 3))
            gray = cv2.cvtColor(cr, cv2.COLOR_BGR2GRAY)
            play = cr[play_y0:play_y1, PLAY_X0:PLAY_X1]
            play_gray_u8 = gray[play_y0:play_y1, PLAY_X0:PLAY_X1]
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
            tracker.update(dets, m, effective_fps, sid)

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
        for em in tracker.finished:
            em2 = dict(em)
            em2["t_start"] = round(t_seek + float(em2["t_start"]), 3)
            em2["t_end"] = round(t_seek + float(em2["t_end"]), 3)
            em2["cy"] = round(float(em2["cy"]) + (play_y0 - ese_loc.PLAY_Y0), 1)
            all_emotes.append(em2)

    lum = np.asarray(lum_arr, dtype=np.float32)
    r = np.asarray(r_arr, dtype=np.float32)
    g = np.asarray(g_arr, dtype=np.float32)
    b = np.asarray(b_arr, dtype=np.float32)
    dx_np = np.asarray(dx_arr, dtype=np.float32)
    dy_np = np.asarray(dy_arr, dtype=np.float32)
    sof = [sid] * len(t_arr)

    raw_map: dict[str, list[dict[str, Any]]] = {
        "flashes": ese_loc.detect_flashes(lum, r, g, b, effective_fps, sof, t_arr=t_arr),
        "shakes": ese_loc.detect_shakes(dx_np, dy_np, effective_fps, sof, t_arr=t_arr),
        "fades": ese_loc.detect_fades(lum, effective_fps, sof, t_arr=t_arr),
        "camera_pans": ese_loc.detect_camera_pans(dx_np, dy_np, effective_fps, sof, t_arr=t_arr),
        "emote_windows": sorted(all_emotes, key=lambda e: e["t_start"]),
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
    step_1hz = max(1, int(round(effective_fps)))
    cam_traj = [
        {
            "t_s": round(float(t_arr[k]), 3),
            "rel_t_s": round(float(t_arr[k]) - w0, 3),
            "dx_world": round(float(cum_x[k]), 1),
            "dy_world": round(float(cum_y[k]), 1),
        }
        for k in range(0, len(t_arr), step_1hz)
    ]
    fg_motion = _detect_fg_motion_windows(
        np.asarray(fg_scores, dtype=np.float32), t_arr, w0, w1, effective_fps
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
        "area_id": area_id,
        "scene_id": sid,
        "stage": sc["stage"],
        "mission_id": sc["mission_id"],
        "title": {
            "jp": sc.get("title_jp"),
            "en": sc.get("title_en"),
            "ko": sc.get("title_ko"),
        },
        "source_video": {
            "file": Path(vp_str).name,
            "native_fps": round(native_fps, 5),
            "analysis_fps": round(effective_fps, 3),
            "frame_step": step,
            "crop_rect": crop_rect,
            "dialogue_layout": "top_mounted",
            "dialogue_border_y": dlg_border_y,
            "play_y_bounds_406x720": [play_y0, play_y1],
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


def process_area(area_id: int, workers: int) -> dict[str, Any]:
    area_dir = ROOT / "build" / "out" / "story_reconstruct" / str(area_id)
    index_json = area_dir / "stages_video_index.json"
    out_dir = area_dir / "events_30fps"
    out_consolidated = area_dir / "events_30fps.json"

    idx = json.loads(index_json.read_text(encoding="utf-8"))
    # Only extract scenes that have recorded video segments (5 scenes per area)
    scenes_idx = [s for s in (idx.get("scenes") or []) if s.get("segments")]
    videos_meta = idx.get("videos") or {}
    bgm_catalog = idx.get("bgm_acb_catalog") or {}
    cast_sprites = {str(c.get("ko_name")): c for c in (idx.get("surviving_cast_sprites") or [])}
    dialogues_by_sid = _load_dialogues(area_id)

    exact_fps_by_video: dict[str, float] = {}
    jobs: list[tuple[Any, ...]] = []
    for sc in scenes_idx:
        sid = str(sc["scene_id"])
        raw_vf = str(sc["video_file"])
        vp = ROOT / raw_vf
        vname = vp.name
        vmeta = videos_meta.get(vname) or {}
        if str(vp) not in exact_fps_by_video:
            cap = cv2.VideoCapture(str(vp))
            efps = float(cap.get(cv2.CAP_PROP_FPS) or vmeta.get("fps") or 30.0)
            cap.release()
            exact_fps_by_video[str(vp)] = efps
        crop_rect = sc.get("crop_rect") or vmeta["crop_rect"]
        dlg_border_y = int(sc.get("dialogue_border_y") or vmeta["dialogue_border_y"])
        jobs.append((
            area_id,
            sc,
            str(vp),
            crop_rect,
            dlg_border_y,
            exact_fps_by_video[str(vp)],
            bgm_catalog,
            cast_sprites,
            dialogues_by_sid.get(sid),
        ))

    print(f"[Area {area_id}] Analyzing {len(jobs)} scenes across {len(exact_fps_by_video)} video(s) (workers={workers})...", flush=True)
    results_by_sid: dict[str, tuple[dict[str, Any], dict[str, dict[str, int]], dict[str, int], int, bool]] = {}
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_analyze_one_scene, j): str(j[1]["scene_id"]) for j in jobs}
        for fut in concurrent.futures.as_completed(futs):
            sid = futs[fut]
            res = fut.result()
            results_by_sid[sid] = res
            s_doc, _, _, n_fr, _ = res
            c = s_doc["counts"]
            print(
                f"  {sid} ({s_doc['source_video']['file']}, {s_doc['title']['ko']}): "
                f"f={n_fr} fl={c['flashes']} sh={c['shakes']} fa={c['fades']} "
                f"se={c['se_peaks']} em={c['emote_windows']} pan={c['camera_pans']} "
                f"bgm={s_doc['bgm']['primary_bgm_id']}",
                flush=True,
            )

    out_dir.mkdir(parents=True, exist_ok=True)
    scene_map = {str(s["scene_id"]): s for s in scenes_idx}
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
        _atomic_write_json(out_dir / f"{sid}.json", scene_doc)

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
            "source_video": scene_doc["source_video"]["file"],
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
    assert oow_violations == 0, f"Area {area_id}: Detected {oow_violations} OOW events!"

    scene_counts = {sid: {k: len(per_scene_events[sid][k]) for k in EVENT_KEYS} for sid in scene_map}
    used_videos = sorted({s["source_video"] for s in summary_scenes})
    consolidated = {
        "schema_version": "1.0",
        "area_id": area_id,
        "tool": "build/extract_early3_events_30fps.py (strict in-window filter over tools/extract_scene_events_30fps.py, top-mounted UI)",
        "deterministic": True,
        "video": used_videos[0] if len(used_videos) == 1 else "multi_video",
        "videos": used_videos,
        "native_fps": {Path(k).name: round(v, 5) for k, v in exact_fps_by_video.items()},
        "analysis_fps": 30.0,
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
    _atomic_write_json(out_consolidated, consolidated)

    summary_doc = {
        "schema_version": "1.0",
        "area_id": area_id,
        "scene_count": len(summary_scenes),
        "oow_violations": oow_violations,
        "filter_stats_by_category": filter_stats_by_cat,
        "scenes": summary_scenes,
    }
    _atomic_write_json(out_dir / "summary.json", summary_doc)
    return summary_doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Early-3 (711/717/719) strict in-window 30fps event extractor")
    ap.add_argument("--areas", type=int, nargs="+", default=list(AREAS), help="Area IDs to process")
    ap.add_argument("--workers", type=int, default=4, help="Parallel scene workers")
    args = ap.parse_args(argv)

    t0 = time.time()
    for area_id in args.areas:
        sdoc = process_area(area_id, args.workers)
        print(f"[Area {area_id}] Done: {sdoc['scene_count']} scenes, oow_violations={sdoc['oow_violations']}", flush=True)
    print(f"All requested areas completed in {time.time() - t0:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
