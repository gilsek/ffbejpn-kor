#!/usr/bin/env python3
"""Compile Area 812 (화려한 지크하르트 / 華麗なるジークハルト · Sieghard) Part 2 scenes (Stages 5-8).

All 12 scenes run on approved custom map CPK `build/out/story_reconstruct/812/29812100.cpk`
and output to `build/out/story_reconstruct/812/cpks/398120xxx.cpk`:
  1. 398120501.cpk (St5 비밀 조사:       sm08,             14 dlgs, BGM 400318)
  2. 398120502.cpk (St5 착실한 탐문:     sm05,             19 dlgs, BGM 400302)
  3. 398120503.cpk (St5 조사 보고:       sm03,             11 dlgs, BGM 400318)
  4. 398120601.cpk (St6 지크의 도전:     sm09,              5 dlgs, BGM 400304)
  5. 398120602.cpk (St6 다시 시작:       sm09,              8 dlgs, BGM 400303)
  6. 398120603.cpk (St6 전력으로 싸워라!: sm09,             6 dlgs, BGM 400303->400320)
  7. 398120604.cpk (St6 라이벌 탄생:     sm01->sm14,       21 dlgs, BGM 400310->400204)
  8. 398120701.cpk (St7 축복 없는 결단:  sm09->sm10->sm01, 32 dlgs, BGM 400308)
  9. 398120702.cpk (St7 시험받는 각오:   sm11,             15 dlgs, BGM 400310->400320)
 10. 398120703.cpk (St7 지크의 출발:     sm15->sm14,       11 dlgs, BGM 400303)
 11. 398120801.cpk (St8 베리어스의 갑옷: sm12,             10 dlgs, BGM 400101->400007)
 12. 398120802.cpk (St8 아름다운 종막:   sm13->sm00,       35 dlgs, BGM 400101->400309)

Total: 187/187 verbatim KO dialogue lines from 812_s5_s6_dialogues.json (84) + 812_s7_s8_dialogues.json (103).
Unique CCTextureCache-safe asset prefix: `c812p2_` (<= 15 chars, zero collisions).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_812_part2_cpks.py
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
import export_missing_unit_motions as emu  # noqa: E402
import qa_story_episode as qse  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_812_DIR = ROOT / "build" / "out" / "story_reconstruct" / "812"
OUT_CPKS_DIR = OUT_812_DIR / "cpks"
MAP_298121_CPK = OUT_812_DIR / "29812100.cpk"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (16 chars)
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots (16 chars)

# Unique CCTextureCache-safe PNG filenames (prefix c812p2_, <= 15 chars!)
FN_TITLE = "c812p2_tit.png"   # 14 chars: 640x96 Korean title banner '화려한 지크하르트' (802)
FN_POSE = "c812p2_pose.png"   # 15 chars: story poses and the seven-frame broom cycle
FN_DUO = "c812p2_duo.png"     # Separate stage gestures and equipment for 398120702

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_MIDBOSS = "la007_battle_midboss.acb"          # 400007
BGM_INITIATE = "la101_event_initiate.acb"         # 400101
BGM_METROPOLIS = "la204_town_metropolis.acb"      # 400204
BGM_FOREST1 = "la302_dungeon_forest1.acb"         # 400302
BGM_CAVE1 = "la303_dungeon_cave1.acb"             # 400303
BGM_TOWER1 = "la304_dungeon_tower1.acb"           # 400304
BGM_WAY1 = "la308_dungeon_way1.acb"               # 400308
BGM_VOLCANO1 = "la309_dungeon_volcano1.acb"       # 400309
BGM_BOG1 = "la310_dungeon_bog1.acb"               # 400310
BGM_BARREN1 = "la318_dungeon_barren1.acb"         # 400318
BGM_FORTRESS1 = "la320_dungeon_fortress1.acb"     # 400320

# Verified native NPC IDs (100% matched against npc1.cpk)
NPC_SIEGHARD = 100010100    # 58x58  Sieghard
NPC_THEOBALD = 100016300    # 58x58  Theobald
NPC_DIETLINDE = 100016400   # 58x58  Dietlinde
NPC_CANON = 100016500       # 58x58  Cannon (green-haired maid)
NPC_DARK_FINA = 100000310   # 58x58  Fina / Dark Fina (solid hooded)
NPC_RAEGEN = 100002300      # 58x58  Raegen
NPC_IGNACIO = 100010000     # 116x116 Ignacio
NPC_FOLKA = 100009900       # 58x58  Folka
NPC_CITRA = 100005500       # 58x58  Citra
NPC_CID = 100009800         # 58x58  Cid

# All 8 Veritas in armor (100% verified against npc1.cpk & native JP event.bin sizes)
NPC_DARK = 100000800        # 58x116  Veritas of the Dark
NPC_HEAVENS = 100001600     # 58x116  Veritas of the Heavens
NPC_WATERS = 100001700      # 58x116  Veritas of the Waters
NPC_FLAME = 100001800       # 116x116 Veritas of the Flame
NPC_EARTH = 100001900       # 58x116  Veritas of the Earth
NPC_FROST = 100002000       # 58x116  Veritas of the Frost
NPC_BOLT = 100004200        # 58x116  Veritas of the Bolt
NPC_LIGHT = 100004300       # 58x116  Veritas of the Light

# Verified native townspeople for 398120502 (100% matched against npc1.cpk)
NPC_BG_OLDM = 200101600     # 58x58 Old man with cane (bridge left 1)
NPC_BG_OLDW = 200101700     # 58x58 Old woman in pink (bridge left 2)
NPC_BG_BOY = 200101410      # 58x58 Red-hair boy in blue (bridge right 1)
NPC_BG_GIRL = 200101500     # 58x58 Pink pigtails girl (bridge right 2)
NPC_TWN_A = 200101020       # 58x58 Townsfolk A (brown hair, mint shirt)
NPC_TWN_B = 200101000       # 58x58 Townsfolk B (dark hair, white shirt)
NPC_TWN_C = 200101100       # 58x58 Townsfolk C (blonde ponytail, green skirt)
NPC_TWN_D = 200101210       # 58x58 Townsfolk D (dark hair, red vest)
NPC_TWN_E = 200101030       # 58x58 Townsfolk E (dark-blue hair, blue overalls)

# Pose atlas coordinates. Keep multi-frame strips contiguous across the row.
POSE_SIEG_ROSE = (0, 0)         # Sieghard plucking rose petals (402220203/npc100010101 0,174)
POSE_CANNON_BROOM = (0, 464)    # unit7 100018203 win[0:7]
POSE_SIEG_SHIELD_UP = (232, 0)  # Sieghard facing up w/ mirror shield & whip (402220203/npc100010101 0,0)
POSE_SIEG_KNEEL = (348, 0)      # Sieghard kneeling landing pose (402220203/npc100010101 174,116)
POSE_SIEG_FAB = (0, 116)        # Sieghard arms-spread fabulous pose (402220203/npc100010101 116,116)
POSE_THEO_FAB = (116, 116)      # Theobald skyward fabulous pose (402110402/npc100016301 0,116)
POSE_THEO_CROP = (232, 116)     # Theobald riding-crop stance (402110402/npc100016301 0,174)
POSE_DIET_SWOON = (348, 116)    # Dietlinde swooning/kneeling w/ parasol (unit7 100018004 dying[0])
POSE_DIET_FAB = (0, 232)        # Dietlinde fabulous parasol pose (unit7 100018004 win_before[0])
POSE_DFINA_WHIP = (116, 232)    # Dark Fina whip battle stance (unit2 100000315 idle[0])
POSE_EARTH_SWORD = (232, 232)   # Earthlord sword-pointing right pose (npc1/npc100001900 0,464 116x116)
POSE_EARTH_SHIELD = (348, 232)  # Earthlord front golden shield flex pose (npc1/npc100001900 58,580 58x116)
POSE_EARTH_CROUCH = (0, 348)    # Earthlord crouched cape-spread battle stance (unit3 100008104 dying[0])
POSE_CID_SEATED = (116, 348)    # 402090103/npc100009801, sitting by the fire
STAGE_DIET_CALL = (0, 0)        # Empty hand extended towards Theobald in the stage atlas
STAGE_THEO_CALL = (116, 116)   # Raised arm, facing the audience
STAGE_SHADE = (232, 348)        # 160x116 alpha mask for the unlit hall in 702

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Coordinate, Actor, and VFX Helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 58x58 scale=186 NPC."""
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


def _p116(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 116x116 scale=186 actor."""
    return (int(round(cx - 108.0)), int(round(cy - 112.0)))


def _p58x116(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 58x116 scale=186 tall Veritas NPC."""
    return (int(round(cx - 54.0)), int(round(cy - 129.0)))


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


def _stop_bmb(effect_id: int) -> dict[str, Any]:
    return {"raw_cmd": {"op": "stop_bishamon", "effect_id": int(effect_id)}}


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


def load_part2_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("812_s5_s6_dialogues.json", "812_s7_s8_dialogues.json"):
        raw = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in raw["scenes"]:
            out[str(s["scene_id"])] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["row_id"]): r for r in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    used: dict[int, str] = {}
    wanted = {int(m.group(1)) for row in scene_json["dialogue"]
              for m in _NAME_TAG_RE.finditer(str(row["ko_event_text"]))}
    ev_t = scene_json.get("event_teller") or {}
    for k, v in ev_t.items():
        if int(k) not in wanted:
            continue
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
    """Use verified ko_event_text verbatim 1:1 (zero modification)."""
    row = dmap[row_id]
    txt = ebc.sanitize_ko_text(str(row["ko_event_text"]))
    if _JP_CHAR_RE.search(txt):
        raise ValueError(f"Japanese character found in {row_id}: {txt!r}")
    if "," in txt:
        raise ValueError(f"Unsafe ASCII comma in {row_id}: {txt!r}")
    return {"say": txt, "text_id": int(row_id)}


# ---------------------------------------------------------------------------
# Deterministic Custom Asset Builders (100% genuine JP CPK art + Korean title)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _load_cpk_png(cpk_name: str, filename: str) -> Image.Image:
    cpk_path = JP_PACK / cpk_name
    try:
        got = qse.extract_cpk_files(cpk_path, {filename})
        data = got[filename]
        Image.open(io.BytesIO(data)).verify()
        return Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:
        pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
        for e in pack.file_infos():
            if e.filename.lower() == filename.lower():
                return Image.open(io.BytesIO(pack.file_bytes(e.toc_index))).convert("RGBA")
        raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _center_58_in_116(sheet: Image.Image, x0: int, y0: int, w: int = 58, h: int = 58) -> np.ndarray:
    """Place a genuine 58x58 story pose cell centered in a 116x116 atlas slot (zero offset vs _p58)."""
    crop = sheet.crop((x0, y0, x0 + w, y0 + h))
    cell = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    cell.alpha_composite(crop, ((116 - w) // 2, (116 - h) // 2))
    return np.array(cell, dtype=np.uint8)


def _render_unit_frame(
    cpk_name: str, uid: str, motion: str, frame_idx: int, foot_y: int = 88, *,
    omit_part: tuple[int, int, int, int] | None = None,
) -> np.ndarray:
    """Render one pixel-perfect 116x116 RGBA cell from a genuine JP unit*.cpk."""
    cp = JP_PACK / cpk_name
    want = {f"unit_anime_{uid}.png", f"unit_cgg_{uid}.csv", f"unit_{motion}_cgs_{uid}.csv"}
    got = qse.extract_cpk_files(cp, want)
    sheet = Image.open(io.BytesIO(got[f"unit_anime_{uid}.png"])).convert("RGBA")
    groups = emu.parse_cgg(got[f"unit_cgg_{uid}.csv"])
    frames = emu.parse_cgs(got[f"unit_{motion}_cgs_{uid}.csv"])
    cgg_i, ox, oy, _ = frames[frame_idx]
    parts = [p for p in groups[cgg_i] if p["blend"] != 1]
    if omit_part is not None:
        part, = [p for p in parts if (p["img_x"], p["img_y"], p["img_w"], p["img_h"]) == omit_part]
        parts.remove(part)
    canvas = np.zeros((116, 116, 4), dtype=np.float32)
    emu._composite_group_into_canvas(canvas, -58, -foot_y, sheet, parts, ox, oy, {})
    return np.clip(canvas * 255.0, 0, 255).astype(np.uint8)


def render_title_812_ko_bytes(title: str = "화려한 지크하르트") -> bytes:
    """Render 640x96 crimson-rose serif Korean banner matching JP town1.cpk/eventname_812.png."""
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
        w_ch = int(14 * s) if ch == " " else (bb[2] - bb[0])
        advances.append((ch, w_ch, bb))
    tracking = int(2 * s)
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

    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(21))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(9)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [18.0, 4.0, 6.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.90, 0.0, 1.0) * 255.0

    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_rose = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    rim_inner = np.array(mask_bold.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.22, 0.50, 0.78, 1.0], dtype=np.float32)
    cols = np.array([
        [255, 215, 224],
        [255, 110, 128],
        [226,  28,  52],
        [176,  14,  38],
        [220,  58,  86],
    ], dtype=np.float32)
    grad = np.zeros((sh, sw, 3), dtype=np.float32)
    for c in range(3):
        grad[:, :, c] = np.interp(t[:, 0], stops, cols[:, c])[:, None]

    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    marble = 0.5 + 0.5 * np.sin(xx * 0.045 + np.sin(yy * 0.06) * 2.4)
    grad = np.clip(grad + (marble[:, :, None] - 0.5) * 34.0, 0, 255)

    eroded_up = np.zeros_like(m)
    eroded_up[4:, :] = m[:-4, :]
    top_bevel = np.clip(m - eroded_up, 0.0, 1.0)
    eroded_dn = np.zeros_like(m)
    eroded_dn[:-4, :] = m[4:, :]
    bot_bevel = np.clip(m - eroded_dn, 0.0, 1.0)
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 60.0 - bot_bevel[:, :, None] * 40.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    layer_outer = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_outer[:, :, :3] = [26.0, 6.0, 8.0]
    layer_outer[:, :, 3] = rim_outer * 255.0

    layer_rose = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_rose[:, :, :3] = [120.0, 32.0, 44.0]
    layer_rose[:, :, 3] = rim_rose * 210.0

    layer_inner = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_inner[:, :, :3] = [34.0, 8.0, 12.0]
    layer_inner[:, :, 3] = rim_inner * 255.0

    fill_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    fill_layer[:, :, :3] = fill_rgb
    fill_layer[:, :, 3] = m * 255.0

    comp = _over(shadow_layer, layer_outer)
    comp = _over(comp, layer_rose)
    comp = _over(comp, layer_inner)
    comp = _over(comp, fill_layer)
    im = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.LANCZOS)
    return _png_bytes(np.array(im))


def build_custom_assets() -> dict[str, bytes]:
    """Build the title, JP story poses and pre-spotlight shading."""
    sieg_sheet = _load_cpk_png("402220203.cpk", "npc100010101.png")
    theo_sheet = _load_cpk_png("402110402.cpk", "npc100016301.png")
    earth_sheet = _load_cpk_png("npc1.cpk", "npc100001900.png")

    atlas = np.zeros((580, 812, 4), dtype=np.uint8)
    # Row 0: Sieghard rose, shield-up, kneel
    atlas[0:116, 0:116] = _center_58_in_116(sieg_sheet, 0, 174, 58, 58)
    atlas[0:116, 232:348] = _center_58_in_116(sieg_sheet, 0, 0, 58, 58)
    atlas[0:116, 348:464] = _center_58_in_116(sieg_sheet, 174, 116, 58, 58)
    # Row 1: Sieghard fab, Theobald fab, Theobald crop, Dietlinde swoon
    atlas[116:232, 0:116] = _center_58_in_116(sieg_sheet, 116, 116, 58, 58)
    atlas[116:232, 116:232] = _center_58_in_116(theo_sheet, 0, 116, 58, 58)
    atlas[116:232, 232:348] = _center_58_in_116(theo_sheet, 0, 174, 58, 58)
    # JP 503–524 s: the skirt rests beside Theobald, within one actor column.
    swoon = Image.fromarray(_render_unit_frame("unit7.cpk", "100018004", "dying", 0, foot_y=86))
    swoon = swoon.crop(swoon.getbbox())
    swoon.thumbnail((36, 40), Image.Resampling.NEAREST)
    left = 348 + (116 - swoon.width) // 2
    atlas[202-swoon.height:202, left:left+swoon.width] = np.asarray(swoon)
    # Row 2: Dietlinde fab, Dark Fina whip, Earthlord sword, Earthlord front-shield
    atlas[232:348, 0:116] = _render_unit_frame("unit7.cpk", "100018004", "win_before", 0, foot_y=86)
    atlas[232:348, 116:232] = _render_unit_frame("unit2.cpk", "100000315", "idle", 0, foot_y=86)
    atlas[232:348, 232:348] = np.array(earth_sheet.crop((0, 464, 116, 580)), dtype=np.uint8)
    atlas[232:348, 348:464] = _center_58_in_116(earth_sheet, 58, 580, 58, 116)
    # Row 3: Earthlord crouched cape-spread battle stance (801 d10)
    atlas[348:464, 0:116] = _render_unit_frame("unit3.cpk", "100008104", "dying", 0, foot_y=88)
    cid_sheet = _load_cpk_png("402090103.cpk", "npc100009801.png")
    atlas[348:464, 116:232] = _center_58_in_116(cid_sheet, 0, 174)
    # The window and floor in sm11 are already lit. Fade the mask at the
    # stairs and outer columns, leaving the lower hall untouched (EN 1579 s).
    y, x = np.indices((116, 160))
    shade = np.interp(y, [0, 53, 77, 103, 115], [78, 88, 153, 166, 0])
    edge = np.interp(np.abs(x - 79.5), [0, 51, 70, 79.5], [1, 1, .6, 0])
    atlas[348:464, 232:392, 3] = np.rint(shade * edge).astype(np.uint8)
    for i in range(7):
        atlas[464:580, 116*i:116*(i+1)] = _render_unit_frame("unit7.cpk", "100018203", "win", i, foot_y=86)

    # EN 1651–1664 s: the siblings gesture in turn. The crop and parasol
    # appear together only at the challenge. Keep the shared pose sheet intact.
    stage = atlas[:464, :464].copy()
    stage[116:232, 116:232] = _center_58_in_116(theo_sheet, 116, 116)
    stage[:116, :116] = _render_unit_frame(
        "unit7.cpk", "100018004", "idle", 0, foot_y=86, omit_part=(488, 248, 24, 56),
    )
    return {
        FN_TITLE: render_title_812_ko_bytes("화려한 지크하르트"),
        FN_POSE: _png_bytes(atlas),
        FN_DUO: _png_bytes(stage),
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
# Scene 1: 398120501 — 비밀 조사 (sm08, 14 dlgs, BGM 400318)
# ---------------------------------------------------------------------------

def build_398120501(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_BARREN1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _obj("sieg_rose", 200001, 1, _p116(530, 710), (116, 116), POSE_SIEG_ROSE, visible=True),
            _npc("sieg", 200002, NPC_SIEGHARD, _p58(530, 710), "down", visible=False),
            dict(_obj("cannon_br", 200003, 1, _p116(665, 560), (116, 116), POSE_CANNON_BROOM),
                 anime_setting=1, anime_pattern=7, anime_frame=8),
            _npc("cannon", 200004, NPC_CANON, _p58(458, 690), "right", visible=False),
            _npc("cannon_walk", 200005, NPC_CANON, _p58(665, 690), "down", visible=False),
        ],
        "steps": [
            # JP 3457–3485 s: she is still sweeping on the right during line 2.
            {"parallel": [
                _say(dm, "210001"),
                {"move": "cannon_br", "to_pos": _p116(665, 690), "speed": 10},
            ]},
            {"wait": 14},
            _say(dm, "210002"),
            # Walk, sweep in the centre, then resume on the left staircase.
            {"swap_pose": ("cannon_br", "cannon_walk")},
            {"move": "cannon_walk", "to_pos": _p58(665, 814), "speed": 22},
            {"move": "cannon_walk", "to_pos": _p58(549, 814), "speed": 22},
            {"teleport": "cannon_br", "to_pos": _p116(549, 814)},
            {"swap_pose": ("cannon_walk", "cannon_br")},
            {"wait": 84},
            {"swap_pose": ("cannon_br", "cannon_walk")},
            {"move": "cannon_walk", "to_pos": _p58(458, 814), "speed": 22},
            {"move": "cannon_walk", "to_pos": _p58(458, 690), "speed": 22},
            {"teleport": "cannon_br", "to_pos": _p116(458, 690)},
            {"swap_pose": ("cannon_walk", "cannon_br")},
            # The staged standing actor starts on the balcony. Match the rose
            # pose before changing actors, then climb during line 3 (3493 s).
            {"teleport": "sieg", "to_pos": _p58(549, 747)},
            {"swap_pose": ("sieg_rose", "sieg")},
            {"parallel": [
                _say(dm, "210003"),
                {"wait": 36},
                {"move": "sieg", "to_pos": _p58(546, 569), "speed": 26},
            ]},
            {"wait": 12},
            _say(dm, "210004"),
            # Cannon leaves the broom and joins him on the balcony.
            {"swap_pose": ("cannon_br", "cannon")},
            {"move": "cannon", "to_pos": _p58(458, 569), "speed": 22},
            {"dir": "cannon", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dm, "210005"),
            {"dir": "sieg", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dm, "210006"),
            {"wait": 12},
            _say(dm, "210007"),
            {"wait": 12},
            _say(dm, "210008"),
            # Gap d08->d09 (4.0s): Sieghard turns down with lightbulb (idea) emote at 3532.1s!
            {"dir": "sieg", "facing": "down", "sync": True},
            {"wait": 18},
            {"emote": "sieg", "kind": "idea", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            {"dir": "sieg", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dm, "210009"),
            {"wait": 12},
            _say(dm, "210010"),
            {"wait": 12},
            _say(dm, "210011"),
            {"wait": 16},
            _say(dm, "210012"),
            # Gap d12->d13 (9.83s): Cannon turns down, silence (...) at 3558.1s, walks down stairs to (440, 730)
            {"dir": "cannon", "facing": "down", "sync": True},
            {"wait": 24},
            {"emote": "cannon", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 60},
            {"parallel": [
                {"move": "cannon", "to_pos": _p58(440, 730), "speed": 14},
                {"wait": 20},
                {"dir": "sieg", "facing": "down"},
            ]},
            {"dir": "cannon", "facing": "down", "sync": True},
            {"wait": 30},
            _say(dm, "210013"),
            # Gap d13->d14 (6.83s): Cannon dashes up-right next to Sieghard (588, 622); Sieghard steps to (530, 595)
            {"wait": 30},
            {"parallel": [
                {"move": "cannon", "to_pos": _p58(588, 730), "speed": 20},
                {"move": "sieg", "to_pos": _p58(530, 595), "speed": 12},
            ]},
            {"move": "cannon", "to_pos": _p58(588, 622), "speed": 20},
            {"dir": "cannon", "facing": "down", "sync": True},
            {"dir": "sieg", "facing": "down", "sync": True},
            {"wait": 24},
            _say(dm, "210014"),
            {"wait": 75},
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
# Scene 2: 398120502 — 착실한 탐문 (sm05, 19 dlgs, BGM 400302)
# ---------------------------------------------------------------------------

def build_398120502(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 858)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            # 4 background bridge townspeople (always present)
            _npc("bg_l1", 200001, NPC_BG_OLDM, _p58(318, 628), "down"),
            _npc("bg_l2", 200002, NPC_BG_OLDW, _p58(380, 636), "down"),
            _npc("bg_r1", 200003, NPC_BG_BOY, _p58(756, 642), "down"),
            _npc("bg_r2", 200004, NPC_BG_GIRL, _p58(816, 650), "down"),
            # Cannon interviewing in center plaza
            _npc("cannon", 200005, NPC_CANON, _p58(552, 742), "down"),
            # Interviewees swapped across 3 quick black fades
            _npc("twn_a", 200006, NPC_TWN_A, _p58(552, 858), "up", visible=True),
            _npc("twn_b", 200007, NPC_TWN_B, _p58(552, 858), "up", visible=False),
            _npc("twn_c", 200008, NPC_TWN_C, _p58(518, 868), "up", visible=False),
            _npc("twn_d", 200009, NPC_TWN_D, _p58(586, 852), "up", visible=False),
            _npc("twn_e", 200010, NPC_TWN_E, _p58(552, 856), "up", visible=False),
        ],
        "steps": [
            {"wait": 30},
            # Segment 0: Townsfolk A
            _say(dm, "210001"),
            {"wait": 12},
            _say(dm, "210002"),
            # Fade cut 1 (3761.17..3761.90s): A -> B
            {"wait": 24},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            {"hide": "twn_a"},
            {"show": "twn_b"},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            # Segment 1: Townsfolk B
            _say(dm, "210003"),
            {"wait": 12},
            _say(dm, "210004"),
            # Fade cut 2 (3774.97..3775.70s): B -> C + D
            {"wait": 24},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            {"hide": "twn_b"},
            {"show": "twn_c"},
            {"show": "twn_d"},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            # Segment 2: Townsfolk C & D
            _say(dm, "210005"),
            {"wait": 12},
            _say(dm, "210006"),
            {"wait": 14},
            _say(dm, "210007"),
            {"wait": 12},
            _say(dm, "210008"),
            # Fade cut 3 (3799.47..3800.20s): C+D -> E
            {"wait": 24},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            {"hide": "twn_c"},
            {"hide": "twn_d"},
            {"show": "twn_e"},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            # Segment 3: Townsfolk E & Cannon
            _say(dm, "210009"),
            {"wait": 14},
            _say(dm, "210010"),
            {"wait": 12},
            _say(dm, "210011"),
            {"wait": 12},
            _say(dm, "210012"),
            {"wait": 12},
            _say(dm, "210013"),
            {"wait": 12},
            _say(dm, "210014"),
            {"wait": 12},
            _say(dm, "210015"),
            {"wait": 12},
            _say(dm, "210016"),
            {"wait": 12},
            _say(dm, "210017"),
            {"wait": 12},
            _say(dm, "210018"),
            {"wait": 12},
            _say(dm, "210019"),
            {"wait": 45},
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
# Scene 3: 398120503 — 조사 보고 (sm03, 11 dlgs, BGM 400318)
# ---------------------------------------------------------------------------

def build_398120503(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (11, 14),
        "start_dir": "down",
        "camera": {"pos": (668, 846)},
        "bgm": BGM_BARREN1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("sieg", 200001, NPC_SIEGHARD, _p58(552, 800), "right"),
            _npc("cannon", 200002, NPC_CANON, _p58(718, 800), "left"),
        ],
        "steps": [
            {"wait": 30},
            _say(dm, "210001"),
            {"dir": "sieg", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210002"),
            # Gap d02->d03 (4.17s): silence (...) on Sieghard (4106.6..4108.5s)
            {"wait": 24},
            {"emote": "sieg", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 60},
            _say(dm, "210003"),
            {"wait": 12},
            _say(dm, "210004"),
            {"wait": 12},
            _say(dm, "210005"),
            {"wait": 12},
            _say(dm, "210006"),
            # JP 4126 s: camera left edge 435, then back to 348 after line 7.
            {"wait": 24},
            {"camera": {"to_pos": (755, 846), "speed": 10}},
            {"dir": "cannon", "facing": "down", "sync": True},
            {"wait": 18},
            _say(dm, "210007"),
            {"camera": {"to_pos": (668, 846), "speed": 10}},
            {"wait": 12},
            _say(dm, "210008"),
            {"parallel": [
                {"dir": "sieg", "facing": "right"},
                {"dir": "cannon", "facing": "left"},
            ]},
            {"wait": 12},
            _say(dm, "210009"),
            # Gap d09->d10 (3.50s): question (?) on Sieghard (4148.8..4150.0s)
            {"wait": 20},
            {"emote": "sieg", "kind": "question", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            {"dir": "sieg", "facing": "down", "sync": True},
            _say(dm, "210010"),
            {"wait": 12},
            _say(dm, "210011"),
            # Outro (8.54s): note (♪) on Sieghard (4161.4..4162.6s), Sieghard walks down & exits!
            {"wait": 20},
            {"emote": "sieg", "kind": "note", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            {"parallel": [
                {"move": "sieg", "to_pos": _p58(552, 1460), "speed": 26},
                {"wait": 25},
                {"dir": "cannon", "facing": "down"},
            ]},
            {"hide": "sieg"},
            {"wait": 45},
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
# Scene 4: 398120601 — 지크의 도전 (sm09, 5 dlgs, BGM 400304)
# ---------------------------------------------------------------------------

def build_398120601(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 800)},
        "bgm": BGM_TOWER1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("dfina", 200001, NPC_DARK_FINA, _p58(525, 515), "up"),
            _npc("sieg", 200002, NPC_SIEGHARD, _p58(525, 1420), "up", visible=False),
            _obj("sieg_kneel", 200003, 1, _p116(525, 745), (116, 116), POSE_SIEG_KNEEL, visible=False),
            _obj("sieg_shield", 200004, 1, _p116(525, 745), (116, 116), POSE_SIEG_SHIELD_UP, visible=False),
        ],
        "steps": [
            {"wait": 30},
            _say(dm, "210001"),
            # Gap d01->d02 (4.0s): Sieghard rushes in to (525, 745), kneels dramatically; Dark Fina turns down!
            {"show": "sieg"},
            {"move": "sieg", "to_pos": _p58(525, 745), "speed": 28},
            {"swap_pose": ("sieg", "sieg_kneel")},
            {"wait": 24},
            {"dir": "dfina", "facing": "down", "sync": True},
            {"wait": 16},
            _say(dm, "210002"),
            # Gap d02->d03 (3.0s): Sieghard rises facing down, spins to face up at Fina
            {"swap_pose": ("sieg_kneel", "sieg")},
            {"dir": "sieg", "facing": "down", "sync": True},
            {"wait": 24},
            {"dir": "sieg", "facing": "left", "sync": True},
            {"wait": 12},
            {"dir": "sieg", "facing": "up", "sync": True},
            {"wait": 16},
            _say(dm, "210003"),
            {"wait": 12},
            _say(dm, "210004"),
            # Gap d04->d05 (1.5s): Sieghard draws mirror shield & whip stance!
            {"wait": 18},
            {"system_se": 4},
            {"swap_pose": ("sieg", "sieg_shield")},
            {"wait": 16},
            _say(dm, "210005"),
            {"wait": 45},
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
# Scene 5: 398120602 — 다시 시작 (sm09, 8 dlgs, BGM 400303)
# ---------------------------------------------------------------------------

def build_398120602(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 800)},
        "bgm": BGM_CAVE1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _obj("dfina_whip", 200001, 1, _p116(525, 515), (116, 116), POSE_DFINA_WHIP, visible=True),
            _npc("dfina", 200002, NPC_DARK_FINA, _p58(525, 515), "up", visible=False),
            _obj("sieg_shield", 200003, 1, _p116(525, 745), (116, 116), POSE_SIEG_SHIELD_UP, visible=True),
            _npc("sieg", 200004, NPC_SIEGHARD, _p58(525, 745), "up", visible=False),
        ],
        "steps": [
            # Intro: Dark Fina lowers whip and turns away (up)
            {"wait": 30},
            {"swap_pose": ("dfina_whip", "dfina")},
            {"dir": "dfina", "facing": "up", "sync": True},
            {"wait": 24},
            _say(dm, "210001"),
            {"dir": "dfina", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 12},
            # JP 202 s: Fina turns away while the third line is still open.
            {"parallel": [
                _say(dm, "210003"),
                {"wait": 76},
                {"dir": "dfina", "facing": "up"},
            ]},
            {"wait": 16},
            {"swap_pose": ("sieg_shield", "sieg")},
            {"move": "sieg", "to_pos": _p58(525, 568), "speed": 24},
            {"dir": "sieg", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210004"),
            {"dir": "dfina", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210005"),
            {"wait": 12},
            _say(dm, "210006"),
            {"wait": 12},
            _say(dm, "210007"),
            # Gap d07->d08 (4.0s): Sieghard walks back to (525, 745) and strikes shield stance again!
            {"move": "sieg", "to_pos": _p58(525, 745), "speed": 22},
            {"dir": "sieg", "facing": "up", "sync": True},
            {"wait": 18},
            {"system_se": 4},
            {"swap_pose": ("sieg", "sieg_shield")},
            {"wait": 16},
            _say(dm, "210008"),
            {"wait": 45},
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
# Scene 6: 398120603 — 전력으로 싸워라! (sm09, 6 dlgs, BGM 400303 -> 400320)
# ---------------------------------------------------------------------------

def build_398120603(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 800)},
        "bgm": BGM_CAVE1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _obj("dfina_whip", 200001, 1, _p116(525, 515), (116, 116), POSE_DFINA_WHIP, visible=True),
            _npc("dfina", 200002, NPC_DARK_FINA, _p58(525, 515), "up", visible=False),
            _obj("sieg_shield", 200003, 1, _p116(525, 745), (116, 116), POSE_SIEG_SHIELD_UP, visible=True),
            _npc("sieg", 200004, NPC_SIEGHARD, _p58(525, 745), "up", visible=False),
        ],
        "steps": [
            {"wait": 30},
            {"swap_pose": ("dfina_whip", "dfina")},
            {"dir": "dfina", "facing": "up", "sync": True},
            {"wait": 18},
            _say(dm, "210001"),
            # Gap d01->d02: Sieghard lowers shield facing up
            {"swap_pose": ("sieg_shield", "sieg")},
            {"dir": "sieg", "facing": "up", "sync": True},
            {"wait": 14},
            _say(dm, "210002"),
            {"wait": 12},
            _say(dm, "210003"),
            {"wait": 12},
            _say(dm, "210004"),
            # The pause continues through line 5. Music resumes when the hand lights up.
            {"wait": 20},
            {"emote": "dfina", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"bgm_fadeout": 60},
            {"wait": 45},
            {"dir": "dfina", "facing": "down", "sync": True},
            {"wait": 16},
            _say(dm, "210005"),
            {"system_se": 40},
            {"bgm": BGM_FORTRESS1, "fade": 20},
            # Layer 7 loops use viewport coordinates. The hand is at (532, 514)
            # in the field, with the camera centred on (550, 800).
            _bmb("2800", 2800, "eff_lighteff01_white.bmb", 302, 282, scale=13, loop=1),
            {"wait": 72},
            _say(dm, "210006"),
            {"wait": 45},
            _stop_bmb(2800),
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
# Scene 7: 398120604 — 라이벌 탄생 (sm01 -> sm14, 21 dlgs, BGM 400310 -> 400204)
# ---------------------------------------------------------------------------

def build_398120604(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 972)},
        "bgm": BGM_BOG1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("sieg", 200001, NPC_SIEGHARD, _p58(550, 1130), "up"),
            _npc("theo", 200002, NPC_THEOBALD, _p58(485, 340), "down", visible=False),
            _npc("diet", 200003, NPC_DIETLINDE, _p58(545, 340), "down", visible=False),
            _npc("cannon", 200004, NPC_CANON, _p58(655, 340), "down", visible=False),
            _obj("diet_sw", 200005, 1, _p116(577, 670), (116, 116), POSE_DIET_SWOON, visible=False),
            _obj("theo_p", 200006, 1, _p116(515, 910), (116, 116), POSE_THEO_FAB, visible=False),
            _obj("diet_p", 200007, 1, _p116(578, 910), (116, 116), POSE_DIET_FAB, visible=False),
            _obj("sieg_p", 200008, 1, _p116(550, 960), (116, 116), POSE_SIEG_FAB, visible=False),
            _obj("sieg_kn", 200009, 1, _p116(550, 960), (116, 116), POSE_SIEG_KNEEL, visible=False),
        ],
        "steps": [
            # Intro (11.5s): Dejected Sieghard walks slowly up corridor to (550, 960)
            {"wait": 30},
            {"move": "sieg", "to_pos": _p58(550, 960), "speed": 10},
            {"dir": "sieg", "facing": "up", "sync": True},
            {"letterbox": True},
            {"wait": 24},
            _say(dm, "210001"),
            # Gap d01->d02 (4.33s): Theobald & Dietlinde walk down into parlor (485,685) & (545,685)
            {"show": "theo"},
            {"show": "diet"},
            {"parallel": [
                {"move": "theo", "to_pos": _p58(485, 685), "speed": 18},
                {"move": "diet", "to_pos": _p58(545, 685), "speed": 18},
            ]},
            {"wait": 14},
            _say(dm, "210002"),
            {"wait": 12},
            _say(dm, "210003"),
            {"wait": 12},
            _say(dm, "210004"),
            # Gap d04->d05 (3.83s): Cannon walks down on right to (655, 685)
            {"show": "cannon"},
            {"move": "cannon", "to_pos": _p58(655, 685), "speed": 20},
            {"dir": "cannon", "facing": "down", "sync": True},
            {"wait": 16},
            _say(dm, "210005"),
            # Gap d05->d06: Sieghard & Dietlinde drop to their knees in shock ("!!")
            {"swap_pose": ("sieg", "sieg_kn")},
            {"swap_pose": ("diet", "diet_sw")},
            {"wait": 14},
            _say(dm, "210006"),
            {"wait": 16},
            _say(dm, "210007"),
            # The first shock cuts the music. Neither strike whites out the hall.
            {"bgm_fadeout": 60},
            {"se": 40},
            _bmb("2058", 2058, "bm_2031_thunder4.bmb", 548, 670),
            {"wait": 64},
            _say(dm, "210008"),
            {"wait": 12},
            _say(dm, "210009"),
            {"wait": 12},
            _say(dm, "210010"),
            # Gap d10->d11 (3.33s): silence (...) on swooning Dietlinde (522.0..524.0s)
            {"wait": 20},
            {"emote": "diet_sw", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 60},
            _say(dm, "210011"),
            # Gap d11->d12 (2.5s): Dietlinde recovers & stands up!
            {"swap_pose": ("diet_sw", "diet")},
            {"dir": "diet", "facing": "down", "sync": True},
            {"wait": 20},
            _say(dm, "210012"),
            {"wait": 16},
            _say(dm, "210013"),
            {"wait": 12},
            _say(dm, "210014"),
            {"wait": 12},
            _say(dm, "210015"),
            {"wait": 12},
            _say(dm, "210016"),
            # Gap d16->d17 (3.5s): Sieghard rises from knees realizing "Rival!"
            {"swap_pose": ("sieg_kn", "sieg")},
            {"dir": "sieg", "facing": "down", "sync": True},
            {"wait": 30},
            {"dir": "sieg", "facing": "up", "sync": True},
            {"wait": 20},
            _say(dm, "210017"),
            # Gap d17->d18 (3.5s): Blue epiphany flash on Sieghard!
            {"se": 40},
            _bmb("2058", 2058, "bm_2031_thunder4.bmb", 550, 960),
            {"wait": 154},
            _say(dm, "210018"),
            # Wait for Theobald to reach Sieghard before resuming the music.
            {"move": "theo", "to_pos": _p58(515, 910), "speed": 22},
            {"dir": "theo", "facing": "down", "sync": True},
            {"wait": 12},
            {"bgm": BGM_METROPOLIS, "fade": 20},
            _say(dm, "210019"),
            {"wait": 12},
            _say(dm, "210020"),
            # Gap d20->d21 (3.0s): Dietlinde rushes down to Sieghard while Cannon discreetly exits!
            {"parallel": [
                {"move": "diet", "to_pos": _p58(578, 910), "speed": 22},
                {"move": "cannon", "to_pos": _p58(655, 1590), "speed": 36},
            ]},
            {"hide": "cannon"},
            {"dir": "diet", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210021"),
            # Outro: Trio fabulous poses + Story Event 18 confetti burst -> red theater curtain sm14!
            {"swap_pose": ("theo", "theo_p")},
            {"swap_pose": ("diet", "diet_p")},
            {"swap_pose": ("sieg", "sieg_p")},
            {"system_se": 46},
            _bmb("2818", 2818, "mapstory18_confetti120fr.bmb", 550, 820, scale=110),
            {"wait": 120},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
            _move_map_cmd(14, 9, 14, ebc.DIR_DOWN),
        ],
    }

    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [],
        "steps": [
            {"wait": 120},
            {"bgm_fadeout": 60},
            {"wait": 45},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200010, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 8: 398120701 — 축복 없는 결단 (sm09 -> sm10 -> sm01, 32 dlgs, BGM 400308)
# ---------------------------------------------------------------------------

def build_398120701(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm09 (beige_palace_training_hall), d01..d18
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_WAY1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("dfina", 200001, NPC_DARK_FINA, _p58(525, 515), "up"),
            _obj("sieg_sh", 200002, 1, _p116(525, 705), (116, 116), POSE_SIEG_SHIELD_UP, visible=True),
            _npc("sieg", 200003, NPC_SIEGHARD, _p58(525, 705), "up", visible=False),
        ],
        "steps": [
            {"wait": 24},
            _say(dm, "210001"),
            {"wait": 12},
            _say(dm, "210002"),
            {"dir": "dfina", "facing": "down", "sync": True},
            {"swap_pose": ("sieg_sh", "sieg")},
            {"wait": 12},
            _say(dm, "210003"),
            {"wait": 12},
            _say(dm, "210004"),
            {"wait": 24},
            _say(dm, "210005"),
            {"dir": "dfina", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210006"),
            {"dir": "dfina", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210007"),
            # Gap d07->d08 (2.17s): exclamation (!) on Sieghard (1436.5..1437.4s)
            {"wait": 16},
            {"emote": "sieg", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210008"),
            {"wait": 12},
            _say(dm, "210009"),
            {"wait": 12},
            _say(dm, "210010"),
            {"wait": 12},
            _say(dm, "210011"),
            # Gap d11->d12 (1.83s): exclamation (!) on Sieghard (1451.1..1452.0s); Fina turns up
            {"emote": "sieg", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"dir": "dfina", "facing": "up", "sync": True},
            {"wait": 45},
            _say(dm, "210012"),
            {"dir": "dfina", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210013"),
            {"wait": 12},
            _say(dm, "210014"),
            {"wait": 12},
            _say(dm, "210015"),
            {"wait": 12},
            _say(dm, "210016"),
            {"dir": "dfina", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210017"),
            # Gap d17->d18 (6.0s): Dark Fina walks right & down past Sieghard and exits!
            {"wait": 24},
            {"move": "dfina", "to_pos": _p58(595, 515), "speed": 14},
            {"parallel": [
                {"move": "dfina", "to_pos": _p58(595, 1420), "speed": 24},
                {"wait": 45},
                {"dir": "sieg", "facing": "right"},
                {"wait": 30},
                {"dir": "sieg", "facing": "down"},
            ]},
            {"hide": "dfina"},
            {"wait": 24},
            _say(dm, "210018"),
            {"wait": 30},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
            _move_map_cmd(10, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm10 (spotlight_void_stage), d19..d21
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (554, 801)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("sieg", 200011, NPC_SIEGHARD, _p58(554, 705), "down"),
        ],
        "steps": [
            {"wait": 36},
            # Silence (...) on Sieghard under spotlight (1488.9..1491.0s)
            {"emote": "sieg", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 60},
            _say(dm, "210019"),
            {"wait": 12},
            _say(dm, "210020"),
            {"wait": 12},
            _say(dm, "210021"),
            {"wait": 30},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
            _move_map_cmd(1, 9, 14, ebc.DIR_UP),
        ],
    }

    # Chunk 3: sm01 (opera_banquet_parlor), d22..d32
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (552, 972)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("sieg", 200021, NPC_SIEGHARD, _p58(552, 945), "up"),
            _npc("theo", 200022, NPC_THEOBALD, _p58(522, 340), "down", visible=False),
            _npc("diet", 200023, NPC_DIETLINDE, _p58(582, 340), "down", visible=False),
        ],
        "steps": [
            {"wait": 24},
            _say(dm, "210022"),
            # Gap d22->d23 (3.83s): Theobald & Dietlinde enter from upper parlor to (522,560) & (582,560)
            {"show": "theo"},
            {"show": "diet"},
            {"parallel": [
                {"move": "theo", "to_pos": _p58(522, 560), "speed": 18},
                {"move": "diet", "to_pos": _p58(582, 560), "speed": 18},
            ]},
            {"wait": 14},
            _say(dm, "210023"),
            {"wait": 12},
            _say(dm, "210024"),
            {"dir": "sieg", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210025"),
            {"wait": 12},
            _say(dm, "210026"),
            # Gap d26->d27 (7.33s): Sieghard turns up with silence (...) emote (1532.3..1532.8s)
            {"wait": 30},
            {"dir": "sieg", "facing": "up", "sync": True},
            {"wait": 18},
            {"emote": "sieg", "kind": "silence", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            _say(dm, "210027"),
            {"wait": 12},
            _say(dm, "210028"),
            {"wait": 12},
            _say(dm, "210029"),
            # Gap d29->d30 (3.33s): Theobald & Dietlinde step down closer to (522,845) & (582,845)
            {"parallel": [
                {"move": "theo", "to_pos": _p58(522, 845), "speed": 14},
                {"move": "diet", "to_pos": _p58(582, 845), "speed": 14},
            ]},
            {"wait": 16},
            _say(dm, "210030"),
            {"wait": 12},
            _say(dm, "210031"),
            {"wait": 12},
            _say(dm, "210032"),
            # Outro (5.46s): Theobald & Dietlinde walk past Sieghard and exit down; Sieghard turns down alone
            {"parallel": [
                {"move": "theo", "to_pos": _p58(475, 895), "speed": 16},
                {"move": "diet", "to_pos": _p58(625, 895), "speed": 16},
            ]},
            {"parallel": [
                {"move": "theo", "to_pos": _p58(475, 1590), "speed": 28},
                {"move": "diet", "to_pos": _p58(625, 1590), "speed": 28},
                {"wait": 24},
                {"dir": "sieg", "facing": "down"},
            ]},
            {"hide": "theo"},
            {"hide": "diet"},
            {"wait": 45},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200010, "strip_end_scene": True},
            {"spec": p3, "director_eid": 200020, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 9: 398120702 — 시험받는 각오 (sm11, 15 dlgs, BGM 400310 -> 400320)
# ---------------------------------------------------------------------------

def build_398120702(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_DUO}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (552, 1264)},
        "bgm": BGM_BOG1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("sieg", 200001, NPC_SIEGHARD, _p58(552, 1170), "up"),
            _npc("theo", 200002, NPC_THEOBALD, _p58(518, 575), "down"),
            _npc("diet", 200003, NPC_DIETLINDE, _p58(586, 575), "down"),
            # Match the staged NPC centres, including the 10 px shift up the stairs.
            _obj("theo_crop", 200004, 1, _p116(518, 565), (116, 116), POSE_THEO_CROP, visible=False),
            _obj("theo_call", 200005, 1, _p116(518, 565), (116, 116), STAGE_THEO_CALL, visible=False),
            _obj("diet_fab", 200006, 1, _p116(576, 565), (116, 116), POSE_DIET_FAB, visible=False),
            _obj("diet_call", 200008, 1, _p116(576, 565), (116, 116), STAGE_DIET_CALL, visible=False),
            _obj("stage_dim", 200007, 1, (232, 232), (160, 116), STAGE_SHADE, layer=3, scale=400),
        ],
        "steps": [
            {"wait": 30},
            _say(dm, "210001"),
            # Gap d01->d02 (9.67s): Camera pans UP first (552,1264 -> 552,800), then Sieghard walks UP to (552,790)!
            {"camera": {"to_pos": (552, 800), "speed": 18}},
            {"wait": 16},
            {"move": "sieg", "to_pos": _p58(552, 790), "speed": 16},
            {"dir": "sieg", "facing": "up", "sync": True},
            {"wait": 30},
            {"system_se": 103},
            {"hide": "stage_dim"},
            _say(dm, "210002"),
            {"wait": 12},
            _say(dm, "210003"),
            {"wait": 12},
            _say(dm, "210004"),
            {"wait": 12},
            _say(dm, "210005"),
            {"wait": 12},
            _say(dm, "210006"),
            {"wait": 12},
            _say(dm, "210007"),
            {"wait": 12},
            _say(dm, "210008"),
            {"dir": "diet", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210009"),
            {"wait": 12},
            _say(dm, "210010"),
            {"wait": 12},
            _say(dm, "210011"),
            {"bgm_fadeout": 60},
            {"wait": 54},
            {"swap_pose": ("theo", "theo_call")},
            {"wait": 12},
            _say(dm, "210012"),
            {"wait": 18},
            {"swap_pose": ("diet", "diet_call")},
            {"wait": 12},
            _say(dm, "210013"),
            {"wait": 12},
            _say(dm, "210014"),
            {"wait": 12},
            {"bgm": BGM_FORTRESS1, "fade": 20},
            _say(dm, "210015"),
            {"wait": 30},
            {"system_se": 4},
            {"parallel": [
                {"swap_pose": ("theo_call", "theo_crop")},
                {"swap_pose": ("diet_call", "diet_fab")},
            ]},
            {"wait": 60},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_DUO: assets[FN_DUO]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 10: 398120703 — 지크의 출발 (sm15 -> sm14, 11 dlgs, BGM 400303)
# ---------------------------------------------------------------------------

def build_398120703(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 15,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_CAVE1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("theo", 200001, NPC_THEOBALD, _p58(518, 575), "down"),
            _npc("diet", 200002, NPC_DIETLINDE, _p58(586, 575), "down"),
            _npc("sieg", 200003, NPC_SIEGHARD, _p58(552, 790), "up"),
            _obj("theo_p", 200004, 1, _p116(530, 575), (116, 116), POSE_THEO_FAB, visible=False),
            _obj("diet_p", 200005, 1, _p116(572, 575), (116, 116), POSE_DIET_FAB, visible=False),
        ],
        "steps": [
            {"wait": 24},
            _say(dm, "210001"),
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 12},
            _say(dm, "210003"),
            # Gap d03->d04 (2.84s): Sieghard turns down & steps toward exit
            {"dir": "sieg", "facing": "down", "sync": True},
            {"move": "sieg", "to_pos": _p58(552, 835), "speed": 14},
            {"wait": 16},
            _say(dm, "210004"),
            # Gap d04->d05 (4.34s): Sieghard walks down and exits hall!
            {"move": "sieg", "to_pos": _p58(552, 1420), "speed": 24},
            {"hide": "sieg"},
            {"wait": 30},
            _say(dm, "210005"),
            {"parallel": [
                {"dir": "theo", "facing": "right"},
                {"dir": "diet", "facing": "left"},
            ]},
            {"wait": 12},
            _say(dm, "210006"),
            {"wait": 12},
            _say(dm, "210007"),
            {"wait": 12},
            _say(dm, "210008"),
            {"parallel": [
                {"dir": "theo", "facing": "down"},
                {"dir": "diet", "facing": "down"},
            ]},
            {"wait": 12},
            _say(dm, "210009"),
            # Gap d09->d10 (2.33s): Theobald & Dietlinde step together & strike fabulous farewell poses!
            {"parallel": [
                {"move": "theo", "to_pos": _p58(530, 575), "speed": 12},
                {"move": "diet", "to_pos": _p58(572, 575), "speed": 12},
            ]},
            {"swap_pose": ("theo", "theo_p")},
            {"swap_pose": ("diet", "diet_p")},
            {"wait": 16},
            _say(dm, "210010"),
            {"wait": 14},
            _say(dm, "210011"),
            # Outro: Confetti burst -> red theater curtain sm14!
            {"system_se": 46},
            _bmb("2818", 2818, "mapstory18_confetti120fr.bmb", 552, 560, scale=110),
            {"wait": 120},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
            _move_map_cmd(14, 9, 14, ebc.DIR_DOWN),
        ],
    }

    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [],
        "steps": [
            {"wait": 120},
            {"bgm_fadeout": 60},
            {"wait": 45},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200010, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 11: 398120801 — 베리어스의 갑옷 (sm12, 10 dlgs, BGM 400101 -> 400007)
# ---------------------------------------------------------------------------

def build_398120801(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 802)},
        "bgm": BGM_INITIATE,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            # All 7 armored Veritas assembled in canyon plateau
            _npc("light", 200001, NPC_LIGHT, _p58x116(552, 430), "up", size=(58, 116)),
            _npc("heavens", 200002, NPC_HEAVENS, _p58x116(475, 515), "up", size=(58, 116)),
            _npc("frost", 200003, NPC_FROST, _p58x116(705, 515), "up", size=(58, 116)),
            _npc("flame", 200004, NPC_FLAME, _p116(415, 600), "up", size=(116, 116)),
            _npc("waters", 200005, NPC_WATERS, _p58x116(630, 595), "up", size=(58, 116)),
            _npc("bolt", 200006, NPC_BOLT, _p58x116(765, 600), "up", size=(58, 116)),
            _npc("dark", 200007, NPC_DARK, _p58x116(552, 650), "up", size=(58, 116)),
            # Sieghard -> transforms into Veritas of the Earth (100001900)
            _npc("sieg", 200008, NPC_SIEGHARD, _p58(552, 1420), "up", visible=False),
            _npc("earth", 200009, NPC_EARTH, _p58x116(552, 815), "down", size=(58, 116), visible=False),
            _obj("earth_sw", 200010, 1, _p116(552, 815), (116, 116), POSE_EARTH_SWORD, visible=False),
            _obj("earth_sh", 200011, 1, _p116(552, 815), (116, 116), POSE_EARTH_CROUCH, visible=False),
        ],
        "steps": [
            # Intro -> d01: Sieghard walks up while 7 Veritas still face away; they turn down right after d01!
            {"wait": 10},
            {"show": "sieg"},
            {"move": "sieg", "to_pos": _p58(552, 815), "speed": 34},
            {"dir": "sieg", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210001"),
            {"parallel": [
                {"dir": "dark", "facing": "down"},
                {"dir": "flame", "facing": "down"},
                {"dir": "heavens", "facing": "down"},
                {"dir": "light", "facing": "down"},
                {"dir": "waters", "facing": "down"},
                {"dir": "frost", "facing": "down"},
                {"dir": "bolt", "facing": "down"},
            ]},
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 12},
            _say(dm, "210003"),
            # Gap d03->d04 (10.5s): Camera pans down (552,802 -> 552,918), silence (...) on Sieghard,
            # golden armor transformation VFX + white flash (132.8s) -> Veritas of the Earth!
            {"parallel": [
                {"camera": {"to_pos": (552, 918), "speed": 5}},
                {"emote": "sieg", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            ]},
            {"dir": "sieg", "facing": "down", "sync": True},
            {"se": 379},
            {"wait": 78},
            {"system_se": 80},
            _bmb("2801", 2801, "map_veritas_armor.bmb", 552, 815, scale=140),
            # The effect itself goes white 3.08–3.62 s after launch. Swap under it.
            {"wait": 198},
            {"swap_pose": ("sieg", "earth")},
            {"dir": "earth", "facing": "down", "sync": True},
            {"wait": 75},
            {"parallel": [
                _say(dm, "210004"),
                {"dir": "earth", "facing": "left"},
                {"wait": 58},
                {"dir": "earth", "facing": "up"},
                {"wait": 50},
                {"dir": "earth", "facing": "down"},
            ]},
            {"dir": "earth", "facing": "up", "sync": True},
            {"parallel": [
                _say(dm, "210005"),
                {"camera": {"to_pos": (552, 802), "speed": 10}},
            ]},
            # The camera is back above the ledge before the sword pose.
            {"wait": 18},
            {"swap_pose": ("earth", "earth_sw")},
            {"wait": 90},
            {"swap_pose": ("earth_sw", "earth")},
            {"dir": "earth", "facing": "up", "sync": True},
            {"wait": 18},
            _say(dm, "210006"),
            # d07..d08: Bolt, Flame, and Dark step forward to spar with Earthlord!
            {"parallel": [
                {"move": "bolt", "to_pos": _p58x116(715, 765), "speed": 14},
                {"wait": 12},
            ]},
            {"dir": "bolt", "facing": "left", "sync": True},
            _say(dm, "210007"),
            {"parallel": [
                {"move": "flame", "to_pos": _p116(415, 725), "speed": 16},
                {"move": "dark", "to_pos": _p58x116(552, 705), "speed": 12},
            ]},
            {"dir": "flame", "facing": "right", "sync": True},
            {"dir": "dark", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # Gap d09->d10 (5.17s): BGM switches 400101 -> 400007; Earthlord raises giant golden shield!
            {"wait": 135},
            {"bgm_fadeout": 60},
            {"wait": 112},
            {"se": 188},  # Closest recorded impact for the shield.
            {"swap_pose": ("earth", "earth_sh")},
            {"wait": 55},
            {"bgm": BGM_MIDBOSS, "fade": 20},
            _say(dm, "210010"),
            {"wait": 60},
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
# Scene 12: 398120802 — 아름다운 종막 (sm13 -> sm00, 35 dlgs, BGM 400101 -> 400309)
# ---------------------------------------------------------------------------

def build_398120802(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_TITLE},
        {"id": 2, "name": FN_POSE},
    ]

    # Chunk 1: sm13 (palace_windowed_corridor), d01..d21, BGM 400101
    # sm13 painted bounds x=[232..987]: starts at right (668,802) and pans LEFT to (552,802) revealing lower-left alcove!
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "right",
        "camera": {"pos": (668, 802)},
        "bgm": BGM_INITIATE,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("dfina", 200001, NPC_DARK_FINA, _p58(450, 675), "right"),
            _npc("earth", 200002, NPC_EARTH, _p58x116(160, 675), "right", size=(58, 116), visible=False),
            _obj("earth_sh", 200003, 2, _p116(435, 675), (116, 116), POSE_EARTH_SHIELD, visible=False),
            _obj("earth_sw", 200004, 2, _p116(435, 675), (116, 116), POSE_EARTH_SWORD, visible=False),
        ],
        "steps": [
            # Intro -> d01: Dark Fina walks right from (450,675) to (560,675) while camera starts at (668,802)
            {"move": "dfina", "to_pos": _p58(560, 675), "speed": 14},
            _say(dm, "210001"),
            # Gap d01->d02: Camera pans LEFT (668 -> 552) as Dark Fina walks to (640, 675) & Earthlord enters!
            {"parallel": [
                {"move": "dfina", "to_pos": _p58(640, 675), "speed": 16},
                {"camera": {"to_pos": (552, 802), "speed": 8}},
            ]},
            {"dir": "dfina", "facing": "left", "sync": True},
            {"show": "earth"},
            {"move": "earth", "to_pos": _p58x116(435, 675), "speed": 18},
            {"dir": "earth", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 12},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"dir": "dfina", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # Gap d09->d10 (3.0s): sweat drop emote on Dark Fina (686.2..687.4s)
            {"wait": 20},
            {"emote": "dfina", "kind": "sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210010"),
            {"dir": "dfina", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dm, "210011"),
            {"wait": 12},
            _say(dm, "210012"),
            {"wait": 12},
            _say(dm, "210013"),
            # Gap d13->d14 (2.33s): Earthlord flexes golden shield pose proudly!
            {"swap_pose": ("earth", "earth_sh")},
            {"wait": 60},
            {"se": 181},
            {"swap_pose": ("earth_sh", "earth")},
            {"dir": "earth", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dm, "210014"),
            # d15..d16: Earthlord points sword toward Dark Fina!
            {"system_se": 4},
            {"swap_pose": ("earth", "earth_sw")},
            {"wait": 12},
            _say(dm, "210015"),
            {"wait": 14},
            _say(dm, "210016"),
            # Gap d16->d17 (2.67s): question (?) emote on Earthlord (730.5..731.8s), lowers sword
            {"wait": 16},
            {"emote": "earth_sw", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            {"swap_pose": ("earth_sw", "earth")},
            {"dir": "earth", "facing": "right", "sync": True},
            _say(dm, "210017"),
            # Gap d17->d18 (3.67s): silence (...) emote on Dark Fina (735.3..737.2s)
            {"wait": 20},
            {"emote": "dfina", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 60},
            _say(dm, "210018"),
            {"wait": 10},
            _say(dm, "210019"),
            {"wait": 12},
            _say(dm, "210020"),
            {"wait": 12},
            _say(dm, "210021"),
            # Gap d21->d22: Dual gold + purple auras clash -> fade to black -> sm00 campsite!
            {"wait": 66},
            {"system_se": 40},
            # Layer 7 loops use viewport coordinates. Keep both actors lit
            # through the fade and stop both emitters before entering camp.
            _bmb("2800", 2800, "map_aldore_aura_in_loop_yellow.bmb", 197, 522, loop=1),
            _bmb("2655", 2655, "map_chapter_2_episode_5_koutei_aura_01.bmb", 427, 503, loop=1),
            {"wait": 182},
            {"bgm_fadeout": 60},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
            _stop_bmb(2800),
            _stop_bmb(2655),
            _move_map_cmd(0, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm00 (campsite_night), d22..d35, BGM 400309
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 806)},
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
        "fade_out": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
        "letterbox": True,
        "actors": [
            _npc("sieg", 200011, NPC_SIEGHARD, _p58(552, 595), "down"),
            _npc("raegen", 200012, NPC_RAEGEN, _p58(628, 705), "left"),
            _obj("cid", 200013, 2, _p116(435, 770), (116, 116), POSE_CID_SEATED),
            _npc("cid_ref", 200017, NPC_CID, _p58(435, 770), "down", visible=False),
            _npc("folka", 200014, NPC_FOLKA, _p58(508, 765), "up"),
            _npc("citra", 200015, NPC_CITRA, _p58(596, 800), "up"),
            _npc("ignacio", 200016, NPC_IGNACIO, _p116(552, 995), "up", size=(116, 116)),
        ],
        "steps": [
            {"wait": 30},
            _say(dm, "210022"),
            {"wait": 12},
            _say(dm, "210023"),
            {"wait": 12},
            _say(dm, "210024"),
            {"wait": 14},
            _say(dm, "210025"),
            {"wait": 12},
            _say(dm, "210026"),
            # Gap d26->d27 (3.17s): exclamation (!) on Folka noticing Cid crying (796.9..798.1s)
            {"wait": 18},
            {"emote": "folka", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210027"),
            # Gap d27->d28 (2.5s): Everyone turns down; camera pans DOWN (552,806 -> 552,922) revealing Ignacio!
            {"parallel": [
                {"camera": {"to_pos": (552, 922), "speed": 6}},
                {"dir": "folka", "facing": "down"},
                {"dir": "citra", "facing": "down"},
                {"dir": "raegen", "facing": "down"},
            ]},
            {"wait": 18},
            _say(dm, "210028"),
            {"wait": 12},
            _say(dm, "210029"),
            # Ignacio wakes up & walks up to (552, 865)!
            {"se": 101},
            {"move": "ignacio", "to_pos": _p116(552, 865), "speed": 14},
            {"dir": "ignacio", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210030"),
            {"wait": 12},
            _say(dm, "210031"),
            {"wait": 12},
            _say(dm, "210032"),
            # Gap d32->d33 (5.67s): silence (...) on Sieghard (822.2..824.1s), walks forward to (552, 670)!
            {"wait": 24},
            {"emote": "sieg", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 60},
            {"move": "sieg", "to_pos": _p58(552, 670), "speed": 14},
            {"dir": "sieg", "facing": "down", "sync": True},
            {"wait": 12},
            {"se": 379},
            _say(dm, "210033"),
            {"wait": 12},
            _say(dm, "210034"),
            # Gap d34->d35 (8.0s): Korean Episode Title Banner '화려한 지크하르트' plays again as gag!
            {"letterbox": False},
            {"wait": 24},
            {"event_title": FN_TITLE, "frames": 150},
            {"wait": 30},
            # Citra dashes in front of Ignacio to stop Sieghard's encore!
            {"move": "citra", "to_pos": _p58(552, 765), "speed": 26},
            {"dir": "citra", "facing": "down", "sync": True},
            {"letterbox": True},
            {"wait": 16},
            _say(dm, "210035"),
            {"wait": 12},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200010, "strip_end_scene": False},
        ],
        extra_res,
        {FN_TITLE: assets[FN_TITLE], FN_POSE: assets[FN_POSE]},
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
        if not pfn.startswith("c812p2_") or len(pfn) > 15:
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

    scenes_by_id = load_part2_dialogues()
    assets = build_custom_assets()
    sub_298121 = ebc.load_submaps_from_map_cpk(MAP_298121_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398120501", build_398120501(scenes_by_id["398120501"], assets), TEMPLATE_4FILE, [FN_POSE], [8]),
        ("398120502", build_398120502(scenes_by_id["398120502"]), TEMPLATE_3FILE, [], [5]),
        ("398120503", build_398120503(scenes_by_id["398120503"]), TEMPLATE_3FILE, [], [3]),
        ("398120601", build_398120601(scenes_by_id["398120601"], assets), TEMPLATE_4FILE, [FN_POSE], [9]),
        ("398120602", build_398120602(scenes_by_id["398120602"], assets), TEMPLATE_4FILE, [FN_POSE], [9]),
        ("398120603", build_398120603(scenes_by_id["398120603"], assets), TEMPLATE_4FILE, [FN_POSE], [9]),
        ("398120604", build_398120604(scenes_by_id["398120604"], assets), TEMPLATE_4FILE, [FN_POSE], [1, 14]),
        ("398120701", build_398120701(scenes_by_id["398120701"], assets), TEMPLATE_4FILE, [FN_POSE], [9, 10, 1]),
        ("398120702", build_398120702(scenes_by_id["398120702"], assets), TEMPLATE_4FILE, [FN_DUO], [11]),
        ("398120703", build_398120703(scenes_by_id["398120703"], assets), TEMPLATE_4FILE, [FN_POSE], [15, 14]),
        ("398120801", build_398120801(scenes_by_id["398120801"], assets), TEMPLATE_4FILE, [FN_POSE], [12]),
        ("398120802", build_398120802(scenes_by_id["398120802"], assets), TEMPLATE_5FILE, [FN_TITLE, FN_POSE], [13, 0]),
    ]

    total_rows = 0
    expected_total = 0
    reports = []
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_298121, active_mids, scenes_by_id[stem]["dialogue"])
        reports.append(rep)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != 187 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 187)")
    print(
        f"\nALL 12 AREA-812 PART 2 CPKs VERIFIED "
        f"({total_rows}/187 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, 0 transition flags)."
    )


if __name__ == "__main__":
    main()
