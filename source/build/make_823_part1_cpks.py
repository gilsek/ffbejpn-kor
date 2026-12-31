#!/usr/bin/env python3
"""Compile Area 823 (불꽃의 대장장이 / 炎の鍛冶職人 · Ignacio) Part 1 scenes (Stages 1-4).

All 10 scenes run on approved custom map CPK `build/out/story_reconstruct/823/29823100.cpk`
and output to `build/out/story_reconstruct/823/cpks/398230xxx.cpk`:
  1. 398230101.cpk (St1 단골 의뢰:          sm00, 18 dlgs, BGM 400212, event_title)
  2. 398230102.cpk (St1 완성:               sm00,  6 dlgs, BGM 400212)
  3. 398230103.cpk (St1 대장장이의 자부심:  sm00, 23 dlgs, BGM 400212 -> 400315)
  4. 398230201.cpk (St2 수라의 대륙:        sm00, 11 dlgs, BGM 400212)
  5. 398230202.cpk (St2 전사와 무기와 완벽 로봇: sm01, 50 dlgs, BGM 400209 -> 400203)
  6. 398230301.cpk (St3 열의·도전:          sm01, 11 dlgs, BGM 400317 -> 400315)
  7. 398230302.cpk (St3 불굴의 마음:        sm02->sm03->sm04->sm05, 6 dlgs, BGM 400315)
  8. 398230303.cpk (St3 새로운 문제:        sm02, 10 dlgs, BGM 400328->400102->silence->400102)
  9. 398230401.cpk (St4 무뢰한 여자:        sm06, 14 dlgs, BGM 400302 -> 400320)
 10. 398230402.cpk (St4 인연:               sm06, 23 dlgs, BGM 400317->400203->400317->400315)

Total: 172/172 verbatim KO dialogue lines from:
  - translations/story-reconstruct/823_s1_s2_dialogues.json (108 lines)
  - translations/story-reconstruct/823_s3_s4_dialogues.json (64 lines)

Unique CCTextureCache-safe asset prefix: `c823p1_` (<= 15 chars, zero collisions).
All special pose and weapon prop sprites are extracted 100% deterministically from
genuine JP CPKs (`npc1.cpk`, `402110402.cpk`, `550512102.cpk`).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_823_part1_cpks.py
"""
from __future__ import annotations

import argparse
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

from story_backgrounds.fields.field_823 import event_height  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_823_DIR = ROOT / "build" / "out" / "story_reconstruct" / "823"
OUT_CPKS_DIR = OUT_823_DIR / "cpks"
MAP_298231_CPK = OUT_823_DIR / "29823100.cpk"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (>= 15 chars)

# Unique CCTextureCache-safe custom PNG filenames (prefix c823p1_, <= 15 chars)
FN_TRAIN = "c823p1_trn.png"  # montage-only atlas, separate texture cache key
FN_TITLE = "c823p1_tit.png"   # 14 chars: 640x96 gold-flame Korean title banner '불꽃의 대장장이'
FN_POSE = "c823p1_pose.png"   # 15 chars: 580x348 genuine JP CPK pose & weapon atlas
FN_GLOW = "c823p1_glow.png"   # Extended atlas for the three blade glints only

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_GATHERING = "la102_event_gathering.acb"           # 400102
BGM_PORTTOWN = "la203_town_porttown.acb"              # 400203
BGM_TOWN_D = "la209_la2_a001_town_D.acb"              # 400209
BGM_TOWN_O = "la212_la2_a004_town_O.acb"              # 400212
BGM_FOREST1 = "la302_dungeon_forest1.acb"             # 400302
BGM_MOUNTAINS1 = "la315_dungeon_mountains1.acb"       # 400315
BGM_RUINS1 = "la317_dungeon_ruins1.acb"               # 400317
BGM_FORTRESS1 = "la320_dungeon_fortress1.acb"         # 400320
BGM_BATTLE_LA07 = "la328_la2_a009_battle_la01_007.acb"  # 400328

# Verified native NPC IDs (100% matched against npc1.cpk)
NPC_IGNACIO = 100010000     # 116x116 (464x464) Ignacio
NPC_WAYHEM = 100017300      # 58x58   (232x232) Wayhem
NPC_PNK2 = 100017400        # 58x58   (290x232) PNK-2
NPC_SUZUME = 100017500      # 58x58   (232x232) Suzume

# Verified native extras (100% matched against npc1.cpk)
NPC_ASPIRING = 200101000    # Aspiring Soldier (101, 103)
NPC_CHATTY = 200101200      # Chatty Man (201) & bottom stallkeeper (202)
NPC_ALDORE = 200100400      # Aldore Soldier 1 & 2 (202)
NPC_SHOP_MAN = 200101210    # Right-stall weapon shopkeeper (202)
NPC_FIGHTER_GY = 200107400  # Spiky brown hair gray-armor fighter (202, 301)
NPC_THUG_RED = 200102710    # Spiky orange hair red-scarf fighter/thug (202, 401, 402)
NPC_THUG_GRN = 200102700    # Green-bandana fighter/thug (202, 401)
NPC_WOMAN_RED = 200102740   # Red-haired blue-vest woman (202)
NPC_THUG_BLU = 200101800    # Blue-haired leather-armor fighter/thug leader (202, 401, 402)
NPC_MERCH_GY = 200101920    # Gray-haired townsman (202)
NPC_CAVALIER = 200104000    # Red plumed cavalier hat passerby (202)
NPC_THUG_TUNIC = 200107500  # Dark-haired green-tunic fighter/thug (202, 401, 402)
NPC_STALL_GIRL = 200102100  # Apron stallkeeper girl under awning (202)
NPC_HOOD_MAGE = 200105030   # Blue-hooded passerby (202, 301)

# Pose & weapon atlas coordinates in c823p1_pose.png (580x348)
# Row 0 (y=0, 116x116 Ignacio poses)
POSE_IG_RAISE = (0, 0)       # 116x116 arm raised high
POSE_IG_LAUGH1 = (116, 0)    # 116x116 laughing hands on hips (frame 1)
POSE_IG_CHEER = (232, 0)     # 116x116 fist-pump cheering
POSE_IG_HAM_UP = (348, 0)    # 116x116 hammering left (up)
POSE_IG_HAM_DN = (464, 0)    # 116x116 hammering left (strike down)
# Row 1 (y=116, 116x116 Ignacio running/climbing/laugh2 poses)
POSE_IG_CLIMB1 = (0, 116)    # 116x116 waterfall climb frame 1
POSE_IG_CLIMB2 = (116, 116)  # 116x116 waterfall climb frame 2
POSE_IG_RUN_DN = (232, 116)  # 116x116 running down (from npc100010050.png)
POSE_IG_RUN_LT = (348, 116)  # 116x116 running left (from npc100010050.png)
POSE_IG_LAUGH2 = (464, 116)  # 116x116 laughing hands on hips (frame 2)
# Row 2a (y=232, 58x58 weapons & props & 58x58 poses)
PROP_SWD_V = (0, 232)        # 58x58 broadsword vertical (on anvil 102)
PROP_KAT_V = (58, 232)       # 58x58 silver katana vertical (on anvil 302/303)
PROP_GLOW_V = (116, 232)     # 58x58 glowing cyan katana vertical (on anvil 303)
PROP_HOT_V = (174, 232)      # 58x58 red-hot blade vertical (at quench pool 303)
PROP_SWD_TILT = (232, 232)   # 58x58 broadsword tilted (raised in hand 102)
PROP_KAT_TILT = (290, 232)   # 58x58 silver katana tilted (raised in hand 302)
POSE_SUZ_READY = (348, 232)  # 58x58 Suzume holding dull katana ready (401/402)
POSE_THUG_DN = (406, 232)    # 58x58 knocked-out green-bandana thug (402)
POSE_RED_DN = (464, 232)
POSE_TUNIC_DN = (522, 232)
# Row 2b (y=290, 116x58 Suzume drawn dull katana)
POSE_SUZ_DRAW = (0, 290)     # 116x58 Suzume drawing dull katana (401/402)

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Coordinate & actor helpers (calibrated to alpha centroids at scale=186)
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 58x58 scale=186 actor."""
    return (int(round(cx - 53.0)), int(round(cy - 56.0)))


def _p116(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 116x116 scale=186 actor."""
    return (int(round(cx - 107.0)), int(round(cy - 114.0)))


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
        "anime_setting": anime_setting,
    }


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


def load_part1_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("823_s1_s2_dialogues.json", "823_s3_s4_dialogues.json"):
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
# Deterministic Custom Asset Builders (100% genuine JP CPK art + Korean title)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _extract_png_from_cpk(cpk_path: Path, filename: str) -> Image.Image:
    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
    for e in pack.file_infos():
        if e.filename.lower() == filename.lower():
            data = pack.file_bytes(e.toc_index)
            try:
                im = Image.open(io.BytesIO(data)).convert("RGBA")
                return im
            except Exception:
                dec = extract_cpk_files(cpk_path, {e.filename})[e.filename]
                return Image.open(io.BytesIO(dec)).convert("RGBA")
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def render_title_823_ko_bytes(title: str = "불꽃의 대장장이") -> bytes:
    """Render 640x96 molten gold-orange flame Korean banner matching JP town1.cpk/eventname_823.png."""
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

    # Soft dark charcoal drop shadow matching eventname_823.png
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(21))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(8)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [14.0, 8.0, 4.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.92, 0.0, 1.0) * 255.0

    # Thick dark-bronze / black outline + warm gold rim
    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_gold = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    rim_inner = np.array(mask_bold.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    # Molten bright-yellow -> rich gold -> fiery orange-red gradient matching eventname_823.png
    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.25, 0.55, 0.82, 1.0], dtype=np.float32)
    cols = np.array([
        [255, 248, 128],
        [255, 224,  28],
        [252, 168,  10],
        [224,  86,   6],
        [180,  42,   4],
    ], dtype=np.float32)
    grad = np.zeros((sh, sw, 3), dtype=np.float32)
    for c in range(3):
        grad[:, :, c] = np.interp(t[:, 0], stops, cols[:, c])[:, None]

    # Deterministic forge-ember texture
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    ember = 0.5 + 0.5 * np.sin(xx * 0.055 + np.sin(yy * 0.07) * 2.1)
    grad = np.clip(grad + (ember[:, :, None] - 0.5) * 30.0, 0, 255)

    eroded_up = np.zeros_like(m)
    eroded_up[4:, :] = m[:-4, :]
    top_bevel = np.clip(m - eroded_up, 0.0, 1.0)
    eroded_dn = np.zeros_like(m)
    eroded_dn[:-4, :] = m[4:, :]
    bot_bevel = np.clip(m - eroded_dn, 0.0, 1.0)
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 55.0 - bot_bevel[:, :, None] * 40.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    layer_outer = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_outer[:, :, :3] = [18.0, 10.0, 4.0]
    layer_outer[:, :, 3] = rim_outer * 255.0

    layer_gold = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_gold[:, :, :3] = [138.0, 92.0, 18.0]
    layer_gold[:, :, 3] = rim_gold * 220.0

    layer_inner = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_inner[:, :, :3] = [32.0, 14.0, 4.0]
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


def build_pose_atlas_bytes() -> bytes:
    """Build 580x348 genuine JP CPK pose & weapon atlas (0 video crops)."""
    ig_sp = _extract_png_from_cpk(JP_PACK / "402110402.cpk", "npc100010001.png")
    ig_run = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100010050.png")
    suz_sp = _extract_png_from_cpk(JP_PACK / "402110402.cpk", "npc100017501.png")
    thug_dn = _extract_png_from_cpk(JP_PACK / "550512102.cpk", "npc200102701.png")

    atlas = Image.new("RGBA", (580, 348), (0, 0, 0, 0))

    def paste_crop(src: Image.Image, sx: int, sy: int, w: int, h: int, dx: int, dy: int) -> None:
        atlas.paste(src.crop((sx, sy, sx + w, sy + h)), (dx, dy))

    # Row 0 (y=0, 116x116)
    paste_crop(ig_sp, 348, 406, 116, 116, *POSE_IG_RAISE)
    paste_crop(ig_sp, 696, 522, 116, 116, *POSE_IG_LAUGH1)
    paste_crop(ig_sp, 812, 638, 116, 116, *POSE_IG_CHEER)
    paste_crop(ig_sp, 0, 870, 116, 116, *POSE_IG_HAM_UP)
    paste_crop(ig_sp, 232, 870, 116, 116, *POSE_IG_HAM_DN)

    # Row 1 (y=116, 116x116)
    paste_crop(ig_sp, 696, 406, 116, 116, *POSE_IG_CLIMB1)
    paste_crop(ig_sp, 812, 406, 116, 116, *POSE_IG_CLIMB2)
    paste_crop(ig_run, 0, 0, 116, 116, *POSE_IG_RUN_DN)
    paste_crop(ig_run, 0, 232, 116, 116, *POSE_IG_RUN_LT)
    paste_crop(ig_sp, 812, 522, 116, 116, *POSE_IG_LAUGH2)

    # Row 2a (y=232, 58x58)
    paste_crop(ig_sp, 754, 812, 58, 58, *PROP_SWD_V)
    paste_crop(ig_sp, 696, 812, 58, 58, *PROP_KAT_V)
    # Add soft cyan-white aura behind glowing cyan katana (398230303 completion glow)
    glow_src = ig_sp.crop((870, 812, 928, 870))
    aura = glow_src.split()[3].filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(4))
    aura_im = Image.new("RGBA", (58, 58), (195, 255, 255, 0))
    aura_arr = np.array(aura_im)
    aura_arr[:, :, 3] = np.clip(np.array(aura, dtype=np.float32) * 0.90, 0, 255).astype(np.uint8)
    glow_comp = Image.alpha_composite(Image.fromarray(aura_arr, mode="RGBA"), glow_src)
    atlas.paste(glow_comp, PROP_GLOW_V)

    paste_crop(ig_sp, 812, 812, 58, 58, *PROP_HOT_V)
    paste_crop(ig_sp, 754, 754, 58, 58, *PROP_SWD_TILT)
    paste_crop(ig_sp, 696, 754, 58, 58, *PROP_KAT_TILT)
    paste_crop(suz_sp, 290, 0, 58, 58, *POSE_SUZ_READY)
    paste_crop(thug_dn, 0, 0, 58, 58, *POSE_THUG_DN)

    # Row 2b (y=290, 116x58)
    paste_crop(suz_sp, 232, 58, 116, 58, *POSE_SUZ_DRAW)

    return _png_bytes(np.array(atlas))


def build_custom_assets() -> dict[str, bytes]:
    return {
        FN_TITLE: render_title_823_ko_bytes("불꽃의 대장장이"),
        FN_POSE: build_pose_atlas_bytes(),
    }


# ---------------------------------------------------------------------------
# Multi-chunk document merger (for 398230302 4-submap montage & uniform packing)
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
# 1. Scene 398230101 — 단골 의뢰 (sm00, 18 dlgs, BGM 400212, event_title)
# ---------------------------------------------------------------------------

def build_398230101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_TITLE}]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (10, 18),
        "start_dir": "up",
        "camera": {"pos": (607, 1222)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("soldier", 200001, NPC_ASPIRING, _p58(607, 1180), "up", visible=True),
            _npc("ignacio", 200002, NPC_IGNACIO, _p116(465, 580), "down", size=(116, 116), visible=False),
        ],
        "steps": [
            # Intro: Aspiring Soldier enters shop from doorway
            {"wait": 12},
            {"move": "soldier", "to_pos": _p58(607, 982), "speed": 14},
            {"wait": 24},
            {"dir": "soldier", "facing": "right", "sync": True},
            {"wait": 36},
            {"dir": "soldier", "facing": "left", "sync": True},
            {"wait": 24},
            {"letterbox": True},
            _say(dm, "210001"),
            # Startled jump / turn on "으악!?"
            {"dir": "soldier", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210002"),
            {"dir": "soldier", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210003"),
            # Camera pans UP (607,1222 -> 607,1104) while Ignacio walks out from forge behind counter
            {"camera": {"to_pos": (607, 1104), "speed": 14}},
            {"show": "ignacio", "sync": True},
            {"move": "ignacio", "to_pos": _p116(465, 705), "speed": 18},
            {"move": "ignacio", "to_pos": _p116(607, 705), "speed": 18},
            {"dir": "ignacio", "facing": "down", "sync": True},
            {"wait": 14},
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
            # EN 57.8–59.7: leave through the upper aisle. The counter is
            # continuous, and he re-enters from the left at 71.5, not through it.
            {"parallel": [
                _say(dm, "210010"),
                # Clear the anvil before turning. 142 units at 1.8 per frame.
                {"move": "ignacio", "to_pos": _p116(465, 705), "speed": 18},
                {"wait": 80},
                {"move": "ignacio", "to_pos": _p116(465, 340), "speed": 36},
            ]},
            {"hide": "ignacio"},
            {"teleport": "ignacio", "to_pos": _p116(200, 960)},
            _say(dm, "210011"),
            {"show": "ignacio"},
            {"move": "ignacio", "to_pos": _p116(465, 960), "speed": 14},
            {"parallel": [
                {"dir": "soldier", "facing": "left"},
                {"dir": "ignacio", "facing": "right"},
            ]},
            {"wait": 8},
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
            # Ignacio exits out the shop doorway; soldier turns down watching him go
            {"move": "ignacio", "to_pos": _p116(465, 1020), "speed": 22},
            {"parallel": [
                {"move": "ignacio", "to_pos": _p116(607, 1020), "speed": 22},
                {"wait": 16},
                {"dir": "soldier", "facing": "down"},
            ]},
            {"parallel": [
                {"camera": {"to_pos": (607, 800), "speed": 16}},
                {"move": "ignacio", "to_pos": _p116(607, 1400), "speed": 26},
            ]},
            {"hide": "ignacio", "sync": True},
            {"wait": 30},
            # Episode title banner '불꽃의 대장장이'
            {"letterbox": False},
            {"wait": 18},
            {"event_title": FN_TITLE, "frames": 150},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_TITLE: assets[FN_TITLE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 2. Scene 398230102 — 완성 (sm00, 6 dlgs, BGM 400212)
# ---------------------------------------------------------------------------

_ANVIL_LIGHT = [(i % 10 * 58, 708 + i // 10 * 58) for i in range(18)]


def _smith_glints(png: bytes, *, tilted: bool = False) -> bytes:
    """The bright core spans about 40 pixels in the 280-wide reference."""
    atlas = np.zeros((824 if tilted else 708, 580, 4), np.uint8)
    atlas[:348] = np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))
    y, x = np.mgrid[-60:60, -136:136]
    radius = np.hypot(x, y)
    rays = np.minimum(abs(x), np.abs(abs(x) - abs(y)) * .95)
    sizes = (.42, .82, 1., .90, .78, .40) if tilted else (.38, .72, 1., .84, .50, .24)
    for i, size in enumerate(sizes):
        if tilted:
            # The completed katana fans gold light out from behind the blade.
            angle = np.arctan2(y, x) + .61
            spokes = np.maximum(0, np.cos(10 * angle)) ** 6
            intensity = np.exp(-radius ** 2 / (170 * size ** 2))
            intensity += (.26 + .74 * spokes) * np.maximum(0, 1 - radius / (60 * size))
        else:
            intensity = np.exp(-radius ** 2 / (450 * size ** 2))
            intensity += np.exp(-rays ** 2 / (3 * size)) * np.maximum(0, 1 - radius / (58 * size))
            intensity += np.exp(-y ** 2 / (3 * size)) * np.maximum(0, 1 - abs(x) / (136 * size))
        left, top = i % 2 * 272, 348 + i // 2 * 120
        cell = atlas[top:top+120, left:left+272]
        cell[:, :, :3] = (255, 235, 165)
        cell[intensity > .58, :3] = (255, 255, 245)
        cell[:, :, 3] = np.minimum(255, intensity * 365)
    if tilted:
        # JP 710–713 s: two wisps curl around the stationary blade, then recede.
        y, x = np.mgrid[-29:29, -29:29]
        for i, (left, top) in enumerate(_ANVIL_LIGHT):
            phase = (i + .5) / len(_ANVIL_LIGHT)
            light = np.zeros_like(x, dtype=float)
            for offset in (0, np.pi):
                for trail in range(5):
                    angle = phase * 3 * np.pi + offset - trail * .26
                    dx = x - 10 * np.cos(angle)
                    dy = y - 4 - 13 * np.sin(angle)
                    light += np.exp(-(dx**2 / 28 + dy**2 / 54)) * (.72 ** trail)
            cell = atlas[top:top+58, left:left+58]
            cell[:, :, :3] = (227, 255, 255)
            cell[:, :, 3] = np.minimum(245, light * 170 * np.sin(np.pi * phase))
    return _png_bytes(atlas)


def _glint(name: str, eid: int, anchor: tuple[int, int], hold: int = 5):
    # Preserve the old 58x58 @ 186% centre when expanding the light at 229%.
    pos = (anchor[0] + 54 - 311, anchor[1] + 54 - 137)
    poses = [_obj(f"{name}{i}", eid+i, 1, pos, (272, 120), (i % 2 * 272, 348 + i // 2 * 120),
                  visible=False, layer=3, scale=229) for i in range(6)]
    steps = [{"show": name+"0", "sync": False}]
    for i in range(5):
        steps.extend([{"wait": hold}, {"swap_pose": (f"{name}{i}", f"{name}{i+1}"), "sync": False}])
    return poses, [*steps, {"wait": hold}, {"hide": name+"5"}]


def build_398230102(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    hammer, hammer_flash = _glint("forge", 200007, _p116(729, 580))
    blade, blade_flash = _glint("blade", 200013, _p58(724, 484))
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_GLOW}]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (11, 10),
        "start_dir": "left",
        "camera": {"pos": (446, 768)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": True,
        "actors": [
            _npc("ignacio", 200001, NPC_IGNACIO, _p116(729, 580), "left", size=(116, 116), visible=False),
            _obj("ig_ham_up", 200002, 1, _p116(729, 580), (116, 116), POSE_IG_HAM_UP, visible=True),
            _obj("ig_ham_dn", 200003, 1, _p116(729, 580), (116, 116), POSE_IG_HAM_DN, visible=False),
            _obj("ig_raise", 200004, 1, _p116(729, 580), (116, 116), POSE_IG_RAISE, visible=False),
            _obj("swd_anvil", 200005, 1, _p58(646, 588), (58, 58), PROP_SWD_V, visible=True, layer=3),
            _obj("swd_up", 200006, 1, _p58(724, 484), (58, 58), PROP_SWD_TILT, visible=False, layer=3),
            *hammer, *blade,
        ],
        "steps": [
            # Pan right across upper forge while Ignacio hammers broadsword on anvil
            {"parallel": [
                {"camera": {"to_pos": (667, 768), "speed": 15}},
                {"wait": 24},
                {"swap_pose": ("ig_ham_up", "ig_ham_dn")},
                {"wait": 14},
                {"swap_pose": ("ig_ham_dn", "ig_ham_up")},
                {"wait": 20},
                {"swap_pose": ("ig_ham_up", "ig_ham_dn")},
                {"wait": 14},
                {"swap_pose": ("ig_ham_dn", "ig_ham_up")},
            ]},
            *hammer_flash,
            # EN 119–122 s: the hammer comes down as the first line opens.
            {"parallel": [
                _say(dm, "210001"),
                {"wait": 12},
                {"swap_pose": ("ig_ham_up", "ig_ham_dn")},
            ]},
            {"swap_pose": ("ig_ham_dn", "ignacio")},
            {"dir": "ignacio", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dm, "210002"),
            # Ignacio lifts the finished broadsword high overhead
            {"wait": 8},
            {"parallel": [
                {"hide": "swd_anvil"},
                {"swap_pose": ("ignacio", "ig_raise")},
                {"show": "swd_up"},
            ]},
            *blade_flash,
            # EN 128.9–129.7 s: lower the blade and turn during line three.
            {"parallel": [
                _say(dm, "210003"),
                {"wait": 18},
                {"hide": "swd_up"},
                {"swap_pose": ("ig_raise", "ignacio")},
                {"dir": "ignacio", "facing": "down"},
                {"wait": 28},
                {"dir": "ignacio", "facing": "left"},
            ]},
            {"wait": 12},
            _say(dm, "210004"),
            {"wait": 12},
            {"dir": "ignacio", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_GLOW: _smith_glints(assets[FN_POSE])},
        tellers,
    )


# ---------------------------------------------------------------------------
# 3. Scene 398230103 — 대장장이의 자부심 (sm00, 23 dlgs, BGM 400212 -> 400315)
# ---------------------------------------------------------------------------

def build_398230103(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (10, 18),
        "start_dir": "up",
        "camera": {"pos": (607, 1222)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": True,
        "actors": [
            _npc("ignacio", 200001, NPC_IGNACIO, _p116(508, 825), "down", size=(116, 116)),
            _npc("soldier", 200002, NPC_ASPIRING, _p58(607, 1180), "up", visible=True),
            _obj("ig_laugh1", 200003, 1, _p116(510, 960), (116, 116), POSE_IG_LAUGH1, visible=False),
            _obj("ig_laugh2", 200004, 1, _p116(510, 960), (116, 116), POSE_IG_LAUGH2, visible=False),
        ],
        "steps": [
            {"wait": 12},
            {"move": "soldier", "to_pos": _p58(607, 982), "speed": 14},
            {"wait": 12},
            _say(dm, "210001"),
            # Ignacio steps down to stand beside Aspiring Soldier
            {"parallel": [
                {"move": "ignacio", "to_pos": _p116(510, 960), "speed": 18},
                {"dir": "soldier", "facing": "left"},
            ]},
            {"dir": "ignacio", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # Emote: Ignacio question (?) at 172.7s
            {"wait": 16},
            {"emote": "ignacio", "kind": "question", "frames": 50, "offset_x": 0, "offset_y": -18},
            {"wait": 24},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            # Ignacio laughing pose (d09..d10)
            {"swap_pose": ("ignacio", "ig_laugh1")},
            {"wait": 8},
            _say(dm, "210009"),
            {"swap_pose": ("ig_laugh1", "ig_laugh2")},
            {"wait": 8},
            _say(dm, "210010"),
            {"swap_pose": ("ig_laugh2", "ignacio")},
            {"dir": "ignacio", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            # Emote: Aspiring Soldier panic_sweat at 213.4s
            {"wait": 14},
            {"emote": "soldier", "kind": "panic_sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            # BGM shifts to passionate blacksmith pride theme (400315)
            {"bgm_fadeout": 60},
            {"wait": 24},
            {"bgm": BGM_MOUNTAINS1, "fade": 20},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            {"wait": 10},
            _say(dm, "210017"),
            # Ignacio steps slightly closer right
            {"move": "ignacio", "to_pos": _p116(530, 960), "speed": 18},
            {"dir": "ignacio", "facing": "right", "sync": True},
            _say(dm, "210018"),
            {"wait": 10},
            _say(dm, "210019"),
            # Soldier flinches down on "윽!"
            {"dir": "soldier", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 10},
            _say(dm, "210021"),
            {"dir": "soldier", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dm, "210022"),
            {"wait": 10},
            _say(dm, "210023"),
            # Tail: Ignacio laughs + simultaneous smile emotes on both!
            {"teleport": "ig_laugh1", "to_pos": _p116(530, 960)},
            {"swap_pose": ("ignacio", "ig_laugh1")},
            {"wait": 16},
            {"parallel": [
                {"emote": "ig_laugh1", "kind": "smile", "frames": 60, "offset_x": 0, "offset_y": -18},
                {"emote": "soldier", "kind": "smile", "frames": 60, "offset_x": 0, "offset_y": -10},
            ]},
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
# 4. Scene 398230201 — 수라의 대륙 (sm00, 11 dlgs, BGM 400212)
# ---------------------------------------------------------------------------

def build_398230201(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (10, 18),
        "start_dir": "up",
        "camera": {"pos": (607, 1222)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 10},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": True,
        "actors": [
            _npc("ignacio", 200001, NPC_IGNACIO, _p116(607, 715), "down", size=(116, 116)),
            _npc("chatty", 200002, NPC_CHATTY, _p58(548, 1020), "up"),
            _obj("ig_cheer", 200003, 1, _p116(607, 715), (116, 116), POSE_IG_CHEER, visible=False),
        ],
        "steps": [
            # Pan UP (607,1222 -> 607,1045) while Chatty Man walks up to counter
            {"parallel": [
                {"camera": {"to_pos": (607, 1045), "speed": 22}},
                {"move": "chatty", "to_pos": _p58(548, 895), "speed": 18},
            ]},
            {"dir": "chatty", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dm, "210001"),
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
            {"wait": 16},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"dir": "chatty", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dm, "210009"),
            # Ignacio fist-pump cheer ("좋았어! 목적지는 비섹트럼이다!")
            {"swap_pose": ("ignacio", "ig_cheer")},
            {"wait": 8},
            _say(dm, "210010"),
            # Ignacio dashes left around anvil and exits out upper-left forge room
            {"swap_pose": ("ig_cheer", "ignacio")},
            {"move": "ignacio", "to_pos": _p116(465, 715), "speed": 34},
            {"move": "ignacio", "to_pos": _p116(465, 420), "speed": 36},
            {"hide": "ignacio", "sync": True},
            {"wait": 24},
            {"dir": "chatty", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210011"),
            {"wait": 30},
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
# 5. Scene 398230202 — 전사와 무기와 완벽 로봇 (sm01, 50 dlgs, BGM 400209 -> 400203)
# ---------------------------------------------------------------------------

def build_398230202(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (24, 12),
        "start_dir": "left",
        "camera": {"pos": (1435, 755)},
        "bgm": BGM_TOWN_D,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": True,
        "actors": [
            # Main cast
            _npc("ignacio", 200001, NPC_IGNACIO, _p116(1840, 650), "left", size=(116, 116), visible=False),
            _npc("wayhem", 200002, NPC_WAYHEM, _p58(532, 405), "down"),
            _npc("pnk2", 200003, NPC_PNK2, _p58(600, 465), "down"),
            _npc("soldier1", 200004, NPC_ALDORE, _p58(475, 565), "up"),
            _npc("soldier2", 200005, NPC_ALDORE, _p58(595, 565), "up"),
            # Right-side Visectrum market NPCs (c=1435)
            _npc("t_r_shop", 200011, NPC_SHOP_MAN, _p58(1535, 390), "down"),
            _npc("t_r_f1", 200012, NPC_FIGHTER_GY, _p58(1400, 465), "down"),
            _npc("t_r_f2", 200013, NPC_THUG_RED, _p58(1515, 485), "down"),
            _npc("t_r_f3", 200014, NPC_THUG_GRN, _p58(1595, 520), "down"),
            _npc("t_r_w1", 200015, NPC_WOMAN_RED, _p58(1400, 775), "down"),
            _npc("t_r_m1", 200016, NPC_THUG_BLU, _p58(1545, 795), "up"),
            # Mid-plaza NPCs (c=1200)
            _npc("t_m_m1", 200017, NPC_MERCH_GY, _p58(1015, 525), "up"),
            _npc("t_m_hat", 200018, NPC_CAVALIER, _p58(1044, 765), "left"),
            _npc("t_m_grn", 200019, NPC_THUG_TUNIC, _p58(905, 745), "down"),
            # Left/center plaza NPCs (c=549..640)
            _npc("t_l_girl", 200020, NPC_STALL_GIRL, _p58(865, 490), "left", anime_setting=1),
            _npc("t_l_bot", 200021, NPC_CHATTY, _p58(895, 845), "up"),
            _npc("t_l_hood", 200022, NPC_HOOD_MAGE, _p58(610, 840), "right", anime_setting=1),
            _npc("t_l_fgt", 200023, NPC_FIGHTER_GY, _p58(670, 800), "left", anime_setting=1),
        ],
        "steps": [
            # Intro: Ignacio walks into Visectrum from the right
            {"wait": 30},
            {"show": "ignacio", "sync": True},
            {"move": "ignacio", "to_pos": _p116(1490, 650), "speed": 14},
            {"wait": 12},
            _say(dm, "210001"),
            # Walks left to mid-plaza while camera tracks left (1435 -> 1200)
            {"wait": 24},
            {"parallel": [
                {"move": "ignacio", "to_pos": _p116(1200, 650), "speed": 14},
                {"camera": {"to_pos": (1200, 755), "speed": 14}},
            ]},
            {"dir": "ignacio", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210002"),
            {"dir": "ignacio", "facing": "left", "sync": True},
            {"wait": 16},
            {"dir": "ignacio", "facing": "up", "sync": True},
            {"wait": 16},
            {"dir": "ignacio", "facing": "down", "sync": True},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # Long pan FAR LEFT (1200 -> 549) revealing Wayhem, PNK-2, and Aldore soldiers
            {"wait": 30},
            {"camera": {"to_pos": (549, 755), "speed": 20}},
            {"hide": "ignacio", "sync": True},
            {"teleport": "ignacio", "to_pos": _p116(160, 635)},
            {"dir": "ignacio", "facing": "right", "sync": True},
            {"show": "ignacio", "sync": True},
            {"move": "ignacio", "to_pos": _p116(352, 635), "speed": 24},
            {"wait": 12},
            _say(dm, "210005"),
            # BGM switches to Wayhem/PNK-2 comedic town theme (400203)
            {"bgm_fadeout": 60},
            {"wait": 16},
            {"bgm": BGM_PORTTOWN, "fade": 15},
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
            {"wait": 10},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            {"wait": 10},
            _say(dm, "210021"),
            {"wait": 10},
            _say(dm, "210022"),
            # Brief pan RIGHT (549 -> 640) -> triple anger emotes on Ignacio + stall girl + bottom stallkeeper -> pan back!
            {"camera": {"to_pos": (640, 755), "speed": 14}},
            {"wait": 8},
            {"parallel": [
                {"emote": "ignacio", "kind": "anger", "frames": 50, "offset_x": 0, "offset_y": -18},
                {"emote": "t_l_girl", "kind": "anger", "frames": 50, "offset_x": 0, "offset_y": -10},
                {"emote": "t_l_bot", "kind": "anger", "frames": 50, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 30},
            {"camera": {"to_pos": (549, 755), "speed": 18}},
            _say(dm, "210023"),
            # Ignacio marches into center; Aldore soldiers step aside to the left!
            {"parallel": [
                {"move": "ignacio", "to_pos": _p116(540, 630), "speed": 22},
                {"move": "soldier1", "to_pos": _p58(440, 495), "speed": 18},
                {"move": "soldier2", "to_pos": _p58(420, 565), "speed": 18},
            ]},
            {"parallel": [
                {"dir": "ignacio", "facing": "up"},
                {"dir": "soldier1", "facing": "right"},
                {"dir": "soldier2", "facing": "right"},
            ]},
            _say(dm, "210024"),
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            # PNK-2 hops forward ("폭력 반대!")
            {"move": "pnk2", "to_pos": _p58(605, 595), "speed": 22},
            {"dir": "pnk2", "facing": "left", "sync": True},
            _say(dm, "210027"),
            {"wait": 10},
            _say(dm, "210028"),
            {"wait": 10},
            _say(dm, "210029"),
            {"wait": 10},
            _say(dm, "210030"),
            # Emote: Ignacio anger (💢) at 688.5s
            {"wait": 12},
            {"emote": "ignacio", "kind": "anger", "frames": 45, "offset_x": 0, "offset_y": -18},
            {"wait": 16},
            _say(dm, "210031"),
            {"wait": 10},
            _say(dm, "210032"),
            {"wait": 10},
            _say(dm, "210033"),
            {"wait": 10},
            _say(dm, "210034"),
            {"wait": 10},
            _say(dm, "210035"),
            {"wait": 10},
            _say(dm, "210036"),
            {"wait": 10},
            _say(dm, "210037"),
            {"wait": 10},
            _say(dm, "210038"),
            {"wait": 10},
            _say(dm, "210039"),
            # Emote: Wayhem note (♪) at 753.0s
            {"wait": 12},
            {"emote": "wayhem", "kind": "note", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 18},
            _say(dm, "210040"),
            {"wait": 10},
            _say(dm, "210041"),
            {"wait": 10},
            _say(dm, "210042"),
            # Wayhem steps down slightly toward Aldore soldiers for invitation
            {"move": "wayhem", "to_pos": _p58(532, 475), "speed": 14},
            {"dir": "wayhem", "facing": "left", "sync": True},
            _say(dm, "210043"),
            {"wait": 10},
            _say(dm, "210044"),
            {"wait": 10},
            _say(dm, "210045"),
            {"dir": "wayhem", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210046"),
            {"wait": 10},
            _say(dm, "210047"),
            {"wait": 10},
            _say(dm, "210048"),
            {"wait": 10},
            _say(dm, "210049"),
            # PNK-2 & Wayhem walk off right; Aldore soldiers walk off left; Ignacio watches right!
            {"parallel": [
                {"move": "pnk2", "to_pos": _p58(960, 620), "speed": 18},
                {"move": "wayhem", "to_pos": _p58(580, 620), "speed": 18},
                {"dir": "ignacio", "facing": "right"},
            ]},
            {"parallel": [
                {"move": "wayhem", "to_pos": _p58(960, 620), "speed": 18},
                {"move": "soldier1", "to_pos": _p58(160, 620), "speed": 16},
                {"move": "soldier2", "to_pos": _p58(160, 650), "speed": 16},
            ]},
            {"hide": "pnk2", "sync": True},
            {"hide": "wayhem", "sync": True},
            {"hide": "soldier1", "sync": True},
            {"hide": "soldier2", "sync": True},
            # Emote: Ignacio anger (💢) at 819.4s
            {"wait": 18},
            {"emote": "ignacio", "kind": "anger", "frames": 50, "offset_x": 0, "offset_y": -18},
            {"wait": 16},
            _say(dm, "210050"),
            {"dir": "ignacio", "facing": "down", "sync": True},
            {"wait": 30},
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
# 6. Scene 398230301 — 열의·도전 (sm01, 11 dlgs, BGM 400317 -> 400315)
# ---------------------------------------------------------------------------

def build_398230301(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 12),
        "start_dir": "down",
        "camera": {"pos": (549, 755)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("ignacio", 200001, NPC_IGNACIO, _p116(540, 630), "down", size=(116, 116)),
            _obj("ig_cheer", 200002, 1, _p116(540, 630), (116, 116), POSE_IG_CHEER, visible=False),
            _npc("t_l_hood", 200003, NPC_HOOD_MAGE, _p58(610, 840), "right", anime_setting=1),
            _npc("t_l_fgt", 200004, NPC_FIGHTER_GY, _p58(670, 800), "left", anime_setting=1),
            _npc("t_l_girl", 200005, NPC_STALL_GIRL, _p58(865, 490), "left", anime_setting=1),
        ],
        "steps": [
            {"wait": 30},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 8},
            {"dir": "ignacio", "facing": "left", "sync": True},
            _say(dm, "210003"),
            {"wait": 8},
            {"dir": "ignacio", "facing": "down", "sync": True},
            _say(dm, "210004"),
            # Emote: Ignacio note (♪) at 91.5s
            {"wait": 14},
            {"emote": "ignacio", "kind": "note", "frames": 50, "offset_x": 0, "offset_y": -18},
            {"wait": 18},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            # Emote: Ignacio idea (💡) at 114.8s + BGM shifts to 400315
            {"wait": 14},
            {"emote": "ignacio", "kind": "idea", "frames": 45, "offset_x": 0, "offset_y": -18},
            {"bgm_fadeout": 60},
            {"wait": 16},
            {"bgm": BGM_MOUNTAINS1, "fade": 15},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            # Fired-up fist-pump ("으오오옷! 불타오르는군!") then dashes down off-screen
            {"swap_pose": ("ignacio", "ig_cheer")},
            {"wait": 8},
            _say(dm, "210011"),
            {"swap_pose": ("ig_cheer", "ignacio")},
            {"move": "ignacio", "to_pos": _p116(540, 1180), "speed": 30},
            {"bgm_fadeout": 60},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            {"hide": "ignacio", "sync": True},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 7. Scene 398230302 — 불굴의 마음 (sm02->sm03->sm04->sm05 montage, 6 dlgs, BGM 400315)
# ---------------------------------------------------------------------------

def build_398230302(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    from story_backgrounds.fields.field_823 import impact_frames, landing_frames

    extra_res = [{"id": 1, "name": FN_TRAIN}]
    atlas = Image.new("RGBA", (966, 666))
    atlas.paste(Image.open(io.BytesIO(assets[FN_POSE])), (0, 0))
    impact = []
    for k, rgba in enumerate(impact_frames()):
        atlas.paste(Image.fromarray(rgba), (138 * k, 348))
        impact.append(_obj(f"dust{k}", 200033 + k, 1, (479, 184), (138, 230),
                           (138 * k, 348), visible=False, layer=3, scale=100))
    for k, rgba in enumerate(landing_frames()):
        atlas.paste(Image.fromarray(rgba), (120 * k, 578))
        impact.append(_obj(f"landing{k}", 200040 + k, 1, (406, 481), (rgba.shape[1], rgba.shape[0]),
                           (120 * k, 578), visible=False, layer=3, scale=229))

    # Cut 1: sm02 visectrum_forge_terrace (d01..d02)
    c1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 10),
        "start_dir": "down",
        "camera": {"pos": (548, 755)},
        "bgm": BGM_MOUNTAINS1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("ignacio", 200001, NPC_IGNACIO, _p116(420, 520), "left", size=(116, 116), visible=False),
            _obj("ig_ham_up", 200002, 1, _p116(420, 520), (116, 116), POSE_IG_HAM_UP, visible=True),
            _obj("ig_ham_dn", 200003, 1, _p116(420, 520), (116, 116), POSE_IG_HAM_DN, visible=False),
            _obj("ig_raise", 200004, 1, _p116(548, 520), (116, 116), POSE_IG_RAISE, visible=False),
            _obj("kat_anvil", 200005, 1, _p58(365, 530), (58, 58), PROP_KAT_V, visible=True, layer=3),
            _obj("kat_up", 200006, 1, _p58(540, 428), (58, 58), PROP_KAT_TILT, visible=False, layer=3),
        ],
        "steps": [
            # Hammer katana on anvil
            {"wait": 16},
            {"swap_pose": ("ig_ham_up", "ig_ham_dn")},
            {"wait": 14},
            {"swap_pose": ("ig_ham_dn", "ig_ham_up")},
            {"wait": 16},
            {"swap_pose": ("ig_ham_up", "ig_ham_dn")},
            {"wait": 14},
            {"parallel": [
                {"swap_pose": ("ig_ham_dn", "ignacio")},
                {"hide": "kat_anvil"},
            ]},
            # Walk to center and raise silver katana overhead
            {"move": "ignacio", "to_pos": _p116(548, 520), "speed": 20},
            {"parallel": [
                {"swap_pose": ("ignacio", "ig_raise")},
                {"show": "kat_up"},
            ]},
            {"wait": 10},
            _say(dm, "210001"),
            # Emote: gloom (dark spiral) over unsatisfactory blade at 465.9s
            {"wait": 20},
            {"emote": "ig_raise", "kind": "gloom", "frames": 55, "offset_x": 0, "offset_y": -18},
            {"wait": 24},
            {"parallel": [
                {"hide": "kat_up"},
                {"swap_pose": ("ig_raise", "ignacio")},
            ]},
            {"dir": "ignacio", "facing": "down", "sync": True},
            _say(dm, "210002"),
            # Ignacio dashes down off terrace -> fade to black -> move_map(sm03 volcano)
            {"move": "ignacio", "to_pos": _p116(548, 1360), "speed": 52},
            {"hide": "ignacio", "sync": True},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 8, "layer": 3, "hold": 8},
            _move_map_cmd(3, 9, 10, ebc.DIR_DOWN),
        ],
    }

    # Cut 2: sm03 training_volcano (d03)
    c2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 10),
        "start_dir": "down",
        "camera": {"pos": (548, 753)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _obj("ig_run_dn", 200011, 1, _p116(141, 511), (116, 116), POSE_IG_RUN_DN, visible=True),
        ],
        "steps": [
            {"parallel": [
                {"move": "ig_run_dn", "to_pos": _p116(597, 511), "speed": 26, "animate": False, "face_dir": False},
                {"wait": 12},
                _say(dm, "210003"),
            ]},
            {"move": "ig_run_dn", "to_pos": _p116(597, 951), "speed": 38, "animate": False, "face_dir": False},
            {"hide": "ig_run_dn", "sync": True},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 10},
            _move_map_cmd(4, 9, 10, ebc.DIR_LEFT),
        ],
    }

    # Cut 3: sm04 training_snowfield (d04)
    c3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 10),
        "start_dir": "left",
        "camera": {"pos": (548, 754)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _obj("ig_run_lt", 200021, 1, _p116(780, 625), (116, 116), POSE_IG_RUN_LT, visible=True),
        ],
        "steps": [
            {"parallel": [
                {"move": "ig_run_lt", "to_pos": _p116(471, 641), "speed": 28, "animate": False, "face_dir": False},
                {"wait": 10},
                _say(dm, "210004"),
            ]},
            {"move": "ig_run_lt", "to_pos": _p116(128, 641), "speed": 36, "animate": False, "face_dir": False},
            {"hide": "ig_run_lt", "sync": True},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 10},
            _move_map_cmd(5, 9, 10, ebc.DIR_UP),
        ],
    }

    # Cut 4: sm05 training_waterfall (d05..d06)
    # JP 503.3-504.9. The impact drives him down, then clears before the next line.
    recoil = [{"show": "dust0"},
              {"move": "ig_cl1", "to_pos": _p116(548, 508), "speed": 40,
               "animate": False, "face_dir": False, "sync": False}]
    for k in range(1, 7):
        recoil.extend([{"wait": 12}, {"swap_pose": (f"dust{k-1}", f"dust{k}"), "sync": False}])
        if k == 3:
            recoil.append({"show": "landing0", "sync": False})
        elif k > 3:
            recoil.append({"swap_pose": (f"landing{k-4}", f"landing{k-3}"), "sync": False})
    recoil.extend([{"wait": 12}, {"hide": "dust6", "sync": False},
                   {"swap_pose": ("landing3", "landing4")}, {"wait": 12}, {"hide": "landing4"}])

    c4 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 10),
        "start_dir": "up",
        "camera": {"pos": (548, 754)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 8},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": True,
        "actors": [
            *impact,
            _obj("ig_cl1", 200031, 1, _p116(548, 860), (116, 116), POSE_IG_CLIMB1, visible=True),
            _obj("ig_cl2", 200032, 1, _p116(548, 680), (116, 116), POSE_IG_CLIMB2, visible=False),
        ],
        "steps": [
            {"move": "ig_cl1", "to_pos": _p116(548, 680), "speed": 22, "animate": False, "face_dir": False},
            {"swap_pose": ("ig_cl1", "ig_cl2")},
            {"move": "ig_cl2", "to_pos": _p116(548, 510), "speed": 22, "animate": False, "face_dir": False},
            _say(dm, "210005"),
            {"teleport": "ig_cl1", "to_pos": _p116(548, 510)},
            {"swap_pose": ("ig_cl2", "ig_cl1")},
            {"move": "ig_cl1", "to_pos": _p116(548, 327), "speed": 12, "animate": False, "face_dir": False},
            *recoil,
            _say(dm, "210006"),
            {"teleport": "ig_cl2", "to_pos": _p116(548, 508)},
            {"swap_pose": ("ig_cl1", "ig_cl2")},
            {"move": "ig_cl2", "to_pos": _p116(548, 338), "speed": 10, "animate": False, "face_dir": False},
            {"teleport": "ig_cl1", "to_pos": _p116(548, 338)},
            {"swap_pose": ("ig_cl2", "ig_cl1")},
            {"move": "ig_cl1", "to_pos": _p116(548, 119), "speed": 12, "animate": False, "face_dir": False},
            {"hide": "ig_cl1", "sync": True},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": c1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": c2, "director_eid": 200010, "strip_end_scene": True},
            {"spec": c3, "director_eid": 200020, "strip_end_scene": True},
            {"spec": c4, "director_eid": 200030, "strip_end_scene": False},
        ],
        extra_res,
        {FN_TRAIN: _png_bytes(np.array(atlas))},
        tellers,
    )


# ---------------------------------------------------------------------------
# 8. Scene 398230303 — 새로운 문제 (sm02, 10 dlgs, BGM 400328->400102->silence->400102)
# ---------------------------------------------------------------------------

def build_398230303(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    blade, blade_flash = _glint("blade", 200011, _p58(540, 428), hold=14)
    for ray in blade:
        ray["layer"] = 2
    wisps = [_obj(f"wisp{i}", 200017+i, 1, _p58(365, 530), (58, 58), xy,
                  visible=False, layer=2) for i, xy in enumerate(_ANVIL_LIGHT)]
    shimmer = [{"show": "wisp0", "sync": False}]
    for i in range(1, len(wisps)):
        shimmer.extend([{"wait": 10}, {"swap_pose": (f"wisp{i-1}", f"wisp{i}"), "sync": False}])
    shimmer.extend([{"wait": 10}, {"hide": wisps[-1]["name"]}])
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_GLOW}]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 10),
        "start_dir": "down",
        "camera": {"pos": (548, 755)},
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("ignacio", 200001, NPC_IGNACIO, _p116(548, 360), "up", size=(116, 116)),
            _npc("ig_q", 200007, NPC_IGNACIO, _p116(655, 480), "right", size=(116, 116), visible=False),
            _npc("ig_adm", 200008, NPC_IGNACIO, _p116(420, 520), "left", size=(116, 116), visible=False),
            _obj("ig_ham_up", 200002, 1, _p116(420, 520), (116, 116), POSE_IG_HAM_UP, visible=False),
            _obj("ig_ham_dn", 200003, 1, _p116(420, 520), (116, 116), POSE_IG_HAM_DN, visible=False),
            _obj("kat_anvil", 200004, 1, _p58(365, 530), (58, 58), PROP_KAT_V, visible=False, layer=3),
            _obj("kat_pool", 200005, 1, _p58(695, 505), (58, 58), PROP_HOT_V, visible=False, layer=3),
            _obj("kat_glow", 200006, 1, _p58(365, 530), (58, 58), PROP_GLOW_V, visible=False, layer=3),
            _obj("ig_raise", 200009, 1, _p116(548, 520), (116, 116), POSE_IG_RAISE, visible=False),
            _obj("kat_glow_up", 200010, 1, _p58(540, 428), (58, 58), PROP_KAT_TILT, visible=False, layer=3),
            *blade,
            *wisps,
        ],
        "steps": [
            # JP 666.7–685.5. Start the visual fade immediately. Waiting for
            # the old music first exposes the lit forge before the black frame.
            {"bgm_fadeout": 60},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
            {"letterbox": True},
            {"wait": 100},
            {"move": "ignacio", "to_pos": _p116(548, 520), "speed": 18},
            {"move": "ignacio", "to_pos": _p116(420, 520), "speed": 20},
            {"parallel": [
                {"show": "kat_anvil"},
                {"swap_pose": ("ignacio", "ig_ham_up")},
            ]},
            {"wait": 16},
            {"swap_pose": ("ig_ham_up", "ig_ham_dn")},
            {"wait": 14},
            {"swap_pose": ("ig_ham_dn", "ig_ham_up")},
            {"wait": 16},
            {"parallel": [
                {"swap_pose": ("ig_ham_up", "ignacio")},
                {"hide": "kat_anvil"},
            ]},
            # Quench at pool right side
            {"move": "ignacio", "to_pos": _p116(655, 480), "speed": 22},
            {"dir": "ignacio", "facing": "right", "sync": True},
            {"parallel": [
                {"swap_pose": ("ignacio", "ig_q")},
                {"show": "kat_pool"},
            ]},
            {"wait": 40},
            {"parallel": [
                {"hide": "kat_pool"},
                {"swap_pose": ("ig_q", "ignacio")},
            ]},
            # Step to center and roar ("으오오오오오오옷!")
            {"move": "ignacio", "to_pos": _p116(548, 520), "speed": 22},
            {"dir": "ignacio", "facing": "down", "sync": True},
            {"bgm": BGM_BATTLE_LA07, "fade": 10},
            _say(dm, "210001"),
            # Second cycle: furnace -> quench -> anvil final strike
            {"move": "ignacio", "to_pos": _p116(548, 360), "speed": 22},
            {"dir": "ignacio", "facing": "up", "sync": True},
            {"wait": 30},
            {"move": "ignacio", "to_pos": _p116(655, 480), "speed": 24},
            {"dir": "ignacio", "facing": "right", "sync": True},
            {"parallel": [
                {"swap_pose": ("ignacio", "ig_q")},
                {"show": "kat_pool"},
            ]},
            {"wait": 36},
            {"parallel": [
                {"hide": "kat_pool"},
                {"swap_pose": ("ig_q", "ignacio")},
            ]},
            {"move": "ignacio", "to_pos": _p116(420, 520), "speed": 24},
            {"parallel": [
                {"show": "kat_anvil"},
                {"swap_pose": ("ignacio", "ig_ham_up")},
            ]},
            {"wait": 14},
            {"swap_pose": ("ig_ham_up", "ig_ham_dn")},
            _say(dm, "210002"),
            # White flash/fade upon katana completion -> glowing cyan katana on anvil!
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 40},
            # The anvil stays quiet through the white reveal and the wisps.
            {"parallel": [
                {"swap_pose": ("kat_anvil", "kat_glow")},
                {"swap_pose": ("ig_ham_dn", "ig_adm")},
                {"fade": "in", "rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 0},
            ]},
            *shimmer,
            {"bgm": BGM_GATHERING, "fade": 15},
            _say(dm, "210003"),
            {"wait": 16},
            # JP 718–724: take the katana to centre before line four.
            {"parallel": [
                {"hide": "kat_glow"},
                {"swap_pose": ("ig_adm", "ignacio")},
            ]},
            {"move": "ignacio", "to_pos": _p116(548, 520), "speed": 18},
            {"parallel": [
                {"swap_pose": ("ignacio", "ig_raise")},
                {"show": "kat_glow_up"},
                _say(dm, "210004"),
                {"wait": 36},
                *blade_flash,
            ]},
            {"parallel": [
                {"hide": "kat_glow_up"},
                {"swap_pose": ("ig_raise", "ignacio")},
            ]},
            {"dir": "ignacio", "facing": "down", "sync": True},
            _say(dm, "210005"),
            # JP 731–765 s: the question and idea play without a backing track.
            {"wait": 14},
            {"emote": "ignacio", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -18},
            {"bgm_fadeout": 60},
            {"wait": 14},
            _say(dm, "210006"),
            # Emote: idea (💡) at 738.8s
            {"wait": 12},
            {"emote": "ignacio", "kind": "idea", "frames": 45, "offset_x": 0, "offset_y": -18},
            {"wait": 16},
            _say(dm, "210007"),
            # Emote: question (?) at 749.5s
            {"wait": 14},
            {"emote": "ignacio", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -18},
            {"wait": 16},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # Emote: silence (...) at 763.2s + BGM shifts back to 400102
            {"wait": 14},
            {"emote": "ignacio", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -18},
            {"wait": 16},
            {"bgm": BGM_GATHERING, "fade": 15},
            _say(dm, "210010"),
            # Ignacio dashes down off terrace
            {"move": "ignacio", "to_pos": _p116(548, 1360), "speed": 30},
            {"hide": "ignacio", "sync": True},
            {"wait": 24},
            {"bgm_fadeout": 60},
            {"letterbox": False},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_GLOW: _smith_glints(assets[FN_POSE], tilted=True)},
        tellers,
    )


# ---------------------------------------------------------------------------
# 9. Scene 398230401 — 무뢰한 여자 (sm06, 14 dlgs, BGM 400302 -> 400320)
# ---------------------------------------------------------------------------

def build_398230401(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 20),
        "start_dir": "down",
        "camera": {"pos": (548, 1315)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("suzume", 200001, NPC_SUZUME, _p58(548, 720), "down"),
            _obj("suz_ready", 200002, 1, _p58(548, 585), (58, 58), POSE_SUZ_READY, visible=False, revers=1),
            _npc("ignacio", 200003, NPC_IGNACIO, _p116(490, 520), "down", size=(116, 116), visible=False),
            # 5 Thugs (start off-screen above/below until Fade 2 ambush)
            _npc("thug_tl", 200004, NPC_THUG_RED, _p58(480, 80), "down", visible=False),
            _npc("thug_tr", 200005, NPC_THUG_TUNIC, _p58(630, 80), "down", visible=False),
            _npc("thug_bl", 200006, NPC_THUG_GRN, _p58(452, 1140), "up", visible=False),
            _npc("thug_br", 200007, NPC_THUG_GRN, _p58(602, 1140), "up", visible=False),
            _npc("thug_lead", 200008, NPC_THUG_BLU, _p58(542, 1240), "up", visible=False),
        ],
        "steps": [
            # Segment 1: Suzume walks down autumn village road; camera holds then shifts slightly up before Fade 1
            {"wait": 24},
            {"move": "suzume", "to_pos": _p58(548, 1130), "speed": 18},
            {"camera": {"to_pos": (548, 1247), "speed": 14}},
            # Internal Black Fade 1 (72.6..73.6s): cut to Ignacio walking down upper road
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 15},
            {"letterbox": True},
            {"camera": {"to_pos": (548, 822), "speed": 0}},
            {"show": "ignacio", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 10},
            {"move": "ignacio", "to_pos": _p116(490, 620), "speed": 18},
            # Emote: Ignacio exclamation (!) spotting Suzume at 78.2s
            {"emote": "ignacio", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -18},
            {"wait": 16},
            # JP 80–84: keep Ignacio's question visible while the camera
            # follows him down the road and Suzume comes into view.
            {"parallel": [
                _say(dm, "210001"),
                {"wait": 45},
                {"camera": {"to_pos": (548, 1315), "speed": 22}},
                {"move": "ignacio", "to_pos": _p116(490, 965), "speed": 24},
            ]},
            {"dir": "suzume", "facing": "up", "sync": True},
            {"emote": "suzume", "kind": "silence", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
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
            # Suzume walks away down off-screen; Ignacio left alone
            {"move": "suzume", "to_pos": _p58(548, 1860), "speed": 32},
            {"hide": "suzume", "sync": True},
            {"wait": 12},
            _say(dm, "210008"),
            {"wait": 18},
            # Internal Black Fade 2 (133.3..134.3s): cut to 5 thugs ambushing Suzume
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 15},
            {"hide": "ignacio", "sync": True},
            # JP 134.4–137.5: an empty street, then Suzume enters from below.
            {"camera": {"to_pos": (548, 682), "speed": 0}},
            {"teleport": "suzume", "to_pos": _p58(548, 888)},
            {"dir": "suzume", "facing": "up", "sync": True},
            {"show": "suzume", "sync": True},
            {"show": "thug_tl", "sync": True},
            {"show": "thug_tr", "sync": True},
            {"show": "thug_bl", "sync": True},
            {"show": "thug_br", "sync": True},
            {"show": "thug_lead", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 10},
            {"move": "suzume", "to_pos": _p58(548, 585), "speed": 16},
            # JP 138–143: the upper pair leads. Follow the lower three only
            # after they enter, keeping the initial view still until then.
            {"parallel": [
                {"move": "thug_tl", "to_pos": _p58(480, 445), "speed": 16},
                {"move": "thug_tr", "to_pos": _p58(630, 475), "speed": 16},
                {"move": "thug_bl", "to_pos": _p58(452, 700), "speed": 30},
                {"move": "thug_br", "to_pos": _p58(602, 730), "speed": 30},
                {"move": "thug_lead", "to_pos": _p58(542, 775), "speed": 30},
                {"wait": 150},
                {"camera": {"to_pos": (548, 799), "speed": 14}},
            ]},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            # Emote: Suzume silence (...) at 165.2s
            {"wait": 14},
            {"emote": "suzume", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            _say(dm, "210013"),
            # Suzume draws her dull katana into battle stance!
            {"swap_pose": ("suzume", "suz_ready")},
            {"wait": 12},
            # JP 172.3 s: the music returns on Suzume's challenge.
            {"bgm": BGM_FORTRESS1, "fade": 15},
            _say(dm, "210014"),
            {"wait": 30},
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
# 10. Scene 398230402 — 인연 (sm06, 23 dlgs, BGM 400317->400203->400317->400315)
# ---------------------------------------------------------------------------

def _ambush_glints(poses: bytes) -> bytes:
    # Only the aftermath uses the two spare cells beside the green bandana.
    atlas = Image.open(io.BytesIO(_smith_glints(poses))).convert("RGBA")
    for npc, cell in (("npc200102711.png", POSE_RED_DN), ("npc200107501.png", POSE_TUNIC_DN)):
        sprite = _extract_png_from_cpk(JP_PACK / "550512102.cpk", npc)
        atlas.paste(sprite.crop((0, 0, 58, 58)), cell)
    return _png_bytes(np.asarray(atlas))


def build_398230402(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    # JP 648.53-649.63: glint just to the right of Suzume's face.
    glints, shine = _glint("katana", 200011, _p58(575, 736), hold=10)
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_GLOW}]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298231_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (548, 799)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 20,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("suzume", 200001, NPC_SUZUME, _p58(548, 725), "right"),
            _obj("suz_ready", 200002, 1, _p58(548, 725), (58, 58), POSE_SUZ_READY, visible=False),
            _obj("thug_dn1", 200003, 1, _p58(455, 586), (58, 58), POSE_THUG_DN, visible=True, revers=1),
            _obj("thug_dn2", 200004, 1, _p58(655, 665), (58, 58), POSE_THUG_DN, visible=True),
            _npc("thug_flee1", 200005, NPC_THUG_BLU, _p58(548, 790), "up"),
            _obj("red_dn", 200006, 1, _p58(480, 389), (58, 58), POSE_RED_DN, visible=True),
            _obj("tunic_dn", 200007, 1, _p58(683, 447), (58, 58), POSE_TUNIC_DN, visible=True, revers=1),
            # Ignacio, Wayhem, PNK-2 (start off-screen below viewport)
            _npc("ignacio", 200008, NPC_IGNACIO, _p116(480, 1600), "up", size=(116, 116), visible=False),
            _npc("wayhem", 200009, NPC_WAYHEM, _p58(505, 1560), "up", visible=False),
            _npc("pnk2", 200010, NPC_PNK2, _p58(595, 1560), "up", visible=False),
            *glints,
        ],
        "steps": [
            # Start at the previous shot's centre before revealing the four fallen men.
            {"teleport": "suzume", "to_pos": _p58(548, 585)},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
            {"letterbox": True},
            {"wait": 64},
            # JP 477.8–479.9: only the blue bandana retreats. Suzume follows late.
            {"dir": "suzume", "facing": "down", "sync": True},
            {"parallel": [
                {"move": "thug_flee1", "to_pos": _p58(548, 1530), "speed": 42},
                {"wait": 64},
                {"move": "suzume", "to_pos": (497, 704), "speed": 22},
                {"camera": {"to_pos": (548, 973), "speed": 22}},
            ]},
            {"hide": "thug_flee1", "sync": True},
            {"dir": "suzume", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dm, "210001"),
            # Ignacio runs UP from bottom to meet Suzume
            {"dir": "suzume", "facing": "down", "sync": True},
            {"show": "ignacio", "sync": True},
            {"move": "ignacio", "to_pos": _p116(480, 885), "speed": 22},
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
            # Emote: Ignacio exclamation (!) at 538.7s
            {"wait": 12},
            {"emote": "ignacio", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -18},
            {"wait": 16},
            _say(dm, "210007"),
            # Wayhem calls out off-screen; Ignacio turns down as Wayhem & PNK-2 enter.
            {"dir": "ignacio", "facing": "down", "sync": True},
            _say(dm, "210008"),
            {"bgm_fadeout": 60},
            {"wait": 18},
            {"show": "wayhem", "sync": True},
            {"show": "pnk2", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (548, 1147), "speed": 12}},
                {"move": "wayhem", "to_pos": _p58(505, 1105), "speed": 14},
                {"move": "pnk2", "to_pos": _p58(595, 1095), "speed": 14},
            ]},
            {"bgm": BGM_PORTTOWN, "fade": 15},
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
            {"wait": 10},
            _say(dm, "210016"),
            {"wait": 10},
            _say(dm, "210017"),
            # Wayhem & PNK-2 walk off bottom; BGM returns to 400317 as the camera pans up.
            {"bgm_fadeout": 60},
            {"parallel": [
                {"move": "wayhem", "to_pos": _p58(505, 1720), "speed": 22},
                {"move": "pnk2", "to_pos": _p58(595, 1720), "speed": 22},
            ]},
            {"hide": "wayhem", "sync": True},
            {"hide": "pnk2", "sync": True},
            {"bgm": BGM_RUINS1, "fade": 15},
            {"camera": {"to_pos": (548, 915), "speed": 14}},
            {"wait": 10},
            _say(dm, "210018"),
            # Emote: Suzume silence (...) at 617.1s
            {"wait": 14},
            {"emote": "suzume", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 18},
            {"dir": "ignacio", "facing": "up", "sync": True},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            {"wait": 10},
            _say(dm, "210021"),
            {"wait": 10},
            _say(dm, "210022"),
            # Emote: Suzume anger (💢) at 640.5s -> draws katana -> BGM shifts to 400315!
            {"wait": 12},
            {"emote": "suzume", "kind": "anger", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"bgm_fadeout": 60},
            {"wait": 14},
            {"swap_pose": ("suzume", "suz_ready")},
            {"bgm": BGM_MOUNTAINS1, "fade": 15},
            _say(dm, "210023"),
            *shine,
            {"wait": 30},
            {"bgm_fadeout": 60},
            {"letterbox": False},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_GLOW: _ambush_glints(assets[FN_POSE])},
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
        if not pfn.startswith("c823p1_") or len(pfn) > 15:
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
    ap.add_argument("--dump-assets", type=Path, default=None, help="Optional directory to save generated c823p1_*.png for visual inspection")
    args = ap.parse_args()

    scenes_by_id = load_part1_dialogues()
    assets = build_custom_assets()
    if args.dump_assets is not None:
        args.dump_assets.mkdir(parents=True, exist_ok=True)
        for fn, data in assets.items():
            (args.dump_assets / fn).write_bytes(data)

    sub_298231 = [(i, w, event_height(i, h)) for i, w, h in ebc.load_submaps_from_map_cpk(MAP_298231_CPK)]
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398230101", build_398230101(scenes_by_id["398230101"], assets), TEMPLATE_4FILE, [FN_TITLE], [0]),
        ("398230102", build_398230102(scenes_by_id["398230102"], assets), TEMPLATE_4FILE, [FN_GLOW], [0]),
        ("398230103", build_398230103(scenes_by_id["398230103"], assets), TEMPLATE_4FILE, [FN_POSE], [0]),
        ("398230201", build_398230201(scenes_by_id["398230201"], assets), TEMPLATE_4FILE, [FN_POSE], [0]),
        ("398230202", build_398230202(scenes_by_id["398230202"]), TEMPLATE_3FILE, [], [1]),
        ("398230301", build_398230301(scenes_by_id["398230301"], assets), TEMPLATE_4FILE, [FN_POSE], [1]),
        ("398230302", build_398230302(scenes_by_id["398230302"], assets), TEMPLATE_4FILE, [FN_TRAIN], [2, 3, 4, 5]),
        ("398230303", build_398230303(scenes_by_id["398230303"], assets), TEMPLATE_4FILE, [FN_GLOW], [2]),
        ("398230401", build_398230401(scenes_by_id["398230401"], assets), TEMPLATE_4FILE, [FN_POSE], [6]),
        ("398230402", build_398230402(scenes_by_id["398230402"], assets), TEMPLATE_4FILE, [FN_GLOW], [6]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_298231, active_mids, scenes_by_id[stem]["dialogue"])
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != 172 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 172)")
    print(f"\nALL 10 AREA-823 PART 1 CPKs VERIFIED ({total_rows}/172 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, 0 transition flags).")


if __name__ == "__main__":
    main()
