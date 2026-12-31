#!/usr/bin/env python3
"""Compile Area 755 (무사의 삶의 방식 / もののふの生き様 / Way of the Warrior) Part 2 scenes (Stages 6-10, 13 scenes).

Outputs to `build/out/story_reconstruct/755/cpks/39755xxxx.cpk`:
  1. 397550601.cpk (St6 간절한 소원:          297551 sm05,                            5 dlgs, BGM 400106)
  2. 397550602.cpk (St6 어머니를 생각하며:    297551 sm06 [override],                12 dlgs, BGM 400106)
  3. 397550603.cpk (St6 무사의 도의 1/2:      297551 sm05->sm07 [override],          11 dlgs, BGM 400106->400311)
  4. 397550604.cpk (St6 무사의 도의 2/2:      297551 sm07->black->sm08 [override],   27 dlgs, BGM 400106->400305)
  5. 397550701.cpk (St7 현대의 닌자:          297551 sm01,                           18 dlgs, BGM 400104->400305)
  6. 397550702.cpk (St7 자, 닌자의 기술을:    213201 113020100.cpk sm06 [std],        5 dlgs, BGM 400105)
  7. 397550801.cpk (St8 선조를 위해:          297551 sm09,                            6 dlgs, BGM 400324->400304)
  8. 397550802.cpk (St8 요즘 닌자의 오기:     297551 sm09,                            6 dlgs, BGM 400320)
  9. 397550803.cpk (St8 수많은 세월을 넘어:   297551 sm09,                           15 dlgs, BGM 400329->400201)
 10. 397550901.cpk (St9 비밀:                 271202 171020200.cpk sm07 [std],       20 dlgs, BGM 400214)
 11. 397550902.cpk (St9 혈통의 우울:          297551 sm11,                           15 dlgs, BGM 400312)
 12. 397551001.cpk (St10 과거의 진실:         297551 sm10,                           18 dlgs, BGM 400324->400310->400304)
 13. 397551002.cpk (St10 꿈 그 후:            297551 sm10->sm12->sm06->sm04->sm08->sm00, 27 dlgs, BGM 400310->400324)

Total: 185/185 verbatim KO dialogue lines from:
  - translations/story-reconstruct/755_s5_s6_dialogues.json (Stage 6: 55 lines)
  - translations/story-reconstruct/755_s7_s8_dialogues.json (Stages 7-8: 50 lines)
  - translations/story-reconstruct/755_s9_s10_dialogues.json (Stages 9-10: 80 lines)

Unique CCTextureCache-safe asset prefix: `c755p2_` (<= 15 chars, zero collisions,
zero 0-alpha cells, sepia vignette inner alpha <= 34 over actors).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_755_part2_cpks.py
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
import cpk_inplace  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
from story_walk import enable_walk_cycles  # noqa: E402
import export_missing_unit_motions as emu  # noqa: E402
import qa_story_episode as qse  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
from story_backgrounds import scene_links  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_755_DIR = ROOT / "build" / "out" / "story_reconstruct" / "755"
OUT_CPKS_DIR = OUT_755_DIR / "cpks"

# Base map CPKs (custom 297551 + surviving standard 213201 & 271202)
MAP_297551_CPK = OUT_755_DIR / "29755100.cpk"
MAP_213201_CPK = JP_PACK / "113020100.cpk"  # 397550702 sm06 trading ship deck
MAP_271202_CPK = JP_PACK / "171020200.cpk"  # 397550901 sm07 ninja village stone courtyard

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 PNG slots
TEMPLATE_8FILE = JP_PACK / "171010803.cpk"  # 5 PNG slots

# Unique CCTextureCache-safe PNG filenames (prefix c755p2_, <= 15 chars!)
FN_SAKR = "c755p2_sakr.png"  # 15 chars: 348x232 6x4 walk sheet for Sakura (from npc100000610.png)
FN_POSE = "c755p2_pose.png"  # 15 chars: 348x232 3x2 special pose atlas (116x116 cells, JP unit CPKs)
FN_SEP = "c755p2_sep.png"    # 14 chars: 320x568 warm golden-sepia flashback tint (inner alpha <= 34)
FN_TTL = "c755p2_ttl.png"    # 14 chars: 320x64  gold Korean title card '무사의 삶의 방식' (397551002)
FN_DARK = "c755p2_dark.png"
NARRATION_SIZE = (176, 308)
SLASH_FRAMES = 10
FN_VISION = "c755p2_vsn.png"

# Pose atlas cell coordinates in FN_POSE (348x232: 3x2 grid of 116x116 cells, ZERO empty cells)
POSE_MIYUKI_DYING = (0, 0)     # unit5.cpk 100003806 dying (wounded kneeling Miyuki, 397550603)
POSE_MIYUKI_DEAD = (116, 0)    # unit5.cpk 100003806 dead (collapsed Miyuki, 397550604)
POSE_HAYATE_IDLE = (232, 0)    # unit2.cpk 100004703 idle (Hayate katana battle stance, 397550603)
POSE_YURI_IDLE = (0, 116)      # unit4.cpk 100010303 idle (Yuri kusarigama stance, 801/802/1001)
POSE_OHGA_IDLE = (116, 116)    # unit5.cpk 100011504 idle (Ohga katana stance, 802/1001)
POSE_OHGA_ROOF = (232, 116)    # unit5.cpk 100011504 idle (Ohga standing on dojo rooftop, 1002)

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_WRONGNESS = "la104_event_wrongness.acb"            # 400104
BGM_GRANDNAV = "la105_event_grandnavigation.acb"       # 400105
BGM_BONDS = "la106_event_bonds.acb"                    # 400106
BGM_VILLAGE = "la201_town_village.acb"                 # 400201
BGM_TOWN_F = "la214_la2_a006_town_F.acb"               # 400214
BGM_TOWER1 = "la304_dungeon_tower1.acb"                # 400304
BGM_GRASS1 = "la305_dungeon_grass1.acb"                # 400305
BGM_BOG1 = "la310_dungeon_bog1.acb"                    # 400310
BGM_ASHES1 = "la311_dungeon_ashes1.acb"                # 400311
BGM_BEACH1 = "la312_dungeon_beach1.acb"                # 400312
BGM_FORTRESS1 = "la320_dungeon_fortress1.acb"          # 400320
BGM_TEMPLE2 = "la324_dungeon_temple2.acb"              # 400324
BGM_PRELUDE = "la329_la2_a010_event_Prelude.acb"       # 400329

# Verified native NPC IDs (100% visually & template-matched against npc1.cpk)
NPC_YURI = 100009000         # 58x58 (232x464) Yuri
NPC_OHGA = 100009100         # 58x58 (232x232) Ohga
NPC_MIYUKI = 100009200       # 58x58 (232x232) Miyuki
NPC_CHIZURU = 100009300      # 58x58 (232x232) Chizuru
NPC_HAYATE = 100009400       # 58x58 (232x232) Hayate
NPC_JIRAIYA = 100009500      # 58x58 (232x232) Jiraiya
NPC_KAEDE = 100009600        # 58x58 (232x464) Kaede (dismounted)
NPC_KAEDE_CHOCO = 100009610  # 80x80 (400x640) Kaede mounted on armored Chocobo
NPC_CHOCO_EMPTY = 100009620  # 80x80 (400x640) Kaede's empty armored Chocobo
NPC_OTOGIRI = 100009700      # 58x58 (232x232) Otogiri
NPC_AYAKA = 100005300        # 58x58 (232x232) Ayaka
NPC_SAILOR = 200102200       # 58x58 (232x232) Trading ship crewman

# Verified Bishamon VFX (.bmb in JP_PACK/battleEffect*.cpk)
BMB_LIGHT_WHITE = "eff_lighteff01_white.bmb"
BMB_VANISH = "ffbe54_Onmyoji_vanish.bmb"

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)

FONT_KO_SERIF = (
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
    Path(r"C:\Windows\Fonts\malgun.ttf"),
)


# ---------------------------------------------------------------------------
# Coordinate, Actor, and Dialogue Helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 58x58 scale=186 NPC."""
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


def _p80(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for an 80x80 scale=186 Chocobo NPC."""
    return (int(round(cx - 74.0)), int(round(cy - 74.0)))


def _p116(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 116x116 scale=186 pose."""
    return (int(round(cx - 108.0)), int(round(cy - 112.0)))


def _p116_from_58(x58: int, y58: int) -> tuple[int, int]:
    """Convert a 58x58 actor top-left pos -> 116x116 pose top-left pos with identical center."""
    return (int(x58 - 54), int(y58 - 54))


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
    for fn in ("755_s5_s6_dialogues.json", "755_s7_s8_dialogues.json", "755_s9_s10_dialogues.json"):
        raw = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in raw["scenes"]:
            sid = str(s["scene_id"])
            if sid.startswith("3975506") or sid.startswith("3975507") or sid.startswith("3975508") or sid.startswith("3975509") or sid.startswith("3975510"):
                out[sid] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["row_id"]): r for r in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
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
# Deterministic Custom Asset Builders (100% genuine JP CPKs + clean overlays)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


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
            if cw > 54 or ch > 54:
                sc = min(54.0 / cw, 54.0 / ch)
                pil = Image.fromarray(crop, mode="RGBA").resize(
                    (max(1, int(round(cw * sc))), max(1, int(round(ch * sc)))),
                    Image.NEAREST,
                )
                crop = np.array(pil, dtype=np.uint8)
                ch, cw = crop.shape[:2]
            dx = (58 - cw) // 2
            dy = max(0, 56 - ch)
            out[r * 58 + dy : r * 58 + dy + ch, ci * 58 + dx : ci * 58 + dx + cw] = crop
    return _png_bytes(out)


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


def _render_unit_pose(cpk_name: str, uid: str, motion: str, frame_idx: int = 0, foot_y: int = 92) -> np.ndarray:
    want = {f"unit_anime_{uid}.png", f"unit_cgg_{uid}.csv", f"unit_{motion}_cgs_{uid}.csv"}
    got = emu.extract_cpk_files(JP_PACK / cpk_name, want)
    sheet = Image.open(io.BytesIO(got[f"unit_anime_{uid}.png"])).convert("RGBA")
    groups = emu.parse_cgg(got[f"unit_cgg_{uid}.csv"])
    frames = emu.parse_cgs(got[f"unit_{motion}_cgs_{uid}.csv"])
    cgg_i, ox, oy, _ = frames[min(frame_idx, len(frames) - 1)]
    parts = [p for p in groups[cgg_i] if p["blend"] != 1]
    canvas = np.zeros((160, 160, 4), dtype=np.float32)
    emu._composite_group_into_canvas(canvas, -80, -120, sheet, parts, ox, oy, {})
    rgba = np.clip(canvas * 255.0, 0, 255).astype(np.uint8)
    return _place_in_116(Image.fromarray(rgba, mode="RGBA"), foot_y=foot_y)


def build_sepia_vignette_bytes() -> bytes:
    """Build 320x568 (scale=200 -> 640x1136) warm sepia flashback tint overlay.

    STRICT ALPHA SAFETY: alpha is 16 at center rising gently to 34 at edges (strictly <= 34 everywhere!)
    so actors and map details underneath are NEVER obscured.
    """
    w, h = 320, 568
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.5) / (h * 0.5)
    r = np.clip(np.sqrt(nx * nx * 0.65 + ny * ny * 0.65), 0.0, 1.0)
    alpha = np.clip(16.0 + 18.0 * np.power(r, 1.8), 16.0, 34.0).astype(np.uint8)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, 0] = 214  # warm golden-amber R
    rgba[:, :, 1] = 172  # warm sepia G
    rgba[:, :, 2] = 108  # warm sepia B
    rgba[:, :, 3] = alpha
    return _png_bytes(rgba)


def build_title_card_bytes() -> bytes:
    """Build 320x64 (scale=200 -> 640x128) dark-banded golden Korean title card '무사의 삶의 방식'."""
    w, h, s = 320, 64, 2
    sw, sh = w * s, h * s
    img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))

    # Subtle dark translucent horizontal band behind text (matching JP もののふの生き様 / EN Way of the Warrior)
    yy = np.arange(sh, dtype=np.float32)[:, None]
    band_env = np.exp(-np.power((yy - sh * 0.5) / (sh * 0.34), 2.0))
    band = np.zeros((sh, sw, 4), dtype=np.uint8)
    band[:, :, 0] = 14
    band[:, :, 1] = 10
    band[:, :, 2] = 8
    band[:, :, 3] = np.clip(band_env * 175.0, 0.0, 175.0).astype(np.uint8)
    img.alpha_composite(Image.fromarray(band, mode="RGBA"))

    fp = next((p for p in FONT_KO_SERIF if p.is_file()), None)
    font = ImageFont.truetype(str(fp), 30 * s) if fp else ImageFont.load_default()
    dr = ImageDraw.Draw(img)
    text = "무사의 삶의 방식"
    bb = dr.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    ox = (sw - tw) // 2 - bb[0]
    oy = (sh - th) // 2 - bb[1] - 8

    # Soft dark drop-shadow + warm golden aura
    glow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    gdr = ImageDraw.Draw(glow)
    gdr.text((ox + 2, oy + 3), text, font=font, fill=(10, 6, 2, 220))
    gdr.text((ox, oy), text, font=font, fill=(210, 152, 54, 185))
    glow = glow.filter(ImageFilter.GaussianBlur(4))
    img.alpha_composite(glow)

    dr.text((ox, oy), text, font=font, fill=(248, 226, 156, 255))

    # Tapering horizontal golden underline
    line_y = sh - 22
    for x in range(44, sw - 44):
        t = 1.0 - abs(x - sw / 2.0) / (sw / 2.0 - 44.0)
        a = int(max(0.0, min(255.0, (t ** 0.7) * 240.0)))
        dr.point((x, line_y), fill=(230, 188, 94, a))
        dr.point((x, line_y + 1), fill=(210, 162, 68, a))

    out = img.resize((w, h), Image.LANCZOS)
    return _png_bytes(np.array(out, dtype=np.uint8))


def _narration_strip() -> bytes:
    """First cell is pure black. A single blade crosses from upper right to lower left."""
    w, h = NARRATION_SIZE
    y, x = np.mgrid[:h, :w]
    distance = x + y - 202
    sheet = np.zeros((h, w * (SLASH_FRAMES + 1), 4), np.uint8)
    sheet[:, :, 3] = 255
    for i in range(SLASH_FRAMES):
        # The bright core leads a short red afterimage, then both go dark.
        core = np.exp(-.5 * (distance / 1.2) ** 2)
        glow = np.exp(-.5 * (distance / 3) ** 2)
        stroke = np.exp(-.5 * ((x - 178 + i * 37) / 46) ** 2)
        tail = np.exp(-.5 * ((x - 240 + i * 31) / 86) ** 2) * max(0, 1 - i / 10)
        rgb = (core * stroke)[:, :, None] * (255, 225, 201)
        rgb += (glow * (.64 * stroke + tail))[:, :, None] * (216, 17, 27)
        sheet[:, (i+1)*w:(i+2)*w, :3] = np.minimum(rgb, 255)
    return _png_bytes(sheet)


def _slash_once() -> list[dict[str, Any]]:
    # Swap both visibilities in the same tick. A looping sheet would replay
    # over the monologue whenever the reader pauses on a line.
    previous = "narration"
    steps = []
    for i in range(1, SLASH_FRAMES + 1):
        current = f"slash_{i}"
        steps.extend([{"swap_pose": (previous, current), "sync": False}, {"wait": 4}])
        previous = current
    return steps + [{"swap_pose": (previous, "narration")}]


# One stationary, left-facing pose for each apparition, sampled from its
# native NPC sheet. Two banks of four direction rows encode eight opacities.
# Use the same positions before and after battle, including Otogiri at 1007.
VISIONS = {
    "otogiri": (200003, NPC_OTOGIRI, 633, 644),
    "jiraiya": (200005, NPC_JIRAIYA, 660, 726),
    "miyuki": (200006, NPC_MIYUKI, 572, 784),
    "hayate": (200007, NPC_HAYATE, 600, 868),
    "chizuru": (200008, NPC_CHIZURU, 688, 845),
}


def _vision_sheet(npcs: dict[str, bytes]) -> bytes:
    atlas = np.zeros((232, 116 * len(VISIONS), 4), np.uint8)
    for i, (_, npc, _, _) in enumerate(VISIONS.values()):
        sprite = Image.open(io.BytesIO(npcs[f"npc{npc}.png"])).convert("RGBA")
        if sprite.size != (232, 232):
            raise ValueError(f"Unexpected 755 apparition sheet: {npc} {sprite.size}")
        left = np.asarray(sprite)[116:174, :58]
        for level in range(8):
            x = 116 * i + (level // 4) * 58
            y = (3 - level % 4) * 58
            cell = atlas[y:y+58, x:x+58]
            cell[:] = left
            cell[:, :, 3] = np.rint(left[:, :, 3] * (level / 7))
    return _png_bytes(atlas)


def _visions(image_id: int, *, epilogue: bool) -> list[dict[str, Any]]:
    actors = []
    for i, (name, (eid, _, x, y)) in enumerate(VISIONS.items()):
        if not epilogue and name != "otogiri":
            continue
        bright = name == "otogiri" and epilogue
        for bank, suffix in enumerate(("_dim", "")):
            actors.append(_obj(name + suffix, eid if bank else eid + 10, image_id,
                               _p58(x, y), (58, 58), (116 * i + 58 * bank, 0),
                               visible=bool(bank) == bright, allow_dir_row=True))
    return actors


def _vision_fade(names, *, appear: bool, frames: int = 10) -> list[dict[str, Any]]:
    """Change all members of a wave on the same tick. Do not flash the background."""
    steps = []
    for level in (range(1, 8) if appear else range(6, -1, -1)):
        for name in names:
            dim = name + "_dim"
            target = dim if level < 4 else name
            steps.append({"dir": target, "facing": ("right", "left", "up", "down")[level % 4]})
            if level == (4 if appear else 3):
                steps.append({"swap_pose": (dim if appear else name, target), "sync": False})
        steps.append({"wait": frames})
    return steps


def _sunbeams() -> dict[str, Any]:
    # Native striped weather clip, bound to the viewport during the pan.
    return {"raw_cmd": dict(op="play_ssbp", effect_id=7550, ssbp_file="map_effect.ssbp",
                            project="map_effect", anim="sunbeam/anime", x=0, y=0,
                            layer=7, loop=1, flag=2)}


def _end_sunbeams() -> dict[str, Any]:
    return {"raw_cmd": {"op": "stop_ssbp", "effect_id": 7550}}


def build_custom_assets() -> dict[str, bytes]:
    required = {f"npc{npc}.png" for _, npc, _, _ in VISIONS.values()}
    npc_raw = qse.extract_cpk_files(JP_PACK / "npc1.cpk", required | {"npc100000610.png"})
    sakr_bytes = build_walk_sheet_from_64x64(npc_raw["npc100000610.png"])

    pose_atlas = np.zeros((232, 348, 4), dtype=np.uint8)
    cells = [
        (POSE_MIYUKI_DYING, _render_unit_pose("unit5.cpk", "100003806", "dying", 0, foot_y=94)),
        (POSE_MIYUKI_DEAD, _render_unit_pose("unit5.cpk", "100003806", "dead", 0, foot_y=96)),
        (POSE_HAYATE_IDLE, _render_unit_pose("unit2.cpk", "100004703", "idle", 0, foot_y=92)),
        (POSE_YURI_IDLE, _render_unit_pose("unit4.cpk", "100010303", "idle", 0, foot_y=92)),
        (POSE_OHGA_IDLE, _render_unit_pose("unit5.cpk", "100011504", "idle", 0, foot_y=92)),
        (POSE_OHGA_ROOF, _render_unit_pose("unit5.cpk", "100011504", "idle", 0, foot_y=92)),
    ]
    for (cx, cy), cell_arr in cells:
        pose_atlas[cy : cy + 116, cx : cx + 116] = cell_arr

    return {
        FN_SAKR: sakr_bytes,
        FN_POSE: _png_bytes(pose_atlas),
        FN_SEP: build_sepia_vignette_bytes(),
        FN_TTL: build_title_card_bytes(),
        FN_DARK: _narration_strip(),
        FN_VISION: _vision_sheet(npc_raw),
    }


# ---------------------------------------------------------------------------
# Multi-chunk document merger (supports sm05->sm07, sm07->sm08, 6-chunk 1002)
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
    # NPC names come from the map. A blank teller row can abort the next scene.
    ev_teller = tel_bytes if tellers else b""
    enable_walk_cycles(merged_maps, extra_resources, {FN_SAKR})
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


def _compile_single_chunk(
    spec: dict[str, Any],
    extra_resources: list[dict[str, Any]],
    extra_files: dict[str, bytes],
    tellers: dict[int, str],
) -> dict[str, Any]:
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_resources,
        extra_files,
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 1: 397550601 — 간절한 소원 (297551 sm05 dojo_tatami_porch, 5 dlgs)
# ---------------------------------------------------------------------------

def build_397550601(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 13),
        "camera": {"pos": (546, 794)},
        "bgm": BGM_BONDS,  # 400106
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("hayate", 200001, NPC_HAYATE, _p58(575, 561), "left", visible=True),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            {"move": "hayate", "to_pos": _p58(575, 648), "speed": 12},
            {"dir": "hayate", "facing": "down", "sync": True},
            {"wait": 20},
            _say(dm, "210005"),
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }
    return _compile_single_chunk(spec, [], {}, tellers)


# ---------------------------------------------------------------------------
# Scene 2: 397550602 — 어머니를 생각하며 (297551 sm06 bamboo_dojo_gate_road, 12 dlgs)
# ---------------------------------------------------------------------------

def build_397550602(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 14),
        "camera": {"pos": (546, 836)},
        "bgm": BGM_BONDS,  # Reference 1128.6–1192.7 continues the dojo music.
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("kaede", 200001, NPC_KAEDE_CHOCO, _p80(495, 767), "up", size=(80, 80), visible=True),
            _npc("hayate", 200002, NPC_HAYATE, _p58(609, 440), "down", visible=True),
            # Hidden dismounted Kaede NPC so Gate 1 <name_npc=100009600> resolves cleanly
            _npc("kaede_ref", 200003, NPC_KAEDE, (546, 836), "down", visible=False),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"move": "hayate", "to_pos": _p58(609, 760), "speed": 16},
            {"parallel": [
                {"dir": "hayate", "facing": "left"},
                {"dir": "kaede", "facing": "right"},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            {"move": "hayate", "to_pos": _p58(611, 860), "speed": 15},
            {"parallel": [
                {"dir": "hayate", "facing": "down"},
                {"dir": "kaede", "facing": "down"},
            ]},
            _say(dm, "210004"),
            _say(dm, "210005"),
            {"move": "kaede", "to_pos": _p80(495, 852), "speed": 15},
            {"parallel": [
                {"dir": "kaede", "facing": "right"},
                {"dir": "hayate", "facing": "left"},
            ]},
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            {"letterbox": False},
            {"parallel": [
                {"move": "kaede", "to_pos": _p80(495, 1140), "speed": 22},
                {"move": "hayate", "to_pos": _p58(611, 1140), "speed": 20},
            ]},
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }
    return _compile_single_chunk(spec, [], {}, tellers)


# ---------------------------------------------------------------------------
# Scene 3: 397550603 — 무사의 도의 1/2 (297551 sm05 -> sm07, 11 dlgs)
# ---------------------------------------------------------------------------

def build_397550603(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec_sm05 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 13),
        "camera": {"pos": (546, 794)},
        "bgm": BGM_BONDS,  # 400106
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"letterbox": True},
            _say(dm, "210001"),
            {"letterbox": False},
            {"wait": 10},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 4},
            _move_map_cmd(7, 13, 25, ebc.DIR_DOWN),
        ],
    }

    spec_sm07 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (13, 25),
        "camera": {"pos": (752, 1437)},
        "bgm": BGM_ASHES1,  # Reference 1204.5–1260.0, on the yellow road.
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("choco", 200001, NPC_CHOCO_EMPTY, (639, 1014), "down", size=(80, 80), visible=True),
            _npc("kaede", 200002, NPC_KAEDE, (609, 1102), "down", visible=True),
            _npc("chizuru", 200003, NPC_CHIZURU, (786, 1082), "down", visible=True),
            _npc("hayate", 200004, NPC_HAYATE, (697, 1161), "down", visible=True),
            _npc("miyuki", 200005, NPC_MIYUKI, (697, 1278), "down", visible=True),
            _npc("otogiri", 200006, NPC_OTOGIRI, (697, 1450), "up", visible=True),
            _obj("miyuki_dying", 200007, 1, _p116_from_58(697, 1278), size=(116, 116), image_xy=POSE_MIYUKI_DYING, visible=False),
            _obj("hayate_idle", 200008, 1, _p116_from_58(748, 1300), size=(116, 116), image_xy=POSE_HAYATE_IDLE, visible=False),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 8, "layer": 3, "hold": 0},
            {"letterbox": True},
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            {"swap_pose": ("miyuki", "miyuki_dying")},
            {"wait": 15},
            _say(dm, "210009"),
            _say(dm, "210010"),
            # A loop on layer 7 uses the viewport position of Otogiri's feet.
            _bmb("2810", 2810, "map_aldore_aura_in_loop_purple.bmb", 319, 677, loop=1),
            {"shake": {"power": 5, "speed": 6, "duration": 2}},
            {"wait": 18},
            {"shake": "stop"},
            {"move": "hayate", "to_pos": (748, 1300), "speed": 28},
            {"swap_pose": ("hayate", "hayate_idle")},
            {"wait": 12},
            _say(dm, "210011"),
            {"raw_cmd": {"op": "stop_bishamon", "effect_id": 2810}},
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_sm05, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_sm07, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 4: 397550604 — 무사의 도의 2/2 (297551 sm07 -> black -> sm08, 27 dlgs)
# ---------------------------------------------------------------------------

def build_397550604(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_DARK}]

    spec_sm07 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (13, 23),
        "camera": {"pos": (752, 1328)},
        # No music at the start of the vigil (1261–1271).
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("choco", 200001, NPC_CHOCO_EMPTY, (698, 987), "down", size=(80, 80), visible=True),
            _npc("kaede", 200002, NPC_KAEDE, (697, 1105), "down", visible=True),
            _obj("miyuki_dead", 200003, 1, _p116_from_58(697, 1193), size=(116, 116), image_xy=POSE_MIYUKI_DEAD, visible=True, layer=1),
            _npc("hayate", 200004, NPC_HAYATE, (609, 1193), "right", visible=True),
            _npc("chizuru", 200005, NPC_CHIZURU, (815, 1164), "left", visible=True),
            _obj("narration", 200006, 2, (400, 712), NARRATION_SIZE, visible=False, layer=3, scale=400),
            *[_obj(f"slash_{i}", 200006 + i, 2, (400, 712), NARRATION_SIZE,
                   (i * NARRATION_SIZE[0], 0), visible=False, layer=3, scale=400)
              for i in range(1, SLASH_FRAMES + 1)],
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            {"bgm": BGM_BONDS},  # 400106
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            {"dir": "chizuru", "facing": "up", "sync": True},
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            {"move": "chizuru", "to_pos": (756, 1223), "speed": 14},
            {"dir": "chizuru", "facing": "left", "sync": True},
            {"emote": "hayate", "kind": "exclamation"},
            {"move": "hayate", "to_pos": (697, 1222), "speed": 22},
            {"dir": "hayate", "facing": "right", "sync": True},
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            _say(dm, "210017"),
            _say(dm, "210018"),
            # Map objects cover the field below the dialogue.
            # The next move_map disposes of it without revealing the path again.
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
            {"show": "narration"},
            {"wait": 48},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 16, "layer": 3, "hold": 0},
            *_slash_once(),
            {"bgm_fadeout": 90},
            {"wait": 90},
            _say(dm, "210019"),
            _say(dm, "210020"),
            _say(dm, "210021"),
            {"letterbox": False},
            {"wait": 30},
            _move_map_cmd(8, 12, 13, ebc.DIR_LEFT),
        ],
    }

    spec_sm08 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (12, 13),
        "camera": {"pos": (720, 777)},
        "fade_in": False,
        "fade_out": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 25},
        "letterbox": False,
        "actors": [
            _npc("hayate", 200001, NPC_HAYATE, _p58(940, 721), "left", visible=True),
            _npc("kaede", 200002, NPC_KAEDE, _p58(990, 660), "left", visible=True),
            _npc("choco", 200003, NPC_CHOCO_EMPTY, _p80(1100, 675), "left", size=(80, 80), visible=True),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 6},
            {"parallel": [
                {"move": "hayate", "to_pos": _p58(660, 721), "speed": 15},
                {"move": "kaede", "to_pos": _p58(773, 660), "speed": 14},
                {"move": "choco", "to_pos": _p80(843, 675), "speed": 16},
            ]},
            {"dir": "hayate", "facing": "right", "sync": True},
            {"letterbox": True},
            _say(dm, "210022"),
            _say(dm, "210023"),
            {"bgm": BGM_GRASS1, "bgm_fade": 60},  # Reference 1404.1, after Kaede's reply.
            _say(dm, "210024"),
            _say(dm, "210025"),
            {"parallel": [
                {"camera": {"to_pos": (544, 777), "speed": 14}},
                {"move": "hayate", "to_pos": _p58(483, 723), "speed": 15},
                {"move": "kaede", "to_pos": _p58(661, 667), "speed": 14},
                {"move": "choco", "to_pos": _p80(827, 679), "speed": 10},
            ]},
            {"parallel": [
                {"dir": "hayate", "facing": "left"},
                {"dir": "kaede", "facing": "left"},
                {"dir": "choco", "facing": "left"},
            ]},
            _say(dm, "210026"),
            {"dir": "hayate", "facing": "right", "sync": True},
            _say(dm, "210027"),
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_sm07, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_sm08, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_DARK: assets[FN_DARK]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 397550701 — 현대의 닌자 (297551 sm01 bamboo_grove_lantern, 18 dlgs)
# ---------------------------------------------------------------------------

def build_397550701(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (19, 13),
        "camera": {"pos": (1138, 794)},
        "bgm": BGM_WRONGNESS,  # 400104
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("yuri", 200001, NPC_YURI, _p58(1164, 668), "right", visible=True),
            _npc("ohga", 200002, NPC_OHGA, _p58(1136, 760), "right", visible=True),
            _npc("miyuki", 200003, NPC_MIYUKI, _p58(1257, 690), "left", visible=True),
        ],
        "steps": [
            {"fade": "in", "rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 20},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            {"bgm_fadeout": 60},
            _bmb("miyuki_fade", 1, BMB_LIGHT_WHITE, 1257, 690, scale=95, layer=7, loop=0),
            {"fade": "out", "rgb": (255, 255, 255), "speed": 12, "layer": 3, "hold": 4},
            {"hide": "miyuki", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 0},
            {"emote": "ohga", "kind": "exclamation"},
            _say(dm, "210004"),
            {"parallel": [
                {"dir": "yuri", "facing": "down"},
                {"dir": "ohga", "facing": "up"},
            ]},
            {"emote": "yuri", "kind": "sweat"},
            {"bgm": BGM_GRASS1},  # 400305
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            {"move": "yuri", "to_pos": _p58(1152, 682), "speed": 15},
            {"dir": "yuri", "facing": "down", "sync": True},
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            {"emote": "ohga", "kind": "anger"},
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            {"emote": "ohga", "kind": "sweat"},
            _say(dm, "210017"),
            _say(dm, "210018"),
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }
    return _compile_single_chunk(spec, [], {}, tellers)


# ---------------------------------------------------------------------------
# Scene 6: 397550702 — 자, 닌자의 기술을 (STD 213201 113020100.cpk sm06, 5 dlgs)
# ---------------------------------------------------------------------------

def build_397550702(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    sailor1_p0 = _p58(1213, 2493)
    sailor1_turn = _p58(1154, 2493)
    sailor1_exit = _p58(1154, 3380)
    sailor2_p0 = _p58(1154, 2998)
    sailor2_talk = _p58(1154, 2664)
    sailor2_mid = _p58(1154, 2723)
    sailor2_exit = _p58(1154, 3410)
    yuri_p0 = _p58(1307, 3360)
    yuri_crate = _p58(1307, 2608)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_213201_CPK,
        "start_tile": (21, 49),
        "camera": {"pos": (1244, 2825)},
        "bgm": BGM_GRANDNAV,  # 400105
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("sailor1", 200001, NPC_SAILOR, sailor1_p0, "right", visible=True),
            _npc("sailor2", 200002, NPC_SAILOR, sailor2_p0, "up", visible=True),
            _npc("yuri", 200003, NPC_YURI, yuri_p0, "up", visible=False, layer=3),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
            {"wait": 30},
            {"move": "sailor2", "to_pos": sailor2_talk, "speed": 18},
            {"dir": "sailor2", "facing": "up", "sync": True},
            {"dir": "sailor1", "facing": "down", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            {"letterbox": False},
            {"wait": 15},
            {"parallel": [
                {"move": "sailor1", "to_pos": sailor1_turn, "speed": 18},
                {"move": "sailor2", "to_pos": sailor2_mid, "speed": 18},
            ]},
            {"parallel": [
                {"move": "sailor1", "to_pos": sailor1_exit, "speed": 28},
                {"move": "sailor2", "to_pos": sailor2_exit, "speed": 28},
            ]},
            {"parallel": [
                {"hide": "sailor1"},
                {"hide": "sailor2"},
            ]},
            {"wait": 15},
            {"show": "yuri", "sync": True},
            {"move": "yuri", "to_pos": yuri_crate, "speed": 32},
            {"dir": "yuri", "facing": "left", "sync": True},
            {"letterbox": True},
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            {"letterbox": False},
            _bmb("yuri_poof", 1, BMB_VANISH, 1307, 2595, scale=90, layer=7, loop=0),
            {"fade": "out", "rgb": (255, 255, 255), "speed": 12, "layer": 3, "hold": 4},
            {"hide": "yuri", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 10, "layer": 3, "hold": 0},
            {"bgm_fadeout": 60},
            {"wait": 20},
        ],
    }
    return _compile_single_chunk(spec, [], {}, tellers)


# ---------------------------------------------------------------------------
# Scene 7: 397550801 — 선조를 위해 (297551 sm09 forest_pond_dark, 6 dlgs)
# ---------------------------------------------------------------------------

def build_397550801(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    yuri_pos = _p58(485, 640)
    ohga_pos = _p58(610, 697)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 13),
        "camera": {"pos": (546, 794)},
        "bgm": BGM_TEMPLE2,  # 400324
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("yuri", 200001, NPC_YURI, yuri_pos, "right", visible=True),
            _npc("ohga", 200002, NPC_OHGA, ohga_pos, "left", visible=True),
            _obj("yuri_battle", 200003, 1, _p116_from_58(*yuri_pos), size=(116, 116), image_xy=POSE_YURI_IDLE, visible=False),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            {"dir": "yuri", "facing": "up", "sync": True},
            _say(dm, "210003"),
            {"dir": "yuri", "facing": "down", "sync": True},
            # The music dies away under Yuri's chant, before Ohga reacts.
            {"bgm_fadeout": 60},
            _say(dm, "210004"),
            {"emote": "ohga", "kind": "exclamation"},
            {"wait": 15},
            {"bgm": BGM_TOWER1},  # 400304
            _say(dm, "210005"),
            {"dir": "ohga", "facing": "down", "sync": True},
            {"swap_pose": ("yuri", "yuri_battle")},
            _say(dm, "210006"),
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }
    return _compile_single_chunk(spec, extra_res, {FN_POSE: assets[FN_POSE]}, tellers)


# ---------------------------------------------------------------------------
# Scene 8: 397550802 — 요즘 닌자의 오기 (297551 sm09 forest_pond_dark, 6 dlgs)
# ---------------------------------------------------------------------------

def build_397550802(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    ohga_p0 = _p58(510, 757)
    yuri_p0 = _p58(632, 731)
    ohga_p1 = _p58(511, 930)
    yuri_p1 = _p58(633, 944)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 14),
        "camera": {"pos": (575, 853)},
        "bgm": BGM_FORTRESS1,  # 400320
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("ohga", 200001, NPC_OHGA, ohga_p0, "down", visible=True),
            _npc("yuri", 200002, NPC_YURI, yuri_p0, "left", visible=False),
            _obj("yuri_b0", 200004, 1, _p116_from_58(*yuri_p0), size=(116, 116), image_xy=POSE_YURI_IDLE, visible=True),
            _obj("ohga_b1", 200005, 1, _p116_from_58(*ohga_p1), size=(116, 116), image_xy=POSE_OHGA_IDLE, visible=False),
            _obj("yuri_b1", 200006, 1, _p116_from_58(*yuri_p1), size=(116, 116), image_xy=POSE_YURI_IDLE, visible=False),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"wait": 35},
            {"swap_pose": ("yuri_b0", "yuri")},
            {"dir": "ohga", "facing": "right", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            {"letterbox": False},
            {"dir": "ohga", "facing": "down", "sync": True},
            {"wait": 20},
            {"move": "yuri", "to_pos": yuri_p1, "speed": 22},
            {"swap_pose": ("yuri", "yuri_b1")},
            {"wait": 12},
            {"move": "ohga", "to_pos": ohga_p1, "speed": 20},
            {"swap_pose": ("ohga", "ohga_b1")},
            {"bgm_fadeout": 60},
            {"wait": 10},
        ],
    }
    return _compile_single_chunk(spec, extra_res, {FN_POSE: assets[FN_POSE]}, tellers)


# ---------------------------------------------------------------------------
# Scene 9: 397550803 — 수많은 세월을 넘어 (297551 sm09 forest_pond_dark, 15 dlgs)
# ---------------------------------------------------------------------------

def build_397550803(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 23),
        "camera": {"pos": (575, 1367)},
        "bgm": BGM_PRELUDE,  # 400329
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("ohga", 200001, NPC_OHGA, _p58(544, 1144), "down", visible=True),
            _npc("yuri", 200002, NPC_YURI, _p58(632, 1176), "down", visible=True),
            _npc("miyuki", 200003, NPC_MIYUKI, _p58(491, 1330), "right", visible=True),
            _npc("hayate", 200004, NPC_HAYATE, _p58(664, 1276), "left", visible=True),
            _npc("jiraiya", 200005, NPC_JIRAIYA, _p58(722, 1337), "left", visible=True),
            _npc("chizuru", 200006, NPC_CHIZURU, _p58(663, 1412), "left", visible=True),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _bmb("fam_fade", 1, BMB_LIGHT_WHITE, 680, 1335, scale=125, layer=7, loop=0),
            {"fade": "out", "rgb": (255, 255, 255), "speed": 12, "layer": 3, "hold": 4},
            {"parallel": [
                {"hide": "hayate"},
                {"hide": "jiraiya"},
                {"hide": "chizuru"},
            ]},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 0},
            {"wait": 12},
            _say(dm, "210003"),
            {"move": "yuri", "to_pos": _p58(634, 1304), "speed": 18},
            {"dir": "yuri", "facing": "left", "sync": True},
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            {"bgm_fadeout": 60},
            _bmb("miy_fade", 2, BMB_LIGHT_WHITE, 491, 1330, scale=95, layer=7, loop=0),
            {"fade": "out", "rgb": (255, 255, 255), "speed": 12, "layer": 3, "hold": 4},
            {"hide": "miyuki", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 0},
            {"wait": 15},
            _say(dm, "210008"),
            {"bgm": BGM_VILLAGE},  # 400201
            {"move": "ohga", "to_pos": _p58(539, 1232), "speed": 16},
            {"parallel": [
                {"dir": "ohga", "facing": "down"},
                {"dir": "yuri", "facing": "left"},
            ]},
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            {"dir": "ohga", "facing": "right", "sync": True},
            _say(dm, "210015"),
            {"letterbox": False},
            {"wait": 35},
            {"parallel": [
                {"move": "ohga", "to_pos": _p58(539, 1620), "speed": 14},
                {"move": "yuri", "to_pos": _p58(632, 1620), "speed": 14},
            ]},
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }
    return _compile_single_chunk(spec, [], {}, tellers)


# ---------------------------------------------------------------------------
# Scene 10: 397550901 — 비밀 (STD 271202 171020200.cpk sm07, 20 dlgs)
# ---------------------------------------------------------------------------

def build_397550901(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_SAKR}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_271202_CPK,
        "start_tile": (6, 16),
        "camera": {"pos": (374, 951)},
        "bgm": BGM_TOWN_F,  # 400214
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("ayaka", 200001, NPC_AYAKA, _p58(350, 480), "down", visible=True),
            _obj("sakura", 200002, 1, _p58(376, 1520), size=(58, 58), visible=False, allow_dir_row=True),
            _npc("ohga", 200003, NPC_OHGA, _p58(398, 380), "down", visible=False),
            _npc("yuri", 200004, NPC_YURI, _p58(760, 919), "left", visible=False),
        ],
        "steps": [
            {"dir": "sakura", "facing": "up", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
            {"move": "ayaka", "to_pos": _p58(350, 830), "speed": 22},
            {"dir": "ayaka", "facing": "left", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            {"dir": "ayaka", "facing": "right", "sync": True},
            _say(dm, "210002"),
            {"dir": "ayaka", "facing": "down", "sync": True},
            {"show": "sakura", "sync": True},
            {"wait": 10},
            {"parallel": [
                {"camera": {"to_pos": (374, 1125), "speed": 18}},
                _say(dm, "210003"),
            ]},
            {"move": "sakura", "to_pos": _p58(376, 1057), "speed": 24},
            {"move": "ayaka", "to_pos": _p58(371, 949), "speed": 16},
            {"dir": "ayaka", "facing": "down", "sync": True},
            _say(dm, "210004"),
            _say(dm, "210005"),
            {"move": "ayaka", "to_pos": _p58(350, 886), "speed": 16},
            {"dir": "sakura", "facing": "left", "sync": False},
            {"parallel": [
                {"move": "ayaka", "to_pos": _p58(54, 886), "speed": 23},
                _say(dm, "210006"),
            ]},
            {"hide": "ayaka", "sync": True},
            {"wait": 30},
            {"parallel": [
                {"camera": {"to_pos": (374, 1009), "speed": 15}},
                {"move": "sakura", "to_pos": _p58(376, 853), "speed": 22},
            ]},
            _say(dm, "210007"),
            {"emote": "sakura", "kind": "anger"},
            _say(dm, "210008"),
            {"show": "ohga", "sync": True},
            {"move": "ohga", "to_pos": _p58(398, 718), "speed": 25},
            {"dir": "ohga", "facing": "down", "sync": True},
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            {"show": "yuri", "sync": True},
            {"move": "yuri", "to_pos": _p58(634, 919), "speed": 24},
            {"emote": "yuri", "kind": "exclamation"},
            {"move": "yuri", "to_pos": _p58(487, 919), "speed": 24},
            {"dir": "sakura", "facing": "right", "sync": False},
            {"dir": "ohga", "facing": "right", "sync": True},
            _say(dm, "210015"),
            {"emote": "sakura", "kind": "anger"},
            _say(dm, "210016"),
            {"dir": "ohga", "facing": "down", "sync": False},
            {"dir": "yuri", "facing": "up", "sync": True},
            _say(dm, "210017"),
            _say(dm, "210018"),
            {"dir": "yuri", "facing": "left", "sync": True},
            _say(dm, "210019"),
            _say(dm, "210020"),
            {"letterbox": False},
            {"wait": 60},
            {"move": "yuri", "to_pos": _p58(372, 919), "speed": 24},
            {"parallel": [
                {"move": "yuri", "to_pos": _p58(372, 1660), "speed": 28},
                {"move": "ohga", "to_pos": _p58(428, 1660), "speed": 28},
            ]},
            {"dir": "sakura", "facing": "down", "sync": True},
            {"bgm_fadeout": 60},
            {"wait": 16},
        ],
    }
    return _compile_single_chunk(spec, extra_res, {FN_SAKR: assets[FN_SAKR]}, tellers)


# ---------------------------------------------------------------------------
# Scene 11: 397550902 — 혈통의 우울 (297551 sm11 lakeside_riverbank_clearing, 15 dlgs)
# ---------------------------------------------------------------------------

def build_397550902(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 14),
        "camera": {"pos": (521, 808)},
        "bgm": BGM_BEACH1,  # 400312
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("ohga", 200001, NPC_OHGA, _p58(365, 920), "right", visible=True),
            _npc("yuri", 200002, NPC_YURI, _p58(517, 845), "right", visible=True),
        ],
        "steps": [
            _sunbeams(),
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
            {"parallel": [
                {"camera": {"to_pos": (783, 808), "speed": 14}},
                {"move": "yuri", "to_pos": _p58(782, 845), "speed": 16},
                {"move": "ohga", "to_pos": _p58(724, 920), "speed": 16},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            {"letterbox": False},
            {"emote": "ohga", "kind": "silence"},
            {"parallel": [
                {"camera": {"to_pos": (961, 808), "speed": 14}},
                {"move": "yuri", "to_pos": _p58(988, 679), "speed": 16},
                {"move": "ohga", "to_pos": _p58(960, 766), "speed": 16},
            ]},
            {"parallel": [
                {"dir": "yuri", "facing": "down"},
                {"dir": "ohga", "facing": "up"},
            ]},
            {"letterbox": True},
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            {"emote": "yuri", "kind": "exclamation"},
            _say(dm, "210008"),
            _say(dm, "210009"),
            {"emote": "yuri", "kind": "question"},
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            {"letterbox": False},
            {"parallel": [
                {"move": "yuri", "to_pos": _p58(760, 820), "speed": 20},
                {"move": "ohga", "to_pos": _p58(740, 860), "speed": 20},
            ]},
            {"bgm_fadeout": 60},
            {"wait": 16},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            _end_sunbeams(),
        ],
    }
    return _compile_single_chunk(spec, [], {}, tellers)


# ---------------------------------------------------------------------------
# Scene 12: 397551001 — 과거의 진실 (297551 sm10 forest_pond_sunlit, 18 dlgs)
# ---------------------------------------------------------------------------

def build_397551001(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_VISION}]

    ohga_pos = (462, 560)
    yuri_pos = (432, 619)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 14),
        "camera": {"pos": (552, 826)},
        "bgm": BGM_TEMPLE2,  # 400324
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("ohga", 200001, NPC_OHGA, (320, 560), "right", visible=True),
            _npc("yuri", 200002, NPC_YURI, (290, 619), "right", visible=True),
            *_visions(2, epilogue=False),
            _obj("ohga_battle", 200004, 1, _p116_from_58(*ohga_pos), size=(116, 116), image_xy=POSE_OHGA_IDLE, visible=False, revers=1),
            _obj("yuri_battle", 200005, 1, _p116_from_58(*yuri_pos), size=(116, 116), image_xy=POSE_YURI_IDLE, visible=False, revers=1),
        ],
        "steps": [
            {"dir": "otogiri_dim", "facing": "right"},
            _sunbeams(),
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
            {"parallel": [
                {"move": "ohga", "to_pos": ohga_pos, "speed": 16},
                {"move": "yuri", "to_pos": yuri_pos, "speed": 16},
            ]},
            {"parallel": [
                {"dir": "ohga", "facing": "right"},
                {"dir": "yuri", "facing": "right"},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            {"bgm_fadeout": 60},
            {"se": 24},
            *_vision_fade(("otogiri",), appear=True, frames=12),
            {"bgm": BGM_BOG1},  # 400310
            {"wait": 15},
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            {"bgm_fadeout": 60},
            {"wait": 12},
            {"bgm": BGM_TOWER1},  # 400304
            {"emote": "yuri", "kind": "exclamation"},
            _say(dm, "210016"),
            _say(dm, "210017"),
            # The two equipment sounds bracket Yuri's final reply.
            {"system_se": 4},
            {"swap_pose": ("ohga", "ohga_battle")},
            _say(dm, "210018"),
            {"system_se": 4},
            {"swap_pose": ("yuri", "yuri_battle")},
            {"wait": 18},
            {"bgm_fadeout": 60},
            {"wait": 16},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            _end_sunbeams(),
        ],
    }
    return _compile_single_chunk(spec, extra_res, {FN_POSE: assets[FN_POSE], FN_VISION: assets[FN_VISION]}, tellers)


# ---------------------------------------------------------------------------
# Scene 13: 397551002 — 꿈 그 후 (6-submap finale + sepia flashbacks + title card, 27 dlgs)
# ---------------------------------------------------------------------------

def _pond_visions() -> list[dict[str, Any]]:
    # Miyuki, the three relatives, then Otogiri. All fade out together.
    steps = []
    for wave in (("miyuki",), ("jiraiya", "hayate", "chizuru"), ("otogiri",)):
        steps.extend(_vision_fade(wave, appear=True))
        steps.append({"wait": 90})
    steps.append({"wait": 246})
    steps.extend(_vision_fade(VISIONS, appear=False))
    return steps


def build_397551002(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_SAKR},
        {"id": 2, "name": FN_POSE},
        {"id": 3, "name": FN_SEP},
        {"id": 4, "name": FN_TTL},
        {"id": 5, "name": FN_VISION},
    ]

    # Chunk 0: sm10 (forest_pond_sunlit) — 27 dialogues + silent 5-ancestor pond epilogue
    spec_sm10 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 14),
        "camera": {"pos": (552, 826)},
        "bgm": BGM_BOG1,  # 400310
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("ohga", 200001, NPC_OHGA, (462, 560), "right", visible=True),
            _npc("yuri", 200002, NPC_YURI, (432, 619), "right", visible=True),
            *_visions(5, epilogue=True),
            _obj("sakura", 200004, 1, (220, 718), size=(58, 58), visible=False, allow_dir_row=True),
        ],
        "steps": [
            *[{"dir": name + "_dim", "facing": "right"} for name in VISIONS],
            _sunbeams(),
            {"dir": "sakura", "facing": "right", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            {"bgm_fadeout": 60},
            *_vision_fade(("otogiri",), appear=False, frames=12),
            {"bgm": BGM_TEMPLE2},  # 400324 (continues across montage)
            {"parallel": [
                {"show": "sakura"},
                {"move": "sakura", "to_pos": (408, 718), "speed": 16},
            ]},
            {"parallel": [
                {"dir": "sakura", "facing": "right"},
                {"dir": "ohga", "facing": "down"},
                {"dir": "yuri", "facing": "down"},
            ]},
            _say(dm, "210008"),
            {"parallel": [
                {"move": "ohga", "to_pos": (372, 612), "speed": 16},
                {"move": "yuri", "to_pos": (459, 600), "speed": 16},
            ]},
            {"parallel": [
                {"dir": "ohga", "facing": "down"},
                {"dir": "yuri", "facing": "down"},
            ]},
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            _say(dm, "210017"),
            {"parallel": [
                {"dir": "yuri", "facing": "left"},
                {"dir": "ohga", "facing": "right"},
            ]},
            _say(dm, "210018"),
            _say(dm, "210019"),
            _say(dm, "210020"),
            {"parallel": [
                {"dir": "yuri", "facing": "down"},
                {"dir": "ohga", "facing": "down"},
            ]},
            _say(dm, "210021"),
            _say(dm, "210022"),
            _say(dm, "210023"),
            {"emote": "ohga", "kind": "exclamation"},
            _say(dm, "210024"),
            {"emote": "yuri", "kind": "sweat"},
            _say(dm, "210025"),
            {"parallel": [
                {"move": "yuri", "to_pos": (220, 740), "speed": 26},
                {"move": "ohga", "to_pos": (220, 680), "speed": 26},
            ]},
            {"parallel": [
                {"hide": "yuri"},
                {"hide": "ohga"},
            ]},
            {"wait": 15},
            {"emote": "sakura", "kind": "silence"},
            _say(dm, "210026"),
            _say(dm, "210027"),
            {"letterbox": False},
            {"move": "sakura", "to_pos": (220, 740), "speed": 8},
            {"hide": "sakura", "sync": True},
            {"wait": 120},
            *_pond_visions(),
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 60},
            _end_sunbeams(),
            _move_map_cmd(12, 9, 13, ebc.DIR_RIGHT),
        ],
    }

    # Chunk 1: sm12 (bamboo_grove_twin_jizo) — Yuri & Ohga before the twin Jizo statues (JP 1078..1082s)
    spec_sm12 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 13),
        "camera": {"pos": (546, 794)},
        "bgm": None,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("yuri", 200001, NPC_YURI, _p58(430, 730), "right", visible=True),
            _npc("ohga", 200002, NPC_OHGA, _p58(608, 750), "right", visible=True),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"wait": 210},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
            _move_map_cmd(6, 9, 13, ebc.DIR_UP),
        ],
    }

    # Chunk 2: sm06 (bamboo_dojo_gate_road) — Sepia flashback #1 (JP 1084.7..1093s)
    spec_sm06 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 13),
        "camera": {"pos": (546, 794)},
        "bgm": None,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("jiraiya", 200001, NPC_JIRAIYA, _p58(565, 860), "up", visible=True),
            _npc("chizuru", 200002, NPC_CHIZURU, _p58(495, 940), "up", visible=True),
            _obj("sepia", 200003, 3, (226, 226), size=(320, 568), scale=200, visible=True, layer=3),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
            {"parallel": [
                {"move": "jiraiya", "to_pos": _p58(565, 640), "speed": 6},
                {"move": "chizuru", "to_pos": _p58(495, 720), "speed": 6},
            ]},
            {"wait": 150},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
            _move_map_cmd(4, 23, 19, ebc.DIR_DOWN),
        ],
    }

    # Chunk 3: sm04 (wasteland_dead_tree_ridge) — Sepia flashback #2 (JP 1095.4..1102.4s)
    spec_sm04 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (23, 19),
        "camera": {"pos": (1380, 1148)},
        "bgm": None,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("otogiri", 200001, NPC_OTOGIRI, _p58(1365, 920), "down", visible=True),
            _obj("sepia", 200002, 3, (1060, 580), size=(320, 568), scale=200, visible=True, layer=3),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 15},
            {"move": "otogiri", "to_pos": _p58(1345, 1110), "speed": 6},
            {"wait": 120},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
            _move_map_cmd(8, 11, 13, ebc.DIR_LEFT),
        ],
    }

    # Chunk 4: sm08 (wooden_bridge_river) — Sepia flashback #3 (JP 1104.7..1115.1s)
    spec_sm08 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (11, 13),
        "camera": {"pos": (691, 794)},
        "bgm": None,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("kaede", 200001, NPC_KAEDE, _p58(585, 738), "right", visible=True),
            _npc("hayate", 200002, NPC_HAYATE, _p58(702, 680), "left", visible=True),
            _npc("miyuki", 200003, NPC_MIYUKI, _p58(760, 740), "left", visible=True),
            _npc("choco", 200004, NPC_CHOCO_EMPTY, _p80(905, 710), "left", size=(80, 80), visible=True),
            _obj("sepia", 200005, 3, (371, 226), size=(320, 568), scale=200, visible=True, layer=3),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"parallel": [
                {"move": "hayate", "to_pos": _p58(662, 680), "speed": 6},
                {"move": "miyuki", "to_pos": _p58(722, 740), "speed": 6},
            ]},
            {"wait": 240},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
            _move_map_cmd(0, 9, 28, ebc.DIR_DOWN),
        ],
    }

    # Chunk 5: sm00 (rooftop_mountain_vista) — Yuri & Ohga on roof, Ayaka below, pan up + title card (JP 1117.5..1135s)
    spec_sm00 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297551_CPK,
        "start_tile": (9, 28),
        "camera": {"pos": (546, 1633)},
        "bgm": None,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 45},
        "letterbox": False,
        "actors": [
            _npc("yuri", 200001, NPC_YURI, _p58(514, 1515), "down", visible=True, layer=2),
            _obj("ohga_roof", 200002, 2, _p116(662, 1515), size=(116, 116), image_xy=POSE_OHGA_ROOF, visible=True, layer=2),
            _npc("ayaka", 200003, NPC_AYAKA, _p58(572, 1770), "right", visible=True, layer=2),
            _obj("title_card", 200004, 4, (226, 720), size=(320, 64), scale=200, visible=False, layer=3),
        ],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"parallel": [
                {"move": "ayaka", "to_pos": _p58(630, 1770), "speed": 10},
                {"emote": "yuri", "kind": "smile"},
                {"emote": "ohga_roof", "kind": "smile"},
            ]},
            {"wait": 90},
            {"camera": {"to_pos": (546, 821), "speed": 5}},
            {"wait": 25},
            {"show": "title_card", "sync": True},
            {"wait": 210},
            {"hide": "title_card", "sync": True},
            {"bgm_fadeout": 90},
            {"wait": 25},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_sm10, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_sm12, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_sm06, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_sm04, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_sm08, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_sm00, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {
            FN_SAKR: assets[FN_SAKR],
            FN_POSE: assets[FN_POSE],
            FN_SEP: assets[FN_SEP],
            FN_TTL: assets[FN_TTL],
            FN_VISION: assets[FN_VISION],
        },
        tellers,
    )


# ---------------------------------------------------------------------------
# Gate 1 Strict Verification Harness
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
        if not pfn.startswith("c755p2_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates c755p2_ prefix/<=15 char rule: {pfn!r}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    if ebc.compile_event_bin(doc) != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_imgs = {pfn: Image.open(io.BytesIO(files[pfn])).convert("RGBA") for pfn in expected_pngs}

    # Verify sepia vignette overlay never exceeds alpha 34
    if FN_SEP in png_imgs:
        max_a = int(np.array(png_imgs[FN_SEP])[:, :, 3].max())
        if max_a > 34:
            raise RuntimeError(f"{cpk_path.name}: {FN_SEP} max alpha={max_a} > 34")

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

    if not (scene_links.check(stem, doc) or has_end_scene):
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
    if unused_tellers:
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


def audit_texture_cache_collisions(out_dir: Path, part2_stems: list[str]) -> dict[str, Any]:
    """Verify 0 CCTextureCache PNG filename collisions across Part 2, Part 1, map CPKs, and JP base CPKs."""
    import hashlib

    part2_set = {f"{s}.cpk" for s in part2_stems}
    p2_hashes: dict[str, tuple[str, str]] = {}
    for stem in part2_stems:
        p = out_dir / f"{stem}.cpk"
        pack = cpk.Cpk.load_bytes(p.read_bytes(), encoding="utf-8")
        for e in pack.file_infos():
            if not e.filename.lower().endswith(".png"):
                continue
            h = hashlib.sha256(pack.file_bytes(e.toc_index)).hexdigest()
            prev = p2_hashes.get(e.filename)
            if prev is not None and prev[0] != h:
                raise RuntimeError(f"CCTextureCache collision inside Part 2: {e.filename} differs between {prev[1]} and {p.name}")
            p2_hashes[e.filename] = (h, p.name)

    ext_cpks: list[Path] = [
        MAP_297551_CPK,
        MAP_213201_CPK,
        MAP_271202_CPK,
        JP_PACK / "town1.cpk",
        JP_PACK / "map_common.cpk",
        JP_PACK / "npc1.cpk",
    ]
    for p in sorted(out_dir.glob("39755*.cpk")):
        if p.name not in part2_set:
            ext_cpks.append(p)

    scanned = 0
    collisions: list[str] = []
    for ep in ext_cpks:
        if not ep.is_file():
            continue
        scanned += 1
        pack = cpk.Cpk.load_bytes(ep.read_bytes(), encoding="cp932")
        for e in pack.file_infos():
            if e.filename in p2_hashes:
                collisions.append(f"{e.filename} collides with {ep.name}")
    if collisions:
        raise RuntimeError(f"CCTextureCache external collision(s): {collisions}")
    return {
        "part2_unique_pngs": sorted(p2_hashes.keys()),
        "external_cpks_scanned": scanned,
        "collisions": 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_CPKS_DIR, help=f"Output directory (default: {OUT_CPKS_DIR})")
    ap.add_argument("--no-device", action="store_true", help="Run full static Gate 1 verification without ADB/LDPlayer")
    args = ap.parse_args()

    scenes_by_id = load_part2_dialogues()
    assets = build_custom_assets()
    sub_297551 = ebc.load_submaps_from_map_cpk(MAP_297551_CPK)
    sub_213201 = ebc.load_submaps_from_map_cpk(MAP_213201_CPK)
    sub_271202 = ebc.load_submaps_from_map_cpk(MAP_271202_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[tuple[int, int, int]], list[int]]] = [
        ("397550601", build_397550601(scenes_by_id["397550601"], assets), TEMPLATE_3FILE, [], sub_297551, [5]),
        ("397550602", build_397550602(scenes_by_id["397550602"], assets), TEMPLATE_3FILE, [], sub_297551, [6]),
        ("397550603", build_397550603(scenes_by_id["397550603"], assets), TEMPLATE_4FILE, [FN_POSE], sub_297551, [5, 7]),
        ("397550604", build_397550604(scenes_by_id["397550604"], assets), TEMPLATE_5FILE, [FN_POSE, FN_DARK], sub_297551, [7, 8]),
        ("397550701", build_397550701(scenes_by_id["397550701"], assets), TEMPLATE_3FILE, [], sub_297551, [1]),
        ("397550702", build_397550702(scenes_by_id["397550702"], assets), TEMPLATE_3FILE, [], sub_213201, [6]),
        ("397550801", build_397550801(scenes_by_id["397550801"], assets), TEMPLATE_4FILE, [FN_POSE], sub_297551, [9]),
        ("397550802", build_397550802(scenes_by_id["397550802"], assets), TEMPLATE_4FILE, [FN_POSE], sub_297551, [9]),
        ("397550803", build_397550803(scenes_by_id["397550803"], assets), TEMPLATE_3FILE, [], sub_297551, [9]),
        ("397550901", build_397550901(scenes_by_id["397550901"], assets), TEMPLATE_4FILE, [FN_SAKR], sub_271202, [7]),
        ("397550902", build_397550902(scenes_by_id["397550902"], assets), TEMPLATE_3FILE, [], sub_297551, [11]),
        ("397551001", build_397551001(scenes_by_id["397551001"], assets), TEMPLATE_5FILE, [FN_POSE, FN_VISION], sub_297551, [10]),
        (
            "397551002",
            build_397551002(scenes_by_id["397551002"], assets),
            TEMPLATE_8FILE,
            [FN_SAKR, FN_POSE, FN_SEP, FN_TTL, FN_VISION],
            sub_297551,
            [10, 12, 6, 4, 8, 0],
        ),
    ]

    total_rows = 0
    expected_total = 0
    stems: list[str] = []
    for stem, doc, tpl, pngs, exp_submaps, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, exp_submaps, active_mids, scenes_by_id[stem]["dialogue"])
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        stems.append(stem)
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != 185 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 185)")

    tex_audit = audit_texture_cache_collisions(out_dir, stems)
    print("CCTextureCache audit:", json.dumps(tex_audit, ensure_ascii=False))
    print(
        f"\nGATE 1 (--no-device): 13/13 PASS (WARN=0, FAIL=0) | "
        f"{total_rows}/185 verbatim KO dialogues | 0 JP chars | 0 ASCII commas | "
        f"0 transition flags | {tex_audit['collisions']} CCTextureCache collisions."
    )


if __name__ == "__main__":
    main()
