#!/usr/bin/env python3
"""Compile Area 791 (두 사람의 영역 / ふたりの領域 / Domain for Two · Nalu/Est/Ryuka) Part 2 scenes (Stages 5-8, 11 scenes).

All 11 scenes run on approved custom map CPK `build/out/story_reconstruct/791/29791100.cpk`
and output to `build/out/story_reconstruct/791/cpks/397910xxx.cpk`:
  1.  397910501.cpk (St5 목표물의 세력권으로:      sm04,                       5 dlgs, BGM 400310)
  2.  397910502.cpk (St5 류카의 망설임:           sm12->sm13->sm12,          19 dlgs, BGM 400304->400205->400304)
  3.  397910503.cpk (St5 굳건한 의지:             sm14,                      24 dlgs, BGM 400303)
  4.  397910601.cpk (St6 충고:                   sm06,                      12 dlgs, BGM 400321)
  5.  397910602.cpk (St6 분대장의 오기:           sm15,                       8 dlgs, BGM 400304)
  6.  397910603.cpk (St6 붙잡힌 소녀:             sm16,                      20 dlgs, BGM 400311->400318)
  7.  397910701.cpk (St7 쿠알 라이더의 습격:      sm17->sm18,                17 dlgs, BGM 400321->400320)
  8.  397910702.cpk (St7 '거래':                 sm18->sm16->sm18,          23 dlgs, BGM 400315->400318->400315->400309)
  9.  397910801.cpk (St8 소녀와 용병:             sm17->sm05,                15 dlgs, BGM 400321)
10.  397910802.cpk (St8 나루와 에스트와 거대 병기: sm20,                     19 dlgs, BGM 400317->400305->400107->400328)
 11.  397910803.cpk (St8 있어야 할 곳으로:        sm21,                      46 dlgs, BGM 400305 [audible; MST declares 400105])

Total: 208/208 verbatim KO dialogue lines from 791_s5_s6_dialogues.json (88) + 791_s7_s8_dialogues.json (120).
Unique CCTextureCache-safe asset prefix: `c791p2_` (<= 15 chars, zero collisions).

Usage:
  python -I -X utf8 build/make_791_part2_cpks.py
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
import qa_story_episode as qse  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
from story_backgrounds.fields.field_791 import canteen_chip, event_height, pose_cutout  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_791_DIR = ROOT / "build" / "out" / "story_reconstruct" / "791"
OUT_CPKS_DIR = OUT_791_DIR / "cpks"
MAP_297911_CPK = OUT_791_DIR / "29791100.cpk"
EN_VIDEO = OUT_791_DIR / "videos" / "en_full_BWRDvsWKoew.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots

# Unique CCTextureCache-safe PNG filenames (prefix c791p2_, <= 15 chars!)
FN_POSE = "c791p2_pose.png"  # 15 chars: 464x464 JP poses, tableware and riding frames
FN_HIT = "c791p2_hit.png"    # Two local flashes from the gate shot, 397910701 only
FN_HEAL = "c791p2_heal.png"  # Recovery and the later gate hit in 397910702
FN_BOSS = "c791p2_boss.png"  # 15 chars: 348x116 (3x1 of 116x116) Giant Weapon Mech front/side + Nalu&Est spear down

# Pose atlas cell coordinates in FN_POSE (464x464)
POSE_NALU_SPEAR_UP = (0, 0)    # Nalu & Est facing UP with purple spear (502, 802)
POSE_RYUKA_SWD = (116, 0)      # Ryuka facing DOWN with yellow lightning sword (502)
POSE_EST_DOWN = (232, 0)       # Wounded Est lying flat facing right (603)
POSE_NALU_DOWN = (348, 0)      # Collapsed Nalu curled in red hair/cape (603)
POSE_ALDORE_KO = (0, 116)      # Genuine 550210100.cpk/npc200100401.png (0,0) KO'd Aldore soldier (701, 702)
POSE_ALDORE_GUN = (116, 116)   # Genuine 550210100.cpk/npc200100401.png (58,58) Aldore soldier aiming rifle left (701)
PROP_DISH = (232, 116)
PROP_CUP = (290, 116)
POSE_CMD_BOW = (232, 174)
POSE_CAVE_KO = (290, 174)
POSE_SHINJU_EST = (0, 232)     # Two 4-frame rows, facing right, then left
POSE_CMD_KO = (348, 116)       # Genuine 550210402.cpk/npc200100501.png (0,0) collapsed Division Commander (801)

# Boss/spear atlas cell coordinates in FN_BOSS (348x116: 3x1 of 116x116, ZERO 0-alpha cells)
BOSS_FRONT = (0, 0)            # Purple Giant Weapon Mech facing down (802 sm20)
BOSS_SIDE = (116, 0)           # Purple Giant Weapon Mech facing right (802 sm20)
POSE_NALU_SPEAR_DN = (232, 0)  # Nalu & Est facing DOWN with purple spear raised (602 sm15)

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_EMERGENCY = "la107_event_emergency.acb"           # 400107
BGM_DESERTED = "la205_town_desertedmetropolis1.acb"   # 400205
BGM_CAVE1 = "la303_dungeon_cave1.acb"                 # 400303
BGM_TOWER1 = "la304_dungeon_tower1.acb"               # 400304
BGM_GRASS1 = "la305_dungeon_grass1.acb"               # 400305
BGM_VOLCANO1 = "la309_dungeon_volcano1.acb"           # 400309
BGM_BOG1 = "la310_dungeon_bog1.acb"                   # 400310
BGM_ASHES1 = "la311_dungeon_ashes1.acb"               # 400311
BGM_MOUNTAINS1 = "la315_dungeon_mountains1.acb"       # 400315
BGM_RUINS1 = "la317_dungeon_ruins1.acb"               # 400317
BGM_BARREN1 = "la318_dungeon_barren1.acb"             # 400318
BGM_FORTRESS1 = "la320_dungeon_fortress1.acb"         # 400320
BGM_MACHINE1 = "la321_dungeon_machine1.acb"           # 400321
BGM_BATTLE_LA01 = "la328_la2_a009_battle_la01_007.acb"  # 400328

# Existing SE.acb cue IDs matched to the 791 reference audio.
SE_IMPACT = 8
SE_WHIP = 14
SE_HEAL = 25
SE_CHARM = 91
SE_EXPLOSION = 98
SE_LAND = 101
SE_JUMP = 343
SE_WIND_PRESSURE = 379
SE_MACHINEGUN = 413
SE_FALL = 440

# Verified native NPC IDs (100% visually & template-matched against npc1.cpk & EN 720p)
NPC_NALU = 100014300          # 58x58 (232x232) Nalu on foot
NPC_EST = 100014310           # 116x116 (464x464) Est
NPC_NALU_EST = 100014320      # 116x116 (464x464) Nalu riding Est
NPC_SHINJU = 100014400        # 58x58 (232x232) Shinju
NPC_RYUKA = 100014500         # 58x58 (232x232) Ryuka
NPC_PECCIOTTA = 100014600     # 58x58 (232x232) Pecciotta
NPC_ALDORE = 200100400        # 58x58 (232x232) Aldore Soldier
NPC_COMMANDER = 200100500     # 58x58 (232x232) Division Commander (teal cap & uniform)
NPC_CMD_STOMP = 200100510     # 58x58 (232x174) Division Commander tantrum stomp (row 0 = 4 frames)
NPC_RYUKA_FRIEND = 200101030  # 58x58 (232x232) Blue-haired vigilante friend (NCC=0.9062 in 397910502 sm13)

# Scene revisit switches (registered in F_SWITCH_MST, always reset to 0 before end_scene!)
SWITCH_502 = 19100031
SWITCH_702 = 19100032

SC_V = 402.0 / 640.0  # 0.628125 verified viewport width scale for en_full_BWRDvsWKoew.mp4
_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Coordinate, Actor, and Dialogue Helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 58x58 scale=186 NPC."""
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


def _p116(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 116x116 scale=186 actor."""
    return (int(round(cx - 108.0)), int(round(cy - 112.0)))


def _npc(
    name: str,
    eid: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str = "down",
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
    scale: int = 186,
    anime_setting: int = 0,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "npc_id": npc_id,
        "pos": pos,
        "size": size,
        "dir": facing,
        "visible": visible,
        "scale": scale,
        "layer": layer,
    }
    if anime_setting:
        d["anime_setting"] = anime_setting
    return d


def _obj(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    size: tuple[int, int] = (116, 116),
    image_xy: tuple[int, int] = (0, 0),
    visible: bool = True,
    layer: int = 2,
    scale: int = 186,
    revers: int = 0,
    allow_dir_row: bool = False,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": int(image_xy[0]),
        "image_y": int(image_xy[1]),
        "size": size,
        "pos": pos,
        "dir": "down",  # Gate 1 invariant: EVENT_TYPE_OBJECT dir MUST be 0 ("down")
        "visible": visible,
        "scale": scale,
        "layer": layer,
    }
    if revers:
        d["revers"] = revers
    if allow_dir_row:
        d["allow_dir_row"] = True
    return d


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


def load_part2_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("791_s5_s6_dialogues.json", "791_s7_s8_dialogues.json"):
        raw = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in raw["scenes"]:
            out[str(s["scene_id"])] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["row_id"]): r for r in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    used_ids: set[int] = set()
    for row in scene_json["dialogue"]:
        ev_txt = str(row["ko_event_text"])
        for m in _NAME_TAG_RE.finditer(ev_txt):
            used_ids.add(int(m.group(1)))

    used: dict[int, str] = {}
    ev_t = scene_json.get("event_teller") or {}
    for k, v in ev_t.items():
        ik = int(k)
        if ik not in used_ids:
            continue
        lbl = v["ko"] if isinstance(v, dict) else str(v)
        if _JP_CHAR_RE.search(lbl) or "," in lbl:
            raise ValueError(f"Unsafe teller {k}: {lbl!r}")
        used[ik] = lbl
    for row in scene_json["dialogue"]:
        ev_txt = str(row["ko_event_text"])
        for m in _NAME_TAG_RE.finditer(ev_txt):
            tid = int(m.group(1))
            if tid not in used:
                lbl = str(row["teller_ko"])
                if _JP_CHAR_RE.search(lbl) or "," in lbl:
                    raise ValueError(f"Unsafe teller {tid}: {lbl!r}")
                used[tid] = lbl
    return used


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    row = dmap[row_id]
    txt = ebc.sanitize_ko_text(str(row["ko_event_text"]))
    if _JP_CHAR_RE.search(txt):
        raise ValueError(f"Japanese character found in {row_id}: {txt!r}")
    if "," in txt:
        raise ValueError(f"Unsafe ASCII comma in {row_id}: {txt!r}")
    return {"say": txt, "text_id": int(row_id)}


# ---------------------------------------------------------------------------
# Deterministic Custom Asset Builders (100% genuine JP CPK art + zero-shift diffs)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _load_cpk_png(cpk_name: str, filename: str) -> Image.Image:
    p = JP_PACK / cpk_name
    pack = cpk.Cpk.load_bytes(p.read_bytes(), encoding="cp932")
    for e in pack.file_infos():
        if e.filename.lower() == filename.lower():
            raw = pack.file_bytes(e.toc_index)
            try:
                return Image.open(io.BytesIO(raw)).convert("RGBA")
            except Exception:
                got = qse.extract_cpk_files(p, {e.filename})
                return Image.open(io.BytesIO(got[e.filename])).convert("RGBA")
    raise FileNotFoundError(f"{filename} not found in {p}")


def _center_in_116(crop: Image.Image, foot_y: int = 92) -> np.ndarray:
    arr = np.array(crop.convert("RGBA"))
    ys, xs = np.where(arr[:, :, 3] > 20)
    if len(ys) == 0:
        raise RuntimeError("Empty 0-alpha sprite crop encountered in pose atlas builder")
    tight = crop.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    tw, th = tight.size
    if tw > 112 or th > 112:
        sc = min(112.0 / tw, 112.0 / th)
        tight = tight.resize((max(1, int(round(tw * sc))), max(1, int(round(th * sc)))), Image.NEAREST)
        tw, th = tight.size
    cell = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    px = (116 - tw) // 2
    py = max(2, min(114 - th, foot_y - th))
    cell.alpha_composite(tight, (px, py))
    return np.array(cell, dtype=np.uint8)


def _grab_vid_med(cap: cv2.VideoCapture, fps: float, times: list[float]) -> np.ndarray:
    frs = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
        ok, fr = cap.read()
        if ok:
            frs.append(fr[1:455, 439:841])  # 402x454 active upper viewport
    if not frs:
        raise RuntimeError(f"Failed to read video frames at {times}")
    return np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)


def _clean_white_floor(bgr: np.ndarray, mask: np.ndarray) -> np.ndarray:
    mn = bgr.min(axis=2)
    mx = bgr.max(axis=2)
    is_white_tile = (mn > 172) & ((mx - mn) < 22)
    return np.where(is_white_tile, 0, mask).astype(np.uint8)


def _make_boss_cell(fg: np.ndarray, bg: np.ndarray, roi_xyxy: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = roi_xyxy
    fg_c = fg[y0:y1, x0:x1]
    bg_c = bg[y0:y1, x0:x1]
    diff = np.abs(fg_c.astype(np.int16) - bg_c.astype(np.int16)).max(axis=2)
    mask = (diff > 28).astype(np.uint8) * 255
    mask = _clean_white_floor(fg_c, mask)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(mask)
    if n > 1:
        lg = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        mask = np.where(lbl == lg, 255, 0).astype(np.uint8)
    ys, xs = np.where(mask > 0)
    if len(ys) == 0:
        raise RuntimeError(f"Boss extraction yielded 0 px for {roi_xyxy}")
    rgba = np.dstack([cv2.cvtColor(fg_c, cv2.COLOR_BGR2RGB), mask])
    tight = rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    nat_scale = 1.0 / (1.86 * SC_V)
    nw = max(2, min(112, int(round(tight.shape[1] * nat_scale))))
    nh = max(2, min(112, int(round(tight.shape[0] * nat_scale))))
    rs = cv2.resize(tight, (nw, nh), interpolation=cv2.INTER_AREA)
    rs[:, :, 3] = np.where(rs[:, :, 3] > 80, 255, 0).astype(np.uint8)
    out = np.zeros((116, 116, 4), dtype=np.uint8)
    px = (116 - nw) // 2
    py = max(2, min(114 - nh, 104 - nh))
    out[py : py + nh, px : px + nw] = rs
    return out


def _extract_sm16_cell(
    cap: cv2.VideoCapture,
    fps: float,
    map16: np.ndarray,
    cam_y: float,
    fg_times: list[float],
    world_roi: tuple[int, int, int, int],
    thr: int = 30,
    foot_y: int = 86,
) -> np.ndarray:
    left, top = int(round(550.0 - 320.0)), int(round(cam_y - 568.0))
    frs = []
    for t in fg_times:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
        ok, fr = cap.read()
        if ok:
            frs.append(cv2.resize(fr[1:455, 439:841], (640, 723), interpolation=cv2.INTER_LINEAR))
    fg_w = np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)
    M = np.float32([[1, 0, -left], [0, 1, -top]])
    bg_w = cv2.warpAffine(map16, M, (640, 723), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    wx0, wy0, wx1, wy1 = world_roi
    sx0, sy0, sx1, sy1 = wx0 - left, wy0 - top, wx1 - left, wy1 - top
    fg_c, bg_c = fg_w[sy0:sy1, sx0:sx1], bg_w[sy0:sy1, sx0:sx1]
    diff = np.abs(fg_c.astype(np.int16) - bg_c.astype(np.int16)).max(axis=2)
    mask = (diff > thr).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(mask)
    if n > 1:
        lg = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        mask = np.where(lbl == lg, 255, 0).astype(np.uint8)
    ys, xs = np.where(mask > 0)
    if len(ys) == 0:
        raise RuntimeError(f"sm16 extraction yielded 0 px for {world_roi}")
    rgba = np.dstack([cv2.cvtColor(fg_c, cv2.COLOR_BGR2RGB), mask])
    tight = rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    nw = max(2, min(112, int(round(tight.shape[1] / 1.86))))
    nh = max(2, min(112, int(round(tight.shape[0] / 1.86))))
    rs = cv2.resize(tight, (nw, nh), interpolation=cv2.INTER_AREA)
    rs[:, :, 3] = np.where(rs[:, :, 3] > 80, 255, 0).astype(np.uint8)
    out = np.zeros((116, 116, 4), dtype=np.uint8)
    px = (116 - nw) // 2
    py = max(2, min(114 - nh, foot_y - nh))
    out[py : py + nh, px : px + nw] = rs
    return out


def _impact_light(before: np.ndarray, hit: np.ndarray, after: np.ndarray,
                  sigma: float = 3.5) -> np.ndarray:
    """Isolate the local light from one 30 fps gate hit, excluding actors and terrain."""
    base = np.maximum(before, after).astype(np.float32)
    lit = hit.astype(np.float32)
    green = lit[..., 1]
    gain = (green - base[..., 1] - 8) / np.maximum(255 - base[..., 1], 16)
    gain = np.clip(gain, 0, 1) * np.clip((green - 155) / 60, 0, 1)
    # Discard moving dark silhouettes. Blur only the observed change so no
    # sand detail or frame edge survives on the transparent layer.
    def smooth(a):
        return cv2.GaussianBlur(a, (0, 0), sigma)

    alpha = smooth(gain)
    rgb = smooth(lit[..., ::-1] * gain[..., None]) / np.maximum(alpha[..., None], 0.001)
    edge = np.minimum(np.arange(116), np.arange(115, -1, -1))
    alpha *= np.clip((np.minimum.outer(edge, edge) - 2) / 12, 0, 1)
    cell = np.dstack((rgb, 255 * alpha)).round().clip(0, 255).astype(np.uint8)
    cell[cell[..., 3] < 5] = 0
    return cell


def _gate_hits(cap: cv2.VideoCapture, fps: float) -> bytes:
    # EN 1444.60-1444.63 and 1449.07-1449.10. Only the first two impacts
    # have a light. Use the clean frames on either side of each two-frame pulse.
    cells = []
    for center, frame in [((95, 270), 43339), ((160, 342), 43473)]:
        x, y = center
        frames = [_grab_vid_med(cap, fps, [i / 30])[y-58:y+58, x-58:x+58]
                  for i in (frame - 2, frame, frame + 1)]
        cells.append(_impact_light(*frames))
    return _png_bytes(np.hstack(cells))


def _recovery_light(base, shot):
    """Retain the moving green light. Exclude the cave and both actors."""
    gain = shot.astype(np.float32) - base
    # Normalise the additive differences in the colour channels before
    # estimating opacity. Reject low-level noise in the dark cave.
    level = np.clip((gain-10) / np.maximum(245-base, 138), 0, 1)
    level *= np.clip((gain[..., 1:2]-13)/14, 0, 1)
    y, x = np.ogrid[:344, :216]
    # The actors are still during the effect. Avoid ghost edges from
    # the compressed outlines near the cast and keep the rays sharp.
    core = np.clip(np.minimum(27-np.abs(x-105), 35-np.abs(y-218))/8, 0, 1)
    core = np.maximum(core, np.clip(np.minimum(25-np.abs(x-105), 33-np.abs(y-286))/8, 0, 1))
    level += (cv2.GaussianBlur(level, (0, 0), 3.5) - level) * core[..., None]
    alpha = np.maximum(level[..., 1], .75*level[..., 0])
    rgb = level[..., ::-1] / np.maximum(.01, alpha[..., None])
    alpha *= np.clip(np.minimum(x-3, 212-x)/10, 0, 1) * np.clip(np.minimum(y-2, 340-y)/10, 0, 1)
    cell = np.dstack((rgb, alpha)).clip(0, 1)
    cell = np.rint(cell * 255).astype(np.uint8)
    cell[cell[..., 3] < 6] = 0
    return cell


def _recovery_sheet(cap, fps):
    # 1477.133..1478.200. The two identical frames use one cell for four
    # ticks. Store the full one-shot sequence in eight four-row columns.
    if abs(fps - 30) > .001 or not cap.set(cv2.CAP_PROP_POS_FRAMES, 44308):
        raise ValueError("Missing 30 fps 791 recovery shot")
    frames = []
    for i in range(44308, 44347):
        ok, frame = cap.read()
        if not ok:
            raise ValueError(f"Missing 791 recovery frame {i}")
        frames.append(frame[1:345, 535:751].copy())
    if not np.array_equal(frames[8], frames[9]):
        raise ValueError("Expected duplicate EN frames 44316 and 44317")
    base = np.median(frames[:5], axis=0).astype(np.float32)
    cells = [_recovery_light(base, shot) for shot in frames[6:9] + frames[10:]]
    sheet = np.zeros((4*344, 8*216+116, 4), np.uint8)
    for i, cell in enumerate(cells):
        x, y = i//4*216, i%4*344
        sheet[y:y+344, x:x+216] = cell
    # EN 1606.333..1606.367: the actors stand still during the hit, so
    # a narrower filter preserves the thin yellow rays around the light.
    pulse = [_grab_vid_med(cap, fps, [i / 30])[229:345, 145:261]
             for i in (48189, 48190, 48192)]
    sheet[:116, 8*216:] = _impact_light(*pulse, sigma=1.1)
    return _png_bytes(sheet)


def _recovery_steps():
    # Direct the rows explicitly. A looping animation can start halfway
    # through a pulse or replay it before the player advances the story.
    yield {"se": SE_HEAL}
    for column in range(8):
        name = f"heal{column}"
        yield {"show": name}
        for row in range(4):
            if row:
                yield {"dir": name, "facing": row}
            yield {"wait": 4 if (column, row) == (0, 2) else 2}
        yield {"hide": name}


def build_custom_assets() -> dict[str, bytes]:
    """Build the shared pose and boss sheets and the two scene-specific effects."""
    mc = qse.MapCache(JP_PACK)
    map16, _ = mc.get(MAP_297911_CPK, 16)

    nalu_est_im = _load_cpk_png("npc1.cpk", "npc100014320.png")
    est_im = _load_cpk_png("npc1.cpk", "npc100014310.png")
    shinju_im = _load_cpk_png("npc1.cpk", "npc100014400.png")
    ryuka_im = _load_cpk_png("npc1.cpk", "npc100014500.png")
    ald01 = _load_cpk_png("550210100.cpk", "npc200100401.png")
    cmd01 = _load_cpk_png("550210402.cpk", "npc200100501.png")

    cap = cv2.VideoCapture(str(EN_VIDEO), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    nat_scale = 1.0 / (1.86 * SC_V)
    try:
        # The bow between the standing pose and the stomp (397910601 d6).
        bow = pose_cutout(_grab_vid_med(cap, fps, [1142.0, 1143.0, 1144.0]), 226, 283, [
            (244, 308), (247, 301), (253, 298), (260, 299), (266, 304),
            (266, 313), (269, 319), (270, 325), (274, 329), (268, 334),
            (240, 334), (237, 330), (242, 321), (244, 316),
        ])
        # 1. Razor-sharp purple spear from static-cam 397910502 (891..895 vs 886..887)
        fg_sp = _grab_vid_med(cap, fps, [891.0, 893.0, 895.0])
        bg_sp = _grab_vid_med(cap, fps, [886.0, 887.0])
        fc, bc = fg_sp[266:322, 206:264], bg_sp[266:322, 206:264]
        diff = np.abs(fc.astype(np.int16) - bc.astype(np.int16)).max(axis=2)
        b_ch, r_ch = fc[:, :, 0].astype(np.int16), fc[:, :, 2].astype(np.int16)
        m_sp = ((diff > 36) & (b_ch >= r_ch - 20)).astype(np.uint8) * 255
        m_sp = cv2.morphologyEx(m_sp, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        n, lbl, st, _ = cv2.connectedComponentsWithStats(m_sp)
        if n > 1:
            lg = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            m_sp = np.where(lbl == lg, 255, 0).astype(np.uint8)
        ys, xs = np.where(m_sp > 0)
        sp_rgba = np.dstack([cv2.cvtColor(fc, cv2.COLOR_BGR2RGB), m_sp])[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
        sp_rs = cv2.resize(
            sp_rgba,
            (max(2, int(round(sp_rgba.shape[1] * nat_scale))), max(2, int(round(sp_rgba.shape[0] * nat_scale)))),
            interpolation=cv2.INTER_AREA,
        )
        sp_rs[:, :, 3] = np.where(sp_rs[:, :, 3] > 90, 255, 0).astype(np.uint8)
        spear_im = Image.fromarray(sp_rs, mode="RGBA")

        # 2. Razor-sharp yellow lightning sword from static-cam 397910502 (973..976 vs 965..969)
        fg_sw = _grab_vid_med(cap, fps, [973.0, 974.0, 975.0, 976.0])
        bg_sw = _grab_vid_med(cap, fps, [965.0, 967.0, 969.0])
        fcs, bcs = fg_sw[168:240, 202:256], bg_sw[168:240, 202:256]
        d_sw = np.abs(fcs.astype(np.int16) - bcs.astype(np.int16)).max(axis=2)
        m_sw = (d_sw > 45).astype(np.uint8) * 255
        m_sw = cv2.morphologyEx(m_sw, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        m_sw = cv2.morphologyEx(m_sw, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        n, lbl, st, _ = cv2.connectedComponentsWithStats(m_sw)
        if n > 1:
            lg = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            m_sw = np.where(lbl == lg, 255, 0).astype(np.uint8)
        ys, xs = np.where(m_sw > 0)
        sw_rgba = np.dstack([cv2.cvtColor(fcs, cv2.COLOR_BGR2RGB), m_sw])[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
        sw_rs = cv2.resize(
            sw_rgba,
            (max(2, int(round(sw_rgba.shape[1] * nat_scale))), max(2, int(round(sw_rgba.shape[0] * nat_scale)))),
            interpolation=cv2.INTER_AREA,
        )
        sw_rs[:, :, 3] = np.where(sw_rs[:, :, 3] > 90, 255, 0).astype(np.uint8)
        sword_im = Image.fromarray(sw_rs, mode="RGBA")

        # 3. Wounded Est & Collapsed Nalu from 397910603 (sm16)
        est_down = _extract_sm16_cell(cap, fps, map16, 797, [1308.0, 1310.0, 1312.0, 1314.0], (440, 500, 660, 600), thr=30, foot_y=86)
        nalu_down = _extract_sm16_cell(cap, fps, map16, 914, [1238.0, 1244.0, 1250.0, 1258.0], (500, 660, 610, 765), thr=28, foot_y=86)

        # 4. Giant Weapon Mech front & side (zero-shift static-cam diff @ 1765.8..1768.5 vs 1771.0)
        f_front = _grab_vid_med(cap, fps, [1765.8, 1766.5, 1767.5, 1768.5])
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(1771.0 * fps)))
        ok, fr_side = cap.read()
        if not ok:
            raise RuntimeError("Failed reading 1771.0s boss side frame")
        f_side = fr_side[1:455, 439:841]
        boss_front = _make_boss_cell(f_front, f_side, (142, 120, 254, 224))
        boss_side = _make_boss_cell(f_side, f_front, (260, 120, 375, 220))
        hits = _gate_hits(cap, fps)
        heal = _recovery_sheet(cap, fps)
    finally:
        cap.release()

    # Top half holds poses and props. The bottom two rows form a single
    # four-column riding sheet for 397910701.
    pose = np.zeros((464, 464, 4), dtype=np.uint8)

    cell_sp_up = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    cell_sp_up.alpha_composite(nalu_est_im.crop((0, 116, 116, 232)), (0, 0))
    cell_sp_up.alpha_composite(spear_im, (62, max(2, 62 - spear_im.height)))
    pose[0:116, 0:116] = np.array(cell_sp_up, dtype=np.uint8)

    cell_swd = Image.fromarray(_center_in_116(ryuka_im.crop((0, 0, 58, 58)), foot_y=92), mode="RGBA")
    cell_swd.alpha_composite(sword_im, (64, max(2, 74 - sword_im.height)))
    pose[0:116, 116:232] = np.array(cell_swd, dtype=np.uint8)

    pose[0:116, 232:348] = est_down
    pose[0:116, 348:464] = nalu_down
    pose[116:232, 0:116] = _center_in_116(ald01.crop((0, 0, 58, 58)), foot_y=88)
    pose[116:232, 116:232] = _center_in_116(ald01.crop((58, 58, 116, 116)), foot_y=92)

    pose[116:174, 232:290] = canteen_chip(812)
    pose[116:174, 290:348] = canteen_chip(870)
    pose[174:232, 232:290] = bow
    # The fallen soldiers are in the cave's shadow (EN 1176-1181 s).
    pose[174:232, 290:348] = np.asarray(ald01.crop((0, 0, 58, 58)))
    pose[174:232, 290:348, :3] //= 2

    # Keep Shinju's upper body on the saddle. The lower part of her standing
    # cell contains a second pair of walking legs and a separate floor shadow.
    for row, direction in enumerate((ebc.DIR_RIGHT, ebc.DIR_LEFT)):
        sy = direction * 58
        torso = shinju_im.crop((0, sy, 58, sy + 33))
        for col in range(4):
            x, y = 116 * col, 116 * direction
            ride = est_im.crop((x, y, x + 116, y + 116))
            ride.alpha_composite(torso, (28, 21 - col % 2))
            top = POSE_SHINJU_EST[1] + 116 * row
            pose[top:top + 116, x:x + 116] = np.asarray(ride)
    pose[116:232, 348:464] = _center_in_116(cmd01.crop((0, 0, 58, 58)), foot_y=88)

    # Assemble FN_BOSS (348x116 = 3x1 of 116x116)
    boss = np.zeros((116, 348, 4), dtype=np.uint8)
    boss[0:116, 0:116] = boss_front
    boss[0:116, 116:232] = boss_side

    cell_sp_dn = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    spear_l = spear_im.transpose(Image.FLIP_LEFT_RIGHT)
    cell_sp_dn.alpha_composite(spear_l, (max(2, 54 - spear_l.width), max(2, 62 - spear_l.height)))
    cell_sp_dn.alpha_composite(nalu_est_im.crop((0, 0, 116, 116)), (0, 0))
    boss[0:116, 232:348] = np.array(cell_sp_dn, dtype=np.uint8)

    return {
        FN_POSE: _png_bytes(pose),
        FN_BOSS: _png_bytes(boss),
        FN_HIT: hits,
        FN_HEAL: heal,
    }


# ---------------------------------------------------------------------------
# Multi-chunk document merger
# ---------------------------------------------------------------------------

def merge_chunk_specs(
    chunks: list[dict[str, Any]],
    extra_resources: list[dict[str, Any]],
    extra_files: dict[str, bytes],
    tellers: dict[int, str],
) -> dict[str, Any]:
    compiled = []
    for ch in chunks:
        spec = dict(ch["spec"])
        spec["tellers"] = tellers
        if extra_resources:
            spec["extra_resources"] = extra_resources
        _, txt_b, tel_b, doc = ebc.compile_scene_spec(spec)
        compiled.append((ch, txt_b, tel_b, doc))

    base_doc = compiled[0][3]
    tel_bytes = compiled[0][2]
    start_map = int(base_doc["start_map"])
    start_x = int(base_doc["start_x"])
    start_y = int(base_doc["start_y"])
    start_dir = int(base_doc["start_dir"])

    directors_by_mid: dict[int, list[dict[str, Any]]] = {}
    actors_by_mid: dict[int, dict[int, dict[str, Any]]] = {}

    for ch, _, _, doc in compiled:
        mid = int(ch["spec"]["map_id"])
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
        director = tm["events"][0]
        director["event_id"] = int(ch.get("director_eid", 200000))
        if ch.get("switch") is not None:
            sw_id, sw_en = ch["switch"]
            director["pages"][0]["switches"] = [{"switch_id": int(sw_id), "enable": int(sw_en)}]
        if ch.get("strip_end_scene", False):
            director["pages"][0]["script"] = [c for c in director["pages"][0]["script"] if c["op"] != "end_scene"]
        directors_by_mid.setdefault(mid, []).append(director)
        amap = actors_by_mid.setdefault(mid, {})
        for ev in tm["events"][1:]:
            eid = int(ev["event_id"])
            if eid not in amap:
                amap[eid] = ev

    merged_maps = []
    for m in base_doc["maps"]:
        mid = m["map_id"]
        dirs = directors_by_mid.get(mid, [])
        dirs.sort(key=lambda d: int(d["event_id"]))
        acts = [actors_by_mid[mid][k] for k in sorted(actors_by_mid.get(mid, {}))]
        merged_maps.append({
            "map_id": mid,
            "width": m["width"],
            "height": event_height(mid, m["height"]),
            "events": dirs + acts,
        })

    all_lines: list[str] = []
    for _, txt_b, _, _ in compiled:
        all_lines.extend(ln for ln in txt_b.decode("utf-8").split("\r\n") if ln)

    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": start_map,
        "start_x": start_x,
        "start_y": start_y,
        "start_dir": start_dir,
        "extra_resources": extra_resources,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
        "extra_files": extra_files,
    }


# ---------------------------------------------------------------------------
# Scene 1: 397910501 — 목표물의 세력권으로 (sm04 aldore_lab_pod_room, 5 dlgs)
# ---------------------------------------------------------------------------

def build_397910501(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 850)},  # constant cam (matches EN video 830..863s, zero pan drift)
        "bgm": BGM_BOG1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
        "letterbox": False,
        "actors": [
            _npc("ryuka", 200001, NPC_RYUKA, _p58(550, 725), "down"),
            _npc("sol1", 200002, NPC_ALDORE, _p58(340, 710), "up"),
            _npc("sol2", 200003, NPC_ALDORE, _p58(340, 844), "up"),
            _npc("sol3", 200004, NPC_ALDORE, _p58(607, 544), "down"),
            _npc("sol4", 200005, NPC_ALDORE, _p58(578, 1120), "down"),
            _npc("sol5", 200011, NPC_ALDORE, _p58(519, 1318), "up"),
            # EN 845 s. These remain on the tables after the soldiers leave.
            _obj("dish", 200006, 1, (522, 622), (58, 58), PROP_DISH, layer=1, scale=100),
            _obj("cup", 200007, 1, (492, 635), (58, 58), PROP_CUP, layer=1, scale=100),
            _obj("cup_back", 200008, 1, (555, 571), (58, 58), PROP_CUP, layer=1, scale=68),
            _obj("dish_left", 200009, 1, (451, 920), (58, 58), PROP_DISH, layer=1, scale=100),
            _obj("dish_right", 200010, 1, (599, 918), (58, 58), PROP_DISH, layer=1, scale=100),
            _obj("meal_far", 200012, 1, (551, 1150), (58, 58), PROP_DISH, layer=1, scale=100),
            _obj("meal_near", 200013, 1, (492, 1208), (58, 58), PROP_DISH, layer=1, scale=100),
            _obj("cup_far", 200014, 1, (591, 1169), (58, 58), PROP_CUP, layer=1, scale=68),
            _obj("cup_near", 200015, 1, (467, 1219), (58, 58), PROP_CUP, layer=1, scale=68),
        ],
        "steps": [
            # EN 830–837 s. Two soldiers turn west at the end of the aisle.
            # Only the diner at the upper table follows them. The other two
            # stay at the bottom table behind the dialogue panel.
            {"parallel": [
                {"move": "sol1", "to_pos": _p58(93, 525), "speed": 20},
                {"move": "sol2", "to_pos": _p58(177, 525), "speed": 20},
                {"wait": 142},
                {"move": "sol3", "to_pos": _p58(607, 525), "speed": 16},
            ]},
            {"hide": "sol1"},
            {"hide": "sol2"},
            {"move": "sol3", "to_pos": _p58(172, 525), "speed": 20, "sync": False},
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210001"),
            {"hide": "sol3", "sync": True},
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            # He backs away from the plate during line 3, then looks west.
            {"parallel": [
                _say(dm, "210003"),
                {"move": "ryuka", "to_pos": (495, 683), "speed": 10, "face_dir": False},
                {"wait": 49},
                {"dir": "ryuka", "facing": "left"},
            ]},
            {"wait": 12},
            _say(dm, "210004"),
            {"wait": 16},
            # EN 853.3..857.4: the music dies under the last line.
            # Ryuka walks out of the canteen in silence.
            {"bgm_fadeout": 240},
            _say(dm, "210005"),
            {"wait": 14},
            # EN 862..868: go around the west end of the table and
            # through the same north aisle used by the soldiers.
            {"letterbox": False},
            {"move": "ryuka", "to_pos": (286, 683), "speed": 15},
            {"move": "ryuka", "to_pos": (286, 467), "speed": 16},
            {"move": "ryuka", "to_pos": (128, 467), "speed": 19},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [{"id": 1, "name": FN_POSE}],
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 2: 397910502 — 류카의 망설임 (sm12 -> sm13 -> sm12, 19 dlgs)
# ---------------------------------------------------------------------------

def build_397910502(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Part 1: sm12 cliff confrontation (d1..d9) -> white flashback fade to sm13
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 796)},
        "bgm": BGM_TOWER1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": None,
        "letterbox": False,
        "actors": [
            _npc("ryuka", 200001, NPC_RYUKA, _p58(550, 290), "down", visible=False),
            _npc("nalu_est", 200002, NPC_NALU_EST, _p116(550, 1390), "up", size=(116, 116), visible=False),
            _obj("nalu_sp", 200003, 1, _p116(550, 742), (116, 116), POSE_NALU_SPEAR_UP, visible=False),
            _obj("ryuka_swd", 200004, 1, _p116(550, 560), (116, 116), POSE_RYUKA_SWD, visible=False),
        ],
        "steps": [
            # Empty cliff beat (869.5..871.8s), then Nalu & Est walk up from bottom (872..875s)
            {"wait": 45},
            {"show": "nalu_est", "sync": True},
            {"move": "nalu_est", "to_pos": _p116(550, 742), "speed": 18},
            {"wait": 12},
            # Ryuka enters from top cliff path (877..880s)
            {"show": "ryuka", "sync": True},
            {"move": "ryuka", "to_pos": _p58(550, 500), "speed": 18},
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210001"),
            # d2: Ryuka steps down closer (500 -> 560) realizing the rider is a girl
            {"move": "ryuka", "to_pos": _p58(550, 560), "speed": 14},
            {"wait": 8},
            _say(dm, "210002"),
            # d3 (889.9s): Brief beat then Est growls & Nalu readies her purple lightning spear!
            {"wait": 36},
            {"parallel": [
                {"hide": "nalu_est"},
                {"show": "nalu_sp"},
            ]},
            {"shake": {"power": 2, "speed": 4, "duration": 1}},
            {"wait": 10},
            {"shake": "stop"},
            {"move": "ryuka", "to_pos": (496, 563), "speed": 20, "face_dir": False},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # Hold on sm12 + impact shake before white flashback transition to sm13 (917.5..919.5s)
            {"wait": 45},
            {"shake": {"power": 3, "speed": 5, "duration": 1}},
            {"wait": 12},
            {"shake": "stop"},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 20},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_502, "enable": 1}},
            _move_map_cmd(13, 9, 13, ebc.DIR_DOWN),
        ],
    }

    # Part 2: sm13 flashback in Aldore barracks/prison room (d10..d15)
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 796)},
        "bgm": BGM_DESERTED,
        "bgm_fade": 30,
        "fade_in": {"rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 15},
        "fade_out": None,
        "letterbox": True,
        "actors": [
            _npc("ryuka", 200001, NPC_RYUKA, _p58(462, 608), "right"),
            _npc("friend", 200002, NPC_RYUKA_FRIEND, _p58(634, 608), "left"),
        ],
        "steps": [
            {"wait": 14},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            # Friend steps closer pleadingly (634 -> 548)
            {"move": "friend", "to_pos": _p58(548, 608), "speed": 14},
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 10},
            # Ryuka turns DOWN brooding during d13 & d14 (verified JP=down [0.92])
            {"dir": "ryuka", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            {"dir": "ryuka", "facing": "right", "sync": True},
            _say(dm, "210015"),
            # His friend looks down only after Ryuka has walked away.
            {"parallel": [
                {"move": "ryuka", "to_pos": (408, 797), "speed": 22},
                {"wait": 29},
                {"dir": "friend", "facing": "down"},
            ]},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 20},
            {"letterbox": False},
            _move_map_cmd(12, 9, 13, ebc.DIR_DOWN),
        ],
    }

    # Part 3: sm12 return from flashback (d16..d19), Ryuka draws glowing lightning sword
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 796)},
        "bgm": BGM_TOWER1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
        "letterbox": True,
        "actors": [
            _npc("ryuka", 200001, NPC_RYUKA, _p58(550, 560), "down"),
            _npc("nalu_est", 200002, NPC_NALU_EST, _p116(550, 742), "up", size=(116, 116), visible=False),
            _obj("nalu_sp", 200003, 1, _p116(550, 742), (116, 116), POSE_NALU_SPEAR_UP, visible=True),
            _obj("ryuka_swd", 200004, 1, _p116(550, 560), (116, 116), POSE_RYUKA_SWD, visible=False),
        ],
        "steps": [
            {"parallel": [
                {"show": "ryuka"},
                {"move": "ryuka", "to_pos": _p58(550, 560), "speed": 255},
                {"hide": "nalu_est"},
                {"show": "nalu_sp"},
            ]},
            {"dir": "ryuka", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            # EN 971.067..972.433: only the sword lights up, at 971.400.
            {"wait": 20},
            {"parallel": [
                {"hide": "ryuka"},
                {"show": "ryuka_swd"},
            ]},
            {"wait": 61},
            _say(dm, "210018"),
            # d19 (976.8s): Est & Nalu lunge slightly forward with roar!
            {"move": "nalu_sp", "to_pos": _p116(550, 706), "speed": 22, "face_dir": False},
            {"shake": {"power": 3, "speed": 4, "duration": 1}},
            {"wait": 10},
            {"shake": "stop"},
            _say(dm, "210019"),
            {"wait": 16},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_502, "enable": 0}},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "switch": (SWITCH_502, 0), "strip_end_scene": True},
            {"spec": p2, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p3, "director_eid": 200005, "switch": (SWITCH_502, 1), "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 3: 397910503 — 굳건한 의지 (sm14 canyon_rocky_summit, 24 dlgs)
# ---------------------------------------------------------------------------

def build_397910503(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        # The summit overlay uses the map's west and south margins.
        "camera": {"pos": (486, 819)},
        "bgm": BGM_CAVE1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
        "letterbox": True,
        "actors": [
            _npc("ryuka", 200001, NPC_RYUKA, _p58(555, 555), "down"),
            _npc("nalu_est", 200002, NPC_NALU_EST, _p116(484, 823), "up", size=(116, 116)),
            # Already standing on the path as the eastward pan reaches them.
            _npc("shinju", 200003, NPC_SHINJU, _p58(982, 293), "down"),
            _npc("pecciotta", 200004, NPC_PECCIOTTA, _p58(1100, 293), "down"),
        ],
        "steps": [
            {"wait": 12},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            # Gap d13->d14 (1045..1046.6s): Ryuka reacts with exclamation emote!
            {"emote": "ryuka", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210014"),
            # d15 (1050.9s): Ryuka steps closer, concedes, then walks past Nalu&Est and exits south
            {"move": "ryuka", "to_pos": _p58(555, 625), "speed": 14},
            {"wait": 8},
            _say(dm, "210015"),
            # Keep Nalu&Est facing UP as Ryuka steps right (1056s), then RIGHT as Ryuka passes (1058.8s)
            {"move": "ryuka", "to_pos": _p58(662, 625), "speed": 16},
            {"move": "ryuka", "to_pos": _p58(662, 740), "speed": 16},
            {"parallel": [
                {"move": "ryuka", "to_pos": _p58(662, 850), "speed": 16},
                {"dir": "nalu_est", "facing": "right"},
            ]},
            {"parallel": [
                {"move": "ryuka", "to_pos": _p58(662, 1363), "speed": 22},
                {"dir": "nalu_est", "facing": "down"},
            ]},
            {"hide": "ryuka", "sync": True},
            {"wait": 12},
            _say(dm, "210016"),
            {"wait": 12},
            # EN 1067.9..1072.75 east, then north until 1074.83. A single
            # two-axis command climbs first and exposes the unused north wall.
            {"camera": {"to_pos": (1071, 819), "speed": 20}},
            {"camera": {"to_pos": (1071, 568), "speed": 20}},
            {"wait": 12},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            {"dir": "shinju", "facing": "right", "sync": True},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 10},
            {"emote": "pecciotta", "kind": "sweat", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 18},
            _say(dm, "210022"),
            {"wait": 8},
            {"dir": "shinju", "facing": "down", "sync": True},
            _say(dm, "210023"),
            {"wait": 10},
            _say(dm, "210024"),
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 4: 397910601 — 충고 (sm06 aldore_lab_console_room, 12 dlgs)
# ---------------------------------------------------------------------------

def build_397910601(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 800)},
        "bgm": BGM_MACHINE1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
        "letterbox": False,
        "actors": [
            _npc("cmd", 200001, NPC_COMMANDER, _p58(550, 430), "down"),
            _npc("cmd_stomp", 200002, NPC_CMD_STOMP, _p58(625, 810), "down", visible=False, anime_setting=1),
            _npc("soldier", 200003, NPC_ALDORE, _p58(550, 620), "up"),
            _npc("ryuka", 200004, NPC_RYUKA, _p58(550, 1340), "up", visible=False),
            _obj("cmd_bow", 200005, 1, (589, 768), (58, 58), POSE_CMD_BOW, visible=False, scale=159),
        ],
        "steps": [
            # Hold at cam_y=800 while Ryuka enters from bottom (1113..1117.5s)
            {"wait": 90},
            {"show": "ryuka", "sync": True},
            {"move": "ryuka", "to_pos": _p58(550, 825), "speed": 20},
            # Camera pans DOWN (+88w -> 888) as Commander rushes around right edge of desk to meet Ryuka!
            {"letterbox": True},
            {"parallel": [
                {"camera": {"to_pos": (550, 888), "speed": 18}},
                {"move": "ryuka", "to_pos": _p58(535, 825), "speed": 16},
                {"move": "soldier", "to_pos": _p58(490, 680), "speed": 16},
                {"move": "cmd", "to_pos": _p58(745, 430), "speed": 28},
            ]},
            {"dir": "soldier", "facing": "down", "sync": True},
            # EN 1117..1119: the commander is already speaking while
            # coming around the desk. The two meet on the south side.
            {"parallel": [
                _say(dm, "210001"),
                {"move": "cmd", "to_pos": _p58(745, 807), "speed": 51},
                {"wait": 76},
                {"move": "cmd", "to_pos": _p58(625, 810), "speed": 47},
                {"wait": 28},
                {"dir": "ryuka", "facing": "right"},
            ]},
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 10},
            {"swap_pose": ("cmd", "cmd_bow")},
            _say(dm, "210006"),
            # First the anger bubble over the bowed pose, then the
            # stomping pose. He faces Ryuka again during his outburst.
            {"emote": "cmd_bow", "kind": "anger", "frames": 81, "offset_y": 12},
            {"swap_pose": ("cmd_bow", "cmd_stomp")},
            {"shake": {"power": 3, "speed": 5, "duration": 1}},
            {"wait": 12},
            {"shake": "stop"},
            {"parallel": [
                _say(dm, "210007"),
                {"wait": 74},
                {"swap_pose": ("cmd_stomp", "cmd")},
                {"dir": "cmd", "facing": "left"},
            ]},
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            # Commander storms up to Aldore soldier (1160..1163s)
            {"move": "cmd", "to_pos": _p58(565, 680), "speed": 20},
            {"parallel": [
                {"dir": "cmd", "facing": "left"},
                {"dir": "soldier", "facing": "right"},
            ]},
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            # Leave at least a full tile between the soldier and Ryuka
            # before their paths cross. He exits under the dialogue panel.
            {"wait": 45},
            {"move": "soldier", "to_pos": (406, 1007), "axis_order": 1, "speed": 57},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [{"id": 1, "name": FN_POSE}],
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 397910602 — 분대장의 오기 (sm15 dusk_ruins_plateau, 8 dlgs)
# ---------------------------------------------------------------------------

def build_397910602(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_BOSS}, {"id": 2, "name": FN_POSE}]

    # Eight guards around the commander, plus his two men in the rear.
    formation = [
        ("s01", 200003, (374, 657)),
        ("s02", 200004, (725, 657)),
        ("s03", 200005, (491, 686)),
        ("s04", 200006, (608, 686)),
        ("s05", 200007, (403, 716)),
        ("s06", 200008, (696, 716)),
        ("s07", 200009, (344, 774)),
        ("s10", 200012, (754, 774)),
        ("s11", 200013, (462, 980)),  # Unremarkable Aldore Soldier
        ("s12", 200014, (637, 980)),  # Lethargic Aldore Soldier
    ]

    actors = [
        _npc("cmd", 200001, NPC_COMMANDER, _p58(549, 1009), "up"),
        _npc("nalu_est", 200002, NPC_NALU_EST, (441, 8), "down", size=(116, 116), visible=False),
        *[_npc(nm, eid, NPC_ALDORE, _p58(x, y - 58 if eid <= 200012 else 803), "up")
          for nm, eid, (x, y) in formation],
        _npc("scout", 200015, NPC_ALDORE, _p58(607, 391), "down"),
        _obj("nalu_sp_dn", 200016, 1, (441, 334), (116, 116), POSE_NALU_SPEAR_DN, visible=False),
        # EN 1176-1181 s. Three soldiers are already down when the scout falls.
        _obj("ko_left", 200017, 2, (409, 134), (58, 58), POSE_CAVE_KO, layer=1),
        _obj("ko_right", 200018, 2, (609, 194), (58, 58), POSE_CAVE_KO, layer=1, revers=1),
        _obj("ko_mid", 200019, 2, (409, 312), (58, 58), POSE_CAVE_KO, layer=1),
        _obj("scout_down", 200020, 2, (572, 421), (58, 58), POSE_CAVE_KO, visible=False, layer=1, revers=1),
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 15,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 600)},  # cave mouth, EN 1176 s
        "bgm": BGM_TOWER1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
        "letterbox": False,
        "actors": actors,
        "steps": [
            {"parallel": [
                {"move": "scout", "to_pos": _p58(607, 459), "speed": 18},
                *[{"move": nm, "to_pos": _p58(x, y), "speed": 18}
                  for nm, eid, (x, y) in formation if eid <= 200012],
            ]},
            {"swap_pose": ("scout", "scout_down")},
            {"show": "nalu_est", "sync": True},
            {"move": "nalu_est", "to_pos": (441, 150), "speed": 20},
            {"parallel": [
                {"emote": "s11", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
                {"emote": "s12", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 24},
            # The two men leave the front ranks and join the commander,
            # so their earlier places must be empty by the first line.
            {"letterbox": True},
            {"parallel": [
                {"camera": {"to_pos": (550, 950), "speed": 20}},
                {"move": "s11", "to_pos": _p58(462, 980), "speed": 18},
                {"move": "s12", "to_pos": _p58(637, 980), "speed": 18},
            ]},
            {"dir": "s12", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210001"),
            # 1191.2s (gap d1->d2): Commander reacts with exclamation emote; s12 glances left!
            {"emote": "cmd", "kind": "exclamation", "frames": 30, "offset_x": 0, "offset_y": -10},
            {"dir": "s12", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            # d4 (1201.8s): Commander marches UP into the middle of the formation; flanking soldiers turn inward!
            {"move": "cmd", "to_pos": _p58(549, 774), "speed": 18},
            {"parallel": [
                {"dir": "s02", "facing": "left"},
                {"dir": "s04", "facing": "left"},
                {"dir": "s06", "facing": "left"},
                {"dir": "s10", "facing": "left"},
                {"dir": "s12", "facing": "left"},
                {"dir": "s01", "facing": "right"},
                {"dir": "s03", "facing": "right"},
                {"dir": "s05", "facing": "right"},
            ]},
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            {"emote": "s12", "kind": "sweat", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            # 1207.9s (d5): Commander snaps with anger emote!
            {"emote": "cmd", "kind": "anger", "frames": 36, "offset_x": 0, "offset_y": -10},
            _say(dm, "210005"),
            # d6 (1212.5s): Commander retreats to the rear!
            {"move": "cmd", "to_pos": _p58(549, 980), "speed": 22},
            {"dir": "cmd", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            # EN 1218.7..1221.4. Both rear soldiers react to the order
            # during line 7 and return to their places ahead of the commander.
            {"parallel": [
                _say(dm, "210007"),
                {"wait": 15},
                {"emote": "s11", "kind": "silence", "frames": 68, "offset_y": 12},
                {"emote": "s12", "kind": "silence", "frames": 68, "offset_y": 12},
                {"wait": 82},
                *[{"dir": nm, "facing": "up"} for nm, _, _ in formation],
                {"move": "s11", "to_pos": _p58(462, 803), "speed": 25},
                {"move": "s12", "to_pos": _p58(637, 803), "speed": 25},
            ]},
            # Return to the entrance as Nalu and Est approach the fallen scout.
            {"parallel": [
                {"camera": {"to_pos": (550, 800), "speed": 22}},
                {"move": "nalu_est", "to_pos": (441, 334), "speed": 15},
            ]},
            {"wait": 8},
            _say(dm, "210008"),
            # EN 1231.067..1233.33. The panel retracts before the spear
            # appears at 1231.733, exposing the commander behind the ranks.
            {"letterbox": False},
            {"wait": 40},
            {"parallel": [
                {"hide": "nalu_est"},
                {"show": "nalu_sp_dn"},
            ]},
            {"wait": 95},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_BOSS: assets[FN_BOSS], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 6: 397910603 — 붙잡힌 소녀 (sm16 barren_mountain_ridge, 20 dlgs)
# ---------------------------------------------------------------------------

def build_397910603(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 16,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 885)},  # clamped inside sm16 nonblack_y=[232..1453] (tl_y=317, bot=1453 -> ZERO black strip!)
        "bgm": BGM_ASHES1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
        "letterbox": False,
        "actors": [
            _obj("est_down", 200001, 1, _p116(548, 550), (116, 116), POSE_EST_DOWN, visible=True),
            _obj("nalu_down", 200002, 1, _p116(554, 715), (116, 116), POSE_NALU_DOWN, visible=True),
            _npc("cmd", 200003, NPC_COMMANDER, _p58(548, 1004), "up"),
            # Flanking carrier pair beside Nalu
            _npc("sol_l", 200004, NPC_ALDORE, _p58(412, 742), "right"),
            _npc("sol_r", 200005, NPC_ALDORE, _p58(694, 742), "left"),
            # Lower 6-soldier squad
            _npc("sol1", 200006, NPC_ALDORE, _p58(370, 918), "up"),
            _npc("sol2", 200007, NPC_ALDORE, _p58(720, 918), "up"),
            _npc("sol3", 200008, NPC_ALDORE, _p58(429, 977), "up"),
            _npc("sol4", 200009, NPC_ALDORE, _p58(664, 976), "up"),
            # Remaining 2 soldiers (Lethargic & Unremarkable)
            _npc("sol_leth", 200010, NPC_ALDORE, _p58(489, 1020), "up"),
            _npc("sol_unrm", 200011, NPC_ALDORE, _p58(606, 1020), "up"),
            # Late arrivals: Ryuka, Pecciotta, Shinju
            _npc("ryuka", 200012, NPC_RYUKA, _p58(167, 830), "right", visible=False),
            _npc("pecciotta", 200013, NPC_PECCIOTTA, _p58(934, 795), "left", visible=False),
            _npc("shinju", 200014, NPC_SHINJU, _p58(936, 853), "left", visible=False),
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            {"parallel": [
                {"camera": {"to_pos": (550, 914), "speed": 14}},
                {"move": "cmd", "to_pos": _p58(548, 940), "speed": 14},
            ]},
            {"wait": 8},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            # 1245.2s (gap d2->d3): Commander pops anger emote & turns right!
            {"emote": "cmd", "kind": "anger", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"dir": "cmd", "facing": "right", "sync": True},
            {"wait": 18},
            _say(dm, "210003"),
            # 1250s (d4): Commander turns up & pops exclamation emote!
            {"dir": "cmd", "facing": "up", "sync": True},
            {"emote": "cmd", "kind": "exclamation", "frames": 30, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dm, "210004"),
            # d5 (1255s): Commander steps up toward Nalu and turns down bragging
            {"move": "cmd", "to_pos": _p58(548, 858), "speed": 16},
            {"dir": "cmd", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210005"),
            # 1260.2s (d6): Commander pops musical note emote!
            {"emote": "cmd", "kind": "note", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dm, "210006"),
            # EN 1263–1275 s. The commander leaves first. The two rows
            # follow west, above the two soldiers who remain with Est.
            {"parallel": [
                {"move": "cmd", "to_pos": _p58(127, 858), "speed": 20},
                {"wait": 88},
                {"move": "sol1", "to_pos": _p58(157, 918), "speed": 20},
                {"move": "sol2", "to_pos": _p58(75, 918), "speed": 20},
                {"move": "sol3", "to_pos": _p58(162, 977), "speed": 20},
                {"move": "sol4", "to_pos": _p58(82, 976), "speed": 20},
                {"wait": 30},
                {"move": "sol_l", "to_pos": _p58(516, 694), "speed": 16},
                {"move": "sol_r", "to_pos": _p58(592, 694), "speed": 16},
            ]},
            # The escorts carry Nalu south and then west as one group.
            # Match both leg lengths, including the 116 px prone sprite.
            {"parallel": [
                {"hide": "cmd"},
                {"hide": "sol1"},
                {"hide": "sol2"},
                {"hide": "sol3"},
                {"hide": "sol4"},
                {"move": "sol_l", "to_pos": _p58(82, 838), "speed": 16},
                {"move": "nalu_down", "to_pos": _p116(120, 838), "speed": 16, "face_dir": False, "animate": False},
                {"move": "sol_r", "to_pos": _p58(158, 838), "speed": 16},
            ]},
            {"parallel": [
                {"move": "sol_leth", "to_pos": _p58(490, 920), "speed": 16},
                {"move": "sol_unrm", "to_pos": _p58(606, 980), "speed": 16},
            ]},
            {"parallel": [
                {"hide": "sol_l"},
                {"hide": "nalu_down"},
                {"hide": "sol_r"},
            ]},
            {"dir": "sol_unrm", "facing": "left", "sync": True},
            {"wait": 8},
            {"parallel": [
                _say(dm, "210007"),
                {"move": "sol_leth", "to_pos": _p58(490, 630), "speed": 18},
            ]},
            {"wait": 8},
            _say(dm, "210008"),
            # d9 (1283.1s): Est growls! Exclamation emote over Lethargic soldier!
            {"emote": "sol_leth", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            _say(dm, "210009"),
            # d10 (1284.9s): Soldier scrambles backward down to his buddy!
            {"move": "sol_leth", "to_pos": _p58(489, 865), "speed": 26, "face_dir": False},
            {"move": "sol_unrm", "to_pos": _p58(606, 895), "speed": 16},
            {"dir": "sol_unrm", "facing": "left", "sync": True},
            {"wait": 6},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            # EN 1299..1303: the right guard leaves first. They turn
            # west at different heights before the camera returns to Est.
            {"parallel": [
                {"move": "sol_unrm", "to_pos": (95, 949), "speed": 23},
                {"wait": 64},
                {"move": "sol_leth", "to_pos": (106, 890), "speed": 23},
            ]},
            {"parallel": [
                {"hide": "sol_leth"},
                {"hide": "sol_unrm"},
                {"camera": {"to_pos": (550, 796), "speed": 16}},
            ]},
            {"wait": 12},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            # Gap d15->d16 (1315..1318s): Ryuka walks in from left slope (1315.5s -> 1330.5s)!
            {"show": "ryuka", "sync": True},
            {"move": "ryuka", "to_pos": _p58(550, 830), "speed": 18},
            {"dir": "ryuka", "facing": "up", "sync": True},
            {"wait": 8},
            {"parallel": [
                _say(dm, "210016"),
                {"wait": 80},
                {"move": "ryuka", "to_pos": _p58(550, 653), "speed": 16},
            ]},
            {"wait": 8},
            # EN 1322.9..1325.9: leave the end of Ryuka's apology
            # quiet before the new cue for the two arrivals.
            {"bgm_fadeout": 180},
            _say(dm, "210017"),
            # Gap d17->d18 (1328..1332s): BGM switches to 400318; Pecciotta & Shinju walk in from bottom-right!
            {"bgm": BGM_BARREN1, "fade": 180},
            {"parallel": [
                # A full tile separates their lanes. Pecciotta is already
                # ahead when Shinju appears, and both turn north during d18.
                {"show": "pecciotta"},
                {"move": "pecciotta", "to_pos": _p58(494, 795), "speed": 23},
                {"wait": 66},
                {"show": "shinju"},
                {"move": "shinju", "to_pos": _p58(610, 853), "speed": 21},
                {"wait": 65},
                _say(dm, "210018"),
                {"wait": 63},
                {"dir": "pecciotta", "facing": "up"},
                {"dir": "ryuka", "facing": "down"},
                {"wait": 35},
                {"dir": "shinju", "facing": "up"},
            ]},
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 7: 397910701 — 쿠알 라이더의 습격 (sm17 -> sm18, 17 dlgs)
# ---------------------------------------------------------------------------

def _gun_burst(rounds: int):
    # Five ticks per shot. Hold the last shot for the same interval so that
    # the wait consumed by a volley is exactly 5 * rounds.
    for _ in range(rounds):
        yield {"se": SE_MACHINEGUN}
        yield {"wait": 5}


def build_397910701(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_HIT}]

    # Part 1: sm17 Aldore command center (d1..d15)
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 796)},
        "bgm": BGM_MACHINE1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": None,
        "letterbox": True,
        "actors": [
            # Starts at left of desk (1352.0s) and paces right to center behind desk
            _npc("cmd", 200001, NPC_COMMANDER, _p58(435, 628), "right"),
            _npc("cmd_stomp", 200002, NPC_CMD_STOMP, _p58(547, 628), "down", visible=False, anime_setting=1),
            _npc("soldier", 200003, NPC_ALDORE, _p58(547, 1340), "up", visible=False),
        ],
        "steps": [
            {"wait": 16},
            _say(dm, "210001"),
            # Commander paces across behind desk to center console
            {"move": "cmd", "to_pos": _p58(547, 628), "speed": 16},
            {"dir": "cmd", "facing": "up", "sync": True},
            {"wait": 6},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            # 1374.8s (gap d5->d6): Commander pops sweat/idea emote!
            {"emote": "cmd", "kind": "sweat", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 18},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            # 1399.5s: Aldore soldier bursts in from bottom right before d10->d11!
            {"show": "soldier", "sync": True},
            {"move": "soldier", "to_pos": _p58(547, 865), "speed": 28},
            {"wait": 6},
            _say(dm, "210010"),
            {"wait": 6},
            _say(dm, "210011"),
            # Anger emote -> Commander spins around stomping in rage! (1406.9..1409.4s)
            {"emote": "cmd", "kind": "anger", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 18},
            {"parallel": [
                {"hide": "cmd"},
                {"show": "cmd_stomp"},
            ]},
            {"shake": {"power": 3, "speed": 5, "duration": 1}},
            {"wait": 10},
            {"shake": "stop"},
            _say(dm, "210012"),
            {"parallel": [
                {"hide": "cmd_stomp"},
                {"show": "cmd"},
            ]},
            {"dir": "cmd", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210013"),
            # Panic sweat emote as HQ interrogates him! (1423.8s)
            {"emote": "cmd", "kind": "panic_sweat", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            _say(dm, "210014"),
            {"dir": "cmd", "facing": "down", "sync": True},
            {"move": "soldier", "to_pos": _p58(547, 830), "speed": 14},
            {"wait": 6},
            _say(dm, "210015"),
            {"wait": 36},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 15},
            {"letterbox": False},
            _move_map_cmd(18, 9, 15, ebc.DIR_DOWN),
        ],
    }

    # Part 2: sm18 facility outer gate chaos — Shinju riding Est knocks out Aldore rifle squad! (d16..d17)
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 18,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 15),
        "start_dir": "down",
        "camera": {"pos": (550, 976)},  # pans DOWN 976 -> 1076 matching 1440.5..1442s!
        "bgm": BGM_FORTRESS1,
        "bgm_fade": 20,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
        "letterbox": False,
        "actors": [
            # Rear 3 standing Aldore soldiers (flee up into gate at post-dlg)
            _npc("rear_l", 200001, NPC_ALDORE, _p58(399, 850), "down"),
            _npc("rear_c", 200002, NPC_ALDORE, _p58(537, 793), "down"),
            _npc("rear_r", 200003, NPC_ALDORE, _p58(692, 850), "down"),
            # The surviving riflemen turn to follow the first charge.
            _obj("gun1", 200004, 1, _p116(452, 925), (116, 116), POSE_ALDORE_GUN),
            _obj("gun2", 200005, 1, _p116(637, 1025), (116, 116), POSE_ALDORE_GUN),
            _obj("gun3", 200006, 1, _p116(510, 1048), (116, 116), POSE_ALDORE_GUN),
            _obj("ko1", 200007, 1, _p116(441, 965), (116, 116), POSE_ALDORE_KO, visible=False),
            _obj("ko2", 200008, 1, (566, 866), (116, 116), POSE_ALDORE_KO, visible=False, revers=1),
            _obj("ko3", 200009, 1, (296, 940), (116, 116), POSE_ALDORE_KO, visible=False),
            dict(_obj("shinju_est", 200010, 1, _p116(110, 931), (116, 116), POSE_SHINJU_EST,
                      visible=False, layer=3, allow_dir_row=True),
                 anime_setting=0, anime_pattern=4, anime_frame=8),
            _npc("retreat", 200011, NPC_ALDORE, _p58(510, 1048), "left", visible=False),
            _obj("gun2_right", 200012, 1, (527, 874), (116, 116), POSE_ALDORE_GUN, visible=False, revers=1),
            _obj("gun3_right", 200013, 1, _p116(510, 1048), (116, 116), POSE_ALDORE_GUN, visible=False, revers=1),
            # 402px source viewport, camera origin (230, 508). Behind the rider.
            _obj("hit1", 200014, 2, (289, 846), image_xy=(0, 0), visible=False, layer=1, scale=159),
            _obj("hit2", 200015, 2, (392, 960), image_xy=(116, 0), visible=False, layer=1, scale=159),
        ],
        "steps": [
            # The dialogue panel spans the entire gate shot, including both fades.
            {"letterbox": True},
            {"fade": "in", "speed": 3, "layer": 3, "hold": 12},
            # 1438.8..1441.5s: Impact shake & pan down from 976 -> 1076!
            {"shake": {"power": 3, "speed": 5, "duration": 1}},
            {"camera": {"to_pos": (550, 1076), "speed": 18}},
            {"shake": "stop"},
            {"wait": 8},
            # Each line, crossing and impact share one sync group. Waits
            # advance the action even if the player holds the dialogue.
            # EN 1441.00 -> 1444.60: 216 ticks, 62 of them riding east.
            {"parallel": [
                _say(dm, "210016"),
                # EN 1442.40..1442.92. Preserve the 154 ticks before entry.
                {"wait": 84}, *_gun_burst(7), {"wait": 35},
                {"show": "shinju_est"},
                {"move": "shinju_est", "to_pos": _p116(992, 931), "speed": 62, "face_dir": False},
                {"wait": 62},
                {"swap_pose": ("gun1", "ko1")},
                {"se": SE_IMPACT},
                {"show": "hit1"},
                {"wait": 4},
                {"hide": "hit1"},
                {"wait": 48},
                {"swap_pose": ("gun2", "gun2_right")},
                {"swap_pose": ("gun3", "gun3_right")},
            ]},
            {"hide": "shinju_est", "sync": True},
            # Object direction selects an atlas row. Row 1 (up) contains
            # Est running left, row 0 (down) contains Est running right.
            {"teleport": "shinju_est", "to_pos": _p116(992, 1065)},
            {"dir": "shinju_est", "facing": "up", "sync": True},
            # EN 1447.33 -> 1449.07: the lower rifleman runs left first.
            {"parallel": [
                _say(dm, "210017"),
                {"swap_pose": ("gun3_right", "retreat")},
                {"move": "retreat", "to_pos": _p58(421, 1048), "speed": 9},
                {"wait": 28},
                {"show": "shinju_est"},
                {"move": "shinju_est", "to_pos": _p116(110, 1065), "speed": 62, "face_dir": False},
                {"wait": 76},
                {"swap_pose": ("retreat", "ko3")},
                {"se": SE_IMPACT},
                {"show": "hit2"},
                {"wait": 4},
                {"hide": "hit2"},
                {"wait": 21},
                {"swap_pose": ("gun2_right", "gun2")},
            ]},
            {"hide": "shinju_est", "sync": True},
            # Last pass after d17. No full-screen flash at 1453.57 s.
            {"teleport": "shinju_est", "to_pos": _p116(110, 1003)},
            {"dir": "shinju_est", "facing": "down", "sync": True},
            # Second burst, EN 1452.29..1452.71. Still 46 ticks to entry.
            {"wait": 10}, *_gun_burst(6), {"wait": 6},
            {"show": "shinju_est", "sync": True},
            {"parallel": [
                {"move": "shinju_est", "to_pos": _p116(992, 1003), "speed": 78, "face_dir": False},
                {"wait": 60},
                {"swap_pose": ("gun2", "ko2")},
                {"se": SE_IMPACT},
            ]},
            {"hide": "shinju_est", "sync": True},
            # Left, centre, then right. Keep separate lanes up to the gate.
            {"parallel": [
                {"move": "rear_l", "to_pos": _p58(455, 430), "speed": 28, "axis_order": 1},
                {"wait": 50},
                {"move": "rear_c", "to_pos": _p58(548, 430), "speed": 28, "axis_order": 1},
                {"wait": 50},
                {"move": "rear_r", "to_pos": _p58(641, 430), "speed": 28, "axis_order": 1},
            ]},
            {"parallel": [
                {"hide": "rear_l"},
                {"hide": "rear_c"},
                {"hide": "rear_r"},
            ]},
            {"wait": 14},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_HIT: assets[FN_HIT]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 8: 397910702 — '거래' (sm18 -> sm16 -> sm18, 23 dlgs)
# ---------------------------------------------------------------------------

def build_397910702(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_HEAL}]

    # Part 1: sm18 Pecciotta waiting outside gate (d1..d2) -> white flashback fade
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 18,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 842)},  # exact match to 1462..1471s (letterbox=True covers bottom)
        "bgm": BGM_MOUNTAINS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
        "fade_out": None,
        "letterbox": True,
        "actors": [
            _npc("pecciotta", 200001, NPC_PECCIOTTA, _p58(547, 796), "up"),
            _obj("ko1", 200002, 1, _p116(465, 517), (116, 116), POSE_ALDORE_KO, visible=True),
            _obj("ko2", 200003, 1, _p116(700, 567), (116, 116), POSE_ALDORE_KO, visible=True, revers=1),
            _obj("ko3", 200004, 1, _p116(758, 757), (116, 116), POSE_ALDORE_KO, visible=True),
            _npc("dog_sol", 200005, NPC_ALDORE, _p58(550, 320), "down", visible=False),
            _obj("ko4", 200006, 1, _p116(660, 1036), (116, 116), POSE_ALDORE_KO, visible=True, revers=1),
            _obj("ko5", 200007, 1, _p116(400, 1102), (116, 116), POSE_ALDORE_KO, visible=True),
        ],
        "steps": [
            {"wait": 16},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 24},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 18},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_702, "enable": 1}},
            {"letterbox": False},
            _move_map_cmd(16, 9, 13, ebc.DIR_DOWN),
        ],
    }

    # EN 1475-1486 s: cave-mouth flashback, then pan down to the deal.
    # The first 232 rows of sm16 are empty. Offset the opening by 62 px
    # and let both actors leave the viewport as the camera pans down.
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 16,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 800)},
        "bgm": BGM_BARREN1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 15},
        "fade_out": None,
        "letterbox": True,
        "actors": [
            _npc("ryuka", 200001, NPC_RYUKA, _p58(487, 1076), "right"),
            _npc("pecciotta", 200002, NPC_PECCIOTTA, _p58(599, 1071), "left"),
            # Keep the dialogue entrance independent of the flashback walk.
            _npc("shinju", 200003, NPC_SHINJU, (496, 495), "up", visible=False),
            _npc("est", 200004, NPC_EST, (442, 488), "down", size=(116, 116)),
            _npc("shinju_cave", 200005, NPC_SHINJU, (495, 662), "up"),
            *[_obj(f"heal{i}", 200006+i, 2, (383, 226), (216, 344), (216*i, 0),
                   visible=False, layer=3, scale=159, allow_dir_row=True) for i in range(8)],
        ],
        "steps": [
            {"wait": 30},
            {"parallel": [
                {"move": "shinju_cave", "to_pos": (495, 632), "speed": 5},
                {"move": "est", "to_pos": (442, 458), "speed": 5, "face_dir": False},
            ]},
            {"parallel": [{"wait": 20}, *_recovery_steps(), {"wait": 34}]},
            {"move": "est", "to_pos": (442, 517), "speed": 18},
            {"move": "est", "to_pos": (442, 429), "speed": 18, "face_dir": False},
            {"emote": "shinju_cave", "kind": "anger", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"move": "shinju_cave", "to_pos": (495, 574), "speed": 8},
            {"emote": "est", "kind": "exclamation", "frames": 30, "offset_x": 0, "offset_y": -10},
            {"se": SE_WHIP},
            {"parallel": [
                {"camera": {"to_pos": (550, 1210), "speed": 26}},
                {"move": "shinju_cave", "to_pos": (495, 495), "speed": 6, "face_dir": False, "animate": False},
                {"move": "est", "to_pos": (442, 350), "speed": 6, "face_dir": False, "animate": False},
            ]},
            {"parallel": [
                {"hide": "shinju_cave"},
                {"hide": "est"},
                {"show": "shinju"},
            ]},
            {"se": SE_LAND},
            {"wait": 12},
            {"emote": "ryuka", "kind": "silence", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            # d8 (1518.5s): Shinju walks down from cave mouth to (550, 951); Ryuka & Pecciotta turn UP after d8!
            {"move": "shinju", "to_pos": _p58(550, 951), "speed": 20},
            {"wait": 6},
            _say(dm, "210008"),
            {"parallel": [
                {"dir": "ryuka", "facing": "up"},
                {"dir": "pecciotta", "facing": "up"},
            ]},
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            # Gap d11->d12 (1542.0s): Ryuka pops question (?) emote; both turn back to face each other for d12..d15!
            {"emote": "ryuka", "kind": "question", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 18},
            {"parallel": [
                {"dir": "ryuka", "facing": "right"},
                {"dir": "pecciotta", "facing": "left"},
            ]},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            {"wait": 30},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 18},
            {"letterbox": False},
            _move_map_cmd(18, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Part 3: sm18 return from flashback — Dog-loving Aldore Soldier comedy beat! (d16..d23)
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 18,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 842)},
        "bgm": BGM_MOUNTAINS1,
        "bgm_fade": 25,
        "fade_in": {"rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
        "letterbox": True,
        "actors": [
            _npc("pecciotta", 200001, NPC_PECCIOTTA, _p58(547, 796), "left"),
            _obj("ko1", 200002, 1, _p116(465, 517), (116, 116), POSE_ALDORE_KO, visible=True),
            _obj("ko2", 200003, 1, _p116(700, 567), (116, 116), POSE_ALDORE_KO, visible=True, revers=1),
            _obj("ko3", 200004, 1, _p116(758, 757), (116, 116), POSE_ALDORE_KO, visible=True),
            _npc("dog_sol", 200005, NPC_ALDORE, _p58(550, 320), "down", visible=False),
            _obj("ko4", 200006, 1, _p116(660, 1036), (116, 116), POSE_ALDORE_KO, visible=True, revers=1),
            _obj("ko5", 200007, 1, _p116(400, 1102), (116, 116), POSE_ALDORE_KO, visible=True),
            # EN (203,287) at camera origin (230,274). Only the return visit.
            _obj("strike", 200008, 2, (461, 639), image_xy=(8*216, 0),
                 visible=False, layer=3, scale=159, allow_dir_row=True),
        ],
        "steps": [
            {"parallel": [
                {"show": "pecciotta"},
                {"show": "ko1"},
                {"show": "ko2"},
                {"show": "ko3"},
                {"show": "ko4"},
                {"show": "ko5"},
                {"hide": "dog_sol"},
            ]},
            {"dir": "pecciotta", "facing": "left", "sync": True},  # verified JP=left [0.77] at d16..gap16->17
            {"wait": 12},
            _say(dm, "210016"),
            # Dog-loving Aldore soldier exits the facility gate (1576..1579.4s)
            {"bgm_fadeout": 132},
            {"show": "dog_sol", "sync": True},
            {"move": "dog_sol", "to_pos": _p58(550, 548), "speed": 18},
            {"emote": "dog_sol", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"dir": "pecciotta", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            # The heart appears in the pause. The new cue starts with
            # the soldier's next line (EN 1588.43).
            {"emote": "dog_sol", "kind": "heart", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            {"move": "dog_sol", "to_pos": _p58(550, 710), "speed": 20},
            {"bgm": BGM_VOLCANO1, "fade": 120},
            _say(dm, "210019"),
            # EN 1593–1602 s. Circle clockwise, going around the east
            # side first, then around the west side after the pause.
            {"move": "dog_sol", "to_pos": _p58(596, 775), "speed": 16},
            {"move": "dog_sol", "to_pos": _p58(608, 847), "speed": 16},
            {"move": "dog_sol", "to_pos": _p58(549, 847), "speed": 16},
            {"dir": "dog_sol", "facing": "left", "sync": True},
            {"wait": 6},
            _say(dm, "210020"),
            # Gap d20->d21 (1600.2..1602.5s): Pecciotta pops silence (...) emote!
            {"emote": "pecciotta", "kind": "silence", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"move": "dog_sol", "to_pos": _p58(490, 847), "speed": 16},
            {"move": "dog_sol", "to_pos": _p58(490, 720), "speed": 16},
            {"move": "dog_sol", "to_pos": _p58(550, 720), "speed": 16},
            {"dir": "dog_sol", "facing": "down", "sync": True},
            {"wait": 12},
            # Arm the light on its transparent row. No light is visible
            # while waiting for input, regardless of the dialogue duration.
            {"parallel": [
                _say(dm, "210021"),
                {"dir": "strike", "facing": 1},
                {"show": "strike"},
            ]},
            # Step into the strike before the light (1606.333). The shared
            # d22 walk then finds Pecciotta already at its destination.
            {"wait": 21},
            {"move": "pecciotta", "to_pos": (495, 701), "speed": 32, "face_dir": False},
            {"parallel": [
                {"dir": "strike", "facing": 0},
                {"se": SE_IMPACT},
                {"wait": 4},
                {"dir": "strike", "facing": 1},
                {"wait": 1},
            ]},
            # The cry starts with the launch (1606.467), before the soldier
            # exits the top of the frame. Keep the soldier facing the camera.
            {"parallel": [
                _say(dm, "210022"),
                {"hide": "strike"},
                {"move": "dog_sol", "to_pos": _p58(550, 212), "speed": 255,
                 "animate": False, "face_dir": False},
                {"wait": 15},
                {"se": SE_FALL},
                {"wait": 5},
                {"hide": "dog_sol"},
            ]},
            {"wait": 10},
            _say(dm, "210023"),
            # Post-d23 (1612..1614.9s): Pecciotta strolls north into facility as camera pans UP 842 -> 796!
            {"parallel": [
                {"move": "pecciotta", "to_pos": _p58(550, 320), "speed": 22},
                {"camera": {"to_pos": (550, 796), "speed": 16}},
            ]},
            {"hide": "pecciotta", "sync": True},
            {"wait": 12},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_702, "enable": 0}},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "switch": (SWITCH_702, 0), "strip_end_scene": True},
            {"spec": p2, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p3, "director_eid": 200010, "switch": (SWITCH_702, 1), "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_HEAL: assets[FN_HEAL]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 9: 397910801 — 소녀와 용병 (sm17 -> sm05, 15 dlgs)
# ---------------------------------------------------------------------------

def build_397910801(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Part 1: sm17 command center — HQ fires Commander; Commander collapses behind desk! (d1..d10)
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 796)},
        "bgm": BGM_MACHINE1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": None,
        "letterbox": True,
        "actors": [
            _npc("cmd", 200001, NPC_COMMANDER, _p58(547, 628), "up"),
            _obj("cmd_ko", 200002, 1, _p116(547, 635), (116, 116), POSE_CMD_KO, visible=False),
            _npc("soldier", 200003, NPC_ALDORE, _p58(547, 865), "up"),
        ],
        "steps": [
            {"wait": 16},
            _say(dm, "210001"),
            {"wait": 8},
            {"emote": "cmd", "kind": "exclamation", "frames": 30, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            # 1664.8s: Soldier reacts with sweat emote as Commander collapses flat behind his desk!
            {"emote": "soldier", "kind": "sweat", "frames": 30, "offset_x": 0, "offset_y": -10},
            {"parallel": [
                {"hide": "cmd"},
                {"show": "cmd_ko"},
            ]},
            {"shake": {"power": 2, "speed": 4, "duration": 1}},
            {"wait": 10},
            {"shake": "stop"},
            # EN 1666..1668. The soldier runs south; the commander stays down.
            {"wait": 52},
            {"move": "soldier", "to_pos": _p58(547, 1420), "speed": 39},
            {"wait": 112},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 15},
            {"letterbox": False},
            _move_map_cmd(5, 9, 13, ebc.DIR_DOWN),
        ],
    }

    # Part 2: sm05 laboratory corridor — Nalu & Ryuka slip past patrolling soldiers! (d11..d15)
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 796)},
        "bgm": None,  # continues BGM_MACHINE1 seamlessly
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 12},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
        "letterbox": True,
        "actors": [
            _npc("nalu", 200001, NPC_NALU, _p58(568, 335), "down"),
            _npc("ryuka", 200002, NPC_RYUKA, _p58(578, 465), "down"),
            *[_npc(f"pat{i}", 200002+i, NPC_ALDORE, _p58(140, y), "right")
              for i, y in enumerate((680, 738, 796), 1)],
        ],
        "steps": [
            # EN 1675.6: three eastbound runners, about 60 world pixels
            # apart vertically, with the upper runner in the lead.
            {"wait": 52},
            {"parallel": [
                {"move": "pat1", "to_pos": _p58(965, 680), "speed": 61},
                {"wait": 15},
                {"move": "pat2", "to_pos": _p58(965, 738), "speed": 61},
                {"wait": 20},
                {"move": "pat3", "to_pos": _p58(965, 796), "speed": 61},
            ]},
            {"wait": 67},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            # d14: Ryuka turns up to address Nalu
            {"dir": "ryuka", "facing": "up", "sync": True},
            {"wait": 6},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            # EN 1695..1699. Ryuka turns west first on the lower path.
            # Nalu follows on the upper path, never reversing into Ryuka.
            {"parallel": [
                {"move": "ryuka", "to_pos": (100, 714), "speed": 40},
                {"wait": 34},
                {"move": "nalu", "to_pos": _p58(568, 685), "speed": 43},
                {"wait": 83},
                {"move": "nalu", "to_pos": (100, 627), "speed": 40},
            ]},
            {"wait": 34},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 10: 397910802 — 나루와 에스트와 거대 병기 (sm20 white_pillar_corridor, 19 dlgs)
# ---------------------------------------------------------------------------

def build_397910802(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_POSE},
        {"id": 2, "name": FN_BOSS},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 20,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 20),
        "start_dir": "down",
        "camera": {"pos": (550, 1326)},  # exact match to 1702.5s (letterbox=True covers bottom)
        "bgm": BGM_RUINS1,
        "bgm_fade": 30,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
        "letterbox": False,
        "actors": [
            _npc("nalu", 200001, NPC_NALU, _p58(535, 1260), "up"),
            _npc("ryuka", 200002, NPC_RYUKA, _p58(578, 1365), "up"),
            _npc("est", 200003, NPC_EST, _p116(556, 1005), "down", size=(116, 116), visible=False),
            _npc("shinju", 200004, NPC_SHINJU, _p58(630, 700), "down", visible=False),
            _npc("pecciotta", 200005, NPC_PECCIOTTA, _p58(492, 700), "down", visible=False),
            _obj("boss_front", 200006, 2, _p116(550, 447), (116, 116), BOSS_FRONT, visible=False, layer=3),
            _obj("boss_east", 200007, 2, _p116(550, 447), (116, 116), BOSS_SIDE, visible=False, layer=3),
            _obj("nalu_sp_up", 200008, 1, (465, 852), (116, 116), POSE_NALU_SPEAR_UP, visible=False, layer=3),
            _obj("boss_west", 200009, 2, _p116(814, 447), (116, 116), BOSS_SIDE, visible=False, layer=3, revers=1),
        ],
        "steps": [
            {"letterbox": True},
            {"fade": "in", "speed": 2, "layer": 3, "hold": 15},
            # --- 10802_g0 (1702..1714s): Nalu catches Est's scent and sprints ahead! ---
            {"parallel": [
                {"move": "nalu", "to_pos": _p58(535, 1140), "speed": 18},
                {"move": "ryuka", "to_pos": _p58(578, 1196), "speed": 18},
            ]},
            {"emote": "nalu", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            _say(dm, "210001"),
            # Nalu bolts north down the white corridor!
            {"move": "nalu", "to_pos": _p58(550, 820), "speed": 30},
            {"hide": "nalu", "sync": True},
            _say(dm, "210002"),
            {"move": "ryuka", "to_pos": _p58(578, 820), "speed": 26},
            {"hide": "ryuka", "sync": True},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 7, "layer": 3, "hold": 42},

            # --- 10802_g1 (1715..1803s): Reunion with Est, Shinju, Pecciotta -> Giant Weapon Boss! ---
            {"bgm": BGM_GRASS1, "fade": 20},
            # Even a speed-255 move takes several ticks. Snap under black
            # and start the reveal before the next sync can expose the set.
            {"parallel": [
                {"camera": {"to_pos": (550, 1210), "speed": 0}},
                {"teleport": "est", "to_pos": (465, 475)},
                {"teleport": "nalu", "to_pos": (487, 1370)},
                {"teleport": "ryuka", "to_pos": (524, 1368)},
                {"show": "nalu"},
                {"fade": "in", "rgb": (0, 0, 0), "speed": 32, "layer": 3, "hold": 8},
            ]},
            # EN 1715-1717 s: Est enters from the north, Nalu from the south.
            {"parallel": [
                {"show": "est"},
                {"move": "est", "to_pos": (465, 852), "speed": 40},
                {"wait": 24},
                {"move": "nalu", "to_pos": _p58(550, 1110), "speed": 42},
            ]},
            {"wait": 12},
            # Both late arrivals keep walking while line 3 is on screen.
            {"parallel": [
                _say(dm, "210003"),
                {"show": "ryuka"},
                {"show": "shinju"},
                {"move": "ryuka", "to_pos": _p58(572, 1200), "speed": 38},
                {"move": "shinju", "to_pos": _p58(630, 915), "speed": 24},
            ]},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            # d10 (1742.9s): Pecciotta walks down from top-left and faces RIGHT toward Est/Nalu!
            {"show": "pecciotta", "sync": True},
            {"move": "pecciotta", "to_pos": _p58(492, 915), "speed": 18},
            {"dir": "pecciotta", "facing": "right", "sync": True},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            # The first shout cuts off the old cue. The alarm starts
            # only when the camera moves to reveal the weapon.
            {"bgm_fadeout": 120},
            {"show": "boss_front", "sync": True},
            {"se": SE_EXPLOSION},
            {"shake": {"power": 3, "speed": 5, "duration": 1}},
            {"wait": 12},
            {"shake": "stop"},
            _say(dm, "210013"),
            # Gap d13->d14 (1759..1765s): Party turns UP; camera pans UP smoothly to boss hall (cam_y=869); Pecciotta & Shinju pop !
            {"bgm": BGM_EMERGENCY, "fade": 15},
            {"parallel": [
                {"dir": "pecciotta", "facing": "up"},
                {"dir": "shinju", "facing": "up"},
                {"camera": {"to_pos": (550, 741), "speed": 18}},
            ]},
            {"parallel": [
                {"emote": "pecciotta", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
                {"emote": "shinju", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 16},
            _say(dm, "210014"),
            # EN 1770.57..1774.17. The cross passage stays still as the
            # weapon turns at each end. Run both passes even with d15 open.
            {"parallel": [
                _say(dm, "210015"),
                {"wait": 16},
                {"swap_pose": ("boss_front", "boss_east")},
                {"move": "boss_east", "to_pos": _p116(814, 447), "speed": 60, "animate": False, "face_dir": False},
                {"wait": 46},
                {"swap_pose": ("boss_east", "boss_west")},
                {"wait": 9},
                {"se": SE_EXPLOSION},
                {"move": "boss_west", "to_pos": _p116(286, 447), "speed": 60, "animate": False, "face_dir": False},
                # Reset the hidden east-facing sprite at the far turn.
                {"teleport": "boss_east", "to_pos": _p116(286, 447)},
                {"wait": 91},
                {"swap_pose": ("boss_west", "boss_east")},
                {"wait": 8},
                {"se": SE_EXPLOSION},
                {"move": "boss_east", "to_pos": _p116(550, 447), "speed": 60, "animate": False, "face_dir": False},
                {"wait": 62},
                {"swap_pose": ("boss_east", "boss_front")},
            ]},
            # After the turn the camera tracks down to the party. The weapon
            # stays on the same floor tile until the next shot.
            {"parallel": [
                {"emote": "pecciotta", "kind": "sweat", "frames": 36, "offset_x": 0, "offset_y": -10},
                {"emote": "shinju", "kind": "sweat", "frames": 36, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 14},
            {"camera": {"to_pos": (550, 1210), "speed": 20}},
            {"wait": 8},
            _say(dm, "210016"),
            {"emote": "shinju", "kind": "sweat", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dm, "210017"),
            {"bgm_fadeout": 120},
            {"wait": 8},
            _say(dm, "210018"),
            {"move": "nalu", "to_pos": (521, 924), "speed": 14},
            {"se": SE_WIND_PRESSURE},
            # The mounted walking sheet replaces this pose until the end of
            # the charge. Nalu is already riding Est during d19 (EN 1795 s).
            {"parallel": [
                {"hide": "nalu"},
                {"hide": "est"},
                {"show": "nalu_sp_up"},
            ]},
            {"wait": 6},
            # EN 1794.35: the charge has its own cue once Nalu mounts.
            {"bgm": BGM_BATTLE_LA01, "fade": 15},
            _say(dm, "210019"),
            {"wait": 60},
            # EN 1797.77..1799.93: the floor moves ~4 world pixels/tick.
            # The rider stops first. End the ride group when the spear is
            # drawn (1799.10), with another 201 px of camera travel ahead.
            {"parallel": [
                {"move": "nalu_sp_up", "to_pos": (465, 575), "speed": 40, "face_dir": False},
                {"camera": {"to_pos": (550, 884), "speed": 40}},
            ]},
            {"camera": {"to_pos": (550, 683), "speed": 40}},
            {"wait": 76},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_BOSS: assets[FN_BOSS]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 11: 397910803 — 있어야 할 곳으로 (sm21 sandy_territory_ending, 46 dlgs)
# ---------------------------------------------------------------------------

def build_397910803(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # Note: Audible BGM in en_full_BWRDvsWKoew.mp4 matched 400305 la305_dungeon_grass1.acb at corr=0.892
    # (max=0.986) across all 255.5s, overriding F_MISSION_MST declared 400105.
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 21,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (16, 17),
        "start_dir": "down",
        "camera": {"pos": (960, 1030)},  # full-screen sandy clearing (nonblack_x=[232..1448], y=[232..2074])
        "bgm": BGM_GRASS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": False,
        "actors": [
            _npc("ryuka", 200001, NPC_RYUKA, _p58(1016, 912), "right"),
            _npc("nalu", 200002, NPC_NALU, _p58(1125, 860), "left"),
            _npc("est", 200003, NPC_EST, _p116(1210, 855), "left", size=(116, 116)),
            _npc("pecciotta", 200004, NPC_PECCIOTTA, _p58(1104, 1038), "left"),
            _npc("shinju", 200005, NPC_SHINJU, _p58(1195, 1035), "up"),
            _npc("nalu_est", 200006, NPC_NALU_EST, (353, 2830), "left", size=(116, 116), visible=False),
        ],
        "steps": [
            # Hold at (960, 1030) for 1804..1806.5s before panning right to (1134, 1030)
            {"wait": 45},
            {"letterbox": True},
            {"camera": {"to_pos": (1134, 1030), "speed": 16}},
            {"wait": 8},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"parallel": [
                {"dir": "ryuka", "facing": "down"},
                {"dir": "pecciotta", "facing": "up"},
            ]},
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"dir": "ryuka", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            {"dir": "ryuka", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"dir": "ryuka", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            # EN 1889.8..1897.5: Ryuka starts west during d20, then the
            # camera catches up and holds the empty stretch of sand.
            {"parallel": [
                _say(dm, "210020"),
                {"move": "ryuka", "to_pos": (850, 854), "speed": 8},
            ]},
            {"parallel": [
                {"move": "ryuka", "to_pos": (497, 854), "speed": 12},
                {"camera": {"to_pos": (552, 1030), "speed": 20}},
            ]},
            {"dir": "ryuka", "facing": "left", "sync": True},
            _say(dm, "210021"),
            {"wait": 8},
            _say(dm, "210022"),
            {"wait": 8},
            _say(dm, "210023"),
            {"emote": "ryuka", "kind": "silence", "frames": 45, "offset_y": -10},
            {"wait": 24},
            {"dir": "ryuka", "facing": "down", "sync": True},
            _say(dm, "210024"),
            # EN 1923.5: Ryuka exits west during the return pan.
            {"parallel": [
                {"move": "ryuka", "to_pos": (232, 854), "speed": 17},
                {"camera": {"to_pos": (1134, 1030), "speed": 22}},
            ]},
            {"hide": "ryuka", "sync": True},
            {"parallel": [
                {"dir": "nalu", "facing": "down"},
                {"dir": "est", "facing": "down"},
                {"dir": "pecciotta", "facing": "up"},  # verified JP=up [0.79] across d25..d31!
            ]},
            {"wait": 8},
            _say(dm, "210025"),
            {"wait": 8},
            _say(dm, "210026"),
            {"wait": 8},
            _say(dm, "210027"),
            {"wait": 8},
            _say(dm, "210028"),
            # EN 1949.9: Nalu checks Pecciotta first, then Shinju.
            {"move": "nalu", "to_pos": (1071, 886), "speed": 14},
            {"move": "nalu", "to_pos": (1050, 886), "speed": 14},
            {"dir": "nalu", "facing": "down", "sync": True},
            {"wait": 36},
            {"emote": "pecciotta", "kind": "question", "frames": 72, "offset_y": -10},
            {"wait": 30},
            {"move": "nalu", "to_pos": (1139, 868), "speed": 15},
            {"dir": "nalu", "facing": "down", "sync": True},
            {"wait": 36},
            {"emote": "shinju", "kind": "question", "frames": 72, "offset_y": -10},
            {"wait": 30},
            {"move": "nalu", "to_pos": (1071, 868), "speed": 14},
            {"move": "nalu", "to_pos": (1071, 802), "speed": 14},
            {"dir": "nalu", "facing": "down", "sync": True},
            {"wait": 8},
            {"parallel": [
                _say(dm, "210029"),
                {"wait": 24},
                {"emote": "shinju", "kind": "anger", "frames": 60, "offset_y": -10},
            ]},
            {"wait": 8},
            _say(dm, "210030"),
            {"wait": 8},
            _say(dm, "210031"),
            {"dir": "pecciotta", "facing": "down", "sync": True},
            {"wait": 8},
            # They leave separately while speaking, then continue together
            # once Est has stepped up to Nalu at d35.
            {"parallel": [
                _say(dm, "210032"),
                {"move": "pecciotta", "to_pos": (1050, 1272), "speed": 16},
            ]},
            {"wait": 8},
            {"parallel": [
                _say(dm, "210033"),
                {"move": "shinju", "to_pos": (1141, 1272), "speed": 16},
            ]},
            {"wait": 8},
            _say(dm, "210034"),
            {"wait": 8},
            _say(dm, "210035"),
            {"parallel": [
                {"move": "pecciotta", "to_pos": (1046, 1857), "speed": 28},
                {"move": "shinju", "to_pos": (1139, 1827), "speed": 27},
                {"camera": {"to_pos": (1135, 1936), "speed": 43}},
            ]},
            {"emote": "shinju", "kind": "exclamation", "frames": 60, "offset_y": -10},
            {"wait": 8},
            _say(dm, "210036"),
            {"wait": 8},
            {"dir": "pecciotta", "facing": "right", "sync": True},
            _say(dm, "210037"),
            {"wait": 8},
            {"dir": "shinju", "facing": "left", "sync": True},
            _say(dm, "210038"),
            {"wait": 8},
            _say(dm, "210039"),
            {"wait": 8},
            # d40: Pecciotta steps beside Shinju offering his fluffy fur/tail
            {"move": "pecciotta", "to_pos": (1139, 1889), "speed": 12},
            {"wait": 6},
            _say(dm, "210040"),
            {"emote": "shinju", "kind": "exclamation", "frames": 30, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dm, "210041"),
            {"dir": "shinju", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210042"),
            {"move": "shinju", "to_pos": (1139, 1860), "speed": 14},
            # EN 2026.33. The repeated sweeps are part of the cue itself.
            {"wait": 48},
            {"se": SE_CHARM}, {"wait": 72},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 48},

            # --- 10803_g1 (2029..2059.5s): Epilogue — Nalu & Est alone, riding north home! ---
            # The north path shares the sand of the clearing but continues
            # beyond its top edge. Reposition under the same black overlay.
            {"parallel": [
                {"hide": "pecciotta"},
                {"hide": "shinju"},
                {"camera": {"to_pos": (378, 3059), "speed": 0}},
                {"teleport": "nalu", "to_pos": (315, 2895)},
                {"teleport": "est", "to_pos": (354, 2832)},
                {"dir": "nalu", "facing": "right"},
                {"dir": "est", "facing": "down"},  # verified JP=down [0.78] at d43..44
                {"fade": "in", "rgb": (0, 0, 0), "speed": 18, "layer": 3, "hold": 10},
            ]},
            _say(dm, "210043"),
            {"wait": 8},
            _say(dm, "210044"),
            # d45: Est turns left & steps close nuzzling Nalu!
            {"move": "est", "to_pos": (353, 2830), "speed": 10},
            {"dir": "est", "facing": "left", "sync": True},
            {"wait": 6},
            _say(dm, "210045"),
            {"wait": 8},
            _say(dm, "210046"),
            # EN 2046.5..2049.6: approach from below and mount in place.
            {"move": "nalu", "to_pos": (315, 2953), "speed": 12},
            {"move": "nalu", "to_pos": (408, 2953), "speed": 15},
            {"move": "nalu", "to_pos": (408, 2895), "speed": 10},
            {"se": SE_JUMP},
            {"parallel": [
                {"hide": "nalu"},
                {"hide": "est"},
                {"show": "nalu_est"},
            ]},
            {"wait": 68},
            {"move": "nalu_est", "to_pos": (261, 2830), "speed": 12},
            {"dir": "nalu_est", "facing": "up", "sync": True},
            {"letterbox": False},
            # EN 2052.2..2057.9: the camera initially outruns the rider.
            # She accelerates through the shadow behind the rock lip.
            {"parallel": [
                {"camera": {"to_pos": (378, 2172), "speed": 26}},
                {"move": "nalu_est", "to_pos": (261, 2528), "speed": 21},
                {"wait": 144},
                {"move": "nalu_est", "to_pos": (261, 1890), "speed": 58},
            ]},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Gate 1 Structural + Roundtrip + TOC/ITOC Verifier
# ---------------------------------------------------------------------------

def verify_cpk_gate1(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
    expected_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    ebc.fix_cpk_toc_sort(cpk_path)
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 / ITOC check failed: {cpk_path}")

    raw = cpk_path.read_bytes()
    hdr, _, _ = cpk_inplace._table(raw, 0)
    cpk_mode = int(hdr.value(0, "CpkMode"))
    cpk_align = int(hdr.value(0, "Align"))
    cpk_sorted = int(hdr.value(0, "Sorted")) if hdr.find_column("Sorted") >= 0 else 1
    if cpk_mode != 2 or cpk_align != 8 or cpk_sorted != 1:
        raise RuntimeError(f"{cpk_path.name}: CriWare header mismatch Sorted={cpk_sorted} CpkMode={cpk_mode} Align={cpk_align}")
    toc, _, _ = cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    itoc, _, _ = cpk_inplace._table(raw, hdr.value(0, "ItocOffset"))
    toc_ids = sorted(toc.value(r, "ID") for r in range(toc.row_count))
    itoc_ids = sorted(itoc.value(r, "ID") for r in range(itoc.row_count))
    bijection = (toc_ids == itoc_ids) and (len(toc_ids) == toc.row_count)
    if not bijection:
        raise RuntimeError(f"{cpk_path.name}: TOC/ITOC bijection failed ({toc_ids} vs {itoc_ids})")

    for r in range(toc.row_count):
        if b"\x00" in toc.string_raw(r, "FileName"):
            raise RuntimeError(f"{cpk_path.name}: embedded NUL in TOC FileName row {r}")

    pack = cpk.Cpk.load_bytes(raw, encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    for pfn in expected_pngs:
        if not pfn.startswith("c791p2_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates c791p2_ prefix/<=15 char rule: {pfn!r}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    if ebc.compile_event_bin(doc) != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_imgs = {pfn: Image.open(io.BytesIO(files[pfn])).convert("RGBA") for pfn in expected_pngs}

    total_events = 0
    total_cmds = 0
    has_end_scene = False
    bgms_used: list[str] = []
    for mid in active_map_ids:
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
        ev_ids = {int(ev["event_id"]) for ev in tm["events"]}
        total_events += len(tm["events"])
        for ev in tm["events"]:
            pg = ev["pages"][0]
            if ev["event_type"] == ebc.EVENT_TYPE_OBJECT and "image_id" in pg:
                if pg["dir"] != 0:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} EVENT_TYPE_OBJECT dir={pg['dir']} != 0")
                fn = res_by_id[pg["image_id"]]
                im = png_imgs[fn]
                pw, ph = im.size
                ix, iy, w, h = pg["image_x"], pg["image_y"], ev["width"], ev["height"]
                if ix < 0 or iy < 0 or ix + w > pw or iy + h > ph:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} rect ({ix},{iy},{w},{h}) exceeds {fn} ({pw},{ph})")
                if sum(im.crop((ix, iy, ix + w, iy + h)).getchannel("A").histogram()[1:]) == 0:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} rect ({ix},{iy},{w},{h}) in {fn} has 0 alpha")
            script = pg["script"]
            if script:
                total_cmds += len(script)
                if script[-1]["op"] == "end_scene":
                    has_end_scene = True
                for c in script:
                    if c["op"] == "bgm_fadeout" and c.get("fade_frames", 0) < 60:
                        raise RuntimeError(f"{cpk_path.name}: bgm_fadeout < 60f: {c}")
                    if c["op"] == "bgm":
                        acb = str(c["name"])
                        if not (JP_PACK / acb).is_file():
                            raise RuntimeError(f"{cpk_path.name}: missing BGM .acb in JP_PACK: {acb}")
                        bgms_used.append(acb)
                    a = c.get("actor")
                    if isinstance(a, dict) and a.get("type") == ebc.ACTOR_EVENT and a.get("id") not in ev_ids:
                        raise RuntimeError(f"{cpk_path.name}: sm{mid} dangling actor ref {a}")

    if not has_end_scene:
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    if _JP_CHAR_RE.search(raw_text):
        raise RuntimeError(f"{cpk_path.name}: Japanese char found in event_text.txt")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    if len(text_lines) != len(expected_rows):
        raise RuntimeError(f"{cpk_path.name}: dialogue row count {len(text_lines)} != expected {len(expected_rows)}")
    for ln, exp_row in zip(text_lines, expected_rows):
        if ln.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in event_text line: {ln!r}")
        exp_line = f"{exp_row['row_id']},{ebc.sanitize_ko_text(str(exp_row['ko_event_text']))}"
        if ln != exp_line:
            raise RuntimeError(f"{cpk_path.name}: verbatim mismatch on {exp_row['row_id']}:\n  got: {ln!r}\n  exp: {exp_line!r}")

    raw_teller = files[f"{stem}_event_teller.txt"].decode("utf-8")
    if _JP_CHAR_RE.search(raw_teller):
        raise RuntimeError(f"{cpk_path.name}: Japanese char found in event_teller.txt")
    for ln in [x for x in raw_teller.split("\r\n") if x]:
        if ln.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in event_teller line: {ln!r}")

    trans_flags, trans_checked = gate1._check_scene_transitions(doc)
    if trans_flags:
        raise RuntimeError(f"{cpk_path.name}: {len(trans_flags)} transition flag(s): {trans_flags}")

    return {
        "cpk": cpk_path.name,
        "size": cpk_path.stat().st_size,
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "bgms": bgms_used,
        "pngs": expected_pngs,
        "toc_sorted": True,
        "itoc_bijection": bijection,
        "transition_flags": 0,
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_CPKS_DIR, help=f"Output directory (default: {OUT_CPKS_DIR})")
    args = ap.parse_args()

    scenes_by_id = load_part2_dialogues()
    assets = build_custom_assets()
    sub_297911 = [(slot, w, event_height(slot, h))
                  for slot, w, h in ebc.load_submaps_from_map_cpk(MAP_297911_CPK)]

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("397910501", build_397910501(scenes_by_id["397910501"], assets), TEMPLATE_4FILE, [FN_POSE], [4]),
        ("397910502", build_397910502(scenes_by_id["397910502"], assets), TEMPLATE_4FILE, [FN_POSE], [12, 13]),
        ("397910503", build_397910503(scenes_by_id["397910503"]), TEMPLATE_3FILE, [], [14]),
        ("397910601", build_397910601(scenes_by_id["397910601"], assets), TEMPLATE_4FILE, [FN_POSE], [6]),
        ("397910602", build_397910602(scenes_by_id["397910602"], assets), TEMPLATE_5FILE, [FN_BOSS, FN_POSE], [15]),
        ("397910603", build_397910603(scenes_by_id["397910603"], assets), TEMPLATE_4FILE, [FN_POSE], [16]),
        ("397910701", build_397910701(scenes_by_id["397910701"], assets), TEMPLATE_5FILE, [FN_POSE, FN_HIT], [17, 18]),
        ("397910702", build_397910702(scenes_by_id["397910702"], assets), TEMPLATE_5FILE, [FN_POSE, FN_HEAL], [18, 16]),
        ("397910801", build_397910801(scenes_by_id["397910801"], assets), TEMPLATE_4FILE, [FN_POSE], [17, 5]),
        ("397910802", build_397910802(scenes_by_id["397910802"], assets), TEMPLATE_5FILE, [FN_POSE, FN_BOSS], [20]),
        ("397910803", build_397910803(scenes_by_id["397910803"]), TEMPLATE_3FILE, [], [21]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_297911, active_mids, scenes_by_id[stem]["dialogue"])
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != 208 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 208)")
    print(
        f"\nALL 11 AREA-791 PART 2 CPKs VERIFIED "
        f"({total_rows}/208 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, 0 transition flags)."
    )


if __name__ == "__main__":
    main()
