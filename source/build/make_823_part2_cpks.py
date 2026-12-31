#!/usr/bin/env python3
"""Compile Area 823 (불꽃의 대장장이 / 炎の鍛冶職人 · Ignacio) Part 2 scenes (Stages 5-8, 9 scenes).

All 9 scenes run on approved custom map CPK `build/out/story_reconstruct/823/29823100.cpk`
and output to `build/out/story_reconstruct/823/cpks/398230xxx.cpk`:
  1. 398230501.cpk (St5 일생일대의 도검 제작: sm07,  8 dlgs, BGM 400317)
  2. 398230502.cpk (St5 대장장이도 전사도:   sm08, 20 dlgs, BGM 400328->400308)
  3. 398230601.cpk (St6 승부 개시:          sm09, 14 dlgs, BGM 400317)
  4. 398230602.cpk (St6 진정한 힘:          sm09, 14 dlgs, BGM 400328)
  5. 398230701.cpk (St7 대결:              sm09,  9 dlgs, BGM 400317)
  6. 398230702.cpk (St7 예상 밖:            sm09, 32 dlgs, BGM 400317->400107)
  7. 398230703.cpk (St7 보랏빛 빛:          sm09->sm11->sm09, 42 dlgs, BGM 400328->400203)
  8. 398230801.cpk (St8 대련:              sm10,  9 dlgs, BGM 400329->400319)
  9. 398230802.cpk (St8 최고의 기쁨:        sm10,  9 dlgs, BGM 400328->400105)

Total: 157/157 verbatim KO dialogue lines from 823_s5_s6_dialogues.json (56) + 823_s7_s8_dialogues.json (101).
Unique CCTextureCache-safe asset prefix: `c823p2_` (<= 15 chars, zero collisions).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_823_part2_cpks.py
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
from PIL import Image, ImageDraw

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
import export_missing_unit_motions as emu  # noqa: E402
import qa_story_episode as qse  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402

from story_backgrounds.fields.field_823 import event_height  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_823_DIR = ROOT / "build" / "out" / "story_reconstruct" / "823"
OUT_CPKS_DIR = OUT_823_DIR / "cpks"
MAP_298231_CPK = OUT_823_DIR / "29823100.cpk"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots

# Unique CCTextureCache-safe PNG filenames (prefix c823p2_, <= 15 chars!)
FN_POSE = "c823p2_pose.png"  # 15 chars: 696x464 genuine JP CPK pose atlas (6x4 of 116x116 cells)
FN_AXE = "c823p2_axe.png"    # Combat poses shared by the duel and axe atlases
FN_GUARD = "c823p2_gd.png"   # Short guards, sword recovery and the memory
FN_STND = "c823p2_stnd.png"  # 320x290 spectator balcony and guard corridor (398230601)
FN_CRK = "c823p2_crk.png"    # 14 chars: arena fissure and two slashes (sm09 398230703)
FN_WHT = "c823p2_wht.png"    # 14 chars: animated white memory backdrop (398230802)
FN_DUEL = "c823p2_duel.png"  # 0507 poses with the contact flash
FN_PUSH = "c823p2_push.png"  # 0703 poses with the four axe arc frames

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_GRANDNAV = "la105_event_grandnavigation.acb"     # 400105
BGM_EMERGENCY = "la107_event_emergency.acb"          # 400107
BGM_PORTTOWN = "la203_town_porttown.acb"             # 400203
BGM_WAY1 = "la308_dungeon_way1.acb"                  # 400308
BGM_RUINS1 = "la317_dungeon_ruins1.acb"              # 400317
BGM_THUNDER_MT = "la319_dungeon_thunder_mountains1.acb"  # 400319
BGM_BATTLE_S2 = "la328_la2_a009_battle_la01_007.acb" # 400328
BGM_PRELUDE = "la329_la2_a010_event_Prelude.acb"     # 400329

# Verified native NPC IDs (100% visually matched against npc1.cpk)
NPC_IGNACIO = 100010000     # 116x116 (464x464) Ignacio
NPC_WAYHEM = 100017300      # 58x58   (232x232) Wayhem
NPC_PNK2 = 100017400        # 58x58   (290x232) PNK-2 walking robot
NPC_PNK2_FLY = 100017410    # 58x58   (232x232) Hovering saucer / mass-produced robot
NPC_SUZUME = 100017500      # 58x58   (232x232) Suzume
NPC_ALDORE = 200100400      # 58x58   (232x232) Aldore Soldier (silver helmet, green visor)

# Verified spectators & lobby extras (npc1.cpk)
NPC_GAWK_MAN = 200101000    # Dark hair white shirt man (601 upper stand, 703 lobby Gawking Man)
NPC_BLOND_MAN = 200101010   # Blonde olive-vest man (601 upper stand Gawking Man)
NPC_PASSER_1 = 200101020    # Teal-shirt green-pants man (703 lobby passerby 1)
NPC_GAWK_WOMAN = 200101120  # Brown hair green-top orange-skirt woman (703 lobby Gawking Woman)
NPC_BLOND_WOMAN = 200101130 # Blonde pink-top brown-skirt woman (601 upper stand Gawking Woman)
NPC_REDVEST = 200101200     # Red-vest bearded man (601 upper stand, 703 lobby passerby 2)
NPC_STAND_R = 200101240     # Far-right spectator on 601 upper stand

# Switch ID for 398230703 (sm09 -> sm11 -> sm09 revisit, reset to 0 before end_scene)
SWITCH_703 = 19100041

# Pose atlas cell coordinates in FN_POSE (696x508: Row 0 height=160 for full-height Ignacio axe poses; Rows 1-3 height=116)
# Row 0 (y=0..160): Ignacio
POSE_IGN_AXE_UP = (0, 0)      # 116x160 npc1/npc100010001 (0,14..174) back-facing giant red axe raised (full legs!)
POSE_IGN_AXE_DN = (116, 0)    # 116x160 npc1/npc100010001 (116,14..174) front-facing giant red axe raised (full legs!)
POSE_IGN_CLASH = (232, 0)     # FN_AXE 116x116 upright axe at contact
POSE_IGN_READY = (348, 0)     # FN_AXE 116x160 high guard (revers=1 -> right)
POSE_IGN_SLAM = (464, 0)      # FN_AXE 116x116 horizontal landing
POSE_IGN_GROUND = (580, 0)    # Vertical impact
POSE_IGN_CHEER = (580, 0)     # 116x116 unit8/100018705 atk[0] cheering arm/axe raised
# Row 1 (y=160..276): Suzume (genuine 402110403.cpk/npc100017501.png)
POSE_SUZ_SW_L = (0, 160)      # holding cyan katana extended LEFT
POSE_SUZ_SW_R = (116, 160)    # holding cyan katana ready RIGHT
POSE_SUZ_SW_DN = (232, 160)   # holding cyan katana ready DOWN
POSE_SUZ_CLASH = (348, 160)   # guarding/clashing RIGHT with cyan katana (full unclipped!)
POSE_SUZ_SLASH = (464, 160)   # cyan katana slash arc
POSE_SUZ_UP_SW = (580, 160)   # facing UP with cyan katana drawn
# Short-blade poses in FN_GUARD, above the full axe arc.
POSE_GUARD_LEFT = (0, 508)
POSE_GUARD_FRONT = (116, 508)
POSE_GUARD_MEMORY = (232, 508)
POSE_GUARD_IN = (348, 508)
POSE_GUARD_CUT = (464, 508)
POSE_GUARD_LOW = (580, 508)
POSE_IGN_DESCENT = (0, 624)
# Row 2 (y=276..392): Wayhem & PNK-2 (genuine unit8.cpk)
POSE_WAY_REM = (0, 276)       # unit8/100019003 standby[0] holding remote
POSE_WAY_WIN = (116, 276)     # unit8/100019003 win[0] triumph gesture
POSE_WAY_SIT = (232, 276)     # unit8/100019003 dying[0] knocked down / sitting
POSE_PNK_DEAD = (348, 276)    # unit8/100018904 dead[0] broken robot lying on floor
POSE_PNK_PWR = (464, 276)     # unit8/100018904 standby[0] powered-up hover bounce
POSE_PNK_DYING = (580, 276)   # unit8/100018904 dying[0] rebooting / slumped
# Row 3 (y=392..508): Season 2 Lasswell (genuine map_common/pc100000211 + pc100000212)
POSE_LAS_DN = (0, 392)        # pc100000211 (232,0..58) calm standing facing DOWN
POSE_LAS_PRAC = (116, 392)    # pc100000211 (20,232..304) flipped LEFT practicing Purple Lightning
POSE_LAS_CLASH = (232, 392)   # pc100000211 (200,278..356) facing right clashing upright
POSE_LAS_RDY_L = (348, 392)   # pc100000212 (0,348..446) upright glowing Purple Lightning stance (revers=1 -> right)
POSE_LAS_SW_DN = (464, 392)   # pc100000211 (348,812..870) facing down diagonal katana ready
POSE_LAS_AURA = (580, 392)    # pc100000212 (0,348..446) upright glowing Purple Lightning aura

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)

# ---------------------------------------------------------------------------
# Coordinate & actor helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 58x58 scale=186 NPC."""
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


def _p116(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 116x116 scale=186 actor."""
    return (int(round(cx - 108.0)), int(round(cy - 112.0)))


def _p116x160(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 116x160 scale=186 Ignacio axe pose (same foot Y)."""
    return (int(round(cx - 108.0)), int(round(cy - 216.0)))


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
    return d


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


def load_part2_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("823_s5_s6_dialogues.json", "823_s7_s8_dialogues.json"):
        raw = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in raw["scenes"]:
            out[str(s["scene_id"])] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["row_id"]): r for r in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    used: dict[int, str] = {}
    ev_t = scene_json.get("event_teller") or {}
    for k, v in ev_t.items():
        lbl = v["ko"] if isinstance(v, dict) else str(v)
        if _JP_CHAR_RE.search(lbl) or "," in lbl:
            raise ValueError(f"Unsafe teller {k}: {lbl!r}")
        used[int(k)] = lbl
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
    return {"say": txt, "text_id": int(row_id)}


# ---------------------------------------------------------------------------
# Deterministic Custom Asset Builders (100% genuine JP CPK art + clean overlays)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _extract_plain_png(cpk_path: Path, filename: str) -> Image.Image:
    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
    for e in pack.file_infos():
        if e.filename.lower() == filename.lower():
            raw = pack.file_bytes(e.toc_index)
            try:
                return Image.open(io.BytesIO(raw)).convert("RGBA")
            except Exception:
                got = qse.extract_cpk_files(cpk_path, {e.filename})
                return Image.open(io.BytesIO(got[e.filename])).convert("RGBA")
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _place_in_116(crop: Image.Image, foot_y: int = 86) -> np.ndarray:
    """Center a genuine sprite crop inside a 116x116 RGBA cell with bottom aligned near foot_y."""
    arr = np.array(crop.convert("RGBA"))
    ys, xs = np.where(arr[:, :, 3] > 16)
    if len(ys) == 0:
        return np.zeros((116, 116, 4), dtype=np.uint8)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    tight = crop.crop((x0, y0, x1, y1))
    tw, th = tight.size
    if tw > 114 or th > 114:
        sc = min(114.0 / tw, 114.0 / th)
        tight = tight.resize((max(1, int(round(tw * sc))), max(1, int(round(th * sc)))), Image.NEAREST)
        tw, th = tight.size
    cell = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    px = (116 - tw) // 2
    py = max(1, min(116 - th, foot_y - th))
    cell.alpha_composite(tight, (px, py))
    return np.array(cell, dtype=np.uint8)


def _render_unit8_frame(uid: str, motion: str, frame_idx: int, foot_y: int = 90) -> np.ndarray:
    want = {f"unit_anime_{uid}.png", f"unit_cgg_{uid}.csv", f"unit_{motion}_cgs_{uid}.csv"}
    got = qse.extract_cpk_files(JP_PACK / "unit8.cpk", want)
    sheet = Image.open(io.BytesIO(got[f"unit_anime_{uid}.png"])).convert("RGBA")
    groups = emu.parse_cgg(got[f"unit_cgg_{uid}.csv"])
    frames = emu.parse_cgs(got[f"unit_{motion}_cgs_{uid}.csv"])
    cgg_i, ox, oy, _ = frames[frame_idx]
    parts = [p for p in groups[cgg_i] if p["blend"] != 1]
    canvas = np.zeros((160, 160, 4), dtype=np.float32)
    emu._composite_group_into_canvas(canvas, -80, -120, sheet, parts, ox, oy, {})
    rgba = np.clip(canvas * 255.0, 0, 255).astype(np.uint8)
    return _place_in_116(Image.fromarray(rgba, mode="RGBA"), foot_y=foot_y)


def build_pose_atlas_bytes() -> bytes:
    """Build 696x508 genuine JP CPK pose atlas c823p2_pose.png (Row 0 h=160 for full-height Ignacio axe, Rows 1-3 h=116)."""
    atlas = np.zeros((508, 696, 4), dtype=np.uint8)

    # Row 0 (y=0..160): Ignacio genuine JP poses (full legs + giant red axe, zero clipping!)
    ign01 = _extract_plain_png(JP_PACK / "npc1.cpk", "npc100010001.png")
    atlas[0:160, 0:116] = np.array(ign01.crop((0, 14, 116, 174)))
    atlas[0:160, 116:232] = np.array(ign01.crop((116, 14, 232, 174)))
    atlas[0:116, 232:348] = _render_unit8_frame("100018705", "atk", 18, foot_y=94)
    atlas[0:116, 348:464] = _render_unit8_frame("100018705", "atk", 7, foot_y=94)
    atlas[0:116, 464:580] = _render_unit8_frame("100018705", "atk", 15, foot_y=94)
    atlas[0:116, 580:696] = _render_unit8_frame("100018705", "atk", 0, foot_y=94)

    # Row 1 (y=160..276): Suzume genuine poses from 402110403.cpk/npc100017501.png
    suz01 = _extract_plain_png(JP_PACK / "402110403.cpk", "npc100017501.png")
    atlas[160:276, 0:116] = _place_in_116(suz01.crop((348, 174, 464, 232)), foot_y=84)
    atlas[160:276, 116:232] = _place_in_116(suz01.crop((232, 406, 348, 464)), foot_y=84)
    atlas[160:276, 232:348] = _place_in_116(suz01.crop((116, 58, 174, 116)), foot_y=84)
    atlas[160:276, 348:464] = _place_in_116(suz01.crop((116, 152, 210, 232)), foot_y=84)
    atlas[160:276, 464:580] = _place_in_116(suz01.crop((116, 282, 232, 348)), foot_y=84)
    atlas[160:276, 580:696] = _place_in_116(suz01.crop((58, 58, 116, 116)), foot_y=84)

    # Row 2 (y=276..392): Wayhem & PNK-2 genuine poses from unit8.cpk
    atlas[276:392, 0:116] = _render_unit8_frame("100019003", "standby", 0, foot_y=84)
    atlas[276:392, 116:232] = _render_unit8_frame("100019003", "win", 0, foot_y=84)
    atlas[276:392, 232:348] = _render_unit8_frame("100019003", "dying", 0, foot_y=84)
    atlas[276:392, 348:464] = _render_unit8_frame("100018904", "dead", 0, foot_y=84)
    atlas[276:392, 464:580] = _render_unit8_frame("100018904", "standby", 0, foot_y=84)
    atlas[276:392, 580:696] = _render_unit8_frame("100018904", "dying", 0, foot_y=84)

    # Row 3 (y=392..508): Season 2 Lasswell genuine poses from map_common/pc100000211 & pc100000212
    las211 = _extract_plain_png(JP_PACK / "map_common.cpk", "pc100000211.png")
    las212 = _extract_plain_png(JP_PACK / "map_common.cpk", "pc100000212.png")
    atlas[392:508, 0:116] = _place_in_116(las211.crop((232, 0, 290, 58)), foot_y=86)
    atlas[392:508, 116:232] = _place_in_116(
        las211.crop((20, 232, 116, 312)).transpose(Image.FLIP_LEFT_RIGHT), foot_y=86
    )
    atlas[392:508, 232:348] = _place_in_116(las211.crop((200, 290, 266, 356)), foot_y=86)
    atlas[392:508, 348:464] = _place_in_116(las212.crop((0, 348, 116, 446)), foot_y=86)
    atlas[392:508, 464:580] = _place_in_116(las211.crop((348, 812, 406, 870)), foot_y=86)
    atlas[392:508, 580:696] = _place_in_116(las212.crop((0, 348, 116, 446)), foot_y=86)

    return _png_bytes(atlas)


def build_colosseum_stand_bytes() -> bytes:
    """JP 80 s: two more tile rows separate the balcony from the arena."""
    mc = qse.MapCache(JP_PACK)
    sm11_bgr, _ = mc.get(MAP_298231_CPK, 11)
    sm09_bgr, _ = mc.get(MAP_298231_CPK, 9)
    # Keep the tile trim at y=580. stage_823 offsets the arena actors and
    # both ends of the return shot by 116, leaving the balcony camera fixed.
    stairs = sm11_bgr[360:680, 232:872]
    aisle = cv2.resize(sm09_bgr[320:450, 516:1156], (640, 246))
    strip = np.vstack((stairs, aisle, sm09_bgr[450:464, 516:1156]))
    rs = cv2.resize(strip, (320, 290), interpolation=cv2.INTER_AREA)
    return _png_bytes(cv2.cvtColor(rs, cv2.COLOR_BGR2RGBA))


def build_arena_crack_bytes() -> bytes:
    """JP 825.8 s. Trace the fissures in the 280-wide crop below row 176.
    Omit the four robots present on the pre-impact floor at 823.8 s.
    """
    from story_backgrounds.fields.field_823 import (
        arena_dust, arena_flashes, arena_impact, corridor_flashes, corridor_impact, upper_flash,
    )

    img = Image.new("RGBA", (560, 208))
    dr = ImageDraw.Draw(img)
    branches = [
        [(0, 96), (46, 94), (90, 101), (124, 112), (169, 110), (187, 88),
         (232, 76), (283, 68), (303, 59), (334, 36), (381, 29), (390, 6), (416, 1)],
        [(22, 145), (97, 129), (124, 112)],
        [(165, 110), (193, 116), (212, 133), (231, 182), (211, 193)],
        [(124, 165), (197, 172), (231, 182), (309, 160), (331, 141), (366, 122), (409, 147), (431, 147)],
        [(309, 160), (322, 178), (304, 202)],
        [(298, 59), (356, 76), (413, 80), (430, 94), (467, 108), (503, 130), (541, 136)],
        [(465, 109), (492, 97), (521, 97)],
        [(373, 29), (414, 34), (486, 58), (448, 70)],
        [(486, 58), (529, 63), (557, 77)],
        [(312, 117), (374, 121), (432, 132), (431, 151), (471, 173)],
        [(413, 80), (423, 97), (374, 105)],
        [(12, 79), (80, 61), (105, 38), (172, 35), (206, 42)],
    ]
    for pts in branches:
        dr.line([(x, y+4) for x, y in pts], fill=(149, 125, 92, 72), width=3)
        dr.line(pts, fill=(13, 7, 5, 225), width=5, joint="curve")
    atlas = np.zeros((1956, 840, 4), np.uint8)
    atlas[:104, :280] = np.array(img.resize((280, 104), Image.LANCZOS))
    for i, frame in enumerate(upper_flash()):
        x = 280 + i * 112
        atlas[:75, x:x+112] = frame
    for i, frame in enumerate(arena_dust()):
        y = 104 + i * 80
        atlas[y:y+80, 648:792] = frame
    for i, frame in enumerate(arena_flashes()):
        x, y = i % 4 * 162, 104 + i // 4 * 170
        atlas[y:y+170, x:x+162] = frame
    for i, frame in enumerate(arena_impact()):
        x, y = i % 3 * 280, 444 + i // 3 * 308
        atlas[y:y+308, x:x+280] = frame
    for i, frame in enumerate(corridor_flashes()):
        x, y = i % 6 * 112, 1368 + i // 6 * 76
        atlas[y:y+76, x:x+112] = frame
    for i, frame in enumerate(corridor_impact()):
        x, y = i % 3 * 280, 1520 + i // 3 * 218
        atlas[y:y+218, x:x+280] = frame
    return _png_bytes(atlas)


def build_white_memory_bytes() -> bytes:
    from story_backgrounds.fields.field_823 import memory_atlas

    return _png_bytes(memory_atlas())


def combat_poses(base: bytes) -> bytes:
    """Use the story sheet for contact, ready and landing instead of unit attacks."""
    atlas = Image.open(io.BytesIO(base)).convert("RGBA")
    source = _extract_plain_png(JP_PACK / "402110402.cpk", "npc100010001.png")
    # 0507 455 s, 0806 545 s. The blade meets the raised axe, not its shaft.
    atlas.paste(source.crop((676, 870, 792, 986)), POSE_IGN_CLASH)
    atlas.paste(source.crop((58, 710, 174, 870)), POSE_IGN_READY)
    # 0703 390 s sweeps left, whereas 0707 824 s strikes straight down.
    swing = _place_in_116(source.crop((550, 766, 672, 870)), foot_y=104)
    atlas.paste(Image.fromarray(swing), POSE_IGN_SLAM)
    atlas.paste(source.crop((696, 82, 812, 198)), POSE_IGN_GROUND)
    return _png_bytes(np.asarray(atlas))


def guard_poses(combat: bytes) -> bytes:
    """Keep the existing extended blades for the road duel and the forge."""
    atlas = Image.new("RGBA", (696, 822))
    atlas.paste(Image.open(io.BytesIO(combat)), (0, 0))
    source = _extract_plain_png(JP_PACK / "402110403.cpk", "npc100017501.png")
    for cell, box in (
        (POSE_GUARD_LEFT, (232, 348, 290, 406)),
        (POSE_GUARD_FRONT, (406, 116, 464, 174)),
        (POSE_GUARD_MEMORY, (290, 232, 348, 290)),
        (POSE_GUARD_IN, (406, 232, 464, 290)),
        (POSE_GUARD_CUT, (406, 290, 464, 348)),
        (POSE_GUARD_LOW, (116, 406, 219, 464)),
    ):
        atlas.paste(Image.fromarray(_place_in_116(source.crop(box), foot_y=84)), cell)
    axe = _extract_plain_png(JP_PACK / "402110402.cpk", "npc100010001.png")
    atlas.paste(axe.crop((580, 20, 696, 218)), POSE_IGN_DESCENT)
    return _png_bytes(np.asarray(atlas))


def build_custom_assets() -> dict[str, bytes]:
    poses = build_pose_atlas_bytes()
    combat = combat_poses(poses)
    return {
        FN_POSE: poses,
        FN_AXE: combat,
        FN_GUARD: guard_poses(combat),
        FN_STND: build_colosseum_stand_bytes(),
        FN_CRK: build_arena_crack_bytes(),
        FN_WHT: build_white_memory_bytes(),
    }


# ---------------------------------------------------------------------------
# Multi-chunk document merger (supports sm09 -> sm11 -> sm09 with switch)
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
# Scene 1: 398230501 — 일생일대의 도검 제작 (sm07 autumn_cliff_trail, 8 dlgs)
# ---------------------------------------------------------------------------

def build_398230501(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 754)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("ignacio", 200001, NPC_IGNACIO, _p116(675, 294), "down", size=(116, 116)),
            _npc("suzume", 200002, NPC_SUZUME, _p58(543, 460), "down", visible=False),
            _obj("suz_sw_l", 200003, 1, _p116(543, 460), (116, 116), POSE_SUZ_SW_L, visible=True),
            _obj("suz_sw_r", 200004, 1, _p116(543, 460), (116, 116), POSE_SUZ_SW_R, visible=False),
            _obj("ign_cheer", 200005, 1, _p116(675, 440), (116, 116), POSE_IGN_CHEER, visible=False),
        ],
        "steps": [
            # Intro: Suzume tests Ignacio's katana (extended left -> right -> sheathes)
            {"wait": 45},
            {"swap_pose": ("suz_sw_l", "suz_sw_r")},
            {"wait": 30},
            {"swap_pose": ("suz_sw_r", "suzume")},
            {"dir": "suzume", "facing": "down", "sync": True},
            {"letterbox": True},
            {"wait": 12},
            _say(dm, "210001"),
            {"wait": 12},
            _say(dm, "210002"),
            # d3: Ignacio walks down beside Suzume & turns left!
            {"move": "ignacio", "to_pos": _p116(675, 440), "speed": 20},
            {"dir": "ignacio", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # Gap d4->d5 (JP 86.4..87.2s): Camera pans right (550 -> 636), Suzume turns right toward Ignacio!
            {"parallel": [
                {"camera": {"to_pos": (636, 754), "speed": 10}},
                {"dir": "suzume", "facing": "right"},
            ]},
            {"wait": 12},
            _say(dm, "210005"),
            {"wait": 14},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            # d8: Ignacio turns down & raises arm/axe excitedly!
            {"dir": "ignacio", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 16},
            {"swap_pose": ("ignacio", "ign_cheer")},
            {"wait": 50},
            {"letterbox": False},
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
# Scene 2: 398230502 — 대장장이도 전사도 (sm08 ruined_training_grounds, 20 dlgs)
# ---------------------------------------------------------------------------

def build_398230502(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    from story_backgrounds.fields.field_823 import blade_contact

    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_DUEL}]
    duel = Image.new("RGBA", (696, 620))
    duel.paste(Image.open(io.BytesIO(assets[FN_AXE])), (0, 0))
    for i, frame in enumerate(blade_contact()):
        duel.paste(Image.fromarray(frame), (112*i, 508))

    # White on layer 3 covers the field at both impacts. The standalone flash
    # command left the ground unchanged on the QA client.
    white = {"rgb": (255, 255, 255), "speed": 48, "layer": 3}
    contact_x, suz_y, ign_y = 534, 398, 548
    # The three spark cells peak near (48, 61), offset from the cell centre.
    # At 229% their cores meet the cyan blade and axe at (526, 400).
    spark = (contact_x - 8 - round(48 * 2.29), suz_y + 2 - round(61 * 2.29))

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 754)},
        "bgm": BGM_BATTLE_S2,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("ignacio", 200001, NPC_IGNACIO, _p116(534, 560), "up", size=(116, 116), visible=False),
            _npc("suzume", 200002, NPC_SUZUME, _p58(534, 340), "down", visible=False),
            # Initial clash poses at center-top (Ignacio right clashing left, Suzume left guarding right)
            _obj("ign_clash", 200003, 1, _p116(602, 460), (116, 116), POSE_IGN_CLASH, visible=True),
            _obj("suz_clash", 200004, 1, _p116(492, 470), (116, 116), POSE_SUZ_CLASH, visible=True),
            # Jump-back ready poses
            _obj("ign_rdy", 200005, 1, _p116x160(662, 460), (116, 160), POSE_IGN_READY, visible=False),
            _obj("suz_sw_l", 200006, 1, _p116(430, 520), (116, 116), POSE_SUZ_SW_L, visible=False),
            # Vertical duel stances (Suzume top facing down with katana, Ignacio bottom back-facing axe raised 116x160!)
            _obj("ign_axe_up", 200007, 1, _p116x160(534, 558), (116, 160), POSE_IGN_AXE_UP, visible=False),
            _obj("suz_sw_dn", 200008, 1, _p116(contact_x, suz_y), (116, 116), POSE_SUZ_SW_DN, visible=False),
            *[_obj(f"hit{i}", 200009+i, 1, spark, (112, 112), (112*i, 508),
                   visible=False, layer=3, scale=229) for i in range(3)],
        ],
        "steps": [
            {"wait": 30},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            # Flash #1 (JP 461.87s): Clash spark -> Ignacio & Suzume jump apart!
            {"fade": "out", **white, "hold": 2},
            {"parallel": [
                {"swap_pose": ("ign_clash", "ign_rdy")},
                {"swap_pose": ("suz_clash", "suz_sw_l")},
                {"fade": "in", **white, "hold": 0},
            ]},
            {"wait": 12},
            _say(dm, "210003"),
            {"wait": 12},
            _say(dm, "210004"),
            # JP 471.33: meet first, light the point of contact, then recoil.
            {"bgm_fadeout": 60},
            # Staging places the hidden axe at its post-hit mark (543, 613).
            {"teleport": "ign_axe_up", "to_pos": _p116x160(contact_x, ign_y), "sync": False},
            {"parallel": [
                # These cells are single poses, not directional walking strips.
                {"move": "suz_sw_l", "to_pos": _p116(contact_x, suz_y), "speed": 45, "animate": False, "face_dir": False},
                {"move": "ign_rdy", "to_pos": _p116x160(contact_x, ign_y), "speed": 45, "animate": False, "face_dir": False},
            ]},
            {"swap_pose": ("suz_sw_l", "suz_sw_dn"), "sync": False},
            {"swap_pose": ("ign_rdy", "ign_axe_up"), "sync": False},
            {"fade": "out", **white, "hold": 2},
            {"fade": "in", **white, "hold": 0, "sync": False},
            {"show": "hit0", "sync": False},
            {"wait": 2},
            {"swap_pose": ("hit0", "hit1"), "sync": False},
            {"wait": 2},
            {"swap_pose": ("hit1", "hit2"), "sync": False},
            {"wait": 2},
            {"hide": "hit2"},
            {"parallel": [
                {"move": "suz_sw_dn", "to_pos": _p116(534, 336), "speed": 60, "animate": False, "face_dir": False},
                {"move": "ign_axe_up", "to_pos": _p116x160(543, 613), "speed": 60, "animate": False, "face_dir": False},
            ]},
            {"bgm": BGM_WAY1, "fade": 20},
            {"wait": 14},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            # d7: Ignacio lowers axe -> standing facing up (matches JP t=496s)!
            {"swap_pose": ("ign_axe_up", "ignacio")},
            {"dir": "ignacio", "facing": "up", "sync": True},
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
            # Gap d11->d12 (JP 525.1..526.9s): Emote #1 silence (...) on Suzume!
            {"wait": 16},
            {"emote": "suz_sw_dn", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 55},
            _say(dm, "210012"),
            # Suzume sheathes katana -> walks slightly down to (534, 388) facing down!
            {"swap_pose": ("suz_sw_dn", "suzume")},
            {"dir": "suzume", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            # Gap d14->d15 (JP 543.8..545.1s): Emote #2 exclamation (!) on Ignacio!
            {"wait": 12},
            {"emote": "ignacio", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -16},
            {"wait": 45},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            # Gap d16->d17 (JP 558.0..559.9s): Ignacio turns left thinking + Emote #3 silence (...); Suzume turns up to leave!
            {"parallel": [
                {"dir": "ignacio", "facing": "left"},
                {"dir": "suzume", "facing": "up"},
            ]},
            {"wait": 12},
            {"emote": "ignacio", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -16},
            {"wait": 55},
            {"dir": "suzume", "facing": "down", "sync": True},
            _say(dm, "210017"),
            {"wait": 12},
            _say(dm, "210018"),
            {"dir": "ignacio", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            # Suzume walks off-screen north (up) while Ignacio watches!
            {"wait": 14},
            {"move": "suzume", "to_pos": _p58(534, 140), "speed": 18},
            {"hide": "suzume"},
            {"wait": 40},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_DUEL: _png_bytes(np.array(duel))},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 3: 398230601 — 승부 개시 (sm09 colosseum_arena, 14 dlgs)
# ---------------------------------------------------------------------------

def build_398230601(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_GUARD},
        {"id": 2, "name": FN_STND},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (14, 14),
        "start_dir": "down",
        "camera": {"pos": (836, 812)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            # JP 85 s: colonnade above both seated rows, then the guard corridor.
            _obj("stand_bg", 200001, 2, (516, 0), (320, 290), (0, 0), visible=True, layer=1, scale=200),
            # 2 Aldore Soldiers in dark guard corridor (y=344)
            _npc("sold1", 200002, NPC_ALDORE, _p58(656, 344), "down"),
            _npc("sold2", 200003, NPC_ALDORE, _p58(772, 344), "down"),
            _npc("spec_l1", 200004, NPC_GAWK_MAN, _p58(596, 169), "down", anime_setting=1),
            _npc("spec_l2", 200005, NPC_REDVEST, _p58(654, 141), "down", anime_setting=1),
            _npc("gawk_w", 200006, NPC_BLOND_WOMAN, _p58(886, 197), "right"),
            _npc("gawk_m", 200007, NPC_BLOND_MAN, _p58(944, 197), "left"),
            _npc("spec_r", 200008, NPC_PASSER_1, _p58(1032, 111), "down", anime_setting=1),
            _npc("spec_edge", 200016, NPC_STAND_R, _p58(1119, 111), "down", anime_setting=1),
            # Main cast in arena center
            _npc("wayhem", 200009, NPC_WAYHEM, _p58(830, 626), "down"),
            _npc("pnk2", 200010, NPC_PNK2, _p58(888, 668), "down"),
            _npc("ignacio", 200011, NPC_IGNACIO, _p116(770, 810), "up", size=(116, 116)),
            _npc("suzume", 200012, NPC_SUZUME, _p58(888, 836), "up"),
            # Special poses
            _obj("suz_guard", 200013, 1, _p116(888, 836), (116, 116), POSE_GUARD_LEFT, visible=False),
            _obj("suz_front", 200014, 1, _p116(1006, 668), (116, 116), POSE_GUARD_FRONT, visible=False),
            _obj("way_rem", 200015, 1, _p116(618, 600), (116, 116), POSE_WAY_REM, visible=False, scale=150),
        ],
        "steps": [
            # Intro (JP 74.5..77.4s): Camera pans UP to upper spectator balcony (836, 812 -> 836, 500)
            {"wait": 12},
            {"camera": {"to_pos": (836, 500), "speed": 12}},
            {"letterbox": True},
            {"wait": 12},
            _say(dm, "210001"),
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 12},
            _say(dm, "210003"),
            # Gap d3->d4 (JP 97.5..99.4s): Camera pans DOWN back to arena (836, 500 -> 836, 812)
            {"camera": {"to_pos": (836, 812), "speed": 16}},
            {"wait": 12},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 12},
            _say(dm, "210009"),
            # d10: Suzume draws cyan katana ready!
            {"swap_pose": ("suzume", "suz_guard")},
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            # Internal cut (JP 153.7..157.4s): black fade out -> reposition to arena starting corners -> fade in!
            {"wait": 12},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
            {"parallel": [
                {"hide": "suz_guard"},
                {"show": "suz_front"},
                {"move": "ignacio", "to_pos": _p116(1004, 520), "speed": 255, "animate": False, "face_dir": False},
                {"move": "wayhem", "to_pos": _p58(618, 636), "speed": 255, "animate": False, "face_dir": False},
                {"move": "pnk2", "to_pos": _p58(674, 672), "speed": 255, "animate": False, "face_dir": False},
            ]},
            {"parallel": [
                {"dir": "ignacio", "facing": "down"},
                {"dir": "wayhem", "facing": "down"},
                {"dir": "pnk2", "facing": "down"},
            ]},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 14},
            _say(dm, "210013"),
            # d14: Wayhem steps back slightly and raises remote; PNK-2 responds!
            {"move": "wayhem", "to_pos": _p58(618, 600), "speed": 14, "face_dir": False},
            {"swap_pose": ("wayhem", "way_rem")},
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 36},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_GUARD: assets[FN_GUARD], FN_STND: assets[FN_STND]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 4: 398230602 — 진정한 힘 (sm09 colosseum_arena, 14 dlgs)
# ---------------------------------------------------------------------------

def build_398230602(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_GUARD}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (10, 13),
        "start_dir": "down",
        "camera": {"pos": (604, 754)},
        "bgm": BGM_BATTLE_S2,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            # Left side: Wayhem (facing down -> right) & PNK-2 (hovering saucer NPC_PNK2_FLY -> standing NPC_PNK2!)
            _npc("wayhem", 200001, NPC_WAYHEM, _p58(542, 520), "down", visible=True),
            _npc("pnk2", 200003, NPC_PNK2, _p58(600, 636), "down", visible=False),
            _npc("pnk_fly", 200004, NPC_PNK2_FLY, _p58(600, 622), "down", visible=True),
            # Right side: Ignacio & Suzume (revealed by pan right to 1010,754!)
            _npc("ignacio", 200005, NPC_IGNACIO, _p116(1058, 552), "down", size=(116, 116)),
            _npc("suzume", 200006, NPC_SUZUME, _p58(999, 756), "down", visible=False),
            _obj("suz_guard", 200007, 1, _p116(999, 756), (116, 116), POSE_GUARD_LEFT, visible=True),
        ],
        "steps": [
            {"wait": 24},
            _say(dm, "210001"),
            # PNK-2 lands cleanly; crowd cheers from off-screen right
            {"swap_pose": ("pnk_fly", "pnk2")},
            {"dir": "pnk2", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            # Gap d3->d4 (JP 718.5..720.1s): Wayhem & PNK-2 look right -> Camera pans RIGHT (+406px -> 1010,754)!
            {"parallel": [
                {"dir": "wayhem", "facing": "right"},
                {"dir": "pnk2", "facing": "right"},
                {"camera": {"to_pos": (1010, 754), "speed": 20}},
            ]},
            {"wait": 12},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            # JP 731.47–732.3. Sheathe during the line, before the return pan.
            {"parallel": [
                _say(dm, "210006"),
                {"wait": 38},
                {"swap_pose": ("suz_guard", "suzume")},
                {"dir": "suzume", "facing": "down"},
            ]},
            {"camera": {"to_pos": (604, 754), "speed": 22}},
            {"wait": 10},
            _say(dm, "210007"),
            # Gap d7->d8 (JP 747.1..747.9s): PNK-2 turns up toward Wayhem + Emote question (?)!
            {"dir": "pnk2", "facing": "up", "sync": True},
            {"wait": 10},
            {"emote": "pnk2", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            # Wayhem turns down, PNK-2 bounces playfully (d12..d14)
            {"parallel": [
                {"dir": "wayhem", "facing": "down"},
                {"dir": "pnk2", "facing": "down"},
            ]},
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 10},
            {"dir": "wayhem", "facing": "up", "sync": True},
            _say(dm, "210014"),
            {"wait": 36},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_GUARD: assets[FN_GUARD]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 398230701 — 대결 (sm09 colosseum_arena, 9 dlgs)
# ---------------------------------------------------------------------------

def build_398230701(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (14, 16),
        "start_dir": "down",
        "camera": {"pos": (836, 928)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("wayhem", 200001, NPC_WAYHEM, _p58(830, 577), "down"),
            _npc("pnk2", 200002, NPC_PNK2, _p58(889, 670), "down"),
            _npc("ignacio", 200003, NPC_IGNACIO, _p116(768, 864), "up", size=(116, 116)),
            _npc("suzume", 200004, NPC_SUZUME, _p58(888, 893), "up"),
            _npc("pnk_fly", 200006, NPC_PNK2_FLY, _p58(889, 666), "down", visible=False),
            _obj("suz_up_sw", 200007, 1, _p116(888, 893), (116, 116), POSE_SUZ_UP_SW, visible=False),
        ],
        "steps": [
            {"wait": 24},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            # JP 79.53 and 79.90: two brief vertical jolts before PNK-2 objects.
            # Keep its facing and return to the same tile between the two beats.
            {"move": "pnk2", "to_pos": _p58(889, 653), "speed": 45, "animate": False, "face_dir": False},
            {"move": "pnk2", "to_pos": _p58(889, 670), "speed": 45, "animate": False, "face_dir": False},
            {"wait": 18},
            {"move": "pnk2", "to_pos": _p58(889, 661), "speed": 24, "animate": False, "face_dir": False},
            {"move": "pnk2", "to_pos": _p58(889, 670), "speed": 24, "animate": False, "face_dir": False},
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            # Gap d5->d6 (JP 98.8..99.7s): Emote sweat on Suzume!
            {"wait": 12},
            {"emote": "suzume", "kind": "sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            # d8..d9: Wayhem stays facing down (verified in JP 701_end.jpg)!
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # Post-d9: PNK-2 lifts off hovering (NPC_PNK2_FLY), Suzume readies katana!
            {"wait": 12},
            {"swap_pose": ("pnk2", "pnk_fly")},
            {"wait": 20},
            {"swap_pose": ("suzume", "suz_up_sw")},
            {"wait": 36},
            {"letterbox": False},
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
# Scene 6: 398230702 — 예상 밖 (sm09 colosseum_arena, 32 dlgs)
# ---------------------------------------------------------------------------

def build_398230702(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    from story_backgrounds.fields.field_823 import axe_arc

    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_PUSH}]
    atlas = Image.new("RGBA", (696, 508 + 144))
    atlas.paste(Image.open(io.BytesIO(assets[FN_AXE])), (0, 0))
    for i, frame in enumerate(axe_arc()):
        atlas.paste(Image.fromarray(frame), (100*i, 508))

    # 8 hovering mass-produced robots (NPC_PNK2_FLY = 100017410) in exact V-formation around Wayhem (836, 575)!
    robo_coords = [
        ("r1", 200021, 628, 520),
        ("r2", 200022, 742, 520),
        ("r3", 200023, 920, 520),
        ("r4", 200024, 1034, 520),
        ("r5", 200025, 685, 580),
        ("r6", 200026, 977, 580),
        ("r7", 200027, 772, 637),
        ("r8", 200028, 890, 637),
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (14, 16),
        "start_dir": "down",
        "camera": {"pos": (836, 928)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            # 2 Aldore Soldiers in upper guard corridor (visible when camera pans UP to 836,696)
            _npc("sold2", 200001, NPC_ALDORE, _p58(742, 309), "down"),
            _npc("sold1", 200002, NPC_ALDORE, _p58(830, 309), "down"),
            # Main cast
            _npc("wayhem", 200003, NPC_WAYHEM, _p58(832, 577), "down"),
            _obj("way_rem", 200004, 1, _p116(832, 577), (116, 116), POSE_WAY_REM, visible=False, scale=150),
            # Knocked-out PNK-2 lying on arena floor uses genuine NPC_PNK2_FLY left-facing downed sprite!
            _npc("pnk_dead", 200005, NPC_PNK2_FLY, _p58(827, 760), "left"),
            _npc("suzume", 200006, NPC_SUZUME, _p58(830, 825), "up", visible=False),
            _obj("suz_sw_l", 200007, 1, _p116(830, 825), (116, 116), POSE_SUZ_SW_L, visible=True),
            _npc("ignacio", 200008, NPC_IGNACIO, _p116(795, 955), "up", size=(116, 116)),
            # Ignacio axe poses for d28..d32 (116x160 full-height!)
            # Match the staged NPC's position on either side of the walk.
            _obj("ign_rdy", 200009, 1, _p116x160(770, 898), (116, 160), POSE_IGN_READY, visible=False),
            _obj("ign_axe_dn", 200010, 1, _p116x160(666, 648), (116, 160), POSE_IGN_AXE_DN, visible=False),
            _obj("ign_swing", 200011, 1, _p116(770, 898), (116, 116), POSE_IGN_SLAM, visible=False),
            *[_obj(f"arc{i}", 200012+i, 1, (516, 689), (100, 144), (100*i, 508),
                   visible=False, layer=3, scale=229) for i in range(4)],
            # 8 mass-produced hovering robots (initially hidden, fly in from top at d14!)
            *[_npc(rn, rid, NPC_PNK2_FLY, _p58(rx, 380), "down", visible=False) for rn, rid, rx, _ in robo_coords],
        ],
        "steps": [
            {"wait": 24},
            # JP 241.2–241.7 s: sheathe during line one, before Ignacio advances.
            {"parallel": [
                _say(dm, "210001"),
                {"wait": 20},
                {"swap_pose": ("suz_sw_l", "suzume")},
                {"dir": "suzume", "facing": "up"},
            ]},
            {"move": "ignacio", "to_pos": _p116(795, 862), "speed": 18},
            {"dir": "ignacio", "facing": "up", "sync": True},
            {"wait": 10},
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
            # Gap d9->d10 (JP 290.1..291.8s): Camera pans UP (836,928 -> 836,696) to Aldore soldiers!
            {"camera": {"to_pos": (836, 696), "speed": 12}},
            {"parallel": [
                {"dir": "sold2", "facing": "right"},
                {"dir": "sold1", "facing": "left"},
            ]},
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            # Gap d11->d12 (JP 303.7..304.6s): Camera pans DOWN back to arena (836,696 -> 836,928)!
            {"camera": {"to_pos": (836, 928), "speed": 16}},
            {"parallel": [
                {"dir": "sold2", "facing": "down"},
                {"dir": "sold1", "facing": "down"},
            ]},
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 10},
            {"swap_pose": ("wayhem", "way_rem")},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            # 8 hovering robots fly in into V-formation around Wayhem!
            {"parallel": [{"show": rn} for rn, _, _, _ in robo_coords]},
            {"parallel": [
                {"move": rn, "to_pos": _p58(rx, ry), "speed": 18}
                for rn, _, rx, ry in robo_coords
            ]},
            {"wait": 12},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            {"wait": 10},
            _say(dm, "210017"),
            {"wait": 10},
            _say(dm, "210018"),
            {"wait": 10},
            _say(dm, "210019"),
            # d20: "에러 발생." -> d21 -> Gap d21->d22 (JP 360.0..361.9s): Camera pans UP (836,928 -> 836,696)!
            {"wait": 10},
            _say(dm, "210020"),
            {"wait": 10},
            _say(dm, "210021"),
            {"parallel": [
                {"swap_pose": ("way_rem", "wayhem")},
                {"camera": {"to_pos": (836, 696), "speed": 14}},
            ]},
            {"wait": 10},
            _say(dm, "210022"),
            # Robots go berserk & zoom UP off-screen toward spectators! Wayhem turns UP watching in horror!
            {"parallel": [
                {"dir": "wayhem", "facing": "up"},
                *[{"move": rn, "to_pos": _p58(rx, 180), "speed": 30} for rn, _, rx, _ in robo_coords],
            ]},
            {"parallel": [{"hide": rn} for rn, _, _, _ in robo_coords]},
            {"wait": 10},
            _say(dm, "210023"),
            # BGM switches to EMERGENCY (400107) at d24 "로봇들이 폭주한다!"
            {"bgm_fadeout": 60},
            {"bgm": BGM_EMERGENCY, "fade": 15},
            {"wait": 8},
            _say(dm, "210024"),
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            {"wait": 10},
            _say(dm, "210027"),
            # Gap d27->d28: pan down, repel the robots, then follow Ignacio to Wayhem.
            {"camera": {"to_pos": (836, 928), "speed": 16}},
            # Two of the robots that left at line 22 return from opposite edges.
            {"parallel": [
                {"teleport": "r1", "to_pos": _p58(456, 947)},
                {"teleport": "r4", "to_pos": _p58(1216, 855)},
            ]},
            {"parallel": [
                {"show": "r1"}, {"show": "r4"},
                {"move": "r1", "to_pos": _p58(694, 947), "speed": 90},
                {"move": "r4", "to_pos": _p58(925, 855), "speed": 110},
            ]},
            {"swap_pose": ("ignacio", "ign_rdy")},
            {"wait": 10},
            {"parallel": [
                # JP 389.92–390.42. Suzume evades as the swing starts.
                {"move": "suzume", "to_pos": _p58(856, 872), "speed": 16},
                {"swap_pose": ("ign_rdy", "ign_swing")},
                {"show": "arc0"}, {"wait": 2},
                {"swap_pose": ("arc0", "arc1")}, {"wait": 2},
                {"swap_pose": ("arc1", "arc2")}, {"wait": 2},
                {"move": "r1", "to_pos": _p58(456, 947), "speed": 110},
                {"move": "r4", "to_pos": _p58(1216, 855), "speed": 110},
                {"swap_pose": ("arc2", "arc3")}, {"wait": 2},
                {"hide": "arc3"},
            ]},
            {"parallel": [{"hide": "r1"}, {"hide": "r4"}]},
            # Keep the blade on the ground through JP 391.5.
            {"wait": 58},
            {"swap_pose": ("ign_swing", "ign_rdy")},
            {"emote": "ign_rdy", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -18},
            {"wait": 55},
            # At 396s he sheaths the axe and walks. Only the NPC has walk frames.
            {"swap_pose": ("ign_rdy", "ignacio")},
            {"parallel": [
                {"camera": {"to_pos": (778, 928), "speed": 14}},
                {"move": "ignacio", "to_pos": _p116(695, 654), "speed": 36, "axis_order": 1},
            ]},
            {"swap_pose": ("ignacio", "ign_axe_dn")},
            {"wait": 10},
            _say(dm, "210028"),
            # d29: Wayhem turns left toward Ignacio; Ignacio lowers axe -> faces right toward Wayhem (matches JP t=403.5s)!
            {"parallel": [
                {"swap_pose": ("ign_axe_dn", "ignacio")},
                {"dir": "ignacio", "facing": "right"},
                {"dir": "wayhem", "facing": "left"},
            ]},
            {"wait": 10},
            _say(dm, "210029"),
            {"wait": 10},
            _say(dm, "210030"),
            # d31: Ignacio faces down toward Suzume!
            {"dir": "ignacio", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210031"),
            {"wait": 10},
            _say(dm, "210032"),
            {"wait": 36},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_PUSH: _png_bytes(np.array(atlas))},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 7: 398230703 — 보랏빛 빛 (sm09 -> sm11 -> sm09, 42 dlgs)
# ---------------------------------------------------------------------------

def build_398230703(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_GUARD},
        {"id": 2, "name": FN_CRK},
    ]

    def play_wave(prefix, count, hold=4):
        yield {"show": f"{prefix}0", "sync": False}
        for i in range(1, count):
            yield {"wait": hold}
            yield {"swap_pose": (f"{prefix}{i-1}", f"{prefix}{i}"), "sync": False}
        yield {"wait": hold}
        yield {"hide": f"{prefix}{count-1}"}

    corridor = []
    for i, gap in enumerate((34, 14, 4, 0)):
        n = 3*i
        corridor.extend([{"show": f"beam{n}", "sync": False}, {"wait": 2},
                         {"swap_pose": (f"beam{n}", f"beam{n+1}"), "sync": False}, {"wait": 2},
                         {"swap_pose": (f"beam{n+1}", f"beam{n+2}"), "sync": False}, {"wait": 2},
                         {"hide": f"beam{n+2}", "sync": False},
                         {"show": f"brk{i+1}", "sync": False}])
        if i == 3:
            corridor.append({"dir": "wayhem", "facing": "up", "sync": False})
            corridor.append({"move": "brk4", "to_pos": _p58(422, 430), "speed": 64,
                             "animate": False, "face_dir": False, "sync": False})
        if gap:
            corridor.append({"wait": gap})
    sm09_p1_actors = [
        *[_obj(f"edge{i}", 200063+i, 2, (284, 449), (280, 218),
               (i % 3 * 280, 1520 + i // 3 * 218), visible=False, layer=3, scale=229)
          for i in range(5)],
        *[_obj(f"wave{i}", 200042+i, 2, (690, 359), (280, 308),
               (i % 3 * 280, 444 + i // 3 * 308), visible=False, layer=3, scale=229)
          for i in range(9)],
        *[_obj(f"beam{i}", 200051+i, 2, (284, 243), (112, 76),
               (i % 6 * 112, 1368 + i // 6 * 76), visible=False, layer=3, scale=229)
          for i in range(12)],
        _obj("crack", 200011, 2, (690, 761), (280, 104), (0, 0), visible=False, layer=1, scale=229),
        *[_obj(f"slash{i}", 200035+i, 2, (1067, 359), (162, 170),
               (i % 4 * 162, 104 + i // 4 * 170), visible=False, layer=3, scale=229)
          for i in range(7)],
        _obj("ign_p1_dn", 200012, 1, _p116x160(1009, 753), (116, 160), POSE_IGN_AXE_DN, visible=True),
        _obj("ign_p1_slm", 200013, 1, _p116(1009, 788), (116, 116), POSE_IGN_GROUND, visible=False),
        _obj("ign_p1_r", 200014, 1, _p116x160(991, 734), (116, 160), POSE_IGN_READY, visible=False, revers=1),
        _obj("suz_p1_sl", 200015, 1, _p116(1206, 666), (116, 116), POSE_SUZ_SLASH, visible=False),
        _npc("fly1", 200016, NPC_PNK2_FLY, _p58(887, 880), "up"),
        _npc("fly2", 200017, NPC_PNK2_FLY, _p58(947, 951), "up"),
        _npc("fly3", 200018, NPC_PNK2_FLY, _p58(1061, 951), "up"),
        _npc("fly4", 200019, NPC_PNK2_FLY, _p58(1122, 880), "up"),
        _npc("fly5", 200020, NPC_PNK2_FLY, _p58(1460, 628), "left", visible=False),
        _npc("fly6", 200068, NPC_PNK2_FLY, _p58(1516, 650), "left", visible=False),
        _npc("fly_top", 200069, NPC_PNK2_FLY, _p58(1058, 404), "down", visible=False),
        # Both axe cells share the same foot line. The full arc starts 62 source pixels higher.
        _obj("ign_arc", 200070, 1, (901, 561), (116, 198), POSE_IGN_DESCENT, visible=False),
        _obj("suz_top", 200071, 1, _p116(1098, 598), (116, 116), POSE_SUZ_SW_R, visible=False),
        _obj("suz_in", 200072, 1, _p116(1206, 394), (116, 116), POSE_GUARD_IN, visible=False),
        _obj("suz_cut", 200073, 1, _p116(1206, 666), (116, 116), POSE_GUARD_CUT, visible=False),
        _obj("suz_low", 200074, 1, _p116(1206, 666), (116, 116), POSE_GUARD_LOW, visible=False),
        *[_obj(f"dust{i}", 200075+i, 2, (846, 712), (144, 80),
               (648, 104+i*80), visible=False, layer=3, scale=229) for i in range(4)],
        *[_obj(f"upper{i}", 200079+i, 2, (919, 359), (112, 75),
               (280+i*112, 0), visible=False, layer=3, scale=229) for i in range(4)],
    ]

    sm09_p3_actors = [
        # 4 downed/white-tailed hovering robots scattered in upper dark corridor (genuine NPC_PNK2_FLY dir=left/right!)
        _npc("brk1", 200021, NPC_PNK2_FLY, _p58(712, 314), "left", visible=False),
        _npc("brk2", 200022, NPC_PNK2_FLY, _p58(542, 342), "left", visible=False),
        _npc("brk3", 200023, NPC_PNK2_FLY, _p58(658, 371), "right", visible=False),
        _npc("brk4", 200024, NPC_PNK2_FLY, _p58(215, 430), "right", visible=False),
        # Main cast in Chunk 3
        _npc("wayhem", 200025, NPC_WAYHEM, _p58(596, 574), "down", visible=False),
        _obj("way_sit", 200026, 1, _p116(596, 574), (116, 116), POSE_WAY_SIT, visible=False, scale=150),
        _obj("way_win", 200027, 1, _p116(543, 694), (116, 116), POSE_WAY_WIN, visible=False, scale=150),
        _npc("pnk2", 200028, NPC_PNK2, _p58(597, 760), "up", visible=False),
        _obj("pnk_dy", 200029, 1, _p116(597, 760), (116, 116), POSE_PNK_DYING, visible=False, scale=150),
        _npc("suzume", 200030, NPC_SUZUME, _p58(601, 1340), "up", visible=False),
        _obj("suz_sw", 200031, 1, _p116(601, 624), (116, 116), POSE_GUARD_FRONT, visible=False),
        _npc("ignacio", 200032, NPC_IGNACIO, _p116(590, 1400), "up", size=(116, 116), visible=False),
        _npc("sold1", 200033, NPC_ALDORE, _p58(1020, 735), "left", visible=False),
        _npc("sold2", 200034, NPC_ALDORE, _p58(1020, 795), "left", visible=False),
        _npc("pnk_fly", 200083, NPC_PNK2_FLY, _p58(599, 784), "up", visible=False),
    ]

    # Chunk 1: sm09 (switch=0), Ignacio axe slam (flash #1 + shake #1 + cracks!) -> pan right -> Suzume slash -> move_map(11)
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (17, 16),
        "start_dir": "down",
        "camera": {"pos": (1010, 898)},
        "bgm": BGM_BATTLE_S2,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": True,
        "actors": sm09_p1_actors + sm09_p3_actors,
        "steps": [
            # Hold on Ignacio with giant axe facing 4 hovering robots (matches JP t=822..824.2s before white flash!)
            {"wait": 110},
            # JP 824.07–824.53. The red arc and dust precede the white peak.
            {"swap_pose": ("ign_p1_dn", "ign_arc")},
            {"wait": 4},
            {"swap_pose": ("ign_arc", "ign_p1_slm")},
            *play_wave("dust", 4),
            {"shake": {"power": 8, "speed": 5, "duration": 1}},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 16, "layer": 3, "hold": 4},
            {"parallel": [
                {"show": "crack"},
                {"hide": "fly1"},
                {"hide": "fly2"},
                {"hide": "fly3"},
                {"hide": "fly4"},
            ]},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 12, "layer": 3, "hold": 6},
            *play_wave("wave", 9),
            {"shake": "stop"},
            # JP 825.65–826.48. Return to the high guard, hit the upper robot,
            # then pan right to a separate pair of incoming robots.
            {"swap_pose": ("ign_p1_slm", "ign_p1_dn")},
            {"parallel": [
                {"show": "fly_top"},
                {"move": "fly_top", "to_pos": _p58(1058, 493), "speed": 54},
            ]},
            {"parallel": [
                {"show": "suz_top"},
                {"swap_pose": ("ign_p1_dn", "ign_p1_r")},
                {"move": "fly_top", "to_pos": _p58(1058, 284), "speed": 94, "face_dir": False},
                *play_wave("upper", 4, hold=2),
            ]},
            {"parallel": [
                # Clear the top of the pan before dropping into the next pair.
                {"move": "suz_top", "to_pos": _p116(1098, 394), "speed": 255,
                 "animate": False, "face_dir": False},
                {"hide": "fly_top"},
                {"show": "fly5"}, {"show": "fly6"},
                {"move": "fly5", "to_pos": _p58(1265, 628), "speed": 64},
                {"move": "fly6", "to_pos": _p58(1320, 650), "speed": 64},
                {"camera": {"to_pos": (1126, 898), "speed": 38}},
                {"wait": 9},
                {"hide": "suz_top"},
                {"wait": 11},
                {"show": "suz_in"},
                {"move": "suz_in", "to_pos": _p116(1206, 666), "speed": 255,
                 "animate": False, "face_dir": False},
            ]},
            # JP 826.97 and 827.17. Draw the arc only on the second cut.
            {"show": "slash0", "sync": False},
            {"wait": 2},
            {"swap_pose": ("slash0", "slash1"), "sync": False},
            {"wait": 2},
            {"swap_pose": ("slash1", "slash2"), "sync": False},
            {"wait": 2},
            {"hide": "slash2", "sync": False},
            {"swap_pose": ("suz_in", "suz_cut"), "sync": False},
            {"wait": 6},
            {"show": "slash3", "sync": False},
            {"wait": 2},
            {"swap_pose": ("slash3", "slash4"), "sync": False},
            {"wait": 2},
            {"swap_pose": ("suz_cut", "suz_p1_sl"), "sync": False},
            {"swap_pose": ("slash4", "slash5"), "sync": False},
            {"wait": 2},
            {"swap_pose": ("slash5", "slash6"), "sync": False},
            {"wait": 2},
            {"parallel": [
                {"hide": "slash6"},
                {"swap_pose": ("suz_p1_sl", "suz_low")},
                {"move": "fly5", "to_pos": _p58(1520, 628), "speed": 100},
                {"move": "fly6", "to_pos": _p58(1576, 650), "speed": 100},
            ]},
            {"parallel": [
                {"hide": "fly5"}, {"hide": "fly6"},
                {"swap_pose": ("suz_low", "suz_in")},
            ]},
            {"wait": 24},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            _move_map_cmd(11, 9, 13, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm11 colosseum_lobby (switch=0), d1..d4 -> spectators flee -> robot chases -> set_switch=1 -> move_map(9)
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 794)},
        "bgm": None,  # Keep BGM_BATTLE_S2 playing continuously across lobby cut
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            # Exact JP sm11 lobby positions (matched to 703_key.jpg t=831s)
            _npc("gawk_w", 200001, NPC_GAWK_WOMAN, _p58(525, 511), "down"),
            _npc("gawk_m", 200002, NPC_GAWK_MAN, _p58(580, 561), "down"),
            _npc("pass1", 200003, NPC_PASSER_1, _p58(365, 756), "left"),
            _npc("pass2", 200004, NPC_REDVEST, _p58(415, 716), "left"),
            # 3 runaway robots chasing passersby across lower dark corridor (JP t=831..833s!)
            _npc("lbot1", 200005, NPC_PNK2_FLY, _p58(546, 721), "left"),
            _npc("lbot2", 200006, NPC_PNK2_FLY, _p58(490, 779), "left"),
            _npc("lbot3", 200007, NPC_PNK2_FLY, _p58(546, 837), "left"),
            _npc("chase_bot", 200008, NPC_PNK2_FLY, _p58(900, 560), "left", visible=False),
        ],
        "steps": [
            # Passersby flee left chased by 3 runaway robots while Gawking Man & Woman react (d1..d4)
            {"parallel": [
                _say(dm, "210001"),
                {"move": "pass1", "to_pos": _p58(160, 756), "speed": 14},
                {"move": "pass2", "to_pos": _p58(160, 716), "speed": 14},
                {"move": "lbot1", "to_pos": _p58(160, 721), "speed": 18},
                {"move": "lbot2", "to_pos": _p58(160, 779), "speed": 18},
                {"move": "lbot3", "to_pos": _p58(160, 837), "speed": 18},
            ]},
            {"parallel": [
                {"hide": "pass1"},
                {"hide": "pass2"},
                {"hide": "lbot1"},
                {"hide": "lbot2"},
                {"hide": "lbot3"},
            ]},
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # Post-d4: Gawking Man runs LEFT off-screen, then Gawking Woman runs LEFT off-screen, then runaway robot zooms past!
            {"letterbox": False},
            {"move": "gawk_m", "to_pos": _p58(180, 563), "speed": 26},
            {"hide": "gawk_m"},
            {"move": "gawk_w", "to_pos": _p58(180, 530), "speed": 26},
            {"hide": "gawk_w"},
            {"show": "chase_bot"},
            {"move": "chase_bot", "to_pos": _p58(180, 560), "speed": 34},
            {"hide": "chase_bot"},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_703, "enable": 1}},
            {"sync": True},
            _move_map_cmd(9, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 3: sm09 return (switch=1), d5..d42 -> reset switch=0 -> end_scene
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (604, 812)},
        "bgm": None,
        "fade_in": False,  # We hide p1 actors & show p3 actors while still black, then fade in cleanly!
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": sm09_p1_actors + sm09_p3_actors,
        "steps": [
            # Hide p1 actors & show p3 initial actors while screen is black
            {"parallel": [
                {"hide": "crack"},
                {"hide": "ign_p1_dn"},
                {"hide": "ign_p1_slm"},
                {"hide": "ign_p1_r"},
                {"hide": "suz_p1_sl"},
                {"hide": "suz_in"},
                {"hide": "fly1"},
                {"hide": "fly2"},
                {"hide": "fly3"},
                {"hide": "fly4"},
                {"hide": "fly5"},
                {"show": "wayhem"},
                {"dir": "wayhem", "facing": "left"},
                {"show": "pnk_fly"},
            ]},
            {"sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
            *corridor,
            # JP 862.5s: hold the white peak across the pose change, then reveal
            # the outer ring entering from the right. The first blast uses layer 3 too.
            {"shake": {"power": 5, "speed": 5, "duration": 1}},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 48, "layer": 3, "hold": 2},
            {"swap_pose": ("pnk_fly", "pnk2")},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 48, "layer": 3, "hold": 0},
            *play_wave("edge", 5),
            {"shake": "stop"},
            {"dir": "wayhem", "facing": "down"},
            {"letterbox": True},
            {"wait": 10},
            _say(dm, "210005"),
            # JP 868–871. Wayhem collapses after calling out. Suzume leads.
            {"parallel": [
                {"swap_pose": ("wayhem", "way_sit")},
                {"show": "suzume"},
                {"move": "suzume", "to_pos": _p58(601, 624), "speed": 36},
                {"wait": 34},
                {"show": "ignacio"},
                {"move": "ignacio", "to_pos": _p116(590, 815), "speed": 30},
            ]},
            {"parallel": [
                {"swap_pose": ("suzume", "suz_sw")},
                {"dir": "ignacio", "facing": "up"},
            ]},
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            # d8: Wayhem gets up in place & rushes left of PNK-2 (538, 695) begging Ignacio not to smash PNK-2!
            {"swap_pose": ("way_sit", "wayhem")},
            {"move": "wayhem", "to_pos": _p58(538, 695), "speed": 20, "axis_order": 1},
            {"dir": "wayhem", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # d10: Suzume sheathes broken katana
            {"swap_pose": ("suz_sw", "suzume")},
            {"dir": "suzume", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            # Gap d12->d13 (JP 915.0..916.1s): Camera pans DOWN (+116px -> 604,928), Ignacio steps back (595,895), PNK-2 powers down!
            {"bgm_fadeout": 60},
            {"parallel": [
                {"camera": {"to_pos": (604, 928), "speed": 12}},
                {"move": "ignacio", "to_pos": _p116(595, 895), "speed": 14, "face_dir": False},
                {"swap_pose": ("pnk2", "pnk_dy")},
            ]},
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 14},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            # Gap d15->d16 (JP 936.4..938.3s + EN 1677.5s): PNK-2 stands up -> silence (...) -> idea (lightbulb) -> BGM_PORTTOWN (400203)!
            {"swap_pose": ("pnk_dy", "pnk2")},
            {"dir": "pnk2", "facing": "down", "sync": True},
            {"emote": "pnk2", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 55},
            {"emote": "pnk2", "kind": "idea", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            {"bgm": BGM_PORTTOWN, "fade": 20},
            _say(dm, "210016"),
            {"wait": 12},
            _say(dm, "210017"),
            # d18: "웨이험." -> Emote exclamation (!) on Wayhem (JP 957.5..958.6s)!
            {"wait": 10},
            _say(dm, "210018"),
            {"emote": "wayhem", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            # Gap d18->d19 (JP 959.6..960.5s): Camera pans RIGHT (+116px -> 720,928), Aldore Soldiers 1 & 2 walk in from right!
            {"parallel": [
                {"camera": {"to_pos": (720, 928), "speed": 18}},
                {"show": "sold1"},
                {"show": "sold2"},
                {"move": "sold1", "to_pos": _p58(776, 735), "speed": 22},
                {"move": "sold2", "to_pos": _p58(800, 795), "speed": 22},
                {"dir": "wayhem", "facing": "right"},
                {"dir": "ignacio", "facing": "right"},
            ]},
            {"wait": 10},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            {"wait": 10},
            _say(dm, "210021"),
            # Gap d21->d22 (JP 982.5..984.5s): Soldiers leave right; Camera pans LEFT (-174px -> 546,928); Wayhem looks downcast!
            {"parallel": [
                {"move": "sold1", "to_pos": _p58(1020, 745), "speed": 16},
                {"move": "sold2", "to_pos": _p58(1020, 800), "speed": 16},
                {"camera": {"to_pos": (546, 928), "speed": 14}},
            ]},
            {"hide": "sold1"},
            {"hide": "sold2"},
            {"parallel": [
                {"dir": "wayhem", "facing": "down"},
                {"dir": "ignacio", "facing": "up"},
            ]},
            {"wait": 10},
            _say(dm, "210022"),
            {"wait": 10},
            _say(dm, "210023"),
            {"wait": 10},
            _say(dm, "210024"),
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            {"wait": 10},
            _say(dm, "210027"),
            {"wait": 10},
            _say(dm, "210028"),
            {"wait": 10},
            _say(dm, "210029"),
            # d30: Wayhem poses triumphantly then walks off right with PNK-2!
            {"move": "way_win", "to_pos": _p116(543, 694), "speed": 255, "animate": False, "face_dir": False},
            {"swap_pose": ("wayhem", "way_win")},
            {"wait": 10},
            _say(dm, "210030"),
            {"swap_pose": ("way_win", "wayhem")},
            {"parallel": [
                {"move": "wayhem", "to_pos": _p58(960, 722), "speed": 18},
                {"move": "pnk2", "to_pos": _p58(960, 792), "speed": 18},
                {"dir": "suzume", "facing": "right"},
                {"dir": "ignacio", "facing": "right"},
            ]},
            {"hide": "wayhem"},
            {"hide": "pnk2"},
            # Gap d30->d31 (JP 1044.2..1046.1s): Dual silence (...) emotes on Suzume & Ignacio simultaneously!
            {"parallel": [
                {"emote": "suzume", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
                {"emote": "ignacio", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -16},
            ]},
            {"wait": 55},
            _say(dm, "210031"),
            {"wait": 10},
            _say(dm, "210032"),
            {"wait": 10},
            _say(dm, "210033"),
            # Gap d33->d34: Camera pans right (+58px -> 604,928), Ignacio walks closer to Suzume (594,813) facing up!
            {"parallel": [
                {"camera": {"to_pos": (604, 928), "speed": 12}},
                {"move": "ignacio", "to_pos": _p116(594, 813), "speed": 16},
                {"dir": "suzume", "facing": "down"},
            ]},
            {"dir": "ignacio", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dm, "210034"),
            {"wait": 10},
            _say(dm, "210035"),
            # Gap d35->d36 (JP 1075.5..1077.0s): Emote question (?) on Ignacio!
            {"emote": "ignacio", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -16},
            {"wait": 45},
            _say(dm, "210036"),
            {"wait": 10},
            _say(dm, "210037"),
            {"wait": 10},
            _say(dm, "210038"),
            {"wait": 10},
            _say(dm, "210039"),
            # Gap d39->d40 (JP 1092..1093s): Suzume walks right (597->760, 604) & camera pans right (604->692, 928); Ignacio turns right!
            {"parallel": [
                {"camera": {"to_pos": (692, 928), "speed": 16}},
                {"move": "suzume", "to_pos": _p58(760, 604), "speed": 18},
                {"dir": "ignacio", "facing": "right"},
            ]},
            {"dir": "suzume", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dm, "210040"),
            {"wait": 10},
            _say(dm, "210041"),
            {"wait": 10},
            _say(dm, "210042"),
            # Ignacio laughs heartily facing down!
            {"dir": "ignacio", "facing": "down", "sync": True},
            {"wait": 40},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_703, "enable": 0}},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "switch": (SWITCH_703, 0), "director_eid": 200001, "strip_end_scene": True},
            {"spec": p2, "switch": (SWITCH_703, 0), "director_eid": 200000, "strip_end_scene": True},
            {"spec": p3, "switch": (SWITCH_703, 1), "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_GUARD: assets[FN_GUARD], FN_CRK: assets[FN_CRK]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 8: 398230801 — 대련 (sm10 moonlit_snowy_cliff, 9 dlgs)
# ---------------------------------------------------------------------------

def build_398230801(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 794)},
        "bgm": BGM_PRELUDE,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            # Lasswell on moonlit cliff peak (540, 1078)
            _obj("las_prac", 200001, 1, _p116(540, 1078), (116, 116), POSE_LAS_PRAC, visible=True),
            _obj("las_dn", 200002, 1, _p116(540, 1078), (116, 116), POSE_LAS_DN, visible=False),
            # Ignacio starts down near campfire (740, 2020) -> walks up to (540, 1266) facing Lasswell!
            _npc("ignacio", 200003, NPC_IGNACIO, _p116(740, 2020), "up", size=(116, 116)),
            _obj("ign_axe_up", 200004, 1, _p116x160(540, 1266), (116, 160), POSE_IGN_AXE_UP, visible=False),
        ],
        "steps": [
            # Intro (JP 95..119s, verified in 801_intro.jpg):
            # 1) Hold on full moon (550, 794, matches JP t=95..100s) -> pan down to Lasswell practicing on cliff (550, 1496)
            {"wait": 72},
            {"camera": {"to_pos": (550, 1496), "speed": 20}},
            {"wait": 24},
            # 2) Pan down to snowy slope & campfire (550, 1918) as Ignacio walks up into frame (t=108..112s)
            {"parallel": [
                {"camera": {"to_pos": (550, 1918), "speed": 20}},
                {"move": "ignacio", "to_pos": _p116(740, 1920), "speed": 12},
            ]},
            {"wait": 24},
            # 3) Pan back UP to Lasswell still alone practicing (550, 1316, t=116s), then Ignacio enters from below!
            # Stay inside the extended camera bounds. A clamped pan would subtract
            # the entire return delta and hide Ignacio behind the dialogue panel.
            {"move": "ignacio", "to_pos": _p116(540, 1920), "speed": 15},
            {"parallel": [
                {"camera": {"to_pos": (550, 1316), "speed": 22}},
                {"move": "ignacio", "to_pos": _p116(540, 1620), "speed": 28},
            ]},
            {"wait": 16},
            {"swap_pose": ("las_prac", "las_dn")},
            # JP 115.97–119.57: Ignacio calls out from below the frame.
            {"parallel": [
                _say(dm, "210001"),
                {"move": "ignacio", "to_pos": _p116(540, 1266), "speed": 16},
            ]},
            {"dir": "ignacio", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            # JP 131–152 s: leave the exchange quiet until Lasswell agrees.
            {"bgm_fadeout": 60},
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            {"bgm": BGM_THUNDER_MT, "fade": 20},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # Post-d9: Ignacio draws giant red axe facing up!
            {"letterbox": False},
            {"wait": 12},
            {"swap_pose": ("ignacio", "ign_axe_up")},
            {"wait": 45},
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
# Scene 9: 398230802 — 최고의 기쁨 (sm10 moonlit_snowy_cliff — Finale!, 9 dlgs)
# ---------------------------------------------------------------------------

def build_398230802(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    from story_backgrounds.fields.field_823 import DUEL_FRAMES, RIDGE_FRAMES

    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_GUARD},
        {"id": 2, "name": FN_WHT},
    ]

    # A full frame at 250% covers the 640x1138 viewport with the panel hidden.
    memory = [_obj(f"memory{i}", 200001 if i == 0 else 200012 + i, 2, (230, 818),
                   (256, 456), (i % 8 * 256, i // 8 * 456), visible=False, layer=1, scale=250)
              for i in range(24)]
    drift = []
    for i in range(1, len(memory)):
        drift.extend([{"wait": 6}, {"swap_pose": (f"memory{i-1}", f"memory{i}")}])

    # Keep line five open across Lasswell's dash and Ignacio's counter.
    duel = [_obj(f"duel{i}", 200036 + i, 2, (276, 928), (240, 224),
                 (i % 8 * 240, 1368 + i // 8 * 224), visible=False, scale=229)
            for i in range(len(DUEL_FRAMES))]
    attack = []
    for i, (start, end) in enumerate(zip(DUEL_FRAMES, DUEL_FRAMES[1:])):
        attack.extend([{"wait": 2 * (end - start)}, {"swap_pose": (f"duel{i}", f"duel{i+1}")}])

    # JP 609.47–610.2: keep the 96-unit sparks just above the dialogue
    # border as it moves up the map during the slow part of the pan.
    sparks = [_obj(f"ridge{i}", 200052+i, 2, (477, y), (112, 42),
                   (1920, 1368 + i*42), visible=False, scale=229)
              for i, y in enumerate((1059, 1056, 1054, 1051, 1047))]
    clash = []
    for spark, start, end in zip(sparks, RIDGE_FRAMES, RIDGE_FRAMES[1:]):
        clash.extend([{"show": spark["name"]}, {"wait": 2 * (end - start)}, {"hide": spark["name"]}])

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 24),
        "start_dir": "down",
        "camera": {"pos": (550, 1386)},
        "bgm": BGM_BATTLE_S2,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            *memory,
            *duel,
            *sparks,
            # JP 544–551.5 s. They separate as line three starts.
            _obj("las_clash", 200002, 1, _p116(496, 1226), (116, 116), POSE_LAS_CLASH, visible=True),
            _obj("ign_clash", 200003, 1, _p116(584, 1208), (116, 116), POSE_IGN_CLASH, visible=True),
            _obj("las_rdy", 200004, 1, _p116(496, 1226), (116, 116), POSE_LAS_RDY_L, visible=False, revers=1),
            _obj("ign_rdy", 200005, 1, _p116x160(584, 1208), (116, 160), POSE_IGN_READY, visible=False),
            # Vertical duel stances (d6..d9): Lasswell top facing down, Ignacio bottom facing up -> back-facing 116x160 axe!
            _obj("las_sw_dn", 200006, 1, _p116(543, 1091), (116, 116), POSE_LAS_SW_DN, visible=False),
            _obj("las_aura", 200007, 1, _p116(543, 1091), (116, 116), POSE_LAS_AURA, visible=False),
            _obj("las_dn", 200012, 1, _p116(543, 1091), (116, 116), POSE_LAS_DN, visible=False),
            _npc("ignacio", 200008, NPC_IGNACIO, _p116(534, 1279), "up", size=(116, 116), visible=False),
            _obj("ign_axe_up", 200009, 1, _p116x160(534, 1279), (116, 160), POSE_IGN_AXE_UP, visible=False),
            # Suzume memory spirit appearing above Ignacio during white flashback!
            _obj("suz_mem", 200010, 1, _p116(543, 1177), (116, 116), POSE_GUARD_MEMORY, visible=False),
        ],
        "steps": [
            {"wait": 24},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            {"parallel": [
                {"swap_pose": ("las_clash", "las_rdy")},
                {"swap_pose": ("ign_clash", "ign_rdy")},
                {"move": "las_rdy", "to_pos": _p116(390, 1239), "speed": 12, "animate": False, "face_dir": False},
                {"move": "ign_rdy", "to_pos": _p116x160(650, 1205), "speed": 9, "animate": False, "face_dir": False},
                _say(dm, "210003"),
            ]},
            {"wait": 12},
            _say(dm, "210004"),
            {"wait": 10},
            {"parallel": [
                _say(dm, "210005"),
                {"wait": 38},
                {"hide": "las_rdy"},
                {"swap_pose": ("ign_rdy", "duel0")},
                *attack,
                {"wait": 6},
                {"swap_pose": (f"duel{len(duel)-1}", "las_sw_dn")},
                {"show": "ignacio"},
                {"dir": "ignacio", "facing": "up"},
            ]},
            {"wait": 12},
            _say(dm, "210006"),
            # d7: Ignacio raises giant red axe!
            {"swap_pose": ("ignacio", "ign_axe_up")},
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            # Gap d8->d9 (JP 586.9..598.4s): Purple Lightning aura charges -> WHITE FADE -> white memory with Suzume! -> WHITE FADE back!
            {"letterbox": False},
            {"swap_pose": ("las_sw_dn", "las_aura")},
            {"wait": 36},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 20},
            {"parallel": [
                {"show": "memory0"},
                {"hide": "las_aura"},
                # JP 594 s. The white memory frames both speakers lower.
                {"teleport": "ign_axe_up", "to_pos": _p116x160(543, 1404)},
                {"show": "suz_mem"},
            ]},
            {"bgm_fadeout": 60},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 10},
            # JP 594.3 s: the new cue starts as the lights drift across the memory.
            {"wait": 64},
            {"bgm": BGM_GRANDNAV, "fade": 20},
            *drift,
            {"wait": 12},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 16},
            {"parallel": [
                {"hide": "memory23"},
                {"hide": "suz_mem"},
                {"teleport": "ign_axe_up", "to_pos": _p116x160(543, 1334)},
                {"show": "las_dn"},
            ]},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 12},
            {"letterbox": True},
            # Hold the final exchange for 4.5 s, then cut both fighters and
            # the camera together. Wait for the line to close before panning.
            {"parallel": [
                _say(dm, "210009"),
                {"wait": 270},
                {"camera": {"to_pos": (550, 1034), "speed": 0}},
                {"hide": "las_dn"},
                {"hide": "ign_axe_up"},
            ]},
            {"parallel": [
                {"camera": {"to_pos": (550, 996), "speed": 3}},
                {"wait": 40},
                *clash,
                {"wait": 36},
            ]},
            {"camera": {"to_pos": (550, 850), "speed": 20}},
            {"wait": 125},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_GUARD: assets[FN_GUARD], FN_WHT: assets[FN_WHT]},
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
        if not pfn.startswith("c823p2_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates c823p2_ prefix/<=15 char rule: {pfn!r}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    if ebc.compile_event_bin(doc) != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_dims = {pfn: Image.open(io.BytesIO(files[pfn])).size for pfn in expected_pngs}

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
                pw, ph = png_dims[fn]
                ix, iy, w, h = pg["image_x"], pg["image_y"], ev["width"], ev["height"]
                if ix < 0 or iy < 0 or ix + w > pw or iy + h > ph:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} rect ({ix},{iy},{w},{h}) exceeds {fn} ({pw},{ph})")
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
    sub_298231 = [(i, w, event_height(i, h)) for i, w, h in ebc.load_submaps_from_map_cpk(MAP_298231_CPK)]

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398230501", build_398230501(scenes_by_id["398230501"], assets), TEMPLATE_4FILE, [FN_POSE], [7]),
        ("398230502", build_398230502(scenes_by_id["398230502"], assets), TEMPLATE_4FILE, [FN_DUEL], [8]),
        ("398230601", build_398230601(scenes_by_id["398230601"], assets), TEMPLATE_5FILE, [FN_GUARD, FN_STND], [9]),
        ("398230602", build_398230602(scenes_by_id["398230602"], assets), TEMPLATE_4FILE, [FN_GUARD], [9]),
        ("398230701", build_398230701(scenes_by_id["398230701"], assets), TEMPLATE_4FILE, [FN_POSE], [9]),
        ("398230702", build_398230702(scenes_by_id["398230702"], assets), TEMPLATE_4FILE, [FN_PUSH], [9]),
        ("398230703", build_398230703(scenes_by_id["398230703"], assets), TEMPLATE_5FILE, [FN_GUARD, FN_CRK], [9, 11]),
        ("398230801", build_398230801(scenes_by_id["398230801"], assets), TEMPLATE_4FILE, [FN_POSE], [10]),
        ("398230802", build_398230802(scenes_by_id["398230802"], assets), TEMPLATE_5FILE, [FN_GUARD, FN_WHT], [10]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_298231, active_mids, scenes_by_id[stem]["dialogue"])
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != 157 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 157)")
    print(
        f"\nALL 9 AREA-823 PART 2 CPKs VERIFIED "
        f"({total_rows}/157 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, 0 transition flags)."
    )


if __name__ == "__main__":
    main()
