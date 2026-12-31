#!/usr/bin/env python3
"""Compile Area 780 (교차하는 운명 / Where Destinies Intersect) Part 1 scenes (Stages 1-4).

All 11 scenes run on approved custom map CPK `build/out/story_reconstruct/780/29780100.cpk`
and output to `build/out/story_reconstruct/780/cpks/397800xxx.cpk`:
  1. 397800101.cpk (St1 수수께끼를 쫓아서:          sm00, 29 dlgs, BGM 400302->400304->400302, event_title)
  2. 397800102.cpk (St1 잡을 수 있으면 잡아 봐:      sm01,  9 dlgs, BGM 400304)
  3. 397800103.cpk (St1 시들지 않는 남자:            sm02->sm03, 13 dlgs, BGM 400317->silence->400315)
  4. 397800201.cpk (St2 교차하는 운명 I:             sm04, 15 dlgs, BGM 400302)
  5. 397800202.cpk (St2 당신도 충분히 엉망진창이야:  sm05, 28 dlgs, BGM 400302->400304)
  6. 397800203.cpk (St2 쓰러뜨리는 여자:             sm06, 14 dlgs, BGM 400304->400302)
  7. 397800301.cpk (St3 용린의 꽃:                   sm07, 12 dlgs, BGM 400308)
  8. 397800302.cpk (St3 교차하는 운명 II:            sm08, 13 dlgs, BGM 400308)
  9. 397800401.cpk (St4 수수께끼의 수완가:           sm08, 27 dlgs, BGM 400305)
 10. 397800402.cpk (St4 판단과 지식:                 sm09, 15 dlgs, BGM 400305->400107->400305)
 11. 397800403.cpk (St4 곧장 용의 마을로:            sm10,  4 dlgs, BGM 400312)

Total: 179/179 verbatim KO dialogue lines from:
  - translations/story-reconstruct/780_s1_s2_dialogues.json (108 lines)
  - translations/story-reconstruct/780_s3_s4_dialogues.json (71 lines)

Unique CCTextureCache-safe asset prefix: `c780p1_` (<= 15 chars, zero collisions).
Sprites come from the JP packs and the local EN recording for the front-facing
Rafflesia field animation in 397800402.

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_780_part1_cpks.py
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
from story_walk import enable_walk_cycles  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_780_DIR = ROOT / "build" / "out" / "story_reconstruct" / "780"
OUT_CPKS_DIR = OUT_780_DIR / "cpks"
MAP_297801_CPK = OUT_780_DIR / "29780100.cpk"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (>= 15 chars)
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots (>= 15 chars)
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 PNG slots

# Unique CCTextureCache-safe custom PNG filenames (prefix c780p1_, <= 15 chars)
FN_TITLE = "c780p1_tit.png"   # 14 chars: 640x96 crimson-magenta Korean title '교차하는 운명'
FN_STEP = "c780p1_step.png"   # Elbis down and left, four 58px phases each
FN_ALDORE = "c780p1_ald.png"  # Original 116x174 soldier sheet for the ambush
FN_POSE = "c780p1_pose.png"   # 15 chars: 464x232 genuine JP CPK pose, monster & flower atlas
FN_CHARIE = "c780p1_ch.png"     # Unmodified unit5 sheet for the seated poses after the falls
FN_RAFF = "c780p1_raf.png"      # Front-facing flower monster and its captive, 397800402 only

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_EMERGENCY = "la107_event_emergency.acb"       # 400107
BGM_FOREST1 = "la302_dungeon_forest1.acb"         # 400302
BGM_TOWER1 = "la304_dungeon_tower1.acb"           # 400304
BGM_GRASS1 = "la305_dungeon_grass1.acb"           # 400305
BGM_WAY1 = "la308_dungeon_way1.acb"               # 400308
BGM_BEACH1 = "la312_dungeon_beach1.acb"           # 400312
BGM_MOUNTAINS1 = "la315_dungeon_mountains1.acb"   # 400315
BGM_RUINS1 = "la317_dungeon_ruins1.acb"           # 400317

# Verified native NPC IDs (100% matched against npc1.cpk & F_NPC_MST)
NPC_NICHOL = 100000410      # 64x64 cell (448x576) 2nd Season MS Nichol
NPC_GALAS = 100007900       # 58x58 (232x232) 15th Star of the Orders Galas
NPC_DUKE = 100008400        # 58x58 (232x232) Duke the Dragoon
NPC_OLIF = 100008600        # 58x58 (232x232) Olif
NPC_CHARIE = 100008700      # 58x58 (232x232) Charie
NPC_LEXA = 100012300        # 58x58 (232x232) Lexa
NPC_ELBIS = 100012400       # 58x58 (232x232) Elbis (clothed)
NPC_MERALD = 100012500      # 58x58 (232x232) Merald
NPC_ALDORE = 200100400      # 58x58 (232x232) Aldore Soldier (visor)
NPC_YOUTH = 200105410       # 58x58 (232x232) Brave Youth (blue hair, purple vest)
NPC_GRANDMA = 200105300     # 58x58 (232x232) Youth's Grandmother (dark bun, cream top, brown pants)

# Pose, prop & monster atlas coordinates in c780p1_pose.png (464x232)
# Row 0 (y=0, 8x 58x58 cells)
POSE_ALDORE_DN = (0, 0)       # 58x58 knocked-out Aldore soldier (402110301/npc200100401.png)
POSE_ELBIS_FALL1 = (58, 0)    # 58x58 Elbis falling arms raised f1 (550450104/npc100012401.png)
POSE_ELBIS_FALL2 = (116, 0)   # 58x58 Elbis falling arms raised f2 (550450104/npc100012401.png)
POSE_ELBIS_BARE_DN = (174, 0) # 58x58 Shirtless Elbis facing down (npc100012400 + npc100000440 torso)
POSE_ELBIS_BARE_LT = (232, 0) # 58x58 Shirtless Elbis facing left
POSE_ELBIS_BARE_RT = (290, 0) # 58x58 Shirtless Elbis facing right
POSE_CHARIE_KNEEL = (348, 0)  # 58x58 Charie kneeling/picking flower (unit5/100011103 dying cgg[19])
PROP_FLOWER = (406, 0)        # 58x58 Purple Dragonscale Flower (monster3a/4110070 blossom)
# Row 1 (y=58)
POSE_CHARIE_FAINT = (0, 58)   # 116x58 Charie fainted lying flat (unit5/100011103 dead cgg[20])
POSE_ELBIS_SWORD = (0, 116)   # 116x116 Elbis battle sword-ready (550450104/npc100012401.png)
MON_RAFFLESIA = (116, 58)     # 174x174 Giant Purple Rafflesia Monster (monster3a/4110070)
POSE_ELBIS_FLEX = (290, 58)   # 58x58 Elbis flexing/pumping (550450104/npc100012401.png (0,116))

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
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


def _p64(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 64x64 scale=186 NPC (Nichol)."""
    return (int(round(cx - 60.0)), int(round(cy - 63.0)))


def _p116x58(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 116x58 scale=186 actor."""
    return (int(round(cx - 108.0)), int(round(cy - 54.0)))


def _p116(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 116x116 scale=186 actor."""
    return (int(round(cx - 108.0)), int(round(cy - 112.0)))


def _p174(cx: float, cy: float, scale: int = 148) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 174x174 monster."""
    half = 174.0 * (scale / 100.0) / 2.0
    return (int(round(cx - half)), int(round(cy - half)))


def _local_effect(effect_id: int, name: str, x: int, y: int, scale: int) -> dict[str, Any]:
    """One-shot map effect anchored in world coordinates."""
    return {"raw_cmd": {
        "op": "play_bishamon", "group": str(effect_id), "effect_id": effect_id,
        "name": name, "x": x, "y": y, "layer": 7, "loop": 0, "scale": scale, "flag": 0,
    }}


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
    for fn in ("780_s1_s2_dialogues.json", "780_s3_s4_dialogues.json"):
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
                return Image.open(io.BytesIO(data)).convert("RGBA")
            except Exception:
                dec = extract_cpk_files(cpk_path, {e.filename})[e.filename]
                return Image.open(io.BytesIO(dec)).convert("RGBA")
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _render_cgg_frame(line: str, atlas: Image.Image, cw: int = 160, ch: int = 160) -> Image.Image:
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


def render_title_780_ko_bytes(title: str = "교차하는 운명") -> bytes:
    """Render 640x96 vivid magenta-crimson Korean banner matching JP town1.cpk/eventname_780.png."""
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

    # Soft dark brown-maroon drop shadow matching eventname_780.png
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(21))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(8)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [24.0, 6.0, 12.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.88, 0.0, 1.0) * 255.0

    # Deep dark brown-black outer outline + magenta-burgundy mid rim
    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_mid = np.array(mask_bold.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0

    # Glossy white-pink -> vivid hot magenta -> deep rose-crimson gradient matching eventname_780.png
    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.22, 0.52, 0.80, 1.0], dtype=np.float32)
    cols = np.array([
        [255, 224, 244],
        [255, 118, 206],
        [244,  28, 134],
        [218,  20,  78],
        [242,  46,  42],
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
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 60.0 - bot_bevel[:, :, None] * 35.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    layer_outer = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_outer[:, :, :3] = [32.0, 8.0, 14.0]
    layer_outer[:, :, 3] = rim_outer * 255.0

    layer_mid = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_mid[:, :, :3] = [110.0, 18.0, 56.0]
    layer_mid[:, :, 3] = rim_mid * 230.0

    fill_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    fill_layer[:, :, :3] = fill_rgb
    fill_layer[:, :, 3] = m * 255.0

    comp = _over(shadow_layer, layer_outer)
    comp = _over(comp, layer_mid)
    comp = _over(comp, fill_layer)
    im = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.LANCZOS)
    return _png_bytes(np.array(im))


def _make_shirtless_elbis_cell(elbis_sheet: Image.Image, swim_sheet: Image.Image, row: int, col: int = 0) -> Image.Image:
    """Deterministically build a 58x58 shirtless Elbis pose from genuine npc1.cpk sprites.

    Takes Elbis's head (y<25) + dark trousers/boots (y>=38) from npc100012400.png and
    replaces only the jacket torso band (y=25..37) with bare tanned muscular skin derived
    from npc100000440.png's genuine FFBE pixel-art skin palette (removing blue scarf pixels).
    """
    box = (col * 58, row * 58, (col + 1) * 58, (row + 1) * 58)
    e_cell = elbis_sheet.crop(box)
    s_cell = swim_sheet.crop(box)
    ea = np.array(e_cell, dtype=np.uint8)
    sa = np.array(s_cell, dtype=np.uint8)

    # Start from Elbis's exact silhouette & shadow; replace torso & shoulder coat pixels with bare tanned skin
    out = ea.copy()
    alpha_mask = ea[:, :, 3] >= 128
    for y in range(21, 38):
        for x in range(15, 43):
            if not alpha_mask[y, x]:
                continue
            r, g, b, a = [int(v) for v in ea[y, x]]
            # Keep blonde hair hanging down over shoulders/back and chin/face at y<=22 near center
            is_blonde = (r > 125 and g > 105 and b < 115 and (r - b) > 25)
            if is_blonde:
                continue
            if y <= 22 and 24 <= x <= 34:
                continue
            is_border = (
                not alpha_mask[y - 1, x] or not alpha_mask[y + 1, x]
                or not alpha_mask[y, x - 1] or not alpha_mask[y, x + 1]
            )
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if is_border and lum < 55:
                out[y, x] = [84, 50, 38, 255]
                continue
            sr, sg, sb, sa_v = [int(v) for v in sa[y, x]]
            is_blue_scarf = (sb > sr + 15) or (sg > sr + 10)
            if sa_v > 180 and not is_blue_scarf and sr > 115:
                out[y, x] = [min(255, int(sr * 0.96)), min(255, int(sg * 0.90)), min(255, int(sb * 0.86)), 255]
            else:
                if y == 21 or y == 37:
                    out[y, x] = [142, 88, 66, 255]
                elif row == 0 and y == 31 and abs(x - 29) in (1, 2, 3):
                    out[y, x] = [166, 108, 80, 255]
                elif row == 0 and x == 29 and 28 <= y <= 35:
                    out[y, x] = [160, 104, 76, 255]
                elif lum > 80:
                    out[y, x] = [234, 184, 148, 255]
                elif lum > 35:
                    out[y, x] = [208, 150, 114, 255]
                else:
                    out[y, x] = [184, 128, 96, 255]
    return Image.fromarray(out, mode="RGBA")


def build_pose_atlas_bytes() -> bytes:
    """Build 464x232 genuine JP CPK pose, prop & monster atlas (0 video crops, 0 empty used cells)."""
    elbis_base = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100012400.png")
    swim_ref = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100000440.png")
    elbis_sp = _extract_png_from_cpk(JP_PACK / "550450104.cpk", "npc100012401.png")
    aldore_sp = _extract_png_from_cpk(JP_PACK / "402110301.cpk", "npc200100401.png")
    raff_sheet = _extract_png_from_cpk(JP_PACK / "monster3a.cpk", "monster_anime_4110070.png")

    u5_files = extract_cpk_files(
        JP_PACK / "unit5.cpk",
        {"unit_anime_100011103.png", "unit_cgg_100011103.csv"},
    )
    charie_unit = Image.open(io.BytesIO(u5_files["unit_anime_100011103.png"])).convert("RGBA")
    cgg_lines = [
        ln.strip()
        for ln in u5_files["unit_cgg_100011103.csv"].decode("utf-8", errors="ignore").splitlines()
        if ln.strip()
    ]
    charie_kneel_raw = _render_cgg_frame(cgg_lines[19], charie_unit)
    charie_faint_raw = _render_cgg_frame(cgg_lines[20], charie_unit)

    atlas = Image.new("RGBA", (464, 232), (0, 0, 0, 0))

    def paste_fit(src: Image.Image, dx: int, dy: int, tw: int, th: int, pad: int = 2) -> None:
        bb = src.getbbox()
        if bb is None:
            raise RuntimeError("Empty sprite encountered while building pose atlas")
        cr = src.crop(bb)
        cw, ch = cr.size
        scale = min((tw - pad * 2) / max(1, cw), (th - pad * 2) / max(1, ch), 1.0)
        nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
        if scale < 0.999:
            cr = cr.resize((nw, nh), Image.LANCZOS)
        ox = dx + (tw - nw) // 2
        oy = dy + (th - nh) // 2
        atlas.alpha_composite(cr, (ox, oy))

    # Row 0 (y=0, 8x 58x58 cells)
    # 1. Knocked-out Aldore soldier (397800101)
    atlas.paste(aldore_sp.crop((0, 0, 58, 58)), POSE_ALDORE_DN)
    # 2-3. Elbis falling poses (397800103 sm03)
    atlas.paste(elbis_sp.crop((0, 58, 58, 116)), POSE_ELBIS_FALL1)
    atlas.paste(elbis_sp.crop((58, 58, 116, 116)), POSE_ELBIS_FALL2)
    # 4-6. Shirtless Elbis down / left / right (397800302, 397800401)
    atlas.paste(_make_shirtless_elbis_cell(elbis_base, swim_ref, row=0), POSE_ELBIS_BARE_DN)
    atlas.paste(_make_shirtless_elbis_cell(elbis_base, swim_ref, row=2), POSE_ELBIS_BARE_LT)
    atlas.paste(_make_shirtless_elbis_cell(elbis_base, swim_ref, row=3), POSE_ELBIS_BARE_RT)
    # 7. Charie kneeling to pick Dragonscale Flower (397800403)
    paste_fit(charie_kneel_raw, POSE_CHARIE_KNEEL[0], POSE_CHARIE_KNEEL[1], 58, 58, pad=4)
    # 8. Dragonscale Flower prop (397800402, 397800403) — compact vibrant purple blossom matching JP 1:1
    blossom_raw = raff_sheet.crop((32, 20, 96, 94)).resize((22, 22), Image.LANCZOS)
    b_arr = np.array(blossom_raw, dtype=np.uint8)
    # Strip any low-alpha dark shadow bleed and brighten magenta-purple petals
    dark_sh = (b_arr[:, :, 3] < 160) & (b_arr[:, :, 0] < 60) & (b_arr[:, :, 1] < 60) & (b_arr[:, :, 2] < 60)
    b_arr[dark_sh, 3] = 0
    blossom = Image.fromarray(b_arr, mode="RGBA")
    flw_cell = Image.new("RGBA", (58, 58), (0, 0, 0, 0))
    flw_draw = ImageDraw.Draw(flw_cell)
    flw_draw.ellipse([20, 32, 38, 41], fill=(36, 116, 32, 225))
    flw_cell.alpha_composite(blossom, (18, 17))
    flw_draw.ellipse([25, 24, 33, 32], fill=(255, 226, 70, 255), outline=(196, 124, 20, 255))
    flw_draw.ellipse([27, 26, 31, 30], fill=(255, 252, 208, 255))
    atlas.paste(flw_cell, PROP_FLOWER)

    # Row 1 (y=58)
    # 9. Charie fainted lying flat (116x58) — 397800302, 397800401, and revers=1 on Rafflesia in 397800402
    paste_fit(charie_faint_raw, POSE_CHARIE_FAINT[0], POSE_CHARIE_FAINT[1], 116, 58, pad=3)
    # 10. Elbis sword-ready battle pose (116x116)
    paste_fit(elbis_sp.crop((116, 58, 232, 116)), POSE_ELBIS_SWORD[0], POSE_ELBIS_SWORD[1], 116, 116, pad=4)
    # 11. Giant Purple Rafflesia Monster (174x174) from monster3a.cpk/monster_anime_4110070.png
    # Crop main blossom+roots symmetrically and strip semi-transparent ground shadow oval so it blends cleanly
    raff_body = raff_sheet.crop((0, 0, 138, 140))
    rb_arr = np.array(raff_body, dtype=np.uint8)
    sh_mask = (rb_arr[:, :, 3] < 210) & (rb_arr[:, :, 0] < 45) & (rb_arr[:, :, 1] < 45) & (rb_arr[:, :, 2] < 45)
    rb_arr[sh_mask, 3] = 0
    paste_fit(Image.fromarray(rb_arr, mode="RGBA"), MON_RAFFLESIA[0], MON_RAFFLESIA[1], 174, 174, pad=4)
    # 12. Elbis flexing pose (58x58)
    atlas.paste(elbis_sp.crop((0, 116, 58, 174)), POSE_ELBIS_FLEX)

    return _png_bytes(np.array(atlas))


def build_elbis_steps() -> bytes:
    """Keep the original pose atlas intact and pack only the two moving directions."""
    base = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100012400.png")
    swim = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100000440.png")
    sheet = Image.new("RGBA", (232, 116))
    for dest, row in enumerate((0, 2)):
        for col in range(4):
            sheet.paste(_make_shirtless_elbis_cell(base, swim, row, col), (col * 58, dest * 58))
    return _png_bytes(np.array(sheet))


def build_rafflesia() -> bytes:
    """Recover the four front-facing field poses, with Charie on her own layer."""
    from hashlib import file_digest
    import cv2 as cv
    from story_backgrounds.waterfalls import VIDEO, VIDEO_HASH

    path = ROOT / "build" / "out" / "story_reconstruct" / VIDEO
    with path.open("rb") as fp:
        if file_digest(fp, "sha256").hexdigest() != VIDEO_HASH:
            raise ValueError("Wrong 780 video for the Rafflesia field poses")
    cv.setNumThreads(1)
    cap = cv.VideoCapture(str(path), cv.CAP_FFMPEG, [cv.CAP_PROP_N_THREADS, 1])

    def crop(index, shift=0):
        if index is not None:
            if not cap.set(cv.CAP_PROP_POS_FRAMES, index):
                raise ValueError(f"Cannot seek to Rafflesia frame {index}")
        else:
            for _ in range(11):
                if not cap.grab():
                    raise ValueError("Truncated Rafflesia cycle")
        ok, image = cap.read()
        if not ok or image.shape[:2] != (720, 1280):
            raise ValueError(f"Missing Rafflesia frame {index}")
        # x=428 is the left edge of the portrait crop. Map origin (226, 255).
        return image[100+shift:274+shift, 558:732, ::-1].copy()

    try:
        # 991.3 s, before Charie arrives. Only the small flower itself must be
        # replaced using the clear ground after the battle (camera 19 px up).
        clean = crop(991 * 30 + 9)
        samples = [crop(1007 * 30 + 10)] + [crop(None) for _ in range(11)]
        clean[106:155, 63:110] = crop(1034 * 30, 19)[106:155, 63:110]
    finally:
        cap.release()

    # Three readings of each phase. A single median over all twelve frames
    # would erase the moving petals, side leaves and roots.
    poses = np.median(np.array(samples).reshape(3, 4, 174, 174, 3), axis=0).astype(np.uint8)
    # Register both actors to the same world pixels before splitting. The
    # particle reveal is anchored at (429,409) and (487,401), respectively.
    atlas = np.zeros((348, 928, 4), np.uint8)
    y, x = np.ogrid[:260, :260]
    captive = ((x >= 141) & (y < 55)) | ((x >= 173) & (y < 70))
    for i, pose in enumerate(poses):
        changed = (cv.absdiff(pose, clean).max(axis=2) >= 39).astype(np.uint8)
        closed = cv.morphologyEx(changed, cv.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        _, labels, stats, _ = cv.connectedComponentsWithStats(closed)
        mask = (labels == 1 + np.argmax(stats[1:, cv.CC_STAT_AREA])).astype(np.uint8)
        contours, _ = cv.findContours(mask, cv.RETR_CCOMP, cv.CHAIN_APPROX_SIMPLE)
        for hole in contours:
            if cv.contourArea(hole) < 95:
                cv.drawContours(mask, [hole], -1, 1, -1)
        if not 11000 <= np.count_nonzero(mask) <= 14500:
            raise ValueError(f"Unexpected Rafflesia silhouette at phase {i}")
        rgba = np.dstack((pose, cv.GaussianBlur(mask * 255, (3, 3), .64)))
        # 174 source pixels at 640/428 world scale, top left (421,405).
        frame = np.array(Image.fromarray(rgba).resize((260, 260), Image.Resampling.BILINEAR))
        if i == 0:
            actor = atlas[236:, :174]
            actor[:] = frame[:112, 66:240]
            actor[~captive[:112, 66:240]] = 0
        frame[captive] = 0
        atlas[:232, i*232:(i+1)*232] = frame[4:236, 8:240]
    return _png_bytes(atlas)


def build_custom_assets() -> dict[str, bytes]:
    from story_backgrounds.native_711 import read_cpk

    return {
        FN_ALDORE: read_cpk(JP_PACK / "402110301.cpk")["npc200100401.png"],
        FN_TITLE: render_title_780_ko_bytes("교차하는 운명"),
        FN_POSE: build_pose_atlas_bytes(),
        FN_RAFF: build_rafflesia(),
        FN_STEP: build_elbis_steps(),
        FN_CHARIE: extract_cpk_files(JP_PACK / "unit5.cpk", {"unit_anime_100011103.png"})["unit_anime_100011103.png"],
    }


# ---------------------------------------------------------------------------
# Multi-chunk document merger (for 397800103 sm02->sm03 & uniform packing)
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

    ev_text = ("\r\n".join(all_lines) + "\r\n").encode("utf-8") if all_lines else b"\r\n"
    # NPC-only dialogue resolves names from the map. As in 111020111.cpk,
    # emit zero bytes here. A CRLF-only row can abort a scene on re-entry.
    ev_teller = tel_bytes if tellers else b""

    enable_walk_cycles(merged_maps, extra_resources, set(), npc_ids=(NPC_NICHOL,))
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
# 1. Scene 397800101 — 수수께끼를 쫓아서 (sm00, 29 dlgs, BGM 400302->400304->400302, event_title)
# ---------------------------------------------------------------------------

def build_397800101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_TITLE}, {"id": 2, "name": FN_ALDORE}]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (544, 794)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("elbis", 200001, NPC_ELBIS, _p58(286, 646), "right", visible=True),
            _npc("merald", 200002, NPC_MERALD, _p58(169, 704), "right", visible=True),
            _npc("lexa", 200003, NPC_LEXA, _p58(372, 704), "right", visible=True),
            _npc("sold_l", 200004, NPC_ALDORE, _p58(471, 208), "down", visible=False),
            _npc("sold_r", 200005, NPC_ALDORE, _p58(617, 208), "down", visible=False),
            _obj("sold_dn1", 200006, 2, _p58(650, 560), (58, 58), POSE_ALDORE_DN, visible=False, revers=1),
            _obj("sold_dn2", 200007, 2, _p58(475, 675), (58, 58), POSE_ALDORE_DN, visible=False, revers=0),
            _obj("aim", 200008, 2, _p58(604, 471), (58, 58), (58, 58), visible=False),
        ],
        "steps": [
            # EN 0.40–3.60 s: Lexa leads from the west, Merald trails behind.
            {"parallel": [
                {"move": "elbis", "to_pos": _p58(544, 646), "speed": 18},
                {"move": "merald", "to_pos": _p58(486, 704), "speed": 18},
                {"move": "lexa", "to_pos": _p58(602, 704), "speed": 18},
            ]},
            {"parallel": [
                {"dir": "elbis", "facing": "up"},
                {"dir": "lexa", "facing": "down"},
                {"dir": "merald", "facing": "down"},
            ]},
            {"wait": 44},
            # EN 7.4 s: Elbis turns toward his companions before the first line.
            {"dir": "elbis", "facing": "down", "sync": True},
            {"dir": "lexa", "facing": "left", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 10},
            {"dir": "merald", "facing": "up", "sync": True},
            {"dir": "lexa", "facing": "up", "sync": True},
            _say(dm, "210002"),
            {"wait": 10},
            {"dir": "merald", "facing": "right", "sync": True},
            {"dir": "lexa", "facing": "left", "sync": True},
            _say(dm, "210003"),
            {"wait": 10},
            {"dir": "lexa", "facing": "up", "sync": True},
            _say(dm, "210004"),
            {"wait": 10},
            {"dir": "lexa", "facing": "left", "sync": True},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            {"dir": "merald", "facing": "up", "sync": True},
            {"dir": "lexa", "facing": "up", "sync": True},
            _say(dm, "210008"),
            # Elbis walks off north into the bushes
            {"dir": "elbis", "facing": "up", "sync": True},
            {"move": "elbis", "to_pos": _p58(544, 208), "speed": 26},
            {"hide": "elbis", "sync": True},
            {"wait": 12},
            _say(dm, "210009"),
            {"wait": 10},
            {"dir": "merald", "facing": "right", "sync": True},
            {"dir": "lexa", "facing": "left", "sync": True},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            # EN 88.6s: his call comes from off screen.
            _say(dm, "210013"),
            # Elbis returns from north bringing 2 Aldore soldiers right behind him
            {"wait": 14},
            {"show": "elbis", "sync": True},
            {"show": "sold_l", "sync": True},
            {"show": "sold_r", "sync": True},
            {"parallel": [
                {"move": "elbis", "to_pos": _p58(544, 471), "speed": 22},
                {"move": "sold_l", "to_pos": _p58(471, 398), "speed": 18},
                {"move": "sold_r", "to_pos": _p58(617, 398), "speed": 18},
            ]},
            {"parallel": [
                {"dir": "lexa", "facing": "up"},
                {"dir": "merald", "facing": "up"},
            ]},
            {"dir": "elbis", "facing": "down", "sync": True},
            _say(dm, "210014"),
            {"wait": 10},
            {"dir": "elbis", "facing": "up", "sync": True},
            {"parallel": [
                {"move": "sold_l", "to_pos": _p58(471, 413), "speed": 12},
                {"move": "sold_r", "to_pos": _p58(617, 413), "speed": 12},
            ]},
            _say(dm, "210015"),
            {"dir": "sold_l", "facing": "right", "sync": True},
            {"dir": "sold_r", "facing": "left", "sync": True},
            _say(dm, "210016"),
            {"move": "sold_r", "to_pos": _p58(617, 471), "speed": 18},
            {"dir": "sold_l", "facing": "down", "sync": True},
            {"dir": "sold_r", "facing": "left", "sync": True},
            {"dir": "elbis", "facing": "right", "sync": True},
            {"bgm_fadeout": 60},
            _say(dm, "210017"),
            # One soldier aims at Elbis. The other walks around his left side.
            {"se": 101},
            {"parallel": [{"hide": "sold_r"}, {"show": "aim"}]},
            {"move": "sold_l", "to_pos": _p58(471, 586), "speed": 14},
            {"se": 101},
            {"move": "sold_l", "to_pos": _p58(544, 586), "speed": 24},
            {"dir": "sold_l", "facing": "down", "sync": True},
            {"bgm": BGM_TOWER1, "fade": 15},
            _say(dm, "210018"),
            _say(dm, "210019"),
            {"wait": 10},
            {"move": "lexa", "to_pos": _p58(602, 675), "speed": 14},
            {"dir": "elbis", "facing": "down", "sync": True},
            _say(dm, "210020"),
            {"wait": 10},
            {"dir": "elbis", "facing": "right", "sync": True},
            _say(dm, "210021"),
            {"wait": 10},
            _say(dm, "210022"),
            {"wait": 10},
            _say(dm, "210023"),
            {"wait": 10},
            _say(dm, "210024"),
            # Battle transition fade out & back in with soldiers knocked out on ground
            {"bgm_fadeout": 60},
            {"letterbox": False},
            # EN 146.80..148.03: four blows run across the transition.
            {"parallel": [
                {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 10},
                {"wait": 20}, {"se": 7},
                {"wait": 28}, {"se": 1},
                {"wait": 30}, {"se": 7},
                {"wait": 15}, {"se": 7},
            ]},
            {"hide": "sold_l", "sync": True},
            {"hide": "aim", "sync": True},
            {"show": "sold_dn1", "sync": True},
            {"show": "sold_dn2", "sync": True},
            {"teleport": "elbis", "to_pos": _p58(587, 529)},
            {"teleport": "lexa", "to_pos": _p58(558, 645)},
            {"teleport": "merald", "to_pos": _p58(486, 704)},
            {"dir": "elbis", "facing": "right"},
            {"dir": "lexa", "facing": "left"},
            {"dir": "merald", "facing": "up"},
            {"sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 20},
            {"letterbox": True},
            _say(dm, "210025"),
            {"wait": 10},
            {"bgm": BGM_FOREST1, "fade": 20},
            {"dir": "elbis", "facing": "down", "sync": True},
            _say(dm, "210026"),
            {"wait": 10},
            # EN 161.2 s: Lexa looks up when she replies, not when Elbis speaks.
            {"dir": "lexa", "facing": "up", "sync": True},
            _say(dm, "210027"),
            {"wait": 10},
            {"dir": "lexa", "facing": "down", "sync": True},
            _say(dm, "210028"),
            {"wait": 10},
            {"dir": "lexa", "facing": "left", "sync": True},
            _say(dm, "210029"),
            # EN 177.7–183 s: leave south in staggered order, clear of the guards.
            {"letterbox": False},
            {"parallel": [
                {"move": "lexa", "to_pos": _p58(558, 1410), "speed": 26},
                {"wait": 28},
                {"move": "elbis", "to_pos": _p58(587, 1410), "speed": 26},
                {"wait": 30},
                {"move": "merald", "to_pos": _p58(486, 1410), "speed": 26},
                # The title starts to glow once everyone is below the banner.
                {"wait": 144},
                {"event_title": FN_TITLE, "frames": 150},
            ]},
            {"hide": "elbis", "sync": True},
            {"hide": "lexa", "sync": True},
            {"hide": "merald", "sync": True},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_TITLE: assets[FN_TITLE], FN_ALDORE: assets[FN_ALDORE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 2. Scene 397800102 — 잡을 수 있으면 잡아 봐 (sm01, 9 dlgs, BGM 400304)
# ---------------------------------------------------------------------------

def build_397800102(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (13, 15),
        "start_dir": "right",
        "camera": {"pos": (780, 904)},
        "bgm": BGM_TOWER1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("elbis", 200001, NPC_ELBIS, _p58(430, 693), "right", visible=True),
            _npc("lexa", 200002, NPC_LEXA, _p58(400, 780), "right", visible=True),
            _npc("merald", 200003, NPC_MERALD, _p58(360, 722), "right", visible=True),
            _npc("sold1", 200004, NPC_ALDORE, _p58(360, 632), "right", visible=False),
            _npc("sold2", 200005, NPC_ALDORE, _p58(380, 692), "right", visible=False),
            _npc("sold3", 200006, NPC_ALDORE, _p58(360, 752), "right", visible=False),
        ],
        "steps": [
            # Trio runs in from left canyon bend
            {"parallel": [
                {"move": "elbis", "to_pos": _p58(798, 693), "speed": 30},
                {"move": "lexa", "to_pos": _p58(778, 780), "speed": 28},
                {"move": "merald", "to_pos": _p58(720, 722), "speed": 28},
            ]},
            {"parallel": [
                {"dir": "elbis", "facing": "down"},
                {"dir": "lexa", "facing": "up"},
                {"dir": "merald", "facing": "right"},
            ]},
            {"wait": 12},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 10},
            {"dir": "elbis", "facing": "left", "sync": True},
            _say(dm, "210002"),
            {"wait": 10},
            # EN 206..214: Merald steps beside Lexa, then both look up at Elbis.
            {"dir": "elbis", "facing": "down"},
            {"move": "merald", "to_pos": _p58(720, 780), "speed": 16},
            {"dir": "merald", "facing": "right"},
            {"dir": "lexa", "facing": "left", "sync": True},
            _say(dm, "210003"),
            {"wait": 10},
            {"dir": "merald", "facing": "up"},
            {"dir": "lexa", "facing": "up", "sync": True},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            # Lexa & Merald run off south while Elbis stays to lure the pursuers
            {"parallel": [
                {"move": "lexa", "to_pos": _p58(778, 1560), "speed": 36},
                {"move": "merald", "to_pos": _p58(720, 1560), "speed": 36},
            ]},
            {"hide": "lexa", "sync": True},
            {"hide": "merald", "sync": True},
            {"dir": "elbis", "facing": "down", "sync": True},
            {"wait": 14},
            # 3 Pursuing Aldore soldiers rush in from left
            {"show": "sold1", "sync": True},
            {"show": "sold2", "sync": True},
            {"show": "sold3", "sync": True},
            {"parallel": [
                {"move": "sold1", "to_pos": _p58(572, 632), "speed": 30},
                {"move": "sold2", "to_pos": _p58(632, 692), "speed": 30},
                {"move": "sold3", "to_pos": _p58(572, 752), "speed": 30},
            ]},
            {"dir": "elbis", "facing": "left", "sync": True},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            # Elbis backs up right, taunts, and sprints off east
            {"move": "elbis", "to_pos": _p58(858, 693), "speed": 18, "face_dir": 0},
            {"dir": "elbis", "facing": "left", "sync": True},
            _say(dm, "210008"),
            {"wait": 8},
            {"move": "elbis", "to_pos": _p58(1200, 693), "speed": 42},
            {"hide": "elbis", "sync": True},
            _say(dm, "210009"),
            {"parallel": [
                {"move": "sold1", "to_pos": _p58(1200, 632), "speed": 38},
                {"move": "sold2", "to_pos": _p58(1200, 692), "speed": 38},
                {"move": "sold3", "to_pos": _p58(1200, 752), "speed": 38},
            ]},
            {"wait": 12},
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
# 3. Scene 397800103 — 시들지 않는 남자 (sm02->sm03, 13 dlgs, BGM 400317->silence->400315)
# ---------------------------------------------------------------------------

def build_397800103(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm02 canyon cliff overlook ledge (dlgs 210001..210010)
    spec_a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (544, 794)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("elbis", 200001, NPC_ELBIS, _p58(544, 160), "down", visible=True),
            _npc("sold1", 200002, NPC_ALDORE, _p58(485, 160), "down", visible=False),
            _npc("sold2", 200003, NPC_ALDORE, _p58(544, 140), "down", visible=False),
            _npc("sold3", 200004, NPC_ALDORE, _p58(603, 160), "down", visible=False),
        ],
        "steps": [
            # At the edge Elbis looks down until he answers the soldiers.
            {"move": "elbis", "to_pos": _p58(544, 676), "speed": 32},
            {"wait": 12},
            {"show": "sold1", "sync": True},
            {"show": "sold2", "sync": True},
            {"show": "sold3", "sync": True},
            {"parallel": [
                {"move": "sold1", "to_pos": _p58(485, 500), "speed": 26},
                {"move": "sold2", "to_pos": _p58(544, 465), "speed": 26},
                {"move": "sold3", "to_pos": _p58(603, 500), "speed": 26},
            ]},
            {"wait": 12},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            {"dir": "elbis", "facing": "up", "sync": True},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            {"move": "elbis", "to_pos": _p58(544, 618), "speed": 18},
            {"dir": "elbis", "facing": "down", "sync": True},
            _say(dm, "210005"),
            {"wait": 10},
            # EN 291..294: the guards react as Elbis clears the ledge.
            {"bgm_fadeout": 60},
            {"parallel": [
                {"se": 379},
                {"move": "elbis", "to_pos": _p58(544, 1460), "speed": 52},
                _say(dm, "210006"),
                {"wait": 38},
                {"emote": "sold1", "kind": "exclamation", "frames": 94, "offset_x": 0, "offset_y": -10},
                {"emote": "sold2", "kind": "exclamation", "frames": 94, "offset_x": 0, "offset_y": -10},
                {"emote": "sold3", "kind": "exclamation", "frames": 94, "offset_x": 0, "offset_y": -10},
            ]},
            {"hide": "elbis", "sync": True},
            # Soldiers step cautiously toward cliff edge peering down in silence
            {"parallel": [
                {"move": "sold1", "to_pos": _p58(485, 587), "speed": 14},
                {"wait": 14},
                {"move": "sold2", "to_pos": _p58(544, 527), "speed": 14},
                {"move": "sold3", "to_pos": _p58(603, 618), "speed": 18},
            ]},
            {"wait": 12},
            _say(dm, "210007"),
            {"wait": 10},
            {"move": "sold3", "to_pos": _p58(603, 558), "speed": 14},
            {"dir": "sold3", "facing": "down", "sync": True},
            _say(dm, "210008"),
            {"wait": 10},
            {"dir": "sold3", "facing": "left", "sync": True},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 12},
            {"letterbox": False},
            {"parallel": [
                {"move": "sold1", "to_pos": _p58(485, 160), "speed": 26},
                {"move": "sold2", "to_pos": _p58(544, 160), "speed": 26},
                {"move": "sold3", "to_pos": _p58(603, 160), "speed": 26},
            ]},
            {"hide": "sold1", "sync": True},
            {"hide": "sold2", "sync": True},
            {"hide": "sold3", "sync": True},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
            _move_map_cmd(3, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm03 vertical cliff drop (world=1102x1914, nonblack_y=[232..1641], dlgs 210011..210013)
    spec_b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (544, 800)},
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            dict(_obj("elbis_fall", 200011, 1, _p58(544, 690), (58, 58), POSE_ELBIS_FALL1,
                      visible=True), anime_setting=1, anime_pattern=2, anime_frame=8),
        ],
        "steps": [
            # EN 330.6..333.7: the gale precedes the score on the looping cliff.
            {"system_se": 61},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            {"wait": 36},
            {"bgm": BGM_MOUNTAINS1, "fade": 20},
            {"letterbox": True},
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            {"letterbox": False},
            {"se": 379},
            {"move": "elbis_fall", "to_pos": _p58(544, 1530), "speed": 72,
             "face_dir": 0, "animate": False},
            {"hide": "elbis_fall", "sync": True},
            {"wait": 18},
            {"raw_cmd": {"op": "se_fadeout", "frames": 60}},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_a, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_b, "director_eid": 200001, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 4. Scene 397800201 — 교차하는 운명 I (sm04, 15 dlgs, BGM 400302)
# ---------------------------------------------------------------------------

def build_397800201(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    # Both clearings are present on the approved 826x2106 plate at (232,80).
    # Match EN 363, 377 and 405 s and keep the northern and southern parties apart.
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (10, 28),
        "start_dir": "up",
        "camera": {"pos": (736, 1638)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("lexa", 200001, NPC_LEXA, _p58(760, 1532), "left", visible=True),
            _npc("merald", 200002, NPC_MERALD, _p58(835, 1570), "left", visible=True),
            _npc("galas", 200003, NPC_GALAS, _p58(552, 432), "down", visible=True),
            _npc("sold_c", 200004, NPC_ALDORE, _p58(552, 516), "up", visible=True),
            _npc("sold1", 200005, NPC_ALDORE, _p58(465, 572), "up", visible=True),
            _npc("sold2", 200006, NPC_ALDORE, _p58(523, 572), "up", visible=True),
            _npc("sold3", 200007, NPC_ALDORE, _p58(581, 572), "up", visible=True),
            _npc("sold4", 200008, NPC_ALDORE, _p58(639, 572), "up", visible=True),
            _npc("duke", 200009, NPC_DUKE, _p58(140, 1360), "right", visible=False),
        ],
        "steps": [
            # Lexa & Merald walk left into the dark forest clearing while camera pans left
            {"parallel": [
                {"camera": {"to_pos": (552, 1638), "speed": 18}},
                {"move": "lexa", "to_pos": _p58(552, 1532), "speed": 22},
                {"move": "merald", "to_pos": _p58(638, 1570), "speed": 22},
            ]},
            {"parallel": [
                {"dir": "lexa", "facing": "up"},
                {"dir": "merald", "facing": "up"},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            # Lexa & Merald creep up to the treeline; camera pans UP to Galas & 5 soldiers
            {"parallel": [
                {"move": "lexa", "to_pos": _p58(552, 1340), "speed": 16},
                {"move": "merald", "to_pos": _p58(612, 1340), "speed": 16},
                {"camera": {"to_pos": (552, 638), "speed": 27}},
            ]},
            {"wait": 14},
            # Galas paces angrily in front of the 5 Aldore soldiers
            {"move": "galas", "to_pos": _p58(597, 432), "speed": 18},
            {"dir": "galas", "facing": "right", "sync": True},
            _say(dm, "210003"),
            {"wait": 10},
            {"move": "galas", "to_pos": _p58(552, 432), "speed": 18},
            {"dir": "galas", "facing": "down", "sync": True},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            # Camera pans BACK DOWN to Lexa & Merald
            {"wait": 12},
            {"camera": {"to_pos": (552, 1516), "speed": 42}},
            # EN 405..423s: both look north until Duke speaks from the bushes.
            {"dir": "lexa", "facing": "up", "sync": False},
            {"dir": "merald", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            # Duke steps out from the left bushes
            {"wait": 12},
            {"show": "duke", "sync": True},
            {"move": "duke", "to_pos": _p58(462, 1360), "speed": 24},
            {"dir": "duke", "facing": "up", "sync": True},
            _say(dm, "210011"),
            {"parallel": [
                {"dir": "lexa", "facing": "left"},
                {"dir": "merald", "facing": "left"},
            ]},
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 10},
            {"dir": "duke", "facing": "right", "sync": True},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            # Duke leads Lexa & Merald south out of the clearing
            {"letterbox": False},
            {"parallel": [
                {"move": "duke", "to_pos": _p58(462, 1710), "speed": 24},
                {"move": "lexa", "to_pos": _p58(539, 1710), "speed": 22},
                {"move": "merald", "to_pos": _p58(604, 1710), "speed": 22},
            ]},
            {"wait": 14},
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
# 5. Scene 397800202 — 당신도 충분히 엉망진창이야 (sm05, 28 dlgs, BGM 400302->400304)
# ---------------------------------------------------------------------------

def build_397800202(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    # The witnesses remain at the eastern clearing. Follow the shout before
    # line 8, then move to the upper tree while the dialogue panel is up.
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (18, 24),
        "start_dir": "left",
        "camera": {"pos": (1052, 1302)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("duke", 200001, NPC_DUKE, _p58(1220, 1360), "left", visible=True),
            _npc("lexa", 200002, NPC_LEXA, _p58(1290, 1320), "left", visible=True),
            _npc("merald", 200003, NPC_MERALD, _p58(1270, 1420), "left", visible=True),
            # EN 499.5..502s: the whole group shifts down together as the
            # camera settles. The boy and his grandmother hold their ground.
            _npc("sold1", 200004, NPC_ALDORE, _p58(524, 579), "down", visible=True),
            _npc("sold2", 200005, NPC_ALDORE, _p58(612, 579), "down", visible=True),
            _npc("boy", 200006, NPC_YOUTH, _p58(524, 818), "up", visible=True),
            _npc("grandma", 200007, NPC_GRANDMA, _p58(582, 875), "up", visible=True),
            _obj("sold1_ready", 200008, 1, _p58(524, 643), (58, 58), (0, 58), visible=False),
        ],
        "steps": [
            # Duke, Lexa, Merald arrive at the right clearing
            {"parallel": [
                {"move": "duke", "to_pos": _p58(966, 1208), "speed": 24},
                {"move": "lexa", "to_pos": _p58(1140, 1175), "speed": 24},
                {"move": "merald", "to_pos": _p58(1055, 1325), "speed": 24},
            ]},
            {"parallel": [
                {"dir": "duke", "facing": "right"},
                {"dir": "lexa", "facing": "left"},
                {"dir": "merald", "facing": "up"},
            ]},
            {"wait": 12},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 10},
            {"dir": "duke", "facing": "down", "sync": True},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 10},
            {"dir": "duke", "facing": "right", "sync": True},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            # Distant shout -> BGM shifts to 400304 -> camera pans LEFT-UP to boy, grandma & 2 soldiers
            {"bgm_fadeout": 60},
            _say(dm, "210007"),
            {"parallel": [
                {"dir": "duke", "facing": "left"},
                {"dir": "lexa", "facing": "left"},
                {"dir": "merald", "facing": "left"},
            ]},
            {"camera": {"to_pos": (552, 890), "speed": 32}},
            {"bgm": BGM_TOWER1, "fade": 15},
            _say(dm, "210008"),
            # The first guard advances alone. The two villagers step north
            # in turn, before the second guard joins his partner.
            # EN 502.9..519: he keeps the ready pose as the others approach.
            {"system_se": 4},
            {"move": "sold1", "to_pos": _p58(524, 643), "speed": 18},
            {"parallel": [{"hide": "sold1"}, {"show": "sold1_ready"}]},
            _say(dm, "210009"),
            {"move": "boy", "to_pos": _p58(524, 789), "speed": 12},
            _say(dm, "210010"),
            {"move": "grandma", "to_pos": _p58(582, 817), "speed": 16},
            {"dir": "grandma", "facing": "left"},
            {"wait": 28},
            {"dir": "grandma", "facing": "up"},
            _say(dm, "210011"),
            {"move": "sold2", "to_pos": _p58(612, 643), "speed": 18},
            _say(dm, "210012"),
            # Camera pans BACK RIGHT-DOWN to Duke, Lexa, Merald
            {"camera": {"to_pos": (1052, 1302), "speed": 30}},
            {"move": "lexa", "to_pos": _p58(1055, 1175), "speed": 20},
            {"dir": "merald", "facing": "up", "sync": False},
            {"dir": "lexa", "facing": "left", "sync": True},
            _say(dm, "210013"),
            {"wait": 10},
            # EN 525..526s: Merald takes one step towards Lexa as Duke turns.
            {"parallel": [
                {"dir": "duke", "facing": "right"},
                {"move": "merald", "to_pos": _p58(1055, 1268), "speed": 16},
            ]},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            {"dir": "lexa", "facing": "down", "sync": True},
            _say(dm, "210016"),
            {"emote": "merald", "kind": "gloom", "frames": 56, "offset_y": -10},
            _say(dm, "210017"),
            {"wait": 10},
            # The upper canopy comes into view while Lexa points it out.
            {"parallel": [
                {"dir": "duke", "facing": "up"},
                {"dir": "lexa", "facing": "up"},
                {"dir": "merald", "facing": "up"},
                {"camera": {"to_pos": (1052, 666), "speed": 26}},
            ]},
            {"wait": 12},
            _say(dm, "210018"),
            {"wait": 12},
            _say(dm, "210019"),
            {"wait": 16},
            # Camera pans BACK DOWN to Duke, Lexa, Merald
            {"camera": {"to_pos": (1052, 1302), "speed": 26}},
            {"wait": 10},
            {"dir": "lexa", "facing": "down", "sync": True},
            _say(dm, "210020"),
            {"wait": 10},
            {"dir": "duke", "facing": "right", "sync": True},
            _say(dm, "210021"),
            {"wait": 10},
            _say(dm, "210022"),
            {"wait": 10},
            _say(dm, "210023"),
            {"emote": "lexa", "kind": "note", "frames": 66, "offset_y": -10},
            _say(dm, "210024"),
            {"wait": 10},
            {"dir": "lexa", "facing": "left", "sync": False},
            {"dir": "merald", "facing": "left", "sync": True},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            {"wait": 10},
            _say(dm, "210027"),
            {"wait": 10},
            {"dir": "lexa", "facing": "down", "sync": False},
            {"dir": "merald", "facing": "up", "sync": True},
            _say(dm, "210028"),
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [{"id": 1, "name": FN_ALDORE}],
        {FN_ALDORE: assets[FN_ALDORE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 6. Scene 397800203 — 쓰러뜨리는 여자 (sm06, 14 dlgs, BGM 400304->400302)
# ---------------------------------------------------------------------------

def build_397800203(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    # The log, guards and first shot share an 88px northward registration.
    # The final camera is still at the device's lower stop, y=998.
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (544, 592)},
        "bgm": BGM_TOWER1,
        "bgm_fade": 15,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("sold1", 200001, NPC_ALDORE, _p58(485, 362), "down", visible=True),
            _npc("sold2", 200002, NPC_ALDORE, _p58(600, 362), "down", visible=True),
            _npc("boy", 200003, NPC_YOUTH, _p58(515, 801), "up", visible=True),
            _npc("grandma", 200004, NPC_GRANDMA, _p58(545, 830), "up", visible=True),
            # Start below the initial shot so the pan reveals the party without a pop.
            _npc("duke", 200005, NPC_DUKE, _p58(457, 1380), "up", visible=True),
            _npc("merald", 200006, NPC_MERALD, _p58(545, 1390), "up", visible=True),
            _npc("lexa", 200007, NPC_LEXA, _p58(632, 1380), "up", visible=True),
        ],
        "steps": [
            {"letterbox": True},
            {"wait": 10},
            # EN 608.09 / 610.41: the trunk lands offscreen before the guards speak.
            {"se": 50},
            {"parallel": [
                {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
                {"wait": 139},
                {"se": 344},
            ]},
            {"wait": 28},
            {"dir": "sold1", "facing": "right", "sync": True},
            _say(dm, "210001"),
            {"wait": 10},
            {"dir": "sold2", "facing": "left", "sync": True},
            _say(dm, "210002"),
            # Leave the soldiers in place until the camera passes the trunk.
            {"dir": "sold1", "facing": "down"},
            {"dir": "sold2", "facing": "down", "sync": True},
            {"bgm_fadeout": 60},
            # EN 619..623s: the pan alone reveals the two stationary villagers.
            {"camera": {"to_pos": (544, 998), "speed": 18}},
            {"bgm": BGM_FOREST1, "fade": 20},
            {"hide": "sold1"},
            {"hide": "sold2"},
            {"dir": "boy", "facing": "down"},
            {"dir": "grandma", "facing": "down", "sync": True},
            {"parallel": [
                {"move": "duke", "to_pos": _p58(457, 946), "speed": 22},
                {"move": "merald", "to_pos": _p58(545, 1034), "speed": 22},
                {"move": "lexa", "to_pos": _p58(632, 975), "speed": 22},
                {"wait": 46},
                _say(dm, "210003"),
            ]},
            # The boy steps out first. His grandmother follows after Duke speaks.
            {"move": "boy", "to_pos": _p58(486, 859), "speed": 15},
            {"dir": "boy", "facing": "down", "sync": True},
            _say(dm, "210004"),
            {"wait": 10},
            {"dir": "duke", "facing": "right", "sync": True},
            _say(dm, "210005"),
            {"move": "grandma", "to_pos": _p58(545, 859), "speed": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            {"dir": "lexa", "facing": "left", "sync": True},
            _say(dm, "210008"),
            {"wait": 10},
            {"dir": "merald", "facing": "left", "sync": True},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            # EN 657..665: Duke steps forward and faces Merald to answer.
            {"move": "duke", "to_pos": _p58(457, 1004), "speed": 15},
            {"dir": "duke", "facing": "right", "sync": True},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 10},
            {"dir": "duke", "facing": "up", "sync": True},
            _say(dm, "210013"),
            {"wait": 10},
            {"dir": "duke", "facing": "left", "sync": True},
            _say(dm, "210014"),
            # Group walks off west/south toward Dragon's Village (keep letterbox up through fade out)
            {"parallel": [
                {"move": "duke", "to_pos": _p58(230, 1004), "speed": 22},
                {"move": "boy", "to_pos": _p58(260, 859), "speed": 20},
                {"move": "grandma", "to_pos": _p58(310, 859), "speed": 20},
                {"move": "merald", "to_pos": _p58(340, 1034), "speed": 20},
                {"move": "lexa", "to_pos": _p58(410, 975), "speed": 20},
            ]},
            {"wait": 10},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
            {"letterbox": False},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# 7. Scene 397800301 — 용린의 꽃 (sm07 Dragon's Village interior, 12 dlgs, BGM 400308)
# ---------------------------------------------------------------------------

def build_397800301(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    # sm07 world=1972x2204 (from 550220100.cpk sm16), cam_world=(665.4, 849.3) -> ctr=(985, 1417)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (17, 24),
        "start_dir": "down",
        "camera": {"pos": (985, 1414)},
        "bgm": BGM_WAY1,
        "bgm_fade": 20,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("olif", 200001, NPC_OLIF, _p58(985, 1218), "down", visible=True),
            _npc("charie", 200002, NPC_CHARIE, _p58(985, 1335), "up", visible=True),
        ],
        "steps": [
            {"letterbox": True},
            {"wait": 10},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            {"wait": 14},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            {"move": "olif", "to_pos": _p58(985, 1247), "speed": 14},
            _say(dm, "210003"),
            {"wait": 10},
            {"dir": "charie", "facing": "down", "sync": True},
            _say(dm, "210004"),
            {"wait": 10},
            {"dir": "charie", "facing": "up", "sync": True},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            {"move": "charie", "to_pos": _p58(985, 1306), "speed": 14},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            # EN 744s: Charie turns back from the exit before saying goodbye.
            {"move": "charie", "to_pos": _p58(985, 1422), "speed": 22},
            {"wait": 8},
            {"dir": "charie", "facing": "up", "sync": True},
            _say(dm, "210010"),
            {"move": "olif", "to_pos": _p58(985, 1276), "speed": 14},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            # EN 753.5..756: exit west along the lower aisle.
            {"dir": "charie", "facing": "left", "sync": True},
            {"move": "charie", "to_pos": _p58(584, 1422), "speed": 26},
            {"hide": "charie", "sync": True},
            {"wait": 16},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
            {"letterbox": False},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# 8. Scene 397800302 — 교차하는 운명 II (sm08, 13 dlgs, BGM 400308)
# ---------------------------------------------------------------------------

def build_397800302(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_STEP}]
    # The extended sm08 keeps the start at y=1078 without a clamped first pan.
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 17),
        "start_dir": "up",
        "camera": {"pos": (562, 1078)},
        "bgm": BGM_WAY1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("charie", 200001, NPC_CHARIE, _p58(535, 1020), "up", visible=True),
            _obj("charie_faint", 200002, 1, _p116x58(515, 705), (116, 58), POSE_CHARIE_FAINT, visible=False),
            dict(_obj("elbis_dn", 200003, 2, _p58(645, 488), image_xy=(0, 0), visible=False),
                 anime_pattern=4, anime_frame=10),
            dict(_obj("elbis_lt", 200004, 2, _p58(645, 705), image_xy=(0, 58), visible=False),
                 anime_pattern=4, anime_frame=5),
            _npc("nichol", 200005, NPC_NICHOL, _p64(538, 1540), "up", size=(64, 64), visible=False),
            # Hidden NPC anchor for <name_npc=100012400> (Elbis uses shirtless _obj sprites here)
            _npc("elbis_ref", 200006, NPC_ELBIS, _p58(645, 705), "down", visible=False),
        ],
        "steps": [
            # Charie walks up to the grassy cliff clearing
            {"move": "charie", "to_pos": _p58(535, 825), "speed": 20},
            {"wait": 10},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            # EN 768..776: she takes a step, then reacts to the voice overhead.
            {"move": "charie", "to_pos": _p58(535, 767), "speed": 17},
            {"parallel": [
                {"emote": "charie", "kind": "exclamation", "frames": 75, "offset_x": 0, "offset_y": -10},
                _say(dm, "210003"),
                # EN 769.0 / 771.0: fall and splash precede the visible spray.
                {"wait": 62}, {"se": 440},
                {"wait": 115}, {"se": 43},
            ]},
            {"wait": 10},
            _say(dm, "210004"),
            {"parallel": [
                {"camera": {"to_pos": (562, 794), "speed": 26}},
                {"move": "charie", "to_pos": _p58(535, 705), "speed": 24},
            ]},
            {"dir": "charie", "facing": "up", "sync": True},
            # EN 13:00.4. The spray rises first. Elbis emerges from the water.
            {"wait": 68},
            {"se": 43},
            _local_effect(2801, "bm_2004_water1.bmb", 645, 526, 80),
            {"wait": 36},
            {"show": "elbis_dn", "sync": True},
            {"se": 110},
            {"move": "elbis_dn", "to_pos": _p58(645, 438), "speed": 19, "face_dir": 0, "animate": False},
            # Let the last foam dissipate before removing the effect handle.
            {"raw_cmd": {"op": "stop_bishamon", "effect_id": 2801}},
            {"move": "elbis_dn", "to_pos": _p58(645, 705), "speed": 27, "face_dir": 0},
            {"dir": "charie", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            {"wait": 10},
            # Elbis notices Charie & turns left
            {"swap_pose": ("elbis_dn", "elbis_lt")},
            _say(dm, "210007"),
            {"move": "charie", "to_pos": _p58(506, 705), "speed": 10},
            {"dir": "charie", "facing": "right", "sync": True},
            _say(dm, "210008"),
            {"wait": 10},
            # Charie screams & faints flat on the grass!
            _say(dm, "210009"),
            {"se": 101},
            {"swap_pose": ("charie", "charie_faint")},
            {"wait": 10},
            _say(dm, "210010"),
            # EN 810..812: he reaches her feet and turns to the voice below.
            {"move": "elbis_lt", "to_pos": _p58(575, 705), "speed": 16, "face_dir": 0},
            {"teleport": "elbis_dn", "to_pos": _p58(575, 705)},
            {"swap_pose": ("elbis_lt", "elbis_dn")},
            _say(dm, "210011"),
            {"show": "nichol", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (562, 882), "speed": 16}},
                {"move": "nichol", "to_pos": _p64(538, 796), "speed": 48},
            ]},
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_STEP: assets[FN_STEP]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 9. Scene 397800401 — 수수께끼의 수완가 (sm08, 27 dlgs, BGM 400305)
# ---------------------------------------------------------------------------

def build_397800401(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_CHARIE}]
    # sm08 world=1160x1566, cam=(548, 882) -> tl=(228, 314), ZERO black strips
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 15),
        "start_dir": "up",
        "camera": {"pos": (548, 882)},
        "bgm": BGM_GRASS1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _obj("elbis_bare", 200001, 1, _p58(575, 675), (58, 58), POSE_ELBIS_BARE_DN, visible=True),
            _obj("charie_faint", 200002, 1, _p116x58(515, 705), (116, 58), POSE_CHARIE_FAINT, visible=True),
            _npc("nichol", 200003, NPC_NICHOL, _p64(560, 815), "up", size=(64, 64), visible=True),
            _npc("elbis_clothed", 200004, NPC_ELBIS, _p58(693, 640), "up", visible=False),
            _npc("charie_up", 200005, NPC_CHARIE, _p58(519, 700), "right", visible=False),
            _obj("charie_sitting", 200006, 2, _p58(519, 700), (58, 58), (168, 1090), visible=False, revers=1),
        ],
        "steps": [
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
            {"dir": "nichol", "facing": "right", "sync": True},
            _say(dm, "210008"),
            {"wait": 10},
            {"dir": "nichol", "facing": "up", "sync": True},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            # EN 890..895s: after the cut, Charie is still lying on the bank.
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 12},
            {"hide": "elbis_bare", "sync": True},
            {"show": "elbis_clothed", "sync": True},
            {"teleport": "nichol", "to_pos": _p64(610, 735)},
            {"dir": "nichol", "facing": "left"},
            {"sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
            {"wait": 60},
            {"se": 101},
            {"swap_pose": ("charie_faint", "charie_sitting")},
            {"wait": 35},
            {"parallel": [
                {"emote": "charie_sitting", "kind": "exclamation", "frames": 45, "offset_y": -10},
                {"move": "elbis_clothed", "to_pos": _p58(635, 670), "speed": 15},
            ]},
            {"dir": "elbis_clothed", "facing": "left", "sync": True},
            _say(dm, "210012"),
            {"wait": 10},
            {"dir": "nichol", "facing": "up", "sync": True},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            {"dir": "nichol", "facing": "left", "sync": True},
            _say(dm, "210016"),
            {"se": 101},
            {"swap_pose": ("charie_sitting", "charie_up")},
            {"wait": 54},
            {"dir": "charie_up", "facing": "down", "sync": True},
            _say(dm, "210017"),
            {"wait": 10},
            {"dir": "charie_up", "facing": "right", "sync": True},
            _say(dm, "210018"),
            {"wait": 10},
            {"parallel": [
                {"move": "charie_up", "to_pos": _p58(548, 671), "speed": 13},
                {"dir": "nichol", "facing": "up"},
            ]},
            {"dir": "charie_up", "facing": "right", "sync": True},
            _say(dm, "210019"),
            {"wait": 10},
            # Elbis '!' emote upon hearing Dragon's Village
            {"emote": "elbis_clothed", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"move": "elbis_clothed", "to_pos": _p58(606, 670), "speed": 12},
            _say(dm, "210020"),
            {"wait": 10},
            {"dir": "charie_up", "facing": "up", "sync": True},
            _say(dm, "210021"),
            {"wait": 10},
            {"dir": "charie_up", "facing": "right", "sync": True},
            _say(dm, "210022"),
            {"wait": 10},
            {"dir": "charie_up", "facing": "down", "sync": False},
            {"dir": "elbis_clothed", "facing": "down", "sync": True},
            _say(dm, "210023"),
            {"wait": 10},
            _say(dm, "210024"),
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            {"wait": 10},
            {"dir": "charie_up", "facing": "right", "sync": False},
            {"dir": "elbis_clothed", "facing": "up", "sync": True},
            _say(dm, "210027"),
            {"wait": 18},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_CHARIE: assets[FN_CHARIE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 10. Scene 397800402 — 판단과 지식 (sm09, 15 dlgs, BGM 400305->400107->400305)
# ---------------------------------------------------------------------------

def build_397800402(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_CHARIE}, {"id": 3, "name": FN_RAFF}]
    # sm09 world=1218x1566, nonblack_x=[232..942], nonblack_y=[232..1308]
    # Clamped camera: x in [552..622], y in [794..822] (ZERO black borders!)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (10, 14),
        "start_dir": "left",
        "camera": {"pos": (585, 822)},
        "bgm": BGM_GRASS1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _obj("flower", 200001, 1, _p58(545, 610), (58, 58), PROP_FLOWER, visible=True, layer=1),
            dict(_obj("rafflesia", 200002, 3, (429, 409), (232, 232), visible=False, scale=100),
                 anime_setting=1, anime_pattern=4, anime_frame=24),
            _obj("charie_trap", 200003, 3, (487, 401), (174, 116), (0, 232), visible=False, scale=100),
            _npc("nichol", 200004, NPC_NICHOL, _p64(750, 765), "left", size=(64, 64), visible=True),
            _npc("elbis", 200005, NPC_ELBIS, _p58(825, 800), "left", visible=True),
            _npc("charie", 200006, NPC_CHARIE, _p58(840, 705), "left", visible=True),
            _obj("charie_sitting", 200007, 2, _p58(605, 440), (58, 58), (250, 1090), visible=False),
        ],
        "steps": [
            # Party walks left onto the seaside ridge spotting the purple flower
            {"parallel": [
                {"camera": {"to_pos": (546, 822), "speed": 18}},
                {"move": "nichol", "to_pos": _p64(600, 765), "speed": 20},
                {"move": "elbis", "to_pos": _p58(675, 800), "speed": 20},
                {"move": "charie", "to_pos": _p58(715, 705), "speed": 20},
            ]},
            {"parallel": [
                {"dir": "nichol", "facing": "up"},
                {"dir": "elbis", "facing": "left"},
                {"dir": "charie", "facing": "left"},
            ]},
            _say(dm, "210001"),
            {"wait": 10},
            # Charie runs happily up to the flower
            {"move": "charie", "to_pos": _p58(595, 610), "speed": 24},
            {"dir": "charie", "facing": "left", "sync": True},
            {"dir": "elbis", "facing": "up", "sync": True},
            _say(dm, "210002"),
            # EN 16:34: Nichol steps up before his warning, then backs away on transformation.
            {"move": "nichol", "to_pos": _p64(595, 697), "speed": 24},
            {"dir": "nichol", "facing": "up", "sync": True},
            _say(dm, "210003"),
            {"bgm_fadeout": 60},
            {"dir": "charie", "facing": "down", "sync": True},
            _say(dm, "210004"),
            # EN 16:40.3. The flower changes under a local cloud of brown dust.
            {"bgm": BGM_EMERGENCY, "fade": 10},
            {"se": 50},
            _local_effect(2802, "map_crystallis_sandsmoke.bmb", 562, 550, 108),
            {"wait": 14},
            {"parallel": [
                {"hide": "flower"},
                {"hide": "charie"},
                {"show": "charie_trap"},
                {"show": "rafflesia"},
            ]},
            {"parallel": [
                {"move": "elbis", "to_pos": _p58(515, 730), "speed": 32},
                {"move": "nichol", "to_pos": _p64(610, 775), "speed": 26},
            ]},
            {"parallel": [
                {"dir": "elbis", "facing": "up"},
                {"dir": "nichol", "facing": "up"},
            ]},
            _say(dm, "210005"),
            {"wait": 8},
            {"raw_cmd": {"op": "stop_bishamon", "effect_id": 2802}},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            {"wait": 10},
            {"dir": "elbis", "facing": "right", "sync": False},
            {"dir": "nichol", "facing": "left", "sync": True},
            _say(dm, "210008"),
            {"wait": 10},
            {"dir": "nichol", "facing": "up", "sync": True},
            _say(dm, "210009"),
            {"wait": 10},
            {"system_se": 4},
            {"dir": "elbis", "facing": "up", "sync": True},
            _say(dm, "210010"),
            # Battle fade out & back in: monster defeated, Charie safe
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 12},
            {"hide": "rafflesia", "sync": True},
            {"hide": "charie_trap", "sync": True},
            # EN 1035..1054s: she sits on the shingle until the two have spoken.
            {"show": "charie_sitting", "sync": True},
            {"teleport": "charie", "to_pos": _p58(605, 440)},
            {"dir": "charie", "facing": "down"},
            {"teleport": "elbis", "to_pos": _p58(515, 735)},
            {"dir": "elbis", "facing": "right"},
            {"teleport": "nichol", "to_pos": _p64(608, 765)},
            {"dir": "nichol", "facing": "up"},
            {"camera": {"to_pos": (546, 794), "speed": 255}},
            {"sync": True},
            {"system_se": 47},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
            {"bgm": BGM_GRASS1, "fade": 20},
            _say(dm, "210011"),
            {"move": "nichol", "to_pos": _p64(608, 736), "speed": 12},
            {"dir": "nichol", "facing": "left", "sync": True},
            _say(dm, "210012"),
            {"swap_pose": ("charie_sitting", "charie")},
            {"wait": 35},
            {"move": "charie", "to_pos": _p58(576, 440), "speed": 12},
            {"parallel": [
                {"dir": "elbis", "facing": "up"},
                {"dir": "nichol", "facing": "up"},
                {"move": "charie", "to_pos": _p58(576, 615), "speed": 12},
            ]},
            _say(dm, "210013"),
            {"dir": "elbis", "facing": "right", "sync": False},
            {"dir": "nichol", "facing": "left", "sync": True},
            _say(dm, "210014"),
            {"dir": "elbis", "facing": "up", "sync": False},
            {"dir": "nichol", "facing": "up", "sync": True},
            _say(dm, "210015"),
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_CHARIE: assets[FN_CHARIE], FN_RAFF: assets[FN_RAFF]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 11. Scene 397800403 — 곧장 용의 마을로 (sm10, 4 dlgs, BGM 400312)
# ---------------------------------------------------------------------------

def build_397800403(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_CHARIE}]
    # sm10 world=1102x1566, nonblack_x=[232..853], nonblack_y=[232..1308]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_297801_CPK,
        "start_tile": (9, 13),
        "start_dir": "left",
        "camera": {"pos": (544, 794)},
        "bgm": BGM_BEACH1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _obj("flower", 200001, 1, _p58(455, 750), (58, 58), PROP_FLOWER, visible=True, layer=1),
            _npc("charie", 200002, NPC_CHARIE, _p58(645, 735), "left", visible=True),
            _obj("charie_kneel", 200003, 2, _p58(515, 750), (58, 58), (168, 1090), visible=False),
            _npc("elbis", 200004, NPC_ELBIS, _p58(710, 825), "left", visible=True),
            _npc("nichol", 200005, NPC_NICHOL, _p64(765, 745), "left", size=(64, 64), visible=True),
        ],
        "steps": [
            {"wait": 12},
            # Charie spots the real Dragonscale Flower and turns to thank the others.
            {"emote": "charie", "kind": "note", "frames": 45, "offset_y": -10},
            {"dir": "charie", "facing": "right", "sync": True},
            _say(dm, "210001"),
            # Charie runs over, kneels, picks the flower, stands back up facing Elbis & Nichol
            {"move": "charie", "to_pos": _p58(515, 750), "speed": 24},
            {"swap_pose": ("charie", "charie_kneel")},
            {"wait": 52},
            {"system_se": 14},
            {"hide": "flower"},
            {"swap_pose": ("charie_kneel", "charie")},
            {"wait": 36},
            {"move": "charie", "to_pos": _p58(544, 750), "speed": 12},
            {"dir": "charie", "facing": "right", "sync": True},
            # EN 1080..1084s: head south during the line. The others look after her.
            {"parallel": [
                _say(dm, "210002"),
                {"wait": 90},
                {"move": "charie", "to_pos": _p58(544, 1436), "speed": 30},
                {"wait": 27},
                {"dir": "elbis", "facing": "down"},
                {"wait": 14},
                {"dir": "nichol", "facing": "down"},
            ]},
            {"hide": "charie", "sync": True},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            {"move": "elbis", "to_pos": _p58(710, 1086), "speed": 20, "sync": False},
            {"wait": 22},
            {"move": "nichol", "to_pos": _p64(765, 1010), "speed": 20, "sync": False},
            {"wait": 43},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_CHARIE: assets[FN_CHARIE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Gate 1 Structural + Roundtrip + TOC/ITOC + Non-Zero-Alpha Verifier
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
        if not pfn.startswith("c780p1_") or len(pfn) > 15:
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

    covered = []
    trans_flags, trans_checked = gate1._check_scene_transitions(doc, covered=covered)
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
        "transition_flags": len(trans_flags),
        "effect_reveals": covered,
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_CPKS_DIR, help=f"Output directory (default: {OUT_CPKS_DIR})")
    ap.add_argument("--dump-assets", type=Path, default=None, help="Optional directory to save generated c780p1_*.png for visual inspection")
    args = ap.parse_args()

    scenes_by_id = load_part1_dialogues()
    assets = build_custom_assets()
    if args.dump_assets is not None:
        args.dump_assets.mkdir(parents=True, exist_ok=True)
        for fn, data in assets.items():
            (args.dump_assets / fn).write_bytes(data)

    sub_297801 = ebc.load_submaps_from_map_cpk(MAP_297801_CPK)
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("397800101", build_397800101(scenes_by_id["397800101"], assets), TEMPLATE_5FILE, [FN_TITLE, FN_ALDORE], [0]),
        ("397800102", build_397800102(scenes_by_id["397800102"]), TEMPLATE_3FILE, [], [1]),
        ("397800103", build_397800103(scenes_by_id["397800103"], assets), TEMPLATE_4FILE, [FN_POSE], [2, 3]),
        ("397800201", build_397800201(scenes_by_id["397800201"]), TEMPLATE_3FILE, [], [4]),
        ("397800202", build_397800202(scenes_by_id["397800202"], assets), TEMPLATE_4FILE, [FN_ALDORE], [5]),
        ("397800203", build_397800203(scenes_by_id["397800203"]), TEMPLATE_3FILE, [], [6]),
        ("397800301", build_397800301(scenes_by_id["397800301"]), TEMPLATE_3FILE, [], [7]),
        ("397800302", build_397800302(scenes_by_id["397800302"], assets), TEMPLATE_5FILE, [FN_POSE, FN_STEP], [8]),
        ("397800401", build_397800401(scenes_by_id["397800401"], assets), TEMPLATE_5FILE, [FN_POSE, FN_CHARIE], [8]),
        ("397800402", build_397800402(scenes_by_id["397800402"], assets), TEMPLATE_6FILE, [FN_POSE, FN_CHARIE, FN_RAFF], [9]),
        ("397800403", build_397800403(scenes_by_id["397800403"], assets), TEMPLATE_5FILE, [FN_POSE, FN_CHARIE], [10]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_297801, active_mids, scenes_by_id[stem]["dialogue"])
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != 179 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 179)")
    print(f"\nALL 11 AREA-780 PART 1 CPKs VERIFIED ({total_rows}/179 verbatim KO dialogues, 0 JP chars, 0 ASCII commas).")


if __name__ == "__main__":
    main()
