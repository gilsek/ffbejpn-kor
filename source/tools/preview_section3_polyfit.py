#!/usr/bin/env python3
"""Generate Section 3 proof sheet (22_section3_preview_comparison.png).

Compares:
  Part A (6 items): Why old ocrmask_all failed (dark ink smudges / lost icons & balloons)
  Part B (24 items): Clean horizontal polynomial (np.polyfit) background restoration +
                     Font #2 (Noto Sans KR ExtraBold) calibrated 1:1 to JP height & vertical center.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_remaining_sprite_sheets as R  # noqa: E402
import build_style_benchmark as B  # noqa: E402
import render_step5_pure_and_twoline as S5  # noqa: E402

OUT_SHEET = ROOT / "build/out/button_sprites/sheets/22_section3_preview_comparison.png"
ARTIFACT_DIR = Path(
    r"C:\Users\USER\.gemini\antigravity\brain\af0e94c4-9f1d-4fec-9bee-6455d436e2b0"
)
OLD_OCRMASK_KO = ROOT / "build/out/sprite_work/ocrmask_all/ko"
OLD_OCRMASK_ERASED = ROOT / "build/out/sprite_work/ocrmask_all/erased"


# Per-sprite / per-family geometry configuration for clean horizontal polyfit.
# (source_for_plate, inner_x0, inner_x1, inner_y0, inner_y1, pad_x, pad_y, sample_w, active)
FAMILY_CFG: dict[str, tuple[str | None, int, int, int, int, int, int, int, bool]] = {
    # source_for_plate=None -> use self JP image; else borrow cleanest plate sibling (narrowest text)
    "achieve_tab_achieve_1.png": (None, 12, 104, 15, 57, 6, 4, 16, True),
    "achieve_tab_achieve_2.png": (None, 12, 104, 22, 55, 6, 3, 18, False),
    "achieve_tab_arena_1.png": ("achieve_tab_achieve_1.png", 12, 104, 15, 57, 6, 4, 16, True),
    "achieve_tab_arena_2.png": ("achieve_tab_achieve_2.png", 12, 104, 22, 55, 6, 3, 18, False),
    "achieve_tab_total_1.png": (None, 14, 102, 16, 56, 5, 4, 14, True),
    "achieve_tab_total_2.png": (None, 14, 102, 22, 55, 6, 3, 16, False),
    "battle_multipleparty_tab_sortie_1.png": (None, 14, 206, 9, 48, 6, 4, 22, True),
    "battle_multipleparty_tab_sortie_2.png": (None, 14, 206, 9, 45, 6, 4, 22, False),
    "gacha_tab_free_1.png": (None, 16, 204, 15, 57, 6, 4, 24, True),
    "gacha_tab_free_2.png": (None, 16, 204, 22, 55, 6, 3, 24, False),
    "gacha_tab_pay_1.png": (None, 16, 204, 15, 57, 6, 4, 24, True),
    "gacha_tab_pay_2.png": (None, 16, 204, 22, 55, 6, 3, 24, False),
    "quest_tab_enemy1st_1.png": (None, 14, 125, 22, 55, 6, 3, 18, False),
    "quest_tab_enemy1st_2.png": (None, 14, 125, 15, 57, 6, 4, 18, True),
    "rb_tabbutton_monthly1.png": (None, 16, 272, 8, 40, 6, 3, 28, False),
    "rb_tabbutton_monthly2.png": (None, 16, 272, 6, 42, 7, 3, 28, True),
    "spd_tab_event1.png": (None, 16, 158, 22, 55, 6, 3, 20, False),
    "spd_tab_event2.png": (None, 16, 158, 15, 57, 6, 4, 20, True),
    "unit_tab_all_1.png": (None, 16, 204, 22, 55, 6, 3, 28, False),
    "unit_tab_all_2.png": (None, 16, 204, 15, 57, 6, 4, 28, True),
    "gacha_boxtab_green_1_1.png": (None, 15, 121, 15, 54, 5, 4, 12, True),
    "gacha_boxtab_red_2_1.png": ("gacha_boxtab_red_1_1.png", 15, 121, 15, 54, 5, 4, 12, True),
    "battle_buff_list_headline_0.png": (None, 20, 166, 4, 26, 6, 2, 18, True),
    "battle_buff_list_headline_1.png": (None, 20, 166, 4, 26, 6, 2, 18, True),
}


def detect_text_bbox_and_style(fn: str, inner: tuple[int, int, int, int]) -> dict:
    """Measure exact white/light glyph core height jp_h, center jp_cy, full ink+outline mask, and palette."""
    jp = np.array(R.resolve_jp_image(fn))
    h, w = jp.shape[:2]
    ix0, ix1, iy0, iy1 = inner
    safe = np.zeros((h, w), dtype=bool)
    safe[iy0:iy1, ix0:ix1] = True

    mp = R.MASKS_DIR / fn
    ocr_m = (np.array(Image.open(mp).convert("L")) > 40) if mp.exists() else safe
    region = ocr_m & safe
    if region.sum() < 12:
        region = safe

    rgb = jp[:, :, :3].astype(np.float32)
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    sat = rgb.max(axis=2) - rgb.min(axis=2)

    # Strict pure-white / neutral glyph fill inside OCR mask (avoids counting bright cyan/mint plate glow)
    core = region & (rgb[:, :, 0] > 210) & (rgb[:, :, 1] > 210) & (rgb[:, :, 2] > 210) & (sat < 48)
    if core.sum() < 16:
        # Unselected muted-fill tabs (e.g. rb_tabbutton_monthly1)
        blur = cv2.GaussianBlur(lum, (13, 13), 3.0)
        core = region & ((lum - blur > 22.0) | ((rgb.min(axis=2) > 165) & (sat < 45)))
    if core.sum() < 12:
        core = region & (lum > np.percentile(lum[region], 68))

    cys, cxs = np.where(core)
    jp_h = int(cys.max() - cys.min() + 1)
    jp_cy = float(cys.min() + cys.max()) / 2.0

    # Tightly dilate ONLY from strict glyph core (+/-6px horiz, +/-4px vert) to avoid bloated OCR mask spill
    k_core = cv2.getStructuringElement(cv2.MORPH_RECT, (13, 9))
    erase_mask = (cv2.dilate(core.astype(np.uint8), k_core) > 0) & safe

    # Darkest pixels near the glyph core (text outline!)
    near_core = (cv2.dilate(core.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) > 0) & ~core & safe
    if near_core.sum() < 8:
        near_core = region
    dark_thresh = np.percentile(lum[near_core], 22)
    dark_mask = near_core & (lum <= dark_thresh)
    stroke_rgb = tuple(int(v) for v in np.median(jp[dark_mask][:, :3], axis=0)) if dark_mask.sum() >= 5 else (10, 20, 20)
    fill_top = tuple(int(v) for v in np.percentile(jp[core][:, :3], 92, axis=0))
    fill_bot = tuple(int(v) for v in np.percentile(jp[core][:, :3], 45, axis=0))
    fill_top = tuple(max(c, 225) if max(fill_top) > 235 else c for c in fill_top)

    rys, rxs = np.where(erase_mask)
    return {
        "bbox": (int(rxs.min()), int(rxs.max()) + 1, int(rys.min()), int(rys.max()) + 1),
        "erase_mask": erase_mask,
        "jp_h": jp_h,
        "jp_cy": jp_cy,
        "stroke_rgb": stroke_rgb,
        "fill_top": fill_top,
        "fill_bot": fill_bot,
    }


def erase_plate_polyfit(fn: str, cfg: tuple[str | None, int, int, int, int, int, int, int, bool]) -> Image.Image:
    """Reconstruct clean inner button plate using 2D Coons-patch (h >= 60) or horizontal polyfit (h < 60)."""
    src_fn, ix0, ix1, iy0, iy1, _, _, _, _ = cfg
    plate_fn = src_fn or fn
    im = R.resolve_jp_image(plate_fn).convert("RGBA")
    arr = np.array(im).astype(np.float32)
    h, w = arr.shape[:2]

    st = detect_text_bbox_and_style(plate_fn, (ix0, ix1, iy0, iy1))
    bx0, bx1, by0, by1 = st["bbox"]

    if plate_fn.startswith("achieve_tab_") and plate_fn.endswith("_1.png"):
        bx0 = max(bx0, 24)
        bx1 = min(bx1, w - 24)

    out = arr.copy()

    if h >= 60:
        bx0 = max(ix0 + 8, bx0)
        bx1 = min(ix1 - 8, bx1)
        by0 = max(iy0 + 2, by0)
        by1 = min(iy1 - 2, by1)
        if bx1 > bx0 and by1 > by0:
            # Ensure top/bottom boundary strips have no residual dark outline by smoothing slightly along x inside plate
            top_row = np.median(arr[max(0, by0 - 2) : by0, :, :3], axis=0).astype(np.float32)
            bot_row = np.median(arr[by1 : min(h, by1 + 2), :, :3], axis=0).astype(np.float32)
            top_sm = cv2.GaussianBlur(top_row[ix0:ix1][None, :, :], (9, 1), 2.2)[0]
            bot_sm = cv2.GaussianBlur(bot_row[ix0:ix1][None, :, :], (9, 1), 2.2)[0]
            top_row[ix0:ix1] = top_sm
            bot_row[ix0:ix1] = bot_sm

            xl_slice = slice(max(ix0, bx0 - 10), bx0)
            xr_slice = slice(bx1, min(ix1, bx1 + 10))
            tx = np.linspace(0.0, 1.0, bx1 - bx0)[:, None].astype(np.float32)
            denom = max(1.0, (by1 + 0.5) - (by0 - 1.0))

            for y in range(by0, by1):
                ty = float(y - (by0 - 1.0)) / denom
                base_row = (1.0 - ty) * top_row[bx0:bx1] + ty * bot_row[bx0:bx1]
                base_l = (1.0 - ty) * top_row[xl_slice] + ty * bot_row[xl_slice]
                base_r = (1.0 - ty) * top_row[xr_slice] + ty * bot_row[xr_slice]
                dl = np.median(arr[y, xl_slice, :3] - base_l, axis=0)
                dr = np.median(arr[y, xr_slice, :3] - base_r, axis=0)
                arch = (1.0 - tx) * dl + tx * dr
                out[y, bx0:bx1, :3] = np.clip(base_row + arch, 0.0, 255.0)
    else:
        erase_mask = st["erase_mask"].copy()
        lum_full = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        for y in range(iy0, iy1):
            target_xs = np.where(erase_mask[y])[0]
            if len(target_xs) == 0:
                continue
            clean_cand = np.where(~erase_mask[y, ix0:ix1])[0] + ix0
            if len(clean_cand) < 8:
                clean_cand = np.concatenate([
                    np.arange(max(0, ix0 - 6), ix0 + 8),
                    np.arange(max(0, ix1 - 8), min(w, ix1 + 6)),
                ])
            c_lum = lum_full[y, clean_cand]
            med_l = float(np.median(c_lum))
            keep = np.abs(c_lum - med_l) <= max(26.0, 0.35 * med_l)
            xs_use = clean_cand[keep] if keep.sum() >= 6 else clean_cand
            deg = 2 if (len(xs_use) >= 12 and np.any(xs_use < target_xs.min()) and np.any(xs_use > target_xs.max())) else 1
            row_min = np.percentile(arr[y, xs_use, :3], 5, axis=0) - 2.0
            row_max = np.percentile(arr[y, xs_use, :3], 95, axis=0) + 12.0
            for c in range(3):
                coef = np.polyfit(xs_use.astype(np.float64), arr[y, xs_use, c], deg)
                vals = np.polyval(coef, target_xs.astype(np.float64))
                hi = min(255.0, float(row_max[c]) + 35.0)
                lo = max(0.0, float(row_min[c]))
                out[y, target_xs, c] = np.clip(vals, lo, hi)

    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8), "RGBA")


def render_ko_on_clean_plate(
    fn: str,
    clean_bg: Image.Image,
    ko_text: str,
    cfg: tuple[str | None, int, int, int, int, int, int, int, bool],
) -> Image.Image:
    """Render Font #2 (Noto Sans KR ExtraBold) onto clean_bg matching JP height & vertical center."""
    _, ix0, ix1, iy0, iy1, _, _, _, active = cfg
    jp_meta = detect_text_bbox_and_style(fn, (ix0, ix1, iy0, iy1))
    w, h = clean_bg.size
    SS = 6
    target_h = float(jp_meta["jp_h"])
    target_cy = float(jp_meta["jp_cy"])
    max_w = max(40.0, float(ix1 - ix0) * 0.88)

    font_px = max(11.0, target_h * 1.10)
    fill_mask = None
    best_bbox = None
    # Fit height ~ target_h and width <= max_w cleanly
    for _ in range(18):
        font = B.load_ko_font(max(8, int(round(font_px * SS))), weight=850)
        probe = ImageDraw.Draw(Image.new("L", (1, 1)))
        l, t, r, b = probe.textbbox((0, 0), ko_text, font=font, anchor="ls")
        gw = (r - l) / SS
        gh = (b - t) / SS
        if gw > max_w:
            font_px *= max_w / gw * 0.98
        elif abs(gh - target_h) > 0.7:
            step = target_h / max(1.0, gh)
            # Limit single step to avoid flip-flop
            font_px *= max(0.75, min(1.25, step))
        else:
            break

    font = B.load_ko_font(max(8, int(round(font_px * SS))), weight=850)
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    l, t, r, b = probe.textbbox((0, 0), ko_text, font=font, anchor="ls")
    gw_ss = r - l
    gh_ss = b - t
    x_ss = (w * SS - gw_ss) / 2.0 - l
    # Place exact bbox vertical center at target_cy
    cy_from_baseline = (t + b) / 2.0
    baseline_ss = target_cy * SS - cy_from_baseline

    mask_hr = Image.new("L", (w * SS, h * SS), 0)
    ImageDraw.Draw(mask_hr).text((x_ss, baseline_ss), ko_text, font=font, fill=255, anchor="ls")

    stroke_px = 1.9 if active else 1.5
    rad = max(3, int(round(stroke_px * SS)) * 2 + 1)
    stroke_hr = mask_hr.filter(ImageFilter.MaxFilter(rad))

    fill_top = jp_meta["fill_top"]
    fill_bot = jp_meta["fill_bot"]
    stroke_rgb = jp_meta["stroke_rgb"]

    # Build vertical gradient over text span in HR space
    grad_hr = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    arr_g = np.zeros((h * SS, w * SS, 4), dtype=np.uint8)
    ty0 = max(0, int(round(baseline_ss + t)))
    ty1 = min(h * SS - 1, int(round(baseline_ss + b)))
    span = max(1, ty1 - ty0)
    for yy in range(h * SS):
        frac = min(1.0, max(0.0, (yy - ty0) / span))
        arr_g[yy, :, 0] = int(round(fill_top[0] + (fill_bot[0] - fill_top[0]) * frac))
        arr_g[yy, :, 1] = int(round(fill_top[1] + (fill_bot[1] - fill_top[1]) * frac))
        arr_g[yy, :, 2] = int(round(fill_top[2] + (fill_bot[2] - fill_top[2]) * frac))
    arr_g[:, :, 3] = np.array(mask_hr)
    face_lr = Image.fromarray(arr_g, "RGBA").resize((w, h), Image.Resampling.LANCZOS)

    stroke_arr = np.zeros((h * SS, w * SS, 4), dtype=np.uint8)
    stroke_arr[:, :, 0] = stroke_rgb[0]
    stroke_arr[:, :, 1] = stroke_rgb[1]
    stroke_arr[:, :, 2] = stroke_rgb[2]
    stroke_arr[:, :, 3] = np.array(stroke_hr)
    stroke_lr = Image.fromarray(stroke_arr, "RGBA").resize((w, h), Image.Resampling.LANCZOS)

    out = clean_bg.copy()
    if active:
        glow_hr = stroke_hr.filter(ImageFilter.GaussianBlur(radius=1.8 * SS))
        ga = np.clip(np.array(glow_hr, dtype=np.float32) * 0.55, 0, 255).astype(np.uint8)
        glow_arr = np.zeros((h * SS, w * SS, 4), dtype=np.uint8)
        glow_arr[:, :, 0] = min(255, int(stroke_rgb[0] * 1.4 + 25))
        glow_arr[:, :, 1] = min(255, int(stroke_rgb[1] * 1.4 + 35))
        glow_arr[:, :, 2] = min(255, int(stroke_rgb[2] * 1.4 + 35))
        glow_arr[:, :, 3] = ga
        glow_lr = Image.fromarray(glow_arr, "RGBA").resize((w, h), Image.Resampling.LANCZOS)
        out = Image.alpha_composite(out, glow_lr)

    out = Image.alpha_composite(out, stroke_lr)
    out = Image.alpha_composite(out, face_lr)
    return out


def make_checker(w: int, h: int, sq: int = 10) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w]
    c = ((xx // sq + yy // sq) % 2 == 0)
    arr = np.empty((h, w, 3), dtype=np.uint8)
    arr[c] = (34, 42, 54)
    arr[~c] = (24, 30, 40)
    return Image.fromarray(arr, "RGB")


def paste_fit(canvas: Image.Image, im: Image.Image, box: tuple[int, int, int, int]) -> None:
    x, y, bw, bh = box
    checker = make_checker(bw, bh, 8).convert("RGBA")
    scale = min(1.0, (bw - 8) / max(1, im.width), (bh - 8) / max(1, im.height))
    nw = max(1, int(round(im.width * scale)))
    nh = max(1, int(round(im.height * scale)))
    rz = im.resize((nw, nh), Image.Resampling.LANCZOS) if scale < 0.999 else im
    px = (bw - nw) // 2
    py = (bh - nh) // 2
    checker.paste(rz, (px, py), rz)
    canvas.paste(checker.convert("RGB"), (x, y))
    ImageDraw.Draw(canvas).rectangle([x, y, x + bw - 1, y + bh - 1], outline=(78, 92, 114), width=1)


def main() -> int:
    catalog, cat_by_name, manifest, ocr_by_name, unit_rev = R.load_lookups()

    bad_examples = [
        ("achieve_tab_total_1.png", OLD_OCRMASK_KO / "achieve_tab_total_1.png", "붉은 배경 위 검은 먹물 얼룩"),
        ("gacha_boxtab_red_2_1.png", OLD_OCRMASK_KO / "gacha_boxtab_red_2_1.png", "숫자 테두리 먹물 번짐"),
        ("quest_button_raid_ranking2.png", OLD_OCRMASK_KO / "quest_button_raid_ranking2.png", "밝은 버튼 중앙 얼룩 번짐"),
        ("mypage_icon_mail3.png", OLD_OCRMASK_ERASED / "mypage_icon_mail3.png", "상단 편지봉투 아이콘 손상"),
        ("quest_button_mission_details1.png", OLD_OCRMASK_ERASED / "quest_button_mission_details1.png", "좌측 돋보기 아이콘 소실"),
        ("ballon_limited_half_2.png", ROOT / "translations/ui-ko/sprites/labels/ballon_limited_half_2.png", "하얀 말풍선 배경 통째 소실"),
    ]

    preview_names = list(FAMILY_CFG.keys())

    # Layout sheet <= 3600px height
    sheet_w = 2160
    header_h = 104
    sub_a_h = 46
    cols_a = 3
    row_h_a = 104
    rows_a = (len(bad_examples) + cols_a - 1) // cols_a

    sub_b_h = 54
    cols_b = 2
    row_h_b = 92
    rows_b = (len(preview_names) + cols_b - 1) // cols_b

    total_h = header_h + sub_a_h + rows_a * row_h_a + 18 + sub_b_h + rows_b * row_h_b + 30
    assert total_h <= 3650, f"Too tall: {total_h}"

    sheet = Image.new("RGB", (sheet_w, total_h), (14, 18, 25))
    d = ImageDraw.Draw(sheet)

    f_title = R.load_cjk_font(26)
    f_sub = R.load_cjk_font(16)
    f_sec = R.load_cjk_font(19)
    f_meta = R.load_cjk_font(13)
    f_small = R.load_cjk_font(12)

    d.rectangle([0, 0, sheet_w, header_h - 4], fill=(22, 28, 38))
    d.text((28, 16), "22. [3번 시안] 이전 ocrmask 실패 원인 vs 신규 2차곡선(polyfit) 클린 복원 + 폰트 2번 합성 미리보기", font=f_title, fill=(242, 246, 255))
    d.text((28, 56), "위쪽: 예전에 배경 얼룩/아이콘 소실로 보류했던 방식(사용 안 함)  |  아래쪽: 24종 대표 탭·리본 — AI 할당량 0회 코드 복원 & JP 높이 1:1 합성", font=f_sub, fill=(170, 198, 232))

    # Section A header
    y = header_h
    d.rectangle([20, y, sheet_w - 20, y + sub_a_h - 6], fill=(56, 26, 28))
    d.text((34, y + 9), "A. 사용 안 할 예전 방식 (ocrmask_all) — 외곽선 잔존으로 인한 검은 먹물 번짐 & 아이콘·말풍선 소실 사례 6건", font=f_sec, fill=(255, 195, 195))
    y += sub_a_h

    pad_x = 20
    cw_a = (sheet_w - pad_x * 2 - 12 * (cols_a - 1)) // cols_a
    for idx, (fn, bad_path, reason) in enumerate(bad_examples):
        r = idx // cols_a
        c = idx % cols_a
        cx = pad_x + c * (cw_a + 12)
        cy = y + r * row_h_a
        d.rectangle([cx, cy, cx + cw_a - 1, cy + row_h_a - 6], fill=(26, 24, 30), outline=(108, 60, 64))
        d.text((cx + 10, cy + 6), f"{fn}  ({reason})", font=f_meta, fill=(255, 168, 168))

        jp_im = R.resolve_jp_image(fn, cat_by_name.get(fn))
        bad_im = Image.open(bad_path).convert("RGBA") if bad_path.exists() else Image.new("RGBA", jp_im.size, (0, 0, 0, 0))
        bw = (cw_a - 36) // 2
        bh = row_h_a - 36
        d.text((cx + 10, cy + 22), "JP 원본", font=f_small, fill=(160, 180, 200))
        d.text((cx + 20 + bw, cy + 22), "예전 실패본 (X)", font=f_small, fill=(255, 120, 120))
        paste_fit(sheet, jp_im, (cx + 10, cy + 36, bw, bh - 4))
        paste_fit(sheet, bad_im, (cx + 20 + bw, cy + 36, bw, bh - 4))

    y += rows_a * row_h_a + 18

    # Section B header
    d.rectangle([20, y, sheet_w - 20, y + sub_b_h - 6], fill=(22, 48, 42))
    d.text((34, y + 12), "B. 신규 클린 복원 (형제 깨끗한 테두리 보존 + 2차곡선 polyfit 배경 복원 + 폰트 2번 JP 높이/중심 1:1 합성) — AI 호출 0회", font=f_sec, fill=(165, 255, 220))
    y += sub_b_h

    cw_b = (sheet_w - pad_x * 2 - 14 * (cols_b - 1)) // cols_b
    for idx, fn in enumerate(preview_names):
        r = idx // cols_b
        c = idx % cols_b
        cx = pad_x + c * (cw_b + 14)
        cy = y + r * row_h_b
        d.rectangle([cx, cy, cx + cw_b - 1, cy + row_h_b - 6], fill=(20, 26, 36), outline=(58, 86, 82))

        entry = cat_by_name.get(fn)
        jp_im = R.resolve_jp_image(fn, entry)
        ja, ko = R.resolve_texts(fn, entry, manifest, ocr_by_name, unit_rev)
        if not ko:
            ko = fn
        cfg = FAMILY_CFG[fn]
        clean_bg = erase_plate_polyfit(fn, cfg)
        ko_im = render_ko_on_clean_plate(fn, clean_bg, ko, cfg)

        meta = detect_text_bbox_and_style(fn, cfg[1:5])
        d.text(
            (cx + 10, cy + 5),
            f"#{idx+1:02d} {fn} ({jp_im.width}x{jp_im.height}) | JP:{ja} -> KO:{ko} [H={meta['jp_h']}]",
            font=f_meta,
            fill=(216, 232, 248),
        )
        slot_w = (cw_b - 44) // 3
        slot_h = row_h_b - 32
        sx1 = cx + 10
        sx2 = cx + 18 + slot_w
        sx3 = cx + 26 + slot_w * 2
        d.text((sx1, cy + 20), "JP 원본", font=f_small, fill=(155, 175, 200))
        d.text((sx2, cy + 20), "클린 복원 배경판", font=f_small, fill=(140, 225, 195))
        d.text((sx3, cy + 20), "신규 한글 완성본", font=f_small, fill=(140, 240, 255))
        paste_fit(sheet, jp_im, (sx1, cy + 33, slot_w, slot_h - 6))
        paste_fit(sheet, clean_bg, (sx2, cy + 33, slot_w, slot_h - 6))
        paste_fit(sheet, ko_im, (sx3, cy + 33, slot_w, slot_h - 6))

    OUT_SHEET.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(OUT_SHEET)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACT_DIR / OUT_SHEET.name).write_bytes(OUT_SHEET.read_bytes())
    print(f"Wrote {OUT_SHEET} ({sheet.width}x{sheet.height}) and copied to artifact dir.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
