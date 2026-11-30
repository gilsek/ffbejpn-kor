#!/usr/bin/env python3
"""Generate diagnostic and review contact sheets for all Korean/remaining UI sprites.

Outputs (under build/out/button_sprites/sheets/):
  13_two_line_and_equipfav_diagnosis.png
      - Detailed pixel/layout diagnosis of middlebutton_label_equipfav.png (why it appears
        horizontally squished and vertically separated in-game)
      - All 15 two-line labels from Steps 1/2/4 + middleButton_label_delete.png case-collision check
  14_remaining_pure_text_labels_p1..pN.png
      - Remaining pure floating transparent text labels outside Steps 1~4
        (sort_label_*, tabNavi_txt-*, pure A_label_overlay, non-catalog OCR unit/fellow labels)
  15_bg_C_tab_buttons_all.png
      - All 94 C_tab_button sprites (background-bearing tabs for image_gen)
  16_bg_B_baked_buttons_all.png
      - All 115 B_baked_button sprites (baked button+icon+text for image_gen)
  17_bg_D_icon_menu_banners_p1..p2.png
      - All 181 D_icon_menu_banner_btn sprites (icon+text/banner buttons for image_gen)
  18_bg_A_plates_and_badges_p1..pN.png
      - All 375 background/icon-bearing A_label_overlay sprites + 12 unpinned unit UI sprites
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_style_benchmark as B  # noqa: E402
import render_step1_middlebuttons as S1  # noqa: E402
import render_step2_3_button_labels as S23  # noqa: E402
import render_step4_official_buttons as S4  # noqa: E402

CATALOG_PATH = ROOT / "build/out/button_sprites/catalog.json"
LABELS_MANIFEST_PATH = ROOT / "translations/ui-ko/sprites/labels_manifest.json"
LABELS_DIR = ROOT / "translations/ui-ko/sprites/labels"
OCR_PATH = ROOT / "build/out/sprite_work/ocr.json"
UNIT_REVIEW_PATH = ROOT / "translations/ui-ko/sprites/unit_ui_review.json"
ACTUAL_UNIT_INV_PATH = ROOT / "build/out/ko_ui_labels/unit-detail/review.json"
SPRITE_WORK_IN = ROOT / "build/out/sprite_work/in"
ERASED_DIR = ROOT / "build/out/button_bases/erased"
FINAL_LOCAL_DIR = ROOT / "build/out/sprite_work/ocrmask_all/final_local"
MASKS_DIR = ROOT / "build/out/sprite_work/ocrmask_all/masks"
SHEETS_DIR = ROOT / "build/out/button_sprites/sheets"
KO_GAME_FONT = ROOT / "build/out/ko_font/ko_game_font.ttf"


def load_cjk_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load merged Hangul+JP font so JP kanji/kana and KO text both render without tofu boxes."""
    if KO_GAME_FONT.exists():
        return ImageFont.truetype(str(KO_GAME_FONT), size=size)
    return B.load_ui_font(size, bold=False)


def load_lookups() -> tuple[list[dict], dict[str, dict], dict[str, dict], dict[str, dict], dict[str, dict]]:
    """Load catalog, manifests, OCR, and unit review lookups."""
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    cat_by_name = {r["name"]: r for r in catalog}
    manifest_raw = json.loads(LABELS_MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest = manifest_raw.get("entries", manifest_raw) if isinstance(manifest_raw, dict) else {}
    ocr_list = json.loads(OCR_PATH.read_text(encoding="utf-8"))
    ocr_by_name = {r["name"]: r for r in ocr_list if isinstance(r, dict) and r.get("name")}
    unit_rev_raw = json.loads(UNIT_REVIEW_PATH.read_text(encoding="utf-8"))
    unit_rev = unit_rev_raw.get("translations", {})
    return catalog, cat_by_name, manifest, ocr_by_name, unit_rev


def resolve_jp_image(name: str, cat_entry: dict | None = None) -> Image.Image | None:
    """Resolve the untouched JP original PNG for a sprite name."""
    candidates: list[Path] = []
    if cat_entry and cat_entry.get("jp_orig_path"):
        candidates.append(ROOT / cat_entry["jp_orig_path"])
    candidates.append(SPRITE_WORK_IN / name)
    for sub in ("A_label_overlay", "B_baked_button", "C_tab_button", "D_icon_menu_banner_btn"):
        candidates.append(ROOT / "build/out/button_sprites/jp_orig" / sub / name)
    for p in candidates:
        if p.exists():
            return Image.open(p).convert("RGBA")
    return None


def resolve_cur_image(name: str, cat_entry: dict | None = None) -> tuple[Image.Image | None, str]:
    """Resolve the latest current image on disk (labels/ takes precedence over snapshot current_path)."""
    lbl_p = LABELS_DIR / name
    if lbl_p.exists():
        return Image.open(lbl_p).convert("RGBA"), "labels/"
    if cat_entry and cat_entry.get("current_path"):
        cp = ROOT / cat_entry["current_path"]
        if cp.exists():
            return Image.open(cp).convert("RGBA"), cat_entry.get("status", "CUR")
    return None, "NONE"


def resolve_texts(
    name: str,
    cat_entry: dict | None,
    manifest: dict[str, dict],
    ocr_by_name: dict[str, dict],
    unit_rev: dict[str, dict],
) -> tuple[str, str]:
    """Return (ja_text, ko_text) best guess from available dictionaries."""
    u = unit_rev.get(name, {})
    o = ocr_by_name.get(name, {})
    m = manifest.get(name, {}) if isinstance(manifest.get(name), dict) else {}
    c = cat_entry or {}

    ja = u.get("ja") or o.get("ja") or c.get("ocr_ja") or ""
    m_trans = str(m.get("translation") or "").strip()
    has_hangul = bool(re.search(r"[\uac00-\ud7af]", m_trans))

    if m_trans and not m_trans.startswith("EN<-") and has_hangul:
        ko = m_trans
    else:
        c_ko = str(c.get("ko_translation") or "").strip()
        if c_ko.startswith("EN<-"):
            c_ko = ""
        ko = (
            u.get("ko")
            or o.get("ko")
            or c_ko
            or str(c.get("ocr_ko_hint") or "").strip()
            or (m_trans if not m_trans.startswith("EN<-") else "")
        )
    return str(ja).replace("\n", " "), str(ko).replace("\n", " / ")


def get_step1_to_4_names(catalog: list[dict]) -> set[str]:
    """Collect the exact set of 311 pure-text button labels unified in Steps 1~4."""
    s1 = {
        r["name"]
        for r in catalog
        if r.get("source") in ("common.cpk", "resources.cpk")
        and re.match(r"^(middlebutton_|middleButton_).*labe", r["name"], re.I)
        and (r.get("sub_origin") in S1.TARGET_SUB_ORIGINS or r["name"] == "middlebutton_label_return.png")
    }
    s2 = {
        r["name"]
        for r in catalog
        if r.get("source") in ("common.cpk", "resources.cpk")
        and r.get("sub_origin") in S23.TARGET_SUB_ORIGINS
        and S23.GROUP_A_RE.match(r["name"])
    }
    s3 = {
        r["name"]
        for r in catalog
        if r.get("source") in ("common.cpk", "resources.cpk")
        and r.get("sub_origin") in S23.TARGET_SUB_ORIGINS
        and not S23.GROUP_A_RE.match(r["name"])
        and ((r["name"].startswith("largebutton_label_") and r.get("h", 0) <= 64) or r["name"].startswith(S23.GROUP_B_PREFIXES))
    }
    s4 = set(S4.GROUP_M.keys()) | set(S4.GROUP_S.keys()) | set(S4.GROUP_L.keys())
    return s1 | s2 | s3 | s4


def classify_has_bg_or_icon(name: str, jp_im: Image.Image) -> bool:
    """Return True if sprite has an opaque plate, frame, or non-text icon requiring image_gen."""
    if (ERASED_DIR / name).exists() or (FINAL_LOCAL_DIR / name).exists():
        return True
    arr = np.array(jp_im)
    a = arr[..., 3]
    mp = MASKS_DIR / name
    if mp.exists():
        mk = np.array(Image.open(mp).convert("L").resize(jp_im.size, Image.Resampling.NEAREST)) > 127
        non_text = int(((a > 40) & (~mk)).sum())
        tot = int((a > 40).sum())
        return non_text > 0.15 * tot and non_text > 50
    return True


def measure_ink_stats(im: Image.Image) -> tuple[int, int, int]:
    """Return (ink_w, ink_h, max_vertical_gap_px) for alpha>40."""
    a = np.array(im.convert("RGBA"))[..., 3] > 40
    ys, xs = np.where(a)
    if len(ys) == 0:
        return 0, 0, 0
    rows = np.where(a.any(axis=1))[0]
    gaps = [int(rows[i + 1] - rows[i] - 1) for i in range(len(rows) - 1) if rows[i + 1] - rows[i] > 1]
    return int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1), (max(gaps) if gaps else 0)


def truncate_text(txt: str, max_chars: int = 34) -> str:
    return txt if len(txt) <= max_chars else txt[: max_chars - 1] + "…"


# ---------------------------------------------------------------------------
# Sheet 13: equipfav Diagnosis + All 15 Two-Line Labels + Case Collision
# ---------------------------------------------------------------------------

def build_sheet_13_diagnosis(
    cat_by_name: dict[str, dict],
    manifest: dict[str, dict],
) -> Path:
    """Build diagnostic sheet explaining middlebutton_label_equipfav.png and all 15 2-line labels."""
    out_path = SHEETS_DIR / "13_two_line_and_equipfav_diagnosis.png"
    f_h1 = B.load_ui_font(20, bold=True)
    f_h2 = B.load_ui_font(15, bold=True)
    f_bd = B.load_ui_font(12, bold=True)
    f_sm = B.load_ui_font(11, bold=False)

    # Top diagnostic block
    equip_base_p = ROOT / "build/out/button_sprites/jp_orig/B_baked_button/unit_equip_button1.png"
    equip_base = Image.open(equip_base_p).convert("RGBA")  # 170x72
    jp_fav = resolve_jp_image("middlebutton_label_equipfav.png", cat_by_name.get("middlebutton_label_equipfav.png"))
    ko_fav = Image.open(LABELS_DIR / "middlebutton_label_equipfav.png").convert("RGBA")

    # Simulate exact 118x52 layout node resize (layout_unit_detail_common.csv: 45,302,118,52)
    jp_fav_118 = jp_fav.resize((118, 52), Image.Resampling.LANCZOS)
    ko_fav_118 = ko_fav.resize((118, 52), Image.Resampling.LANCZOS)
    jp_comp_118 = B.composite_on_base(equip_base_p, jp_fav_118)
    ko_comp_118 = B.composite_on_base(equip_base_p, ko_fav_118)

    # Collect all 15 two-line labels from Steps 1, 2, 4
    two_line_items: list[tuple[str, str, str]] = []
    for n, t in S1.TWO_LINE_KO.items():
        two_line_items.append(("Step1", n, t))
    for n, t in S23.TWO_LINE_KO_A.items():
        two_line_items.append(("Step2", n, t))
    for n, t in {**S4.GROUP_M, **S4.GROUP_S, **S4.GROUP_L}.items():
        if "\n" in t:
            two_line_items.append(("Step4", n, t))

    mid_base = B.find_first(ROOT / "build/out/button_sprites/jp_orig", "button_middle1.png")
    mid_long_base = B.find_first(ROOT / "build/out/button_sprites/jp_orig", "button_middle_long1.png")
    mini_long_base = B.find_first(ROOT / "build/out/button_sprites/jp_orig", "button_mini_long1.png")
    exlarge_base = B.find_first(ROOT / "build/out/button_sprites/jp_orig", "button_exlarge1.png")

    width = 1860
    pad = 18
    diag_h = 330
    cols = 2
    card_w = (width - pad * 2 - 16) // cols
    row_h = 84
    n_rows = (len(two_line_items) + cols - 1) // cols
    footer_h = 68
    total_h = pad + 64 + diag_h + 44 + n_rows * row_h + footer_h + pad

    canvas = Image.new("RGBA", (width, total_h), (16, 19, 25, 255))
    draw = ImageDraw.Draw(canvas)

    draw.text((pad, pad), "13. 한국어 라벨 완성도 진단 — '즐겨찾기 / 장비' 뭉개짐 원인 & 2줄 라벨 15개 전수 점검", font=f_h1, fill=(244, 247, 252))
    draw.text((pad, pad + 30), "layout_unit_detail_common.csv 의 118x52 강제 가로 압축(71.1%) + base_ink_h=16px 고정 + mask.getbbox() 9px 줄간격 버그 재현", font=f_sm, fill=(172, 184, 204))

    # Draw diagnosis card
    dy = pad + 60
    draw.rounded_rectangle((pad, dy, width - pad, dy + diag_h), radius=8, fill=(24, 28, 36), outline=(210, 150, 60), width=2)
    draw.text((pad + 14, dy + 10), "[핵심 원인] middlebutton_label_equipfav.png (166x52) 가 인게임 118x52 노드에서 가로 71.1%로 강제 압축됨", font=f_h2, fill=(255, 220, 120))

    diag_cols = [
        ("1. JP 원본 (166x52)", "폭 92px / 상단 17px + 간격 3px + 하단 28px", jp_fav),
        ("2. JP 인게임 118x52 압축 (71%)", "unit_equip_button1(170x72) 중앙에 118x52로 축소 배치", jp_comp_118),
        ("3. 현재 한국어 (166x52)", "폭 58px / 상단 16px + 간격 9px + 하단 16px", ko_fav),
        ("4. 한국어 인게임 118x52 압축 (실제 스크린샷)", "실제 화면 측정과 일치: 상단 폭 42px, 하단 폭 20px, 간격 9px", ko_comp_118),
    ]
    dbox_w = (width - pad * 2 - 28 - 3 * 16) // 4
    for idx, (t1, t2, im) in enumerate(diag_cols):
        cx = pad + 14 + idx * (dbox_w + 16)
        cy = dy + 42
        draw.text((cx, cy), t1, font=f_bd, fill=(160, 220, 255) if idx < 2 else (255, 165, 165))
        draw.text((cx, cy + 18), t2, font=f_sm, fill=(185, 195, 210))
        B.paste_fit(canvas, im, (cx, cy + 38, cx + dbox_w, cy + 188), max_scale=2.0)

    notes_y = dy + 240
    diag_notes = [
        "1) 레이아웃 크기 충돌: layout_unit_detail_common.csv:12행 node 'unit_status_button_label_equip' 은 기본 'middlebutton_label_equip.png'(118x52) 크기로 고정되어 있음.",
        "   즐겨찾기 상태에서는 같은 118x52 노드에 166x52 이미지(middlebutton_label_equipfav.png)를 끼워 넣어 가로 비율이 118/166 = 71.1% 로 찌부러짐.",
        "2) 폰트 높이·줄간격 문제: render_step1_middlebuttons.py 의 render_two_line()이 base_ink_h=16.0px 로 고정하고, mask.getbbox()(alpha>0) 여백에 line_gap=4 를 더해 실제 간격이 9px 로 벌어짐.",
        "   (1줄 라벨 295개는 정상 완성 상태이나, 2줄 라벨 15개는 일괄적으로 7~10px 줄간격 과다 + 작은 글자 크기 현상이 발생함 — 아래 15개 전수 확인)",
    ]
    for i, line in enumerate(diag_notes):
        draw.text((pad + 14, notes_y + i * 20), line, font=f_sm, fill=(226, 232, 242))

    # Section 2: All 15 two-line labels
    sy = dy + diag_h + 14
    draw.text((pad, sy), "Step 1·2·4 의 2줄 라벨 15개 전수 점검 (JP 원본 vs 현재 labels/ vs 버튼 합성)", font=f_h2, fill=(140, 210, 255))
    gy = sy + 28
    for idx, (step, name, ko_txt) in enumerate(two_line_items):
        c_idx = idx // n_rows
        r_idx = idx % n_rows
        bx = pad + c_idx * (card_w + 16)
        by = gy + r_idx * row_h
        draw.rectangle((bx, by, bx + card_w, by + row_h - 6), fill=(24, 28, 36), outline=(52, 60, 74))

        jp_im = resolve_jp_image(name, cat_by_name.get(name))
        cur_im, _ = resolve_cur_image(name, cat_by_name.get(name))
        jw, jh, jgap = measure_ink_stats(jp_im) if jp_im else (0, 0, 0)
        kw, kh, kgap = measure_ink_stats(cur_im) if cur_im else (0, 0, 0)
        w, h = cur_im.size if cur_im else (0, 0)

        base_p = exlarge_base if w == 168 else (mini_long_base if h <= 48 else (mid_base if w <= 96 else mid_long_base))
        comp_im = B.composite_on_base(base_p, cur_im) if (base_p and cur_im) else None

        draw.text((bx + 8, by + 6), f"#{idx+1:02d} [{step}] {name}", font=f_bd, fill=(238, 242, 248))
        draw.text((bx + 8, by + 24), f"{w}x{h} | JP H={jh}px(gap={jgap}) | KO H={kh}px(gap={kgap})", font=f_sm, fill=(150, 205, 250))
        draw.text((bx + 8, by + 42), f"KO: {ko_txt.replace(chr(10), ' / ')}", font=f_sm, fill=(255, 224, 130))

        boxes = [(bx + 360, by + 6, 170, row_h - 18), (bx + 538, by + 6, 170, row_h - 18), (bx + 716, by + 6, 180, row_h - 18)]
        for (x0, y0, bw, bh), im in zip(boxes, (jp_im, cur_im, comp_im)):
            B.paste_fit(canvas, im, (x0, y0, x0 + bw, y0 + bh), max_scale=1.25)

    # Footer note: Windows case collision check
    fy = gy + n_rows * row_h + 10
    draw.rounded_rectangle((pad, fy, width - pad, fy + 50), radius=6, fill=(26, 32, 42), outline=(80, 120, 170))
    draw.text((pad + 12, fy + 8), "[파일명 대소문자 충돌 점검] middleButton_label_delete.png (common.cpk, 166x52) <-> middlebutton_label_delete.png (resources.cpk, 166x52)", font=f_bd, fill=(170, 225, 255))
    draw.text((pad + 12, fy + 26), "두 항목 모두 동일한 166x52 '삭제' 이며 SHA-256 (0f4f60cf...) 이 일치하여 실제 크기 오작동은 없음. 다만 Windows 파일시스템상 1개 파일로 합쳐져 manifest 1,581키 / PNG 1,580파일임.", font=f_sm, fill=(210, 220, 234))

    canvas.convert("RGB").save(out_path, optimize=True)
    return out_path


# ---------------------------------------------------------------------------
# Generic Paginated Contact Sheet Renderer
# ---------------------------------------------------------------------------

def render_paginated_sheets(
    items: list[dict],
    prefix: str,
    title: str,
    subtitle: str,
    *,
    cols: int = 2,
    row_h: int = 80,
    max_sheet_h: int = 3650,
    show_cur: bool = True,
    card_width: int | None = None,
) -> list[Path]:
    """Render items into one or more crisp PNG contact sheets under max_sheet_h."""
    if not items:
        return []
    f_h1 = B.load_ui_font(19, bold=True)
    f_sub = B.load_ui_font(12, bold=False)
    f_bd = B.load_ui_font(12, bold=True)
    f_sm = B.load_ui_font(11, bold=False)
    f_cjk = load_cjk_font(12)

    pad = 16
    gutter_x = 14
    header_h = 78
    if card_width is None:
        card_w = 880 if cols == 2 else 660
    else:
        card_w = card_width
    width = pad * 2 + cols * card_w + (cols - 1) * gutter_x

    max_rows_per_page = max(1, (max_sheet_h - header_h - pad) // row_h)
    per_page = max_rows_per_page * cols
    pages = [items[i : i + per_page] for i in range(0, len(items), per_page)]
    out_paths: list[Path] = []

    for p_idx, page_items in enumerate(pages, 1):
        suffix = "_all.png" if len(pages) == 1 else f"_p{p_idx}.png"
        out_path = SHEETS_DIR / f"{prefix}{suffix}"
        n_rows = (len(page_items) + cols - 1) // cols
        height = header_h + n_rows * row_h + pad

        canvas = Image.new("RGBA", (width, height), (18, 21, 28, 255))
        draw = ImageDraw.Draw(canvas)
        page_tag = f" ({p_idx}/{len(pages)})" if len(pages) > 1 else ""
        draw.text((pad, 14), f"{title}{page_tag} — {len(page_items)}/{len(items)}건", font=f_h1, fill=(244, 247, 252))
        draw.text((pad, 42), subtitle, font=f_sub, fill=(172, 184, 204))

        meta_w = 340 if card_w >= 800 else 255
        img_area = card_w - meta_w - 20
        box_w = (img_area - 8) // 2 if show_cur else img_area

        for idx, it in enumerate(page_items):
            c_idx = idx // n_rows
            r_idx = idx % n_rows
            bx = pad + c_idx * (card_w + gutter_x)
            by = header_h + r_idx * row_h
            bg = (25, 29, 37) if r_idx % 2 == 0 else (21, 25, 32)
            draw.rectangle((bx, by, bx + card_w, by + row_h - 6), fill=bg, outline=(50, 58, 72))

            st = it["status_tag"]
            st_col = (
                (255, 130, 130) if "JP" in st else
                (255, 205, 110) if "EN_TEMP" in st else
                (150, 225, 165) if "KO" in st else
                (170, 200, 245)
            )
            draw.text((bx + 8, by + 6), f"#{it['global_idx']:03d} {truncate_text(it['name'], 36)}", font=f_bd, fill=(238, 242, 248))
            draw.text((bx + 8, by + 23), f"{it['w']}x{it['h']} | {it['source']} | {st}", font=f_sm, fill=st_col)
            ja_s = truncate_text(it["ja"], 24) if it["ja"] else "-"
            ko_s = truncate_text(it["ko"], 24) if it["ko"] else "-"
            draw.text((bx + 8, by + 39), f"JP: {ja_s}", font=f_cjk, fill=(165, 185, 210))
            draw.text((bx + 8, by + 56), f"KO: {ko_s}", font=f_cjk, fill=(255, 226, 135))

            jp_im = it["jp_im"]
            cur_im = it["cur_im"]
            x_img = bx + meta_w + 8
            bh = row_h - 14
            if show_cur:
                B.paste_fit(canvas, jp_im, (x_img, by + 4, x_img + box_w, by + 4 + bh), max_scale=1.35)
                B.paste_fit(canvas, cur_im, (x_img + box_w + 8, by + 4, x_img + box_w * 2 + 8, by + 4 + bh), max_scale=1.35)
                draw.text((x_img + 3, by + 5), "JP", font=f_sm, fill=(200, 220, 255))
                draw.text((x_img + box_w + 11, by + 5), "CUR", font=f_sm, fill=(255, 225, 160))
            else:
                B.paste_fit(canvas, jp_im, (x_img, by + 4, x_img + box_w, by + 4 + bh), max_scale=1.35)

        canvas.convert("RGB").save(out_path, optimize=True)
        out_paths.append(out_path)
    return out_paths


# ---------------------------------------------------------------------------
# Main Grouping & Generation
# ---------------------------------------------------------------------------

def make_record(
    idx: int,
    name: str,
    cat_entry: dict | None,
    manifest: dict[str, dict],
    ocr_by_name: dict[str, dict],
    unit_rev: dict[str, dict],
    source_override: str | None = None,
) -> dict:
    jp_im = resolve_jp_image(name, cat_entry)
    cur_im, cur_loc = resolve_cur_image(name, cat_entry)
    ja, ko = resolve_texts(name, cat_entry, manifest, ocr_by_name, unit_rev)
    w, h = jp_im.size if jp_im else (cat_entry.get("w", 0), cat_entry.get("h", 0))
    status_tag = cur_loc
    if cat_entry and cur_loc != "labels/":
        status_tag = cat_entry.get("status", cur_loc)
    elif cur_loc == "labels/" and cat_entry:
        status_tag = f"labels/ ({cat_entry.get('status','')})"
    return {
        "global_idx": idx,
        "name": name,
        "w": w,
        "h": h,
        "source": source_override or (cat_entry.get("source") if cat_entry else "resources.cpk"),
        "status_tag": status_tag,
        "ja": ja,
        "ko": ko,
        "jp_im": jp_im,
        "cur_im": cur_im,
    }


def main() -> int:
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    for stale_glob in (
        "14_remaining_pure_text_labels*.png",
        "17_bg_D_icon_menu_banners*.png",
        "18_bg_A_plates_and_badges*.png",
    ):
        for old_p in SHEETS_DIR.glob(stale_glob):
            old_p.unlink()
    catalog, cat_by_name, manifest, ocr_by_name, unit_rev = load_lookups()
    done_pure_311 = get_step1_to_4_names(catalog)

    # 1. Sheet 13: Diagnosis
    s13_path = build_sheet_13_diagnosis(cat_by_name, manifest)
    print(f"Wrote {s13_path.name}")

    # Partition remaining text-bearing catalog items
    rem_text = [
        r
        for r in catalog
        if r["name"] not in done_pure_311
        and r["status"] != "NON_TEXT_OR_ORIG_EN"
        and r.get("sub_origin") not in ("official_direct", "official_relocated", "image_gen", "gmarket_footer", "campaign_override")
    ]

    sort_and_tab_items = [r for r in rem_text if r["name"].startswith(("sort_label_", "tabNavi_txt-"))]
    c_tab_items = [r for r in rem_text if r["category"] == "C_tab_button" and not r["name"].startswith("tabNavi_txt-")]
    b_baked_items = [r for r in rem_text if r["category"] == "B_baked_button"]
    d_icon_items = [r for r in rem_text if r["category"] == "D_icon_menu_banner_btn"]
    other_a_items = [
        r for r in rem_text if r["category"] == "A_label_overlay" and not r["name"].startswith("sort_label_")
    ]

    a_pure_items: list[dict] = []
    a_bg_items: list[dict] = []
    for r in other_a_items:
        jp_im = resolve_jp_image(r["name"], r)
        if jp_im and not classify_has_bg_or_icon(r["name"], jp_im):
            a_pure_items.append(r)
        else:
            a_bg_items.append(r)

    # Non-catalog OCR unit/fellow items (75 items)
    ocr_extra = [r for r in ocr_by_name.values() if r["name"] not in cat_by_name]

    # Unpinned unit UI items outside catalog and manifest (12 items, e.g., unit_resist_normal '耐', unit_attack_normal '攻', unit_gachalabel_nvplus)
    rev_inv = json.loads(ACTUAL_UNIT_INV_PATH.read_text(encoding="utf-8"))["inventory"]
    unit_unpinned = [
        r for r in rev_inv
        if r["classification"] != "nontext_or_latin" and r["name"] not in manifest and r["name"] not in cat_by_name
    ]

    # 2. Sheet 14: Remaining Pure Transparent Text Labels
    pure_records: list[dict] = []
    idx_counter = 1
    for r in sorted(sort_and_tab_items, key=lambda x: x["name"]):
        pure_records.append(make_record(idx_counter, r["name"], r, manifest, ocr_by_name, unit_rev))
        idx_counter += 1
    for r in sorted(a_pure_items, key=lambda x: x["name"]):
        pure_records.append(make_record(idx_counter, r["name"], r, manifest, ocr_by_name, unit_rev))
        idx_counter += 1
    for r in sorted(ocr_extra, key=lambda x: x["name"]):
        pure_records.append(make_record(idx_counter, r["name"], None, manifest, ocr_by_name, unit_rev, source_override="resources.cpk"))
        idx_counter += 1

    s14_paths = render_paginated_sheets(
        pure_records,
        "14_remaining_pure_text_labels",
        "14. 배경 없는 나머지 순수 투명 글자 라벨 (sort_label / tabNavi_txt / 순수 오버레이 / 능력치·내성 라벨)",
        "좌: JP 원본 | 우: 현재 상태(CUR) — 배경/아이콘이 없으므로 이미지 생성 없이 폰트 2번(Noto Sans KR ExtraBold)으로 일괄 정밀 렌더링 가능",
        cols=2,
        row_h=78,
        max_sheet_h=3650,
    )
    print("Wrote Sheet 14:", [p.name for p in s14_paths])

    # 3. Sheet 15: C_tab_button (94 items)
    c_records = [
        make_record(i + 1, r["name"], r, manifest, ocr_by_name, unit_rev)
        for i, r in enumerate(sorted(c_tab_items, key=lambda x: x["name"]))
    ]
    s15_paths = render_paginated_sheets(
        c_records,
        "15_bg_C_tab_buttons",
        "15. [이미지 생성 대상] C_tab_button — 배경판 있는 탭 버튼 전수",
        "좌: JP 원본 (이미지 생성 입력 기준) | 우: 현재 적용 상태 (배경 지움/영문 임시/미번역 확인용)",
        cols=3,
        row_h=84,
        max_sheet_h=3800,
        card_width=690,
    )
    print("Wrote Sheet 15:", [p.name for p in s15_paths])

    # 4. Sheet 16: B_baked_button (115 items)
    b_records = [
        make_record(i + 1, r["name"], r, manifest, ocr_by_name, unit_rev)
        for i, r in enumerate(sorted(b_baked_items, key=lambda x: x["name"]))
    ]
    s16_paths = render_paginated_sheets(
        b_records,
        "16_bg_B_baked_buttons",
        "16. [이미지 생성 대상] B_baked_button — 배경·아이콘 일체형 버튼 전수",
        "좌: JP 원본 (이미지 생성 입력 기준) | 우: 현재 적용 상태",
        cols=3,
        row_h=86,
        max_sheet_h=3800,
        card_width=690,
    )
    print("Wrote Sheet 16:", [p.name for p in s16_paths])

    # 5. Sheet 17: D_icon_menu_banner_btn (181 items)
    d_records = [
        make_record(i + 1, r["name"], r, manifest, ocr_by_name, unit_rev)
        for i, r in enumerate(sorted(d_icon_items, key=lambda x: x["name"]))
    ]
    s17_paths = render_paginated_sheets(
        d_records,
        "17_bg_D_icon_menu_banners",
        "17. [이미지 생성 대상] D_icon_menu_banner_btn — 아이콘+글자 메뉴·배너 버튼 전수",
        "좌: JP 원본 (이미지 생성 입력 기준) | 우: 현재 적용 상태",
        cols=2,
        row_h=88,
        max_sheet_h=3650,
    )
    print("Wrote Sheet 17:", [p.name for p in s17_paths])

    # 6. Sheet 18: Background-bearing A_label_overlay (375) + unpinned unit UI (12)
    a_bg_records: list[dict] = []
    bg_all_sorted = sorted(a_bg_items, key=lambda x: (1 if (x["w"] >= 400 or x["h"] >= 140) else 0, x["name"]))
    for i, r in enumerate(bg_all_sorted, 1):
        a_bg_records.append(make_record(i, r["name"], r, manifest, ocr_by_name, unit_rev))
    base_idx = len(a_bg_records)
    for j, r in enumerate(sorted(unit_unpinned, key=lambda x: x["name"]), 1):
        a_bg_records.append(make_record(base_idx + j, r["name"], None, manifest, ocr_by_name, unit_rev, source_override="unit_unpinned"))

    normal_bg_a = [rec for rec in a_bg_records if rec["w"] < 400 and rec["h"] < 140]
    large_bg_a = [rec for rec in a_bg_records if rec["w"] >= 400 or rec["h"] >= 140]

    s18_norm = render_paginated_sheets(
        normal_bg_a,
        "18_bg_A_plates_and_badges",
        "18. [이미지 생성 대상] A_label_overlay 중 배경판·아이콘·장식 포함 배지 & 미적용 유닛 UI",
        "좌: JP 원본 (이미지 생성 입력 기준) | 우: 현재 적용 상태 (unit_resist_normal '耐' 등 포함)",
        cols=2,
        row_h=84,
        max_sheet_h=3750,
    )
    # Render large/wide panels separately with taller rows, continuing page numbering
    start_p = len(s18_norm) + 1
    s18_large_tmp = render_paginated_sheets(
        large_bg_a,
        "18_bg_A_large_panels_tmp",
        "18. [이미지 생성 대상] 대형 배경판·제목판·안내창 (400px+ / 140px+)",
        "좌: JP 원본 (이미지 생성 입력 기준) | 우: 현재 적용 상태",
        cols=2,
        row_h=136,
        max_sheet_h=3800,
    )
    s18_paths = list(s18_norm)
    for k, tmp_p in enumerate(s18_large_tmp):
        target_p = SHEETS_DIR / f"18_bg_A_plates_and_badges_p{start_p + k}.png"
        if target_p.exists():
            target_p.unlink()
        tmp_p.rename(target_p)
        s18_paths.append(target_p)

    print("Wrote Sheet 18:", [p.name for p in s18_paths])

    summary = {
        "step1_to_4_pure_done_catalog": len(done_pure_311),
        "sheet13": s13_path.name,
        "sheet14_pure_remaining": {
            "total": len(pure_records),
            "sort_and_tabNavi": len(sort_and_tab_items),
            "other_A_pure": len(a_pure_items),
            "ocr_non_catalog": len(ocr_extra),
            "files": [p.name for p in s14_paths],
        },
        "sheet15_C_tab": {"total": len(c_records), "files": [p.name for p in s15_paths]},
        "sheet16_B_baked": {"total": len(b_records), "files": [p.name for p in s16_paths]},
        "sheet17_D_icon_banner": {"total": len(d_records), "files": [p.name for p in s17_paths]},
        "sheet18_A_bg_and_unit_unpinned": {
            "total": len(a_bg_records),
            "a_bg": len(a_bg_items),
            "unit_unpinned": len(unit_unpinned),
            "files": [p.name for p in s18_paths],
        },
    }
    (SHEETS_DIR / "remaining_sheets_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
