#!/usr/bin/env python3
"""Generate a KO_OFFICIAL-matched style benchmark contact sheet (Step 1).

Tests 6 archetype sprite presets side-by-side against KO_OFFICIAL references,
JP originals, and current builds before batch rendering all 1,511 targets.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np
import cv2
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SPRITES_KO = ROOT / "translations" / "ui-ko" / "sprites"
JP_ORIG_DIR = ROOT / "build" / "out" / "button_sprites" / "jp_orig"
CUR_DIR = ROOT / "build" / "out" / "button_sprites" / "current"
BASES_ERASED_DIR = ROOT / "build" / "out" / "button_bases" / "erased"

OUT_SAMPLES_DIR = ROOT / "build" / "out" / "button_sprites" / "benchmark_samples"
OUT_SHEET_PATH = ROOT / "build" / "out" / "button_sprites" / "sheets" / "00_style_benchmark.png"

SUPERSAMPLE = 4


def find_first(root: Path, filename: str) -> Path | None:
    hits = list(root.rglob(filename))
    return hits[0] if hits else None


def load_ko_font(size: int, weight: int = 760) -> ImageFont.FreeTypeFont:
    """Load NotoSansKR variable font at target weight, falling back safely."""
    vf = Path("C:/Windows/Fonts/NotoSansKR-VF.ttf")
    if vf.exists():
        font = ImageFont.truetype(str(vf), size=size)
        try:
            font.set_variation_by_axes([weight])
        except Exception:
            pass
        return font
    user_gmarket = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts/GmarketSansBold.otf"
    if user_gmarket.exists():
        return ImageFont.truetype(str(user_gmarket), size=size)
    return ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf", size=size)


def load_ui_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    fp = "C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf"
    if Path(fp).exists():
        return ImageFont.truetype(fp, size=size)
    return ImageFont.load_default()


def render_text_mask_hr(
    text: str,
    target_w: int,
    target_h: int,
    *,
    font_px: float,
    weight: int = 760,
    tracking_px: float = -0.5,
    max_width_ratio: float = 0.88,
    y_center_ratio: float = 0.50,
    stroke_px: float = 0.0,
    line_gap_px: float = 2.5,
) -> tuple[Image.Image, Image.Image | None, int]:
    """Render single/multi-line tight-tracked 4x supersampled fill and stroke alpha masks."""
    S = SUPERSAMPLE
    w_hr, h_hr = target_w * S, target_h * S
    lines = text.split("\n")

    def measure_lines(px: int):
        f = load_ko_font(px, weight=weight)
        tmp = Image.new("L", (max(w_hr * 2, 500), max(h_hr * 2, 300)), 0)
        td = ImageDraw.Draw(tmp)
        measured = []
        max_w = 1
        ox, oy = 40, 40
        for line in lines:
            advs = []
            cur_x = 0.0
            for idx, ch in enumerate(line):
                adv = f.getlength(ch)
                advs.append((ch, cur_x, adv))
                gap = tracking_px * S * (0.35 if ch == " " else 1.0)
                cur_x += adv + (gap if idx < len(line) - 1 else 0.0)
            td.rectangle((0, 0, tmp.width, tmp.height), fill=0)
            for ch, cx, _ in advs:
                td.text((ox + cx, oy), ch, font=f, fill=255)
            bb = tmp.getbbox() or (ox, oy, ox + 10, oy + 10)
            rel_bb = (bb[0] - ox, bb[1] - oy, bb[2] - ox, bb[3] - oy)
            lw = max(1, rel_bb[2] - rel_bb[0])
            lh = max(1, rel_bb[3] - rel_bb[1])
            max_w = max(max_w, lw)
            measured.append((advs, rel_bb, lw, lh))
        total_h = sum(m[3] for m in measured) + max(0, len(measured) - 1) * int(round(line_gap_px * S))
        return f, measured, max_w, total_h

    px_try = max(12, int(round(font_px * S)))
    font, measured, max_bw, total_bh = measure_lines(px_try)
    max_w_hr = w_hr * max_width_ratio - stroke_px * 2 * S
    if max_bw > max_w_hr:
        scale = max_w_hr / max_bw
        px_try = max(10, int(px_try * scale))
        font, measured, max_bw, total_bh = measure_lines(px_try)

    fill_hr = Image.new("L", (w_hr, h_hr), 0)
    fd = ImageDraw.Draw(fill_hr)
    stroke_hr = Image.new("L", (w_hr, h_hr), 0) if stroke_px > 0 else None
    sd = ImageDraw.Draw(stroke_hr) if stroke_hr is not None else None
    sw = max(1, int(round(stroke_px * S)))

    cur_y = h_hr * y_center_ratio - total_bh / 2.0
    gap_hr = line_gap_px * S
    for advs, rel_bb, lw, lh in measured:
        x0 = (w_hr - lw) / 2.0 - rel_bb[0]
        y0 = cur_y - rel_bb[1]
        for ch, cx, _ in advs:
            fd.text((x0 + cx, y0), ch, font=font, fill=255)
            if sd is not None:
                sd.text((x0 + cx, y0), ch, font=font, fill=255, stroke_width=sw, stroke_fill=255)
        cur_y += lh + gap_hr

    fill_mask = fill_hr.resize((target_w, target_h), Image.Resampling.LANCZOS)
    stroke_mask = stroke_hr.resize((target_w, target_h), Image.Resampling.LANCZOS) if stroke_hr else None
    return fill_mask, stroke_mask, px_try // S


def make_vertical_gradient(
    w: int,
    h: int,
    top_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    alpha_mask: Image.Image,
) -> Image.Image:
    """Create RGBA layer with vertical RGB gradient constrained to alpha_mask."""
    a_arr = np.array(alpha_mask, dtype=np.float32)
    ys = np.where(a_arr.max(axis=1) > 10)[0]
    if len(ys) == 0:
        return Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y_min, y_max = int(ys[0]), int(ys[-1])
    span = max(1, y_max - y_min)
    t = np.clip((np.arange(h, dtype=np.float32) - y_min) / span, 0.0, 1.0)[:, None, None]
    top_v = np.array(top_rgb, dtype=np.float32)[None, None, :]
    bot_v = np.array(bot_rgb, dtype=np.float32)[None, None, :]
    rgb = np.round(top_v * (1.0 - t) + bot_v * t).astype(np.uint8)
    rgb = np.broadcast_to(rgb, (h, w, 3)).copy()
    rgba = np.dstack([rgb, np.array(alpha_mask, dtype=np.uint8)])
    return Image.fromarray(rgba, "RGBA")


def make_solid_layer(color_rgb: tuple[int, int, int], alpha_mask: Image.Image) -> Image.Image:
    w, h = alpha_mask.size
    layer = Image.new("RGBA", (w, h), (*color_rgb, 255))
    layer.putalpha(alpha_mask)
    return layer


def alpha_composite_all(*layers: Image.Image) -> Image.Image:
    base = layers[0].convert("RGBA")
    for ly in layers[1:]:
        base = Image.alpha_composite(base, ly.convert("RGBA"))
    return base


# ---------------------------------------------------------------------------
# 6 Archetype Style Renderers
# ---------------------------------------------------------------------------

def render_preset_1_white_alpha(text: str, w: int, h: int, *, compact_ratio: float = 0.88) -> Image.Image:
    """Pure white RGB=(255,255,255) anti-aliased alpha label matching KO_OFFICIAL."""
    font_px = min(29.0, h * 0.56) if h >= 44 else h * 0.72
    weight = 790 if h >= 44 else 770
    fill_mask, _, _ = render_text_mask_hr(
        text, w, h, font_px=font_px, weight=weight, tracking_px=-0.8, max_width_ratio=compact_ratio
    )
    return make_solid_layer((255, 255, 255), fill_mask)


def render_preset_2_navy_stroke(text: str, w: int, h: int) -> Image.Image:
    """White-silver gradient + deep navy stroke (2,36,104) matching KO_OFFICIAL exlargebutton_label."""
    fill_mask, stroke_mask, _ = render_text_mask_hr(
        text,
        w,
        h,
        font_px=h * 0.62,
        weight=820,
        tracking_px=-0.9,
        max_width_ratio=0.90,
        stroke_px=2.6,
    )
    sh_alpha = stroke_mask.transform((w, h), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.2))
    sh_alpha = Image.eval(sh_alpha, lambda p: int(p * 0.55))
    shadow = make_solid_layer((2, 24, 72), sh_alpha)
    stroke = make_solid_layer((2, 36, 104), stroke_mask)
    face = make_vertical_gradient(w, h, (255, 255, 255), (218, 222, 232), fill_mask)
    return alpha_composite_all(shadow, stroke, face)


def render_preset_3_icon_top_keep(jp_path: Path, text: str) -> Image.Image:
    """Preserve upper emblem from jp_orig (180x120) and render crisp KO caption below y=80."""
    jp = Image.open(jp_path).convert("RGBA")
    w, h = jp.size
    arr = np.array(jp)
    cut_y = int(h * 0.66)
    arr[cut_y + 3 :, :, 3] = 0
    for yy, frac in enumerate((0.75, 0.45, 0.15)):
        if cut_y + yy < h:
            arr[cut_y + yy, :, 3] = (arr[cut_y + yy, :, 3].astype(np.float32) * frac).astype(np.uint8)
    icon_base = Image.fromarray(arr, "RGBA")

    fill_mask, stroke_mask, _ = render_text_mask_hr(
        text,
        w,
        h,
        font_px=22.0,
        weight=790,
        tracking_px=-0.8,
        max_width_ratio=0.88,
        y_center_ratio=0.805,
        stroke_px=2.3,
    )
    sh_alpha = stroke_mask.transform((w, h), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.5))
    sh_alpha = Image.eval(sh_alpha, lambda p: int(p * 0.72))
    shadow = make_solid_layer((0, 0, 0), sh_alpha)
    stroke = make_solid_layer((14, 14, 16), stroke_mask)
    face = make_vertical_gradient(w, h, (255, 254, 244), (222, 222, 224), fill_mask)
    return alpha_composite_all(icon_base, shadow, stroke, face)


def render_preset_4_sort_pair(text: str, w: int, h: int, *, active: bool, red_glow: bool = False) -> Image.Image:
    """Render state pairs: inactive dim silver+black vs active white+blue/red neon glow."""
    if red_glow and not active:
        fill_mask, _, _ = render_text_mask_hr(
            text, w, h, font_px=21.5, weight=770, tracking_px=-0.6, max_width_ratio=0.88
        )
        dim = Image.eval(fill_mask, lambda p: int(p * 0.65))
        return make_solid_layer((255, 255, 255), dim)

    if red_glow and active:
        fill_mask, stroke_mask, _ = render_text_mask_hr(
            text, w, h, font_px=21.5, weight=790, tracking_px=-0.6, max_width_ratio=0.88, stroke_px=1.7
        )
        glow_mask = stroke_mask.filter(ImageFilter.GaussianBlur(radius=4.0))
        glow_mask = Image.eval(glow_mask, lambda p: min(255, int(p * 1.9)))
        glow_outer = make_solid_layer((255, 16, 10), glow_mask)
        stroke = make_solid_layer((170, 14, 10), stroke_mask)
        face = make_solid_layer((255, 255, 255), fill_mask)
        return alpha_composite_all(glow_outer, stroke, face)

    # Sort label pair (_s1/_l1 inactive vs _s2/_l2 active blue neon)
    if "\n" in text:
        font_px = 19.5
    elif h >= 56:
        font_px = 25.0
    else:
        font_px = h * 0.52

    if not active:
        fill_mask, stroke_mask, _ = render_text_mask_hr(
            text, w, h, font_px=font_px, weight=770, tracking_px=-0.6, max_width_ratio=0.88, stroke_px=1.9, line_gap_px=2.0
        )
        stroke = make_solid_layer((10, 10, 12), stroke_mask)
        face = make_vertical_gradient(w, h, (186, 178, 178), (144, 138, 138), fill_mask)
        return alpha_composite_all(stroke, face)
    else:
        fill_mask, stroke_mask, _ = render_text_mask_hr(
            text, w, h, font_px=font_px, weight=790, tracking_px=-0.6, max_width_ratio=0.88, stroke_px=2.1, line_gap_px=2.0
        )
        glow_mask = stroke_mask.filter(ImageFilter.GaussianBlur(radius=3.5))
        glow_mask = Image.eval(glow_mask, lambda p: min(255, int(p * 1.85)))
        glow = make_solid_layer((0, 66, 255), glow_mask)
        stroke = make_solid_layer((10, 74, 255), stroke_mask)
        face = make_vertical_gradient(w, h, (255, 255, 255), (235, 240, 255), fill_mask)
        return alpha_composite_all(glow, stroke, face)


def make_clean_boxtab_plate(jp_path: Path) -> Image.Image:
    """Reconstruct clean inner gradient for gacha_boxtab_* preserving border & glow."""
    im = Image.open(jp_path).convert("RGBA")
    arr = np.array(im)
    h, w = arr.shape[:2]
    # Sample left/right margin columns inside inner plate (clean gradient) and interpolate across text core
    if w == 136:
        y0, y1, xl, xr = 15, 48, 18, 117
    else:
        y0, y1, xl, xr = 10, 39, 14, 115
    for yy in range(y0, y1):
        left_px = arr[yy, xl].astype(np.float32)
        right_px = arr[yy, xr].astype(np.float32)
        span = max(1, xr - xl)
        for xx in range(xl + 1, xr):
            t = (xx - xl) / span
            arr[yy, xx] = np.round(left_px * (1.0 - t) + right_px * t).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def render_preset_5_master_plate(
    text: str,
    base_img: Image.Image,
    *,
    stroke_rgb: tuple[int, int, int],
    font_px: float,
    y_center_ratio: float = 0.50,
    glow_rgb: tuple[int, int, int] | None = None,
) -> Image.Image:
    """Composite crisp KO text onto a clean master button/tab plate."""
    w, h = base_img.size
    fill_mask, stroke_mask, _ = render_text_mask_hr(
        text,
        w,
        h,
        font_px=font_px,
        weight=780,
        tracking_px=-0.6,
        max_width_ratio=0.76,
        y_center_ratio=y_center_ratio,
        stroke_px=1.9,
    )
    layers = [base_img]
    if glow_rgb is not None:
        gm = Image.eval(stroke_mask.filter(ImageFilter.GaussianBlur(radius=3.0)), lambda p: min(255, int(p * 1.6)))
        layers.append(make_solid_layer(glow_rgb, gm))
    layers.append(make_solid_layer(stroke_rgb, stroke_mask))
    layers.append(make_vertical_gradient(w, h, (255, 255, 255), (226, 232, 238), fill_mask))
    return alpha_composite_all(*layers)


def clean_icon_bottom_band(jp_path: Path, cut_y: int, ref_above_y: int, end_y: int | None = None) -> Image.Image:
    """Clean only the caption ink inside [cut_y..end_y] via selective OpenCV Telea inpainting."""
    im = Image.open(jp_path).convert("RGBA")
    arr = np.array(im)
    h, w = arr.shape[:2]
    y_stop = end_y if end_y is not None else h - 4

    # Build targeted ink mask only in the caption rectangle (bright glyph core or dark text stroke)
    hsv = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2HSV)
    val = hsv[:, :, 2]
    sat = hsv[:, :, 1]
    a = arr[:, :, 3]
    text_mask = np.zeros((h, w), dtype=np.uint8)
    roi = ((val > 175) & (sat < 110) & (a > 110)) | ((val < 58) & (a > 170))
    text_mask[cut_y:y_stop, 8 : w - 8] = roi[cut_y:y_stop, 8 : w - 8].astype(np.uint8) * 255
    text_mask = cv2.dilate(text_mask, np.ones((5, 5), np.uint8), iterations=1)

    rgb_clean = cv2.inpaint(arr[:, :, :3], text_mask, 4, cv2.INPAINT_TELEA)
    # Soften residual high alpha only where text extended over pure semi-transparent aura
    out = arr.copy()
    out[:, :, :3] = rgb_clean
    return Image.fromarray(out, "RGBA")


def render_preset_6_icon_pair(
    jp_1: Path,
    jp_2: Path | None,
    text: str,
    *,
    cut_y: int,
    ref_above_y: int,
    end_y: int | None = None,
    y_center_ratio: float,
    stroke_rgb_1: tuple[int, int, int],
    glow_rgb_1: tuple[int, int, int],
    keep_cur_1_art: Path | None = None,
) -> tuple[Image.Image, Image.Image]:
    """Produce matched state 1 & state 2 icon buttons with identical KO typography."""
    src1 = keep_cur_1_art if (keep_cur_1_art and keep_cur_1_art.exists()) else jp_1
    base1 = clean_icon_bottom_band(src1, cut_y=cut_y, ref_above_y=ref_above_y, end_y=end_y)

    w, h = base1.size
    font_px = 19.0 if w >= 120 else 16.5
    fill_m, stroke_m, _ = render_text_mask_hr(
        text,
        w,
        h,
        font_px=font_px,
        weight=790,
        tracking_px=-0.6,
        max_width_ratio=0.86,
        y_center_ratio=y_center_ratio,
        stroke_px=2.2,
    )
    glow_m1 = Image.eval(stroke_m.filter(ImageFilter.GaussianBlur(radius=3.0)), lambda p: min(255, int(p * 1.6)))
    out1 = alpha_composite_all(
        base1,
        make_solid_layer(glow_rgb_1, glow_m1),
        make_solid_layer(stroke_rgb_1, stroke_m),
        make_vertical_gradient(w, h, (255, 255, 255), (232, 236, 240), fill_m),
    )

    if jp_2 and jp_2.exists():
        base2 = clean_icon_bottom_band(jp_2, cut_y=cut_y, ref_above_y=ref_above_y, end_y=end_y)
    else:
        a2 = np.array(base1).astype(np.float32)
        a2[:, :, :3] = np.clip(a2[:, :, :3] * 1.45 + 75, 0, 255)
        base2 = Image.fromarray(a2.astype(np.uint8), "RGBA")

    glow_m2 = Image.eval(stroke_m.filter(ImageFilter.GaussianBlur(radius=3.5)), lambda p: min(255, int(p * 1.9)))
    out2 = alpha_composite_all(
        base2,
        make_solid_layer((255, 255, 255), glow_m2),
        make_solid_layer((70, 75, 86), stroke_m),
        make_solid_layer((255, 255, 255), fill_m),
    )
    return out1, out2


def composite_on_base(base_path: Path, label_img: Image.Image) -> Image.Image:
    base = Image.open(base_path).convert("RGBA")
    out = Image.new("RGBA", base.size, (0, 0, 0, 0))
    out.paste(base, (0, 0), base)
    lx = (base.width - label_img.width) // 2
    ly = (base.height - label_img.height) // 2
    out.paste(label_img, (lx, ly), label_img)
    return out


# ---------------------------------------------------------------------------
# Benchmark Sheet Drawing
# ---------------------------------------------------------------------------

def draw_checker(canvas: Image.Image, box: tuple[int, int, int, int], tile: int = 8) -> None:
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(canvas)
    c1, c2 = (32, 36, 44), (44, 49, 60)
    for yy in range(y0, y1, tile):
        for xx in range(x0, x1, tile):
            d.rectangle((xx, yy, min(xx + tile, x1), min(yy + tile, y1)), fill=c1 if (xx // tile + yy // tile) % 2 == 0 else c2)
    d.rectangle((x0, y0, x1, y1), outline=(74, 82, 98), width=1)


def paste_fit(canvas: Image.Image, img: Image.Image | None, box: tuple[int, int, int, int], max_scale: float = 1.6) -> None:
    draw_checker(canvas, box)
    if img is None:
        return
    x0, y0, x1, y1 = box
    mw, mh = max(4, x1 - x0 - 8), max(4, y1 - y0 - 8)
    sc = min(mw / max(1, img.width), mh / max(1, img.height), max_scale)
    nw, nh = max(1, int(round(img.width * sc))), max(1, int(round(img.height * sc)))
    im = img.resize((nw, nh), Image.Resampling.LANCZOS if sc < 1.0 else Image.Resampling.NEAREST) if (nw, nh) != img.size else img
    canvas.paste(im, (x0 + (x1 - x0 - nw) // 2, y0 + (y1 - y0 - nh) // 2), im)


def main() -> int:
    OUT_SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    OUT_SHEET_PATH.parent.mkdir(parents=True, exist_ok=True)

    mid_base = find_first(JP_ORIG_DIR, "button_middle1.png")
    mid_long_base = find_first(JP_ORIG_DIR, "button_middle_long1.png")
    mid_vlong_base = find_first(JP_ORIG_DIR, "button_middle_verylong1.png")
    exlarge_base = find_first(JP_ORIG_DIR, "button_exlarge1.png")
    large_base = find_first(JP_ORIG_DIR, "button_large1.png")

    rows: list[dict] = []

    def add_section(title: str, subtitle: str) -> None:
        rows.append({"kind": "section", "title": title, "subtitle": subtitle})

    def add_row(
        name: str,
        note: str,
        col1_label: str,
        col1_img: Image.Image | None,
        col2_label: str,
        col2_img: Image.Image | None,
        col3_label: str,
        col3_img: Image.Image,
        col4_label: str,
        col4_img: Image.Image | None,
    ) -> None:
        safe_fname = re.sub(r"[^a-zA-Z0-9._-]+", "_", name).strip("_")
        if not safe_fname.lower().endswith(".png"):
            safe_fname += ".png"
        out_p = OUT_SAMPLES_DIR / safe_fname
        col3_img.save(out_p, optimize=True)
        rows.append(
            {
                "kind": "row",
                "name": name,
                "note": note,
                "cols": [
                    (col1_label, col1_img),
                    (col2_label, col2_img),
                    (col3_label, col3_img),
                    (col4_label, col4_img),
                ],
            }
        )

    # --- Preset 1: White Alpha Labels vs KO_OFFICIAL ---
    add_section(
        "Preset 1: 투명 흰색 알파 라벨 (KO_OFFICIAL vs 기존 렌더링 vs 신규 NotoSansKR Bold 4x)",
        "정식 한글판(middlebutton_label_buy 등)과 동일한 순백 RGB(255,255,255) + 외곽선 없는 깔끔한 알파 + 버튼 베이스 합성 비교",
    )
    # Show KO_OFFICIAL baseline row first
    off_buy = Image.open(find_first(CUR_DIR, "middlebutton_label_buy.png")).convert("RGBA")
    off_can = Image.open(find_first(CUR_DIR, "middlebutton_label_cancellation.png")).convert("RGBA")
    add_row(
        "KO_OFFICIAL_ref_buy_cancel",
        "정식 한글판(KO_OFFICIAL) 기준 샘플: 86x52 '구매' / 166x52 '취소'",
        "JP (購入)",
        Image.open(find_first(JP_ORIG_DIR, "middlebutton_label_buy.png")),
        "KO_OFFICIAL (구매)",
        off_buy,
        "KO_OFFICIAL (취소)",
        off_can,
        "실제 버튼 합성 (button_middle_long1)",
        composite_on_base(mid_long_base, off_can),
    )

    for fn, text, desc, base_p in [
        ("middlebutton_label_acquisition.png", "습득", "기존 단색/흐림 렌더링(CUR) vs 신규 KO_OFFICIAL 스타일", mid_long_base),
        ("middlebutton_label_classup.png", "각성", "기존 렌더링 vs 신규 (글자 크기·밀도 정식판 맞춤)", mid_long_base),
        ("middlebutton_label_flick.png", "플릭", "미번역(JP) 공식 크기불일치 제외 라벨 → 신규", mid_long_base),
        ("middlebutton_verylong_label_batchdownload.png", "일괄 다운로드", "미번역(JP) 초대형 라벨(250x52) → 신규", mid_vlong_base),
        ("minibutton_label_review.png", "리뷰 작성", "미번역(JP) 소형 라벨(132x24) → 신규", find_first(JP_ORIG_DIR, "button_mini_long1.png") or mid_base),
    ]:
        jp_im = Image.open(find_first(JP_ORIG_DIR, fn))
        cur_im = Image.open(find_first(CUR_DIR, fn))
        new_im = render_preset_1_white_alpha(text, jp_im.width, jp_im.height)
        add_row(
            fn,
            desc,
            "JP 원본",
            jp_im,
            "기존 빌드 (CUR)",
            cur_im,
            f"신규 렌더러 ({text})",
            new_im,
            "실제 버튼 합성",
            composite_on_base(base_p, new_im),
        )

    # --- Preset 2: ExLarge Navy Stroke ---
    add_section(
        "Preset 2: 대형 네이비 외곽선 라벨 (exlargebutton_label_*)",
        "정식 한글판(훈장/도감)의 흰색->은색 그라데이션 + 진한 네이비 테두리(2,36,104) 재현",
    )
    off_ach = Image.open(find_first(CUR_DIR, "exlargebutton_label_achieve.png"))
    new_ach = render_preset_2_navy_stroke("훈장", off_ach.width, off_ach.height)
    add_row(
        "exlargebutton_label_achieve_bench.png",
        "동일 단어('훈장')를 정식판과 신규 렌더러로 1:1 직접 비교",
        "JP (勲章)",
        Image.open(find_first(JP_ORIG_DIR, "exlargebutton_label_achieve.png")),
        "KO_OFFICIAL (훈장)",
        off_ach,
        "신규 렌더러 (훈장)",
        new_ach,
        "실제 대형 버튼 합성",
        composite_on_base(exlarge_base, new_ach),
    )

    # --- Preset 3: Upper Icon Preserved + Lower Caption ---
    add_section(
        "Preset 3: 상단 엠블럼 유지 + 하단 캡션 재렌더 (largebutton_label_*)",
        "기존 일본어 대형 아이콘 버튼(180x120)의 상단 아이콘은 무손실 유지하고 하단 텍스트만 통일 교체",
    )
    for fn, text in [
        ("largebutton_label_evo.png", "유닛 각성"),
        ("largebutton_label_powerup.png", "유닛 강화"),
        ("largebutton_label_list.png", "목록"),
    ]:
        jp_p = find_first(JP_ORIG_DIR, fn)
        jp_im = Image.open(jp_p)
        cur_im = Image.open(find_first(CUR_DIR, fn))
        new_im = render_preset_3_icon_top_keep(jp_p, text)
        add_row(
            fn,
            f"상단 아이콘 원본 보존 + 하단 '{text}' 그라데이션/외곽선 합성",
            "JP 원본",
            jp_im,
            "기존 빌드 (미번역)",
            cur_im,
            f"신규 ({text})",
            new_im,
            "1.5배 확대 미리보기",
            new_im,
        )

    # --- Preset 4: Paired States (Inactive / Active Glow) ---
    add_section(
        "Preset 4: 상태쌍 동시 생성 (_s1/_l1/-off 비활성 ↔ _s2/_l2/-on 활성 네온 글로우)",
        "상태쌍 불일치(한↔영/한↔일)를 원천 차단: 한 번에 비활성(어두운 회색+검정테) + 활성(흰색+파랑/빨강 네온) 쌍 생성",
    )
    for fn1, fn2, text, red_glow, note in [
        ("sort_label_ma_s1.png", "sort_label_ma_s2.png", "마공", False, "정렬 소형 쌍: 기존(CUR) 대비 네온 글로우와 명암비 통일"),
        ("sort_label_rare1start_s1.png", "sort_label_rare1start_s2.png", "★1\n시작", False, "현재 상태쌍 불일치(KO ↔ EN) → 2줄 스택 쌍 동시 렌더"),
        ("sort_label_unitbonus_l1.png", "sort_label_unitbonus_l2.png", "유닛 보너스", False, "현재 상태쌍 불일치(KO ↔ EN) → 쌍 동시 렌더로 해결"),
        ("tabNavi_txt-ability-off.png", "tabNavi_txt-ability-on.png", "어빌리티", True, "현재 불일치(-off KO ↔ -on EN) → 반투명 흰색 ↔ 적색 글로우"),
    ]:
        jp1 = Image.open(find_first(JP_ORIG_DIR, fn1))
        jp2 = Image.open(find_first(JP_ORIG_DIR, fn2))
        cur2 = Image.open(find_first(CUR_DIR, fn2))
        new1 = render_preset_4_sort_pair(text, jp1.width, jp1.height, active=False, red_glow=red_glow)
        new2 = render_preset_4_sort_pair(text, jp2.width, jp2.height, active=True, red_glow=red_glow)
        add_row(
            f"{fn1} + {fn2}",
            note,
            "기존 비활성(CUR)",
            Image.open(find_first(CUR_DIR, fn1)),
            "기존 활성(CUR - 깨짐)",
            cur2,
            f"신규 비활성 ({text.replace(chr(10), ' ')})",
            new1,
            f"신규 활성 ({text.replace(chr(10), ' ')})",
            new2,
        )

    # --- Preset 5: Master Series Plate + Tab ---
    add_section(
        "Preset 5: 시리즈 마스터 베이스 합성 (가챠 박스 탭 · 공적 탭)",
        "시리즈 1개 마스터 베이스에서 텍스트만 바꿔 10~12장을 일괄 생성 (gacha_boxtab 영↔일 불일치 완전 해소)",
    )
    bg_g1 = make_clean_boxtab_plate(find_first(JP_ORIG_DIR, "gacha_boxtab_green_1_1.png"))
    bg_g2 = make_clean_boxtab_plate(find_first(JP_ORIG_DIR, "gacha_boxtab_green_1_2.png"))
    new_g1 = render_preset_5_master_plate("1 박스", bg_g1, stroke_rgb=(8, 42, 30), font_px=22.0, glow_rgb=(32, 160, 120))
    new_g2 = render_preset_5_master_plate("1 박스", bg_g2, stroke_rgb=(8, 42, 30), font_px=20.5)
    add_row(
        "gacha_boxtab_green_1_1 / _2",
        "현재 _1(EN: Box 1) ↔ _2(JP: 1ボックス) 불일치 → 동일 마스터 베이스 합성",
        "기존 _1 (EN_TEMP)",
        Image.open(find_first(CUR_DIR, "gacha_boxtab_green_1_1.png")),
        "기존 _2 (JP 잔존)",
        Image.open(find_first(JP_ORIG_DIR, "gacha_boxtab_green_1_2.png")),
        "신규 _1 (활성)",
        new_g1,
        "신규 _2 (비활성)",
        new_g2,
    )
    bg_r1 = make_clean_boxtab_plate(find_first(JP_ORIG_DIR, "gacha_boxtab_red_1_1.png"))
    bg_r2 = make_clean_boxtab_plate(find_first(JP_ORIG_DIR, "gacha_boxtab_red_1_2.png"))
    new_r1 = render_preset_5_master_plate("1 박스", bg_r1, stroke_rgb=(54, 14, 10), font_px=22.0, glow_rgb=(200, 60, 40))
    new_r2 = render_preset_5_master_plate("1 박스", bg_r2, stroke_rgb=(54, 14, 10), font_px=20.5)
    add_row(
        "gacha_boxtab_red_1_1 / _2",
        "적색 시리즈 동일 방식 합성 (1~5 박스 10장 자동 찍어내기)",
        "기존 _1 (EN_TEMP)",
        Image.open(find_first(CUR_DIR, "gacha_boxtab_red_1_1.png")),
        "기존 _2 (JP 잔존)",
        Image.open(find_first(JP_ORIG_DIR, "gacha_boxtab_red_1_2.png")),
        "신규 _1 (활성)",
        new_r1,
        "신규 _2 (비활성)",
        new_r2,
    )

    ach_base_1 = Image.open(BASES_ERASED_DIR / "achieve_tab_achieve_1.png").convert("RGBA")
    ach_base_2 = Image.open(BASES_ERASED_DIR / "achieve_tab_achieve_2.png").convert("RGBA")
    new_ach1 = render_preset_5_master_plate("공적", ach_base_1, stroke_rgb=(18, 48, 96), font_px=21.5, y_center_ratio=0.52, glow_rgb=(90, 175, 255))
    new_ach2 = render_preset_5_master_plate("공적", ach_base_2, stroke_rgb=(36, 42, 50), font_px=20.5, y_center_ratio=0.54)
    add_row(
        "achieve_tab_achieve_1 / _2",
        "이미 지워둔 button_bases/erased 마스터 프레임 합성 (_1 활성 ↔ _2 비활성)",
        "기존 _1 (EN_TEMP 활성)",
        Image.open(find_first(CUR_DIR, "achieve_tab_achieve_1.png")),
        "기존 _2 (EN_TEMP 비활성)",
        Image.open(find_first(CUR_DIR, "achieve_tab_achieve_2.png")),
        "신규 _1 (활성)",
        new_ach1,
        "신규 _2 (비활성)",
        new_ach2,
    )

    # --- Preset 6: 104x104 / 128x128 Icon Buttons ---
    add_section(
        "Preset 6: 모그리/파티 아이콘 버튼 상태쌍 통일 (104x104 · 128x128)",
        "배경/리본을 보존한 채 텍스트 잉크만 인페인팅 제거 후 _1/_2 상태쌍을 동일 스타일로 동시 렌더링",
    )
    bs_1_out, bs_2_out = render_preset_6_icon_pair(
        find_first(JP_ORIG_DIR, "batchselection_party_icon1.png"),
        find_first(JP_ORIG_DIR, "batchselection_party_icon2.png"),
        "일괄 선택",
        cut_y=64,
        ref_above_y=60,
        end_y=92,
        y_center_ratio=0.73,
        stroke_rgb_1=(18, 68, 28),
        glow_rgb_1=(40, 210, 75),
        keep_cur_1_art=find_first(CUR_DIR, "batchselection_party_icon1.png"),
    )
    add_row(
        "batchselection_party_icon1 / _2",
        "현재 1(EN: Select Multiple) ↔ 2(KO: 일괄 선택) 불일치 → 통일",
        "기존 1 (EN_TEMP)",
        Image.open(find_first(CUR_DIR, "batchselection_party_icon1.png")),
        "기존 2 (KO_LABELS)",
        Image.open(find_first(CUR_DIR, "batchselection_party_icon2.png")),
        "신규 1 (통상)",
        bs_1_out,
        "신규 2 (눌림)",
        bs_2_out,
    )

    qp_1_out, qp_2_out = render_preset_6_icon_pair(
        find_first(JP_ORIG_DIR, "quest_iconButton_party1.png"),
        find_first(JP_ORIG_DIR, "quest_iconButton_party2.png"),
        "파티 편성",
        cut_y=84,
        ref_above_y=80,
        end_y=114,
        y_center_ratio=0.77,
        stroke_rgb_1=(85, 28, 6),
        glow_rgb_1=(245, 95, 20),
        keep_cur_1_art=find_first(CUR_DIR, "quest_iconButton_party1.png"),
    )
    add_row(
        "quest_iconButton_party1 / _2",
        "현재 1(EN: Manage Party) ↔ 2(JP: パーティ編成) 불일치 → 통일",
        "기존 1 (EN_TEMP)",
        Image.open(find_first(CUR_DIR, "quest_iconButton_party1.png")),
        "기존 2 (JP 잔존)",
        Image.open(find_first(JP_ORIG_DIR, "quest_iconButton_party2.png")),
        "신규 1 (통상)",
        qp_1_out,
        "신규 2 (눌림)",
        qp_2_out,
    )

    # Render final sheet canvas
    width = 1760
    pad = 18
    header_h = 64
    sec_h = 56
    row_h = 148
    total_h = pad + header_h + sum(sec_h + 10 if r["kind"] == "section" else row_h + 10 for r in rows) + pad

    canvas = Image.new("RGBA", (width, total_h), (16, 18, 24, 255))
    draw = ImageDraw.Draw(canvas)
    f_h1 = load_ui_font(22, bold=True)
    f_sub = load_ui_font(13, bold=False)
    f_sec = load_ui_font(16, bold=True)
    f_row = load_ui_font(13, bold=True)
    f_meta = load_ui_font(11, bold=False)

    draw.text(
        (pad, pad),
        "00. KO_OFFICIAL Style Benchmark — 6대 아키타입 일괄 렌더 프로토타입 비교 시트",
        font=f_h1,
        fill=(244, 247, 252),
    )
    draw.text(
        (pad, pad + 30),
        "모든 재작업 대상(1,511장)을 낱장 요청 없이 6개 코드 프리셋 + ~20종 마스터 베이스로 일괄 생산하기 전 품질·스타일 검증용",
        font=f_sub,
        fill=(172, 182, 200),
    )

    y = pad + header_h
    col_w = 408
    col_gap = 14
    for item in rows:
        if item["kind"] == "section":
            draw.rounded_rectangle((pad, y, width - pad, y + sec_h), radius=6, fill=(28, 35, 48, 255), outline=(66, 92, 136), width=1)
            draw.text((pad + 12, y + 8), item["title"], font=f_sec, fill=(138, 196, 255))
            draw.text((pad + 12, y + 31), item["subtitle"], font=f_meta, fill=(192, 202, 218))
            y += sec_h + 10
        else:
            draw.rounded_rectangle((pad, y, width - pad, y + row_h), radius=6, fill=(24, 27, 35, 255), outline=(54, 60, 76), width=1)
            draw.text((pad + 12, y + 7), item["name"], font=f_row, fill=(236, 241, 248))
            draw.text((pad + 440, y + 8), item["note"], font=f_meta, fill=(176, 188, 208))

            for c_idx, (c_lbl, c_img) in enumerate(item["cols"]):
                cx = pad + 12 + c_idx * (col_w + col_gap)
                cy = y + 30
                draw.text((cx, cy), c_lbl, font=f_meta, fill=(180, 224, 175) if "신규" in c_lbl or "KO_OFFICIAL" in c_lbl or "합성" in c_lbl else (188, 196, 210))
                paste_fit(canvas, c_img, (cx, cy + 16, cx + col_w, cy + 108), max_scale=1.6)
            y += row_h + 10

    canvas.convert("RGB").save(OUT_SHEET_PATH, optimize=True)
    print(f"Wrote {OUT_SHEET_PATH.relative_to(ROOT).as_posix()} ({canvas.width}x{canvas.height})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
