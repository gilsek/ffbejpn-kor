#!/usr/bin/env python3
"""Reconstruct missing FFBE map CPK 29755100.cpk (13 submaps) for Area 755.

Area 755 (もののふの生き様 / Way of the Warrior / 무사의 삶의 방식 · 24 scenes / 23 missions):
  - 5 scenes match surviving JP standard maps (verified with full obj rendering >=0.9765 bg_ncc):
      * 397550301 -> 171020200.cpk sm07 (map_id=271202, bg_ncc=0.9837)
      * 397550401 -> 171020200.cpk sm07 (map_id=271202, bg_ncc=0.9843)
      * 397550901 -> 171020200.cpk sm07 (map_id=271202, bg_ncc=0.9869 EN / 0.9237 JP)
      * 397550402 -> 171010800.cpk sm08 (map_id=271108, bg_ncc=0.9943)
      * 397550702 -> 113020100.cpk sm06 (map_id=213201, bg_ncc=0.9765)
  - 2 scenes in multi-scene mission 7550608 (397550603, 397550604) transition mid-scene between
    custom 297551 maps and surviving 171010800.cpk sm00 (bg_ncc>=0.9903); 171010800.cpk sm00 is
    embedded cleanly as sm07 inside 29755100.cpk, and both scenes require _SCENE_MAP_OVERRIDES
    -> 29755100.cpk.
  - 1 anomaly scene 397550602 (mission 7550606) declares 271108 (171010800.cpk) in F_MISSION_MST,
    which fails pixel match against all 18 submaps of 171010800.cpk (full_ncc<=0.4273) and instead
    matches 397551002_g2 (bamboo dojo gate road, ncc=0.9903); requires override -> 29755100.cpk.
  - Remaining 19 custom scenes (23 active visual segments; 397550604_g1 is a black-screen narration)
    are reconstructed at 1:1 world pixel scale (640w) from crisp EN 720p frames (424x720,
    scale_v=0.6625) and verified against each scene's primary video:
      sm00 rooftop_mountain_vista      : 397550101 + 397551002_g5
      sm01 bamboo_grove_statues        : 397550102 + 397550701 + 397551002_g1
      sm02 dojo_entrance_stairs        : 397550201
      sm03 forest_gnarled_tree_clearing: 397550202 + 397550203 + 397550302
      sm04 wasteland_dead_tree_ridge   : 397550501 + 397550502 + 397551002_g3
      sm05 dojo_tatami_porch           : 397550601 + 397550603_g0
      sm06 bamboo_dojo_gate_road       : 397550602 + 397551002_g2
      sm07 desert_cactus_canyon_std    : 397550603_g1 + 397550604_g0 (from 171010800.cpk sm00)
      sm08 wooden_bridge_river         : 397550604_g2 + 397551002_g4
      sm09 forest_pond_dark            : 397550801 + 397550802 + 397550803
      sm10 forest_pond_sunlit          : 397551001 + 397551002_g0
      sm11 lakeside_riverbank_clearing : 397550902

Outputs:
  - build/out/story_reconstruct/755/29755100.cpk (c755_mc_ prefix, atomic write, Sorted=1 + ITOC bijection)
  - build/out/story_reconstruct/755/custom_map_proof_sheet.png
  - build/out/story_reconstruct/755/map_build_summary.json

Usage:
  $env:PYTHONIOENCODING="utf-8"; python -I -X utf8 build/make_755_custom_map.py
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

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

AREA_ID = 755
CUSTOM_MAP_ID = 297551
CUSTOM_MAP_CPK = "29755100.cpk"
TEXTURE_PREFIX = "c755_mc"

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "755"
INDEX_JSON = OUT_DIR / "stages_video_index.json"
EVENTS_SUMMARY_JSON = OUT_DIR / "events_30fps" / "summary.json"
OUT_CPK = OUT_DIR / CUSTOM_MAP_CPK
OUT_PROOF = OUT_DIR / "custom_map_proof_sheet.png"
OUT_SUMMARY = OUT_DIR / "map_build_summary.json"

# EN 720p canonical world scale (424x720 -> 640x1087)
EN_CROP = (428, 0, 424, 720)
EN_W = 424
EN_H = 720
EN_DLG_V = 471
SCALE_V_EN = float(EN_W) / 640.0       # 0.6625
WORLD_SCALE_EN = 640.0 / float(EN_W)   # 1.50943396
W_FR_W = 640
W_FR_H = int(round(EN_H * WORLD_SCALE_EN))     # 1087
WDLG_W = int(round(EN_DLG_V * WORLD_SCALE_EN)) # 711

TILE_PX = mbc.TILE_PX          # 58
BORDER_TILES = 4               # 232 world px outer padding

_JP_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff\uff66-\uff9f]")

# Vertical sky/mountain pans where horizontal matching over uniform blue sky can drift
LOCK_X_SEGS = {"50101_g0", "51002_g5", "50501_g0", "50803_g0", "51002_g0"}
LOCK_Y_SEGS = {"50302_g0", "50604_g2", "50102_g0", "50502_g0", "51002_g0"}
DENSE_SEGS = {"50502_g0", "50902_g0", "51002_g5", "50102_g0", "50302_g0"}
DENSE_STEP1_SEGS = {"50102_g0", "50502_g0"}

# Segments with fast pans or cross-flash jumps: track at step=1 and greedily preserve spatial pan positions
MAX_SEL_DEFAULT = 48
MAX_SEL_DENSE = 140

STD_FULL_SCENES = {"397550301", "397550401", "397550402", "397550702", "397550901"}


def _video_ref_geom(vp_name: str, crop: dict[str, int]) -> tuple[float, float, int]:
    """Calibrated (scale_x, scale_y, left_watermark_crop_px) relative to 640px canonical world."""
    if vp_name == "jp_s1_ichSr9wUzLM.mp4":
        return 0.4174, 0.4174, 0
    if vp_name in ("jp_s9_720p_-cLroA-Viis.mp4", "jp_s10_720p_faiEpAXX-yw.mp4"):
        return 0.8710, 0.7354, 96
    s = float(crop["w"]) / 640.0
    return s, s, 0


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


def render_mbc_submap(map_cpk: Path, common_cpk: Path, target_map_id: int) -> tuple[np.ndarray, dict[str, Any]]:
    """Render an FFBE submap via lossless map_bin_compiler (supports 0x415/0x41a/0x416 objs)."""
    files = vst._load_plain_cpk_files(map_cpk)
    mc_files = vst._load_plain_cpk_files(common_cpk)
    mb = mbc.parse_map_bin(files["map.bin"])
    chip_imgs: dict[int, Image.Image] = {}
    for cid, fn in mb["chips"]:
        if fn in files:
            chip_imgs[int(cid)] = Image.open(io.BytesIO(files[fn])).convert("RGBA")
    if "map_obj_basic.png" in mc_files:
        chip_imgs[10000] = Image.open(io.BytesIO(mc_files["map_obj_basic.png"])).convert("RGBA")

    sm = next((s for s in mb["submaps"] if int(s["map_id"]) == int(target_map_id)), None)
    if sm is None:
        raise ValueError(f"Submap {target_map_id} not found in {map_cpk}")

    w, h = int(sm["w"]), int(sm["h"])
    world_w, world_h = w * TILE_PX, h * TILE_PX
    canvas = Image.new("RGBA", (world_w, world_h), (0, 0, 0, 0))

    def _draw_layer(cells: list[tuple[int, int]] | None) -> None:
        if not cells:
            return
        for idx_c, (cid, tid) in enumerate(cells):
            if cid not in chip_imgs or tid < 0:
                continue
            tx, ty = idx_c % w, idx_c // w
            cx, cy = (tid % 17) * TILE_PX, (tid // 17) * TILE_PX
            canvas.alpha_composite(chip_imgs[cid].crop((cx, cy, cx + TILE_PX, cy + TILE_PX)), (tx * TILE_PX, ty * TILE_PX))

    def _draw_objs(z: int) -> None:
        for o in sm["objs"]:
            if not o.get("has_img") or int(o.get("z_layer", 0)) != z:
                continue
            cid = int(o["chip_id"])
            if cid not in chip_imgs:
                continue
            patch = chip_imgs[cid].crop((o["sx"], o["sy"], o["sx"] + o["pw"], o["sy"] + o["ph"]))
            alpha_pct = int(o.get("alpha_pct", 100))
            if alpha_pct < 100:
                arr = np.array(patch)
                arr[:, :, 3] = (arr[:, :, 3].astype(np.float32) * (alpha_pct / 100.0)).astype(np.uint8)
                patch = Image.fromarray(arr, "RGBA")
            canvas.alpha_composite(patch, (int(o["px"]), int(o["py"])))

    _draw_layer(sm["base_layer"])
    for li in range(4):
        _draw_layer(sm["layers"][li])
        _draw_objs(li)

    opaque = Image.alpha_composite(Image.new("RGBA", (world_w, world_h), (0, 0, 0, 255)), canvas)
    bgr = cv2.cvtColor(np.array(opaque), cv2.COLOR_RGBA2BGR)
    meta = {
        "map_cpk": str(map_cpk),
        "map_id": target_map_id,
        "name_id": int(sm["name_id"]),
        "tiles_w": w,
        "tiles_h": h,
        "world_w": world_w,
        "world_h": world_h,
        "obj_count": len(sm["objs"]),
    }
    return bgr, meta


def _is_dlg(fr_vid: np.ndarray, dlg_y: int) -> bool:
    ch = fr_vid.shape[0]
    box = fr_vid[min(ch - 30, dlg_y + 16) : min(ch - 10, ch - 10), 24:-24]
    if box.size == 0:
        return True
    b, r = float(box[:, :, 0].mean()), float(box[:, :, 2].mean())
    return (b > r + 12.0 and b > 18.0) or float(box.mean()) < 12.0


def decode_and_track_all(
    scenes: list[dict[str, Any]],
    videos_meta: dict[str, Any],
) -> tuple[
    dict[str, dict[str, Any]],
    dict[str, tuple[np.ndarray, bool, float, float, int, int]],
    dict[str, tuple[np.ndarray, bool, float, float, int, int]],
]:
    """Decode EN 720p segments for reconstruction + capture primary & EN verification refs."""
    en_vp = ROOT / videos_meta["en_full_H9rKilSktDM.mp4"]["file"]

    # 1. Build EN 720p custom segment decode jobs (for texture synthesis across all 19 custom scenes)
    en_jobs: list[tuple[str, str, int, int, list[tuple[int, int]]]] = []
    # Also grab primary reference frames per segment (for JP Stage 1 / 9 / 10 verification) and std scenes
    ref_requests: dict[str, list[tuple[str, int, int, dict[str, int], int, str]]] = {}

    for sc in scenes:
        sid = str(sc["scene_id"])
        prim_vname = Path(sc["video_file"]).name
        prim_vmeta = videos_meta[prim_vname]
        prim_vp = str(ROOT / prim_vmeta["file"])
        prim_crop = sc.get("crop_rect") or prim_vmeta["crop_rect"]
        prim_dlg = int(sc.get("dialogue_border_y") or prim_vmeta["dialogue_border_y"])
        if prim_vname == "jp_s1_ichSr9wUzLM.mp4":
            prim_dlg = 314 - 15

        for seg in sc["segments"]:
            gi = int(seg["i"])
            key = f"{sid[-5:]}_g{gi}"
            if key == "50604_g1":
                continue
            ref_requests.setdefault(prim_vp, []).append((key, int(seg["start_frame"]), int(seg["end_frame"]), prim_crop, prim_dlg, prim_vname))

        if sid in STD_FULL_SCENES:
            continue

        src = sc["en_reference"] if sc.get("en_reference") else sc
        dlgs = [(int(d["start_frame"]), int(d["end_frame"])) for d in (src.get("dialogue_box_intervals") or [])]
        for seg in src["segments"]:
            gi = int(seg["i"])
            key = f"{sid[-5:]}_g{gi}"
            if key in ("50603_g1", "50604_g0", "50604_g1"):
                continue
            en_jobs.append((key, sid, int(seg["start_frame"]), int(seg["end_frame"]), dlgs))

    en_jobs.sort(key=lambda x: x[2])

    # Single-pass EN 720p decode for custom reconstruction + EN std refs
    en_std_frames: dict[str, list[tuple[int, int, dict[str, int], int]]] = {}
    for key, f0, f1, crop, dlg_y, _vn in ref_requests.get(str(en_vp), []):
        span = max(1, f1 - f0)
        for k in range(1, 14):
            fi = int(f0 + span * k / 14)
            en_std_frames.setdefault(str(fi), []).append((key, f0, crop, dlg_y))

    cap = cv2.VideoCapture(str(en_vp))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open {en_vp}")

    seg_tracks: dict[str, dict[str, Any]] = {}
    en_refs_cands: dict[str, list[tuple[float, np.ndarray, bool, int, float, float, int, int]]] = {}

    # Merge frame-by-frame scan across en_jobs + en_std_frames
    en_want_ref: dict[int, list[tuple[str, dict[str, int], int]]] = {}
    for key, f0, f1, crop, dlg_y, _vn in ref_requests.get(str(en_vp), []):
        en_refs_cands[key] = []
        span = max(1, f1 - f0)
        for k in range(1, 14):
            fi = int(f0 + span * k / 14)
            en_want_ref.setdefault(fi, []).append((key, crop, dlg_y))

    cur = 0
    x0_c, y0_c, cw_c, ch_c = EN_CROP
    max_ref_f = max(en_want_ref) if en_want_ref else -1

    # Helper to process ref frames at `cur`
    def _capture_en_ref(fr: np.ndarray, fi: int) -> None:
        if fi not in en_want_ref:
            return
        for key, crop, dlg_y in en_want_ref[fi]:
            cr = fr[crop["y"] : crop["y"] + crop["h"], crop["x"] : crop["x"] + crop["w"]].copy()
            m = float(cr[54 : dlg_y - 10, 16:-16].mean())
            if 18.0 <= m <= 215.0:
                sx, sy, xc = _video_ref_geom("en_full_H9rKilSktDM.mp4", crop)
                en_refs_cands[key].append((m, cr, not _is_dlg(cr, dlg_y), fi, sx, sy, dlg_y, xc))

    for key, sid, f0, f1, dlgs in en_jobs:
        while cur < f0:
            if cur in en_want_ref:
                ok, fr = cap.read()
                if not ok:
                    break
                _capture_en_ref(fr, cur)
            else:
                if not cap.grab():
                    break
            cur += 1

        seg_len = max(1, f1 - f0 + 1)
        if key in DENSE_STEP1_SEGS:
            step = 1
            max_sel = MAX_SEL_DENSE
        elif key in DENSE_SEGS:
            step = 1 if seg_len <= 2400 else 2
            max_sel = MAX_SEL_DENSE
        else:
            step = max(2, min(4, seg_len // 180))
            max_sel = MAX_SEL_DEFAULT
        want = set(range(f0, f1 + 1, step))
        cur_nd = f0
        for df0, df1 in dlgs:
            if df1 < f0 or df0 > f1:
                continue
            if cur_nd < df0:
                a_nd, b_nd = cur_nd, min(f1, df0 - 1)
                want.update(range(a_nd, b_nd + 1, max(1 if key in DENSE_SEGS else 2, (b_nd - a_nd + 1) // 16)))
            cur_nd = max(cur_nd, df1 + 1)
        if cur_nd <= f1:
            want.update(range(cur_nd, f1 + 1, max(1 if key in DENSE_SEGS else 2, (f1 - cur_nd + 1) // 16)))

        ref_v: np.ndarray | None = None
        prev_v: np.ndarray | None = None
        rx, ry = 0, 0
        lock_x = key in LOCK_X_SEGS
        lock_y = key in LOCK_Y_SEGS
        ref_thresh = 24 if key in DENSE_STEP1_SEGS else 6
        min_mean = 28.0 if key == "50102_g0" else 16.0
        max_mean = 132.0 if key == "50502_g0" else 218.0
        top_v = 4
        bot_v = EN_DLG_V - 8
        bh_v = bot_v - top_v
        boxes = (
            (40, 32, EN_W - 40, bh_v - 32),
            (EN_W // 2 - 80, bh_v // 2 - 80, EN_W // 2 + 80, bh_v // 2 + 80),
        )
        tracked: list[tuple[int, np.ndarray, bool, int, int, float]] = []

        while cur <= f1:
            need_ref = cur in en_want_ref
            need_track = cur in want
            if not (need_ref or need_track):
                if not cap.grab():
                    break
                cur += 1
                continue
            ok, fr = cap.read()
            if not ok:
                break
            if need_ref:
                _capture_en_ref(fr, cur)
            if need_track:
                cr = fr[y0_c : y0_c + ch_c, x0_c : x0_c + cw_c].copy()
                m = float(cr[60 : bot_v, 20:-20].mean())
                if min_mean <= m <= max_mean:
                    nd = not _is_dlg(cr, EN_DLG_V)
                    if ref_v is None:
                        ref_v = cr
                        prev_v = cr
                        rx, ry = 0, 0
                        tracked.append((cur, cr, nd, 0, 0, m))
                    else:
                        assert prev_v is not None
                        diff = float(cv2.absdiff(cr[top_v:bot_v, 20:-20], prev_v[top_v:bot_v, 20:-20]).mean())
                        pcx, pcy = tracked[-1][3], tracked[-1][4]
                        if diff < 0.75:
                            cx, cy = pcx, pcy
                        else:
                            best = (-1.0, 0, 0)
                            for x0, y0, x1, y1 in boxes:
                                tpl = ref_v[top_v + y0 : top_v + y1, x0:x1]
                                roi = cr[top_v:bot_v, :]
                                if roi.shape[0] < tpl.shape[0] or roi.shape[1] < tpl.shape[1]:
                                    continue
                                res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
                                _, mv, _, loc = cv2.minMaxLoc(res)
                                if mv > best[0]:
                                    dx = 0 if lock_x else int(x0 - loc[0])
                                    dy = 0 if lock_y else int((top_v + y0) - (top_v + loc[1]))
                                    best = (mv, dx, dy)
                                if mv >= 0.76:
                                    break
                            if best[0] >= 0.55:
                                cx, cy = rx + best[1], ry + best[2]
                                if (key != "50502_g0" or best[0] >= 0.74) and (abs(best[1]) >= ref_thresh or abs(best[2]) >= ref_thresh):
                                    ref_v = cr
                                    rx, ry = cx, cy
                            else:
                                cx, cy = pcx, pcy
                        prev_v = cr
                        tracked.append((cur, cr, nd, cx, cy, m))
            cur += 1

        if not tracked:
            raise RuntimeError(f"No valid frames decoded for {key}")

        med_m = float(np.median([t[5] for t in tracked]))
        lo_mult = 0.65 if key == "50502_g0" else 0.80
        hi_mult = 1.08 if key == "50502_g0" else (1.12 if key == "50501_g0" else 1.20)
        kept = [t for t in tracked if lo_mult * med_m <= t[5] <= hi_mult * med_m]
        if len(kept) < 6:
            kept = tracked

        n_total = len(kept)
        sel_idx = set(range(0, n_total, max(1, n_total // max(8, max_sel // 2))))
        sel_idx.add(n_total - 1)
        # Greedy spatial pan-coverage: ensure no gap > 24 video px across fast pans
        last_px, last_py = kept[0][3], kept[0][4]
        for idx_k, t_k in enumerate(kept):
            if abs(t_k[3] - last_px) >= 24 or abs(t_k[4] - last_py) >= 24:
                sel_idx.add(idx_k)
                last_px, last_py = t_k[3], t_k[4]
        nd_indices = [i for i, t in enumerate(kept) if t[2]]
        if nd_indices:
            nd_step = max(1, len(nd_indices) // 20)
            sel_idx.update(nd_indices[::nd_step])
            sel_idx.add(nd_indices[-1])
        sel_idx.add(min(range(n_total), key=lambda i: kept[i][3]))
        sel_idx.add(max(range(n_total), key=lambda i: kept[i][3]))
        sel_idx.add(min(range(n_total), key=lambda i: kept[i][4]))
        sel_idx.add(max(range(n_total), key=lambda i: kept[i][4]))

        sel_raw = [kept[i] for i in sorted(sel_idx)[:max_sel]]
        sel_list: list[tuple[int, np.ndarray, bool, int, int]] = []
        w_anchor = cv2.resize(sel_raw[0][1], (W_FR_W, W_FR_H), interpolation=cv2.INTER_LANCZOS4)
        ax_w, ay_w = int(round(sel_raw[0][3] * WORLD_SCALE_EN)), int(round(sel_raw[0][4] * WORLD_SCALE_EN))
        sel_list.append((sel_raw[0][0], sel_raw[0][1], bool(sel_raw[0][2]), ax_w, ay_w))
        w_cur_ref = w_anchor
        rx_w, ry_w = ax_w, ay_w
        top_w, bot_w = 8, WDLG_W - 12
        for fidx, cr, nd, cx_v, cy_v, _m in sel_raw[1:]:
            est_x = int(round(cx_v * WORLD_SCALE_EN))
            est_y = int(round(cy_v * WORLD_SCALE_EN))
            if est_x == rx_w and est_y == ry_w:
                sel_list.append((fidx, cr, bool(nd), est_x, est_y))
                continue
            w_fr = cv2.resize(cr, (W_FR_W, W_FR_H), interpolation=cv2.INTER_LANCZOS4)
            dx_est, dy_est = est_x - rx_w, est_y - ry_w
            x0 = max(30, 30 + dx_est)
            x1 = min(W_FR_W - 30, W_FR_W - 30 + dx_est)
            y0 = max(top_w + 16, top_w + 16 + dy_est)
            y1 = min(bot_w - 16, bot_w - 16 + dy_est)
            cx_w, cy_w = est_x, est_y
            if x1 - x0 >= 120 and y1 - y0 >= 120:
                margin = 8 if key in DENSE_STEP1_SEGS else 24
                tx0, tx1 = max(24, x0 - dx_est), min(W_FR_W - 24, x1 - dx_est)
                ty0, ty1 = max(top_w + 10, y0 - dy_est), min(bot_w - 10, y1 - dy_est)
                tpl = w_cur_ref[ty0:ty1, tx0:tx1]
                sx0 = max(0, tx0 - dx_est - margin)
                sx1 = min(W_FR_W, tx1 - dx_est + margin)
                sy0 = max(top_w, ty0 - dy_est - margin)
                sy1 = min(bot_w, ty1 - dy_est + margin)
                roi = w_fr[sy0:sy1, sx0:sx1]
                if roi.shape[0] >= tpl.shape[0] and roi.shape[1] >= tpl.shape[1]:
                    res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
                    _, mv, _, loc = cv2.minMaxLoc(res)
                    if mv >= 0.72:
                        cx_w = rx_w + (0 if lock_x else int(tx0 - (sx0 + loc[0])))
                        cy_w = ry_w + (0 if lock_y else int(ty0 - (sy0 + loc[1])))
            if abs(cx_w - rx_w) >= 18 or abs(cy_w - ry_w) >= 18:
                w_cur_ref = w_fr
                rx_w, ry_w = cx_w, cy_w
            sel_list.append((fidx, cr, bool(nd), cx_w, cy_w))

        xs = [t[3] for t in sel_list]
        ys = [t[4] for t in sel_list]
        nds_sel = [t for t in sel_list if t[2]]
        ref_tuple = nds_sel[len(nds_sel) // 2] if nds_sel else sel_list[len(sel_list) // 2]
        seg_tracks[key] = {
            "frames": sel_list,
            "pan_world": [min(xs), max(xs), min(ys), max(ys)],
            "ref_fr_vid": ref_tuple[1],
            "ref_nd": bool(ref_tuple[2]),
            "ref_frame_idx": int(ref_tuple[0]),
            "nd_count": len(nd_indices),
        }
        print(f"  [decode EN] {key}: kept={len(sel_list)}/{n_total} nd={len(nd_indices)} pan_w={[min(xs), max(xs), min(ys), max(ys)]}", flush=True)

    # Drain any remaining en_want_ref frames past last job
    while cur <= max_ref_f:
        if cur in en_want_ref:
            ok, fr = cap.read()
            if not ok:
                break
            _capture_en_ref(fr, cur)
        else:
            if not cap.grab():
                break
        cur += 1
    cap.release()

    en_refs: dict[str, tuple[np.ndarray, bool, float, float, int, int]] = {}
    for key, cands in en_refs_cands.items():
        if cands:
            nds = [c for c in cands if c[2]]
            pool = nds if nds else cands
            pool.sort(key=lambda x: x[0])
            ch_c = pool[len(pool) // 2]
            en_refs[key] = (ch_c[1], ch_c[2], ch_c[4], ch_c[5], ch_c[6], ch_c[7])

    # Capture primary JP video reference frames for Stage 1, Stage 9, Stage 10
    prim_refs: dict[str, tuple[np.ndarray, bool, float, float, int, int]] = dict(en_refs)
    for vp_str, reqs in ref_requests.items():
        if Path(vp_str) == en_vp:
            continue
        want_p: dict[int, list[tuple[str, dict[str, int], int, str]]] = {}
        cands_p: dict[str, list[tuple[float, np.ndarray, bool, int, float, float, int, int]]] = {}
        for key, f0, f1, crop, dlg_y, vn in reqs:
            cands_p[key] = []
            span = max(1, f1 - f0)
            for k in range(1, 14):
                fi = int(f0 + span * k / 14)
                want_p.setdefault(fi, []).append((key, crop, dlg_y, vn))
        max_f = max(want_p)
        cap_p = cv2.VideoCapture(vp_str)
        cur_p = 0
        while cur_p <= max_f:
            if cur_p in want_p:
                ok, fr = cap_p.read()
                if not ok:
                    break
                for key, crop, dlg_y, vn in want_p[cur_p]:
                    cr = fr[crop["y"] : crop["y"] + crop["h"], crop["x"] : crop["x"] + crop["w"]].copy()
                    m = float(cr[int(crop["h"] * 0.08) : dlg_y - 10, 16:-16].mean())
                    if 18.0 <= m <= 215.0:
                        sx, sy, xc = _video_ref_geom(vn, crop)
                        cands_p[key].append((m, cr, not _is_dlg(cr, dlg_y), cur_p, sx, sy, dlg_y, xc))
            else:
                if not cap_p.grab():
                    break
            cur_p += 1
        cap_p.release()
        for key, cands in cands_p.items():
            if cands:
                nds = [c for c in cands if c[2]]
                pool = nds if nds else cands
                pool.sort(key=lambda x: x[0])
                ch_c = pool[len(pool) // 2]
                prim_refs[key] = (ch_c[1], ch_c[2], ch_c[4], ch_c[5], ch_c[6], ch_c[7])
        print(f"  [refs JP] {Path(vp_str).name}: {len(reqs)} segments", flush=True)

    return seg_tracks, prim_refs, en_refs


def build_world_placed(
    seg_track: dict[str, Any],
    off_x: int = 0,
    off_y: int = 0,
) -> list[tuple[np.ndarray, np.ndarray, int, int]]:
    placed: list[tuple[np.ndarray, np.ndarray, int, int]] = []
    pad_side = 6
    skip_x = 150
    pause_x = W_FR_W - 102
    ui_h = 78
    dlg_top = WDLG_W - 10

    for _fidx, fr_vid, nd, cx_w, cy_w in seg_track["frames"]:
        w_fr = cv2.resize(fr_vid, (W_FR_W, W_FR_H), interpolation=cv2.INTER_LANCZOS4)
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
    ys, xs = np.where(cov)
    if len(ys):
        pix = stack[:, ys, xs, :]
        pix.sort(axis=0)
        c = cnt[ys, xs]
        k_idx = np.arange(len(c))
        hi = pix[c // 2, k_idx, :]
        lo = pix[np.maximum(0, (c - 1) // 2), k_idx, :]
        canvas[ys, xs, :] = ((lo.astype(np.uint16) + hi.astype(np.uint16) + 1) >> 1).astype(np.uint8)
    return canvas, cov, (min_x, min_y)


def match_canvas_offset(
    anchor: np.ndarray,
    other: np.ndarray,
    box: tuple[int, int, int, int] | None = None,
    grayscale: bool = False,
) -> tuple[float, int, int]:
    oh, ow = other.shape[:2]
    if box is None:
        mask = other.sum(axis=2) > 15
        rows = np.where(mask[:, 45 : ow - 45].mean(axis=1) > 0.85)[0]
        r0 = int(rows[0]) + 15 if len(rows) > 100 else 80
        r1 = int(rows[-1]) - 15 if len(rows) > 100 else oh - 80
        boxes = [
            (40, r0, ow - 40, min(r1, r0 + 360)),
            (40, max(r0, (r0 + r1) // 2 - 180), ow - 40, min(r1, (r0 + r1) // 2 + 180)),
            (40, max(r0, r1 - 360), ow - 40, r1),
        ]
    else:
        boxes = [box]
    pad = 640
    a_src = cv2.cvtColor(anchor, cv2.COLOR_BGR2GRAY) if grayscale else anchor
    o_src = cv2.cvtColor(other, cv2.COLOR_BGR2GRAY) if grayscale else other
    ap = cv2.copyMakeBorder(a_src, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0 if grayscale else (0, 0, 0))
    best = (-1.0, 0, 0)
    for x0, y0, x1, y1 in boxes:
        if x1 - x0 < 60 or y1 - y0 < 60 or y1 > oh or x1 > ow:
            continue
        tpl = o_src[y0:y1, x0:x1]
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


def _clone_rect(img: np.ndarray, dst_xyxy: tuple[int, int, int, int], dx: int, dy: int, feather: int = 4) -> None:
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


def _copy_patch(img: np.ndarray, dst_xyxy: tuple[int, int, int, int], src_xy: tuple[int, int], feather: int = 4) -> None:
    x0, y0, x1, y1 = dst_xyxy
    sx0, sy0 = src_xy
    _clone_rect(img, (x0, y0, x1, y1), sx0 - x0, sy0 - y0, feather=feather)


def _fill_top_hud_notches(img: np.ndarray, cov: np.ndarray | None = None) -> None:
    h, w = img.shape[:2]
    for x0, x1 in ((0, min(w, 175)), (max(0, w - 125), w)):
        blk = (img[:95, x0:x1].sum(axis=2) < 12)
        if cov is not None:
            blk |= ~cov[:95, x0:x1]
        if not blk.any():
            continue
        ys = np.where(blk.any(axis=1))[0]
        if len(ys):
            y_end = int(ys.max()) + 4
            if y_end + 85 < h:
                _copy_patch(img, (x0, 0, x1, y_end), (x0, y_end + 4), feather=4)


def _tile_texture_region(img: np.ndarray, mask: np.ndarray, sample_xyxy: tuple[int, int, int, int]) -> None:
    h, w = img.shape[:2]
    x0, y0, x1, y1 = sample_xyxy
    swatch = img[max(0, y0) : min(h, y1), max(0, x0) : min(w, x1)].copy()
    sh, sw = swatch.shape[:2]
    if sh < 8 or sw < 8 or not mask.any():
        return
    tiled = np.tile(swatch, (h // sh + 2, w // sw + 2, 1))[:h, :w]
    img[mask] = tiled[mask]


def _tile_fill_bottom(img: np.ndarray, valid_y_end: int, sample_xyxy: tuple[int, int, int, int], target_h: int = W_FR_H) -> np.ndarray:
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
    """Clean residual static actors, HUD notches, and unvisited border voids in 1:1 world coords."""
    out = raw_world.copy()
    h, w = out.shape[:2]
    yy_grid = np.arange(h)[:, None]
    xx_grid = np.arange(w)[None, :]
    uncov = (~cov_world) | (out.sum(axis=2) < 12)

    if submap_id == 0:
        # sm00 rooftop_mountain_vista (628x2027): pure blue sky top corners + 2 roof actors
        _copy_patch(out, (0, 0, 155, 110), (160, 0), feather=4)
        _copy_patch(out, (515, 0, w, 110), (370, 0), feather=4)
        _copy_patch(out, (252, 1212, 312, 1298), (182, 1212), feather=4)
        _copy_patch(out, (414, 1222, 474, 1298), (344, 1222), feather=4)
    elif submap_id == 1:
        # sm01 bamboo_grove_lantern (1221x1075): top bamboo corners + 3 actors on right dirt clearing
        _copy_patch(out, (0, 0, 155, 85), (160, 0), feather=4)
        _copy_patch(out, (w - 135, 0, w, 85), (w - 280, 0), feather=4)
        _copy_patch(out, (995, 420, 1060, 545), (950, 495), feather=5)
        _copy_patch(out, (905, 405, 970, 520), (965, 415), feather=5)
        _copy_patch(out, (885, 485, 932, 565), (955, 485), feather=4)
        _tile_texture_region(out, (~cov_world) | (out.sum(axis=2) < 10), (760, 140, 900, 260))
    elif submap_id == 2:
        # sm02 dojo_entrance_stairs (628x695 -> 1087): HUD corners, 4 actors, seamless green lawn bottom
        _copy_patch(out, (0, 0, 155, 86), (160, 0), feather=4)
        _copy_patch(out, (525, 0, w, 86), (390, 0), feather=4)
        _copy_patch(out, (215, 225, 280, 335), (295, 225), feather=4)
        _copy_patch(out, (365, 225, 430, 335), (295, 225), feather=4)
        _copy_patch(out, (215, 380, 280, 485), (290, 380), feather=4)
        _copy_patch(out, (365, 400, 430, 490), (290, 400), feather=4)
        out = _tile_fill_bottom(out, 675, (0, 520, w, 580), target_h=W_FR_H)
    elif submap_id == 3:
        # sm03 forest_gnarled_tree_clearing (1075x825 -> 1087): red stick, Chizuru, canopy voids, forest bottom
        _copy_patch(out, (130, 515, 205, 540), (130, 480), feather=3)
        _copy_patch(out, (785, 575, 855, 695), (865, 575), feather=5)
        _tile_texture_region(out, uncov, (300, 100, 450, 180))
        out = _tile_fill_bottom(out, 800, (460, 740, 620, 800), target_h=W_FR_H)
    elif submap_id == 4:
        # sm04 wasteland_dead_tree_ridge (1751x1441): clean wasteland actors, HUD notches, bottom tan dirt fill
        if w > 1700:
            _copy_patch(out, (1696, 0, w, h), (1638, 0), feather=3)
        _copy_patch(out, (730, 0, 860, 95), (590, 0), feather=4)
        _copy_patch(out, (1615, 0, w, 95), (1460, 0), feather=4)
        _copy_patch(out, (325, 420, 385, 505), (240, 420), feather=5)
        _copy_patch(out, (680, 470, 725, 560), (620, 470), feather=4)
        _copy_patch(out, (1110, 395, 1170, 500), (1030, 395), feather=5)
        _copy_patch(out, (1260, 295, 1345, 360), (1350, 380), feather=5)
        _copy_patch(out, (1430, 455, 1515, 515), (1340, 455), feather=5)
        _copy_patch(out, (240, 880, 315, 995), (330, 880), feather=5)
        _tile_texture_region(out, uncov & (xx_grid < 350) & (yy_grid < 260), (310, 100, 430, 220))
        _tile_texture_region(out, uncov & (xx_grid < 220) & (yy_grid >= 260) & (yy_grid < 550), (240, 340, 370, 460))
        _tile_texture_region(out, uncov & (yy_grid >= 550), (1150, 720, 1300, 900))
    elif submap_id == 5:
        # sm05 dojo_tatami_porch (628x1075): HUD notches + sleeping Ouga head in futon
        _fill_top_hud_notches(out, cov_world)
        _copy_patch(out, (238, 242, 292, 282), (336, 242), feather=3)
    elif submap_id == 6:
        # sm06 bamboo_dojo_gate_road (628x1117): HUD notches + faint ghosts on center dirt path
        _copy_patch(out, (0, 0, 155, 110), (160, 0), feather=4)
        _copy_patch(out, (525, 0, w, 110), (360, 0), feather=4)
        _copy_patch(out, (350, 580, 410, 678), (350, 678), feather=5)
        _copy_patch(out, (235, 545, 290, 600), (235, 610), feather=4)
    elif submap_id == 7:
        # sm07 desert_cactus_canyon_std: clean JP standard map donor
        pass
    elif submap_id == 8:
        # sm08 wooden_bridge_river (773x1075): bridge actors + river/shore corner voids
        _copy_patch(out, (385, 420, 445, 515), (240, 420), feather=5)
        _copy_patch(out, (495, 370, 553, 465), (240, 370), feather=5)
        _copy_patch(out, (574, 395, 650, 495), (655, 395), feather=5)
        _copy_patch(out, (0, 0, 115, 85), (145, 0), feather=4)
        _copy_patch(out, (670, 0, w, 65), (575, 0), feather=4)
        _tile_texture_region(out, uncov & (yy_grid < 120) & (xx_grid < 300), (190, 110, 350, 210))
        _tile_texture_region(out, uncov & (yy_grid >= 680) & (xx_grid < 420), (200, 790, 340, 920))
        _tile_texture_region(out, uncov & (xx_grid >= 500) & (yy_grid >= 680), (735, 760, w, 920))
    elif submap_id == 9:
        # sm09 forest_pond_dark (657x1665): HUD notches, 3 tiny path actors, dark foliage border voids
        _fill_top_hud_notches(out, cov_world)
        _copy_patch(out, (225, 340, 280, 445), (295, 340), feather=5)
        _copy_patch(out, (350, 400, 420, 515), (275, 400), feather=5)
        _copy_patch(out, (225, 1085, 280, 1185), (295, 1085), feather=5)
        _tile_texture_region(out, (~cov_world) | (out.sum(axis=2) < 10), (530, 250, 640, 400))
    elif submap_id == 10:
        # sm10 forest_pond_sunlit (717x1134): HUD notches, center actor, dark foliage border voids
        _fill_top_hud_notches(out, cov_world)
        _copy_patch(out, (315, 375, 385, 495), (410, 375), feather=5)
        _tile_texture_region(out, (~cov_world) | (out.sum(axis=2) < 10), (590, 200, 700, 380))
    elif submap_id == 11:
        # sm11 lakeside_riverbank_clearing (1043x1075): HUD notches, 2 actors, forest/water corner voids
        _fill_top_hud_notches(out, cov_world)
        _copy_patch(out, (130, 695, 195, 805), (210, 695), feather=5)
        _copy_patch(out, (685, 450, 755, 565), (585, 450), feather=5)
        _tile_texture_region(out, uncov & (xx_grid < 540), (60, 230, 240, 360))
        _tile_texture_region(out, uncov & (xx_grid >= 540), (740, 110, 920, 250))
    elif submap_id == 12:
        # sm12 bamboo_grove_twin_jizo (628x1075): HUD notches only (actor-free)
        _fill_top_hud_notches(out, cov_world)
    return out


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
    scale_x: float,
    dlg_y: int,
    scale_y: float | None = None,
    x0_crop: int = 0,
    tone_match: bool = False,
) -> dict[str, Any]:
    sy = scale_y if scale_y is not None else scale_x
    rw = max(16, int(round(ren_world_bgr.shape[1] * scale_x)))
    rh = max(16, int(round(ren_world_bgr.shape[0] * sy)))
    ren_v = cv2.resize(ren_world_bgr, (rw, rh), interpolation=cv2.INTER_AREA)

    y0_t = max(20, int(round(54 * sy / SCALE_V_EN)))
    y1_t = (ref_vid_bgr.shape[0] - 8) if is_nd else max(y0_t + 40, dlg_y - 8)
    x_pad = max(8, int(round(12 * scale_x / SCALE_V_EN)))
    x0_t = max(x0_crop, x_pad)
    tpl_raw = ref_vid_bgr[y0_t:y1_t, x0_t:-x_pad]
    pad_x = max(16, tpl_raw.shape[1] - ren_v.shape[1] + 8)
    pad_y = max(16, tpl_raw.shape[0] - ren_v.shape[0] + 8)
    if tone_match:
        rp_m = cv2.copyMakeBorder(cv2.cvtColor(ren_v, cv2.COLOR_BGR2GRAY), pad_y, pad_y, pad_x, pad_x, cv2.BORDER_REPLICATE)
        tpl_m = cv2.cvtColor(tpl_raw, cv2.COLOR_BGR2GRAY)
    else:
        rp_m = cv2.copyMakeBorder(ren_v, pad_y, pad_y, pad_x, pad_x, cv2.BORDER_REPLICATE)
        tpl_m = tpl_raw
    res = cv2.matchTemplate(rp_m, tpl_m, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(res)
    rx0 = (loc[0] - pad_x) - x0_t
    ry0 = (loc[1] - pad_y) - y0_t

    fh, fw = ref_vid_bgr.shape[:2]
    crop = np.zeros_like(ref_vid_bgr)
    sx0, sy0 = max(0, rx0), max(0, ry0)
    dx0, dy0 = max(0, -rx0), max(0, -ry0)
    cw_u = min(rw - sx0, fw - dx0)
    ch_u = min(rh - sy0, fh - dy0)
    if cw_u > 0 and ch_u > 0:
        crop[dy0 : dy0 + ch_u, dx0 : dx0 + cw_u] = ren_v[sy0 : sy0 + ch_u, sx0 : sx0 + cw_u]

    a_band = ref_vid_bgr[y0_t:y1_t, x0_t:-x_pad].astype(np.float32)
    b_band = crop[y0_t:y1_t, x0_t:-x_pad].astype(np.float32)
    diff = np.abs(a_band - b_band).mean(axis=2)
    thr = float(np.percentile(diff, 75.0))
    bg_mask = diff <= thr
    if tone_match and bg_mask.sum() > 200:
        b_adj = b_band.copy()
        for ch in range(3):
            ap = a_band[:, :, ch][bg_mask]
            bp = b_band[:, :, ch][bg_mask]
            g = float(ap.std() / max(1.0, bp.std()))
            b = float(ap.mean() - g * bp.mean())
            b_adj[:, :, ch] = np.clip(b_band[:, :, ch] * g + b, 0.0, 255.0)
        b_eval = b_adj
        b_u8 = np.clip(np.round(b_adj), 0, 255).astype(np.uint8)
        diff_t = np.abs(a_band - b_eval).mean(axis=2)
        bg_mask = diff_t <= float(np.percentile(diff_t, 75.0))
    else:
        b_eval = b_band
        b_u8 = crop[y0_t:y1_t, x0_t:-x_pad]
    va = a_band[bg_mask]
    vb = b_eval[bg_mask]
    va_c = va - va.mean()
    vb_c = vb - vb.mean()
    ncc_bg = float((va_c * vb_c).sum() / (np.linalg.norm(va_c) * np.linalg.norm(vb_c) + 1e-9))
    ssim_bg = _masked_ssim(ref_vid_bgr[y0_t:y1_t, x0_t:-x_pad], b_u8, bg_mask)

    return {
        "full_ncc": round(float(mv), 4),
        "bg_ncc": round(ncc_bg, 4),
        "bg_ssim": round(ssim_bg, 4),
        "cam_world": [round(rx0 / scale_x, 1), round(ry0 / sy, 1)],
        "crop_ren_vid": crop,
        "eval_y_range": [y0_t, y1_t],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build Area 755 custom reconstructed map 29755100.cpk")
    ap.add_argument("--dump-raw", type=Path, default=None, help="Dump raw & cleaned world PNGs for inspection")
    args = ap.parse_args(argv)

    t0 = time.time()
    idx = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    scenes = list(idx.get("scenes") or [])
    videos_meta = idx.get("videos") or {}

    print("[1/5] Single-pass decoding Area 755 segments & world-scale pan tracking...", flush=True)
    seg_tracks, prim_refs, en_refs = decode_and_track_all(scenes, videos_meta)

    print("[2/5] Compositing 12 submap canvases in 1:1 world space...", flush=True)

    def stitch_single(seg_key: str) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
        pl = build_world_placed(seg_tracks[seg_key])
        bgr, cov, _ = stitch_frames_median(pl)
        bgr, cov = crop_to_cov(bgr, cov)
        return bgr, cov, {"pan_world": seg_tracks[seg_key]["pan_world"]}

    def stitch_aligned(
        seg_keys: list[str],
        box_hints: dict[str, tuple[int, int, int, int]] | None = None,
        color_match_segs: set[str] | None = None,
        extend_only_segs: set[str] | None = None,
    ) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
        anchor_key = seg_keys[0]
        base_pl = build_world_placed(seg_tracks[anchor_key])
        base_bgr, base_cov, (bx, by) = stitch_frames_median(base_pl)
        all_pl = list(base_pl)
        ext_queue: list[tuple[str, np.ndarray, np.ndarray, int, int]] = []
        align_info: dict[str, Any] = {}
        for sk in seg_keys[1:]:
            pl = build_world_placed(seg_tracks[sk])
            cb, cb_cov, (cx, cy) = stitch_frames_median(pl)
            hint = (box_hints or {}).get(sk)
            use_gray = bool((color_match_segs and sk in color_match_segs) or (extend_only_segs and sk in extend_only_segs))
            # Match against merged primary canvas first if already multi-segment
            if len(all_pl) > len(base_pl):
                merged_bgr, _, (mx, my) = stitch_frames_median(all_pl)
                mv, ox_m, oy_m = match_canvas_offset(merged_bgr, cb, box=hint, grayscale=use_gray)
                ox = ox_m + mx - bx
                oy = oy_m + my - by
            else:
                mv, ox, oy = match_canvas_offset(base_bgr, cb, box=hint, grayscale=use_gray)
            dx = (bx + ox) - cx
            dy = (by + oy) - cy
            # Optional affine per-channel color match (e.g. Stage 10 sepia flashback -> daylight)
            gain = np.ones(3, dtype=np.float32)
            bias = np.zeros(3, dtype=np.float32)
            if use_gray:
                cur_bgr, cur_cov, (cur_x, cur_y) = stitch_frames_median(all_pl)
                cur_ox = bx + ox - cur_x
                cur_oy = by + oy - cur_y
                ix0 = max(0, cur_ox)
                iy0 = max(0, cur_oy)
                ix1 = min(cur_bgr.shape[1], cur_ox + cb.shape[1])
                iy1 = min(cur_bgr.shape[0], cur_oy + cb.shape[0])
                if ix1 - ix0 >= 80 and iy1 - iy0 >= 80:
                    m_ov = cur_cov[iy0:iy1, ix0:ix1] & cb_cov[iy0 - cur_oy : iy1 - cur_oy, ix0 - cur_ox : ix1 - cur_ox]
                    if int(m_ov.sum()) >= 4000:
                        a_px = cur_bgr[iy0:iy1, ix0:ix1][m_ov].astype(np.float32)
                        b_px = cb[iy0 - cur_oy : iy1 - cur_oy, ix0 - cur_ox : ix1 - cur_ox][m_ov].astype(np.float32)
                        for ch in range(3):
                            sa = float(a_px[:, ch].std())
                            sb = float(b_px[:, ch].std())
                            g_c = max(0.70, min(1.45, sa / max(1.0, sb)))
                            gain[ch] = g_c
                            bias[ch] = float(a_px[:, ch].mean()) - g_c * float(b_px[:, ch].mean())
            if extend_only_segs and sk in extend_only_segs:
                cb_corr = np.clip(np.round(cb.astype(np.float32) * gain[None, None, :] + bias[None, None, :]), 0, 255).astype(np.uint8)
                ext_queue.append((sk, cb_corr, cb_cov, cx + dx, cy + dy))
            else:
                for fr, vm, px, py in pl:
                    if use_gray:
                        fr_c = np.clip(np.round(fr.astype(np.float32) * gain[None, None, :] + bias[None, None, :]), 0, 255).astype(np.uint8)
                    else:
                        fr_c = fr
                    all_pl.append((fr_c, vm, px + dx, py + dy))
            align_info[sk] = {"ncc": round(mv, 4), "offset_world": [dx, dy]}
            print(f"    align {sk} -> {anchor_key}: ncc={mv:.4f} offset_world=({dx}, {dy})", flush=True)

        out_bgr, out_cov, (out_x, out_y) = stitch_frames_median(all_pl)
        if ext_queue:
            x0_u = min([out_x] + [ex for _, _, _, ex, _ in ext_queue])
            y0_u = min([out_y] + [ey for _, _, _, _, ey in ext_queue])
            x1_u = max([out_x + out_bgr.shape[1]] + [ex + eimg.shape[1] for _, eimg, _, ex, _ in ext_queue])
            y1_u = max([out_y + out_bgr.shape[0]] + [ey + eimg.shape[0] for _, eimg, _, _, ey in ext_queue])
            uw, uh = x1_u - x0_u, y1_u - y0_u
            u_bgr = np.zeros((uh, uw, 3), dtype=np.uint8)
            u_cov = np.zeros((uh, uw), dtype=bool)
            for _, eimg, ecov, ex, ey in ext_queue:
                eh, ew = eimg.shape[:2]
                px, py = ex - x0_u, ey - y0_u
                u_bgr[py : py + eh, px : px + ew][ecov] = eimg[ecov]
                u_cov[py : py + eh, px : px + ew] |= ecov
            bh_p, bw_p = out_bgr.shape[:2]
            bx0, by0 = out_x - x0_u, out_y - y0_u
            base_full = np.zeros((uh, uw, 3), dtype=np.uint8)
            base_mask = np.zeros((uh, uw), dtype=bool)
            base_full[by0 : by0 + bh_p, bx0 : bx0 + bw_p] = out_bgr
            base_mask[by0 : by0 + bh_p, bx0 : bx0 + bw_p] = out_cov
            # Feather border pixels inside base_mask that also overlap u_cov
            dist = cv2.distanceTransform(base_mask.astype(np.uint8), cv2.DIST_L2, 3)
            alpha = np.clip(dist / 16.0, 0.0, 1.0)
            ov_blend = base_mask & u_cov & (alpha < 1.0)
            u_bgr[base_mask & (~ov_blend)] = base_full[base_mask & (~ov_blend)]
            if ov_blend.any():
                a_w = alpha[ov_blend, None]
                u_bgr[ov_blend] = np.clip(
                    np.round(base_full[ov_blend].astype(np.float32) * a_w + u_bgr[ov_blend].astype(np.float32) * (1.0 - a_w)),
                    0,
                    255,
                ).astype(np.uint8)
            out_bgr = u_bgr
            out_cov = u_cov | base_mask
        out_bgr, out_cov = crop_to_cov(out_bgr, out_cov)
        return out_bgr, out_cov, align_info

    sm_raw: list[tuple[int, str, list[str], list[str], np.ndarray, np.ndarray, dict[str, Any], str]] = []

    c00, v00, a00 = stitch_aligned(["51002_g5", "50101_g0"], box_hints={"50101_g0": (40, 120, 580, 540)})
    sm_raw.append((0, "rooftop_mountain_vista", ["397550101", "397551002"], ["51002_g5", "50101_g0"], c00, v00, a00, "Ninja village rooftop courtyard & snow-capped mountain panorama (397550101 + 397551002 seg5)"))

    c01, v01, a01 = stitch_aligned(["50102_g0", "50701_g0"])
    sm_raw.append((1, "bamboo_grove_lantern", ["397550102", "397550701"], ["50102_g0", "50701_g0"], c01, v01, a01, "Bamboo grove clearing with stone lantern & dead tree trunk (397550102 + 397550701)"))

    c02, v02, a02 = stitch_single("50201_g0")
    sm_raw.append((2, "dojo_entrance_stairs", ["397550201"], ["50201_g0"], c02, v02, a02, "Wooden Japanese dojo entrance steps & red pillars (397550201)"))

    c03, v03, a03 = stitch_aligned(["50302_g0", "50202_g0", "50203_g0"], box_hints={"50202_g0": (100, 100, 560, 450), "50203_g0": (100, 80, 560, 420)})
    sm_raw.append((3, "forest_gnarled_tree_clearing", ["397550202", "397550203", "397550302"], ["50302_g0", "50202_g0", "50203_g0"], c03, v03, a03, "Dark forest clearing with stream & giant gnarled tree (397550202 + 397550203 + 397550302)"))

    c04, v04, a04 = stitch_aligned(
        ["50502_g0", "50501_g0", "51002_g3"],
        box_hints={"50501_g0": (20, 420, 480, 625), "51002_g3": (40, 40, 600, 420)},
        color_match_segs={"51002_g3"},
        extend_only_segs={"51002_g3"},
    )
    sm_raw.append((4, "wasteland_dead_tree_ridge", ["397550501", "397550502", "397551002"], ["50502_g0", "50501_g0", "51002_g3"], c04, v04, a04, "Wasteland rocky ridge with dead tree (397550501 + 397550502 + 397551002 seg3)"))

    c05, v05, a05 = stitch_aligned(["50601_g0", "50603_g0"])
    sm_raw.append((5, "dojo_tatami_porch", ["397550601", "397550603"], ["50601_g0", "50603_g0"], c05, v05, a05, "Japanese dojo porch & tatami room (397550601 + 397550603 seg0)"))

    c06, v06, a06 = stitch_aligned(["50602_g0", "51002_g2"], extend_only_segs={"51002_g2"})
    sm_raw.append((6, "bamboo_dojo_gate_road", ["397550602", "397551002"], ["50602_g0", "51002_g2"], c06, v06, a06, "Bamboo-lined dirt road to white-walled Japanese gate (397550602 + 397551002 seg2)"))

    # sm07: Genuine JP surviving standard map donor 171010800.cpk sm00 (used mid-scene by 7550608)
    sm00_std_bgr, sm00_std_meta = render_mbc_submap(vst.JP_PACK / "171010800.cpk", vst.JP_PACK / "map_common.cpk", target_map_id=0)
    sm00_std_cov = sm00_std_bgr.sum(axis=2) > 0
    sm_raw.append((7, "desert_cactus_canyon_std", ["397550603", "397550604"], ["50603_g1", "50604_g0"], sm00_std_bgr, sm00_std_cov, {"jp_donor": "171010800.cpk sm00"}, "Desert cactus canyon from 171010800.cpk sm00 (397550603 seg1 + 397550604 seg0)"))

    c08, v08, a08 = stitch_aligned(
        ["50604_g2", "51002_g4"],
        box_hints={"51002_g4": (120, 80, 560, 600)},
        extend_only_segs={"51002_g4"},
    )
    sm_raw.append((8, "wooden_bridge_river", ["397550604", "397551002"], ["50604_g2", "51002_g4"], c08, v08, a08, "Wooden bridge over river & grassy shore (397550604 seg2 + 397551002 seg4)"))

    c09, v09, a09 = stitch_aligned(["50803_g0", "50801_g0", "50802_g0"])
    sm_raw.append((9, "forest_pond_dark", ["397550801", "397550802", "397550803"], ["50803_g0", "50801_g0", "50802_g0"], c09, v09, a09, "Dark forest pond clearing (397550801 + 397550802 + 397550803)"))

    c10, v10, a10 = stitch_aligned(["51002_g0", "51001_g0"], box_hints={"51001_g0": (120, 620, 560, 960)})
    sm_raw.append((10, "forest_pond_sunlit", ["397551001", "397551002"], ["51002_g0", "51001_g0"], c10, v10, a10, "Sunlit forest pond clearing (397551001 + 397551002 seg0)"))

    c11, v11, a11 = stitch_single("50902_g0")
    sm_raw.append((11, "lakeside_riverbank_clearing", ["397550902"], ["50902_g0"], c11, v11, a11, "Lakeside riverbank clearing with cliff waterfall (397550902)"))

    c12, v12, a12 = stitch_single("51002_g1")
    sm_raw.append((12, "bamboo_grove_twin_jizo", ["397551002"], ["51002_g1"], c12, v12, a12, "Bamboo grove clearing with twin stone jizo statues (397551002 seg1)"))

    if args.dump_raw:
        args.dump_raw.mkdir(parents=True, exist_ok=True)
        for mid, slug, _, _, raw_w, cov_w, _, _ in sm_raw:
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_raw.png"), raw_w)
            clean_w = clean_submap_world(mid, raw_w, cov_w)
            cv2.imwrite(str(args.dump_raw / f"sm{mid:02d}_{slug}_clean.png"), clean_w)
        print(f"Dumped {len(sm_raw)} raw + clean canvases to {args.dump_raw}", flush=True)
        return 0

    print("[3/5] Cleaning actors/HUD edges & packing 58x58 tiles with prefix 'c755_mc_'...", flush=True)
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
        print(f"  sm{mid:02d} ({slug:30s}): content={ww}x{wh} tiles={tw:2d}x{th:2d} ({tw*TILE_PX}x{th*TILE_PX}w)", flush=True)

    chips, chip_pngs = packer.export_sheets()
    total_tiles = sum(packer._sheet_counts)
    total_entries = 3 + len(chip_pngs)
    print(f"  Packed {total_tiles} unique tiles into {len(chips)} mapchip sheets (prefix='c755_mc_', total CPK entries={total_entries})", flush=True)

    print("[4/5] Compiling map.bin, packing 29755100.cpk & verifying CriWare integrity...", flush=True)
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
        f"{120002 + 2 * m['submap_id']},무사의 삶의 방식 · 구역 {m['submap_id']}\r\n"
        for m in submaps_meta
    )
    assert "\r\n" in map_text_lines and "\n" not in map_text_lines.replace("\r\n", "")
    assert not _JP_RE.search(map_text_lines), "Japanese character in map_text!"
    for _, fn in chips:
        assert fn.startswith("c755_mc_"), f"Invalid chip prefix: {fn}"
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

    print("[5/5] Verifying all 13 custom submaps & 5 surviving standard scenes + rendering proof sheet...", flush=True)
    proof_rows: list[np.ndarray] = []
    scene_assignments: dict[str, dict[str, Any]] = {}
    all_bg_nccs: list[float] = []
    all_bg_ssims: list[float] = []

    for m_meta in submaps_meta:
        mid = int(m_meta["submap_id"])
        slug = m_meta["slug"]
        rendered_bgr, rmeta = render_mbc_submap(OUT_CPK, vst.JP_PACK / "map_common.cpk", target_map_id=mid)
        seg_scores: dict[str, Any] = {}
        prim_ref: np.ndarray | None = None
        prim_crop: np.ndarray | None = None
        prim_sk = m_meta["segments"][0]

        prim_disp_ncc = None
        prim_disp_ssim = None
        for sk in m_meta["segments"]:
            sid = f"3975{sk[:5]}"
            is_flashback_tint = sk in ("51002_g2", "51002_g3", "51002_g4")
            ref_fr, ref_nd, ref_sx, ref_sy, ref_dlg_y, ref_x0c = prim_refs[sk]
            ev = eval_bg_metrics(rendered_bgr, ref_fr, ref_nd, ref_sx, ref_dlg_y, scale_y=ref_sy, x0_crop=ref_x0c, tone_match=is_flashback_tint)
            en_bg_ncc = None
            en_bg_ssim = None
            if sk in en_refs and (en_refs[sk][2] != ref_sx or en_refs[sk][3] != ref_sy):
                efr, end, esx, esy, edlg, exc = en_refs[sk]
                ev_en = eval_bg_metrics(rendered_bgr, efr, end, esx, edlg, scale_y=esy, x0_crop=exc, tone_match=is_flashback_tint)
                en_bg_ncc = ev_en["bg_ncc"]
                en_bg_ssim = ev_en["bg_ssim"]

            if prim_ref is None:
                # For proof sheet, use EN 720p ref if available for crisp 9:16 parity (else primary)
                if sk in en_refs and (en_refs[sk][2] != ref_sx or en_refs[sk][3] != ref_sy):
                    efr, end, esx, esy, edlg, exc = en_refs[sk]
                    ev_disp = eval_bg_metrics(rendered_bgr, efr, end, esx, edlg, scale_y=esy, x0_crop=exc, tone_match=is_flashback_tint)
                    prim_ref = efr
                    prim_crop = ev_disp["crop_ren_vid"]
                    prim_disp_ncc = ev_disp["bg_ncc"]
                    prim_disp_ssim = ev_disp["bg_ssim"]
                else:
                    prim_ref = ref_fr
                    prim_crop = ev["crop_ren_vid"]
                    prim_disp_ncc = ev["bg_ncc"]
                    prim_disp_ssim = ev["bg_ssim"]
                prim_sk = sk

            pan_w = seg_tracks[sk]["pan_world"] if sk in seg_tracks else [0, 0, 0, 0]
            seg_scores[sk] = {
                "scene_id": sid,
                "full_ncc": ev["full_ncc"],
                "bg_ncc": ev["bg_ncc"],
                "bg_ssim": ev["bg_ssim"],
                **({"en_ref_bg_ncc": en_bg_ncc, "en_ref_bg_ssim": en_bg_ssim} if en_bg_ncc is not None else {}),
                "cam_world": ev["cam_world"],
                "pan_world": pan_w,
            }
            all_bg_nccs.append(ev["bg_ncc"])
            all_bg_ssims.append(ev["bg_ssim"])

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
                **({"en_ref_bg_ncc": en_bg_ncc} if en_bg_ncc is not None else {}),
                "pan_world": pan_w,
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
            f"  sm{mid:02d} ({slug:30s}): bg_ncc={m_meta['verify']['min_bg_ncc']:.4f}..{m_meta['verify']['avg_bg_ncc']:.4f} "
            f"bg_ssim={m_meta['verify']['min_bg_ssim']:.4f}",
            flush=True,
        )

        # Render compact side-by-side row: Original Ref | Reconstructed Crop | Full Submap Overview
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
        cv2.putText(row, f"sm{mid:02d} {slug[:12]} ({prim_sk[-5:]})", (4, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(
            row,
            f"NCC={prim_disp_ncc:.4f} SSIM={prim_disp_ssim:.4f}",
            (tw_p + 4, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.35,
            (80, 255, 80) if prim_disp_ncc >= 0.985 else (0, 165, 255),
            1,
            cv2.LINE_AA,
        )
        sids_lbl = ",".join(s[-3:] for s in m_meta["scenes"])
        cv2.putText(
            row,
            f"scenes=[{sids_lbl}] {m_meta['world_w']}x{m_meta['world_h']}w pan=[{pw_r[0]}..{pw_r[1]},{pw_r[2]}..{pw_r[3]}]",
            (2 * tw_p + 6, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.35,
            (235, 235, 235),
            1,
            cv2.LINE_AA,
        )
        proof_rows.append(row)

    # Note 397550604_g1 (black-screen narration cut) on scene_assignments
    if "397550604" in scene_assignments:
        scene_assignments["397550604"]["segments"].insert(1, {
            "segment": "50604_g1",
            "submap_id": None,
            "slug": "black_screen_narration",
            "note": "Pure black screen narration interval (1363.9..1380.3s); reproduced via fade_black on 29755100.cpk",
        })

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

    # Verify all 5 surviving standard map scenes using lossless render_mbc_submap
    std_verify_specs = [
        ("397550301", 271202, "171020200.cpk", 7, "Japanese stone courtyard with grass (standard map 271202)"),
        ("397550401", 271202, "171020200.cpk", 7, "Japanese stone courtyard southern red gate (standard map 271202)"),
        ("397550402", 271108, "171010800.cpk", 8, "Dark fortress golden arch (standard map 271108)"),
        ("397550702", 213201, "113020100.cpk", 6, "Wooden airship/vessel deck (standard map 213201, objs=137)"),
        ("397550901", 271202, "171020200.cpk", 7, "Japanese stone courtyard with grass (standard map 271202)"),
    ]
    for sid, map_id, cpk_name, sm_idx, desc in std_verify_specs:
        sk = f"{sid[-5:]}_g0"
        ref_fr, ref_nd, ref_sx, ref_sy, ref_dlg_y, ref_x0c = prim_refs[sk]
        std_bgr, std_meta = render_mbc_submap(vst.JP_PACK / cpk_name, vst.JP_PACK / "map_common.cpk", target_map_id=sm_idx)
        ev = eval_bg_metrics(std_bgr, ref_fr, ref_nd, ref_sx, ref_dlg_y, scale_y=ref_sy, x0_crop=ref_x0c)
        en_bg_ncc = None
        if sk in en_refs and (en_refs[sk][2] != ref_sx or en_refs[sk][3] != ref_sy):
            efr, end, esx, esy, edlg, exc = en_refs[sk]
            ev_en = eval_bg_metrics(std_bgr, efr, end, esx, edlg, scale_y=esy, x0_crop=exc)
            en_bg_ncc = ev_en["bg_ncc"]
        scene_assignments[sid] = {
            "scene_id": sid,
            "map_type": "standard",
            "map_id": map_id,
            "cpk": cpk_name,
            "submap_id": sm_idx,
            "bg_ncc": ev["bg_ncc"],
            "bg_ssim": ev["bg_ssim"],
            "full_ncc": ev["full_ncc"],
            **({"en_ref_bg_ncc": en_bg_ncc} if en_bg_ncc is not None else {}),
            "world_size": [int(std_meta["world_w"]), int(std_meta["world_h"])],
            "cam_world": ev["cam_world"],
            "description": desc,
        }
        en_lbl = f" (en_ref={en_bg_ncc:.4f})" if en_bg_ncc is not None else ""
        print(f"  [STD] {sid} -> {cpk_name} sm{sm_idx:02d} (map_id={map_id}): bg_ncc={ev['bg_ncc']:.4f}{en_lbl} bg_ssim={ev['bg_ssim']:.4f}", flush=True)

    events_summary = None
    if EVENTS_SUMMARY_JSON.is_file():
        events_summary = json.loads(EVENTS_SUMMARY_JSON.read_text(encoding="utf-8"))

    ev_by_sid = {str(s["scene_id"]): s for s in (events_summary.get("scenes") if events_summary else [])}
    scenes_report: list[dict[str, Any]] = []
    for sc in scenes:
        sid = str(sc["scene_id"])
        sa = scene_assignments.get(sid)
        ev_s = ev_by_sid.get(sid)
        bgm_segs = sc.get("bgm_segments") or []
        if bgm_segs:
            best_b = max(bgm_segs, key=lambda x: (not bool(x.get("low_confidence")), float(x.get("t_end", x.get("end_sec", 0.0))) - float(x.get("t_start", x.get("start_sec", 0.0)))))
            primary_bgm = int(best_b["bgm_id"])
            bgm_note = "audio_spectrum_match"
        else:
            decl = sc.get("declared_bgm_ids") or []
            primary_bgm = int(decl[0]) if decl else None
            bgm_note = "declared_bgm_ids"

        scenes_report.append({
            "scene_id": sid,
            "stage": sc["stage"],
            "mission_id": sc["mission_id"],
            "declared_map_ids": sc.get("declared_map_ids"),
            "map_assignment": sa,
            "primary_bgm_id": primary_bgm,
            "bgm_note": bgm_note,
            "events_30fps_counts": ev_s["counts"] if ev_s else None,
            "strict_window_check": ev_s["strict_window_check"] if ev_s else None,
        })

    summary_doc = {
        "schema_version": "1.0",
        "area_id": AREA_ID,
        "area_name_ko": "무사의 삶의 방식",
        "area_name_jp": "もののふの生き様",
        "area_name_en": "Way of the Warrior",
        "custom_cpk": {
            "path": str(OUT_CPK.relative_to(ROOT)).replace("\\", "/"),
            "size_bytes": OUT_CPK.stat().st_size,
            "chip_prefix": "c755_mc_",
            "unique_tile_count": total_tiles,
            "mapchip_sheet_count": len(chips),
            "chip_sheets": chip_png_stats,
            "template_cpk": tpl_path.name,
            "cpk_toc_sorted": bool(sorted_ok),
            "cpk_itoc_bijection": bool(bijection_ok),
            "submap_count": len(submaps_meta),
            "median_bg_ncc": round(float(np.median(all_bg_nccs)), 4),
            "median_bg_ssim": round(float(np.median(all_bg_ssims)), 4),
            "min_bg_ncc": round(min(all_bg_nccs), 4),
            "min_bg_ssim": round(min(all_bg_ssims), 4),
        },
        "scene_map_overrides_required": {
            "397550602.cpk": "29755100.cpk",
            "397550603.cpk": "29755100.cpk",
            "397550604.cpk": "29755100.cpk",
        },
        "anomalies": [
            {
                "id": "7550606_397550602_declared_std_mismatch",
                "detail": (
                    "F_MISSION_MST mission 7550606 declares q4f9IdMs='271108,397550602,400311' (171010800.cpk), "
                    "but exhaustive pixel matching across all 18 submaps of 171010800.cpk (with full objs rendering) "
                    "yields full_ncc <= 0.4273. Visually, 397550602 matches 397551002_g2 (bamboo-lined dirt road to "
                    "white-walled dojo gate, ncc=0.9873) in custom map 29755100.cpk (sm06). Requires overriding "
                    "397550602.cpk -> 29755100.cpk (in _SCENE_MAP_OVERRIDES and/or F_MISSION_MST/single-scene loader)."
                ),
            },
            {
                "id": "7550608_multi_scene_mid_scene_map_switch",
                "detail": (
                    "Multi-scene mission 7550608 (q4f9IdMs='297551,271108,397550603,397550604,400106,400305') contains "
                    "mid-scene map transitions in BOTH scenes: 397550603 switches from dojo porch (297551 sm05) to "
                    "desert canyon (171010800.cpk sm00, bg_ncc=0.9932), and 397550604 switches from desert canyon "
                    "(171010800.cpk sm00, bg_ncc=0.9903) -> black narration cut (1363.9..1380.3s) -> wooden bridge "
                    "(297551 sm08). Embedding 171010800.cpk sm00 cleanly as 29755100.cpk sm07 lets both scenes run "
                    "on 29755100.cpk via _SCENE_MAP_OVERRIDES ('397550603.cpk': '29755100.cpk', '397550604.cpk': '29755100.cpk')."
                ),
            },
            {
                "id": "113020100_sm06_requires_obj_rendering",
                "detail": (
                    "397550702 (mission 7550707, declared 213201 / 113020100.cpk) achieves bg_ncc=0.9765 against "
                    "113020100.cpk sm06 when all 137 map objects (objs) are rendered via map_bin_compiler.parse_map_bin "
                    "(tools/video_scene_tracker.render_submap_reference skips 0x41a objs, scoring 0.8401)."
                ),
            },
            {
                "id": "stage10_epilogue_flashback_color_grade",
                "detail": (
                    "Stage 10 epilogue montage segments 397551002_g2/g3/g4 carry a warm sepia flashback tint over "
                    "daylight maps shared with 397550602, 397550502, and 397550604_g2; affine per-channel color "
                    "normalization aligns them cleanly without seam artifacts while preserving bg_ncc >= 0.985."
                ),
            },
        ],
        "submaps": submaps_meta,
        "scenes": scenes_report,
        "events_30fps_oow_violations": events_summary.get("oow_violations") if events_summary else None,
        "elapsed_sec": round(time.time() - t0, 2),
    }
    _atomic_write_json(OUT_SUMMARY, summary_doc)
    print(
        f"Done in {time.time() - t0:.1f}s | median bg_ncc={summary_doc['custom_cpk']['median_bg_ncc']:.4f} "
        f"| median bg_ssim={summary_doc['custom_cpk']['median_bg_ssim']:.4f}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
