#!/usr/bin/env python3
"""Compile Area 806 (신비한 숲의 사자 / 不思議の森の獅子 · Elephim) Part 1 scenes (Stages 1-4).

All 9 scenes run on approved custom map CPK `build/out/story_reconstruct/806/29820100.cpk`
(`map_id=298201`) and output to `build/out/story_reconstruct/806/cpks/398060xxx.cpk`:
  1. 398060101.cpk (St1 어느 사자의 이야기: sm00->sm01->sm02->sm03->sm04->sm05, 19 dlgs, BGM 400201->400305)
  2. 398060102.cpk (St1 아름다운 대마도사: sm06, 20 dlgs, BGM 400322)
  3. 398060201.cpk (St2 외톨이 요정: sm07, 20 dlgs, BGM 400303)
  4. 398060202.cpk (St2 정령의 샘: sm07, 13 dlgs, BGM 400305; EN fallback video)
  5. 398060203.cpk (St2 요정의 인도: sm07, 21 dlgs, BGM 400212)
  6. 398060301.cpk (St3 요정의 여왕: sm08, 19 dlgs, BGM 400308)
  7. 398060302.cpk (St3 문제아: sm06, 54 dlgs, BGM 400305->400319->400305->400102)
  8. 398060401.cpk (St4 해제 마법을 찾아서: sm09, 25 dlgs, BGM 400302)
  9. 398060402.cpk (St4 정반대인 두 사람: sm10, 23 dlgs, BGM 400305->400302)

Total: 214/214 verbatim KO dialogue lines from 806_s1_s2_dialogues.json (93) + 806_s3_s4_dialogues.json (121).
Unique CCTextureCache-safe asset prefix: `c806p1_` (<= 15 chars, zero collisions).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_806_part1_cpks.py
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
import event_bin_compiler as ebc  # noqa: E402
import export_missing_unit_motions as emu  # noqa: E402
import qa_story_episode as qse  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
from make_806_effects import add_ambience, binding_light, black_magic, restore_light, transform_smoke  # noqa: E402
from story_backgrounds.fields.field_806 import (  # noqa: E402
    DOOR_POS, DOOR_SIZE, RUG_INSET, event_height, study_cushion, study_door, study_seats,
)

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_806_DIR = ROOT / "build" / "out" / "story_reconstruct" / "806"
OUT_CPKS_DIR = OUT_806_DIR / "cpks"
MAP_298201_CPK = OUT_806_DIR / "29820100.cpk"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 PNG slots

# Unique CCTextureCache-safe PNG filenames (prefix c806p1_, <= 15 chars!)
FN_TITLE = "c806p1_tit.png"   # 14 chars: 640x96 Korean title banner '신비한 숲의 사자'
FN_POSE = "c806p1_pose.png"   # 15 chars: 464x232 genuine JP CPK pose atlas (4x2 of 116x116 cells)
FN_WS = "c806p1_ws.png"       # 13 chars: 148x124 Water Spirit (monster2.cpk/monster_anime_2080310.png)
FN_FX = "c806p1_fx.png"       # 13 chars: 256x128 transformation smoke (0,0) + water splash (128,0)
FN_RUG = "c806p1_rug.png"     # sm00 carpet patch and open doorway
FN_LAKE = "c806p1_lake.png"   # 184x160 lake patch; use the clear right half for the 202 entrance

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_GATHERING = "la102_event_gathering.acb"           # 400102
BGM_VILLAGE = "la201_town_village.acb"                # 400201
BGM_TOWN_O = "la212_la2_a004_town_O.acb"              # 400212
BGM_FOREST1 = "la302_dungeon_forest1.acb"             # 400302
BGM_CAVE1 = "la303_dungeon_cave1.acb"                 # 400303
BGM_GRASS1 = "la305_dungeon_grass1.acb"               # 400305
BGM_WAY1 = "la308_dungeon_way1.acb"                   # 400308
BGM_THUNDER = "la319_dungeon_thunder_mountains1.acb"  # 400319
BGM_GHOSTSHIP = "la322_dungeon_ghostship1.acb"        # 400322

# Verified native NPC IDs (100% matched against npc1.cpk)
NPC_ELEPHIM = 100015700      # 58x116 (232x464)
NPC_LEO_LION = 100015800     # 58x116 (232x464)
NPC_LEO_HUMAN = 100015810    # 58x116 (232x464)
NPC_LEO_TOAD = 100015850     # 58x58  (232x232)
NPC_MAGNA = 100015900        # 58x58  (232x232)
NPC_MEDIENA = 100012700      # 58x58  (232x232)
NPC_TIM = 100016100          # 58x58  (232x232) orange-wing fairy boy (green pointed hat)
NPC_MIM = 100016200          # 58x58  (232x232) pink-wing fairy girl (blonde pigtails)
NPC_MOTHER = 200101110       # 58x58  (232x232) brown hair blue dress woman
NPC_DAUGHTER = 200101500     # 58x58  (232x232) pink pigtails girl

# Pose atlas cell coordinates in FN_POSE (464x232 = 4x2 grid of 116x116 cells)
POSE_MOTHER_SIT = (29, 29)     # 3163010801.cpk/npc200101111.png (0,58,58,58)
POSE_DAUGHTER_SIT = (145, 29)  # 429404204.cpk/npc200101501.png (0,0,58,58)
POSE_MED_CLOSED = (232, 0)     # 3219010301.cpk/npc100012701.png (58,0,58,58) arms-crossed eyes-closed
POSE_MED_OPEN = (348, 0)       # 3219010301.cpk/npc100012701.png (0,0,58,58) arms-crossed eyes-open
POSE_ELE_HARP = (0, 116)       # unit7.cpk 100017105 idle[0] playing harp
POSE_MAGNA_STAFF = (116, 116)  # 3219010301.cpk/npc100015901.png (0,0,116,58) holding crescent staff up
POSE_MAGNA_SIT = (232, 116)    # 3219010301.cpk/npc100015901.png (116,0,58,58) sitting facing up
POSE_CUSHION = (348, 116)      # 64x44 empty cushion from the study

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Calibrated Coordinate & Actor Helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float, scale: int = 186) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 58x58 NPC at given scale."""
    k = scale / 186.0
    return (int(round(cx - 53.0 * k)), int(round(cy - 56.0 * k)))


def _p58x116(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 58x116 scale=186 NPC (Elephim/Leopold)."""
    return (int(round(cx - 53.0)), int(round(cy - 148.0)))


def _p_toad(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for Toad Leopold (100015850, lower in 58x58 cell)."""
    return (int(round(cx - 52.0)), int(round(cy - 76.0)))


def _p116(cx: float, cy: float, scale: int = 186) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 116x116 pose cell."""
    half = 58.0 * (scale / 100.0)
    return (int(round(cx - half)), int(round(cy - half)))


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


def load_part1_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("806_s1_s2_dialogues.json", "806_s3_s4_dialogues.json"):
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
        if _JP_CHAR_RE.search(lbl):
            raise ValueError(f"Japanese char in teller {k}: {lbl!r}")
        if "," in lbl:
            raise ValueError(f"ASCII comma in teller {k}: {lbl!r}")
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


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


# ---------------------------------------------------------------------------
# Deterministic Custom Asset Builders (100% genuine JP CPK art + Korean title)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _extract_jp_cpk_png(cpk_name: str, filename: str) -> Image.Image:
    """Extract a genuine PNG from a JP CPK (handling both encrypted and plaintext entries)."""
    pack = cpk.Cpk.load_bytes((JP_PACK / cpk_name).read_bytes(), encoding="utf-8")
    for e in pack.file_infos():
        if e.filename == filename:
            raw = pack.file_bytes(e.toc_index)
            if raw[:8] == b"\x89PNG\r\n\x1a\n":
                return Image.open(io.BytesIO(raw)).convert("RGBA")
            dec = gate1._decrypt_jp_cpk_payload(raw, filename)
            if dec[:8] == b"\x89PNG\r\n\x1a\n":
                return Image.open(io.BytesIO(dec)).convert("RGBA")
            dec2 = gate1._crilayla_decompress(dec)
            if dec2[:8] == b"\x89PNG\r\n\x1a\n":
                return Image.open(io.BytesIO(dec2)).convert("RGBA")
    # Fallback via qse.extract_cpk_files (handles CRILAYLA-encrypted monster/unit packs)
    got = qse.extract_cpk_files(JP_PACK / cpk_name, {filename})
    return Image.open(io.BytesIO(got[filename])).convert("RGBA")


def _render_unit7_frame(uid: str, motion: str, frame_idx: int, skip_additive: bool = True) -> np.ndarray:
    """Render one pixel-perfect 116x116 RGBA cell from JP unit7.cpk using EdgeAnimeCgg/Cgs."""
    want = {f"unit_anime_{uid}.png", f"unit_cgg_{uid}.csv", f"unit_{motion}_cgs_{uid}.csv"}
    got = qse.extract_cpk_files(JP_PACK / "unit7.cpk", want)
    sheet = Image.open(io.BytesIO(got[f"unit_anime_{uid}.png"])).convert("RGBA")
    groups = emu.parse_cgg(got[f"unit_cgg_{uid}.csv"])
    frames = emu.parse_cgs(got[f"unit_{motion}_cgs_{uid}.csv"])
    cgg_i, ox, oy, _ = frames[frame_idx]
    parts = [p for p in groups[cgg_i] if not (skip_additive and p["blend"] == 1)]
    canvas = np.zeros((116, 116, 4), dtype=np.float32)
    emu._composite_group_into_canvas(canvas, -58, -86, sheet, parts, ox, oy, {})
    return np.clip(canvas * 255.0, 0, 255).astype(np.uint8)


def render_title_806_ko_bytes(title: str = "신비한 숲의 사자") -> bytes:
    """Render 640x96 warm gold-amber marbled serif banner matching town1.cpk/eventname_806.png."""
    w, h, s = 640, 96, 2
    sw, sh = w * s, h * s
    font_path = next((p for p in TITLE_FONT_CANDIDATES if p.is_file()), None)
    if font_path is None:
        raise FileNotFoundError("No Korean TTF font found for title rendering")
    font = ImageFont.truetype(str(font_path), 54 * s)
    try:
        font.set_variation_by_name("Black")
    except Exception:
        try:
            font.set_variation_by_axes([900])
        except Exception:
            pass

    mask_img = Image.new("L", (sw, sh), 0)
    draw = ImageDraw.Draw(mask_img)
    advances = []
    for ch in title:
        bb = draw.textbbox((0, 0), ch, font=font)
        w_ch = int(16 * s) if ch == " " else (bb[2] - bb[0])
        advances.append((ch, w_ch, bb))
    tracking = int(3 * s)
    total_w = sum(a[1] for a in advances) + tracking * (len(advances) - 1)
    full_bb = draw.textbbox((0, 0), title, font=font)
    text_h = full_bb[3] - full_bb[1]
    cx = (sw - total_w) // 2
    base_y = (sh - text_h) // 2 - full_bb[1] - int(2 * s)
    for ch, w_ch, bb in advances:
        if ch != " ":
            draw.text((cx - bb[0], base_y), ch, font=font, fill=255)
        cx += w_ch + tracking

    mask_bold = mask_img.filter(ImageFilter.MaxFilter(3))
    m = np.array(mask_bold, dtype=np.float32) / 255.0

    # Soft dark brown drop shadow
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(21))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(9)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [18.0, 10.0, 4.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.90, 0.0, 1.0) * 255.0

    # Deep chocolate-amber double outline matching eventname_806.png
    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_gold = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    rim_inner = np.array(mask_bold.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.25, 0.55, 0.80, 1.0], dtype=np.float32)
    cols = np.array([
        [255, 248, 128],
        [255, 206,  42],
        [244, 146,  18],
        [198,  86,  10],
        [146,  52,   6],
    ], dtype=np.float32)
    grad = np.zeros((sh, sw, 3), dtype=np.float32)
    for c in range(3):
        grad[:, :, c] = np.interp(t[:, 0], stops, cols[:, c])[:, None]

    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    marble = 0.5 + 0.5 * np.sin(xx * 0.045 + np.sin(yy * 0.06) * 2.6)
    grad = np.clip(grad + (marble[:, :, None] - 0.5) * 42.0, 0, 255)

    eroded_up = np.zeros_like(m)
    eroded_up[4:, :] = m[:-4, :]
    top_bevel = np.clip(m - eroded_up, 0.0, 1.0)
    eroded_dn = np.zeros_like(m)
    eroded_dn[:-4, :] = m[4:, :]
    bot_bevel = np.clip(m - eroded_dn, 0.0, 1.0)
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 65.0 - bot_bevel[:, :, None] * 45.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    layer_outer = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_outer[:, :, :3] = [28.0, 14.0, 4.0]
    layer_outer[:, :, 3] = rim_outer * 255.0

    layer_gold = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_gold[:, :, :3] = [138.0, 86.0, 24.0]
    layer_gold[:, :, 3] = rim_gold * 210.0

    layer_inner = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_inner[:, :, :3] = [38.0, 18.0, 4.0]
    layer_inner[:, :, 3] = rim_inner * 255.0

    fill_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    fill_layer[:, :, :3] = fill_rgb
    fill_layer[:, :, 3] = m * 255.0

    comp = _over(shadow_layer, layer_outer)
    comp = _over(comp, layer_gold)
    comp = _over(comp, layer_inner)
    comp = _over(comp, fill_layer)
    im = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.LANCZOS)
    return _png_bytes(np.array(im))


def _place_crop_in_116(crop: Image.Image, dy_off: int = 0) -> np.ndarray:
    cell = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    w, h = crop.size
    cell.alpha_composite(crop, ((116 - w) // 2, (116 - h) // 2 + dy_off))
    return np.array(cell, dtype=np.uint8)


def _render_fx_atlas() -> bytes:
    """Render 256x128 FX atlas: (0,0) magic transformation smoke cloud, (128,0) white-aqua water splash."""
    atlas = np.zeros((128, 256, 4), dtype=np.float32)
    yy, xx = np.mgrid[0:128, 0:128].astype(np.float32)

    # Left 128x128: multi-puff lavender-grey magic smoke cloud
    puffs = [
        (64, 62, 38, 1.00), (44, 52, 28, 0.85), (84, 54, 28, 0.85),
        (50, 82, 26, 0.80), (78, 82, 26, 0.80), (64, 38, 24, 0.78),
        (36, 70, 20, 0.65), (92, 68, 20, 0.65),
    ]
    smoke_d = np.zeros((128, 128), dtype=np.float32)
    for px, py, rad, wt in puffs:
        r = np.sqrt((xx - px) ** 2 + (yy - py) ** 2) / rad
        val = np.clip(1.0 - r * r, 0.0, 1.0) ** 1.5
        smoke_d = np.maximum(smoke_d, val * wt)
    swirl = 0.5 + 0.5 * np.sin(xx * 0.14 + np.cos(yy * 0.13) * 2.2)
    atlas[:, :128, 0] = np.clip(152.0 + 48.0 * swirl, 0, 255)
    atlas[:, :128, 1] = np.clip(136.0 + 42.0 * swirl, 0, 255)
    atlas[:, :128, 2] = np.clip(162.0 + 48.0 * swirl, 0, 255)
    atlas[:, :128, 3] = np.clip(smoke_d * 238.0, 0, 255)

    # Right 128x128: white-cyan upward water splash plume
    sp_d = np.zeros((128, 128), dtype=np.float32)
    droplets = [
        (64, 86, 34, 18, 0.92),  # foam base ring
        (64, 62, 22, 34, 0.95),  # central plume
        (46, 56, 13, 24, 0.80),  # left spray
        (82, 56, 13, 24, 0.80),  # right spray
        (34, 42, 7, 10, 0.72),   # outer left drop
        (94, 42, 7, 10, 0.72),   # outer right drop
        (56, 30, 8, 12, 0.75),   # top left drop
        (74, 28, 8, 12, 0.75),   # top right drop
    ]
    for px, py, rx, ry, wt in droplets:
        r = np.sqrt(((xx - px) / rx) ** 2 + ((yy - py) / ry) ** 2)
        val = np.clip(1.0 - r * r, 0.0, 1.0) ** 1.4
        sp_d = np.maximum(sp_d, val * wt)
    atlas[:, 128:, 0] = np.clip(192.0 + 62.0 * sp_d, 0, 255)
    atlas[:, 128:, 1] = np.clip(232.0 + 23.0 * sp_d, 0, 255)
    atlas[:, 128:, 2] = 255.0
    atlas[:, 128:, 3] = np.clip(sp_d * 235.0, 0, 255)

    return _png_bytes(np.clip(atlas, 0, 255).astype(np.uint8))


def _render_sm00_rug_patch() -> bytes:
    """Sample the clean carpet and the two occluding walls of the study."""
    mcache = qse.MapCache(JP_PACK)
    bg0, _ = mcache.get(MAP_298201_CPK, 0)
    # Clean red rug area just below the open book (world x=518..582, y=734..798)
    patch_bgr = bg0[734:798, 518:582].copy()
    patch_rgb = patch_bgr[:, :, ::-1]
    # Feather edges by 4px for seamless blending onto sm00
    yy, xx = np.mgrid[0:64, 0:64].astype(np.float32)
    edge = np.minimum(np.minimum(xx, 63.0 - xx), np.minimum(yy, 63.0 - yy))
    alpha = np.clip(edge / 4.0, 0.0, 1.0) * 255.0
    rgba = np.concatenate([patch_rgb.astype(np.float32), alpha[:, :, None]], axis=2)
    w, h = DOOR_SIZE
    sheet = np.zeros((64 + h, w, 4), dtype=np.uint8)
    sheet[:64, :64] = np.clip(rgba, 0, 255).astype(np.uint8)
    sheet[:RUG_INSET, :64, 3] = 0
    sheet[64:] = study_door()
    return _png_bytes(sheet)


def _render_sm07_lake_patch() -> bytes:
    """Sample clean dark-indigo lake water from approved 29820100.cpk sm07 to hide baked Water Spirit before t=622s in 202."""
    mcache = qse.MapCache(JP_PACK)
    bg7, _ = mcache.get(MAP_298201_CPK, 7)
    # Clean dark-indigo water right beside Water Spirit (x=622..730, y=450..590; avoids left sunbeam!)
    src = bg7[450:590, 622:730][:, ::-1].copy()  # 140x108
    tiled = cv2.resize(src, (184, 160), interpolation=cv2.INTER_CUBIC)
    tiled = cv2.GaussianBlur(tiled, (5, 5), 0)
    rgb = tiled[:, :, ::-1].astype(np.float32)
    yy, xx = np.mgrid[0:160, 0:184].astype(np.float32)
    ex = (xx - 92.0) / 86.0
    ey = (yy - 80.0) / 74.0
    r = np.sqrt(ex * ex + ey * ey)
    alpha = np.clip((1.05 - r) / 0.20, 0.0, 1.0) * 255.0
    rgba = np.concatenate([rgb, alpha[:, :, None]], axis=2)
    return _png_bytes(np.clip(rgba, 0, 255).astype(np.uint8))


def build_custom_assets() -> dict[str, bytes]:
    """Deterministically build all 6 c806p1_*.png assets from genuine JP CPKs + serif title."""
    # Pose atlas: 464x232 = 4x2 grid of 116x116 cells
    atlas = np.zeros((232, 464, 4), dtype=np.uint8)

    im_mom, im_dau = study_seats(_extract_jp_cpk_png)
    im_med = _extract_jp_cpk_png("3219010301.cpk", "npc100012701.png")
    im_mag = _extract_jp_cpk_png("3219010301.cpk", "npc100015901.png")

    # Row 0: Mother sit, Daughter sit, Mediena eyes-closed, Mediena eyes-open
    atlas[0:116, 0:116] = _place_crop_in_116(im_mom)
    atlas[0:116, 116:232] = _place_crop_in_116(im_dau)
    atlas[0:116, 232:348] = _place_crop_in_116(im_med.crop((58, 0, 116, 58)))
    atlas[0:116, 348:464] = _place_crop_in_116(im_med.crop((0, 0, 58, 58)))

    # Row 1: Elephim harp (unit7 100017105 idle[0]), Magna staff up, Magna sit up, White cushion
    atlas[116:232, 0:116] = _render_unit7_frame("100017105", "idle", 0)
    atlas[116:232, 116:232] = _place_crop_in_116(im_mag.crop((0, 0, 116, 58)))
    atlas[116:232, 232:348] = _place_crop_in_116(im_mag.crop((116, 0, 174, 58)))
    atlas[116:160, 348:412] = study_cushion()

    # Water Spirit: genuine monster2.cpk/monster_anime_2080310.png frame 0 (185x155) -> exact 148x124
    im_ws = _extract_jp_cpk_png("monster2.cpk", "monster_anime_2080310.png")
    ws_crop = im_ws.crop((15, 15, 200, 170)).resize((148, 124), Image.LANCZOS)

    return {
        FN_TITLE: render_title_806_ko_bytes("신비한 숲의 사자"),
        FN_POSE: _png_bytes(atlas),
        FN_WS: _png_bytes(np.array(ws_crop, dtype=np.uint8)),
        FN_FX: _render_fx_atlas(),
        FN_RUG: _render_sm00_rug_patch(),
        FN_LAKE: _render_sm07_lake_patch(),
    }


# ---------------------------------------------------------------------------
# Multi-chunk document merger (supports 1..N chained submaps via move_map)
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
        add_ambience(mid, director["pages"][0]["script"])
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
# Scene 1: 398060101 — 어느 사자의 이야기 (sm00 -> sm01 -> sm02 -> sm03 -> sm04 -> sm05, 19 dlgs)
# ---------------------------------------------------------------------------

def build_398060101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_TITLE},
        {"id": 2, "name": FN_POSE},
        {"id": 3, "name": FN_RUG},
    ]

    # Chunk 1: sm00 (mansion_study_room), Mother & Daughter d1..d11 + event_title, BGM 400201
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (550, 594)},
        "bgm": BGM_VILLAGE,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            # Red rug patch hides baked open book until Mother & Daughter sit down at t=61s
            _obj("rug_cover", 200001, 3, (518, 658), (64, 64), (0, 0), visible=True, layer=2, scale=100),
            # Two white sitting cushions on the red rug (world centers (498,642) and (591,639))
            _obj("cush_l", 200002, 2, (466, 620), (64, 44), POSE_CUSHION, visible=True, layer=1, scale=100),
            _obj("cush_r", 200003, 2, (559, 617), (64, 44), POSE_CUSHION, visible=True, layer=1, scale=100),
            # Walk above the book (map layer 1) and its cover (event layer 2).
            # At equal depth the rug cuts through Mother during lines 2..9.
            _npc("mother", 200004, NPC_MOTHER, _p58(760, 560), "left", visible=True, layer=3),
            _npc("daughter", 200005, NPC_DAUGHTER, _p58(546, 842), "up", visible=False, layer=3),
            # Sitting poses (genuine JP CPK npc200101111 & npc200101501)
            _obj("mother_sit", 200006, 2, (522, 566), (58, 58), POSE_MOTHER_SIT, visible=False),
            _obj("daughter_sit", 200007, 2, (464, 566), (58, 58), POSE_DAUGHTER_SIT, visible=False),
            # The entire sprite (world y=1017..1091) starts behind the south wall.
            _npc("daughter_in", 200008, NPC_DAUGHTER, _p58(546, 1045), "up", layer=1),
            _obj("door", 200009, 3, DOOR_POS, DOOR_SIZE, (0, 64), layer=2, scale=100),
        ],
        "steps": [
            # JP 5.95..7.55 holds on the upstairs wall until Mother has turned.
            {"move": "mother", "to_pos": _p58(548, 560), "speed": 20},
            {"move": "mother", "to_pos": _p58(548, 480), "speed": 20},
            {"dir": "mother", "facing": "down", "sync": True},
            # JP 8.25..9.5: pass behind the lintel before opening the text box.
            {"parallel": [
                {"camera": {"to_pos": (550, 720), "speed": 8}},
                {"move": "daughter_in", "to_pos": _p58(546, 842), "speed": 13},
            ]},
            {"swap_pose": ("daughter_in", "daughter"), "sync": False},
            {"letterbox": True},
            {"parallel": [
                {"camera": {"to_pos": (550, 798), "speed": 8}},
                {"move": "daughter", "to_pos": _p58(546, 788), "speed": 13},
            ]},
            {"dir": "daughter", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210001"),
            # Mother walks down between the cushions to meet Daughter
            {"move": "mother", "to_pos": _p58(549, 710), "speed": 18},
            {"dir": "mother", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            # Emote: Mother sweat (25.5s)
            {"emote": "mother", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210004"),
            # Emote: Daughter note (33.8s)
            {"emote": "daughter", "kind": "note", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210005"),
            {"wait": 8},
            # Daughter hops eagerly closer
            {"move": "daughter", "to_pos": _p58(546, 756), "speed": 16},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 10},
            # Daughter & Mother move to cushions, sit down facing each other, and open storybook!
            {"parallel": [
                {"move": "daughter", "to_pos": _p58(512, 638), "speed": 18},
                {"move": "mother", "to_pos": _p58(580, 632), "speed": 18},
            ]},
            {"parallel": [
                {"hide": "daughter"},
                {"show": "daughter_sit"},
                {"hide": "mother"},
                {"show": "mother_sit"},
                {"hide": "rug_cover"},
            ]},
            {"wait": 18},
            _say(dm, "210010"),
            # Episode Title Banner '신비한 숲의 사자' (71.5..75s)
            {"letterbox": False},
            {"wait": 20},
            {"event_title": FN_TITLE, "frames": 150},
            {"wait": 30},
            {"letterbox": True},
            _say(dm, "210011"),
            {"wait": 20},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            _move_map_cmd(1, 9, 13, ebc.DIR_LEFT),
        ],
    }

    # Chunk 2: sm01 (academy_courtyard_street), Leopold enters from right -> pauses center d12..d14 -> exits left
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 13),
        "start_dir": "left",
        "camera": {"pos": (550, 798)},
        "bgm": BGM_GRASS1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("leo_h", 200021, NPC_LEO_HUMAN, _p58x116(880, 812), "left", size=(58, 116)),
        ],
        "steps": [
            {"move": "leo_h", "to_pos": _p58x116(550, 810), "speed": 30},
            {"wait": 6},
            _say(dm, "210012"),
            {"dir": "leo_h", "facing": "down", "sync": True},
            {"wait": 6},
            _say(dm, "210013"),
            {"wait": 6},
            _say(dm, "210014"),
            {"wait": 6},
            {"move": "leo_h", "to_pos": _p58x116(180, 812), "speed": 34},
            {"hide": "leo_h"},
            {"wait": 6},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            {"letterbox": False},
            _move_map_cmd(2, 9, 13, ebc.DIR_UP),
        ],
    }

    # Chunk 3: sm02 (mountain_stair_trail), Leopold climbs UP stairs while d15 plays
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (550, 798)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("leo_h", 200031, NPC_LEO_HUMAN, _p58x116(516, 895), "up", size=(58, 116)),
        ],
        "steps": [
            {"parallel": [
                {"move": "leo_h", "to_pos": _p58x116(516, 200), "speed": 26},
                _say(dm, "210015"),
            ]},
            {"wait": 6},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            {"letterbox": False},
            _move_map_cmd(3, 9, 13, ebc.DIR_RIGHT),
        ],
    }

    # Chunk 4: sm03 (canyon_suspension_bridge), Leopold crosses bridge LEFT->RIGHT while d16 plays
    p4 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 13),
        "start_dir": "right",
        "camera": {"pos": (550, 798)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("leo_h", 200041, NPC_LEO_HUMAN, _p58x116(240, 762), "right", size=(58, 116)),
        ],
        "steps": [
            {"parallel": [
                {"move": "leo_h", "to_pos": _p58x116(920, 762), "speed": 28},
                _say(dm, "210016"),
            ]},
            {"hide": "leo_h"},
            {"wait": 6},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            {"letterbox": False},
            _move_map_cmd(4, 9, 13, ebc.DIR_UP),
        ],
    }

    # Chunk 5: sm04 (forest_entry_trail), Leopold walks UP sunlit trail while d17 plays
    p5 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (550, 798)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("leo_h", 200051, NPC_LEO_HUMAN, _p58x116(546, 895), "up", size=(58, 116)),
        ],
        "steps": [
            {"parallel": [
                {"move": "leo_h", "to_pos": _p58x116(546, 200), "speed": 26},
                _say(dm, "210017"),
            ]},
            {"wait": 6},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            {"letterbox": False},
            _move_map_cmd(5, 9, 13, ebc.DIR_UP),
        ],
    }

    # Chunk 6: sm05 (dark_purple_stream_woods), Leopold enters dark woods, d18..d19, end_scene
    p6 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (550, 798)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("leo_h", 200061, NPC_LEO_HUMAN, _p58x116(544, 920), "up", size=(58, 116)),
        ],
        "steps": [
            {"move": "leo_h", "to_pos": _p58x116(542, 773), "speed": 16},
            {"dir": "leo_h", "facing": "up", "sync": True},
            {"wait": 14},
            _say(dm, "210018"),
            {"wait": 12},
            _say(dm, "210019"),
            {"wait": 30},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200020, "strip_end_scene": True},
            {"spec": p3, "director_eid": 200030, "strip_end_scene": True},
            {"spec": p4, "director_eid": 200040, "strip_end_scene": True},
            {"spec": p5, "director_eid": 200050, "strip_end_scene": True},
            {"spec": p6, "director_eid": 200060, "strip_end_scene": False},
        ],
        extra_res,
        {FN_TITLE: assets[FN_TITLE], FN_POSE: assets[FN_POSE], FN_RUG: assets[FN_RUG]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 2: 398060102 — 아름다운 대마도사 (sm06, 20 dlgs, BGM 400322)
# ---------------------------------------------------------------------------

def build_398060102(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_POSE},
        {"id": 2, "name": FN_FX},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (550, 798)},
        "bgm": BGM_GHOSTSHIP,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("med", 200001, NPC_MEDIENA, _p58(544, 535), "down", visible=False),
            _obj("med_closed", 200002, 1, _p116(544, 535), (116, 116), POSE_MED_CLOSED, visible=True),
            _obj("med_open", 200003, 1, _p116(544, 535), (116, 116), POSE_MED_OPEN, visible=False),
            _npc("leo_h", 200004, NPC_LEO_HUMAN, _p58x116(542, 920), "up", size=(58, 116)),
            _npc("leo_t", 200005, NPC_LEO_TOAD, _p_toad(546, 706), "up", visible=False),
        ],
        "steps": [
            # Leopold enters clearing from bottom -> sees Mediena -> exclamation (!) emote
            {"move": "leo_h", "to_pos": _p58x116(540, 822), "speed": 18},
            {"dir": "leo_h", "facing": "up", "sync": True},
            {"emote": "leo_h", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -14},
            {"wait": 16},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            # Leopold steps up closer to address Mediena
            {"move": "leo_h", "to_pos": _p58x116(538, 786), "speed": 18},
            {"wait": 6},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            # Mediena briefly opens eyes, responds distractedly
            {"swap_pose": ("med_closed", "med_open")},
            _say(dm, "210008"),
            {"swap_pose": ("med_open", "med_closed")},
            {"move": "leo_h", "to_pos": _p58x116(534, 740), "speed": 18},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            # Emotes: Mediena silence (...) at 247.6s -> Leopold silence (...) at 250.6s
            {"emote": "med_closed", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            {"emote": "leo_h", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -14},
            {"wait": 45},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            {"dir": "leo_h", "facing": "left", "sync": True},
            _say(dm, "210015"),
            # Leopold turns back up and steps even closer eagerly -> Mediena annoyed gloom emote (286.5s)
            {"dir": "leo_h", "facing": "up", "sync": True},
            {"move": "leo_h", "to_pos": _p58x116(538, 676), "speed": 20},
            _say(dm, "210016"),
            {"swap_pose": ("med_closed", "med_open")},
            {"emote": "med_open", "kind": "gloom", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            # Mediena casts Toad magic -> smoke cloud transforms Human Leopold into Toad Leopold!
            {"swap_pose": ("med_open", "med")},
            # JP 295.14 / 296.61: the casting cue and smoke are separate.
            {"system_se": 40},
            *black_magic(545, 579),
            {"wait": 90},
            {"se": 108},
            # JP 296.5..300: the target changes while obscured. The next
            # dialogue begins as the smoke is still rising.
            transform_smoke(548, 700),
            {"wait": 66},
            {"swap_pose": ("leo_h", "leo_t")},
            {"wait": 45},
            _say(dm, "210019"),
            # Mediena turns right and walks off-screen RIGHT (305..307s)
            {"move": "med", "to_pos": _p58(940, 535), "speed": 24},
            {"hide": "med"},
            {"dir": "leo_t", "facing": "right", "sync": True},
            {"wait": 18},
            {"dir": "leo_t", "facing": "down", "sync": True},
            # Emote: Toad Leopold question (?) at 310s
            {"emote": "leo_t", "kind": "question", "frames": 55, "offset_x": 0, "offset_y": -4},
            {"wait": 36},
            _say(dm, "210020"),
            {"wait": 36},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_FX: assets[FN_FX]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 3: 398060201 — 외톨이 요정 (sm07 lower clearing, 20 dlgs, BGM 400303)
# ---------------------------------------------------------------------------

def build_398060201(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 28),
        "start_dir": "down",
        "camera": {"pos": (550, 1684)},
        "bgm": BGM_CAVE1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("leo_t", 200001, NPC_LEO_TOAD, _p_toad(546, 1584), "down"),
            _npc("mim", 200002, NPC_MIM, _p58(920, 1576, 145), "left", visible=False, scale=145),
        ],
        "steps": [
            {"wait": 24},
            _say(dm, "210001"),
            # Toad Leopold hops left and back in dismay (327..331s)
            {"move": "leo_t", "to_pos": _p_toad(467, 1572), "speed": 22},
            {"wait": 12},
            {"move": "leo_t", "to_pos": _p_toad(546, 1584), "speed": 22},
            {"dir": "leo_t", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            # Mim flies in from right (351..355s)
            {"show": "mim"},
            {"move": "mim", "to_pos": _p58(646, 1576, 145), "speed": 22},
            {"dir": "mim", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            # Leopold turns right toward Mim
            {"dir": "leo_t", "facing": "right", "sync": True},
            {"wait": 6},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            # Mim flies slightly closer (386s)
            {"move": "mim", "to_pos": _p58(617, 1576, 145), "speed": 14},
            _say(dm, "210011"),
            # JP 390.5..424.5: the shadow stays put. Only her facing
            # changes, even when the wings flip to the other side.
            {"dir": "mim", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210012"),
            {"emote": "mim", "kind": "anger", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210013"),
            {"dir": "mim", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210014"),
            {"emote": "mim", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            {"dir": "mim", "facing": "right", "sync": True},
            _say(dm, "210015"),
            # Emote: Toad Leopold silence (...) at 412.4s
            {"emote": "leo_t", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -4},
            {"wait": 36},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            {"dir": "mim", "facing": "left", "sync": True},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 36},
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
# Scene 4: 398060202 — 정령의 샘 (sm07 pan UP to lake, 13 dlgs, BGM 400305; EN ref)
# ---------------------------------------------------------------------------

def build_398060202(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_WS},
        {"id": 2, "name": FN_FX},
        {"id": 3, "name": FN_LAKE},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 25),
        "start_dir": "up",
        "camera": {"pos": (560, 1320)},
        "bgm": BGM_GRASS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": False,
        "actors": [
            # The left side of the patch includes a lily. Mirror the clear side
            # around x=550 so the feathered edges cover all four idle silhouettes.
            _obj("lake_l", 200005, 3, (430, 417), (96, 160), (88, 0), layer=1, scale=125, revers=1),
            _obj("lake_r", 200006, 3, (550, 417), (96, 160), (88, 0), layer=1, scale=125),
            _npc("mim", 200001, NPC_MIM, _p58(510, 1290, 145), "up", scale=145),
            _npc("leo_t", 200002, NPC_LEO_TOAD, _p_toad(578, 1310), "up"),
            # Only the entrance travels. Its last pose coincides with the field idle.
            _obj("wspirit_in", 200003, 1, (476, 278), (148, 124), (0, 0), visible=True, layer=2, scale=100),
            # Water splash overlay for Leopold's heroic dive into lake
            _obj("splash", 200004, 2, (515, 540), (128, 128), (128, 0), visible=False, layer=3, scale=100),
        ],
        "steps": [
            # The camera reaches the spring before the two travellers clear the canopy.
            {"camera": {"to_pos": (560, 798), "speed": 20}},
            {"parallel": [
                {"move": "mim", "to_pos": _p58(510, 792, 145), "speed": 20},
                {"move": "leo_t", "to_pos": _p_toad(578, 813), "speed": 20},
            ]},
            {"parallel": [
                {"dir": "mim", "facing": "up"},
                {"dir": "leo_t", "facing": "up"},
            ]},
            # EN 604..609 keeps the lower canopy in view during the pan.
            {"letterbox": True},
            {"wait": 14},
            _say(dm, "210001"),
            # Emerge from behind the north bank (EN 622..625s), then hand the
            # same position over to the four-frame idle as the second line opens.
            {"wait": 16},
            {"move": "wspirit_in", "to_pos": (476, 455), "speed": 9, "animate": False, "face_dir": False},
            {"parallel": [
                _say(dm, "210002"),
                {"hide": "wspirit_in"},
                {"hide": "lake_l"},
                {"hide": "lake_r"},
            ]},
            {"wait": 8},
            # Mim flies up slightly closer to address Water Spirit
            {"move": "mim", "to_pos": _p58(510, 768, 145), "speed": 14},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 6},
            # Mim recoils slightly in shock at "호수 바닥에 있어"
            {"move": "mim", "to_pos": _p58(510, 784, 145), "speed": 18},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            # Leopold hops forward slightly, declares he'll rescue Tim -> leaps into the lake with splash!
            {"move": "leo_t", "to_pos": _p_toad(578, 786), "speed": 18},
            _say(dm, "210013"),
            {"wait": 8},
            {"move": "leo_t", "to_pos": _p_toad(578, 610), "speed": 36},
            {"se": 41},
            {"parallel": [
                {"hide": "leo_t"},
                {"show": "splash"},
            ]},
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_WS: assets[FN_WS], FN_FX: assets[FN_FX], FN_LAKE: assets[FN_LAKE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 398060203 — 요정의 인도 (sm07 Spirit Spring, 21 dlgs, BGM 400212)
# ---------------------------------------------------------------------------

def build_398060203(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_WS},
        {"id": 2, "name": FN_FX},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (559, 798)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            # The spring's idle animation remains visible for this entire visit.
            _npc("mim", 200002, NPC_MIM, _p58(508, 784, 145), "up", scale=145),
            _npc("tim", 200003, NPC_TIM, _p58(568, 590, 145), "down", visible=False, scale=145),
            _npc("leo_t", 200004, NPC_LEO_TOAD, _p_toad(574, 590), "down", visible=False),
            _obj("splash", 200005, 2, (510, 520), (128, 128), (128, 0), visible=False, layer=3, scale=100),
        ],
        "steps": [
            {"wait": 18},
            # Splash! Tim pops out of the lake onto upper shore -> Mim exclamation (!) emote (507.5s)!
            # JP 506.20 / 507.22: the bubbling precedes the splash.
            {"se": 83},
            {"fade": "out", "rgb": (200, 240, 255), "speed": 24, "layer": 3, "hold": 4},
            {"show": "splash"},
            {"fade": "in", "rgb": (200, 240, 255), "speed": 24, "layer": 3, "hold": 6},
            {"wait": 12},
            {"se": 41},
            {"parallel": [
                {"hide": "splash"},
                {"show": "tim"},
                {"move": "tim", "to_pos": _p58(568, 650, 145), "speed": 28},
                {"emote": "mim", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 10},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            # Tim flies down next to Mim (518s)
            {"move": "tim", "to_pos": _p58(580, 762, 145), "speed": 22},
            {"dir": "tim", "facing": "left", "sync": True},
            {"dir": "mim", "facing": "right", "sync": True},
            {"wait": 6},
            _say(dm, "210003"),
            # Splash! Toad Leopold leaps out of lake onto upper shore (524..526s)
            {"se": 83},
            {"fade": "out", "rgb": (200, 240, 255), "speed": 24, "layer": 3, "hold": 4},
            {"show": "splash"},
            {"fade": "in", "rgb": (200, 240, 255), "speed": 24, "layer": 3, "hold": 6},
            {"wait": 12},
            {"se": 41},
            {"parallel": [
                {"hide": "splash"},
                {"show": "leo_t"},
                {"move": "leo_t", "to_pos": _p_toad(574, 697), "speed": 28},
            ]},
            {"parallel": [
                {"dir": "leo_t", "facing": "down"},
                {"dir": "mim", "facing": "up"},
                {"dir": "tim", "facing": "up"},
            ]},
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            # Mim scolds Tim (they face each other!)
            {"parallel": [
                {"dir": "mim", "facing": "right"},
                {"dir": "tim", "facing": "left"},
            ]},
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
            # Mim & Tim face up to Leopold to thank him and invite him to the Fairy Queen
            {"parallel": [
                {"dir": "mim", "facing": "up"},
                {"dir": "tim", "facing": "up"},
            ]},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 10},
            # The field staging ends each path behind the southern canopy.
            {"parallel": [
                {"move": "mim", "to_pos": _p58(520, 1360, 145), "speed": 26},
                {"move": "tim", "to_pos": _p58(580, 1360, 145), "speed": 26},
                {"move": "leo_t", "to_pos": _p_toad(555, 1360), "speed": 26},
            ]},
            {"wait": 10},
            # All three are now fully occluded. Despawn with the narrator's cue.
            {"parallel": [
                _say(dm, "210020"),
                {"hide": "mim"},
                {"hide": "tim"},
                {"hide": "leo_t"},
            ]},
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 30},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_WS: assets[FN_WS], FN_FX: assets[FN_FX]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 6: 398060301 — 요정의 여왕 (sm08 fairy_queen_sanctuary, 19 dlgs, BGM 400308)
# ---------------------------------------------------------------------------

def build_398060301(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_POSE},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (550, 798)},
        "bgm": BGM_WAY1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            # Elephim starts sitting at her harp in the top flower ring (unit7 100017105 idle[0])
            _obj("ele_harp", 200001, 1, _p116(554, 392), (116, 116), POSE_ELE_HARP, visible=True),
            _npc("elephim", 200002, NPC_ELEPHIM, _p58x116(550, 398), "down", size=(58, 116), visible=False),
            _npc("tim", 200003, NPC_TIM, _p58(489, 768, 145), "up", scale=145),
            _npc("mim", 200004, NPC_MIM, _p58(603, 777, 145), "up", scale=145),
            _npc("leo_t", 200005, NPC_LEO_TOAD, _p_toad(548, 820), "up"),
        ],
        "steps": [
            # Tim, Mim, and Toad Leopold enter into the sanctuary clearing
            {"parallel": [
                {"move": "tim", "to_pos": _p58(489, 684, 145), "speed": 16},
                {"move": "mim", "to_pos": _p58(603, 684, 145), "speed": 16},
                {"move": "leo_t", "to_pos": _p_toad(548, 756), "speed": 16},
            ]},
            {"wait": 10},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            # Elephim rises from her harp and walks gracefully down to greet them (645..648s)
            {"wait": 16},
            {"swap_pose": ("ele_harp", "elephim")},
            {"wait": 12},
            {"move": "elephim", "to_pos": _p58x116(550, 536), "speed": 14},
            {"dir": "elephim", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            # Toad Leopold hops up between Tim & Mim (655s)
            {"move": "leo_t", "to_pos": _p_toad(546, 684), "speed": 18},
            {"dir": "leo_t", "facing": "up", "sync": True},
            {"wait": 6},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            # Elephim turns sideways exasperated about Mediena (698s)
            {"dir": "elephim", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210013"),
            {"dir": "elephim", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            # Tim hops up/right teasingly toward Elephim & Leopold (716..725s)
            {"move": "tim", "to_pos": _p58(478, 608, 145), "speed": 18},
            {"dir": "tim", "facing": "right", "sync": True},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"dir": "mim", "facing": "left", "sync": True},
            {"wait": 6},
            _say(dm, "210019"),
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
# Scene 7: 398060302 — 문제아 (sm06, 54 dlgs, BGM 400305->400319->400305->400102)
# ---------------------------------------------------------------------------

def build_398060302(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_POSE},
        {"id": 2, "name": FN_FX},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (550, 856)},
        "bgm": BGM_GRASS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("elephim", 200001, NPC_ELEPHIM, _p58x116(500, 960), "up", size=(58, 116)),
            _npc("leo_t", 200002, NPC_LEO_TOAD, _p_toad(572, 970), "up"),
            _npc("leo_l", 200003, NPC_LEO_LION, _p58x116(572, 805), "up", size=(58, 116), visible=False),
            _npc("magna", 200004, NPC_MAGNA, _p58(180, 600), "right", visible=False),
            # The common staging pass places 200005. Leave this pose hidden:
            # in the recording Magna stays on his feet and turns in place.
            _obj("magna_sit", 200005, 1, _p116(568, 632), (116, 116), POSE_MAGNA_SIT, visible=False),
            _npc("med", 200006, NPC_MEDIENA, _p58(180, 628), "right", visible=False),
        ],
        "steps": [
            # Elephim & Toad Leopold enter dark purple clearing from bottom (769.8..771.5s)
            {"parallel": [
                {"move": "elephim", "to_pos": _p58x116(500, 811), "speed": 20},
                {"move": "leo_t", "to_pos": _p_toad(572, 825), "speed": 20},
            ]},
            {"wait": 8},
            {"dir": "elephim", "facing": "left", "sync": True},
            _say(dm, "210001"),
            {"dir": "elephim", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210002"),
            # JP 784.35..788.2: the whole L-shaped walk happens during d03.
            # Reset the hidden actor off the left edge before the narration.
            {"teleport": "magna", "to_pos": _p58(180, 600)},
            {"show": "magna"},
            {"parallel": [
                _say(dm, "210003"),
                {"move": "magna", "to_pos": _p58(539, 658), "speed": 20, "axis_order": 1},
            ]},
            {"dir": "magna", "facing": "down", "sync": True},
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
            {"wait": 8},
            _say(dm, "210010"),
            # Magna steps right-down toward Toad Leopold -> smoke transforms Toad into Lion Leopold! (823..838s)
            {"move": "magna", "to_pos": _p58(578, 744), "speed": 18},
            {"dir": "magna", "facing": "down", "sync": True},
            {"dir": "elephim", "facing": "right", "sync": True},
            {"wait": 12},
            {"parallel": [
                _say(dm, "210011"),
                {"wait": 72},
                {"system_se": 40},
                *black_magic(579, 788),
            ]},
            {"se": 83},
            transform_smoke(584, 850),
            {"parallel": [
                _say(dm, "210012"),
                {"wait": 66},
                {"swap_pose": ("leo_t", "leo_l")},
                {"wait": 126},
            ]},
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            # Magna steps back up (852s) + smile emote!
            {"move": "magna", "to_pos": _p58(575, 686), "speed": 18},
            {"dir": "magna", "facing": "down", "sync": True},
            {"dir": "elephim", "facing": "up", "sync": True},
            _say(dm, "210015"),
            {"emote": "magna", "kind": "smile", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"dir": "elephim", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            # Magna turns and walks UP trying to escape -> Elephim freezes him + panic_sweat + BGM 400319!
            {"move": "magna", "to_pos": _p58(579, 630), "speed": 20},
            {"dir": "elephim", "facing": "up", "sync": True},
            {"dir": "magna", "facing": "left", "sync": True},
            binding_light(),
            {"se": 87},
            _say(dm, "210022"),
            {"bgm_fadeout": 60},
            {"dir": "magna", "facing": "left", "sync": True},
            {"emote": "magna", "kind": "panic_sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            {"bgm": BGM_THUNDER, "fade": 20},
            _say(dm, "210023"),
            # Elephim floats/walks UP right next to Magna facing RIGHT (898..900s)
            {"move": "elephim", "to_pos": _p58x116(491, 623), "speed": 20},
            {"dir": "elephim", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210024"),
            {"wait": 8},
            _say(dm, "210025"),
            {"wait": 8},
            _say(dm, "210026"),
            {"wait": 8},
            _say(dm, "210027"),
            {"wait": 8},
            _say(dm, "210028"),
            {"wait": 8},
            _say(dm, "210029"),
            {"wait": 8},
            _say(dm, "210030"),
            # JP 929.4: the second restraint lands just before Magna gasps.
            binding_light(),
            {"se": 87},
            {"wait": 8},
            _say(dm, "210031"),
            # Mediena enters from left (937..940s) -> BGM back to 400305 + Elephim note emote (941.6s)!
            {"bgm_fadeout": 60},
            _say(dm, "210032"),
            {"show": "med"},
            {"move": "med", "to_pos": _p58(390, 628), "speed": 22},
            {"dir": "med", "facing": "right", "sync": True},
            {"dir": "elephim", "facing": "left", "sync": True},
            {"dir": "leo_l", "facing": "left", "sync": True},
            {"bgm": BGM_GRASS1, "fade": 20},
            _say(dm, "210033"),
            {"emote": "elephim", "kind": "note", "frames": 55, "offset_x": 0, "offset_y": -14},
            {"wait": 24},
            _say(dm, "210034"),
            {"wait": 8},
            _say(dm, "210035"),
            {"wait": 8},
            _say(dm, "210036"),
            {"wait": 8},
            _say(dm, "210037"),
            {"wait": 8},
            _say(dm, "210038"),
            # Elephim moves behind Magna. JP 975.25..977.25: he looks
            # down and up in turn, then faces Mediena on the left again.
            {"move": "elephim", "to_pos": _p58x116(564, 570), "speed": 18},
            {"dir": "elephim", "facing": "down", "sync": True},
            {"wait": 28},
            {"se": 27},
            restore_light(),
            {"wait": 78},
            {"dir": "leo_l", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210039"),
            {"dir": "magna", "facing": "down", "sync": True},
            {"wait": 60},
            {"dir": "magna", "facing": "up", "sync": True},
            {"wait": 60},
            {"dir": "magna", "facing": "left", "sync": True},
            _say(dm, "210040"),
            {"wait": 8},
            _say(dm, "210041"),
            # Mediena steps closer (390->450) as camera pans right (550,856 -> 580,856) matching REF t=985s!
            {"parallel": [
                {"move": "med", "to_pos": _p58(450, 626), "speed": 16},
                {"camera": {"to_pos": (580, 856), "speed": 14}},
            ]},
            {"dir": "med", "facing": "right", "sync": True},
            _say(dm, "210042"),
            {"wait": 8},
            _say(dm, "210043"),
            {"dir": "med", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210044"),
            {"wait": 8},
            _say(dm, "210045"),
            {"wait": 8},
            _say(dm, "210046"),
            {"dir": "med", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210047"),
            # BGM switches to 400102 (la102_event_gathering.acb) at d48..d54!
            {"bgm_fadeout": 60},
            {"wait": 12},
            {"bgm": BGM_GATHERING, "fade": 20},
            _say(dm, "210048"),
            {"wait": 8},
            _say(dm, "210049"),
            {"wait": 8},
            _say(dm, "210050"),
            {"wait": 8},
            _say(dm, "210051"),
            {"dir": "magna", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210052"),
            {"wait": 8},
            _say(dm, "210053"),
            # Final comic camera pan DOWN (580,856 -> 580,1030) leaving Leopold saying "……저기……."
            {"camera": {"to_pos": (580, 1030), "speed": 24}},
            {"wait": 10},
            _say(dm, "210054"),
            {"wait": 36},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_FX: assets[FN_FX]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 8: 398060401 — 해제 마법을 찾아서 (sm09, 25 dlgs, BGM 400302)
# ---------------------------------------------------------------------------

def build_398060401(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (21, 15),
        "start_dir": "left",
        "camera": {"pos": (1252, 914)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("magna", 200001, NPC_MAGNA, _p58(960, 912), "right"),
            _npc("leo_l", 200002, NPC_LEO_LION, _p58x116(920, 740), "down", size=(58, 116), visible=False),
            _npc("med", 200003, NPC_MEDIENA, _p58(567, 680), "right"),
            _npc("elephim", 200004, NPC_ELEPHIM, _p58x116(686, 716), "left", size=(58, 116)),
        ],
        "steps": [
            # Magna walks briskly right along lower dirt path, turns left to scold Leopold
            {"move": "magna", "to_pos": _p58(1278, 912), "speed": 22},
            {"dir": "magna", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            # Camera pans LEFT (1252,914 -> 1136,914) as Lion Leopold lumbers down along left dirt path
            {"show": "leo_l"},
            {"parallel": [
                {"camera": {"to_pos": (1136, 914), "speed": 16}},
                {"move": "leo_l", "to_pos": _p58x116(966, 830), "speed": 12},
            ]},
            {"move": "leo_l", "to_pos": _p58x116(1045, 912), "speed": 12},
            {"dir": "leo_l", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            # Magna walks off RIGHT, then Leopold slowly follows off RIGHT (1078..1086s)
            {"move": "magna", "to_pos": _p58(1580, 912), "speed": 24},
            {"hide": "magna"},
            {"parallel": [
                {"move": "leo_l", "to_pos": _p58x116(1580, 912), "speed": 16},
                _say(dm, "210005"),
            ]},
            {"hide": "leo_l"},
            {"wait": 6},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            # Long dramatic camera pan LEFT & UP (1136,914 -> 638,798) revealing Mediena & Elephim!
            {"camera": {"to_pos": (638, 798), "speed": 28}},
            {"wait": 12},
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
            # Mediena turns down briefly (1128s) then back right
            {"dir": "med", "facing": "down", "sync": True},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            {"dir": "med", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            # Emote: Mediena gloom (1160.6s)
            {"emote": "med", "kind": "gloom", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 8},
            _say(dm, "210022"),
            {"wait": 8},
            _say(dm, "210023"),
            {"wait": 8},
            _say(dm, "210024"),
            # Slight closing pan left (638,798 -> 552,798)
            {"camera": {"to_pos": (552, 798), "speed": 18}},
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 36},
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
# Scene 9: 398060402 — 정반대인 두 사람 (sm10 village_edge_road, 23 dlgs, BGM 400305->400302)
# ---------------------------------------------------------------------------

def build_398060402(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_POSE},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 798)},
        "bgm": BGM_GRASS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("leo_l", 200001, NPC_LEO_LION, _p58x116(519, 410), "down", size=(58, 116)),
            _npc("magna", 200002, NPC_MAGNA, _p58(605, 435), "down"),
            # Magna staff-casting pose (3219010301.cpk/npc100015901.png col 0)
            _obj("magna_staff", 200003, 1, _p116(586, 682), (116, 116), POSE_MAGNA_STAFF, visible=False),
        ],
        "steps": [
            # Both walk DOWN from the brick village outskirts into the road (1277..1282s)
            {"parallel": [
                {"move": "leo_l", "to_pos": _p58x116(519, 658), "speed": 26},
                {"move": "magna", "to_pos": _p58(605, 682), "speed": 26},
                _say(dm, "210001"),
            ]},
            {"parallel": [
                {"dir": "leo_l", "facing": "up"},
                {"dir": "magna", "facing": "up"},
            ]},
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            {"dir": "leo_l", "facing": "right", "sync": True},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            # Magna whips out his crescent staff aiming at the village! Camera shifts RIGHT (552->610), Leopold panic_sweat!
            {"swap_pose": ("magna", "magna_staff")},
            {"camera": {"to_pos": (610, 798), "speed": 22}},
            {"emote": "leo_l", "kind": "panic_sweat", "frames": 55, "offset_x": 0, "offset_y": -14},
            {"wait": 24},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 6},
            # Lion Leopold rushes in front of Magna (blocking the village!) facing DOWN (1322..1325s)
            {"move": "leo_l", "to_pos": _p58x116(606, 540), "speed": 30},
            {"dir": "leo_l", "facing": "down", "sync": True},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            # JP 1334.75: the same half step as in the 0701 flashback.
            {"move": "leo_l", "to_pos": (550, 452), "speed": 12},
            _say(dm, "210012"),
            # Magna lowers staff and steps up to confront Leopold (1338..1354s)
            {"teleport": "magna", "to_pos": _p58(606, 682)},
            {"swap_pose": ("magna_staff", "magna")},
            {"dir": "magna", "facing": "up", "sync": True},
            {"move": "magna", "to_pos": _p58(606, 640), "speed": 14},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            # Back away facing Magna during his two staged advances.
            {"move": "leo_l", "to_pos": (550, 423), "speed": 12, "face_dir": False, "sync": False},
            _say(dm, "210015"),
            {"wait": 8},
            {"move": "leo_l", "to_pos": (551, 394), "speed": 12, "face_dir": False, "sync": False},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            # Magna storms off DOWN off-screen (dy>=500 -> y=1380) -> BGM fades to 400302
            {"bgm_fadeout": 60},
            {"move": "magna", "to_pos": _p58(606, 1380), "speed": 30},
            {"hide": "magna"},
            {"wait": 16},
            {"bgm": BGM_FOREST1, "fade": 20},
            _say(dm, "210022"),
            {"wait": 8},
            # Leopold follows slowly DOWN off-screen (dy>=500 -> y=1440) while closing narration plays
            {"parallel": [
                {"move": "leo_l", "to_pos": _p58x116(606, 1440), "speed": 22},
                _say(dm, "210023"),
            ]},
            {"hide": "leo_l"},
            {"wait": 30},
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

    cf = gate1.CpkFile(cpk_path)
    toc_ids = [e.id for e in cf.entries]
    if len(toc_ids) != len(set(toc_ids)):
        raise RuntimeError(f"{cpk_path.name}: duplicate TOC IDs {toc_ids}")

    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    for pfn in expected_pngs:
        if not pfn.startswith("c806p1_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates prefix/length rule: {pfn!r}")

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
        "itoc_bijection": True,
        "transition_flags": 0,
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_CPKS_DIR, help=f"Output directory (default: {OUT_CPKS_DIR})")
    args = ap.parse_args()

    scenes_by_id = load_part1_dialogues()
    assets = build_custom_assets()
    sub_298201 = [(i, w, event_height(i, h)) for i, w, h in ebc.load_submaps_from_map_cpk(MAP_298201_CPK)]

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398060101", build_398060101(scenes_by_id["398060101"], assets), TEMPLATE_6FILE, [FN_TITLE, FN_POSE, FN_RUG], [0, 1, 2, 3, 4, 5]),
        ("398060102", build_398060102(scenes_by_id["398060102"], assets), TEMPLATE_5FILE, [FN_POSE, FN_FX], [6]),
        ("398060201", build_398060201(scenes_by_id["398060201"]), TEMPLATE_3FILE, [], [7]),
        ("398060202", build_398060202(scenes_by_id["398060202"], assets), TEMPLATE_6FILE, [FN_WS, FN_FX, FN_LAKE], [7]),
        ("398060203", build_398060203(scenes_by_id["398060203"], assets), TEMPLATE_5FILE, [FN_WS, FN_FX], [7]),
        ("398060301", build_398060301(scenes_by_id["398060301"], assets), TEMPLATE_4FILE, [FN_POSE], [8]),
        ("398060302", build_398060302(scenes_by_id["398060302"], assets), TEMPLATE_5FILE, [FN_POSE, FN_FX], [6]),
        ("398060401", build_398060401(scenes_by_id["398060401"]), TEMPLATE_3FILE, [], [9]),
        ("398060402", build_398060402(scenes_by_id["398060402"], assets), TEMPLATE_4FILE, [FN_POSE], [10]),
    ]

    total_rows = 0
    expected_total = 0
    reports = []
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_298201, active_mids, scenes_by_id[stem]["dialogue"])
        reports.append(rep)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != 214 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 214)")
    print(f"\nALL 9 AREA-806 PART 1 CPKs VERIFIED ({total_rows}/214 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, 0 transition flags).")


if __name__ == "__main__":
    main()
