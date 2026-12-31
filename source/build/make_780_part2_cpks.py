#!/usr/bin/env python3
"""Compile Area 780 (교차하는 운명 / Where Destinies Intersect) Part 2 scenes (Stages 5-8, 11 scenes).

Outputs to `build/out/story_reconstruct/780/cpks/397800xxx.cpk`:
  1. 397800501.cpk (St5 교차하는 운명 III:      297801 sm07,            31 dlgs, BGM 400303)
  2. 397800502.cpk (St5 수수께끼의 유적·내부:    297801 sm11,            12 dlgs, BGM 400310)
  3. 397800601.cpk (St6 수수께끼를 푸는 여자:    297801 sm12,            28 dlgs, BGM 400303->400320)
  4. 397800602.cpk (St6 미움받아도 상관없어:     297801 sm12->sm11,      25 dlgs, BGM 400321->silence->400106)
  5. 397800701.cpk (St7 동료와 신뢰:             297801 sm14->sm11->sm14,36 dlgs, BGM 400203->400301->400203->400106)
  6. 397800702.cpk (St7 원치 않은 만남:          297801 sm15,            11 dlgs, BGM 400108->400302)
  7. 397800703.cpk (St7 ……안 하겠지?:           297801 sm15,             8 dlgs, BGM 400302)
  8. 397800801.cpk (St8 재회를 바라며:           297801 sm01->sm16,      36 dlgs, BGM 400308->400320->400315->400308)
  9. 397800802.cpk (St8 교차하는 운명·그 후 1/3: 297801 sm17,             0 dlgs, BGM 400308, silent)
 10. 397800803.cpk (St8 교차하는 운명·그 후 2/3: 297801 sm18,             0 dlgs, BGM 400308, silent)
 11. 397800804.cpk (St8 교차하는 운명·그 후 3/3: 297801 sm19,             2 dlgs, door SE only)

Total: 189/189 verbatim KO dialogue lines from 780_s5_s6_dialogues.json (96) + 780_s7_s8_dialogues.json (93).
Unique CCTextureCache-safe asset prefix: `c780p2_` (<= 15 chars, zero collisions).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_780_part2_cpks.py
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
from story_walk import enable_walk_cycles  # noqa: E402
from story_backgrounds.field_layers import native_frames  # noqa: E402
import qa_story_episode as qse  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_780_DIR = ROOT / "build" / "out" / "story_reconstruct" / "780"
OUT_CPKS_DIR = OUT_780_DIR / "cpks"
VIDEO_PATH = OUT_780_DIR / "videos" / "en_full_6GfycMy7TY4.mp4"

# Base map CPKs (custom 297801 + surviving standard 502201 & 504501)
MAP_297801_CPK = OUT_780_DIR / "29780100.cpk"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 PNG slots

# Unique CCTextureCache-safe PNG filenames (prefix c780p2_, <= 15 chars!)
FN_NICH = "c780p2_nich.png"  # 15 chars: 348x232 6x4 walk sheet from npc100000410.png (Nichol)
FN_SAKR = "c780p2_sakr.png"  # 15 chars: 348x232 6x4 walk sheet from npc100000610.png (Sakura)
FN_POSE = "c780p2_pose.png"  # Special poses, moving gate and lintel
FN_BOSS = "c780p2_boss.png"  # Altar ring and purple diamond seal

# Pose atlas cell coordinates in FN_POSE (580x232)
POSE_GALAS_SWD = (0, 0)     # 550210205.cpk/npc100007901.png (116,0,232,116) Galas sword-on-shoulder
POSE_ALDORE_KO = (116, 0)   # 550210203.cpk/npc200100401.png (0,0,58,58) centered in 116x116
POSE_ELBIS_HOLD = (232, 0)  # 550450104.cpk/npc100012401.png, arms raised
GATE_PANEL = (0, 116)
GATE_LINTEL = (174, 116)
POSE_ROPE_L = (348, 0)      # Left rope-bound Aldore soldier (orange hair, video median-diff on sm15)
POSE_ROPE_R = (464, 0)      # Right rope-bound Aldore soldier (purple hair, video median-diff on sm15)

# The wraith is the native four-frame NPC. Its ring has a separate clock.
NPC_WRAITH = 100033000
BOSS_RING = (0, 0)          # Three 174x174 cells
BOSS_SEAL = (0, 174)        # Floating purple diamond seal crest (116x116)

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_BONDS = "la106_event_bonds.acb"              # 400106
BGM_ARMY = "la108_event_army.acb"                # 400108
BGM_PORTTOWN = "la203_town_porttown.acb"         # 400203
BGM_TEMPLE1 = "la301_dungeon_temple1.acb"        # 400301
BGM_FOREST1 = "la302_dungeon_forest1.acb"        # 400302
BGM_CAVE1 = "la303_dungeon_cave1.acb"            # 400303
BGM_WAY1 = "la308_dungeon_way1.acb"              # 400308
BGM_BOG1 = "la310_dungeon_bog1.acb"              # 400310
BGM_MOUNTAINS1 = "la315_dungeon_mountains1.acb"  # 400315
BGM_FORTRESS1 = "la320_dungeon_fortress1.acb"    # 400320
BGM_MACHINE1 = "la321_dungeon_machine1.acb"      # 400321

# Verified native NPC IDs (100% visually & template-matched against npc1.cpk)
NPC_LEXA = 100012300        # 58x58 Lexa
NPC_ELBIS = 100012400       # 58x58 Elbis
NPC_MERALD = 100012500      # 58x58 Merald
NPC_CHARIE = 100008700      # 58x58 Charie
NPC_DUKE = 100008400        # 58x58 Duke (red dragon knight)
NPC_OLIF = 100008600        # 58x58 Olif (green robe sage)
NPC_GALAS = 100007900       # 58x58 Galas (gold armor)
NPC_SOL = 100008200         # 58x58 Sol (white hair, black coat — 397800802 reunion)
NPC_ALDORE = 200100400      # 58x58 Aldore Soldier

# Desert town extras (397800802 sm17)
NPC_TWN_MAN = 200101020     # 58x58 Teal/green-shirt man
NPC_TWN_WOM = 200101120     # 58x58 Red-hair green-top woman
NPC_TWN_CLOAK = 200105130   # 58x58 Blue-cloak elder woman
NPC_TWN_BOY = 200105420     # 58x58 Green-shirt boy
NPC_TWN_GIRL = 200105500    # 58x58 Orange-pigtails girl

# Dragon's Village plaza crowd (397800803 502201 sm01)
NPC_DV_M_GRN = 200105220    # Green-haired man olive jacket (doorway left)
NPC_DV_W_BRN = 200105300    # Brown-haired woman brown outfit (doorway right)
NPC_DV_G_PIG = 200105500    # Orange-pigtails girl (heart emote left)
NPC_DV_G_BLK = 200105510    # Black-hair girl purple skirt (heart emote right)
NPC_DV_OLDW = 200105600     # Old woman pink top
NPC_DV_ELD1 = 200105720     # Elder woman green/white
NPC_DV_W_BLD = 200105110    # Blonde ponytail woman blue/purple
NPC_DV_M_BLD = 200105000    # Blonde man white shirt
NPC_DV_M_PNK = 200105010    # Pink-haired man blue shirt
NPC_DV_M_TL = 200105020     # Teal-haired man green shirt
NPC_DV_W_BLU = 200105120    # Blue-haired woman green top
NPC_DV_B_BLD = 200105400    # Blonde boy
NPC_DV_B_PRP = 200105410    # Purple-haired boy
NPC_DV_M_PRP = 200105210    # Purple-haired man pink jacket
NPC_DV_M_BRN = 200105200    # Brown-haired man green jacket
NPC_DV_W_GRN = 200105320    # Blonde woman green top
NPC_DV_W_WHT = 200105100    # Brown-haired woman in white on the south lawn
NPC_DV_W_PNK = 200105310    # Blue-haired woman in pink
NPC_DV_ELDER = 200105710    # Blue-haired elder on the west lawn
NPC_MYSTEA = 100008500      # Mystea stands beside Olif

# Madam's Manor stewards & maid (397800804 504501 sm00)
NPC_MANOR_MAID = 200107100  # Brown dress white apron maid (top-left)
NPC_MANOR_RED = 100013030   # Red-brown hair black suit gold cravat steward (top-center)
NPC_MANOR_GRY = 200102600   # Gray-haired butler (right-top)
NPC_MANOR_BLU = 200107000   # Dark-blue-haired young steward (right-bottom)

# Switch ID for 397800701 (sm14 -> sm11 flashback -> sm14 revisit, reset to 0 before end_scene)
SWITCH_701 = 19100042

SCALE_V = 428.0 / 640.0  # 0.66875 verified vs JP CPK tiles
_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Coordinate, Actor, and Dialogue Helpers
# ---------------------------------------------------------------------------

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
    size: tuple[int, int] = (58, 58),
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
        "dir": "down",  # Gate 1 invariant: EVENT_TYPE_OBJECT page.dir MUST be 0 ("down")
        "visible": visible,
        "scale": scale,
        "layer": layer,
    }
    if revers:
        d["revers"] = revers
    if allow_dir_row:
        d["allow_dir_row"] = True
    return d


def _bmb(
    group: str,
    effect_id: int,
    name: str,
    x: int,
    y: int,
    scale: int = 100,
    layer: int = 7,
    loop: int = 0,
) -> dict[str, Any]:
    return {
        "raw_cmd": {
            "op": "play_bishamon",
            "group": str(group),
            "effect_id": int(effect_id),
            "name": str(name),
            "x": int(x),
            "y": int(y),
            "layer": int(layer),
            "loop": int(loop),
            "scale": int(scale),
            "flag": 0,
        }
    }


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


def load_part2_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("780_s5_s6_dialogues.json", "780_s7_s8_dialogues.json"):
        raw = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in raw["scenes"]:
            out[str(s["scene_id"])] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["row_id"]): r for r in scene_json["dialogue"]}


# These two events have no dialogue. Keep the cast table populated as in
# stock silent scenes. A single blank record can abort 7800807 on re-entry.
SILENT_CAST = {
    "397800802": {100003: "니콜", 100005: "사쿠라"},
    "397800803": {NPC_CHARIE: "샤리"},
}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    sid = str(scene_json["scene_id"])
    if not scene_json["dialogue"] and sid in SILENT_CAST:
        return SILENT_CAST[sid].copy()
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
# Deterministic Custom Asset Builders (100% genuine JP CPK + clean video crops)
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


def build_walk_sheet_from_64x64(
    src_png_bytes: bytes,
    cols: tuple[int, ...] = (0, 1, 2, 3, 4, 5),
    row_offset: int = 0,
) -> bytes:
    """Repack a 64x64-cell (448x576, 7x9) FFBE character sheet into a six-phase, four-direction walk sheet."""
    src = np.array(Image.open(io.BytesIO(src_png_bytes)).convert("RGBA"))
    out = np.zeros((232, len(cols) * 58, 4), dtype=np.uint8)
    for r in range(4):
        sy0 = (row_offset + r) * 64
        for ci, c in enumerate(cols):
            sx0 = c * 64
            cell = src[sy0 : sy0 + 64, sx0 : sx0 + 64]
            ys, xs = np.where(cell[:, :, 3] > 20)
            if len(ys) == 0:
                continue
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            x0, x1 = int(xs.min()), int(xs.max()) + 1
            crop = cell[y0:y1, x0:x1]
            ch, cw = crop.shape[:2]
            scale = min(1.0, 56.0 / max(1, cw), 56.0 / max(1, ch))
            if scale < 1.0:
                nw = max(2, int(round(cw * scale)))
                nh = max(2, int(round(ch * scale)))
                crop = cv2.resize(crop, (nw, nh), interpolation=cv2.INTER_AREA)
                ch, cw = crop.shape[:2]
            dx = (58 - cw) // 2
            dy = max(0, 57 - ch)
            out[r * 58 + dy : r * 58 + dy + ch, ci * 58 + dx : ci * 58 + dx + cw] = crop
    return _png_bytes(out)


def _center_in_116(crop: Image.Image) -> np.ndarray:
    arr = np.array(crop.convert("RGBA"))
    ys, xs = np.where(arr[:, :, 3] > 20)
    if len(ys) == 0:
        return np.zeros((116, 116, 4), dtype=np.uint8)
    tight = crop.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    tw, th = tight.size
    if tw > 114 or th > 114:
        sc = min(114.0 / tw, 114.0 / th)
        tight = tight.resize((max(1, int(round(tw * sc))), max(1, int(round(th * sc)))), Image.NEAREST)
        tw, th = tight.size
    cell = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    cell.alpha_composite(tight, ((116 - tw) // 2, (116 - th) // 2))
    return np.array(cell, dtype=np.uint8)


def _grab_median(cap: cv2.VideoCapture, fps: float, times: list[float]) -> np.ndarray:
    frs = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
        ok, fr = cap.read()
        if ok:
            frs.append(fr[0:466, 428:852])
    return np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)


def _extract_video_cell_116(
    cap: cv2.VideoCapture,
    fps: float,
    fg_times: list[float],
    bg_times: list[float],
    roi_xyxy: tuple[int, int, int, int],
    diff_thr: int = 28,
    keep_largest: bool = True,
    min_luma: int = 0,
) -> np.ndarray:
    fg = _grab_median(cap, fps, fg_times)
    bg = _grab_median(cap, fps, bg_times)
    x0, y0, x1, y1 = roi_xyxy
    fg_c = fg[y0:y1, x0:x1]
    bg_c = bg[y0:y1, x0:x1]
    diff = np.abs(fg_c.astype(np.int16) - bg_c.astype(np.int16)).max(axis=2)
    mask = (diff > diff_thr).astype(np.uint8) * 255
    if min_luma > 0:
        luma = fg_c.max(axis=2)
        mask = np.where(luma >= min_luma, mask, 0).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    if keep_largest:
        n, lbl, st, _ = cv2.connectedComponentsWithStats(mask)
        if n > 1:
            lg = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            mask = np.where(lbl == lg, 255, 0).astype(np.uint8)
    ys, xs = np.where(mask > 0)
    if len(ys) == 0:
        raise RuntimeError(f"Video sprite extraction yielded 0 pixels for roi={roi_xyxy}")
    rgb = cv2.cvtColor(fg_c, cv2.COLOR_BGR2RGB)
    rgba = np.dstack([rgb, mask])
    crop = rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    nat_scale = 1.0 / (1.86 * SCALE_V)
    nw = max(2, min(114, int(round(crop.shape[1] * nat_scale))))
    nh = max(2, min(114, int(round(crop.shape[0] * nat_scale))))
    rs = cv2.resize(crop, (nw, nh), interpolation=cv2.INTER_AREA)
    rs[:, :, 3] = np.where(rs[:, :, 3] > 80, 255, 0).astype(np.uint8)
    out = np.zeros((116, 116, 4), dtype=np.uint8)
    px = (116 - nw) // 2
    py = (116 - nh) // 2
    out[py : py + nh, px : px + nw] = rs
    return out


def _pack_gate(atlas: np.ndarray) -> None:
    """Keep the original floor visible between the stone door and Elbis."""
    from story_backgrounds.place_v028 import read_map, render

    elbis = _load_cpk_png("550450104.cpk", "npc100012401.png")
    ruins = _load_cpk_png("845010100.cpk", "mapchip_madam_601.png")
    doc, _, sheets = read_map(MAP_297801_CPK)
    field = next(sm for sm in doc["submaps"] if sm["map_id"] == 11)
    corridor = render(field, sheets)
    # The opening in sm11 is 348 units wide. Use the same three native
    # stone panels as the source, at twice the tile size in the event.
    atlas[:58, 232:290] = np.asarray(elbis)[116:174, :58]
    atlas[116:, :174] = np.tile(np.asarray(ruins)[696:812, 754:812], (1, 3, 1))
    # A fixed foreground strip covers the sliding panel above the opening.
    atlas[116:214, 174:522] = corridor[157:255, 372:720]


def _gate_actors() -> list[dict[str, Any]]:
    # EN 1605 / 1786: fingertips at 366 + 12 * 1.86. Door bottom at 389.
    return [
        _obj("elbis_hold", 200005, 2, (488, 366), image_xy=POSE_ELBIS_HOLD),
        _obj("gate", 200007, 2, (372, 157), size=(174, 116), image_xy=GATE_PANEL,
             layer=1, scale=200),
        _obj("lintel", 200008, 2, (372, 157), size=(348, 98), image_xy=GATE_LINTEL,
             layer=2, scale=100),
    ]


def build_custom_assets() -> dict[str, bytes]:
    npc_raw = qse.extract_cpk_files(JP_PACK / "npc1.cpk", {"npc100000410.png", "npc100000610.png"})
    nich_bytes = build_walk_sheet_from_64x64(npc_raw["npc100000410.png"])
    sakr_bytes = build_walk_sheet_from_64x64(npc_raw["npc100000610.png"])

    galas01 = _load_cpk_png("550210205.cpk", "npc100007901.png")
    aldore01 = _load_cpk_png("550210203.cpk", "npc200100401.png")

    cap = cv2.VideoCapture(str(VIDEO_PATH))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    try:
        # Rope-bound Aldore soldiers (397800703)
        rope_l = _extract_video_cell_116(
            cap, fps,
            fg_times=[2000.0, 2005.0, 2010.0, 2015.0],
            bg_times=[1928.0, 1930.0, 1935.0],
            roi_xyxy=(134, 196, 206, 228),
            diff_thr=30,
            keep_largest=True,
        )
        rope_r = _extract_video_cell_116(
            cap, fps,
            fg_times=[2000.0, 2005.0, 2010.0, 2015.0],
            bg_times=[1928.0, 1930.0, 1935.0],
            roi_xyxy=(216, 196, 288, 228),
            diff_thr=30,
            keep_largest=True,
        )
        # 397800601 floating purple diamond seal crest
        purple_seal = _extract_video_cell_116(
            cap, fps,
            fg_times=[1545.0, 1548.0, 1551.0],
            bg_times=[1515.0, 1520.0, 1528.0],
            roi_xyxy=(120, 148, 174, 224),
            diff_thr=28,
            keep_largest=True,
        )
    finally:
        cap.release()

    pose_atlas = np.zeros((232, 580, 4), dtype=np.uint8)
    pose_atlas[0:116, 0:116] = np.array(galas01.crop((116, 0, 232, 116)))
    pose_atlas[0:116, 116:232] = _center_in_116(aldore01.crop((0, 0, 58, 58)))
    _pack_gate(pose_atlas)
    pose_atlas[0:116, 348:464] = rope_l
    pose_atlas[0:116, 464:580] = rope_r

    ring = native_frames("550450100.cpk", "mapchip_madam_102.png",
                         "d481e74f3c19e0b889319816652889e1151d7269f01d1e28ef74ff37a5304e5e",
                         [0, 522, 174, 174, 1, 3, 10], pack_dir=JP_PACK)
    boss_atlas = np.zeros((290, 522, 4), dtype=np.uint8)
    boss_atlas[:174] = np.concatenate(ring, axis=1)
    boss_atlas[174:, :116] = purple_seal

    return {
        FN_NICH: nich_bytes,
        FN_SAKR: sakr_bytes,
        FN_POSE: _png_bytes(pose_atlas),
        FN_BOSS: _png_bytes(boss_atlas),
    }


# ---------------------------------------------------------------------------
# Multi-chunk document merger (supports sm12->sm11, sm14->sm11->sm14, sm01->sm16)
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
        if "next_scene" in ch:
            progress, map_id, x, y = ch["next_scene"]
            script = director["pages"][0]["script"]
            if script[-1]["op"] != "end_scene" or ch.get("strip_end_scene"):
                raise ValueError("Expected one terminal command for a progress transition")
            script[-1] = {"op": "change_scene", "progress": progress, "map_id": map_id, "x": x, "y": y}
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
        if len({ev["event_id"] for ev in dirs + acts}) != len(dirs) + len(acts):
            raise ValueError(f"sm{mid}: director and actor event IDs must be unique")
        merged_maps.append({
            "map_id": mid,
            "width": m["width"],
            "height": m["height"],
            "events": dirs + acts,
        })

    all_lines: list[str] = []
    for _, txt_b, _, _ in compiled:
        all_lines.extend(ln for ln in txt_b.decode("utf-8").split("\r\n") if ln)

    ev_text = ("\r\n".join(all_lines) + "\r\n").encode("utf-8") if all_lines else b""
    # NPC-only dialogue resolves names from the map. As in 111020111.cpk,
    # emit zero bytes here. A CRLF-only row can abort a scene on re-entry.
    ev_teller = tel_bytes if tellers else b""
    enable_walk_cycles(merged_maps, extra_resources, {FN_NICH, FN_SAKR})
    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": start_map,
        "start_x": start_x,
        "start_y": start_y,
        "start_dir": start_dir,
        "extra_resources": extra_resources,
        "maps": merged_maps,
        "event_text": ev_text,
        "event_teller": ev_teller,
        "extra_files": extra_files,
    }


# ---------------------------------------------------------------------------
# Scene 1: 397800501 — 교차하는 운명 III (sm07 dragons_village_indoor, 31 dlgs)
# ---------------------------------------------------------------------------

def build_397800501(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_NICH}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (17, 24),
        "camera": {"pos": (983, 1414)},
        "bgm": BGM_CAVE1,  # 400303
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("olif", 200001, NPC_OLIF, (957, 1044), "down", visible=True),
            _npc("duke", 200002, NPC_DUKE, (899, 1044), "down", visible=True),
            _npc("lexa", 200003, NPC_LEXA, (899, 1102), "up", visible=True),
            _npc("merald", 200004, NPC_MERALD, (957, 1102), "up", visible=True),
            _npc("charie", 200005, NPC_CHARIE, (929, 1673), "up", visible=False),
            _npc("elbis", 200006, NPC_ELBIS, (972, 1701), "up", visible=False),
            _obj("nichol", 200007, 1, (888, 1701), size=(58, 58), visible=False, allow_dir_row=True),
        ],
        "steps": [
            {"dir": "nichol", "facing": "up", "sync": True},
            # EN 1098s: the panel already covers the unfinished southern edge.
            {"letterbox": True},
            {"wait": 10},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            _say(dm, "210001"),
            _say(dm, "210002"),
            {"parallel": [
                {"dir": "merald", "facing": "left"},
                {"dir": "lexa", "facing": "right"},
            ]},
            _say(dm, "210003"),
            # Stage below the open panel. EN 1124..1126: the three walk
            # north together, with Charie 28 world pixels ahead of the others.
            {"parallel": [
                _say(dm, "210004"),
                {"show": "charie"},
                {"show": "elbis"},
                {"show": "nichol"},
            ]},
            {"parallel": [
                {"move": "charie", "to_pos": (929, 1277), "speed": 20},
                {"move": "elbis", "to_pos": (972, 1305), "speed": 20},
                {"move": "nichol", "to_pos": (888, 1305), "speed": 20},
            ]},
            {"parallel": [
                {"dir": "lexa", "facing": "down"},
                {"dir": "merald", "facing": "down"},
            ]},
            {"wait": 54},
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            # EN 1143..1150: Lexa clears Duke's feet before addressing
            # Elbis. He steps forward on his own, then later with Charie.
            {"move": "lexa", "to_pos": (899, 1130), "speed": 14},
            _say(dm, "210008"),
            {"move": "elbis", "to_pos": (972, 1277), "speed": 14},
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            {"parallel": [
                {"dir": "lexa", "facing": "up"},
                {"dir": "merald", "facing": "up"},
            ]},
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            _say(dm, "210017"),
            {"parallel": [
                {"dir": "lexa", "facing": "down"},
                {"dir": "merald", "facing": "down"},
                {"move": "charie", "to_pos": (929, 1247), "speed": 14},
            ]},
            _say(dm, "210018"),
            {"move": "elbis", "to_pos": (972, 1247), "speed": 14},
            {"parallel": [
                {"dir": "charie", "facing": "right"},
                {"dir": "elbis", "facing": "left"},
            ]},
            _say(dm, "210019"),
            {"parallel": [
                {"dir": "charie", "facing": "up"},
                {"dir": "elbis", "facing": "up"},
            ]},
            _say(dm, "210020"),
            _say(dm, "210021"),
            _say(dm, "210022"),
            {"parallel": [
                {"dir": "elbis", "facing": "down"},
                {"dir": "charie", "facing": "down"},
            ]},
            _say(dm, "210023"),
            _say(dm, "210024"),
            _say(dm, "210025"),
            _say(dm, "210026"),
            {"parallel": [
                {"dir": "lexa", "facing": "up"},
                {"dir": "merald", "facing": "up"},
                {"dir": "charie", "facing": "up"},
                {"dir": "elbis", "facing": "up"},
            ]},
            _say(dm, "210027"),
            _say(dm, "210028"),
            _say(dm, "210029"),
            _say(dm, "210030"),
            {"parallel": [
                {"dir": "lexa", "facing": "down"},
                {"dir": "merald", "facing": "down"},
                {"dir": "elbis", "facing": "left"},
            ]},
            _say(dm, "210031"),
            {"bgm_fadeout": 60},
            {"wait": 16},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"letterbox": False},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_NICH: assets[FN_NICH]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 2: 397800502 — 수수께끼의 유적·내부 (sm11 ruins_corridor_open_gate, 12 dlgs)
# ---------------------------------------------------------------------------

def build_397800502(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_NICH}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 13),
        "camera": {"pos": (543, 767)},
        "bgm": BGM_BOG1,  # 400310
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("lexa", 200001, NPC_LEXA, (489, 1340), "up", visible=True),
            _npc("elbis", 200002, NPC_ELBIS, (431, 1398), "up", visible=True),
            _npc("merald", 200003, NPC_MERALD, (546, 1398), "up", visible=True),
            _npc("charie", 200004, NPC_CHARIE, (431, 1398), "up", visible=True),
            _obj("nichol", 200005, 1, (537, 1398), size=(58, 58), visible=True, allow_dir_row=True),
        ],
        "steps": [
            {"dir": "nichol", "facing": "up", "sync": True},
            # EN 1282..1289: enter from below during the fade. The rear pair
            # follow Lexa by 262 px (58 px + 102 ticks at 2 px/tick).
            {"parallel": [
                {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
                {"move": "lexa", "to_pos": (489, 484), "speed": 20},
                {"move": "elbis", "to_pos": (431, 543), "speed": 20},
                {"move": "merald", "to_pos": (546, 571), "speed": 20},
                {"wait": 102},
                {"move": "charie", "to_pos": (431, 746), "speed": 20},
                {"move": "nichol", "to_pos": (537, 746), "speed": 20},
            ]},
            {"parallel": [
                {"dir": "lexa", "facing": "down"},
                {"dir": "elbis", "facing": "right"},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            {"dir": "elbis", "facing": "up", "sync": True},
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            # EN 1306..1336s: turn to greet the pair as they step forward.
            {"parallel": [
                {"move": "charie", "to_pos": (431, 630), "speed": 16},
                {"move": "nichol", "to_pos": (537, 630), "speed": 16},
                {"dir": "elbis", "facing": "down"},
                {"dir": "merald", "facing": "down"},
            ]},
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            {"move": "charie", "to_pos": (431, 601), "speed": 12},
            _say(dm, "210008"),
            _say(dm, "210009"),
            {"move": "lexa", "to_pos": (489, 513), "speed": 12},
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            # EN 1358.4..1361.4: Lexa takes the first step alone, then the
            # next two follow her 62 and 92 px behind until the lintel.
            {"letterbox": False},
            {"move": "lexa", "to_pos": (489, 110), "speed": 20, "sync": False},
            {"wait": 16},
            {"move": "elbis", "to_pos": (431, 155), "speed": 20, "sync": False},
            {"move": "merald", "to_pos": (546, 180), "speed": 20, "sync": False},
            {"wait": 57},
            {"move": "charie", "to_pos": (431, 252), "speed": 20, "sync": False},
            {"move": "nichol", "to_pos": (537, 280), "speed": 20, "sync": False},
            {"wait": 80},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_NICH: assets[FN_NICH]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 3: 397800601 — 수수께끼를 푸는 여자 (sm12 ruins_altar_sanctum, 28 dlgs)
# ---------------------------------------------------------------------------

def _guardian(image_id: int, visible: bool) -> list[dict[str, Any]]:
    # EN 1496: the four poses advance every 10 film frames. The floor
    # pulses every 5, over the unlit engraving already in the terrain.
    # The empty circle and the occupied circle use the same animated cells.
    def circle(name, eid, shown):
        return dict(_obj(name, eid, image_id, (460, 574), size=(174, 174), image_xy=BOSS_RING,
                         visible=shown, layer=1, scale=100), anime_setting=1, anime_pattern=3, anime_frame=10)

    return [
        _npc("wraith", 200006, NPC_WRAITH, (444, 487), "down", size=(116, 116),
             visible=visible, scale=183, anime_setting=1),
        circle("ring", 200012, visible),
        circle("empty_ring", 200013, False),
    ]


def _occupy_ring(occupied: bool) -> dict[str, Any]:
    # Switch the whole pose in one tick so the floor never goes dark between blinks.
    action, other = ("show", "hide") if occupied else ("hide", "show")
    return {"parallel": [{other: "empty_ring"}, {action: "ring"}, {action: "wraith"}]}


def build_397800601(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_NICH}, {"id": 2, "name": FN_BOSS}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 13),
        "camera": {"pos": (544, 770)},
        "bgm": BGM_CAVE1,  # 400303 -> 400320
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("lexa", 200001, NPC_LEXA, (489, 428), "up", visible=True),
            _npc("elbis", 200002, NPC_ELBIS, (519, 514), "up", visible=True),
            _npc("merald", 200003, NPC_MERALD, (461, 514), "right", visible=True),
            _npc("charie", 200004, NPC_CHARIE, (519, 719), "up", visible=True),
            _obj("nichol", 200005, 1, (450, 719), size=(58, 58), visible=True, allow_dir_row=True),
            # Ruins wraith guardian + glowing cyan magic circle on center altar
            *_guardian(2, False),
            # The first pair splits from the centre, the second from the inner pair.
            *[_obj(f"seal{i}", 200006 + i, 2, (x, 396), size=(116, 116),
                   image_xy=BOSS_SEAL, visible=False, layer=3)
              for i, x in enumerate((350, 442, 442, 442, 534), 1)],
        ],
        "steps": [
            {"dir": "nichol", "facing": "up", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
            {"letterbox": True},
            _say(dm, "210001"),
            {"dir": "elbis", "facing": "left", "sync": True},
            _say(dm, "210002"),
            _say(dm, "210003"),
            {"parallel": [
                {"dir": "elbis", "facing": "up"},
                {"dir": "merald", "facing": "up"},
                {"move": "charie", "to_pos": (519, 689), "speed": 12},
            ]},
            _say(dm, "210004"),
            _say(dm, "210005"),
            {"move": "lexa", "to_pos": (489, 399), "speed": 12},
            _say(dm, "210006"),
            _say(dm, "210007"),
            {"move": "elbis", "to_pos": (519, 486), "speed": 12},
            _say(dm, "210008"),
            {"move": "merald", "to_pos": (461, 486), "speed": 12},
            _say(dm, "210009"),
            # EN 1403..1410s: read both sides of the inscription and report back.
            {"move": "lexa", "to_pos": (373, 399), "speed": 20},
            {"wait": 55},
            {"move": "lexa", "to_pos": (605, 399), "speed": 20},
            {"wait": 46},
            {"move": "lexa", "to_pos": (489, 399), "speed": 20},
            {"dir": "lexa", "facing": "down"},
            _say(dm, "210010"),
            # Time-skip black fade (seg0 -> seg1, t=1420.6..1421.6s)
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 20},
            {"teleport": "lexa", "to_pos": (489, 428)},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            {"dir": "lexa", "facing": "right", "sync": True},
            _say(dm, "210017"),
            {"dir": "lexa", "facing": "down", "sync": True},
            _say(dm, "210018"),
            # EN 1472.4..1477.2: circle, guardian and five reactions in turn.
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 10, "layer": 3, "hold": 6},
            {"system_se": 40},
            {"show": "empty_ring", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 10, "layer": 3, "hold": 6},
            {"wait": 148},
            {"system_se": 18},
            _occupy_ring(True),
            {"wait": 96},
            {"parallel": [
                {"dir": "elbis", "facing": "down"},
                {"dir": "merald", "facing": "down"},
                {"emote": "lexa", "kind": "exclamation", "frames": 45, "offset_y": -10},
                {"emote": "elbis", "kind": "exclamation", "frames": 45, "offset_y": -10},
                {"emote": "merald", "kind": "exclamation", "frames": 45, "offset_y": -10},
                {"emote": "charie", "kind": "exclamation", "frames": 45, "offset_y": -10},
                {"emote": "nichol", "kind": "exclamation", "frames": 45, "offset_y": -10},
            ]},
            {"bgm": BGM_FORTRESS1, "fade": 20},
            _say(dm, "210019"),
            _say(dm, "210020"),
            # EN 1504..1510: only the two by the entrance turn before lines 21 and 22.
            {"parallel": [
                {"dir": "charie", "facing": "down"},
                {"dir": "nichol", "facing": "down"},
            ]},
            _say(dm, "210021"),
            _say(dm, "210022"),
            # Sidestep the wraith on opposite sides of the magic circle before going south.
            {"parallel": [
                {"move": "lexa", "to_pos": (576, 718), "axis_order": 1, "speed": 33},
                {"move": "elbis", "to_pos": (619, 718), "axis_order": 1, "speed": 29},
                {"move": "merald", "to_pos": (372, 718), "axis_order": 1, "speed": 29},
                {"move": "charie", "to_pos": (517, 718), "speed": 18},
            ]},
            {"parallel": [
                {"dir": "lexa", "facing": "down"},
                {"dir": "elbis", "facing": "down"},
                {"dir": "merald", "facing": "down"},
                {"dir": "charie", "facing": "down"},
                {"dir": "nichol", "facing": "down"},
            ]},
            # All five are at the lower entrance by line 23.
            _say(dm, "210023"),
            {"parallel": [
                {"dir": "lexa", "facing": "up"},
                {"dir": "elbis", "facing": "up"},
                {"dir": "merald", "facing": "up"},
                {"dir": "charie", "facing": "up"},
                {"dir": "nichol", "facing": "up"},
            ]},
            _say(dm, "210024"),
            {"move": "elbis", "to_pos": (619, 689), "speed": 12},
            _say(dm, "210025"),
            {"move": "merald", "to_pos": (372, 689), "speed": 12},
            _say(dm, "210026"),
            {"move": "lexa", "to_pos": (576, 689), "speed": 12},
            _say(dm, "210027"),
            # EN 1539.7..1545.8: one, three, then five seals over the altar.
            {"fade": "out", "rgb": (255, 255, 255), "speed": 10, "layer": 3, "hold": 6},
            {"system_se": 40},
            {"show": "seal3", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 10, "layer": 3, "hold": 6},
            {"wait": 50},
            {"parallel": [
                {"show": "seal2"}, {"show": "seal4"},
                {"move": "seal2", "to_pos": (350, 396), "speed": 10, "animate": False, "face_dir": False},
                {"move": "seal4", "to_pos": (534, 396), "speed": 10, "animate": False, "face_dir": False},
            ]},
            {"wait": 52},
            {"parallel": [
                {"show": "seal1"}, {"show": "seal5"},
                {"move": "seal1", "to_pos": (258, 396), "speed": 10, "animate": False, "face_dir": False},
                {"move": "seal5", "to_pos": (626, 396), "speed": 10, "animate": False, "face_dir": False},
            ]},
            {"wait": 24},
            _say(dm, "210028"),
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_NICH: assets[FN_NICH], FN_BOSS: assets[FN_BOSS]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 4: 397800602 — 미움받아도 상관없어 (sm12 -> sm11, 25 dlgs)
# ---------------------------------------------------------------------------

def build_397800602(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_NICH},
        {"id": 2, "name": FN_POSE},
        {"id": 3, "name": FN_BOSS},
    ]

    # EN 1557.7..1559.4: only the guardian blinks, at roughly two ticks per state.
    blink = [_occupy_ring(False), {"wait": 2}, _occupy_ring(True), {"wait": 2}]
    # Chunk 1: sm12 altar sanctum — wraith defeated, party sprints south
    spec_sm12 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 14),
        "camera": {"pos": (544, 828)},
        "bgm": BGM_MACHINE1,  # 400321
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("lexa", 200001, NPC_LEXA, (577, 718), "up", visible=True),
            _npc("elbis", 200002, NPC_ELBIS, (490, 719), "up", visible=True),
            _npc("merald", 200003, NPC_MERALD, (402, 719), "up", visible=True),
            _npc("charie", 200004, NPC_CHARIE, (547, 778), "up", visible=True),
            _obj("nichol", 200005, 1, (437, 778), size=(58, 58), visible=True, allow_dir_row=True),
            *_guardian(3, True),
        ],
        "steps": [
            {"dir": "nichol", "facing": "up", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
            *(blink * 7),
            {"system_se": 47},
            *(blink * 17),
            _occupy_ring(False),
            {"wait": 44},
            {"system_se": 14},
            {"wait": 16},
            {"letterbox": True},
            # The circle goes dark as Charie's panel opens. Elbis faces the party.
            {"parallel": [
                _say(dm, "210001"),
                {"hide": "empty_ring"},
                {"wait": 106},
                {"move": "elbis", "to_pos": (490, 835), "speed": 30},
                {"wait": 33},
                {"dir": "lexa", "facing": "down"},
                {"dir": "merald", "facing": "down"},
                {"dir": "charie", "facing": "down"},
                {"dir": "nichol", "facing": "down"},
            ]},
            {"dir": "elbis", "facing": "up", "sync": True},
            _say(dm, "210002"),
            # EN 1570..1574s: run east first, then south down the stairs, clear of the pedestal.
            {"letterbox": False},
            {"move": "elbis", "to_pos": (606, 1230), "axis_order": 1, "speed": 30, "sync": False},
            {"wait": 26},
            {"move": "charie", "to_pos": (606, 1143), "axis_order": 1, "speed": 30, "sync": False},
            {"wait": 9},
            {"move": "lexa", "to_pos": (664, 1100), "axis_order": 1, "speed": 30, "sync": False},
            {"move": "nichol", "to_pos": (606, 1056), "axis_order": 1, "speed": 30, "sync": False},
            {"move": "merald", "to_pos": (606, 970), "axis_order": 1, "speed": 30},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            _move_map_cmd(11, 9, 12, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm11 sealed gate corridor — Elbis holds up the falling stone door
    spec_sm11 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 12),
        "camera": {"pos": (546, 755)},
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("lexa", 200001, NPC_LEXA, (488, 658), "up", visible=True),
            _npc("merald", 200002, NPC_MERALD, (344, 601), "up", visible=True),
            _npc("charie", 200003, NPC_CHARIE, (633, 601), "up", visible=True),
            _obj("nichol", 200004, 1, (290, 491), size=(58, 58), visible=True, allow_dir_row=True),
            *_gate_actors(),
        ],
        "steps": [
            {"dir": "nichol", "facing": "right", "sync": True},
            # The stone door is audible in the otherwise quiet corridor.
            {"se": 119},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 20},
            {"letterbox": True},
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            # The approach is in two steps. Lexa backs up when the music changes.
            {"move": "lexa", "to_pos": (488, 629), "speed": 14},
            _say(dm, "210007"),
            _say(dm, "210008"),
            {"move": "lexa", "to_pos": (488, 513), "speed": 20},
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            {"bgm": BGM_BONDS, "fade": 30},  # 400106 emotional shift
            {"move": "lexa", "to_pos": (488, 542), "speed": 14, "face_dir": False},
            _say(dm, "210012"),
            _say(dm, "210013"),
            {"dir": "lexa", "facing": "left", "sync": True},
            {"dir": "charie", "facing": "left", "sync": True},
            _say(dm, "210014"),
            {"move": "merald", "to_pos": (344, 571), "speed": 14},
            _say(dm, "210015"),
            _say(dm, "210016"),
            {"dir": "lexa", "facing": "up", "sync": True},
            {"dir": "charie", "facing": "up", "sync": True},
            _say(dm, "210017"),
            {"dir": "charie", "facing": "left", "sync": True},
            {"move": "merald", "to_pos": (459, 571), "speed": 14},
            {"dir": "merald", "facing": "up", "sync": True},
            {"parallel": [
                _say(dm, "210018"),
                {"emote": "lexa", "kind": "silence", "frames": 58, "offset_y": -10},
            ]},
            {"move": "lexa", "to_pos": (488, 513), "speed": 14},
            _say(dm, "210019"),
            {"dir": "lexa", "facing": "down", "sync": True},
            _say(dm, "210020"),
            {"dir": "lexa", "facing": "up", "sync": True},
            _say(dm, "210021"),
            _say(dm, "210022"),
            _say(dm, "210023"),
            # t=1707.4s: Nichol steps up toward the door -> 4 '!' emotes!
            {"dir": "charie", "facing": "up", "sync": True},
            {"move": "nichol", "to_pos": (425, 389), "speed": 22},
            {"dir": "nichol", "facing": "down", "sync": True},
            {"parallel": [
                {"dir": "lexa", "facing": "up"},
                {"dir": "merald", "facing": "up"},
                {"emote": "elbis_hold", "kind": "exclamation", "frames": 40, "offset_y": 10},
                {"emote": "lexa", "kind": "exclamation", "frames": 40, "offset_y": -10},
                {"emote": "merald", "kind": "exclamation", "frames": 40, "offset_y": -10},
                {"emote": "charie", "kind": "exclamation", "frames": 40, "offset_y": -10},
            ]},
            _say(dm, "210024"),
            _say(dm, "210025"),
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_sm12, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_sm11, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_NICH: assets[FN_NICH], FN_POSE: assets[FN_POSE], FN_BOSS: assets[FN_BOSS]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 397800701 — 동료와 신뢰 (sm14 -> sm11 flashback -> sm14, 36 dlgs)
# ---------------------------------------------------------------------------

def build_397800701(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_NICH}, {"id": 2, "name": FN_POSE}]

    # sm14 reserves 200000 and 200001 for its two directors. Lexa uses 200006 on both visits.
    # Chunk 1: sm14 dark forest west path (SWITCH_701 == 0)
    spec_sm14_a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (10, 13),
        "camera": {"pos": (599, 776)},
        "bgm": BGM_PORTTOWN,  # 400203
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("lexa", 200006, NPC_LEXA, (208, 658), "right", visible=True),
            _npc("elbis", 200002, NPC_ELBIS, (296, 577), "right", visible=True),
            _npc("merald", 200003, NPC_MERALD, (208, 601), "right", visible=True),
            _npc("charie", 200004, NPC_CHARIE, (208, 484), "right", visible=True),
            _obj("nichol", 200005, 1, (208, 579), size=(58, 58), visible=True, allow_dir_row=True),
        ],
        "steps": [
            {"dir": "nichol", "facing": "right", "sync": True},
            # EN 1729..1734: staggered west entrance at 120 px/s, first visit only.
            # Elbis is already emerging when the fade begins. The other four
            # start behind the leaves and finish in their post-flashback places.
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16, "sync": False},
            {"move": "elbis", "to_pos": (659, 577), "speed": 20, "sync": False},
            {"wait": 40},
            {"move": "charie", "to_pos": (558, 484), "speed": 20, "sync": False},
            {"wait": 30},
            {"move": "nichol", "to_pos": (547, 579), "speed": 20, "sync": False},
            {"wait": 62},
            {"move": "lexa", "to_pos": (529, 658), "speed": 20, "sync": False},
            {"wait": 56},
            {"dir": "elbis", "facing": "left", "sync": False},
            {"move": "merald", "to_pos": (428, 601), "speed": 20},
            {"letterbox": True},
            _say(dm, "210001"),
            # EN 1740s: the group turns to Nichol as Lexa addresses him.
            {"dir": "charie", "facing": "down", "sync": False},
            {"dir": "lexa", "facing": "up", "sync": False},
            {"dir": "nichol", "facing": "down", "sync": True},
            _say(dm, "210002"),
            {"dir": "nichol", "facing": "up", "sync": True},
            _say(dm, "210003"),
            _say(dm, "210004"),
            {"dir": "lexa", "facing": "right", "sync": False},
            {"dir": "nichol", "facing": "right", "sync": True},
            _say(dm, "210005"),
            # t=1759.4s: WHITE FADE into sm11 flashback!
            {"system_se": 105},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 24},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_701, "enable": 1}},
            _move_map_cmd(11, 9, 12, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm11 sealed gate rescue flashback
    spec_sm11_fb = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 12),
        "camera": {"pos": (546, 697)},
        "bgm": BGM_TEMPLE1,  # 400301
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("lexa", 200001, NPC_LEXA, (314, 542), "right", visible=True),
            _npc("merald", 200002, NPC_MERALD, (431, 543), "left", visible=True, layer=0),
            _npc("charie", 200003, NPC_CHARIE, (488, 485), "left", visible=True),
            _obj("nichol", 200004, 1, (579, 463), size=(58, 58), visible=True, allow_dir_row=True),
            *_gate_actors(),
            _npc("elbis_out", 200006, NPC_ELBIS, (488, 366), "down", visible=False),
            # The event format fixes the draw layer per actor. Merald must
            # pass behind the open door but stand in front as it closes.
            _npc("merald_out", 200009, NPC_MERALD, (488, 455), "right", visible=False),
        ],
        "steps": [
            {"dir": "nichol", "facing": "left", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 20},
            {"letterbox": True},
            # d6: Lexa wind boost on Merald
            {"se": 45},
            _bmb("battleEffect_map1", 1, "ev_map_zoldat_wind.bmb", 460, 620, scale=90, layer=7),
            {"wait": 36},
            _say(dm, "210006"),
            {"move": "charie", "to_pos": (517, 485), "speed": 16},
            {"dir": "charie", "facing": "up"},
            {"dir": "merald", "facing": "up"},
            {"dir": "nichol", "facing": "down", "sync": True},
            _say(dm, "210007"),
            # EN 1781..1788: Merald passes behind the raised gate.
            {"parallel": [
                {"move": "nichol", "to_pos": (576, 382), "speed": 26},
                {"move": "merald", "to_pos": (431, 273), "speed": 32},
                {"move": "lexa", "to_pos": (401, 498), "speed": 20},
                {"move": "charie", "to_pos": (576, 543), "speed": 20},
            ]},
            {"dir": "lexa", "facing": "up"},
            {"dir": "charie", "facing": "up"},
            {"dir": "nichol", "facing": "left", "sync": True},
            _say(dm, "210008"),
            {"parallel": [
                {"swap_pose": ("elbis_hold", "elbis_out")},
                {"move": "elbis_out", "to_pos": (488, 542), "speed": 30},
                {"move": "merald", "to_pos": (488, 455), "speed": 32},
                {"move": "nichol", "to_pos": (579, 463), "speed": 32},
            ]},
            # The door drops only after all five are clear, before line 9.
            {"swap_pose": ("merald", "merald_out")},
            {"dir": "lexa", "facing": "right"},
            {"dir": "charie", "facing": "left"},
            {"dir": "nichol", "facing": "up", "sync": True},
            {"se": 7},
            {"move": "gate", "to_pos": (372, 253), "speed": 48, "animate": False, "face_dir": False},
            {"se": 700},
            {"shake": {"power": 4, "speed": 5, "duration": 22}},
            _say(dm, "210009"),
            {"parallel": [
                {"move": "lexa", "to_pos": (431, 455), "speed": 20},
                {"move": "charie", "to_pos": (546, 543), "speed": 20},
            ]},
            {"dir": "lexa", "facing": "right"},
            {"dir": "merald_out", "facing": "left"},
            {"dir": "nichol", "facing": "down"},
            {"dir": "elbis_out", "facing": "right", "sync": True},
            {"emote": "charie", "kind": "note", "frames": 36, "offset_y": -10},
            _say(dm, "210010"),
            # t=1806.6s: WHITE FADE back to sm14!
            {"system_se": 105},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 28},
            _move_map_cmd(14, 10, 13, ebc.DIR_DOWN),
        ],
    }

    # Chunk 3: sm14 revisit (SWITCH_701 == 1) — Elbis/Charie/Nichol leave, Lexa & Merald heart-to-heart
    spec_sm14_b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (10, 13),
        "camera": {"pos": (599, 776)},
        "bgm": BGM_PORTTOWN,  # 400203 -> 400106
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("lexa", 200006, NPC_LEXA, (529, 658), "up", visible=True),
            _npc("elbis", 200002, NPC_ELBIS, (659, 577), "left", visible=True),
            _npc("merald", 200003, NPC_MERALD, (428, 601), "right", visible=True),
            _npc("charie", 200004, NPC_CHARIE, (558, 484), "down", visible=True),
            _obj("nichol", 200005, 1, (547, 579), size=(58, 58), visible=True, allow_dir_row=True),
        ],
        "steps": [
            {"dir": "lexa", "facing": "right", "sync": False},
            {"dir": "nichol", "facing": "down", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 20},
            {"letterbox": True},
            _say(dm, "210011"),
            {"dir": "lexa", "facing": "up", "sync": True},
            _say(dm, "210012"),
            _say(dm, "210013"),
            {"dir": "nichol", "facing": "right", "sync": True},
            _say(dm, "210014"),
            {"dir": "nichol", "facing": "down", "sync": True},
            _say(dm, "210015"),
            # EN 1835..1843s: Elbis steps closer, then Charie speaks from behind Nichol.
            {"parallel": [
                {"move": "elbis", "to_pos": (613, 577), "speed": 16},
                {"dir": "nichol", "facing": "right"},
            ]},
            _say(dm, "210016"),
            {"parallel": [
                {"dir": "nichol", "facing": "up"},
                {"move": "charie", "to_pos": (558, 513), "speed": 14},
            ]},
            _say(dm, "210017"),
            # EN 1844..1851s: Lexa starts after the others, then turns back to Merald.
            {"move": "elbis", "to_pos": (960, 577), "speed": 20, "sync": False},
            {"wait": 32},
            {"move": "charie", "to_pos": (960, 513), "speed": 20, "sync": False},
            {"wait": 28},
            {"move": "nichol", "to_pos": (960, 579), "speed": 20, "sync": False},
            {"wait": 18},
            {"move": "lexa", "to_pos": (647, 658), "speed": 20, "sync": False},
            {"wait": 48},
            {"parallel": [
                _say(dm, "210018"),
                {"wait": 44},
                {"dir": "lexa", "facing": "left"},
            ]},
            {"parallel": [
                {"hide": "elbis"},
                {"hide": "charie"},
                {"hide": "nichol"},
                {"move": "lexa", "to_pos": (647, 601), "speed": 20},
            ]},
            {"bgm_fadeout": 60},
            {"move": "lexa", "to_pos": (531, 601), "speed": 20},
            {"camera": {"to_pos": (542, 776), "speed": 10}},
            {"parallel": [
                {"dir": "lexa", "facing": "left"},
                {"dir": "merald", "facing": "right"},
            ]},
            _say(dm, "210019"),
            {"bgm": BGM_BONDS, "fade": 30},  # 400106
            _say(dm, "210020"),
            _say(dm, "210021"),
            {"dir": "merald", "facing": "down"},
            _say(dm, "210022"),
            _say(dm, "210023"),
            {"move": "lexa", "to_pos": (502, 601), "speed": 12},
            _say(dm, "210024"),
            {"dir": "lexa", "facing": "down", "sync": True},
            _say(dm, "210025"),
            {"dir": "merald", "facing": "right", "sync": True},
            _say(dm, "210026"),
            {"dir": "lexa", "facing": "left", "sync": True},
            _say(dm, "210027"),
            {"move": "lexa", "to_pos": (502, 630), "speed": 12},
            {"dir": "merald", "facing": "down"},
            _say(dm, "210028"),
            _say(dm, "210029"),
            _say(dm, "210030"),
            {"move": "lexa", "to_pos": (502, 601), "speed": 12},
            {"parallel": [
                {"dir": "lexa", "facing": "left"},
                {"dir": "merald", "facing": "right"},
            ]},
            _say(dm, "210031"),
            _say(dm, "210032"),
            {"dir": "merald", "facing": "down", "sync": True},
            _say(dm, "210033"),
            _say(dm, "210034"),
            {"dir": "merald", "facing": "right", "sync": True},
            _say(dm, "210035"),
            # 1917..1924: Lexa leaves first. Merald watches, speaks alone, then follows.
            {"move": "lexa", "to_pos": (920, 601), "speed": 25, "sync": False},
            {"wait": 51},
            {"emote": "merald", "kind": "silence", "frames": 56, "offset_y": -10},
            {"hide": "lexa", "sync": True},
            _say(dm, "210036"),
            {"letterbox": False},
            {"move": "merald", "to_pos": (900, 601), "speed": 27},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_701, "enable": 0}},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_sm14_a, "director_eid": 200000, "switch": (SWITCH_701, 0), "strip_end_scene": True},
            {"spec": spec_sm11_fb, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_sm14_b, "director_eid": 200001, "switch": (SWITCH_701, 1), "strip_end_scene": False},
        ],
        extra_res,
        {FN_NICH: assets[FN_NICH], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 6: 397800702 — 원치 않은 만남 (sm15 dark_forest_narrow_clearing, 11 dlgs)
# ---------------------------------------------------------------------------

def build_397800702(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_NICH}, {"id": 2, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 15,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 13),
        "camera": {"pos": (544, 772)},
        "bgm": BGM_ARMY,  # 400108 -> 400302
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("ald1", 200001, NPC_ALDORE, (430, 468), "down", visible=True),
            _npc("ald2", 200002, NPC_ALDORE, (548, 427), "down", visible=True),
            _npc("lexa", 200003, NPC_LEXA, (431, 960), "up", visible=True),
            _npc("elbis", 200004, NPC_ELBIS, (517, 920), "up", visible=True),
            _npc("merald", 200005, NPC_MERALD, (372, 950), "up", visible=True),
            _npc("charie", 200006, NPC_CHARIE, (489, 1020), "up", visible=True),
            _obj("nichol", 200007, 1, (579, 980), size=(58, 58), visible=True, allow_dir_row=True),
            # Knocked-out Aldore soldiers (genuine npc200100401.png, left & mirrored right)
            _obj("ko1", 200008, 2, (382, 430), size=(116, 116), image_xy=POSE_ALDORE_KO, visible=False, layer=1, revers=0),
            _obj("ko2", 200009, 2, (500, 430), size=(116, 116), image_xy=POSE_ALDORE_KO, visible=False, layer=1, revers=1),
        ],
        "steps": [
            {"dir": "nichol", "facing": "up", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            # Party walks into the narrow clearing; Aldore patrol spots them!
            {"parallel": [
                {"move": "elbis", "to_pos": (517, 665), "speed": 22},
                {"move": "lexa", "to_pos": (431, 752), "speed": 22},
                {"move": "merald", "to_pos": (372, 694), "speed": 22},
                {"move": "charie", "to_pos": (489, 782), "speed": 22},
                {"move": "nichol", "to_pos": (579, 724), "speed": 22},
            ]},
            {"emote": "ald1", "kind": "exclamation", "frames": 38, "offset_y": -10},
            {"letterbox": True},
            {"parallel": [_say(dm, "210001"), {"wait": 48}, {"system_se": 4}]},
            _say(dm, "210002"),
            # EN 1938..1949s: Elbis and Merald advance on separate lines.
            {"move": "elbis", "to_pos": (517, 607), "speed": 20},
            _say(dm, "210003"),
            {"move": "merald", "to_pos": (401, 665), "speed": 16},
            {"dir": "merald", "facing": "up"},
            _say(dm, "210004"),
            {"move": "ald2", "to_pos": (548, 468), "speed": 16},
            {"parallel": [_say(dm, "210005"), {"wait": 54}, {"system_se": 4}]},
            # t=1953s: Brief fade-out/in for the swift defeat of the two Aldore soldiers
            {"fade": "out", "rgb": (0, 0, 0), "speed": 5, "layer": 3, "hold": 24},
            {"bgm": BGM_FOREST1, "fade": 20},  # 400302
            {"parallel": [
                {"hide": "ald1"},
                {"hide": "ald2"},
                {"show": "ko1"},
                {"show": "ko2"},
                {"teleport": "lexa", "to_pos": (459, 722)},
                {"teleport": "charie", "to_pos": (546, 782)},
                {"teleport": "nichol", "to_pos": (580, 700)},
                {"dir": "elbis", "facing": "up"},
                {"dir": "merald", "facing": "up"},
                {"dir": "lexa", "facing": "up"},
                {"dir": "charie", "facing": "up"},
                {"dir": "nichol", "facing": "up"},
            ]},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 5, "layer": 3, "hold": 16},
            _say(dm, "210006"),
            {"dir": "merald", "facing": "right", "sync": False},
            {"dir": "elbis", "facing": "down"},
            _say(dm, "210007"),
            {"parallel": [
                {"dir": "lexa", "facing": "left"},
                {"dir": "elbis", "facing": "left"},
                {"dir": "charie", "facing": "left"},
                {"dir": "nichol", "facing": "left"},
            ]},
            _say(dm, "210008"),
            {"dir": "lexa", "facing": "up", "sync": False},
            {"dir": "elbis", "facing": "down", "sync": True},
            _say(dm, "210009"),
            {"parallel": [
                {"dir": "charie", "facing": "up"},
                {"dir": "nichol", "facing": "up"},
            ]},
            _say(dm, "210010"),
            {"dir": "elbis", "facing": "up", "sync": False},
            {"dir": "merald", "facing": "up", "sync": True},
            {"parallel": [
                _say(dm, "210011"),
                {"emote": "charie", "kind": "sweat", "frames": 38, "offset_y": -10},
            ]},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_NICH: assets[FN_NICH], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 7: 397800703 — ……안 하겠지? (sm15 dark_forest_narrow_clearing, 8 dlgs)
# ---------------------------------------------------------------------------

def build_397800703(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_NICH}, {"id": 2, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 15,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 13),
        "camera": {"pos": (544, 772)},
        "bgm": BGM_FOREST1,  # 400302
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("lexa", 200001, NPC_LEXA, (459, 722), "up", visible=True),
            _npc("elbis", 200002, NPC_ELBIS, (517, 607), "up", visible=True),
            _npc("merald", 200003, NPC_MERALD, (401, 665), "right", visible=True),
            _npc("charie", 200004, NPC_CHARIE, (546, 782), "up", visible=True),
            _obj("nichol", 200005, 1, (580, 700), size=(58, 58), visible=True, allow_dir_row=True),
            # Rope-bound Aldore soldiers stripped of their armor!
            _obj("rope1", 200006, 2, (370, 428), size=(116, 116), image_xy=POSE_ROPE_L, visible=True, layer=1),
            _obj("rope2", 200007, 2, (500, 428), size=(116, 116), image_xy=POSE_ROPE_R, visible=True, layer=1),
        ],
        "steps": [
            {"dir": "nichol", "facing": "up", "sync": True},
            # EN 1988.7 / 1989.4: the soldiers are bound during the transition.
            {"parallel": [
                {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
                {"se": 101}, {"wait": 40}, {"se": 101},
            ]},
            {"letterbox": True},
            {"parallel": [
                _say(dm, "210001"),
                {"emote": "lexa", "kind": "thumbs", "frames": 36, "offset_y": -10},
            ]},
            {"dir": "elbis", "facing": "down", "sync": True},
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            {"parallel": [
                {"dir": "lexa", "facing": "right"},
                {"dir": "nichol", "facing": "left"},
            ]},
            _say(dm, "210005"),
            _say(dm, "210006"),
            # Elbis walks over to Nichol to hand him the uniforms
            {"move": "elbis", "to_pos": (580, 607), "speed": 14},
            {"dir": "nichol", "facing": "up", "sync": True},
            {"move": "elbis", "to_pos": (580, 642), "speed": 12},
            _say(dm, "210007"),
            _say(dm, "210008"),
            # EN 2037..2044s: split around the two bound soldiers before heading north.
            {"letterbox": False},
            {"move": "elbis", "to_pos": (751, 145), "axis_order": 1, "speed": 20, "sync": False},
            {"wait": 20},
            {"move": "merald", "to_pos": (285, 145), "axis_order": 1, "speed": 20, "sync": False},
            {"wait": 9},
            {"move": "nichol", "to_pos": (722, 170), "axis_order": 1, "speed": 20, "sync": False},
            {"wait": 12},
            {"move": "lexa", "to_pos": (314, 215), "axis_order": 1, "speed": 20, "sync": False},
            {"move": "charie", "to_pos": (695, 270), "axis_order": 1, "speed": 20},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_NICH: assets[FN_NICH], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 8: 397800801 — 재회를 바라며 (sm01 canyon -> sm16 coastal bay, 36 dlgs)
# ---------------------------------------------------------------------------

def build_397800801(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_NICH}, {"id": 2, "name": FN_POSE}]

    # Chunk 1: sm01 canyon_split_grass — farewell, Galas & Aldore squad ambush, trio decoys!
    spec_sm01 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (13, 14),
        # Keep the 640 px viewport inside the filmed strip (x=232..1087).
        "camera": {"pos": (767, 824)},
        "bgm": BGM_WAY1,  # 400308 -> 400320 -> 400315
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("lexa", 200001, NPC_LEXA, (695, 841), "up", visible=True),
            _npc("elbis", 200002, NPC_ELBIS, (637, 939), "up", visible=True),
            _npc("merald", 200003, NPC_MERALD, (667, 1010), "up", visible=True),
            _npc("charie", 200004, NPC_CHARIE, (812, 1006), "up", visible=True),
            _obj("nichol", 200005, 1, (784, 876), size=(58, 58), visible=True, allow_dir_row=True),
            # Galas + Galas sword-on-shoulder pose + Aldore squad + messenger (spawn offscreen south dy>=480)
            _npc("galas", 200006, NPC_GALAS, (723, 1400), "up", visible=False),
            _obj("galas_swd", 200007, 2, (665, 528), size=(116, 116), image_xy=POSE_GALAS_SWD, visible=False, layer=2),
            _npc("cmdr", 200008, NPC_ALDORE, (636, 1420), "up", visible=False),
            _npc("sld1", 200009, NPC_ALDORE, (607, 1450), "up", visible=False),
            _npc("sld2", 200010, NPC_ALDORE, (665, 1450), "up", visible=False),
            _npc("sld3", 200011, NPC_ALDORE, (810, 1420), "up", visible=False),
            _npc("sld4", 200012, NPC_ALDORE, (781, 1450), "up", visible=False),
            _npc("sld5", 200013, NPC_ALDORE, (839, 1450), "up", visible=False),
            _npc("msgr", 200014, NPC_ALDORE, (723, 1460), "up", visible=False),
        ],
        "steps": [
            {"dir": "nichol", "facing": "up", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            # Party walks up into canyon split clearing
            {"parallel": [
                {"move": "lexa", "to_pos": (695, 625), "speed": 22},
                {"move": "elbis", "to_pos": (637, 683), "speed": 22},
                {"move": "merald", "to_pos": (667, 772), "speed": 22},
                {"move": "charie", "to_pos": (812, 742), "speed": 22},
                {"move": "nichol", "to_pos": (784, 662), "speed": 22},
            ]},
            {"parallel": [
                {"dir": "lexa", "facing": "down"},
                {"dir": "elbis", "facing": "right"},
                {"dir": "merald", "facing": "right"},
                {"dir": "charie", "facing": "left"},
                {"dir": "nichol", "facing": "left"},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            {"dir": "lexa", "facing": "right", "sync": True},
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            {"dir": "lexa", "facing": "down", "sync": False},
            {"dir": "charie", "facing": "up"},
            _say(dm, "210005"),
            _say(dm, "210006"),
            # EN 2078..2094s: Elbis and Merald approach the two escorts in turn.
            {"parallel": [
                {"move": "elbis", "to_pos": (666, 683), "speed": 15},
                {"dir": "charie", "facing": "left"},
                {"dir": "lexa", "facing": "right"},
            ]},
            _say(dm, "210007"),
            {"parallel": [
                {"move": "merald", "to_pos": (725, 772), "speed": 12},
                {"dir": "nichol", "facing": "down"},
            ]},
            {"dir": "merald", "facing": "up"},
            _say(dm, "210008"),
            {"dir": "nichol", "facing": "left"},
            _say(dm, "210009"),
            {"dir": "merald", "facing": "right"},
            _say(dm, "210010"),
            # EN 2094..2103: the escorts turn north before heading east above the rock.
            # The decoys wait, then follow the grass to the west, below the northern wall.
            {"parallel": [
                {"move": "nichol", "to_pos": (1094, 628), "speed": 22},
                {"move": "charie", "to_pos": (1094, 662), "speed": 22},
            ]},
            {"wait": 57},
            {"parallel": [
                {"move": "lexa", "to_pos": (347, 597), "speed": 24},
                {"move": "elbis", "to_pos": (313, 656), "speed": 24},
                {"move": "merald", "to_pos": (448, 632), "speed": 24},
            ]},
            {"move": "merald", "to_pos": (289, 538), "speed": 28},
            {"parallel": [
                {"hide": "charie"},
                {"hide": "nichol"},
                {"dir": "lexa", "facing": "right"},
                {"dir": "elbis", "facing": "right"},
                {"dir": "merald", "facing": "right"},
            ]},
            # Camera pans down slightly; Galas & Aldore squad march up from south!
            {"bgm": BGM_FORTRESS1, "fade": 20},  # 400320
            {"camera": {"to_pos": (767, 894), "speed": 10}},
            {"parallel": [
                {"show": "galas"},
                {"show": "cmdr"},
                {"show": "sld1"},
                {"show": "sld2"},
                {"show": "sld3"},
                {"show": "sld4"},
                {"show": "sld5"},
                {"move": "galas", "to_pos": (723, 663), "speed": 22},
                {"move": "cmdr", "to_pos": (636, 721), "speed": 22},
                {"move": "sld1", "to_pos": (607, 779), "speed": 22},
                {"move": "sld2", "to_pos": (665, 779), "speed": 22},
                {"move": "sld3", "to_pos": (810, 721), "speed": 22},
                {"move": "sld4", "to_pos": (781, 779), "speed": 22},
                {"move": "sld5", "to_pos": (839, 779), "speed": 22},
            ]},
            # EN 2112..2121: Galas addresses the commander on his left.
            {"dir": "galas", "facing": "left"},
            {"dir": "cmdr", "facing": "right", "sync": True},
            _say(dm, "210011"),
            {"parallel": [
                _say(dm, "210012"),
                {"emote": "cmdr", "kind": "panic_sweat", "frames": 45, "offset_y": -10},
            ]},
            # Aldore Messenger sprints up from bottom
            {"parallel": [
                {"show": "msgr"},
                {"move": "msgr", "to_pos": (723, 850), "speed": 28},
            ]},
            {"dir": "galas", "facing": "down", "sync": True},
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            # EN 2130.7..2137.6: react, turn, and take half a tile north.
            {"parallel": [
                _say(dm, "210016"),
                {"emote": "galas", "kind": "exclamation", "frames": 78, "offset_y": -10},
                {"wait": 96},
                {"dir": "galas", "facing": "up"},
                {"wait": 42},
                {"move": "galas", "to_pos": (723, 634), "speed": 10},
            ]},
            # The sword is held between lines, from 2138.53 to 2140.90.
            # Its 116 px cell is bottom-aligned to the new standing position.
            {"wait": 54},
            {"system_se": 4},
            {"swap_pose": ("galas", "galas_swd")},
            {"wait": 142},
            {"dir": "galas", "facing": "down"},
            {"se": 181},
            {"swap_pose": ("galas_swd", "galas")},
            {"wait": 72},
            _say(dm, "210017"),
            # EN 2147..2151: leave the middle lane open for Galas, then
            # send the messenger after him once he has passed the sentries.
            {"move": "msgr", "to_pos": (665, 850), "speed": 24},
            {"parallel": [
                *[{"dir": who, "facing": "right"} for who in ("cmdr", "sld1", "sld2", "msgr")],
                *[{"dir": who, "facing": "left"} for who in ("sld3", "sld4", "sld5")],
            ]},
            _say(dm, "210018"),
            {"move": "galas", "to_pos": (723, 1400), "speed": 32, "sync": False},
            {"wait": 96},
            {"move": "msgr", "to_pos": (723, 850), "speed": 32, "sync": False},
            {"wait": 20},
            {"move": "msgr", "to_pos": (723, 1460), "speed": 32},
            {"parallel": [
                {"hide": "galas"},
                {"hide": "msgr"},
            ]},
            {"parallel": [
                *[{"dir": who, "facing": "up"} for who in ("sld1", "sld2", "sld3", "sld4", "sld5")],
                {"move": "cmdr", "to_pos": (723, 721), "speed": 20},
            ]},
            {"parallel": [
                {"camera": {"to_pos": (767, 779), "speed": 10}},
                {"move": "cmdr", "to_pos": (723, 605), "speed": 16},
            ]},
            {"dir": "cmdr", "facing": "left"},
            _say(dm, "210019"),
            # EN 2161..2167: march north onto the trail, then east. Keep both
            # staggered files above the dialogue window until Lexa calls out.
            {"parallel": [
                {"move": "cmdr", "to_pos": (955, 605), "speed": 13},
                {"move": "sld1", "to_pos": (839, 605), "speed": 18},
                {"move": "sld2", "to_pos": (868, 634), "speed": 16},
                {"move": "sld3", "to_pos": (984, 634), "speed": 13},
                {"move": "sld4", "to_pos": (839, 663), "speed": 10},
                {"move": "sld5", "to_pos": (955, 663), "speed": 12},
            ]},
            {"bgm_fadeout": 60},
            {"parallel": [
                _say(dm, "210020"),
                *[{"emote": who, "kind": "exclamation", "frames": 38, "offset_y": -10}
                  for who in ("cmdr", "sld1", "sld2", "sld3", "sld4", "sld5")],
            ]},
            {"parallel": [
                {"dir": "cmdr", "facing": "left"},
                {"dir": "sld1", "facing": "left"},
                {"dir": "sld2", "facing": "left"},
                {"dir": "sld3", "facing": "left"},
                {"dir": "sld4", "facing": "left"},
                {"dir": "sld5", "facing": "left"},
            ]},
            {"camera": {"to_pos": (553, 779), "speed": 14}},
            {"bgm": BGM_MOUNTAINS1, "fade": 20},  # 400315
            _say(dm, "210021"),
            {"dir": "merald", "facing": "down"},
            _say(dm, "210022"),
            # EN 2178..2192s: Lexa steps east, calls out, then turns to Elbis.
            {"parallel": [
                {"move": "lexa", "to_pos": (405, 597), "speed": 17},
                {"dir": "merald", "facing": "right"},
            ]},
            _say(dm, "210023"),
            {"dir": "lexa", "facing": "left"},
            _say(dm, "210024"),
            {"parallel": [
                _say(dm, "210025"),
                {"emote": "elbis", "kind": "thumbs", "frames": 50, "offset_y": -10},
                {"dir": "merald", "facing": "down"},
            ]},
            {"dir": "merald", "facing": "right"},
            _say(dm, "210026"),
            # EN 2193..2202: everyone veers west along the trail, never down the cliff.
            {"parallel": [
                {"move": "lexa", "to_pos": (128, 565), "speed": 30},
                {"move": "elbis", "to_pos": (128, 602), "speed": 27},
                {"move": "merald", "to_pos": (128, 538), "speed": 32},
            ]},
            _say(dm, "210027"),
            {"parallel": [
                {"move": "cmdr", "to_pos": (128, 570), "speed": 36},
                {"move": "sld1", "to_pos": (128, 597), "speed": 35},
                {"move": "sld2", "to_pos": (128, 628), "speed": 33},
                {"move": "sld3", "to_pos": (128, 618), "speed": 34},
                {"move": "sld4", "to_pos": (128, 588), "speed": 32},
                {"move": "sld5", "to_pos": (128, 602), "speed": 32},
            ]},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 24},
            _move_map_cmd(16, 9, 22, ebc.DIR_UP),
        ],
    }

    # Chunk 2: sm16 coastal_peninsula_calm_bay — post-chase breather & return to Madam's Manor
    spec_sm16 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 16,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 22),
        "camera": {"pos": (544, 1210)},
        "bgm": BGM_WAY1,  # 400308
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("lexa", 200001, NPC_LEXA, (498, 1231), "up", visible=True),
            _npc("elbis", 200002, NPC_ELBIS, (546, 1411), "up", visible=True),
            _npc("merald", 200003, NPC_MERALD, (431, 1531), "up", visible=True),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
            # EN 2204..2211: the party outruns the northbound camera.
            # Turn after Merald arrives while the pan finishes on the bay.
            {"parallel": [
                {"camera": {"to_pos": (544, 856), "speed": 10}},
                {"move": "lexa", "to_pos": (498, 625), "speed": 30},
                {"move": "elbis", "to_pos": (546, 712), "speed": 30},
                {"move": "merald", "to_pos": (431, 742), "speed": 30},
                {"wait": 270},
                {"dir": "lexa", "facing": "down"},
                {"dir": "elbis", "facing": "down"},
                {"dir": "merald", "facing": "down"},
            ]},
            {"letterbox": True},
            _say(dm, "210028"),
            _say(dm, "210029"),
            # EN 2223..2241s: first Merald steps closer, then Lexa turns away.
            {"move": "merald", "to_pos": (431, 712), "speed": 10},
            {"dir": "elbis", "facing": "left"},
            _say(dm, "210030"),
            {"dir": "merald", "facing": "right"},
            _say(dm, "210031"),
            {"parallel": [
                {"dir": "lexa", "facing": "up"},
                {"dir": "merald", "facing": "up"},
                {"dir": "elbis", "facing": "up"},
                _say(dm, "210032"),
                {"wait": 100},
                {"dir": "merald", "facing": "right"},
                {"dir": "elbis", "facing": "left"},
            ]},
            # t=2239.5s: Twin smile emotes on Elbis & Merald!
            {"parallel": [
                {"emote": "elbis", "kind": "smile", "frames": 40, "offset_y": -10},
                {"emote": "merald", "kind": "smile", "frames": 40, "offset_y": -10},
            ]},
            {"parallel": [
                {"dir": "lexa", "facing": "down"},
                {"dir": "merald", "facing": "up"},
                {"dir": "elbis", "facing": "up"},
            ]},
            _say(dm, "210033"),
            {"move": "elbis", "to_pos": (546, 567), "speed": 15},
            {"dir": "lexa", "facing": "up"},
            _say(dm, "210034"),
            _say(dm, "210035"),
            {"move": "merald", "to_pos": (431, 596), "speed": 16},
            {"parallel": [
                {"dir": "merald", "facing": "right"},
                {"dir": "lexa", "facing": "left"},
                {"dir": "elbis", "facing": "left"},
            ]},
            _say(dm, "210036"),
            {"letterbox": False},
            # EN 2262..2265s: stagger the westward departure while the view drifts north.
            {"camera": {"to_pos": (544, 796), "speed": 5}, "sync": False},
            {"wait": 42},
            {"move": "merald", "to_pos": (145, 596), "speed": 20, "sync": False},
            {"wait": 27},
            {"move": "lexa", "to_pos": (145, 625), "speed": 20, "sync": False},
            {"wait": 25},
            {"move": "elbis", "to_pos": (145, 567), "speed": 20, "sync": False},
            {"wait": 62},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_sm01, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_sm16, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_NICH: assets[FN_NICH], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 9: 397800802 — 교차하는 운명·그 후 1/3 (SILENT, sm17 desert INN town)
# ---------------------------------------------------------------------------

def build_397800802(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_NICH}, {"id": 2, "name": FN_SAKR}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 22),
        "camera": {"pos": (544, 1248)},
        "bgm": BGM_WAY1,  # 400308
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
        "letterbox": False,
        "actors": [
            # Nichol enters from west side of desert INN plaza, walks north to reunite with Sakura & Sol!
            _obj("nichol", 200001, 1, (174, 1450), size=(58, 58), visible=True, allow_dir_row=True),
            _obj("sakura", 200002, 2, (609, 640), size=(58, 58), visible=True, allow_dir_row=True),
            _npc("sol", 200003, NPC_SOL, (576, 480), "down", visible=True),
            # Ambient desert townspeople
            _npc("twn_w", 200004, NPC_TWN_WOM, (657, 1346), "down", visible=True),
            _npc("twn_m", 200005, NPC_TWN_MAN, (657, 1432), "up", visible=True),
            _npc("twn_c", 200006, NPC_TWN_CLOAK, (812, 1551), "left", visible=True),
            _npc("kid_b", 200007, NPC_TWN_BOY, (162, 820), "right", visible=True),
            _npc("kid_g", 200008, NPC_TWN_GIRL, (94, 820), "right", visible=True),
        ],
        "steps": [],
    }

    # The recording pans continuously while the actors stop and turn. Keep the
    # pan independent of their sync points. 1 tile = 58 px, speed 20 = 2 px/tick.
    # In this player axis_order=0 finishes Y before X. The first bend clears
    # the inn wall and the second puts Nichol between the two rows of posts.
    spec["steps"] = [
        {"dir": "nichol", "facing": "right"},
        {"dir": "sakura", "facing": "down", "sync": True},
        {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 0, "sync": False},
        {"camera": {"to_pos": (544, 764), "speed": 5}, "sync": False},
        {"move": "nichol", "to_pos": (406, 1450), "speed": 20, "sync": False},
        {"move": "sakura", "to_pos": (609, 696), "speed": 4, "sync": False},
        {"wait": 117},
        {"move": "nichol", "to_pos": (580, 1392), "speed": 20, "axis_order": 0, "sync": False},
        {"move": "twn_c", "to_pos": (232, 1551), "speed": 25, "sync": False},
        {"wait": 230},
        {"emote": "sakura", "kind": "exclamation", "frames": 36, "offset_y": -10, "sync": False},
        {"wait": 50},
        {"move": "sakura", "to_pos": (609, 812), "speed": 30, "sync": False},
        {"wait": 108},
        {"emote": "nichol", "kind": "exclamation", "frames": 36, "offset_y": -10, "sync": False},
        {"wait": 45},
        {"move": "nichol", "to_pos": (522, 1189), "speed": 30, "axis_order": 0, "sync": False},
        {"move": "kid_b", "to_pos": (464, 820), "speed": 38, "sync": False},
        {"move": "kid_g", "to_pos": (406, 820), "speed": 38, "sync": False},
        {"wait": 88},
        {"move": "nichol", "to_pos": (522, 812), "speed": 30, "sync": False},
        {"move": "kid_b", "to_pos": (464, 116), "speed": 30, "sync": False},
        {"move": "kid_g", "to_pos": (464, 174), "speed": 30, "axis_order": 1, "sync": False},
        {"wait": 128},
        {"dir": "nichol", "facing": "right"},
        {"dir": "sakura", "facing": "left"},
        {"move": "sol", "to_pos": (576, 683), "speed": 14, "sync": True},
        {"dir": "sol", "facing": "down"},
    ]

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "next_scene": (1, 18, 25, 13)}],
        extra_res,
        {FN_NICH: assets[FN_NICH], FN_SAKR: assets[FN_SAKR]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 10: 397800803 — 교차하는 운명·그 후 2/3 (SILENT, 297801 sm18 Dragon's Village)
# ---------------------------------------------------------------------------

def build_397800803(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 18,
        "base_map_cpk": MAP_297801_CPK,  # 550220100.cpk (40x47 = 2320x2726)
        "start_tile": (25, 13),
        "camera": {"pos": (1438, 744)},
        "bgm": BGM_WAY1,  # 400308
        "bgm_fade": 60,
        "fade_in": True,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
        "letterbox": False,
        "actors": [
            # Charie returning joyfully to Dragon's Village plaza
            _npc("charie", 200001, NPC_CHARIE, (1740, 841), "up", visible=True),
            # Duke enters from the west as the shot opens
            _npc("duke", 200002, NPC_DUKE, (1080, 725), "right", visible=True),
            # Doorway parents & two cheering little girls (heart emotes!)
            _npc("dv_grn", 200003, NPC_DV_M_GRN, (1711, 493), "down", visible=True),
            _npc("dv_brn", 200004, NPC_DV_W_BRN, (1769, 493), "down", visible=True),
            _npc("girl_l", 200005, NPC_DV_G_PIG, (1682, 580), "down", visible=True),
            _npc("girl_r", 200006, NPC_DV_G_BLK, (1740, 580), "down", visible=True),
            # Surrounding Dragon's Village crowd
            _npc("dv_oldw", 200007, NPC_DV_OLDW, (1827, 551), "down", visible=True),
            _npc("dv_eld1", 200008, NPC_DV_ELD1, (1595, 551), "down", visible=True),
            _npc("dv_wbld", 200009, NPC_DV_W_BLD, (1479, 667), "right", visible=True),
            _npc("dv_mbld", 200010, NPC_DV_M_BLD, (1537, 754), "right", visible=True),
            _npc("dv_wpnk", 200011, NPC_DV_W_PNK, (1392, 638), "right", visible=True),
            _npc("dv_mbrn", 200012, NPC_DV_M_BRN, (1421, 783), "right", visible=True),
            _npc("dv_wgrn", 200013, NPC_DV_W_GRN, (1885, 638), "left", visible=True),
            _npc("dv_mpnk", 200014, NPC_DV_M_PNK, (1914, 725), "left", visible=True),
            _npc("dv_wblu", 200015, NPC_DV_W_BLU, (1943, 812), "left", visible=True),
            _npc("dv_bbld", 200016, NPC_DV_B_BLD, (1218, 522), "right", visible=True),
            _npc("dv_bprp", 200017, NPC_DV_B_PRP, (1276, 522), "left", visible=True),
            # Lower green lawn villagers (verified against video frames)
            _npc("dv_lw1", 200018, NPC_DV_W_WHT, (1595, 870), "up", visible=True),
            _npc("dv_lw2", 200019, NPC_OLIF, (1682, 899), "up", visible=True),
            _npc("dv_lw3", 200020, NPC_MYSTEA, (1769, 899), "up", visible=True),
            _npc("dv_lw4", 200021, NPC_DV_M_TL, (1856, 870), "up", visible=True),
            # EN 2289..2293: two adults on the west lawn, below the boys.
            _npc("dv_mprp", 200022, NPC_DV_M_PRP, (1189, 667), "right", visible=True),
            _npc("dv_elder", 200023, NPC_DV_ELDER, (1247, 609), "right", visible=True),
        ],
        "steps": [
            # EN 2288..2305: keep panning while Duke enters and Charie
            # greets the west crowd, the girls at the door and the lawn.
            {"parallel": [
                {"camera": {"to_pos": (1528, 744), "speed": 5}},
                {"move": "duke", "to_pos": (1334, 725), "speed": 15},
                {"move": "charie", "to_pos": (1653, 754), "speed": 10, "face_dir": False},
            ]},
            {"dir": "charie", "facing": "down"},
            {"camera": {"to_pos": (1618, 744), "speed": 5}},
            {"dir": "charie", "facing": "up"},
            {"parallel": [
                {"camera": {"to_pos": (1678, 744), "speed": 5}},
                {"move": "charie", "to_pos": (1711, 696), "speed": 10, "face_dir": False},
            ]},
            {"dir": "charie", "facing": "left"},
            {"camera": {"to_pos": (1708, 744), "speed": 5}},
            {"dir": "charie", "facing": "up"},
            {"camera": {"to_pos": (1753, 744), "speed": 5}},
            {"dir": "charie", "facing": "right"},
            {"camera": {"to_pos": (1783, 744), "speed": 5}},
            {"parallel": [
                {"dir": "charie", "facing": "left"},
                {"camera": {"to_pos": (1819, 744), "speed": 5}},
                {"emote": "girl_l", "kind": "heart", "frames": 54, "offset_y": -10},
                {"emote": "girl_r", "kind": "heart", "frames": 54, "offset_y": -10},
            ]},
            {"dir": "charie", "facing": "down"},
            {"parallel": [
                {"camera": {"to_pos": (1879, 744), "speed": 5}},
                {"move": "charie", "to_pos": (1769, 754), "speed": 10, "face_dir": False},
            ]},
            {"dir": "charie", "facing": "left"},
            {"camera": {"to_pos": (1909, 744), "speed": 5}},
            {"dir": "charie", "facing": "down"},
            {"camera": {"to_pos": (1950, 744), "speed": 5}},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "next_scene": (2, 19, 17, 16)}],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 11: 397800804 — 교차하는 운명·그 후 3/3 (297801 sm19 Madam's Manor, 2 dlgs)
# ---------------------------------------------------------------------------

def build_397800804(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_297801_CPK,  # 550450100.cpk (35x28 = 2030x1624)
        "start_tile": (17, 16),
        "camera": {"pos": (1015, 976)},
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            # Trio enters Madam's Manor Grand Hall from bottom entrance
            _npc("lexa", 200001, NPC_LEXA, (963, 1080), "up", visible=True),
            _npc("elbis", 200002, NPC_ELBIS, (921, 1130), "up", visible=True),
            _npc("merald", 200003, NPC_MERALD, (1006, 1130), "up", visible=True),
            # 4 Manor stewards & maid hurrying in from staircase and east hall
            _npc("maid", 200004, NPC_MANOR_MAID, (906, 560), "down", visible=True),
            _npc("stew_red", 200005, NPC_MANOR_RED, (963, 540), "down", visible=True),
            _npc("stew_gry", 200006, NPC_MANOR_GRY, (1240, 846), "left", visible=True),
            _npc("stew_blu", 200007, NPC_MANOR_BLU, (1240, 905), "left", visible=True),
        ],
        "steps": [
            # EN 2311.65: the door opens after the village score has faded.
            {"system_se": 15},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            # Trio walks up into hall while stewards rush down/left to greet them!
            {"parallel": [
                {"move": "lexa", "to_pos": (963, 891), "speed": 18},
                {"move": "elbis", "to_pos": (921, 963), "speed": 18},
                {"move": "merald", "to_pos": (1006, 963), "speed": 18},
                {"move": "maid", "to_pos": (906, 790), "speed": 18},
                {"move": "stew_red", "to_pos": (963, 818), "speed": 18},
                {"move": "stew_gry", "to_pos": (1051, 846), "speed": 18},
                {"move": "stew_blu", "to_pos": (1080, 905), "speed": 18},
            ]},
            {"parallel": [
                {"dir": "lexa", "facing": "right"},
                {"dir": "elbis", "facing": "up"},
                {"dir": "merald", "facing": "up"},
                {"dir": "maid", "facing": "down"},
                {"dir": "stew_red", "facing": "down"},
                {"dir": "stew_gry", "facing": "left"},
                {"dir": "stew_blu", "facing": "left"},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            {"dir": "lexa", "facing": "up"},
            _say(dm, "210002"),
            # Finale: pause briefly, then smooth camera pan LEFT (1015 -> 714 at speed=5 = 30 world px/sec = 10s!)
            {"letterbox": False},
            {"wait": 90},
            {"parallel": [
                {"dir": "lexa", "facing": "left"},
                {"dir": "elbis", "facing": "left"},
                {"dir": "maid", "facing": "left"},
                {"camera": {"to_pos": (714, 976), "speed": 5}},
            ]},
            {"wait": 24},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000}],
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
    toc, _, _ = cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    itoc, _, _ = cpk_inplace._table(raw, hdr.value(0, "ItocOffset"))
    cpk_mode = hdr.value(0, "CpkMode")
    align = hdr.value(0, "Align")
    if cpk_mode != 2 or align != 8:
        raise RuntimeError(f"{cpk_path.name}: CpkMode={cpk_mode}, Align={align} (expected 2, 8)")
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
        if not pfn.startswith("c780p2_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates c780p2_ prefix/<=15 char rule: {pfn!r}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    if ebc.compile_event_bin(doc) != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_imgs = {pfn: Image.open(io.BytesIO(files[pfn])).convert("RGBA") for pfn in expected_pngs}

    # Verify battleEffect .bmb names if any are used
    bmb_cache: set[str] | None = None

    total_events = 0
    total_cmds = 0
    has_end_scene = False
    bgms_used: list[str] = []
    bmbs_used: list[str] = []
    npc_ids_defined: set[int] = set()

    for m in doc["maps"]:
        for ev in m["events"]:
            pg = ev["pages"][0]
            if pg.get("disp", 0) >= 1 and "npc_id" in pg:
                npc_ids_defined.add(int(pg["npc_id"]))

    for mid in active_map_ids:
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
        pw_map = int(tm["width"]) * ebc.TILE_PX
        ph_map = int(tm["height"]) * ebc.TILE_PX
        ev_ids = {int(ev["event_id"]) for ev in tm["events"]}
        total_events += len(tm["events"])
        for ev in tm["events"]:
            ex, ey = int(ev["disp_x"]), int(ev["disp_y"])
            if not (0 <= ex <= pw_map and 0 <= ey <= ph_map):
                raise RuntimeError(f"{cpk_path.name}: sm{mid} ev {ev['event_id']} spawn ({ex},{ey}) outside {pw_map}x{ph_map}")
            pg = ev["pages"][0]
            if ev["event_type"] == ebc.EVENT_TYPE_OBJECT and "image_id" in pg:
                if pg["dir"] != 0:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} EVENT_TYPE_OBJECT dir={pg['dir']} != 0")
                fn = res_by_id[pg["image_id"]]
                im = png_imgs[fn]
                ix, iy, w, h = pg["image_x"], pg["image_y"], ev["width"], ev["height"]
                if ix < 0 or iy < 0 or ix + w > im.width or iy + h > im.height:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} rect ({ix},{iy},{w},{h}) exceeds {fn} ({im.width},{im.height})")
                if sum(im.crop((ix, iy, ix + w, iy + h)).getchannel("A").histogram()[1:]) == 0:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} 0-alpha cell in {fn}")
            script = pg["script"]
            if script:
                total_cmds += len(script)
                if script[-1]["op"] == "end_scene":
                    has_end_scene = True
                for c in script:
                    op = c["op"]
                    if op == "bgm_fadeout" and c.get("fade_frames", 0) < 60:
                        raise RuntimeError(f"{cpk_path.name}: bgm_fadeout < 60f: {c}")
                    if op == "bgm":
                        acb = str(c["name"])
                        if not (JP_PACK / acb).is_file():
                            raise RuntimeError(f"{cpk_path.name}: missing BGM .acb in JP_PACK: {acb}")
                        bgms_used.append(acb)
                    if op == "play_bishamon":
                        bname = str(c["name"])
                        if bmb_cache is None:
                            bmb_cache = set()
                            for bp in sorted(JP_PACK.glob("battleEffect*.cpk")):
                                bp_obj = cpk.Cpk.load_bytes(bp.read_bytes(), encoding="cp932")
                                bmb_cache |= {e.filename for e in bp_obj.file_infos() if e.filename.lower().endswith(".bmb")}
                        if bname not in bmb_cache:
                            raise RuntimeError(f"{cpk_path.name}: missing BMB {bname!r} in battleEffect*.cpk")
                        bmbs_used.append(bname)
                    if op == "camera":
                        cx, cy = int(c["x"]), int(c["y"])
                        if not (320 <= cx <= pw_map - 320 and 568 <= cy <= ph_map - 568):
                            raise RuntimeError(
                                f"{cpk_path.name}: sm{mid} camera ({cx},{cy}) risks black border on {pw_map}x{ph_map} "
                                f"(safe x=[320..{pw_map-320}], y=[568..{ph_map-568}])"
                            )
                    if op == "actor_move" and int(c.get("relative", 0)) == 0:
                        ax, ay = int(c["x"]), int(c["y"])
                        if not (0 <= ax <= pw_map and 0 <= ay <= ph_map):
                            raise RuntimeError(f"{cpk_path.name}: sm{mid} actor_move ({ax},{ay}) outside {pw_map}x{ph_map}")
                    a = c.get("actor")
                    if isinstance(a, dict) and a.get("type") == ebc.ACTOR_EVENT and a.get("id") not in ev_ids:
                        raise RuntimeError(f"{cpk_path.name}: sm{mid} dangling actor ref {a}")

    if stem in gate1.EPILOGUE_780:
        gate1.check_780_epilogue(stem, doc)
    elif not has_end_scene:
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
    teller_ids: set[str] = set()
    for ln in [x for x in raw_teller.split("\r\n") if x]:
        if ln.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in event_teller line: {ln!r}")
        teller_ids.add(ln.split(",", 1)[0])

    # Check speaker alignment and the exact cast of each no-dialogue event.
    used_name_ids: set[str] = set()
    for ln in text_lines:
        body = ln.split(",", 1)[1]
        for nid in re.findall(r"<name=(\d+)>", body, re.IGNORECASE):
            used_name_ids.add(nid)
            if nid not in teller_ids:
                raise RuntimeError(f"{cpk_path.name}: <name={nid}> missing from event_teller.txt")
        for npcid in re.findall(r"<name_npc=(\d+)>", body, re.IGNORECASE):
            if int(npcid) not in npc_ids_defined and npcid not in teller_ids:
                raise RuntimeError(f"{cpk_path.name}: <name_npc={npcid}> not defined as EVENT_TYPE_NPC")
    unused_tellers = sorted(teller_ids - used_name_ids)
    if stem in SILENT_CAST:
        if raw_text or raw_teller.encode("utf-8") != ebc.format_event_teller(SILENT_CAST[stem]):
            raise RuntimeError(f"{cpk_path.name}: invalid silent scene text or cast")
    elif unused_tellers:
        raise RuntimeError(f"{cpk_path.name}: unused teller IDs: {unused_tellers}")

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
        "bmbs": bmbs_used,
        "pngs": expected_pngs,
        "cpk_mode": cpk_mode,
        "align": align,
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
    sub_297801 = ebc.load_submaps_from_map_cpk(MAP_297801_CPK)
    if [mid for mid, _, _ in sub_297801] != list(range(20)):
        raise ValueError("Rebuild the 780 map including the village and manor before compiling the scenes")

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[tuple[int, int, int]], list[int]]] = [
        ("397800501", build_397800501(scenes_by_id["397800501"], assets), TEMPLATE_4FILE, [FN_NICH], sub_297801, [7]),
        ("397800502", build_397800502(scenes_by_id["397800502"], assets), TEMPLATE_4FILE, [FN_NICH], sub_297801, [11]),
        ("397800601", build_397800601(scenes_by_id["397800601"], assets), TEMPLATE_5FILE, [FN_NICH, FN_BOSS], sub_297801, [12]),
        ("397800602", build_397800602(scenes_by_id["397800602"], assets), TEMPLATE_6FILE, [FN_NICH, FN_POSE, FN_BOSS], sub_297801, [12, 11]),
        ("397800701", build_397800701(scenes_by_id["397800701"], assets), TEMPLATE_5FILE, [FN_NICH, FN_POSE], sub_297801, [14, 11]),
        ("397800702", build_397800702(scenes_by_id["397800702"], assets), TEMPLATE_5FILE, [FN_NICH, FN_POSE], sub_297801, [15]),
        ("397800703", build_397800703(scenes_by_id["397800703"], assets), TEMPLATE_5FILE, [FN_NICH, FN_POSE], sub_297801, [15]),
        ("397800801", build_397800801(scenes_by_id["397800801"], assets), TEMPLATE_5FILE, [FN_NICH, FN_POSE], sub_297801, [1, 16]),
        ("397800802", build_397800802(scenes_by_id["397800802"], assets), TEMPLATE_5FILE, [FN_NICH, FN_SAKR], sub_297801, [17]),
        ("397800803", build_397800803(scenes_by_id["397800803"], assets), TEMPLATE_3FILE, [], sub_297801, [18]),
        ("397800804", build_397800804(scenes_by_id["397800804"], assets), TEMPLATE_3FILE, [], sub_297801, [19]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, doc, tpl, pngs, exp_submaps, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, exp_submaps, active_mids, scenes_by_id[stem]["dialogue"])
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != 189 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 189)")
    print(
        f"\nALL 11 AREA-780 PART 2 CPKs VERIFIED "
        f"({total_rows}/189 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, 0 transition flags)."
    )


if __name__ == "__main__":
    main()
