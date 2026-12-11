#!/usr/bin/env python3
"""Pilot 3x3 2K grid generator & slicer for 9 main/home/world/vortex icons.

Uses dual-reference visual size locking:
  - grid01_jp.png    : exact JP artwork & typography style reference
  - grid01_guide.png : exact Korean text placement & compact height guide

CLI:
  python -I -X utf8 tools/pilot_main_icons_3x3.py --prepare
  python -I -X utf8 tools/pilot_main_icons_3x3.py --slice <ai_output_image>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "build/out/button_sprites/catalog.json"
LABELS_DIR = ROOT / "translations/ui-ko/sprites/labels"
CUSTOM_DIR = ROOT / "translations/ui-ko/sprites/custom"
MANIFEST_PATH = ROOT / "translations/ui-ko/sprites/labels_manifest.json"
WORK_DIR = ROOT / "build/out/button_sprites/pilot_main9"
META_PATH = WORK_DIR / "grid01_meta.json"
JP_GRID_PATH = WORK_DIR / "grid01_jp.png"
GUIDE_GRID_PATH = WORK_DIR / "grid01_guide.png"
SLICED_DIR = WORK_DIR / "sliced"
PAIRS_DIR = WORK_DIR / "pairs"
PAIRS_COMPARE_PATH = WORK_DIR / "pairs_compare.png"
COMPARE_PATH = WORK_DIR / "pilot_compare_3way.png"

CANVAS_SIZE = 2048
COLS = 3
ROWS = 3
BG_RGB = (34, 38, 46)
GRID_RGB = (72, 80, 96)
MAX_FIT = 560

# (name, bands: list of (ko_text, y0_frac, y1_frac, align))
PILOT_ITEMS: list[tuple[str, list[tuple[str, float, float, str]]]] = [
    ("home_icon1.png", [("홈", 0.68, 0.86, "center")]),
    ("worldchoice_icon_1.png", [("월드 선택", 0.68, 0.86, "center")]),
    ("sp_dungeon_icon1.png", [("틈새", 0.68, 0.86, "center")]),
    ("worldmap_icon1.png", [("월드", 0.68, 0.86, "center")]),
    ("townmenu_icon1.png", [("마을 메뉴", 0.68, 0.86, "center")]),
    ("another_icon1.png", [("이계", 0.68, 0.86, "center")]),
    ("home_spdungeon3.png", [("이벤트", 0.03, 0.15, "left"), ("차원의 틈새", 0.73, 0.87, "center")]),
    ("mypage_world3.png", [("스토리", 0.03, 0.15, "left"), ("월드", 0.74, 0.87, "center")]),
    ("mypage_darkvisions1.png", [("랭킹전", 0.03, 0.15, "center"), ("다크\n비전즈", 0.61, 0.87, "center")]),
]


def _pick_font_path() -> str | None:
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        Path(local_app) / "Microsoft/Windows/Fonts/GmarketSansTTFBold.ttf" if local_app else None,
        Path(r"C:\Windows\Fonts\malgunbd.ttf"),
        Path(r"C:\Windows\Fonts\gulim.ttc"),
    ]
    for p in candidates:
        if p and p.is_file():
            return str(p)
    return None


def _fit_font(draw: ImageDraw.ImageDraw, font_path: str | None, text: str, max_w: int, target_h: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if not font_path:
        return ImageFont.load_default()
    lines = text.split("\n")
    per_line_h = max(10, int(target_h / max(1, len(lines))))
    size = max(10, per_line_h)
    while size > 8:
        font = ImageFont.truetype(font_path, size=size)
        bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=2, align="center")
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if tw <= max_w and th <= target_h:
            return font
        size -= 2
    return ImageFont.truetype(font_path, size=8)


def _cell_bounds(idx: int) -> tuple[int, int, int, int]:
    r, c = divmod(idx, COLS)
    x0 = round(c * CANVAS_SIZE / COLS)
    x1 = round((c + 1) * CANVAS_SIZE / COLS)
    y0 = round(r * CANVAS_SIZE / ROWS)
    y1 = round((r + 1) * CANVAS_SIZE / ROWS)
    return x0, y0, x1 - x0, y1 - y0


def _load_catalog() -> dict[str, dict]:
    cat = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return {c["name"]: c for c in cat}


def cmd_prepare() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    cat_by_name = _load_catalog()
    font_path = _pick_font_path()

    jp_canvas = Image.new("RGBA", (CANVAS_SIZE, CANVAS_SIZE), (*BG_RGB, 255))
    guide_canvas = Image.new("RGBA", (CANVAS_SIZE, CANVAS_SIZE), (*BG_RGB, 255))
    guide_draw = ImageDraw.Draw(guide_canvas)

    cells_meta = []
    for idx, (name, bands) in enumerate(PILOT_ITEMS):
        c = cat_by_name.get(name)
        if not c or not c.get("jp_orig_path"):
            raise FileNotFoundError(f"jp_orig_path missing in catalog.json for {name}")
        jp_path = ROOT / c["jp_orig_path"]
        if not jp_path.is_file():
            raise FileNotFoundError(f"JP original not found: {jp_path}")

        orig_im = Image.open(jp_path).convert("RGBA")
        ow, oh = orig_im.size
        scale = min(MAX_FIT / ow, MAX_FIT / oh)
        nw, nh = max(1, int(round(ow * scale))), max(1, int(round(oh * scale)))
        up_im = orig_im.resize((nw, nh), Image.Resampling.LANCZOS)

        cx0, cy0, cw, ch = _cell_bounds(idx)
        px = cx0 + (cw - nw) // 2
        py = cy0 + (ch - nh) // 2

        jp_canvas.alpha_composite(up_im, (px, py))
        guide_canvas.alpha_composite(up_im, (px, py))

        for ko_text, yf0, yf1, align in bands:
            bx0 = px + int(round(nw * 0.04))
            bx1 = px + int(round(nw * 0.96))
            by0 = py + int(round(nh * yf0))
            by1 = py + int(round(nh * yf1))
            bw = bx1 - bx0
            bh = by1 - by0
            guide_draw.rectangle([bx0, by0, bx1, by1], fill=(16, 18, 24, 225))
            font = _fit_font(guide_draw, font_path, ko_text, max(12, int(bw * 0.88)), max(10, int(bh * 0.86)))
            tb = guide_draw.multiline_textbbox((0, 0), ko_text, font=font, spacing=2, align="center" if align == "center" else "left")
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            tx = (bx0 + 6) if align == "left" else (bx0 + (bw - tw) // 2)
            ty = by0 + (bh - th) // 2 - tb[1]
            guide_draw.multiline_text((tx, ty), ko_text, font=font, fill=(255, 255, 255, 255), spacing=2, align="center" if align == "center" else "left")

        cells_meta.append({
            "index": idx + 1,
            "name": name,
            "jp_orig_path": str(c["jp_orig_path"]),
            "orig_size": [ow, oh],
            "cell_box": [cx0, cy0, cw, ch],
            "paste_box": [px, py, nw, nh],
            "bands": [{"ko": t, "y0_frac": y0, "y1_frac": y1, "align": al} for t, y0, y1, al in bands],
        })

    for canvas in (jp_canvas, guide_canvas):
        d = ImageDraw.Draw(canvas)
        for col in range(1, COLS):
            x = round(col * CANVAS_SIZE / COLS)
            d.line([(x, 0), (x, CANVAS_SIZE)], fill=(*GRID_RGB, 255), width=2)
        for row in range(1, ROWS):
            y = round(row * CANVAS_SIZE / ROWS)
            d.line([(0, y), (CANVAS_SIZE, y)], fill=(*GRID_RGB, 255), width=2)

    jp_canvas.convert("RGB").save(JP_GRID_PATH)
    guide_canvas.convert("RGB").save(GUIDE_GRID_PATH)
    META_PATH.write_text(json.dumps({"canvas_size": CANVAS_SIZE, "cells": cells_meta}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared:\n  {JP_GRID_PATH}\n  {GUIDE_GRID_PATH}\n  {META_PATH}")


def _bright_ratio(jp_im: Image.Image, ko_im: Image.Image) -> float | None:
    if jp_im.size != ko_im.size:
        jp_im = jp_im.resize(ko_im.size, Image.Resampling.LANCZOS)
    diff = ImageChops.difference(jp_im.convert("RGB"), ko_im.convert("RGB")).convert("L")
    dbbox = diff.point(lambda v: 255 if v > 25 else 0).getbbox()
    if not dbbox:
        return None
    jc, kc = jp_im.crop(dbbox), ko_im.crop(dbbox)
    jbr = sum(1 for l, a in zip(jc.convert("L").getdata(), jc.getchannel("A").getdata()) if l > 180 and a > 128)
    kbr = sum(1 for l, a in zip(kc.convert("L").getdata(), kc.getchannel("A").getdata()) if l > 180 and a > 128)
    return (kbr / jbr) if jbr >= 20 else None


def cmd_slice(ai_output_path: Path) -> None:
    if not ai_output_path.is_file():
        raise FileNotFoundError(f"AI output image not found: {ai_output_path}")
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    SLICED_DIR.mkdir(parents=True, exist_ok=True)

    ai_im = Image.open(ai_output_path).convert("RGB")
    if ai_im.size != (CANVAS_SIZE, CANVAS_SIZE):
        ai_im = ai_im.resize((CANVAS_SIZE, CANVAS_SIZE), Image.Resampling.LANCZOS)

    ai_arr = np.array(ai_im)
    rows_qa = []
    for cell in meta["cells"]:
        name = cell["name"]
        jp_im = Image.open(ROOT / cell["jp_orig_path"]).convert("RGBA")
        ow, oh = tuple(cell["orig_size"])
        cx0, cy0, cw, ch = cell["cell_box"]
        px, py, nw, nh = cell["paste_box"]

        # Estimate actual slate bg RGB from 6px strips inside cell_box outside paste_box
        pad = 6
        samples = []
        if py - cy0 >= pad + 2:
            samples.append(ai_arr[cy0 + 2 : py - 2, cx0 + 2 : cx0 + cw - 2].reshape(-1, 3))
        if (cy0 + ch) - (py + nh) >= pad + 2:
            samples.append(ai_arr[py + nh + 2 : cy0 + ch - 2, cx0 + 2 : cx0 + cw - 2].reshape(-1, 3))
        if samples:
            bg_est = np.median(np.vstack(samples), axis=0).astype(np.float32)
        else:
            bg_est = np.array(BG_RGB, dtype=np.float32)

        cropped = ai_im.crop((px, py, px + nw, py + nh)).resize((ow, oh), Image.Resampling.LANCZOS).convert("RGBA")
        arr = np.array(cropped)
        jp_arr = np.array(jp_im)

        alpha = jp_arr[..., 3].copy()
        if jp_arr[int(oh * 0.68) :, :, 3].mean() < 220:
            y0 = int(oh * 0.62)
            dist = np.linalg.norm(arr[y0:, :, :3].astype(np.float32) - bg_est, axis=2)
            fg_a = np.clip((dist - 14.0) / (30.0 - 14.0) * 255.0, 0, 255).astype(np.uint8)
            alpha[y0:] = np.where(dist < 14.0, 0, np.maximum(alpha[y0:], fg_a))

        arr[..., 3] = alpha
        out_im = Image.fromarray(arr, "RGBA")

        out_path = SLICED_DIR / name
        out_im.save(out_path)

        old_path = LABELS_DIR / name
        old_im = Image.open(old_path).convert("RGBA") if old_path.is_file() else None
        old_br = _bright_ratio(jp_im, old_im) if old_im else None
        new_br = _bright_ratio(jp_im, out_im)
        rows_qa.append((name, ow, oh, old_br, new_br, jp_im, old_im, out_im))

    _print_qa_and_save_compare(rows_qa)


def _print_qa_and_save_compare(rows_qa: list, out_path: Path = COMPARE_PATH) -> None:
    print("\n=== 3-Way Bright-Text Ink Ratio & Gold-Frame Glyph Height ===")
    for name, ow, oh, old_br, new_br, _, _, out_im in rows_qa:
        old_s = f"{old_br:.2f}x" if old_br is not None else " n/a"
        new_s = f"{new_br:.2f}x" if new_br is not None else " n/a"
        gh_str = ""
        if ow == 104 and oh == 104:
            oarr = np.array(out_im)
            x0, x1 = (36, 68) if name == "home_icon1.png" else (10, 94)
            sub = oarr[68:96, x0:x1]
            mask = (sub[..., :3].min(axis=2) > 165) & (sub[..., 3] > 200)
            ys = np.where(mask.any(axis=1))[0]
            if len(ys):
                gy0, gy1 = int(ys.min() + 68), int(ys.max() + 68)
                gh_str = f" | glyph_y={gy0}..{gy1} (h={gy1 - gy0 + 1}px)"
        print(f"  {name:28s} ({ow}x{oh}) | OLD_AI={old_s} -> NEW_3x3={new_s}{gh_str}")

    row_h = 240
    col_w = 240
    label_w = 260
    sheet = Image.new("RGBA", (label_w + col_w * 3, 36 + row_h * len(rows_qa)), (32, 34, 42, 255))
    draw = ImageDraw.Draw(sheet)
    draw.text((10, 10), "ICON", fill=(255, 240, 160))
    draw.text((label_w + 10, 10), "JP_ORIG", fill=(180, 255, 180))
    draw.text((label_w + col_w + 10, 10), "OLD_AI_KO", fill=(255, 180, 180))
    draw.text((label_w + col_w * 2 + 10, 10), "NEW_3x3_PILOT_KO", fill=(180, 220, 255))

    for i, (name, ow, oh, old_br, new_br, jp_im, old_im, new_im) in enumerate(rows_qa):
        y0 = 36 + i * row_h
        draw.line([(0, y0), (sheet.width, y0)], fill=(70, 74, 86))
        old_s = f"{old_br:.2f}x" if old_br is not None else "n/a"
        new_s = f"{new_br:.2f}x" if new_br is not None else "n/a"
        draw.text((10, y0 + 20), f"{i + 1}. {name}\n{ow}x{oh}\nold={old_s} new={new_s}", fill=(230, 235, 245))
        for ci, im in enumerate((jp_im, old_im, new_im)):
            if im is None:
                continue
            sc = min(2.0, (col_w - 20) / im.width, (row_h - 20) / im.height)
            rim = im.resize((max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))), Image.Resampling.LANCZOS)
            sheet.alpha_composite(rim, (label_w + ci * col_w + (col_w - rim.width) // 2, y0 + (row_h - rim.height) // 2))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    print(f"\nSaved 3-way comparison: {out_path}")


GOLD6_ITEMS: list[tuple[str, str]] = [
    ("home_icon1.png", "홈"),
    ("worldchoice_icon_1.png", "월드 선택"),
    ("sp_dungeon_icon1.png", "틈새"),
    ("worldmap_icon1.png", "월드"),
    ("townmenu_icon1.png", "마을 메뉴"),
    ("another_icon1.png", "이계"),
]
GOLD6_W, GOLD6_H = 1800, 1200
GOLD6_JP_PATH = WORK_DIR / "gold6_jp.png"
GOLD6_GUIDE_PATH = WORK_DIR / "gold6_guide.png"
GOLD6_META_PATH = WORK_DIR / "gold6_meta.json"


def cmd_prepare_gold6() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    cat_by_name = _load_catalog()
    font_path = _pick_font_path()

    jp_canvas = Image.new("RGBA", (GOLD6_W, GOLD6_H), (*BG_RGB, 255))
    guide_canvas = Image.new("RGBA", (GOLD6_W, GOLD6_H), (*BG_RGB, 255))
    guide_draw = ImageDraw.Draw(guide_canvas)

    # One shared uniform font size for all 6 icons: ~100px tall (=20px native @5x), max width <= 468px
    max_w = int(round(520 * 0.90))
    target_h = 100
    shared_size = target_h
    if font_path:
        while shared_size > 20:
            f = ImageFont.truetype(font_path, size=shared_size)
            ok = True
            for _, ko in GOLD6_ITEMS:
                tb = guide_draw.textbbox((0, 0), ko, font=f)
                if (tb[2] - tb[0]) > max_w or (tb[3] - tb[1]) > target_h:
                    ok = False
                    break
            if ok:
                break
            shared_size -= 2
        shared_font = ImageFont.truetype(font_path, size=shared_size)
    else:
        shared_font = ImageFont.load_default()

    cells_meta = []
    for idx, (name, ko) in enumerate(GOLD6_ITEMS):
        c = cat_by_name[name]
        orig_im = Image.open(ROOT / c["jp_orig_path"]).convert("RGBA")
        ow, oh = orig_im.size
        nw, nh = 520, 520
        up_im = orig_im.resize((nw, nh), Image.Resampling.LANCZOS)

        r, col = divmod(idx, 3)
        cx0, cy0, cw, ch = col * 600, r * 600, 600, 600
        px, py = cx0 + 40, cy0 + 40

        jp_canvas.alpha_composite(up_im, (px, py))

        # Pure text-only guide on plain #22262E (NO artwork, NO dark box behind text)
        tb = guide_draw.textbbox((0, 0), ko, font=shared_font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        tx = px + (nw - tw) // 2 - tb[0]
        ty = py + 395 - th // 2 - tb[1]  # y=79 native center (y=69..88 -> 20px height)
        guide_draw.text((tx, ty), ko, font=shared_font, fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0, 255))

        cells_meta.append({
            "index": idx + 1,
            "name": name,
            "ko": ko,
            "jp_orig_path": str(c["jp_orig_path"]),
            "orig_size": [ow, oh],
            "cell_box": [cx0, cy0, cw, ch],
            "paste_box": [px, py, nw, nh],
        })

    for canvas in (jp_canvas, guide_canvas):
        d = ImageDraw.Draw(canvas)
        for col in (1, 2):
            d.line([(col * 600, 0), (col * 600, GOLD6_H)], fill=(*GRID_RGB, 255), width=2)
        d.line([(0, 600), (GOLD6_W, 600)], fill=(*GRID_RGB, 255), width=2)

    jp_canvas.convert("RGB").save(GOLD6_JP_PATH)
    guide_canvas.convert("RGB").save(GOLD6_GUIDE_PATH)
    GOLD6_META_PATH.write_text(json.dumps({"canvas_size": [GOLD6_W, GOLD6_H], "shared_font_size_5x": shared_size, "cells": cells_meta}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared gold6 (shared_font_size_5x={shared_size}):\n  {GOLD6_JP_PATH}\n  {GOLD6_GUIDE_PATH}\n  {GOLD6_META_PATH}")


def cmd_slice_gold6(ai_output_path: Path) -> None:
    if not ai_output_path.is_file():
        raise FileNotFoundError(f"AI output image not found: {ai_output_path}")
    meta = json.loads(GOLD6_META_PATH.read_text(encoding="utf-8"))
    SLICED_DIR.mkdir(parents=True, exist_ok=True)

    ai_im = Image.open(ai_output_path).convert("RGB")
    if ai_im.size != (GOLD6_W, GOLD6_H):
        ai_im = ai_im.resize((GOLD6_W, GOLD6_H), Image.Resampling.LANCZOS)
    ai_arr = np.array(ai_im)

    for cell in meta["cells"]:
        name = cell["name"]
        jp_im = Image.open(ROOT / cell["jp_orig_path"]).convert("RGBA")
        ow, oh = tuple(cell["orig_size"])
        cx0, cy0, cw, ch = cell["cell_box"]
        px, py, nw, nh = cell["paste_box"]

        samples = [
            ai_arr[cy0 + 2 : py - 2, cx0 + 2 : cx0 + cw - 2].reshape(-1, 3),
            ai_arr[py + nh + 2 : cy0 + ch - 2, cx0 + 2 : cx0 + cw - 2].reshape(-1, 3),
        ]
        bg_est = np.median(np.vstack(samples), axis=0).astype(np.float32)

        cropped = ai_im.crop((px, py, px + nw, py + nh)).resize((ow, oh), Image.Resampling.LANCZOS).convert("RGBA")
        arr = np.array(cropped)
        jp_arr = np.array(jp_im)
        alpha = jp_arr[..., 3].copy()
        y0 = int(oh * 0.62)
        dist = np.linalg.norm(arr[y0:, :, :3].astype(np.float32) - bg_est, axis=2)
        fg_a = np.clip((dist - 14.0) / (30.0 - 14.0) * 255.0, 0, 255).astype(np.uint8)
        alpha[y0:] = np.where(dist < 14.0, 0, np.maximum(alpha[y0:], fg_a))
        arr[..., 3] = alpha
        Image.fromarray(arr, "RGBA").save(SLICED_DIR / name)

    # Rebuild full 9-item comparison sheet (6 new gold6 + 3 existing clean cards)
    cat_by_name = _load_catalog()
    rows_qa = []
    for name, _ in PILOT_ITEMS:
        jp_im = Image.open(ROOT / cat_by_name[name]["jp_orig_path"]).convert("RGBA")
        ow, oh = jp_im.size
        old_path = LABELS_DIR / name
        old_im = Image.open(old_path).convert("RGBA") if old_path.is_file() else None
        new_im = Image.open(SLICED_DIR / name).convert("RGBA")
        rows_qa.append((name, ow, oh, _bright_ratio(jp_im, old_im) if old_im else None, _bright_ratio(jp_im, new_im), jp_im, old_im, new_im))
    _print_qa_and_save_compare(rows_qa)


BATCH2_SIZE = 1800
BATCH2_JP_PATH = WORK_DIR / "batch2_jp.png"
BATCH2_GUIDE_PATH = WORK_DIR / "batch2_guide.png"
BATCH2_META_PATH = WORK_DIR / "batch2_meta.json"
BATCH2_COMPARE_PATH = WORK_DIR / "batch2_compare_3way.png"

BATCH2_ITEMS: list[tuple[str, list[tuple[str, float, float, str]]]] = [
    ("mypage_darkvisions1.png", [("랭킹전", 0.03, 0.14, "left"), ("다크\n비전즈", 0.62, 0.86, "left")]),
    ("mypage_colosseum4.png", [("아레나", 0.74, 0.87, "center")]),
    ("mypage_icon_eg3.png", [("무구 강화", 0.03, 0.14, "left"), ("무구 강화", 0.74, 0.87, "center")]),
    ("home_icon_news.png", [("공지", 0.56, 0.74, "center")]),
    ("home_icon_limitedshop.png", [("한정\n상점", 0.48, 0.78, "center")]),
    ("home_icon_monthlypass.png", [("먼슬리\n패스", 0.48, 0.78, "center")]),
    ("home_icon_darkvisions.png", [("다크\n비전즈", 0.48, 0.78, "center")]),
    ("home_icon_darkvisionsabyss.png", [("어비스", 0.56, 0.74, "center")]),
    ("home_icon_spmission.png", [("스페셜\n미션", 0.48, 0.79, "center")]),
]


BATCH3_JP_PATH = WORK_DIR / "batch3_jp.png"
BATCH3_GUIDE_PATH = WORK_DIR / "batch3_guide.png"
BATCH3_META_PATH = WORK_DIR / "batch3_meta.json"
BATCH3_COMPARE_PATH = WORK_DIR / "batch3_compare_3way.png"

BATCH3_ITEMS: list[tuple[str, list[tuple[str, float, float, str]]]] = [
    ("home_icon_ultimania.png", [("얼티\n매니아", 0.48, 0.76, "center")]),
    ("mypage_icon_news3.png", [("공지", 0.62, 0.82, "center")]),
    ("mypage_icon_mission3.png", [("미션", 0.62, 0.82, "center")]),
    ("mypage_icon_mail3.png", [("메일", 0.62, 0.84, "center")]),
    ("mypage_icon_tower_event1.png", [("3파티\n던전", 0.50, 0.80, "center")]),
    ("footer_btn_ranking_off.png", [("랭킹", 0.64, 0.82, "center")]),
    ("footer_btn_ranking1.png", [("랭킹", 0.68, 0.88, "center")]),
]

BATCH4_JP_PATH = WORK_DIR / "batch4_jp.png"
BATCH4_GUIDE_PATH = WORK_DIR / "batch4_guide.png"
BATCH4_META_PATH = WORK_DIR / "batch4_meta.json"
BATCH4_COMPARE_PATH = WORK_DIR / "batch4_compare_3way.png"
BATCH4_PAIRS_COMPARE_PATH = WORK_DIR / "batch4_pairs_compare.png"

BATCH4_ITEMS: list[tuple[str, list[tuple[str, float, float, str]]]] = [
    ("rb_point_icon1.png", [("메달 교환", 0.68, 0.87, "center")]),
    ("rb_colosseum_icon1.png", [("콜로세움", 0.68, 0.87, "center")]),
    ("battle_list_return_btn1.png", [("뒤로", 0.58, 0.78, "center")]),
    ("rule_icon1.png", [("플레이 방법", 0.68, 0.87, "center")]),
    ("progress_icon1.png", [("보상", 0.68, 0.87, "center")]),
    ("raid_gacha_icon1.png", [("소환", 0.68, 0.87, "center")]),
    ("playerinfo_icon1.png", [("플레이어 정보", 0.68, 0.87, "center")]),
    ("minimap_icon1.png", [("맵 전환", 0.68, 0.87, "center")]),
    ("menu_icon1.png", [("메뉴", 0.68, 0.87, "center")]),
]

BATCH4_PAIR_MAP: dict[str, list[str]] = {
    "rb_point_icon1.png": ["rb_point_icon2.png"],
    "rb_colosseum_icon1.png": ["rb_colosseum_icon2.png"],
    "battle_list_return_btn1.png": ["battle_list_return_btn2.png"],
    "rule_icon1.png": ["rule_icon2.png"],
    "progress_icon1.png": ["progress_icon2.png"],
    "raid_gacha_icon1.png": ["raid_gacha_icon2.png"],
    "playerinfo_icon1.png": ["playerinfo_icon2.png"],
    "minimap_icon1.png": ["minimap_icon2.png"],
    "menu_icon1.png": ["menu_icon2.png"],
}

SINGLE_LINE_CAP_FRAC: dict[str, float] = {
    "mypage_icon_news3.png": 0.18,
    "mypage_icon_mission3.png": 0.18,
    "mypage_icon_mail3.png": 0.22,
    "footer_btn_ranking_off.png": 0.17,
    "footer_btn_ranking1.png": 0.19,
    "rb_point_icon1.png": 0.18,
    "rb_colosseum_icon1.png": 0.18,
    "battle_list_return_btn1.png": 0.16,
    "rule_icon1.png": 0.18,
    "progress_icon1.png": 0.18,
    "raid_gacha_icon1.png": 0.18,
    "playerinfo_icon1.png": 0.17,
    "minimap_icon1.png": 0.18,
    "menu_icon1.png": 0.18,
}


def _prepare_1800_grid(
    items: list[tuple[str, list[tuple[str, float, float, str]]]],
    jp_out: Path,
    guide_out: Path,
    meta_out: Path,
) -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    cat_by_name = _load_catalog()
    font_path = _pick_font_path()

    jp_canvas = Image.new("RGBA", (BATCH2_SIZE, BATCH2_SIZE), (*BG_RGB, 255))
    guide_canvas = Image.new("RGBA", (BATCH2_SIZE, BATCH2_SIZE), (*BG_RGB, 255))
    guide_draw = ImageDraw.Draw(guide_canvas)

    cells_meta = []
    for idx, (name, bands) in enumerate(items):
        c = cat_by_name[name]
        orig_im = Image.open(ROOT / c["jp_orig_path"]).convert("RGBA")
        ow, oh = orig_im.size
        scale = min(520 / ow, 520 / oh)
        nw, nh = max(1, int(round(ow * scale))), max(1, int(round(oh * scale)))
        up_im = orig_im.resize((nw, nh), Image.Resampling.LANCZOS)

        r, col = divmod(idx, 3)
        cx0, cy0, cw, ch = col * 600, r * 600, 600, 600
        px = cx0 + (cw - nw) // 2
        py = cy0 + (ch - nh) // 2
        jp_canvas.alpha_composite(up_im, (px, py))

        for ko_text, yf0, yf1, align in bands:
            bx0 = px + int(round(nw * 0.06))
            bx1 = px + int(round(nw * 0.94))
            by0 = py + int(round(nh * yf0))
            by1 = py + int(round(nh * yf1))
            bw, bh = bx1 - bx0, by1 - by0
            if name in SINGLE_LINE_CAP_FRAC and "\n" not in ko_text:
                cap_h = int(round(nh * SINGLE_LINE_CAP_FRAC[name]))
            elif name.startswith("home_icon_") and "\n" not in ko_text:
                cap_h = int(round(nh * 0.16))
            else:
                cap_h = int(round(bh * 0.84))
            font = _fit_font(guide_draw, font_path, ko_text, max(12, int(bw * 0.90)), max(10, min(bh, cap_h)))
            al_arg = "left" if align == "left" else "center"
            tb = guide_draw.multiline_textbbox((0, 0), ko_text, font=font, spacing=2, align=al_arg)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            tx = (bx0 - tb[0]) if align == "left" else (bx0 + (bw - tw) // 2 - tb[0])
            ty = by0 + (bh - th) // 2 - tb[1]
            guide_draw.multiline_text(
                (tx, ty), ko_text, font=font, fill=(255, 255, 255, 255),
                spacing=2, align=al_arg, stroke_width=4, stroke_fill=(0, 0, 0, 255),
            )

        cells_meta.append({
            "index": idx + 1,
            "name": name,
            "jp_orig_path": str(c["jp_orig_path"]),
            "orig_size": [ow, oh],
            "cell_box": [cx0, cy0, cw, ch],
            "paste_box": [px, py, nw, nh],
        })

    for canvas in (jp_canvas, guide_canvas):
        d = ImageDraw.Draw(canvas)
        for col in (1, 2):
            d.line([(col * 600, 0), (col * 600, BATCH2_SIZE)], fill=(*GRID_RGB, 255), width=2)
            d.line([(0, col * 600), (BATCH2_SIZE, col * 600)], fill=(*GRID_RGB, 255), width=2)

    jp_canvas.convert("RGB").save(jp_out)
    guide_canvas.convert("RGB").save(guide_out)
    meta_out.write_text(json.dumps({"canvas_size": BATCH2_SIZE, "cells": cells_meta}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared:\n  {jp_out}\n  {guide_out}\n  {meta_out}")


def _slice_1800_grid(ai_output_path: Path, meta_path: Path, compare_out: Path, y0_frac: float) -> None:
    if not ai_output_path.is_file():
        raise FileNotFoundError(f"AI output image not found: {ai_output_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    SLICED_DIR.mkdir(parents=True, exist_ok=True)

    ai_im = Image.open(ai_output_path).convert("RGB")
    if ai_im.size != (BATCH2_SIZE, BATCH2_SIZE):
        ai_im = ai_im.resize((BATCH2_SIZE, BATCH2_SIZE), Image.Resampling.LANCZOS)
    ai_arr = np.array(ai_im)

    rows_qa = []
    for cell in meta["cells"]:
        name = cell["name"]
        jp_im = Image.open(ROOT / cell["jp_orig_path"]).convert("RGBA")
        ow, oh = tuple(cell["orig_size"])
        cx0, cy0, cw, ch = cell["cell_box"]
        px, py, nw, nh = cell["paste_box"]

        samples = []
        if py - cy0 >= 8:
            samples.append(ai_arr[cy0 + 2 : py - 2, cx0 + 2 : cx0 + cw - 2].reshape(-1, 3))
        if (cy0 + ch) - (py + nh) >= 8:
            samples.append(ai_arr[py + nh + 2 : cy0 + ch - 2, cx0 + 2 : cx0 + cw - 2].reshape(-1, 3))
        if px - cx0 >= 8:
            samples.append(ai_arr[cy0 + 2 : cy0 + ch - 2, cx0 + 2 : px - 2].reshape(-1, 3))
        bg_est = np.median(np.vstack(samples), axis=0).astype(np.float32) if samples else np.array(BG_RGB, dtype=np.float32)

        cropped = ai_im.crop((px, py, px + nw, py + nh)).resize((ow, oh), Image.Resampling.LANCZOS).convert("RGBA")
        arr = np.array(cropped)
        jp_arr = np.array(jp_im)
        alpha = jp_arr[..., 3].copy()
        if jp_arr[int(oh * 0.68) :, :, 3].mean() < 220:
            y0 = int(oh * y0_frac)
            dist = np.linalg.norm(arr[y0:, :, :3].astype(np.float32) - bg_est, axis=2)
            fg_a = np.clip((dist - 14.0) / (30.0 - 14.0) * 255.0, 0, 255).astype(np.uint8)
            alpha[y0:] = np.where(dist < 14.0, 0, np.maximum(alpha[y0:], fg_a))
        arr[..., 3] = alpha
        out_im = Image.fromarray(arr, "RGBA")
        out_im.save(SLICED_DIR / name)

        old_path = LABELS_DIR / name
        old_im = Image.open(old_path).convert("RGBA") if old_path.is_file() else None
        rows_qa.append((name, ow, oh, _bright_ratio(jp_im, old_im) if old_im else None, _bright_ratio(jp_im, out_im), jp_im, old_im, out_im))

    _print_qa_and_save_compare(rows_qa, out_path=compare_out)


def cmd_prepare_batch2() -> None:
    _prepare_1800_grid(BATCH2_ITEMS, BATCH2_JP_PATH, BATCH2_GUIDE_PATH, BATCH2_META_PATH)


def cmd_slice_batch2(ai_output_path: Path) -> None:
    _slice_1800_grid(ai_output_path, BATCH2_META_PATH, BATCH2_COMPARE_PATH, y0_frac=0.42)


def cmd_prepare_batch3() -> None:
    _prepare_1800_grid(BATCH3_ITEMS, BATCH3_JP_PATH, BATCH3_GUIDE_PATH, BATCH3_META_PATH)


def cmd_slice_batch3(ai_output_path: Path) -> None:
    _slice_1800_grid(ai_output_path, BATCH3_META_PATH, BATCH3_COMPARE_PATH, y0_frac=0.44)


ALL_24_BASES: list[str] = [
    "home_icon1.png", "worldchoice_icon_1.png", "sp_dungeon_icon1.png",
    "worldmap_icon1.png", "townmenu_icon1.png", "another_icon1.png",
    "home_spdungeon3.png", "mypage_world3.png", "mypage_colosseum4.png",
    "mypage_darkvisions1.png", "mypage_icon_eg3.png",
    "home_icon_news.png", "home_icon_limitedshop.png", "home_icon_monthlypass.png",
    "home_icon_darkvisions.png", "home_icon_darkvisionsabyss.png", "home_icon_spmission.png",
    "home_icon_ultimania.png",
    "mypage_icon_news3.png", "mypage_icon_mission3.png", "mypage_icon_mail3.png",
    "mypage_icon_tower_event1.png", "footer_btn_ranking_off.png", "footer_btn_ranking1.png",
]

PAIR_MAP: dict[str, list[str]] = {
    "home_icon1.png": ["home_icon2.png"],
    "worldchoice_icon_1.png": ["worldchoice_icon_2.png"],
    "sp_dungeon_icon1.png": ["sp_dungeon_icon2.png"],
    "worldmap_icon1.png": ["worldmap_icon2.png"],
    "townmenu_icon1.png": ["townmenu_icon2.png"],
    "another_icon1.png": ["another_icon2.png"],
    "home_spdungeon3.png": ["home_spdungeon4.png", "home_spdungeon5.png"],
    "mypage_world3.png": ["mypage_world4.png"],
    "mypage_colosseum4.png": ["mypage_colosseum5.png", "mypage_colosseum6.png"],
    "mypage_darkvisions1.png": ["mypage_darkvisions2.png"],
    "mypage_icon_eg3.png": ["mypage_icon_eg4.png", "mypage_icon_eg5.png"],
    "home_icon_monthlypass.png": ["home_icon_monthlypass_2.png"],
    "home_icon_darkvisions.png": ["home_icon_darkvisions_2.png"],
    "mypage_icon_news3.png": ["mypage_icon_news4.png"],
    "mypage_icon_mission3.png": ["mypage_icon_mission4.png"],
    "mypage_icon_mail3.png": ["mypage_icon_mail4.png"],
    "mypage_icon_tower_event1.png": ["mypage_icon_tower_event2.png"],
    "footer_btn_ranking_off.png": ["footer_btn_ranking_on.png"],
    "footer_btn_ranking1.png": ["footer_btn_ranking2.png"],
}


def _align_to_size(im: Image.Image, target_size: tuple[int, int]) -> Image.Image:
    if im.size == target_size:
        return im
    tw, th = target_size
    sw, sh = im.size
    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    # Center-align without scaling distortion
    cw, ch = min(sw, tw), min(sh, th)
    sx0, sy0 = (sw - cw) // 2, (sh - ch) // 2
    dx0, dy0 = (tw - cw) // 2, (th - ch) // 2
    cropped = im.crop((sx0, sy0, sx0 + cw, sy0 + ch))
    canvas.paste(cropped, (dx0, dy0))
    return canvas


def _derive_pair(base_jp: Image.Image, base_ko: Image.Image, pair_jp: Image.Image) -> Image.Image:
    tsize = pair_jp.size
    b_jp = np.array(_align_to_size(base_jp.convert("RGBA"), tsize), dtype=np.float32)
    b_ko = np.array(_align_to_size(base_ko.convert("RGBA"), tsize), dtype=np.float32)
    p_jp = np.array(pair_jp.convert("RGBA"), dtype=np.float32)

    changed = (np.abs(b_ko[..., :3] - b_jp[..., :3]).max(axis=2) > 22.0) | (np.abs(b_ko[..., 3] - b_jp[..., 3]) > 25.0)
    w_img = Image.fromarray((changed.astype(np.uint8) * 255), "L").filter(ImageFilter.GaussianBlur(radius=1.0))
    w = (np.array(w_img, dtype=np.float32) / 255.0)[..., None]

    op_b = b_jp[..., 3] > 128
    op_p = p_jp[..., 3] > 128
    op = op_b & op_p
    if op.sum() > 20:
        l_b = (0.299 * b_jp[..., 0] + 0.587 * b_jp[..., 1] + 0.114 * b_jp[..., 2])[op].mean()
        l_p = (0.299 * p_jp[..., 0] + 0.587 * p_jp[..., 1] + 0.114 * p_jp[..., 2])[op].mean()
    else:
        l_b, l_p = 1.0, 1.0

    if l_p < l_b * 0.90:
        ratio = np.clip(l_p / max(1.0, l_b), 0.35, 1.0)
        ko_toned = np.clip(b_ko[..., :3] * ratio, 0.0, 255.0)
    elif l_p > l_b * 1.08:
        ko_toned = np.clip(b_ko[..., :3] * 1.12 + 24.0, 0.0, 255.0)
    else:
        ko_toned = b_ko[..., :3]

    out_rgb = p_jp[..., :3] * (1.0 - w) + ko_toned * w
    w2 = w[..., 0]
    out_a = np.where(w2 > 0.2, np.maximum(p_jp[..., 3], b_ko[..., 3]), p_jp[..., 3])
    out_a = np.where((w2 > 0.5) & (b_ko[..., 3] < 20.0), 0.0, out_a)

    res = np.dstack([np.clip(out_rgb, 0.0, 255.0), np.clip(out_a, 0.0, 255.0)]).astype(np.uint8)
    return Image.fromarray(res, "RGBA")


def _pin_sprite(manifest: dict, name: str, img_path: Path, source_tag: str) -> None:
    data = img_path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    w, h = Image.open(img_path).size
    (LABELS_DIR / name).write_bytes(data)
    if (CUSTOM_DIR / name).is_file():
        (CUSTOM_DIR / name).write_bytes(data)
    entry = manifest.get(name, {"name": name, "translation": ""})
    entry["name"] = name
    entry["sha256"] = sha
    entry["size"] = [w, h]
    entry["source"] = source_tag
    manifest[name] = entry


def _apply_bases_and_pairs(bases: list[str], pair_map: dict[str, list[str]], compare_out: Path) -> None:
    cat_by_name = _load_catalog()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    PAIRS_DIR.mkdir(parents=True, exist_ok=True)

    for name in bases:
        p = SLICED_DIR / name
        if not p.is_file():
            raise FileNotFoundError(f"Missing sliced base sprite: {p}")

    for name in bases:
        _pin_sprite(manifest, name, SLICED_DIR / name, "pilot_main_3x3")

    pair_rows = []
    for base_name, sibs in pair_map.items():
        base_jp = Image.open(ROOT / cat_by_name[base_name]["jp_orig_path"]).convert("RGBA")
        base_ko = Image.open(SLICED_DIR / base_name).convert("RGBA")
        for sib_name in sibs:
            pair_jp = Image.open(ROOT / cat_by_name[sib_name]["jp_orig_path"]).convert("RGBA")
            derived = _derive_pair(base_jp, base_ko, pair_jp)
            out_p = PAIRS_DIR / sib_name
            derived.save(out_p)
            _pin_sprite(manifest, sib_name, out_p, "pilot_main_3x3_pair")
            pair_rows.append((sib_name, pair_jp, derived))

    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cols = 2
    cw, ch = 360, 140
    rows_n = (len(pair_rows) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * cw, 28 + rows_n * ch), (32, 34, 42, 255))
    draw = ImageDraw.Draw(sheet)
    draw.text((10, 6), f"DERIVED PAIRS ({len(pair_rows)}): LEFT=PAIR_JP | RIGHT=DERIVED_KO", fill=(255, 240, 160))
    for i, (nm, p_jp, d_ko) in enumerate(pair_rows):
        r, c = divmod(i, cols)
        x0, y0 = c * cw, 28 + r * ch
        draw.rectangle([x0, y0, x0 + cw - 1, y0 + ch - 1], outline=(65, 70, 82))
        draw.text((x0 + 8, y0 + 4), f"{i + 1}. {nm} ({p_jp.width}x{p_jp.height})", fill=(230, 235, 245))
        for si, im in enumerate((p_jp, d_ko)):
            sc = min(1.0, 155 / im.width, 108 / im.height)
            rim = im.resize((max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))), Image.Resampling.LANCZOS) if sc < 1.0 else im
            sheet.alpha_composite(rim, (x0 + 12 + si * 170, y0 + 24))
    sheet.save(compare_out)
    print(f"Applied {len(bases)} bases + {len(pair_rows)} derived pairs = {len(bases) + len(pair_rows)} files.")
    print(f"Saved pairs review: {compare_out}")


def cmd_apply() -> None:
    _apply_bases_and_pairs(ALL_24_BASES, PAIR_MAP, PAIRS_COMPARE_PATH)


def cmd_prepare_batch4() -> None:
    _prepare_1800_grid(BATCH4_ITEMS, BATCH4_JP_PATH, BATCH4_GUIDE_PATH, BATCH4_META_PATH)


def cmd_slice_batch4(ai_output_path: Path) -> None:
    _slice_1800_grid(ai_output_path, BATCH4_META_PATH, BATCH4_COMPARE_PATH, y0_frac=0.52)


def cmd_apply_batch4() -> None:
    _apply_bases_and_pairs([n for n, _ in BATCH4_ITEMS], BATCH4_PAIR_MAP, BATCH4_PAIRS_COMPARE_PATH)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--slice", type=Path, default=None)
    ap.add_argument("--prepare-gold6", action="store_true")
    ap.add_argument("--slice-gold6", type=Path, default=None)
    ap.add_argument("--prepare-batch2", action="store_true")
    ap.add_argument("--slice-batch2", type=Path, default=None)
    ap.add_argument("--prepare-batch3", action="store_true")
    ap.add_argument("--slice-batch3", type=Path, default=None)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--prepare-batch4", action="store_true")
    ap.add_argument("--slice-batch4", type=Path, default=None)
    ap.add_argument("--apply-batch4", action="store_true")
    args = ap.parse_args()
    if args.prepare:
        cmd_prepare()
    if args.slice is not None:
        cmd_slice(args.slice)
    if args.prepare_gold6:
        cmd_prepare_gold6()
    if args.slice_gold6 is not None:
        cmd_slice_gold6(args.slice_gold6)
    if args.prepare_batch2:
        cmd_prepare_batch2()
    if args.slice_batch2 is not None:
        cmd_slice_batch2(args.slice_batch2)
    if args.prepare_batch3:
        cmd_prepare_batch3()
    if args.slice_batch3 is not None:
        cmd_slice_batch3(args.slice_batch3)
    if args.apply:
        cmd_apply()
    if args.prepare_batch4:
        cmd_prepare_batch4()
    if args.slice_batch4 is not None:
        cmd_slice_batch4(args.slice_batch4)
    if args.apply_batch4:
        cmd_apply_batch4()
    if not any([args.prepare, args.slice, args.prepare_gold6, args.slice_gold6, args.prepare_batch2, args.slice_batch2, args.prepare_batch3, args.slice_batch3, args.apply, args.prepare_batch4, args.slice_batch4, args.apply_batch4]):
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
