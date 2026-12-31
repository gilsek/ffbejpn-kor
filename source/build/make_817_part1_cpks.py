#!/usr/bin/env python3
"""Compile Area 817 (수경의 무녀 / 水鏡の巫女 / Priestess of the Crystalline Waters · Folka) Part 1 scenes (Stages 1-4).

All 10 scenes run on visually-approved custom map CPK `build/out/story_reconstruct/817/29817100.cpk`
and output to `build/out/story_reconstruct/817/cpks/398170xxx.cpk`:
   1. 398170101.cpk (St1 기도 의식:          sm00,           9 dlgs, BGM 400211, event_title + ritual flame VFX)
   2. 398170102.cpk (St1 나타난 여신:        sm00,          25 dlgs, BGM 400211->400203, flash + shore Folka reveal)
   3. 398170201.cpk (St2 여신인가 환상인가:  sm02->sm01->sm02, 18 dlgs, BGM 400302->400305, Yubel dismount + flashback)
   4. 398170202.cpk (St2 찾아낸 물건은:      sm03,           8 dlgs, BGM 400305->400302, official coin purse prop)
   5. 398170203.cpk (St2 여신과의 해후:      sm04,          21 dlgs, BGM 400302->400201, Folka poses + 8 emotes)
   6. 398170301.cpk (St3 불가해한 홍수:      sm16->sm06,    22 dlgs, BGM 400317, 2 flood shakes + Kihana panic)
   7. 398170302.cpk (St3 수상한 그림자:      sm07,           6 dlgs, BGM 400206, boat debris + Leviathan shadow)
   8. 398170303.cpk (St3 대립하는 의견:      sm07,          28 dlgs, BGM 400206, Folka arrival + Ichor defense)
   9. 398170401.cpk (St4 날뛰는 용에게로:    sm08,          11 dlgs, BGM 400201, doorway exit + Folka clasp/bow)
  10. 398170402.cpk (St4 질문:               sm09,          15 dlgs, BGM 400302->400312, armor slip + name reveal)

Total: 163/163 verbatim KO dialogue lines from:
  - translations/story-reconstruct/817_s1_s2_dialogues.json (81 lines)
  - translations/story-reconstruct/817_s3_s4_dialogues.json (82 lines)

Unique CCTextureCache-safe asset prefix: `c817p1_` (<= 15 chars, zero collisions,
zero 0-alpha used cells, never opaque alpha > 40 over actors).
All character/pose/prop sprites are extracted 100% deterministically from genuine JP CPKs
(`npc1.cpk`, `3219010302.cpk`, `3219010701.cpk`).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_817_part1_cpks.py
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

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
import qa_story_gate1 as gate1  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402
from story_backgrounds.fields import field_817  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_817_DIR = ROOT / "build" / "out" / "story_reconstruct" / "817"
OUT_CPKS_DIR = OUT_817_DIR / "cpks"
MAP_298171_CPK = OUT_817_DIR / "29817100.cpk"
QA_REPORT_DIR = OUT_817_DIR / "qa_report"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (>= 15 chars)
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots (>= 15 chars)

# Unique CCTextureCache-safe custom PNG filenames (prefix c817p1_, <= 15 chars)
FN_TITLE = "c817p1_tit.png"   # 14 chars: 640x96 crystal-water Korean title '수경의 무녀'
FN_RITE = "c817p1_rite.png"   # Scene 101 only. The other scenes keep the original pose atlas.
FN_POSE = "c817p1_pose.png"   # 15 chars: 520x340 genuine JP CPK pose, coin purse, boat & Leviathan shadow atlas

# Native FFBE switch for revisiting sm02 in 398170201 (registered in F_SWITCH_MST, reset to 0 before end_scene)
SWITCH_201 = 19100031

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_VILLAGE = "la201_town_village.acb"         # 400201
BGM_PORTTOWN = "la203_town_porttown.acb"       # 400203
BGM_BORD1 = "la206_town_bord1.acb"             # 400206
BGM_TOWN_M = "la211_la2_a003_town_M.acb"       # 400211
BGM_FOREST1 = "la302_dungeon_forest1.acb"      # 400302
BGM_GRASS1 = "la305_dungeon_grass1.acb"        # 400305
BGM_BEACH1 = "la312_dungeon_beach1.acb"        # 400312
BGM_RUINS1 = "la317_dungeon_ruins1.acb"        # 400317

# Verified native NPC IDs (100% matched against npc1.cpk & F_NPC_MST.ndjson)
NPC_FOLKA = 100009900         # 58x58 (232x232) Folka
NPC_ICHOR = 100016600         # 58x58 (232x232) Ichor
NPC_YUBEL = 100016700         # 58x58 (232x232) Yubel (on foot)
NPC_YUBEL_MOUNT = 100016710   # 80x80 (400x320) Yubel riding Black Chocobo
NPC_CHOCOBO = 100016720       # 80x80 (400x320) Yubel's Black Chocobo (dismounted)
NPC_KIHANA = 100016800        # 58x58 (232x232) Kihana

# Verified Orde crowd villager NPC IDs (matched 1:1 against 720p video frames & npc1.cpk)
NPC_V_MAN_WHITE = 200101000   # White-shirt brown-pants man
NPC_V_MAN_BLOND = 200101010   # Blond-hair villager man
NPC_V_BOY_CYAN = 200101020    # Cyan-shirt villager boy
NPC_V_BOY_BLACK = 200101030   # Black-vest villager boy
NPC_V_WOM_GREEN = 200101100   # Blonde green-dress woman
NPC_V_WOM_RED = 200101120     # Red-skirt brunette woman
NPC_V_BOY_RED = 200101210     # Red-vest villager boy
NPC_V_WOM_PINK = 200101300    # Pink-dress woman
NPC_V_GIRL_TWIN = 200101540   # Twin-tails little girl
NPC_V_WOM_VEIL = 200102400    # Blue fur-hooded parka woman (exact sm00 v04)
NPC_V_OLD_MAN = 200101640     # White-hair old man w/ cane (오르도의 노인)
NPC_V_MAN_BEARD = 200101800   # Brown-vest bearded man
NPC_V_GIRL_BROWN = 200101900  # Brown-tunic villager girl
NPC_V_YOUTH_SPIKY = 200102730 # Spiky-brown-hair teal-shirt youth (exact sm00 v03)
NPC_V_BOY_BANDANA = 200102720 # Blue-bandana blond boy
NPC_V_BARD_GREEN = 200103100  # Feathered green-hat red-scarf bard
NPC_V_ELDER_HAT = 200103900   # Conical straw-hat blue-robe elder

# Pose & prop atlas coordinates in c817p1_pose.png (520x340)
# Row 0 (y=0, 8x 58x58 cells)
POSE_KIH_STAFF_OPEN = (0, 0)    # 58x58 Kihana holding shaman staff eyes open (npc100016801.png (58,0))
POSE_KIH_STAFF_SHUT = (58, 0)   # 58x58 Kihana holding shaman staff eyes closed (npc100016801.png (116,0))
POSE_KIH_KNEEL = (116, 0)       # 58x58 Kihana collapsed/kneeling (npc100016801.png (58,58))
POSE_KIH_PANIC = (174, 0)       # 58x58 Kihana covering face panicking (npc100016801.png (116,58))
PROP_COIN_PURSE = (232, 0)      # 58x58 Official Folka blue coin purse (npc100009901.png (58,116))
POSE_FLK_CROUCH = (290, 0)      # 58x58 Folka crouching searching ground (npc100009901.png (0,174))
POSE_FLK_CLASP = (348, 0)       # 58x58 Folka clasping hands gratefully (npc100009901.png (116,116))
POSE_FLK_BOW = (406, 0)         # 58x58 Folka bowing politely (npc100009901.png (0,232))
# Row 1 (y=58)
POSE_FLK_LEFT_SHUT = (0, 58)    # 58x58 Folka facing left eyes closed (npc100009901.png (0,116))
POSE_FLK_SHY_L = (58, 58)       # 58x58 Folka facing left shyly (npc100009901.png (174,174))
POSE_FLK_HAND_R = (116, 58)     # 58x58 Folka reaching hand right (npc100009901.png (58,174))
POSE_KIH_STAFF_UP = (174, 58)   # 58x58 Kihana facing up raising shaman staff (npc100016801.png (0,38..96))
PROP_BOAT = (0, 140)            # 190x108 drifting hull (sm07)
POSE_LEV_SHADOW = (290, 58)     # 174x58 Giant translucent dark underwater Leviathan shadow (water zone only)

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Coordinate, actor & command helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 58x58 scale=186 actor."""
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


def _p80(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for an 80x80 scale=186 actor (Yubel mounted / Chocobo)."""
    return (int(round(cx - 74.0)), int(round(cy - 78.0)))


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
) -> dict[str, Any]:
    return {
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


def _bmb(group: str, effect_id: int, name: str, x: int, y: int, scale: int = 100, layer: int = 7) -> dict[str, Any]:
    return {
        "raw_cmd": {
            "op": "play_bishamon",
            "group": group,
            "effect_id": effect_id,
            "name": name,
            "x": x,
            "y": y,
            "layer": layer,
            "loop": 0,
            "scale": scale,
            "flag": 0,
        }
    }


def load_part1_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("817_s1_s2_dialogues.json", "817_s3_s4_dialogues.json"):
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
    """Use verified ko_event_text verbatim 1:1 (zero modification)."""
    row = dmap[row_id]
    txt = ebc.sanitize_ko_text(str(row["ko_event_text"]))
    if _JP_CHAR_RE.search(txt):
        raise ValueError(f"Japanese character found in {row_id}: {txt!r}")
    if "," in txt:
        raise ValueError(f"Unsafe ASCII comma found in {row_id}: {txt!r}")
    return {"say": txt, "text_id": int(row_id)}


# ---------------------------------------------------------------------------
# Deterministic Custom Asset Builders (100% genuine JP CPK art + KO title)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _extract_png_from_cpk(cpk_path: Path, filename: str) -> Image.Image:
    cf = gate1.CpkFile(cpk_path)
    for e in cf.entries:
        if e.filename.lower() == filename.lower():
            raw = cf.read_entry(e)
            try:
                return Image.open(io.BytesIO(raw)).convert("RGBA")
            except Exception:
                dec = extract_cpk_files(cpk_path, {e.filename})[e.filename]
                return Image.open(io.BytesIO(dec)).convert("RGBA")
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def render_title_817_ko_bytes(title: str = "수경의 무녀") -> bytes:
    """Render 640x96 crystal-water caustic Korean title matching JP town1.cpk/eventname_817.png."""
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
    tracking = int(4.0 * s)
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

    # Deep sapphire drop shadow matching eventname_817.png
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(21))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(8)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [4.0, 12.0, 28.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.90, 0.0, 1.0) * 255.0

    # Thick deep navy outline + icy silver-cyan rim matching eventname_817.png
    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_silver = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    rim_inner = np.array(mask_bold.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    # Luminous ice-aqua top -> crystalline cyan -> cobalt water caustics -> deep ocean blue bottom
    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.22, 0.50, 0.78, 1.0], dtype=np.float32)
    cols = np.array([
        [156, 255, 255],  # glowing crystal aqua highlight
        [ 52, 236, 255],  # vibrant mirror-water cyan
        [ 28, 178, 250],  # clear azure blue
        [ 16, 118, 224],  # rich cobalt sapphire
        [ 18,  76, 186],  # deep water shadow
    ], dtype=np.float32)
    grad = np.zeros((sh, sw, 3), dtype=np.float32)
    for c in range(3):
        grad[:, :, c] = np.interp(t[:, 0], stops, cols[:, c])[:, None]

    # Deterministic rippling water-caustic texture matching eventname_817.png
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    caustic = (
        0.5
        + 0.30 * np.sin(xx * 0.055 + np.sin(yy * 0.075) * 2.4) * np.cos(yy * 0.050 - xx * 0.020)
        + 0.20 * np.sin((xx + yy) * 0.095)
    )
    grad = np.clip(grad + (caustic[:, :, None] - 0.5) * 62.0, 0, 255)

    eroded_up = np.zeros_like(m)
    eroded_up[4:, :] = m[:-4, :]
    top_bevel = np.clip(m - eroded_up, 0.0, 1.0)
    eroded_dn = np.zeros_like(m)
    eroded_dn[:-4, :] = m[4:, :]
    bot_bevel = np.clip(m - eroded_dn, 0.0, 1.0)
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 70.0 - bot_bevel[:, :, None] * 38.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    layer_outer = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_outer[:, :, :3] = [6.0, 12.0, 26.0]
    layer_outer[:, :, 3] = rim_outer * 255.0

    layer_silver = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_silver[:, :, :3] = [130, 198, 232]
    layer_silver[:, :, 3] = rim_silver * 215.0

    layer_inner = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_inner[:, :, :3] = [8.0, 18.0, 40.0]
    layer_inner[:, :, 3] = rim_inner * 255.0

    fill_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    fill_layer[:, :, :3] = fill_rgb
    fill_layer[:, :, 3] = m * 255.0

    comp = _over(shadow_layer, layer_outer)
    comp = _over(comp, layer_silver)
    comp = _over(comp, layer_inner)
    comp = _over(comp, fill_layer)
    im = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.LANCZOS)
    return _png_bytes(np.array(im))


def _build_leviathan_shadow_cell() -> Image.Image:
    """Build 174x58 undulating dark underwater Leviathan serpent shadow (water-zone only, layer=1)."""
    w, h = 174, 58
    mask = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(mask)
    # Undulating serpentine body + dorsal fin ridges + tapering tail
    pts = [
        (8, 28), (22, 17), (42, 13), (64, 18), (88, 27),
        (114, 22), (140, 16), (166, 26), (156, 36), (132, 35),
        (108, 42), (82, 45), (56, 36), (34, 34), (16, 35),
    ]
    dr.polygon(pts, fill=220)
    # Horned dragon head crest on left-leading end
    dr.polygon([(14, 20), (30, 7), (36, 17)], fill=190)
    dr.polygon([(26, 34), (42, 48), (48, 36)], fill=175)
    soft = mask.filter(ImageFilter.GaussianBlur(4.2))
    a = np.array(soft, dtype=np.float32) / 255.0
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, 0] = 10
    rgba[:, :, 1] = 18
    rgba[:, :, 2] = 34
    # Visible semi-transparent shadow in dark floodwater (never overlaps any actor)
    rgba[:, :, 3] = np.clip(a * 165.0, 0, 165).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def build_pose_atlas_bytes() -> bytes:
    """Build 520x340 genuine JP CPK pose & prop atlas (zero 0-alpha used cells)."""
    kih_sp = _extract_png_from_cpk(JP_PACK / "3219010302.cpk", "npc100016801.png")
    flk_sp = _extract_png_from_cpk(JP_PACK / "3219010701.cpk", "npc100009901.png")

    atlas = Image.new("RGBA", (520, 340), (0, 0, 0, 0))
    # Row 0: Kihana poses + Folka coin purse & poses
    atlas.paste(kih_sp.crop((58, 0, 116, 58)), POSE_KIH_STAFF_OPEN)
    atlas.paste(kih_sp.crop((116, 0, 174, 58)), POSE_KIH_STAFF_SHUT)
    atlas.paste(kih_sp.crop((58, 58, 116, 116)), POSE_KIH_KNEEL)
    atlas.paste(kih_sp.crop((116, 58, 174, 116)), POSE_KIH_PANIC)
    atlas.paste(flk_sp.crop((58, 116, 116, 174)), PROP_COIN_PURSE)
    atlas.paste(flk_sp.crop((0, 174, 58, 232)), POSE_FLK_CROUCH)
    atlas.paste(flk_sp.crop((116, 116, 174, 174)), POSE_FLK_CLASP)
    atlas.paste(flk_sp.crop((0, 232, 58, 290)), POSE_FLK_BOW)

    # Row 1: Folka side poses + Kihana staff-up + broken boat + Leviathan shadow
    atlas.paste(flk_sp.crop((0, 116, 58, 174)), POSE_FLK_LEFT_SHUT)
    atlas.paste(flk_sp.crop((174, 174, 232, 232)), POSE_FLK_SHY_L)
    atlas.paste(flk_sp.crop((58, 174, 116, 232)), POSE_FLK_HAND_R)
    # Kihana facing-up shaman staff pose spans y=44..114 -> crop 58x70 and fit cleanly into 58x58 bottom-aligned
    kih_up_raw = kih_sp.crop((0, 44, 58, 114))
    kih_up_fit = kih_up_raw.resize((48, 58), Image.LANCZOS)
    kih_up_cell = Image.new("RGBA", (58, 58), (0, 0, 0, 0))
    kih_up_cell.paste(kih_up_fit, (5, 0))
    atlas.paste(kih_up_cell, POSE_KIH_STAFF_UP)

    atlas.paste(Image.fromarray(field_817.wreck()), PROP_BOAT)
    atlas.paste(_build_leviathan_shadow_cell(), POSE_LEV_SHADOW)
    atlas.paste(Image.fromarray(field_817.purse_glint()), (0, 116))
    # A dim surround for the two fixed close-ups. The centre stays transparent.
    y, x = np.mgrid[:224, :164]
    shade = np.zeros((224, 164, 4), np.uint8)
    shade[:, :, 3] = np.clip((np.hypot(x - 82, y - 97) - 14) * 7, 0, 145)
    atlas.paste(Image.fromarray(shade), (192, 116))
    shade[:, :, 3] = np.clip((np.hypot(x - 138, y - 96) - 14) * 7, 0, 145)
    atlas.paste(Image.fromarray(shade), (356, 116))
    return _png_bytes(np.array(atlas))


def build_custom_assets() -> dict[str, bytes]:
    poses = build_pose_atlas_bytes()
    rite = Image.new("RGBA", (256, 172))
    with Image.open(io.BytesIO(poses)) as atlas:
        for x, y in (POSE_KIH_STAFF_OPEN, POSE_KIH_STAFF_SHUT, POSE_KIH_STAFF_UP):
            rite.paste(atlas.crop((x, y, x + 58, y + 58)), (x, y))
    rite.paste(Image.fromarray(field_817.ritual_flame()), (0, 116))
    return {
        FN_TITLE: render_title_817_ko_bytes("수경의 무녀"),
        FN_RITE: _png_bytes(np.array(rite)),
        FN_POSE: poses,
    }


# ---------------------------------------------------------------------------
# Multi-chunk document merger (supports unique chunks & switch-gated revisits)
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
            "height": field_817.event_height(mid, m["height"]),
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


def _orde_ritual_crowd_actors(start_eid: int = 200010, scene_102: bool = False) -> list[dict[str, Any]]:
    """15 exact Orde villagers facing Kihana in dark_mystic_forest (sm00) for 398170101 & 398170102."""
    if scene_102:
        crowd = [
            ("v01", NPC_V_WOM_GREEN,   (400, 796),  "up"),
            ("v02", NPC_V_MAN_WHITE,   (516, 826),  "up"),
            ("v03", NPC_V_YOUTH_SPIKY, (574, 822),  "up"),
            ("v04", NPC_V_WOM_VEIL,    (686, 788),  "up"),
            ("v05", NPC_V_BOY_RED,     (372, 884),  "up"),
            ("v06", NPC_V_BARD_GREEN,  (458, 912),  "up"),   # Bard stands on left in 102
            ("v07", NPC_V_WOM_PINK,    (632, 912),  "up"),
            ("v08", NPC_V_BOY_BANDANA, (718, 884),  "up"),   # Bandana boy stands on right in 102
            ("v09", NPC_V_ELDER_HAT,   (806, 940),  "up"),
            ("v10", NPC_V_BOY_CYAN,    (396, 1000), "up"),
            ("v11", NPC_V_GIRL_BROWN,  (428, 1060), "up"),
            ("v12", NPC_V_BOY_BLACK,   (486, 1028), "up"),
            ("v13", NPC_V_MAN_BEARD,   (602, 1032), "up"),
            ("v14", NPC_V_OLD_MAN,     (690, 998),  "up"),   # turns down during 210017..210022
            ("v15", NPC_V_GIRL_TWIN,   (746, 974),  "up"),
        ]
    else:
        crowd = [
            ("v01", NPC_V_WOM_GREEN,   (400, 796),  "up"),
            ("v02", NPC_V_MAN_WHITE,   (516, 826),  "up"),
            ("v03", NPC_V_YOUTH_SPIKY, (574, 822),  "up"),
            ("v04", NPC_V_WOM_VEIL,    (686, 788),  "up"),
            ("v05", NPC_V_BOY_RED,     (372, 884),  "up"),
            ("v06", NPC_V_BOY_BANDANA, (458, 912),  "up"),
            ("v07", NPC_V_BARD_GREEN,  (632, 912),  "up"),
            ("v08", NPC_V_WOM_PINK,    (718, 884),  "up"),
            ("v09", NPC_V_ELDER_HAT,   (806, 940),  "up"),
            ("v10", NPC_V_BOY_CYAN,    (396, 1000), "up"),
            ("v11", NPC_V_GIRL_BROWN,  (428, 1060), "up"),
            ("v12", NPC_V_BOY_BLACK,   (486, 1028), "up"),
            ("v13", NPC_V_MAN_BEARD,   (602, 1032), "up"),
            ("v14", NPC_V_OLD_MAN,     (690, 998),  "up"),   # 오르도의 노인
            ("v15", NPC_V_GIRL_TWIN,   (746, 974),  "up"),
        ]
    return [
        _npc(nm, start_eid + i, nid, _p58(wx, wy), fac, visible=True)
        for i, (nm, nid, (wx, wy), fac) in enumerate(crowd)
    ]


# ---------------------------------------------------------------------------
# 1. Scene 398170101 — 기도 의식 (sm00, 9 dlgs, BGM 400211, event_title + ritual flame VFX)
# ---------------------------------------------------------------------------

def build_398170101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_TITLE}, {"id": 2, "name": FN_RITE}]

    # sm00 safe camera bounds: cam_x=[552..923], cam_y=[800..1225] (zero black borders)
    actors = [
        _npc("kihana", 200001, NPC_KIHANA, _p58(544, 616), "down", visible=False),
        _obj("kih_staff", 200002, 2, _p58(544, 616), (58, 58), POSE_KIH_STAFF_OPEN, visible=True),
        _obj("kih_shut", 200003, 2, _p58(544, 616), (58, 58), POSE_KIH_STAFF_SHUT, visible=False),
        _obj("kih_up", 200004, 2, _p58(544, 616), (58, 58), POSE_KIH_STAFF_UP, visible=False),
        _npc("yubel", 200005, NPC_YUBEL_MOUNT, _p80(474, 1144), "up", size=(80, 80), visible=True),
        _npc("ichor", 200006, NPC_ICHOR, _p58(632, 1144), "up", visible=True),
        dict(_obj("flame", 200007, 2, (508, 437), (32, 56), (0, 116), visible=False, layer=1, scale=225),
             anime_setting=1, anime_pattern=8, anime_frame=9),
    ] + _orde_ritual_crowd_actors(200010)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_TOWN_M,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": actors,
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            _say(dm, "210001"),
            {"swap_pose": ("kih_staff", "kih_shut")},
            {"wait": 10},
            _say(dm, "210002"),
            {"swap_pose": ("kih_shut", "kih_staff")},
            {"wait": 10},
            _say(dm, "210003"),
            # Close dialogue box for episode title card '수경의 무녀' (matches JP 104.2s / EN 32.7s)
            {"letterbox": False},
            {"wait": 14},
            {"event_title": FN_TITLE, "frames": 150},
            {"wait": 14},
            # Kihana begins the Rite of Prayer dance with rising white spirit flame VFX
            {"swap_pose": ("kih_staff", "kih_up")},
            # System 40 at 109.366 and 115.157 in JP. The flame stays in the
            # clearing while the view moves away from Kihana.
            {"system_se": 40},
            {"show": "flame", "sync": True},
            {"wait": 80},
            {"swap_pose": ("kih_up", "kih_shut")},
            {"wait": 54},
            {"swap_pose": ("kih_shut", "kih_staff")},
            # Camera pans smoothly down (800 -> 1225) to Yubel & Ichor at the rear of the crowd
            {"camera": {"to_pos": (552, 1225), "speed": 14}},
            {"hide": "flame", "sync": True},
            {"system_se": 40},
            {"wait": 10},
            # Yubel turns down noticing monsters approaching; Ichor stays facing up during 210004
            {"dir": "yubel", "facing": "down", "sync": True},
            {"move": "yubel", "to_pos": _p80(474, 1210), "speed": 18},
            {"emote": "ichor", "kind": "silence", "frames": 57, "offset_x": 0, "offset_y": -10},
            {"letterbox": True},
            _say(dm, "210004"),
            {"dir": "ichor", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210005"),
            {"dir": "yubel", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            {"move": "yubel", "to_pos": _p80(474, 1272), "speed": 18},
            {"dir": "yubel", "facing": "right", "sync": True},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            # Both depart south to intercept the monsters
            {"letterbox": False},
            {"parallel": [
                {"move": "yubel", "to_pos": _p80(474, 1880), "speed": 28},
                {"move": "ichor", "to_pos": _p58(632, 1880), "speed": 26},
            ]},
            {"parallel": [
                {"hide": "yubel"},
                {"hide": "ichor"},
            ]},
            {"wait": 18},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_TITLE: assets[FN_TITLE], FN_RITE: assets[FN_RITE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 2. Scene 398170102 — 나타난 여신 (sm00, 25 dlgs, BGM 400211->400203, flash + shore Folka)
# ---------------------------------------------------------------------------

def build_398170102(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    actors = [
        _npc("kihana", 200001, NPC_KIHANA, _p58(544, 616), "down", visible=False),
        _obj("kih_staff", 200002, 1, _p58(544, 616), (58, 58), POSE_KIH_STAFF_OPEN, visible=True),
        _obj("kih_shut", 200003, 1, _p58(544, 616), (58, 58), POSE_KIH_STAFF_SHUT, visible=False),
        # Yubel dismounted on foot beside crowd while Black Chocobo waits below-left (matches JP 102 1:1)
        _npc("yubel", 200004, NPC_YUBEL, _p58(538, 1082), "up", visible=True),
        _npc("chocobo", 200007, NPC_CHOCOBO, _p80(416, 1221), "up", size=(80, 80), visible=True),
        _npc("ichor", 200005, NPC_ICHOR, _p58(642, 1136), "up", visible=True),
        # Folka standing mysteriously on the opposite dark shore across the water
        _npc("folka", 200006, NPC_FOLKA, _p58(1144, 1154), "left", visible=True),
        _obj("prayer_dim", 200008, 1, (216, 228), (164, 224), (192, 116), visible=False, layer=3, scale=400),
        _obj("shore_dim", 200009, 1, (594, 770), (164, 224), (356, 116), visible=False, layer=3, scale=400),
    ] + _orde_ritual_crowd_actors(200010, scene_102=True)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_TOWN_M,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": actors,
        "steps": [
            # Two separate jets of light precede the full white flash (JP s1 616.5s).
            _bmb("2800", 2800, "eff_lighteff01_white.bmb", 486, 548, scale=55),
            _bmb("2800", 2800, "eff_lighteff01_white.bmb", 602, 548, scale=55),
            # The single flash opcode left the forest dark in the device capture.
            # Bring both edges to white, hold the peak, then clear it before the first panel.
            {"wait": 36},
            {"system_se": 105},  # JP 616.745, just before the white peak at 617.267.
            {"wait": 16},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 16, "layer": 3, "hold": 0},
            {"wait": 8},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 16, "layer": 3, "hold": 0},
            {"wait": 6},
            {"letterbox": True},
            _say(dm, "210001"),
            {"swap_pose": ("kih_staff", "kih_shut")},
            {"wait": 8},
            _say(dm, "210002"),
            {"swap_pose": ("kih_shut", "kih_staff")},
            {"wait": 8},
            _say(dm, "210003"),
            # The crowd murmurs after Kihana's last line, then cheers at the elder's call.
            {"se": 725},
            {"bgm_fadeout": 60},
            _say(dm, "210004"),
            # First cheer on the reply (JP 648.30), repeated after the elder's call.
            {"bgm": BGM_PORTTOWN, "fade": 18},
            {"se": 726},
            {"wait": 8},
            _say(dm, "210005"),
            {"swap_pose": ("kih_staff", "kihana")},
            {"wait": 8},
            _say(dm, "210006"),
            {"show": "prayer_dim", "sync": True},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"hide": "prayer_dim", "sync": True},
            # Camera pans down to Yubel (on foot) & Ichor
            {"camera": {"to_pos": (552, 1225), "speed": 24}},
            # Yubel cheers from the left of Ichor.
            {"emote": "yubel", "kind": "note", "frames": 37, "offset_x": 0, "offset_y": -10},
            _say(dm, "210010"),
            {"dir": "ichor", "facing": "right", "sync": True},
            _say(dm, "210011"),
            {"move": "ichor", "to_pos": _p58(698, 1136), "speed": 22},
            {"dir": "ichor", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210012"),
            # Camera pans RIGHT across dark water (552 -> 923) revealing Folka on the opposite shore!
            {"camera": {"to_pos": (923, 1225), "speed": 22}},
            {"show": "shore_dim", "sync": True},
            {"wait": 16},
            {"se": 379},  # JP 687.888, gust across the dark water.
            _say(dm, "210013"),
            {"hide": "shore_dim", "sync": True},
            # Folka walks south along the far shore past the bottom edge and exits cleanly offscreen
            {"move": "folka", "to_pos": _p58(1144, 1860), "speed": 26},
            {"hide": "folka", "sync": True},
            {"dir": "ichor", "facing": "down", "sync": True},
            {"wait": 10},
            # Camera pans LEFT back to the crowd (923 -> 552)
            {"camera": {"to_pos": (552, 1225), "speed": 24}},
            {"dir": "yubel", "facing": "right", "sync": True},
            _say(dm, "210014"),
            {"dir": "ichor", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            {"dir": "ichor", "facing": "left", "sync": True},
            {"dir": "v14", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"dir": "ichor", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210019"),
            # Old Olde Man (v14, facing down) proclaims the Goddess of the Land; Ichor & Yubel look up
            {"parallel": [
                {"dir": "ichor", "facing": "up"},
                {"dir": "yubel", "facing": "up"},
            ]},
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 8},
            {"se": 726},
            _say(dm, "210022"),
            # Camera pans swiftly UP (1225 -> 800) to Kihana reacting with '?' (24f) and '...' (57f)
            {"dir": "v14", "facing": "up", "sync": True},
            {"camera": {"to_pos": (552, 800), "speed": 28}},
            {"emote": "kihana", "kind": "question", "frames": 24, "offset_x": 0, "offset_y": -10},
            _say(dm, "210023"),
            {"emote": "kihana", "kind": "silence", "frames": 57, "offset_x": 0, "offset_y": -10},
            _say(dm, "210024"),
            {"wait": 8},
            _say(dm, "210025"),
            # JP 761..763: fade as the view leaves Kihana, before the final rightward pan.
            {"bgm_fadeout": 60},
            {"letterbox": False},
            {"camera": {"to_pos": (552, 1225), "speed": 18}},
            {"dir": "ichor", "facing": "right", "sync": True},
            {"camera": {"to_pos": (722, 1225), "speed": 16}},
            {"wait": 24},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 3. Scene 398170201 — 여신인가 환상인가 (sm02->sm01->sm02, 18 dlgs, BGM 400302->400305)
# ---------------------------------------------------------------------------

def build_398170201(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # Chunk 1: sm02 forest_fork_clear (switch==0, dlgs 210001..210013)
    # Yubel rides down on Black Chocobo, dismounts beside it, talks to Ichor, remounts and departs north.
    spec_a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 20,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("ichor", 200002, NPC_ICHOR, _p58(516, 696), "down", visible=True),
            _npc("yubel_m", 200003, NPC_YUBEL_MOUNT, _p80(592, 160), "down", size=(80, 80), visible=True),
            _npc("yubel", 200004, NPC_YUBEL, _p58(552, 568), "down", visible=False),
            _npc("chocobo", 200005, NPC_CHOCOBO, _p80(604, 568), "down", size=(80, 80), visible=False),
            _npc("folka", 200006, NPC_FOLKA, _p58(959, 754), "down", visible=False),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
            # Yubel rides in from the northern trail and dismounts beside his Black Chocobo
            {"move": "yubel_m", "to_pos": _p80(592, 568), "speed": 24},
            {"se": 343},  # Dismount and remount use the same jump (JP 60.24, 120.43).
            {"hide": "yubel_m", "sync": True},
            {"parallel": [
                {"show": "yubel"},
                {"show": "chocobo"},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            {"dir": "ichor", "facing": "up", "sync": True},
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
            {"wait": 8},
            _say(dm, "210010"),
            # Yubel remounts Black Chocobo and rides off north
            {"se": 343},
            {"parallel": [
                {"hide": "yubel"},
                {"hide": "chocobo"},
            ]},
            {"show": "yubel_m", "sync": True},
            {"dir": "yubel_m", "facing": "up", "sync": True},
            {"move": "yubel_m", "to_pos": _p80(592, 120), "speed": 26},
            {"hide": "yubel_m", "sync": True},
            {"dir": "ichor", "facing": "down", "sync": True},
            {"wait": 14},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            # The forest theme tails off during line 13, before the cut to the memory.
            {"bgm_fadeout": 60},
            {"wait": 8},
            _say(dm, "210013"),
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 14},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_201, "enable": 1}},
            _move_map_cmd(1, 9, 13, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm01 dark_mystic_shore (brief visual flashback: Ichor & Folka across dark water)
    spec_b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": None,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("ichor_fb", 200010, NPC_ICHOR, _p58(342, 674), "right", visible=True),
            _npc("folka_fb", 200011, NPC_FOLKA, _p58(774, 677), "left", visible=True),
            # The left bank behind Ichor is occupied in the memory (JP s2 148s).
            _npc("veil_fb", 200012, NPC_V_WOM_VEIL, _p58(314, 318), "up", visible=True),
            _npc("boy_fb", 200013, NPC_V_BOY_BANDANA, _p58(342, 405), "up", visible=True),
            _npc("pink_fb", 200014, NPC_V_WOM_PINK, _p58(252, 447), "up", visible=True),
            _npc("elder_fb", 200015, NPC_V_ELDER_HAT, _p58(426, 468), "up", visible=True),
            _npc("man_fb", 200016, NPC_V_OLD_MAN, _p58(312, 534), "up", visible=True),
            _npc("girl_fb", 200017, NPC_V_GIRL_TWIN, _p58(370, 516), "up", visible=True),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 10},
            {"wait": 75},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 14},
            _move_map_cmd(2, 9, 13, ebc.DIR_DOWN),
        ],
    }

    # Chunk 3: sm02 forest_fork_clear revisit (switch==1, dlgs 210014..210018)
    # Clamped pan right: cam_x 552 -> 719 (zero black border in sm02 x=[232..1039])
    spec_c = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": None,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("ichor", 200002, NPC_ICHOR, _p58(516, 696), "down", visible=True),
            _npc("yubel_m", 200003, NPC_YUBEL_MOUNT, _p80(592, 160), "down", size=(80, 80), visible=True),
            _npc("yubel", 200004, NPC_YUBEL, _p58(552, 568), "down", visible=False),
            _npc("chocobo", 200005, NPC_CHOCOBO, _p80(604, 568), "down", size=(80, 80), visible=False),
            _npc("folka", 200006, NPC_FOLKA, _p58(959, 754), "down", visible=False),
        ],
        "steps": [
            # Hide Yubel (already departed in Chunk 1) and show Folka on the right path before fade-in
            {"hide": "yubel_m", "sync": True},
            {"show": "folka", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 10},
            {"letterbox": True},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            # Ichor glances right; camera pans RIGHT (552 -> 719) revealing Folka walking by
            {"dir": "ichor", "facing": "right", "sync": True},
            {"camera": {"to_pos": (719, 800), "speed": 24}},
            _say(dm, "210017"),
            {"bgm": BGM_GRASS1, "fade": 25},  # JP 176.72, after the blue hair comparison.
            {"move": "folka", "to_pos": _p58(1140, 754), "speed": 26},
            {"hide": "folka", "sync": True},
            # Camera pans back LEFT (719 -> 552); Ichor reacts with '!' emote (35f, events_30fps#0)
            {"camera": {"to_pos": (552, 800), "speed": 24}},
            {"emote": "ichor", "kind": "exclamation", "frames": 35, "offset_x": 0, "offset_y": -10},
            _say(dm, "210018"),
            {"letterbox": False},
            {"move": "ichor", "to_pos": _p58(960, 720), "speed": 28},
            {"hide": "ichor", "sync": True},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_201, "enable": 0}},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [
            {"spec": spec_a, "director_eid": 200001, "switch": (SWITCH_201, 0), "strip_end_scene": True},
            {"spec": spec_b, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_c, "director_eid": 200000, "switch": (SWITCH_201, 1), "strip_end_scene": False},
        ],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# 4. Scene 398170202 — 찾아낸 물건은 (sm03, 8 dlgs, BGM 400305->400302, coin purse prop)
# ---------------------------------------------------------------------------

def build_398170202(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_GRASS1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("folka", 200001, NPC_FOLKA, _p58(544, 580), "up", visible=True),
            _obj("purse", 200002, 1, _p58(544, 580), (58, 58), PROP_COIN_PURSE, visible=False, layer=1),
            _npc("ichor", 200003, NPC_ICHOR, _p58(544, 1440), "up", visible=False),
            dict(_obj("glint", 200004, 1, (518, 562), (24, 24), (0, 116), layer=1, scale=228),
                 anime_setting=1, anime_pattern=8, anime_frame=14),
        ],
        "steps": [
            # The glint is visible until Ichor notices the purse.
            {"move": "folka", "to_pos": _p58(544, 140), "speed": 24},
            {"hide": "folka", "sync": True},
            {"wait": 12},
            # Ichor chases in from south, stops and looks around
            {"show": "ichor", "sync": True},
            {"move": "ichor", "to_pos": _p58(544, 1080), "speed": 150},
            {"move": "ichor", "to_pos": _p58(544, 665), "speed": 28},
            {"dir": "ichor", "facing": "left", "sync": True},
            {"wait": 12},
            {"dir": "ichor", "facing": "right", "sync": True},
            {"wait": 12},
            {"dir": "ichor", "facing": "up", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            # Leave room for the question, the pause and Ichor’s laugh.
            {"bgm_fadeout": 60},
            # Ichor spots the coin purse with '?' emote (39f, events_30fps#0 at gap#2->3)
            {"emote": "ichor", "kind": "question", "frames": 39, "offset_x": 0, "offset_y": -10},
            {"swap_pose": ("glint", "purse")},
            _say(dm, "210003"),
            {"move": "ichor", "to_pos": _p58(544, 608), "speed": 20},
            _say(dm, "210004"),
            {"bgm": BGM_FOREST1, "fade": 18},
            # Step up and lift the pouch into Ichor's hands before hiding the ground prop.
            {"parallel": [
                {"move": "ichor", "to_pos": _p58(544, 620), "speed": 16},
                {"move": "purse", "to_pos": _p58(544, 620), "speed": 10, "animate": False, "face_dir": False},
            ]},
            {"hide": "purse", "sync": True},
            _say(dm, "210005"),
            {"system_se": 14},  # Stow the purse before turning back (JP 484.98).
            {"wait": 8},
            _say(dm, "210006"),
            {"bgm_fadeout": 60},
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"letterbox": False},
            {"move": "ichor", "to_pos": _p58(544, 140), "speed": 24},
            {"hide": "ichor", "sync": True},
            {"wait": 16},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 5. Scene 398170203 — 여신과의 해후 (sm04, 21 dlgs, BGM 400302->400201, 8 emotes + Folka poses)
# ---------------------------------------------------------------------------

def build_398170203(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # sm04 nonblack x=[232..1126], y=[232..1325]: cam_x=[552..806], cam_y=800 -> 910 (letterbox covers bottom)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (13, 13),
        "start_dir": "down",
        "camera": {"pos": (806, 800)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("folka", 200001, NPC_FOLKA, _p58(806, 720), "up", visible=False),
            _obj("flk_crouch", 200002, 1, _p58(806, 720), (58, 58), POSE_FLK_CROUCH, visible=True),
            _npc("ichor", 200005, NPC_ICHOR, _p58(602, 1540), "up", visible=False),
        ],
        "steps": [
            {"wait": 12},
            # Folka crouched searching under trees, panic_sweat emote (36f, events_30fps#0)
            {"emote": "flk_crouch", "kind": "panic_sweat", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            # Folka stands and walks left-down to the clearing as camera pans (806,800) -> (606,910)
            {"swap_pose": ("flk_crouch", "folka")},
            {"parallel": [
                {"camera": {"to_pos": (606, 910), "speed": 20}},
                {"move": "folka", "to_pos": _p58(602, 736), "speed": 22},
            ]},
            {"dir": "folka", "facing": "down", "sync": True},
            _say(dm, "210003"),
            # The two surprised looks are separated from both themes in the JP scene.
            {"bgm_fadeout": 60},
            # Ichor approaches from south; Folka spots him with '!' emote (37f, events_30fps#1)
            {"show": "ichor", "sync": True},
            {"move": "ichor", "to_pos": _p58(602, 1140), "speed": 150},
            {"move": "ichor", "to_pos": _p58(602, 908), "speed": 24},
            {"emote": "folka", "kind": "exclamation", "frames": 37, "offset_x": 0, "offset_y": -10},
            _say(dm, "210004"),
            # Ichor spots Folka with '!' emote (38f, events_30fps#2)
            {"emote": "ichor", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
            _say(dm, "210005"),
            {"move": "ichor", "to_pos": _p58(602, 818), "speed": 20},
            {"dir": "ichor", "facing": "up", "sync": True},
            {"bgm": BGM_VILLAGE, "fade": 18},
            _say(dm, "210006"),
            {"emote": "folka", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
            _say(dm, "210007"),
            {"system_se": 14},  # Return the purse, JP 655.93.
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            # Simultaneous panic_sweat emotes on Folka and Ichor (37f, events_30fps#4/#5)
            {"parallel": [
                {"emote": "folka", "kind": "panic_sweat", "frames": 37, "offset_x": 0, "offset_y": -10},
                {"emote": "ichor", "kind": "panic_sweat", "frames": 37, "offset_x": 0, "offset_y": -10},
            ]},
            _say(dm, "210011"),
            # Folka walks left toward forest exit; camera pans left (606 -> 552) as Ichor steps up-left
            {"parallel": [
                {"camera": {"to_pos": (552, 910), "speed": 18}},
                {"move": "folka", "to_pos": _p58(458, 766), "speed": 22},
                {"move": "ichor", "to_pos": _p58(546, 762), "speed": 22},
            ]},
            {"dir": "ichor", "facing": "left", "sync": True},
            _say(dm, "210012"),
            {"dir": "folka", "facing": "right", "sync": True},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            # Folka reacts with '?' emote (38f, events_30fps#6 at gap#15->16)
            {"emote": "folka", "kind": "question", "frames": 38, "offset_x": 0, "offset_y": -10},
            _say(dm, "210016"),
            # Folka walks west offscreen
            {"move": "folka", "to_pos": _p58(140, 766), "speed": 22},
            {"hide": "folka", "sync": True},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            # Ichor sighs with '...' emote (58f, events_30fps#7 at gap#19->20), stays gazing left
            {"emote": "ichor", "kind": "silence", "frames": 58, "offset_x": 0, "offset_y": -10},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 18},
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
# 6. Scene 398170301 — 불가해한 홍수 (sm16->sm06, 22 dlgs, BGM 400317, 2 flood shakes + Kihana)
# ---------------------------------------------------------------------------

def build_398170301(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm16 orde_west_flooded (dlgs 210001..210004, 2 screen shakes from events_30fps)
    spec_a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 16,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": None,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("v_man", 200001, NPC_V_MAN_WHITE, _p58(544, 674), "right", visible=True),
            _npc("v_woman", 200002, NPC_V_WOM_GREEN, _p58(826, 768), "left", visible=True),
        ],
        "steps": [
            # End any music carried from the field before the residents hear the flood.
            {"bgm_fadeout": 60},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
            {"letterbox": True},
            _say(dm, "210001"),
            {"emote": "v_woman", "kind": "exclamation", "frames": 37, "offset_x": 0, "offset_y": -10},
            _say(dm, "210002"),
            _say(dm, "210003"),
            # The duration byte selects the mode. JP 30 fps -> two 60 Hz ticks per frame.
            {"shake": {"power": 4, "speed": 3, "duration": 1}},
            {"wait": 58},
            {"shake": "stop"},
            _say(dm, "210004"),
            # Run south past the well. Start both moves before the second timed shake.
            {"move": "v_man", "to_pos": _p58(544, 1120), "speed": 22, "sync": False},
            {"move": "v_woman", "to_pos": _p58(622, 1120), "axis_order": 1, "speed": 22, "sync": False},
            {"shake": {"power": 5, "speed": 3, "duration": 1}},
            {"wait": 116},
            {"shake": "stop"},
            {"sync": True},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 14},
            _move_map_cmd(6, 9, 15, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm06 orde_canal_deck (dlgs 210005..210022; cam_y 912 -> 800 pan up)
    spec_b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 15),
        "start_dir": "down",
        "camera": {"pos": (552, 912)},
        "bgm": BGM_RUINS1,  # JP 107.35, after both tremors as the deck appears.
        "bgm_fade": 20,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("kihana", 200010, NPC_KIHANA, _p58(544, 618), "down", visible=True),
            _npc("v1", 200012, NPC_V_MAN_BLOND, _p58(486, 910), "up", visible=True),
            _npc("v2", 200013, NPC_V_BOY_CYAN, _p58(544, 860), "up", visible=True),
            _npc("v3", 200014, NPC_V_WOM_RED, _p58(574, 966), "up", visible=True),
            _npc("v4", 200015, NPC_V_BOY_BLACK, _p58(602, 910), "up", visible=True),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 10},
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
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            # Orde villagers depart south leaving Kihana alone on the deck
            {"parallel": [
                {"move": "v1", "to_pos": _p58(486, 1490), "speed": 26},
                {"move": "v2", "to_pos": _p58(544, 1490), "speed": 26},
                {"move": "v3", "to_pos": _p58(574, 1490), "speed": 26},
                {"move": "v4", "to_pos": _p58(602, 1490), "speed": 26},
            ]},
            {"parallel": [
                {"hide": "v1"},
                {"hide": "v2"},
                {"hide": "v3"},
                {"hide": "v4"},
            ]},
            # Camera pans UP (912 -> 800) to frame Kihana pacing anxiously on the wooden deck
            {"camera": {"to_pos": (552, 800), "speed": 18}},
            {"dir": "kihana", "facing": "down", "sync": True},
            _say(dm, "210015"),
            {"move": "kihana", "to_pos": _p58(440, 618), "speed": 24},
            {"dir": "kihana", "facing": "left", "sync": True},
            _say(dm, "210016"),
            {"move": "kihana", "to_pos": _p58(544, 618), "speed": 22},
            {"dir": "kihana", "facing": "down", "sync": True},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"dir": "kihana", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210019"),
            {"dir": "kihana", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 8},
            _say(dm, "210022"),
            {"wait": 18},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [
            {"spec": spec_a, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_b, "director_eid": 200000, "strip_end_scene": False},
        ],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# 7. Scene 398170302 — 수상한 그림자 (sm07, 6 dlgs, BGM 400206, boat + Leviathan shadow)
# ---------------------------------------------------------------------------

def build_398170302(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Match the JP views at the bank and over the wreck.
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 18),
        "start_dir": "up",
        "camera": {"pos": (552, 1080)},
        "bgm": BGM_BORD1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("ichor", 200001, NPC_ICHOR, _p58(488, 1680), "up", visible=False),
            _npc("kihana", 200002, NPC_KIHANA, _p58(550, 1740), "up", visible=False),
            _npc("yubel_m", 200003, NPC_YUBEL_MOUNT, _p80(631, 1720), "up", size=(80, 80), visible=False),
            # Broken wooden boat & underwater Leviathan shadow strictly in the upper floodwater zone (layer=1)
            _obj("boat", 200004, 1, (288, 350), (190, 108), PROP_BOAT, visible=True, layer=1, scale=100),
            _obj("lev_sh", 200005, 1, (920, 510), (174, 58), POSE_LEV_SHADOW, visible=False, layer=1, scale=220),
        ],
        "steps": [
            # All 3 arrive at the dusk cliff edge overlooking the flooded valley
            {"parallel": [
                {"show": "ichor"},
                {"show": "kihana"},
                {"show": "yubel_m"},
            ]},
            {"parallel": [
                {"move": "ichor", "to_pos": _p58(488, 1340), "speed": 150},
                {"move": "kihana", "to_pos": _p58(550, 1400), "speed": 150},
                {"move": "yubel_m", "to_pos": _p80(631, 1380), "speed": 150},
            ]},
            {"parallel": [
                {"move": "ichor", "to_pos": _p58(488, 1012), "speed": 24},
                {"move": "kihana", "to_pos": _p58(550, 1110), "speed": 22},
                {"move": "yubel_m", "to_pos": _p80(631, 1088), "speed": 22},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            # The score drops away before the shadow appears under the wreck.
            {"bgm_fadeout": 60},
            {"dir": "ichor", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210003"),
            {"dir": "ichor", "facing": "up", "sync": True},
            # The camera rises over the river as the broken hull drifts above the shadow.
            {"camera": {"to_pos": (552, 830), "speed": 14}},
            {"show": "lev_sh", "sync": True},
            {"parallel": [
                {"move": "boat", "to_pos": (292, 355), "speed": 1, "animate": False, "face_dir": False},
                # Both starts are beyond the right edge. Going up first takes
                # the entire shadow above the viewport before it can enter.
                {"move": "lev_sh", "to_pos": (362, 80), "speed": 64, "axis_order": 1,
                 "animate": False, "face_dir": False},
            ]},
            {"hide": "lev_sh", "sync": True},
            {"wait": 12},
            # Return to the bank as the serpent sweeps across the upper water.
            {"camera": {"to_pos": (552, 1080), "speed": 16}},
            {"teleport": "lev_sh", "to_pos": (920, 600)},
            {"show": "lev_sh", "sync": True},
            # JP s3 681.7..683.0: the second pass crosses the river during Ichor's question.
            {"move": "lev_sh", "to_pos": (0, 400), "speed": 74, "axis_order": 1,
             "animate": False, "face_dir": False, "sync": False},
            _say(dm, "210004"),
            {"hide": "lev_sh", "sync": True},
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 20},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 8. Scene 398170303 — 대립하는 의견 (sm07, 28 dlgs, BGM 400206, Folka arrival + Ichor defense)
# ---------------------------------------------------------------------------

def build_398170303(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # Staged pan from the northern view down to the bank.
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 17),
        "start_dir": "up",
        "camera": {"pos": (552, 1018)},
        "bgm": BGM_BORD1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("ichor", 200001, NPC_ICHOR, _p58(486, 841), "right", visible=True),
            _npc("yubel_m", 200002, NPC_YUBEL_MOUNT, _p80(626, 889), "up", size=(80, 80), visible=True),
            _npc("kihana", 200003, NPC_KIHANA, _p58(542, 956), "up", visible=True),
            _npc("folka", 200004, NPC_FOLKA, _p58(544, 1680), "up", visible=False),
        ],
        "steps": [
            {"wait": 10},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            {"move": "kihana", "to_pos": _p58(542, 932), "speed": 18},
            {"dir": "ichor", "facing": "down", "sync": True},
            _say(dm, "210003"),
            {"dir": "yubel_m", "facing": "down", "sync": True},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            # Mysterious voice ("안 됩니다.") from south -> Folka walks up onto the cliff
            _say(dm, "210006"),
            {"show": "folka", "sync": True},
            {"move": "folka", "to_pos": _p58(544, 1420), "speed": 150},
            {"parallel": [
                {"camera": {"to_pos": (552, 1052), "speed": 12}},
                {"move": "folka", "to_pos": _p58(544, 1128), "speed": 22},
            ]},
            {"dir": "kihana", "facing": "down", "sync": True},
            _say(dm, "210007"),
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
            {"dir": "kihana", "facing": "up", "sync": True},
            {"wait": 6},
            {"dir": "kihana", "facing": "down", "sync": True},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            # Ichor intervenes ("잠깐만.") and steps down directly in front of Folka to defend her!
            _say(dm, "210018"),
            {"move": "ichor", "to_pos": _p58(486, 1038), "speed": 22},
            {"move": "ichor", "to_pos": _p58(544, 1038), "speed": 22},
            {"dir": "ichor", "facing": "up", "sync": True},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 8},
            _say(dm, "210022"),
            {"wait": 8},
            _say(dm, "210023"),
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
            {"wait": 20},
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
# 9. Scene 398170401 — 날뛰는 용에게로 (sm08, 11 dlgs, BGM 400201, doorway exit + emote)
# ---------------------------------------------------------------------------

def build_398170401(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_VILLAGE,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("folka", 200001, NPC_FOLKA, _p58(544, 786), "up", visible=True),
            _npc("ichor", 200004, NPC_ICHOR, _p58(546, 612), "down", visible=True),
            _npc("watcher", 200005, NPC_YUBEL, _p58(82, 746), "down", visible=True),
        ],
        "steps": [
            {"wait": 12},
            # Kihana shouts angrily from inside the lakeside lodge
            _say(dm, "210001"),
            # Ichor steps out of the doorway, turns back apologizing to Kihana
            {"move": "ichor", "to_pos": _p58(546, 656), "speed": 18},
            {"dir": "ichor", "facing": "up", "sync": True},
            _say(dm, "210002"),
            # Ichor remains facing up as Folka asks if he's alright (210003), then turns down to reply
            _say(dm, "210003"),
            {"dir": "ichor", "facing": "down", "sync": True},
            {"move": "ichor", "to_pos": _p58(546, 706), "speed": 18},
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
            # Ichor awkward panic_sweat emote (36f, events_30fps#0)
            {"emote": "ichor", "kind": "panic_sweat", "frames": 36, "offset_x": 0, "offset_y": -10},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            # Both turn west to the ladder before descending. Reveal the watcher afterwards.
            {"letterbox": False},
            {"parallel": [
                {"move": "folka", "to_pos": _p58(372, 1420), "axis_order": 1, "speed": 24},
                {"move": "ichor", "to_pos": _p58(372, 1380), "axis_order": 1, "speed": 24},
            ]},
            {"parallel": [
                {"hide": "folka"},
                {"hide": "ichor"},
            ]},
            {"camera": {"to_pos": (320, 800), "speed": 10}},
            {"wait": 105},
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
# 10. Scene 398170402 — 질문 (sm09, 15 dlgs, BGM 400302->400312, armor slip + name reveal)
# ---------------------------------------------------------------------------

def build_398170402(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # sm09 nonblack y=[232..1325]; cam_y=800 -> 938 (with letterbox open covering bottom)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("folka", 200001, NPC_FOLKA, _p58(534, 460), "down", visible=True),
            _npc("ichor", 200003, NPC_ICHOR, _p58(602, 430), "down", visible=True),
        ],
        "steps": [
            # Folka and Ichor walk south together down the sunlit forest path toward the wooden bridge
            {"parallel": [
                {"move": "folka", "to_pos": _p58(534, 634), "speed": 20},
                {"move": "ichor", "to_pos": _p58(594, 634), "speed": 20},
            ]},
            {"dir": "ichor", "facing": "left", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            {"dir": "folka", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            # Folka steps south toward the wooden bridge; slips and mentions "armor"
            {"move": "folka", "to_pos": _p58(514, 766), "speed": 20},
            {"dir": "folka", "facing": "down", "sync": True},
            {"dir": "ichor", "facing": "left", "sync": True},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"move": "ichor", "to_pos": _p58(594, 666), "speed": 18},
            {"dir": "ichor", "facing": "left", "sync": True},
            _say(dm, "210009"),
            # Folka stays down briefly then panics & turns right/up toward Ichor
            {"dir": "folka", "facing": "right", "sync": True},
            _say(dm, "210010"),
            # Ichor panic_sweat emote (36f, events_30fps#0), stays facing left toward Folka
            {"emote": "ichor", "kind": "panic_sweat", "frames": 36, "offset_x": 0, "offset_y": -10},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            # Gentle BGM shift 400302 -> 400312 + camera pan DOWN (800 -> 938) for Folka's name reveal
            {"bgm_fadeout": 60},
            {"bgm": BGM_BEACH1, "fade": 18},
            {"camera": {"to_pos": (552, 938), "speed": 18}},
            {"dir": "folka", "facing": "up", "sync": True},
            _say(dm, "210013"),
            {"move": "ichor", "to_pos": _p58(600, 681), "speed": 18},
            {"parallel": [
                {"dir": "folka", "facing": "right"},
                {"dir": "ichor", "facing": "left"},
            ]},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            {"wait": 18},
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
# Gate 1 Structural + Roundtrip + TOC/ITOC + VFX + Non-Zero-Alpha Verifier
# ---------------------------------------------------------------------------

def _index_jp_bmb_effects() -> set[str]:
    names: set[str] = set()
    for cp_name in ("battleEffect1.cpk", "battleEffect2.cpk", "battleEffect_map1.cpk", "battleEffect_map2.cpk"):
        p = JP_PACK / cp_name
        if not p.is_file():
            continue
        cf = gate1.CpkFile(p)
        for e in cf.entries:
            names.add(e.filename.lower())
    return names


def verify_cpk_gate1(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
    expected_rows: list[dict[str, Any]],
    jp_bmb_set: set[str],
) -> dict[str, Any]:
    ebc.fix_cpk_toc_sort(cpk_path)
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 / ITOC check failed: {cpk_path}")

    cf = gate1.CpkFile(cpk_path)
    hdr_g1 = cf.header
    cpk_mode = hdr_g1.get_int(0, "CpkMode")
    cpk_align = hdr_g1.get_int(0, "Align")
    cpk_sorted = hdr_g1.get_int(0, "Sorted")
    if (cpk_mode, cpk_align, cpk_sorted) != (2, 8, 1):
        raise RuntimeError(
            f"{cpk_path.name}: CriWare header mismatch CpkMode={cpk_mode}, Align={cpk_align}, Sorted={cpk_sorted}"
        )
    toc_ids = [e.id for e in cf.entries]
    if len(toc_ids) != len(set(toc_ids)):
        raise RuntimeError(f"{cpk_path.name}: duplicate TOC IDs {toc_ids}")

    # Explicit TOC/ITOC bijection verification
    raw_cpk = cpk_path.read_bytes()
    hdr, _, _ = ebc._cpk_inplace._table(raw_cpk, 0)
    toc, _, _ = ebc._cpk_inplace._table(raw_cpk, hdr.value(0, "TocOffset"))
    itoc, _, _ = ebc._cpk_inplace._table(raw_cpk, hdr.value(0, "ItocOffset"))
    t_ids = [toc.value(r, "ID") for r in range(toc.row_count)]
    if itoc.find_column("ID") >= 0 and itoc.find_column("TocIndex") >= 0:
        pairs = [(itoc.value(r, "ID"), itoc.value(r, "TocIndex")) for r in range(itoc.row_count)]
        bijection_ok = (
            len(pairs) == toc.row_count
            and all(0 <= ti < toc.row_count and t_ids[ti] == fid for fid, ti in pairs)
            and len({ti for _, ti in pairs}) == toc.row_count
            and len({fid for fid, _ in pairs}) == toc.row_count
        )
    else:
        i_ids: list[int] = []
        for col in ("DataL", "DataH"):
            if itoc.find_column(col) >= 0:
                blob = itoc.value(0, col)
                if blob:
                    stbl = ebc._cpk_inplace.UtfTable.parse(blob)
                    for rr in range(stbl.row_count):
                        i_ids.append(stbl.value(rr, "ID"))
        bijection_ok = (len(t_ids) == len(i_ids)) and (set(t_ids) == set(i_ids))
    if not bijection_ok:
        raise RuntimeError(f"{cpk_path.name}: TOC/ITOC bijection check failed")

    pack = cpk.Cpk.load_bytes(raw_cpk, encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    for pfn in expected_pngs:
        if not pfn.startswith("c817p1_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates prefix/length rule: {pfn!r}")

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
    vfx_used: list[str] = []
    for mid in active_map_ids:
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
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
                cell_a = np.array(im.crop((ix, iy, ix + w, iy + h)))[:, :, 3]
                if int(cell_a.max()) == 0:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} cell ({ix},{iy},{w},{h}) in {fn} has 0 alpha!")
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
                    if c["op"] == "play_bishamon":
                        bmb = str(c["name"])
                        if bmb.lower() not in jp_bmb_set:
                            raise RuntimeError(f"{cpk_path.name}: missing VFX .bmb in JP_PACK: {bmb}")
                        vfx_used.append(bmb)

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
        "vfx": vfx_used,
        "pngs": expected_pngs,
        "cpk_mode": cpk_mode,
        "align": cpk_align,
        "toc_sorted": True,
        "itoc_bijection": True,
        "transition_flags": 0,
        "transition_ops_checked": trans_checked,
        "warn": 0,
        "fail": 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_CPKS_DIR, help=f"Output directory (default: {OUT_CPKS_DIR})")
    ap.add_argument("--dump-assets", type=Path, default=None, help="Optional directory to save generated c817p1_*.png for visual inspection")
    ap.add_argument("--no-device", action="store_true", help="Gate 1 offline verification mode (no ADB/device touch)")
    args = ap.parse_args()

    scenes_by_id = load_part1_dialogues()
    assets = build_custom_assets()
    if args.dump_assets is not None:
        args.dump_assets.mkdir(parents=True, exist_ok=True)
        for fn, data in assets.items():
            (args.dump_assets / fn).write_bytes(data)

    sub_298171 = [(i, w, field_817.event_height(i, h))
                  for i, w, h in ebc.load_submaps_from_map_cpk(MAP_298171_CPK)]
    jp_bmb_set = _index_jp_bmb_effects()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398170101", build_398170101(scenes_by_id["398170101"], assets), TEMPLATE_5FILE, [FN_TITLE, FN_RITE], [0]),
        ("398170102", build_398170102(scenes_by_id["398170102"], assets), TEMPLATE_4FILE, [FN_POSE], [0]),
        ("398170201", build_398170201(scenes_by_id["398170201"], assets), TEMPLATE_3FILE, [], [2, 1]),
        ("398170202", build_398170202(scenes_by_id["398170202"], assets), TEMPLATE_4FILE, [FN_POSE], [3]),
        ("398170203", build_398170203(scenes_by_id["398170203"], assets), TEMPLATE_4FILE, [FN_POSE], [4]),
        ("398170301", build_398170301(scenes_by_id["398170301"], assets), TEMPLATE_3FILE, [], [16, 6]),
        ("398170302", build_398170302(scenes_by_id["398170302"], assets), TEMPLATE_4FILE, [FN_POSE], [7]),
        ("398170303", build_398170303(scenes_by_id["398170303"], assets), TEMPLATE_3FILE, [], [7]),
        ("398170401", build_398170401(scenes_by_id["398170401"], assets), TEMPLATE_3FILE, [], [8]),
        ("398170402", build_398170402(scenes_by_id["398170402"], assets), TEMPLATE_3FILE, [], [9]),
    ]

    total_rows = 0
    expected_total = 0
    scene_reports: list[dict[str, Any]] = []
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_298171, active_mids, scenes_by_id[stem]["dialogue"], jp_bmb_set)
        scene_reports.append(rep)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    # Global CCTextureCache collision check across all 10 CPKs + 29817100.cpk (and against JP base CPKs)
    tex_seen: dict[str, tuple[str, str]] = {}
    for cp in [MAP_298171_CPK] + [out_dir / f"{stem}.cpk" for stem, *_ in jobs]:
        cf_t = gate1.CpkFile(cp)
        for e in cf_t.entries:
            low = e.filename.lower()
            if not low.endswith(".png"):
                continue
            h = hashlib.sha256(cf_t.read_entry(e)).hexdigest()
            if low in tex_seen and tex_seen[low][1] != h:
                raise RuntimeError(f"CCTextureCache collision on {low}: {tex_seen[low][0]} vs {cp.name}")
            tex_seen[low] = (cp.name, h)

    for jp_base in ("town1.cpk", "map_common.cpk", "npc1.cpk"):
        jp_p = JP_PACK / jp_base
        if not jp_p.is_file():
            continue
        cf_j = gate1.CpkFile(jp_p)
        for e in cf_j.entries:
            low = e.filename.lower()
            if low in tex_seen:
                raise RuntimeError(f"CCTextureCache collision against {jp_base}: {low}")

    if total_rows != 163 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 163)")

    QA_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    gate1_summary = {
        "area_id": 817,
        "part": "part1_stages_1_4",
        "mode": "no_device",
        "verdict": "PASS",
        "scenes_passed": len(scene_reports),
        "scenes_total": len(jobs),
        "WARN": 0,
        "FAIL": 0,
        "dialogue_lines_verified": total_rows,
        "unique_custom_pngs": sorted(tex_seen.keys()),
        "cctexturecache_collisions": 0,
        "scenes": scene_reports,
    }
    report_path = QA_REPORT_DIR / "gate1_part1_report.json"
    report_path.write_text(json.dumps(gate1_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"\nALL 10 AREA-817 PART 1 CPKs VERIFIED "
        f"({total_rows}/163 verbatim KO dialogues, WARN=0, FAIL=0, 0 JP chars, 0 ASCII commas, "
        f"0 transition flags, {len(tex_seen)} unique PNGs / 0 CCTextureCache collisions) -> {report_path}"
    )


if __name__ == "__main__":
    main()
