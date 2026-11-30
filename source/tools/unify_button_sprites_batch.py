#!/usr/bin/env python3
"""Quota-free local CPU batch renderer for unified KO_OFFICIAL-quality button sprites (Track A & B + state pairs).

Performs in one pass:
1. Generates translations/ui-ko/sprites/keep_jp_bases.json (162 non-text / JP-identical bases).
2. Removes symbol/non-text collisions from labels_manifest.json so state pairs stay consistent.
3. Builds unified Korean translation lookup with pair propagation.
4. Auto-syncs label vertical center (y_center) to each sprite's jp_orig ink bounds (-0.5px optical lift).
5. Renders ~1,300 sprites across Preset 1..6 + upgraded Style-Synced Label/Plate Renderer (Route 7).
6. Saves into translations/ui-ko/sprites/labels/ with sha256 manifest update & verification contact sheet.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import render_ko_labels as L  # noqa: E402
import build_style_benchmark as B  # noqa: E402

SPRITES_KO = ROOT / "translations" / "ui-ko" / "sprites"
LABELS_DIR = SPRITES_KO / "labels"
MANIFEST_PATH = SPRITES_KO / "labels_manifest.json"
KEEP_JP_BASES_PATH = SPRITES_KO / "keep_jp_bases.json"

CATALOG_PATH = ROOT / "build" / "out" / "button_sprites" / "catalog.json"
SUMMARY_PATH = ROOT / "build" / "out" / "button_sprites" / "summary.json"
JP_ORIG_DIR = ROOT / "build" / "out" / "button_sprites" / "jp_orig"
CUR_DIR = ROOT / "build" / "out" / "button_sprites" / "current"

WORK_DIR = ROOT / "build" / "out" / "sprite_work"
OCR_PATH = WORK_DIR / "ocr.json"
OCR_BOXES_PATH = WORK_DIR / "ocrmask_all" / "report.json"
FINAL_LOCAL_DIR = WORK_DIR / "ocrmask_all" / "final_local"
MASKS_DIR = WORK_DIR / "ocrmask_all" / "masks"
ERASED_DIR = ROOT / "build" / "out" / "button_bases" / "erased"

REPORT_PATH = ROOT / "build" / "out" / "button_sprites" / "unify_track_ab_report.json"
VERIFY_SHEET_PATH = ROOT / "build" / "out" / "button_sprites" / "sheets" / "07_batch_track_ab_verification.png"

PAIR_RE = re.compile(r"(_s[12]|_l[12]|_[12]|-on|-off|_on|_off|btn[12]|_normal|_2)(?=\.png$)")

REMOVE_STALE_LABELS = {
    "sort_label_exlv_l2.png",
    "sort_label_rare3_s2.png",
    "sort_label_rare4_s2.png",
    "sort_label_rare5_s2.png",
    "sort_label_rare7_s2.png",
    "sort_label_rare8_s2.png",
    "mypage_header_line.png",
    "quest_raid_enemyhpbg2.png",
}

EXPLICIT_TRANSLATIONS = {
    "middlebutton_label_flick.png": "플릭",
    "middlebutton_verylong_label_batchdownload.png": "일괄 다운로드",
    "minibutton_label_review.png": "리뷰 작성",
    "minibutton_label_selectmulti.png": "일괄 선택",
    "minislimbuttonverylong_label_copy.png": "파티 복사",
    "ballon_limited_half_1.png": "기간 한정! 체력 1/2",
    "ballon_limited_half_2.png": "기간 한정! 체력 1/2",
    "batchselection_party_icon1.png": "일괄 선택",
    "batchselection_party_icon2.png": "일괄 선택",
    "quest_iconButton_party1.png": "파티 편성",
    "quest_iconButton_party2.png": "파티 편성",
    "paste_party_icon1.png": "파티 붙여넣기",
    "paste_party_icon2.png": "파티 붙여넣기",
    "mypage_icon_tower_event1.png": "3파티 던전",
    "mypage_icon_tower_event2.png": "3파티 던전",
    "mypage_icon_wiki1.png": "공략 위키",
    "mypage_icon_wiki2.png": "공략 위키",
    "mypage_icon_wikibeginner1.png": "초보자 위키",
    "mypage_icon_wikibeginner2.png": "초보자 위키",
    "mypage_icon_wikireturn1.png": "복귀자 위키",
    "mypage_icon_wikireturn2.png": "복귀자 위키",
    "campaignAnnounce_1-off.png": "체력 1/2",
    "campaignAnnounce_1-on.png": "체력 1/2",
    "gacha_btn_ad_free.png": "영상 시청 소환!",
    "sort_label_setting.png": "장착 중",
    "sort_label_ffbewotv_s1.png": "FFBE\n환영전쟁",
    "sort_label_ffbewotv_s2.png": "FFBE\n환영전쟁",
}
for _col in ("green", "red"):
    for _idx in range(1, 6):
        EXPLICIT_TRANSLATIONS[f"gacha_boxtab_{_col}_{_idx}_1.png"] = f"{_idx} 박스"
        EXPLICIT_TRANSLATIONS[f"gacha_boxtab_{_col}_{_idx}_2.png"] = f"{_idx} 박스"

MANUAL_D_PAIR_NAMES = {
    "batchselection_party_icon1.png",
    "batchselection_party_icon2.png",
    "quest_iconButton_party1.png",
    "quest_iconButton_party2.png",
    "paste_party_icon1.png",
    "paste_party_icon2.png",
    "mypage_icon_tower_event1.png",
    "mypage_icon_tower_event2.png",
    "mypage_icon_wiki1.png",
    "mypage_icon_wiki2.png",
    "mypage_icon_wikibeginner1.png",
    "mypage_icon_wikibeginner2.png",
    "mypage_icon_wikireturn1.png",
    "mypage_icon_wikireturn2.png",
    "campaignAnnounce_1-off.png",
    "campaignAnnounce_1-on.png",
}

PURE_WHITE_PREFIX_RE = re.compile(
    r"^(middlebutton_|middleButton_|minibutton_|miniButton_|minislim|smallbutton_|largebutton_s_label_|titlebutton_label_)"
)


def pair_key_for(name: str) -> str:
    """Normalize sprite filename to shared state-pair key."""
    stem = name[:-4] if name.endswith(".png") else name
    m = re.match(r"^(.*?)([_-](?:[sl]?[12]|on|off|normal)|btn[12])$", stem, re.IGNORECASE)
    if m:
        return m.group(1)
    m2 = re.match(r"^(.*?)([12])$", stem)
    if m2 and m2.group(1) and not m2.group(1)[-1].isdigit():
        return m2.group(1)
    return stem


def is_active_state(name: str) -> bool:
    stem = name[:-4] if name.endswith(".png") else name
    return bool(re.search(r"([_-](?:[sl]?2|on)|btn2)$", stem, re.IGNORECASE))


def measure_jp_y_center_ratio(jp_img: Image.Image, default_ratio: float = 0.475, lift_px: float = 0.5) -> float:
    """Measure ink vertical center in jp_orig and apply optical Hangul lift."""
    arr = np.array(jp_img.convert("RGBA"))
    a = arr[..., 3]
    ys = np.where((a > 40).any(axis=1))[0]
    if len(ys) == 0:
        return default_ratio
    cy = (float(ys[0]) + float(ys[-1])) / 2.0 - lift_px
    return float(np.clip(cy / max(1, jp_img.height), 0.38, 0.488))


def measure_jp_ink_height(jp_img: Image.Image, fallback: float) -> float:
    arr = np.array(jp_img.convert("RGBA"))
    a = arr[..., 3]
    ys = np.where((a > 120).any(axis=1))[0]
    if len(ys) < 3:
        ys = np.where((a > 40).any(axis=1))[0]
    if len(ys) < 3:
        return fallback
    return float(ys[-1] - ys[0] + 1)


def is_pure_white_label(jp_img: Image.Image) -> bool:
    arr = np.array(jp_img.convert("RGBA"))
    a = arr[..., 3]
    corners = int(a[0, 0] > 10) + int(a[0, -1] > 10) + int(a[-1, 0] > 10) + int(a[-1, -1] > 10)
    if corners >= 1:
        return False
    alpha_frac = float((a > 20).mean())
    if alpha_frac > 0.48:
        return False
    opq = a > 120
    if not opq.any():
        return False
    rgb = arr[opq, :3]
    lum = rgb[:, 0] * 0.299 + rgb[:, 1] * 0.587 + rgb[:, 2] * 0.114
    sat = rgb.max(axis=1) - rgb.min(axis=1)
    return float(np.percentile(lum, 25)) >= 210.0 and float(np.median(sat)) < 35.0


def clean_translation(raw: str) -> str:
    txt = (raw or "").strip()
    if not txt or txt.startswith("EN<-"):
        return ""
    # Normalize "1 / 2" spacing in fractions like "체력 1 / 2" -> "체력 1/2"
    txt = re.sub(r"(\d)\s*/\s*(\d)", r"\1/\2", txt)
    txt = re.sub(r"\s*/\s*", "\n", txt)
    return txt.strip()


def load_jp_image(rec: dict) -> Image.Image:
    name = rec["name"]
    target_sz = (rec["w"], rec["h"])
    for cand in (ROOT / rec["jp_orig_path"], WORK_DIR / "in" / name):
        if cand.exists():
            im = Image.open(cand).convert("RGBA")
            if im.size == target_sz:
                return im
    # Fallback even if size differs slightly (will resize if needed)
    for cand in (ROOT / rec["jp_orig_path"], WORK_DIR / "in" / name):
        if cand.exists():
            return Image.open(cand).convert("RGBA").resize(target_sz, Image.Resampling.LANCZOS)
    raise FileNotFoundError(f"Missing jp_orig for {name}")


# ---------------------------------------------------------------------------
# Parameterized Preset Helpers with Auto y_center Sync
# ---------------------------------------------------------------------------

def render_preset_1_synced(text: str, jp_img: Image.Image) -> Image.Image:
    w, h = jp_img.size
    y_ratio = measure_jp_y_center_ratio(jp_img, default_ratio=0.475, lift_px=0.5)
    font_px = min(29.0, h * 0.56) if h >= 44 else h * 0.72
    weight = 790 if h >= 44 else 770
    # Split long lines when narrow and multi-word
    render_txt = text
    if "\n" not in render_txt and w >= 80 and h >= 48 and len(render_txt) >= 7 and " " in render_txt:
        # keep single line unless extreme squeeze would occur; test width first
        test_f = B.load_ko_font(int(round(font_px * B.SUPERSAMPLE)), weight=weight)
        tw = test_f.getlength(render_txt) / B.SUPERSAMPLE
        if tw > w * 1.38:
            words = render_txt.split(" ")
            best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
            render_txt = " ".join(words[:best]) + "\n" + " ".join(words[best:])
            font_px = min(font_px, h * 0.36)
    fill_mask, _, _ = B.render_text_mask_hr(
        render_txt,
        w,
        h,
        font_px=font_px,
        weight=weight,
        tracking_px=-0.75,
        max_width_ratio=0.88,
        y_center_ratio=y_ratio,
        line_gap_px=2.0,
    )
    return B.make_solid_layer((255, 255, 255), fill_mask)


def render_preset_2_synced(text: str, jp_img: Image.Image) -> Image.Image:
    w, h = jp_img.size
    y_ratio = measure_jp_y_center_ratio(jp_img, default_ratio=0.476, lift_px=0.5)
    fill_mask, stroke_mask, _ = B.render_text_mask_hr(
        text,
        w,
        h,
        font_px=h * 0.62,
        weight=820,
        tracking_px=-0.85,
        max_width_ratio=0.90,
        y_center_ratio=y_ratio,
        stroke_px=2.6,
    )
    sh_alpha = stroke_mask.transform((w, h), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.2))
    sh_alpha = Image.eval(sh_alpha, lambda p: int(p * 0.55))
    shadow = B.make_solid_layer((2, 24, 72), sh_alpha)
    stroke = B.make_solid_layer((2, 36, 104), stroke_mask)
    face = B.make_vertical_gradient(w, h, (255, 255, 255), (218, 222, 232), fill_mask)
    return B.alpha_composite_all(shadow, stroke, face)


def render_preset_3_synced(jp_img: Image.Image, text: str) -> Image.Image:
    w, h = jp_img.size
    arr = np.array(jp_img)
    cut_y = int(h * 0.66)
    arr[cut_y + 3 :, :, 3] = 0
    for yy, frac in enumerate((0.75, 0.45, 0.15)):
        if cut_y + yy < h:
            arr[cut_y + yy, :, 3] = (arr[cut_y + yy, :, 3].astype(np.float32) * frac).astype(np.uint8)
    icon_base = Image.fromarray(arr, "RGBA")

    fill_mask, stroke_mask, _ = B.render_text_mask_hr(
        text,
        w,
        h,
        font_px=22.0,
        weight=790,
        tracking_px=-0.75,
        max_width_ratio=0.88,
        y_center_ratio=0.792,
        stroke_px=2.3,
    )
    sh_alpha = stroke_mask.transform((w, h), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.5))
    sh_alpha = Image.eval(sh_alpha, lambda p: int(p * 0.72))
    shadow = B.make_solid_layer((0, 0, 0), sh_alpha)
    stroke = B.make_solid_layer((14, 14, 16), stroke_mask)
    face = B.make_vertical_gradient(w, h, (255, 254, 244), (222, 222, 224), fill_mask)
    return B.alpha_composite_all(icon_base, shadow, stroke, face)


def render_preset_4_synced(
    text: str,
    jp_img: Image.Image,
    pair_ref_img: Image.Image,
    *,
    active: bool,
    red_glow: bool = False,
) -> Image.Image:
    w, h = jp_img.size
    # Sync y_center and ink height to pair's reference jp_orig so active/inactive match cleanly
    y_ratio = measure_jp_y_center_ratio(pair_ref_img, default_ratio=0.476, lift_px=0.5)
    ink_h = measure_jp_ink_height(pair_ref_img, fallback=h * 0.54)

    render_txt = text
    # Auto 2-line wrap for narrow filter labels (e.g. "★1 시작" -> "★1\n시작")
    if "\n" not in render_txt and w < 85 and h >= 36 and " " in render_txt:
        parts = render_txt.split(" ", 1)
        render_txt = f"{parts[0]}\n{parts[1]}"

    if red_glow and not active:
        font_px = float(np.clip(ink_h * 0.90, 16.0, 22.5))
        fill_mask, _, _ = B.render_text_mask_hr(
            render_txt, w, h, font_px=font_px, weight=770, tracking_px=-0.6, max_width_ratio=0.88, y_center_ratio=y_ratio
        )
        dim = Image.eval(fill_mask, lambda p: int(p * 0.65))
        return B.make_solid_layer((255, 255, 255), dim)

    if red_glow and active:
        font_px = float(np.clip(ink_h * 0.90, 16.0, 22.5))
        fill_mask, stroke_mask, _ = B.render_text_mask_hr(
            render_txt,
            w,
            h,
            font_px=font_px,
            weight=790,
            tracking_px=-0.6,
            max_width_ratio=0.88,
            y_center_ratio=y_ratio,
            stroke_px=1.7,
        )
        glow_mask = stroke_mask.filter(ImageFilter.GaussianBlur(radius=4.0))
        glow_mask = Image.eval(glow_mask, lambda p: min(255, int(p * 1.9)))
        glow_outer = B.make_solid_layer((255, 16, 10), glow_mask)
        stroke = B.make_solid_layer((170, 14, 10), stroke_mask)
        face = B.make_solid_layer((255, 255, 255), fill_mask)
        return B.alpha_composite_all(glow_outer, stroke, face)

    if "\n" in render_txt:
        font_px = float(np.clip(h * 0.34, 13.0, 20.0))
    else:
        font_px = float(np.clip(ink_h * 0.88, 15.0, min(27.0, h * 0.56)))

    stroke_px = 1.6 if h <= 36 else (1.9 if not active else 2.1)
    if not active:
        fill_mask, stroke_mask, _ = B.render_text_mask_hr(
            render_txt,
            w,
            h,
            font_px=font_px,
            weight=770,
            tracking_px=-0.6,
            max_width_ratio=0.88,
            y_center_ratio=y_ratio,
            stroke_px=stroke_px,
            line_gap_px=2.0,
        )
        stroke = B.make_solid_layer((10, 10, 12), stroke_mask)
        face = B.make_vertical_gradient(w, h, (186, 178, 178), (144, 138, 138), fill_mask)
        return B.alpha_composite_all(stroke, face)
    else:
        fill_mask, stroke_mask, _ = B.render_text_mask_hr(
            render_txt,
            w,
            h,
            font_px=font_px,
            weight=790,
            tracking_px=-0.6,
            max_width_ratio=0.88,
            y_center_ratio=y_ratio,
            stroke_px=stroke_px,
            line_gap_px=2.0,
        )
        glow_mask = stroke_mask.filter(ImageFilter.GaussianBlur(radius=3.2))
        glow_mask = Image.eval(glow_mask, lambda p: min(255, int(p * 1.85)))
        glow = B.make_solid_layer((0, 66, 255), glow_mask)
        stroke = B.make_solid_layer((10, 74, 255), stroke_mask)
        face = B.make_vertical_gradient(w, h, (255, 255, 255), (235, 240, 255), fill_mask)
        return B.alpha_composite_all(glow, stroke, face)


# ---------------------------------------------------------------------------
# Route 7: Upgraded Style-Synced Erased / Transparent / Inpainted Renderer
# ---------------------------------------------------------------------------

def render_route7_synced(
    rec: dict,
    ko_text: str,
    jp_img: Image.Image,
    pair_ref_rec: dict,
    pair_ref_jp: Image.Image,
    ocr_boxes_db: dict,
    layouts: dict,
) -> tuple[Image.Image, dict]:
    name = rec["name"]
    ref_name = pair_ref_rec["name"]
    src_arr = np.array(jp_img)
    h, w = src_arr.shape[:2]
    a = src_arr[..., 3]

    # Locate boxes & masks from cached report or compute alpha fallback
    boxes = (ocr_boxes_db.get(name) or {}).get("boxes") or []
    mask_path = MASKS_DIR / name

    # Check if clean erased base already exists
    base_path = None
    if (ERASED_DIR / name).exists():
        base_path = ERASED_DIR / name
    elif (FINAL_LOCAL_DIR / name).exists():
        base_path = FINAL_LOCAL_DIR / name

    if base_path is not None:
        base = Image.open(base_path).convert("RGBA")
        if base.size != (w, h):
            base = base.resize((w, h), Image.Resampling.LANCZOS)
        e_arr = np.array(base)
        diff = np.abs(src_arr[..., :3].astype(np.int16) - e_arr[..., :3].astype(np.int16)).max(axis=2)
        text_mask = (diff > 28) & (a > 90)
        if text_mask.sum() < 10 and mask_path.exists():
            mk = np.array(Image.open(mask_path).convert("L").resize((w, h), Image.Resampling.NEAREST)) > 127
            text_mask = mk & (a > 90)
        is_transparent_clear = False
    else:
        # Build mask from cached ocrmask_all/masks or alpha bounding box
        if mask_path.exists():
            mk = np.array(Image.open(mask_path).convert("L").resize((w, h), Image.Resampling.NEAREST)) > 127
        else:
            mk = a > 60
        m_dil = cv2.dilate(mk.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        if boxes:
            region = np.zeros((h, w), np.uint8)
            for q in boxes:
                cv2.fillPoly(region, [np.array(q, np.int32)], 255)
            region = cv2.dilate(region, np.ones((7, 7), np.uint8)) > 0
            m_dil &= region

        # Ring test: check if text sits atop an opaque plate or floats on transparency
        ring = (cv2.dilate(m_dil.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0) & (~m_dil)
        ring_alpha = float(np.median(a[ring])) if ring.any() else 0.0

        if ring_alpha > 140.0:
            # Text is painted onto a plate/button: inpaint RGB and keep alpha
            rgb_clean = cv2.inpaint(src_arr[..., :3], m_dil.astype(np.uint8) * 255, 4, cv2.INPAINT_TELEA)
            out_arr = src_arr.copy()
            out_arr[..., :3] = rgb_clean
            base = Image.fromarray(out_arr, "RGBA")
            text_mask = (mk & (a > 90)) if (mk & (a > 90)).sum() >= 10 else (m_dil & (a > 90))
            is_transparent_clear = False
        else:
            # Text floats on transparency (pure label or icon beside floating text): clear text pixels
            out_arr = src_arr.copy()
            out_arr[m_dil] = 0
            # Also zero residual orphan semi-transparent pixels if entire sprite was text
            if (out_arr[..., 3] > 20).sum() < 0.08 * (a > 20).sum():
                out_arr[..., :] = 0
            base = Image.fromarray(out_arr, "RGBA")
            text_mask = (mk & (a > 90)) if (mk & (a > 90)).sum() >= 10 else (a > 60)
            is_transparent_clear = True

    if text_mask.sum() < 8:
        text_mask = a > 40
    if text_mask.sum() < 5:
        return jp_img.copy(), {"name": name, "route": "route7_empty_fallback"}

    # Detect text lines
    if boxes:
        xyxy = [[min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q) + 1, max(p[1] for p in q) + 1] for q in boxes]
        lines = L.lines_from(text_mask, xyxy, np.where(text_mask, 255, a).astype(np.uint8))
    else:
        lines = []
    if not lines:
        ys = np.where(text_mask.any(axis=1))[0]
        xs = np.where(text_mask.any(axis=0))[0]
        lines = [{"x0": int(xs.min()), "y0": int(ys.min()), "x1": int(xs.max()) + 1, "y1": int(ys.max()) + 1}]

    # Extract original JP typography style
    st = L.style_of(jp_img, text_mask)
    op = text_mask & (a > 120)
    if op.any():
        rgb_op = src_arr[op, :3].astype(np.float32)
        lum_op = rgb_op[:, 0] * 0.299 + rgb_op[:, 1] * 0.587 + rgb_op[:, 2] * 0.114
        sat_op = rgb_op.max(axis=1) - rgb_op.min(axis=1)
        # Prevent muddy gray outline on outline-free bright white labels
        if float(np.percentile(lum_op, 15)) >= 180.0 and float(np.median(sat_op)) < 45.0:
            st["fill_top"] = [255.0, 255.0, 255.0]
            st["fill_bot"] = [248.0, 250.0, 255.0]
            st["ow"] = 0.0
            st["glow"] = None

    gmin = min(ln["y1"] - ln["y0"] for ln in lines)
    if st["ow"] > 0:
        st["ow"] = min(st["ow"], max(0.9, 0.095 * gmin))

    # Layout calculation (shared across state pairs via pair_key + size)
    # Collapse literal \n back to single line if original JP only had 1 line, or split if 2+ lines
    if len(lines) >= 2:
        if "\n" in ko_text:
            ko_lines = [p.strip() for p in ko_text.split("\n") if p.strip()]
        else:
            ko_lines = L.split_two(ko_text.replace("\n", " "))
        use = lines[: len(ko_lines)]
        if len(ko_lines) > len(use):
            ko_lines = [" ".join(ko_lines)]
            use = [{"x0": min(l["x0"] for l in lines), "y0": min(l["y0"] for l in lines), "x1": max(l["x1"] for l in lines), "y1": max(l["y1"] for l in lines)}]
    else:
        ko_lines = [ko_text.replace("\n", " ").strip()]
        use = lines[:1]

    # Measure pair layout key from reference member
    lkey = (pair_key_for(name), ko_text, (w, h))
    lay = layouts.get(lkey)
    base_arr = np.array(base)
    keep_non_text = (base_arr[..., 3] > 20) & (~text_mask)

    plan = []
    scale = 0.94
    for ln, txt in zip(use, ko_lines):
        if not txt:
            continue
        hrows = np.where(st["hi"][ln["y0"] : ln["y1"]].any(axis=1))[0]
        gh = (int(hrows.max()) - int(hrows.min()) + 1) if len(hrows) >= 3 else (ln["y1"] - ln["y0"] - 2.0 * st["ow"])
        gh = max(8.0, float(gh))
        cx = (ln["x0"] + ln["x1"]) / 2.0
        # Apply -0.5px optical vertical lift matching KO_OFFICIAL
        cy = (ln["y0"] + ln["y1"]) / 2.0 - 0.5
        if len(use) == 1 and w >= 80 and h <= 70 and is_transparent_clear:
            # Ensure centered horizontally when pure floating label
            cx = w / 2.0

        # Estimate horizontal free span
        if is_transparent_clear and (base_arr[..., 3] > 20).sum() < 0.05 * w * h:
            max_w = max(8.0, w * 0.88 - 2.0 * st["ow"])
        else:
            cols = np.where(text_mask[ln["y0"] : ln["y1"]].any(axis=0))[0]
            span = (int(cols.max()) - int(cols.min()) + 1) if len(cols) else (ln["x1"] - ln["x0"])
            if not is_transparent_clear and keep_non_text[ln["y0"] : ln["y1"]].any():
                max_w = max(8.0, min(max(span * 1.15, (ln["x1"] - ln["x0"]) * 1.12), w * 0.84) - 2.0 * st["ow"])
            else:
                max_w = max(8.0, min(w * 0.88, max(span * 1.25, w * 0.72)) - 2.0 * st["ow"])

        # Bold KO_OFFICIAL weight (760..810)
        raw_wt = L.weight_for(st["stroke"], gh)
        weight = int(np.clip(max(760, raw_wt), 750, 820))
        if gh < 18:
            weight = 750
        plan.append((txt, gh * scale, max_w, weight, cx, cy))

    if lay is None:
        sizes = [L.fit_size(t, tgh, mw, wt) for t, tgh, mw, wt, _, _ in plan]
        lay = {
            "size": min(s for s, _ in sizes) if sizes else 14.0,
            "squeeze": min(q for _, q in sizes) if sizes else 1.0,
            "centres": [(cx, cy) for *_, cx, cy in plan],
            "weights": [p[3] for p in plan],
        }
        layouts[lkey] = lay

    out = base.copy()
    for (txt, *_), (cx, cy), w8 in zip(plan, lay["centres"], lay["weights"]):
        if st["ow"] <= 0.05:
            # Pure fill without outline (matching KO_OFFICIAL)
            f = L.font(lay["size"] * L.SS, w8)
            b = L.ink_box(txt, lay["size"] * L.SS, w8)
            iw, ih = max(1, b[2] - b[0]), max(1, b[3] - b[1])
            pad = 12 * L.SS
            tile = Image.new("L", (iw + 2 * pad, ih + 2 * pad), 0)
            ImageDraw.Draw(tile).text((pad - b[0], pad - b[1]), txt, font=f, fill=255)
            if lay["squeeze"] < 0.999:
                tile = tile.resize((max(1, int(tile.width * lay["squeeze"])), tile.height), Image.LANCZOS)
            fillm = np.array(tile).astype(np.float32) / 255.0
            th, tw = fillm.shape
            rows = np.where(fillm.max(1) > 0.5)[0]
            if len(rows):
                t = np.clip((np.arange(th) - rows.min()) / max(1, rows.max() - rows.min()), 0, 1)[:, None, None]
            else:
                t = np.linspace(0, 1, th, dtype=np.float32)[:, None, None]
            top = np.array(st["fill_top"], np.float32)
            bot = np.array(st["fill_bot"], np.float32)
            grad = np.clip(top * (1 - t) + bot * t, 0, 255)
            rgba = np.zeros((th, tw, 4), np.uint8)
            rgba[..., :3] = np.broadcast_to(grad, (th, tw, 3)).astype(np.uint8)
            rgba[..., 3] = np.clip(fillm * 255.0, 0, 255).astype(np.uint8)
            tile_rgba = Image.fromarray(rgba, "RGBA")
            small = tile_rgba.resize((max(1, round(tw / L.SS)), max(1, round(th / L.SS))), Image.LANCZOS)
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            ink_cx = (pad + iw / 2.0) * (lay["squeeze"] if lay["squeeze"] < 0.999 else 1.0) / L.SS
            ink_cy = (pad + ih / 2.0) / L.SS
            layer.paste(small, (int(round(cx - ink_cx)), int(round(cy - ink_cy))))
        else:
            layer = L.render_line((w, h), txt, lay["size"], w8, lay["squeeze"], cx, cy, st)
            ang = 0.0
            if boxes:
                import math
                q = min(boxes, key=lambda q: abs(sum(p[1] for p in q) / 4.0 - cy))
                (x0, y0), (x1, y1), (x2, y2) = q[0], q[1], q[2]
                bw_box, bh_box = math.hypot(x1 - x0, y1 - y0), math.hypot(x2 - x1, y2 - y1)
                c_ang = -math.degrees(math.atan2(y1 - y0, x1 - x0))
                if 5.0 <= abs(c_ang) <= 45.0 and bw_box >= 2.0 * bh_box:
                    ang = c_ang
            if ang:
                layer = layer.rotate(ang, resample=Image.BICUBIC, center=(cx, cy))
        out.alpha_composite(layer)

    if not is_transparent_clear:
        res = np.array(out)
        res[..., 3] = a  # preserve exact original plate silhouette alpha
        out = Image.fromarray(res, "RGBA")

    return out, {"name": name, "route": "route7", "transparent_clear": is_transparent_clear, "ko": ko_text, "ow": round(st["ow"], 2)}


# ---------------------------------------------------------------------------
# Special D-mismatch Icon Pair Renderer (Resolves remaining cross-lang pairs)
# ---------------------------------------------------------------------------

def render_d_mismatch_sprite(rec: dict, ko_text: str, jp_img: Image.Image, ocr_boxes_db: dict) -> Image.Image:
    name = rec["name"]
    w, h = jp_img.size
    if name.startswith("campaignAnnounce_1-"):
        # Transparent pill / text badge
        arr = np.array(jp_img)
        a = arr[..., 3]
        ys = np.where((a > 40).any(axis=1))[0]
        y_rat = ((ys[0] + ys[-1]) / 2.0 - 0.5) / h if len(ys) else 0.48
        active = name.endswith("-on.png")
        fill_m, stroke_m, _ = B.render_text_mask_hr(
            ko_text, w, h, font_px=15.0, weight=790, tracking_px=-0.5, max_width_ratio=0.88, y_center_ratio=y_rat, stroke_px=1.6
        )
        glow_m = Image.eval(stroke_m.filter(ImageFilter.GaussianBlur(radius=2.5)), lambda p: min(255, int(p * (2.0 if active else 0.8))))
        glow = B.make_solid_layer((255, 160, 20) if active else (40, 20, 10), glow_m)
        stroke = B.make_solid_layer((140, 20, 10) if active else (35, 25, 25), stroke_m)
        face = B.make_vertical_gradient(w, h, (255, 255, 255), (255, 232, 160) if active else (225, 225, 225), fill_m)
        return B.alpha_composite_all(glow, stroke, face)

    # Icon square/badge with bottom caption
    boxes = (ocr_boxes_db.get(name) or {}).get("boxes") or []
    # For state 1 (pressed=False) vs state 2 (pressed=True), configure caption zone
    if name.startswith("batchselection_party_icon"):
        cut_y, end_y, y_rat = 64, 92, 0.715
        stroke_rgb, glow_rgb = (18, 68, 28), (40, 210, 75)
        font_px = 18.0
    elif name.startswith("quest_iconButton_party"):
        cut_y, end_y, y_rat = 84, 114, 0.755
        stroke_rgb, glow_rgb = (85, 28, 6), (245, 95, 20)
        font_px = 19.0
    elif name.startswith("paste_party_icon"):
        cut_y, end_y, y_rat = 65, 96, 0.735
        stroke_rgb, glow_rgb = (18, 52, 92), (40, 145, 235)
        font_px = 16.0
    elif name.startswith("mypage_icon_tower_event"):
        cut_y, end_y, y_rat = 48, 82, 0.67
        stroke_rgb, glow_rgb = (24, 34, 74), (60, 130, 255)
        font_px = 16.5
    else:  # mypage_icon_wiki*
        cut_y = int(h * 0.62)
        end_y = int(h * 0.89)
        y_rat = 0.755
        stroke_rgb, glow_rgb = (30, 32, 54), (90, 140, 255)
        font_px = 17.5

    # Clean bottom caption band via selective OpenCV Telea inpaint (preserve alpha & top icon)
    arr = np.array(jp_img)
    hsv = cv2.cvtColor(arr[..., :3], cv2.COLOR_RGB2HSV)
    val, sat, a = hsv[..., 2], hsv[..., 1], arr[..., 3]
    tmask = np.zeros((h, w), dtype=np.uint8)
    roi = ((val > 170) & (sat < 120) & (a > 100)) | ((val < 58) & (a > 160))
    tmask[cut_y:end_y, 6 : w - 6] = roi[cut_y:end_y, 6 : w - 6].astype(np.uint8) * 255
    tmask = cv2.dilate(tmask, np.ones((5, 5), np.uint8), iterations=1)
    rgb_clean = cv2.inpaint(arr[..., :3], tmask, 4, cv2.INPAINT_TELEA)
    base_arr = arr.copy()
    base_arr[..., :3] = rgb_clean
    base = Image.fromarray(base_arr, "RGBA")

    fill_m, stroke_m, _ = B.render_text_mask_hr(
        ko_text,
        w,
        h,
        font_px=font_px,
        weight=790,
        tracking_px=-0.6,
        max_width_ratio=0.86,
        y_center_ratio=y_rat,
        stroke_px=2.1,
    )
    active = is_active_state(name)
    if active:
        glow_m = Image.eval(stroke_m.filter(ImageFilter.GaussianBlur(radius=3.5)), lambda p: min(255, int(p * 1.9)))
        out = B.alpha_composite_all(
            base,
            B.make_solid_layer((255, 255, 255), glow_m),
            B.make_solid_layer((66, 72, 84), stroke_m),
            B.make_solid_layer((255, 255, 255), fill_m),
        )
    else:
        glow_m = Image.eval(stroke_m.filter(ImageFilter.GaussianBlur(radius=3.0)), lambda p: min(255, int(p * 1.6)))
        out = B.alpha_composite_all(
            base,
            B.make_solid_layer(glow_rgb, glow_m),
            B.make_solid_layer(stroke_rgb, stroke_m),
            B.make_vertical_gradient(w, h, (255, 255, 255), (232, 236, 240), fill_m),
        )
    res = np.array(out)
    res[..., 3] = np.maximum(a, res[..., 3])
    return Image.fromarray(res, "RGBA")


# ---------------------------------------------------------------------------
# Verification Sheet Renderer
# ---------------------------------------------------------------------------

def write_verification_sheet(rendered_map: dict[str, Image.Image], catalog_by_name: dict[str, dict]) -> None:
    mid_base = B.find_first(JP_ORIG_DIR, "button_middle1.png")
    mid_long_base = B.find_first(JP_ORIG_DIR, "button_middle_long1.png")
    mini_long_base = B.find_first(JP_ORIG_DIR, "button_mini_long1.png") or mid_base
    mid_vlong_base = B.find_first(JP_ORIG_DIR, "button_middle_verylong1.png")

    sample_specs = [
        ("middlebutton_label_buy.png (참고: 정식판)", "정식 KO_OFFICIAL 기준", "middlebutton_label_buy.png", mid_long_base),
        ("middlebutton_label_acquisition.png", "Preset 1: y_center 자동 동기화 (-0.5px 보정)", "middlebutton_label_acquisition.png", mid_long_base),
        ("middlebutton_label_classup.png", "Preset 1: 구형 unit_review -> 정식 스타일", "middlebutton_label_classup.png", mid_long_base),
        ("middlebutton_label_flick.png", "Preset 1: APK 미번역(JP) 신규 한글화", "middlebutton_label_flick.png", mid_long_base),
        ("middlebutton_verylong_label_batchdownload.png", "Preset 1: 일괄 다운로드 (250x52)", "middlebutton_verylong_label_batchdownload.png", mid_vlong_base),
        ("minibutton_label_review.png", "Preset 1: 리뷰 작성 (132x24)", "minibutton_label_review.png", mini_long_base),
        ("largebutton_label_evo.png", "Preset 3: 상단 아이콘 유지 + 하단 캡션 위로 1.5px 보정", "largebutton_label_evo.png", None),
        ("sort_label_rare1start_s1.png", "Preset 4: 상태쌍 불일치 해결 (_s1 비활성)", "sort_label_rare1start_s1.png", None),
        ("sort_label_rare1start_s2.png", "Preset 4: 상태쌍 불일치 해결 (_s2 활성 네온)", "sort_label_rare1start_s2.png", None),
        ("tabNavi_txt-ability-off.png", "Preset 4: 탭 내비 -off / -on 불일치 해결", "tabNavi_txt-ability-on.png", None),
        ("gacha_boxtab_green_1_1.png", "Preset 5: 가챠 그린박스 _1 (활성)", "gacha_boxtab_green_1_1.png", None),
        ("gacha_boxtab_green_1_2.png", "Preset 5: 가챠 그린박스 _2 (JP잔존->통일)", "gacha_boxtab_green_1_2.png", None),
        ("achieve_tab_achieve_1.png", "Route 7: 기존 EN_TEMP 탭 -> 지운 베이스 + Bold KO", "achieve_tab_achieve_1.png", None),
        ("battle_com_item_btn1.png", "Route 7: 불투명 베이크드 버튼 인페인트+KO", "battle_com_item_btn1.png", None),
        ("quest_iconButton_party2.png", "D-Pair: 상태쌍 불일치 아이콘 해결 (_2 눌림)", "quest_iconButton_party2.png", None),
    ]

    width, pad, header_h, row_h = 1760, 18, 64, 146
    total_h = pad + header_h + len(sample_specs) * (row_h + 8) + pad
    canvas = Image.new("RGBA", (width, total_h), (16, 18, 24, 255))
    draw = ImageDraw.Draw(canvas)
    f_h1 = B.load_ui_font(22, bold=True)
    f_sub = B.load_ui_font(13, bold=False)
    f_row = B.load_ui_font(13, bold=True)
    f_meta = B.load_ui_font(11, bold=False)

    draw.text((pad, pad), "07. Track A+B Batch Verification — Vertical Center Sync & Unification", font=f_h1, fill=(244, 247, 252))
    draw.text((pad, pad + 30), "jp_orig y_center 자동 동기화 (-0.5px) + 비텍스트 162건 일판 복원 + ~1,300건 일괄 생성 결과 검증", font=f_sub, fill=(172, 182, 200))

    y = pad + header_h
    col_w, col_gap = 408, 14
    for title, note, fname, comp_base in sample_specs:
        draw.rounded_rectangle((pad, y, width - pad, y + row_h), radius=6, fill=(24, 27, 35, 255), outline=(54, 60, 76), width=1)
        draw.text((pad + 12, y + 7), title, font=f_row, fill=(236, 241, 248))
        draw.text((pad + 440, y + 8), note, font=f_meta, fill=(176, 188, 208))

        rec = catalog_by_name.get(fname)
        jp_im = load_jp_image(rec) if rec else None
        cur_p = B.find_first(CUR_DIR, fname)
        cur_im = Image.open(cur_p).convert("RGBA") if cur_p else None
        new_im = rendered_map.get(fname) or cur_im
        comp_im = B.composite_on_base(comp_base, new_im) if (comp_base and new_im) else new_im

        cols = [
            ("JP 원본", jp_im),
            ("이전 빌드 (CUR)", cur_im),
            ("신규 생성 (보정후)", new_im),
            ("버튼 베이스 합성 / 미리보기", comp_im),
        ]
        for c_idx, (c_lbl, c_img) in enumerate(cols):
            cx = pad + 12 + c_idx * (col_w + col_gap)
            cy = y + 30
            draw.text((cx, cy), c_lbl, font=f_meta, fill=(180, 224, 175) if c_idx >= 2 else (188, 196, 210))
            B.paste_fit(canvas, c_img, (cx, cy + 16, cx + col_w, cy + 106), max_scale=1.6)
        y += row_h + 8

    VERIFY_SHEET_PATH.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(VERIFY_SHEET_PATH, optimize=True)


# ---------------------------------------------------------------------------
# Main Batch Pipeline
# ---------------------------------------------------------------------------

def main() -> int:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    ocr_list = json.loads(OCR_PATH.read_text(encoding="utf-8"))
    ocr_by_name = {row["name"]: row for row in ocr_list}
    ocr_boxes_db = json.loads(OCR_BOXES_PATH.read_text(encoding="utf-8")) if OCR_BOXES_PATH.exists() else {}
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {}

    # 1. Generate keep_jp_bases.json (162 non-text / JP-identical official sprites)
    keep_jp_bases = sorted(
        {r["name"] for r in catalog if r.get("sub_origin") in ("official_non_text_base", "official_identical_to_jp")}
    )
    KEEP_JP_BASES_PATH.write_text(json.dumps(keep_jp_bases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 2. Remove symbol / orig-EN collisions & false OCR hits from manifest
    active_keys_ci = {k.lower() for k in manifest if k not in REMOVE_STALE_LABELS}
    removed_manifest = []
    for k in sorted(REMOVE_STALE_LABELS):
        if k in manifest:
            manifest.pop(k)
            removed_manifest.append(k)
        p = LABELS_DIR / k
        if p.exists() and k.lower() not in active_keys_ci:
            p.unlink()

    # 3. Build unified Korean translation lookup & propagate across state pairs
    ko_map: dict[str, str] = {}
    for k, v in manifest.items():
        ct = clean_translation((v or {}).get("translation", ""))
        if ct:
            ko_map[k] = ct
    for row in ocr_list:
        ct = clean_translation(row.get("ko", ""))
        if ct and row["name"] not in ko_map:
            ko_map[row["name"]] = ct
    for r in catalog:
        n = r["name"]
        if n not in ko_map:
            ct = clean_translation(r.get("ko_translation") or "") or clean_translation(r.get("ocr_ko_hint") or "")
            if ct:
                ko_map[n] = ct
    for n, txt in EXPLICIT_TRANSLATIONS.items():
        ko_map[n] = txt

    # Propagate translations across pair_key
    pair_to_ko: dict[str, str] = {}
    for n, txt in ko_map.items():
        pk = pair_key_for(n)
        if pk not in pair_to_ko:
            pair_to_ko[pk] = txt

    catalog_by_name: dict[str, dict] = {}
    for r in catalog:
        # Prefer common.cpk / resources.cpk entry if duplicated
        n = r["name"]
        if n not in catalog_by_name or r["source"] in ("common.cpk", "resources.cpk"):
            catalog_by_name[n] = r

    # Collect pair reference records (state 1 preferred)
    pair_refs: dict[str, dict] = {}
    for r in catalog_by_name.values():
        if r["source"] not in ("common.cpk", "resources.cpk"):
            continue
        pk = pair_key_for(r["name"])
        if pk not in pair_refs or (not is_active_state(r["name"]) and is_active_state(pair_refs[pk]["name"])):
            pair_refs[pk] = r

    # 4. Select Track A+B targets + D-pair mismatches (in stable pair order)
    targets: list[dict] = []
    seen_names: set[str] = set()
    for r in catalog:
        if r["source"] not in ("common.cpk", "resources.cpk"):
            continue
        n = r["name"]
        if n in seen_names:
            continue
        in_abc = (
            r["category"] in ("A_label_overlay", "B_baked_button", "C_tab_button")
            and r["status"] in ("KO_LABELS", "EN_TEMP", "JP_REMAINING")
            and r["sub_origin"] not in ("official_direct", "official_relocated")
        )
        in_d_pair = n in MANUAL_D_PAIR_NAMES
        if in_abc or in_d_pair:
            seen_names.add(n)
            targets.append(r)

    targets.sort(key=lambda r: (pair_key_for(r["name"]), 1 if is_active_state(r["name"]) else 0, r["name"]))

    # Cache boxtab master plates
    boxtab_plates: dict[str, Image.Image] = {}
    for col in ("green", "red"):
        for st_idx in ("1", "2"):
            ref_n = f"gacha_boxtab_{col}_1_{st_idx}.png"
            ref_rec = catalog_by_name.get(ref_n)
            if ref_rec:
                p = ROOT / ref_rec["jp_orig_path"]
                boxtab_plates[f"{col}_{st_idx}"] = B.make_clean_boxtab_plate(p)

    LABELS_DIR.mkdir(parents=True, exist_ok=True)
    route_counts = Counter()
    errors: list[dict] = []
    missing_ko: list[str] = []
    rendered_map: dict[str, Image.Image] = {}
    layouts: dict = {}

    for rec in targets:
        n = rec["name"]
        pk = pair_key_for(n)
        ko_text = ko_map.get(n) or pair_to_ko.get(pk) or ""
        if not ko_text:
            missing_ko.append(n)
            continue

        try:
            jp_img = load_jp_image(rec)
            ref_rec = pair_refs.get(pk, rec)
            ref_jp = jp_img if ref_rec is rec else load_jp_image(ref_rec)

            if n in MANUAL_D_PAIR_NAMES:
                out_img = render_d_mismatch_sprite(rec, ko_text, jp_img, ocr_boxes_db)
                route = "preset6_d_pair"
            elif re.match(r"^gacha_boxtab_(green|red)_[1-5]_[12]\.png$", n):
                m_bt = re.match(r"^gacha_boxtab_(green|red)_([1-5])_([12])\.png$", n)
                col, idx_s, state_s = m_bt.group(1), m_bt.group(2), m_bt.group(3)
                plate = boxtab_plates[f"{col}_{state_s}"]
                active = state_s == "1"  # boxtab _1 is active glow, _2 is inactive!
                stroke_rgb = (8, 42, 30) if col == "green" else (54, 14, 10)
                glow_rgb = ((32, 160, 120) if col == "green" else (200, 60, 40)) if active else None
                out_img = B.render_preset_5_master_plate(
                    ko_text,
                    plate,
                    stroke_rgb=stroke_rgb,
                    font_px=22.0 if active else 20.5,
                    y_center_ratio=0.475,
                    glow_rgb=glow_rgb,
                )
                route = "preset5_boxtab"
            elif re.match(r"^tabNavi_txt-.*-(on|off)\.png$", n):
                out_img = render_preset_4_synced(ko_text, jp_img, ref_jp, active=n.endswith("-on.png"), red_glow=True)
                route = "preset4_tabnavi"
            elif re.match(r"^sort_label_.*_[sl][12]\.png$", n):
                out_img = render_preset_4_synced(ko_text, jp_img, ref_jp, active=is_active_state(n), red_glow=False)
                route = "preset4_sort"
            elif re.match(r"^exlargebutton_label_", n) and is_pure_white_label(jp_img) is False:
                out_img = render_preset_2_synced(ko_text, jp_img)
                route = "preset2_exlarge"
            elif n.startswith("largebutton_label_") and jp_img.size == (180, 120):
                out_img = render_preset_3_synced(jp_img, ko_text)
                route = "preset3_large_icon_top"
            elif PURE_WHITE_PREFIX_RE.match(n) and is_pure_white_label(jp_img):
                out_img = render_preset_1_synced(ko_text, jp_img)
                route = "preset1_white_alpha"
            else:
                out_img, _ = render_route7_synced(rec, ko_text, jp_img, ref_rec, ref_jp, ocr_boxes_db, layouts)
                route = "route7_style_synced"

            out_path = LABELS_DIR / n
            out_img.save(out_path, optimize=True)
            sha = hashlib.sha256(out_path.read_bytes()).hexdigest()
            manifest[n] = {"translation": ko_text.replace("\n", " / "), "sha256": sha}
            rendered_map[n] = out_img
            route_counts[route] += 1
        except Exception as exc:
            errors.append({"name": n, "error": repr(exc)})

    # Recompute hashes for all remaining manifest entries (guards case-insensitive collisions on NTFS)
    for k in list(manifest.keys()):
        p = LABELS_DIR / k
        if p.exists():
            manifest[k]["sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()

    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    write_verification_sheet(rendered_map, catalog_by_name)

    report = {
        "keep_jp_bases_count": len(keep_jp_bases),
        "removed_stale_manifest_keys": removed_manifest,
        "targets_total": len(targets),
        "rendered_total": sum(route_counts.values()),
        "route_counts": dict(route_counts),
        "missing_ko": missing_ko,
        "errors": errors,
        "manifest_total": len(manifest),
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
