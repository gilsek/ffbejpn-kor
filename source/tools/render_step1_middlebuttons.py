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

CATALOG_PATH = ROOT / "build/out/button_sprites/catalog.json"
OCR_PATH = ROOT / "build/out/sprite_work/ocr.json"
LABELS_DIR = ROOT / "translations/ui-ko/sprites/labels"
MANIFEST_PATH = ROOT / "translations/ui-ko/sprites/labels_manifest.json"
SHEET_PATH = ROOT / "build/out/button_sprites/sheets/09_step1_middlebutton_all.png"

FONT_SPEC = {
    "name": "Noto Sans KR ExtraBold",
    "path": "C:/Windows/Fonts/NotoSansKR-VF.ttf",
    "weight_axis": 850,
}

TARGET_SUB_ORIGINS = {
    "rendered",
    "unit_review",
    "en_memorial",
    "unpatched_candidate",
    "ocr_jp",
}

EXPLICIT_KO = {
    "middlebutton_label_flick.png": "플릭",
    "middlebutton_verylong_label_batchdownload.png": "일괄 다운로드",
    "middlebutton_label_gimmicklist.png": "기믹 목록",
    "middlebutton_label_home.png": "홈",
    "middlebutton_verylong_label_digest.png": "다이제스트로",
    "middlebutton_label_gacha_panelreset.png": "패널 리셋",
    "middlebutton_labe_remove_all.png": "모두 해제",
    "middlebutton_label_return.png": "뒤로",
    "middlebutton_label_takeout.png": "보관함에서 꺼내기",
}

TWO_LINE_KO = {
    "middlebutton_label_equipfav.png": "즐겨찾기\n장비",
    "middlebutton_label_favorite_save.png": "즐겨찾기\n등록",
    "middlebutton_label_owneqp_remove.png": "이 유닛만\n장비 해제",
    "middlebutton_label_partyuniteqp_except_remove.png": "파티 외 유닛\n장비 해제",
    "middlebutton_label_partyuniteqp_remove.png": "파티 유닛\n장비 해제",
    "middlebutton_label_powerup_braveability.png": "브레이브\n어빌리티 강화",
    "middlebutton_s_label_equipfav.png": "즐겨찾기\n등록",
}

TRACKING_PX = -0.6
MAX_WIDTH_RATIO = 0.88


def load_catalog_entries(path: Path) -> list[dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        for key in ("entries", "items", "sprites", "rows"):
            val = raw.get(key)
            if isinstance(val, list):
                return val
        return [dict(v, name=k) if isinstance(v, dict) and "name" not in v else v for k, v in raw.items() if isinstance(v, dict)]
    raise RuntimeError(f"Unsupported catalog structure: {type(raw)}")


def load_ocr_map(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    items = raw if isinstance(raw, list) else (raw.get("items") or raw.get("entries") or raw)
    if isinstance(items, dict):
        for k, v in items.items():
            if isinstance(v, dict):
                txt = v.get("ko") or v.get("ko_translation") or v.get("translation") or v.get("text_ko")
                if txt:
                    out[k] = str(txt)
            elif isinstance(v, str):
                out[k] = v
    elif isinstance(items, list):
        for item in items:
            if not isinstance(item, dict):
                continue
            name = item.get("name") or item.get("file") or item.get("sprite")
            txt = item.get("ko") or item.get("ko_translation") or item.get("translation") or item.get("text_ko")
            if name and txt:
                out[str(name)] = str(txt)
    return out


def build_image_index(root_dirs: list[Path]) -> dict[str, Path]:
    idx: dict[str, Path] = {}
    for d in root_dirs:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*.png")):
            idx.setdefault(p.name, p)
    return idx


def resolve_jp_and_cur(
    entry: dict,
    name: str,
    jp_idx: dict[str, Path],
    cur_idx: dict[str, Path],
) -> tuple[Path, Path | None]:
    jp_path: Path | None = None
    cur_path: Path | None = None

    for k in ("jp_path", "jp_orig_path", "jp_file", "orig_path"):
        v = entry.get(k)
        if isinstance(v, str) and v.endswith(".png"):
            cand = Path(v) if Path(v).is_absolute() else (ROOT / v)
            if cand.exists():
                jp_path = cand
                break

    for k in ("cur_path", "ko_path", "current_path"):
        v = entry.get(k)
        if isinstance(v, str) and v.endswith(".png"):
            cand = Path(v) if Path(v).is_absolute() else (ROOT / v)
            if cand.exists():
                cur_path = cand
                break

    if jp_path is None:
        jp_path = jp_idx.get(name) or B.find_first(ROOT / "build/out", name)
    if jp_path is None or not jp_path.exists():
        raise FileNotFoundError(f"Could not find JP original sprite for {name}")

    label_cur = LABELS_DIR / name
    if cur_path is None and label_cur.exists():
        cur_path = label_cur
    if cur_path is None:
        cur_path = cur_idx.get(name)

    return jp_path, cur_path


def measure_jp_metrics(jp_im: Image.Image) -> tuple[float, float]:
    w, h = jp_im.size
    arr = np.array(jp_im.convert("RGBA"))
    ys = np.where(arr[:, :, 3] > 40)[0]
    if len(ys) == 0:
        raise RuntimeError(f"JP original sprite has no visible pixels (a>40): size={(w, h)}")
    y_min = int(ys.min())
    y_max = int(ys.max())
    jp_ink_h = float(y_max - y_min + 1)
    jp_cy = (y_min + y_max) / 2.0 - 0.5
    cy = float(np.clip(jp_cy, h * 0.43, h * 0.48))
    return jp_ink_h, cy


def measure_ink_bbox_height(mask: Image.Image) -> int:
    arr = np.array(mask)
    ys = np.where(arr > 40)[0]
    if len(ys) == 0:
        return 0
    return int(ys.max() - ys.min() + 1)


def render_single_line(
    text: str, w: int, h: int, target_ink_h: float, cy: float
) -> tuple[Image.Image, int]:
    y_center_ratio = cy / float(h)
    mask, _ = F.render_mask_by_ink_h(
        FONT_SPEC,
        text,
        w,
        h,
        target_ink_h=target_ink_h,
        tracking_px=TRACKING_PX,
        max_width_ratio=MAX_WIDTH_RATIO,
        y_center_ratio=y_center_ratio,
        stroke_px=0.0,
    )
    rgba = B.make_solid_layer((255, 255, 255), mask)
    return rgba, measure_ink_bbox_height(mask)


def _render_unclipped_line(text: str, canvas_w: int, canvas_h: int, target_ink_h: float) -> Image.Image:
    mask, _ = F.render_mask_by_ink_h(
        FONT_SPEC,
        text,
        canvas_w,
        canvas_h,
        target_ink_h=target_ink_h,
        tracking_px=TRACKING_PX,
        max_width_ratio=10.0,
        y_center_ratio=0.5,
        stroke_px=0.0,
    )
    bb = mask.getbbox()
    if bb is None:
        raise RuntimeError(f"Rendered empty mask for line: {text!r}")
    return mask.crop(bb)


def render_two_line(text: str, w: int, h: int, cy: float) -> tuple[Image.Image, float]:
    lines = text.split("\n")
    if len(lines) != 2:
        raise ValueError(f"Expected 2 lines, got {len(lines)}: {text!r}")

    base_ink_h = 14.5 if w <= 96 else 16.0
    line_gap = 4
    temp_w = max(w * 2, 320)
    temp_h = 64

    crop1 = _render_unclipped_line(lines[0], temp_w, temp_h, base_ink_h)
    crop2 = _render_unclipped_line(lines[1], temp_w, temp_h, base_ink_h)

    max_bw = max(crop1.width, crop2.width)
    max_allowed_w = w * MAX_WIDTH_RATIO
    eff_ink_h = base_ink_h
    if max_bw > max_allowed_w:
        eff_ink_h = base_ink_h * (max_allowed_w / float(max_bw))
        crop1 = _render_unclipped_line(lines[0], temp_w, temp_h, eff_ink_h)
        crop2 = _render_unclipped_line(lines[1], temp_w, temp_h, eff_ink_h)

    total_h = crop1.height + line_gap + crop2.height
    if total_h > h - 4:
        v_scale = (h - 6) / float(total_h)
        eff_ink_h *= v_scale
        crop1 = _render_unclipped_line(lines[0], temp_w, temp_h, eff_ink_h)
        crop2 = _render_unclipped_line(lines[1], temp_w, temp_h, eff_ink_h)
        total_h = crop1.height + line_gap + crop2.height

    canvas_mask = Image.new("L", (w, h), 0)
    top_y = int(round(cy - total_h / 2.0))
    top_y = max(1, min(h - total_h - 1, top_y))

    x1 = int(round((w - crop1.width) / 2.0))
    x2 = int(round((w - crop2.width) / 2.0))
    y2 = top_y + crop1.height + line_gap

    canvas_mask.paste(crop1, (x1, top_y))
    canvas_mask.paste(crop2, (x2, y2))

    rgba = B.make_solid_layer((255, 255, 255), canvas_mask)
    return rgba, eff_ink_h


def pick_base_name(w: int) -> str:
    if w <= 96:
        return "button_middle1.png"
    if w <= 174:
        return "button_middle_long1.png"
    return "button_middle_verylong1.png"


def build_contact_sheet(records: list[dict], base_paths: dict[str, Path]) -> None:
    SHEET_PATH.parent.mkdir(parents=True, exist_ok=True)
    font_sm = B.load_ui_font(12, bold=False)
    font_bd = B.load_ui_font(13, bold=True)
    font_hdr = B.load_ui_font(16, bold=True)

    cols = 2
    card_w = 1140
    row_h = 74
    header_h = 84
    col_hdr_h = 28
    margin_x = 16
    gutter_x = 18

    n_rows = (len(records) + cols - 1) // cols
    sheet_w = margin_x * 2 + cols * card_w + gutter_x
    sheet_h = header_h + col_hdr_h + n_rows * row_h + 24

    sheet = Image.new("RGBA", (sheet_w, sheet_h), (20, 23, 29, 255))
    draw = ImageDraw.Draw(sheet)

    draw.text(
        (margin_x, 14),
        f"Step 1 Verification: middlebutton_*label* ({len(records)} sprites) - Noto Sans KR ExtraBold (weight=850)",
        font=font_hdr,
        fill=(240, 244, 250, 255),
    )
    draw.text(
        (margin_x, 44),
        "Columns: Metadata | JP 원본 | 기존 CUR | 신규 2번폰트 | 버튼 베이스 합성 (button_middle1 / long1 / verylong1)",
        font=font_sm,
        fill=(165, 178, 196, 255),
    )

    col_offsets = [
        (0, 295, "Sprite / Meta"),
        (298, 200, "JP 원본"),
        (504, 200, "기존 CUR"),
        (710, 200, "신규 (2번폰트)"),
        (916, 218, "버튼 베이스 합성"),
    ]

    for c_idx in range(cols):
        bx = margin_x + c_idx * (card_w + gutter_x)
        for ox, cw, title in col_offsets:
            draw.rectangle([bx + ox, header_h, bx + ox + cw, header_h + col_hdr_h - 4], fill=(32, 37, 46, 255))
            draw.text((bx + ox + 6, header_h + 5), title, font=font_sm, fill=(210, 222, 240, 255))

    cell_h = row_h - 6
    for idx, rec in enumerate(records):
        c_idx = idx // n_rows
        r_idx = idx % n_rows
        bx = margin_x + c_idx * (card_w + gutter_x)
        by = header_h + col_hdr_h + r_idx * row_h

        bg_fill = (26, 30, 38, 255) if (r_idx % 2 == 0) else (22, 26, 33, 255)
        draw.rectangle([bx, by, bx + card_w, by + cell_h], fill=bg_fill, outline=(48, 55, 68, 255))

        meta_lines = [
            f"#{idx + 1:02d} {rec['name']}",
            f"{rec['w']}x{rec['h']} | jpH={rec['jp_ink_h']:.0f} -> newH={rec['new_ink_h']:.0f} | cy={rec['cy']:.1f}",
            f"KO: {rec['ko_text'].replace(chr(10), ' / ')}",
        ]
        draw.text((bx + 6, by + 6), meta_lines[0], font=font_bd, fill=(235, 240, 248, 255))
        draw.text((bx + 6, by + 25), meta_lines[1], font=font_sm, fill=(140, 195, 245, 255))
        draw.text((bx + 6, by + 43), meta_lines[2], font=font_sm, fill=(255, 225, 130, 255))

        boxes = [
            (bx + 298, by + 4, 200, cell_h - 8),
            (bx + 504, by + 4, 200, cell_h - 8),
            (bx + 710, by + 4, 200, cell_h - 8),
            (bx + 916, by + 4, 218, cell_h - 8),
        ]

        imgs = [
            rec["jp_im"],
            rec["cur_im"],
            rec["new_im"],
            rec["comp_im"],
        ]

        for b_idx, (x0, y0, bw, bh) in enumerate(boxes):
            im = imgs[b_idx]
            if im is None:
                draw.rectangle([x0, y0, x0 + bw - 1, y0 + bh - 1], fill=(32, 36, 44, 255), outline=(58, 66, 80, 255))
                draw.text((x0 + 10, y0 + bh // 2 - 7), "(none)", font=font_sm, fill=(130, 130, 145, 255))
            else:
                B.paste_fit(sheet, im, (x0, y0, x0 + bw - 1, y0 + bh - 1), max_scale=1.15)

    sheet.save(SHEET_PATH, format="PNG")
    print(f"Saved contact sheet: {SHEET_PATH} ({sheet_w}x{sheet_h})")


def main() -> int:
    if not CATALOG_PATH.exists():
        raise FileNotFoundError(f"Missing catalog: {CATALOG_PATH}")
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Missing manifest: {MANIFEST_PATH}")

    catalog_entries = load_catalog_entries(CATALOG_PATH)
    manifest_raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    ocr_map = load_ocr_map(OCR_PATH)

    if isinstance(manifest_raw, dict) and "entries" in manifest_raw and isinstance(manifest_raw["entries"], dict):
        manifest_map = manifest_raw["entries"]
    elif isinstance(manifest_raw, dict):
        manifest_map = manifest_raw
    else:
        raise RuntimeError(f"Unsupported labels_manifest.json structure: {type(manifest_raw)}")

    jp_dirs = [
        ROOT / "build/out/button_sprites/jp_orig",
        ROOT / "build/out/button_sprites/jp",
        ROOT / "build/out/sprite_work/jp",
        ROOT / "build/out/sprite_work/jp_orig",
    ]
    cur_dirs = [
        LABELS_DIR,
        ROOT / "build/out/button_sprites/cur",
        ROOT / "build/out/button_sprites/cur_ko",
    ]
    jp_idx = build_image_index(jp_dirs)
    cur_idx = build_image_index(cur_dirs)

    base_paths: dict[str, Path] = {}
    for bname in ("button_middle1.png", "button_middle_long1.png", "button_middle_verylong1.png"):
        bp = B.find_first(ROOT / "build/out", bname) or B.find_first(ROOT / "translations", bname)
        if bp is None or not bp.exists():
            raise FileNotFoundError(f"Could not locate button base sprite: {bname}")
        base_paths[bname] = bp

    selected_by_name: dict[str, dict] = {}
    pattern = re.compile(r"^(middlebutton_|middleButton_).*labe", re.I)

    for entry in catalog_entries:
        src = entry.get("source")
        name = entry.get("name")
        sub_origin = entry.get("sub_origin")
        if src not in ("common.cpk", "resources.cpk") or not name:
            continue
        if not pattern.match(name):
            continue
        if sub_origin in TARGET_SUB_ORIGINS or name == "middlebutton_label_return.png":
            if name not in selected_by_name:
                selected_by_name[name] = entry

    target_names = sorted(selected_by_name.keys())
    print(f"Selected {len(target_names)} Step-1 middlebutton sprites.")

    # Pick a template entry for any previously-unmanifested sprites
    template_entry: dict = {}
    for v in manifest_map.values():
        if isinstance(v, dict):
            template_entry = dict(v)
            break

    records: list[dict] = []
    LABELS_DIR.mkdir(parents=True, exist_ok=True)

    for name in target_names:
        entry = selected_by_name[name]
        jp_path, cur_path = resolve_jp_and_cur(entry, name, jp_idx, cur_idx)
        jp_im = Image.open(jp_path).convert("RGBA")
        cur_im = Image.open(cur_path).convert("RGBA") if (cur_path and cur_path.exists()) else None
        w, h = jp_im.size

        if name in TWO_LINE_KO:
            ko_text = TWO_LINE_KO[name]
        elif name in EXPLICIT_KO:
            ko_text = EXPLICIT_KO[name]
        else:
            m_entry = manifest_map.get(name) if isinstance(manifest_map.get(name), dict) else {}
            ko_raw = (
                m_entry.get("translation")
                or ocr_map.get(name)
                or entry.get("ko_translation")
                or entry.get("ocr_ko_hint")
                or ""
            )
            ko_text = str(ko_raw).strip()

        if not ko_text:
            raise RuntimeError(f"Missing KO translation for {name}")

        jp_ink_h, cy = measure_jp_metrics(jp_im)

        if "\n" in ko_text:
            new_im, eff_ink_h = render_two_line(ko_text, w, h, cy)
            # Measure composite ink height only on first line or full alpha bounds for logging
            new_ink_h = float(eff_ink_h)
        else:
            if h >= 48:
                target_ink_h = float(np.clip(jp_ink_h * 0.86, 17.5, 24.5))
            else:
                target_ink_h = float(np.clip(jp_ink_h * 0.84, 15.0, 21.0))
            new_im, measured_h = render_single_line(ko_text, w, h, target_ink_h, cy)
            new_ink_h = float(measured_h)

        # Save RGBA PNG
        out_path = LABELS_DIR / name
        new_im.save(out_path, format="PNG")
        new_sha = hashlib.sha256(out_path.read_bytes()).hexdigest()

        # Update manifest entry cleanly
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

        base_name = pick_base_name(w)
        comp_im = B.composite_on_base(base_paths[base_name], new_im)

        records.append(
            {
                "name": name,
                "w": w,
                "h": h,
                "jp_ink_h": jp_ink_h,
                "new_ink_h": new_ink_h,
                "cy": cy,
                "ko_text": ko_text,
                "sha256": new_sha,
                "jp_im": jp_im,
                "cur_im": cur_im,
                "new_im": new_im,
                "comp_im": comp_im,
            }
        )
        print(
            f"  {name:<46} {w:3d}x{h:<2d} jpH={jp_ink_h:4.1f} newH={new_ink_h:4.1f} cy={cy:4.1f} | {manifest_trans}"
        )

    MANIFEST_PATH.write_text(json.dumps(manifest_raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated manifest: {MANIFEST_PATH} ({len(records)} entries updated)")

    build_contact_sheet(records, base_paths)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
