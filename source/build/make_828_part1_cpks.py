#!/usr/bin/env python3
"""Compile Area 828 (천궁을 누비는 꿈 / 天穹翔ける夢 / Taking to the Skies · Cid) Part 1 scenes (Stages 1-4).

All 9 scenes run on approved custom map CPK `build/out/story_reconstruct/828/29828100.cpk`
and output to `build/out/story_reconstruct/828/cpks/398280xxx.cpk`:
  1. 398280101.cpk (St1 운명적인 만남:       sm00->sm19->sm02, 27 dlgs, BGM 400201->400309, event_title)
  2. 398280102.cpk (St1 대장:                sm01,             32 dlgs, BGM 400212->400309)
  3. 398280201.cpk (St2 새로운 도면:         sm01,             16 dlgs, BGM 400309)
  4. 398280202.cpk (St2 기발한 소녀 JP-only: sm08->sm09,       28 dlgs, BGM 400201->400302)
  5. 398280301.cpk (St3 '꿈의 발족':         sm02,             31 dlgs, BGM 400309->400315->400302->400309, painting)
  6. 398280302.cpk (St3 소집 명령:           sm06->sm07,       18 dlgs, BGM 400212)
  7. 398280303.cpk (St3 전원 집합:           sm10,             20 dlgs, BGM 400201)
  8. 398280401.cpk (St4 양보할 수 없는 마음: sm04->sm03->sm05, 37 dlgs, BGM 400309->400317, EN desktop ref)
  9. 398280402.cpk (St4 깊어지는 우정:       sm05,             28 dlgs, BGM 400317->400318->400302, sepia painting)

Total: 237/237 verbatim KO dialogue lines from:
  - translations/story-reconstruct/828_s1_s2_dialogues.json (103 lines)
  - translations/story-reconstruct/828_s3_s4_dialogues.json (134 lines)

Unique CCTextureCache-safe asset prefix: `c828p1_` (<= 15 chars, zero collisions,
zero 0-alpha used cells, never opaque alpha > 40 over actors).
All character/pose sprites are built 100% deterministically from genuine JP CPKs
(`npc1.cpk`, `map_common.cpk`, `402090103.cpk`, `3219010301.cpk`).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_828_part1_cpks.py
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
from story_walk import enable_walk_cycles  # noqa: E402
from story_backgrounds.fields.field_828 import work_props  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_828_DIR = ROOT / "build" / "out" / "story_reconstruct" / "828"
OUT_CPKS_DIR = OUT_828_DIR / "cpks"
MAP_298281_CPK = OUT_828_DIR / "29828100.cpk"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (>= 15 chars)
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots (>= 15 chars)

# Unique CCTextureCache-safe custom PNG filenames (prefix c828p1_, <= 15 chars)
FN_TITLE = "c828p1_tit.png"   # 14 chars: 640x96 sky-nebula Korean title '천궁을 누비는 꿈'
FN_LID = "c828p1_lid.png"     # 14 chars: 348x232 Season 1 Lid 6x4 walk sheet (map_common.cpk)
FN_POSE = "c828p1_pose.png"   # 15 chars: 464x116 genuine JP CPK pose & blueprint atlas
FN_WORK = "c828p1_work.png"   # Original workshop props, shown per scene and line
FN_P301 = "c828p1_p301.png"   # 15 chars: 320x568 Melete painting frame '꿈의 발족' (alpha<=34 over actors)
FN_P402 = "c828p1_p402.png"   # 15 chars: 320x568 Melete sepia painting frame '깊어지는 우정' (alpha<=34 over actors)

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_VILLAGE = "la201_town_village.acb"         # 400201
BGM_TOWN_O = "la212_la2_a004_town_O.acb"       # 400212
BGM_FOREST1 = "la302_dungeon_forest1.acb"      # 400302
BGM_VOLCANO1 = "la309_dungeon_volcano1.acb"    # 400309
BGM_MOUNTAINS1 = "la315_dungeon_mountains1.acb"  # 400315
BGM_RUINS1 = "la317_dungeon_ruins1.acb"        # 400317
BGM_BARREN1 = "la318_dungeon_barren1.acb"      # 400318

# Verified native NPC IDs (100% matched against npc1.cpk)
NPC_EVAN = 100002500         # 58x58 (232x232) Evan
NPC_CID = 100009800          # 58x58 (232x232) Cid
NPC_MELETE = 100017600       # 58x58 (232x232) Melete
NPC_NAGFLAR = 100017700      # 58x58 (232x232) Nagflar
NPC_FALMA = 100017800        # 58x58 (232x232) Falma
NPC_DWARF = 200103400        # 58x58 (232x232) Blue-armored horned Dwarf
NPC_SHOPKEEPER = 200101030   # 58x58 (232x232) Town shopkeeper (202 sm08)
NPC_PIER_GIRL = 200101100    # 58x58 (232x232) Pier townswoman (302 sm07)
NPC_PIER_MAN = 200101200     # 58x58 (232x232) Pier red-vest townsman (302 sm07)

# Pose & prop atlas coordinates in c828p1_pose.png (464x116, 16x 58x58 cells)
# Row 0 (y=0)
POSE_CID_SCROLL_DN = (0, 0)    # Cid holding blueprint facing front
POSE_CID_SCROLL_UP = (58, 0)   # Cid holding blueprint facing up
POSE_CID_SCROLL_LT = (116, 0)  # Cid holding blueprint facing left
POSE_CID_PUNCH1 = (174, 0)     # Cid fighting fist-ready facing right
POSE_CID_PUNCH2 = (232, 0)     # Cid lunging punch right
POSE_CID_LAUGH = (290, 0)      # Cid laughing
POSE_CID_SHOCK = (348, 0)      # Cid shocked/shouting
POSE_NAG_SHOUT = (406, 0)      # Nagflar arms-raised shouting/cheering
# Row 1 (y=58)
POSE_MEL_WAVE = (0, 58)        # Melete waving right hand
POSE_MEL_SALUTE = (58, 58)     # Melete saluting
POSE_MEL_BRUSH_DN = (116, 58)  # Melete holding brush front
POSE_MEL_BRUSH_UP = (174, 58)  # Melete holding brush up
POSE_MEL_PAINT_R = (232, 58)   # Melete painting swinging brush right
POSE_MEL_PAINT_L = (290, 58)   # Melete painting swinging brush left
POSE_NAG_BRAWL = (348, 58)     # Nagflar lunging left in brawl
PROP_BLUEPRINT = (406, 58)     # Open parchment blueprint prop for forge worktable

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)
PLAQUE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
)
SIG_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\segoesc.ttf"),
    Path(r"C:\Windows\Fonts\georgiai.ttf"),
    Path(r"C:\Windows\Fonts\timesi.ttf"),
    Path(r"C:\Windows\Fonts\ariali.ttf"),
)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Coordinate & actor helpers (calibrated to alpha centroids at scale=186)
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 58x58 scale=186 actor."""
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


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
        d["anime_setting"] = 0
    return d


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


def load_part1_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("828_s1_s2_dialogues.json", "828_s3_s4_dialogues.json"):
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


def _horizontal_shake(power: int, ticks: int) -> list[dict[str, Any]]:
    # 0x11 uses a mode and an explicit stop. With mode 1, a nonzero
    # second byte ("speed") also displaced the field vertically in QA.
    return [
        {"shake": {"power": power, "speed": 0, "duration": 1}},
        {"wait": ticks},
        {"shake": "stop"},
    ]


# ---------------------------------------------------------------------------
# Deterministic Custom Asset Builders (100% genuine JP CPK art + KO banners)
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


def render_title_828_ko_bytes(title: str = "천궁을 누비는 꿈") -> bytes:
    """Render 640x96 sky-violet-to-aqua marbled Korean title matching JP town1.cpk/eventname_828.png."""
    w, h, s = 640, 96, 2
    sw, sh = w * s, h * s
    font_path = next((p for p in TITLE_FONT_CANDIDATES if p.is_file()), None)
    if font_path is None:
        raise FileNotFoundError("No Korean TTF font found for title rendering")
    font = ImageFont.truetype(str(font_path), 52 * s)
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
    tracking = int(2.5 * s)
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

    # Soft dark indigo drop shadow matching eventname_828.png
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(21))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(8)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [8.0, 10.0, 26.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.90, 0.0, 1.0) * 255.0

    # Thick deep navy-black outline + silver-blue rim matching eventname_828.png
    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_silver = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    rim_inner = np.array(mask_bold.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    # Violet-lavender top -> sky periwinkle -> glowing cyan-aqua bottom
    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.22, 0.50, 0.78, 1.0], dtype=np.float32)
    cols = np.array([
        [244, 198, 255],  # pale lavender-white top highlight
        [182, 118, 252],  # vivid sky-violet
        [118, 162, 255],  # periwinkle sky blue
        [ 74, 224, 255],  # bright sky cyan
        [ 44, 252, 244],  # glowing aqua-cyan bottom
    ], dtype=np.float32)
    grad = np.zeros((sh, sw, 3), dtype=np.float32)
    for c in range(3):
        grad[:, :, c] = np.interp(t[:, 0], stops, cols[:, c])[:, None]

    # Deterministic sky-cloud nebula texture
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    cloud = 0.5 + 0.5 * np.sin(xx * 0.048 + np.sin(yy * 0.068) * 2.3) * np.cos(yy * 0.042 - xx * 0.015)
    grad = np.clip(grad + (cloud[:, :, None] - 0.5) * 48.0, 0, 255)

    eroded_up = np.zeros_like(m)
    eroded_up[4:, :] = m[:-4, :]
    top_bevel = np.clip(m - eroded_up, 0.0, 1.0)
    eroded_dn = np.zeros_like(m)
    eroded_dn[:-4, :] = m[4:, :]
    bot_bevel = np.clip(m - eroded_dn, 0.0, 1.0)
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 65.0 - bot_bevel[:, :, None] * 35.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    layer_outer = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_outer[:, :, :3] = [10.0, 14.0, 28.0]
    layer_outer[:, :, 3] = rim_outer * 255.0

    layer_silver = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_silver[:, :, :3] = [120.0, 152.0, 198.0]
    layer_silver[:, :, 3] = rim_silver * 210.0

    layer_inner = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_inner[:, :, :3] = [16.0, 20.0, 42.0]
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


def build_lid_s1_walk_bytes() -> bytes:
    """Repack Season 1 Lid (map_common.cpk/map_character5.png, 448x1600 = 64x64 cells) into 348x232 6x4 walk sheet."""
    src_im = _extract_png_from_cpk(JP_PACK / "map_common.cpk", "map_character5.png")
    src = np.array(src_im, dtype=np.uint8)
    out = np.zeros((232, 348, 4), dtype=np.uint8)
    # Rows 0..3 are static duplicates. Rows 16..19 have the same idle and both strides.
    for r in range(4):
        sy0 = (16 + r) * 64
        for ci in range(6):
            sx0 = ci * 64
            cell = src[sy0 : sy0 + 64, sx0 : sx0 + 64]
            ys = np.where(cell[:, :, 3] > 20)[0]
            xs = np.where(cell[:, :, 3] > 20)[1]
            if len(ys) == 0:
                continue
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            x0, x1 = int(xs.min()), int(xs.max()) + 1
            sub = cell[y0:y1, x0:x1]
            ch, cw = sub.shape[:2]
            if cw > 58 or ch > 58:
                sc = min(58.0 / max(1, cw), 58.0 / max(1, ch))
                nw, nh = max(1, int(round(cw * sc))), max(1, int(round(ch * sc)))
                sub = cv2.resize(sub, (nw, nh), interpolation=cv2.INTER_AREA)
                ch, cw = nh, nw
            dx = (58 - cw) // 2
            dy = max(0, 57 - ch)
            out[r * 58 + dy : r * 58 + dy + ch, ci * 58 + dx : ci * 58 + dx + cw] = sub
    return _png_bytes(out)


def _build_nagflar_shout_cell(nag_sheet: Image.Image) -> Image.Image:
    """Deterministically build 58x58 Nagflar arms-raised shouting pose from genuine npc100017700.png."""
    base = nag_sheet.crop((0, 0, 58, 58)).copy()
    arr = np.array(base, dtype=np.uint8)
    # Slight upward bounce (-2px) on upper body/head for energetic shout silhouette
    bounced = np.zeros_like(arr)
    bounced[0:48, :] = arr[2:50, :]
    bounced[48:58, :] = arr[48:58, :]  # keep ground shadow anchored
    # Extract forearm+glove patches from genuine Nagflar sheet
    l_arm = arr[30:43, 12:20].copy()
    r_arm = arr[30:43, 38:46].copy()
    l_up = l_arm[::-1, :]
    r_up = r_arm[::-1, :]
    # Cleanly remove old lowered arms outside torso (x=10..19 and x=39..48, y=28..45)
    bounced[28:45, 10:19, :] = 0
    bounced[28:45, 39:48, :] = 0
    # Composite raised fists cleanly beside horns
    for patch, x0, y0 in ((l_up, 11, 17), (r_up, 39, 17)):
        ph, pw = patch.shape[:2]
        m = patch[:, :, 3] > 128
        bounced[y0 : y0 + ph, x0 : x0 + pw][m] = patch[m]
    return Image.fromarray(bounced, mode="RGBA")


def _build_nagflar_brawl_cell(nag_sheet: Image.Image) -> Image.Image:
    """Deterministically build 58x58 Nagflar left-lunging brawl pose from genuine npc100017700.png."""
    # Row 2 col 1 = mid-stride facing left
    base = nag_sheet.crop((58, 116, 116, 174)).copy()
    arr = np.array(base, dtype=np.uint8)
    out = np.zeros_like(arr)
    # Lean forward left by 4px on upper body + thrust fist forward left
    out[0:46, 0:54] = arr[0:46, 4:58]
    out[46:58, :] = arr[46:58, :]
    # Forward-thrusting glove pixel cluster from his own hand colors
    fist = arr[33:42, 22:30].copy()
    m = fist[:, :, 3] > 128
    out[28:37, 10:18][m] = fist[m]
    return Image.fromarray(out, mode="RGBA")


def _build_blueprint_prop_cell() -> Image.Image:
    """Build crisp 58x58 open parchment airship blueprint prop for the forge worktable."""
    cell = Image.new("RGBA", (58, 58), (0, 0, 0, 0))
    dr = ImageDraw.Draw(cell)
    # Soft drop shadow
    dr.rectangle([10, 14, 50, 48], fill=(20, 16, 12, 110))
    # Aged cream parchment sheet with rolled edges
    dr.rectangle([8, 12, 48, 46], fill=(224, 206, 168, 255), outline=(104, 82, 54, 255), width=2)
    dr.rectangle([11, 15, 45, 43], fill=(236, 220, 184, 255))
    # Crisp schematic ink lines (hull silhouette + wing grid)
    ink = (96, 78, 58, 225)
    dr.line([(14, 29), (42, 29)], fill=ink, width=1)
    dr.polygon([(16, 29), (24, 22), (38, 24), (42, 29), (36, 35), (22, 35)], outline=ink)
    dr.line([(26, 19), (26, 39)], fill=ink, width=1)
    dr.line([(33, 21), (33, 37)], fill=ink, width=1)
    dr.rectangle([14, 38, 24, 41], fill=(142, 118, 86, 200))
    return cell


def build_pose_atlas_bytes() -> bytes:
    """Build 464x116 genuine JP CPK pose & prop atlas (zero 0-alpha used cells)."""
    cid_sp = _extract_png_from_cpk(JP_PACK / "402090103.cpk", "npc100009801.png")
    mel_sp = _extract_png_from_cpk(JP_PACK / "3219010301.cpk", "npc100017601.png")
    nag_base = _extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100017700.png")

    atlas = Image.new("RGBA", (464, 116), (0, 0, 0, 0))
    # Row 0: Cid poses + Nagflar shout
    atlas.paste(cid_sp.crop((232, 232, 290, 290)), POSE_CID_SCROLL_DN)
    atlas.paste(cid_sp.crop((232, 290, 290, 348)), POSE_CID_SCROLL_UP)
    atlas.paste(cid_sp.crop((232, 348, 290, 406)), POSE_CID_SCROLL_LT)
    atlas.paste(cid_sp.crop((232, 0, 290, 58)), POSE_CID_PUNCH1)
    atlas.paste(cid_sp.crop((232, 116, 290, 174)), POSE_CID_PUNCH2)
    atlas.paste(cid_sp.crop((0, 348, 58, 406)), POSE_CID_LAUGH)
    atlas.paste(cid_sp.crop((232, 464, 290, 522)), POSE_CID_SHOCK)
    atlas.paste(_build_nagflar_shout_cell(nag_base), POSE_NAG_SHOUT)
    # Row 1: Melete painting poses + Nagflar brawl + blueprint prop
    atlas.paste(mel_sp.crop((58, 0, 116, 58)), POSE_MEL_WAVE)
    atlas.paste(mel_sp.crop((116, 0, 174, 58)), POSE_MEL_SALUTE)
    atlas.paste(mel_sp.crop((0, 58, 58, 116)), POSE_MEL_BRUSH_DN)
    atlas.paste(mel_sp.crop((58, 58, 116, 116)), POSE_MEL_BRUSH_UP)
    atlas.paste(mel_sp.crop((0, 116, 58, 174)), POSE_MEL_PAINT_R)
    atlas.paste(mel_sp.crop((116, 116, 174, 174)), POSE_MEL_PAINT_L)
    atlas.paste(_build_nagflar_brawl_cell(nag_base), POSE_NAG_BRAWL)
    atlas.paste(_build_blueprint_prop_cell(), PROP_BLUEPRINT)
    return _png_bytes(np.array(atlas))


def render_melete_painting_overlay(plaque_ko: str, sepia: bool = False) -> bytes:
    """Render 320x568 framed Melete painting overlay (scale=200 -> 640x1136).

    STRICT ALPHA SAFETY:
    - Picture interior (x=16..304, y=108..392) where actors stand has alpha <= 34
      (subtle warm painterly/sepia frost fading to alpha=12 at center) — NEVER > 40!
    - Outer gallery border, ornate brown wooden picture frame, cursive 'Melete' signature,
      and white museum title plaque sit cleanly outside the actor zone.
    - Melete herself renders on layer=4 above this layer=3 overlay.
    """
    w, h = 320, 568
    rgba = np.zeros((h, w, 4), dtype=np.uint8)

    # Frame window geometry in 320x568 space (matches JP 398280301 & 398280402 1:1)
    fx0, fy0, fx1, fy1 = 14, 102, 306, 396  # outer molding
    ix0, iy0, ix1, iy1 = 24, 112, 296, 386  # inner picture window

    # 1. Dark gallery matte outside frame (top & bottom border only, never covering actors inside window)
    rgba[0:fy0, :, :] = [6, 6, 8, 245]
    rgba[fy1:h, :, :] = [6, 6, 8, 245]
    rgba[fy0:fy1, 0:fx0, :] = [6, 6, 8, 245]
    rgba[fy0:fy1, fx1:w, :] = [6, 6, 8, 245]

    # 2. Translucent painterly / sepia mist inside frame (strictly alpha <= 34 over actors!)
    yy, xx = np.mgrid[iy0:iy1, ix0:ix1].astype(np.float32)
    nx = (xx - (ix0 + ix1) * 0.5) / ((ix1 - ix0) * 0.5)
    ny = (yy - (iy0 + iy1) * 0.5) / ((iy1 - iy0) * 0.5)
    edge = np.clip(np.maximum(np.abs(nx), np.abs(ny)), 0.0, 1.0)
    # Soft painterly edge mist: 12 at center -> 34 at inner molding edge (strictly <= 40!)
    win_a = np.clip(12.0 + 22.0 * np.power(edge, 2.2), 10.0, 34.0).astype(np.uint8)
    if sepia:
        # Warm golden-sepia flashback tint
        rgba[iy0:iy1, ix0:ix1, 0] = 212
        rgba[iy0:iy1, ix0:ix1, 1] = 178
        rgba[iy0:iy1, ix0:ix1, 2] = 126
    else:
        # Cool ivory-canvas painterly tint
        rgba[iy0:iy1, ix0:ix1, 0] = 232
        rgba[iy0:iy1, ix0:ix1, 1] = 224
        rgba[iy0:iy1, ix0:ix1, 2] = 210
    rgba[iy0:iy1, ix0:ix1, 3] = win_a

    # 3. Ornate wooden portrait frame (beveled dark/warm walnut molding)
    im = Image.fromarray(rgba, mode="RGBA")
    dr = ImageDraw.Draw(im)
    bevels = [
        (0, (46, 30, 20, 255)),
        (1, (82, 54, 36, 255)),
        (2, (124, 88, 60, 255)),
        (3, (152, 114, 80, 255)),
        (4, (108, 74, 48, 255)),
        (5, (68, 44, 28, 255)),
        (6, (112, 82, 56, 255)),
        (7, (148, 112, 78, 255)),
        (8, (88, 60, 38, 255)),
        (9, (38, 24, 16, 255)),
    ]
    for b, col in bevels:
        dr.rectangle([fx0 + b, fy0 + b, fx1 - 1 - b, fy1 - 1 - b], outline=col, width=1)

    # 4. Cursive 'Melete' signature at bottom-right inside frame corner (non-actor margin)
    sig_path = next((p for p in SIG_FONT_CANDIDATES if p.is_file()), None)
    sig_font = ImageFont.truetype(str(sig_path), 18) if sig_path else ImageFont.load_default()
    sig_txt = "Melete"
    sbb = dr.textbbox((0, 0), sig_txt, font=sig_font)
    sw_t, sh_t = sbb[2] - sbb[0], sbb[3] - sbb[1]
    sx = ix1 - sw_t - 10 - sbb[0]
    sy = iy1 - sh_t - 8 - sbb[1]
    dr.text((sx + 1, sy + 1), sig_txt, font=sig_font, fill=(32, 22, 16, 180))
    dr.text((sx, sy), sig_txt, font=sig_font, fill=(242, 232, 214, 225))

    # 5. White museum plaque below frame with Korean title
    px0, py0, px1, py1 = 96, 412, 224, 444
    dr.rectangle([px0, py0, px1, py1], fill=(242, 242, 242, 255), outline=(140, 140, 148, 255), width=2)
    dr.rectangle([px0 + 3, py0 + 3, px1 - 3, py1 - 3], outline=(200, 200, 208, 255), width=1)
    pfont_path = next((p for p in PLAQUE_FONT_CANDIDATES if p.is_file()), None)
    pfont = ImageFont.truetype(str(pfont_path), 16) if pfont_path else ImageFont.load_default()
    pbb = dr.textbbox((0, 0), plaque_ko, font=pfont)
    pw_t, ph_t = pbb[2] - pbb[0], pbb[3] - pbb[1]
    ptx = (px0 + px1 - pw_t) // 2 - pbb[0]
    pty = (py0 + py1 - ph_t) // 2 - pbb[1]
    dr.text((ptx, pty), plaque_ko, font=pfont, fill=(24, 24, 28, 255))

    return _png_bytes(np.array(im))


def build_custom_assets() -> dict[str, bytes]:
    return {
        FN_TITLE: render_title_828_ko_bytes("천궁을 누비는 꿈"),
        FN_LID: build_lid_s1_walk_bytes(),
        FN_POSE: build_pose_atlas_bytes(),
        FN_WORK: _png_bytes(work_props()),
        FN_P301: render_melete_painting_overlay("꿈의 발족", sepia=False),
        FN_P402: render_melete_painting_overlay("깊어지는 우정", sepia=True),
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
# 1. Scene 398280101 — 운명적인 만남 (sm00->sm19->sm02, 27 dlgs, event_title)
# ---------------------------------------------------------------------------

def build_398280101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_TITLE}, {"id": 2, "name": FN_LID}]

    # Chunk 1: sm00 museum_portrait_gallery (dlgs 210001..210012, BGM 400201 -> 400309)
    # Clamped strictly inside sm00 nonblack x=[232..2141], y=[232..1712]: cam_x=[552..1822], cam_y=[800..1145]
    spec_a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (12, 19),
        "start_dir": "up",
        "camera": {"pos": (724, 1145)},
        "bgm": BGM_VILLAGE,
        "bgm_fade": 20,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _obj("lid", 200001, 2, _p58(754, 1280), (58, 58), (0, 0), visible=True, allow_dir_row=True),
            _npc("evan", 200002, NPC_EVAN, _p58(718, 1760), "up", visible=False),
        ],
        "steps": [
            {"dir": "lid", "facing": "up", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            # Lid runs up ahead into gallery, turns down calling Evan
            {"move": "lid", "to_pos": _p58(754, 1086), "speed": 28},
            {"dir": "lid", "facing": "down", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            # Evan jogs in from offscreen south scolding Lid
            {"show": "evan", "sync": True},
            {"move": "evan", "to_pos": _p58(718, 1340), "speed": 150},
            {"move": "evan", "to_pos": _p58(718, 1182), "speed": 24},
            {"dir": "evan", "facing": "up", "sync": True},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            # Both walk up to Cid's portrait as camera pans up (1145 -> 882)
            {"parallel": [
                {"camera": {"to_pos": (724, 882), "speed": 16}},
                {"move": "lid", "to_pos": _p58(755, 797), "speed": 20},
                {"move": "evan", "to_pos": _p58(691, 807), "speed": 18},
            ]},
            {"parallel": [
                {"dir": "lid", "facing": "up"},
                {"dir": "evan", "facing": "up"},
            ]},
            _say(dm, "210005"),
            {"wait": 8},
            {"dir": "evan", "facing": "right", "sync": True},
            _say(dm, "210006"),
            {"wait": 8},
            {"dir": "lid", "facing": "left", "sync": True},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            {"dir": "evan", "facing": "up", "sync": True},
            _say(dm, "210009"),
            # Camera glances left (724 -> 552 -> 724), then pans all the way right (724 -> 1822) as Lid & Evan walk right
            {"camera": {"to_pos": (552, 882), "speed": 18}},
            {"wait": 12},
            {"camera": {"to_pos": (724, 882), "speed": 18}},
            {"parallel": [
                {"camera": {"to_pos": (1822, 882), "speed": 24}},
                {"move": "evan", "to_pos": _p58(1740, 799), "speed": 24},
                {"move": "lid", "to_pos": _p58(1794, 718), "speed": 24},
            ]},
            {"parallel": [
                {"dir": "evan", "facing": "up"},
                {"dir": "lid", "facing": "up"},
            ]},
            _say(dm, "210010"),
            {"emote": "evan", "kind": "question", "frames": 38, "offset_x": 0, "offset_y": -10},
            _say(dm, "210011"),
            # Camera pans slightly up (882 -> 800) to frame Cid & Dwarves painting; Evan steps up beside Lid
            {"parallel": [
                {"camera": {"to_pos": (1822, 800), "speed": 14}},
                {"move": "evan", "to_pos": _p58(1857, 706), "speed": 18},
            ]},
            {"dir": "evan", "facing": "up", "sync": True},
            _say(dm, "210012"),
            {"wait": 30},
            # Transition into black void flashback narration (sm19); BGM shifts 400201 -> 400309
            {"bgm_fadeout": 60},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 30},
            _move_map_cmd(19, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm19 ending_black_void (dlgs 210013..210016, flashback voiceover on pure black)
    spec_b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 25,
        "fade_in": False,
        "fade_out": False,
        "letterbox": True,
        "actors": [],
        "steps": [
            {"fade": "in", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 10},
            _say(dm, "210013"),
            {"wait": 24},
            _say(dm, "210014"),
            {"wait": 24},
            _say(dm, "210015"),
            {"wait": 24},
            _say(dm, "210016"),
            {"wait": 16},
            # White flash fade out -> dwarf forge entrance (sm02)
            {"letterbox": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 24},
            _move_map_cmd(2, 9, 26, ebc.DIR_UP),
        ],
    }

    # Chunk 3: sm02 dwarf_three_furnace_forge lower hall (dlgs 210017..210027, event_title)
    # Matching map_build_summary 101_p5_jp cam_world=[227, 957] -> cam=(552, 1524)
    spec_c = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 26),
        "start_dir": "up",
        "camera": {"pos": (552, 1524)},
        "bgm": None,  # BGM_VOLCANO1 continues seamlessly
        "fade_in": {"rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 12},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("dw_a", 200010, NPC_DWARF, _p58(459, 1412), "right", visible=True),
            _npc("dw_b", 200011, NPC_DWARF, _p58(549, 1353), "right", visible=True),
            _npc("dw_c", 200012, NPC_DWARF, _p58(632, 1383), "left", visible=True),
            _npc("cid", 200013, NPC_CID, _p58(547, 2160), "up", visible=False),
        ],
        "steps": [
            {"wait": 16},
            # Dwarf A spots Cid arriving with '!' emote (215.0s)
            {"emote": "dw_a", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"letterbox": True},
            _say(dm, "210017"),
            # Cid walks up from offscreen south archway; dwarves look down greeting him
            {"show": "cid", "sync": True},
            {"move": "cid", "to_pos": _p58(547, 1740), "speed": 150},
            {"parallel": [
                {"move": "cid", "to_pos": _p58(547, 1435), "speed": 22},
                {"move": "dw_c", "to_pos": _p58(632, 1413), "speed": 18},
            ]},
            {"parallel": [
                {"dir": "dw_a", "facing": "down"},
                {"dir": "dw_b", "facing": "down"},
                {"dir": "dw_c", "facing": "down"},
                {"dir": "cid", "facing": "up"},
            ]},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            {"move": "dw_c", "to_pos": _p58(603, 1470), "speed": 18},
            {"dir": "dw_c", "facing": "down", "sync": True},
            _say(dm, "210021"),
            {"wait": 8},
            {"dir": "dw_a", "facing": "down", "sync": True},
            _say(dm, "210022"),
            {"wait": 8},
            _say(dm, "210023"),
            {"wait": 8},
            _say(dm, "210024"),
            {"wait": 8},
            _say(dm, "210025"),
            {"wait": 8},
            {"move": "dw_a", "to_pos": _p58(490, 1470), "speed": 18},
            {"dir": "dw_a", "facing": "right", "sync": True},
            _say(dm, "210026"),
            {"wait": 8},
            {"dir": "dw_c", "facing": "down", "sync": True},
            _say(dm, "210027"),
            # All 4 walk north past offscreen edge, then episode title '천궁을 누비는 꿈'
            {"letterbox": False},
            {"parallel": [
                {"move": "dw_b", "to_pos": _p58(548, 840), "speed": 26},
                {"move": "dw_a", "to_pos": _p58(490, 840), "speed": 24},
                {"move": "dw_c", "to_pos": _p58(605, 840), "speed": 24},
                {"move": "cid", "to_pos": _p58(548, 840), "speed": 24},
            ]},
            {"parallel": [
                {"hide": "dw_a"},
                {"hide": "dw_b"},
                {"hide": "dw_c"},
                {"hide": "cid"},
            ]},
            {"wait": 16},
            {"event_title": FN_TITLE, "frames": 150},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_a, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_b, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_c, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_TITLE: assets[FN_TITLE], FN_LID: assets[FN_LID]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 2. Scene 398280102 — 대장 (sm01, 32 dlgs, BGM 400212 -> 400309)
# ---------------------------------------------------------------------------

def build_398280102(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_WORK}]

    # sm01 nonblack x=[232..1085], y=[232..1576]; strictly clamped cam_x=552, cam_y in [800..1009]
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _obj("table", 200014, 2, (294, 783), (290, 232), (0, 116), layer=1, scale=100),
            _obj("blueprint", 200001, 2, (294, 783), (290, 232), (290, 116), visible=False, layer=1, scale=100),
            _npc("cid", 200002, NPC_CID, _p58(532, 765), "down", visible=True),
            _npc("dw1", 200003, NPC_DWARF, _p58(364, 690), "down", visible=True),
            _npc("dw2", 200004, NPC_DWARF, _p58(484, 665), "down", visible=True),
            _npc("dw3", 200005, NPC_DWARF, _p58(626, 710), "down", visible=True),
            _npc("dw4", 200006, NPC_DWARF, _p58(452, 765), "down", visible=True),
            _npc("dw5", 200007, NPC_DWARF, _p58(610, 795), "down", visible=True),
            _npc("dw_a", 200008, NPC_DWARF, _p58(498, 964), "up", visible=True),
            _npc("dw_b", 200009, NPC_DWARF, _p58(352, 1046), "up", visible=True),
            _npc("dw_c", 200010, NPC_DWARF, _p58(469, 1086), "up", visible=True),
            _npc("dw6", 200011, NPC_DWARF, _p58(557, 1071), "up", visible=True),
            _npc("nagflar", 200012, NPC_NAGFLAR, _p58(603, 1660), "up", visible=False),
            _obj("nag_shout", 200013, 1, _p58(603, 966), (58, 58), POSE_NAG_SHOUT, visible=False),
        ],
        "steps": [
            # Opening camera pan down into the molten forge workroom (800 -> 1009, ZERO black borders!)
            {"camera": {"to_pos": (552, 1100), "speed": 14}},
            {"wait": 12},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"swap_pose": ("table", "blueprint")},
            {"wait": 8},
            _say(dm, "210005"),
            # Dwarves react excitedly with '!' emotes (722.7s)
            {"parallel": [
                {"emote": "dw1", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
                {"emote": "dw3", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
                {"emote": "dw_b", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
                {"emote": "dw6", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
            ]},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            # Nagflar interrupts! BGM shifts 400212 -> 400309
            {"bgm_fadeout": 60},
            {"bgm": BGM_VOLCANO1, "fade": 15},
            _say(dm, "210009"),
            # Simultaneous '!' emotes across the room (746.4s) as Nagflar marches in!
            {"show": "nagflar", "sync": True},
            {"move": "nagflar", "to_pos": _p58(603, 1240), "speed": 150},
            {"parallel": [
                {"move": "nagflar", "to_pos": _p58(603, 966), "speed": 26},
                {"emote": "dw1", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
                # The upper marker clips against the status bar at the peak of its bounce.
                {"emote": "dw2", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": 22},
                {"emote": "dw3", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
                {"emote": "dw4", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
                {"emote": "dw5", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
                {"emote": "dw_a", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
                {"emote": "dw_b", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
                {"emote": "dw_c", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
                {"emote": "dw6", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
            ]},
            # Lower dwarves shift left slightly to clear space for Nagflar
            {"parallel": [
                {"move": "dw_b", "to_pos": _p58(323, 1055), "speed": 22},
                {"move": "dw_c", "to_pos": _p58(439, 1095), "speed": 22},
                {"move": "dw6", "to_pos": _p58(527, 1081), "speed": 22},
                {"dir": "dw_a", "facing": "right"},
            ]},
            {"emote": "dw5", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            # Nagflar explodes in anger -> shake (781.2s) + arms-raised shouting pose!
            *_horizontal_shake(4, 32),
            _say(dm, "210015"),
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            {"swap_pose": ("nag_shout", "nagflar")},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            {"dir": "nagflar", "facing": "left", "sync": True},
            _say(dm, "210021"),
            {"emote": "dw_a", "kind": "panic_sweat", "frames": 30, "offset_x": 0, "offset_y": -10},
            _say(dm, "210022"),
            # Nagflar bellows with big shake (827.2s) -> all dwarves flee!
            *_horizontal_shake(5, 92),
            _say(dm, "210023"),
            # JP s1 829.4..831.5s. The four above the worktable leave north.
            # The other five turn into the clear lanes before going south.
            {"parallel": [
                {"move": "dw1", "to_pos": _p58(346, 440), "speed": 38},
                {"move": "dw2", "to_pos": _p58(510, 440), "axis_order": 1, "speed": 38},
                {"move": "dw3", "to_pos": _p58(672, 440), "axis_order": 1, "speed": 38},
                {"move": "dw4", "to_pos": _p58(428, 440), "speed": 38},
                {"move": "dw5", "to_pos": _p58(669, 1660), "axis_order": 1, "speed": 38},
                {"move": "dw_a", "to_pos": _p58(548, 1660), "axis_order": 1, "speed": 40},
                {"move": "dw_b", "to_pos": _p58(485, 1660), "axis_order": 1, "speed": 40},
                {"move": "dw_c", "to_pos": _p58(546, 1660), "axis_order": 1, "speed": 40},
                {"move": "dw6", "to_pos": _p58(637, 1660), "axis_order": 1, "speed": 40},
            ]},
            {"parallel": [
                {"hide": "dw1"}, {"hide": "dw2"}, {"hide": "dw3"}, {"hide": "dw4"}, {"hide": "dw5"},
                {"hide": "dw_a"}, {"hide": "dw_b"}, {"hide": "dw_c"}, {"hide": "dw6"},
            ]},
            # Nagflar steps up beside the table to confront Cid directly
            {"move": "nagflar", "to_pos": _p58(603, 880), "speed": 20},
            {"dir": "nagflar", "facing": "up", "sync": True},
            _say(dm, "210024"),
            {"wait": 8},
            _say(dm, "210025"),
            {"wait": 8},
            _say(dm, "210026"),
            {"wait": 8},
            _say(dm, "210027"),
            {"wait": 8},
            {"dir": "nagflar", "facing": "left", "sync": True},
            _say(dm, "210028"),
            {"wait": 8},
            _say(dm, "210029"),
            # Nagflar roars with shake (870.6s) and storms out south
            {"dir": "nagflar", "facing": "up", "sync": True},
            *_horizontal_shake(5, 96),
            _say(dm, "210030"),
            {"move": "nagflar", "to_pos": _p58(603, 1660), "speed": 34},
            {"hide": "nagflar", "sync": True},
            {"wait": 45},
            # Cid left alone, silence (...) emote (881.4s)
            {"emote": "cid", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            _say(dm, "210031"),
            {"wait": 10},
            _say(dm, "210032"),
            {"wait": 20},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_WORK: assets[FN_WORK]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 3. Scene 398280201 — 새로운 도면 (sm01, 16 dlgs, BGM 400309)
# ---------------------------------------------------------------------------

def build_398280201(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_WORK}]

    # sm01 clamped: cam_x in [552..766], cam_y in [800..1009] (ZERO black strips!)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (13, 15),
        "start_dir": "left",
        "camera": {"pos": (766, 872)},
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _obj("table", 200007, 2, (294, 783), (290, 232), (0, 348), layer=1, scale=100),
            _obj("papers", 200001, 2, (294, 783), (290, 232), (290, 348), visible=False, layer=1, scale=100),
            _npc("cid", 200002, NPC_CID, _p58(525, 765), "left", visible=True),
            _npc("dw_a", 200003, NPC_DWARF, _p58(452, 668), "down", visible=True),
            _npc("dw_b", 200004, NPC_DWARF, _p58(490, 718), "left", visible=True),
            _npc("dw_c", 200005, NPC_DWARF, _p58(476, 774), "left", visible=True),
            _npc("nagflar", 200006, NPC_NAGFLAR, _p58(455, 1620), "up", visible=False),
        ],
        "steps": [
            # Camera pans left (766 -> 552) and down (872 -> 960) onto Cid & 3 dwarves
            {"camera": {"to_pos": (552, 872), "speed": 22}},
            {"camera": {"to_pos": (552, 960), "speed": 18}},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            # JP s2: unlike s1, Cid lays out a book and loose sheets.
            {"parallel": [
                {"swap_pose": ("table", "papers")},
                {"dir": "cid", "facing": "down"},
                {"dir": "dw_b", "facing": "down"},
                {"dir": "dw_c", "facing": "down"},
            ]},
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            {"dir": "cid", "facing": "left", "sync": True},
            _say(dm, "210006"),
            {"wait": 8},
            {"parallel": [
                {"dir": "dw_b", "facing": "left"},
                {"dir": "dw_c", "facing": "left"},
            ]},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            # Nagflar's shout + shake (138.47s)! Nagflar steps into forge from offscreen south
            *_horizontal_shake(5, 108),
            {"parallel": [
                {"dir": "dw_b", "facing": "down"},
                {"dir": "dw_a", "facing": "left"},
            ]},
            {"show": "nagflar", "sync": True},
            {"move": "nagflar", "to_pos": _p58(455, 1240), "speed": 150},
            {"move": "nagflar", "to_pos": _p58(455, 965), "speed": 30},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"move": "nagflar", "to_pos": _p58(455, 1620), "speed": 34},
            {"hide": "nagflar", "sync": True},
            # JP s2 156.4..158.3s. Two go around the right end of the table
            # before the third dwarf speaks. He follows after line 14.
            {"parallel": [
                {"emote": "dw_a", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
                {"emote": "dw_b", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
                {"emote": "dw_c", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            ]},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            {"parallel": [
                {"move": "dw_a", "to_pos": _p58(698, 1620), "axis_order": 1, "speed": 40},
                {"move": "dw_c", "to_pos": _p58(698, 1620), "axis_order": 1, "speed": 40},
            ]},
            {"parallel": [{"hide": "dw_a"}, {"hide": "dw_c"}]},
            _say(dm, "210014"),
            {"move": "dw_b", "to_pos": _p58(620, 1620), "speed": 40},
            {"hide": "dw_b", "sync": True},
            {"wait": 12},
            {"dir": "cid", "facing": "down", "sync": True},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            {"wait": 20},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_WORK: assets[FN_WORK]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 4. Scene 398280202 — 기발한 소녀 (JP-only, sm08->sm09, 28 dlgs)
# ---------------------------------------------------------------------------

def build_398280202(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm08 town_shop_interior (dlgs 210001..210003, BGM 400201)
    spec_a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_VILLAGE,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("shop", 200001, NPC_SHOPKEEPER, _p58(536, 548), "down", visible=True),
            _npc("cid", 200002, NPC_CID, _p58(547, 675), "up", visible=True),
        ],
        "steps": [
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            # Cid turns down and exits shop
            {"letterbox": False},
            {"move": "cid", "to_pos": _p58(547, 795), "speed": 20},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
            _move_map_cmd(9, 9, 15, ebc.DIR_UP),
        ],
    }

    # Chunk 2: sm09 village_banner_road (dlgs 210004..210028, BGM 400201 -> 400302)
    # Matching map_build_summary 202_p1_jp cam_world=[228, 342] -> cam=(552, 910) -> pans up to (552, 800)
    spec_b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 15),
        "start_dir": "up",
        "camera": {"pos": (552, 1127)},
        "bgm": None,  # BGM_VILLAGE continues seamlessly
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("cid", 200010, NPC_CID, _p58(555, 1069), "up", visible=True),
            _obj("cid_scroll_up", 200011, 1, _p58(555, 746), (58, 58), POSE_CID_SCROLL_UP, visible=False),
            _obj("cid_scroll_dn", 200012, 1, _p58(555, 746), (58, 58), POSE_CID_SCROLL_DN, visible=False),
            _npc("melete", 200013, NPC_MELETE, _p58(690, 544), "left", visible=False),
            _obj("mel_brush_up", 200014, 1, _p58(545, 609), (58, 58), POSE_MEL_BRUSH_UP, visible=False),
            _obj("mel_wave_mid", 200015, 1, _p58(545, 609), (58, 58), POSE_MEL_WAVE, visible=False),
            _obj("mel_brush", 200016, 1, _p58(545, 609), (58, 58), POSE_MEL_BRUSH_DN, visible=False),
            _obj("mel_wave", 200017, 1, _p58(545, 440), (58, 58), POSE_MEL_WAVE, visible=False),
        ],
        "steps": [
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            # The northward pan reveals Melete already standing beside the road.
            {"show": "melete", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (552, 896), "speed": 18}},
                {"move": "cid", "to_pos": _p58(555, 746), "speed": 18},
            ]},
            {"dir": "cid", "facing": "right", "sync": True},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            # Cid confusion/gloom emote (630.5s); Melete looks up daydreaming
            {"parallel": [
                {"dir": "cid", "facing": "up"},
                {"dir": "melete", "facing": "up"},
            ]},
            {"emote": "cid", "kind": "gloom", "frames": 45, "offset_x": 0, "offset_y": -10},
            _say(dm, "210010"),
            # Melete steps directly in front of Cid!
            {"move": "melete", "to_pos": _p58(545, 609), "speed": 22},
            {"dir": "melete", "facing": "down", "sync": True},
            _say(dm, "210011"),
            # Cid surprised '!' emote (642.7s) & BGM shifts 400201 -> 400302
            {"emote": "cid", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
            {"bgm_fadeout": 60},
            {"bgm": BGM_FOREST1, "fade": 15},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            # Cid sweatdrop emote (674.5s)
            {"emote": "cid", "kind": "sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
            _say(dm, "210018"),
            {"wait": 8},
            {"swap_pose": ("cid", "cid_scroll_up")},
            _say(dm, "210019"),
            # Melete flourishes brush & waves finishing the easy-to-understand blueprint!
            {"swap_pose": ("melete", "mel_brush")},
            {"wait": 12},
            {"swap_pose": ("mel_brush", "mel_brush_up")},
            {"wait": 12},
            {"swap_pose": ("mel_brush_up", "mel_wave_mid")},
            {"wait": 12},
            {"swap_pose": ("mel_wave_mid", "mel_brush")},
            _say(dm, "210020"),
            {"wait": 8},
            {"swap_pose": ("cid_scroll_up", "cid_scroll_dn")},
            _say(dm, "210021"),
            # Cid silence (...) emote (710.5s) admiring the blueprint
            {"emote": "cid_scroll_dn", "kind": "silence", "frames": 45, "offset_x": 0, "offset_y": -10},
            _say(dm, "210022"),
            {"wait": 8},
            _say(dm, "210023"),
            {"wait": 8},
            {"swap_pose": ("cid_scroll_dn", "cid")},
            {"swap_pose": ("mel_brush", "melete")},
            _say(dm, "210024"),
            {"wait": 8},
            _say(dm, "210025"),
            {"wait": 8},
            _say(dm, "210026"),
            # Camera pans up (910 -> 800) as Melete walks north, turns waving '차오.', and exits
            {"parallel": [
                {"camera": {"to_pos": (552, 800), "speed": 14}},
                {"move": "melete", "to_pos": _p58(545, 440), "speed": 20},
            ]},
            {"swap_pose": ("melete", "mel_wave")},
            _say(dm, "210027"),
            {"swap_pose": ("mel_wave", "melete")},
            {"move": "melete", "to_pos": _p58(545, 140), "speed": 26},
            {"hide": "melete", "sync": True},
            {"wait": 14},
            _say(dm, "210028"),
            {"wait": 20},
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
# 5. Scene 398280301 — '꿈의 발족' (sm02, 31 dlgs, Melete painting overlay)
# ---------------------------------------------------------------------------

def build_398280301(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_P301}]

    # sm02 strictly clamped inside nonblack y=[800..1179]: cam=(552, 820) -> (552, 1052) (ZERO black borders!)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (552, 820)},
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("cid", 200001, NPC_CID, _p58(538, 695), "up", visible=True),
            _obj("cid_scroll", 200002, 1, _p58(538, 695), (58, 58), POSE_CID_SCROLL_LT, visible=False, revers=1),
            _npc("dw1", 200003, NPC_DWARF, _p58(465, 519), "down", visible=True),
            _npc("dw2", 200004, NPC_DWARF, _p58(545, 488), "down", visible=True),
            _npc("dw3", 200005, NPC_DWARF, _p58(602, 564), "down", visible=True),
            _npc("dw4", 200006, NPC_DWARF, _p58(333, 541), "right", visible=True),
            _npc("dw5", 200007, NPC_DWARF, _p58(375, 691), "right", visible=True),
            _npc("dw6", 200008, NPC_DWARF, _p58(748, 657), "left", visible=True),
            _npc("nagflar", 200009, NPC_NAGFLAR, _p58(630, 1480), "up", visible=False),
            _obj("nag_shout", 200010, 1, _p58(618, 714), (58, 58), POSE_NAG_SHOUT, visible=False),
            # The painter stays in front of the picture during the reveal.
            _npc("melete", 200011, NPC_MELETE, _p58(543, 1480), "up", visible=False, layer=3),
            _obj("mel_paint_r", 200012, 1, _p58(702, 720), (58, 58), POSE_MEL_PAINT_R, visible=False, layer=3),
            _obj("mel_paint_l", 200013, 1, _p58(399, 529), (58, 58), POSE_MEL_PAINT_L, visible=False, layer=3),
            _obj("mel_brush", 200014, 1, _p58(543, 1203), (58, 58), POSE_MEL_BRUSH_DN, visible=False, layer=3),
            # Framed painting overlay (320x568 @ scale=200 = 640x1136 centered on cam=(552, 820) -> tl=(232, 252))
            _obj("painting_301", 200015, 2, (232, 252), (320, 568), (0, 0), visible=False, layer=2, scale=200),
        ],
        "steps": [
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            # Nagflar storms in from bottom-right; dwarves react with simultaneous '!' emotes (74.9s)
            {"show": "nagflar", "sync": True},
            {"move": "nagflar", "to_pos": _p58(630, 1080), "speed": 150},
            {"move": "nagflar", "to_pos": _p58(618, 714), "speed": 28},
            {"dir": "nagflar", "facing": "left", "sync": True},
            _say(dm, "210003"),
            {"parallel": [
                {"dir": "dw1", "facing": "down"},
                {"dir": "dw2", "facing": "down"},
                {"dir": "dw3", "facing": "down"},
                {"dir": "dw6", "facing": "left"},
                {"emote": "dw1", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
                {"emote": "dw3", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
                {"emote": "dw6", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
            ]},
            _say(dm, "210004"),
            {"wait": 8},
            {"dir": "cid", "facing": "right", "sync": True},
            {"swap_pose": ("cid", "cid_scroll")},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            # Nagflar stunned by Melete's blueprint ('!' emote at 100.1s), gazes up studying it
            {"dir": "nagflar", "facing": "up", "sync": True},
            {"emote": "nagflar", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"swap_pose": ("cid_scroll", "cid")},
            # Triumphant BGM shift 400309 -> 400315 (116.9s)! Nagflar raises arms cheering!
            {"bgm_fadeout": 60},
            {"bgm": BGM_MOUNTAINS1, "fade": 15},
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            {"swap_pose": ("nag_shout", "nagflar")},
            {"dir": "nagflar", "facing": "left", "sync": True},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 8},
            _say(dm, "210022"),
            # Melete dashes in and paints the iconic '꿈의 발족' framed portrait (173..189s)!
            {"bgm_fadeout": 60},
            {"bgm": BGM_FOREST1, "fade": 15},
            {"letterbox": False},
            {"show": "melete", "sync": True},
            {"move": "melete", "to_pos": _p58(543, 841), "speed": 36},
            # JP 174.9–180.1: cut between the two poses, never through the crowd.
            {"wait": 42},
            {"hide": "melete", "sync": True},
            {"wait": 20},
            {"show": "mel_paint_l", "sync": True},
            {"wait": 68},
            {"hide": "mel_paint_l", "sync": True},
            {"wait": 38},
            {"show": "mel_paint_r", "sync": True},
            {"wait": 78},
            {"hide": "mel_paint_r", "sync": True},
            {"move": "melete", "to_pos": _p58(543, 1203), "speed": 0},
            # Display framed painting overlay (alpha<=34 over actors!) with plaque '꿈의 발족'
            {"fade": "out", "rgb": (255, 255, 255), "speed": 18, "layer": 3, "hold": 2},
            {"show": "painting_301", "sync": True},
            {"show": "mel_brush", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 14, "layer": 3, "hold": 0},
            {"wait": 140},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 18, "layer": 3, "hold": 2},
            {"hide": "painting_301", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 14, "layer": 3, "hold": 0},
            {"swap_pose": ("mel_brush", "melete")},
            # Camera pans down (820 -> 1052) as Cid & Nagflar notice Melete below; BGM returns 400309
            {"bgm_fadeout": 60},
            {"bgm": BGM_VOLCANO1, "fade": 15},
            {"parallel": [
                {"camera": {"to_pos": (552, 1052), "speed": 18}},
                {"dir": "cid", "facing": "down"},
                {"dir": "nagflar", "facing": "down"},
                {"move": "melete", "to_pos": _p58(543, 849), "speed": 20},
            ]},
            {"dir": "melete", "facing": "up", "sync": True},
            {"letterbox": True},
            _say(dm, "210023"),
            {"wait": 8},
            _say(dm, "210024"),
            {"wait": 8},
            _say(dm, "210025"),
            {"wait": 8},
            _say(dm, "210026"),
            # Nagflar anger/exclamation emote (212.7s)
            {"emote": "nagflar", "kind": "anger", "frames": 36, "offset_x": 0, "offset_y": -10},
            _say(dm, "210027"),
            {"wait": 8},
            _say(dm, "210028"),
            {"wait": 8},
            _say(dm, "210029"),
            {"wait": 8},
            _say(dm, "210030"),
            # Nagflar delighted ('!' emote at 233.0s) -> arms raised cheering!
            {"emote": "nagflar", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210031"),
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_P301: assets[FN_P301]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 6. Scene 398280302 — 소집 명령 (sm06->sm07, 18 dlgs, BGM 400212)
# ---------------------------------------------------------------------------

def build_398280302(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm06 dwarf_workshop_office (dlgs 210001..210009)
    # Matching pan_bounds_world: cam_x in [552..725], cam_y in [800..988]
    spec_a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (12, 13),
        "start_dir": "down",
        "camera": {"pos": (725, 800)},
        "bgm": BGM_TOWN_O,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("nagflar", 200001, NPC_NAGFLAR, _p58(729, 735), "down", visible=True),
            _obj("nag_shout", 200002, 1, _p58(729, 735), (58, 58), POSE_NAG_SHOUT, visible=False),
            _npc("dw_weld", 200003, NPC_DWARF, _p58(431, 1047), "up", visible=True),
        ],
        "steps": [
            # Camera pans down (800 -> 988) then left (725 -> 552) to Welding Dwarf
            {"camera": {"to_pos": (725, 988), "speed": 18}},
            {"camera": {"to_pos": (552, 988), "speed": 22}},
            {"emote": "dw_weld", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"letterbox": True},
            _say(dm, "210001"),
            {"emote": "dw_weld", "kind": "exclamation", "frames": 24, "offset_x": 0, "offset_y": -10},
            # Welding Dwarf hurries right & up to Nagflar's desk as camera tracks right & up (552,988 -> 725,814)
            {"parallel": [
                {"camera": {"to_pos": (725, 988), "speed": 22}},
                {"move": "dw_weld", "to_pos": _p58(729, 1047), "speed": 26},
            ]},
            {"parallel": [
                {"camera": {"to_pos": (725, 814), "speed": 20}},
                {"move": "dw_weld", "to_pos": _p58(729, 874), "speed": 24},
            ]},
            {"dir": "dw_weld", "facing": "up", "sync": True},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210005"),
            # The full pulse starts at 613.2s, before its strongest motion.
            *_horizontal_shake(4, 76),
            _say(dm, "210006"),
            {"swap_pose": ("nag_shout", "nagflar")},
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            # JP s3 634.5..635.2s. Clear the sword table on its right,
            # then turn east below the armour rack.
            {"letterbox": False},
            {"move": "dw_weld", "to_pos": _p58(833, 1230), "axis_order": 1, "speed": 38},
            {"move": "dw_weld", "to_pos": _p58(1120, 1230), "speed": 38},
            {"hide": "dw_weld", "sync": True},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
            _move_map_cmd(7, 9, 19, ebc.DIR_UP),
        ],
    }

    # Chunk 2: sm07 port_town_harbor_pier (dlgs 210010..210018, BGM 400212 continues)
    # Clamped strictly inside sm07 nonblack y=[800..1145]: cam=(552, 1145) -> (552, 800) (ZERO black borders!)
    spec_b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 19),
        "start_dir": "up",
        "camera": {"pos": (552, 1145)},
        "bgm": None,  # BGM_TOWN_O continues seamlessly
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("pier_girl", 200010, NPC_PIER_GIRL, _p58(300, 418), "right", visible=True),
            _npc("pier_man", 200011, NPC_PIER_MAN, _p58(602, 394), "down", visible=True),
            _npc("dw_polish", 200012, NPC_DWARF, _p58(701, 733), "left", visible=True),
            _npc("nagflar", 200013, NPC_NAGFLAR, _p58(549, 1020), "up", visible=True),
            _obj("nag_shout", 200014, 1, _p58(549, 738), (58, 58), POSE_NAG_SHOUT, visible=False),
        ],
        "steps": [
            # Camera pans up harbor pier (1145 -> 800) as Nagflar walks up to Polishing Dwarf
            {"parallel": [
                {"camera": {"to_pos": (552, 800), "speed": 20}},
                {"move": "nagflar", "to_pos": _p58(549, 738), "speed": 22},
            ]},
            {"dir": "nagflar", "facing": "right", "sync": True},
            {"letterbox": True},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210015"),
            {"wait": 8},
            {"emote": "dw_polish", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
            _say(dm, "210016"),
            {"swap_pose": ("nag_shout", "nagflar")},
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            # JP s3 689.1..690.2s fades at the counter with both still there.
            {"wait": 16},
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
# 7. Scene 398280303 — 전원 집합 (sm10, 20 dlgs, BGM 400201)
# ---------------------------------------------------------------------------

def build_398280303(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # sm10 strictly clamped inside nonblack x=[232..1762], y=[232..2357]:
    # cam_x in [552..1443], cam_y in [800..1790] (ZERO black borders!)
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (18, 19),
        "start_dir": "up",
        "camera": {"pos": (1040, 1132)},
        "bgm": BGM_VILLAGE,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("nagflar", 200001, NPC_NAGFLAR, _p58(1041, 1080), "up", visible=True),
            _obj("nag_shout", 200002, 1, _p58(1041, 927), (58, 58), POSE_NAG_SHOUT, visible=False),
            _npc("dw_trip", 200003, NPC_DWARF, _p58(1205, 788), "right", visible=True),
            # JP s3 859.6s: Falma starts in the clearing, beside the right tree.
            _npc("falma", 200004, NPC_FALMA, _p58(1036, 1755), "up", visible=True),
        ],
        "steps": [
            # Camera pans up to clearing (1040, 1132 -> 1040, 1004) as Nagflar enters
            {"parallel": [
                {"camera": {"to_pos": (1040, 1004), "speed": 18}},
                {"move": "nagflar", "to_pos": _p58(1041, 927), "speed": 22},
            ]},
            # Camera sweeps around camp searching for the dwarf (campfire -> cottage -> back to clearing)
            {"camera": {"to_pos": (1443, 800), "speed": 28}},
            {"wait": 18},
            {"camera": {"to_pos": (552, 800), "speed": 30}},
            {"wait": 12},
            {"camera": {"to_pos": (552, 1004), "speed": 26}},
            {"camera": {"to_pos": (1040, 1004), "speed": 28}},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            # Out-of-town Dwarf walks over to face Nagflar
            {"move": "dw_trip", "to_pos": _p58(1037, 807), "speed": 22},
            {"dir": "dw_trip", "facing": "down", "sync": True},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210007"),
            {"swap_pose": ("nag_shout", "nagflar")},
            {"dir": "nagflar", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210008"),
            {"dir": "nagflar", "facing": "up", "sync": True},
            {"wait": 8},
            # Mysterious eavesdropper '???' reacts! Camera pans down-left into forest canopy and back (857..866s)
            _say(dm, "210009"),
            {"letterbox": False},
            {"camera": {"to_pos": (1040, 1790), "speed": 36}},
            # 860..862.3s: follow her behind the canopy, then one short step north.
            # Keep this position for the second reveal after line 18.
            {"parallel": [
                {"camera": {"to_pos": (692, 1790), "speed": 32}},
                {"move": "falma", "to_pos": _p58(690, 1755), "speed": 32},
            ]},
            {"move": "falma", "to_pos": _p58(690, 1726), "speed": 12},
            {"dir": "falma", "facing": "up", "sync": True},
            {"wait": 20},
            {"camera": {"to_pos": (692, 1004), "speed": 38}},
            {"camera": {"to_pos": (1040, 1004), "speed": 36}},
            {"letterbox": True},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            # Both walk off south past offscreen edge; camera pans down-left to reveal Falma in the trees (921..925s)
            {"letterbox": False},
            {"parallel": [
                {"move": "nagflar", "to_pos": _p58(1041, 1660), "speed": 32},
                {"move": "dw_trip", "to_pos": _p58(1037, 1660), "speed": 30},
            ]},
            {"parallel": [{"hide": "nagflar"}, {"hide": "dw_trip"}]},
            {"camera": {"to_pos": (1040, 1790), "speed": 36}},
            {"camera": {"to_pos": (692, 1790), "speed": 34}},
            {"letterbox": True},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            # Falma silence (...) emote (934.5s) gazing up at the sky
            {"emote": "falma", "kind": "silence", "frames": 45, "offset_x": 0, "offset_y": -10},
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
# 8. Scene 398280401 — 양보할 수 없는 마음 (sm04->sm03->sm05, 37 dlgs, EN desktop)
# ---------------------------------------------------------------------------

def build_398280401(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm04 airship_hangar_dock (0 dlgs, opening dock shot -> pan down into corridor)
    # Clamped strictly inside sm04 nonblack y=[800..897] (ZERO black borders!)
    spec_a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 812)},
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("dw1", 200001, NPC_DWARF, _p58(410, 585), "right", visible=True),
            _npc("dw2", 200002, NPC_DWARF, _p58(722, 563), "down", visible=True),
            _npc("dw3", 200003, NPC_DWARF, _p58(604, 764), "right", visible=True),
            _npc("dw4", 200004, NPC_DWARF, _p58(307, 778), "left", visible=True),
            _npc("dw5", 200005, NPC_DWARF, _p58(728, 780), "up", visible=True),
        ],
        "steps": [
            {"wait": 90},
            {"camera": {"to_pos": (552, 897), "speed": 18}},
            _move_map_cmd(3, 18, 15, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm03 dwarf_underground_corridor (dlgs 210001..210007, Cid inner monologue)
    # Clamped strictly inside sm03 nonblack x=[552..1041], y=[800..1823] (ZERO black borders!)
    spec_b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (18, 15),
        "start_dir": "up",
        "camera": {"pos": (584, 1813)},
        "bgm": None,  # BGM_VOLCANO1 continues seamlessly
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("cid", 200010, NPC_CID, _p58(582, 1808), "up", visible=True),
        ],
        "steps": [
            {"camera": {"to_pos": (584, 1901), "speed": 18}},
            # Cid silence (...) emote (1133.0s) gazing up toward the airship dock
            {"emote": "cid", "kind": "silence", "frames": 52, "offset_x": 0, "offset_y": -10},
            {"letterbox": True},
            _say(dm, "210001"),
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
            {"wait": 8},
            _say(dm, "210007"),
            # Cid turns & walks right past offscreen edge -> fade cut to stone hall (sm05)
            {"dir": "cid", "facing": "right", "sync": True},
            {"letterbox": False},
            {"move": "cid", "to_pos": _p58(1013, 1808), "speed": 28},
            {"hide": "cid", "sync": True},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 20},
            _move_map_cmd(5, 9, 13, ebc.DIR_UP),
        ],
    }

    # Chunk 3: sm05 dwarf_stone_hall (dlgs 210008..210037, BGM 400309 -> 400317, brawl!)
    spec_c = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (552, 800)},
        "bgm": None,  # BGM_VOLCANO1 continues until d31
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("dw1", 200020, NPC_DWARF, _p58(490, 473), "down", visible=True),
            _npc("dw2", 200021, NPC_DWARF, _p58(589, 531), "down", visible=True),
            _npc("dw3", 200022, NPC_DWARF, _p58(718, 589), "left", visible=True),
            _npc("dw5", 200024, NPC_DWARF, _p58(776, 604), "left", visible=True),
            _npc("dw_bot", 200025, NPC_DWARF, _p58(544, 778), "up", visible=True),
            _npc("cid", 200026, NPC_CID, _p58(458, 652), "right", visible=True),
            _obj("cid_punch1", 200027, 1, _p58(518, 653), (58, 58), POSE_CID_PUNCH1, visible=False),
            _obj("cid_punch2", 200028, 1, _p58(534, 653), (58, 58), POSE_CID_PUNCH2, visible=False),
            _npc("nagflar", 200029, NPC_NAGFLAR, _p58(618, 661), "left", visible=True),
            _obj("nag_shout", 200030, 1, _p58(618, 661), (58, 58), POSE_NAG_SHOUT, visible=False),
            _obj("nag_brawl", 200031, 1, _p58(578, 655), (58, 58), POSE_NAG_BRAWL, visible=False),
        ],
        "steps": [
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            {"move": "cid", "to_pos": _p58(492, 653), "speed": 18},
            {"dir": "cid", "facing": "right", "sync": True},
            _say(dm, "210011"),
            {"wait": 8},
            {"dir": "nagflar", "facing": "down", "sync": True},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"dir": "nagflar", "facing": "left", "sync": True},
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210014"),
            {"swap_pose": ("nag_shout", "nagflar")},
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
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210020"),
            {"swap_pose": ("nag_shout", "nagflar")},
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 8},
            _say(dm, "210022"),
            {"wait": 8},
            _say(dm, "210023"),
            {"wait": 8},
            _say(dm, "210024"),
            # Cid silence (...) emote (1281.1s)
            {"emote": "cid", "kind": "silence", "frames": 42, "offset_x": 0, "offset_y": -10},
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
            # BGM shifts 400309 -> 400317 (1319.5s) as tension peaks
            {"bgm_fadeout": 60},
            {"bgm": BGM_RUINS1, "fade": 15},
            {"move": "nagflar", "to_pos": _p58(598, 655), "speed": 18},
            {"dir": "nagflar", "facing": "left", "sync": True},
            _say(dm, "210031"),
            {"wait": 8},
            _say(dm, "210032"),
            {"wait": 8},
            _say(dm, "210033"),
            # The camera stays fixed through the punches. Keep the pose holds.
            {"swap_pose": ("nagflar", "nag_brawl")},
            {"wait": 14},
            _say(dm, "210034"),
            {"swap_pose": ("cid", "cid_punch1")},
            _say(dm, "210035"),
            # Cid hits back! Brief lunge punch -> fighting stance during dialogue
            {"swap_pose": ("cid_punch1", "cid_punch2")},
            {"wait": 10},
            {"swap_pose": ("cid_punch2", "cid_punch1")},
            _say(dm, "210036"),
            {"wait": 14},
            _say(dm, "210037"),
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_a, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_b, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_c, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 9. Scene 398280402 — 깊어지는 우정 (sm05, 28 dlgs, sepia Melete painting cut)
# ---------------------------------------------------------------------------

def build_398280402(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_P402}]

    # sm05 exact fit: cam=(552, 800), ZERO black borders!
    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298281_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": [
            _npc("dw1", 200001, NPC_DWARF, _p58(490, 471), "down", visible=True),
            _npc("dw2", 200002, NPC_DWARF, _p58(570, 547), "down", visible=True),
            _npc("dw3", 200003, NPC_DWARF, _p58(718, 589), "left", visible=True),
            _npc("dw4", 200004, NPC_DWARF, _p58(344, 603), "right", visible=True),
            _npc("dw5", 200005, NPC_DWARF, _p58(776, 604), "left", visible=True),
            _npc("dw6", 200006, NPC_DWARF, _p58(288, 660), "right", visible=True),
            _npc("dw7", 200007, NPC_DWARF, _p58(833, 661), "left", visible=True),
            _npc("cid", 200008, NPC_CID, _p58(519, 655), "right", visible=False),
            _obj("cid_punch1", 200009, 1, _p58(522, 655), (58, 58), POSE_CID_PUNCH1, visible=True),
            _obj("cid_punch2", 200010, 1, _p58(538, 655), (58, 58), POSE_CID_PUNCH2, visible=False),
            _obj("cid_laugh", 200011, 1, _p58(519, 655), (58, 58), POSE_CID_LAUGH, visible=False),
            _npc("nagflar", 200012, NPC_NAGFLAR, _p58(598, 652), "left", visible=False),
            _obj("nag_brawl", 200013, 1, _p58(578, 655), (58, 58), POSE_NAG_BRAWL, visible=True),
            _obj("nag_shout", 200014, 1, _p58(598, 652), (58, 58), POSE_NAG_SHOUT, visible=False),
            # Keep the painter above the dark matte below the picture.
            _npc("melete", 200015, NPC_MELETE, _p58(455, 1450), "up", visible=False, layer=3),
            _obj("mel_paint_r", 200016, 1, _p58(455, 644), (58, 58), POSE_MEL_PAINT_R, visible=False, layer=3),
            _obj("mel_paint_l", 200017, 1, _p58(645, 644), (58, 58), POSE_MEL_PAINT_L, visible=False, layer=3),
            _obj("mel_brush", 200018, 1, _p58(552, 1185), (58, 58), POSE_MEL_BRUSH_DN, visible=False, layer=3),
            # The staged camera is centred at (552, 782).
            _obj("painting_402", 200019, 2, (232, 214), (320, 568), (0, 0), visible=False, layer=2, scale=200),
        ],
        "steps": [
            {"wait": 14},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"swap_pose": ("cid_punch1", "cid_punch2")},
            {"wait": 10},
            {"swap_pose": ("cid_punch2", "cid_punch1")},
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
            {"swap_pose": ("cid_punch1", "cid_punch2")},
            {"wait": 10},
            {"swap_pose": ("cid_punch2", "cid_punch1")},
            _say(dm, "210011"),
            # Brawl subsides; Cid & Nagflar step back catching their breath
            {"swap_pose": ("cid_punch1", "cid")},
            {"swap_pose": ("nag_brawl", "nagflar")},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            # Nagflar silence (...) emote (1464.5s) listening intently
            {"emote": "nagflar", "kind": "silence", "frames": 52, "offset_x": 0, "offset_y": -10},
            _say(dm, "210015"),
            # Warm reconciliation BGM shift 400317 -> 400318 (1479.6s)
            {"bgm_fadeout": 60},
            {"bgm": BGM_BARREN1, "fade": 15},
            _say(dm, "210016"),
            {"wait": 8},
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210017"),
            {"swap_pose": ("nag_shout", "nagflar")},
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            {"dir": "cid", "facing": "up", "sync": True},
            _say(dm, "210021"),
            {"wait": 8},
            _say(dm, "210022"),
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210023"),
            {"dir": "cid", "facing": "right", "sync": True},
            {"swap_pose": ("cid", "cid_laugh")},
            _say(dm, "210024"),
            {"swap_pose": ("cid_laugh", "cid")},
            {"swap_pose": ("nag_shout", "nagflar")},
            # Sepia Flashback / Melete Painting Vignette Cut (1531.1..1545.5s)!
            {"bgm_fadeout": 60},
            {"bgm": BGM_FOREST1, "fade": 15},
            {"letterbox": False},
            {"show": "melete", "sync": True},
            {"move": "melete", "to_pos": _p58(455, 644), "speed": 34},
            {"swap_pose": ("melete", "mel_paint_r")},
            {"wait": 14},
            {"swap_pose": ("mel_paint_r", "melete")},
            # Circle below Cid and Nagflar instead of crossing their feet.
            {"move": "melete", "to_pos": _p58(455, 745), "speed": 34},
            {"move": "melete", "to_pos": _p58(645, 745), "speed": 38},
            {"move": "melete", "to_pos": _p58(645, 644), "speed": 38},
            {"swap_pose": ("melete", "mel_paint_l")},
            {"wait": 14},
            {"swap_pose": ("mel_paint_l", "melete")},
            {"move": "melete", "to_pos": _p58(645, 745), "speed": 38},
            {"move": "melete", "to_pos": _p58(552, 1185), "speed": 40},
            {"swap_pose": ("melete", "mel_brush")},
            # Display sepia painting frame overlay (alpha<=34 over all actors!) with plaque '깊어지는 우정'
            {"fade": "out", "rgb": (255, 248, 232), "speed": 18, "layer": 3, "hold": 2},
            {"show": "painting_402", "sync": True},
            {"fade": "in", "rgb": (255, 248, 232), "speed": 14, "layer": 3, "hold": 0},
            {"wait": 130},
            {"fade": "out", "rgb": (255, 248, 232), "speed": 18, "layer": 3, "hold": 2},
            {"hide": "painting_402", "sync": True},
            {"fade": "in", "rgb": (255, 248, 232), "speed": 14, "layer": 3, "hold": 0},
            {"swap_pose": ("mel_brush", "melete")},
            {"move": "melete", "to_pos": _p58(552, 1450), "speed": 32},
            {"hide": "melete", "sync": True},
            {"letterbox": True},
            {"swap_pose": ("nagflar", "nag_shout")},
            _say(dm, "210025"),
            {"swap_pose": ("nag_shout", "nagflar")},
            {"wait": 8},
            _say(dm, "210026"),
            {"wait": 8},
            {"swap_pose": ("cid", "cid_laugh")},
            _say(dm, "210027"),
            {"swap_pose": ("cid_laugh", "cid")},
            {"wait": 8},
            _say(dm, "210028"),
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_P402: assets[FN_P402]},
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
        if not pfn.startswith("c828p1_") or len(pfn) > 15:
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
        "cpk_mode": cpk_mode,
        "align": cpk_align,
        "toc_sorted": True,
        "itoc_bijection": True,
        "transition_flags": 0,
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_CPKS_DIR, help=f"Output directory (default: {OUT_CPKS_DIR})")
    ap.add_argument("--dump-assets", type=Path, default=None, help="Optional directory to save generated c828p1_*.png for visual inspection")
    args = ap.parse_args()

    scenes_by_id = load_part1_dialogues()
    assets = build_custom_assets()
    if args.dump_assets is not None:
        args.dump_assets.mkdir(parents=True, exist_ok=True)
        for fn, data in assets.items():
            (args.dump_assets / fn).write_bytes(data)

    sub_298281 = ebc.load_submaps_from_map_cpk(MAP_298281_CPK)
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398280101", build_398280101(scenes_by_id["398280101"], assets), TEMPLATE_5FILE, [FN_TITLE, FN_LID], [0, 19, 2]),
        ("398280102", build_398280102(scenes_by_id["398280102"], assets), TEMPLATE_5FILE, [FN_POSE, FN_WORK], [1]),
        ("398280201", build_398280201(scenes_by_id["398280201"], assets), TEMPLATE_5FILE, [FN_POSE, FN_WORK], [1]),
        ("398280202", build_398280202(scenes_by_id["398280202"], assets), TEMPLATE_4FILE, [FN_POSE], [8, 9]),
        ("398280301", build_398280301(scenes_by_id["398280301"], assets), TEMPLATE_5FILE, [FN_POSE, FN_P301], [2]),
        ("398280302", build_398280302(scenes_by_id["398280302"], assets), TEMPLATE_4FILE, [FN_POSE], [6, 7]),
        ("398280303", build_398280303(scenes_by_id["398280303"], assets), TEMPLATE_4FILE, [FN_POSE], [10]),
        ("398280401", build_398280401(scenes_by_id["398280401"], assets), TEMPLATE_4FILE, [FN_POSE], [4, 3, 5]),
        ("398280402", build_398280402(scenes_by_id["398280402"], assets), TEMPLATE_5FILE, [FN_POSE, FN_P402], [5]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_298281, active_mids, scenes_by_id[stem]["dialogue"])
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    # Global CCTextureCache collision check across all 9 CPKs + 29828100.cpk (and against JP base CPKs)
    import hashlib
    tex_seen: dict[str, tuple[str, str]] = {}
    for cp in [MAP_298281_CPK] + [out_dir / f"{stem}.cpk" for stem, *_ in jobs]:
        cf_t = gate1.CpkFile(cp)
        for e in cf_t.entries:
            low = e.filename.lower()
            if not low.endswith(".png"):
                continue
            h = hashlib.sha256(cf_t.read_entry(e)).hexdigest()
            if low in tex_seen and tex_seen[low][1] != h:
                raise RuntimeError(f"CCTextureCache collision on {low}: {tex_seen[low][0]} vs {cp.name}")
            tex_seen[low] = (cp.name, h)
    # Also verify zero custom c828p1_* / c828_mc_* collision against JP town1/map_common/npc1
    for jp_base in ("town1.cpk", "map_common.cpk", "npc1.cpk"):
        jp_p = JP_PACK / jp_base
        if not jp_p.is_file():
            continue
        cf_j = gate1.CpkFile(jp_p)
        for e in cf_j.entries:
            low = e.filename.lower()
            if low in tex_seen:
                raise RuntimeError(f"CCTextureCache collision against {jp_base}: {low}")

    if total_rows != 237 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 237)")
    print(f"\nALL 9 AREA-828 PART 1 CPKs VERIFIED ({total_rows}/237 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, 0 transition flags, {len(tex_seen)} unique PNGs / 0 CCTextureCache collisions).")


if __name__ == "__main__":
    main()
