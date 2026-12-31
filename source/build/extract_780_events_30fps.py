#!/usr/bin/env python3
"""Strict in-window 30fps event extractor & timeline metadata builder for Area 780.

Reads:
  - build/out/story_reconstruct/780/stages_video_index.json
  - translations/story-reconstruct/780_s*_dialogues.json
  - Raw 30fps events from tools/extract_scene_events_30fps.py (either via
    --raw-json or by invoking extract_scene_events_30fps.analyze_video directly
    without modifying tools/extract_scene_events_30fps.py)

Enforces strict per-scene `[t_start, t_end]` bounds (and excludes interior
battle/cut frames strictly inside `internal_cuts`) so 0 out-of-window (OOW)
events leak in, and resolves muted-video BGM for `397800804` (`400308` from
F_MISSION_MST.q4f9IdMs + Stage 8 continuity).

Outputs:
  - build/out/story_reconstruct/780/events_30fps/<scene_id>.json (22 scenes)
  - build/out/story_reconstruct/780/events_30fps/summary.json
  - build/out/story_reconstruct/780/events_30fps.json (strict in-window)

Usage:
  $env:PYTHONIOENCODING="utf-8"; python -I -X utf8 build/extract_780_events_30fps.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import extract_scene_events_30fps as ese  # noqa: E402

AREA_DIR = ROOT / "build" / "out" / "story_reconstruct" / "780"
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
    for p in sorted(DIALOGUES_DIR.glob("780_s*_dialogues.json")):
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
        # Allow fades that bridge the cut edge; reject flashes/shakes/emotes/pans/se_peaks wholly inside cut
        if key == "fades":
            if t0 > c0 + 0.10 and t1 < c1 - 0.10:
                return True
        else:
            if t0 >= c0 - 0.05 and t1 <= c1 + 0.05:
                return True
    return False


def _resolve_bgm_info(scene_idx: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    sid = str(scene_idx["scene_id"])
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
            "low_confidence": bool(seg.get("low_confidence", False)),
            "source": "audio_spectrum_match",
        })

    if sid == "397800804":
        # Muted EN source after ~2312s; resolve via F_MISSION_MST 7800807 (q4f9IdMs) + Stage 8 continuity
        bid = declared[0] if declared else 400308
        acb = (catalog.get(str(bid)) or {}).get("acb", "la308_dungeon_way1.acb")
        note = (
            "Source video audio is muted after ~2312s (only 2 dialogue UI blip transients); "
            "resolved BGM 400308 (la308_dungeon_way1.acb) via F_MISSION_MST.q4f9IdMs for mission 7800807 "
            "(297801,502201,504501,397800802,397800803,397800804,400308) and continuous Stage 8 cues "
            "(397800801 tail corr=0.8492, 397800802 corr=0.7901, 397800803 corr=0.8025)."
        )
        resolved_segs = [{
            "bgm_id": bid,
            "acb": acb,
            "t_start": float(scene_idx["t_start"]),
            "t_end": float(scene_idx["t_end"]),
            "corr": None,
            "max_corr": None,
            "chroma_corr": None,
            "low_confidence": False,
            "source": "f_mission_mst_and_stage8_continuity",
        }]
        primary_bgm = bid
    else:
        note = "Spectrum+chroma matched against JP .acb references."
        if resolved_segs:
            # Longest-duration non-low-confidence or overall longest segment
            best_seg = max(resolved_segs, key=lambda x: (not x["low_confidence"], x["t_end"] - x["t_start"]))
            primary_bgm = int(best_seg["bgm_id"])
        else:
            primary_bgm = declared[0] if declared else None

    return {
        "declared_bgm_ids": declared,
        "primary_bgm_id": primary_bgm,
        "spectrum_matched_segments": resolved_segs,
        "resolution_note": note,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Area 780 strict in-window 30fps event extractor")
    ap.add_argument("--raw-json", type=Path, default=DEFAULT_RAW, help="Existing raw events_30fps JSON (or generated if missing)")
    ap.add_argument("--recompute-raw", action="store_true", help="Force recomputing raw 30fps events via tools/extract_scene_events_30fps.py")
    args = ap.parse_args(argv)

    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    scenes_idx = list(idx.get("scenes") or [])
    videos_meta = idx.get("videos") or {}
    bgm_catalog = idx.get("bgm_acb_catalog") or {}
    cast_sprites = {str(c.get("ko_name")): c for c in (idx.get("surviving_cast_sprites") or [])}
    dialogues_by_sid = _load_dialogues()

    if args.recompute_raw or not args.raw_json.is_file():
        vmeta = next(iter(videos_meta.values()))
        vp = ROOT / vmeta["file"]
        print(f"Running tools/extract_scene_events_30fps.analyze_video on {vp.name}...", flush=True)
        raw_data = ese.analyze_video(vp, scenes_idx, videos_meta, fps_target=30.0)
        _atomic_write_json(args.raw_json, raw_data)
    else:
        raw_data = json.loads(args.raw_json.read_text(encoding="utf-8"))

    # Group raw events by scene_id and filter strictly to [t_start, t_end]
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

    # Verify zero OOW leakage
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

    # Consolidated strict in-window events_30fps.json (compatible with tools/qa_full_timeline.py)
    consolidated = {
        "schema_version": "1.0",
        "area_id": 780,
        "tool": "build/extract_780_events_30fps.py (strict in-window filter over tools/extract_scene_events_30fps.py)",
        "deterministic": True,
        "video": raw_data.get("video"),
        "video_path": raw_data.get("video_path"),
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

    # Write per-scene rich metadata + strict 30fps events under events_30fps/<scene_id>.json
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
            "area_id": 780,
            "scene_id": sid,
            "stage": sc["stage"],
            "mission_id": sc["mission_id"],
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
            "counts": scene_counts[sid],
            "events_30fps": ev_scene,
        }
        _atomic_write_json(OUT_DIR / f"{sid}.json", scene_doc)
        summary_scenes.append({
            "scene_id": sid,
            "stage": sc["stage"],
            "mission_id": sc["mission_id"],
            "window": [float(sc["start_sec"]), float(sc["end_sec"])],
            "primary_bgm_id": bgm_info["primary_bgm_id"],
            "declared_bgm_ids": bgm_info["declared_bgm_ids"],
            "counts": scene_counts[sid],
            "strict_window_check": scene_doc["strict_window_check"],
        })

    summary_doc = {
        "schema_version": "1.0",
        "area_id": 780,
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
