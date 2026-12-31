#!/usr/bin/env python3
"""Compile all 10 custom-map scenes of Story Event 801 (軋んだ光 / 삐걱거리는 빛 · Citra).

Reads (read-only):
  - translations/story-reconstruct/801_s1_s2_dialogues.json
  - translations/story-reconstruct/801_s3_s4_dialogues.json
  - translations/story-reconstruct/801_s5_s6_dialogues.json
  - translations/story-reconstruct/801_s7_s8_dialogues.json
  - build/out/story_reconstruct/801/29810100.cpk (custom base map, submaps sm00..sm06)
  - build/out/story_reconstruct/801/videos/jp_part1_wyhItYRpHrw.mp4 (30fps JP reference)
  - build/out/story_reconstruct/801/videos/jp_part2_vXw8BxYW4SU.mp4 (cliff lighting and ripples)
  - Genuine JP assets in D:/Downloads/ffbejpdata/ffbejpdata/:
      * 550512102.cpk (npc200102701.png collapsed thief, npc200102711.png collapsed/gun-aim Shifty Man)
      * 151020103.cpk (npc100004401.png collapsed Sophia)
      * Clean CriWare templates: 737060701.cpk (3-file), 111010101.cpk (4-file),
        122010204.cpk (5-file), 111020220.cpk (6-file), 132010902.cpk (7-file)

Outputs (under build/out/story_reconstruct/801/cpks/):
  1. 398100201.cpk (sm00 macmedi_workshop,          BGM 400318 -> 400312 -> 400318, 41 dialogues)
  2. 398100202.cpk (sm01 wasteland_dead_tree_east,  BGM 400206 -> 400320,           13 dialogues)
  3. 398100203.cpk (sm01 wasteland_dead_tree_east,  BGM 400317,                      6 dialogues)
  4. 398100401.cpk (sm00 macmedi_workshop,          BGM 400318 -> 400312,           32 dialogues)
  5. 398100502.cpk (sm00 macmedi_workshop,          BGM 400304,                     10 dialogues)
  6. 398100503.cpk (sm02 wasteland_sunlit_ridge,    BGM 400311,                     13 dialogues)
  7. 398100601.cpk (sm03 town_statue_plaza,         BGM 400307 -> rain,             14 dialogues)
  8. 398100602.cpk (sm04 cobblestone_bridge_river,  rain ambience only,             11 dialogues)
  9. 398100603.cpk (sm04 -> sm05 dark_void_vortex,  rain ambience only,              5 dialogues)
 10. 398100801.cpk (sm06 ocean_cliff_overlook,      BGM 400206,                     10 dialogues)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_801_custom_cpks.py
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
JP_PACK = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")

for _p in (
    ROOT / "tools",
    ROOT / "tools" / "vendor",
    MAIN_ROOT / "tools" / "vendor",
    ROOT / "build",
    ROOT / "build" / "engine_overlay",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from cricodecs import cpk  # noqa: E402
import cpk_inplace  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
import video_scene_tracker as vst  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
AREA_DIR = ROOT / "build" / "out" / "story_reconstruct" / "801"
OUT_DIR = AREA_DIR / "cpks"
MAP_298101_CPK = AREA_DIR / "29810100.cpk"
JP1_VIDEO = AREA_DIR / "videos" / "jp_part1_wyhItYRpHrw.mp4"
JP2_VIDEO = AREA_DIR / "videos" / "jp_part2_vXw8BxYW4SU.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8, all PNG slots >= 15 chars)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 3 event files + 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 event files + 3 PNG slots
TEMPLATE_7FILE = JP_PACK / "132010902.cpk"  # 3 event files + 4 PNG slots

# Unique CCTextureCache-safe custom PNG filenames (<= 16 chars, prefix c801p2_)
FN_GUN = "c801p2_gun.png"      # 58x58   Citra gauntlet gun on workbench (201, 401)
FN_B0DN = "c801p2_b0dn.png"    # 58x58   collapsed thief 200102700 (from 550512102.cpk/npc200102701.png)
FN_B1DN = "c801p2_b1dn.png"    # 58x58   collapsed Shifty Man 200102710 (from 550512102.cpk/npc200102711.png 0,0)
FN_SHGN = "c801p2_shgn.png"    # 58x116  Shifty Man aiming gun UP (from 550512102.cpk/npc200102711.png 58,0)
FN_CTST = "c801p2_ctst.png"    # 58x58   Citra summoner staff raised UP (502 @ 1173..1177.5s)
FN_MACDN = "c801p2_macdn.png"  # 58x58   collapsed Macmedi on ridge (503)
FN_LOTDN = "c801p2_lotdn.png"  # 58x58   collapsed Lotti on ridge (503)
FN_SOPDN = "c801p2_sopdn.png"  # 58x58   dead Sophia face-down (from 151020103.cpk/npc100004401.png 85,8)
FN_FL1 = "c801p2_fl1.png"      # 640x756 Flashback 1 white-vignette (602: Lightlord facing Raegen)
FN_FL2 = "c801p2_fl2.png"      # 640x756 Flashback 2 white-vignette (602: Lightlord, kneeling Raegen, dead Sophia)
FN_BLACK = "c801p2_black.png"  # Foreground below the stairs in 502 and behind the dialogue panel in 602
FN_RAYS = "c801p2_rays.png"
FN_SEA = "c801p2_sea.png"
RAIN_AMBIENCE = "bg_Rain.acb"

# Verified native NPC IDs (all present in npc1.cpk)
NPC_DARK = 100000800      # 58x116 Veritas of the Dark
NPC_LIGHT = 100002000     # 58x116 Veritas of the Light
NPC_SOPHIA = 100004400    # 58x58  Sophia
NPC_CITRA = 100005500     # 58x58  Citra
NPC_MACMEDI = 100015500   # 58x58  Macmedi
NPC_LOTTI = 100015600     # 58x58  Lotti
NPC_VILLAGER = 200101200  # 58x58  Passing Villager
NPC_WOMAN = 200101310     # 58x58  Woman / 602 Rain Apparition
NPC_THIEF = 200102700     # 58x58  Thief
NPC_SHIFTY = 200102710    # 58x58  Shifty Man

ACTOR_SCALE = 1.86
WORLD_W, WORLD_H = 640.0, 1136.0
JP_CROP_X = (870, 1270)
JP_CROP_Y = (8, 718)
JP_SCALE = 0.625

JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")


# ---------------------------------------------------------------------------
# Asset extractors (100% deterministic from JP CPKs + JP video)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _extract_png_from_cpk(cpk_path: Path, filename: str) -> bytes:
    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
    for e in pack.file_infos():
        if e.filename.lower() == filename.lower():
            data = pack.file_bytes(e.toc_index)
            try:
                Image.open(io.BytesIO(data)).verify()
                return data
            except Exception:
                return extract_cpk_files(cpk_path, {e.filename})[e.filename]
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _crop_rect(png_bytes: bytes, x0: int, y0: int, w: int = 58, h: int = 58) -> bytes:
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    buf = io.BytesIO()
    im.crop((x0, y0, x0 + w, y0 + h)).save(buf, format="PNG")
    return buf.getvalue()


def _read_jp1_median(cap: cv2.VideoCapture, fps: float, ts: list[float]) -> np.ndarray:
    frs = []
    for t in ts:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(float(t) * fps)))
        ok, raw = cap.read()
        if ok and raw is not None:
            frs.append(raw[JP_CROP_Y[0] : JP_CROP_Y[1], JP_CROP_X[0] : JP_CROP_X[1]])
    if not frs:
        raise RuntimeError(f"Failed reading JP1 frames at {ts}")
    return np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)


def _extract_sprite_from_jp1(
    fg_bgr: np.ndarray,
    sm_bgr: np.ndarray,
    cam_cx: float,
    cam_cy: float,
    pos_x: float,
    pos_y: float,
    cell_w: int = 58,
    cell_h: int = 58,
    diff_thr: int = 24,
    roi_cell: tuple[int, int, int, int] | None = None,
    min_cc: int = 18,
    clear_boxes: list[tuple[int, int, int, int]] | None = None,
    exclude_warm_ground: bool = False,
    largest_cc_only: bool = False,
) -> bytes:
    lw, tw = cam_cx - WORLD_W / 2.0, cam_cy - WORLD_H / 2.0
    xs_w = pos_x + (np.arange(cell_w, dtype=np.float32) + 0.5) * ACTOR_SCALE
    ys_w = pos_y + (np.arange(cell_h, dtype=np.float32) + 0.5) * ACTOR_SCALE
    vx = (xs_w - lw) * JP_SCALE
    vy = (ys_w - tw) * JP_SCALE
    mx_v, my_v = np.meshgrid(vx, vy)
    mx_w, my_w = np.meshgrid(xs_w, ys_w)
    fc = cv2.remap(fg_bgr, mx_v, my_v, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    bc = cv2.remap(sm_bgr, mx_w, my_w, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
    mask = (diff > diff_thr).astype(np.uint8) * 255
    if exclude_warm_ground:
        b = fc[:, :, 0].astype(np.int16)
        g = fc[:, :, 1].astype(np.int16)
        r = fc[:, :, 2].astype(np.int16)
        warm_ground = (r > b + 18) & (g > 110) & (r > 120)
        mask[warm_ground] = 0
    if roi_cell is not None:
        x0, y0, x1, y1 = roi_cell
        m2 = np.zeros_like(mask)
        m2[y0:y1, x0:x1] = mask[y0:y1, x0:x1]
        mask = m2
    if clear_boxes:
        for bx0, by0, bx1, by1 in clear_boxes:
            mask[by0:by1, bx0:bx1] = 0
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2)))
    n, lbl, st, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8))
    clean = np.zeros_like(mask)
    if largest_cc_only and n > 1:
        best = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        if st[best, cv2.CC_STAT_AREA] >= min_cc:
            clean[lbl == best] = 255
    else:
        for ci in range(1, n):
            if st[ci, cv2.CC_STAT_AREA] >= min_cc:
                clean[lbl == ci] = 255
    contours, _ = cv2.findContours(clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(clean, contours, -1, 255, thickness=cv2.FILLED)
    rgb = cv2.cvtColor(fc, cv2.COLOR_BGR2RGB)
    return _png_bytes(np.dstack([rgb, clean]))


def _extract_flashback_overlay(med_bgr: np.ndarray) -> bytes:
    """Build clean 640x756 white-vignetted flashback RGBA (status bar & bottom border cleanly feathered)."""
    crop = med_bgr[0:472, 0:400].copy()
    # Replace top status bar (y=0..22) with smooth white vignette
    top_row = np.clip(np.median(crop[23:27, :], axis=0, keepdims=True) + 8, 244, 255).astype(np.uint8)
    crop[:22, :] = top_row
    for y in range(18, 26):
        a = (y - 18) / 8.0
        crop[y] = np.clip(crop[17].astype(np.float32) * (1.0 - a) + crop[y].astype(np.float32) * a, 0, 255).astype(np.uint8)
    # Remove any 4px dark-blue dialogue-box lip at bottom edge (y=466..472) -> clean white fade
    bot_white = np.full((1, 400, 3), 248, dtype=np.uint8)
    crop[466:472, :] = bot_white
    for y in range(458, 466):
        a = (y - 458) / 8.0
        crop[y] = np.clip(crop[y].astype(np.float32) * (1.0 - a) + 248.0 * a, 0, 255).astype(np.uint8)
    rs = cv2.resize(crop, (640, 756), interpolation=cv2.INTER_CUBIC)
    rgb = cv2.cvtColor(rs, cv2.COLOR_BGR2RGB)
    alpha = np.full((756, 640), 255, dtype=np.uint8)
    return _png_bytes(np.dstack([rgb, alpha]))


def _effect_cycle(cap: cv2.VideoCapture, start: float, stride: int, height: int) -> np.ndarray:
    """Sample ten phases of a fixed-camera cycle, excluding the panel and phone UI."""
    cap.set(cv2.CAP_PROP_POS_FRAMES, round(start * cap.get(cv2.CAP_PROP_FPS)))
    frames = []
    for i in range(9 * stride + 1):
        if not cap.grab():
            raise RuntimeError(f"Missing effect frame at {start}s + {i}f")
        if i % stride == 0:
            ok, frame = cap.retrieve()
            if not ok:
                raise RuntimeError(f"Cannot decode effect frame at {start}s + {i}f")
            crop = frame[JP_CROP_Y[0]:JP_CROP_Y[0] + height, JP_CROP_X[0]:JP_CROP_X[1]]
            frames.append(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY))
    return np.stack(frames).astype(np.float32)


def _white_strip(alpha: np.ndarray) -> np.ndarray:
    """Pack per-phase opacity into a horizontal EVENT_TYPE_OBJECT animation."""
    strip = np.hstack(np.clip(alpha, 0, 255).astype(np.uint8))
    rgba = np.full((*strip.shape, 4), 255, dtype=np.uint8)
    rgba[:, :, 3] = strip
    return rgba


def _vortex_rays(cap: cv2.VideoCapture) -> bytes:
    # The 30-frame cycle repeats at both ends of the pan, displaced by 109 source pixels.
    # Join equal phases so the rays remain centred on the cloud, even with the panel down.
    low = _effect_cycle(cap, 2934.5, 3, 462)
    high = _effect_cycle(cap, 2940.5, 3, 440)
    frames = np.concatenate((high, low[:, 440 - 109:]), axis=1)
    sky = np.median(frames, axis=0)
    alpha = (frames - sky - 3) * 255 / np.maximum(255 - sky, 1)
    alpha[:, :26] = 0
    alpha[:, :, :6] = 0
    return _png_bytes(_white_strip(alpha))


def _sea_light() -> bytes:
    cap = cv2.VideoCapture(str(JP2_VIDEO))
    try:
        # The moving white crests repeat every 20 source frames. The slower sunlight
        # spans both water and bank. Keep the two cycles independent of actor movement.
        frames = _effect_cycle(cap, 250.2, 2, 320)
        bright = _effect_cycle(cap, 252.6, 1, 320).mean(axis=0)
        dim = _effect_cycle(cap, 257.6, 1, 320).mean(axis=0)
    finally:
        cap.release()
    surface = np.median(frames, axis=0)
    delta = frames - surface
    crest = np.stack([a - cv2.GaussianBlur(a, (0, 0), 5) for a in delta])
    edge = np.minimum(np.arange(320) - 24, 319 - np.arange(320))
    feather = np.clip(edge / 20, 0, 1)[:, None]
    ripples = _white_strip((crest - 3) * 255 / np.maximum(255 - surface, 45) * feather)
    # Smooth the light field before downsampling. No scenery or actor pixels go into the mask.
    light = cv2.GaussianBlur(bright - dim, (0, 0), 22)
    light = cv2.resize(light * feather, (200, 160), interpolation=cv2.INTER_AREA)
    phases = 1 - np.cos(2 * np.pi * np.arange(20) / 20)
    glow = _white_strip(phases[:, None, None] * light)
    return _png_bytes(np.vstack((ripples, glow)))


def build_part2_assets() -> dict[str, bytes]:
    """Load genuine JP special poses and extract deterministic video poses/overlays."""
    b0_raw = _extract_png_from_cpk(JP_PACK / "550512102.cpk", "npc200102701.png")
    b1_raw = _extract_png_from_cpk(JP_PACK / "550512102.cpk", "npc200102711.png")
    sop_raw = _extract_png_from_cpk(JP_PACK / "151020103.cpk", "npc100004401.png")

    sm0, _ = vst.render_submap_reference(MAP_298101_CPK, JP_PACK / "map_common.cpk", target_map_id=0)
    sm2, _ = vst.render_submap_reference(MAP_298101_CPK, JP_PACK / "map_common.cpk", target_map_id=2)

    cap = cv2.VideoCapture(str(JP1_VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(f"JP1 video not found: {JP1_VIDEO}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)

    fg_401 = _read_jp1_median(cap, fps, [282.0, 285.0, 288.0])
    fg_502_st = _read_jp1_median(cap, fps, [1173.5, 1175.0, 1176.5, 1177.5])
    fg_503_b = _read_jp1_median(cap, fps, [1709.0, 1711.0, 1713.0])
    fg_602_fl1 = _read_jp1_median(cap, fps, [2626.0, 2626.5, 2627.0])
    fg_602_fl2 = _read_jp1_median(cap, fps, [2647.5, 2648.0, 2648.5])
    rays_png = _vortex_rays(cap)
    cap.release()

    gun_png = _extract_sprite_from_jp1(
        fg_401, sm0, 552.0, 842.0, 742.0, 578.0, 58, 58,
        diff_thr=26, roi_cell=(10, 14, 48, 44), min_cc=16,
    )
    # Citra holding summoner staff facing UP in 502 (below Shifty at (494, 912); Citra cell at (494, 984))
    # Clear Shifty's overlapping red shirt/boots in top-left corner and keep Citra's single largest CC.
    ctst_png = _extract_sprite_from_jp1(
        fg_502_st, sm0, 552.0, 1010.0, 494.0, 984.0, 58, 58,
        diff_thr=24, roi_cell=(14, 4, 56, 57), min_cc=40,
        clear_boxes=[(0, 0, 32, 12)],
        largest_cc_only=True,
    )
    macdn_png = _extract_sprite_from_jp1(
        fg_503_b, sm2, 730.0, 800.0, 500.0, 668.0, 58, 58,
        diff_thr=32, roi_cell=(6, 26, 52, 50), min_cc=25,
        exclude_warm_ground=True, largest_cc_only=True,
    )
    lotdn_png = _extract_sprite_from_jp1(
        fg_503_b, sm2, 730.0, 800.0, 878.0, 592.0, 58, 58,
        diff_thr=26, roi_cell=(4, 18, 54, 52), min_cc=25,
        exclude_warm_ground=True, largest_cc_only=True,
    )
    fl1_png = _extract_flashback_overlay(fg_602_fl1)
    fl2_png = _extract_flashback_overlay(fg_602_fl2)

    return {
        FN_GUN: gun_png,
        FN_B0DN: b0_raw,
        FN_B1DN: _crop_rect(b1_raw, 0, 0, 58, 58),
        FN_SHGN: _crop_rect(b1_raw, 58, 0, 58, 116),
        FN_CTST: ctst_png,
        FN_MACDN: macdn_png,
        FN_LOTDN: lotdn_png,
        FN_SOPDN: _crop_rect(sop_raw, 85, 8, 58, 58),
        FN_FL1: fl1_png,
        FN_FL2: fl2_png,
        FN_BLACK: _png_bytes(np.full((700, 400, 4), (0, 0, 0, 255), dtype=np.uint8)),
        FN_RAYS: rays_png,
        FN_SEA: _sea_light(),
    }


# ---------------------------------------------------------------------------
# Dialogue & Actor Spec Helpers
# ---------------------------------------------------------------------------

def load_all_801_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in (
        "801_s1_s2_dialogues.json",
        "801_s3_s4_dialogues.json",
        "801_s5_s6_dialogues.json",
        "801_s7_s8_dialogues.json",
    ):
        d = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in d["scenes"]:
            out[str(s["scene_id"])] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    raw = scene_json.get("event_teller") or {}
    out: dict[int, str] = {}
    for k, v in raw.items():
        ko = str(v["ko"]) if isinstance(v, dict) else str(v)
        if JP_CHAR_RE.search(ko):
            raise ValueError(f"Japanese char detected in event_teller {k}: {ko!r}")
        out[int(k)] = ko
    return out


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    """Use verified ko_event_text verbatim 1:1 (zero modification)."""
    row = dmap[row_id]
    ko_ev = str(row["ko_event_text"])
    if JP_CHAR_RE.search(ko_ev):
        raise ValueError(f"Japanese char detected in ko_event_text {row_id}: {ko_ev!r}")
    if "," in ko_ev:
        raise ValueError(f"Unsafe ASCII comma in ko_event_text {row_id}: {ko_ev!r}")
    return {"say": ko_ev, "text_id": int(row_id)}


def _npc(
    name: str,
    eid: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str,
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": eid,
        "npc_id": npc_id,
        "pos": pos,
        "size": size,
        "dir": facing,
        "visible": visible,
        "scale": 186,
        "layer": layer,
    }


def _pose(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
    revers: int = 0,
    scale: int = 186,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": 0,
        "image_y": 0,
        "size": size,
        "pos": pos,
        "dir": "down",  # Gate 1 invariant: EVENT_TYPE_OBJECT pg.dir MUST be 0
        "visible": visible,
        "scale": scale,
        "layer": layer,
    }
    if revers:
        d["revers"] = revers
    return d


def _bmb(group: str, effect_id: int, name: str, x: int, y: int, scale: int = 100, layer: int = 7, loop: int = 0) -> dict[str, Any]:
    return {
        "raw_cmd": {
            "op": "play_bishamon",
            "group": group,
            "effect_id": effect_id,
            "name": name,
            "x": x,
            "y": y,
            "layer": layer,
            "loop": loop,
            "scale": scale,
            "flag": 0,
        }
    }


def _rain_on(effect_id: int = 1301) -> dict[str, Any]:
    """Native FFBE rain storm SSBP pinned to screen coordinates (verified in mapEffect3.cpk)."""
    return {
        "raw_cmd": {
            "op": "play_ssbp",
            "effect_id": effect_id,
            "ssbp_file": "ev_map_rain_storm.ssbp",
            "project": "ev_map_rain_storm",
            "anim": "ins_rain/anime",
            "x": 320,
            "y": 568,
            "layer": 7,
            "loop": 1,
            "flag": 2,
        }
    }


def _rain_off(effect_id: int = 1301) -> dict[str, Any]:
    return {"raw_cmd": {"op": "stop_ssbp", "effect_id": effect_id}}


# ---------------------------------------------------------------------------
# 1. Scene 398100201 — 뛰어난 수리공 [sm00 macmedi_workshop, BGM 400318 -> 400312 -> 400318]
# ---------------------------------------------------------------------------

def build_398100201(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (10, 14),
        "start_dir": "up",
        "camera": {"pos": (552, 876)},
        "bgm": "la318_dungeon_barren1.acb",  # 400318
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_GUN}],
        "extra_files": {FN_GUN: assets[FN_GUN]},
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (584, 759), "up"),
            _npc("macmedi", 200002, NPC_MACMEDI, (682, 581), "right"),
            _npc("lotti", 200003, NPC_LOTTI, (266, 260), "down", visible=False),
            _npc("shifty", 200004, NPC_SHIFTY, (498, 1720), "up", visible=False),
            _pose("gun", 200005, 30001, (742, 578), visible=True, layer=3),
        ],
        "steps": [
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            # Gap d09->d10 (289.37..293.10s, 3.73s): BGM fades out -> Lotti bursts into doorway (266, 464) -> BGM 400312!
            {"bgm_fadeout": 60},
            {"wait": 40},
            {"show": "lotti", "sync": True},
            {"move": "lotti", "to_pos": (266, 464), "speed": 24},
            {"bgm": "la312_dungeon_beach1.acb", "fade": 0},
            {"wait": 30},
            _say(dmap, "210010"),
            # Gap d10->d11 (296.43..304.57s, 8.14s): Lotti runs across workshop to Citra (678, 759, left); Citra turns right at end!
            {"wait": 30},
            {"move": "lotti", "to_pos": (266, 550), "speed": 22},
            {"move": "lotti", "to_pos": (678, 550), "speed": 22},
            {"move": "lotti", "to_pos": (678, 759), "speed": 22},
            {"dir": "lotti", "facing": "left", "sync": True},
            {"wait": 40},
            {"dir": "citra", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            # Gap d12->d13 (315.50..315.90s): Lotti steps closer to (649, 759)
            {"move": "lotti", "to_pos": (649, 759), "speed": 24},
            {"dir": "lotti", "facing": "left", "sync": True},
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 16},
            # d15 (325.23..327.23s): Lotti stays facing left!
            _say(dmap, "210015"),
            # Gap d15->d16 (327.23..329.50s): Lotti turns down immediately; stays down through d16!
            {"dir": "lotti", "facing": "down", "sync": True},
            {"wait": 50},
            _say(dmap, "210016"),
            # Gap d16->d17 (332.83..336.57s, 3.74s): Lotti hops down to (649, 848, down) & Citra turns down; Lotti turns up right at d17!
            {"wait": 65},
            {"move": "lotti", "to_pos": (649, 848), "speed": 26},
            {"dir": "citra", "facing": "down", "sync": True},
            {"wait": 45},
            {"dir": "lotti", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210017"),
            # Gap d17->d18 (339.37..340.43s): Lotti stays up briefly then turns left
            {"wait": 28},
            {"dir": "lotti", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dmap, "210018"),
            {"wait": 16},
            _say(dmap, "210019"),
            {"wait": 16},
            _say(dmap, "210020"),
            {"wait": 12},
            {"dir": "lotti", "facing": "up", "sync": True},
            _say(dmap, "210021"),
            # Gap d21->d22 (358.57..369.10s, 10.53s): Lotti dashes back up into back room & hides; Citra watches right -> up; (...) silence at 366.6s!
            {"bgm_fadeout": 60},
            {
                "parallel": [
                    {"move": "lotti", "to_pos": (679, 522), "speed": 32},
                    {"wait": 25},
                    {"dir": "citra", "facing": "right"},
                    {"wait": 55},
                    {"dir": "citra", "facing": "up"},
                ]
            },
            {"move": "lotti", "to_pos": (266, 522), "speed": 36},
            {"move": "lotti", "to_pos": (266, 260), "speed": 42},
            {"hide": "lotti", "sync": True},
            {"wait": 120},
            {
                "parallel": [
                    {"emote": "macmedi", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
                    {"emote": "citra", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 90},
            _say(dmap, "210022"),
            {"wait": 16},
            _say(dmap, "210023"),
            # Gap d23->d24 (376.30..380.70s): BGM 400318 resumes; Citra walks west to (406, 759) thinking of Sakura
            {"bgm": "la318_dungeon_barren1.acb", "fade": 60},
            {"move": "citra", "to_pos": (406, 759), "speed": 22},
            {"dir": "citra", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dmap, "210024"),
            {"wait": 16},
            _say(dmap, "210025"),
            # Gap d25->d26 (390.70..392.03s): Citra stays up briefly then turns right
            {"wait": 24},
            {"dir": "citra", "facing": "right", "sync": True},
            {"wait": 16},
            _say(dmap, "210026"),
            # Gap d26->d27 (393.63..401.10s, 7.47s): Hold 0.6s -> pan down (552,1164) -> Shifty enters -> pan up (552,964) -> wait
            {"letterbox": False},
            {"wait": 36},
            {"camera": {"to_pos": (552, 1164), "speed": 26}},
            {"show": "shifty", "sync": True},
            {"move": "shifty", "to_pos": (498, 1080), "speed": 50},
            {"wait": 50},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 964), "speed": 20}},
                    {"move": "shifty", "to_pos": (613, 845), "speed": 26},
                ]
            },
            {"dir": "shifty", "facing": "up", "sync": True},
            {"letterbox": True},
            {"wait": 30},
            _say(dmap, "210027"),
            {"wait": 12},
            {"dir": "macmedi", "facing": "down", "sync": True},
            _say(dmap, "210028"),
            # Gap d28->d29 (410.70..412.30s): Macmedi pauses briefly facing down then turns right
            {"wait": 24},
            {"dir": "macmedi", "facing": "right", "sync": True},
            {"wait": 16},
            _say(dmap, "210029"),
            # Gap d29->d30 (417.10..420.43s, 3.33s): Shifty looks right -> down -> left noticing Citra
            {"wait": 18},
            {"dir": "shifty", "facing": "right", "sync": True},
            {"wait": 42},
            {"dir": "shifty", "facing": "down", "sync": True},
            {"wait": 42},
            {"dir": "shifty", "facing": "left", "sync": True},
            {"wait": 24},
            _say(dmap, "210030"),
            # Gap d30->d31 (425.23..427.77s): Citra walks back to counter (584, 759, up) while Shifty watches left; Shifty turns up at end!
            {"move": "citra", "to_pos": (584, 759), "speed": 24},
            {"dir": "citra", "facing": "up", "sync": True},
            {"wait": 16},
            {"dir": "shifty", "facing": "up", "sync": True},
            {"wait": 10},
            # d31 (427.77..433.10s): Macmedi turns DOWN ~0.9s into d31!
            {
                "parallel": [
                    _say(dmap, "210031"),
                    {"wait": 50},
                    {"dir": "macmedi", "facing": "down"},
                ]
            },
            # Gap d31->d32 (433.10..438.57s, 5.47s): Macmedi turns right to pick gun from bench -> walks to counter (584, 639, down) and STAYS there!
            {"dir": "macmedi", "facing": "right", "sync": True},
            {"wait": 48},
            {"move": "macmedi", "to_pos": (584, 581), "speed": 22},
            {"move": "macmedi", "to_pos": (584, 639), "speed": 22},
            {"dir": "macmedi", "facing": "down", "sync": True},
            {"wait": 24},
            {
                "parallel": [
                    _say(dmap, "210032"),
                    {"hide": "gun"},
                ]
            },
            {"wait": 14},
            # d33 (442.03..446.57s): Citra leaves south & cam pans down to (552, 1167) DURING d33! Macmedi stays at (584, 639, down)!
            {
                "parallel": [
                    _say(dmap, "210033"),
                    {"wait": 55},
                    {"dir": "shifty", "facing": "down"},
                    {"camera": {"to_pos": (552, 1167), "speed": 26}},
                    {"move": "citra", "to_pos": (528, 1720), "speed": 42},
                ]
            },
            # Gap d33->d34 (446.57..447.90s): Citra hides offscreen -> cam returns to (552, 1021); Shifty STAYS facing down during d34!
            {"hide": "citra", "sync": True},
            {"wait": 16},
            {"camera": {"to_pos": (552, 1021), "speed": 28}},
            {"wait": 12},
            _say(dmap, "210034"),
            # d35 (453.77s): Shifty turns UP to talk to Macmedi!
            {"dir": "shifty", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210035"),
            {"wait": 16},
            _say(dmap, "210036"),
            # Gap d36->d37 (462.70..463.90s): Shifty turns LEFT and stays LEFT through d37, (...) emote, and d38!
            {"wait": 24},
            {"dir": "shifty", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dmap, "210037"),
            # Gap d37->d38 (466.17..469.23s, 3.06s): Shifty gets (...) silence emote at 468.6s!
            {"wait": 60},
            {"emote": "shifty", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210038"),
            # Gap d38->d39 (473.10..474.30s): Shifty turns back up immediately
            {"dir": "shifty", "facing": "up", "sync": True},
            {"wait": 24},
            _say(dmap, "210039"),
            {"wait": 16},
            _say(dmap, "210040"),
            # Gap d40->d41 (482.43..491.37s, 8.94s): Hold 0.8s -> pan down (552,1167) + Shifty exits -> hold -> pan up (552,964) -> wait
            {"letterbox": False},
            {"wait": 48},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 1167), "speed": 18}},
                    {"move": "shifty", "to_pos": (528, 1720), "speed": 34},
                ]
            },
            {"hide": "shifty", "sync": True},
            {"wait": 120},
            {"camera": {"to_pos": (552, 964), "speed": 18}},
            {"letterbox": True},
            {"wait": 50},
            _say(dmap, "210041"),
            {"wait": 16},
            {"letterbox": False},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 398100202 — 매복하는 악당 [sm01 wasteland_dead_tree_east, BGM 400206 -> 400320]
# ---------------------------------------------------------------------------

def build_398100202(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (9, 14),
        "start_dir": "left",
        "camera": {"pos": (551, 918)},
        "bgm": "la206_town_bord1.acb",  # 400206 -> 400320 at climax
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (1010, 690), "left"),
            _npc("thief1", 200002, NPC_THIEF, (80, 631), "right"),
            _npc("thief2", 200003, NPC_THIEF, (80, 748), "right"),
            _npc("thief3", 200004, NPC_THIEF, (1010, 690), "left"),
            _npc("shifty", 200005, NPC_SHIFTY, (1010, 778), "left"),
        ],
        "steps": [
            # Pre-dialogue (498.00..509.60s, 11.60s): Citra enters from east (499.5..504.0s); 2 thieves ambush from west -> (!) emote at 505.5s; thief3 + Shifty from east!
            {"wait": 75},
            {"move": "citra", "to_pos": (497, 690), "speed": 22},
            {
                "parallel": [
                    {"move": "thief1", "to_pos": (377, 631), "speed": 28},
                    {"move": "thief2", "to_pos": (319, 748), "speed": 28},
                ]
            },
            {"se": 300001},
            {"emote": "citra", "kind": "exclamation", "frames": 80, "offset_x": 0, "offset_y": -10},
            {
                "parallel": [
                    {"move": "thief3", "to_pos": (730, 690), "speed": 28},
                    {"move": "shifty", "to_pos": (655, 778), "speed": 28},
                ]
            },
            {"dir": "citra", "facing": "right", "sync": True},
            {"wait": 45},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            # d03 (517.87..524.40s): At ~520.0s Shifty steps left to center (497, 778) directly below Citra facing UP!
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 110},
                    {"move": "shifty", "to_pos": (497, 778), "speed": 18},
                    {"dir": "shifty", "facing": "up"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            _say(dmap, "210011"),
            # Gap d11->d12 (567.87..570.13s): BGM fades out; Citra stays at (497, 690) until d12 starts!
            {"bgm_fadeout": 60},
            {"wait": 40},
            # d12 (570.13..577.33s): At ~571.5s Citra walks north (497, 572, up) as cam pans north (551, 800) & all 4 turn UP!
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 80},
                    {"camera": {"to_pos": (551, 800), "speed": 14}},
                    {"move": "citra", "to_pos": (497, 572), "speed": 16},
                    {"wait": 30},
                    {"dir": "thief1", "facing": "up"},
                    {"dir": "thief2", "facing": "up"},
                    {"dir": "thief3", "facing": "up"},
                    {"dir": "shifty", "facing": "up"},
                ]
            },
            {"dir": "citra", "facing": "up", "sync": True},
            # Layer-7 loops use viewport coordinates. Anchor the sustained white aura
            # at Citra's feet (551, 672) after the camera settles at (551, 800).
            {"wait": 16},
            {"se": 101},
            _bmb("2800", 2800, "map_aldore_aura_in_loop_white.bmb", 320, 440, loop=1),
            {"bgm": "la320_dungeon_fortress1.acb", "fade": 0},
            {"wait": 24},
            _say(dmap, "210013"),
            {"wait": 24},
            {"letterbox": False},
            {"wait": 16},
            {"raw_cmd": {"op": "stop_bishamon", "effect_id": 2800}},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 398100203 — 구제할 수 없는 라피스인 [sm01 wasteland_dead_tree_east, BGM 400317]
# ---------------------------------------------------------------------------

def build_398100203(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (9, 11),
        "start_dir": "down",
        "camera": {"pos": (551, 800)},
        "bgm": "la317_dungeon_ruins1.acb",  # 400317
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_B0DN},
            {"id": 30002, "name": FN_B1DN},
        ],
        "extra_files": {
            FN_B0DN: assets[FN_B0DN],
            FN_B1DN: assets[FN_B1DN],
        },
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (497, 571), "down"),
            _pose("t1_dn", 200002, 30001, (377, 631), visible=True),
            _pose("t2_dn", 200003, 30001, (319, 748), visible=True),
            _pose("t3_dn", 200004, 30001, (703, 690), visible=True, revers=1),
            _pose("sh_dn", 200005, 30002, (497, 778), visible=True),
            _npc("shifty", 200006, NPC_SHIFTY, (497, 778), "down", visible=False),
        ],
        "steps": [
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            # Gap d02->d03 (605..607s): Citra steps south toward Shifty Man (497, 571 -> 497, 690)
            {"move": "citra", "to_pos": (497, 690), "speed": 18},
            {"dir": "citra", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            # Gap d04->d05 (614.90..618.37s, 3.47s): Shifty stands up -> flees south as cam pans south (551, 918) at 616.0..617.5s!
            {"wait": 24},
            {"swap_pose": ("sh_dn", "shifty")},
            {"wait": 10},
            {
                "parallel": [
                    {"camera": {"to_pos": (551, 918), "speed": 15}},
                    {"move": "shifty", "to_pos": (497, 1520), "speed": 42},
                ]
            },
            {"hide": "shifty", "sync": True},
            {"wait": 30},
            _say(dmap, "210005"),
            {"wait": 30},
            # d06 (623.83..628.23s): Citra turns UP and stays UP through all of d06!
            {"dir": "citra", "facing": "up", "sync": True},
            {"wait": 30},
            _say(dmap, "210006"),
            {"wait": 60},
            {"letterbox": False},
            # Post d06 (628.23..632.93s, 4.70s): Citra turns left at ~629.3s and walks offscreen west!
            {"move": "citra", "to_pos": (80, 690), "speed": 26},
            {"hide": "citra", "sync": True},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 398100401 — 막 할아범의 미소 [sm00 macmedi_workshop, BGM 400318 -> 400312]
# ---------------------------------------------------------------------------

def build_398100401(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (10, 14),
        "start_dir": "up",
        "camera": {"pos": (552, 842)},
        "bgm": "la318_dungeon_barren1.acb",  # 400318 -> 400312
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_GUN}],
        "extra_files": {FN_GUN: assets[FN_GUN]},
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (582, 758), "up"),
            _npc("macmedi", 200002, NPC_MACMEDI, (582, 611), "down"),
            _npc("lotti", 200003, NPC_LOTTI, (640, 642), "down"),
            _pose("gun", 200004, 30001, (742, 578), visible=False, layer=3),
        ],
        "steps": [
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            # Gap d04->d05 (249.13..256.20s, 7.07s): Macmedi walks east then up to workbench (678, 582, right) & sets gun down; Citra stays UP!
            {"wait": 45},
            {"move": "macmedi", "to_pos": (678, 611), "speed": 20},
            {"move": "macmedi", "to_pos": (678, 582), "speed": 20},
            {"dir": "macmedi", "facing": "right", "sync": True},
            {"bgm_fadeout": 60},
            {"wait": 45},
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"show": "gun"},
                ]
            },
            {"wait": 14},
            # d06: Lotti stays behind counter at (640, 642); Citra stays facing up!
            _say(dmap, "210006"),
            # Gap d06->d07 (261.40..262.60s): Citra turns DOWN and stays DOWN through d07, d08, and start of gap#8->9!
            {"wait": 24},
            {"dir": "citra", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210007"),
            # Gap d07->d08 (265.13..266.47s): Lotti walks down to (669, 758, left) beside Citra; BGM 400312 starts!
            {"move": "lotti", "to_pos": (669, 642), "speed": 26},
            {"move": "lotti", "to_pos": (669, 758), "speed": 28},
            {"dir": "lotti", "facing": "left", "sync": True},
            {"bgm": "la312_dungeon_beach1.acb", "fade": 60},
            _say(dmap, "210008"),
            # Gap d08->d09 (269.93..272.20s): Citra stays down ~1.0s then turns right to face Lotti!
            {"wait": 60},
            {"dir": "citra", "facing": "right", "sync": True},
            {"wait": 24},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            _say(dmap, "210011"),
            {"wait": 12},
            {"dir": "citra", "facing": "down", "sync": True},
            _say(dmap, "210012"),
            {"wait": 12},
            # d13 (285.80..289.53s): Citra starts d13 facing down, then turns right!
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 60},
                    {"dir": "citra", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 16},
            _say(dmap, "210015"),
            # d16..d18 (296.47..306.73s): Lotti turns down & walks to (669, 816, down); Citra turns down
            {"dir": "lotti", "facing": "down", "sync": True},
            _say(dmap, "210016"),
            {"dir": "citra", "facing": "down", "sync": False},
            {"move": "lotti", "to_pos": (669, 816), "speed": 18},
            {"dir": "lotti", "facing": "down", "sync": True},
            _say(dmap, "210017"),
            {"wait": 16},
            _say(dmap, "210018"),
            # Gap d18->d19 (306.73..307.80s): Lotti stays down until right before d19, then turns up cheerfully!
            {"wait": 48},
            {"dir": "lotti", "facing": "up", "sync": True},
            _say(dmap, "210019"),
            {"wait": 16},
            _say(dmap, "210020"),
            {"wait": 14},
            _say(dmap, "210021"),
            # Gap d21->d22 (317.40..318.47s): Citra turns up & Lotti steps back to (669, 758, up) looking at Macmedi
            {
                "parallel": [
                    {"dir": "citra", "facing": "up"},
                    {"move": "lotti", "to_pos": (669, 758), "speed": 20},
                ]
            },
            {"dir": "lotti", "facing": "up", "sync": True},
            _say(dmap, "210022"),
            # Gap d22->d23 (321.13..322.73s): Macmedi pauses facing right then turns down right before d23
            {"wait": 50},
            {"dir": "macmedi", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210023"),
            # Gap d23->d24 (325.80..327.27s): Lotti delighted (note emote!)
            {"emote": "lotti", "kind": "note", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            _say(dmap, "210024"),
            # Gap d24->d25 (329.80..331.93s): Macmedi turns right early -> Lotti turns left -> Citra turns right shortly into d25!
            {"wait": 28},
            {"dir": "macmedi", "facing": "right", "sync": True},
            {"wait": 70},
            {"dir": "lotti", "facing": "left", "sync": True},
            {"wait": 10},
            {
                "parallel": [
                    _say(dmap, "210025"),
                    {"wait": 40},
                    {"dir": "citra", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210026"),
            {"wait": 16},
            _say(dmap, "210027"),
            {"wait": 16},
            _say(dmap, "210028"),
            # Gap d28->d29 (344.87..346.07s): Citra flustered (sweat emote!)
            {"emote": "citra", "kind": "sweat", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            _say(dmap, "210029"),
            {"wait": 12},
            # d30 (350.07..352.73s): Lotti stays facing LEFT!
            _say(dmap, "210030"),
            # Gap d30->d31 (352.73..353.93s): Lotti turns DOWN and stays down through d31, d32, post-dlg!
            {"wait": 24},
            {"dir": "lotti", "facing": "down", "sync": True},
            {"wait": 12},
            # d31 (353.93..356.20s): Citra stays facing RIGHT!
            _say(dmap, "210031"),
            {"wait": 10},
            # d32 (356.87..359.13s): Citra starts d32 facing RIGHT, turns UP mid-d32 at Macmedi's quip, then turns RIGHT again in post-dlg!
            {
                "parallel": [
                    _say(dmap, "210032"),
                    {"wait": 36},
                    {"dir": "citra", "facing": "up"},
                    {"wait": 30},
                    {"emote": "citra", "kind": "sweat", "frames": 80, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 18},
            {"dir": "citra", "facing": "right", "sync": True},
            {"wait": 18},
            {"letterbox": False},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 5. Scene 398100502 — 납치된 두 사람 [sm00 macmedi_workshop, BGM 400304]
# ---------------------------------------------------------------------------

def build_398100502(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (9, 16),
        "start_dir": "up",
        "camera": {"pos": (552, 952)},
        "bgm": None,  # Silent opening while workshop is empty -> BGM 400304 starts when Shifty confronts!
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_SHGN},
            {"id": 30002, "name": FN_CTST},
            {"id": 30003, "name": FN_BLACK},
        ],
        "extra_files": {
            FN_SHGN: assets[FN_SHGN],
            FN_CTST: assets[FN_CTST],
            FN_BLACK: assets[FN_BLACK],
        },
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (494, 1260), "up"),
            _npc("shifty", 200002, NPC_SHIFTY, (494, 1460), "up", visible=False),
            _pose("shifty_gun", 200003, 30001, (494, 804), size=(58, 116), visible=False, layer=2),
            _pose("citra_staff", 200004, 30002, (494, 984), size=(58, 58), visible=False, layer=3),
            # The stairs end at y=1252. Both arrivals walk out from behind the dark foreground.
            _pose("stair_edge", 200005, 30003, (460, 1252), size=(176, 240), layer=3, scale=100),
        ],
        "steps": [
            # Pre-dialogue (1118.97..1128.70s, 9.73s): Empty stairs 1.5s -> Citra walks up (494,874) -> (?) emote at 1126.0s -> turns LEFT before d01!
            {"wait": 90},
            {"move": "citra", "to_pos": (494, 874), "speed": 22},
            {"wait": 30},
            {"emote": "citra", "kind": "question", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            {"dir": "citra", "facing": "left", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            # d01 (1128.70..1131.77s): Citra looks left -> right -> up searching
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 45},
                    {"dir": "citra", "facing": "right"},
                    {"wait": 45},
                    {"dir": "citra", "facing": "up"},
                ]
            },
            # Gap d01->d02 (1131.77..1136.17s, 4.40s): Hold 0.8s -> pan north (552, 749) 2.3s -> hold 1.1s
            {"wait": 48},
            {"camera": {"to_pos": (552, 749), "speed": 15}},
            {"wait": 66},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            # Gap d03->d04 (1144.17..1148.83s, 4.66s): Hold 1.4s -> BGM 400304 + Shifty walks up as cam pans south (552, 1010) 2.4s -> hold 0.8s
            {"wait": 84},
            {"teleport": "shifty", "to_pos": (494, 1260)},
            {"show": "shifty", "sync": False},
            {"dir": "citra", "facing": "down", "sync": True},
            {"bgm": "la304_dungeon_tower1.acb", "fade": 0},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 1010), "speed": 18}},
                    {"move": "shifty", "to_pos": (494, 955), "speed": 22},
                ]
            },
            {"wait": 48},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            # Gap d05->d06 (1156.83..1158.43s): Shifty steps up to (494, 912) and draws gun aiming UP!
            {"move": "shifty", "to_pos": (494, 912), "speed": 26},
            {"swap_pose": ("shifty", "shifty_gun")},
            {"se": 300002},
            {"wait": 12},
            # d06 (1158.43..1162.70s): At ~1160.8s (near end of d06) Citra dashes behind Shifty to (494, 984, up)!
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 145},
                    {"move": "citra", "to_pos": (494, 984), "speed": 60},
                    {"dir": "citra", "facing": "up"},
                ]
            },
            {"wait": 12},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            # Gap d08->d09 (1169.37..1170.57s): Citra raises summoner staff facing UP behind Shifty!
            {"swap_pose": ("citra", "citra_staff")},
            {"se": 101},
            {"wait": 12},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            {"letterbox": False},
            {"wait": 14},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 398100503 — 다시 타오르는 증오 [sm02 wasteland_sunlit_ridge, BGM 400311]
# ---------------------------------------------------------------------------

def build_398100503(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (9, 23),
        "start_dir": "up",
        "camera": {"pos": (552, 1357)},
        "bgm": "la311_dungeon_ashes1.acb",  # 400311
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_MACDN},
            {"id": 30002, "name": FN_LOTDN},
        ],
        "extra_files": {
            FN_MACDN: assets[FN_MACDN],
            FN_LOTDN: assets[FN_LOTDN],
        },
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (494, 1460), "up"),
            _npc("light", 200002, NPC_LIGHT, (672, 531), "up", size=(58, 116), visible=False),
            _pose("mac_dn", 200003, 30001, (500, 709), visible=True, layer=1),
            _pose("lot_dn", 200004, 30002, (878, 633), visible=True, layer=1),
        ],
        "steps": [
            # Pre-dialogue (1684..1687s): Citra walks north onto ridge to (494, 1278, up)
            {"move": "citra", "to_pos": (494, 1278), "speed": 20},
            {"wait": 12},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            # Gap d01->d02 (1689.53..1696.73s, 7.20s): Citra walks north (494, 1278 -> 496, 722) as cam pans north (552, 1357 -> 554, 800)!
            {"letterbox": False},
            {"wait": 12},
            {
                "parallel": [
                    {"camera": {"to_pos": (554, 841), "speed": 15}},
                    {"move": "citra", "to_pos": (496, 763), "speed": 15},
                ]
            },
            {"dir": "citra", "facing": "up", "sync": True},
            {"wait": 36},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210002"),
            # Gap d02->d03 (1699.67..1706.60s, 6.93s): Citra stays UP/walks NE before turning right & cam panning east (730,800) at 1703.8..1706.1s!
            {"letterbox": False},
            {"wait": 45},
            {"move": "citra", "to_pos": (496, 692), "speed": 12},
            {"wait": 95},
            {"dir": "citra", "facing": "right", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (730, 841), "speed": 15}},
                    {"move": "citra", "to_pos": (672, 617), "speed": 14},
                ]
            },
            {"dir": "citra", "facing": "right", "sync": True},
            {"wait": 24},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            # Gap d05->d06 (1720.07..1736.20s, 16.13s): Holy pillar (1721.4s) -> White flash 1 (1723.4s) -> swap Lightlord -> cam pan (730,656 @ 1725.0s) -> armor/shockwave (1727..1729s) -> white fade (1731.4s) -> hold!
            {"letterbox": False},
            {"wait": 75},
            {"se": 101},
            _bmb("2800", 2800, "map_mysidia_holypillar.bmb", 726, 667, scale=140),
            {"wait": 80},
            {"flash": (255, 255, 255), "speed": 8, "count": 1},
            {"swap_pose": ("citra", "light")},
            {"dir": "light", "facing": "up", "sync": True},
            {"wait": 15},
            {"camera": {"to_pos": (730, 697), "speed": 22}},
            {"wait": 55},
            {"se": 3},
            {"flash": (255, 255, 255), "speed": 12, "count": 1},
            # JP 1727.6: the second impact is on the ridge above the armoured caster.
            # The one-shots use map coordinates, at about (198, 172) in the 400px crop.
            _bmb("2801", 2801, "map_veritas_armor.bmb", 726, 404, scale=130),
            _bmb("2802", 2802, "eff_shockwave1_green_L_aldore_aura_color.bmb", 726, 404, scale=140),
            {"wait": 150},
            {"flash": (255, 255, 255), "speed": 10, "count": 1},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 60},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 30},
            {"wait": 140},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210006"),
            # Gap d06->d07 (1740.87..1741.67s): Lightlord turns right IMMEDIATELY gazing at Lotti!
            {"dir": "light", "facing": "right", "sync": True},
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            # Gap d09->d10 (1757.67..1758.47s): Lightlord turns DOWN immediately -> marches south (672, 664) as cam pans south (730, 829) at start of d10!
            {"dir": "light", "facing": "down", "sync": True},
            {"wait": 12},
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"camera": {"to_pos": (730, 870), "speed": 22}},
                    {"move": "light", "to_pos": (672, 705), "speed": 22},
                ]
            },
            {"wait": 16},
            _say(dmap, "210011"),
            {"wait": 16},
            _say(dmap, "210012"),
            {"wait": 16},
            _say(dmap, "210013"),
            {"wait": 16},
            {"letterbox": False},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 7. Scene 398100601 — 레겐을 찾아서 [sm03 town_statue_plaza, BGM 400307 -> rain]
# ---------------------------------------------------------------------------

def build_398100601(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (14, 12),
        "start_dir": "left",
        "camera": {"pos": (842, 800)},
        "bgm": "la307_dungeon_castle1.acb",  # 400307 -> fades out as rain starts at d12!
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("light", 200001, NPC_LIGHT, (818, 340), "down", size=(58, 116)),
            _npc("passer", 200002, NPC_WOMAN, (810, 714), "up"),
            _npc("villager", 200003, NPC_VILLAGER, (437, 1380), "up", visible=False),
            _npc("sophia", 200004, NPC_SOPHIA, (1180, 666), "left", visible=False),
        ],
        "steps": [
            # Pre-dialogue (1935.27..1942.07s, 6.80s): Passerby walks up & east; Lightlord walks down to (818,693) -> pan west (552,800) at 1939.8..1942.0s!
            {
                "parallel": [
                    {"move": "passer", "to_pos": (832, 605), "speed": 18},
                    {"wait": 16},
                    {"move": "light", "to_pos": (818, 693), "speed": 26},
                ]
            },
            {"wait": 24},
            {
                "parallel": [
                    {"move": "passer", "to_pos": (1220, 605), "speed": 30},
                    {"camera": {"to_pos": (552, 800), "speed": 26}},
                    {"move": "light", "to_pos": (525, 693), "speed": 26},
                ]
            },
            {"hide": "passer", "sync": False},
            {"dir": "light", "facing": "left", "sync": True},
            {"wait": 10},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            # Gap d01->d02 (1945.80..1949.40s, 3.60s): Hold 1.7s -> pan south (552, 917) at 1947.5..1949.3s as Villager enters up to (437, 781, up); Lightlord stays LEFT!
            {"wait": 95},
            {"show": "villager", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 917), "speed": 11}},
                    {"move": "villager", "to_pos": (437, 781), "speed": 55},
                ]
            },
            {"dir": "villager", "facing": "up", "sync": True},
            {"wait": 8},
            # d02 (1949.40..1953.40s): Villager turns right shortly into d02!
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 24},
                    {"dir": "villager", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            # Gap d04->d05 (1964.87..1967.00s): Villager puzzled (?) emote at 1965.6s; Lightlord stays LEFT until 1966.8s then turns DOWN!
            {"emote": "villager", "kind": "question", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 28},
            {"dir": "light", "facing": "down", "sync": True},
            {"wait": 8},
            # d05 (1967.00..1970.07s): Lightlord dashes SOUTH offscreen DURING d05; Villager turns down watching!
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 25},
                    {"move": "light", "to_pos": (525, 1520), "speed": 48},
                    {"wait": 20},
                    {"dir": "villager", "facing": "down"},
                ]
            },
            {"hide": "light", "sync": True},
            {"wait": 10},
            _say(dmap, "210006"),
            # Gap d06->d07 (1976.33..1979.80s, 3.47s): Sophia enters from east -> (784, 666) -> (784, 781) -> (525, 781, left); Villager stays DOWN until just into d07!
            {"show": "sophia", "sync": True},
            {"move": "sophia", "to_pos": (784, 666), "speed": 46},
            {"move": "sophia", "to_pos": (784, 781), "speed": 46},
            {"move": "sophia", "to_pos": (525, 781), "speed": 46},
            {"dir": "sophia", "facing": "left", "sync": True},
            {"wait": 10},
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 45},
                    {"dir": "villager", "facing": "right"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 14},
            # d09 (1989.13..1993.93s): Villager turns DOWN ~0.9s into d09 and stays DOWN through d10 and d11!
            {
                "parallel": [
                    _say(dmap, "210009"),
                    {"wait": 50},
                    {"dir": "villager", "facing": "down"},
                ]
            },
            {"wait": 12},
            _say(dmap, "210010"),
            # Gap d10->d11 (1997.93..1998.87s): Sophia pauses left briefly then turns DOWN right before d11!
            {"wait": 30},
            {"dir": "sophia", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dmap, "210011"),
            # Gap d11->d12 (2002.60..2004.07s): BGM fades out -> RAIN starts -> Villager looks UP right at d12; camera pans north DURING d12!
            {"bgm_fadeout": 60},
            {"wait": 60},
            {"bgm": RAIN_AMBIENCE, "fade": 0},
            _rain_on(1301),
            {"sync": True},
            {"dir": "villager", "facing": "up", "sync": True},
            {"wait": 8},
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"camera": {"to_pos": (552, 800), "speed": 9}},
                ]
            },
            {"wait": 14},
            # d13 (2007.93..2013.00s): Villager starts d13 facing UP, turns right after ~1.0s!
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 60},
                    {"dir": "villager", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 8},
            {"letterbox": False},
            # Post d14 (2017.67..2023.37s, 5.70s): Sophia leaves SOUTH offscreen; Villager leaves WEST offscreen (120, 781)!
            {
                "parallel": [
                    {"wait": 10},
                    {"move": "sophia", "to_pos": (525, 1450), "speed": 38},
                    {"wait": 35},
                    {"move": "villager", "to_pos": (120, 781), "speed": 32},
                ]
            },
            {"hide": "sophia", "sync": False},
            {"hide": "villager", "sync": True},
            {"wait": 24},
            _rain_off(1301),
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 8. Scene 398100602 — 불행한 재회 [sm04 cobblestone_bridge_river, black opening + rain + 2 flashbacks]
# ---------------------------------------------------------------------------

def build_398100602(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (928, 805)},  # Starts east over river -> pans west to (552, 805) after seg0 black narration!
        "bgm": None,  # The first monologue is silent. Rain starts on the river reveal.
        "fade_in": False,  # seg0 is black-screen narration (d01) BEFORE fade-in!
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_SOPDN},
            {"id": 30002, "name": FN_FL1},
            {"id": 30003, "name": FN_FL2},
            {"id": 30004, "name": FN_BLACK},
        ],
        "extra_files": {
            FN_SOPDN: assets[FN_SOPDN],
            FN_FL1: assets[FN_FL1],
            FN_FL2: assets[FN_FL2],
            FN_BLACK: assets[FN_BLACK],
        },
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (437, 240), "down"),
            _npc("mon_nl", 200002, NPC_WOMAN, (437, 220), "down", visible=False),
            _npc("mon_nr", 200003, NPC_WOMAN, (555, 220), "down", visible=False),
            _npc("mon_s", 200004, NPC_WOMAN, (494, 1620), "up", visible=False),
            _npc("light", 200005, NPC_LIGHT, (498, 827), "up", size=(58, 116), visible=False),
            _pose("soph_dn", 200006, 30001, (494, 690), visible=False, layer=1),
            _pose("fl1", 200007, 30002, (232, 237), size=(640, 756), visible=False, layer=3, scale=100),
            _pose("fl2", 200008, 30003, (232, 237), size=(640, 756), visible=False, layer=3, scale=100),
            # Timed fades expire while waiting for input. Cover the entire camera until advance.
            _pose("black", 200009, 30004, (556, 154), size=(400, 700), layer=3),
        ],
        "steps": [
            # seg0 (2586.93..2593.60s): Black-screen narration d01!
            {"fade": "out", "rgb": (0, 0, 0), "speed": 255, "layer": 3, "hold": 0},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 50},
            {"letterbox": False},
            # Gap d01->d02 (2593.60..2605.87s, 12.27s): Black hold -> fade in on rainy river -> pan west (928,805 -> 552,805) 2598.0..2604.4s -> Citra walks to (494,698)!
            {"hide": "black", "sync": False},
            {"bgm": RAIN_AMBIENCE, "fade": 0},
            _rain_on(1301),
            {"sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 15},
            {"wait": 15},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 805), "speed": 11}},
                    {"wait": 85},
                    {"move": "citra", "to_pos": (437, 464), "speed": 18},
                ]
            },
            {"move": "citra", "to_pos": (494, 467), "speed": 20},
            {"move": "citra", "to_pos": (494, 698), "speed": 20},
            {"dir": "citra", "facing": "down", "sync": True},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            # Gap d03->d04 (2615.07..2616.53s): Citra pauses facing down then turns RIGHT right before d04!
            {"wait": 36},
            {"dir": "citra", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dmap, "210004"),
            # Gap d04->d05 (2621.07..2633.07s, 12.00s): Hold 1.5s -> white fade out (2623s) -> Flashback 1 (2625..2629s) -> white fade -> back to road!
            {"wait": 75},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 60},
            {"show": "fl1", "sync": True},
            {"flash": (255, 255, 255), "speed": 8, "count": 1},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 0},
            # A fade-in's hold does not dwell on the revealed image.
            {"wait": 180},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 45},
            {"hide": "fl1", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 20},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210005"),
            {"wait": 16},
            _say(dmap, "210006"),
            # Gap d06->d07 (2642.27..2653.73s, 11.46s): Hold 1.5s -> white fade out (2644s) -> Flashback 2 (2646..2650s) -> white fade -> back to road!
            {"wait": 75},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 60},
            {"show": "fl2", "sync": True},
            {"flash": (255, 255, 255), "speed": 8, "count": 1},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 0},
            {"wait": 180},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 45},
            {"hide": "fl2", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 20},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210007"),
            {"wait": 16},
            # d08 (2659.07..2663.07s): Citra stays facing RIGHT!
            _say(dmap, "210008"),
            # Gap d08->d09 (2663.07..2674.40s, 11.33s): Citra turns down -> pan south (552,1008) 2665.2..2667.4s as 3 apparitions surround -> hold -> dark cut to Lightlord+Sophia at 2673.2s!
            {"letterbox": False},
            {"wait": 40},
            {"dir": "citra", "facing": "down", "sync": True},
            {"wait": 25},
            {"show": "mon_s", "sync": False},
            {"show": "mon_nl", "sync": False},
            {"show": "mon_nr", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 1008), "speed": 18}},
                    {"move": "mon_s", "to_pos": (494, 930), "speed": 55},
                    {"move": "mon_nl", "to_pos": (437, 557), "speed": 34},
                    {"move": "mon_nr", "to_pos": (555, 557), "speed": 34},
                ]
            },
            {"dir": "mon_s", "facing": "up", "sync": False},
            {"dir": "mon_nl", "facing": "down", "sync": False},
            {"dir": "mon_nr", "facing": "down", "sync": True},
            {"wait": 255},
            # Hallucination cut (~2673.2s): Quick dark fade -> Lightlord + dead Sophia on cobblestone road!
            {"fade": "out", "rgb": (0, 0, 0), "speed": 20, "layer": 3, "hold": 10},
            {"hide": "citra", "sync": False},
            {"hide": "mon_s", "sync": False},
            {"hide": "mon_nl", "sync": False},
            {"hide": "mon_nr", "sync": False},
            {"show": "light", "sync": False},
            {"show": "soph_dn", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 20, "layer": 3, "hold": 10},
            {"wait": 45},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210009"),
            # Black cut (2680..2684s): d10 ("죽였어.") on pure black!
            {"fade": "out", "rgb": (0, 0, 0), "speed": 16, "layer": 3, "hold": 15},
            _rain_off(1301),
            {"teleport": "black", "to_pos": (180, 357)},
            {"show": "black", "sync": False},
            {"hide": "light", "sync": False},
            {"hide": "soph_dn", "sync": False},
            {"teleport": "citra", "to_pos": (494, 640)},
            {"show": "citra", "sync": False},
            {"show": "mon_s", "sync": False},
            {"show": "mon_nl", "sync": False},
            {"show": "mon_nr", "sync": True},
            _say(dmap, "210010"),
            {"wait": 16},
            # Back to reality (2685..2691s): Citra screams surrounded by 3 apparitions!
            {"hide": "black", "sync": False},
            _rain_on(1302),
            {"fade": "in", "rgb": (0, 0, 0), "speed": 12, "layer": 3, "hold": 10},
            _say(dmap, "210011"),
            {"wait": 16},
            {"letterbox": False},
            _rain_off(1302),
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 9. Scene 398100603 — 용서받지 못할 죄 [sm04 -> sm05 dark_void_vortex, rain ambience]
# ---------------------------------------------------------------------------

def build_398100603_doc(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # Part 1: sm04 cobblestone_bridge_river (d01..d04)
    part1_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (9, 12),
        "start_dir": "down",
        "camera": {"pos": (552, 862)},
        "bgm": RAIN_AMBIENCE,  # Keep this cue playing across move_map.
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (494, 640), "down"),
        ],
        "steps": [
            _rain_on(1301),
            {"sync": True},
            {"wait": 30},
            {"move": "citra", "to_pos": (494, 726), "speed": 8},
            {"dir": "citra", "facing": "down", "sync": True},
            {"wait": 14},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 12},
            {"letterbox": False},
            # Post d04 (2928.50..2935.17s, 6.67s): Citra turns right immediately -> pan east (552,862 -> 702,862) at 2929.5..2932.0s -> fade to black -> move_map sm05!
            {"dir": "citra", "facing": "right", "sync": True},
            {"wait": 12},
            {
                "parallel": [
                    {"camera": {"to_pos": (702, 862), "speed": 10}},
                    {"move": "citra", "to_pos": (560, 726), "speed": 6},
                    {"wait": 100},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 20},
                ]
            },
            _rain_off(1301),
            {"raw_cmd": {"op": "move_map", "map_id": 5, "x": 10, "y": 15, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm05 dark_void_vortex (d05, slow upward pan through radial streaks)
    part2_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (10, 15),
        "start_dir": "down",
        "camera": {"pos": (552, 973)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": [{"id": 30001, "name": FN_RAYS}],
        "actors": [
            dict(_pose("rays", 200002, 30001, (232, 235), size=(400, 571), layer=1, scale=160),
                 anime_setting=1, anime_pattern=10, anime_frame=6),
        ],
        "steps": [
            {"letterbox": True},
            {"wait": 30},
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 30},
                    {"camera": {"to_pos": (552, 803), "speed": 10}},
                ]
            },
            {"wait": 24},
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }

    _, txt1, tel_bytes, doc1 = ebc.compile_scene_spec(part1_spec)
    _, txt2, _, doc2 = ebc.compile_scene_spec(part2_spec)

    m4 = next(m for m in doc1["maps"] if m["map_id"] == 4)
    m4["events"][0]["pages"][0]["script"] = [c for c in m4["events"][0]["pages"][0]["script"] if c["op"] != "end_scene"]
    m5 = next(m for m in doc2["maps"] if m["map_id"] == 5)

    merged_maps = [m4 if m["map_id"] == 4 else (m5 if m["map_id"] == 5 else m) for m in doc1["maps"]]
    all_lines = (
        [ln for ln in txt1.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt2.decode("utf-8").split("\r\n") if ln]
    )
    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": 4,
        "start_x": 9,
        "start_y": 12,
        "start_dir": ebc.DIR_DOWN,
        "extra_resources": doc2["extra_resources"],
        "extra_files": {FN_RAYS: assets[FN_RAYS]},
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
    }


# ---------------------------------------------------------------------------
# 10. Scene 398100801 — 잘못 그 자체 [sm06 ocean_cliff_overlook, BGM 400206]
# ---------------------------------------------------------------------------

def build_398100801(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298101_CPK,
        "start_tile": (10, 19),
        "start_dir": "up",
        "camera": {"pos": (552, 808)},  # Opens on sky/mountains/sea -> pans south to (552, 1346)!
        "bgm": "la206_town_bord1.acb",  # 400206
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_SEA}],
        "extra_files": {FN_SEA: assets[FN_SEA]},
        "actors": [
            _npc("light", 200001, NPC_LIGHT, (554, 1060), "up", size=(58, 116)),
            _npc("dark", 200002, NPC_DARK, (466, 1520), "up", size=(58, 116)),
            dict(_pose("ripples", 200003, 30001, (232, 778), size=(400, 320), layer=1, scale=160),
                 anime_setting=1, anime_pattern=10, anime_frame=4),
            dict(_pose("sun", 200004, 30001, (232, 778), size=(200, 160), layer=1, scale=320),
                 image_y=320, anime_setting=1, anime_pattern=20, anime_frame=32),
        ],
        "steps": [
            # Pre-dialogue (208.60..216.20s, 7.60s): Scenic hold on snowy mountains/sea -> smooth pan south (552, 1346) as Darklord approaches!
            {"wait": 200},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 1346), "speed": 15}},
                    {"wait": 210},
                    {"move": "dark", "to_pos": (466, 1170), "speed": 18},
                ]
            },
            {"dir": "dark", "facing": "up", "sync": True},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            # Gap d01->d02 (219.53..219.93s): Lightlord turns down right at d02!
            {"wait": 20},
            {"dir": "light", "facing": "down", "sync": True},
            _say(dmap, "210002"),
            # Gap d02->d03 (224.20..225.93s): Darklord walks up beside left bench (466, 1060, right); Lightlord stays down ~0.9s then turns left!
            {
                "parallel": [
                    {"move": "dark", "to_pos": (466, 1060), "speed": 18},
                    {"wait": 55},
                    {"dir": "light", "facing": "left"},
                ]
            },
            {"dir": "dark", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 14},
            # d05 (237.27..241.93s): Lightlord starts d05 facing LEFT, then turns DOWN ~1.2s in!
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 70},
                    {"dir": "light", "facing": "down"},
                ]
            },
            # Gap d05->d06 (241.93..243.93s): Lightlord walks south to (554, 1235, down); Darklord turns down watching!
            {
                "parallel": [
                    {"move": "light", "to_pos": (554, 1235), "speed": 22},
                    {"wait": 24},
                    {"dir": "dark", "facing": "down"},
                ]
            },
            {"dir": "light", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 12},
            # d08 (256.07..260.47s): Lightlord turns up angrily at Darklord!
            {"dir": "light", "facing": "up", "sync": True},
            _say(dmap, "210008"),
            {"wait": 14},
            # d09 (261.80..266.33s): Lightlord turns down and speaks ALL of d09 at (554, 1235) before walking offscreen in gap d09->d10!
            {"dir": "light", "facing": "down", "sync": True},
            _say(dmap, "210009"),
            # Gap d09->d10 (266.33..267.40s): Lightlord walks offscreen south!
            {"move": "light", "to_pos": (554, 1880), "speed": 48},
            {"hide": "light", "sync": True},
            # d10 (267.40..269.13s): Darklord calls after her from (466, 1060, down), then steps south in post-dlg!
            _say(dmap, "210010"),
            {"wait": 16},
            {"letterbox": False},
            {"move": "dark", "to_pos": (466, 1175), "speed": 18},
            {"dir": "dark", "facing": "down", "sync": True},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Multi-submap CPK writer (for 398100603) + Gate 1 Structural Verifier
# ---------------------------------------------------------------------------

def build_raw_doc_cpk(stem: str, bundle: dict[str, Any], out_path: Path, template_cpk: Path) -> Path:
    bin_bytes = ebc.compile_event_bin(bundle["doc"])
    files = {
        f"{stem}_event.bin": bin_bytes,
        f"{stem}_event_text.txt": bundle["text_bytes"],
        f"{stem}_event_teller.txt": bundle["teller_bytes"],
    }
    return ebc.pack_scene_cpk(stem, files, out_path, template_cpk=template_cpk)


_EFFECT_CACHE: dict[str, Any] = {}


def _get_effect_catalog() -> tuple[dict[str, Path], set[str]]:
    if "ssbp" not in _EFFECT_CACHE:
        ssbp_locs: dict[str, Path] = {}
        bmb_set: set[str] = set()
        for cp in sorted(JP_PACK.glob("mapEffect*.cpk")):
            pack = cpk.Cpk.load_bytes(cp.read_bytes(), encoding="cp932")
            for e in pack.file_infos():
                if e.filename.lower().endswith(".ssbp"):
                    ssbp_locs[e.filename] = cp
        for cp in sorted(JP_PACK.glob("battleEffect*.cpk")):
            pack = cpk.Cpk.load_bytes(cp.read_bytes(), encoding="cp932")
            for e in pack.file_infos():
                if e.filename.lower().endswith(".bmb"):
                    bmb_set.add(e.filename)
        _EFFECT_CACHE["ssbp"] = ssbp_locs
        _EFFECT_CACHE["bmb"] = bmb_set
    return _EFFECT_CACHE["ssbp"], _EFFECT_CACHE["bmb"]


def verify_cpk_roundtrip(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
) -> dict[str, Any]:
    ebc.fix_cpk_toc_sort(cpk_path)
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 / TOC-ITOC bijection check failed: {cpk_path}")

    raw = cpk_path.read_bytes()
    hdr, _, _ = cpk_inplace._table(raw, 0)
    toc, _, _ = cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    itoc, _, _ = cpk_inplace._table(raw, hdr.value(0, "ItocOffset"))
    toc_ids = sorted(toc.value(r, "ID") for r in range(toc.row_count))
    itoc_ids = sorted(itoc.value(r, "ID") for r in range(itoc.row_count))
    bijection = (toc_ids == itoc_ids) and (len(toc_ids) == toc.row_count)
    if not bijection:
        raise RuntimeError(f"{cpk_path.name}: TOC/ITOC bijection failed ({toc_ids} vs {itoc_ids})")

    pack = cpk.Cpk.load_bytes(raw, encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    if ebc.compile_event_bin(doc) != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_dims = {pfn: Image.open(io.BytesIO(files[pfn])).size for pfn in expected_pngs}

    ssbp_locs, bmb_set = _get_effect_catalog()

    total_events = 0
    total_cmds = 0
    has_end_scene = False
    ssbp_verified = 0
    bmb_verified = 0
    for mid in active_map_ids:
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
        pw_map = int(tm["width"]) * ebc.TILE_PX
        ph_map = int(tm["height"]) * ebc.TILE_PX
        total_events += len(tm["events"])
        for ev in tm["events"]:
            ex, ey = int(ev["disp_x"]), int(ev["disp_y"])
            if not (0 <= ex <= pw_map and 0 <= ey <= ph_map):
                raise RuntimeError(f"{cpk_path.name}: map{mid} ev {ev['event_id']} spawn ({ex},{ey}) outside {pw_map}x{ph_map}")
            pg = ev["pages"][0]
            if ev["event_type"] == ebc.EVENT_TYPE_OBJECT and "image_id" in pg:
                if pg["dir"] != 0:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} EVENT_TYPE_OBJECT dir={pg['dir']} != 0")
                fn = res_by_id[pg["image_id"]]
                if not fn.startswith("c801p2_"):
                    raise RuntimeError(f"{cpk_path.name}: custom asset {fn} missing c801p2_ prefix!")
                pw, ph = png_dims[fn]
                ix, iy, w, h = pg["image_x"], pg["image_y"], ev["width"], ev["height"]
                frames = max(1, pg["anime_pattern"])
                if ix < 0 or iy < 0 or ix + w * frames > pw or iy + h > ph:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} rect ({ix},{iy},{w},{h}) exceeds {fn} ({pw},{ph})")
            script = pg["script"]
            if script:
                total_cmds += len(script)
                if script[-1]["op"] == "end_scene":
                    has_end_scene = True
                for c in script:
                    op = c["op"]
                    if op == "bgm_fadeout" and c.get("fade_frames", 0) < 60:
                        raise RuntimeError(f"{cpk_path.name}: bgm_fadeout < 60f: {c}")
                    elif op == "camera":
                        cx, cy = int(c["x"]), int(c["y"])
                        if not (0 <= cx <= pw_map and 0 <= cy <= ph_map):
                            raise RuntimeError(f"{cpk_path.name}: map{mid} camera ({cx},{cy}) outside {pw_map}x{ph_map}")
                    elif op == "actor_move" and int(c.get("relative", 0)) == 0:
                        ax, ay = int(c["x"]), int(c["y"])
                        if not (0 <= ax <= pw_map and 0 <= ay <= ph_map):
                            raise RuntimeError(f"{cpk_path.name}: map{mid} actor_move ({ax},{ay}) outside {pw_map}x{ph_map}")
                    elif op == "play_bishamon":
                        if c["name"] not in bmb_set:
                            raise RuntimeError(f"{cpk_path.name}: missing bmb {c['name']}")
                        bmb_verified += 1
                    elif op == "play_ssbp":
                        sfn = c["ssbp_file"]
                        if sfn not in ssbp_locs:
                            raise RuntimeError(f"{cpk_path.name}: missing ssbp {sfn}")
                        raw_ssbp = extract_cpk_files(ssbp_locs[sfn], {sfn})[sfn]
                        dec_ssbp = gate1._crilayla_decompress(raw_ssbp)
                        ok_a, vinfo = gate1.verify_ssbp_anim(dec_ssbp, c["anim"])
                        if not ok_a:
                            raise RuntimeError(f"{cpk_path.name}: ssbp {sfn} anim {c['anim']} missing tokens {vinfo}")
                        ssbp_verified += 1

    if not has_end_scene:
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    raw_teller = files[f"{stem}_event_teller.txt"].decode("utf-8")
    jp_text = len(JP_CHAR_RE.findall(raw_text))
    jp_teller = len(JP_CHAR_RE.findall(raw_teller))
    if jp_text or jp_teller:
        raise RuntimeError(f"{cpk_path.name}: Japanese char leaked (text={jp_text}, teller={jp_teller})")

    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    trans_flags, trans_checked = gate1._check_scene_transitions(doc)
    if trans_flags:
        raise RuntimeError(f"{cpk_path.name}: {len(trans_flags)} Gate 1 transition flag(s): {trans_flags}")

    return {
        "cpk": cpk_path.name,
        "size": cpk_path.stat().st_size,
        "sorted_1": True,
        "toc_itoc_bijection": True,
        "files": sorted(files),
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "jp_chars": jp_text + jp_teller,
        "ssbp_verified": ssbp_verified,
        "bmb_verified": bmb_verified,
        "transition_flags": len(trans_flags),
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    scenes_by_id = load_all_801_dialogues()
    assets = build_part2_assets()
    sub_298101 = ebc.load_submaps_from_map_cpk(MAP_298101_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398100201", build_398100201(scenes_by_id["398100201"], assets), TEMPLATE_4FILE, [FN_GUN], [0]),
        ("398100202", build_398100202(scenes_by_id["398100202"]), TEMPLATE_3FILE, [], [1]),
        ("398100203", build_398100203(scenes_by_id["398100203"], assets), TEMPLATE_5FILE, [FN_B0DN, FN_B1DN], [1]),
        ("398100401", build_398100401(scenes_by_id["398100401"], assets), TEMPLATE_4FILE, [FN_GUN], [0]),
        ("398100502", build_398100502(scenes_by_id["398100502"], assets), TEMPLATE_6FILE, [FN_SHGN, FN_CTST, FN_BLACK], [0]),
        ("398100503", build_398100503(scenes_by_id["398100503"], assets), TEMPLATE_5FILE, [FN_MACDN, FN_LOTDN], [2]),
        ("398100601", build_398100601(scenes_by_id["398100601"]), TEMPLATE_3FILE, [], [3]),
        ("398100602", build_398100602(scenes_by_id["398100602"], assets), TEMPLATE_7FILE, [FN_SOPDN, FN_FL1, FN_FL2, FN_BLACK], [4]),
        ("398100603", build_398100603_doc(scenes_by_id["398100603"], assets), TEMPLATE_4FILE, [FN_RAYS], [4, 5]),
        ("398100801", build_398100801(scenes_by_id["398100801"], assets), TEMPLATE_4FILE, [FN_SEA], [6]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, sub_298101, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 10 AREA-801 CUSTOM-MAP CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 JP chars, 0 Gate-1 flags).")


if __name__ == "__main__":
    main()
