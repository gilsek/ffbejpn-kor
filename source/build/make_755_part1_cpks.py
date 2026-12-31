#!/usr/bin/env python3
"""Compile Area 755 (무사의 삶의 방식 / もののふの生き様 / Way of the Warrior) Part 1 scenes (Stages 1-5, 11 scenes).

Outputs to `build/out/story_reconstruct/755/cpks/397550xxx.cpk`:
   1. 397550101.cpk (St1 닌자의 근원을 찾아서:  297551 sm00, 20 dlgs, BGM 400214, KO event_title + rooftop poses)
   2. 397550102.cpk (St1 어둠에 빠진 닌자:      297551 sm01, 10 dlgs, BGM 400305->400104, pan + Miyuki summon VFX)
   3. 397550201.cpk (St2 무사의 가문:           297551 sm02, 17 dlgs, BGM 400302, Kaede mounted arrival + 4x '!')
   4. 397550202.cpk (St2 불온한 만남:           297551 sm03,  8 dlgs, BGM 400302->400107, forest monologue + rescue dash)
   5. 397550203.cpk (St2 당신은 나쁘지 않아:    297551 sm03, 21 dlgs, BGM 400302->400104, Otogiri poison + collapse)
   6. 397550301.cpk (St3 어머니의 마음:         271202 sm07, 20 dlgs, BGM 400307, surviving standard map 171020200.cpk)
   7. 397550302.cpk (St3 어둠의 흔적:           297551 sm03, 18 dlgs, BGM 400306->400304, Sakurafubuki + ambush + poison)
   8. 397550401.cpk (St4 급습:                  271202 sm07, 14 dlgs, BGM 400307, surviving standard map + 3 villagers)
   9. 397550402.cpk (St4 함락:                  271108 sm08, 18 dlgs, BGM 400108, surviving standard map 171010800.cpk + sick Chocobo)
  10. 397550501.cpk (St5 행실을 돌아보며:       297551 sm04, 18 dlgs, BGM 400205, wasteland pan + Jiraiya apology)
  11. 397550502.cpk (St5 자신의 마음에 지다:    297551 sm04, 14 dlgs, BGM 400304->400323, Shadow Bind + explosion + fall)

Total: 178/178 verbatim KO dialogue lines from:
  - translations/story-reconstruct/755_s1_s2_dialogues.json (76 lines)
  - translations/story-reconstruct/755_s3_s4_dialogues.json (70 lines)
  - translations/story-reconstruct/755_s5_s6_dialogues.json (32 lines, Stage 5 only)

Unique CCTextureCache-safe asset prefix: `c755p1_` (<= 15 chars, zero collisions,
zero 0-alpha used cells, never opaque alpha > 40 over actors).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_755_part1_cpks.py --no-device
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
import qa_story_episode as qse  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_755_DIR = ROOT / "build" / "out" / "story_reconstruct" / "755"
OUT_CPKS_DIR = OUT_755_DIR / "cpks"
QA_REPORT_DIR = OUT_755_DIR / "qa_report"
VIDEO_EN_PATH = OUT_755_DIR / "videos" / "en_full_H9rKilSktDM.mp4"

# Base map CPKs (custom 297551 + surviving standard 271202 & 271108)
MAP_297551_CPK = OUT_755_DIR / "29755100.cpk"
MAP_271202_CPK = JP_PACK / "171020200.cpk"  # 397550301 & 397550401 sm07 Japanese stone courtyard
MAP_271108_CPK = JP_PACK / "171010800.cpk"  # 397550402 sm08 Dark fortress golden arch

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (>= 15 chars)
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots (>= 15 chars)

# Unique CCTextureCache-safe custom PNG filenames (prefix c755p1_, <= 15 chars)
FN_TITLE = "c755p1_tit.png"   # 14 chars: 640x96 crimson-gold brush Korean title '무사의 삶의 방식'
FN_POSE = "c755p1_pose.png"   # 15 chars: 464x138 pose & prop atlas (official JP CPKs + 720p median-diff)
FN_SWORD = "c755p1_ken.png"

# Pose & prop atlas cell coordinates in c755p1_pose.png (406x138)
# Row 0 (y=0, 7x 58x58 cells)
POSE_YURI_LOUNGE = (0, 0)     # 58x58 849050101.cpk/npc100009011.png (58,0) Yuri lounging on rooftop
POSE_YURI_CAST = (58, 0)      # 58x58 849050101.cpk/npc100009001.png (0,58) Yuri hand-seal jutsu
PROP_SCROLL_OPEN = (116, 0)   # 58x58 849050101.cpk/npc100009001.png (58,116) Unrolled green/gold scroll
POSE_OHGA_CROUCH = (174, 0)   # 58x58 849050101.cpk/npc100009101.png (0,0) Ohga crouching reading scroll
POSE_MIYUKI_DOWN = (232, 0)   # 58x58 Miyuki collapsed on ground (720p clean median-diff on sm04)
POSE_CHIZ_KNEEL = (290, 0)    # 58x58 Chizuru kneeling wounded (720p clean median-diff on sm03)
POSE_JIR_DOWN = (348, 0)      # 58x58 Jiraiya fallen on ground (720p clean median-diff on sm04)
# Row 1 (y=58)
POSE_JIR_CAST = (0, 58)       # 58x58 Jiraiya crouching casting Shadow Bind (720p median-diff on sm04)
POSE_HAY_READY = (58, 58)     # 58x58 Hayate sword-drawn battle stance (720p median-diff on sm04)
POSE_CHOCOBO_SICK = (116, 58) # 80x80 171010311.cpk/npc100009621.png (0,0) Kaede's collapsed sick Chocobo

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_WRONGNESS = "la104_event_wrongness.acb"              # 400104
BGM_EMERGENCY = "la107_event_emergency.acb"              # 400107
BGM_ARMY = "la108_event_army.acb"                        # 400108
BGM_DESERTED_MET = "la205_town_desertedmetropolis1.acb"  # 400205
BGM_TOWN_F = "la214_la2_a006_town_F.acb"                 # 400214
BGM_FOREST1 = "la302_dungeon_forest1.acb"                # 400302
BGM_TOWER1 = "la304_dungeon_tower1.acb"                  # 400304
BGM_GRASS1 = "la305_dungeon_grass1.acb"                  # 400305
BGM_SEWER1 = "la306_dungeon_sewer1.acb"                  # 400306
BGM_CASTLE1 = "la307_dungeon_castle1.acb"                # 400307
BGM_DESERTED_CST = "la323_dungeon_desertedcastle1.acb"   # 400323

# Verified native NPC IDs (100% matched visually against npc1.cpk)
NPC_YURI_MASK = 100009000     # 58x58 Yuri (masked; dialogue speaker_tag anchor)
NPC_YURI_UNMASK = 100009010   # 58x58 Yuri (unmasked; visual in 101 & 102)
NPC_OHGA = 100009100          # 58x58 Ohga
NPC_MIYUKI = 100009200        # 58x58 Miyuki (normal purple eyes; 201..203 & anchor)
NPC_MIYUKI_DARK = 100009210   # 58x58 Miyuki (brainwashed red eyes; 102, 302, 502)
NPC_CHIZURU = 100009300       # 58x58 Chizuru
NPC_HAYATE = 100009400        # 58x58 Hayate
NPC_JIRAIYA = 100009500       # 58x58 Jiraiya
NPC_KAEDE = 100009600         # 58x58 Kaede (dismounted on foot; 301, 401, 402 & anchor)
NPC_KAEDE_MOUNT = 100009610   # 80x80 Kaede riding Chocobo (201, 302)
NPC_CHOCOBO = 100009620       # 80x80 Kaede's Chocobo standing (301, 401, 402)
NPC_OTOGIRI = 100009700       # 58x58 Otogiri (traveling apothecary with medicine box)

# Verified 397550401 Japanese town villagers (pixel-matched 1:1 against npc1.cpk)
NPC_VILL_DARK = 200101350     # 58x58 Dark-kimono woman (left)
NPC_VILL_PINK = 200101160     # 58x58 Magenta-kimono woman (center, 여자)
NPC_VILL_GIRL = 200101550     # 58x58 Twin-buns pink-kimono child (right, 아이)

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)

SCALE_V = 424.0 / 640.0  # 0.6625 for en_full_H9rKilSktDM.mp4 (424x720 portrait)
_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)

PART1_SCENE_IDS = (
    "397550101",
    "397550102",
    "397550201",
    "397550202",
    "397550203",
    "397550301",
    "397550302",
    "397550401",
    "397550402",
    "397550501",
    "397550502",
)


# ---------------------------------------------------------------------------
# Coordinate, Actor, and Dialogue Helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 58x58 scale=186 actor."""
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


def _p80(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for an 80x80 scale=186 actor."""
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


def load_part1_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    want = set(PART1_SCENE_IDS)
    for fn in ("755_s1_s2_dialogues.json", "755_s3_s4_dialogues.json", "755_s5_s6_dialogues.json"):
        raw = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in raw["scenes"]:
            sid = str(s["scene_id"])
            if sid in want:
                out[sid] = s
    missing = [sid for sid in PART1_SCENE_IDS if sid not in out]
    if missing:
        raise RuntimeError(f"Missing Part 1 dialogue scenes: {missing}")
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["row_id"]): r for r in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    used_ids: set[int] = set()
    for row in scene_json["dialogue"]:
        for m in _NAME_TAG_RE.finditer(str(row["ko_event_text"])):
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
        for m in _NAME_TAG_RE.finditer(str(row["ko_event_text"])):
            tid = int(m.group(1))
            if tid not in used:
                lbl = str(row["teller_ko"])
                if _JP_CHAR_RE.search(lbl) or "," in lbl:
                    raise ValueError(f"Unsafe teller {tid}: {lbl!r}")
                used[tid] = lbl
    return used


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    """Emit verified ko_event_text verbatim 1:1 (zero modification)."""
    row = dmap[row_id]
    txt = ebc.sanitize_ko_text(str(row["ko_event_text"]))
    if _JP_CHAR_RE.search(txt):
        raise ValueError(f"Japanese character found in {row_id}: {txt!r}")
    if "," in txt:
        raise ValueError(f"Unsafe ASCII comma found in {row_id}: {txt!r}")
    return {"say": txt, "text_id": int(row_id)}


# ---------------------------------------------------------------------------
# Deterministic Custom Asset Builders (Official JP CPKs + 720p Median-Diff + KO Title)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _load_cpk_png(cpk_name: str, filename: str) -> Image.Image:
    p = JP_PACK / cpk_name
    pack = cpk.Cpk.load_bytes(p.read_bytes(), encoding="cp932")
    for e in pack.file_infos():
        if e.filename.lower() == filename.lower():
            raw = pack.file_bytes(e.toc_index)
            try:
                return Image.open(io.BytesIO(raw)).convert("RGBA")
            except Exception:
                got = qse.extract_cpk_files(p, {e.filename})
                return Image.open(io.BytesIO(got[e.filename])).convert("RGBA")
    raise FileNotFoundError(f"{filename} not found in {p}")


def _grab_en_median(cap: cv2.VideoCapture, fps: float, times: list[float]) -> np.ndarray:
    frs = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
        ok, fr = cap.read()
        if ok:
            frs.append(fr[0:470, 428:852])
    if not frs:
        raise RuntimeError(f"Failed to read EN video frames for times={times}")
    return np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)


def _extract_video_cell_58(
    fg: np.ndarray,
    bg: np.ndarray,
    roi_xyxy: tuple[int, int, int, int],
    diff_thr: int = 26,
    keep_largest: bool = True,
    align_bg: bool = False,
    min_sat_or_dark: bool = False,
    y_align: str = "bottom",
) -> np.ndarray:
    x0, y0, x1, y1 = roi_xyxy
    fg_c = fg[y0:y1, x0:x1]
    bg_c = bg[y0:y1, x0:x1]
    if align_bg:
        best_d = 1e9
        best_bg = bg_c
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                yb, xb = y0 + dy, x0 + dx
                if yb < 0 or xb < 0 or yb + (y1 - y0) > bg.shape[0] or xb + (x1 - x0) > bg.shape[1]:
                    continue
                cand = bg[yb : yb + (y1 - y0), xb : xb + (x1 - x0)]
                d = float(np.median(np.abs(fg_c.astype(np.int16) - cand.astype(np.int16))))
                if d < best_d:
                    best_d = d
                    best_bg = cand
        bg_c = best_bg

    diff = np.abs(fg_c.astype(np.int16) - bg_c.astype(np.int16)).max(axis=2)
    mask = (diff > diff_thr).astype(np.uint8) * 255
    if min_sat_or_dark:
        # Exclude faint shadow bleed on light sand while keeping sprite body
        lum = fg_c.mean(axis=2)
        bg_lum = bg_c.mean(axis=2)
        sat = fg_c.max(axis=2).astype(np.int16) - fg_c.min(axis=2).astype(np.int16)
        keep = (diff > diff_thr + 14) | (sat > 22) | (lum < bg_lum - 36)
        mask = np.where(keep, mask, 0).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    if keep_largest:
        n, lbl, st, _ = cv2.connectedComponentsWithStats(mask)
        if n > 1:
            lg = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            mask = np.where(lbl == lg, 255, 0).astype(np.uint8)
    ys, xs = np.where(mask > 0)
    if len(ys) == 0:
        raise RuntimeError(f"Video sprite extraction yielded 0 pixels for roi={roi_xyxy}")
    rgb = cv2.cvtColor(fg_c, cv2.COLOR_BGR2RGB)
    rgba = np.dstack([rgb, mask])
    crop = rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    nat_scale = 1.0 / (1.86 * SCALE_V)
    nw = max(2, min(56, int(round(crop.shape[1] * nat_scale))))
    nh = max(2, min(56, int(round(crop.shape[0] * nat_scale))))
    rs = cv2.resize(crop, (nw, nh), interpolation=cv2.INTER_AREA)
    rs[:, :, 3] = np.where(rs[:, :, 3] > 80, 255, 0).astype(np.uint8)
    out = np.zeros((58, 58, 4), dtype=np.uint8)
    px = (58 - nw) // 2
    if y_align == "center":
        py = (58 - nh) // 2
    else:
        py = max(0, 56 - nh)
    out[py : py + nh, px : px + nw] = rs
    return out


def render_title_755_ko_bytes(title: str = "무사의 삶의 방식") -> bytes:
    """Render 640x96 crimson-vermilion Korean title matching JP town1.cpk/eventname_755.png."""
    w, h, s = 640, 96, 2
    sw, sh = w * s, h * s
    font_path = next((p for p in TITLE_FONT_CANDIDATES if p.is_file()), None)
    if font_path is None:
        raise FileNotFoundError("No Korean TTF font found for title rendering")
    font = ImageFont.truetype(str(font_path), 50 * s)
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
    tracking = int(3.0 * s)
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

    # Soft dark espresso drop shadow matching eventname_755.png
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(23))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(9)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [18.0, 6.0, 4.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.90, 0.0, 1.0) * 255.0

    # Deep black-brown brush outline + warm bronze inner rim matching eventname_755.png
    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_bronze = np.array(mask_bold.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    rim_inner = np.array(mask_bold.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    # White-ivory top -> warm peach-coral -> vibrant vermilion -> deep crimson bottom (exact eventname_755.png palette)
    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.25, 0.52, 0.80, 1.0], dtype=np.float32)
    cols = np.array([
        [255, 250, 244],  # crisp ivory highlight
        [255, 214, 194],  # warm sakura-peach
        [248, 126,  92],  # glowing vermilion
        [214,  62,  38],  # samurai lacquer crimson
        [152,  32,  18],  # deep burnt-red base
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
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 48.0 - bot_bevel[:, :, None] * 36.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    layer_outer = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_outer[:, :, :3] = [28.0, 8.0, 4.0]
    layer_outer[:, :, 3] = rim_outer * 255.0

    layer_bronze = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_bronze[:, :, :3] = [138.0, 54.0, 28.0]
    layer_bronze[:, :, 3] = rim_bronze * 220.0

    layer_inner = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_inner[:, :, :3] = [44.0, 12.0, 8.0]
    layer_inner[:, :, 3] = rim_inner * 240.0

    layer_fill = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_fill[:, :, :3] = fill_rgb
    layer_fill[:, :, 3] = m * 255.0

    comp = _over(shadow_layer, layer_outer)
    comp = _over(comp, layer_bronze)
    comp = _over(comp, layer_inner)
    comp = _over(comp, layer_fill)

    img = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _sakurafubuki() -> bytes:
    """Small red scabbard on the path, only in the discovery scene."""
    prop = Image.new("RGBA", (58, 10))
    draw = ImageDraw.Draw(prop)
    draw.ellipse((0, 4, 57, 9), fill=(0, 0, 0, 105))
    draw.rounded_rectangle((2, 2, 55, 7), 2, fill="#230f15")
    draw.line((4, 4, 41, 4), fill="#8c1929", width=3)
    draw.line((6, 3, 35, 3), fill="#b22d38")
    draw.rectangle((41, 0, 43, 8), fill="#8a6134")
    draw.line((45, 4, 54, 4), fill="#54293c", width=2)
    for x in (46, 50, 54):
        draw.line((x, 3, x - 1, 5), fill="#95785a")
    return _png_bytes(np.asarray(prop))


def build_custom_assets() -> dict[str, bytes]:
    # 1. Official JP CPK pose sprites
    yuri01 = _load_cpk_png("849050101.cpk", "npc100009001.png")   # (116, 174)
    yuri11 = _load_cpk_png("849050101.cpk", "npc100009011.png")   # (116, 58)
    ohga01 = _load_cpk_png("849050101.cpk", "npc100009101.png")   # (232, 232)
    chco21 = _load_cpk_png("171010311.cpk", "npc100009621.png")   # (400, 320)

    # 2. Clean 720p median-diff extraction for fallen/kneeling cells not in surviving JP CPKs
    cap = cv2.VideoCapture(str(VIDEO_EN_PATH))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    try:
        fg_203_fall = _grab_en_median(cap, fps, [485.0, 486.5, 488.0, 489.5])
        bg_203_clean = _grab_en_median(cap, fps, [392.0, 395.0, 398.0, 401.0])
        fg_502_bind = _grab_en_median(cap, fps, [1044.0, 1045.5, 1047.0, 1048.5])
        fg_502_fall = _grab_en_median(cap, fps, [1062.0, 1064.0, 1066.0, 1068.0])
        fg_302_wound = _grab_en_median(cap, fps, [668.0, 675.0, 682.0, 690.0])
        bg_302_clean = _grab_en_median(cap, fps, [626.0, 628.0, 630.0, 634.0])
    finally:
        cap.release()

    # Miyuki collapsed on clean dark moss in 397550203 (y0=340 avoids standing-boot overlap -> razor-sharp alpha!)
    miyuki_down = _extract_video_cell_58(
        fg_203_fall, bg_203_clean, (214, 340, 270, 368), diff_thr=22, keep_largest=True, align_bg=False, y_align="bottom"
    )
    jir_down = _extract_video_cell_58(
        fg_502_fall, fg_502_bind, (118, 226, 192, 268), diff_thr=26, keep_largest=True, min_sat_or_dark=True, y_align="bottom"
    )
    jir_cast = _extract_video_cell_58(
        fg_502_bind, fg_502_fall, (166, 258, 224, 320), diff_thr=28, keep_largest=True, min_sat_or_dark=True, y_align="bottom"
    )
    hay_ready = _extract_video_cell_58(
        fg_502_bind, fg_502_fall, (86, 286, 146, 356), diff_thr=28, keep_largest=True, min_sat_or_dark=True, y_align="bottom"
    )
    chiz_kneel = _extract_video_cell_58(
        fg_302_wound, bg_302_clean, (152, 318, 196, 376), diff_thr=22, keep_largest=True, align_bg=False, y_align="bottom"
    )

    atlas = np.zeros((138, 406, 4), dtype=np.uint8)
    # Row 0 (y=0, 7x 58x58)
    atlas[0:58, 0:58] = np.array(yuri11.crop((58, 0, 116, 58)))
    atlas[0:58, 58:116] = np.array(yuri01.crop((0, 58, 58, 116)))
    atlas[0:58, 116:174] = np.array(yuri01.crop((58, 116, 116, 174)))
    atlas[0:58, 174:232] = np.array(ohga01.crop((0, 0, 58, 58)))
    atlas[0:58, 232:290] = miyuki_down
    atlas[0:58, 290:348] = chiz_kneel
    atlas[0:58, 348:406] = jir_down
    # Row 1 (y=58)
    atlas[58:116, 0:58] = jir_cast
    atlas[58:116, 58:116] = hay_ready
    atlas[58:138, 116:196] = np.array(chco21.crop((0, 0, 80, 80)))

    return {
        FN_TITLE: render_title_755_ko_bytes(),
        FN_POSE: _png_bytes(atlas),
        FN_SWORD: _sakurafubuki(),
    }


# ---------------------------------------------------------------------------
# Single/Multi-Chunk Scene Compiler Wrapper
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
# Scene 1: 397550101 — 닌자의 근원을 찾아서 (297551 sm00, 20 dlgs, BGM 400214)
# ---------------------------------------------------------------------------

def build_397550101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297551_CPK,  # 19x43 = 1102x2494 (safe cx=[320..782], cy=[568..1926])
        "start_tile": (9, 28),
        "camera": {"pos": (548, 1707)},
        "bgm": BGM_TOWN_F,  # 400214
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            # Hidden masked Yuri anchor for <name_npc=100009000> Gate 1 validation
            _npc("yuri_ref", 200001, NPC_YURI_MASK, _p58(495, 1450), "down", visible=False),
            # Visual unmasked Yuri (lounging initially, then standing, then carrying scroll out)
            _obj("yuri_lounge", 200002, 1, _p58(495, 1472), (58, 58), POSE_YURI_LOUNGE, visible=True),
            _npc("yuri", 200003, NPC_YURI_UNMASK, _p58(495, 1450), "right", visible=False),
            _npc("yuri_out", 200007, NPC_YURI_UNMASK, _p58(535, 1296), "up", visible=False),
            # Ohga entering from top rooftop + crouching pose to inspect scroll
            _npc("ohga", 200004, NPC_OHGA, _p58(586, 1135), "down", visible=False),
            _obj("ohga_crouch", 200005, 1, _p58(596, 1348), (58, 58), POSE_OHGA_CROUCH, visible=False),
            # Unrolled scroll placed on rooftop floor
            _obj("scroll", 200006, 1, _p58(538, 1358), (58, 58), PROP_SCROLL_OPEN, visible=False, layer=1),
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            _say(dm, "210001"),
            # Yuri lounges happily with musical note emote
            {"emote": "yuri_lounge", "kind": "note", "frames": 44, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dm, "210002"),
            # Camera pans UP to full rooftop (1707 -> 1546 in ~1.1s at speed=26) as Ohga walks in from top edge
            {"se": 101},
            {"parallel": [
                {"camera": {"to_pos": (548, 1546), "speed": 26}},
                {"show": "ohga"},
                {"move": "ohga", "to_pos": _p58(594, 1462), "speed": 24},
            ]},
            {"dir": "ohga", "facing": "down", "sync": True},
            {"wait": 6},
            _say(dm, "210003"),
            {"dir": "ohga", "facing": "left", "sync": True},
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            # Yuri gets up from lounging to stand on roof facing Ohga after her
            # last lounging line, matching the source transition.
            {"swap_pose": ("yuri_lounge", "yuri")},
            {"dir": "yuri", "facing": "right", "sync": True},
            {"wait": 8},
            # Yuri moves to center rooftop, unrolls scroll, Ohga walks up and crouches to read
            {"parallel": [
                {"move": "yuri", "to_pos": _p58(535, 1296), "speed": 18},
                {"move": "ohga", "to_pos": _p58(596, 1348), "speed": 16},
            ]},
            {"parallel": [
                {"dir": "yuri", "facing": "down"},
                {"show": "scroll"},
                {"swap_pose": ("ohga", "ohga_crouch")},
            ]},
            {"wait": 10},
            _say(dm, "210010"),
            _say(dm, "210011"),
            # Ohga stands back up facing UP toward Yuri (matches JP 0.91 facing score across dlg#12..19!)
            {"swap_pose": ("ohga_crouch", "ohga")},
            {"dir": "ohga", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            _say(dm, "210017"),
            _say(dm, "210018"),
            _say(dm, "210019"),
            # Yuri picks up scroll, dashes north off the roof; Ohga sighs with gloom emote
            {"parallel": [
                {"hide": "scroll"},
                {"hide": "yuri"},
                {"show": "yuri_out"},
                {"dir": "ohga", "facing": "up"},
            ]},
            {"se": 101},
            {"move": "yuri_out", "to_pos": _p58(535, 1020), "speed": 28},
            {"hide": "yuri_out"},
            _bmb("2801", 2801, "map_storyevent07_doron.bmb", 535, 1120, scale=90),
            {"emote": "ohga", "kind": "gloom", "frames": 48, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dm, "210020"),
            # Close dialogue box, pan UP swiftly (1.5s at speed=86) over snow-capped mountain panorama, display KO title!
            {"letterbox": False},
            {"wait": 4},
            {"se": 101},
            {"camera": {"to_pos": (548, 772), "speed": 86}},
            {"wait": 8},
            {"event_title": FN_TITLE, "frames": 150},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_TITLE: assets[FN_TITLE], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 2: 397550102 — 어둠에 빠진 닌자 (297551 sm01, 10 dlgs, BGM 400305->400104)
# ---------------------------------------------------------------------------

def build_397550102(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297551_CPK,  # 30x27 = 1740x1566 (safe cx=[320..1420], cy=[568..998])
        "start_tile": (10, 13),
        "camera": {"pos": (590, 763)},
        "bgm": BGM_GRASS1,  # 400305
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            # Hidden dialogue speaker_tag anchors for <name_npc=100009000> and <name_npc=100009200>
            _npc("yuri_ref", 200001, NPC_YURI_MASK, _p58(1145, 710), "down", visible=False),
            _npc("miyuki_ref", 200002, NPC_MIYUKI, _p58(1228, 735), "left", visible=False),
            # Visual actors
            _npc("yuri", 200003, NPC_YURI_UNMASK, _p58(565, 735), "right", visible=True),
            _npc("ohga", 200004, NPC_OHGA, _p58(475, 735), "right", visible=True),
            _obj("yuri_cast", 200005, 1, _p58(1145, 710), (58, 58), POSE_YURI_CAST, visible=False),
            _npc("miyuki", 200006, NPC_MIYUKI_DARK, _p58(1228, 735), "left", visible=False),
        ],
        "steps": [
            # Continuous smooth pan RIGHT (~3.8s at speed=24) across bamboo grove as Yuri & Ohga walk to clearing
            {"parallel": [
                {"camera": {"to_pos": (1138, 763), "speed": 24}},
                {"move": "yuri", "to_pos": _p58(1145, 710), "speed": 24},
                {"move": "ohga", "to_pos": _p58(1115, 785), "speed": 24},
            ]},
            {"parallel": [
                {"dir": "yuri", "facing": "down"},
                {"dir": "ohga", "facing": "up"},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            # Yuri turns right, performs hand-seal summoning chant with 'note' emote!
            {"swap_pose": ("yuri", "yuri_cast")},
            {"emote": "yuri_cast", "kind": "note", "frames": 38, "offset_x": 0, "offset_y": -10},
            {"wait": 8},
            _say(dm, "210003"),
            # Quiet suspense -> '...' emote -> BGM fades out -> Dark Miyuki materializes!
            {"bgm_fadeout": 60},
            {"emote": "yuri_cast", "kind": "silence", "frames": 56, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            # The short chime in the silent gap is SE.acb cue 24 (waveform 26).
            {"se": 24},
            _bmb("2802", 2802, "map_storyevent07_miyuki_l_vision_in_loop.bmb", 1228, 735, scale=100),
            {"wait": 18},
            {"raw_cmd": {"op": "stop_bishamon", "effect_id": 2802}},
            {"parallel": [
                {"show": "miyuki"},
                {"swap_pose": ("yuri_cast", "yuri")},
                {"dir": "yuri", "facing": "right"},
                {"move": "ohga", "to_pos": _p58(1105, 800), "speed": 18, "face_dir": False},
                {"dir": "ohga", "facing": "right"},
            ]},
            {"wait": 12},
            _say(dm, "210004"),
            {"bgm": BGM_WRONGNESS, "bgm_fade": 20},
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            {"wait": 16},
            _say(dm, "210010"),
            {"letterbox": False},
            {"wait": 12},
            # White flash + transition tremor into flashback Stage 2
            {"system_se": 105},
            {"flash": (255, 255, 255), "speed": 6, "count": 1},
            # 0x11 duration is a shake mode (1..3), not a frame count.
            {"shake": {"power": 6, "speed": 4, "duration": 1}},
            {"wait": 12},
            {"shake": "stop"},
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
# Scene 3: 397550201 — 무사의 가문 (297551 sm02, 17 dlgs, BGM 400302)
# ---------------------------------------------------------------------------

def build_397550201(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_297551_CPK,  # 19x27 = 1102x1566 (safe cx=[320..782], cy=[568..998])
        "start_tile": (9, 13),
        "camera": {"pos": (546, 771)},
        "bgm": BGM_FOREST1,  # 400302
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            # Hidden on-foot Kaede anchor for <name_npc=100009600>
            _npc("kaede_ref", 200001, NPC_KAEDE, _p58(546, 845), "up", visible=False),
            # Training clan members on wooden dojo platform
            _npc("jiraiya", 200002, NPC_JIRAIYA, _p58(440, 445), "down", visible=True),
            _npc("chizuru", 200003, NPC_CHIZURU, _p58(682, 520), "down", visible=True),
            _npc("miyuki", 200004, NPC_MIYUKI, _p58(440, 625), "up", visible=True),
            _npc("hayate", 200005, NPC_HAYATE, _p58(682, 625), "left", visible=True),
            # Kaede riding her Chocobo entering from offscreen bottom-right
            _npc("kaede_m", 200006, NPC_KAEDE_MOUNT, _p80(900, 880), "left", size=(80, 80), visible=False),
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            # Hayate turns away/down sullenly with '...' silence emote
            {"dir": "hayate", "facing": "left", "sync": True},
            {"emote": "hayate", "kind": "silence", "frames": 56, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dm, "210004"),
            {"dir": "chizuru", "facing": "down", "sync": True},
            _say(dm, "210005"),
            _say(dm, "210006"),
            # Kaede rides in on Chocobo from bottom-right to bottom-center facing up!
            {"parallel": [
                {"show": "kaede_m"},
                {"move": "kaede_m", "to_pos": _p80(546, 845), "speed": 24},
            ]},
            {"dir": "kaede_m", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210007"),
            # All 4 clan members react simultaneously with '!' emote and step forward to greet Lady Kaede!
            {"parallel": [
                {"emote": "jiraiya", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
                {"emote": "chizuru", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
                {"emote": "miyuki", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
                {"emote": "hayate", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
            ]},
            {"parallel": [
                {"move": "jiraiya", "to_pos": _p58(475, 535), "speed": 16},
                {"move": "chizuru", "to_pos": _p58(620, 535), "speed": 16},
                {"move": "miyuki", "to_pos": _p58(475, 675), "speed": 16},
                {"move": "hayate", "to_pos": _p58(620, 675), "speed": 16},
            ]},
            {"parallel": [
                {"dir": "jiraiya", "facing": "down"},
                {"dir": "chizuru", "facing": "down"},
                {"dir": "miyuki", "facing": "down"},
                {"dir": "hayate", "facing": "down"},
            ]},
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            # Kaede rides back out to offscreen bottom-right; Miyuki turns UP toward Jiraiya
            {"move": "kaede_m", "to_pos": _p80(900, 880), "speed": 24},
            {"hide": "kaede_m"},
            {"dir": "miyuki", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dm, "210015"),
            {"dir": "hayate", "facing": "left", "sync": True},
            _say(dm, "210016"),
            _say(dm, "210017"),
            # Miyuki leaves south alone to practice (offscreen bottom)
            {"letterbox": False},
            {"move": "miyuki", "to_pos": _p58(475, 1340), "speed": 24},
            {"hide": "miyuki"},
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
# Scene 4: 397550202 — 불온한 만남 (297551 sm03, 8 dlgs, BGM 400302->400107)
# ---------------------------------------------------------------------------

def build_397550202(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297551_CPK,  # 27x27 = 1566x1566 (safe cx=[320..1246], cy=[568..998])
        "start_tile": (10, 15),
        "camera": {"pos": (590, 895)},
        "bgm": BGM_FOREST1,  # 400302
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": [
            _npc("miyuki", 200001, NPC_MIYUKI, _p58(578, 825), "down", visible=True),
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            # Distress cry interrupts -> Miyuki turns LEFT + '!' emote + BGM shifts to emergency
            {"bgm_fadeout": 60},
            {"dir": "miyuki", "facing": "left", "sync": True},
            {"emote": "miyuki", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
            {"wait": 8},
            _say(dm, "210007"),
            {"bgm": BGM_EMERGENCY, "bgm_fade": 15},
            _say(dm, "210008"),
            # Miyuki dashes left to rescue the traveler
            {"letterbox": False},
            {"move": "miyuki", "to_pos": _p58(230, 825), "speed": 28},
            {"hide": "miyuki"},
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
# Scene 5: 397550203 — 당신은 나쁘지 않아 (297551 sm03, 21 dlgs, BGM 400302->400104)
# ---------------------------------------------------------------------------

def build_397550203(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297551_CPK,  # 27x27 = 1566x1566 (safe cx=[320..1246], cy=[568..998])
        "start_tile": (17, 15),
        "camera": {"pos": (992, 901)},
        "bgm": BGM_FOREST1,  # 400302
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("otogiri", 200001, NPC_OTOGIRI, _p58(925, 868), "right", visible=True),
            _npc("miyuki", 200002, NPC_MIYUKI, _p58(1042, 868), "left", visible=True),
            _obj("miyuki_down", 200003, 1, _p58(1022, 912), (58, 58), POSE_MIYUKI_DOWN, visible=False),
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            # Otogiri walks right and stops just below Miyuki facing up to apply poisoned salve (Miyuki stays facing left)
            {"move": "otogiri", "to_pos": _p58(1042, 912), "speed": 16},
            {"dir": "otogiri", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            # Otogiri steps back to left side facing Miyuki; Miyuki pauses with '...' emote
            {"move": "otogiri", "to_pos": _p58(978, 875), "speed": 16},
            {"parallel": [
                {"dir": "otogiri", "facing": "right"},
                {"dir": "miyuki", "facing": "left"},
            ]},
            {"emote": "miyuki", "kind": "silence", "frames": 56, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            _say(dm, "210012"),
            # Otogiri circles smoothly behind Miyuki (facing down while Miyuki stays facing left)
            {"move": "otogiri", "to_pos": _p58(1042, 822), "speed": 16},
            {"dir": "otogiri", "facing": "down", "sync": True},
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            # Poison takes effect -> '!' emote + BGM cut -> Miyuki staggers forward and collapses!
            {"bgm_fadeout": 60},
            {"emote": "miyuki", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
            {"wait": 8},
            _say(dm, "210017"),
            {"move": "miyuki", "to_pos": _p58(1022, 912), "speed": 10, "face_dir": False},
            {"bgm": BGM_WRONGNESS, "bgm_fade": 20},
            _say(dm, "210018"),
            _say(dm, "210019"),
            _say(dm, "210020"),
            {"swap_pose": ("miyuki", "miyuki_down")},
            {"wait": 16},
            _say(dm, "210021"),
            {"letterbox": False},
            {"wait": 20},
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
# Scene 6: 397550301 — 어머니의 마음 (Standard Map 271202 sm07, 20 dlgs, BGM 400307)
# ---------------------------------------------------------------------------

def build_397550301(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_271202_CPK,  # 171020200.cpk sm07: 13x53 = 754x3074 (safe cx=[320..434], cy=[568..2506])
        "start_tile": (6, 14),
        "camera": {"pos": (374, 789)},
        "bgm": BGM_CASTLE1,  # 400307
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("jiraiya", 200001, NPC_JIRAIYA, _p58(374, 795), "down", visible=True),
            _npc("chizuru", 200002, NPC_CHIZURU, _p58(365, 865), "down", visible=True),
            _npc("kaede", 200003, NPC_KAEDE, _p58(374, 1580), "up", visible=False),
            _npc("chocobo", 200004, NPC_CHOCOBO, _p80(325, 1600), "up", size=(80, 80), visible=False),
        ],
        "steps": [
            # Opening camera pan DOWN into stone courtyard (~1.9s at speed=20) as Chizuru and Jiraiya walk into position
            {"parallel": [
                {"camera": {"to_pos": (374, 1021), "speed": 20}},
                {"move": "jiraiya", "to_pos": _p58(382, 835), "speed": 16},
                {"move": "chizuru", "to_pos": _p58(365, 935), "speed": 16},
            ]},
            {"parallel": [
                {"dir": "chizuru", "facing": "up"},
                {"dir": "jiraiya", "facing": "down"},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            # Jiraiya walks right-down onto the stone courtyard path facing Chizuru
            {"move": "jiraiya", "to_pos": _p58(522, 935), "speed": 14},
            {"parallel": [
                {"dir": "jiraiya", "facing": "left"},
                {"dir": "chizuru", "facing": "right"},
            ]},
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            # Kaede & her Chocobo arrive up the south stairs!
            {"parallel": [
                {"show": "kaede"},
                {"show": "chocobo"},
                {"move": "kaede", "to_pos": _p58(374, 1072), "speed": 16},
                {"move": "chocobo", "to_pos": _p80(325, 1085), "speed": 16},
            ]},
            {"parallel": [
                {"dir": "kaede", "facing": "up"},
                {"dir": "chocobo", "facing": "up"},
                {"dir": "chizuru", "facing": "down"},
                {"dir": "jiraiya", "facing": "down"},
            ]},
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            _say(dm, "210017"),
            # Jiraiya departs north to meet Hayate (offscreen north); camera pans slightly south onto Kaede & Chizuru
            {"move": "jiraiya", "to_pos": _p58(374, 520), "speed": 24},
            {"hide": "jiraiya"},
            {"camera": {"to_pos": (374, 1137), "speed": 19}},
            {"wait": 8},
            _say(dm, "210018"),
            _say(dm, "210019"),
            _say(dm, "210020"),
            {"letterbox": False},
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
# Scene 7: 397550302 — 어둠의 흔적 (297551 sm03, 18 dlgs, BGM 400306->400304)
# ---------------------------------------------------------------------------

def build_397550302(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}, {"id": 2, "name": FN_SWORD}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297551_CPK,  # 27x27 = 1566x1566 (safe cx=[320..1246], cy=[568..998])
        "start_tile": (14, 13),
        "camera": {"pos": (846, 771)},
        "bgm": BGM_SEWER1,  # 400306
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            # Hidden anchors for <name_npc=100009600> and <name_npc=100009200>
            _npc("kaede_ref", 200001, NPC_KAEDE, _p58(735, 710), "left", visible=False),
            _npc("miyuki_ref", 200002, NPC_MIYUKI, _p58(610, 745), "left", visible=False),
            # Active scene actors
            _npc("chizuru", 200004, NPC_CHIZURU, _p58(840, 735), "left", visible=True),
            _npc("kaede_m", 200005, NPC_KAEDE_MOUNT, _p80(925, 710), "left", size=(80, 80), visible=True),
            _obj("chiz_kneel", 200006, 1, _p58(505, 760), (58, 58), POSE_CHIZ_KNEEL, visible=False),
            _npc("miyuki", 200007, NPC_MIYUKI_DARK, _p58(615, 320), "down", visible=False),
            _npc("otogiri", 200008, NPC_OTOGIRI, _p58(637, 143), "down", visible=False),
            _obj("sakurafubuki", 200009, 2, (391, 763), (58, 10), (0, 0), visible=True, layer=1, scale=100),
        ],
        "steps": [
            {"wait": 12},
            # Start panning as Chizuru names the sword, then approach it.
            {"emote": "chizuru", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
            {"letterbox": True},
            {"camera": {"to_pos": (560, 771), "speed": 45}, "sync": False},
            _say(dm, "210001"),
            {"parallel": [
                {"move": "chizuru", "to_pos": _p58(542, 745), "speed": 30},
                {"move": "kaede_m", "to_pos": _p80(735, 710), "speed": 30},
            ]},
            {"parallel": [
                {"dir": "chizuru", "facing": "left"},
                {"dir": "kaede_m", "facing": "left"},
            ]},
            _say(dm, "210002"),
            _say(dm, "210003"),
            # Eerie silence -> brainwashed Miyuki descends from northern trees
            {"bgm_fadeout": 60},
            _say(dm, "210004"),
            {"parallel": [
                {"dir": "chizuru", "facing": "right"},
                {"show": "miyuki"},
                {"move": "miyuki", "to_pos": _p58(610, 745), "speed": 24},
            ]},
            {"parallel": [
                {"dir": "miyuki", "facing": "left"},
                {"dir": "kaede_m", "facing": "left"},
            ]},
            {"wait": 8},
            _say(dm, "210005"),
            # Sudden ambush! Miyuki dashes in & slashes Chizuru with poisoned blade!
            {"move": "miyuki", "to_pos": _p58(555, 745), "speed": 30},
            _bmb("2803", 2803, "atk_slash2_purple.bmb", 538, 745, scale=110),
            {"parallel": [
                {"emote": "chizuru", "kind": "exclamation", "frames": 42, "offset_x": 0, "offset_y": -10},
                # Keep the impulse bounded and terminate it explicitly.
                {"shake": {"power": 7, "speed": 4, "duration": 2}},
                {"wait": 16},
                {"shake": "stop"},
                {"move": "chizuru", "to_pos": _p58(505, 760), "speed": 20, "face_dir": False},
            ]},
            {"parallel": [
                {"swap_pose": ("chizuru", "chiz_kneel")},
                {"move": "miyuki", "to_pos": _p58(610, 745), "speed": 18, "face_dir": False},
            ]},
            {"dir": "miyuki", "facing": "left", "sync": True},
            {"bgm": BGM_TOWER1, "bgm_fade": 15},
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            # Kaede rides away urgently to offscreen right to summon help!
            {"move": "kaede_m", "to_pos": _p80(920, 710), "speed": 26},
            {"hide": "kaede_m"},
            {"wait": 12},
            # Otogiri drops through the canopy after Kaede rides away.
            {"parallel": [
                {"show": "otogiri"},
                {"move": "otogiri", "to_pos": _p58(672, 795), "speed": 44, "animate": False},
            ]},
            {"dir": "otogiri", "facing": "left", "sync": True},
            _bmb("2804", 2804, "eff_poisona_purple.bmb", 650, 780, scale=95),
            {"wait": 12},
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            _say(dm, "210017"),
            _say(dm, "210018"),
            {"letterbox": False},
            {"wait": 20},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_SWORD: assets[FN_SWORD]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 8: 397550401 — 급습 (Standard Map 271202 sm07, 14 dlgs, BGM 400307)
# ---------------------------------------------------------------------------

def build_397550401(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_271202_CPK,  # 171020200.cpk sm07: 13x53 = 754x3074 (safe cx=[320..434], cy=[568..2506])
        "start_tile": (6, 17),
        "camera": {"pos": (374, 963)},
        "bgm": BGM_CASTLE1,  # 400307
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            # Kaede & Chocobo at bottom courtyard facing worried villagers
            _npc("kaede", 200001, NPC_KAEDE, _p58(374, 1008), "up", visible=True),
            _npc("chocobo", 200002, NPC_CHOCOBO, _p80(374, 1054), "up", size=(80, 80), visible=True),
            # Exact 3 pixel-matched Japanese town villagers (dark woman, pink woman 여자, twin-buns child 아이)
            _npc("v_dark", 200003, NPC_VILL_DARK, _p58(262, 912), "down", visible=True),
            _npc("v_pink", 200004, NPC_VILL_PINK, _p58(344, 848), "down", visible=True),
            _npc("v_girl", 200005, NPC_VILL_GIRL, _p58(462, 888), "down", visible=True),
            # Jiraiya hurrying in from offscreen north palace stairs
            _npc("jiraiya", 200006, NPC_JIRAIYA, _p58(405, 510), "down", visible=False),
        ],
        "steps": [
            {"wait": 14},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            # Jiraiya sprints down from north stairs into the courtyard
            {"parallel": [
                {"show": "jiraiya"},
                {"move": "jiraiya", "to_pos": _p58(422, 848), "speed": 22},
            ]},
            {"dir": "jiraiya", "facing": "down", "sync": True},
            {"wait": 8},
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
            # Kaede resolves to ride to the border fortress; Jiraiya remains watching silently
            {"letterbox": False},
            {"parallel": [
                {"move": "kaede", "to_pos": _p58(374, 1540), "speed": 22},
                {"move": "chocobo", "to_pos": _p80(374, 1580), "speed": 22},
            ]},
            {"parallel": [
                {"hide": "kaede"},
                {"hide": "chocobo"},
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
# Scene 9: 397550402 — 함락 (Standard Map 271108 sm08, 18 dlgs, BGM 400108)
# ---------------------------------------------------------------------------

def build_397550402(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_271108_CPK,  # 171010800.cpk sm08: 32x32 = 1856x1856 (safe cx=[320..1536], cy=[568..1288])
        "start_tile": (14, 17),
        "camera": {"pos": (838, 995)},
        "bgm": BGM_ARMY,  # 400108
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("hayate", 200001, NPC_HAYATE, _p58(745, 920), "right", visible=True),
            _npc("jiraiya", 200002, NPC_JIRAIYA, _p58(778, 978), "right", visible=True),
            _npc("kaede", 200003, NPC_KAEDE, _p58(948, 1015), "left", visible=True),
            _npc("chocobo", 200004, NPC_CHOCOBO, _p80(978, 922), "left", size=(80, 80), visible=True),
            _obj("choco_sick", 200005, 1, _p80(978, 928), (80, 80), POSE_CHOCOBO_SICK, visible=False),
        ],
        "steps": [
            {"wait": 14},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            # Chocobo suddenly collapses from Otogiri's plague weed -> '!' emote + sick pose swap!
            {"emote": "chocobo", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"swap_pose": ("chocobo", "choco_sick")},
            {"dir": "kaede", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dm, "210010"),
            # Jiraiya steps across to inspect the Chocobo's infected foot
            {"move": "jiraiya", "to_pos": _p58(882, 928), "speed": 16},
            {"dir": "jiraiya", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            # Jiraiya & Hayate rush north through the golden arch (offscreen north) to rescue Chizuru & Miyuki
            {"parallel": [
                {"move": "jiraiya", "to_pos": _p58(838, 490), "speed": 24},
                {"move": "hayate", "to_pos": _p58(838, 500), "speed": 24},
            ]},
            {"parallel": [
                {"hide": "jiraiya"},
                {"hide": "hayate"},
            ]},
            # Kaede steps beside the golden arch looking after them
            {"move": "kaede", "to_pos": _p58(882, 950), "speed": 12},
            {"dir": "kaede", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dm, "210016"),
            _say(dm, "210017"),
            _say(dm, "210018"),
            {"letterbox": False},
            {"wait": 16},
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
# Scene 10: 397550501 — 행실을 돌아보며 (297551 sm04, 18 dlgs, BGM 400205)
# ---------------------------------------------------------------------------

def build_397550501(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_297551_CPK,  # 39x33 = 2262x1914 (safe cx=[320..1942], cy=[568..1346])
        "start_tile": (11, 17),
        "camera": {"pos": (642, 1014)},
        "bgm": BGM_DESERTED_MET,  # 400205
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            _npc("jiraiya", 200001, NPC_JIRAIYA, _p58(706, 605), "down", visible=True),
            _npc("hayate", 200002, NPC_HAYATE, _p58(601, 545), "down", visible=True),
        ],
        "steps": [
            # Father and son walk south into the rocky wasteland clearing
            {"parallel": [
                {"move": "jiraiya", "to_pos": _p58(706, 825), "speed": 14},
                {"move": "hayate", "to_pos": _p58(601, 760), "speed": 14},
            ]},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            # Jiraiya walks ahead south to scout camp while Hayate pauses with '...' emote in silent thought
            {"move": "jiraiya", "to_pos": _p58(716, 1248), "speed": 32},
            {"dir": "jiraiya", "facing": "down", "sync": True},
            {"emote": "hayate", "kind": "silence", "frames": 48, "offset_x": 0, "offset_y": -10},
            {"wait": 8},
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            # Keep Jiraiya below the dialogue edge through Hayate's monologue.
            # Pan south with Hayate, stopping at the bottom of the map.
            {"parallel": [
                {"camera": {"to_pos": (642, 1346), "speed": 44}},
                {"move": "hayate", "to_pos": _p58(601, 1248), "speed": 40},
            ]},
            {"parallel": [
                {"dir": "hayate", "facing": "right"},
                {"dir": "jiraiya", "facing": "left"},
            ]},
            {"wait": 8},
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            # Jiraiya steps slightly back right, pauses in remorse, and apologizes to Hayate
            {"move": "jiraiya", "to_pos": _p58(758, 1248), "speed": 10},
            {"dir": "jiraiya", "facing": "left", "sync": True},
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            _say(dm, "210017"),
            {"emote": "jiraiya", "kind": "silence", "frames": 48, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            _say(dm, "210018"),
            # Both resume their search heading east
            {"letterbox": False},
            {"parallel": [
                {"move": "jiraiya", "to_pos": _p58(1016, 1248), "speed": 24},
                {"move": "hayate", "to_pos": _p58(936, 1248), "speed": 24},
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
# Scene 11: 397550502 — 자신의 마음에 지다 (297551 sm04, 14 dlgs, BGM 400304->400323)
# ---------------------------------------------------------------------------

def build_397550502(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_297551_CPK,  # 39x33 = 2262x1914 (safe cx=[320..1942], cy=[568..1346])
        "start_tile": (12, 13),
        "camera": {"pos": (738, 774)},
        "bgm": BGM_TOWER1,  # 400304
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": False,
        "actors": [
            # Hidden anchor for <name_npc=100009200>
            _npc("miyuki_ref", 200001, NPC_MIYUKI, _p58(1735, 755), "left", visible=False),
            # Left-ridge opening actors (cx=738)
            _npc("hayate", 200002, NPC_HAYATE, _p58(620, 745), "right", visible=True),
            _npc("jiraiya", 200003, NPC_JIRAIYA, _p58(740, 580), "down", visible=True),
            _npc("otogiri", 200004, NPC_OTOGIRI, _p58(380, 715), "right", visible=False),
            # Right-ridge Shadow Bind & aftermath actors (cx=1614 — pre-placed offscreen right for seamless pan!)
            _obj("jir_cast", 200005, 1, _p58(1570, 715), (58, 58), POSE_JIR_CAST, visible=True),
            _obj("hay_ready", 200006, 1, _p58(1445, 760), (58, 58), POSE_HAY_READY, visible=True),
            _npc("miyuki", 200007, NPC_MIYUKI_DARK, _p58(1735, 755), "left", visible=True),
            _obj("jir_down", 200008, 1, _p58(1535, 640), (58, 58), POSE_JIR_DOWN, visible=False),
            _obj("miyuki_down", 200009, 1, _p58(1715, 795), (58, 58), POSE_MIYUKI_DOWN, visible=False),
        ],
        "steps": [
            # Jiraiya dashes down-right onto ridge ahead of Hayate
            {"move": "jiraiya", "to_pos": _p58(812, 655), "speed": 22},
            {"dir": "jiraiya", "facing": "right", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            _say(dm, "210002"),
            # Jiraiya dashes east offscreen to bind Miyuki; Otogiri walks in from left behind Hayate!
            {"move": "jiraiya", "to_pos": _p58(1100, 655), "speed": 28},
            {"hide": "jiraiya"},
            {"move": "hayate", "to_pos": _p58(940, 745), "speed": 22},
            {"emote": "hayate", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
            {"dir": "hayate", "facing": "left", "sync": True},
            _say(dm, "210003"),
            {"parallel": [
                {"show": "otogiri"},
                {"move": "otogiri", "to_pos": _p58(580, 715), "speed": 18},
            ]},
            {"dir": "otogiri", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            # Hayate rushes east offscreen as camera pans RIGHT swiftly (2.5s at speed=58) to Shadow Bind standoff!
            {"move": "hayate", "to_pos": _p58(1100, 745), "speed": 30},
            {"hide": "hayate"},
            {"camera": {"to_pos": (1614, 774), "speed": 58}},
            {"hide": "otogiri"},
            # Official Area 755 Shadow Bind (影縫い) Bishamon VFX between Jiraiya and Miyuki!
            _bmb("2807", 2807, "map_storyevent07_kageshibari_back.bmb", 1650, 738, scale=100, layer=1),
            _bmb("2808", 2808, "map_storyevent07_kageshibari_front.bmb", 1650, 738, scale=100, layer=7),
            {"wait": 14},
            _say(dm, "210009"),
            # Miyuki unleashes catastrophic dark blast -> BGM cuts -> explosion + shake + whiteout!
            {"letterbox": False},
            {"bgm_fadeout": 60},
            _bmb("2809", 2809, "map_zoldat_explosion.bmb", 1650, 725, scale=160, layer=7),
            {"shake": {"power": 10, "speed": 4, "duration": 3}},
            {"wait": 36},
            {"shake": "stop"},
            {"raw_cmd": {"op": "stop_bishamon", "effect_id": 2807}},
            {"raw_cmd": {"op": "stop_bishamon", "effect_id": 2808}},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 40},
            # Aftermath: Jiraiya & Miyuki lie fallen; Hayate stands shaken on left
            {"parallel": [
                {"hide": "jir_cast"},
                {"hide": "miyuki"},
                {"hide": "hay_ready"},
                {"show": "jir_down"},
                {"show": "miyuki_down"},
                {"teleport": "hayate", "to_pos": _p58(1355, 760)},
                {"show": "hayate"},
                {"dir": "hayate", "facing": "right"},
            ]},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 20},
            {"wait": 16},
            {"letterbox": True},
            _say(dm, "210010"),
            # Hayate rushes first to Miyuki, checks her pulse
            {"move": "hayate", "to_pos": _p58(1665, 775), "speed": 22},
            {"dir": "hayate", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210011"),
            _say(dm, "210012"),
            # Hayate rushes up to fatally wounded Jiraiya
            {"move": "hayate", "to_pos": _p58(1535, 645), "speed": 26},
            {"dir": "hayate", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210013"),
            # Keep Jiraiya's last words unscored. Music returns for Hayate's reply.
            {"bgm": BGM_DESERTED_CST, "bgm_fade": 90},
            _say(dm, "210014"),
            {"letterbox": False},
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
# Gate 1 Offline Structural + Roundtrip + TOC/ITOC + BGM/VFX Verifier
# ---------------------------------------------------------------------------

def _index_jp_bmb_effects() -> set[str]:
    out: set[str] = set()
    for bp in sorted(JP_PACK.glob("battleEffect*.cpk")):
        cf = gate1.CpkFile(bp)
        for e in cf.entries:
            if e.filename.lower().endswith(".bmb"):
                out.add(e.filename)
    return out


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
        if not pfn.startswith("c755p1_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates c755p1_ prefix/<=15 char rule: {pfn!r}")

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
                        if bname not in jp_bmb_set:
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
    teller_ids: set[str] = set()
    for ln in [x for x in raw_teller.split("\r\n") if x]:
        if ln.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in event_teller line: {ln!r}")
        teller_ids.add(ln.split(",", 1)[0])

    # Zero Gate 1 teller warnings (<name=> and <name_npc=> strict alignment)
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
        "vfx": bmbs_used,
        "pngs": expected_pngs,
        "cpk_mode": cpk_mode,
        "align": align,
        "toc_sorted": True,
        "itoc_bijection": bijection,
        "transition_flags": 0,
        "transition_ops_checked": trans_checked,
        "warn": 0,
        "fail": 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_CPKS_DIR, help=f"Output directory (default: {OUT_CPKS_DIR})")
    ap.add_argument("--qa-report-dir", type=Path, default=QA_REPORT_DIR, help=f"Gate report directory (default: {QA_REPORT_DIR})")
    ap.add_argument("--dump-assets", type=Path, default=None, help="Optional directory to save c755p1_*.png for visual inspection")
    ap.add_argument("--no-device", action="store_true", help="Gate 1 offline verification mode (no ADB/device touch)")
    args = ap.parse_args()

    scenes_by_id = load_part1_dialogues()
    assets = build_custom_assets()
    if args.dump_assets is not None:
        args.dump_assets.mkdir(parents=True, exist_ok=True)
        for fn, data in assets.items():
            (args.dump_assets / fn).write_bytes(data)

    sub_297551 = ebc.load_submaps_from_map_cpk(MAP_297551_CPK)
    sub_271202 = ebc.load_submaps_from_map_cpk(MAP_271202_CPK)
    sub_271108 = ebc.load_submaps_from_map_cpk(MAP_271108_CPK)
    jp_bmb_set = _index_jp_bmb_effects()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[tuple[int, int, int]], list[int]]] = [
        ("397550101", build_397550101(scenes_by_id["397550101"], assets), TEMPLATE_5FILE, [FN_TITLE, FN_POSE], sub_297551, [0]),
        ("397550102", build_397550102(scenes_by_id["397550102"], assets), TEMPLATE_4FILE, [FN_POSE], sub_297551, [1]),
        ("397550201", build_397550201(scenes_by_id["397550201"], assets), TEMPLATE_3FILE, [], sub_297551, [2]),
        ("397550202", build_397550202(scenes_by_id["397550202"], assets), TEMPLATE_3FILE, [], sub_297551, [3]),
        ("397550203", build_397550203(scenes_by_id["397550203"], assets), TEMPLATE_4FILE, [FN_POSE], sub_297551, [3]),
        ("397550301", build_397550301(scenes_by_id["397550301"], assets), TEMPLATE_3FILE, [], sub_271202, [7]),
        ("397550302", build_397550302(scenes_by_id["397550302"], assets), TEMPLATE_5FILE, [FN_POSE, FN_SWORD], sub_297551, [3]),
        ("397550401", build_397550401(scenes_by_id["397550401"], assets), TEMPLATE_3FILE, [], sub_271202, [7]),
        ("397550402", build_397550402(scenes_by_id["397550402"], assets), TEMPLATE_4FILE, [FN_POSE], sub_271108, [8]),
        ("397550501", build_397550501(scenes_by_id["397550501"], assets), TEMPLATE_3FILE, [], sub_297551, [4]),
        ("397550502", build_397550502(scenes_by_id["397550502"], assets), TEMPLATE_4FILE, [FN_POSE], sub_297551, [4]),
    ]

    total_rows = 0
    expected_total = 0
    scene_reports: list[dict[str, Any]] = []
    for stem, doc, tpl, pngs, exp_submaps, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(
            cpk_out, stem, pngs, exp_submaps, active_mids, scenes_by_id[stem]["dialogue"], jp_bmb_set
        )
        scene_reports.append(rep)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    # Global CCTextureCache collision check across all 11 Part 1 CPKs + 3 base maps + JP base CPKs
    tex_seen: dict[str, tuple[str, str]] = {}
    for cp in [MAP_297551_CPK, MAP_271202_CPK, MAP_271108_CPK] + [out_dir / f"{stem}.cpk" for stem, *_ in jobs]:
        cf_t = gate1.CpkFile(cp)
        for e in cf_t.entries:
            low = e.filename.lower()
            if not low.endswith(".png"):
                continue
            h = hashlib.sha256(cf_t.read_entry(e)).hexdigest()
            if low in tex_seen and tex_seen[low][1] != h:
                # Standard maps 171020200 & 171010800 may share identical mapchips; only custom assets must never collide
                if not low.startswith("mapchip_"):
                    raise RuntimeError(f"CCTextureCache collision on {low}: {tex_seen[low][0]} vs {cp.name}")
            tex_seen[low] = (cp.name, h)

    custom_pngs = {k for k in tex_seen if k.startswith("c755p1_")}
    for jp_base in ("town1.cpk", "map_common.cpk", "npc1.cpk"):
        jp_p = JP_PACK / jp_base
        if not jp_p.is_file():
            continue
        cf_j = gate1.CpkFile(jp_p)
        for e in cf_j.entries:
            low = e.filename.lower()
            if low in custom_pngs:
                raise RuntimeError(f"CCTextureCache collision against {jp_base}: {low}")

    if total_rows != 178 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 178)")

    qa_report_dir: Path = args.qa_report_dir
    qa_report_dir.mkdir(parents=True, exist_ok=True)
    gate1_summary = {
        "area_id": 755,
        "part": "part1_stages_1_5",
        "mode": "no_device",
        "verdict": "PASS",
        "scenes_passed": len(scene_reports),
        "scenes_total": len(jobs),
        "WARN": 0,
        "FAIL": 0,
        "dialogue_lines_verified": total_rows,
        "unique_custom_pngs": sorted(custom_pngs),
        "cctexturecache_collisions": 0,
        "scenes": scene_reports,
    }
    report_path = qa_report_dir / "gate1_part1_report.json"
    report_path.write_text(json.dumps(gate1_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"\nALL 11 AREA-755 PART 1 CPKs VERIFIED "
        f"({total_rows}/178 verbatim KO dialogues, WARN=0, FAIL=0, 0 JP chars, 0 ASCII commas, "
        f"0 transition flags, {len(custom_pngs)} custom PNGs / 0 CCTextureCache collisions) -> {report_path}"
    )


if __name__ == "__main__":
    main()
