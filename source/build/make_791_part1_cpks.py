#!/usr/bin/env python3
"""Compile Area 791 (두 사람의 영역 / ふたりの領域 / Domain for Two · Nalu/Est/Ryuka) Part 1 scenes (Stages 1-4).

All 11 scenes run on approved custom map CPK `build/out/story_reconstruct/791/29791100.cpk`
and output to `build/out/story_reconstruct/791/cpks/397910xxx.cpk`:
   1. 397910101.cpk (St1 어둠 속의 습격:       sm00->red_flash->sm01,  6 dlgs, SE 461, event_title)
   2. 397910102.cpk (St1 침입자의 말로:        sm02->sm03,            12 dlgs, BGM bg_Wild)
   3. 397910201.cpk (St2 용병의 일상:          sm04,                  16 dlgs, BGM 400303)
   4. 397910202.cpk (St2 소탕 임무:            sm05,                  11 dlgs, BGM 400305)
   5. 397910203.cpk (St2 무리한 명령:          sm06,                  23 dlgs, BGM 400321)
   6. 397910301.cpk (St3 깊은 산속 저택에서:   sm07,                  22 dlgs, BGM 400212->silence->400212)
   7. 397910302.cpk (St3 일촉즉발:             sm08,                  12 dlgs, BGM 400303)
   8. 397910303.cpk (St3 철수:                 sm09,                  10 dlgs, BGM 400205)
   9. 397910401.cpk (St4 소녀와 쿠알:          sm10,                   5 dlgs, BGM 400303)
  10. 397910402.cpk (St4 세력권 다툼:          sm11,                   8 dlgs, BGM 400302)
  11. 397910403.cpk (St4 두 사람의 생활:       sm10,                  10 dlgs, BGM 400310->400205->400310)

Total: 135/135 verbatim KO dialogue lines from:
  - translations/story-reconstruct/791_s1_s2_dialogues.json (68 lines)
  - translations/story-reconstruct/791_s3_s4_dialogues.json (67 lines)

Unique CCTextureCache-safe asset prefix: `c791p1_` (<= 15 chars, zero collisions,
zero 0-alpha used cells, never opaque alpha > 40 over actors).
All character/pose sprites are built 100% deterministically from genuine JP CPKs
(`npc1.cpk`, `402110301.cpk`, `317701010101.cpk`, `unit6.cpk`).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_791_part1_cpks.py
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

import cv2 as cv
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
from story_backgrounds.field_layers import native_frames  # noqa: E402
from story_backgrounds.fields.field_791 import (  # noqa: E402
    SLASH_BLACK, SLASH_RED, canteen_chip, event_height, pose_cutout,
)
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_791_DIR = ROOT / "build" / "out" / "story_reconstruct" / "791"
OUT_CPKS_DIR = OUT_791_DIR / "cpks"
MAP_297911_CPK = OUT_791_DIR / "29791100.cpk"
EN_VIDEO = OUT_791_DIR / "videos" / "en_full_BWRDvsWKoew.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (>= 15 chars)
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots (>= 15 chars)

# Unique CCTextureCache-safe custom PNG filenames (prefix c791p1_, <= 15 chars)
FN_TITLE = "c791p1_tit.png"   # 14 chars: 640x96 rose-crimson Korean title '두 사람의 영역'
FN_POSE = "c791p1_pose.png"   # JP poses, EN cutouts and props

# Verified audible .acb BGM cues in D:\Downloads\ffbejpdata\ffbejpdata
# The opening low pulse matches SE.acb's looping cue, not the dripping cave preset.
SE_PULSE = 461
SE_WIND_PRESSURE = 379
SE_LAND = 101
SE_JUMP = 343
SE_SHEATHE = 181
BGM_WILD_AMB = "bg_Wild.acb"                        # 400073 (397910102 audible howling wind + bird cry)
BGM_DESERTED = "la205_town_desertedmetropolis1.acb" # 400205 (397910303, 397910403 flashback)
BGM_TOWN_O = "la212_la2_a004_town_O.acb"            # 400212 (397910301 manor)
BGM_FOREST1 = "la302_dungeon_forest1.acb"           # 400302 (397910402)
BGM_CAVE1 = "la303_dungeon_cave1.acb"               # 400303 (397910201, 397910302, 397910401)
BGM_GRASS1 = "la305_dungeon_grass1.acb"             # 400305 (397910202)
BGM_BOG1 = "la310_dungeon_bog1.acb"                 # 400310 (397910403 campfire)
BGM_MACHINE1 = "la321_dungeon_machine1.acb"         # 400321 (397910203)

# Verified native NPC IDs (100% matched against npc1.cpk & F_NPC_MST)
NPC_NALU = 100014300        # 58x58 (232x232) Nalu on foot
NPC_EST = 100014310         # 116x116 (464x464) Est the Coeurl (also wild Coeurl pack)
NPC_NALU_EST = 100014320    # 116x116 (464x464) Nalu riding Est
NPC_SHINJU = 100014400      # 58x58 (232x232) Shinju
NPC_RYUKA = 100014500       # 58x58 (232x232) Ryuka
NPC_PECCIOTTA = 100014600   # 58x58 (232x232) Pecciotta
NPC_ALDORE = 200100400      # 58x58 (232x232) Aldore Soldier
NPC_COMMANDER = 200100500   # 58x58 (232x232) Division Commander (分隊長)
NPC_CMD_STOMP = 200100510   # 58x58 (232x174) Division Commander stomping tantrum (地団駄)
NPC_BUTLER = 200107000      # 58x58 (232x232) Manor Butler (汎用執事男性)
NPC_MAID = 200107100        # 58x58 (232x232) Manor Maid (汎用給仕女性)

# Pose & prop atlas coordinates in c791p1_pose.png (464x1508)
# Row 0 (y=0, 8x 58x58 cells)
POSE_ALDORE_FLAT = (0, 0)      # 58x58 Knocked-out Aldore soldier lying flat (402110301/npc200100401)
POSE_ALDORE_KNEEL = (58, 0)    # 58x58 Kneeling Aldore soldier (402110301/npc200100401)
POSE_PEC_CHAKRAM = (116, 0)    # 58x58 Pecciotta chakrams facing up (317701010101/npc100014601)
POSE_PEC_HAT_TIP = (174, 0)    # 58x58 Pecciotta tipping hat menacingly (317701010101/npc100014601)
POSE_NALU_SLEEP = (232, 0)     # 58x58 Nalu sleeping horizontally on cavern mat
POSE_NALU_SIT_R = (290, 0)     # 58x58 Nalu sitting up on mat facing right
POSE_NALU_SIT_DN = (348, 0)    # 58x58 Nalu sitting behind meal plate facing down
# Row 1 (y=58, 1x 116x58 + 6x 58x58 cells)
POSE_SHINJU_WHIP = (0, 58)     # 116x58 Shinju whip battle stance facing up (317701010101/npc100014401)
PROP_LUNCH_TRAY = (116, 58)    # 58x58 Ryuka's breakfast plate (397910201)
PROP_FOOD_PLATE = (174, 58)    # 58x58 Cavern hideout meal plate (397910403)
PROP_CUP = (232, 58)           # Ryuka's cup (397910201)
POSE_EST_EAT = (290, 58)
POSE_EST_REST = (348, 58)
POSE_PEC_SIDE_L = (406, 58)    # 58x58 Pecciotta serious stance left (317701010101/npc100014601)
# Row 2-3 (y=116..232, 2x 116x116 + 1x 58x58)
POSE_NE_SPEAR_DN = (0, 116)    # 116x116 Nalu & Est lightning spear drawn facing down (397910302)
POSE_NE_SPEAR_UP = (116, 116)  # 116x116 Nalu & Est lightning spear drawn facing up (397910402)
PROP_DOOR_OPEN = (232, 116)
PROP_DOOR = (348, 116)         # Closed door over the open manor entrance
POSE_CAVE_SOLDIER = (0, 348)
POSE_CAVE_FLAT = (232, 348)
POSE_RYUKA_SEATED = (290, 348)
POSE_NALU_CHILD = (232, 406)   # Idle and uphill walk rows, 397910403
POSE_CAVE_EST = (0, 232)
PROP_CAMPFIRE = (0, 580)       # Lit animation, then the transparent unlit row
POSE_EYES = (0, 812)           # Three brightness levels, then unlit, 397910102 only
PROP_SLASH = (116, 812)        # Three 116x174 phases, then unlit, 397910302 only

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Coordinate & actor helpers (calibrated to measured alpha centroids @ scale=186)
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 58x58 scale=186 actor."""
    return (int(round(cx - 53.0)), int(round(cy - 59.0)))


def _p116x58(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 116x58 scale=186 actor (Shinju whip)."""
    return (int(round(cx - 108.0)), int(round(cy - 56.0)))


def _p116_est(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for 116x116 Est (npc100014310) at scale=186."""
    return (int(round(cx - 106.0)), int(round(cy - 129.0)))


def _p116_ne(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for 116x116 Nalu & Est (npc100014320) at scale=186."""
    return (int(round(cx - 105.0)), int(round(cy - 116.0)))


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


def load_part1_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("791_s1_s2_dialogues.json", "791_s3_s4_dialogues.json"):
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
    try:
        dec = extract_cpk_files(cpk_path, {filename})[filename]
        return Image.open(io.BytesIO(dec)).convert("RGBA")
    except Exception:
        pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
        for e in pack.file_infos():
            if e.filename.lower() == filename.lower():
                return Image.open(io.BytesIO(pack.file_bytes(e.toc_index))).convert("RGBA")
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _render_cgg_frame(line: str, atlas: Image.Image, cw: int = 200, ch: int = 200) -> Image.Image:
    vals = [int(x) for x in line.split(",") if x.strip() != ""]
    cnt = vals[1]
    out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    cx, cy = cw // 2, ch // 2 + 20
    idx = 2
    for _ in range(cnt):
        ox, oy, flip, _blend, alpha, _, sx, sy, sw, sh, _ = vals[idx : idx + 11]
        idx += 11
        if sw <= 0 or sh <= 0:
            continue
        part = atlas.crop((sx, sy, sx + sw, sy + sh))
        if flip == 1:
            part = part.transpose(Image.FLIP_LEFT_RIGHT)
        elif flip == 2:
            part = part.transpose(Image.FLIP_TOP_BOTTOM)
        elif flip == 3:
            part = part.transpose(Image.ROTATE_180)
        if alpha < 100:
            part.putalpha(part.split()[3].point(lambda v: int(v * alpha / 100)))
        out.alpha_composite(part, (cx + ox, cy + oy))
    return out


def render_title_791_ko_bytes(title: str = "두 사람의 영역") -> bytes:
    """Render 640x96 glossy rose-crimson Korean title matching 'Domain for Two' in 397910101."""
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

    # Deep crimson-maroon drop shadow
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(21))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(8)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [28.0, 4.0, 14.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.90, 0.0, 1.0) * 255.0

    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_mid = np.array(mask_bold.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0

    # Rose-pink -> vivid magenta-crimson gradient matching 397910101 'Domain for Two'
    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.25, 0.55, 0.82, 1.0], dtype=np.float32)
    cols = np.array([
        [255, 228, 240],
        [255, 132, 196],
        [240,  42, 122],
        [198,  18,  72],
        [232,  46,  64],
    ], dtype=np.float32)
    grad = np.zeros((sh, sw, 3), dtype=np.float32)
    for c in range(3):
        grad[:, :, c] = np.interp(t[:, 0], stops, cols[:, c])[:, None]

    eroded_up = np.zeros_like(m)
    eroded_up[4:, :] = m[:-4, :]
    top_bevel = np.clip(m - eroded_up, 0.0, 1.0)
    eroded_dn = np.zeros_like(m)
    eroded_dn[:-4, :] = m[4:, :]
    bot_bevel = np.clip(m - eroded_dn, 0.0, 1.0)
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 56.0 - bot_bevel[:, :, None] * 36.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    layer_outer = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_outer[:, :, :3] = [38.0, 6.0, 16.0]
    layer_outer[:, :, 3] = rim_outer * 255.0

    layer_mid = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_mid[:, :, :3] = [132.0, 22.0, 62.0]
    layer_mid[:, :, 3] = rim_mid * 235.0

    fill_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    fill_layer[:, :, :3] = fill_rgb
    fill_layer[:, :, 3] = m * 255.0

    comp = _over(shadow_layer, layer_outer)
    comp = _over(comp, layer_mid)
    comp = _over(comp, fill_layer)
    im = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.LANCZOS)
    return _png_bytes(np.array(im))


def _soft_shadow(w: int, h: int, box: list[int], alpha: int = 95) -> Image.Image:
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse(box, fill=(10, 8, 6, alpha))
    return sh.filter(ImageFilter.GaussianBlur(1.8))


def _build_nalu_sleep_cell(nalu_sheet: Image.Image) -> Image.Image:
    """Build 58x58 Nalu sleeping horizontally on cavern mat (red hair left, legs right)."""
    stand = nalu_sheet.crop((0, 0, 58, 50)).copy()
    arr = np.array(stand)
    # Remove any bottom shadow fringe pixels (y>=45 with low alpha)
    sh_mask = (np.arange(50)[:, None] >= 45) & (arr[:, :, 3] < 220)
    arr[sh_mask] = 0
    body = Image.fromarray(arr, mode="RGBA")
    bb = body.getbbox()
    if bb:
        body = body.crop(bb)
    # Rotate 90 degrees CCW so head is on left, feet on right (matching 401 694.5 sleep)
    rot = body.rotate(90, expand=True, resample=Image.NEAREST)
    rw, rh = rot.size
    scale = min(48.0 / max(1, rw), 34.0 / max(1, rh))
    rot = rot.resize((max(1, int(round(rw * scale))), max(1, int(round(rh * scale)))), Image.NEAREST)
    cell = _soft_shadow(58, 58, [7, 35, 51, 46], alpha=88)
    ox = (58 - rot.width) // 2
    oy = 42 - rot.height
    cell.alpha_composite(rot, (ox, oy))
    return cell


def _build_nalu_sit_cell(nalu_sheet: Image.Image, row_idx: int) -> Image.Image:
    """Build 58x58 seated Nalu (row_idx=3 right for 401 wake; row_idx=0 down for 403 meal)."""
    src = nalu_sheet.crop((0, row_idx * 58, 58, (row_idx + 1) * 58)).copy()
    # Upper body (head + torso) lowered by 7px onto folded legs
    cell = _soft_shadow(58, 58, [16, 43, 42, 52], alpha=92)
    upper = src.crop((0, 0, 58, 42))
    legs = src.crop((0, 42, 58, 50)).resize((58, 6), Image.NEAREST)
    cell.alpha_composite(legs, (0, 44))
    cell.alpha_composite(upper, (0, 7))
    return cell


def _child_cells(atlas: Image.Image, frame) -> None:
    """EN 783-787 s. Keep the short hair, green tunic and actual uphill stride."""
    # Compare the stationary child to the same empty mat before the
    # entrance. Keep only the darkening of the shadow beneath the feet.
    shadow = np.zeros((58, 58, 4), np.uint8)
    ground = frame(783)[258:316, 188:246].astype(np.float32)
    still = frame(786.9)[258:316, 188:246].astype(np.float32)
    dim = 1 - still.mean(axis=2) / np.maximum(ground.mean(axis=2), 1)
    y, x = np.ogrid[:58, :58]
    edge = np.minimum(17-np.abs(x-29), 7-np.abs(y-49))
    shadow[..., 3] = np.rint(255*np.clip(dim-.04, 0, .8)*np.clip(edge/3, 0, 1))
    shadow = Image.fromarray(shadow)

    def cell(tick, x, y, left, right):
        # The two feet occupy different pixels in each phase.
        contour = [(20, 17), (21, 11), (26, 7), (33, 7), (37, 12), (38, 17),
                   (36, 23), (34, 24), (36, 31), (35, 39), (right, 43),
                   (right, 50), (left, 50), (left, 43), (24, 40),
                   (23, 31), (24, 24), (21, 21)]
        art = pose_cutout(frame(tick/30), x, y, [(x+u, y+v) for u, v in contour])
        return Image.alpha_composite(shadow, Image.fromarray(art))

    ox, oy = POSE_NALU_CHILD
    idle = cell(23607, 188, 258, 28, 34)
    walk = [(23521, 189, 442, 26, 32), (23571, 189, 318, 25, 29),
            (23540, 189, 396, 26, 32), (23591, 188, 267, 29, 33)]
    for i, args in enumerate(walk):
        atlas.paste(idle, (ox+i*58, oy))
        atlas.paste(cell(*args), (ox+i*58, oy+58))


def _campfire_cells(atlas: Image.Image, frame) -> None:
    """Match the four JP phases to the light on the rocks in the EN shot."""
    flames = native_frames(
        "111010100.cpk", "mapchip_0010_501.png",
        "c0a5b5bf130a80e6470e5dc9ce9ca26f135c291ffd7b9cebb8b7f3da88a84bed",
        [0, 696, 116, 116, 1, 4, 20],
    )

    def patch(t):
        return frame(t)[319:385, 190:256, ::-1].astype(np.float32)

    # The flashback shows the same rocks unlit. Use their measured change
    # to recover the extra glow, leaving the ground and meal props out.
    base = patch(790)
    y, x = np.ogrid[:66, :66]
    mask = np.clip(np.minimum(y-18, 63-y)/5, 0, 1) * np.clip(np.minimum(x-3, 62-x)/5, 0, 1)
    for i, tick in enumerate((22892, 22896, 22900, 22904)):
        gain = patch(tick/30) - base
        red = gain[..., 0]
        alpha = np.clip(red / np.maximum(255-base[..., 0], 16), 0, 1)
        # Frame 22892 corresponds to JP phase 2, in a 50px window at
        # (199,324) within the 402px recording. Preserve its moving alpha.
        native = cv.resize(flames[(i+2) % 4][..., 3], (50, 50), interpolation=cv.INTER_AREA)
        alpha[5:55, 9:59] = np.maximum(alpha[5:55, 9:59], native / 255)
        alpha *= mask * np.clip((red-6)/22, 0, 1)
        rgb = base + gain / np.maximum(alpha[..., None], .01)
        cell = np.dstack((rgb, 255*alpha)).round().clip(0, 255).astype(np.uint8)
        cell[cell[..., 3] < 5] = 0
        art = Image.fromarray(cell).resize((116, 116), Image.Resampling.BICUBIC)
        atlas.paste(art, (PROP_CAMPFIRE[0] + i*116, PROP_CAMPFIRE[1]))


def _spear_cells(atlas: Image.Image, frame) -> None:
    """EN 567.5..568.7. Keep only the weapon and the short arc over the rider."""
    # Source coordinates are in the 402 px viewport while the camera is still.
    # The three visible rows share an anchor. The fourth row is unlit.
    contours = [
        (567.500, [(174, 211), (188, 228), (199, 237), (202, 249),
                   (221, 273), (216, 273), (195, 249), (187, 246), (179, 233)]),
        (567.633, [(201, 228), (195, 244), (200, 267), (211, 280),
                   (227, 292), (239, 303), (221, 317), (214, 329), (201, 322),
                   (190, 309), (182, 287), (181, 263), (186, 246)]),
        (568.333, [(209, 264), (215, 263), (230, 300), (244, 313),
                   (254, 339), (239, 326), (231, 322), (226, 307)]),
    ]
    for i, (t, points) in enumerate(contours):
        rgb = frame(t)[192:366, 160:276, ::-1]
        mask = np.zeros(rgb.shape[:2], np.uint8)
        cv.fillPoly(mask, [np.asarray(points, np.int32) - (160, 192)], 255, lineType=cv.LINE_AA)
        # Soften the source's compressed border without adding any field pixels.
        blue = rgb[..., 2].astype(np.int16) - rgb[..., 1].astype(np.int16)
        mask[blue < 0] = 0
        cell = np.dstack((rgb, mask))
        cell[mask == 0] = 0
        atlas.paste(Image.fromarray(cell), (PROP_SLASH[0], PROP_SLASH[1] + i*174))


def _recorded_cells(atlas: Image.Image) -> None:
    """Read the missing event poses from the original 402 px viewport."""
    cap = cv.VideoCapture(str(EN_VIDEO), cv.CAP_FFMPEG, [cv.CAP_PROP_N_THREADS, 1])

    def frame(t):
        cap.set(cv.CAP_PROP_POS_FRAMES, round(t * cap.get(cv.CAP_PROP_FPS)))
        ok, image = cap.read()
        if not ok:
            raise RuntimeError(f"Missing 791 pose frame at {t}s in {EN_VIDEO}")
        return image[1:719, 439:841]

    try:
        # The two pairs of eyes share the same glow. Subtract the unlit
        # mouth and unpremultiply the light instead of pasting a black box.
        unlit = frame(91.1)[84:142, 174:232].astype(np.int16)
        for i, t in enumerate((91.667, 92.067, 93.8)):
            rgb = frame(t)[84:142, 174:232].astype(np.int16) - unlit
            rgb = np.maximum(rgb[..., ::-1], 0)
            alpha = rgb.max(axis=2)
            alpha[(rgb[..., 0] < 14) | (rgb[..., 0] < rgb[..., 1] + 6)] = 0
            color = np.rint(255.0 * rgb / np.maximum(1, alpha[..., None])).clip(0, 255)
            color[alpha == 0] = 0
            atlas.paste(Image.fromarray(np.dstack((color, alpha)).astype(np.uint8)),
                        (POSE_EYES[0], POSE_EYES[1] + i*58))
        _spear_cells(atlas, frame)
        _campfire_cells(atlas, frame)
        _child_cells(atlas, frame)
        meal, rest = frame(771.4), frame(815.5)
    finally:
        cap.release()

    # Coordinates in the original 402 px viewport. Exclude the rug and dishes
    # from the pose cells so the flashback can toggle each item independently.
    seated = pose_cutout(rest, 171, 261, [
        (189, 274), (195, 269), (203, 269), (207, 273), (209, 280),
        (207, 289), (211, 294), (216, 303), (215, 311), (209, 312),
        (201, 310), (191, 311), (184, 312), (181, 307), (184, 297),
        (190, 290), (190, 285),
    ])
    dish = pose_cutout(meal, 228, 266, [
        (242, 292), (246, 286), (254, 285), (265, 287), (270, 292),
        (269, 299), (264, 303), (251, 304), (244, 301),
    ])
    atlas.paste(Image.fromarray(seated), POSE_NALU_SIT_DN)
    atlas.paste(Image.fromarray(dish), PROP_FOOD_PLATE)
    for image, slot in ((meal, POSE_EST_EAT), (rest, POSE_EST_REST)):
        est = pose_cutout(image, 222, 230, [
            (231, 268), (233, 261), (239, 256), (241, 250),
            (238, 241), (245, 244), (250, 239), (256, 242),
            (262, 240), (260, 249), (263, 256), (269, 263),
            (268, 272), (259, 277), (245, 277), (235, 274),
        ])
        atlas.paste(Image.fromarray(est), slot)


def _build_nalu_spear_cells(
    nalu_est_sheet: Image.Image,
    unit6_cpk: Path,
) -> tuple[Image.Image, Image.Image]:
    """Composite Nalu's genuine isolated purple lightning spear (part #20 of unit_anime_100015405.png) onto npc100014320.png."""
    dec = extract_cpk_files(unit6_cpk, {"unit_anime_100015405.png"})
    u_atlas = Image.open(io.BytesIO(dec["unit_anime_100015405.png"])).convert("RGBA")
    # Part #20 in unit_cgg_100015405.csv frame 0 is strictly the isolated 128x128 purple lightning spear at (0, 816)
    spear_raw = u_atlas.crop((0, 816, 128, 944))
    bb = spear_raw.getbbox()
    spear_clean = spear_raw.crop(bb) if bb else spear_raw
    sw, sh = spear_clean.size
    # Scale to match overworld 116x116 Nalu & Est proportion
    spear_dn = spear_clean.resize((int(round(sw * 0.72)), int(round(sh * 0.72))), Image.NEAREST)
    spear_up = spear_dn.transpose(Image.FLIP_LEFT_RIGHT)

    # 1. Facing down (row 0 of npc100014320.png): spear angled across Nalu's shoulder toward upper-left
    cell_dn = nalu_est_sheet.crop((0, 0, 116, 116)).copy()
    cell_dn.alpha_composite(spear_dn, (8, 18))

    # 2. Facing up (row 1 of npc100014320.png): spear angled across Nalu's shoulder toward upper-right
    # EN 753.7. The shaft passes behind the rider, through her hand.
    cell_up = Image.new("RGBA", (116, 116))
    cell_up.alpha_composite(spear_up, (36, 26))
    cell_up.alpha_composite(nalu_est_sheet.crop((0, 116, 116, 232)))
    return cell_dn, cell_up


def build_pose_atlas_bytes() -> bytes:
    """Build the pose atlas from the local JP packs and the original EN footage."""
    atlas = Image.new("RGBA", (464, 1508), (0, 0, 0, 0))

    aldore_pose = _extract_png_from_cpk(JP_PACK / "402110301.cpk", "npc200100401.png")
    shinju_pose = _extract_png_from_cpk(JP_PACK / "317701010101.cpk", "npc100014401.png")
    pec_pose = _extract_png_from_cpk(JP_PACK / "317701010101.cpk", "npc100014601.png")
    nalu_walk = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100014300.png")
    nalu_est_walk = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100014320.png")

    # Row 0 (y=0, 8x 58x58)
    atlas.paste(aldore_pose.crop((0, 0, 58, 58)), POSE_ALDORE_FLAT)
    atlas.paste(aldore_pose.crop((58, 0, 116, 58)), POSE_ALDORE_KNEEL)
    atlas.paste(pec_pose.crop((0, 0, 58, 58)), POSE_PEC_CHAKRAM)
    atlas.paste(pec_pose.crop((0, 58, 58, 116)), POSE_PEC_HAT_TIP)
    atlas.paste(_build_nalu_sleep_cell(nalu_walk), POSE_NALU_SLEEP)
    atlas.paste(_build_nalu_sit_cell(nalu_walk, 3), POSE_NALU_SIT_R)

    # Row 1 (y=58, 1x 116x58 + 6x 58x58)
    atlas.paste(shinju_pose.crop((0, 0, 116, 58)), POSE_SHINJU_WHIP)
    atlas.paste(Image.fromarray(canteen_chip(812)), PROP_LUNCH_TRAY)
    atlas.paste(Image.fromarray(canteen_chip(870)), PROP_CUP)
    _recorded_cells(atlas)
    atlas.paste(pec_pose.crop((58, 58, 116, 116)), POSE_PEC_SIDE_L)

    # Rows 2-3: spear poses, resting Est and the manor door.
    spear_dn, spear_up = _build_nalu_spear_cells(nalu_est_walk, JP_PACK / "unit6.cpk")
    atlas.paste(spear_dn, POSE_NE_SPEAR_DN)
    atlas.paste(spear_up, POSE_NE_SPEAR_UP)
    for sx, sy, slot in ((580, 348, PROP_DOOR_OPEN), (116, 58, PROP_DOOR)):
        door = native_frames(
            "845010100.cpk", "mapchip_madam_001.png",
            "77e4881df2ec2ed6b2b377082b6169d7215377f3519f8518f61100f85bedcebd",
            [sx, sy, 116, 116, 0, 0, 0],
        )[0]
        atlas.paste(Image.fromarray(door), slot)
    # Ryuka stays behind the table throughout 0201. Retain the first 38
    # source rows (71 world pixels) above the back edge, including his hands.
    ryuka = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100014500.png")
    atlas.paste(ryuka.crop((0, 0, 58, 38)), POSE_RYUKA_SEATED)

    # EN 48.9-106.8 s: helmet highlights inside the cave peak at 115-126,
    # versus 241-255 in daylight. Keep the original walk frames and alpha.
    soldier = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc200100400.png")
    est = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100014310.png")
    for sprite, slot in ((soldier, POSE_CAVE_SOLDIER),
                         (aldore_pose.crop((0, 0, 58, 58)), POSE_CAVE_FLAT),
                         (est.crop((0, 0, 464, 116)), POSE_CAVE_EST)):
        pixels = np.array(sprite)
        pixels[..., :3] //= 2
        atlas.paste(Image.fromarray(pixels), slot)

    return _png_bytes(np.array(atlas))


def build_custom_assets() -> dict[str, bytes]:
    return {
        FN_TITLE: render_title_791_ko_bytes("두 사람의 영역"),
        FN_POSE: build_pose_atlas_bytes(),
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
        # Object pages start at row zero. Select an effect's unlit row in
        # the existing initialization group, before the first fade-in.
        for actor in ch["spec"].get("actors", []):
            if "initial_row" in actor:
                initial = next(c for c in director["pages"][0]["script"]
                               if c["op"] == "actor_dir" and c["actor"].get("id") == actor["event_id"])
                initial["dir"] = actor["initial_row"]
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
# 1. Scene 397910101 — 어둠 속의 습격 (sm00 -> red flash -> sm01, 6 dlgs, event_title)
# ---------------------------------------------------------------------------

def build_397910101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_TITLE}, {"id": 2, "name": FN_POSE}]

    # Chunk 1: sm00 night_cliff_ledge_a (3 Aldore soldiers fleeing right -> black -> pure red slash flash 10101_g1)
    spec_a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "right",
        "camera": {"pos": (548, 796)},
        "bgm": None,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("imp", 200001, NPC_ALDORE, _p58(360, 660), "right", visible=True),
            _npc("sol_b", 200002, NPC_ALDORE, _p58(395, 760), "right", visible=True),
            _npc("timid", 200003, NPC_ALDORE, _p58(330, 725), "right", visible=True),
        ],
        "steps": [
            {"bgm_fadeout": 60},
            {"se": SE_PULSE},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 12},
            # Three Aldore soldiers flee left-to-right across the rocky cliff ledge
            {"parallel": [
                {"move": "imp", "to_pos": _p58(920, 660), "speed": 42},
                {"move": "sol_b", "to_pos": _p58(920, 770), "speed": 38},
                {"move": "timid", "to_pos": _p58(455, 750), "speed": 26},
            ]},
            {"parallel": [
                {"hide": "imp"},
                {"hide": "sol_b"},
            ]},
            # Timid soldier lags, glances back in panic, then bolts right
            {"dir": "timid", "facing": "left", "sync": True},
            {"wait": 8},
            {"dir": "timid", "facing": "right", "sync": True},
            {"move": "timid", "to_pos": _p58(920, 750), "speed": 46},
            {"hide": "timid", "sync": True},
            # EN 5.367..8.933: black, 30 unchanging red frames (205..234),
            # then black until the waterfall fades in. Keep the slash sound.
            # Consecutive fade-outs left the screen black on device. Cut
            # between opaque panels so the snow cannot reappear at sync.
            {"fade": "out", "rgb": (0, 0, 0), "speed": 8, "layer": 3, "hold": 0},
            {"camera": {"to_pos": SLASH_BLACK, "speed": 0}},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 64, "layer": 3, "hold": 0},
            # Wind under the blackout (EN 5.94 s), then the red cut at 6.83 s.
            {"wait": 28},
            {"se": SE_WIND_PRESSURE},
            {"wait": 54},
            {"se": SE_LAND},
            {"camera": {"to_pos": SLASH_RED, "speed": 0}},
            {"wait": 60},
            {"camera": {"to_pos": SLASH_BLACK, "speed": 0}},
            {"wait": 54},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 64, "layer": 3, "hold": 0},
            _move_map_cmd(1, 9, 13, ebc.DIR_RIGHT),
        ],
    }

    # Chunk 2: sm01 night_cliff_waterfall (dlgs 210001..210006 + Korean event_title '두 사람의 영역')
    spec_b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "right",
        "camera": {"pos": (550, 799)},
        "bgm": None,  # The opening pulse continues across the slash cut.
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 10},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _obj("timid_flat", 200001, 2, _p58(519, 798), (58, 58), POSE_ALDORE_FLAT, visible=True, revers=1),
            _obj("timid_kneel", 200002, 2, _p58(518, 792), (58, 58), POSE_ALDORE_KNEEL, visible=False, revers=1),
            _npc("timid", 200003, NPC_ALDORE, _p58(519, 780), "down", visible=False),
            _npc("imp", 200004, NPC_ALDORE, _p58(236, 690), "right", visible=True),
        ],
        "steps": [
            # Impatient soldier runs ahead to right side, turns back toward fallen timid soldier
            {"move": "imp", "to_pos": _p58(751, 690), "speed": 46},
            {"dir": "imp", "facing": "left", "sync": True},
            _say(dm, "210001"),
            # Timid soldier struggles up onto one knee
            {"swap_pose": ("timid_flat", "timid_kneel")},
            {"wait": 10},
            _say(dm, "210002"),
            # Impatient soldier abandons him and sprints off-screen right during dlg#3
            {"parallel": [
                _say(dm, "210003"),
                {"wait": 66},
                {"move": "imp", "to_pos": _p58(920, 690), "speed": 46},
            ]},
            {"hide": "imp", "sync": True},
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            # Timid soldier gets back on his feet, glances down then left before fleeing right
            {"swap_pose": ("timid_kneel", "timid")},
            {"dir": "timid", "facing": "down", "sync": True},
            {"wait": 6},
            {"dir": "timid", "facing": "left", "sync": True},
            _say(dm, "210006"),
            # Timid soldier flees off-screen right
            {"dir": "timid", "facing": "right", "sync": True},
            {"move": "timid", "to_pos": _p58(920, 780), "speed": 38},
            {"hide": "timid", "sync": True},
            {"letterbox": False},
            {"wait": 24},
            # Episode title banner '두 사람의 영역' (t=38.5-42.5s in video)
            {"event_title": FN_TITLE, "frames": 150},
            {"wait": 18},
            {"raw_cmd": {"op": "se_fadeout", "frames": 60}},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_a, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_b, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_TITLE: assets[FN_TITLE], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 2. Scene 397910102 — 침입자의 말로 (sm02 -> sm03, 12 dlgs, BGM bg_Wild)
# ---------------------------------------------------------------------------

def build_397910102(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm02 night_cave_wall (dlgs 210001..210010, Est stalking out of dark cavern)
    # Exact JP cam: start (549, 884) -> pan up to (549, 799) (dialogue box/letterbox covers bottom)
    spec_a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (549, 884)},
        "bgm": BGM_WILD_AMB,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            dict(_obj("timid", 200001, 1, _p58(547, 730), (58, 58), POSE_CAVE_SOLDIER),
                 allow_dir_row=True, anime_pattern=4, anime_frame=20),
            # Both arrivals wait out of sight behind the foreground lip.
            dict(_obj("imp", 200002, 1, _p58(548, 497), (58, 58), POSE_CAVE_SOLDIER),
                 allow_dir_row=True, anime_pattern=4, anime_frame=20),
            _obj("imp_flat", 200003, 1, _p58(547, 758), (58, 58), POSE_CAVE_FLAT, visible=False),
            dict(_obj("est", 200004, 1, _p116_est(552, 497), (116, 116), POSE_CAVE_EST),
                 anime_pattern=4, anime_frame=20),
            dict(_obj("eyes", 200005, 1, (506, 365), (58, 58), POSE_EYES, scale=159),
                 allow_dir_row=True, initial_row=3),
        ],
        "steps": [
            {"letterbox": True},
            {"wait": 10},
            # Timid soldier stumbles down into the dark cavern panting
            {"move": "timid", "to_pos": _p58(546, 878), "speed": 20},
            _say(dm, "210001"),
            {"se": SE_LAND},
            {"wait": 10},
            _say(dm, "210002"),
            # Looks around nervously
            {"dir": "timid", "facing": "left", "sync": True},
            {"wait": 14},
            {"dir": "timid", "facing": "right", "sync": True},
            {"wait": 14},
            {"dir": "timid", "facing": "down", "sync": True},
            _say(dm, "210003"),
            # Hears footsteps in the cavern darkness above -> ! emote (t=63.5s)
            {"se": SE_WIND_PRESSURE},
            {"dir": "timid", "facing": "up", "sync": True},
            {"emote": "timid", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            _say(dm, "210004"),
            # Impatient soldier limps out from the dark upper cavern
            {"move": "imp", "to_pos": _p58(548, 520), "speed": 14},
            {"move": "imp", "to_pos": _p58(548, 716), "speed": 14},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"move": "timid", "to_pos": _p58(546, 840), "speed": 18},
            {"dir": "timid", "facing": "up", "sync": True},
            _say(dm, "210007"),
            # Impatient soldier collapses face-down onto the cavern floor!
            {"swap_pose": ("imp", "imp_flat")},
            {"se": SE_LAND},
            {"move": "timid", "to_pos": _p58(546, 865), "speed": 30, "face_dir": False},
            {"dir": "timid", "facing": "up", "sync": True},
            _say(dm, "210008"),
            # EN 89..96: pan up. The eyes fade away before the warning.
            {"camera": {"to_pos": (549, 799), "speed": 16}},
            {"wait": 66},
            {"dir": "eyes", "facing": 0},
            {"wait": 14},
            {"dir": "eyes", "facing": 1},
            {"wait": 32},
            {"dir": "eyes", "facing": 2},
            {"wait": 126},
            {"dir": "eyes", "facing": 1},
            {"wait": 13},
            {"dir": "eyes", "facing": 0},
            {"wait": 9},
            {"dir": "eyes", "facing": 3},
            {"wait": 36},
            _say(dm, "210009"),
            # Back away, then run below the dialogue panel with the scream.
            {"move": "timid", "to_pos": _p58(549, 982), "speed": 20, "face_dir": False},
            {"parallel": [
                _say(dm, "210010"),
                {"move": "timid", "to_pos": _p58(549, 1400), "speed": 38},
            ]},
            {"move": "est", "to_pos": _p116_est(552, 625), "speed": 23, "face_dir": False},
            {"wait": 18},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 20},
            _move_map_cmd(3, 9, 13, ebc.DIR_UP),
        ],
    }

    # Chunk 2: sm03 night_cliff_abyss_edge (dlgs 210011..210012, Shinju watching from above)
    spec_b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (548, 796)},
        "bgm": None,  # bg_Wild.acb continues seamlessly
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 12},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("shinju", 200001, NPC_SHINJU, (495, 871), "up", visible=True),
        ],
        "steps": [
            {"move": "shinju", "to_pos": (495, 712), "speed": 22},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_a, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_b, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 3. Scene 397910201 — 용병의 일상 (sm04, 16 dlgs, BGM 400303)
# ---------------------------------------------------------------------------

def build_397910201(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (548, 796)},
        "bgm": BGM_CAVE1,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _obj("ryuka", 200001, 1, (495, 502), (58, 58), POSE_RYUKA_SEATED),
            _obj("lunch_tray", 200002, 1, (522, 565), (58, 58), PROP_LUNCH_TRAY, layer=1, scale=100),
            _obj("cup", 200005, 1, (551, 575), (58, 58), PROP_CUP, layer=1, scale=100),
            _npc("sol_u", 200003, NPC_ALDORE, _p58(55, 800), "right", visible=False),
            _npc("sol_l", 200004, NPC_ALDORE, _p58(211, 800), "right", visible=False),
        ],
        "steps": [
            {"wait": 14},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # EN 140–144 s. The first soldier takes the far seat. The second
            # follows in the same aisle without walking through him.
            {"parallel": [
                {"show": "sol_u"},
                {"show": "sol_l"},
            ]},
            {"parallel": [
                {"move": "sol_u", "to_pos": _p58(488, 800), "speed": 18},
                {"move": "sol_l", "to_pos": _p58(634, 800), "speed": 18},
            ]},
            {"parallel": [
                {"move": "sol_u", "to_pos": _p58(488, 742), "speed": 22},
                {"move": "sol_l", "to_pos": _p58(634, 741), "speed": 22},
            ]},
            {"parallel": [
                {"dir": "sol_u", "facing": "up"},
                {"dir": "sol_l", "facing": "up"},
            ]},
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
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            # Unremarkable soldier steps back slightly while Lethargic soldier wraps up
            {"move": "sol_u", "to_pos": _p58(488, 797), "speed": 22, "face_dir": False},
            {"dir": "sol_u", "facing": "up", "sync": True},
            _say(dm, "210014"),
            # Both soldiers turn and walk off left
            {"move": "sol_l", "to_pos": _p58(634, 800), "speed": 22},
            {"parallel": [
                {"move": "sol_u", "to_pos": _p58(140, 800), "speed": 28},
                {"move": "sol_l", "to_pos": _p58(140, 800), "speed": 28},
            ]},
            {"parallel": [
                {"hide": "sol_u"},
                {"hide": "sol_l"},
            ]},
            {"wait": 12},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            {"wait": 24},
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
# 4. Scene 397910202 — 소탕 임무 (sm05, 11 dlgs, BGM 400305)
# ---------------------------------------------------------------------------

def build_397910202(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # sm05 exact JP video camera: (550, 864) (ncc=0.9453, 0px drift)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (550, 864)},
        "bgm": BGM_GRASS1,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("ryuka", 200001, NPC_RYUKA, _p58(547, 1340), "up", visible=True),
            _npc("artless", 200002, NPC_ALDORE, _p58(547, 1520), "up", visible=False),
        ],
        "steps": [
            # Ryuka strolls up the Aldore lab corridor after finishing patrol
            {"move": "ryuka", "to_pos": _p58(548, 750), "speed": 24},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            # Artless Aldore soldier hurries up from the south corridor
            {"show": "artless", "sync": True},
            {"move": "artless", "to_pos": _p58(547, 1120), "speed": 150},
            {"move": "artless", "to_pos": _p58(547, 862), "speed": 30},
            {"dir": "ryuka", "facing": "down", "sync": True},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 8},
            # EN 275..277: step aside while speaking, then face Ryuka.
            {"parallel": [
                _say(dm, "210009"),
                {"wait": 14},
                {"move": "artless", "to_pos": (552, 803), "speed": 20},
                {"wait": 31},
                {"dir": "artless", "facing": "left"},
            ]},
            {"move": "artless", "to_pos": (552, 1461), "speed": 38},
            {"hide": "artless", "sync": True},
            # Ryuka steps forward slightly, grumbles, then follows south
            {"move": "ryuka", "to_pos": _p58(548, 778), "speed": 18},
            {"dir": "ryuka", "facing": "down", "sync": True},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"move": "ryuka", "to_pos": _p58(548, 954), "speed": 20},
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
# 5. Scene 397910203 — 무리한 명령 (sm06, 23 dlgs, BGM 400321)
# ---------------------------------------------------------------------------

def build_397910203(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # EN 297–420 s keeps the lower panel visible even while the commander
    # paces and the camera follows Ryuka out through the south doorway.
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (548, 796)},
        "bgm": BGM_MACHINE1,
        "bgm_fade": 15,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("cmd", 200001, NPC_COMMANDER, _p58(629, 626), "left", visible=True),
            _npc("cmd_stomp", 200002, NPC_CMD_STOMP, _p58(547, 714), "down", visible=False),
            _npc("ryuka", 200003, NPC_RYUKA, _p58(547, 1520), "up", visible=False),
        ],
        "steps": [
            {"letterbox": True},
            {"fade": "in", "speed": 2, "layer": 3, "hold": 16},
            # Division Commander paces impatiently back and forth in front of console desk
            {"move": "cmd", "to_pos": _p58(470, 626), "speed": 26},
            {"move": "cmd", "to_pos": _p58(666, 626), "speed": 26},
            {"move": "cmd", "to_pos": _p58(460, 626), "speed": 26},
            {"dir": "cmd", "facing": "down", "sync": True},
            # Ryuka walks up from the doorway
            {"show": "ryuka", "sync": True},
            {"move": "ryuka", "to_pos": _p58(547, 1020), "speed": 150},
            # Each approach belongs to its speaker's line (EN 301..307).
            {"parallel": [
                _say(dm, "210001"),
                {"move": "ryuka", "to_pos": (494, 747), "speed": 17},
            ]},
            {"parallel": [
                _say(dm, "210002"),
                {"wait": 31},
                {"move": "cmd", "to_pos": _p58(547, 685), "speed": 24, "axis_order": 1},
            ]},
            {"dir": "cmd", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            # Commander steps back toward desk shaking his head
            {"move": "cmd", "to_pos": _p58(547, 627), "speed": 20},
            {"dir": "cmd", "facing": "down", "sync": True},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            # Commander steps forward passionately
            {"move": "cmd", "to_pos": _p58(547, 656), "speed": 24},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            # Steps forward again ranting about his promotion
            {"move": "cmd", "to_pos": _p58(547, 685), "speed": 26},
            _say(dm, "210016"),
            {"move": "cmd", "to_pos": _p58(547, 714), "speed": 28},
            _say(dm, "210017"),
            # Ryuka steps back slightly smirking
            {"move": "ryuka", "to_pos": _p58(547, 836), "speed": 22, "face_dir": False},
            {"dir": "ryuka", "facing": "up", "sync": True},
            _say(dm, "210018"),
            # The anger bubble clears before the foot-stomping pose.
            {"emote": "cmd", "kind": "anger", "frames": 91, "offset_y": 12},
            {"wait": 34},
            {"swap_pose": ("cmd", "cmd_stomp")},
            # The duration byte selects a shake mode. End the impulse
            # explicitly while preserving the full 64-tick stomp pose.
            {"shake": {"power": 3, "speed": 3, "duration": 1}},
            {"wait": 14},
            {"shake": "stop"},
            {"wait": 50},
            {"swap_pose": ("cmd_stomp", "cmd")},
            {"move": "cmd", "to_pos": _p58(547, 656), "speed": 22},
            {"dir": "cmd", "facing": "up", "sync": True},
            _say(dm, "210019"),
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            # Commander steps right up to Ryuka to issue direct kill order
            {"move": "cmd", "to_pos": _p58(547, 730), "speed": 28},
            _say(dm, "210022"),
            {"wait": 8},
            _say(dm, "210023"),
            # Ryuka turns and walks out through the south doorway
            {"dir": "ryuka", "facing": "down", "sync": True},
            {"parallel": [
                {"move": "ryuka", "to_pos": _p58(547, 1520), "speed": 30},
                {"camera": {"to_pos": (549, 972), "speed": 16}},
            ]},
            {"hide": "ryuka", "sync": True},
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
# 6. Scene 397910301 — 깊은 산속 저택에서 (sm07, 22 dlgs, BGM 400212 -> silence -> 400212)
# ---------------------------------------------------------------------------

def build_397910301(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # sm07 manor_red_foyer_stairs: content=[232..1241, 232..1779], world=1508x2030
    # Strict non-black pan clamp: cam_x=[552..921], cam_y=[800..1211] (ZERO black border strips!)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("shinju", 200001, NPC_SHINJU, _p58(728, 460), "down", visible=True),
            _npc("pec", 200002, NPC_PECCIOTTA, _p58(730, 560), "down", visible=True),
            _obj("pec_hat", 200003, 1, _p58(662, 1123), (58, 58), POSE_PEC_HAT_TIP, visible=False),
            _npc("butler", 200004, NPC_BUTLER, _p58(716, 998), "up", visible=True),
            _npc("maid", 200005, NPC_MAID, _p58(790, 1315), "right", visible=True),
            _obj("door", 200006, 1, (640, 363), (116, 116), PROP_DOOR, visible=False, layer=1, scale=100),
            _obj("door_open", 200007, 1, (640, 363), (116, 116), PROP_DOOR_OPEN, layer=1, scale=100),
        ],
        "steps": [
            # Shinju and Pecciotta step out of the 2nd-floor right doorway
            {"parallel": [
                {"move": "pec", "to_pos": _p58(730, 651), "speed": 22},
                {"move": "shinju", "to_pos": _p58(728, 578), "speed": 22},
            ]},
            {"swap_pose": ("door_open", "door")},
            {"dir": "pec", "facing": "up", "sync": True},
            _say(dm, "210001"),
            # Shinju gets musical note emote (t=431.0s)
            {"emote": "shinju", "kind": "note", "frames": 38, "offset_x": 0, "offset_y": -10},
            _say(dm, "210002"),
            {"dir": "shinju", "facing": "left", "sync": True},
            _say(dm, "210003"),
            # Both walk left along the upper corridor & down the left stairs as camera pans down (800 -> 914)
            {"parallel": [
                {"camera": {"to_pos": (552, 914), "speed": 14}},
                {"move": "pec", "to_pos": _p58(378, 829), "speed": 24},
                {"move": "shinju", "to_pos": _p58(603, 645), "speed": 20},
            ]},
            {"dir": "pec", "facing": "down", "sync": True},
            _say(dm, "210004"),
            {"dir": "pec", "facing": "up", "sync": True},
            {"move": "shinju", "to_pos": _p58(377, 745), "speed": 24},
            {"dir": "shinju", "facing": "down", "sync": True},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            # Step onto lower landing (cam 914 -> 1011 matching t=471.1s), then down to foyer (1210 matching t=475.5s)
            {"parallel": [
                {"camera": {"to_pos": (552, 1011), "speed": 16}},
                {"move": "pec", "to_pos": _p58(378, 1020), "speed": 24},
                {"move": "shinju", "to_pos": _p58(377, 920), "speed": 22},
            ]},
            _say(dm, "210008"),
            {"parallel": [
                {"camera": {"to_pos": (552, 1210), "speed": 18}},
                {"move": "pec", "to_pos": _p58(378, 1124), "speed": 24},
                {"move": "shinju", "to_pos": _p58(377, 1040), "speed": 24},
            ]},
            # Pecciotta walks right into foyer, stops with '...' silence emote (t=477.5s); Shinju follows
            {"parallel": [
                {"camera": {"to_pos": (636, 1210), "speed": 18}},
                {"move": "pec", "to_pos": _p58(702, 1124), "speed": 28},
                {"move": "shinju", "to_pos": _p58(377, 1110), "speed": 24},
            ]},
            {"dir": "pec", "facing": "left", "sync": True},
            {"emote": "pec", "kind": "silence", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"move": "shinju", "to_pos": _p58(609, 1110), "speed": 28},
            {"dir": "shinju", "facing": "right", "sync": True},
            _say(dm, "210009"),
            # Shinju gets lightbulb 'idea' emote (t=486.5s)
            {"emote": "shinju", "kind": "idea", "frames": 36, "offset_x": 0, "offset_y": -10},
            _say(dm, "210010"),
            {"wait": 6},
            _say(dm, "210011"),
            {"wait": 6},
            _say(dm, "210012"),
            {"wait": 6},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            # Shinju gets musical note emote (t=503.7s)
            {"emote": "shinju", "kind": "note", "frames": 36, "offset_x": 0, "offset_y": -10},
            _say(dm, "210015"),
            {"wait": 6},
            _say(dm, "210016"),
            # Comedy beat: Butler & Maid BOTH pop '!' emote right before dlg#17 (t=511.83-512.87s) and flee right!
            {"parallel": [
                {"emote": "butler", "kind": "exclamation", "frames": 34, "offset_x": 0, "offset_y": -10},
                {"emote": "maid", "kind": "exclamation", "frames": 34, "offset_x": 0, "offset_y": -10},
            ]},
            _say(dm, "210017"),
            {"parallel": [
                {"move": "butler", "to_pos": _p58(1080, 998), "speed": 42},
                {"move": "maid", "to_pos": _p58(1080, 1315), "speed": 42},
            ]},
            {"parallel": [
                {"hide": "butler"},
                {"hide": "maid"},
            ]},
            # Pecciotta '...' silence emote (t=516.5s) + BGM fades to dead silence (rms=0.00063)!
            {"bgm_fadeout": 60},
            {"emote": "pec", "kind": "silence", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"move": "pec", "to_pos": _p58(662, 1123), "speed": 18},
            {"dir": "pec", "facing": "left", "sync": True},
            {"swap_pose": ("pec", "pec_hat")},
            _say(dm, "210018"),
            {"wait": 10},
            _say(dm, "210019"),
            # BGM resumes; Pecciotta turns and walks right while camera pans right (636 -> 768 matching t=545.1s)
            {"swap_pose": ("pec_hat", "pec")},
            {"bgm": BGM_TOWN_O, "fade": 15},
            {"parallel": [
                {"camera": {"to_pos": (768, 1210), "speed": 18}},
                {"move": "pec", "to_pos": _p58(818, 1123), "speed": 24},
            ]},
            {"dir": "pec", "facing": "left", "sync": True},
            # Shinju gets '?' question emote (t=529.4s)
            {"emote": "shinju", "kind": "question", "frames": 38, "offset_x": 0, "offset_y": -10},
            _say(dm, "210020"),
            {"move": "shinju", "to_pos": _p58(725, 1109), "speed": 24},
            {"dir": "shinju", "facing": "right", "sync": True},
            _say(dm, "210021"),
            # Pecciotta exits right & south; Shinju gets sweatdrop emote (t=539.0s)
            {"move": "pec", "to_pos": _p58(1022, 1123), "speed": 26},
            {"emote": "shinju", "kind": "sweat", "frames": 38, "offset_x": 0, "offset_y": -10},
            # Pecciotta continues down behind the last line (EN 540-544 s).
            {"parallel": [
                {"move": "pec", "to_pos": _p58(1022, 1396), "speed": 22},
                _say(dm, "210022"),
                {"wait": 132},
                {"hide": "pec"},
            ]},
            # Follow Shinju into the gap between the columns. The scene fades
            # before the south railing and the table beyond it (EN 545-550 s).
            {"letterbox": False},
            {"parallel": [
                {"camera": {"to_pos": (901, 1232), "speed": 18}},
                {"move": "shinju", "to_pos": _p58(1018, 1125), "speed": 28},
            ]},
            {"dir": "shinju", "facing": "down"},
            {"wait": 28},
            {"emote": "shinju", "kind": "gloom", "frames": 73, "offset_y": 12},
            {"move": "shinju", "to_pos": _p58(1018, 1270), "speed": 23},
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
# 7. Scene 397910302 — 일촉즉발 (sm08 seg0 -> battle fade -> sm08 seg1, 12 dlgs, BGM 400303)
# ---------------------------------------------------------------------------

def build_397910302(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # sm08 canyon_rocky_trail: exact JP camera path 1080 -> 800 -> 886 -> (562, 909)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 17),
        "start_dir": "up",
        "camera": {"pos": (549, 1080)},
        "bgm": BGM_CAVE1,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("shinju", 200001, NPC_SHINJU, _p58(525, 1180), "up", visible=True),
            _npc("pec", 200002, NPC_PECCIOTTA, _p58(602, 1140), "up", visible=True),
            _npc("nalu_est", 200003, NPC_NALU_EST, _p116_ne(108, 650), "right", size=(116, 116), visible=False),
            _obj("shinju_whip", 200004, 1, (418, 774), (116, 58), POSE_SHINJU_WHIP, visible=False),
            _obj("pec_chakram", 200005, 1, (549, 711), (58, 58), POSE_PEC_CHAKRAM, visible=False),
            _obj("ne_spear_dn", 200006, 1, (491, 565), (116, 116), POSE_NE_SPEAR_DN, visible=False),
            dict(_obj("slash", 200007, 1, (484, 538), (116, 174), PROP_SLASH,
                      layer=3, scale=159), allow_dir_row=True, initial_row=3),
        ],
        "steps": [
            # Hold on lower canyon trail as Shinju & Pecciotta begin climbing (t=552.5s)
            {"parallel": [
                {"move": "shinju", "to_pos": _p58(525, 1050), "speed": 22},
                {"move": "pec", "to_pos": _p58(602, 1020), "speed": 22},
            ]},
            # Camera pans up (1080 -> 800) revealing Nalu & Est on the ridge (t=556.0s)
            {"show": "nalu_est", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (549, 800), "speed": 22}},
                {"move": "shinju", "to_pos": _p58(525, 920), "speed": 24},
                {"move": "pec", "to_pos": _p58(602, 895), "speed": 24},
                {"move": "nalu_est", "to_pos": _p116_ne(555, 695), "speed": 30},
            ]},
            {"dir": "nalu_est", "facing": "down", "sync": True},
            # Both Shinju & Pecciotta pop '!' emote (t=555.7s)
            {"parallel": [
                {"emote": "shinju", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
                {"emote": "pec", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            ]},
            {"parallel": [
                {"move": "shinju", "to_pos": _p58(525, 855), "speed": 22},
                {"move": "pec", "to_pos": _p58(601, 844), "speed": 22},
            ]},
            {"dir": "pec", "facing": "left", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            {"dir": "pec", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210002"),
            # EN 565..569. Pecciotta speaks as he walks forward. Nalu
            # turns, raises her spear, then swings at his raised chakrams.
            {"parallel": [
                _say(dm, "210003"),
                {"move": "pec", "to_pos": (549, 711), "speed": 12},
                {"wait": 38},
                {"move": "nalu_est", "to_pos": (491, 565), "speed": 25, "axis_order": 1},
                {"wait": 28},
                {"dir": "nalu_est", "facing": "down"},
                {"wait": 24},
                {"swap_pose": ("nalu_est", "ne_spear_dn")},
                {"wait": 33},
                {"swap_pose": ("ne_spear_dn", "nalu_est")},
                {"dir": "slash", "facing": 0},
                {"swap_pose": ("pec", "pec_chakram")},
                {"wait": 8},
                {"dir": "slash", "facing": 1},
                {"wait": 6},
                {"dir": "slash", "facing": 2},
                {"move": "pec_chakram", "to_pos": (549, 859), "speed": 55, "face_dir": False},
                {"wait": 15},
                {"dir": "shinju", "facing": "down"},
                {"wait": 39},
                {"dir": "slash", "facing": 3},
            ]},
            {"se": SE_SHEATHE},
            {"camera": {"to_pos": (549, 886), "speed": 16}},
            {"teleport": "pec", "to_pos": (549, 859)},
            {"swap_pose": ("pec_chakram", "pec")},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"move": "pec", "to_pos": (549, 771), "speed": 18},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"teleport": "pec_chakram", "to_pos": (549, 771)},
            {"se": SE_LAND},
            {"swap_pose": ("pec", "pec_chakram")},
            {"dir": "shinju", "facing": "right"},
            _say(dm, "210009"),
            _say(dm, "210010"),
            {"dir": "shinju", "facing": "up"},
            {"se": SE_LAND},
            {"swap_pose": ("shinju", "shinju_whip")},
            # Nalu moves one step west before drawing her spear (EN 600..603).
            {"move": "nalu_est", "to_pos": (463, 565), "speed": 12},
            {"dir": "nalu_est", "facing": "down"},
            {"teleport": "ne_spear_dn", "to_pos": (463, 565)},
            {"wait": 47},
            {"swap_pose": ("nalu_est", "ne_spear_dn")},
            {"wait": 142},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 51},
            {"parallel": [
                {"camera": {"to_pos": (568, 910), "speed": 0}},
                {"teleport": "shinju_whip", "to_pos": (426, 783)},
                {"teleport": "pec_chakram", "to_pos": (549, 757)},
                {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 8},
            ]},
            {"wait": 90},
            {"se": SE_LAND},
            {"parallel": [
                {"teleport": "shinju", "to_pos": (480, 780)},
                {"teleport": "pec", "to_pos": (549, 757)},
                {"swap_pose": ("shinju_whip", "shinju")},
                {"swap_pose": ("pec_chakram", "pec")},
            ]},
            {"dir": "shinju", "facing": "right"},
            {"dir": "pec", "facing": "down"},
            _say(dm, "210011"),
            # Both bounds belong to one exit, 43 ticks apart on the reference.
            {"parallel": [
                {"move": "pec", "to_pos": (549, 1460), "speed": 52},
                {"se": SE_JUMP}, {"wait": 43}, {"se": SE_JUMP},
            ]},
            {"hide": "pec"},
            {"se": SE_LAND},
            {"dir": "shinju", "facing": "down"},
            _say(dm, "210012"),
            {"wait": 24},
            {"se": SE_JUMP},
            {"emote": "shinju", "kind": "gloom", "frames": 82, "offset_y": 12},
            {"move": "shinju", "to_pos": (480, 1460), "speed": 49},
            {"hide": "shinju"},
            # Off-screen getaway at 625.83–627.43 s. Preserve the 120-tick hold.
            {"se": SE_JUMP}, {"wait": 20},
            {"se": SE_JUMP}, {"wait": 21},
            {"se": SE_JUMP}, {"wait": 9},
            {"se": SE_JUMP}, {"wait": 20},
            {"se": SE_JUMP}, {"wait": 26},
            {"se": SE_JUMP}, {"wait": 24},
            {"teleport": "nalu_est", "to_pos": (463, 565)},
            {"swap_pose": ("ne_spear_dn", "nalu_est")},
            {"wait": 53},
            {"se": SE_LAND},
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
# 8. Scene 397910303 — 철수 (sm09, 10 dlgs, BGM 400205)
# ---------------------------------------------------------------------------

def build_397910303(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (548, 796)},
        "bgm": BGM_DESERTED,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("pec", 200001, NPC_PECCIOTTA, _p58(578, 220), "down", visible=False),
            _npc("shinju", 200002, NPC_SHINJU, _p58(548, 190), "down", visible=False),
        ],
        "steps": [
            # EN 638..640: each comes out from behind the rock lip.
            {"wait": 48},
            {"show": "pec"},
            {"move": "pec", "to_pos": _p58(578, 445), "speed": 150},
            {"move": "pec", "to_pos": _p58(578, 705), "speed": 27, "face_dir": False},
            {"show": "shinju"},
            {"move": "shinju", "to_pos": _p58(548, 445), "speed": 150},
            {"parallel": [
                {"move": "shinju", "to_pos": _p58(548, 610), "speed": 27, "face_dir": False},
                {"wait": 30},
                {"letterbox": True},
            ]},
            _say(dm, "210001"),
            {"dir": "pec", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210002"),
            {"dir": "shinju", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210003"),
            # Pecciotta steps directly in front of Shinju
            {"move": "pec", "to_pos": _p58(548, 706), "speed": 22},
            {"dir": "pec", "facing": "up", "sync": True},
            {"dir": "shinju", "facing": "down", "sync": True},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"dir": "shinju", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210008"),
            # Shinju sidesteps right confidently; Pecciotta faces right with '...' silence emote (t=675.5s)
            {"move": "shinju", "to_pos": _p58(604, 634), "speed": 24},
            {"dir": "shinju", "facing": "right", "sync": True},
            {"dir": "pec", "facing": "right", "sync": True},
            {"emote": "pec", "kind": "silence", "frames": 48, "offset_x": 0, "offset_y": -10},
            _say(dm, "210009"),
            {"dir": "pec", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210010"),
            # EN 684..692: Shinju catches up as they reach the sand.
            {"letterbox": False},
            {"parallel": [
                {"move": "pec", "to_pos": (496, 1016), "speed": 8},
                {"wait": 113},
                {"move": "shinju", "to_pos": (554, 994), "speed": 12},
            ]},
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
# 9. Scene 397910401 — 소녀와 쿠알 (sm10, 5 dlgs, BGM 400303)
# ---------------------------------------------------------------------------

def build_397910401(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (548, 796)},
        "bgm": BGM_CAVE1,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _obj("nalu_sleep", 200001, 1, _p58(515, 643), (58, 58), POSE_NALU_SLEEP, visible=True),
            _obj("nalu_sit", 200002, 1, _p58(522, 640), (58, 58), POSE_NALU_SIT_R, visible=False),
            _npc("nalu", 200003, NPC_NALU, _p58(522, 636), "right", visible=False),
            _npc("est", 200004, NPC_EST, _p116_est(632, 650), "down", size=(116, 116), visible=True),
        ],
        "steps": [
            {"wait": 24},
            # Est wakes up, turns left, and pads over to nudge sleeping Nalu
            {"dir": "est", "facing": "left", "sync": True},
            {"move": "est", "to_pos": _p116_est(598, 644), "speed": 18},
            {"letterbox": True},
            _say(dm, "210001"),
            # Nalu sits up groggily
            {"swap_pose": ("nalu_sleep", "nalu_sit")},
            {"wait": 12},
            _say(dm, "210002"),
            # Nalu stands up facing Est
            {"swap_pose": ("nalu_sit", "nalu")},
            {"dir": "nalu", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            # Both Nalu & Est pop simultaneous musical note emotes (t=712.7s)
            {"parallel": [
                {"emote": "nalu", "kind": "note", "frames": 68, "offset_x": 0, "offset_y": 18},
                {"emote": "est", "kind": "note", "frames": 68, "offset_x": -34, "offset_y": 74},
            ]},
            # Nalu walks down to the mat edge and turns up toward Est (716.0..720.0s); Est faces left then down
            {"move": "nalu", "to_pos": _p58(518, 725), "speed": 22},
            {"dir": "nalu", "facing": "up", "sync": True},
            {"dir": "est", "facing": "left", "sync": True},
            _say(dm, "210005"),
            {"dir": "est", "facing": "down", "sync": True},
            # The dialogue panel stays up until black. Stop on the near
            # rocks, well before the map ends below the foreground lip.
            {"parallel": [
                {"move": "nalu", "to_pos": _p58(518, 920), "speed": 21},
                {"wait": 19},
                {"move": "est", "to_pos": _p116_est(598, 810), "speed": 22},
            ]},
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
# 10. Scene 397910402 — 세력권 다툼 (sm11, 8 dlgs, BGM 400302)
# ---------------------------------------------------------------------------

def build_397910402(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (548, 796)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            *[_npc(f"coeurl_{i}", 200000+i, NPC_EST, _p116_est(x, 172), "down",
                   size=(116, 116), visible=False)
              for i, x in enumerate((393, 457, 569, 687, 752), 1)],
            _npc("nalu_est", 200006, NPC_NALU_EST, _p116_ne(568, 1400), "up", size=(116, 116), visible=False),
            _obj("ne_spear_up", 200007, 1, _p116_ne(568, 739), (116, 116), POSE_NE_SPEAR_UP, visible=False),
        ],
        "steps": [
            {"wait": 24},
            {"show": "nalu_est"},
            {"move": "nalu_est", "to_pos": _p116_ne(568, 1020), "speed": 150},
            {"move": "nalu_est", "to_pos": _p116_ne(568, 768), "speed": 30},
            # EN 728.2, 728.7 and 729.4: the leader, inner pair and
            # outer pair enter in succession and settle into a V.
            {"parallel": [
                {"show": "coeurl_3"},
                {"move": "coeurl_3", "to_pos": _p116_est(569, 514), "speed": 22},
                {"wait": 29},
                {"show": "coeurl_2"},
                {"show": "coeurl_4"},
                {"move": "coeurl_2", "to_pos": _p116_est(457, 449), "speed": 22},
                {"move": "coeurl_4", "to_pos": _p116_est(687, 449), "speed": 22},
                {"wait": 39},
                {"show": "coeurl_1"},
                {"show": "coeurl_5"},
                {"move": "coeurl_1", "to_pos": _p116_est(393, 390), "speed": 24},
                {"move": "coeurl_5", "to_pos": _p116_est(752, 390), "speed": 24},
            ]},
            {"wait": 30},
            {"letterbox": True},
            _say(dm, "210001"),
            # Lead wild coeurl steps slightly forward snarling
            {"move": "coeurl_3", "to_pos": _p116_est(569, 542), "speed": 14},
            _say(dm, "210002"),
            {"move": "nalu_est", "to_pos": _p116_ne(568, 739), "speed": 18},
            _say(dm, "210003"),
            # Nalu & Est turns toward front during Est's purr & reassurance (739.0..748.7s)
            {"dir": "nalu_est", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"dir": "nalu_est", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210007"),
            # Nalu draws her purple lightning spear facing up! (t=754.6s)
            {"swap_pose": ("nalu_est", "ne_spear_up")},
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 24},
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
# 11. Scene 397910403 — 두 사람의 생활 (sm10, 10 dlgs, BGM 400310 -> 400205 -> 400310)
# ---------------------------------------------------------------------------

def build_397910403(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_297911_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (548, 796)},
        "bgm": BGM_BOG1,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            # The fire is visible while the party stands still. EN 763 s
            # changes every four video frames (eight event ticks).
            dict(_obj("campfire", 200001, 1, (530, 736), (116, 116), PROP_CAMPFIRE, layer=3, scale=91),
                 anime_setting=1, anime_pattern=4, anime_frame=8, allow_dir_row=True),
            _obj("plate_est", 200002, 1, (591, 651), (58, 58), PROP_FOOD_PLATE, layer=1, scale=159),
            _obj("plate_nalu", 200003, 1, (505, 693), (58, 58), PROP_FOOD_PLATE, visible=False, layer=1, scale=159),
            _npc("est", 200004, NPC_EST, _p116_est(632, 668), "down", size=(116, 116), visible=True),
            _npc("nalu", 200005, NPC_NALU, _p58(574, 685), "right", visible=True),
            _obj("nalu_sit", 200006, 1, (500, 644), (58, 58), POSE_NALU_SIT_DN, visible=False, scale=159),
            _obj("est_eat", 200008, 1, (581, 594), (58, 58), POSE_EST_EAT, visible=False, scale=159),
            _obj("est_rest", 200009, 1, (581, 594), (58, 58), POSE_EST_REST, visible=False, scale=159),
            dict(_obj("nalu_child", 200007, 1, (527, 639), (58, 58), POSE_NALU_CHILD,
                      visible=False, scale=159),
                 allow_dir_row=True, anime_setting=0, anime_pattern=4, anime_frame=20),
        ],
        "steps": [
            {"letterbox": True},
            {"wait": 14},
            _say(dm, "210001"),
            # Nalu moves left to her side of the mat, places her plate, and sits down facing the campfire
            {"move": "nalu", "to_pos": _p58(548, 706), "speed": 20},
            {"dir": "nalu", "facing": "down", "sync": True},
            {"show": "plate_nalu"},
            {"swap_pose": ("nalu", "nalu_sit")},
            {"swap_pose": ("est", "est_eat")},
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            # EN 778.4..781 s. The panel fades with the cave. The brief
            # black cut is between the white frames, without a camera shake.
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 10},
            # The black cover must outlast the white layer. An instantaneous
            # zero-hold fade exposed the unlit cave before the second white cut.
            {"fade": "out", "rgb": (0, 0, 0), "speed": 32, "layer": 3, "hold": 26},
            {"letterbox": False},
            {"parallel": [
                {"hide": "campfire"},
                {"hide": "plate_est"},
                {"hide": "plate_nalu"},
                {"hide": "est_eat"},
                {"hide": "nalu_sit"},
                {"teleport": "nalu_child", "to_pos": (527, 1054)},
            ]},
            # Finish the staged placement under black. Only the child's
            # own uphill frames are visible once the entrance is revealed.
            {"show": "nalu_child"},
            {"dir": "nalu_child", "facing": "up"},
            {"bgm": BGM_DESERTED, "fade": 20},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 10},
            {"wait": 38},
            # 783.3..786.6 s: emerge from behind the near rocks, then turn.
            {"move": "nalu_child", "to_pos": (527, 639), "speed": 20, "face_dir": False},
            {"dir": "nalu_child", "facing": "down"},
            {"wait": 23},
            {"letterbox": True},
            {"wait": 22},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            # White fade back to present campfire (t=809.1s): BGM shifts 400205 -> 400310
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 32},
            {"letterbox": False},
            {"parallel": [
                {"hide": "nalu_child"},
                {"show": "campfire"},
                {"show": "est_rest"},
                {"show": "nalu_sit"},
            ]},
            {"bgm": BGM_BOG1, "fade": 20},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 10},
            {"letterbox": True},
            {"wait": 36},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # Nalu stands up facing Est to say goodnight
            {"teleport": "nalu", "to_pos": _p58(548, 684)},
            {"swap_pose": ("nalu_sit", "nalu")},
            {"dir": "nalu", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210010"),
            # EN 825.6..826.6: east, then south. The fire covers Nalu's
            # feet until 827.133, then the bare hearth is visible before dusk.
            {"move": "nalu", "to_pos": _p58(590, 684), "speed": 20},
            {"move": "nalu", "to_pos": _p58(590, 770), "speed": 20},
            {"dir": "nalu", "facing": "down", "sync": True},
            {"wait": 29},
            # The hearth is part of the map. Switch all four phases to
            # the unlit row together, leaving the rocks and ground intact.
            {"dir": "campfire", "facing": 1, "sync": True},
            {"wait": 40},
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
# Gate 1 Structural + Roundtrip + TOC/ITOC + Non-Zero-Alpha Verifier
# ---------------------------------------------------------------------------

def _index_jp_bmb_effects() -> set[str]:
    bmbs: set[str] = set()
    for cp in JP_PACK.glob("effect*.cpk"):
        try:
            cf = gate1.CpkFile(cp)
            for e in cf.entries:
                if e.filename.lower().endswith(".bmb"):
                    bmbs.add(e.filename.lower())
        except Exception:
            continue
    return bmbs


def verify_cpk_gate1(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
    expected_rows: list[dict[str, Any]],
    jp_bmb_set: set[str] | None = None,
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
        if not pfn.startswith("c791p1_") or len(pfn) > 15:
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
                        if jp_bmb_set is not None and bmb.lower() not in jp_bmb_set:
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
    ap.add_argument("--dump-assets", type=Path, default=None, help="Optional directory to save generated c791p1_*.png for visual inspection")
    ap.add_argument("--no-device", action="store_true", help="Gate 1 offline verification mode (no ADB/device touch)")
    args = ap.parse_args()

    scenes_by_id = load_part1_dialogues()
    assets = build_custom_assets()
    if args.dump_assets is not None:
        args.dump_assets.mkdir(parents=True, exist_ok=True)
        for fn, data in assets.items():
            (args.dump_assets / fn).write_bytes(data)

    sub_297911 = [(slot, w, event_height(slot, h))
                  for slot, w, h in ebc.load_submaps_from_map_cpk(MAP_297911_CPK)]
    jp_bmb_set = _index_jp_bmb_effects()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("397910101", build_397910101(scenes_by_id["397910101"], assets), TEMPLATE_5FILE, [FN_TITLE, FN_POSE], [0, 1]),
        ("397910102", build_397910102(scenes_by_id["397910102"], assets), TEMPLATE_4FILE, [FN_POSE], [2, 3]),
        ("397910201", build_397910201(scenes_by_id["397910201"], assets), TEMPLATE_4FILE, [FN_POSE], [4]),
        ("397910202", build_397910202(scenes_by_id["397910202"], assets), TEMPLATE_3FILE, [], [5]),
        ("397910203", build_397910203(scenes_by_id["397910203"], assets), TEMPLATE_3FILE, [], [6]),
        ("397910301", build_397910301(scenes_by_id["397910301"], assets), TEMPLATE_4FILE, [FN_POSE], [7]),
        ("397910302", build_397910302(scenes_by_id["397910302"], assets), TEMPLATE_4FILE, [FN_POSE], [8]),
        ("397910303", build_397910303(scenes_by_id["397910303"], assets), TEMPLATE_3FILE, [], [9]),
        ("397910401", build_397910401(scenes_by_id["397910401"], assets), TEMPLATE_4FILE, [FN_POSE], [10]),
        ("397910402", build_397910402(scenes_by_id["397910402"], assets), TEMPLATE_4FILE, [FN_POSE], [11]),
        ("397910403", build_397910403(scenes_by_id["397910403"], assets), TEMPLATE_4FILE, [FN_POSE], [10]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_297911, active_mids, scenes_by_id[stem]["dialogue"], jp_bmb_set)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    # Global CCTextureCache collision check across all 11 CPKs + 29791100.cpk (and JP base CPKs)
    tex_seen: dict[str, tuple[str, str]] = {}
    for cp in [MAP_297911_CPK] + [out_dir / f"{stem}.cpk" for stem, *_ in jobs]:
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

    if total_rows != 135 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 135)")
    print(
        f"\nALL 11 AREA-791 PART 1 CPKs VERIFIED (Gate 1 --no-device: 11/11 PASS, WARN=0, FAIL=0; "
        f"{total_rows}/135 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, 0 transition flags, "
        f"{len(tex_seen)} unique PNGs / 0 CCTextureCache collisions)."
    )


if __name__ == "__main__":
    main()
