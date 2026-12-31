#!/usr/bin/env python3
"""Compile Area 812 (화려한 지크하르트 / 華麗なるジークハルト · Sieghard) Part 1 scenes (Stages 1-4).

All 10 scenes run on approved custom map CPK `build/out/story_reconstruct/812/29812100.cpk`
and output to `build/out/story_reconstruct/812/cpks/398120xxx.cpk`:
  1. 398120101.cpk (St1 아름다운 일족: sm00->sm01, 41 dlgs, BGM 400302->400308->400212)
  2. 398120102.cpk (St1 천재적인 착안점: sm02->sm14, 20 dlgs, BGM 400212->400102)
  3. 398120201.cpk (St2 사건 발생: sm03, 16 dlgs, BGM 400212)
  4. 398120202.cpk (St2 화려한 해결: sm04->sm05, 31 dlgs, BGM 400302->400317->400212->400006)
  5. 398120203.cpk (St2 형제의 승리: sm05, 5 dlgs, BGM 400317->400212)
  6. 398120301.cpk (St3 디트린데의 포고: sm03, 20 dlgs, BGM 400203)
  7. 398120302.cpk (St3 제재·미: sm06, 10 dlgs, BGM 400304)
  8. 398120303.cpk (St3 철학·미: sm06, 30 dlgs, BGM 400302->400310->400318)
  9. 398120401.cpk (St4 새로운 호소: sm03, 7 dlgs, BGM 400212)
 10. 398120402.cpk (St4 첫 패배: sm07, 24 dlgs, BGM 400317->400325)

Total: 204/204 verbatim KO dialogue lines from 812_s1_s2_dialogues.json (113) + 812_s3_s4_dialogues.json (91).
Unique CCTextureCache-safe asset prefix: `c812p1_` (<= 15 chars, zero collisions).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_812_part1_cpks.py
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
from make_812_part2_cpks import _bmb, _center_58_in_116, _load_cpk_png  # noqa: E402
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
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 PNG slots (16 chars)

# Unique CCTextureCache-safe PNG filenames (prefix c812p1_, <= 15 chars!)
FN_TITLE = "c812p1_tit.png"   # 14 chars: 640x96 Korean title banner '화려한 지크하르트'
FN_SPOT = "c812p1_spot.png"   # 15 chars: 320x568 theater spotlight vignette (scale=200 -> 640x1136)
FN_POSE = "c812p1_pose.png"   # 15 chars: 348x348 JP story poses, 116x116 cells

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_BATTLE_BOSS = "la006_battle_normalboss.acb"   # 400006
BGM_GATHERING = "la102_event_gathering.acb"       # 400102
BGM_PORTTOWN = "la203_town_porttown.acb"          # 400203
BGM_TOWN_O = "la212_la2_a004_town_O.acb"          # 400212
BGM_FOREST1 = "la302_dungeon_forest1.acb"         # 400302
BGM_TOWER1 = "la304_dungeon_tower1.acb"           # 400304
BGM_WAY1 = "la308_dungeon_way1.acb"               # 400308
BGM_BOG1 = "la310_dungeon_bog1.acb"               # 400310
BGM_RUINS1 = "la317_dungeon_ruins1.acb"           # 400317
BGM_BARREN1 = "la318_dungeon_barren1.acb"         # 400318
BGM_SIRENTOWER = "la325_dungeon_sirentower1.acb"  # 400325

# Verified native NPC IDs (100% matched against npc1.cpk)
NPC_SIEGHARD = 100010100    # 58x58 (232x232)
NPC_THEOBALD = 100016300    # 58x58
NPC_DIETLINDE = 100016400   # 58x58
NPC_CANON = 100016500       # 58x58 green-haired maid
NPC_RAEGEN = 100002300      # 58x58
NPC_IGNACIO = 100010000     # 116x116 (464x464)
NPC_CID = 100009800         # 58x58
NPC_FOLKA = 100009900       # 58x58
NPC_CITRA = 100005500       # 58x58
NPC_DARK_FINA = 100000310   # 58x58 Majin Fina (solid)
NPC_GARGOYLE = 900107900    # 116x116 (464x464) stone gargoyle

# Verified native townspeople / story extras (npc1.cpk)
NPC_MERCHANT = 200101210    # Red vest local merchant (201, 202, 203)
NPC_CULPRIT = 200102740     # Red-haired blue-headband woman culprit (202, 203)
NPC_ACCOMPLICE = 200102700  # Green-bandana man accomplice (202, 203)
NPC_FARMER_GIRL = 200101130 # Blonde brown-dress farmer girl (301)
NPC_RUFF_LEADER = 200102710 # Spiky red/orange hair red-scarf leader (302, 303)
NPC_RUFF_LEFT = 200101030   # Black hair blue overalls ruffian (302, 303)
NPC_RUFF_RIGHT = 200101150  # Dark hair tan poncho ruffian (302, 303)
NPC_INQUIRER = 200104000    # Red plumed cavalier hat inquirer (401)

# 5 Kids in 398120402
NPC_KID_GRN = 200101440     # Dark hair green shirt boy
NPC_KID_PINK = 200101500    # Pink pigtails girl
NPC_KID_BLND = 200101510    # Blonde pigtails teal dress girl
NPC_KID_RED = 200101410     # Red hair blue jacket boy
NPC_KID_ORNG = 200101400    # Orange hair green tunic boy

# 15 Townspeople crowd in 398120202 & 398120203
NPC_CROWD_BLUE = 200101110
NPC_CROWD_WHITE = 200101000
NPC_CROWD_OLDM = 200101600
NPC_CROWD_GRN = 200101100
NPC_CROWD_PURP = 200101300
NPC_CROWD_BOY = 200101410
NPC_CROWD_BLND = 200101130
NPC_CROWD_KID = 200101400
NPC_CROWD_OLDW = 200101700
NPC_CROWD_BLUH = 200101800
NPC_CROWD_ARMR = 200101910
NPC_CROWD_RED = 200101120
NPC_CROWD_GIRL = 200101510
NPC_CROWD_HAT = 200103100

# Pose atlas cell coordinates in FN_POSE (348x232 = 3x2 grid of 116x116 cells)
POSE_SIEG_SHIELD = (0, 0)     # Front guard with whip (0306, 0308)
POSE_SIEG_KNEEL = (116, 0)    # Back to camera, preparing to strike (0407)
POSE_SIEG_FAB = (232, 0)      # Open arms, no weapon
POSE_THEO_FAB = (0, 116)      # Raised arm in story costume
POSE_SIEG_RAISED = (0, 232)   # Small raised shield (0107, 0407)
POSE_DIET_FAB = (116, 116)    # Dietlinde fabulous parasol pose (unit7 100018104 LB p0)
POSE_RUFF_DOWN = (232, 116)   # Ruffian leader downed on ground (npc1 200102710 rotated)

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)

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


def _spot_actor(eid: int, image_id: int, cam_center: tuple[int, int], visible: bool = False) -> dict[str, Any]:
    """Full-viewport theater spotlight overlay anchored to camera center (left = cx-320, top = cy-568)."""
    left = int(cam_center[0]) - 320
    top = int(cam_center[1]) - 568
    return _obj(
        "spotlight", eid, image_id, (left, top),
        size=(320, 568), image_xy=(0, 0), visible=visible, layer=3, scale=200,
    )


def load_part1_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("812_s1_s2_dialogues.json", "812_s3_s4_dialogues.json"):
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

    # Soft dark drop shadow
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(21))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(9)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [18.0, 4.0, 6.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.90, 0.0, 1.0) * 255.0

    # Deep crimson-black double outline matching eventname_812.png
    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_rose = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    rim_inner = np.array(mask_bold.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    # Crimson-rose marbled gradient matching eventname_812.png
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

    # Subtle deterministic marble texture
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


def render_spotlight_bytes() -> bytes:
    """Render 320x568 translucent theatrical spotlight vignette (scale=200 -> 640x1136)."""
    w, h = 320, 568
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx = 160.0

    def _smoothstep(t: np.ndarray) -> np.ndarray:
        t = np.clip(t, 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    # Elliptical floor pool centered around y=225 (world y=450)
    ex = (xx - cx) / 148.0
    ey = (yy - 225.0) / 88.0
    ell_d = np.sqrt(ex * ex + ey * ey)
    pool = _smoothstep(1.0 - (ell_d - 0.72) / 0.36)

    # Diagonal light cone from top (half-width 76 at y=0 widening to 148 at y=225)
    cone_half = 76.0 + (148.0 - 76.0) * np.clip(yy / 225.0, 0.0, 1.0)
    cone_d = np.abs(xx - cx) / cone_half
    cone_v = _smoothstep((245.0 - yy) / 38.0)
    cone_mask = _smoothstep(1.0 - (cone_d - 0.72) / 0.34) * cone_v

    lit = np.maximum(pool, cone_mask)

    # Clear actor center (alpha ~6) rising gently to warm cream beam rim (alpha ~26)
    cd_x = (xx - cx) / 112.0
    cd_y = (yy - 205.0) / 112.0
    center_d = np.sqrt(cd_x * cd_x + cd_y * cd_y)
    center_clear = _smoothstep(1.0 - (center_d - 0.35) / 0.65)

    dark_a = np.power(1.0 - lit, 1.15) * 185.0
    beam_a = lit * (74.0 - 46.0 * center_clear)

    tot_a = np.clip(dark_a + beam_a, 0.0, 255.0)
    safe_a = np.where(tot_a > 1e-3, tot_a, 1.0)
    rgba = np.zeros((h, w, 4), dtype=np.float32)
    rgba[:, :, 0] = (beam_a * 255.0 + dark_a * 8.0) / safe_a
    rgba[:, :, 1] = (beam_a * 240.0 + dark_a * 6.0) / safe_a
    rgba[:, :, 2] = (beam_a * 200.0 + dark_a * 12.0) / safe_a
    rgba[:, :, 3] = tot_a
    return _png_bytes(np.clip(rgba, 0, 255).astype(np.uint8))


def _render_theo_lb_crop(img_rect: tuple[int, int, int, int]) -> np.ndarray:
    """Extract clean single-character fabulous pose from Theobald's unit7.cpk sheet into 116x116 cell."""
    got = qse.extract_cpk_files(JP_PACK / "unit7.cpk", {"unit_anime_100018104.png"})
    sheet = Image.open(io.BytesIO(got["unit_anime_100018104.png"])).convert("RGBA")
    x, y, w, h = img_rect
    crop = sheet.crop((x, y, x + w, y + h))
    cell = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    cell.alpha_composite(crop, ((116 - w) // 2, 92 - h))
    return np.array(cell, dtype=np.uint8)


def _render_ruff_down_cell() -> np.ndarray:
    """Render downed Ruffian Leader from genuine npc1.cpk/npc200102710.png rotated onto ground (no floating shadow)."""
    got = qse.extract_cpk_files(JP_PACK / "npc1.cpk", {"npc200102710.png"})
    sheet = Image.open(io.BytesIO(got["npc200102710.png"])).convert("RGBA")
    down_cell = sheet.crop((0, 0, 58, 58))
    arr = np.array(down_cell)
    # Remove ground shadow strip at bottom rows (y >= 49) before rotating
    arr[49:, :, 3] = 0
    lying = Image.fromarray(arr, mode="RGBA").rotate(90, resample=Image.NEAREST, expand=False)
    cell = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    cell.alpha_composite(lying, (29, 34))
    return np.array(cell, dtype=np.uint8)


def build_custom_assets() -> dict[str, bytes]:
    """Deterministically build all 3 c812p1_*.png assets from genuine JP CPKs + serif title."""
    sieg = _load_cpk_png("402220203.cpk", "npc100010101.png")
    theo = _load_cpk_png("402110402.cpk", "npc100016301.png")
    atlas = np.zeros((348, 348, 4), dtype=np.uint8)
    atlas[0:116, 0:116] = _center_58_in_116(sieg, 58, 0)
    atlas[0:116, 116:232] = _center_58_in_116(sieg, 0, 0)
    atlas[0:116, 232:348] = _center_58_in_116(sieg, 116, 116)
    atlas[116:232, 0:116] = _center_58_in_116(theo, 0, 116)
    atlas[116:232, 116:232] = _render_theo_lb_crop((336, 864, 48, 64))
    atlas[116:232, 232:348] = _render_ruff_down_cell()
    atlas[232:348, 0:116] = _center_58_in_116(sieg, 232, 0, 116, 116)

    return {
        FN_TITLE: render_title_812_ko_bytes("화려한 지크하르트"),
        FN_SPOT: render_spotlight_bytes(),
        FN_POSE: _png_bytes(atlas),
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
# Scene 1: 398120101 — 아름다운 일족 (sm00 -> sm01, 41 dlgs)
# ---------------------------------------------------------------------------

def build_398120101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_TITLE},
        {"id": 2, "name": FN_SPOT},
        {"id": 3, "name": FN_POSE},
    ]

    # Part 1: sm00 (campsite_night), d1..d24, BGM 400302 -> 400308, event_title after d23
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("ignacio", 200001, NPC_IGNACIO, _p116(513, 686), "right", size=(116, 116)),
            _npc("cid", 200002, NPC_CID, _p58(434, 722), "right"),
            _npc("raegen", 200003, NPC_RAEGEN, _p58(606, 712), "left"),
            _npc("folka", 200004, NPC_FOLKA, _p58(459, 826), "up"),
            _npc("citra", 200005, NPC_CITRA, _p58(574, 860), "up"),
            _npc("sieg", 200006, NPC_SIEGHARD, _p58(672, 786), "left"),
        ],
        "steps": [
            {"wait": 60},
            _say(dm, "210001"),
            {"wait": 10},
            {"dir": "ignacio", "facing": "down", "sync": True},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # Emote: Citra silence (...) at 250.4..252.3s
            {"emote": "citra", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 12},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            # Emote: Ignacio question (?) during d15 at 319.9..321.2s
            {"parallel": [
                _say(dm, "210015"),
                {"wait": 16},
                {"emote": "ignacio", "kind": "question", "frames": 50, "offset_x": 0, "offset_y": -18},
            ]},
            {"bgm_fadeout": 60},
            {"move": "sieg", "to_pos": _p58(662, 650), "speed": 14},
            {"dir": "sieg", "facing": "down", "sync": True},
            {"wait": 15},
            _say(dm, "210016"),
            {"wait": 10},
            {"bgm": BGM_WAY1, "fade": 20},
            _say(dm, "210017"),
            {"wait": 10},
            _say(dm, "210018"),
            {"wait": 8},
            {"move": "sieg", "to_pos": _p58(548, 565), "speed": 18},
            {"dir": "sieg", "facing": "down", "sync": True},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            # Emote: Sieghard question (?) at 355.9..357.2s
            {"emote": "sieg", "kind": "question", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210022"),
            {"wait": 12},
            _say(dm, "210023"),
            # Episode Title Banner '화려한 지크하르트' (370..376s)
            {"letterbox": False},
            {"wait": 24},
            {"event_title": FN_TITLE, "frames": 150},
            {"wait": 45},
            {"letterbox": True},
            # The title cue dies away during the last line, before the quiet oath.
            {"parallel": [
                _say(dm, "210024"),
                {"wait": 36},
                {"bgm_fadeout": 60},
            ]},
            {"wait": 30},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
            _move_map_cmd(1, 9, 14, ebc.DIR_UP),
        ],
    }

    # Part 2: sm01 (opera_banquet_parlor), d25..d41, silence until Theobald enters (400212)
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 886)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": False,
        "actors": [
            _npc("sieg", 200011, NPC_SIEGHARD, _p58(547, 612), "down"),
            _npc("theo", 200012, NPC_THEOBALD, _p58(140, 740), "right", visible=False),
            _npc("diet", 200013, NPC_DIETLINDE, _p58(960, 740), "left", visible=False),
            # Poses on c812p1_pose.png (image_id=3)
            _obj("sieg_p", 200014, 3, _p116(539, 636), (116, 116), POSE_SIEG_FAB, visible=False),
            _obj("theo_p", 200015, 3, _p116(453, 758), (116, 116), POSE_THEO_FAB, visible=False),
            _obj("diet_p", 200016, 3, _p116(626, 747), (116, 116), POSE_DIET_FAB, visible=False),
            # Theater spotlight on layer 3 (image_id=2)
            _spot_actor(200017, 2, (552, 800), visible=False),
        ],
        "steps": [
            # Camera pans UP (552,886 -> 552,800) revealing Sieghard standing in parlor facing down
            {"camera": {"to_pos": (552, 800), "speed": 10}},
            {"wait": 30},
            # Spotlight ON for Sieghard's coming-of-age oath (392s)
            {"system_se": 103},
            {"show": "spotlight"},
            {"wait": 30},
            {"letterbox": True},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            {"wait": 24},
            {"bgm": BGM_TOWN_O, "fade": 20},
            # Theobald enters from left under spotlight -> poses (d27..d28)
            {"show": "theo"},
            {"move": "theo", "to_pos": _p58(460, 740), "speed": 18},
            {"dir": "theo", "facing": "down", "sync": True},
            _say(dm, "210027"),
            {"wait": 10},
            _say(dm, "210028"),
            {"wait": 12},
            # Dietlinde enters from right under spotlight -> poses (d29..d30)
            {"show": "diet"},
            {"move": "diet", "to_pos": _p58(635, 740), "speed": 18},
            {"dir": "diet", "facing": "down", "sync": True},
            _say(dm, "210029"),
            {"wait": 10},
            _say(dm, "210030"),
            {"wait": 24},
            # Spotlight OFF; Theobald & Dietlinde turn up toward Sieghard (d31..d39)
            {"hide": "spotlight"},
            {"parallel": [
                {"dir": "theo", "facing": "up"},
                {"dir": "diet", "facing": "up"},
            ]},
            {"wait": 16},
            _say(dm, "210031"),
            {"wait": 10},
            _say(dm, "210032"),
            {"wait": 10},
            _say(dm, "210033"),
            {"wait": 10},
            {"parallel": [
                {"move": "theo", "to_pos": _p58(518, 758), "speed": 12},
                {"dir": "diet", "facing": "left"},
            ]},
            _say(dm, "210034"),
            {"wait": 10},
            _say(dm, "210035"),
            {"wait": 10},
            _say(dm, "210036"),
            {"move": "theo", "to_pos": _p58(453, 758), "speed": 12},
            {"dir": "theo", "facing": "right", "sync": True},
            _say(dm, "210037"),
            {"wait": 10},
            _say(dm, "210038"),
            {"wait": 10},
            {"parallel": [
                {"dir": "theo", "facing": "up"},
                {"dir": "diet", "facing": "up"},
            ]},
            _say(dm, "210039"),
            {"wait": 20},
            # Spotlight BACK ON for '창고로!' trio pose (d40..d41)
            {"system_se": 103},
            {"show": "spotlight"},
            {"parallel": [
                {"dir": "theo", "facing": "down"},
                {"dir": "diet", "facing": "down"},
            ]},
            {"swap_pose": ("theo", "theo_p")},
            {"swap_pose": ("diet", "diet_p")},
            {"wait": 14},
            _say(dm, "210040"),
            {"swap_pose": ("sieg", "sieg_p")},
            {"wait": 10},
            _say(dm, "210041"),
            {"wait": 60},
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
        {FN_TITLE: assets[FN_TITLE], FN_SPOT: assets[FN_SPOT], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 2: 398120102 — 천재적인 착안점 (sm02 -> sm14, 20 dlgs)
# ---------------------------------------------------------------------------

def build_398120102(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Part 1: sm02 (backstage_dressing_room), d1..d20, BGM 400212 -> 400102
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 658)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("canon", 200001, NPC_CANON, _p58(255, 390), "up"),
            _npc("sieg", 200002, NPC_SIEGHARD, _p58(547, 675), "down"),
            _npc("theo", 200003, NPC_THEOBALD, _p58(461, 910), "up"),
            _npc("diet", 200004, NPC_DIETLINDE, _p58(635, 910), "up"),
            _obj("sieg_sh", 200005, 1, _p116(547, 633), (116, 116), POSE_SIEG_RAISED, visible=False),
            _obj("theo_p", 200006, 1, _p116(492, 748), (116, 116), POSE_THEO_FAB, visible=False),
            _obj("diet_p", 200007, 1, _p116(602, 748), (116, 116), POSE_DIET_FAB, visible=False),
        ],
        "steps": [
            # Opening pan DOWN (552,658 -> 552,800) while Canon exits up-left and trio steps into place
            {"parallel": [
                {"camera": {"to_pos": (552, 800), "speed": 12}},
                {"move": "canon", "to_pos": _p58(255, 110), "speed": 20},
                {"move": "sieg", "to_pos": _p58(547, 626), "speed": 10},
                {"move": "theo", "to_pos": _p58(461, 804), "speed": 14},
                {"move": "diet", "to_pos": _p58(635, 804), "speed": 14},
            ]},
            {"dir": "sieg", "facing": "down", "sync": True},
            {"hide": "canon"},
            {"letterbox": True},
            {"wait": 12},
            _say(dm, "210001"),
            {"wait": 10},
            {"dir": "theo", "facing": "down", "sync": True},
            _say(dm, "210002"),
            {"wait": 10},
            {"dir": "theo", "facing": "up", "sync": True},
            _say(dm, "210003"),
            {"wait": 10},
            {"dir": "diet", "facing": "down", "sync": True},
            _say(dm, "210004"),
            {"wait": 12},
            {"dir": "diet", "facing": "up", "sync": True},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            # Emote: Sieghard silence (...) at 888.1..890.1s, then steps up to weapon chest
            {"emote": "sieg", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"bgm_fadeout": 60},
            {"wait": 30},
            {"move": "sieg", "to_pos": _p58(547, 595), "speed": 12},
            {"wait": 12},
            _say(dm, "210007"),
            {"wait": 10},
            {"dir": "sieg", "facing": "down", "sync": True},
            _say(dm, "210008"),
            # The standalone flash is invisible on this map. Swap under opaque white.
            {"wait": 18},
            {"system_se": 105},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 36},
            {"swap_pose": ("sieg", "sieg_sh")},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 10},
            {"bgm": BGM_GATHERING, "fade": 10},
            {"wait": 12},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            # Theobald & Dietlinde step closer up toward Sieghard (920..922s)
            {"parallel": [
                {"move": "theo", "to_pos": _p58(492, 770), "speed": 12},
                {"move": "diet", "to_pos": _p58(602, 770), "speed": 12},
            ]},
            {"parallel": [
                {"dir": "theo", "facing": "up"},
                {"dir": "diet", "facing": "up"},
            ]},
            {"wait": 10},
            _say(dm, "210012"),
            # Lower the mirror to speak, then raise it again before the reply.
            {"se": 181},
            {"swap_pose": ("sieg_sh", "sieg")},
            {"dir": "sieg", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 10},
            {"swap_pose": ("sieg", "sieg_sh")},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"se": 181},
            {"swap_pose": ("sieg_sh", "sieg")},
            {"dir": "sieg", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210016"),
            # Simultaneous exclamation (!) emotes on BOTH Theobald & Dietlinde (955.7..957.0s)
            {"parallel": [
                {"emote": "theo", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"emote": "diet", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 24},
            # JP 957.13 s: the same strike and sound as the two shocks in the parlor.
            {"se": 40},
            _bmb("2058", 2058, "bm_2031_thunder4.bmb", 548, 744),
            {"wait": 110},
            _say(dm, "210017"),
            {"wait": 10},
            _say(dm, "210018"),
            {"wait": 10},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            # Celebratory pose before red theater curtain drops (985..989.5s)
            {"swap_pose": ("theo", "theo_p")},
            {"swap_pose": ("diet", "diet_p")},
            _bmb("2818", 2818, "mapstory18_confetti120fr.bmb", 552, 654, scale=110),
            {"wait": 120},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
            _move_map_cmd(14, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Part 2: sm14 (red_theater_curtain) — chapter-end curtain close (989..994.9s)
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
# Scene 3: 398120201 — 사건 발생 (sm03, 16 dlgs, BGM 400212)
# ---------------------------------------------------------------------------

def build_398120201(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_SPOT},
        {"id": 2, "name": FN_POSE},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (11, 16),
        "start_dir": "down",
        "camera": {"pos": (668, 906)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("theo", 200001, NPC_THEOBALD, _p58(664, 675), "down"),
            _npc("merch", 200002, NPC_MERCHANT, _p58(663, 839), "up"),
            _npc("sieg", 200003, NPC_SIEGHARD, _p58(1080, 725), "left", visible=False),
            _obj("theo_p", 200004, 2, _p116(635, 737), (116, 116), POSE_THEO_FAB, visible=False),
            _obj("sieg_p", 200005, 2, _p116(693, 737), (116, 116), POSE_SIEG_FAB, visible=False),
            _spot_actor(200006, 1, (668, 906), visible=False),
        ],
        "steps": [
            {"wait": 45},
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
            # Sieghard runs in from right (1108.5..1111.0s) while Theobald & Merchant turn right!
            {"show": "sieg"},
            {"parallel": [
                {"dir": "theo", "facing": "right"},
                {"dir": "merch", "facing": "right"},
                {"move": "sieg", "to_pos": _p58(735, 725), "speed": 34},
                _say(dm, "210012"),
            ]},
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            # Merchant steps aside left; Theobald & Sieghard position center side-by-side (1120.5s)
            {"parallel": [
                {"move": "merch", "to_pos": _p58(542, 815), "speed": 18},
                {"move": "theo", "to_pos": _p58(635, 720), "speed": 14},
                {"move": "sieg", "to_pos": _p58(705, 720), "speed": 14},
            ]},
            {"parallel": [
                {"dir": "merch", "facing": "right"},
                {"dir": "theo", "facing": "down"},
                {"dir": "sieg", "facing": "down"},
            ]},
            # SPOTLIGHT ON + fabulous duo pose '현장으로!' (1122.5s)
            {"show": "spotlight"},
            {"swap_pose": ("theo", "theo_p")},
            {"swap_pose": ("sieg", "sieg_p")},
            {"wait": 14},
            _say(dm, "210015"),
            {"wait": 12},
            _say(dm, "210016"),
            {"wait": 60},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_SPOT: assets[FN_SPOT], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Shared 15-townsperson plaza crowd helper (398120202 sm05 & 398120203 sm05)
# ---------------------------------------------------------------------------

def _plaza_crowd_actors(start_eid: int = 200020) -> list[dict[str, Any]]:
    """Exact 15 townspeople in sm05 (world coords = (232 + sx, 522 + sy) from 202_plaza_crowd @ 1550s)."""
    # At 1550s, cam=(552, 1090) -> viewport_tl = (232, 522)
    specs = [
        ("cr01", NPC_CROWD_BLUE,  344, 820, "up"),
        ("cr02", NPC_CROWD_WHITE, 460, 792, "up"),
        ("cr03", NPC_CROWD_OLDM,  518, 858, "up"),
        ("cr04", NPC_CROWD_GRN,   604, 820, "up"),
        ("cr05", NPC_CROWD_PURP,  662, 877, "up"),
        ("cr06", NPC_CROWD_BOY,   722, 862, "up"),
        ("cr07", NPC_CROWD_BLND,  810, 877, "up"),
        ("cr08", NPC_CROWD_KID,   372, 887, "up"),
        ("cr09", NPC_CROWD_OLDW,  460, 912, "up"),
        ("cr10", NPC_CROWD_BLUH,  574, 934, "up"),
        ("cr11", NPC_CROWD_ARMR,  692, 967, "up"),
        ("cr12", NPC_CROWD_RED,   314, 992, "up"),
        ("cr13", NPC_CROWD_GRN,   402, 967, "up"),
        ("cr14", NPC_CROWD_GIRL,  460, 1002, "up"),
        ("cr15", NPC_CROWD_HAT,   780, 992, "up"),
    ]
    return [_npc(nm, start_eid + i, nid, _p58(wx, wy), fc) for i, (nm, nid, wx, wy, fc) in enumerate(specs)]


# ---------------------------------------------------------------------------
# Scene 4: 398120202 — 화려한 해결 (sm04 -> sm05, 31 dlgs)
# ---------------------------------------------------------------------------

def build_398120202(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # Part 1: sm04 (backstage_tavern_lounge), d1..d9, BGM 400302 -> 400317
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (13, 14),
        "start_dir": "up",
        "camera": {"pos": (784, 800)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("theo", 200001, NPC_THEOBALD, _p58(755, 657), "up"),
            _npc("sieg", 200002, NPC_SIEGHARD, _p58(833, 692), "up"),
            _npc("merch", 200003, NPC_MERCHANT, _p58(779, 860), "up"),
        ],
        "steps": [
            # Merchant walks up to greet them (1449..1451s)
            {"move": "merch", "to_pos": _p58(779, 766), "speed": 16},
            {"letterbox": True},
            {"wait": 10},
            _say(dm, "210001"),
            # Theobald walks up & left behind counter while camera pans LEFT (784,800 -> 552,800) (1458..1464.4s)
            {"move": "theo", "to_pos": _p58(755, 595), "speed": 16},
            {"parallel": [
                {"move": "theo", "to_pos": _p58(535, 595), "speed": 20},
                {"camera": {"to_pos": (552, 800), "speed": 20}},
                {"dir": "merch", "facing": "left"},
                {"dir": "sieg", "facing": "left"},
            ]},
            {"dir": "theo", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210002"),
            # Emote: Theobald exclamation (!) at 1469.6..1470.9s
            {"emote": "theo", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"bgm_fadeout": 60},
            {"wait": 24},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # Camera pans RIGHT (552,800 -> 668,800) as Merchant & Sieghard walk closer left (1479..1482s)
            {"parallel": [
                {"camera": {"to_pos": (668, 800), "speed": 20}},
                {"move": "merch", "to_pos": _p58(600, 595), "speed": 18},
                {"move": "sieg", "to_pos": _p58(695, 692), "speed": 16},
                {"dir": "theo", "facing": "right"},
                _say(dm, "210005"),
            ]},
            {"dir": "merch", "facing": "left", "sync": True},
            {"wait": 12},
            # Staging inserts Sieghard's approach immediately before the line.
            {"parallel": [
                _say(dm, "210006"),
                {"wait": 16},
                {"bgm": BGM_RUINS1, "fade": 20},
            ]},
            # Emote: Merchant question (?) at 1491.8..1493.1s
            {"emote": "merch", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 20},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            _move_map_cmd(5, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Part 2: sm05 (town_canal_bridge_plaza), d10..d31, BGM 400317 -> 400212 -> 400006
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("merch", 200011, NPC_MERCHANT, _p58(432, 675), "down"),
            _npc("theo", 200012, NPC_THEOBALD, _p58(548, 705), "down"),
            _npc("sieg", 200013, NPC_SIEGHARD, _p58(664, 675), "down"),
            _npc("culprit", 200014, NPC_CULPRIT, _p58(577, 1057), "up"),
            _npc("accomp", 200015, NPC_ACCOMPLICE, _p58(522, 1027), "up"),
            *_plaza_crowd_actors(200020),
        ],
        "steps": [
            {"wait": 24},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 12},
            _say(dm, "210012"),
            # Camera pans DOWN into crowd (552,800 -> 552,1090, speed=20, 2.4s) (1541..1543.5s)
            {"camera": {"to_pos": (552, 1090), "speed": 20}},
            {"wait": 12},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            {"bgm_fadeout": 60},
            {"wait": 94},
            {"se": 725},
            {"wait": 36},
            # Accomplice panics and runs UP into clearing (1567..1575.5s), camera pans UP (552,1090 -> 552,916)
            {"parallel": [
                _say(dm, "210017"),
                {"wait": 20},
                {"move": "accomp", "to_pos": _p58(595, 860), "speed": 24},
            ]},
            {"parallel": [
                {"camera": {"to_pos": (552, 916), "speed": 35}},
                {"move": "culprit", "to_pos": _p58(545, 860), "speed": 28},
            ]},
            {"dir": "culprit", "facing": "right", "sync": True},
            {"dir": "accomp", "facing": "left", "sync": True},
            # The crowd must finish moving before the new cue starts.
            {"parallel": [
                _say(dm, "210018"),
                {"wait": 24},
                {"bgm": BGM_TOWN_O, "fade": 15},
            ]},
            {"wait": 10},
            {"parallel": [
                {"dir": "culprit", "facing": "up"},
                {"dir": "accomp", "facing": "up"},
            ]},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            {"wait": 10},
            {"dir": "culprit", "facing": "right", "sync": True},
            _say(dm, "210021"),
            {"wait": 10},
            _say(dm, "210022"),
            {"wait": 10},
            {"dir": "accomp", "facing": "up", "sync": True},
            _say(dm, "210023"),
            {"wait": 10},
            _say(dm, "210024"),
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            {"wait": 10},
            {"bgm_fadeout": 60},
            {"dir": "culprit", "facing": "up", "sync": True},
            _say(dm, "210027"),
            {"move": "culprit", "to_pos": _p58(545, 825), "speed": 18, "sync": False},
            _say(dm, "210028"),
            {"wait": 24},
            {"bgm": BGM_BATTLE_BOSS, "fade": 10},
            {"wait": 10},
            _say(dm, "210029"),
            {"wait": 10},
            _say(dm, "210030"),
            {"wait": 8},
            {"move": "sieg", "to_pos": _p58(570, 745), "speed": 20, "sync": False},
            _say(dm, "210031"),
            {"sync": True},
            {"wait": 30},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200010, "strip_end_scene": False},
        ],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 398120203 — 형제의 승리 (sm05, 5 dlgs, BGM 400317 -> 400212)
# ---------------------------------------------------------------------------

def build_398120203(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # Crowd parted slightly around central clearing (from 203_plaza_guard @ 1720s, cam=(552,916) -> tl=(232,348))
    crowd_203 = [
        ("cr01", NPC_CROWD_BLUE,  282, 820, "right"),
        ("cr02", NPC_CROWD_WHITE, 344, 792, "right"),
        ("cr03", NPC_CROWD_OLDM,  405, 858, "right"),
        ("cr04", NPC_CROWD_GRN,   662, 820, "left"),
        ("cr05", NPC_CROWD_PURP,  690, 877, "left"),
        ("cr06", NPC_CROWD_BOY,   722, 862, "left"),
        ("cr07", NPC_CROWD_BLND,  810, 877, "left"),
        ("cr08", NPC_CROWD_KID,   312, 887, "right"),
        ("cr09", NPC_CROWD_OLDW,  375, 912, "right"),
        ("cr10", NPC_CROWD_BLUH,  662, 955, "left"),
        ("cr11", NPC_CROWD_ARMR,  692, 995, "left"),
        ("cr12", NPC_CROWD_RED,   252, 992, "right"),
        ("cr13", NPC_CROWD_GRN,   340, 967, "right"),
        ("cr14", NPC_CROWD_GIRL,  402, 1002, "right"),
        ("cr15", NPC_CROWD_HAT,   780, 992, "left"),
    ]
    crowd_actors = [_npc(nm, 200020 + i, nid, _p58(wx, wy), fc) for i, (nm, nid, wx, wy, fc) in enumerate(crowd_203)]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 16),
        "start_dir": "down",
        "camera": {"pos": (552, 916)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("merch", 200001, NPC_MERCHANT, _p58(432, 675), "down"),
            _npc("theo", 200002, NPC_THEOBALD, _p58(548, 650), "down"),
            _npc("sieg", 200003, NPC_SIEGHARD, _p58(578, 720), "down"),
            _npc("culprit", 200004, NPC_CULPRIT, _p58(548, 843), "up"),
            _npc("accomp", 200005, NPC_ACCOMPLICE, _p58(607, 843), "left"),
            _npc("canon", 200006, NPC_CANON, _p58(960, 795), "left", visible=False),
            *crowd_actors,
        ],
        "steps": [
            {"wait": 30},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            # Canon walks in from right and escorts Culprit & Accomplice off-screen right (1718..1728s)!
            {"letterbox": False},
            {"show": "canon"},
            {"move": "canon", "to_pos": _p58(662, 795), "speed": 22},
            {"wait": 18},
            {"parallel": [
                {"move": "canon", "to_pos": _p58(980, 795), "speed": 24},
                {"move": "accomp", "to_pos": _p58(970, 843), "speed": 24},
                {"move": "culprit", "to_pos": _p58(960, 843), "speed": 24},
            ]},
            {"bgm_fadeout": 60},
            # Internal black fade (1729.4..1731.6s): clear crowd & culprits, reposition trio
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 9},
            {"hide": "canon"},
            {"hide": "culprit"},
            {"hide": "accomp"},
            *[{"hide": f"cr{i:02d}"} for i in range(1, 16)],
            {"parallel": [
                {"teleport": "merch", "to_pos": _p58(260, 795)},
                {"teleport": "theo", "to_pos": _p58(548, 775)},
                {"teleport": "sieg", "to_pos": _p58(607, 795)},
                {"dir": "merch", "facing": "right"},
                {"dir": "theo", "facing": "left"},
                {"dir": "sieg", "facing": "left"},
            ]},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 9},
            # Merchant runs up from left to thank the brothers during d3 (1734..1738s)
            {"letterbox": True},
            {"bgm": BGM_TOWN_O, "fade": 20},
            {"parallel": [
                {"move": "merch", "to_pos": _p58(460, 795), "speed": 22},
                _say(dm, "210003"),
            ]},
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            # Brothers turn down triumphantly with slight pan right (1755..1759s)
            {"parallel": [
                {"dir": "theo", "facing": "down"},
                {"dir": "sieg", "facing": "down"},
                {"camera": {"to_pos": (580, 916), "speed": 10}},
            ]},
            {"wait": 50},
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
# Scene 6: 398120301 — 디트린데의 포고 (sm03, 20 dlgs, BGM 400203)
# ---------------------------------------------------------------------------

def build_398120301(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_SPOT},
        {"id": 2, "name": FN_POSE},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (11, 15),
        "start_dir": "down",
        "camera": {"pos": (668, 846)},
        "bgm": BGM_PORTTOWN,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": False,
        "actors": [
            _npc("canon", 200001, NPC_CANON, _p58(370, 790), "left"),
            _npc("diet", 200002, NPC_DIETLINDE, _p58(664, 678), "down"),
            _npc("girl", 200003, NPC_FARMER_GIRL, _p58(663, 845), "up"),
            _npc("sieg", 200004, NPC_SIEGHARD, _p58(120, 770), "right", visible=False),
            _obj("sieg_p", 200005, 2, _p116(520, 775), (116, 116), POSE_SIEG_FAB, visible=False),
            _obj("diet_p", 200006, 2, _p116(585, 764), (116, 116), POSE_DIET_FAB, visible=False),
            _spot_actor(200007, 1, (552, 846), visible=False),
        ],
        "steps": [
            # Canon walks off left edge at start (1825.8..1826.8s)
            {"move": "canon", "to_pos": _p58(120, 790), "speed": 24},
            {"hide": "canon"},
            {"letterbox": True},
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
            # Dietlinde walks DOWN closer to Farmer Girl (1931.5..1933.0s)
            {"move": "diet", "to_pos": _p58(664, 770), "speed": 16},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            # Heart emote on Farmer Girl (1944.2s) -> '어… 언니……!'
            {"emote": "girl", "kind": "heart", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            _say(dm, "210014"),
            # Camera pans LEFT (668,846 -> 552,846, speed=14) as Sieghard & Canon burst in from left (1955..1959s)!
            {"show": "sieg"},
            {"show": "canon"},
            {"teleport": "canon", "to_pos": _p58(120, 790)},
            {"parallel": [
                {"camera": {"to_pos": (552, 846), "speed": 14}},
                {"move": "sieg", "to_pos": _p58(480, 770), "speed": 22},
                {"move": "canon", "to_pos": _p58(415, 790), "speed": 20},
                {"dir": "diet", "facing": "left"},
                {"dir": "girl", "facing": "left"},
                _say(dm, "210015"),
            ]},
            # Emote: Farmer Girl sweat (1959.6..1960.8s)
            {"emote": "girl", "kind": "sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210016"),
            # Farmer Girl flees DOWN off-screen (1963.5..1965.0s)
            {"move": "girl", "to_pos": _p58(663, 1520), "speed": 42},
            {"hide": "girl"},
            {"wait": 12},
            _say(dm, "210017"),
            # Reach the red stair runner before climbing. The column is directly above Canon.
            {"parallel": [
                _say(dm, "210018"),
                {"wait": 24},
                {"move": "canon", "to_pos": _p58(261, 215), "axis_order": 1, "speed": 58},
            ]},
            {"hide": "canon"},
            {"wait": 10},
            _say(dm, "210019"),
            # The spotlight and confetti accompany the last line.
            {"parallel": [
                {"move": "sieg", "to_pos": _p58(520, 775), "speed": 14},
                {"move": "diet", "to_pos": _p58(585, 775), "speed": 14},
            ]},
            {"parallel": [
                {"dir": "sieg", "facing": "down"},
                {"dir": "diet", "facing": "down"},
            ]},
            {"system_se": 103},
            {"show": "spotlight"},
            {"swap_pose": ("sieg", "sieg_p")},
            {"swap_pose": ("diet", "diet_p")},
            {"wait": 96},
            {"system_se": 46},
            _bmb("2818", 2818, "mapstory18_confetti120fr.bmb", 552, 690, scale=110),
            _say(dm, "210020"),
            {"wait": 45},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_SPOT: assets[FN_SPOT], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 7: 398120302 — 제재·미 (sm06, 10 dlgs, BGM 400304)
# ---------------------------------------------------------------------------

def build_398120302(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 11),
        "start_dir": "down",
        "camera": {"pos": (552, 638)},
        "bgm": BGM_TOWER1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": False,
        "actors": [
            _npc("diet", 200001, NPC_DIETLINDE, _p58(554, 340), "down"),
            _npc("sieg", 200002, NPC_SIEGHARD, _p58(608, 250), "down"),
            _npc("canon", 200003, NPC_CANON, _p58(835, 486), "left"),
            _npc("ruff_l", 200004, NPC_RUFF_LEFT, _p58(295, 945), "right"),
            _npc("ruff_c", 200005, NPC_RUFF_LEADER, _p58(554, 849), "up"),
            _npc("ruff_r", 200006, NPC_RUFF_RIGHT, _p58(669, 992), "up"),
            _obj("sieg_sh", 200007, 1, _p116(552, 725), (116, 116), POSE_SIEG_SHIELD, visible=False),
        ],
        "steps": [
            # Walk DOWN cobblestone path while camera pans DOWN (552,638 -> 552,930) + shake @ 2438.7s!
            {"parallel": [
                {"camera": {"to_pos": (552, 930), "speed": 12}},
                {"move": "diet", "to_pos": _p58(554, 599), "speed": 11},
                {"move": "sieg", "to_pos": _p58(608, 511), "speed": 11},
                # JP 2438.80–2438.93 s. Mode 1, X only, eight 60 Hz ticks.
                {"wait": 138},
                {"shake": {"power": 3, "speed": 0, "duration": 1}},
                {"wait": 8},
                {"shake": "stop"},
            ]},
            # JP 2436–2441 s: Canon stays behind the tree during the pan,
            # then slips right behind the leaves as the first line opens.
            {"letterbox": True},
            {"wait": 12},
            {"parallel": [
                {"move": "canon", "to_pos": _p58(912, 486), "speed": 14},
                _say(dm, "210001"),
            ]},
            {"hide": "canon"},
            # Left & Right ruffians close in toward center formation (2444..2452s)
            {"parallel": [
                {"move": "ruff_l", "to_pos": _p58(485, 920), "speed": 16},
                {"move": "ruff_r", "to_pos": _p58(625, 920), "speed": 16},
                _say(dm, "210002"),
            ]},
            {"parallel": [
                {"dir": "ruff_l", "facing": "up"},
                {"dir": "ruff_r", "facing": "up"},
            ]},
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
            # Sieghard walks DOWN in front of Dietlinde & swaps to mirror-shield battle pose (2497..2500s)
            {"move": "sieg", "to_pos": _p58(552, 725), "speed": 20},
            {"swap_pose": ("sieg", "sieg_sh")},
            {"wait": 10},
            _say(dm, "210010"),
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
# Scene 8: 398120303 — 철학·미 (sm06, 30 dlgs, BGM 400302 -> 400310 -> 400318)
# ---------------------------------------------------------------------------

def build_398120303(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 15),
        "start_dir": "down",
        "camera": {"pos": (556, 900)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": False,
        "actors": [
            _npc("diet", 200001, NPC_DIETLINDE, _p58(554, 635), "down"),
            _npc("sieg", 200002, NPC_SIEGHARD, _p58(552, 725), "down", visible=False),
            _obj("sieg_sh", 200003, 1, _p116(552, 725), (116, 116), POSE_SIEG_SHIELD, visible=True),
            _npc("ruff_l", 200004, NPC_RUFF_LEFT, _p58(485, 920), "up"),
            _npc("ruff_c", 200005, NPC_RUFF_LEADER, _p58(554, 855), "up", visible=False),
            _obj("ruff_dn", 200006, 1, _p116(554, 845), (116, 116), POSE_RUFF_DOWN, visible=True),
            _npc("ruff_r", 200007, NPC_RUFF_RIGHT, _p58(625, 920), "up"),
        ],
        "steps": [
            {"wait": 30},
            # Simultaneous silence (...) emotes on Left & Right ruffians (2559.1..2560.3s)
            {"parallel": [
                {"emote": "ruff_l", "kind": "silence", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"emote": "ruff_r", "kind": "silence", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 24},
            # Step right before walking behind Dietlinde (2560.5..2563s).
            {"se": 181},
            {"swap_pose": ("sieg_sh", "sieg")},
            {"move": "sieg", "to_pos": _p58(608, 520), "speed": 20, "axis_order": 1},
            {"dir": "sieg", "facing": "down", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            # Leave room for the silence and the staged approach before the sob story.
            {"bgm_fadeout": 60},
            {"wait": 110},
            {"parallel": [
                _say(dm, "210003"),
                {"bgm": BGM_BOG1, "fade": 12},
            ]},
            # Ruffian Left & Right move up to help Ruffian Leader get back up (2585..2587s)
            {"parallel": [
                {"move": "ruff_l", "to_pos": _p58(512, 855), "speed": 14},
                {"move": "ruff_r", "to_pos": _p58(616, 855), "speed": 14},
            ]},
            {"dir": "ruff_l", "facing": "right", "sync": True},
            {"dir": "ruff_r", "facing": "up", "sync": True},
            {"wait": 18},
            {"swap_pose": ("ruff_dn", "ruff_c")},
            {"move": "ruff_l", "to_pos": _p58(498, 855), "speed": 14},
            {"dir": "ruff_l", "facing": "up", "sync": True},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            # Pause / bgm_fadeout before Dietlinde's sharp rebuttal (2605s)
            {"bgm_fadeout": 60},
            {"wait": 24},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"parallel": [
                _say(dm, "210009"),
                {"wait": 20},
                {"bgm": BGM_BARREN1, "fade": 15},
            ]},
            {"wait": 18},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            # d12 '당신은 자세!' -> Ruffian Leader exclamation (!) at 2638.4..2639.6s
            {"parallel": [
                _say(dm, "210012"),
                {"wait": 10},
                {"emote": "ruff_c", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"move": "diet", "to_pos": _p58(596, 650), "speed": 16},
            {"dir": "diet", "facing": "down", "sync": True},
            # d13 '당신은 말투!' -> Ruffian Right exclamation (!) at 2643.2..2644.4s
            {"parallel": [
                _say(dm, "210013"),
                {"wait": 10},
                {"emote": "ruff_r", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"move": "diet", "to_pos": _p58(518, 650), "speed": 16},
            {"dir": "diet", "facing": "down", "sync": True},
            # d14 '당신은 얼굴이 문제예요!' -> Ruffian Left question (?) at 2649.0..2650.2s
            {"parallel": [
                _say(dm, "210014"),
                {"wait": 10},
                {"emote": "ruff_l", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"move": "ruff_l", "to_pos": _p58(498, 882), "speed": 14, "sync": False},
            _say(dm, "210015"),
            {"sync": True},
            {"move": "diet", "to_pos": _p58(554, 635), "speed": 14},
            {"dir": "diet", "facing": "down", "sync": True},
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
            {"wait": 10},
            _say(dm, "210023"),
            {"wait": 10},
            _say(dm, "210024"),
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 10},
            # Ruffian Left steps forward timidly & Dietlinde walks down close (2724..2728s)
            {"move": "ruff_l", "to_pos": _p58(498, 810), "speed": 14},
            {"dir": "ruff_l", "facing": "up", "sync": True},
            _say(dm, "210026"),
            {"wait": 10},
            _say(dm, "210027"),
            {"wait": 10},
            _say(dm, "210028"),
            {"bgm_fadeout": 60},
            {"move": "diet", "to_pos": _p58(504, 725), "speed": 16},
            {"dir": "diet", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210029"),
            {"wait": 18},
            _say(dm, "210030"),
            {"wait": 45},
            {"letterbox": False},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 9: 398120401 — 새로운 호소 (sm03, 7 dlgs, BGM 400212)
# ---------------------------------------------------------------------------

def build_398120401(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_SPOT},
        {"id": 2, "name": FN_POSE},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (11, 17),
        "start_dir": "down",
        "camera": {"pos": (668, 964)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("theo", 200001, NPC_THEOBALD, _p58(576, 704), "down"),
            _npc("sieg", 200002, NPC_SIEGHARD, _p58(666, 738), "down"),
            _npc("diet", 200003, NPC_DIETLINDE, _p58(752, 705), "down"),
            _npc("inq", 200004, NPC_INQUIRER, _p58(665, 955), "up"),
            _obj("theo_p", 200005, 2, _p116(608, 705), (116, 116), POSE_THEO_FAB, visible=False),
            _obj("sieg_p", 200006, 2, _p116(664, 768), (116, 116), POSE_SIEG_FAB, visible=False),
            _obj("diet_p", 200007, 2, _p116(728, 694), (116, 116), POSE_DIET_FAB, visible=False),
            # Starts ALREADY under theater spotlight!
            _spot_actor(200008, 1, (668, 964), visible=True),
        ],
        "steps": [
            {"wait": 30},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            # Spotlight OFF (2853.5s); Sieghard turns UP toward Theobald & Dietlinde
            {"hide": "spotlight"},
            {"dir": "sieg", "facing": "up", "sync": True},
            {"wait": 14},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            # Keep Sieghard one row in front of the siblings.
            {"parallel": [
                {"move": "theo", "to_pos": _p58(610, 704), "speed": 14},
                {"move": "diet", "to_pos": _p58(722, 705), "speed": 14},
                {"dir": "sieg", "facing": "down"},
            ]},
            {"swap_pose": ("theo", "theo_p")},
            {"swap_pose": ("sieg", "sieg_p")},
            {"swap_pose": ("diet", "diet_p")},
            {"wait": 12},
            _bmb("2818", 2818, "mapstory18_confetti120fr.bmb", 668, 680, scale=110),
            _say(dm, "210006"),
            {"wait": 24},
            _say(dm, "210007"),
            {"wait": 45},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_SPOT: assets[FN_SPOT], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 10: 398120402 — 첫 패배 (sm07, 24 dlgs, BGM 400317 -> 400325)
# ---------------------------------------------------------------------------

def build_398120402(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_SPOT},
        {"id": 2, "name": FN_POSE},
    ]

    # At cam=(552, 898), viewport_tl=(232, 330)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_298121_CPK,
        "start_tile": (9, 15),
        "start_dir": "up",
        "camera": {"pos": (552, 898)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            _npc("kid1", 200001, NPC_KID_GRN,  _p58(372, 525), "down"),
            _npc("kid2", 200002, NPC_KID_PINK, _p58(314, 555), "down"),
            _npc("kid3", 200003, NPC_KID_BLND, _p58(287, 585), "down"),
            _npc("kid4", 200004, NPC_KID_RED,  _p58(344, 605), "down"),
            _npc("kid5", 200005, NPC_KID_ORNG, _p58(402, 585), "down"),
            _npc("garg", 200006, NPC_GARGOYLE, _p116(546, 700), "down", size=(116, 116), anime_setting=1),
            _npc("sieg", 200007, NPC_SIEGHARD, _p58(548, 915), "up", visible=False),
            _obj("sieg_kn", 200008, 2, _p116(549, 904), (116, 116), POSE_SIEG_KNEEL),
            _obj("sieg_sh", 200011, 2, _p116(549, 904), (116, 116), POSE_SIEG_RAISED, visible=False),
            _npc("dfina", 200009, NPC_DARK_FINA, _p58(548, 96), "down", visible=False),
            _spot_actor(200010, 1, (552, 898), visible=False),
        ],
        "steps": [
            {"wait": 30},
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
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"swap_pose": ("sieg_kn", "sieg_sh")},
            _say(dm, "210010"),
            {"bgm_fadeout": 60},
            {"swap_pose": ("sieg_sh", "sieg")},
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            # The gate is above the old column tops. Keep Fina separate
            # from the empty landing on map 7 throughout her descent.
            {"letterbox": False},
            {"show": "dfina"},
            {"camera": {"to_pos": (552, 568), "speed": 12}},
            _bmb("2800", 2800, "eff_lighteff01_white.bmb", 548, 90, scale=110),
            {"wait": 62},
            {"bgm": BGM_SIRENTOWER, "fade": 20},
            {"wait": 30},
            {"se": 343},
            {"parallel": [
                {"camera": {"to_pos": (552, 898), "speed": 38}},
                {"move": "dfina", "to_pos": _p58(720, 704), "speed": 82, "axis_order": 1},
            ]},
            {"dir": "dfina", "facing": "left", "sync": True},
            # JP 3333.23 / 3333.97 s: the first strike is followed by a separate blast.
            {"se": 62},
            _bmb("2802", 2802, "atk_cut3_side_purple.bmb", 615, 684, scale=130),
            {"wait": 44},
            {"se": 63},
            {"wait": 13},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 136},
            {"hide": "garg"},
            {"teleport": "dfina", "to_pos": _p58(548, 695)},
            {"dir": "dfina", "facing": "up", "sync": True},
            {"show": "spotlight"},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 20},
            {"wait": 42},
            {"system_se": 104},
            {"wait": 52},
            {"dir": "dfina", "facing": "down", "sync": True},
            _bmb("2818", 2818, "mapstory18_rose_red.bmb", 548, 695, scale=110),
            {"wait": 174},
            # Hide the spot only when the second white transition is opaque.
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 42},
            {"hide": "spotlight"},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 8},
            {"wait": 16},
            {"letterbox": True},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            # Dark Fina turns up toward kids (d16)
            {"dir": "dfina", "facing": "up", "sync": True},
            _say(dm, "210016"),
            # All 5 kids run over and surround Dark Fina (3366..3372s)!
            {"parallel": [
                _say(dm, "210017"),
                {"move": "kid1", "to_pos": _p58(604, 650), "speed": 20},
                {"move": "kid2", "to_pos": _p58(492, 665), "speed": 20},
                {"move": "kid3", "to_pos": _p58(476, 725), "speed": 20},
                {"move": "kid4", "to_pos": _p58(548, 635), "speed": 20},
                {"move": "kid5", "to_pos": _p58(616, 725), "speed": 20},
            ]},
            {"parallel": [
                {"dir": "kid1", "facing": "down"},
                {"dir": "kid2", "facing": "right"},
                {"dir": "kid3", "facing": "right"},
                {"dir": "kid4", "facing": "down"},
                {"dir": "kid5", "facing": "left"},
            ]},
            _say(dm, "210018"),
            # Emote: Dark Fina gloom (dark spiral cloud) at 3374.5s!
            {"emote": "dfina", "kind": "gloom", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dm, "210019"),
            # Dark Fina turns down toward Sieghard (d20..d21)
            {"dir": "dfina", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210020"),
            {"wait": 10},
            _say(dm, "210021"),
            # Use the gap left by kid5 and pass to Sieghard's right (3387.4..3389.5s).
            {"move": "dfina", "to_pos": _p58(602, 1560), "speed": 36, "axis_order": 1},
            {"hide": "dfina"},
            {"parallel": [
                {"dir": "sieg", "facing": "down"},
                {"dir": "kid1", "facing": "down"},
                {"dir": "kid2", "facing": "down"},
                {"dir": "kid3", "facing": "down"},
                {"dir": "kid4", "facing": "down"},
                {"dir": "kid5", "facing": "down"},
            ]},
            {"wait": 14},
            _say(dm, "210022"),
            {"wait": 10},
            _say(dm, "210023"),
            {"wait": 10},
            _say(dm, "210024"),
            {"wait": 45},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_SPOT: assets[FN_SPOT], FN_POSE: assets[FN_POSE]},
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

    # Verify TOC/ITOC bijection via gate1.CpkFile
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
        if not pfn.startswith("c812p1_") or len(pfn) > 15:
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
    sub_298121 = ebc.load_submaps_from_map_cpk(MAP_298121_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398120101", build_398120101(scenes_by_id["398120101"], assets), TEMPLATE_6FILE, [FN_TITLE, FN_SPOT, FN_POSE], [0, 1]),
        ("398120102", build_398120102(scenes_by_id["398120102"], assets), TEMPLATE_4FILE, [FN_POSE], [2, 14]),
        ("398120201", build_398120201(scenes_by_id["398120201"], assets), TEMPLATE_5FILE, [FN_SPOT, FN_POSE], [3]),
        ("398120202", build_398120202(scenes_by_id["398120202"]), TEMPLATE_3FILE, [], [4, 5]),
        ("398120203", build_398120203(scenes_by_id["398120203"]), TEMPLATE_3FILE, [], [5]),
        ("398120301", build_398120301(scenes_by_id["398120301"], assets), TEMPLATE_5FILE, [FN_SPOT, FN_POSE], [3]),
        ("398120302", build_398120302(scenes_by_id["398120302"], assets), TEMPLATE_4FILE, [FN_POSE], [6]),
        ("398120303", build_398120303(scenes_by_id["398120303"], assets), TEMPLATE_4FILE, [FN_POSE], [6]),
        ("398120401", build_398120401(scenes_by_id["398120401"], assets), TEMPLATE_5FILE, [FN_SPOT, FN_POSE], [3]),
        ("398120402", build_398120402(scenes_by_id["398120402"], assets), TEMPLATE_5FILE, [FN_SPOT, FN_POSE], [7]),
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

    if total_rows != 204 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 204)")
    print(f"\nALL 10 AREA-812 PART 1 CPKs VERIFIED ({total_rows}/204 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, 0 transition flags).")


if __name__ == "__main__":
    main()
