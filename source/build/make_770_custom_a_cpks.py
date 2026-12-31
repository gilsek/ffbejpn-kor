#!/usr/bin/env python3
"""Compile Area 770 (음모의 대관식 / 陰謀の戴冠式) Custom-Map Part A scenes (Stages 1-4, 10 scenes).

Scenes compiled (all on custom base map 29770100.cpk, submaps sm00..sm08):
  1. 397700101.cpk (sm00 port_tavern_night,          BGM 400203,          12 dialogues)
  2. 397700102.cpk (sm01 zoldaad_night_coast_cliff,  BGM 400206,           2 dialogues + Korean episode title banner)
  3. 397700202.cpk (sm02 aristocrat_mansion_parlor,  BGM 400104,          22 dialogues)
  4. 397700203.cpk (sm03 nameless_village_entrance,  BGM 400201,          20 dialogues)
  5. 397700301.cpk (sm04 port_tavern_day,            BGM 400203,          29 dialogues, vertical cam pan)
  6. 397700302.cpk (sm05 dark_cave_chamber,          BGM 400309 -> 400304, 14 dialogues, vertical cam pan)
  7. 397700303.cpk (sm05 -> sm06 volcanic_lava_cavern, BGM 400104 -> 400307, 18 dialogues, internal fade + pans + shake)
  8. 397700401.cpk (sm07 forest_crossroads_clearing, BGM 400308,          15 dialogues, mounted Fohlen)
  9. 397700402.cpk (sm08 attacked_village_square,    BGM 400201 -> 400304, 12 dialogues)
 10. 397700403.cpk (sm08 attacked_village_square,    BGM 400315,           9 dialogues, EN video left cam pan)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_770_custom_a_cpks.py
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
from PIL import Image, ImageDraw, ImageFont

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
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "770"
MAP_297701_CPK = OUT_DIR / "29770100.cpk"
JP_VIDEO_P1 = OUT_DIR / "videos" / "jp_part1_iLwzb5hetNQ.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8, all PNG slots >= 15 chars)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 3 event files + 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 event files + 3 PNG slots
TEMPLATE_7FILE = JP_PACK / "132010902.cpk"  # 3 event files + 4 PNG slots

# Unique CCTextureCache-safe custom PNG filenames (<= 16 chars, prefix c770a_)
FN_JAKE = "c770a_jake.png"        # 232x232 4x4 walk sheet from map_common/map_character17.png (CG Jake)
FN_TITLE = "c770a_title.png"      # 640x96 Korean episode title '음모의 대관식' matching eventname_770.png
FN_RILEY = "c770a_riley.png"      # 232x232 4x4 backpack-less Riley (101 & 301 d1..d28)
FN_POUCH = "c770a_hold.png"       # 58x58 Riley showing the sound pouch (101 d1..d3)
FN_SHINE = "c770a_shine.png"      # 232x232 4x4 Shine assassin walk sheet (202)
FN_SHKNF = "c770a_shknf.png"      # 116x58 Shine blade-draw threat pose (202)
FN_AHOOD = "c770a_ahood.png"      # 232x232 4x4 hooded Amelia walk sheet (203 pre-reveal)
FN_ACLK = "c770a_aclk.png"        # 232x232 4x4 cloaked hood-down Amelia (203 post-reveal)
FN_ATAV = "c770a_atav.png"        # 232x232 4x4 cloaked Amelia on the tavern floor (301)
FN_DUST = "c770a_dust.png"        # two short dust clouds while Riley changes gear (301)
FN_GEM = "c770a_gem.png"          # light above Riley's hand in the cave (302)
FN_B0DN = "c770a_b0dn.png"        # 58x58 collapsed bandit 200102700 (from 550512102.cpk/npc200102701.png)
FN_B1DN = "c770a_b1dn.png"        # 58x58 collapsed bandit 200102710 (from 550512102.cpk/npc200102711.png)
FN_SKNL = "c770a_sknl.png"        # 58x58 kneeling Zoldaad soldier (from 142010205.cpk/npc200100141.png)
FN_SDN = "c770a_sdn.png"          # 58x58 collapsed Zoldaad soldier (from 142010205.cpk/npc200100141.png)

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
    Path(r"C:\Windows\Fonts\malgun.ttf"),
)

JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")

# Video geometry of jp_part1_iLwzb5hetNQ.mp4 resized to QA 406x720 portrait viewport
CROP_X0, CROP_X1 = 432, 848
VIDEO_W, VIDEO_H = 406, 720
WORLD_W, WORLD_H = 640.0, 1136.0
VID_SCALE = VIDEO_W / WORLD_W  # 0.634375
ACTOR_SCALE = 1.86

# First frame time in the supplied Part 1 video, cell count, hold in game ticks.
DUST_PUFFS = ((835.76, 15, 5), (837.39, 17, 4))
DUST_POS = (660, 730)
DUST_SIZE = 116
DUST_COLUMNS = 8
GEM_POS = (430, 776)
GEM_COLUMNS = 7
GEM_FRAMES = 14
GEM_HOLD = 3


# ---------------------------------------------------------------------------
# Asset extractors & deterministic sprite builders
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def extract_file_from_cpk(cpk_path: Path, filename: str) -> bytes:
    raw = cpk_path.read_bytes()
    pack = cpk.Cpk.load_bytes(raw, encoding="cp932")
    hdr, _, _ = cpk_inplace._table(raw, 0)
    toc, _, _ = cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    target = filename.lower()
    for r in range(toc.row_count):
        fn = toc.string_raw(r, "FileName").decode("cp932", "replace")
        if fn.lower() == target:
            data = pack.file_bytes(r)
            try:
                Image.open(io.BytesIO(data)).verify()
                return data
            except Exception:
                return extract_cpk_files(cpk_path, {fn})[fn]
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def crop_58x58_cell(png_bytes: bytes, col: int, row: int) -> bytes:
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    x0, y0 = col * 58, row * 58
    buf = io.BytesIO()
    im.crop((x0, y0, x0 + 58, y0 + 58)).save(buf, format="PNG")
    return buf.getvalue()


def build_4x4_walk_sheet_from_64x64(
    src_png_bytes: bytes,
    cols: tuple[int, ...] = (0, 1, 3, 4),
    row_offset: int = 16,
) -> bytes:
    """Repack Jake's idle, first stride, passing pose and opposite stride."""
    src = np.array(Image.open(io.BytesIO(src_png_bytes)).convert("RGBA"))
    if src.shape[:2] != (1600, 448):
        raise ValueError("Expected map_character17.png with seven 64px columns")
    out = np.zeros((232, 232, 4), dtype=np.uint8)
    for r in range(4):
        sy0 = (row_offset + r) * 64
        for ci, c in enumerate(cols):
            # Keep a 56px crop centered inside each 64px source cell.
            sx0 = c * 64 + 4
            cell = src[sy0 : sy0 + 64, sx0 : sx0 + 56]
            ys = np.where(cell[:, :, 3] > 20)[0]
            if len(ys) == 0:
                continue
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            ch = y1 - y0
            if ch <= 58:
                dy = max(0, 57 - ch)
                out[r * 58 + dy : r * 58 + dy + ch, ci * 58 + 1 : ci * 58 + 57] = cell[y0:y1, :]
            else:
                rs = cv2.resize(cell[y0:y1, :], (56, 58), interpolation=cv2.INTER_AREA)
                out[r * 58 : r * 58 + 58, ci * 58 + 1 : ci * 58 + 57] = rs
    return _png_bytes(out)


def render_eventname_770_ko_bytes(title: str = "음모의 대관식") -> bytes:
    """Render 640x96 metallic violet-lavender serif Korean title PNG matching JP town1.cpk/eventname_770.png."""
    w, h, s = 640, 96, 2
    sw, sh = w * s, h * s
    font_path = next((p for p in TITLE_FONT_CANDIDATES if p.is_file()), None)
    if font_path is None:
        raise FileNotFoundError("No Korean TTF/TTC font found for event title rendering")
    font = ImageFont.truetype(str(font_path), 52 * s)

    tmp = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tmp)
    bb = draw.textbbox((0, 0), title, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (sw - tw) // 2 - bb[0]
    ty = (sh - th) // 2 - bb[1]

    mask_img = Image.new("L", (sw, sh), 0)
    md = ImageDraw.Draw(mask_img)
    for ox, oy in ((0, 0), (1, 0), (-1, 0), (0, 1)):
        md.text((tx + ox, ty + oy), title, font=font, fill=255)
    glyph = np.array(mask_img, dtype=np.uint8)

    k_out = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    k_rim = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    glow = cv2.GaussianBlur(cv2.dilate(glyph, k_out), (15, 15), 4.5)
    rim = cv2.dilate(glyph, k_rim)

    canvas = np.zeros((sh, sw, 4), dtype=np.uint8)
    canvas[:, :, 0] = 24
    canvas[:, :, 1] = 6
    canvas[:, :, 2] = 44
    canvas[:, :, 3] = np.clip(glow.astype(np.float32) * 0.90, 0, 255).astype(np.uint8)

    rim_m = rim > 40
    canvas[rim_m, 0] = 28
    canvas[rim_m, 1] = 8
    canvas[rim_m, 2] = 48
    canvas[rim_m, 3] = np.maximum(canvas[rim_m, 3], rim[rim_m])

    ys_g = np.where(glyph > 128)[0]
    y_min = int(ys_g.min()) if len(ys_g) else 0
    y_max = int(ys_g.max()) if len(ys_g) else sh - 1
    t_row = np.clip((np.arange(sh, dtype=np.float32) - y_min) / max(1.0, float(y_max - y_min)), 0.0, 1.0)
    r_ch = np.interp(t_row, [0.0, 0.25, 0.58, 0.85, 1.0], [252, 224, 156, 108, 178])
    g_ch = np.interp(t_row, [0.0, 0.25, 0.58, 0.85, 1.0], [238, 150, 56, 28, 92])
    b_ch = np.interp(t_row, [0.0, 0.25, 0.58, 0.85, 1.0], [255, 255, 245, 185, 240])
    grad = np.zeros((sh, sw, 3), dtype=np.uint8)
    grad[:, :, 0] = r_ch[:, None].astype(np.uint8)
    grad[:, :, 1] = g_ch[:, None].astype(np.uint8)
    grad[:, :, 2] = b_ch[:, None].astype(np.uint8)

    alpha_g = glyph.astype(np.float32) / 255.0
    for c in range(3):
        canvas[:, :, c] = np.clip(
            canvas[:, :, c].astype(np.float32) * (1.0 - alpha_g) + grad[:, :, c].astype(np.float32) * alpha_g,
            0,
            255,
        ).astype(np.uint8)
    canvas[:, :, 3] = np.maximum(canvas[:, :, 3], glyph)

    out_im = Image.fromarray(canvas, mode="RGBA").resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    out_im.save(buf, format="PNG")
    return buf.getvalue()


def _extract_same_video_sprite_cell(
    cap: cv2.VideoCapture,
    fps: float,
    fg_ts: list[float],
    bg_ts: list[float],
    cam_x: float,
    cam_y: float,
    pos_x: float,
    pos_y: float,
    cell_w: int = 58,
    cell_h: int = 58,
    diff_thr: int = 18,
    min_cc_area: int = 25,
    crop_box: tuple[int, int, int, int] | None = None,
) -> np.ndarray:
    """Extract a pixel-clean RGBA sprite cell by subtracting an empty-floor frame from the SAME video scene."""
    def _med(ts: list[float]) -> np.ndarray:
        frs = []
        for t in ts:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(float(t) * fps)))
            ok, raw = cap.read()
            if ok and raw is not None:
                frs.append(cv2.resize(raw[:, CROP_X0:CROP_X1], (VIDEO_W, VIDEO_H), interpolation=cv2.INTER_AREA))
        return np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)

    fg = _med(fg_ts)
    bg = _med(bg_ts)
    lw, tw = cam_x - WORLD_W / 2.0, cam_y - WORLD_H / 2.0
    xs_w = pos_x + (np.arange(cell_w, dtype=np.float32) + 0.5) * ACTOR_SCALE
    ys_w = pos_y + (np.arange(cell_h, dtype=np.float32) + 0.5) * ACTOR_SCALE
    vx = (xs_w - lw) * VID_SCALE
    vy = (ys_w - tw) * VID_SCALE
    map_x, map_y = np.meshgrid(vx, vy)
    fc = cv2.remap(fg, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    bc = cv2.remap(bg, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)

    diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
    mask = (diff > diff_thr).astype(np.uint8) * 255
    if crop_box is not None:
        x0, y0, x1, y1 = crop_box
        m2 = np.zeros_like(mask)
        m2[y0:y1, x0:x1] = mask[y0:y1, x0:x1]
        mask = m2

    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k3)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2)))
    n, lbl, st, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8))
    clean = np.zeros_like(mask)
    for ci in range(1, n):
        if st[ci, cv2.CC_STAT_AREA] >= min_cc_area:
            clean[lbl == ci] = 255
    contours, _ = cv2.findContours(clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(clean, contours, -1, 255, thickness=cv2.FILLED)

    rgb = cv2.cvtColor(fc, cv2.COLOR_BGR2RGB)
    return np.dstack([rgb, clean])


def _sample_patches(
    cap: cv2.VideoCapture, frames: list[int], vx: np.ndarray, vy: np.ndarray
) -> dict[int, np.ndarray]:
    """Read a short sequence once and retain only the registered effect patches."""
    needed = set(frames)
    samples = {}
    cap.set(cv2.CAP_PROP_POS_FRAMES, frames[0])
    for f in range(frames[0], frames[-1] + 1):
        if not cap.grab():
            raise ValueError(f"Missing effect frame {f}")
        if f in needed:
            ok, raw = cap.retrieve()
            if not ok:
                raise ValueError(f"Cannot read effect frame {f}")
            scene = cv2.resize(raw[:, CROP_X0:CROP_X1], (VIDEO_W, VIDEO_H), interpolation=cv2.INTER_AREA)
            patch = cv2.remap(scene, vx, vy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            samples[f] = patch
    return samples


def _tavern_dust_sheet(cap: cv2.VideoCapture, fps: float) -> bytes:
    """Extract only the changing haze at the right exit, without the stool or floor."""
    times = [start + i * ticks / 60 for start, count, ticks in DUST_PUFFS for i in range(count)]
    empty = round(835.5 * fps)
    frames = [round(t * fps) for t in times]
    size = DUST_SIZE
    offsets = (np.arange(size, dtype=np.float32) + 0.5) * ACTOR_SCALE
    vx, vy = np.meshgrid((DUST_POS[0] + offsets - 551.7) * VID_SCALE + VIDEO_W / 2,
                         (DUST_POS[1] + offsets - 878.5) * VID_SCALE + VIDEO_H / 2)
    patches = _sample_patches(cap, [empty, *frames], vx, vy)
    samples = {f: cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).astype(np.float32) for f, patch in patches.items()}

    rows = (len(frames) + DUST_COLUMNS - 1) // DUST_COLUMNS
    sheet = np.zeros((rows * size, DUST_COLUMNS * size, 4), dtype=np.uint8)
    floor = samples[empty]
    for i, frame in enumerate(frames):
        row, col = divmod(i, DUST_COLUMNS)
        cell = sheet[row*size:(row+1)*size, col*size:(col+1)*size]
        lift = cv2.GaussianBlur(samples[frame] - floor, (3, 3), .55)
        opacity = np.clip(lift / np.maximum(190 - floor, 1), 0, 1)
        cell[lift > 5, :3] = (198, 189, 180)
        cell[:, :, 3] = np.where(lift > 5, np.rint(255 * opacity), 0).astype(np.uint8)
    return _png_bytes(sheet)


def _cave_gem_sheet(cap: cv2.VideoCapture, fps: float) -> bytes:
    """Isolate the pink glint from a still hand and cave, JP 865.33..866.03."""
    empty = round(865.14 * fps)
    frames = [round((865.34 + i * GEM_HOLD / 60) * fps) for i in range(GEM_FRAMES)]
    size = 58
    offsets = (np.arange(size, dtype=np.float32) + 0.5) * ACTOR_SCALE
    # Match the right-facing backpack and cap. The capture is 1 px right
    # and 11 px below the JP sprite in the normalized 406x720 viewport.
    vx, vy = np.meshgrid((GEM_POS[0] + offsets - 552) * VID_SCALE + VIDEO_W / 2 - 1,
                         (GEM_POS[1] + offsets - 847) * VID_SCALE + VIDEO_H / 2 - 11)
    patches = _sample_patches(cap, [empty, *frames], vx, vy)
    base = patches[empty].astype(np.float32)
    rows = (len(frames) + GEM_COLUMNS - 1) // GEM_COLUMNS
    sheet = np.zeros((rows * size, GEM_COLUMNS * size, 4), dtype=np.uint8)
    radius = np.hypot(vx - 158, vy - 339)
    for i, frame in enumerate(frames):
        row, col = divmod(i, GEM_COLUMNS)
        cell = sheet[row*size:(row+1)*size, col*size:(col+1)*size]
        gain = np.maximum(patches[frame].astype(np.float32) - base, 0)
        # Solve C = A * light + (1-A) * base. Discard compression noise
        # and keep the NPC and the floor out of the overlay.
        alpha = (gain / np.maximum(255 - base, 1)).max(axis=2)
        mask = (gain[:, :, 2] > 9) & (radius < 31)
        rgb = base + gain / np.maximum(alpha[:, :, None], 1e-6)
        cell[mask, :3] = np.rint(rgb[mask, ::-1]).clip(0, 255).astype(np.uint8)
        cell[mask, 3] = np.rint(alpha[mask] * 255).astype(np.uint8)
    return _png_bytes(sheet)


def _pack_4x4_from_dir_cells(cells_by_dir: dict[str, np.ndarray]) -> bytes:
    """Pack 4 directional 58x58 cells (down, up, left, right) into a 232x232 4x4 walk sheet with subtle walk bob."""
    out = np.zeros((232, 232, 4), dtype=np.uint8)
    order = ("down", "up", "left", "right")
    fallback = next(iter(cells_by_dir.values()))
    for r, dname in enumerate(order):
        cell = cells_by_dir.get(dname)
        if cell is None:
            if dname == "right" and "left" in cells_by_dir:
                cell = cells_by_dir["left"][:, ::-1].copy()
            elif dname == "left" and "right" in cells_by_dir:
                cell = cells_by_dir["right"][:, ::-1].copy()
            else:
                cell = fallback
        for c in range(4):
            if c in (1, 3):
                shifted = np.zeros_like(cell)
                shifted[:-1, :] = cell[1:, :]
                out[r * 58 : (r + 1) * 58, c * 58 : (c + 1) * 58] = shifted
            else:
                out[r * 58 : (r + 1) * 58, c * 58 : (c + 1) * 58] = cell
    return _png_bytes(out)


def build_part_a_assets() -> dict[str, bytes]:
    """Deterministically build/extract all custom Part A sprites & title banner."""
    # 1. Genuine JP pack extracts
    jake17_raw = extract_file_from_cpk(JP_PACK / "map_common.cpk", "map_character17.png")
    jake_4x4 = build_4x4_walk_sheet_from_64x64(jake17_raw)

    b0dn_raw = extract_file_from_cpk(JP_PACK / "550512102.cpk", "npc200102701.png")
    b1dn_raw = extract_file_from_cpk(JP_PACK / "550512102.cpk", "npc200102711.png")
    sold141_raw = extract_file_from_cpk(JP_PACK / "142010205.cpk", "npc200100141.png")

    b0dn_png = crop_58x58_cell(b0dn_raw, 0, 0)
    b1dn_png = crop_58x58_cell(b1dn_raw, 0, 0)
    sdn_png = crop_58x58_cell(sold141_raw, 0, 0)
    sknl_png = crop_58x58_cell(sold141_raw, 1, 0)

    # 2. Same-video background-subtracted event-only sprites (zero map-lighting artifacts)
    cap = cv2.VideoCapture(str(JP_VIDEO_P1))
    if not cap.isOpened():
        raise FileNotFoundError(f"JP Part 1 video not found: {JP_VIDEO_P1}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 59.681)

    # 2a. Backpack-less Riley (c770a_riley.png):
    # - down:  301 t=677..688 vs empty bar t=836..839 at (494, 649)
    # - right: 101 t=112..124 (no sound-pouch) vs empty spot t=93.5..96.5 at (528, 589)
    riley_down = _extract_same_video_sprite_cell(
        cap, fps, [677.0, 682.0, 688.0], [836.0, 837.5, 839.0],
        551.7, 878.5, 494.0, 649.0, diff_thr=18, crop_box=(12, 4, 46, 56),
    )
    lowered = [112.0, 118.0, 124.0]
    riley_right = _extract_same_video_sprite_cell(
        cap, fps, lowered, [93.5, 95.0, 96.5],
        551.7, 790.3, 528.0, 589.0, diff_thr=18, crop_box=(12, 4, 46, 56),
    )
    # Compare against the lowered arm in the same pose. The empty spot
    # includes the edge of Jake's sleeve where the pouch should be.
    pouch_arm = _extract_same_video_sprite_cell(
        cap, fps, [58.5, 62.0, 68.0], lowered,
        551.7, 790.3, 528.0, 589.0, diff_thr=12, crop_box=(28, 12, 51, 35),
    )
    riley_holding = np.where(pouch_arm[:, :, 3:] > 0, pouch_arm, riley_right)
    riley_nobag_4x4 = _pack_4x4_from_dir_cells({"down": riley_down, "up": riley_down, "right": riley_right})

    # 2b. Shine assassin (c770a_shine.png normal + c770a_shknf.png blade-draw pose):
    # - normal left: 202 t=436..448 at exact standing pos (837, 686) vs empty floor t=509.5..515.5 (while Shine is at 708)!
    # - blade threat left (116x58): 202 t=509.5..518.0 at (640, 695) vs empty floor t=444..448!
    shine_left = _extract_same_video_sprite_cell(
        cap, fps, [436.0, 444.0, 446.0, 448.0], [509.5, 512.5, 515.5],
        703.1, 865.9, 837.0, 686.0, diff_thr=10, crop_box=(10, 4, 48, 56),
    )
    shine_4x4 = _pack_4x4_from_dir_cells({"left": shine_left, "down": shine_left, "up": shine_left})
    shine_knf_cell = _extract_same_video_sprite_cell(
        cap, fps, [509.5, 512.5, 515.5, 518.0], [444.0, 446.0, 448.0],
        703.1, 865.9, 640.0, 695.0, cell_w=116, cell_h=58, diff_thr=16, min_cc_area=12, crop_box=(23, 4, 90, 56),
    )
    # Left of handguard (x<34), keep only bright silver blade pixels (luma>90) inside blade band y=22..36
    sh_luma = shine_knf_cell[:, :, :3].mean(axis=2)
    blade_keep = sh_luma > 90
    blade_keep[:22, :] = False
    blade_keep[36:, :] = False
    shine_knf_cell[:, :34, 3] = np.where(blade_keep[:, :34], shine_knf_cell[:, :34, 3], 0)
    shine_knf_png = _png_bytes(shine_knf_cell)

    # 2c. Hooded Amelia (c770a_ahood.png) & Cloaked Hood-Down Amelia (c770a_aclk.png):
    ahood_right = _extract_same_video_sprite_cell(
        cap, fps, [567.5, 572.0, 577.5, 583.0], [542.0, 548.0, 555.0],
        551.7, 793.4, 407.0, 622.0, diff_thr=18, crop_box=(10, 4, 48, 56),
    )
    ahood_4x4 = _pack_4x4_from_dir_cells({"right": ahood_right, "down": ahood_right, "up": ahood_right})

    aclk_right = _extract_same_video_sprite_cell(
        cap, fps, [593.0, 600.0, 608.0, 616.0], [542.0, 548.0, 555.0],
        551.7, 793.4, 407.0, 622.0, diff_thr=18, crop_box=(10, 4, 48, 56),
    )
    aclk_up = _extract_same_video_sprite_cell(
        cap, fps, [677.0, 685.0, 695.0, 710.0], [668.0, 669.0, 670.0],
        551.7, 878.5, 437.0, 810.0, diff_thr=18, crop_box=(10, 4, 48, 56),
    )
    aclk_4x4 = _pack_4x4_from_dir_cells({"right": aclk_right, "up": aclk_up, "down": aclk_right})
    # The outdoor shadow includes light dirt. Use the actual right-facing
    # pose on the wooden floor for the turns at d22 and d25..29 in the bar.
    tavern_right = _extract_same_video_sprite_cell(
        cap, fps, [817.0, 824.0, 835.0], [668.0, 669.0, 670.0],
        551.7, 878.5, 437.0, 810.0, diff_thr=18, crop_box=(10, 4, 48, 56),
    )
    tavern_4x4 = _pack_4x4_from_dir_cells({"right": tavern_right, "up": aclk_up, "down": tavern_right})
    tavern_dust = _tavern_dust_sheet(cap, fps)
    cave_gem = _cave_gem_sheet(cap, fps)

    cap.release()

    return {
        FN_JAKE: jake_4x4,
        FN_TITLE: render_eventname_770_ko_bytes("음모의 대관식"),
        FN_RILEY: riley_nobag_4x4,
        FN_POUCH: _png_bytes(riley_holding),
        FN_SHINE: shine_4x4,
        FN_SHKNF: shine_knf_png,
        FN_AHOOD: ahood_4x4,
        FN_ACLK: aclk_4x4,
        FN_ATAV: tavern_4x4,
        FN_DUST: tavern_dust,
        FN_GEM: cave_gem,
        FN_B0DN: b0dn_png,
        FN_B1DN: b1dn_png,
        FN_SKNL: sknl_png,
        FN_SDN: sdn_png,
    }


# ---------------------------------------------------------------------------
# Dialogue & Actor helpers
# ---------------------------------------------------------------------------

def load_part_a_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("770_s1_s2_dialogues.json", "770_s3_s4_dialogues.json"):
        d = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in d["scenes"]:
            out[str(s["scene_id"])] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    tellers: dict[int, str] = {}
    for tid_str, info in (scene_json.get("event_teller") or {}).items():
        ko = str(info["ko"]) if isinstance(info, dict) else str(info)
        tellers[int(tid_str)] = ko
    return tellers


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    """Embed verified Korean ko_event_text verbatim."""
    row = dmap[row_id]
    return {
        "say": str(row["ko_event_text"]),
        "text_id": int(row_id),
    }


def _npc(
    name: str,
    eid: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str = "down",
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": eid,
        "npc_id": npc_id,
        "pos": pos,
        "size": size,
        "dir": facing,
        "visible": visible,
        "scale": 186,
        "layer": layer,
    }


def _obj_walk(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
) -> dict[str, Any]:
    """4x4 walk-sheet custom sprite (pg.dir stays 0 for Gate 1; set facing in steps via dir)."""
    return {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": 0,
        "image_y": 0,
        "size": size,
        "pos": pos,
        "dir": "down",
        "visible": visible,
        "scale": 186,
        "layer": layer,
        "allow_dir_row": True,
        "anime_setting": 0,
        "anime_pattern": 4,
        "anime_frame": 20,
    }


def _pose(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
    revers: int = 0,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": 0,
        "image_y": 0,
        "size": size,
        "pos": pos,
        "dir": "down",
        "visible": visible,
        "scale": 186,
        "layer": layer,
        "revers": int(revers),
    }


# ---------------------------------------------------------------------------
# 1. Scene 397700101 — 대관식 당일 (1/2) [sm00 port_tavern_night, BGM 400203]
# ---------------------------------------------------------------------------

def build_scene_397700101_spec(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 790)},
        "bgm": "la203_town_porttown.acb",  # 400203
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": {**_tellers(scene_json), 100006: "제이크"},
        "extra_resources": [
            {"id": 30001, "name": FN_JAKE},
            {"id": 30002, "name": FN_RILEY},
            {"id": 30003, "name": FN_POUCH},
        ],
        "extra_files": {
            FN_JAKE: assets[FN_JAKE],
            FN_RILEY: assets[FN_RILEY],
            FN_POUCH: assets[FN_POUCH],
        },
        "actors": [
            _obj_walk("jake", 200001, 30001, (607, 588)),
            _obj_walk("riley", 200002, 30002, (528, 589), visible=False),
            _npc("patron1", 200003, 200101000, (386, 755), "down"),
            _npc("patron2", 200004, 200101010, (386, 822), "up"),
            # Blonde waitress starts behind left counter (262, 594), patrols up & east along top bar during d1, exits east at d2
            _npc("waitress", 200005, 200102100, (262, 594), "up"),
            _pose("riley_holding", 200006, 30003, (528, 589)),
        ],
        "steps": [
            {"dir": "jake", "facing": "left", "sync": False},
            {"dir": "riley", "facing": "right", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"letterbox": True},
            {"wait": 8},
            # d1..d2 (56.9..65.2s): waitress walks north to (262, 471) then east along upper bar to (669, 471) at speed=18 during d1, exits east at d2
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"move": "waitress", "to_pos": (262, 471), "speed": 18},
                    {"wait": 70},
                    {"move": "waitress", "to_pos": (669, 471), "speed": 18},
                ]
            },
            {"wait": 12},
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"move": "waitress", "to_pos": (895, 410), "speed": 22},
                ]
            },
            {"hide": "waitress", "sync": True},
            {"wait": 16},
            _say(dmap, "210003"),
            # JP d3 closes at 70.46. Riley lowers the pouch at 71.51,
            # followed by the pouch sound at 71.82 and d4 at 72.97.
            {"wait": 63},
            {"swap_pose": ("riley_holding", "riley"), "sync": False},
            {"dir": "patron1", "facing": "left", "sync": False},
            {"dir": "patron2", "facing": "left", "sync": True},
            {"wait": 19},
            {"se": 101},
            {"wait": 69},
            _say(dmap, "210004"),
            # Gap d4->d5 (76.9..81.4s): Jake turns up facing counter/drink at ~77.95s through d5..d6
            {"wait": 9},
            {"dir": "jake", "facing": "up", "sync": True},
            {"wait": 31},
            _say(dmap, "210005"),
            {"wait": 18},
            _say(dmap, "210006"),
            # Gap d6->d7 (89.8..93.1s): Riley sidles right closer to Jake; Jake turns left listening
            {"wait": 20},
            {"dir": "jake", "facing": "left", "sync": False},
            {"move": "riley", "to_pos": (577, 589), "speed": 14},
            {"dir": "riley", "facing": "right", "sync": True},
            {"wait": 20},
            _say(dmap, "210007"),
            # Riley backs away facing Jake before the exclamation (98.1..98.7s).
            {"move": "riley", "to_pos": (528, 589), "speed": 12, "face_dir": False, "reverse_anim": True},
            # The exclamation emote itself plays System 9.
            {"emote": "jake", "kind": "exclamation", "frames": 75, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            _say(dmap, "210008"),
            # Approach along the aisle. Stop at the table edge instead of crossing the bottles.
            {"teleport": "waitress", "to_pos": (895, 710)},
            {"show": "waitress", "sync": False},
            {"move": "waitress", "to_pos": (640, 710), "speed": 26},
            {
                "parallel": [
                    _say(dmap, "210009"),
                    {"wait": 10},
                    {"move": "waitress", "to_pos": (640, 766), "speed": 18},
                ]
            },
            # Step back north before d10, then turn east as the line opens.
            {"move": "waitress", "to_pos": (640, 710), "speed": 18},
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"move": "waitress", "to_pos": (895, 710), "speed": 28},
                ]
            },
            {"hide": "waitress", "sync": True},
            {"wait": 18},
            _say(dmap, "210011"),
            {"wait": 18},
            _say(dmap, "210012"),
            {"wait": 6},
            {"letterbox": False},
            # Post d12 (126.3..138.2s): Jake pauses until 128s, turns down, walks south & left at speed=18; Riley turns down as Jake starts south!
            {"wait": 80},
            {"dir": "jake", "facing": "down", "sync": True},
            {"wait": 16},
            {
                "parallel": [
                    {"move": "jake", "to_pos": (607, 735), "speed": 18},
                    {"wait": 30},
                    {"dir": "riley", "facing": "down"},
                ]
            },
            {"move": "jake", "to_pos": (500, 735), "speed": 18},
            {"move": "jake", "to_pos": (500, 1280), "speed": 20},
            {"hide": "jake", "sync": True},
            {"wait": 16},
            {"teleport": "waitress", "to_pos": (895, 710)},
            {"show": "waitress", "sync": False},
            {"move": "waitress", "to_pos": (699, 710), "speed": 22},
            {"move": "waitress", "to_pos": (699, 766), "speed": 18},
            {"dir": "waitress", "facing": "down", "sync": True},
            {"wait": 20},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 397700102 — 대관식 당일 (2/2) [sm01 zoldaad_night_coast_cliff, BGM 400206]
# ---------------------------------------------------------------------------

def build_scene_397700102_spec(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 792)},
        "bgm": "la206_town_bord1.acb",  # 400206
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": {**_tellers(scene_json), 100006: "제이크"},
        "extra_resources": [
            {"id": 30001, "name": FN_JAKE},
            {"id": 30002, "name": FN_TITLE},
        ],
        "extra_files": {
            FN_JAKE: assets[FN_JAKE],
            FN_TITLE: assets[FN_TITLE],
        },
        "actors": [
            _obj_walk("jake", 200001, 30001, (895, 600)),
        ],
        "steps": [
            {"dir": "jake", "facing": "left", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            {"wait": 90},
            {"move": "jake", "to_pos": (491, 600), "speed": 18},
            {"move": "jake", "to_pos": (491, 714), "speed": 16},
            {"dir": "jake", "facing": "down", "sync": True},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 12},
            _say(dmap, "210001"),
            {"wait": 24},
            {"emote": "jake", "kind": "silence", "frames": 115, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            _say(dmap, "210002"),
            {"wait": 16},
            {"letterbox": False},
            {"wait": 60},
            {"move": "jake", "to_pos": (491, 1300), "speed": 22},
            {"hide": "jake", "sync": True},
            {"wait": 120},
            {"event_title": FN_TITLE, "frames": 180},
            {"wait": 120},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 397700202 — 솜씨 좋은 암살자 [sm02 aristocrat_mansion_parlor, BGM 400104]
# ---------------------------------------------------------------------------

def build_scene_397700202_spec(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (12, 15),
        "start_dir": "down",
        "camera": {"pos": (703, 865)},
        "bgm": "la104_event_wrongness.acb",  # 400104
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_SHINE},
            {"id": 30002, "name": FN_SHKNF},
        ],
        "extra_files": {
            FN_SHINE: assets[FN_SHINE],
            FN_SHKNF: assets[FN_SHKNF],
        },
        "actors": [
            _npc("madahl", 200001, 100011600, (561, 593), "down"),
            _npc("superf", 200002, 200106620, (470, 653), "right"),
            _npc("crafty", 200003, 200106600, (531, 712), "up"),
            _npc("sly", 200004, 200106610, (621, 713), "up"),
            # Shine stands quietly by the right pillar from scene start (pos=(837, 686))
            _obj_walk("shine", 200005, 30001, (837, 686), visible=True),
            _pose("shine_knife", 200006, 30002, (640, 695), size=(116, 58), visible=False),
        ],
        "steps": [
            {"dir": "shine", "facing": "left", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 12},
            # d4 (448.9..453.8s): Madahl walks up facing UP in agitation; Superficial looks up at him
            {
                "parallel": [
                    {"move": "madahl", "to_pos": (561, 563), "speed": 14},
                    {"dir": "superf", "facing": "up"},
                    _say(dmap, "210004"),
                ]
            },
            {"wait": 12},
            # d5 (454.55..457.97s): Shine speaks from the shadows -> everyone turns right ~0.8s INTO d5!
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 48},
                    {"dir": "madahl", "facing": "right"},
                    {"dir": "superf", "facing": "right"},
                    {"dir": "crafty", "facing": "right"},
                    {"dir": "sly", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 14},
            # d7 (463.90..465.41s): Madahl turns down ~0.7s INTO d7; Crafty & Sly turn up ~0.7s INTO d8
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 42},
                    {"dir": "madahl", "facing": "down"},
                ]
            },
            {"wait": 12},
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 42},
                    {"dir": "crafty", "facing": "up"},
                    {"dir": "sly", "facing": "up"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            _say(dmap, "210011"),
            {"wait": 8},
            # g11->12 / d12 (485.0..490.0s): Crafty turns right at g11->12; Sly turns right ~0.6s INTO d12
            {"dir": "crafty", "facing": "right", "sync": True},
            {"wait": 6},
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 36},
                    {"dir": "sly", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210013"),
            {"wait": 14},
            # d14..d15 (495.57..503.81s): Sly turns left ~0.6s INTO d14
            {
                "parallel": [
                    _say(dmap, "210014"),
                    {"wait": 36},
                    {"dir": "sly", "facing": "left"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210015"),
            # Shine approaches once at JP 505.0. Her knife stays hidden
            # throughout d16 (505.22..508.34), until the pause before d17.
            {"wait": 70},
            {
                "parallel": [
                    {"dir": "madahl", "facing": "right"},
                    {"dir": "sly", "facing": "right"},
                    {"move": "shine", "to_pos": (750, 686), "speed": 18},
                    {"wait": 12},
                    _say(dmap, "210016"),
                    {"wait": 36},
                    {"dir": "madahl", "facing": "down"},
                ]
            },
            {"wait": 14},
            {"system_se": 4},
            {"swap_pose": ("shine", "shine_knife")},
            {"wait": 14},
            {
                "parallel": [
                    _say(dmap, "210017"),
                    {"move": "sly", "to_pos": (608, 713), "speed": 22, "face_dir": False},
                    {"move": "crafty", "to_pos": (501, 713), "speed": 12, "face_dir": False},
                ]
            },
            {"wait": 16},
            _say(dmap, "210018"),
            {"wait": 16},
            _say(dmap, "210019"),
            # Gap d19->d20 / d20 (519.7..525.8s): Shine sheathes blade then walks back right to (837, 686) during early d20!
            {"wait": 115},
            {"se": 181},  # se_noutou_1, JP 521.67s
            {"swap_pose": ("shine_knife", "shine")},
            {"dir": "shine", "facing": "left", "sync": True},
            {"wait": 8},
            {
                "parallel": [
                    _say(dmap, "210020"),
                    {"wait": 12},
                    {"move": "shine", "to_pos": (837, 686), "speed": 24},
                    {"wait": 75},
                    {"dir": "shine", "facing": "left"},
                ]
            },
            # Gap d20->d21 (525.8..528.9s): simultaneous (...) on Superf & Crafty while Madahl stays DOWN; Madahl turns right at ~528.4s!
            {
                "parallel": [
                    {"emote": "superf", "kind": "silence", "frames": 115, "offset_x": 0, "offset_y": -10},
                    {"emote": "crafty", "kind": "silence", "frames": 115, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 26},
            {"dir": "madahl", "facing": "right", "sync": True},
            {"wait": 6},
            _say(dmap, "210021"),
            {"wait": 16},
            _say(dmap, "210022"),
            {"wait": 18},
            {"letterbox": False},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 397700203 — 이름 없는 마을 [sm03 nameless_village_entrance, BGM 400201]
# ---------------------------------------------------------------------------

def build_scene_397700203_spec(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 793)},
        "bgm": "la201_town_village.acb",  # 400201
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_AHOOD},
            {"id": 30002, "name": FN_ACLK},
        ],
        "extra_files": {
            FN_AHOOD: assets[FN_AHOOD],
            FN_ACLK: assets[FN_ACLK],
        },
        "actors": [
            _npc("shera", 200001, 100003200, (582, 625), "left"),
            # Ozetta starts facing LEFT at d1 (looking out toward village), then turns right apologizing at d2
            _npc("ozetta", 200002, 100011300, (465, 562), "left"),
            # Hooded Amelia hidden offscreen west until g4->5 (x=120 + 108 = 228 < 232)
            _obj_walk("amelia_hood", 200003, 30001, (120, 622), visible=False),
            _obj_walk("amelia_clk", 200004, 30002, (407, 622), visible=False),
        ],
        "steps": [
            {"dir": "amelia_hood", "facing": "right", "sync": False},
            {"dir": "amelia_clk", "facing": "right", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 4},
            {"dir": "ozetta", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210002"),
            # Gap d2->d3 (550.7s): 30fps sweat emote over Shera + SE
            {"wait": 14},
            {"emote": "shera", "kind": "panic_sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            # Gap d4->d5 (563.5..567.1s): Hooded figure appears offscreen west & walks to (407, 622)
            {"wait": 24},
            {"show": "amelia_hood", "sync": True},
            {"move": "amelia_hood", "to_pos": (407, 622), "speed": 20},
            {"dir": "amelia_hood", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dmap, "210005"),
            # Gap d5->d6 (568.9..570.4s): Ozetta rushes down between Shera & stranger to (494, 622) facing left
            {"move": "ozetta", "to_pos": (494, 622), "speed": 30},
            {"dir": "ozetta", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            {"move": "ozetta", "to_pos": (465, 622), "speed": 18},
            {"dir": "ozetta", "facing": "left", "sync": True},
            _say(dmap, "210008"),
            {"wait": 16},
            # d9 (584.5..590.0s): Shera recognizes Amelia -> Amelia lowers her hood mid-line (587.2s)
            {
                "parallel": [
                    _say(dmap, "210009"),
                    {"wait": 110},
                    {"swap_pose": ("amelia_hood", "amelia_clk")},
                    {"dir": "amelia_clk", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            _say(dmap, "210011"),
            {"wait": 16},
            _say(dmap, "210012"),
            {"wait": 16},
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 18},
            _say(dmap, "210015"),
            {"wait": 16},
            _say(dmap, "210016"),
            # Gap d16->d17 (628.7..631.8s): 30fps silence (...) emote over Amelia
            {"wait": 24},
            {"emote": "amelia_clk", "kind": "silence", "frames": 115, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dmap, "210017"),
            {"wait": 16},
            _say(dmap, "210018"),
            {"wait": 16},
            _say(dmap, "210019"),
            {"wait": 16},
            _say(dmap, "210020"),
            {"wait": 12},
            {"letterbox": False},
            # Post d20 (654.5..659.5s): Amelia leaves west first while Ozetta & Shera wait until 657.6s, then both walk west as screen fades!
            {"wait": 4},
            {"move": "amelia_clk", "to_pos": (120, 622), "speed": 20},
            {"hide": "amelia_clk", "sync": True},
            {"wait": 55},
            {
                "parallel": [
                    {"move": "ozetta", "to_pos": (120, 622), "speed": 22},
                    {"move": "shera", "to_pos": (120, 625), "speed": 22},
                    {"wait": 50},
                    {"bgm_fadeout": 60},
                ]
            },
            {"hide": "ozetta", "sync": False},
            {"hide": "shera", "sync": True},
        ],
    }


# ---------------------------------------------------------------------------
# 5. Scene 397700301 — 광석 헌터 [sm04 port_tavern_day, BGM 400203, vertical pan]
# ---------------------------------------------------------------------------

def build_scene_397700301_spec(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    dust_actors = []
    dust_steps = []
    # Keep the three equipment sounds at their measured offsets from Riley's exit.
    sounds = {70: 4, 114: 17, 162: 5}
    tick = 0
    for (_, count, hold), pause in zip(DUST_PUFFS, (15, 24), strict=True):
        dust_steps.append({"wait": pause})
        tick += pause
        for _ in range(count):
            i = len(dust_actors)
            row, col = divmod(i, DUST_COLUMNS)
            name = f"dust{i}"
            pose = _pose(name, 200010 + i, 30003, DUST_POS, (DUST_SIZE, DUST_SIZE), visible=False)
            pose.update(image_x=col * DUST_SIZE, image_y=row * DUST_SIZE)
            dust_actors.append(pose)
            if tick in sounds:
                dust_steps.append({"system_se": sounds.pop(tick)})
            dust_steps.extend([{"show": name}, {"wait": hold}, {"hide": name}])
            tick += hold
    if sounds:
        raise ValueError(f"Unscheduled tavern sounds at ticks {list(sounds)}")
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 793)},  # pans south to (552, 878) at pre 664.8..667.0s
        "bgm": "la203_town_porttown.acb",  # 400203
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_RILEY},
            {"id": 30002, "name": FN_ATAV},
            {"id": 30003, "name": FN_DUST},
        ],
        "extra_files": {
            FN_RILEY: assets[FN_RILEY],
            FN_ATAV: assets[FN_ATAV],
            FN_DUST: assets[FN_DUST],
        },
        "actors": [
            _obj_walk("riley", 200001, 30001, (494, 649), visible=True),
            _npc("riley_bag", 200002, 100011400, (895, 649), "left", visible=False),
            # Party enters from bottom center doorway (x=495)
            _obj_walk("amelia", 200003, 30002, (495, 1140), visible=True),
            _npc("shera", 200004, 100003200, (495, 1260), "up", visible=True),
            _npc("ozetta", 200005, 100011300, (495, 1200), "up", visible=True),
            # Bartender starts at (515, 515) walking east behind bar to (669, 541), then exits right at d3 685.4s!
            _npc("bartender", 200006, 200102000, (515, 515), "right", visible=True),
            # Blonde patron seated/standing at bottom-right table (visible when letterbox off!)
            _npc("patron_br", 200007, 200102100, (706, 1125), "right", visible=True),
            *dust_actors,
        ],
        "steps": [
            {"dir": "riley", "facing": "right", "sync": False},
            {"dir": "amelia", "facing": "up", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            # Pre-dialogue (663.5..675.4s): bartender walks east from (515, 515) to (669, 541) & faces down; camera pans south; Amelia glances right at 667.4..667.9s then up!
            {
                "parallel": [
                    {"wait": 12},
                    {"move": "bartender", "to_pos": (669, 541), "speed": 30},
                    {"wait": 54},
                    {"dir": "bartender", "facing": "down"},
                    {"wait": 20},
                    {"camera": {"to_pos": (552, 878), "speed": 16}},
                ]
            },
            {"wait": 36},
            {"dir": "amelia", "facing": "right", "sync": True},
            {"wait": 30},
            {"dir": "amelia", "facing": "up", "sync": True},
            {"wait": 36},
            {
                "parallel": [
                    {"move": "amelia", "to_pos": (437, 810), "speed": 26},
                    {"wait": 35},
                    {"move": "ozetta", "to_pos": (552, 808), "speed": 26},
                    {"wait": 35},
                    {"move": "shera", "to_pos": (495, 901), "speed": 26},
                    {"wait": 112},
                    {"dir": "riley", "facing": "down"},
                ]
            },
            {"dir": "amelia", "facing": "up", "sync": False},
            {"dir": "ozetta", "facing": "up", "sync": True},
            {"wait": 4},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 14},
            # d3 (685.1s): Bartender turns right & exits east behind the bar
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 12},
                    {"move": "bartender", "to_pos": (895, 541), "speed": 22},
                ]
            },
            {"hide": "bartender", "sync": True},
            {"wait": 10},
            # d4 (690.1..695.6s): Riley glances right briefly (690..692s), then back down
            {
                "parallel": [
                    {"dir": "riley", "facing": "right"},
                    _say(dmap, "210004"),
                    {"wait": 120},
                    {"dir": "riley", "facing": "down"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210005"),
            # Gap d5->d6 (701.9..703.2s): 30fps (!) emote over Ozetta
            {"wait": 16},
            {"emote": "ozetta", "kind": "exclamation", "frames": 75, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            _say(dmap, "210006"),
            {"wait": 10},
            # g6->7..d7 (708.1..713.9s): Riley turns right during d7, then down at d8
            {"dir": "riley", "facing": "right", "sync": True},
            {"wait": 6},
            _say(dmap, "210007"),
            {"wait": 8},
            {"dir": "riley", "facing": "down", "sync": True},
            {"wait": 6},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            # Gap d10->d11 (728.6..730.5s): 30fps silence (...) emote over Riley
            {"wait": 18},
            {"emote": "riley", "kind": "silence", "frames": 110, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 16},
            _say(dmap, "210015"),
            {"wait": 16},
            _say(dmap, "210016"),
            {"wait": 16},
            _say(dmap, "210017"),
            {"wait": 16},
            _say(dmap, "210018"),
            # Gap d18->d19 (776.2..778.5s): 30fps (!) emote over Ozetta; Ozetta steps up to bar (610, 659) & Riley turns right!
            {"wait": 12},
            {"emote": "ozetta", "kind": "exclamation", "frames": 75, "offset_x": 0, "offset_y": -10},
            {"move": "ozetta", "to_pos": (610, 659), "speed": 28},
            {"dir": "ozetta", "facing": "up", "sync": False},
            {"dir": "riley", "facing": "right", "sync": True},
            _say(dmap, "210019"),
            {"wait": 16},
            _say(dmap, "210020"),
            {"wait": 14},
            # d21 (789.2..795.3s): Ozetta glances left (790.1s) then turns down (790.9s)
            {
                "parallel": [
                    _say(dmap, "210021"),
                    {"wait": 50},
                    {"dir": "ozetta", "facing": "left"},
                    {"wait": 45},
                    {"dir": "ozetta", "facing": "down"},
                ]
            },
            # Gap d21->d22 (795.3..796.4s): Riley turns back down at ~795.8s!
            {"wait": 16},
            {"dir": "riley", "facing": "down", "sync": True},
            {"wait": 8},
            # d22 (796.4..802.5s): Amelia turns right (~798.5s) looking at Shera
            {
                "parallel": [
                    _say(dmap, "210022"),
                    {"wait": 120},
                    {"dir": "amelia", "facing": "right"},
                ]
            },
            # Gap d22->d23 (802.5..803.9s): Shera steps forward to (495, 781); Amelia turns back up (d23..d25); Ozetta turns left!
            {"move": "shera", "to_pos": (495, 781), "speed": 26},
            {"dir": "shera", "facing": "up", "sync": False},
            {"dir": "amelia", "facing": "up", "sync": False},
            {"dir": "ozetta", "facing": "left", "sync": True},
            _say(dmap, "210023"),
            {"wait": 14},
            _say(dmap, "210024"),
            {"wait": 16},
            # d25..d26 (812.6..820.9s): Amelia turns right (~813.1s) during d25..d27
            {
                "parallel": [
                    _say(dmap, "210025"),
                    {"wait": 30},
                    {"dir": "amelia", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210026"),
            {"wait": 14},
            # d27 (822.4..827.5s): Ozetta walks back down to (552, 808) & faces LEFT through d27..early d28!
            {
                "parallel": [
                    _say(dmap, "210027"),
                    {"move": "ozetta", "to_pos": (552, 808), "speed": 24},
                    {"wait": 60},
                    {"dir": "ozetta", "facing": "left"},
                ]
            },
            {"wait": 14},
            # d28 (828.9..833.3s): Ozetta & Amelia turn UP ~0.4s into d28; 30fps thumbs-up emote over Riley (830.0..831.2s)
            {
                "parallel": [
                    _say(dmap, "210028"),
                    {"wait": 24},
                    {"dir": "ozetta", "facing": "up"},
                    {"dir": "amelia", "facing": "up"},
                    {"wait": 21},
                    {"emote": "riley", "kind": "thumbs", "frames": 70, "offset_x": 0, "offset_y": -10},
                ]
            },
            # Gap d28->d29 (833.3..840.8s): Riley dashes right; Amelia turns right ~0.8s, Ozetta/Shera ~1.2s!
            {
                "parallel": [
                    {"move": "riley", "to_pos": (895, 649), "speed": 48},
                    {"wait": 45},
                    {"dir": "amelia", "facing": "right"},
                    {"wait": 25},
                    {"dir": "ozetta", "facing": "right"},
                    {"dir": "shera", "facing": "right"},
                ]
            },
            {"hide": "riley", "sync": True},
            *dust_steps,
            {"show": "riley_bag", "sync": False},
            {"move": "riley_bag", "to_pos": (640, 649), "speed": 36},
            {"move": "riley_bag", "to_pos": (640, 748), "speed": 32},
            {"dir": "riley_bag", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210029"),
            {"wait": 16},
            {"letterbox": False},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 397700302 — 동굴 최심부 [sm05 dark_cave_chamber, BGM 400309 -> 400304]
# ---------------------------------------------------------------------------

def build_scene_397700302_spec(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    gem_actors = []
    glint = []
    for i in range(GEM_FRAMES):
        row, col = divmod(i, GEM_COLUMNS)
        name = f"gem{i}"
        pose = _pose(name, 200010 + i, 30001, GEM_POS, visible=False, layer=3)
        pose.update(image_x=col * 58, image_y=row * 58)
        gem_actors.append(pose)
        glint.extend([{"show": name}, {"wait": GEM_HOLD}, {"hide": name}])
    # The whole sprite rises by 19 px on the JP 406 px wide view twice.
    # Keep Riley looking at the gem without playing a walking cycle.
    hops = []
    for pause in (23, 32):
        hops.extend([
            {"wait": pause},
            {"move": "riley", "to_pos": (404, 747), "speed": 100, "animate": False, "face_dir": False},
            {"wait": 8},
            {"move": "riley", "to_pos": (404, 777), "speed": 100, "animate": False, "face_dir": False},
        ])
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 15),
        "start_dir": "up",
        "camera": {"pos": (552, 847)},  # pans north to (552, 790) at g3->4 (873.1s)
        "bgm": "la309_dungeon_volcano1.acb",  # 400309 -> 400304 at 877s
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_GEM}],
        "extra_files": {FN_GEM: assets[FN_GEM]},
        "actors": [
            _npc("riley", 200001, 100011400, (404, 777), "up"),
            _npc("shera", 200002, 100003200, (464, 690), "down"),
            _npc("ozetta", 200003, 100011300, (585, 689), "left"),
            _npc("amelia", 200004, 100003300, (555, 807), "left"),
            _npc("soldier", 200005, 200100140, (494, 120), "down"),
            _npc("bandit0", 200006, 200102700, (404, 100), "down"),
            _npc("bandit1", 200007, 200102710, (585, 100), "down"),
            *gem_actors,
        ],
        "steps": [
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            # JP d2 ends at 863.19. Riley turns at 864.2, the gem shines
            # at 865.34..866.04 and he bounces twice during d3 (866.91).
            {"wait": 61},
            {"dir": "riley", "facing": "right"},
            {"wait": 68},
            *glint,
            {"wait": 52},
            {"parallel": [_say(dmap, "210003"), *hops]},
            {"bgm_fadeout": 60},
            {"wait": 24},
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 790), "speed": 14}},
                    {"dir": "shera", "facing": "up"},
                    {"dir": "amelia", "facing": "up"},
                    {"move": "ozetta", "to_pos": (585, 662), "speed": 18},
                ]
            },
            {"dir": "ozetta", "facing": "up", "sync": True},
            {"bgm": "la304_dungeon_tower1.acb", "fade": 0},
            {
                "parallel": [
                    {"move": "soldier", "to_pos": (494, 452), "speed": 26},
                    {"wait": 16},
                    {"move": "bandit0", "to_pos": (404, 392), "speed": 26},
                    {"move": "bandit1", "to_pos": (585, 392), "speed": 26},
                ]
            },
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            {"wait": 12},
            {"move": "bandit1", "to_pos": (585, 456), "speed": 18},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 14},
            {
                "parallel": [
                    _say(dmap, "210009"),
                    {"move": "amelia", "to_pos": (494, 662), "speed": 22},
                ]
            },
            {"dir": "amelia", "facing": "up", "sync": True},
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            _say(dmap, "210011"),
            {"wait": 12},
            {"move": "bandit0", "to_pos": (404, 456), "speed": 18},
            _say(dmap, "210012"),
            {"wait": 12},
            {"move": "riley", "to_pos": (404, 632), "speed": 22},
            {"dir": "riley", "facing": "up", "sync": True},
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 16},
            {"letterbox": False},
            {"wait": 14},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 7. Scene 397700303 — 막힌 길 [sm05 -> sm06 volcanic_lava_cavern, BGM 400104 -> 400307]
# ---------------------------------------------------------------------------

def build_scene_397700303_doc(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 30001, "name": FN_B0DN},
        {"id": 30002, "name": FN_B1DN},
        {"id": 30003, "name": FN_SKNL},
        {"id": 30004, "name": FN_SDN},
    ]

    # Part 1: sm05 dark_cave_chamber (d1..d6, BGM 400104)
    part1_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "up",
        "camera": {"pos": (552, 790)},
        "bgm": "la104_event_wrongness.acb",  # 400104
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _pose("b0_down", 200001, 30001, (407, 335), visible=True, revers=1),
            _pose("b1_down", 200002, 30002, (580, 365), visible=True, revers=0),
            _pose("sold_kneel", 200003, 30003, (494, 454), visible=True),
            _pose("sold_down", 200004, 30004, (494, 454), visible=False),
            _npc("riley", 200005, 100011400, (407, 632), "up"),
            _npc("amelia", 200006, 100003300, (494, 632), "up"),
            _npc("shera", 200007, 100003200, (467, 695), "up"),
            _npc("ozetta", 200008, 100011300, (582, 720), "up"),
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 20},
            {"swap_pose": ("sold_kneel", "sold_down")},
            {"wait": 20},
            {"camera": {"to_pos": (552, 906), "speed": 14}},
            {"dir": "riley", "facing": "right", "sync": True},
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            # Distant cave-in EXPLOSION SE + screen shake (961.9..962.6s)
            {"wait": 30},
            {"se": 700},  # se_seiken3_common_explosion, JP 962.18s
            {"shake": {"power": 5, "speed": 4, "duration": 2}},
            {"dir": "riley", "facing": "up", "sync": True},
            # JP 961.85–962.55 s. Without a stop the shake survives until
            # the map cut. Keep the original 60-frame gap before line 5.
            {"wait": 42},
            {"shake": "stop"},
            {"wait": 18},
            _say(dmap, "210005"),
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 14},
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "riley", "to_pos": (407, 360), "speed": 26},
                    {"move": "amelia", "to_pos": (494, 380), "speed": 26},
                    {"move": "shera", "to_pos": (467, 430), "speed": 26},
                    {"move": "ozetta", "to_pos": (582, 450), "speed": 26},
                    {"wait": 45},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 30},
                ]
            },
            {"raw_cmd": {"op": "move_map", "map_id": 6, "x": 10, "y": 14, "dir": 1, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm06 volcanic_lava_cavern (d7..d18, BGM 400307)
    part2_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (10, 14),
        "start_dir": "up",
        "camera": {"pos": (552, 741)},  # pans south to (552, 869) at 1004.5..1005.5s
        "bgm": "la307_dungeon_castle1.acb",  # 400307
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("riley", 200001, 100011400, (407, 740), "up"),
            _npc("amelia", 200002, 100003300, (552, 780), "up"),
            _npc("shera", 200003, 100003200, (495, 840), "up"),
            _npc("ozetta", 200004, 100011300, (582, 900), "up"),
        ],
        "steps": [
            {
                "parallel": [
                    {"move": "riley", "to_pos": (407, 463), "speed": 28},
                    {"move": "amelia", "to_pos": (552, 523), "speed": 28},
                    {"move": "shera", "to_pos": (495, 586), "speed": 28},
                    {"move": "ozetta", "to_pos": (582, 643), "speed": 28},
                ]
            },
            {"wait": 12},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            # Gap d8->d9 (988.2..992.3s): 30fps silence (...) emote over Shera; Riley turns down ~0.5s INTO d9
            {"wait": 24},
            {"emote": "shera", "kind": "silence", "frames": 115, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            {
                "parallel": [
                    _say(dmap, "210009"),
                    {"wait": 32},
                    {"dir": "riley", "facing": "down"},
                    {"dir": "amelia", "facing": "down"},
                ]
            },
            {"wait": 14},
            # d10 (998.0s): Riley turns right toward Amelia; Amelia turns down ready to search
            {"dir": "riley", "facing": "right", "sync": False},
            {"dir": "amelia", "facing": "down", "sync": True},
            _say(dmap, "210010"),
            # Gap d10->d11 (1001.7..1005.0s): Amelia heads south first; Riley turns down at ~1003.2s; Shera/Ozetta turn down at ~1003.5s!
            {
                "parallel": [
                    {"move": "amelia", "to_pos": (552, 818), "speed": 22},
                    {"wait": 20},
                    {"move": "ozetta", "to_pos": (610, 638), "speed": 14},
                    {"wait": 55},
                    {"dir": "riley", "facing": "down"},
                    {"wait": 25},
                    {"dir": "shera", "facing": "down"},
                    {"dir": "ozetta", "facing": "down"},
                ]
            },
            # Smooth pan crossing gap->d11 boundary (starts ~0.7s before d11, finishes right as d11 opens!)
            {
                "parallel": [
                    {"camera": {"to_pos": (552, 869), "speed": 20}},
                    {"wait": 42},
                    _say(dmap, "210011"),
                    {"wait": 45},
                    {"dir": "shera", "facing": "up"},
                    {"dir": "ozetta", "facing": "up"},
                ]
            },
            {"wait": 12},
            # d12 (1008.2..1012.5s): Riley walks south past Shera/Ozetta to (407, 638); Shera & Ozetta turn down ~0.6s into d12!
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"move": "riley", "to_pos": (407, 638), "speed": 22},
                    {"wait": 34},
                    {"dir": "shera", "facing": "down"},
                    {"dir": "ozetta", "facing": "down"},
                ]
            },
            {"dir": "riley", "facing": "down", "sync": True},
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 16},
            _say(dmap, "210015"),
            {"wait": 16},
            _say(dmap, "210016"),
            {"wait": 14},
            # d17 (1030.3..1034.4s): Riley walks further south to (407, 818) right beside Amelia!
            {
                "parallel": [
                    _say(dmap, "210017"),
                    {"wait": 20},
                    {"move": "riley", "to_pos": (407, 818), "speed": 22},
                ]
            },
            {"dir": "riley", "facing": "right", "sync": False},
            {"dir": "amelia", "facing": "down", "sync": True},
            {"wait": 18},
            _say(dmap, "210018"),
            {"wait": 8},
            {"letterbox": False},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }

    _, txt1, tel_bytes, doc1 = ebc.compile_scene_spec(part1_spec)
    _, txt2, _, doc2 = ebc.compile_scene_spec(part2_spec)

    m5 = next(m for m in doc1["maps"] if m["map_id"] == 5)
    m5["events"][0]["pages"][0]["script"] = [c for c in m5["events"][0]["pages"][0]["script"] if c["op"] != "end_scene"]
    m6 = next(m for m in doc2["maps"] if m["map_id"] == 6)

    merged_maps = [m5 if m["map_id"] == 5 else (m6 if m["map_id"] == 6 else m) for m in doc1["maps"]]
    all_lines = (
        [ln for ln in txt1.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt2.decode("utf-8").split("\r\n") if ln]
    )
    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": 5,
        "start_x": 10,
        "start_y": 14,
        "start_dir": ebc.DIR_UP,
        "extra_resources": extra_res,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
        "extra_files": {
            FN_B0DN: assets[FN_B0DN],
            FN_B1DN: assets[FN_B1DN],
            FN_SKNL: assets[FN_SKNL],
            FN_SDN: assets[FN_SDN],
        },
    }


# ---------------------------------------------------------------------------
# 8. Scene 397700401 — 희미한 위화감 [sm07 forest_crossroads_clearing, BGM 400308]
# ---------------------------------------------------------------------------

def build_scene_397700401_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (14, 14),
        "start_dir": "right",
        "camera": {"pos": (783, 822)},
        "bgm": "la308_dungeon_way1.acb",  # 400308
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("fohlen", 200001, 100004500, (400, 492), "right", size=(80, 80)),
            _npc("ilias", 200002, 100004600, (350, 533), "right"),
            _npc("camille", 200003, 100004700, (380, 681), "right"),
            _npc("amelia", 200004, 100003300, (320, 621), "right"),
        ],
        "steps": [
            # Pre-dialogue (1044.5..1047.6s): Party enters clearing from west
            {
                "parallel": [
                    {"move": "fohlen", "to_pos": (811, 492), "speed": 22},
                    {"wait": 18},
                    {"move": "camille", "to_pos": (811, 681), "speed": 24},
                    {"move": "ilias", "to_pos": (668, 533), "speed": 20},
                    {"wait": 18},
                    {"move": "amelia", "to_pos": (638, 621), "speed": 20},
                ]
            },
            {"dir": "fohlen", "facing": "left", "sync": False},
            {"dir": "camille", "facing": "up", "sync": False},
            {"dir": "ilias", "facing": "right", "sync": False},
            {"dir": "amelia", "facing": "right", "sync": True},
            {"wait": 10},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 14},
            # d3..d7 (1057.9..1080.3s): Camille turns left & Ilias turns down listening to Amelia
            {"dir": "camille", "facing": "left", "sync": False},
            {"dir": "ilias", "facing": "down", "sync": True},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 16},
            {"dir": "fohlen", "facing": "down", "sync": False},
            {"dir": "camille", "facing": "up", "sync": True},
            _say(dmap, "210007"),
            {"wait": 20},
            {"dir": "fohlen", "facing": "left", "sync": False},
            {"dir": "ilias", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 14},
            # d10..d11 (1091.7..1103.5s): Camille turns left & Ilias turns down looking at Amelia
            {"dir": "camille", "facing": "left", "sync": False},
            {"dir": "ilias", "facing": "down", "sync": True},
            _say(dmap, "210010"),
            {"wait": 16},
            _say(dmap, "210011"),
            # Gap d11->d12 (1103..1106.9s): Amelia walks east; Ilias turns right at ~1103.8s, Camille & Fohlen turn right ~1105s!
            {
                "parallel": [
                    {"move": "amelia", "to_pos": (1150, 621), "speed": 26},
                    {"wait": 45},
                    {"dir": "ilias", "facing": "right"},
                    {"wait": 60},
                    {"dir": "camille", "facing": "right"},
                    {"dir": "fohlen", "facing": "right"},
                ]
            },
            {"hide": "amelia", "sync": True},
            {"wait": 8},
            _say(dmap, "210012"),
            # Gap d12->d13 (1110.7..1114.2s): Camille chases east offscreen; Fohlen turns left ~0.5s INTO d13!
            {"move": "camille", "to_pos": (1150, 681), "speed": 32},
            {"hide": "camille", "sync": True},
            {"wait": 24},
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 32},
                    {"dir": "fohlen", "facing": "left"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 16},
            _say(dmap, "210015"),
            {"wait": 14},
            {"letterbox": False},
            # Post d15 (1125.1..1127.8s): Ilias & Fohlen depart east at measured pace
            {"wait": 20},
            {
                "parallel": [
                    {"move": "fohlen", "to_pos": (1150, 492), "speed": 20},
                    {"move": "ilias", "to_pos": (1150, 533), "speed": 18},
                ]
            },
            {"hide": "fohlen", "sync": False},
            {"hide": "ilias", "sync": True},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 9. Scene 397700402 — 습격당했을 마을 [sm08 attacked_village_square, BGM 400201 -> 400304]
# ---------------------------------------------------------------------------

def build_scene_397700402_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (12, 14),
        "start_dir": "right",
        "camera": {"pos": (703, 793)},
        "bgm": "la201_town_village.acb",  # 400201 -> 400304 at 1150s
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("fohlen", 200001, 100004500, (345, 560), "right", size=(80, 80)),
            _npc("ilias", 200002, 100004600, (205, 535), "right"),
            _npc("camille", 200003, 100004700, (250, 635), "right"),
            _npc("amelia", 200004, 100003300, (192, 635), "right"),
            _npc("sold_lo", 200005, 200100140, (1080, 581), "left"),
            _npc("sold_hi", 200006, 200100140, (1080, 515), "left"),
        ],
        "steps": [
            # 1130.1..1133.4s: Fohlen leads. Camille enters below, then Ilias
            # above her, then Amelia. Keep the two walking lanes apart from entry.
            {
                "parallel": [
                    {"move": "fohlen", "to_pos": (593, 560), "speed": 16},
                    {"move": "ilias", "to_pos": (500, 535), "speed": 16},
                    {"move": "camille", "to_pos": (558, 635), "speed": 16},
                    {"wait": 18},
                    {"move": "amelia", "to_pos": (443, 635), "speed": 16},
                ]
            },
            {
                "parallel": [
                    {"move": "fohlen", "to_pos": (593, 523), "speed": 18},
                    {"move": "ilias", "to_pos": (500, 517), "speed": 24},
                    {"dir": "camille", "facing": "down"},
                    {"wait": 24},
                    {"dir": "camille", "facing": "right"},
                    {"dir": "fohlen", "facing": "down"},
                ]
            },
            {"dir": "ilias", "facing": "right", "sync": False},
            {"dir": "amelia", "facing": "right", "sync": True},
            {"wait": 10},
            {"letterbox": True},
            {"wait": 8},
            # d1 (1134.7..1136.9s): Fohlen turns left & Camille turns up ~0.6s into d1!
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 36},
                    {"dir": "fohlen", "facing": "left"},
                    {"dir": "camille", "facing": "up"},
                ]
            },
            {"wait": 14},
            # d2..d3 (1137.8..1147.0s): Ilias & Fohlen turn down ~0.7s INTO d2!
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 42},
                    {"dir": "ilias", "facing": "down"},
                    {"dir": "fohlen", "facing": "down"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210003"),
            # Gap d3->d4 (1144.7..1147.5s): Lower soldier enters from east; Fohlen, Ilias, Camille ALL turn right at d4!
            {"bgm_fadeout": 60},
            {"move": "sold_lo", "to_pos": (826, 581), "speed": 26},
            {"dir": "sold_lo", "facing": "left", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 24},
                    {"dir": "fohlen", "facing": "right"},
                    {"dir": "ilias", "facing": "right"},
                    {"dir": "camille", "facing": "right"},
                ]
            },
            # Gap d4->d5 (1149.4..1151.3s): Upper soldier enters from east; Camille steps right; BGM 400304!
            {"bgm": "la304_dungeon_tower1.acb", "fade": 0},
            {
                "parallel": [
                    {"move": "sold_hi", "to_pos": (848, 515), "speed": 28},
                    {"move": "camille", "to_pos": (586, 635), "speed": 18},
                ]
            },
            {"dir": "sold_hi", "facing": "left", "sync": False},
            {"dir": "camille", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210005"),
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            _say(dmap, "210011"),
            {"wait": 16},
            _say(dmap, "210012"),
            {"wait": 16},
            {"letterbox": False},
            {"wait": 16},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 10. Scene 397700403 — 시엘라 구출로 [sm08 attacked_village_square, EN video, BGM 400315]
# ---------------------------------------------------------------------------

def build_scene_397700403_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_297701_CPK,
        "start_tile": (11, 14),
        "start_dir": "right",
        "camera": {"pos": (670, 805)},  # pans west to (552, 805) at g2->3 (EN 1393.5..1394.7s)
        "bgm": "la315_dungeon_mountains1.acb",  # 400315
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("fohlen", 200001, 100004500, (593, 525), "right", size=(80, 80)),
            _npc("ilias", 200002, 100004600, (498, 521), "right"),
            _npc("camille", 200003, 100004700, (586, 636), "right"),
            _npc("amelia", 200004, 100003300, (438, 636), "right"),
            _npc("sold_hi", 200005, 200100140, (848, 515), "left"),
            _npc("sold_lo", 200006, 200100140, (828, 584), "left"),
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            # Gap d2->d3 (EN 1390.9..1396.1s): Both soldiers flee east, camera pans left ~0.6s into flee (670 -> 552); Camille turns UP!
            {
                "parallel": [
                    {"move": "sold_hi", "to_pos": (1100, 515), "speed": 34},
                    {"move": "sold_lo", "to_pos": (1100, 584), "speed": 34},
                    {"wait": 42},
                    {"camera": {"to_pos": (552, 805), "speed": 14}},
                ]
            },
            {"hide": "sold_hi", "sync": False},
            {"hide": "sold_lo", "sync": True},
            {"wait": 12},
            {"dir": "camille", "facing": "up", "sync": True},
            # d3 (1396.1..1404.5s): Fohlen & Ilias turn down shortly into d3 (~1397.4s); Amelia stays right
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 60},
                    {"dir": "fohlen", "facing": "down"},
                    {"dir": "ilias", "facing": "down"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210004"),
            {"wait": 24},
            # g4->5..d6 (1414.8..1424.9s): Amelia turns up (~1414.8s); Fohlen & Camille turn left ~0.9s INTO d5!
            {"dir": "amelia", "facing": "up", "sync": True},
            {"wait": 6},
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 55},
                    {"dir": "fohlen", "facing": "left"},
                    {"dir": "camille", "facing": "left"},
                ]
            },
            {"wait": 16},
            # d6 (1421.7..1424.9s): Camille turns back up near end of d6 (~1422.5s) and stays up through d7..d9!
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 45},
                    {"dir": "camille", "facing": "up"},
                ]
            },
            {"wait": 14},
            # d7..d9 (1426.4..1441.3s): Ilias & Amelia stay down/up for ~1.9s into d7 then turn right!
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 115},
                    {"dir": "ilias", "facing": "right"},
                    {"dir": "amelia", "facing": "right"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 10},
            {"letterbox": False},
            # Post d9 (EN 1441.3..1446.5s): beat until 1442.6s -> Fohlen gallops completely offscreen west (x=40, speed=56), Ilias sidesteps right (556, 521) & turns left; Amelia right->up (1442.7s)->left (1443.3s)!
            {"wait": 36},
            {
                "parallel": [
                    {"move": "fohlen", "to_pos": (40, 525), "speed": 56},
                    {"move": "ilias", "to_pos": (556, 521), "speed": 22},
                    {"dir": "camille", "facing": "left"},
                    {"wait": 24},
                    {"dir": "amelia", "facing": "up"},
                    {"wait": 10},
                    {"dir": "ilias", "facing": "left"},
                    {"wait": 24},
                    {"dir": "amelia", "facing": "left"},
                ]
            },
            {"hide": "fohlen", "sync": True},
            {"wait": 100},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Roundtrip + TOC Sort + Zero-JP + Gate 1 Verifier
# ---------------------------------------------------------------------------

def verify_cpk_roundtrip(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
) -> dict[str, Any]:
    ebc.fix_cpk_toc_sort(cpk_path)
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 / TOC-ITOC bijection check failed: {cpk_path}")
    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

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

    if not (scene_links.check(stem, doc) or has_end_scene):
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    raw_teller = files[f"{stem}_event_teller.txt"].decode("utf-8")
    if JP_CHAR_RE.search(raw_text) or JP_CHAR_RE.search(raw_teller):
        raise RuntimeError(f"{cpk_path.name}: Japanese character leaked into event_text/event_teller!")

    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    trans_flags, trans_checked = gate1._check_scene_transitions(doc)
    if trans_flags:
        raise RuntimeError(f"{cpk_path.name}: {len(trans_flags)} Gate 1 transition flag(s): {trans_flags}")

    return {
        "cpk": cpk_path.name,
        "size": cpk_path.stat().st_size,
        "files": sorted(files),
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "sorted_1": True,
        "transition_flags": len(trans_flags),
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    ap.add_argument("--only", nargs="*", default=None, help="Optional scene stem(s) to rebuild")
    args = ap.parse_args()

    scenes_by_id = load_part_a_dialogues()
    assets = build_part_a_assets()
    sub_297701 = ebc.load_submaps_from_map_cpk(MAP_297701_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("397700101", build_scene_397700101_spec(scenes_by_id["397700101"], assets), TEMPLATE_6FILE, [FN_JAKE, FN_RILEY, FN_POUCH], [0]),
        ("397700102", build_scene_397700102_spec(scenes_by_id["397700102"], assets), TEMPLATE_5FILE, [FN_JAKE, FN_TITLE], [1]),
        ("397700202", build_scene_397700202_spec(scenes_by_id["397700202"], assets), TEMPLATE_5FILE, [FN_SHINE, FN_SHKNF], [2]),
        ("397700203", build_scene_397700203_spec(scenes_by_id["397700203"], assets), TEMPLATE_5FILE, [FN_AHOOD, FN_ACLK], [3]),
        ("397700301", build_scene_397700301_spec(scenes_by_id["397700301"], assets), TEMPLATE_6FILE, [FN_RILEY, FN_ATAV, FN_DUST], [4]),
        ("397700302", build_scene_397700302_spec(scenes_by_id["397700302"], assets), TEMPLATE_4FILE, [FN_GEM], [5]),
        ("397700303", build_scene_397700303_doc(scenes_by_id["397700303"], assets), TEMPLATE_7FILE, [FN_B0DN, FN_B1DN, FN_SKNL, FN_SDN], [5, 6]),
        ("397700401", build_scene_397700401_spec(scenes_by_id["397700401"]), TEMPLATE_3FILE, [], [7]),
        ("397700402", build_scene_397700402_spec(scenes_by_id["397700402"]), TEMPLATE_3FILE, [], [8]),
        ("397700403", build_scene_397700403_spec(scenes_by_id["397700403"]), TEMPLATE_3FILE, [], [8]),
    ]

    only_set = set(args.only) if args.only else None
    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, active_mids in jobs:
        if only_set is not None and stem not in only_set:
            continue
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, sub_297701, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 10 AREA-770 CUSTOM-A CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 Gate-1 flags).")


if __name__ == "__main__":
    main()
