#!/usr/bin/env python3
"""Compile Area 828 (천궁을 누비는 꿈 / 天穹翔ける夢 / Taking to the Skies · Cid) Part 2 scenes (Stages 5-8, 9 scenes).

All 9 scenes run on approved custom map CPK `build/out/story_reconstruct/828/29828100.cpk`
and output to `build/out/story_reconstruct/828/cpks/398280xxx.cpk`:
  1. 398280501.cpk (St5 별난 소녀:       sm11,                             22 dlgs, BGM 400203)
  2. 398280502.cpk (St5 일축:            sm02,                             22 dlgs, BGM 400309)
  3. 398280601.cpk (St6 잊을 수 없는 꿈: sm02,                             42 dlgs, BGM 400307->400308)
  4. 398280602.cpk (St6 뜨거운 심장:     sm02,                             30 dlgs, BGM 400309->400308->400302)
  5. 398280701.cpk (St7 습격:            sm04->sm03(p1/p2a/p2b)->sm02,     16 dlgs, BGM 400308->400107)
  6. 398280702.cpk (St7 설득:            sm03,                             17 dlgs, BGM 400309)
  7. 398280801.cpk (St8 꿈을 실은 비공정: sm12->sm13,                      26 dlgs, BGM 400204->400109->400107)
  8. 398280802.cpk (St8 우리의 꿈:       sm13->sm14->sm17->sm18,            7 dlgs, BGM 400107->400007)
  9. 398280803.cpk (St8 이어받는 꿈:     sm15->sm17->sm16->sm00->sm19,     31 dlgs, BGM 400105->400201->400105)

Total: 213/213 verbatim KO dialogue lines from 828_s5_s6_dialogues.json (116) + 828_s7_s8_dialogues.json (97).
Unique CCTextureCache-safe asset prefix: `c828p2_` (<= 15 chars, zero collisions).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_828_part2_cpks.py
"""
from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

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
from story_backgrounds.fields.field_828 import work_props  # noqa: E402
import export_missing_unit_motions as emu  # noqa: E402
import qa_story_episode as qse  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_828_DIR = ROOT / "build" / "out" / "story_reconstruct" / "828"
OUT_CPKS_DIR = OUT_828_DIR / "cpks"
MAP_298281_CPK = OUT_828_DIR / "29828100.cpk"
EN_VIDEO = OUT_828_DIR / "videos" / "en_desktop_QBGUaK-Odrc.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 PNG slots
TEMPLATE_7FILE = JP_PACK / "132010902.cpk"  # 4 PNG slots

# Unique CCTextureCache-safe PNG filenames (prefix c828p2_, <= 15 chars!)
FN_POSE = "c828p2_pose.png"  # 15 chars: 464x232 (4x2 of 116x116) genuine JP CPK poses & props
FN_LID = "c828p2_lid.png"    # 14 chars: 348x232 6x4 walk sheet for Season 1 Lid (map_character5.png)
FN_PNT = "c828p2_pnt.png"    # Framed painting and full viewport matte (398280602 ending)
FN_WORK = "c828p2_work.png"  # Original workroom plan, 398280602 only
FN_ARMS = "c828p2_arms.png"
FN_WAVE = "c828p2_wave.png"
FN_RAYS = "c828p2_rays.png"
FN_FLY = "c828p2_fly.png"
FN_TTL = "c828p2_ttl.png"    # 14 chars: 320x64  gold Korean title card '천궁을 누비는 꿈' (398280803)
FN_FIN = "c828p2_fin.png"    # 14 chars: 160x120 cursive ivory 'fin' painted by Melete (398280803)

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_MIDBOSS = "la007_battle_midboss.acb"          # 400007
BGM_INITIATE = "la101_event_initiate.acb"         # 400101
BGM_GRANDNAV = "la105_event_grandnavigation.acb"  # 400105
BGM_EMERGENCY = "la107_event_emergency.acb"       # 400107
BGM_AIRSHIP = "la109_event_airship_appear.acb"    # 400109
BGM_VILLAGE = "la201_town_village.acb"            # 400201
BGM_PORTTOWN = "la203_town_porttown.acb"          # 400203
BGM_METRO = "la204_town_metropolis.acb"           # 400204
BGM_FOREST1 = "la302_dungeon_forest1.acb"         # 400302
BGM_CASTLE1 = "la307_dungeon_castle1.acb"         # 400307
BGM_WAY1 = "la308_dungeon_way1.acb"               # 400308
BGM_VOLCANO1 = "la309_dungeon_volcano1.acb"       # 400309
BGM_MOUNTAINS = "la315_dungeon_mountains1.acb"    # 400315

# Verified native NPC IDs (100% visually matched against npc1.cpk & EN 720p crops)
NPC_CID = 100009800          # 58x58 (232x232) Cid
NPC_HEAVENS = 100001600      # 58x116 (464x1044) Veritas of the Heavens (used via pose cells!)
NPC_MELETE = 100017600       # 58x58 (232x232) Melete
NPC_NAGFLAR = 100017700      # 58x58 (232x232) Nagflar
NPC_FALMA = 100017800        # 58x58 (232x232) Falma
NPC_EVAN = 100002500         # 58x58 (232x232) Evan
NPC_DWARF = 200103400        # 58x58 (232x232) Blue-helmet bearded Dwarf

# Verified villager NPC IDs (npc1.cpk)
NPC_VILL_REDVEST = 200101200  # Dark hair, red vest, blue pants (701/702 human leader)
NPC_VILL_WHITE = 200101000    # Dark hair, white shirt, brown pants (701/702 accusatory man)
NPC_VILL_BLOND = 200101010    # Blonde hair, olive shirt/pants (501 neighbor man, 701/702 shocked man)
NPC_VILL_BLUE_M = 200101030   # Dark blue hair, blue overalls (701/702 fascinated man)
NPC_VILL_BLUE_W = 200101110   # Brown hair, blue dress (501 neighbor woman)
NPC_VILL_ORNG_W = 200101120   # Brown hair, green top, orange skirt (701/702 distrustful woman)
NPC_VILL_PINK_W = 200101300   # Grey hair, purple-pink dress (701/702 rear woman)

# Pose atlas cell coordinates in FN_POSE (464x232: 4x2 grid of 116x116 cells, ZERO empty cells)
POSE_EASEL = (0, 0)          # Melete's wooden canvas easel (701 p1)
POSE_DWARF_FALL = (116, 0)   # Fallen Dwarf on cabin floor during turbulence (801, 802)
POSE_CID_DIVE = (232, 0)     # Cid diving/falling in sky & green vortex (802)
POSE_WIND_ORB = (348, 0)     # Green wind transformation energy burst (802)
POSE_VER_FRONT = (0, 116)    # Veritas of the Heavens front hover (802 sm18)
POSE_VER_BACK = (116, 116)   # Veritas of the Heavens back arms-spread sky pose (803 sm17)
POSE_MEL_PAINT = (232, 116)  # Melete back-facing painting pose with brush (803 sm19)
POSE_SHOUT_RING = (348, 116) # Translucent radial shout ring (alpha <= 38, 702 d7)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)

FONT_KO_SERIF = (
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
    Path(r"C:\Windows\Fonts\malgun.ttf"),
)
FONT_KO_BOLD = (
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
    Path(r"C:\Windows\Fonts\malgun.ttf"),
)
FONT_CURSIVE = (
    Path(r"C:\Windows\Fonts\timesi.ttf"),
    Path(r"C:\Windows\Fonts\georgiai.ttf"),
    Path(r"C:\Windows\Fonts\ariali.ttf"),
)


# ---------------------------------------------------------------------------
# Coordinate & actor helpers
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
    for fn in ("828_s5_s6_dialogues.json", "828_s7_s8_dialogues.json"):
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
            try:
                raw = pack.file_bytes(e.toc_index)
                return Image.open(io.BytesIO(raw)).convert("RGBA")
            except Exception:
                got = qse.extract_cpk_files(cpk_path, {e.filename})
                return Image.open(io.BytesIO(got[e.filename])).convert("RGBA")
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _place_in_116(crop: Image.Image, foot_y: int = 92) -> np.ndarray:
    """Center a genuine sprite crop inside a 116x116 RGBA cell with bottom aligned near foot_y."""
    arr = np.array(crop.convert("RGBA"))
    ys, xs = np.where(arr[:, :, 3] > 16)
    if len(ys) == 0:
        raise RuntimeError("Empty 0-alpha sprite crop encountered in pose atlas builder")
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    tight = crop.crop((x0, y0, x1, y1))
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


def _render_unit8_frame(uid: str, motion: str, frame_idx: int, foot_y: int = 92) -> np.ndarray:
    want = {f"unit_anime_{uid}.png", f"unit_cgg_{uid}.csv", f"unit_{motion}_cgs_{uid}.csv"}
    got = qse.extract_cpk_files(JP_PACK / "unit8.cpk", want)
    sheet = Image.open(io.BytesIO(got[f"unit_anime_{uid}.png"])).convert("RGBA")
    groups = emu.parse_cgg(got[f"unit_cgg_{uid}.csv"])
    frames = emu.parse_cgs(got[f"unit_{motion}_cgs_{uid}.csv"])
    cgg_i, ox, oy, _ = frames[min(frame_idx, len(frames) - 1)]
    parts = [p for p in groups[cgg_i] if p["blend"] != 1]
    canvas = np.zeros((160, 160, 4), dtype=np.float32)
    emu._composite_group_into_canvas(canvas, -80, -120, sheet, parts, ox, oy, {})
    rgba = np.clip(canvas * 255.0, 0, 255).astype(np.uint8)
    return _place_in_116(Image.fromarray(rgba, mode="RGBA"), foot_y=foot_y)


def _build_easel_cell() -> np.ndarray:
    """Clean 116x116 wooden A-frame easel with white canvas matching sm16 cliff easel."""
    img = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    wood = (104, 72, 42, 255)
    wood_dk = (64, 42, 22, 255)
    # Shadow
    dr.ellipse((34, 82, 82, 96), fill=(10, 10, 14, 110))
    # Rear leg + front legs
    dr.line([(58, 34), (44, 88)], fill=wood_dk, width=4)
    dr.line([(58, 34), (72, 88)], fill=wood_dk, width=4)
    dr.line([(48, 66), (40, 90)], fill=wood, width=3)
    dr.line([(68, 66), (76, 90)], fill=wood, width=3)
    # White canvas board slightly angled
    poly = [(38, 38), (78, 40), (75, 72), (35, 70)]
    dr.polygon(poly, fill=(228, 228, 224, 255), outline=(140, 136, 128, 255))
    # Horizontal shelf bar
    dr.line([(33, 71), (77, 73)], fill=wood, width=4)
    return np.array(img, dtype=np.uint8)


def _build_wind_orb_cell() -> np.ndarray:
    """116x116 luminous emerald-white transformation burst matching 398280802 sm18."""
    yy, xx = np.mgrid[0:116, 0:116].astype(np.float32)
    dx = xx - 58.0
    dy = yy - 58.0
    dist = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    core = np.exp(-(dist * dist) / (2.0 * 11.0 * 11.0))
    halo = np.exp(-(dist * dist) / (2.0 * 28.0 * 28.0))
    rays = np.power(np.maximum(0.0, np.cos(ang * 4.0 + 0.45)), 8.0) * np.exp(-dist / 42.0)
    intensity = np.clip(core * 1.4 + halo * 0.65 + rays * 0.85, 0.0, 1.0)
    rgba = np.zeros((116, 116, 4), dtype=np.uint8)
    rgba[:, :, 0] = np.clip((core * 255.0 + halo * 160.0 + rays * 190.0), 0, 255).astype(np.uint8)
    rgba[:, :, 1] = np.clip((core * 255.0 + halo * 245.0 + rays * 255.0), 0, 255).astype(np.uint8)
    rgba[:, :, 2] = np.clip((core * 245.0 + halo * 175.0 + rays * 195.0), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(intensity * 255.0, 0, 255).astype(np.uint8)
    return rgba


def _build_shout_ring_cell() -> np.ndarray:
    """116x116 translucent white radial shockwave ring (strictly alpha <= 38 so never opaque over actors)."""
    yy, xx = np.mgrid[0:116, 0:116].astype(np.float32)
    dist = np.sqrt((xx - 58.0) ** 2 + (yy - 58.0) ** 2)
    ring1 = np.exp(-((dist - 44.0) ** 2) / (2.0 * 4.5 * 4.5))
    ring2 = np.exp(-((dist - 32.0) ** 2) / (2.0 * 3.0 * 3.0)) * 0.65
    alpha = np.clip((ring1 + ring2) * 36.0, 0, 38).astype(np.uint8)
    rgba = np.zeros((116, 116, 4), dtype=np.uint8)
    rgba[:, :, 0:3] = 250
    rgba[:, :, 3] = alpha
    return rgba


def build_pose_atlas_bytes() -> bytes:
    """Build 464x232 (4x2 of 116x116) genuine JP CPK pose & prop atlas c828p2_pose.png."""
    atlas = np.zeros((232, 464, 4), dtype=np.uint8)

    dwarf = _extract_plain_png(JP_PACK / "npc1.cpk", "npc200103400.png")
    veritas = _extract_plain_png(JP_PACK / "npc1.cpk", "npc100001600.png")
    melete = _extract_plain_png(JP_PACK / "npc1.cpk", "npc100017600.png")

    # Row 0: Easel, Fallen Dwarf, Cid Diving, Wind Transformation Orb
    atlas[0:116, 0:116] = _build_easel_cell()
    dwarf_idle = dwarf.crop((0, 0, 58, 58))
    atlas[0:116, 116:232] = _place_in_116(dwarf_idle.rotate(90, expand=True), foot_y=84)
    # Cid diving in sky (genuine unit8 100019505 jump/move pose)
    try:
        atlas[0:116, 232:348] = _render_unit8_frame("100019505", "jump", 0, foot_y=88)
    except Exception:
        cid_img = _extract_plain_png(JP_PACK / "npc1.cpk", "npc100009800.png")
        atlas[0:116, 232:348] = _place_in_116(cid_img.crop((0, 0, 58, 58)), foot_y=88)
    atlas[0:116, 348:464] = _build_wind_orb_cell()

    # Row 1: Veritas Front Hover, Veritas Back Arms-Spread, Melete Back Painting, Shout Ring
    atlas[116:232, 0:116] = _place_in_116(veritas.crop((0, 0, 58, 116)), foot_y=104)
    atlas[116:232, 116:232] = _place_in_116(veritas.crop((116, 464, 174, 580)), foot_y=104)
    mel_up = melete.crop((0, 58, 58, 116)).copy()
    # Add tiny wooden brush tip held at left shoulder matching Melete painting 'fin'
    mdr = ImageDraw.Draw(mel_up)
    mdr.line([(16, 22), (10, 14)], fill=(120, 82, 44, 255), width=2)
    mdr.ellipse((7, 11, 13, 17), fill=(238, 234, 210, 255))
    atlas[116:232, 232:348] = _place_in_116(mel_up, foot_y=88)
    atlas[116:232, 348:464] = _build_shout_ring_cell()

    return _png_bytes(atlas)


def build_lid_s1_bytes() -> bytes:
    """Build 348x232 6x4 walk sheet for Season 1 Lid from genuine map_common.cpk/map_character5.png (64x64 cells)."""
    src = np.array(_extract_plain_png(JP_PACK / "map_common.cpk", "map_character5.png"))
    out = np.zeros((232, 348, 4), dtype=np.uint8)
    # Rows 0..3 are static duplicates. Rows 16..19 have the same idle and both strides.
    for r in range(4):
        sy0 = (16 + r) * 64
        for ci in range(6):
            sx0 = ci * 64
            cell = src[sy0 : sy0 + 64, sx0 : sx0 + 64]
            ys, xs = np.where(cell[:, :, 3] > 20)
            if len(ys) == 0:
                continue
            x0, x1 = int(xs.min()), int(xs.max()) + 1
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            tight = cell[y0:y1, x0:x1]
            th, tw = tight.shape[:2]
            if tw > 58 or th > 58:
                sc = min(58.0 / tw, 58.0 / th)
                nw, nh = max(1, int(round(tw * sc))), max(1, int(round(th * sc)))
                tight = cv2.resize(tight, (nw, nh), interpolation=cv2.INTER_AREA)
                th, tw = nh, nw
            dx = (58 - tw) // 2
            dy = max(0, 57 - th)
            out[r * 58 + dy : r * 58 + dy + th, ci * 58 + dx : ci * 58 + dx + tw] = tight
    return _png_bytes(out)


def build_painting_card_bytes() -> bytes:
    """Frame the painting above Melete, masking the furnaces outside the canvas."""
    # Extract genuine ornate wooden picture frame & painted crew canvas from EN 720p @ 2365.0s
    cmd = [
        "ffmpeg", "-v", "error", "-ss", "2365.000", "-i", str(EN_VIDEO),
        "-frames:v", "1",
        "-vf", "crop=418:716:431:0,scale=640:1096:flags=area,format=bgr24",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    raw = subprocess.check_output(cmd)
    fr = np.frombuffer(raw[: 640 * 1096 * 3], dtype=np.uint8).reshape((1096, 640, 3))
    # Painting frame spans y=160..755, white plaque spans y=785..862 (Melete is below y=865 -> NOT included!)
    crop_bgr = fr[158:866, 0:640].copy()
    # Cleanly repaint the plaque band (y=624..704 in crop, x=208..432) with crisp Korean '비상 전야'
    crop_bgr[600:, :] = 0  # pure black below frame so plaque sits cleanly with no leftover EN text
    pil = Image.fromarray(cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)).convert("RGBA")
    dr = ImageDraw.Draw(pil)
    # White museum caption plaque matching JP '飛翔前夜'
    dr.rectangle((220, 628, 420, 686), fill=(242, 240, 236, 255), outline=(140, 136, 130, 255), width=2)
    fp = next((p for p in FONT_KO_SERIF if p.is_file()), None)
    font = ImageFont.truetype(str(fp), 34) if fp else ImageFont.load_default()
    text = "비상 전야"
    bb = dr.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = 320 - tw // 2 - bb[0]
    ty = 657 - th // 2 - bb[1]
    dr.text((tx, ty), text, font=font, fill=(28, 24, 22, 255))
    out = Image.new("RGBA", (320, 568), "black")
    out.paste(pil.resize((320, 310), Image.LANCZOS), (0, 80))
    return _png_bytes(np.array(out, dtype=np.uint8))


def build_title_card_bytes() -> bytes:
    """Build 320x64 (scale=200 -> 640x128) warm gold Korean title card '천궁을 누비는 꿈' for 398280803."""
    w, h, s = 320, 64, 2
    sw, sh = w * s, h * s
    fp = next((p for p in FONT_KO_SERIF if p.is_file()), None)
    font = ImageFont.truetype(str(fp), 34 * s) if fp else ImageFont.load_default()
    img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    text = "천궁을 누비는 꿈"
    bb = dr.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    ox = (sw - tw) // 2 - bb[0]
    oy = (sh - th) // 2 - bb[1] - 6
    # Subtle golden aura behind text
    glow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    gdr = ImageDraw.Draw(glow)
    gdr.text((ox, oy), text, font=font, fill=(195, 148, 56, 175))
    glow = glow.filter(ImageFilter.GaussianBlur(4))
    img.alpha_composite(glow)
    dr.text((ox, oy), text, font=font, fill=(240, 212, 132, 255))
    # Thin horizontal golden underline fading at edges
    line_y = sh - 22
    for x in range(80, sw - 80):
        t = 1.0 - abs(x - sw / 2.0) / (sw / 2.0 - 80.0)
        a = int(max(0.0, min(255.0, t * 230.0)))
        dr.point((x, line_y), fill=(215, 172, 82, a))
        dr.point((x, line_y + 1), fill=(215, 172, 82, a))
    out = img.resize((w, h), Image.LANCZOS)
    return _png_bytes(np.array(out, dtype=np.uint8))


def build_fin_bytes() -> bytes:
    """Build 160x120 cursive ivory-gold 'fin' painted by Melete in 398280803 ending."""
    w, h, s = 160, 120, 2
    sw, sh = w * s, h * s
    fp = next((p for p in FONT_CURSIVE if p.is_file()), None)
    font = ImageFont.truetype(str(fp), 64 * s) if fp else ImageFont.load_default()
    img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    text = "fin"
    bb = dr.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    ox = (sw - tw) // 2 - bb[0]
    oy = (sh - th) // 2 - bb[1]
    sh_img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(sh_img).text((ox + 2, oy + 3), text, font=font, fill=(40, 36, 20, 180))
    sh_img = sh_img.filter(ImageFilter.GaussianBlur(3))
    img.alpha_composite(sh_img)
    dr.text((ox, oy), text, font=font, fill=(224, 218, 184, 255))
    out = img.resize((w, h), Image.LANCZOS)
    return _png_bytes(np.array(out, dtype=np.uint8))


def _film(path: Path, digest: str, first: int, indices: tuple[int, ...]):
    """Read only the short, reviewed 30 fps cuts from the local 828 recordings."""
    import hashlib
    with path.open("rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() != digest:
            raise ValueError(f"Unexpected 828 source: {path.name}")
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        if abs(cap.get(cv2.CAP_PROP_FPS) - 30) > .01 or not cap.set(cv2.CAP_PROP_POS_FRAMES, first):
            raise ValueError(f"Cannot seek {path.name}")
        result = []
        for i in range(max(indices) + 1):
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"Short 828 recording: {path.name}")
            if i in indices:
                result.append(frame)
        return result
    finally:
        cap.release()


def _falma_arms():
    # EN 1962 s, outline in the 56x67 crop. No floor or neighbouring actors.
    frame, = _film(EN_VIDEO, "c7bd19c95ab15882b5e48adafc17ab82042b34ae0f1fd51562e0a516a719af37",
                   1962 * 30, (0,))
    art = cv2.cvtColor(frame[184:251, 612:668], cv2.COLOR_BGR2RGBA)
    outline = [(14,21),(18,13),(18,10),(25,6),(33,10),(31,20),(29,24),
               (40,26),(44,21),(46,25),(48,28),(31,32),(28,38),(34,49),
               (29,55),(30,65),(20,65),(20,55),(14,51),(16,42),(20,37),
               (17,32),(2,28),(5,21),(10,26),(20,25)]
    mask = np.zeros(art.shape[:2], np.uint8)
    cv2.fillPoly(mask, [np.array(outline)], 255, lineType=cv2.LINE_AA)
    art[:, :, 3] = mask
    cell = np.zeros((58, 58, 4), np.uint8)
    cell[:, 7:55] = cv2.resize(art, (48, 58), interpolation=cv2.INTER_AREA)
    return _png_bytes(cell)


def _shout_wave():
    # JP 759.1 s. Fixed camera. Subtract the unlit corridor and remove the
    # speaker's changing pose and all six balloons (played by the event).
    frames = _film(EN_VIDEO.with_name("jp_s7_FvVc2W8Be2w.mp4"),
                   "74a8a9bdcf91fbd411ad7f525ac47b89fb508c496bcef0ba76e03eb2dbda2bd4",
                   22773, (21, 28, 30, 33, 36, 39, 45, 51, 59, 68))
    base = frames[0][:308, 289:569]
    atlas = np.zeros((924, 840, 4), np.uint8)
    for i, frame in enumerate(frames[1:]):
        diff = cv2.subtract(frame[:308, 289:569], base)
        alpha = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
        alpha[alpha < 8] = 0
        alpha[112:157, 150:184] = 0
        if i:
            for x, y in [(140,142), (176,151), (106,175), (125,188), (163,201), (150,240)]:
                # At peak size the top of each balloon rises by four pixels.
                cv2.ellipse(alpha, (x, y-3), (13, 17 if i in (3, 4) else 12),
                            0, 0, 360, 0, -1)
        y, x = i // 3 * 308, i % 3 * 280
        tile = atlas[y:y+308, x:x+280]
        tile[alpha > 0, :3] = 255
        tile[:, :, 3] = alpha
    return _png_bytes(atlas)


def _wind_rays():
    # Unobstructed full-field transition between the flying actor and flash.
    frames = _film(EN_VIDEO.with_name("jp_s8_kgR5GQ-e0h4.mp4"),
                   "19b8064b22274bd46e1be7fff19f8057d0e1a55cacb1eddd75798c8b1afcdd5e",
                   16200, (0, 6, 12, 18, 24, 33, 45, 63))
    cells = [cv2.resize(f[:480, 289:569], (320, 568)) for f in frames]
    return _png_bytes(cv2.cvtColor(np.vstack((np.hstack(cells[:4]), np.hstack(cells[4:]))),
                                   cv2.COLOR_BGR2RGBA))


def build_custom_assets() -> dict[str, bytes]:
    hover = np.array(_extract_plain_png(JP_PACK / "npc1.cpk", "npc100001600.png").crop((0, 0, 232, 116)))
    # The ground shadow in this NPC sheet is absent in the airborne cut.
    shadow = (hover[92:, :, :3].max(axis=2) < 12) & (hover[92:, :, 3] < 200)
    hover[92:][shadow] = 0
    return {
        FN_ARMS: _falma_arms(),
        FN_WAVE: _shout_wave(),
        FN_RAYS: _wind_rays(),
        FN_FLY: _png_bytes(hover),
        FN_POSE: build_pose_atlas_bytes(),
        FN_LID: build_lid_s1_bytes(),
        FN_PNT: build_painting_card_bytes(),
        FN_WORK: _png_bytes(work_props()[:116, :116]),
        FN_TTL: build_title_card_bytes(),
        FN_FIN: build_fin_bytes(),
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
            "height": m["height"],
            "events": dirs + acts,
        })

    all_lines: list[str] = []
    for _, txt_b, _, _ in compiled:
        all_lines.extend(ln for ln in txt_b.decode("utf-8").split("\r\n") if ln)

    enable_walk_cycles(merged_maps, extra_resources, {FN_LID})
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
# Scene 1: 398280501 — 별난 소녀 (sm11 village_well_clearing, 22 dlgs)
# ---------------------------------------------------------------------------

def build_398280501(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 780)},
        "bgm": BGM_PORTTOWN,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            # Falma starts upper-center road (550, 505) facing down, walks south around well -> bonks tree
            _npc("falma", 200001, NPC_FALMA, _p58(550, 505), "down"),
            # Background villager near well (left-bottom of opening view)
            _npc("well_w", 200002, NPC_VILL_BLUE_W, _p58(365, 845), "right"),
            # Neighbor Woman & Neighbor Man at lower clearing (1815, 1875)
            _npc("nbr_w", 200003, NPC_VILL_BLUE_W, _p58(380, 1815), "right"),
            _npc("nbr_m", 200004, NPC_VILL_BLOND, _p58(320, 1875), "right"),
        ],
        "steps": [
            # Pre-d1: Falma steps down slightly daydreaming
            {"move": "falma", "to_pos": _p58(550, 545), "speed": 10},
            {"letterbox": True},
            {"wait": 10},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            # Gap d2->d3: Falma walks down past well; camera follows down to y=1244
            {"parallel": [
                {"camera": {"to_pos": (550, 1302), "speed": 18}},
                {"move": "falma", "to_pos": _p58(619, 1143), "speed": 16},
            ]},
            {"dir": "falma", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210003"),
            # d4: Camera nudges south (1298) as Falma continues walking down
            {"parallel": [
                {"camera": {"to_pos": (550, 1302), "speed": 12}},
                {"move": "falma", "to_pos": _p58(605, 1143), "speed": 14},
            ]},
            {"wait": 8},
            _say(dm, "210004"),
            # d5: Pan south (1498)
            {"parallel": [
                {"camera": {"to_pos": (550, 1498), "speed": 16}},
                {"move": "falma", "to_pos": _p58(605, 1330), "speed": 16},
            ]},
            {"wait": 8},
            _say(dm, "210005"),
            # d6: Pan south (1648)
            {"parallel": [
                {"camera": {"to_pos": (550, 1648), "speed": 16}},
                {"move": "falma", "to_pos": _p58(640, 1470), "speed": 16},
            ]},
            {"wait": 8},
            _say(dm, "210006"),
            # Gap d6->d7: Falma walks down to lower clearing (cam=1940) and BONKS into big tree at (545, 1735)!
            {"parallel": [
                {"camera": {"to_pos": (550, 1940), "speed": 18}},
                {"move": "falma", "to_pos": _p58(545, 1735), "speed": 20},
            ]},
            {"shake": {"power": 3, "speed": 4, "duration": 1}},
            {"wait": 12},
            {"shake": "stop"},
            {"move": "falma", "to_pos": _p58(545, 1760), "speed": 12, "face_dir": False},
            {"dir": "falma", "facing": "left", "sync": True},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            {"dir": "nbr_w", "facing": "down", "sync": True},
            _say(dm, "210011"),
            # Gap d11->d12 (JP 128.6..129.7s): panic_sweat emote over Falma! Neighbor Woman turns back right!
            {"dir": "nbr_w", "facing": "right", "sync": True},
            {"emote": "falma", "kind": "panic_sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            {"wait": 10},
            _say(dm, "210017"),
            {"wait": 10},
            _say(dm, "210018"),
            # d19: Falma steps forward angrily toward neighbors
            {"move": "falma", "to_pos": _p58(515, 1775), "speed": 14},
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            # d21: Falma steps out ready to sprint off; Neighbor Woman calls out facing right!
            {"move": "falma", "to_pos": _p58(543, 1832), "speed": 20},
            _say(dm, "210021"),
            {"move": "falma", "to_pos": _p58(543, 2250), "speed": 30},
            {"parallel": [
                _say(dm, "210022"),
                {"hide": "falma"},
            ]},
            {"wait": 16},
            {"letterbox": False},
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
# Scene 2: 398280502 — 일축 (sm02 dwarf_three_furnace_forge, 22 dlgs)
# ---------------------------------------------------------------------------

def build_398280502(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 28),
        "start_dir": "down",
        "camera": {"pos": (550, 1686)},
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("cid", 200001, NPC_CID, _p58(400, 1150), "down"),
            _npc("nagflar", 200002, NPC_NAGFLAR, _p58(550, 1405), "down"),
            _npc("dwarf1", 200003, NPC_DWARF, _p58(460, 1475), "right"),
            _npc("falma", 200004, NPC_FALMA, _p58(550, 1590), "up"),
        ],
        "steps": [
            {"wait": 20},
            {"letterbox": True},
            {"wait": 10},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            # d3: Falma flinches back slightly
            {"move": "falma", "to_pos": _p58(550, 1610), "speed": 14, "face_dir": False},
            {"wait": 6},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # d5: Falma turns left nervously stammering; d6: Nagflar steps closer (1405 -> 1495)!
            {"dir": "falma", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210005"),
            {"move": "nagflar", "to_pos": _p58(550, 1495), "speed": 16},
            {"wait": 8},
            _say(dm, "210006"),
            # d7: Falma turns back up determinedly!
            {"dir": "falma", "facing": "up", "sync": True},
            {"move": "falma", "to_pos": _p58(550, 1585), "speed": 14},
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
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
            # d14 (JP 731.3s): Nagflar roars '안 된다 라리!!!' with screen SHAKE!
            {"shake": {"power": 5, "speed": 5, "duration": 1}},
            {"wait": 16},
            {"shake": "stop"},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            {"wait": 10},
            _say(dm, "210017"),
            # d18: Left dwarf chimes in turning right toward Nagflar
            {"dir": "dwarf1", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210018"),
            # d19: Nagflar whips left yelling at dwarf!
            {"dir": "nagflar", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210019"),
            # d20: Dwarf panics & runs north up the corridor
            {"wait": 6},
            _say(dm, "210020"),
            {"parallel": [
                {"move": "dwarf1", "to_pos": _p58(460, 1080), "speed": 24},
                {"move": "nagflar", "to_pos": _p58(550, 1080), "speed": 18},
            ]},
            {"parallel": [
                {"hide": "dwarf1"},
                {"hide": "nagflar"},
            ]},
            {"wait": 16},
            _say(dm, "210021"),
            # Gap d21->d22 (JP 772.2..774.0s): Camera pans UP (1686 -> 1451) revealing Cid watching silently!
            {"camera": {"to_pos": (550, 1451), "speed": 18}},
            {"wait": 14},
            _say(dm, "210022"),
            {"wait": 30},
            {"letterbox": False},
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
# Scene 3: 398280601 — 잊을 수 없는 꿈 (sm02 dwarf_three_furnace_forge, 42 dlgs)
# ---------------------------------------------------------------------------

def build_398280601(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 28),
        "start_dir": "down",
        "camera": {"pos": (550, 1686)},
        "bgm": BGM_CASTLE1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            # Falma still pleading in front of twin furnaces
            _npc("falma", 200001, NPC_FALMA, _p58(545, 1550), "up"),
            _obj("arms", 200007, 1, (492, 1438), (58, 58), visible=False),
            # Dwarves A, B, C talking in upper hall (cam=1104)
            _npc("dwarf_a", 200002, NPC_DWARF, _p58(295, 815), "down"),
            _npc("dwarf_b", 200003, NPC_DWARF, _p58(420, 775), "down"),
            _npc("dwarf_c", 200004, NPC_DWARF, _p58(395, 845), "down"),
            # Cid spawns offscreen north of twin furnaces, walks down after d5
            _npc("cid", 200005, NPC_CID, _p58(545, 1060), "down", visible=True),
            # Melete spawns offscreen south, walks up at d27
            _npc("melete", 200006, NPC_MELETE, _p58(580, 2260), "up", visible=True),
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            {"wait": 10},
            _say(dm, "210001"),
            # Gap d1->d2 (JP 86.2..87.9s): Camera pans UP (1686 -> 1104) to Dwarves A, B, C!
            {"camera": {"to_pos": (550, 1104), "speed": 28}},
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            # Brief glance pause; Dwarves B & C glance right toward Nagflar's forge, then C turns up at d4
            {"parallel": [
                {"dir": "dwarf_b", "facing": "right"},
                {"dir": "dwarf_c", "facing": "right"},
            ]},
            {"wait": 30},
            {"dir": "dwarf_c", "facing": "up", "sync": True},
            _say(dm, "210004"),
            # Gap d4->d5 (JP 116.7..118.2s): Camera pans back DOWN (1104 -> 1686) to Falma!
            {"camera": {"to_pos": (550, 1686), "speed": 28}},
            {"wait": 10},
            _say(dm, "210005"),
            # Gap d5->d6 (JP 124.5..128.5s): Cid walks down from north corridor to (545, 1345) behind Falma!
            {"move": "cid", "to_pos": _p58(545, 1345), "speed": 14},
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # d10..d12: Falma turns right shyly, then back up at d13
            {"dir": "falma", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            {"dir": "falma", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210013"),
            {"swap_pose": ("falma", "arms")},
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            {"swap_pose": ("arms", "falma")},
            {"wait": 14},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 10},
            _say(dm, "210019"),
            {"wait": 12},
            _say(dm, "210020"),
            # d21..d23: Falma turns right embarrassed; Cid turns right awkwardly at d22..d23
            {"dir": "falma", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210021"),
            {"dir": "cid", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210022"),
            {"wait": 10},
            _say(dm, "210023"),
            {"parallel": [
                {"dir": "falma", "facing": "up"},
                {"dir": "cid", "facing": "down"},
            ]},
            {"wait": 8},
            _say(dm, "210024"),
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            # d27: Melete walks up from south to (580, 1595) behind-right of Falma!
            {"move": "melete", "to_pos": _p58(580, 1840), "speed": 150},
            {"move": "melete", "to_pos": _p58(580, 1595), "speed": 18},
            {"wait": 8},
            _say(dm, "210027"),
            # d28: Falma turns down startled!
            {"dir": "falma", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210028"),
            {"wait": 10},
            _say(dm, "210029"),
            {"wait": 10},
            _say(dm, "210030"),
            {"dir": "falma", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dm, "210031"),
            {"wait": 10},
            _say(dm, "210032"),
            {"wait": 10},
            _say(dm, "210033"),
            # Gap d33->d34 (JP 309.0..309.9s): Camera pans slightly UP (1686 -> 1568); Cid remains facing down reflecting!
            {"bgm_fadeout": 60},
            {"camera": {"to_pos": (550, 1568), "speed": 14}},
            {"wait": 12},
            _say(dm, "210034"),
            {"wait": 10},
            _say(dm, "210035"),
            # Gap d35->d36 (JP 326.5s): Camera returns (1686), Falma turns UP, BGM -> WAY1!
            {"bgm": BGM_WAY1, "fade": 20},
            {"parallel": [
                {"camera": {"to_pos": (550, 1686), "speed": 14}},
                {"dir": "falma", "facing": "up"},
            ]},
            {"wait": 10},
            _say(dm, "210036"),
            {"wait": 10},
            _say(dm, "210037"),
            {"wait": 10},
            _say(dm, "210038"),
            {"wait": 10},
            _say(dm, "210039"),
            {"wait": 10},
            _say(dm, "210040"),
            {"wait": 10},
            _say(dm, "210041"),
            {"wait": 10},
            _say(dm, "210042"),
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [{"id": 1, "name": FN_ARMS}],
        {FN_ARMS: assets[FN_ARMS]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 4: 398280602 — 뜨거운 심장 (sm02 dwarf_three_furnace_forge, 30 dlgs + painting)
# ---------------------------------------------------------------------------

def build_398280602(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_PNT}, {"id": 2, "name": FN_WORK}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 770)},  # Part 0 upper workroom (232..950)
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            # Part 0 actors (upper stone workroom, cam=550,770)
            _obj("plan", 200023, 2, (262, 481), (116, 116), (0, 0), layer=1, scale=100),
            _npc("nag_p0", 200001, NPC_NAGFLAR, _p58(365, 515), "left"),
            _npc("cid_p0", 200002, NPC_CID, _p58(520, 920), "up"),
            _npc("fal_p0", 200003, NPC_FALMA, _p58(580, 960), "up"),
            _npc("dw_a0", 200004, NPC_DWARF, _p58(765, 760), "left"),
            _npc("dw_b0", 200005, NPC_DWARF, _p58(835, 710), "left"),
            _npc("dw_c0", 200006, NPC_DWARF, _p58(835, 815), "left"),
            # Part 1 actors (three-furnace roll call, cam=550,1222 -> 1331; hidden until internal black fade)
            _npc("nag_p1", 200011, NPC_NAGFLAR, _p58(550, 1020), "down", visible=False),
            _npc("cid_p1", 200012, NPC_CID, _p58(345, 1145), "right", visible=False),
            _npc("fal_p1", 200013, NPC_FALMA, _p58(550, 1185), "up", visible=False),
            _npc("mel_p1", 200014, NPC_MELETE, _p58(755, 1135), "left", visible=False),
            _npc("dw1", 200015, NPC_DWARF, _p58(455, 1345), "up", visible=False),
            _npc("dw2", 200016, NPC_DWARF, _p58(545, 1320), "up", visible=False),
            _npc("dw3", 200017, NPC_DWARF, _p58(615, 1345), "up", visible=False),
            _npc("dw4", 200018, NPC_DWARF, _p58(455, 1410), "up", visible=False),
            _npc("dw5", 200019, NPC_DWARF, _p58(525, 1405), "up", visible=False),
            _npc("dw6", 200020, NPC_DWARF, _p58(595, 1410), "up", visible=False),
            _npc("dw7", 200021, NPC_DWARF, _p58(645, 1400), "up", visible=False),
            # The full-screen matte sits behind the painter at the final camera.
            _obj("painting", 200022, 1, (230, 763), (320, 568), (0, 0), visible=False, layer=1, scale=200),
        ],
        "steps": [
            # Pre-d1: Cid & Falma walk into workroom up to (520,730) / (580,765)
            {"parallel": [
                {"move": "cid_p0", "to_pos": _p58(520, 730), "speed": 14},
                {"move": "fal_p0", "to_pos": _p58(580, 765), "speed": 14},
            ]},
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210001"),
            # Gap d1->d2 (JP 864.5..866.4s): silence (...) emote over Nagflar, then Nagflar walks center (550,605)!
            {"emote": "nag_p0", "kind": "silence", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            {"move": "nag_p0", "to_pos": _p58(550, 515), "speed": 14},
            {"move": "nag_p0", "to_pos": _p58(550, 605), "speed": 14},
            {"dir": "nag_p0", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 10},
            # JP s6 879.9..881.6s. The three dwarves enter from the east
            # in two ranks. Their initial offscreen positions are in stage_828.
            {"parallel": [
                {"move": "dw_a0", "to_pos": (716, 655), "speed": 16},
                {"move": "dw_b0", "to_pos": (794, 597), "speed": 16},
                {"move": "dw_c0", "to_pos": (785, 714), "speed": 16},
            ]},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            # d7..d15: Nagflar stubbornly turns his back (up) until Falma cries out at d15!
            {"dir": "nag_p0", "facing": "up", "sync": True},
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
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            # Gap d15->d16 (JP 947.7..949.0s): (!) emote over Nagflar, turns back down moved!
            {"dir": "nag_p0", "facing": "down", "sync": True},
            {"emote": "nag_p0", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210016"),
            {"wait": 10},
            _say(dm, "210017"),
            # d18: BGM switches to WAY1 (400308)
            {"bgm_fadeout": 60},
            {"bgm": BGM_WAY1, "fade": 20},
            _say(dm, "210018"),
            {"wait": 10},
            _say(dm, "210019"),
            # Internal cut (JP 969.7..970.5s): Black fade to Part 1 roll call (cam=550, 1222)!
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 18},
            {"parallel": [
                {"hide": "plan"},
                {"hide": "nag_p0"},
                {"hide": "cid_p0"},
                {"hide": "fal_p0"},
                {"hide": "dw_a0"},
                {"hide": "dw_b0"},
                {"hide": "dw_c0"},
                {"show": "nag_p1"},
                {"show": "cid_p1"},
                {"show": "fal_p1"},
                {"show": "mel_p1"},
                {"show": "dw1"},
                {"show": "dw2"},
                {"show": "dw3"},
                {"show": "dw4"},
                {"show": "dw5"},
                {"show": "dw6"},
                {"show": "dw7"},
                {"camera": {"to_pos": (550, 1222), "speed": 0}},
            ]},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 10},
            _say(dm, "210021"),
            # Gap d21->d22 (JP 980.6..981.8s): ALL 7 DWARVES simultaneously pop musical note (♪) emotes!
            {"parallel": [
                {"emote": "dw1", "kind": "note", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"emote": "dw2", "kind": "note", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"emote": "dw3", "kind": "note", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"emote": "dw4", "kind": "note", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"emote": "dw5", "kind": "note", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"emote": "dw6", "kind": "note", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"emote": "dw7", "kind": "note", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 45},
            _say(dm, "210022"),
            {"wait": 10},
            _say(dm, "210023"),
            # Gap d23->d24 (JP 989.1..990.3s): panic_sweat emote over Falma!
            {"emote": "fal_p1", "kind": "panic_sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210024"),
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            {"wait": 10},
            _say(dm, "210027"),
            # Gap d27->d28 (JP 1009.6..1010.7s): (!) emote over Cid!
            {"emote": "cid_p1", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210028"),
            {"wait": 10},
            _say(dm, "210029"),
            # JP 1022 s: exit to the right before the reply.
            {"move": "mel_p1", "to_pos": _p58(930, 1122), "speed": 20},
            {"hide": "mel_p1"},
            _say(dm, "210030"),
            {"letterbox": False},
            {"camera": {"to_pos": (550, 1331), "speed": 14}},
            # JP 1029-1036: three distinct appearances, separated by cuts.
            # Move while hidden so she never walks through the dwarf rows.
            {"move": "mel_p1", "to_pos": _p58(550, 1940), "speed": 0},
            {"show": "mel_p1", "sync": True},
            {"move": "mel_p1", "to_pos": _p58(550, 1640), "speed": 16},
            {"dir": "mel_p1", "facing": "left", "sync": True},
            {"wait": 72},
            {"hide": "mel_p1", "sync": True},
            {"wait": 42},
            {"move": "mel_p1", "to_pos": _p58(515, 1250), "speed": 0},
            {"dir": "mel_p1", "facing": "up", "sync": True},
            {"show": "mel_p1", "sync": True},
            {"wait": 80},
            {"hide": "mel_p1", "sync": True},
            {"wait": 98},
            {"move": "mel_p1", "to_pos": _p58(637, 1185), "speed": 0},
            {"dir": "mel_p1", "facing": "left", "sync": True},
            {"show": "mel_p1", "sync": True},
            {"wait": 66},
            {"hide": "mel_p1", "sync": True},
            {"move": "mel_p1", "to_pos": _p58(550, 1630), "speed": 0},
            {"dir": "mel_p1", "facing": "down", "sync": True},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 245, 225), "speed": 6, "layer": 3, "hold": 12},
            {"parallel": [
                {"hide": "nag_p1"},
                {"hide": "cid_p1"},
                {"hide": "fal_p1"},
                {"hide": "dw1"},
                {"hide": "dw2"},
                {"hide": "dw3"},
                {"hide": "dw4"},
                {"hide": "dw5"},
                {"hide": "dw6"},
                {"hide": "dw7"},
                {"show": "painting"},
                {"show": "mel_p1"},
            ]},
            {"bgm": BGM_FOREST1, "fade": 20},
            {"fade": "in", "rgb": (255, 245, 225), "speed": 6, "layer": 3, "hold": 150},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_PNT: assets[FN_PNT], FN_WORK: assets[FN_WORK]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 398280701 — 습격 (sm04 -> sm03(p1/p2a/p2b) -> sm02, 16 dlgs)
# ---------------------------------------------------------------------------

def build_398280701(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm04 airship_hangar_dock (JP 65.9..75.9s — skipped in EN compilation!)
    p0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 780)},
        "bgm": BGM_WAY1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("dk_dw1", 200001, NPC_DWARF, _p58(425, 650), "down"),
            _npc("dk_dw2", 200002, NPC_DWARF, _p58(510, 615), "down"),
            _npc("dk_dw3", 200003, NPC_DWARF, _p58(715, 580), "down"),
            _npc("dk_dw4", 200004, NPC_DWARF, _p58(680, 755), "right"),
            _npc("dk_dw5", 200005, NPC_DWARF, _p58(715, 845), "up"),
            _npc("dk_dw6", 200006, NPC_DWARF, _p58(300, 845), "right"),
        ],
        "steps": [
            {"wait": 30},
            {"parallel": [
                {"move": "dk_dw1", "to_pos": _p58(455, 650), "speed": 10},
                {"move": "dk_dw4", "to_pos": _p58(655, 755), "speed": 10},
                {"move": "dk_dw6", "to_pos": _p58(330, 845), "speed": 10},
            ]},
            {"wait": 45},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            _move_map_cmd(3, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm03 dwarf_underground_corridor (p1 pan + p2a upper corridor + p2b lower corridor)
    p1_p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (553, 780)},
        "bgm": None,  # continue BGM_WAY1 seamlessly
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            # Part 1 actors (vertical corridor top -> lower corridor)
            _npc("p1_cid", 200001, NPC_CID, _p58(550, 640), "down"),
            _npc("p1_dw1", 200002, NPC_DWARF, _p58(520, 495), "right"),
            _npc("p1_dw2", 200003, NPC_DWARF, _p58(610, 520), "left"),
            _npc("p1_dw3", 200004, NPC_DWARF, _p58(725, 600), "left"),
            _npc("p1_dw4", 200005, NPC_DWARF, _p58(755, 680), "left"),
            _npc("p1_dw5", 200006, NPC_DWARF, _p58(550, 775), "up"),
            # Lower end of p1 pan (cam=555, 1850 -> vis y ~ 1282..2380)
            _npc("p1_fal", 200007, NPC_FALMA, _p58(365, 2110), "right"),
            _npc("p1_mel", 200008, NPC_MELETE, _p58(515, 2110), "right"),
            _npc("p1_dwb1", 200009, NPC_DWARF, _p58(660, 2135), "left"),
            _npc("p1_dwb2", 200010, NPC_DWARF, _p58(805, 2135), "left"),
            _obj("p1_easel", 200011, 1, _p116(575, 2090), (116, 116), POSE_EASEL, visible=True),
            # Part 2a actors (upper horizontal corridor, cam=1041, 931; hidden during p1)
            _npc("p2a_nag", 200021, NPC_NAGFLAR, _p58(583, 1845), "up", visible=False),
            _npc("p2a_dw", 200022, NPC_DWARF, _p58(423, 1890), "right", visible=False),
            _npc("p2a_msg", 200023, NPC_DWARF, _p58(1023, 1870), "left", visible=False),
            # Part 2b actors (lower horizontal corridor, cam=552, 2244; hidden until p2b cut)
            _npc("p2b_nag", 200031, NPC_NAGFLAR, _p58(576, 1817), "down", visible=False),
            _npc("p2b_msg", 200032, NPC_DWARF, _p58(751, 1827), "left", visible=False),
            _npc("p2b_cid", 200033, NPC_CID, _p58(286, 1872), "right", visible=False),
            _npc("p2b_fal", 200034, NPC_FALMA, _p58(276, 1962), "right", visible=False),
            _npc("p2b_mel", 200035, NPC_MELETE, _p58(192, 1924), "right", visible=False),
            _npc("p2b_dw1", 200036, NPC_DWARF, _p58(1040, 1922), "left", visible=False),
            _npc("p2b_dw2", 200037, NPC_DWARF, _p58(1100, 1987), "left", visible=False),
        ],
        "steps": [
            # Part 1 (JP 76.2..96.0s): Cid inspects upper corridor -> long pan DOWN to lower corridor (1850) -> Melete sets up easel!
            {"move": "p1_cid", "to_pos": _p58(550, 680), "speed": 10},
            {"wait": 30},
            {"camera": {"to_pos": (555, 1850), "speed": 26}},
            {"wait": 24},
            {"move": "p1_mel", "to_pos": _p58(535, 2110), "speed": 10},
            {"wait": 45},
            # Fade out -> switch to Part 2a upper horizontal corridor (cam=1041, 931)
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            {"parallel": [
                {"hide": "p1_cid"},
                {"hide": "p1_dw1"},
                {"hide": "p1_dw2"},
                {"hide": "p1_dw3"},
                {"hide": "p1_dw4"},
                {"hide": "p1_dw5"},
                {"hide": "p1_fal"},
                {"hide": "p1_mel"},
                {"hide": "p1_dwb1"},
                {"hide": "p1_dwb2"},
                {"hide": "p1_easel"},
                {"show": "p2a_nag"},
                {"show": "p2a_dw"},
                {"camera": {"to_pos": (584, 1881), "speed": 0}},
            ]},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # d5: Nagflar turns left indignantly
            {"dir": "p2a_nag", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            # Dwarf leaves offscreen left
            {"move": "p2a_dw", "to_pos": _p58(213, 1890), "speed": 26},
            {"hide": "p2a_dw", "sync": True},
            # d8: Messenger Dwarf sprints in from right! Nagflar faces up overlooking until yelling at d9!
            {"show": "p2a_msg", "sync": True},
            {"move": "p2a_msg", "to_pos": _p58(743, 1870), "speed": 30},
            {"dir": "p2a_nag", "facing": "up", "sync": True},
            _say(dm, "210008"),
            # d9 (JP 139.8s): Nagflar turns right & bellows '시끄러워!!!' with screen SHAKE!
            {"dir": "p2a_nag", "facing": "right", "sync": True},
            {"shake": {"power": 5, "speed": 5, "duration": 1}},
            {"wait": 14},
            {"shake": "stop"},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            # Internal cut jump (p2a upper corridor -> p2b lower corridor).
            # The JP recording keeps this camera change clear after dialogue 10.
            {"parallel": [
                {"hide": "p2a_nag"},
                {"hide": "p2a_msg"},
                {"show": "p2b_nag"},
                {"show": "p2b_msg"},
                {"show": "p2b_cid"},
                {"show": "p2b_fal"},
                {"show": "p2b_mel"},
                {"show": "p2b_dw1"},
                {"show": "p2b_dw2"},
                {"camera": {"to_pos": (584, 1997), "speed": 0}},
            ]},
            # Cid, Falma, Melete walk in from left; 2 dwarves enter from right
            {"parallel": [
                {"move": "p2b_cid", "to_pos": _p58(471, 1872), "speed": 20},
                {"move": "p2b_fal", "to_pos": _p58(431, 1962), "speed": 20},
                {"move": "p2b_mel", "to_pos": _p58(371, 1897), "speed": 20},
                {"move": "p2b_dw1", "to_pos": _p58(781, 1922), "speed": 18},
                {"move": "p2b_dw2", "to_pos": _p58(751, 1987), "speed": 18},
            ]},
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            # d14 (JP 170.9s): Emergency BGM starts!
            {"bgm_fadeout": 60},
            {"bgm": BGM_EMERGENCY, "fade": 15},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            _move_map_cmd(2, 10, 28, ebc.DIR_DOWN),
        ],
    }

    # Chunk 3: sm02 dwarf_three_furnace_forge (JP 178.4..193.4s — armed human mob marches north!)
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 28),
        "start_dir": "down",
        "camera": {"pos": (550, 1627)},
        "bgm": None,  # continue BGM_EMERGENCY
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("mob1", 200001, NPC_VILL_REDVEST, _p58(545, 1300), "up"),
            _npc("mob2", 200002, NPC_VILL_WHITE, _p58(455, 1425), "up"),
            _npc("mob3", 200003, NPC_VILL_BLOND, _p58(630, 1445), "up"),
            _npc("mob4", 200004, NPC_VILL_BLUE_M, _p58(480, 1540), "up"),
            _npc("mob5", 200005, NPC_VILL_ORNG_W, _p58(600, 1575), "up"),
            _npc("mob6", 200006, NPC_VILL_PINK_W, _p58(455, 1645), "up"),
        ],
        "steps": [
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210016"),
            {"letterbox": False},
            # Mob marches north up the corridor offscreen!
            {"parallel": [
                {"move": "mob1", "to_pos": _p58(545, 960), "speed": 26},
                {"move": "mob2", "to_pos": _p58(455, 1020), "speed": 26},
                {"move": "mob3", "to_pos": _p58(630, 1020), "speed": 26},
                {"move": "mob4", "to_pos": _p58(480, 1060), "speed": 26},
                {"move": "mob5", "to_pos": _p58(600, 1060), "speed": 26},
                {"move": "mob6", "to_pos": _p58(455, 1100), "speed": 26},
            ]},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p0, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p1_p2, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p3, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 6: 398280702 — 설득 (sm03 dwarf_underground_corridor, 17 dlgs)
# ---------------------------------------------------------------------------

def build_398280702(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (16, 22),
        "start_dir": "down",
        "camera": {"pos": (1040, 1223)},  # Starts looking at airship bow on right, pans left to standoff!
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            *[_obj(f"wave{i}", 200050+i, 1, (235, 655), (280, 308),
                   (i % 3 * 280, i // 3 * 308), visible=False, layer=3, scale=229)
              for i in range(9)],
            # Defenders at top of corridor (facing down)
            _npc("dw_l", 200001, NPC_DWARF, _p58(434, 738), "down"),
            _npc("dw_r", 200002, NPC_DWARF, _p58(674, 728), "down"),
            _npc("melete", 200003, NPC_MELETE, _p58(499, 793), "down"),
            _npc("falma", 200004, NPC_FALMA, _p58(629, 758), "down"),
            _npc("cid", 200005, NPC_CID, _p58(509, 943), "down"),
            _npc("nagflar", 200006, NPC_NAGFLAR, _p58(619, 928), "down"),
            # 6 Villagers facing UP confronting the crew
            _npc("v_red", 200011, NPC_VILL_REDVEST, _p58(559, 1088), "up"),
            _npc("v_wht", 200012, NPC_VILL_WHITE, _p58(639, 1118), "up"),
            _npc("v_blnd", 200013, NPC_VILL_BLOND, _p58(484, 1168), "up"),
            _npc("v_orng", 200014, NPC_VILL_ORNG_W, _p58(524, 1298), "up"),
            _npc("v_blue", 200015, NPC_VILL_BLUE_M, _p58(614, 1223), "up"),
            _npc("v_pink", 200016, NPC_VILL_PINK_W, _p58(579, 1348), "up"),
        ],
        "steps": [
            # Keep the right edge inside the recovered bow (x < 1361).
            {"wait": 16},
            {"camera": {"to_pos": (555, 1223), "speed": 18}},
            {"letterbox": True},
            {"wait": 10},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            # d4..d6: Camera shifts slightly up (1375) as Melete, Falma, Cid step forward speaking in unison!
            {"camera": {"to_pos": (555, 1166), "speed": 16}},
            {"move": "melete", "to_pos": _p58(499, 828), "speed": 14},
            _say(dm, "210004"),
            {"move": "falma", "to_pos": _p58(629, 798), "speed": 14},
            _say(dm, "210005"),
            {"move": "cid", "to_pos": _p58(509, 968), "speed": 14},
            _say(dm, "210006"),
            # At JP 760 s the rings expand over the corridor together with
            # six balloons. Do not block on the emotes before the first ring.
            {"camera": {"to_pos": (555, 1223), "speed": 18}},
            # Start the text 0.30 s before the alerts. Waiting for all 92 ring
            # ticks before issuing the dialogue outlasts their 90-tick lifetime.
            {**_say(dm, "210007"), "sync": False},
            {"wait": 18},
            {"show": "wave0", "sync": False},
            *[{"emote": name, "kind": "exclamation", "frames": 90,
               "offset_x": 0, "offset_y": -10, "sync": False}
              for name in ("v_red", "v_wht", "v_blnd", "v_orng", "v_blue", "v_pink")],
            *[step for i, ticks in enumerate((4, 6, 6, 6, 12, 12, 16, 18))
              for step in ({"wait": ticks}, {"swap_pose": (f"wave{i}", f"wave{i+1}"), "sync": False})],
            {"wait": 12},
            {"sync": True},
            # Keep the final ring visible through the seventh dialogue.
            {"hide": "wave8"},
            # d8 (JP 763.6s): Accusatory Man (v_wht) pops sweat emote
            {"emote": "v_wht", "kind": "sweat", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            # d11 (JP 772.0s): Shocked Man (v_blnd) pops (!) emote!
            {"emote": "v_blnd", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            # d14 (JP 784.8s): Nagflar turns left yelling at Cid, Cid pops (!) emote!
            {"parallel": [
                {"dir": "nagflar", "facing": "left"},
                {"dir": "cid", "facing": "right"},
                {"emote": "cid", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 40},
            _say(dm, "210014"),
            # d15: Nagflar turns back down grandly declaring a tour!
            {"dir": "nagflar", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            {"wait": 10},
            _say(dm, "210017"),
            # Post-d17: Nagflar turns up & leads everyone north toward the airship!
            {"letterbox": False},
            {"parallel": [
                {"move": "nagflar", "to_pos": _p58(619, 823), "speed": 14},
                {"move": "v_red", "to_pos": _p58(559, 1003), "speed": 12},
                {"move": "v_wht", "to_pos": _p58(639, 1033), "speed": 12},
                {"move": "v_blnd", "to_pos": _p58(484, 1083), "speed": 12},
            ]},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [{"id": 1, "name": FN_WAVE}],
        {FN_WAVE: assets[FN_WAVE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 7: 398280801 — 꿈을 실은 비공정 (sm12 -> sm13, 26 dlgs)
# ---------------------------------------------------------------------------

def build_398280801(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm12 airship_tower_hall (d1..d12)
    p0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 774)},
        "bgm": BGM_METRO,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            # 4 dwarves along left stairs & boarding deck
            _npc("dw1", 200001, NPC_DWARF, _p58(515, 340), "down"),
            _npc("dw2", 200002, NPC_DWARF, _p58(595, 385), "down"),
            _npc("dw3", 200003, NPC_DWARF, _p58(490, 455), "down"),
            _npc("dw4", 200004, NPC_DWARF, _p58(375, 635), "right"),
            _npc("dw5", 200005, NPC_DWARF, _p58(320, 765), "right"),
            # Core trio on right wooden platform
            _npc("falma", 200006, NPC_FALMA, _p58(565, 550), "down"),
            _npc("cid", 200007, NPC_CID, _p58(455, 675), "right"),
            _npc("nagflar", 200008, NPC_NAGFLAR, _p58(630, 690), "right"),
        ],
        "steps": [
            # Pre-d1 (JP 68.0..69.9s): silence (...) emote over Nagflar!
            {"wait": 18},
            {"emote": "nagflar", "kind": "silence", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            # Gap d3->d4 (JP 89.8s): anger emote over Nagflar turning left toward Cid!
            {"dir": "nagflar", "facing": "left", "sync": True},
            {"emote": "nagflar", "kind": "anger", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            # Gap d5->d6 (JP 102.9..104.2s): (!) emote over Cid!
            {"emote": "cid", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
            {"wait": 42},
            _say(dm, "210006"),
            # d7: Nagflar & Cid turn up toward Falma; BGM shifts to Airship Appear (400109)!
            {"bgm_fadeout": 60},
            {"bgm": BGM_AIRSHIP, "fade": 20},
            {"parallel": [
                {"dir": "nagflar", "facing": "up"},
                {"dir": "cid", "facing": "up"},
            ]},
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # Gap d9->d10 (JP 131.5..132.8s): (!) emote over Nagflar
            {"emote": "nagflar", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
            {"wait": 42},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            # Gap d11->d12 (JP 147.6..148.9s): note (♪) emote over Nagflar; Nagflar & Cid face down before boarding!
            {"parallel": [
                {"dir": "nagflar", "facing": "down"},
                {"dir": "cid", "facing": "down"},
                {"emote": "nagflar", "kind": "note", "frames": 42, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 42},
            _say(dm, "210012"),
            # JP 153-155 s: hold all three positions until the cut to the bridge.
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            _move_map_cmd(13, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm13 airship_bridge_cabin (d13..d26)
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (561, 795)},
        "bgm": None,  # continue BGM_AIRSHIP until storm hits!
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("dw_top_r", 200001, NPC_DWARF, _p58(740, 405), "down"),
            _npc("dw_mid_l", 200002, NPC_DWARF, _p58(455, 535), "right"),
            _obj("dw_fallen", 200003, 1, _p116(435, 625), (116, 116), POSE_DWARF_FALL, visible=False),
            _npc("nagflar", 200004, NPC_NAGFLAR, _p58(545, 585), "down"),
            _npc("cid", 200005, NPC_CID, _p58(635, 540), "down"),
            _npc("dw_bot_l", 200006, NPC_DWARF, _p58(430, 770), "left"),
            _npc("falma", 200007, NPC_FALMA, _p58(550, 785), "down"),
            _npc("dw_bot_r", 200008, NPC_DWARF, _p58(665, 770), "right"),
        ],
        "steps": [
            {"letterbox": True},
            {"wait": 10},
            _say(dm, "210013"),
            # Takeoff rumble!
            {"shake": {"power": 2, "speed": 3, "duration": 1}},
            {"wait": 24},
            {"shake": "stop"},
            _say(dm, "210014"),
            # Gap d14->d15 (JP 174.8..176.2s): VIOLENT STORM SHAKE! Cid (!) emote, mid-left dwarf knocked flat, BGM -> EMERGENCY!
            {"bgm_fadeout": 60},
            {"bgm": BGM_EMERGENCY, "fade": 15},
            {"parallel": [
                {"shake": {"power": 6, "speed": 6, "duration": 1}},
                {"emote": "cid", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"swap_pose": ("dw_mid_l", "dw_fallen")},
                {"dir": "nagflar", "facing": "left"},
                {"dir": "cid", "facing": "left"},
            ]},
            {"wait": 30},
            {"shake": "stop"},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            # Storm shake during d17
            {"shake": {"power": 4, "speed": 5, "duration": 1}},
            {"wait": 16},
            {"shake": "stop"},
            _say(dm, "210017"),
            {"wait": 10},
            _say(dm, "210018"),
            {"shake": {"power": 3, "speed": 5, "duration": 1}},
            {"wait": 14},
            {"shake": "stop"},
            _say(dm, "210019"),
            # d20: Cid rushes up-left to bridge window (564, 415) spotting monsters in the wind!
            {"move": "cid", "to_pos": _p58(564, 415), "speed": 22},
            {"dir": "cid", "facing": "up", "sync": True},
            {"dir": "nagflar", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 10},
            _say(dm, "210021"),
            {"wait": 10},
            _say(dm, "210022"),
            # d23: Cid turns down to Falma
            {"dir": "cid", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210023"),
            {"wait": 10},
            _say(dm, "210024"),
            {"shake": {"power": 3, "speed": 5, "duration": 1}},
            {"wait": 14},
            {"shake": "stop"},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            # Post-d26: Cid & Nagflar rush out top-right exit to defend the deck!
            {"letterbox": False},
            {"parallel": [
                {"move": "cid", "to_pos": _p58(635, 360), "speed": 26},
                {"move": "nagflar", "to_pos": _p58(545, 380), "speed": 24},
            ]},
            {"wait": 20},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p0, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p1, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 8: 398280802 — 우리의 꿈 (sm13 -> sm14 -> sm17 -> sm18, 7 dlgs)
# ---------------------------------------------------------------------------

def build_398280802(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_RAYS},
                 {"id": 3, "name": FN_FLY}]

    # Chunk 1: sm13 airship_bridge_cabin (d1..d2)
    p0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (558, 780)},
        "bgm": BGM_EMERGENCY,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("dw_tl", 200001, NPC_DWARF, _p58(440, 435), "right"),
            _npc("dw_tr", 200002, NPC_DWARF, _p58(625, 435), "down"),
            _npc("dw_ml", 200003, NPC_DWARF, _p58(415, 625), "down", visible=False),
            _obj("dw_fall", 200004, 1, _p116(415, 625), (116, 116), POSE_DWARF_FALL, visible=True),
            _npc("nagflar", 200005, NPC_NAGFLAR, _p58(545, 560), "down"),
            _npc("dw_bl", 200006, NPC_DWARF, _p58(435, 765), "left"),
            _npc("falma", 200007, NPC_FALMA, _p58(550, 785), "down"),
            _npc("dw_br", 200008, NPC_DWARF, _p58(665, 765), "right"),
        ],
        "steps": [
            # Turbulence shakes; fallen dwarf gets back up!
            {"shake": {"power": 4, "speed": 5, "duration": 1}},
            {"wait": 24},
            {"shake": "stop"},
            {"swap_pose": ("dw_fall", "dw_ml")},
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210001"),
            {"shake": {"power": 3, "speed": 5, "duration": 1}},
            {"wait": 14},
            {"shake": "stop"},
            _say(dm, "210002"),
            # Heavy storm jolt -> fade out -> sm14 aft deck!
            {"letterbox": False},
            {"shake": {"power": 6, "speed": 6, "duration": 1}},
            {"wait": 30},
            {"shake": "stop"},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            _move_map_cmd(14, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm14 airship_aft_deck_sky (d3..d4)
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 780)},
        "bgm": None,  # continue BGM_EMERGENCY
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("cid", 200001, NPC_CID, _p58(550, 560), "down"),
        ],
        "steps": [
            # Cid steps toward aft railing -> (!) emote (JP 522.8s)
            {"move": "cid", "to_pos": _p58(550, 625), "speed": 14},
            {"emote": "cid", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
            {"wait": 42},
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # Cid steps back & leaps off aft deck into the storm!
            {"letterbox": False},
            {"move": "cid", "to_pos": _p58(550, 560), "speed": 14, "face_dir": False},
            {"wait": 12},
            {"move": "cid", "to_pos": _p58(550, 740), "speed": 36},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 24},
            _move_map_cmd(17, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 3: sm17 sky_clouds_void (Cid diving through clouds -> sm18!)
    p2a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 780)},
        "bgm": BGM_MIDBOSS,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 5, "layer": 3, "hold": 10},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _obj("cid_dive", 200001, 1, _p116(550, 620), (116, 116), POSE_CID_DIVE, visible=True),
        ],
        "steps": [
            # Cid drops swiftly through open sky clouds
            {"move": "cid_dive", "to_pos": _p116(550, 730), "speed": 12, "animate": False, "face_dir": False},
            {"wait": 36},
            {"fade": "out", "rgb": (210, 255, 220), "speed": 8, "layer": 3, "hold": 6},
            _move_map_cmd(18, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 4: sm18 green_wind_vortex (Armor transformation flash -> Veritas of the Heavens d5..d7!)
    p2b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 18,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 780)},
        "bgm": None,  # continue BGM_MIDBOSS
        "fade_in": {"rgb": (210, 255, 220), "speed": 8, "layer": 3, "hold": 6},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _obj("cid_vtx", 200001, 1, _p116(550, 670), (116, 116), POSE_CID_DIVE, visible=True),
            *[_obj(f"ray{i}", 200010+i, 2, (230, 212), (320, 568),
                   (i % 4 * 320, i // 4 * 568), visible=False, layer=3, scale=200)
              for i in range(8)],
            # Relative to the dialogue border, the visible outline sat 6.5 px
            # too low at width 280. Shift the cell origin up round(6.5 * 640/280).
            dict(_obj("veritas", 200003, 3, (496, 555), (58, 116), visible=False),
                 anime_setting=1, anime_pattern=4, anime_frame=8),
        ],
        "steps": [
            {"wait": 24},
            {"show": "ray0"},
            *[step for i, ticks in enumerate((12, 12, 12, 12, 18, 24, 36))
              for step in ({"wait": ticks}, {"swap_pose": (f"ray{i}", f"ray{i+1}")})],
            {"wait": 12},
            # Keep the cover through the swap and wait, with two ticks of
            # margin for the reveal. A zero hold drops it as soon as sync ends.
            {"fade": "out", "rgb": (255, 255, 255), "speed": 48, "layer": 3, "hold": 14},
            {"parallel": [
                {"swap_pose": ("cid_vtx", "veritas")},
                {"hide": "ray7"},
            ]},
            {"wait": 12},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 16, "layer": 3, "hold": 0},
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"letterbox": False},
            {"wait": 36},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p0, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2a, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2b, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {name: assets[name] for name in (FN_POSE, FN_RAYS, FN_FLY)},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 9: 398280803 — 이어받는 꿈 (sm15 -> sm17 -> sm16 -> sm00 -> sm19, 31 dlgs)
# ---------------------------------------------------------------------------

def build_398280803(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_POSE},
        {"id": 2, "name": FN_LID},
        {"id": 3, "name": FN_TTL},
        {"id": 4, "name": FN_FIN},
    ]

    # Chunk 1: sm15 airship_fore_deck_sky (d1..d11)
    p0a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 15,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 780)},
        "bgm": BGM_GRANDNAV,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("dw1", 200001, NPC_DWARF, _p58(380, 825), "right"),
            _npc("dw2", 200002, NPC_DWARF, _p58(435, 865), "up"),
            _npc("dw3", 200003, NPC_DWARF, _p58(685, 840), "left"),
            _npc("dw4", 200004, NPC_DWARF, _p58(740, 865), "up"),
            _npc("nagflar", 200005, NPC_NAGFLAR, _p58(545, 860), "up"),
            _npc("falma", 200006, NPC_FALMA, _p58(630, 1460), "up", visible=True),
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            {"wait": 8},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            # d4: Nagflar steps forward onto deck cheering!
            {"move": "nagflar", "to_pos": _p58(545, 760), "speed": 18},
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            # d7: Falma runs out onto fore deck cheering & turns left toward Nagflar (Nagflar turns right/down)!
            {"move": "falma", "to_pos": _p58(630, 1020), "speed": 160},
            {"move": "falma", "to_pos": _p58(630, 760), "speed": 22},
            {"parallel": [
                {"dir": "falma", "facing": "left"},
                {"dir": "nagflar", "facing": "right"},
            ]},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            # d10: Nagflar turns looking around for Cid
            {"dir": "nagflar", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210010"),
            # Gap d10->d11 (JP 836.1..837.4s): (?) emote over Nagflar!
            {"dir": "nagflar", "facing": "right", "sync": True},
            {"emote": "nagflar", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            {"dir": "nagflar", "facing": "down", "sync": True},
            _say(dm, "210011"),
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            _move_map_cmd(17, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm17 sky_clouds_void (Veritas of the Heavens silently watching from afar)
    p0b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 780)},
        "bgm": None,  # continue BGM_GRANDNAV
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _obj("ver_sky", 200001, 1, _p116(548, 760), (116, 116), POSE_VER_BACK, visible=True),
        ],
        "steps": [
            {"wait": 120},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
            _move_map_cmd(16, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 3: sm16 mountain_cliff_valley (Melete walks over to her white easel painting the sky!)
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 16,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 780)},
        "bgm": None,  # continue BGM_GRANDNAV
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("melete", 200001, NPC_MELETE, _p58(480, 625), "right"),
        ],
        "steps": [
            {"wait": 24},
            {"move": "melete", "to_pos": _p58(605, 625), "speed": 10},
            {"move": "melete", "to_pos": _p58(605, 725), "speed": 10},
            {"dir": "melete", "facing": "down", "sync": True},
            {"wait": 90},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
            _move_map_cmd(0, 12, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 4: sm00 museum_portrait_gallery (Evan & Season 1 Lid, d12..d31)
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (12, 14),
        "start_dir": "down",
        "camera": {"pos": (725, 841)},
        "bgm": BGM_VILLAGE,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("evan", 200001, NPC_EVAN, _p58(685, 815), "up"),
            _obj("lid", 200002, 2, _p58(775, 815), (58, 58), (0, 0), visible=True, allow_dir_row=True),
        ],
        "steps": [
            # Lid faces left listening to Evan's museum lecture (d12..d16)!
            {"dir": "lid", "facing": "left", "sync": True},
            {"letterbox": True},
            {"wait": 12},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            # d16: Evan turns right sheepishly; d17: Lid turns down teasing him!
            {"dir": "evan", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210016"),
            {"dir": "lid", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 10},
            _say(dm, "210018"),
            # d19: Lid beams happily!
            {"wait": 8},
            _say(dm, "210019"),
            # Gap d19->d20 (JP 919.7s): BOTH Evan & Lid pop smile (^^) emotes!
            {"parallel": [
                {"emote": "evan", "kind": "smile", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"emote": "lid", "kind": "smile", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 45},
            # d20: Lid steps closer to portrait looking UP admiringly; Evan faces UP too!
            {"parallel": [
                {"move": "lid", "to_pos": _p58(755, 755), "speed": 14},
                {"dir": "evan", "facing": "up"},
            ]},
            {"dir": "lid", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210020"),
            # Gap d20->d21 (JP 927.2s): Evan pops sweat emote watching Lid!
            {"emote": "evan", "kind": "sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210021"),
            # d22: Lid turns down-left toward Evan
            {"dir": "lid", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210022"),
            {"dir": "lid", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210023"),
            # d24: Evan steps up beside Lid facing First Cid's portrait
            {"move": "evan", "to_pos": _p58(685, 755), "speed": 14},
            {"dir": "evan", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210024"),
            {"dir": "evan", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            {"dir": "lid", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210027"),
            {"wait": 10},
            _say(dm, "210028"),
            {"wait": 10},
            _say(dm, "210029"),
            {"wait": 10},
            _say(dm, "210030"),
            # d31: Both turn UP facing First Cid's portrait together!
            {"parallel": [
                {"dir": "evan", "facing": "up"},
                {"dir": "lid", "facing": "up"},
            ]},
            {"wait": 12},
            _say(dm, "210031"),
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            _move_map_cmd(19, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 5: sm19 ending_black_void (Gold Korean title card -> Melete walks up, paints cursive 'fin', turns down!)
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 780)},
        "bgm": BGM_GRANDNAV,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 14},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 50},
        "letterbox": False,
        "actors": [
            # Gold title card '천궁을 누비는 꿈' (320x64 @ scale=200 -> 640x128 centered at y=716)
            _obj("title_ko", 200001, 3, (230, 716), (320, 64), (0, 0), visible=True, layer=3, scale=200),
            # Cursive golden-ivory 'fin' (160x120 @ scale=186 -> 298x223 centered at x=550, y=675)
            _obj("fin_card", 200002, 4, (401, 560), (160, 120), (0, 0), visible=False, layer=1, scale=186),
            # Melete walks up from bottom offscreen to paint 'fin'
            _npc("melete", 200003, NPC_MELETE, _p58(550, 1360), "up", visible=False, layer=2),
            _obj("mel_paint", 200004, 1, _p116(550, 785), (116, 116), POSE_MEL_PAINT, visible=False, layer=2),
        ],
        "steps": [
            # Hold gold Korean title card '천궁을 누비는 꿈'
            {"wait": 135},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
            {"parallel": [
                {"hide": "title_ko"},
                {"show": "melete"},
            ]},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 8},
            # Melete walks up from bottom center to (550, 785)
            {"move": "melete", "to_pos": _p58(550, 785), "speed": 16},
            {"wait": 12},
            # Melete raises paintbrush & paints cursive 'fin' with gentle black-void reveal!
            {"swap_pose": ("melete", "mel_paint")},
            {"wait": 24},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 10, "layer": 3, "hold": 4},
            {"show": "fin_card", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 10, "layer": 3, "hold": 24},
            # Melete lowers brush, turns down facing viewer right below 'fin'
            {"swap_pose": ("mel_paint", "melete")},
            {"dir": "melete", "facing": "down", "sync": True},
            {"wait": 110},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p0a, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p0b, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p3, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {
            FN_POSE: assets[FN_POSE],
            FN_LID: assets[FN_LID],
            FN_TTL: assets[FN_TTL],
            FN_FIN: assets[FN_FIN],
        },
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
        if not pfn.startswith("c828p2_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates c828p2_ prefix/<=15 char rule: {pfn!r}")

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
    sub_298281 = ebc.load_submaps_from_map_cpk(MAP_298281_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398280501", build_398280501(scenes_by_id["398280501"]), TEMPLATE_3FILE, [], [11]),
        ("398280502", build_398280502(scenes_by_id["398280502"]), TEMPLATE_3FILE, [], [2]),
        ("398280601", build_398280601(scenes_by_id["398280601"], assets), TEMPLATE_4FILE, [FN_ARMS], [2]),
        ("398280602", build_398280602(scenes_by_id["398280602"], assets), TEMPLATE_5FILE, [FN_PNT, FN_WORK], [2]),
        ("398280701", build_398280701(scenes_by_id["398280701"], assets), TEMPLATE_4FILE, [FN_POSE], [4, 3, 2]),
        ("398280702", build_398280702(scenes_by_id["398280702"], assets), TEMPLATE_4FILE, [FN_WAVE], [3]),
        ("398280801", build_398280801(scenes_by_id["398280801"], assets), TEMPLATE_4FILE, [FN_POSE], [12, 13]),
        ("398280802", build_398280802(scenes_by_id["398280802"], assets), TEMPLATE_6FILE, [FN_POSE, FN_RAYS, FN_FLY], [13, 14, 17, 18]),
        (
            "398280803",
            build_398280803(scenes_by_id["398280803"], assets),
            TEMPLATE_7FILE,
            [FN_POSE, FN_LID, FN_TTL, FN_FIN],
            [15, 17, 16, 0, 19],
        ),
    ]

    total_rows = 0
    expected_total = 0
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_298281, active_mids, scenes_by_id[stem]["dialogue"])
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != 213 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 213)")
    print(
        f"\nALL 9 AREA-828 PART 2 CPKs VERIFIED "
        f"({total_rows}/213 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, 0 transition flags)."
    )


if __name__ == "__main__":
    main()
