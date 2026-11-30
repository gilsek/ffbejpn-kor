from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(r"c:\Users\GiLsEk_\Documents\Projects\exvius-offline-ko")
sys.path.insert(0, str(ROOT / "tools"))

import build_font_showcase as F  # noqa: E402
import build_style_benchmark as B  # noqa: E402
import render_step1_middlebuttons as S1  # noqa: E402

CATALOG_PATH = ROOT / "build/out/button_sprites/catalog.json"
OCR_PATH = ROOT / "build/out/sprite_work/ocr.json"
LABELS_DIR = ROOT / "translations/ui-ko/sprites/labels"
MANIFEST_PATH = ROOT / "translations/ui-ko/sprites/labels_manifest.json"
SHEET_A_PATH = ROOT / "build/out/button_sprites/sheets/10_step2_minibutton_all.png"
SHEET_B_PATH = ROOT / "build/out/button_sprites/sheets/11_step3_large_and_unit_button_all.png"

FONT_SPEC = S1.FONT_SPEC
TARGET_SUB_ORIGINS = S1.TARGET_SUB_ORIGINS
GROUP_A_RE = re.compile(
    r"^(minibutton_|miniButton_|minislimbutton|rb_minibutton_label_|rb_button_label_|middlebtn_label_)"
)
GROUP_B_PREFIXES = (
    "unit_equip_button_label_",
    "unit_status_button_label_",
    "unit_status_button_small_label_",
    "unit_wave_button_label_",
    "green_button_label_",
    "battle_tower_button_label_",
)

EXPLICIT_KO_A = {
    "minibutton_label_basechange.png": "베이스 변경",
    "minibutton_label_battle_result.png": "데미지 정보",
    "minibutton_label_buy_sqmkpt.png": "SQMK 포인트 구매",
    "minibutton_label_cancel.png": "취소",
    "minibutton_label_cancellation.png": "취소",
    "minibutton_label_deckriset.png": "덱 리셋",
    "minibutton_label_itemfull.png": "모두 보충",
    "minibutton_label_review.png": "리뷰 작성",
    "minibutton_label_selectmulti.png": "복수 매각",
    "minibutton_label_set.png": "설정하기",
    "minibutton_label_toevo.png": "유닛 각성으로",
    "minibutton_label_topowerup.png": "유닛 강화로",
    "minibutton_label_unittransform.png": "유닛 변환",
    "minislimbuttonverylong_label_copy.png": "클립보드에 복사",
    "rb_button_label_partyedit.png": "파티 편성",
    "rb_minibutton_label_currentranking.png": "현재 랭킹",
    "rb_minibutton_label_lastranking.png": "이전 랭킹",
}

TWO_LINE_KO_A = {
    "minibutton_label_batchselection.png": "매각 유닛\n일괄 선택",
    "minibutton_label_campaign.png": "캠페인\n상세",
    "minibutton_label_possession_lapis.png": "라피스\n소지 내용",
    "minibutton_label_storage_switch.png": "보관함\n전환",
    "minibutton_label_unitlist.png": "출현 유닛\n목록",
    "minibutton_long_label_boardreset.png": "육성 보드\n리셋",
}

EXPLICIT_KO_B = {
    "largebutton_label_addfavo.png": "즐겨찾기 등록",
    "largebutton_label_buy_item.png": "아이템 구매",
    "largebutton_label_deletefavo.png": "즐겨찾기 해제",
    "largebutton_label_deletefriend.png": "친구 삭제",
    "largebutton_label_getreward.png": "보상 받기",
    "largebutton_label_rb_start-1.png": "1개 소비",
    "largebutton_label_rb_start-all.png": "모두 소비",
    "largebutton_label_sell_category_ability.png": "어빌리티 매각",
    "largebutton_label_sell_category_item.png": "아이템 매각",
    "largebutton_label_sell_item.png": "아이템 판매",
    "largebutton_label_trade_item.png": "아이템 교환",
    "largebutton_label_try.png": "도전하기",
    "largebutton_label_visioncardpowerup.png": "비전 카드 강화",
    "unit_equip_button_label_visioncard.png": "비전 카드",
    "unit_equip_button_label_visioncard2.png": "비전 카드",
}


def resolve_jp_and_prepatch_cur(
    entry: dict,
    name: str,
    jp_idx: dict[str, Path],
    cur_idx: dict[str, Path],
) -> tuple[Path, Path | None]:
    jp_path: Path | None = None
    for k in ("jp_orig_path", "jp_path", "orig_path"):
        v = entry.get(k)
        if isinstance(v, str) and v.endswith(".png"):
            cand = Path(v) if Path(v).is_absolute() else (ROOT / v)
            if cand.exists():
                jp_path = cand
                break
    if jp_path is None:
        jp_path = jp_idx.get(name) or B.find_first(ROOT / "build/out", name)
    if jp_path is None or not jp_path.exists():
        raise FileNotFoundError(f"Could not find JP original sprite for {name}")

    cur_path: Path | None = None
    for k in ("current_path", "cur_path", "ko_path"):
        v = entry.get(k)
        if isinstance(v, str) and v.endswith(".png"):
            cand = Path(v) if Path(v).is_absolute() else (ROOT / v)
            if cand.exists():
                cur_path = cand
                break
    if cur_path is None:
        cur_path = cur_idx.get(name)
    return jp_path, cur_path


def measure_jp_metrics(jp_im: Image.Image, *, cy_min_ratio: float) -> tuple[float, float]:
    w, h = jp_im.size
    arr = np.array(jp_im.convert("RGBA"))
    ys = np.where(arr[:, :, 3] > 40)[0]
    if len(ys) == 0:
        raise RuntimeError(f"JP original sprite has no visible pixels (a>40): size={(w, h)}")
    y_min = int(ys.min())
    y_max = int(ys.max())
    jp_ink_h = float(y_max - y_min + 1)
    jp_cy = (y_min + y_max) / 2.0 - 0.5
    cy = float(np.clip(jp_cy, h * cy_min_ratio, h * 0.48))
    return jp_ink_h, cy


def sample_dark_outline_rgb(jp_im: Image.Image) -> tuple[int, int, int]:
    arr = np.array(jp_im.convert("RGBA"))
    a = arr[:, :, 3]
    rgb = arr[:, :, :3].astype(float)
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    dark = (a > 140) & (lum < 110)
    if not dark.any():
        return (2, 36, 104)
    med = np.median(rgb[dark], axis=0)
    return tuple(int(round(x)) for x in med)


def lookup_ko(name: str, entry: dict, overrides: dict[str, str], manifest_map: dict, ocr_map: dict[str, str]) -> str:
    if name in overrides:
        return overrides[name]
    m_entry = manifest_map.get(name) if isinstance(manifest_map.get(name), dict) else {}
    raw = (
        m_entry.get("translation")
        or ocr_map.get(name)
        or entry.get("ko_translation")
        or entry.get("ocr_ko_hint")
        or ""
    )
    ko = str(raw).strip()
    if not ko or ko.startswith("EN<-"):
        raise RuntimeError(f"Missing or untranslated KO string for {name}: {ko!r}")
    return ko


def render_two_line_a(text: str, w: int, h: int, cy: float) -> tuple[Image.Image, float]:
    lines = text.split("\n")
    if len(lines) != 2:
        raise ValueError(f"Expected 2 lines, got {len(lines)}: {text!r}")

    base_ink_h = 14.0 if w <= 96 else 15.0
    line_gap = 3
    temp_w = max(w * 2, 320)
    temp_h = 64

    crop1 = S1._render_unclipped_line(lines[0], temp_w, temp_h, base_ink_h)
    crop2 = S1._render_unclipped_line(lines[1], temp_w, temp_h, base_ink_h)

    max_bw = max(crop1.width, crop2.width)
    max_allowed_w = w * 0.88
    eff_ink_h = base_ink_h
    if max_bw > max_allowed_w:
        eff_ink_h = base_ink_h * (max_allowed_w / float(max_bw))
        crop1 = S1._render_unclipped_line(lines[0], temp_w, temp_h, eff_ink_h)
        crop2 = S1._render_unclipped_line(lines[1], temp_w, temp_h, eff_ink_h)

    total_h = crop1.height + line_gap + crop2.height
    if total_h > h - 4:
        eff_ink_h *= (h - 4) / float(total_h)
        crop1 = S1._render_unclipped_line(lines[0], temp_w, temp_h, eff_ink_h)
        crop2 = S1._render_unclipped_line(lines[1], temp_w, temp_h, eff_ink_h)
        total_h = crop1.height + line_gap + crop2.height

    canvas_mask = Image.new("L", (w, h), 0)
    top_y = int(round(cy - total_h / 2.0))
    top_y = max(1, min(h - total_h - 1, top_y))

    x1 = int(round((w - crop1.width) / 2.0))
    x2 = int(round((w - crop2.width) / 2.0))
    y2 = top_y + crop1.height + line_gap

    canvas_mask.paste(crop1, (x1, top_y))
    canvas_mask.paste(crop2, (x2, y2))

    return B.make_solid_layer((255, 255, 255), canvas_mask), eff_ink_h


def render_group_a_sprite(name: str, ko_text: str, jp_im: Image.Image) -> tuple[Image.Image, float, float, float]:
    w, h = jp_im.size
    jp_ink_h, cy = measure_jp_metrics(jp_im, cy_min_ratio=0.42)

    if name in TWO_LINE_KO_A:
        out_im, eff_h = render_two_line_a(ko_text, w, h, cy)
        return out_im, jp_ink_h, eff_h, cy

    if name == "minibutton_label_bt_return.png":
        target_ink_h = 22.0
        fill_mask, stroke_mask = F.render_mask_by_ink_h(
            FONT_SPEC,
            ko_text,
            w,
            h,
            target_ink_h=target_ink_h,
            tracking_px=-0.6,
            max_width_ratio=0.88,
            y_center_ratio=cy / float(h),
            stroke_px=1.6,
        )
        out_im = B.alpha_composite_all(
            B.make_solid_layer((82, 4, 16), stroke_mask),
            B.make_solid_layer((255, 255, 255), fill_mask),
        )
        return out_im, jp_ink_h, float(S1.measure_ink_bbox_height(fill_mask)), cy

    if h <= 25:
        target_ink_h = float(np.clip(jp_ink_h * 0.86, 15.5, 18.0))
    elif h <= 36:
        target_ink_h = float(np.clip(jp_ink_h * 0.84, 18.0, 22.0))
    else:
        target_ink_h = float(np.clip(jp_ink_h * 0.86, 18.0, 24.5))

    fill_mask, _ = F.render_mask_by_ink_h(
        FONT_SPEC,
        ko_text,
        w,
        h,
        target_ink_h=target_ink_h,
        tracking_px=-0.6,
        max_width_ratio=0.88,
        y_center_ratio=cy / float(h),
        stroke_px=0.0,
    )
    out_im = B.make_solid_layer((255, 255, 255), fill_mask)
    return out_im, jp_ink_h, float(S1.measure_ink_bbox_height(fill_mask)), cy


def render_group_b_sprite(name: str, ko_text: str, jp_im: Image.Image) -> tuple[Image.Image, float, float, float, tuple[int, int, int]]:
    w, h = jp_im.size
    jp_ink_h, cy = measure_jp_metrics(jp_im, cy_min_ratio=0.43)
    dark_rgb = sample_dark_outline_rgb(jp_im)
    shadow_rgb = tuple(max(0, int(c * 0.65)) for c in dark_rgb)

    if h <= 24:
        target_ink_h = float(np.clip(jp_ink_h * 0.78, 14.5, 16.5))
        stroke_px = 1.5
    elif h <= 34:
        target_ink_h = float(np.clip(jp_ink_h * 0.78, 18.0, 21.5))
        stroke_px = 1.8
    elif h <= 52:
        target_ink_h = float(np.clip(jp_ink_h * 0.78, 25.0, 29.5))
        stroke_px = 2.2
    else:
        target_ink_h = float(np.clip(jp_ink_h * 0.78, 33.0, 38.0))
        stroke_px = 2.5

    fill_mask, stroke_mask = F.render_mask_by_ink_h(
        FONT_SPEC,
        ko_text,
        w,
        h,
        target_ink_h=target_ink_h,
        tracking_px=-0.65,
        max_width_ratio=0.88,
        y_center_ratio=cy / float(h),
        stroke_px=stroke_px,
    )
    sh_alpha = stroke_mask.transform((w, h), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.0))
    sh_alpha = Image.eval(sh_alpha, lambda p: int(p * 0.50))
    out_im = B.alpha_composite_all(
        B.make_solid_layer(shadow_rgb, sh_alpha),
        B.make_solid_layer(dark_rgb, stroke_mask),
        B.make_vertical_gradient(w, h, (255, 255, 255), (230, 234, 242), fill_mask),
    )
    return out_im, jp_ink_h, float(S1.measure_ink_bbox_height(fill_mask)), cy, dark_rgb


def pick_base_a(name: str, w: int, h: int) -> str:
    if name in ("middlebtn_label_release.png", "minibutton_label_repeatsetting.png") or h == 52:
        return "button_middle1.png"
    if w <= 96:
        return "button_mini1.png"
    return "button_mini_long1.png"


def pick_base_b(name: str, w: int, h: int) -> str:
    if name.startswith("largebutton_label_"):
        return "button_exlarge1.png" if w >= 280 else "button_large1.png"
    if w <= 96:
        return "button_mini1.png"
    return "button_mini_long1.png"


def build_contact_sheet(
    records: list[dict],
    sheet_path: Path,
    title: str,
    subtitle: str,
    *,
    wide_mode: bool = False,
) -> None:
    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    font_sm = B.load_ui_font(12, bold=False)
    font_bd = B.load_ui_font(13, bold=True)
    font_hdr = B.load_ui_font(16, bold=True)

    cols = 2
    if wide_mode:
        card_w = 1360
        row_h = 84
        col_offsets = [
            (0, 310, "Sprite / Meta"),
            (314, 252, "JP 원본"),
            (572, 252, "기존 CUR"),
            (830, 252, "신규 (2번폰트)"),
            (1088, 268, "버튼 베이스 합성"),
        ]
    else:
        card_w = 1140
        row_h = 74
        col_offsets = [
            (0, 295, "Sprite / Meta"),
            (298, 200, "JP 원본"),
            (504, 200, "기존 CUR"),
            (710, 200, "신규 (2번폰트)"),
            (916, 218, "버튼 베이스 합성"),
        ]

    header_h = 84
    col_hdr_h = 28
    margin_x = 16
    gutter_x = 18

    n_rows = (len(records) + cols - 1) // cols
    sheet_w = margin_x * 2 + cols * card_w + gutter_x
    sheet_h = header_h + col_hdr_h + n_rows * row_h + 24

    sheet = Image.new("RGBA", (sheet_w, sheet_h), (20, 23, 29, 255))
    draw = ImageDraw.Draw(sheet)

    draw.text((margin_x, 14), title, font=font_hdr, fill=(240, 244, 250, 255))
    draw.text((margin_x, 44), subtitle, font=font_sm, fill=(165, 178, 196, 255))

    for c_idx in range(cols):
        bx = margin_x + c_idx * (card_w + gutter_x)
        for ox, cw, col_title in col_offsets:
            draw.rectangle([bx + ox, header_h, bx + ox + cw, header_h + col_hdr_h - 4], fill=(32, 37, 46, 255))
            draw.text((bx + ox + 6, header_h + 5), col_title, font=font_sm, fill=(210, 222, 240, 255))

    cell_h = row_h - 6
    for idx, rec in enumerate(records):
        c_idx = idx // n_rows
        r_idx = idx % n_rows
        bx = margin_x + c_idx * (card_w + gutter_x)
        by = header_h + col_hdr_h + r_idx * row_h

        bg_fill = (26, 30, 38, 255) if (r_idx % 2 == 0) else (22, 26, 33, 255)
        draw.rectangle([bx, by, bx + card_w, by + cell_h], fill=bg_fill, outline=(48, 55, 68, 255))

        meta2 = f"{rec['w']}x{rec['h']} | jpH={rec['jp_ink_h']:.0f} -> newH={rec['new_ink_h']:.0f} | cy={rec['cy']:.1f}"
        if rec.get("extra"):
            meta2 += f" | {rec['extra']}"
        draw.text((bx + 6, by + 6), f"#{idx + 1:02d} {rec['name']}", font=font_bd, fill=(235, 240, 248, 255))
        draw.text((bx + 6, by + 26), meta2, font=font_sm, fill=(140, 195, 245, 255))
        draw.text((bx + 6, by + 46), f"KO: {rec['ko_text'].replace(chr(10), ' / ')}", font=font_sm, fill=(255, 225, 130, 255))

        imgs = [rec["jp_im"], rec["cur_im"], rec["new_im"], rec["comp_im"]]
        for b_idx, (ox, cw, _) in enumerate(col_offsets[1:]):
            x0, y0 = bx + ox, by + 4
            bw, bh = cw, cell_h - 8
            im = imgs[b_idx]
            if im is None:
                draw.rectangle([x0, y0, x0 + bw - 1, y0 + bh - 1], fill=(32, 36, 44, 255), outline=(58, 66, 80, 255))
                draw.text((x0 + 10, y0 + bh // 2 - 7), "(none)", font=font_sm, fill=(130, 130, 145, 255))
            else:
                B.paste_fit(sheet, im, (x0, y0, x0 + bw - 1, y0 + bh - 1), max_scale=1.15)

    sheet.save(sheet_path, format="PNG")
    print(f"Saved contact sheet: {sheet_path} ({sheet_w}x{sheet_h})")


def main() -> int:
    catalog_entries = S1.load_catalog_entries(CATALOG_PATH)
    manifest_raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    ocr_map = S1.load_ocr_map(OCR_PATH)

    if isinstance(manifest_raw, dict) and "entries" in manifest_raw and isinstance(manifest_raw["entries"], dict):
        manifest_map = manifest_raw["entries"]
    elif isinstance(manifest_raw, dict):
        manifest_map = manifest_raw
    else:
        raise RuntimeError(f"Unsupported manifest structure: {type(manifest_raw)}")

    jp_idx = S1.build_image_index([
        ROOT / "build/out/button_sprites/jp_orig",
        ROOT / "build/out/sprite_work/jp",
    ])
    cur_idx = S1.build_image_index([
        ROOT / "build/out/button_sprites/current",
        ROOT / "build/out/button_sprites/cur",
    ])

    base_paths: dict[str, Path] = {}
    for bname in ("button_middle1.png", "button_mini1.png", "button_mini_long1.png", "button_large1.png", "button_exlarge1.png"):
        bp = B.find_first(ROOT / "build/out", bname) or B.find_first(ROOT / "translations", bname)
        if bp is None or not bp.exists():
            raise FileNotFoundError(f"Could not locate button base sprite: {bname}")
        base_paths[bname] = bp

    group_a_entries: dict[str, dict] = {}
    group_b_entries: dict[str, dict] = {}

    for entry in catalog_entries:
        if entry.get("source") not in ("common.cpk", "resources.cpk"):
            continue
        name = entry.get("name")
        if not name or entry.get("sub_origin") not in TARGET_SUB_ORIGINS:
            continue
        if GROUP_A_RE.match(name):
            group_a_entries.setdefault(name, entry)
        elif (name.startswith("largebutton_label_") and entry.get("h", 0) <= 64) or name.startswith(GROUP_B_PREFIXES):
            group_b_entries.setdefault(name, entry)

    names_a = sorted(group_a_entries.keys())
    names_b = sorted(group_b_entries.keys())
    print(f"Selected Group A={len(names_a)}, Group B={len(names_b)}, Total={len(names_a) + len(names_b)}")

    if len(names_a) != 81 or len(names_b) != 62:
        raise RuntimeError(f"Unexpected group counts: A={len(names_a)} (exp 81), B={len(names_b)} (exp 62)")

    all_lower = [n.lower() for n in (names_a + names_b)]
    if len(all_lower) != len(set(all_lower)):
        raise RuntimeError("Case-insensitive filename collision detected on Windows filesystem")

    template_entry: dict = next((dict(v) for v in manifest_map.values() if isinstance(v, dict)), {})
    LABELS_DIR.mkdir(parents=True, exist_ok=True)

    overrides_a = {**EXPLICIT_KO_A, **TWO_LINE_KO_A}
    records_a: list[dict] = []
    for name in names_a:
        entry = group_a_entries[name]
        jp_path, cur_path = resolve_jp_and_prepatch_cur(entry, name, jp_idx, cur_idx)
        jp_im = Image.open(jp_path).convert("RGBA")
        cur_im = Image.open(cur_path).convert("RGBA") if (cur_path and cur_path.exists()) else None
        w, h = jp_im.size
        ko_text = lookup_ko(name, entry, overrides_a, manifest_map, ocr_map)

        new_im, jp_ink_h, new_ink_h, cy = render_group_a_sprite(name, ko_text, jp_im)
        out_path = LABELS_DIR / name
        new_im.save(out_path, format="PNG")
        new_sha = hashlib.sha256(out_path.read_bytes()).hexdigest()

        manifest_trans = ko_text.replace("\n", " / ")
        if name in manifest_map and isinstance(manifest_map[name], dict):
            manifest_map[name]["translation"] = manifest_trans
            manifest_map[name]["sha256"] = new_sha
        else:
            new_m = dict(template_entry)
            new_m["name"] = name
            new_m["source"] = entry.get("source", "common.cpk")
            new_m["size"] = [w, h]
            new_m["translation"] = manifest_trans
            new_m["sha256"] = new_sha
            manifest_map[name] = new_m

        comp_im = B.composite_on_base(base_paths[pick_base_a(name, w, h)], new_im)
        extra = "stroke" if name == "minibutton_label_bt_return.png" else ("2-line" if "\n" in ko_text else "")
        records_a.append({
            "name": name,
            "w": w,
            "h": h,
            "jp_ink_h": jp_ink_h,
            "new_ink_h": new_ink_h,
            "cy": cy,
            "ko_text": ko_text,
            "extra": extra,
            "jp_im": jp_im,
            "cur_im": cur_im,
            "new_im": new_im,
            "comp_im": comp_im,
        })
        print(f"  [A] {name:<44} {w:3d}x{h:<2d} jpH={jp_ink_h:4.1f} newH={new_ink_h:4.1f} | {manifest_trans}")

    records_b: list[dict] = []
    for name in names_b:
        entry = group_b_entries[name]
        jp_path, cur_path = resolve_jp_and_prepatch_cur(entry, name, jp_idx, cur_idx)
        jp_im = Image.open(jp_path).convert("RGBA")
        cur_im = Image.open(cur_path).convert("RGBA") if (cur_path and cur_path.exists()) else None
        w, h = jp_im.size
        ko_text = lookup_ko(name, entry, EXPLICIT_KO_B, manifest_map, ocr_map)

        new_im, jp_ink_h, new_ink_h, cy, dark_rgb = render_group_b_sprite(name, ko_text, jp_im)
        out_path = LABELS_DIR / name
        new_im.save(out_path, format="PNG")
        new_sha = hashlib.sha256(out_path.read_bytes()).hexdigest()

        if name in manifest_map and isinstance(manifest_map[name], dict):
            manifest_map[name]["translation"] = ko_text
            manifest_map[name]["sha256"] = new_sha
        else:
            new_m = dict(template_entry)
            new_m["name"] = name
            new_m["source"] = entry.get("source", "common.cpk")
            new_m["size"] = [w, h]
            new_m["translation"] = ko_text
            new_m["sha256"] = new_sha
            manifest_map[name] = new_m

        comp_im = B.composite_on_base(base_paths[pick_base_b(name, w, h)], new_im)
        records_b.append({
            "name": name,
            "w": w,
            "h": h,
            "jp_ink_h": jp_ink_h,
            "new_ink_h": new_ink_h,
            "cy": cy,
            "ko_text": ko_text,
            "extra": f"rgb{dark_rgb}",
            "jp_im": jp_im,
            "cur_im": cur_im,
            "new_im": new_im,
            "comp_im": comp_im,
        })
        print(f"  [B] {name:<44} {w:3d}x{h:<2d} jpH={jp_ink_h:4.1f} newH={new_ink_h:4.1f} rgb={dark_rgb} | {ko_text}")

    MANIFEST_PATH.write_text(json.dumps(manifest_raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated manifest: {MANIFEST_PATH} ({len(records_a) + len(records_b)} entries updated)")

    build_contact_sheet(
        records_a,
        SHEET_A_PATH,
        f"Step 2 Verification: Group A Mini/Small Button Labels ({len(records_a)} sprites) - Noto Sans KR ExtraBold",
        "Columns: Metadata | JP 원본 | 기존 CUR | 신규 (2번폰트) | 버튼 베이스 합성 (button_mini1 / mini_long1 / middle1)",
        wide_mode=False,
    )
    build_contact_sheet(
        records_b,
        SHEET_B_PATH,
        f"Step 3 Verification: Group B Outlined Pure Button Labels ({len(records_b)} sprites, ZERO icons) - Noto Sans KR ExtraBold",
        "Columns: Metadata | JP 원본 | 기존 CUR | 신규 (2번폰트+원본테두리) | 버튼 베이스 합성 (button_large1 / exlarge1 / mini_long1)",
        wide_mode=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
