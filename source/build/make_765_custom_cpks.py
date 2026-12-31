#!/usr/bin/env python3
"""Compile all 12 custom-map (29765100.cpk) scenes of Story Event 765 (グンガンの至宝 / 군간의 지보).

Reads:
  - translations/story-reconstruct/765_s1_s2_dialogues.json
  - translations/story-reconstruct/765_s3_s4_dialogues.json
  - translations/story-reconstruct/765_s5_s6_dialogues.json
  - translations/story-reconstruct/765_s7_s8_dialogues.json
  - build/out/story_reconstruct/765/29765100.cpk (12 submaps sm00..sm11, visually approved)
  - Genuine JP sprite sheets in D:/Downloads/ffbejpdata/ffbejpdata/:
      * npc1.cpk: npc100010600 (Kunshira), npc100010610 (Kunshira bipedal), npc100010800 (Wadow), npc100010900 (Erwin)
      * 550611203.cpk/npc100010601.png (290x116): downcast & green-sword battle stance
      * 550310406.cpk/npc100010801.png (290x116): growl, downcast, flat-down, tumbled, back-shuriken stances
      * 3071010702.cpk/npc100010901.png (174x348): bow/arms-crossed & ice-sword stances
  - Deterministic event-exclusive props from build/out/story_reconstruct/765/videos/jp_hnxJAXRA0-k.mp4:
      * c765p2_titl.png (640x96): Korean title banner '군간의 지보' matching JP eventname_765.png
      * c765p2_dor3.png: sm03 open doorway overlay (397650502)
      * c765p2_dor5.png: sm05 closed and open gate (397650602)
      * c765p2_rock.png: sm05 rolling boulder trap (397650602)
      * c765p2_boss.png: sm10 corrupted altar Kraken boss head (397650802)
      * c765p2_orb.png:  sm11 glowing red stone tablet/orb on altar (397650803)
  - Clean CriWare CPK templates (Sorted=1, CpkMode=2, Align=8):
      * 737060701.cpk (3-file, 0 PNGs)
      * 111010101.cpk (4-file, 1 PNG)
      * 122010204.cpk (5-file, 2 PNGs)
      * 11201060611.cpk (7-file, 4 PNGs)
      * 171010803.cpk (8-file, 5 PNGs)

Outputs (under build/out/story_reconstruct/765/cpks/):
  1.  397650102.cpk (sm00 — 0 dlgs, title card opening)
  2.  397650103.cpk (sm00 — 11 dlgs)
  3.  397650402.cpk (sm01 — 7 dlgs)
  4.  397650501.cpk (sm02 — 24 dlgs)
  5.  397650502.cpk (sm03 — 19 dlgs)
  6.  397650601.cpk (sm04 — 7 dlgs)
  7.  397650602.cpk (sm05 — 17 dlgs, 4-section cross-pedestal hall)
  8.  397650701.cpk (sm06 — 7 dlgs)
  9.  397650702.cpk (sm07 — 16 dlgs)
  10. 397650801.cpk (sm08 — 7 dlgs)
  11. 397650802.cpk (sm09 -> sm10 -> sm09 — 7 dlgs, switch-based multi-submap)
  12. 397650803.cpk (sm11 — 15 dlgs)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_765_custom_cpks.py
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
import cpk_inplace  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
from story_backgrounds import scene_links  # noqa: E402
import video_scene_tracker as vst  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
AREA_DIR = ROOT / "build" / "out" / "story_reconstruct" / "765"
OUT_DIR = AREA_DIR / "cpks"
MAP_297651_CPK = AREA_DIR / "29765100.cpk"
JP_VID = AREA_DIR / "videos" / "jp_hnxJAXRA0-k.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"    # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"    # 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"    # 2 PNG slots
TEMPLATE_7FILE = JP_PACK / "11201060611.cpk"  # 4 PNG slots
TEMPLATE_8FILE = JP_PACK / "171010803.cpk"    # 5 PNG slots

# Unique CCTextureCache-safe custom PNG filenames (<= 15 chars, prefix c765p2_)
FN_TITL = "c765p2_titl.png"  # 640x96 Korean episode title '군간의 지보'
FN_KSD1 = "c765p2_ksd1.png"  # 58x58  Kunshira downcast pose 1 (550611203/npc100010601 cell 0,0)
FN_KSSW = "c765p2_kssw.png"  # 58x58  Kunshira green-sword battle stance (550611203/npc100010601 cell 4,0)
FN_WDGR = "c765p2_wdgr.png"  # 58x58  Wadow crouched growl stance (550310406/npc100010801 cell 0,0)
FN_WDDW = "c765p2_wddw.png"  # 58x58  Wadow downcast head-lowered stance (550310406/npc100010801 cell 1,0)
FN_WDBK = "c765p2_wdbk.png"  # 58x58  Wadow back-shuriken battle stance (550310406/npc100010801 cell 0,1)
FN_WDFL = "c765p2_wdfl.png"  # 116x58 Wadow knocked-down flat on belly (550310406/npc100010801 cells 2,0+3,0)
FN_WDTB = "c765p2_wdtb.png"  # 58x116 Wadow tumbled/flying backward (550310406/npc100010801 cells 4,0+4,1)
FN_EWSW = "c765p2_ewsw.png"  # 116x58 Erwin ice-sword battle stance (3071010702/npc100010901 cells 1,0+2,0)
FN_EWBW = "c765p2_ewbw.png"  # 58x58  Erwin polite arms-crossed bow (3071010702/npc100010901 cell 0,0)
FN_DOR3 = "c765p2_dor3.png"  # sm03 open doorway overlay
FN_DOR5 = "c765p2_dor5.png"  # sm05 closed and open gate
FN_ROCK = "c765p2_rock.png"  # sm05 giant rolling boulder
FN_BOSS = "c765p2_boss.png"  # sm10 corrupted altar Kraken boss head
FN_ORB = "c765p2_orb.png"    # sm11 glowing red stone tablet/orb

# Verified native NPC IDs (from F_NPC_MST + npc1.cpk)
NPC_KUNSHIRA = 100010600        # 58x58 4-legged Kunshira
NPC_KUNSHIRA_STAND = 100010610  # 58x58 bipedal Kunshira (クンシラ（立ち）)
NPC_WADOW = 100010800           # 58x58 Wadow
NPC_ERWIN = 100010900           # 58x58 Erwin

# Switch ID for 397650802 (sm09 -> sm10 -> sm09 revisit, reset to 0 before end_scene)
SWITCH_802 = 19100039

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)

JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")

# JP reference viewport geometry (from stages_video_index.json)
JP_CROP_X = (657, 1263)
JP_CROP_Y = (18, 1062)
JP_VW = JP_CROP_X[1] - JP_CROP_X[0]  # 606
JP_VH = JP_CROP_Y[1] - JP_CROP_Y[0]  # 1044
JP_SCALE = 0.94688


# ---------------------------------------------------------------------------
# Archival sprite & prop builders
# ---------------------------------------------------------------------------

def _extract_png_from_cpk(cpk_path: Path, filename: str) -> bytes:
    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
    for e in pack.file_infos():
        if e.filename.lower() == filename.lower():
            data = pack.file_bytes(e.toc_index)
            try:
                Image.open(io.BytesIO(data)).verify()
                return data
            except Exception:
                return extract_cpk_files(cpk_path, {e.filename})[e.filename]
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _crop_rect(png_bytes: bytes, x0: int, y0: int, x1: int, y1: int) -> bytes:
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    buf = io.BytesIO()
    im.crop((x0, y0, x1, y1)).save(buf, format="PNG")
    return buf.getvalue()


def _rgba_to_png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def render_title_765_ko_bytes(title: str = "군간의 지보") -> bytes:
    """Render 640x96 emerald-mint metallic serif Korean title matching JP town1.cpk/eventname_765.png."""
    w, h, s = 640, 96, 2
    sw, sh = w * s, h * s
    font_path = next((p for p in TITLE_FONT_CANDIDATES if p.is_file()), None)
    if font_path is None:
        raise FileNotFoundError("No Korean TTF font found for title rendering")
    font = ImageFont.truetype(str(font_path), 62 * s)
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
    tracking = int(4 * s)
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

    # Soft dark outer shadow
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(19))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(9)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [8.0, 20.0, 14.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.90, 0.0, 1.0) * 255.0

    # Dark forest-green double outline matching eventname_765.png
    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_mid = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    rim_inner = np.array(mask_bold.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.24, 0.52, 0.78, 1.0], dtype=np.float32)
    cols = np.array([
        [255, 255, 255],
        [222, 255, 238],
        [118, 224, 178],
        [66,  178, 134],
        [44,  136, 102],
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
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 46.0 - bot_bevel[:, :, None] * 34.0, 0, 255)

    def _over(dst: np.ndarray, rgb: np.ndarray | list[float], alpha: np.ndarray) -> np.ndarray:
        a = np.clip(alpha, 0.0, 1.0)[:, :, None]
        da = dst[:, :, 3:4] / 255.0
        out_a = a + da * (1.0 - a)
        src_c = np.broadcast_to(np.array(rgb, dtype=np.float32), (sh, sw, 3))
        out_rgb = np.where(out_a > 1e-6, (src_c * a + dst[:, :, :3] * da * (1.0 - a)) / np.maximum(out_a, 1e-6), 0.0)
        return np.concatenate([out_rgb, out_a * 255.0], axis=2)

    comp = shadow_layer
    comp = _over(comp, [10.0, 32.0, 18.0], rim_outer)
    comp = _over(comp, [48.0, 112.0, 78.0], rim_mid)
    comp = _over(comp, [14.0, 44.0, 26.0], rim_inner)
    comp = _over(comp, fill_rgb, m)

    img = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _fill_largest_contour(mask: np.ndarray) -> np.ndarray:
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return mask
    big = max(cnts, key=cv2.contourArea)
    out = np.zeros_like(mask)
    cv2.drawContours(out, [big], -1, 255, thickness=cv2.FILLED)
    return out


def _extract_event_props() -> tuple[dict[str, bytes], dict[str, tuple[int, int, int, int]]]:
    """Deterministically extract the 5 event-exclusive map props from JP reference video vs 29765100.cpk."""
    cap = cv2.VideoCapture(str(JP_VID))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 58.572)

    def grab(t: float) -> np.ndarray:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
        ok, raw = cap.read()
        if not ok:
            raise RuntimeError(f"Failed to read JP video frame at t={t}")
        return raw[JP_CROP_Y[0] : JP_CROP_Y[1], JP_CROP_X[0] : JP_CROP_X[1]]

    def render_bg(sm: int, cam: tuple[float, float]) -> tuple[np.ndarray, float, float]:
        bgr, _ = vst.render_submap_reference(MAP_297651_CPK, JP_PACK / "map_common.cpk", target_map_id=sm)
        lw = cam[0] - (JP_VW / 2.0) / JP_SCALE
        tw = cam[1] - (JP_VH / 2.0) / JP_SCALE
        M = np.float32([[JP_SCALE, 0, -lw * JP_SCALE], [0, JP_SCALE, -tw * JP_SCALE]])
        return cv2.warpAffine(bgr, M, (JP_VW, JP_VH), flags=cv2.INTER_AREA), lw, tw

    props_bytes: dict[str, bytes] = {}
    props_meta: dict[str, tuple[int, int, int, int]] = {}  # fn -> (wx, wy, ww, wh)

    # 1. sm03 open doorway overlay (397650502, t=945.8s, cam=(551.3, 728.7))
    f_dor3 = grab(945.8)
    lw3 = 551.3 - (JP_VW / 2.0) / JP_SCALE
    tw3 = 728.7 - (JP_VH / 2.0) / JP_SCALE
    vx0, vy0, vx1, vy1 = 235, 18, 375, 175
    ww, wh = int(round((vx1 - vx0) / JP_SCALE)), int(round((vy1 - vy0) / JP_SCALE))
    rgba = cv2.resize(
        np.dstack([cv2.cvtColor(f_dor3[vy0:vy1, vx0:vx1], cv2.COLOR_BGR2RGB), np.full((vy1 - vy0, vx1 - vx0), 255, dtype=np.uint8)]),
        (ww, wh),
        interpolation=cv2.INTER_AREA,
    )
    props_bytes[FN_DOR3] = _rgba_to_png_bytes(rgba)
    props_meta[FN_DOR3] = (int(round(lw3 + vx0 / JP_SCALE)), int(round(tw3 + vy0 / JP_SCALE)), ww, wh)

    # 2. sm05 north gate. Match the stone frame across the last shake.
    lw5 = 1362.4 - (JP_VW / 2.0) / JP_SCALE
    tw5 = 627.3 - (JP_VH / 2.0) / JP_SCALE
    vx0, vy0, vx1, vy1 = 230, 55, 375, 195
    ww, wh = int(round((vx1 - vx0) / JP_SCALE)), int(round((vy1 - vy0) / JP_SCALE))
    gate_cells = []
    for t, dx in ((1156.24, -2), (1157.5, 0)):
        crop = grab(t)[vy0:vy1, vx0 + dx:vx1 + dx]
        gate_cells.append(cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2RGBA), (ww, wh), interpolation=cv2.INTER_AREA))
    props_bytes[FN_DOR5] = _rgba_to_png_bytes(np.vstack(gate_cells))
    props_meta[FN_DOR5] = (int(round(lw5 + vx0 / JP_SCALE)), int(round(tw5 + vy0 / JP_SCALE)), ww, wh)

    # 3. sm05 giant rolling boulder (397650602, t=1084.82s — Wadow clear to right, clip bottom dust)
    f_rk = grab(1084.82)
    vx0, vy0, vx1, vy1 = 42, 235, 290, 428
    sub_rk = f_rk[vy0:vy1, vx0:vx1]
    b_, g_, r_ = sub_rk[:, :, 0].astype(np.int16), sub_rk[:, :, 1].astype(np.int16), sub_rk[:, :, 2].astype(np.int16)
    luma = (b_ + g_ + r_) / 3.0
    sat = np.maximum(np.maximum(np.abs(r_ - g_), np.abs(g_ - b_)), np.abs(r_ - b_))
    # Boulder is neutral gray (low chroma, bright vs dark yellow-green mossy stone)
    m = ((sat < 22) & (luma > 46)).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    m = _fill_largest_contour(m)
    ys, xs = np.where(m > 0)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    ww, wh = int(round((x1 - x0) / JP_SCALE)), int(round((y1 - y0) / JP_SCALE))
    rgba = cv2.resize(
        np.dstack([cv2.cvtColor(sub_rk[y0:y1, x0:x1], cv2.COLOR_BGR2RGB), m[y0:y1, x0:x1]]),
        (ww, wh),
        interpolation=cv2.INTER_AREA,
    )
    props_bytes[FN_ROCK] = _rgba_to_png_bytes(rgba)
    props_meta[FN_ROCK] = (385, 620, ww, wh)

    # 4. sm10 Kraken boss head (397650802, t=1346.0s, cam=(551.3, 783.6); trim yellow torch glow at top)
    bg10, lw10, tw10 = render_bg(10, (551.3, 783.6))
    f_boss = grab(1346.0)
    vx0, vy0, vx1, vy1 = 222, 76, 378, 250
    sub_fb = f_boss[vy0:vy1, vx0:vx1]
    diff = np.max(np.abs(sub_fb.astype(np.float32) - bg10[vy0:vy1, vx0:vx1].astype(np.float32)), axis=2)
    b_, g_, r_ = sub_fb[:, :, 0].astype(np.int16), sub_fb[:, :, 1].astype(np.int16), sub_fb[:, :, 2].astype(np.int16)
    torch_glow = (np.arange(vy1 - vy0)[:, None] < 24) & (r_ > b_ + 18) & (g_ > b_ + 12) & (g_ < r_ + 10)
    m = ((diff > 20) & (~torch_glow)).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    m = _fill_largest_contour(m)
    ys, xs = np.where(m > 0)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    ww, wh = int(round((x1 - x0) / JP_SCALE)), int(round((y1 - y0) / JP_SCALE))
    rgba = cv2.resize(
        np.dstack([cv2.cvtColor(sub_fb[y0:y1, x0:x1], cv2.COLOR_BGR2RGB), m[y0:y1, x0:x1]]),
        (ww, wh),
        interpolation=cv2.INTER_AREA,
    )
    props_bytes[FN_BOSS] = _rgba_to_png_bytes(rgba)
    props_meta[FN_BOSS] = (int(round(lw10 + (vx0 + x0) / JP_SCALE)), int(round(tw10 + (vy0 + y0) / JP_SCALE)) - 6, ww, wh)

    # 5. sm11 red stone orb/tablet on pedestal (397650803, diff t=1386.0 vs t=1432.0)
    f_orb = grab(1386.0)
    f_no = grab(1432.0)
    lw11 = 552.3 - (JP_VW / 2.0) / JP_SCALE
    tw11 = 783.6 - (JP_VH / 2.0) / JP_SCALE
    vx0, vy0, vx1, vy1 = 250, 240, 355, 335
    diff = np.max(np.abs(f_orb[vy0:vy1, vx0:vx1].astype(np.float32) - f_no[vy0:vy1, vx0:vx1].astype(np.float32)), axis=2)
    m = (diff > 20).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    m = _fill_largest_contour(m)
    ys, xs = np.where(m > 0)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    ww, wh = int(round((x1 - x0) / JP_SCALE)), int(round((y1 - y0) / JP_SCALE))
    rgba = cv2.resize(
        np.dstack([cv2.cvtColor(f_orb[vy0 + y0 : vy0 + y1, vx0 + x0 : vx0 + x1], cv2.COLOR_BGR2RGB), m[y0:y1, x0:x1]]),
        (ww, wh),
        interpolation=cv2.INTER_AREA,
    )
    # Stack a bottom cell (ww x wh) containing a 4x4 patch of the empty pedestal (f_no) so:
    # (1) orb -> orb_empty pose-swap leaves the empty pedestal visually seamless without onscreen_pop,
    # (2) Gate 1 non-zero alpha & Gate 2 SimRenderer (>40 alpha) both pass cleanly.
    empty_cell = np.zeros((wh, ww, 4), dtype=np.uint8)
    ped_patch = cv2.resize(
        cv2.cvtColor(f_no[vy0 + y0 : vy0 + y1, vx0 + x0 : vx0 + x1], cv2.COLOR_BGR2RGB),
        (ww, wh),
        interpolation=cv2.INTER_AREA,
    )
    cy_p, cx_p = wh // 2, ww // 2
    empty_cell[max(0, cy_p - 2) : cy_p + 2, max(0, cx_p - 2) : cx_p + 2, :3] = ped_patch[max(0, cy_p - 2) : cy_p + 2, max(0, cx_p - 2) : cx_p + 2]
    empty_cell[max(0, cy_p - 2) : cy_p + 2, max(0, cx_p - 2) : cx_p + 2, 3] = 255
    rgba_2cell = np.vstack([rgba, empty_cell])
    props_bytes[FN_ORB] = _rgba_to_png_bytes(rgba_2cell)
    props_meta[FN_ORB] = (int(round(lw11 + (vx0 + x0) / JP_SCALE)), int(round(tw11 + (vy0 + y0) / JP_SCALE)), ww, wh)

    cap.release()
    return props_bytes, props_meta


def build_all_custom_assets() -> tuple[dict[str, bytes], dict[str, tuple[int, int, int, int]]]:
    k601 = _extract_png_from_cpk(JP_PACK / "550611203.cpk", "npc100010601.png")
    w801 = _extract_png_from_cpk(JP_PACK / "550310406.cpk", "npc100010801.png")
    e901 = _extract_png_from_cpk(JP_PACK / "3071010702.cpk", "npc100010901.png")

    assets: dict[str, bytes] = {
        FN_TITL: render_title_765_ko_bytes("군간의 지보"),
        FN_KSD1: _crop_rect(k601, 0, 0, 58, 58),         # cell (0,0) downcast
        FN_KSSW: _crop_rect(k601, 232, 0, 290, 58),      # cell (4,0) green-sword stance
        FN_WDGR: _crop_rect(w801, 0, 0, 58, 58),         # cell (0,0) crouched growl
        FN_WDDW: _crop_rect(w801, 58, 0, 116, 58),       # cell (1,0) downcast/head-lowered
        FN_WDBK: _crop_rect(w801, 0, 58, 58, 116),       # cell (0,1) back-shuriken stance
        FN_WDFL: _crop_rect(w801, 116, 0, 232, 58),      # cells (2,0)+(3,0) flat-down knocked out
        FN_WDTB: _crop_rect(w801, 232, 0, 290, 116),     # cells (4,0)+(4,1) tumbled flying
        FN_EWSW: _crop_rect(e901, 58, 0, 174, 58),       # cells (1,0)+(2,0) ice-sword stance
        FN_EWBW: _crop_rect(e901, 0, 0, 58, 58),         # cell (0,0) arms-crossed bow
    }
    prop_bytes, prop_meta = _extract_event_props()
    assets.update(prop_bytes)
    return assets, prop_meta


# ---------------------------------------------------------------------------
# Dialogue, actor, and multi-submap helpers
# ---------------------------------------------------------------------------

def load_all_765_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(DIALOGUES_DIR.glob("765_s*_dialogues.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for sc in d["scenes"]:
            out[str(sc["scene_id"])] = sc
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    out: dict[int, str] = {}
    for tid_str, info in (scene_json.get("event_teller") or {}).items():
        ko = str(info["ko"]) if isinstance(info, dict) else str(info)
        out[int(tid_str)] = ko
    return out


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    """Embed verified 3rd-party-reviewed Korean ko_event_text 1:1 verbatim."""
    row = dmap[row_id]
    return {
        "say": str(row["ko_event_text"]),
        "text_id": int(row_id),
    }


def _npc(
    name: str,
    event_id: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str = "down",
    visible: bool = True,
    layer: int = 2,
    size: tuple[int, int] = (58, 58),
    scale: int = 186,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": event_id,
        "npc_id": npc_id,
        "pos": pos,
        "size": size,
        "dir": facing,
        "visible": visible,
        "scale": scale,
        "layer": layer,
        "anime_setting": 0,
        "anime_pattern": 4,
        "anime_frame": 20,
    }


def _pose(
    name: str,
    event_id: int,
    image_id: int,
    size: tuple[int, int],
    pos: tuple[int, int],
    visible: bool = False,
    layer: int = 2,
    revers: int = 0,
    scale: int = 186,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": event_id,
        "image_id": image_id,
        "image_x": 0,
        "image_y": 0,
        "size": size,
        "pos": pos,
        "dir": "down",  # EVENT_TYPE_OBJECT MUST keep dir=0 (Gate 1)
        "visible": visible,
        "scale": scale,
        "layer": layer,
        "revers": int(revers),
    }


def _swap(hide_name: str, show_name: str) -> dict[str, Any]:
    return {"swap_pose": (hide_name, show_name)}


def _move_map(map_id: int, tx: int = 10, ty: int = 14, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": map_id, "x": tx, "y": ty, "dir": facing, "fade": 0, "unk": 0}}


def _merge_multi_submap(
    chunks: list[dict[str, Any]],
    extra_resources: list[dict[str, Any]],
    extra_files: dict[str, bytes],
    tellers: dict[int, str],
) -> dict[str, Any]:
    """Compile sequential chunks (possibly revisiting a map_id via switch) into one unified multi-map doc."""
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
        "start_map": int(base_doc["start_map"]),
        "start_x": int(base_doc["start_x"]),
        "start_y": int(base_doc["start_y"]),
        "start_dir": int(base_doc["start_dir"]),
        "extra_resources": extra_resources,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
        "extra_files": extra_files,
    }


# ---------------------------------------------------------------------------
# 1. Scene 397650102 — 옛 이야기 (Title Card Opening) [29765100.cpk sm00, 40x27]
# ---------------------------------------------------------------------------

def build_397650102(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (31, 13),
        "start_dir": "left",
        "camera": {"pos": (1821, 784)},
        "bgm": "la302_dungeon_forest1.acb",  # 400302 (corr 0.890)
        "bgm_fade": 60,
        "fade_in": {"rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 20},  # white fade-in from 101
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_TITL}],
        "extra_files": {FN_TITL: assets[FN_TITL]},
        "actors": [
            _npc("kunshira", 200001, NPC_KUNSHIRA, (2280, 856), "left", visible=True),
        ],
        "steps": [
            # Continuous smooth horizontal pan across grassy cliff (1821 -> 539) while Kunshira runs left offscreen-to-offscreen (t=67.6..71.2s)
            {
                "parallel": [
                    {"camera": {"to_pos": (539, 784), "speed": 15}},
                    {"wait": 68},
                    {"move": "kunshira", "to_pos": (160, 856), "speed": 42},
                    {"wait": 420},
                    {"event_title": FN_TITL, "frames": 240, "sync": False},
                ]
            },
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 397650103 — 마음을 열지 않는 닌견 [29765100.cpk sm00, 40x27]
# ---------------------------------------------------------------------------

def build_397650103(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (18, 14),
        "start_dir": "left",
        "camera": {"pos": (1060, 861)},
        "bgm": "la302_dungeon_forest1.acb",  # 400302 (corr 0.922)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("kunshira", 200001, NPC_KUNSHIRA, (1260, 706), "left", visible=True),
            _npc("wadow", 200002, NPC_WADOW, (1060, 1350), "up", visible=True),
        ],
        "steps": [
            # Pre-d1 (82.7..88.0s): Kunshira walks in from right to (1011, 706) panting
            {"wait": 16},
            {"move": "kunshira", "to_pos": (1011, 706), "speed": 16},
            {"wait": 12},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),  # Kunshira: 하아…… 하아…….
            {"wait": 14},
            _say(dmap, "210002"),  # Wadow (offscreen): 나트라 흉내 내기는 그쯤 해 두는 게 어때?
            {"wait": 12},
            # g2->3 (95.5..100.3s): Kunshira looks around (right -> up -> down), Wadow enters from south
            {
                "parallel": [
                    {"dir": "kunshira", "facing": "right"},
                    {"wait": 30},
                    {"dir": "kunshira", "facing": "up"},
                    {"wait": 45},
                    {"move": "wadow", "to_pos": (1060, 792), "speed": 48},
                    {"wait": 30},
                    {"dir": "kunshira", "facing": "down"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 12},
            # d5 (108.8..112.2s): Wadow paces left to (886, 792) as d5 opens while Kunshira turns left
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 8},
                    {"move": "wadow", "to_pos": (886, 792), "speed": 16},
                    {"wait": 45},
                    {"dir": "kunshira", "facing": "left"},
                ]
            },
            {"wait": 10},
            # d6 (113.5..116.2s): Wadow walks north to (886, 734) and turns right toward Kunshira during d6
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"move": "wadow", "to_pos": (886, 734), "speed": 18},
                    {"wait": 36},
                    {"dir": "wadow", "facing": "right"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 14},
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 14},
            # d11 (136.3..139.0s): Wadow turns left dismissively right as d11 opens
            {"wait": 18},
            {"dir": "wadow", "facing": "left", "sync": True},
            _say(dmap, "210011"),
            {"wait": 18},
            # Post-d11 (139.0..142.5s): Wadow walks left offscreen
            {"letterbox": False},
            {"move": "wadow", "to_pos": (620, 734), "speed": 20},
            {"hide": "wadow", "sync": True},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 397650402 — 찾아온 침묵 [29765100.cpk sm01, 20x28]
# ---------------------------------------------------------------------------

def build_397650402(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (9, 13),
        "start_dir": "left",
        "camera": {"pos": (551, 784)},
        "bgm": "la309_dungeon_volcano1.acb",  # 400309 (corr 0.929)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("kunshira", 200001, NPC_KUNSHIRA, (890, 617), "left", visible=True),
            _npc("wadow", 200002, NPC_WADOW, (890, 675), "left", visible=True),
            _npc("erwin", 200003, NPC_ERWIN, (960, 645), "left", visible=True),
        ],
        "steps": [
            # Pre-d1 (675.3..680.7s): Hold ~1.2s on empty canopy branch, then all three walk left
            {"wait": 55},
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (495, 617), "speed": 20},
                    {"move": "wadow", "to_pos": (495, 675), "speed": 20},
                    {"wait": 36},
                    {"move": "erwin", "to_pos": (640, 645), "speed": 20},
                ]
            },
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 14},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            # g3->4 (689.03..690.96s): Triple simultaneous '...' silence emotes!
            {
                "parallel": [
                    {"emote": "kunshira", "kind": "silence", "frames": 95, "offset_x": 0, "offset_y": -10},
                    {"emote": "wadow", "kind": "silence", "frames": 95, "offset_x": 0, "offset_y": -10},
                    {"emote": "erwin", "kind": "silence", "frames": 95, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 12},
            _say(dmap, "210004"),
            {"wait": 14},
            # d5..d6: Erwin turns down during inner monologue
            {"dir": "erwin", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dmap, "210005"),
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 14},
            # d7: Erwin turns left resolved
            {"dir": "erwin", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dmap, "210007"),
            # Post-d7 (707.8..710.5s): All three immediately resume walking left offscreen
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (180, 617), "speed": 20},
                    {"move": "wadow", "to_pos": (180, 675), "speed": 20},
                    {"move": "erwin", "to_pos": (320, 645), "speed": 20},
                ]
            },
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 397650501 — 말다툼 [29765100.cpk sm02, 20x28]
# ---------------------------------------------------------------------------

def build_397650501(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (9, 13),
        "start_dir": "left",
        "camera": {"pos": (551, 784)},
        "bgm": "la302_dungeon_forest1.acb",  # 400302 (corr 0.921)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_KSD1}],
        "extra_files": {FN_KSD1: assets[FN_KSD1]},
        "actors": [
            _npc("kunshira", 200001, NPC_KUNSHIRA, (860, 524), "left", visible=True),
            _npc("wadow", 200002, NPC_WADOW, (940, 466), "left", visible=True),
            _npc("erwin", 200003, NPC_ERWIN, (1010, 524), "left", visible=True),
            _pose("kunshira_sd1", 200004, 30001, (58, 58), (407, 524), visible=False, revers=0),
        ],
        "steps": [
            # Pre-d1 (713.8..719.0s): Party walks left into mossy log clearing
            {"wait": 30},
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (407, 524), "speed": 20},
                    {"wait": 36},
                    {"move": "wadow", "to_pos": (551, 466), "speed": 20},
                    {"wait": 24},
                    {"move": "erwin", "to_pos": (639, 524), "speed": 20},
                ]
            },
            {"letterbox": True},
            {"wait": 10},
            # d1: Erwin addresses Wadow; Kunshira & Wadow turn right toward Erwin during d1
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 90},
                    {"dir": "kunshira", "facing": "right"},
                    {"dir": "wadow", "facing": "right"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210002"),
            {"wait": 12},
            _say(dmap, "210003"),
            {"wait": 12},
            # g3->4 (731.68..733.03s): Kunshira anger emote!
            {"emote": "kunshira", "kind": "anger", "frames": 75, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210004"),
            {"wait": 12},
            # d5: Wadow turns left sharply toward Kunshira
            {"dir": "wadow", "facing": "left", "sync": True},
            _say(dmap, "210005"),
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 12},
            # g6->7 (746.29..747.37s): Wadow anger emote!
            {"emote": "wadow", "kind": "anger", "frames": 65, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 14},
            _say(dmap, "210009"),
            {"wait": 12},
            # d10: Kunshira steps forward half a tile right (407 -> 435)
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"move": "kunshira", "to_pos": (435, 524), "speed": 14},
                ]
            },
            {"wait": 10},
            # d11: Wadow steps forward half a tile left (551 -> 523)
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"move": "wadow", "to_pos": (523, 466), "speed": 14},
                ]
            },
            {"wait": 12},
            # g11->12 (768.59..770.52s): Dual simultaneous '...' silence emotes!
            {
                "parallel": [
                    {"emote": "kunshira", "kind": "silence", "frames": 95, "offset_x": 0, "offset_y": -10},
                    {"emote": "wadow", "kind": "silence", "frames": 95, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 12},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 14},
            # g13->14 (779.5..781.0s): Kunshira backs up left (435 -> 407) still facing right, then drops downcast
            {"move": "kunshira", "to_pos": (407, 524), "speed": 14, "face_dir": False},
            {"wait": 8},
            _swap("kunshira", "kunshira_sd1"),
            {"wait": 8},
            _say(dmap, "210014"),
            {"wait": 14},
            # d15: Kunshira lifts head near end of line
            {
                "parallel": [
                    _say(dmap, "210015"),
                    {"wait": 150},
                    _swap("kunshira_sd1", "kunshira"),
                ]
            },
            {"wait": 24},
            # g15->16 (791.4..794.0s): Kunshira turns left and walks offscreen
            {"dir": "kunshira", "facing": "left", "sync": True},
            {"wait": 18},
            {"move": "kunshira", "to_pos": (180, 524), "speed": 20},
            {"hide": "kunshira", "sync": True},
            {"wait": 24},
            _say(dmap, "210016"),
            {"wait": 14},
            _say(dmap, "210017"),
            {"wait": 14},
            _say(dmap, "210018"),
            {"wait": 14},
            _say(dmap, "210019"),
            {"wait": 14},
            _say(dmap, "210020"),
            {"wait": 14},
            _say(dmap, "210021"),
            {"wait": 14},
            _say(dmap, "210022"),
            {"wait": 14},
            _say(dmap, "210023"),
            {"wait": 14},
            _say(dmap, "210024"),
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 5. Scene 397650502 — 스스로 할 수 있는 일 [29765100.cpk sm03, 20x34]
# ---------------------------------------------------------------------------

def build_397650502(
    scene_json: dict[str, Any],
    assets: dict[str, bytes],
    prop_meta: dict[str, tuple[int, int, int, int]],
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    dx, dy, dw, dh = prop_meta[FN_DOR3]
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (551, 754)},
        "bgm": "la313_dungeon_firmground1.acb",  # 400313 (838.1..882.6)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_KSD1},
            {"id": 30002, "name": FN_DOR3},
        ],
        "extra_files": {
            FN_KSD1: assets[FN_KSD1],
            FN_DOR3: assets[FN_DOR3],
        },
        "actors": [
            _pose("open_door3", 200001, 30002, (dw, dh), (dx, dy), visible=False, layer=1, scale=100),
            _npc("kunshira", 200002, NPC_KUNSHIRA, (581, 1210), "up", visible=True),
            _npc("erwin", 200003, NPC_ERWIN, (493, 1270), "up", visible=True),
            _npc("wadow", 200004, NPC_WADOW, (407, 1300), "up", visible=True),
            _pose("kunshira_sd1", 200005, 30001, (58, 58), (581, 1035), visible=False, revers=1),
            _npc("kunshira_bi", 200006, NPC_KUNSHIRA_STAND, (668, 803), "up", visible=False),
        ],
        "steps": [
            # Pre-d1 (838.1..844.5s): Hold ~1.0s on closed temple gate, pan south (754 -> 1132) as party walks up
            {"wait": 58},
            {
                "parallel": [
                    {"camera": {"to_pos": (551, 1132), "speed": 19}},
                    {"wait": 110},
                    {"move": "kunshira", "to_pos": (581, 1035), "speed": 22},
                    {"wait": 18},
                    {"move": "erwin", "to_pos": (493, 1093), "speed": 22},
                    {"wait": 18},
                    {"move": "wadow", "to_pos": (407, 1123), "speed": 22},
                ]
            },
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 10},
            # d2: Kunshira turns left
            {"dir": "kunshira", "facing": "left", "sync": True},
            _say(dmap, "210002"),
            {"wait": 4},
            # g2->3 (853..860s): Erwin walks up to center tablet (493, 861), Kunshira turns up; Erwin '...' silence emote -> turns down then left
            {
                "parallel": [
                    {"move": "erwin", "to_pos": (493, 861), "speed": 22},
                    {"wait": 40},
                    {"dir": "kunshira", "facing": "up"},
                ]
            },
            {"wait": 30},
            {"emote": "erwin", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            {"dir": "erwin", "facing": "down", "sync": True},
            {"wait": 16},
            {"dir": "erwin", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dmap, "210003"),
            {"wait": 12},
            # g3->4 (863.6..869.0s): Wadow walks up to (407, 808) then left onto left pedestal (320, 808), turns up; Erwin turns right
            {"move": "wadow", "to_pos": (407, 808), "speed": 22},
            {"move": "wadow", "to_pos": (320, 808), "speed": 22},
            {"dir": "wadow", "facing": "up", "sync": True},
            {"wait": 20},
            {"dir": "erwin", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 10},
            # g5->6 (877.0..879.3s): Erwin turns down + '?' question emote!
            {"dir": "erwin", "facing": "down", "sync": True},
            {"emote": "erwin", "kind": "question", "frames": 70, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            # d6: Wadow turns right toward Kunshira near end of d6
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 80},
                    {"dir": "wadow", "facing": "right"},
                ]
            },
            # BGM transition 400313 -> 400310 (882.6s)
            {"bgm": "la310_dungeon_bog1.acb", "fade": 30},
            {"wait": 10},
            # d7..d8: Kunshira drops downcast facing left (revers=1)
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 100},
                    _swap("kunshira", "kunshira_sd1"),
                ]
            },
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 14},
            # g8->9 (892..893.8s): Erwin walks down to (493, 1035) and turns right toward Kunshira
            {"move": "erwin", "to_pos": (493, 1035), "speed": 22},
            {"dir": "erwin", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 14},
            _say(dmap, "210011"),
            {"wait": 10},
            # d12 (907.5..911.0s): Erwin 'thumbs' (👍) emote during d12!
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 24},
                    {"emote": "erwin", "kind": "thumbs", "frames": 70, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 12},
            # d13: Kunshira lifts head back to normal facing left
            {"dir": "kunshira", "facing": "left", "sync": True},
            _swap("kunshira_sd1", "kunshira"),
            _say(dmap, "210013"),
            # BGM transition 400310 -> 400313 (914.6s)
            {"bgm": "la313_dungeon_firmground1.acb", "fade": 30},
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 14},
            _say(dmap, "210015"),
            {"wait": 14},
            _say(dmap, "210016"),
            {"wait": 12},
            # g16->17 (932.2..946.5s): Kunshira walks up to (581, 803) -> right (668, 803) while cam pans up (1132 -> 958) & Erwin steps up to (493, 918)
            {
                "parallel": [
                    {"camera": {"to_pos": (551, 958), "speed": 14}},
                    {"move": "kunshira", "to_pos": (581, 803), "speed": 20},
                    {"wait": 30},
                    {"move": "erwin", "to_pos": (493, 918), "speed": 20},
                ]
            },
            {"move": "kunshira", "to_pos": (668, 803), "speed": 22},
            {"dir": "kunshira", "facing": "up", "sync": True},
            {"dir": "wadow", "facing": "up", "sync": True},
            {"wait": 20},
            # Kunshira stands upright bipedal on the right pedestal (935.5..941.9s = ~6.4s)!
            _swap("kunshira", "kunshira_bi"),
            {"wait": 225},
            {"system_se": 63},  # JP 939.12: rumble starts before the gate moves
            {"wait": 150},
            # 3 shakes + camera pans up to gate (958 -> 728, 941.9..943.7s) + open_door3 revealed + hold on open door!
            {"shake": {"power": 2, "speed": 3, "duration": 1}},
            {"camera": {"to_pos": (551, 728), "speed": 22}},
            {"shake": {"power": 4, "speed": 4, "duration": 1}},
            {"wait": 20},
            {"show": "open_door3", "sync": True},
            {"shake": {"power": 3, "speed": 3, "duration": 1}},
            {"wait": 16},
            {"shake": "stop"},
            # JP 945.62: stop the loop, retaining the total hold on the door.
            # A positive 0x6A only fades the SE bus. The next SE unmutes the loop.
            {"wait": 100},
            {"raw_cmd": {"op": "se_fadeout", "frames": 0}},
            {"wait": 30},
            # d17 (946.5..949.7s): Camera pans back down (728 -> 903, 947.0..948.5s) while Kunshira reacts
            {
                "parallel": [
                    _say(dmap, "210017"),
                    {"wait": 42},
                    {"camera": {"to_pos": (551, 903), "speed": 20}},
                ]
            },
            {"wait": 12},
            _say(dmap, "210018"),
            {"wait": 12},
            # g18->19 (955.5..963.5s): Erwin enters doorway, Kunshira drops back to 4 legs & enters, Wadow stops before doorway
            {"move": "erwin", "to_pos": (435, 918), "speed": 22},
            {
                "parallel": [
                    {"move": "erwin", "to_pos": (435, 688), "speed": 22},
                    {"wait": 45},
                    _swap("kunshira_bi", "kunshira"),
                ]
            },
            {"move": "erwin", "to_pos": (494, 688), "speed": 22},
            {
                "parallel": [
                    {"move": "erwin", "to_pos": (494, 240), "speed": 22},
                    {"move": "kunshira", "to_pos": (668, 712), "speed": 22},
                ]
            },
            {"hide": "erwin", "sync": True},
            {"move": "kunshira", "to_pos": (494, 712), "speed": 22},
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (494, 240), "speed": 22},
                    {"wait": 12},
                    {"move": "wadow", "to_pos": (320, 714), "speed": 22},
                ]
            },
            {"hide": "kunshira", "sync": True},
            {"move": "wadow", "to_pos": (494, 714), "speed": 22},
            {"dir": "wadow", "facing": "up", "sync": True},
            {"wait": 24},
            _say(dmap, "210019"),
            {"wait": 14},
            # Post-d19 (969..971.8s): Wadow walks north into temple
            {"letterbox": False},
            {"move": "wadow", "to_pos": (494, 300), "speed": 22},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 397650601 — 시험받는 수인들 [29765100.cpk sm04, 20x28]
# ---------------------------------------------------------------------------

def build_397650601(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (552, 784)},
        "bgm": "la206_town_bord1.acb",  # 400206 (corr 0.958)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("kunshira", 200001, NPC_KUNSHIRA, (494, 920), "up", visible=True),
            _npc("wadow", 200002, NPC_WADOW, (436, 980), "up", visible=True),
            _npc("erwin", 200003, NPC_ERWIN, (552, 980), "up", visible=True),
        ],
        "steps": [
            # Pre-d1 (974.7..983.8s): Hold in dark antechamber, then party walks up
            {"wait": 160},
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (494, 577), "speed": 20},
                    {"wait": 36},
                    {"move": "wadow", "to_pos": (436, 693), "speed": 20},
                    {"move": "erwin", "to_pos": (552, 693), "speed": 20},
                ]
            },
            {"letterbox": True},
            {"wait": 10},
            {"dir": "kunshira", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 14},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 12},
            # d7 (1012.0..1015.0s): Wadow steps back half a tile south (693 -> 722) in surprise
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"move": "wadow", "to_pos": (436, 722), "speed": 14, "face_dir": False},
                ]
            },
            {"wait": 18},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 7. Scene 397650602 — 결의와 각오 [29765100.cpk sm05, 43x34]
# ---------------------------------------------------------------------------

def build_397650602(
    scene_json: dict[str, Any],
    assets: dict[str, bytes],
    prop_meta: dict[str, tuple[int, int, int, int]],
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    d5x, d5y, d5w, d5h = prop_meta[FN_DOR5]
    _, _, rkw, rkh = prop_meta[FN_ROCK]
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (33, 14),
        "start_dir": "left",
        "camera": {"pos": (1955, 844)},
        "bgm": "la317_dungeon_ruins1.acb",  # 400317 (1019.6..1071.8)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_WDGR},
            {"id": 30002, "name": FN_WDFL},
            {"id": 30003, "name": FN_WDTB},
            {"id": 30004, "name": FN_ROCK},
            {"id": 30005, "name": FN_DOR5},
        ],
        "extra_files": {
            FN_WDGR: assets[FN_WDGR],
            FN_WDFL: assets[FN_WDFL],
            FN_WDTB: assets[FN_WDTB],
            FN_ROCK: assets[FN_ROCK],
            FN_DOR5: assets[FN_DOR5],
        },
        "actors": [
            {**_pose("open_door5", 200001, 30005, (d5w, d5h), (d5x, d5y), layer=1, scale=100), "image_y": d5h},
            _npc("wadow", 200002, NPC_WADOW, (2145, 718), "left", visible=True),
            _npc("kunshira", 200003, NPC_KUNSHIRA, (2225, 660), "left", visible=True),
            _npc("erwin", 200004, NPC_ERWIN, (2185, 775), "left", visible=True),
            _npc("kunshira_bi", 200005, NPC_KUNSHIRA_STAND, (1310, 717), "left", visible=False),
            _pose("wadow_tb", 200006, 30003, (58, 116), (498, 700), visible=False, layer=3),
            _pose("wadow_fl", 200007, 30002, (116, 58), (1326, 717), visible=False, layer=2),
            _pose("wadow_gr", 200008, 30001, (58, 58), (1372, 717), visible=False, layer=2, revers=1),
            _pose("rock", 200009, 30004, (rkw, rkh), (385, 1920), visible=True, layer=3, scale=100),
            _pose("closed_door5", 200010, 30005, (d5w, d5h), (d5x, d5y), layer=1, scale=100),
        ],
        "steps": [
            # Pre-d1 (1020..1034.9s): Party walks left down east corridor into central cross room (cam starts after ~0.9s)
            {
                "parallel": [
                    {"move": "wadow", "to_pos": (1246, 718), "speed": 20},
                    {"wait": 20},
                    {"move": "erwin", "to_pos": (1304, 775), "speed": 20},
                    {"wait": 16},
                    {"move": "kunshira", "to_pos": (1420, 660), "speed": 20},
                    {"wait": 18},
                    {"camera": {"to_pos": (1362, 844), "speed": 15}},
                ]
            },
            {
                "parallel": [
                    {"dir": "kunshira", "facing": "up"},
                    {"move": "wadow", "to_pos": (1246, 602), "speed": 20},
                    {"move": "erwin", "to_pos": (1304, 747), "speed": 20},
                ]
            },
            # Pan up to inspect closed north gate (844 -> 627, 1028.8..1030.2s), hold ~2.6s, pan down while Erwin gets '?' emote
            {"camera": {"to_pos": (1362, 627), "speed": 26}},
            {"wait": 155},
            {"dir": "erwin", "facing": "down", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (1362, 844), "speed": 19}},
                    {"emote": "erwin", "kind": "question", "frames": 75, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"letterbox": True},
            # d1 (1035.0..1038.0s): Erwin steps down to tablet (1304, 805); Kunshira & Wadow turn down
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"move": "erwin", "to_pos": (1304, 805), "speed": 16},
                    {"wait": 70},
                    {"dir": "kunshira", "facing": "down"},
                    {"dir": "wadow", "facing": "down"},
                ]
            },
            # g1->2 (1038.0..1040.8s): Kunshira walks down (1420, 834) -> left (1391, 834) to read stele
            {"move": "kunshira", "to_pos": (1420, 834), "speed": 20},
            {"move": "kunshira", "to_pos": (1391, 834), "speed": 20},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 10},
            # d3: Wadow moves down-left to (1218, 718) facing left; Erwin turns left
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 45},
                    {"move": "wadow", "to_pos": (1246, 718), "speed": 20},
                    {"wait": 59},
                    {"move": "wadow", "to_pos": (1218, 718), "speed": 20},
                    {"dir": "erwin", "facing": "left"},
                ]
            },
            # g3->4 (1052.7..1058.2s): Fast camera scout LEFT to switch room (557, 844), pause, fast RIGHT back (1362, 844)
            {"camera": {"to_pos": (557, 844), "speed": 84}},
            {"wait": 114},
            {"camera": {"to_pos": (1362, 844), "speed": 67}},
            {"wait": 8},
            # d4..d5: Wadow turns right and insists on doing it alone
            {"dir": "wadow", "facing": "right", "sync": True},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 6},
            # g5->6 (1066.2..1079.8s): Wadow walks LEFT to switch room (498, 718) with camera tracking left (1362 -> 557)
            {
                "parallel": [
                    {"camera": {"to_pos": (557, 844), "speed": 24}},
                    {"wait": 6},
                    {"move": "wadow", "to_pos": (498, 718), "speed": 24},
                    # JP 1068.7..1071.8: fade during the run, leaving the trap cues alone.
                    {"wait": 150},
                    {"bgm_fadeout": 180},
                ]
            },
            {"dir": "wadow", "facing": "up", "sync": True},
            {"wait": 176},
            {"se": 460},  # JP 1074.86: wrong switch
            {"wait": 79},
            {"emote": "wadow", "kind": "exclamation", "frames": 70, "offset_x": 0, "offset_y": -10},
            {"wait": 21},
            {"system_se": 63},  # JP 1077.70: boulder approaching
            {"wait": 109},
            # d6 (1079.8..1081.7s): Wadow turns right, Kunshira warns him!
            {"dir": "wadow", "facing": "right", "sync": True},
            _say(dmap, "210006"),
            # Boulder trap sequence (1081.7..1084.7s) — 4 shakes matching ev30!
            {"wait": 36},
            {"shake": {"power": 5, "speed": 5, "duration": 1}},
            {
                "parallel": [
                    {"camera": {"to_pos": (557, 1368), "speed": 76}},
                    {"dir": "wadow", "facing": "down"},
                ]
            },
            {"shake": {"power": 5, "speed": 5, "duration": 1}},
            {"wait": 40},
            {
                "parallel": [
                    {"camera": {"to_pos": (557, 844), "speed": 120}},
                    {"move": "rock", "to_pos": (385, 160), "speed": 240, "face_dir": False, "animate": False},
                ]
            },
            {"hide": "rock", "sync": True},
            # Prep center room actors (Erwin moved to (1246,804) facing right, Kunshira bipedal catching Wadow)
            {"teleport": "erwin", "to_pos": (1246, 804)},
            {"dir": "erwin", "facing": "right", "sync": True},
            {"hide": "kunshira", "sync": True},
            {"show": "kunshira_bi", "sync": True},
            {"dir": "kunshira_bi", "facing": "left", "sync": True},
            _swap("wadow", "wadow_tb"),
            {"shake": {"power": 6, "speed": 6, "duration": 1}},
            # d7 (1084.7..1086.8s): Wadow flies right across hall into bipedal Kunshira's arms (0.93s pan)!
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"camera": {"to_pos": (1358, 849), "speed": 140}},
                    {"move": "wadow_tb", "to_pos": (1384, 700), "speed": 140, "face_dir": False, "animate": False},
                    {"wait": 30},
                    {"move": "kunshira_bi", "to_pos": (1449, 717), "speed": 36, "face_dir": False},
                    {"wait": 36},
                    {"se": 8},  # JP 1085.80: impact during line 7
                    {"wait": 72},  # Let the strike decay during the line.
                    {"raw_cmd": {"op": "se_fadeout", "frames": 0}},
                ]
            },
            {"shake": {"power": 5, "speed": 5, "duration": 1}},
            _swap("wadow_tb", "wadow_fl"),
            {"wait": 24},
            {"shake": "stop"},
            {"wait": 20},
            _say(dmap, "210008"),
            {"wait": 18},
            # g8->9 (1092..1095s): Wadow gets up via crouched growl pose -> backs left to (1333, 717) facing right
            _swap("wadow_fl", "wadow_gr"),
            {"wait": 36},
            {"teleport": "wadow", "to_pos": (1372, 717)},
            {"dir": "wadow", "facing": "right", "sync": True},
            _swap("wadow_gr", "wadow"),
            {"move": "wadow", "to_pos": (1333, 717), "speed": 18, "face_dir": False},
            {"wait": 8},
            _say(dmap, "210009"),
            {"wait": 12},
            # g9->10 (1100.05..1101.29s): Wadow '!' exclamation emote noticing bipedal Kunshira!
            {"emote": "wadow", "kind": "exclamation", "frames": 70, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210010"),
            # BGM transition 400317 -> 400318 (1107.6s)
            {"bgm": "la318_dungeon_barren1.acb", "fade": 30},
            {"wait": 14},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 12},
            # g12->13 (1118.6..1125.7s): Kunshira drops back to 4-legged, moves to (1304, 629) facing down; Wadow & Erwin look up
            {"dir": "kunshira_bi", "facing": "up", "sync": True},
            {"wait": 16},
            {"teleport": "kunshira", "to_pos": (1449, 717)},
            {"dir": "kunshira", "facing": "up", "sync": True},
            _swap("kunshira_bi", "kunshira"),
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"move": "kunshira", "to_pos": (1449, 629), "speed": 18},
                    {"wait": 50},
                    {"move": "kunshira", "to_pos": (1304, 629), "speed": 18},
                    {"wait": 60},
                    {"dir": "wadow", "facing": "up"},
                    {"dir": "erwin", "facing": "up"},
                ]
            },
            {"dir": "kunshira", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210014"),
            {"wait": 12},
            # d15..d16: Kunshira proudly stands bipedal at (1304, 629) facing down!
            {"teleport": "kunshira_bi", "to_pos": (1304, 629)},
            {"dir": "kunshira_bi", "facing": "down", "sync": True},
            _swap("kunshira", "kunshira_bi"),
            _say(dmap, "210015"),
            {"wait": 14},
            _say(dmap, "210016"),
            {"wait": 12},
            # g16->17 (1139.1..1161.2s): Bipedal Kunshira walks left all the way to switch pedestal (498, 716)
            {"move": "kunshira_bi", "to_pos": (1246, 629), "speed": 20},
            {
                "parallel": [
                    {"move": "kunshira_bi", "to_pos": (1246, 716), "speed": 20},
                    {"dir": "wadow", "facing": "left"},
                ]
            },
            {"dir": "erwin", "facing": "left", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 849), "speed": 20}},
                    {"move": "kunshira_bi", "to_pos": (498, 716), "speed": 19},
                ]
            },
            {"dir": "kunshira_bi", "facing": "up", "sync": True},
            {"wait": 168},
            {"se": 459},  # JP 1149.85: correct switch
            {"wait": 90},
            {"system_se": 63},  # JP 1151.35: north gate
            {"wait": 102},
            # 3 shakes + pan right to center room (1153.2..1155.5s) + pan up to opening north gate + hold!
            {"shake": {"power": 3, "speed": 4, "duration": 1}},
            {"dir": "kunshira_bi", "facing": "right", "sync": True},
            # Reposition Wadow & Erwin facing north gate before camera arrives
            {"teleport": "wadow", "to_pos": (1391, 630)},
            {"dir": "wadow", "facing": "up", "sync": True},
            {"teleport": "erwin", "to_pos": (1246, 630)},
            {"dir": "erwin", "facing": "up", "sync": True},
            {"camera": {"to_pos": (1360, 849), "speed": 64}},
            {"shake": {"power": 3, "speed": 4, "duration": 1}},
            {"show": "closed_door5", "sync": True},
            {"camera": {"to_pos": (1360, 627), "speed": 63}},
            {"shake": {"power": 4, "speed": 4, "duration": 1}},
            {"wait": 30},
            # Keep the closed gate in view until the last shake (JP 1156.4).
            _swap("closed_door5", "open_door5"),
            {"shake": "stop"},
            {"wait": 110},
            {"raw_cmd": {"op": "se_fadeout", "frames": 0}},  # JP 1158.10
            {"wait": 130},
            # d17 (1160.8..1164.2s): Camera pans down (627 -> 827) while 4-legged Kunshira runs back to center room
            {"hide": "kunshira_bi", "sync": True},
            {"teleport": "kunshira", "to_pos": (950, 745)},
            {"dir": "kunshira", "facing": "right", "sync": True},
            {"show": "kunshira", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210017"),
                    {"camera": {"to_pos": (1360, 827), "speed": 18}},
                    {"move": "kunshira", "to_pos": (1304, 745), "speed": 26},
                ]
            },
            {"move": "kunshira", "to_pos": (1304, 689), "speed": 22},
            {"dir": "kunshira", "facing": "up", "sync": True},
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 8. Scene 397650701 — 다가서는 자 [29765100.cpk sm06, 20x28]
# ---------------------------------------------------------------------------

def build_397650701(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (551, 784)},
        "bgm": "la206_town_bord1.acb",  # 400206 (corr 0.947)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("kunshira", 200001, NPC_KUNSHIRA, (440, 471), "right", visible=True),
            _npc("erwin", 200002, NPC_ERWIN, (353, 471), "right", visible=True),
            _npc("wadow", 200003, NPC_WADOW, (266, 471), "right", visible=True),
        ],
        "steps": [
            # Pre-d1 (1169.6..1174.5s): Continuous staggered entry from west passage around central pedestal
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (493, 471), "speed": 20},
                    {"move": "erwin", "to_pos": (406, 471), "speed": 20},
                    {"move": "wadow", "to_pos": (319, 471), "speed": 20},
                ]
            },
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (493, 587), "speed": 20},
                    {"move": "erwin", "to_pos": (522, 471), "speed": 20},
                    {"move": "wadow", "to_pos": (435, 471), "speed": 20},
                ]
            },
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (493, 617), "speed": 20},
                    {"move": "erwin", "to_pos": (551, 471), "speed": 20},
                    {"move": "wadow", "to_pos": (435, 501), "speed": 20},
                ]
            },
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (493, 702), "speed": 20},
                    {"move": "erwin", "to_pos": (551, 683), "speed": 20},
                    {"move": "wadow", "to_pos": (435, 644), "speed": 20},
                ]
            },
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 14},
            _say(dmap, "210002"),
            {"wait": 14},
            # d3..d7: Erwin turns left at start of d3, Kunshira turns up toward Wadow mid-d3
            {"dir": "erwin", "facing": "left", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 45},
                    {"dir": "kunshira", "facing": "up"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 20},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 9. Scene 397650702 — 닮은 사람들 [29765100.cpk sm07, 20x28]
# ---------------------------------------------------------------------------

def build_397650702(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (552, 784)},
        "bgm": "la317_dungeon_ruins1.acb",  # 400317 (corr 0.908)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_WDDW}],
        "extra_files": {FN_WDDW: assets[FN_WDDW]},
        "actors": [
            _npc("wadow", 200001, NPC_WADOW, (500, 900), "up", visible=True),
            _npc("erwin", 200002, NPC_ERWIN, (454, 960), "up", visible=True),
            _npc("kunshira", 200003, NPC_KUNSHIRA, (532, 990), "up", visible=True),
            _pose("wadow_dw", 200004, 30001, (58, 58), (500, 535), visible=False),
        ],
        "steps": [
            # Pre-d1 (1210.1..1215.5s): Party walks up the four-torch corridor
            {"wait": 30},
            {
                "parallel": [
                    {"move": "wadow", "to_pos": (500, 535), "speed": 20},
                    {"wait": 24},
                    {"move": "erwin", "to_pos": (454, 674), "speed": 20},
                    {"wait": 24},
                    {"move": "kunshira", "to_pos": (532, 703), "speed": 20},
                ]
            },
            {"letterbox": True},
            {"wait": 12},
            _say(dmap, "210001"),
            {"wait": 24},
            # g1->2: Wadow turns down to confess
            {"dir": "wadow", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 12},
            _say(dmap, "210004"),
            {"wait": 20},
            # g4->5: Wadow looks away left
            {"dir": "wadow", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dmap, "210005"),
            {"wait": 18},
            # g5->6 (1236.3..1242.8s): Wadow drops into head-lowered downcast pose (cell 1,0)
            _swap("wadow", "wadow_dw"),
            {"wait": 10},
            _say(dmap, "210006"),
            {"wait": 20},
            # g6->7: Wadow returns to normal left then turns down to apologize
            _swap("wadow_dw", "wadow"),
            {"wait": 14},
            {"dir": "wadow", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 14},
            _say(dmap, "210009"),
            {"wait": 18},
            # g9->10: Erwin turns right toward Kunshira
            {"dir": "erwin", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210010"),
            {"wait": 14},
            # g10->11: Kunshira turns left toward Erwin
            {"dir": "kunshira", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 14},
            # g12->13: Both Kunshira & Erwin turn back up toward Wadow
            {
                "parallel": [
                    {"dir": "kunshira", "facing": "up"},
                    {"dir": "erwin", "facing": "up"},
                ]
            },
            {"wait": 10},
            _say(dmap, "210013"),
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 14},
            _say(dmap, "210015"),
            {"wait": 14},
            _say(dmap, "210016"),
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 10. Scene 397650801 — 단짝 [29765100.cpk sm08, 30x28]
# ---------------------------------------------------------------------------

def build_397650801(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (19, 13),
        "start_dir": "left",
        "camera": {"pos": (1144, 784)},
        "bgm": "la302_dungeon_forest1.acb",  # 400302 (corr 0.936)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("erwin", 200001, NPC_ERWIN, (1240, 676), "left", visible=True),
            _npc("wadow", 200002, NPC_WADOW, (1450, 647), "left", visible=True),
            _npc("kunshira", 200003, NPC_KUNSHIRA, (1508, 735), "left", visible=True),
        ],
        "steps": [
            # Pre-d1 + d1 (1290.9..1298.2s): Actors walk in first, camera begins panning ~85f later (1292.4 -> 1297.6s)
            {
                "parallel": [
                    {"move": "erwin", "to_pos": (440, 676), "speed": 21},
                    {"move": "wadow", "to_pos": (585, 647), "speed": 21},
                    {"move": "kunshira", "to_pos": (643, 735), "speed": 21},
                    {"wait": 85},
                    {"camera": {"to_pos": (552, 784), "speed": 18}},
                    {"wait": 85},
                    {"letterbox": True},
                    _say(dmap, "210001"),
                ]
            },
            {"wait": 10},
            # d2: Erwin turns right happily
            {"dir": "erwin", "facing": "right", "sync": True},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            # g3->4 (1309.0..1310.2s): Kunshira walks left to (585, 734) and turns up to tease Wadow
            {"move": "kunshira", "to_pos": (585, 734), "speed": 18},
            {"dir": "kunshira", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dmap, "210004"),
            {"wait": 10},
            # d5 (1315.5..1319.5s): Wadow turns down flustered + panic_sweat emote!
            {"dir": "wadow", "facing": "down", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"emote": "wadow", "kind": "panic_sweat", "frames": 70, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 14},
            # g5->6 (1320.56..1322.49s): Kunshira smile emote!
            {"emote": "kunshira", "kind": "smile", "frames": 95, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210006"),
            {"wait": 12},
            # d7 (1328.3..1331.3s): Wadow steps back up half a tile (647 -> 619) growling
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"move": "wadow", "to_pos": (585, 619), "speed": 14, "face_dir": False},
                    # JP 1329.12–1331.04. The gloom emote also plays System 90.
                    {"emote": "wadow", "kind": "gloom", "frames": 115, "offset_x": 0, "offset_y": 30},
                ]
            },
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 11. Scene 397650802 — 유적 최심부 [29765100.cpk sm09 -> sm10 -> sm09]
# ---------------------------------------------------------------------------

def build_397650802(
    scene_json: dict[str, Any],
    assets: dict[str, bytes],
    prop_meta: dict[str, tuple[int, int, int, int]],
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)
    bx, by, bw, bh = prop_meta[FN_BOSS]

    extra_res = [
        {"id": 30001, "name": FN_BOSS},
        {"id": 30002, "name": FN_KSSW},
        {"id": 30003, "name": FN_WDBK},
        {"id": 30004, "name": FN_EWSW},
    ]
    extra_files = {
        FN_BOSS: assets[FN_BOSS],
        FN_KSSW: assets[FN_KSSW],
        FN_WDBK: assets[FN_WDBK],
        FN_EWSW: assets[FN_EWSW],
    }

    # Shared sm09 actors (declared in both sm09 chunks with identical event_ids)
    sm09_actors_p1 = [
        _npc("kunshira", 200002, NPC_KUNSHIRA, (407, 850), "up", visible=True),
        _npc("wadow", 200003, NPC_WADOW, (581, 875), "up", visible=True),
        _npc("erwin", 200004, NPC_ERWIN, (493, 980), "up", visible=True),
        _pose("kunshira_sw", 200005, 30002, (58, 58), (407, 670), visible=False),
        _pose("wadow_bk", 200006, 30003, (58, 58), (581, 698), visible=False),
        _pose("erwin_sw", 200007, 30004, (116, 58), (438, 814), visible=False),
    ]
    sm09_actors_p3 = [
        _npc("kunshira", 200002, NPC_KUNSHIRA, (407, 670), "up", visible=True),
        _npc("wadow", 200003, NPC_WADOW, (581, 698), "up", visible=True),
        _npc("erwin", 200004, NPC_ERWIN, (493, 814), "up", visible=True),
        _pose("kunshira_sw", 200005, 30002, (58, 58), (407, 670), visible=False),
        _pose("wadow_bk", 200006, 30003, (58, 58), (581, 698), visible=False),
        _pose("erwin_sw", 200007, 30004, (116, 58), (438, 814), visible=False),
    ]

    # Chunk 1: sm09 (switch == 0), d1 -> black fade -> move_map(10)
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (9, 15),
        "start_dir": "up",
        "camera": {"pos": (551, 911)},
        "bgm": "la306_dungeon_sewer1.acb",  # 400306 (corr 0.942)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": sm09_actors_p1,
        "steps": [
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (407, 670), "speed": 20},
                    {"move": "wadow", "to_pos": (581, 698), "speed": 20},
                    {"wait": 8},
                    {"move": "erwin", "to_pos": (493, 814), "speed": 20},
                ]
            },
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 45},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 20},
            _move_map(10, 9, 14, ebc.DIR_UP),
        ],
    }

    # Chunk 2: sm10 corrupted altar (switch == 0), Kraken boss head + d2 -> set_switch=1 -> move_map(9)
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (551, 860)},
        "bgm": None,  # Keep 400306 playing continuously across submap cut
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 10},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _pose("boss", 200001, 30001, (bw, bh), (bx, by), visible=True, layer=2, scale=100),
        ],
        "steps": [
            {"camera": {"to_pos": (551, 784), "speed": 24}},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210002"),
            {"wait": 45},
            {"letterbox": False},
            {"camera": {"to_pos": (551, 808), "speed": 18}},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 20},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_802, "enable": 1}},
            {"sync": True},
            _move_map(9, 9, 14, ebc.DIR_UP),
        ],
    }

    # Chunk 3: sm09 return (switch == 1), pan down (775 -> 853), d3..d7, battle stances, reset switch=0
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (551, 775)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 10},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": sm09_actors_p3,
        "steps": [
            {"camera": {"to_pos": (551, 853), "speed": 24}},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 12},
            # d5: Kunshira turns down at start, Wadow turns down mid-d5 (1367s)
            {"dir": "kunshira", "facing": "down", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 90},
                    {"dir": "wadow", "facing": "down"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 14},
            # d7: Wadow turns up mid-d7 ready for battle (1376.5s)
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 100},
                    {"dir": "wadow", "facing": "up"},
                ]
            },
            {"wait": 12},
            # Post-d7 (1377.5..1381.0s): Kunshira turns up -> Kunshira & Wadow draw stances, then Erwin draws ice sword!
            {"letterbox": False},
            {"dir": "kunshira", "facing": "up", "sync": True},
            {"wait": 36},
            {
                "parallel": [
                    _swap("kunshira", "kunshira_sw"),
                    _swap("wadow", "wadow_bk"),
                ]
            },
            {"wait": 30},
            _swap("erwin", "erwin_sw"),
            {"wait": 30},
            {"bgm_fadeout": 60},
            # Reset switch before end_scene so replays work cleanly
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_802, "enable": 0}},
        ],
    }

    return _merge_multi_submap(
        chunks=[
            {"spec": p1, "switch": (SWITCH_802, 0), "director_eid": 200001, "strip_end_scene": True},
            {"spec": p2, "switch": (SWITCH_802, 0), "director_eid": 200000, "strip_end_scene": True},
            {"spec": p3, "switch": (SWITCH_802, 1), "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_resources=extra_res,
        extra_files=extra_files,
        tellers=tellers,
    )


# ---------------------------------------------------------------------------
# 12. Scene 397650803 — 신기한 친구 (Flashback Climax) [29765100.cpk sm11, 20x32]
# ---------------------------------------------------------------------------

def build_397650803(
    scene_json: dict[str, Any],
    assets: dict[str, bytes],
    prop_meta: dict[str, tuple[int, int, int, int]],
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    ox, oy, ow, oh = prop_meta[FN_ORB]
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_297651_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (552, 784)},
        "bgm": "la301_dungeon_temple1.acb",  # 400301 (corr 0.948)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 40},  # white fade-out into 804
        "letterbox": True,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_ORB},
            {"id": 30002, "name": FN_EWBW},
        ],
        "extra_files": {
            FN_ORB: assets[FN_ORB],
            FN_EWBW: assets[FN_EWBW],
        },
        "actors": [
            _pose("orb", 200001, 30001, (ow, oh), (ox, oy), visible=True, layer=1, scale=100),
            {**_pose("orb_empty", 200006, 30001, (ow, oh), (ox, oy), visible=False, layer=1, scale=100), "image_y": oh},
            _npc("erwin", 200002, NPC_ERWIN, (501, 566), "up", visible=True),
            _npc("wadow", 200003, NPC_WADOW, (442, 776), "up", visible=True),
            _npc("kunshira", 200004, NPC_KUNSHIRA, (559, 776), "up", visible=True),
            _pose("erwin_bw", 200005, 30002, (58, 58), (501, 624), visible=False),
        ],
        "steps": [
            {"wait": 30},
            _say(dmap, "210001"),
            {"wait": 24},
            # g1->2: Erwin turns down toward Kunshira & Wadow
            {"dir": "erwin", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210002"),
            {"wait": 18},
            # g2->3 (1399.5..1402.3s): Erwin steps south to (501, 624) & crosses arms / bows eyes-closed
            {"move": "erwin", "to_pos": (501, 624), "speed": 18},
            {"wait": 12},
            _swap("erwin", "erwin_bw"),
            {"wait": 10},
            # d3: Erwin returns to normal standing pose near end of d3
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 180},
                    _swap("erwin_bw", "erwin"),
                ]
            },
            {"wait": 10},
            # g3->4 (1408.4..1411.5s): Erwin turns up, steps north to (501, 594), '♪' note emote!
            {"move": "erwin", "to_pos": (501, 594), "speed": 20},
            {"wait": 10},
            {"emote": "erwin", "kind": "note", "frames": 70, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 12},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 40},
            # g7->8 (1428..1431.8s): Kunshira & Wadow glance at each other; Erwin steps up, takes the red orb, steps back & turns down
            {
                "parallel": [
                    {"dir": "kunshira", "facing": "left"},
                    {"dir": "wadow", "facing": "right"},
                ]
            },
            {"wait": 24},
            {"move": "erwin", "to_pos": (501, 566), "speed": 18},
            {"wait": 12},
            _swap("orb", "orb_empty"),
            {"wait": 12},
            {"move": "erwin", "to_pos": (501, 594), "speed": 18, "face_dir": False},
            {"wait": 14},
            {"dir": "erwin", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210008"),
            {"wait": 8},
            # g8->9 (1436.3..1442.2s): Kunshira & Wadow turn up -> Erwin walks south onto bridge (501, 954) as cam pans down (784 -> 1027) -> '!' emote!
            {
                "parallel": [
                    {"dir": "kunshira", "facing": "up"},
                    {"dir": "wadow", "facing": "up"},
                ]
            },
            {"wait": 8},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 1027), "speed": 20}},
                    {"move": "erwin", "to_pos": (501, 954), "speed": 25},
                    {"wait": 90},
                    {"dir": "kunshira", "facing": "down"},
                    {"dir": "wadow", "facing": "down"},
                ]
            },
            {"wait": 10},
            {"emote": "erwin", "kind": "exclamation", "frames": 70, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210009"),
            {"wait": 24},
            # g9->10: Erwin turns back up toward his new friends
            {"dir": "erwin", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dmap, "210010"),
            {"wait": 12},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 14},
            _say(dmap, "210015"),
            {"wait": 18},
            # Post-d15 (1467..1472s): Kunshira & Wadow face each other -> dual smile emotes -> white fade-out into 804!
            {"letterbox": False},
            {
                "parallel": [
                    {"dir": "kunshira", "facing": "left"},
                    {"dir": "wadow", "facing": "right"},
                ]
            },
            {"wait": 16},
            {
                "parallel": [
                    {"emote": "wadow", "kind": "smile", "frames": 80, "offset_x": 0, "offset_y": -10},
                    {"emote": "kunshira", "kind": "smile", "frames": 80, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 24},
            {"system_se": 105},  # JP 1471.14: back to the cave
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Gate 1 Structural & Roundtrip Verifier
# ---------------------------------------------------------------------------

def verify_cpk_roundtrip(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
    expected_dialogue_rows: list[tuple[str, str]],
) -> dict[str, Any]:
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpk_path}")
    raw = cpk_path.read_bytes()
    hdr, _, _ = cpk_inplace._table(raw, 0)
    toc, _, _ = cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    itoc, _, _ = cpk_inplace._table(raw, hdr.value(0, "ItocOffset"))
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

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    rebuilt = ebc.compile_event_bin(doc)
    if rebuilt != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_dims: dict[str, tuple[int, int]] = {}
    for pfn in expected_pngs:
        if not pfn.startswith("c765p2_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom PNG {pfn!r} violates c765p2_ prefix or <=15 char rule")
        im = Image.open(io.BytesIO(files[pfn]))
        png_dims[pfn] = im.size

    total_events = 0
    total_cmds = 0
    has_end_scene = False
    for mid in active_map_ids:
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
        ev_ids = {int(ev["event_id"]) for ev in tm["events"]}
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
                    a = c.get("actor")
                    if isinstance(a, dict) and a.get("type") == ebc.ACTOR_EVENT and a.get("id") not in ev_ids:
                        raise RuntimeError(f"{cpk_path.name}: sm{mid} dangling actor ref {a}")

    if not (scene_links.check(stem, doc) or has_end_scene):
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    raw_teller = files[f"{stem}_event_teller.txt"].decode("utf-8")
    jp_text_cnt = len(JP_CHAR_RE.findall(raw_text))
    jp_teller_cnt = len(JP_CHAR_RE.findall(raw_teller))
    if jp_text_cnt or jp_teller_cnt:
        raise RuntimeError(f"{cpk_path.name}: JP char leaked (text={jp_text_cnt}, teller={jp_teller_cnt})")

    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    got_rows = [tuple(ln.split(",", 1)) for ln in text_lines]
    if got_rows != expected_dialogue_rows:
        raise RuntimeError(f"{cpk_path.name}: verbatim ko_event_text mismatch ({len(got_rows)} vs {len(expected_dialogue_rows)})")

    teller_lines = [ln for ln in raw_teller.split("\r\n") if ln]
    for line in teller_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in teller line: {line!r}")

    trans_flags, trans_checked = gate1._check_scene_transitions(doc)
    if trans_flags:
        raise RuntimeError(f"{cpk_path.name}: {len(trans_flags)} transition flag(s): {trans_flags}")

    return {
        "cpk": str(cpk_path),
        "size": cpk_path.stat().st_size,
        "sorted": True,
        "bijection": bijection,
        "files": sorted(files),
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "jp_chars": jp_text_cnt + jp_teller_cnt,
        "transition_flags": len(trans_flags),
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    scenes_by_id = load_all_765_dialogues()
    assets, prop_meta = build_all_custom_assets()
    sub_297651 = ebc.load_submaps_from_map_cpk(MAP_297651_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("397650102", build_397650102(scenes_by_id["397650102"], assets), TEMPLATE_4FILE, [FN_TITL], [0]),
        ("397650103", build_397650103(scenes_by_id["397650103"]), TEMPLATE_3FILE, [], [0]),
        ("397650402", build_397650402(scenes_by_id["397650402"]), TEMPLATE_3FILE, [], [1]),
        ("397650501", build_397650501(scenes_by_id["397650501"], assets), TEMPLATE_4FILE, [FN_KSD1], [2]),
        ("397650502", build_397650502(scenes_by_id["397650502"], assets, prop_meta), TEMPLATE_5FILE, [FN_KSD1, FN_DOR3], [3]),
        ("397650601", build_397650601(scenes_by_id["397650601"]), TEMPLATE_3FILE, [], [4]),
        ("397650602", build_397650602(scenes_by_id["397650602"], assets, prop_meta), TEMPLATE_8FILE, [FN_WDGR, FN_WDFL, FN_WDTB, FN_ROCK, FN_DOR5], [5]),
        ("397650701", build_397650701(scenes_by_id["397650701"]), TEMPLATE_3FILE, [], [6]),
        ("397650702", build_397650702(scenes_by_id["397650702"], assets), TEMPLATE_4FILE, [FN_WDDW], [7]),
        ("397650801", build_397650801(scenes_by_id["397650801"]), TEMPLATE_3FILE, [], [8]),
        ("397650802", build_397650802(scenes_by_id["397650802"], assets, prop_meta), TEMPLATE_7FILE, [FN_BOSS, FN_KSSW, FN_WDBK, FN_EWSW], [9, 10]),
        ("397650803", build_397650803(scenes_by_id["397650803"], assets, prop_meta), TEMPLATE_5FILE, [FN_ORB, FN_EWBW], [11]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        exp_rows = [(str(r["row_id"]), str(r["ko_event_text"])) for r in scenes_by_id[stem]["dialogue"]]
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, sub_297651, active_mids, exp_rows)
        total_rows += rep["text_rows"]
        expected_total += len(exp_rows)
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total or total_rows != 137:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total} (expected 137)")
    print(f"ALL 12 AREA-765 CUSTOM-MAP CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 JP chars, 0 transition flags).")


if __name__ == "__main__":
    main()
