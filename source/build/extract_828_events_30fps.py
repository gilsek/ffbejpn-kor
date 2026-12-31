#!/usr/bin/env python3
"""Strict in-window 30fps event extractor & timeline metadata builder for Area 828.

Reads:
  - build/out/story_reconstruct/828/stages_video_index.json
  - translations/story-reconstruct/828_s*_dialogues.json
  - Raw 30fps events from tools/extract_scene_events_30fps.analyze_video
    (without modifying tools/extract_scene_events_30fps.py)

Enforces strict per-scene `[t_start, t_end]` bounds (and excludes interior
battle/cut frames strictly inside `internal_cuts`) so 0 out-of-window (OOW)
events leak in.

Outputs:
  - build/out/story_reconstruct/828/events_30fps/<scene_id>.json (18 scenes)
  - build/out/story_reconstruct/828/events_30fps/summary.json
  - build/out/story_reconstruct/828/events_30fps.json (strict in-window)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/extract_828_events_30fps.py
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import extract_scene_events_30fps as ese  # noqa: E402

AREA_ID = 828
AREA_DIR = ROOT / "build" / "out" / "story_reconstruct" / "828"
INDEX_JSON = AREA_DIR / "stages_video_index.json"
DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
DEFAULT_RAW = AREA_DIR / "_inspect" / "raw_events_30fps.json"
OUT_DIR = AREA_DIR / "events_30fps"
OUT_CONSOLIDATED = AREA_DIR / "events_30fps.json"

EVENT_KEYS = ("flashes", "shakes", "fades", "se_peaks", "emote_windows", "camera_pans")


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _load_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(DIALOGUES_DIR.glob("828_s*_dialogues.json")):
        doc = json.loads(p.read_text(encoding="utf-8"))
        for sc in doc.get("scenes") or []:
            out[str(sc["scene_id"])] = sc
    return out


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


def _resolve_bgm_info(scene_idx: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    declared = [int(x) for x in (scene_idx.get("declared_bgm_ids") or [])]
    raw_segs = scene_idx.get("bgm_segments") or []
    resolved_segs: list[dict[str, Any]] = []
    for seg in raw_segs:
        bid = int(seg["bgm_id"])
        resolved_segs.append({
            "bgm_id": bid,
            "acb": seg.get("acb") or (catalog.get(str(bid)) or {}).get("acb"),
            "t_start": float(seg.get("t_start", seg.get("start_sec", 0.0))),
            "t_end": float(seg.get("t_end", seg.get("end_sec", 0.0))),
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
        "resolution_note": "Spectrum+chroma+MFCC matched against JP .acb references.",
    }


def _analyze_one_video(
    vp_str: str,
    group: list[dict[str, Any]],
    videos_meta: dict[str, Any],
    cache_path_str: str,
    recompute: bool,
) -> dict[str, Any]:
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    import extract_scene_events_30fps as ese_local

    cp = Path(cache_path_str)
    if not recompute and cp.is_file():
        return json.loads(cp.read_text(encoding="utf-8"))
    vp = Path(vp_str)
    res = ese_local.analyze_video(vp, group, videos_meta, fps_target=30.0)
    _atomic_write_json(cp, res)
    return res


def _compute_raw_events(
    scenes_idx: list[dict[str, Any]],
    videos_meta: dict[str, Any],
    recompute: bool = False,
) -> dict[str, Any]:
    by_video: dict[str, list[dict[str, Any]]] = {}
    for s in scenes_idx:
        raw_vp = str(s.get("video_file") or "")
        if not raw_vp:
            raise ValueError(f"Scene {s['scene_id']} has no video_file")
        if "en_mobile" in raw_vp:
            raise ValueError(f"Refusing rotated en_mobile video for {s['scene_id']}: {raw_vp}")
        vp = ese._resolve_video_path(raw_vp, AREA_DIR)
        by_video.setdefault(str(vp), []).append(s)

    cache_dir = AREA_DIR / "_inspect"
    cache_dir.mkdir(parents=True, exist_ok=True)
    items = sorted(by_video.items())
    print(f"Scanning {len(items)} videos in parallel (max_workers=4)...", flush=True)

    results_by_vp: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ProcessPoolExecutor(max_workers=4) as pool:
        futs = {}
        for vp_str, group in items:
            vp = Path(vp_str)
            cp = cache_dir / f"raw_{vp.stem}.json"
            futs[pool.submit(_analyze_one_video, vp_str, group, videos_meta, str(cp), recompute)] = (vp_str, vp.name, len(group))
        for fut in concurrent.futures.as_completed(futs):
            vp_str, vname, n_sc = futs[fut]
            res = fut.result()
            results_by_vp[vp_str] = res
            print(
                f"  done {vname} ({n_sc} scenes): frames={res['scanned_frames']} "
                f"flashes={len(res['flashes'])} shakes={len(res['shakes'])} "
                f"fades={len(res['fades'])} se={len(res['se_peaks'])} "
                f"emotes={len(res['emote_windows'])} pans={len(res['camera_pans'])}",
                flush=True,
            )

    merged: dict[str, Any] | None = None
    videos_analyzed: list[dict[str, Any]] = []
    for vp_str, group in items:
        res = results_by_vp[vp_str]
        videos_analyzed.append({
            "video": res["video"],
            "video_path": res["video_path"],
            "native_fps": res["native_fps"],
            "analysis_fps": res["analysis_fps"],
            "frame_step": res["frame_step"],
            "scanned_frames": res["scanned_frames"],
            "scene_ids": [str(s["scene_id"]) for s in group],
        })
        if merged is None:
            merged = dict(res)
            for key in EVENT_KEYS:
                merged[key] = list(res[key])
            merged["scene_counts"] = dict(res["scene_counts"])
            merged["audio_errors"] = list(res["audio_errors"])
        else:
            for key in EVENT_KEYS:
                merged[key].extend(res[key])
            merged["scanned_frames"] += res["scanned_frames"]
            merged["scene_count"] += res["scene_count"]
            merged["scene_counts"].update(res["scene_counts"])
            merged["audio_errors"].extend(res["audio_errors"])

    assert merged is not None
    merged["area_id"] = AREA_ID
    merged["videos_analyzed"] = videos_analyzed
    for key in EVENT_KEYS:
        merged[key].sort(key=lambda e: (e.get("scene_id") or "", e.get("t_start", e.get("t_s", 0.0))))
    return merged


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Area 828 strict in-window 30fps event extractor")
    ap.add_argument("--raw-json", type=Path, default=DEFAULT_RAW, help="Existing raw events_30fps JSON")
    ap.add_argument("--recompute-raw", action="store_true", help="Force recomputing raw 30fps events")
    args = ap.parse_args(argv)

    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    scenes_idx = list(idx.get("scenes") or [])
    videos_meta = idx.get("videos") or {}
    bgm_catalog = idx.get("bgm_acb_catalog") or {}
    cast_sprites = {str(c.get("ko_name")): c for c in (idx.get("surviving_cast_sprites") or [])}
    dialogues_by_sid = _load_dialogues()

    if args.recompute_raw or not args.raw_json.is_file():
        raw_data = _compute_raw_events(scenes_idx, videos_meta, recompute=args.recompute_raw)
        _atomic_write_json(args.raw_json, raw_data)
    else:
        raw_data = json.loads(args.raw_json.read_text(encoding="utf-8"))

    scene_map = {str(s["scene_id"]): s for s in scenes_idx}
    filtered_events: dict[str, list[dict[str, Any]]] = {k: [] for k in EVENT_KEYS}
    per_scene_events: dict[str, dict[str, list[dict[str, Any]]]] = {
        sid: {k: [] for k in EVENT_KEYS} for sid in scene_map
    }
    filter_stats_by_scene: dict[str, dict[str, int]] = {
        sid: {"raw": 0, "oow_filtered": 0, "internal_cut_filtered": 0, "in_window": 0}
        for sid in scene_map
    }
    filter_stats_by_cat: dict[str, dict[str, int]] = {
        k: {"raw": 0, "oow_filtered": 0, "internal_cut_filtered": 0, "in_window": 0}
        for k in EVENT_KEYS
    }

    for key in EVENT_KEYS:
        for ev in raw_data.get(key) or []:
            sid = str(ev.get("scene_id") or "")
            sc = scene_map.get(sid)
            if sc is None:
                continue
            w0 = float(sc["start_sec"])
            w1 = float(sc["end_sec"])
            cuts = sc.get("internal_cuts") or []
            t0, t1 = _event_bounds(ev)
            filter_stats_by_scene[sid]["raw"] += 1
            filter_stats_by_cat[key]["raw"] += 1
            if t0 < w0 - 1e-6 or t1 > w1 + 1e-6:
                filter_stats_by_scene[sid]["oow_filtered"] += 1
                filter_stats_by_cat[key]["oow_filtered"] += 1
                continue
            if _inside_internal_cut(t0, t1, cuts, key):
                filter_stats_by_scene[sid]["internal_cut_filtered"] += 1
                filter_stats_by_cat[key]["internal_cut_filtered"] += 1
                continue
            ev_copy = dict(ev)
            per_scene_events[sid][key].append(ev_copy)
            filtered_events[key].append(ev_copy)
            filter_stats_by_scene[sid]["in_window"] += 1
            filter_stats_by_cat[key]["in_window"] += 1

    oow_violations = 0
    for key in EVENT_KEYS:
        for ev in filtered_events[key]:
            sid = str(ev["scene_id"])
            sc = scene_map[sid]
            t0, t1 = _event_bounds(ev)
            if t0 < float(sc["start_sec"]) - 1e-6 or t1 > float(sc["end_sec"]) + 1e-6:
                oow_violations += 1
    assert oow_violations == 0, f"Detected {oow_violations} OOW events after strict filtering!"

    scene_counts = {
        sid: {k: len(per_scene_events[sid][k]) for k in EVENT_KEYS}
        for sid in scene_map
    }

    consolidated = {
        "schema_version": "1.0",
        "area_id": AREA_ID,
        "tool": "build/extract_828_events_30fps.py (strict in-window filter over tools/extract_scene_events_30fps.py)",
        "deterministic": True,
        "videos_analyzed": raw_data.get("videos_analyzed", []),
        "native_fps": raw_data.get("native_fps"),
        "analysis_fps": raw_data.get("analysis_fps"),
        "frame_step": raw_data.get("frame_step"),
        "scanned_frames": raw_data.get("scanned_frames"),
        "scene_count": len(scene_map),
        "thresholds": raw_data.get("thresholds"),
        "strict_window_filter": {
            "rule": "t_start >= scene.start_sec and t_end <= scene.end_sec (and not wholly inside internal_cuts)",
            "oow_violations": oow_violations,
            "by_category": filter_stats_by_cat,
            "by_scene": filter_stats_by_scene,
        },
        "audio_errors": raw_data.get("audio_errors", []),
        "scene_counts": scene_counts,
        **filtered_events,
    }
    _atomic_write_json(OUT_CONSOLIDATED, consolidated)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary_scenes: list[dict[str, Any]] = []
    for sc in scenes_idx:
        sid = str(sc["scene_id"])
        dlg_sc = dialogues_by_sid.get(sid) or {}
        dlg_rows = dlg_sc.get("dialogue") or []

        speakers_seen: list[dict[str, Any]] = []
        seen_names: set[str] = set()
        for r in dlg_rows:
            sp = str(r.get("speaker_ko") or r.get("ko_speaker") or r.get("speaker") or "")
            if sp and sp not in seen_names:
                seen_names.add(sp)
                cs = cast_sprites.get(sp)
                speakers_seen.append({
                    "speaker_ko": sp,
                    "speaker_tag": r.get("speaker_tag"),
                    "speaker_actor": r.get("speaker_actor"),
                    "npc_sprite_id": cs.get("npc_sprite_id") if cs else None,
                    "survives_in_npc1_cpk": cs.get("survives_in_npc1_cpk") if cs else None,
                })

        bgm_info = _resolve_bgm_info(sc, bgm_catalog)
        ev_scene = per_scene_events[sid]
        st_scene = filter_stats_by_scene[sid]

        scene_doc = {
            "schema_version": "1.0",
            "area_id": AREA_ID,
            "scene_id": sid,
            "stage": sc["stage"],
            "mission_id": sc["mission_id"],
            "video_file": sc["video_file"],
            "video_missing_in_jp": bool(sc.get("video_missing_in_jp", False)),
            "title": {
                "jp": sc.get("title_jp"),
                "en": sc.get("title_en"),
                "ko": sc.get("title_ko"),
            },
            "window": {
                "t_start": float(sc["start_sec"]),
                "t_end": float(sc["end_sec"]),
                "duration_sec": float(sc["duration_sec"]),
                "start_frame": int(sc["start_frame"]),
                "end_frame": int(sc["end_frame"]),
                "fps": float(sc.get("fps", 30.0)),
                "segments": sc.get("segments") or [],
                "internal_cuts": sc.get("internal_cuts") or [],
                "boundary_in": sc.get("boundary_in"),
                "boundary_out": sc.get("boundary_out"),
            },
            "strict_window_check": {
                **st_scene,
                "oow_violations": 0,
            },
            "bgm": bgm_info,
            "camera_and_pan": {
                "camera_pans": ev_scene["camera_pans"],
                "pan_count": len(ev_scene["camera_pans"]),
            },
            "actors": {
                "speakers_in_dialogue": speakers_seen,
                "event_teller": dlg_sc.get("event_teller") or {},
                "dialogue_line_count": len(dlg_rows),
            },
            "dialogue_box_timeline": {
                "dialogue_box_intervals": sc.get("dialogue_box_intervals") or [],
                "dialogue_line_intervals": sc.get("dialogue_line_intervals") or [],
                "ko_dialogue_timings": [
                    {
                        "row_id": r.get("row_id"),
                        "page_index": r.get("page_index"),
                        "speaker": r.get("speaker"),
                        "speaker_tag": r.get("speaker_tag"),
                        "t_start": r.get("t_start"),
                        "t_end": r.get("t_end"),
                    }
                    for r in dlg_rows
                ],
            },
            "white_flashes_index_sec": sc.get("white_flashes_sec") or [],
            "counts": scene_counts[sid],
            "events_30fps": ev_scene,
        }
        _atomic_write_json(OUT_DIR / f"{sid}.json", scene_doc)
        summary_scenes.append({
            "scene_id": sid,
            "stage": sc["stage"],
            "mission_id": sc["mission_id"],
            "video_file": Path(str(sc["video_file"])).name,
            "window": [float(sc["start_sec"]), float(sc["end_sec"])],
            "primary_bgm_id": bgm_info["primary_bgm_id"],
            "declared_bgm_ids": bgm_info["declared_bgm_ids"],
            "counts": scene_counts[sid],
            "strict_window_check": scene_doc["strict_window_check"],
        })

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
        f"Wrote {len(summary_scenes)} strict in-window scene files under {OUT_DIR} "
        f"and {OUT_CONSOLIDATED} (oow_violations={oow_violations})",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
