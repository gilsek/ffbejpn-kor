#!/usr/bin/env python3
"""Prepare 3x4 sprite grid for single-call batch AI image generation & slice result into Sheet 23."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_remaining_sprite_sheets as R  # noqa: E402

SHEETS_DIR = ROOT / "build/out/button_sprites/sheets"
INPUT_GRID = SHEETS_DIR / "ai_grid_test_input.png"
META_JSON = SHEETS_DIR / "ai_grid_test_meta.json"
FLAT_BACKUP_DIR = ROOT / "build/out/button_sprites/step5_flat_backup"
OUT_SHEET = SHEETS_DIR / "23_ai_grid_batch_test.png"
ARTIFACT_DIR = Path(
    r"C:\Users\USER\.gemini\antigravity\brain\af0e94c4-9f1d-4fec-9bee-6455d436e2b0"
)

# (row_1based, col_1based, filename, ja, ko, kind, target_jp_h, style_note)
CELL_SPECS: list[tuple[int, int, str, str, str, str, int, str]] = [
    (1, 1, "cre_status_complete.png", "完成", "완성", "effect", 26, "warm golden glow, white core, dark/amber outline, slight italic slant"),
    (1, 2, "explore_txt_return.png", "帰還!", "귀환!", "effect", 38, "bright warm yellow-gold outer aura, white core, italic slant"),
    (1, 3, "expt_achieved.png", "獲得済!!", "획득 완료!", "effect", 24, "diagonal upward tilt (~10 deg), vivid crimson glow, white bold core; keep full 24px native char height and condense width horizontally instead of shrinking height"),
    (2, 1, "gacha_executed.png", "召喚済み", "소환 완료", "effect", 24, "crisp white fill with vivid red inner outline + thick black outer outline"),
    (2, 2, "home_label_cp.png", "CP開催中", "CP 개최 중", "effect", 16, "electric bright cyan-blue neon glow and white core; keep full 16px native char height (76px on grid), tighten horizontal spacing instead of shrinking height"),
    (2, 3, "rb_winningstreak.png", "連勝中!!", "연승 중!!", "effect", 30, "italic slant, yellow-to-orange vertical gradient, red + black thick double outline"),
    (3, 1, "unit_saleonly.png", "売却専用", "매각 전용", "effect", 22, "bright yellow bold text and dark drop shadow at lower-center"),
    # Unified 64px tab series: target_jp_h MUST match identically (20px = 31% of tab height)
    (3, 2, "achieve_tab_total_1.png", "総合", "종합", "plate", 20, "[64px TAB SERIES - EXACT 31% TAB HEIGHT] keep red glossy plate and silver corner filigree intact; centered white text with dark crimson outline; EXACT same font height as (3,3) 공적 and (4,1) 2 박스 — do NOT oversize"),
    (3, 3, "achieve_tab_achieve_1.png", "功績", "공적", "plate", 20, "[64px TAB SERIES - EXACT 31% TAB HEIGHT] keep emerald-mint glowing plate and silver top frame intact; centered white text with dark teal outline; EXACT same font height as (3,2) 종합"),
    (4, 1, "gacha_boxtab_red_2_1.png", "2ボックス", "2 박스", "plate", 20, "[64px TAB SERIES - EXACT 31% TAB HEIGHT] keep dark crimson tab plate and metallic border intact; centered crisp white text with dark outline; match (3,2)/(3,3) tab font height"),
    (4, 2, "quest_button_raid_ranking1.png", "ランキング\n詳細", "랭킹\n상세", "plate", 17, "[COMPACT 2-LINE OCTAGON] keep crimson octagonal plate and ornate gold corner filigree intact; compact 16%-height lines (43px per line on grid) leaving generous dark red margin around text just like JP"),
    (4, 3, "quest_button_mission_details1.png", "詳細", "상세", "plate", 18, "[ICON + LABEL BUTTON] keep cyan beveled button plate AND keep white magnifying glass icon on the left untouched; crisp white `상세` to its right at 47% button height (90px on grid), matching magnifying glass height"),
]

BG_RGB = (34, 38, 46)       # #22262E
GRID_RGB = (72, 80, 96)     # #485060
CELL_W = 512
CELL_H = 384
COLS = 3
ROWS = 4


def build_input_grid() -> None:
    canvas = Image.new("RGBA", (COLS * CELL_W, ROWS * CELL_H), BG_RGB + (255,))
    draw = ImageDraw.Draw(canvas)

    # Thin #485060 grid lines between cells
    for c in range(1, COLS):
        x = c * CELL_W
        draw.line([(x, 0), (x, ROWS * CELL_H)], fill=GRID_RGB + (255,), width=2)
    for r in range(1, ROWS):
        y = r * CELL_H
        draw.line([(0, y), (COLS * CELL_W, y)], fill=GRID_RGB + (255,), width=2)
    draw.rectangle([0, 0, COLS * CELL_W - 1, ROWS * CELL_H - 1], outline=GRID_RGB + (255,), width=2)

    meta = []
    prompt_lines = []
    for r, c, fn, ja, ko, kind, target_jp_h, note in CELL_SPECS:
        jp = R.resolve_jp_image(fn).convert("RGBA")
        scale = min(420.0 / jp.width, 260.0 / jp.height)
        nw = max(1, int(round(jp.width * scale)))
        nh = max(1, int(round(jp.height * scale)))
        scaled = jp.resize((nw, nh), Image.Resampling.LANCZOS)

        cx0 = (c - 1) * CELL_W
        cy0 = (r - 1) * CELL_H
        px = cx0 + (CELL_W - nw) // 2
        py = cy0 + (CELL_H - nh) // 2
        canvas.paste(scaled, (px, py), scaled)

        target_grid_h = max(1, int(round(target_jp_h * scale)))
        h_pct = int(round(100.0 * target_jp_h / jp.height))
        meta.append(
            {
                "row": r,
                "col": c,
                "name": fn,
                "ja": ja,
                "ko": ko,
                "kind": kind,
                "orig_size": [jp.width, jp.height],
                "target_jp_h": target_jp_h,
                "target_grid_h": target_grid_h,
                "h_pct": h_pct,
                "cell_box": [cx0, cy0, CELL_W, CELL_H],
                "paste_box": [px, py, nw, nh],
            }
        )
        ja_s = ja.replace("\n", " / ")
        ko_s = ko.replace("\n", " / ")
        prompt_lines.append(
            f"- Row {r}, Col {c} (`{fn}`): replace `{ja_s}` with `{ko_s}` | "
            f"FONT HEIGHT LOCK: {target_grid_h}px on sheet ({target_jp_h}px native = {h_pct}% of sprite height) | {note}"
        )

    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(INPUT_GRID)
    META_JSON.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (SHEETS_DIR / "ai_grid_test_prompt_specs.txt").write_text("\n".join(prompt_lines) + "\n", encoding="utf-8")
    print(f"Wrote {INPUT_GRID} ({canvas.size}) and {META_JSON} ({len(meta)} cells)")


def extract_sprite_from_cell(cell_rgb: np.ndarray, paste_box_rel: tuple[int, int, int, int], jp: Image.Image, kind: str) -> Image.Image:
    """Crop sprite region from AI cell and restore crisp alpha at original JP resolution."""
    px, py, nw, nh = paste_box_rel
    ch, cw = cell_rgb.shape[:2]

    # Sample cell border corners to measure actual generated background RGB in this cell
    border_pixels = np.concatenate([
        cell_rgb[:14, :60].reshape(-1, 3),
        cell_rgb[:14, -60:].reshape(-1, 3),
        cell_rgb[-14:, :60].reshape(-1, 3),
        cell_rgb[-14:, -60:].reshape(-1, 3),
    ], axis=0)
    bg_med = np.median(border_pixels, axis=0).astype(np.float32)

    # First check bounding box of non-background pixels inside padded cell interior (excluding grid lines)
    diff_bg = np.linalg.norm(cell_rgb.astype(np.float32) - bg_med[None, None, :], axis=2)

    if kind == "plate":
        # Exact paste_box mapped linearly if AI kept 1536x1536 geometry; also refine slight +/-8px shift via edge alignment
        pad = 24
        y0 = max(4, py - pad)
        y1 = min(ch - 4, py + nh + pad)
        x0 = max(4, px - pad)
        x1 = min(cw - 4, px + nw + pad)
        sub_diff = diff_bg[y0:y1, x0:x1] > 20.0
        if sub_diff.sum() > 100:
            ys, xs = np.where(sub_diff)
            by0, by1 = y0 + int(ys.min()), y0 + int(ys.max()) + 1
            bx0, bx1 = x0 + int(xs.min()), x0 + int(xs.max()) + 1
            # Blend detected box with expected JP ink box to handle slight shift without cropping borders
            jp_arr = np.array(jp)
            jys, jxs = np.where(jp_arr[:, :, 3] > 20)
            jp_w, jp_h = jp.size
            # Expected scaled ink fraction
            expected_box = (px, py, px + nw, py + nh)
            # Use detected outer silhouette mapped to JP's ink bbox!
            j_ix0, j_iy0 = int(jxs.min()), int(jys.min())
            j_ix1, j_iy1 = int(jxs.max()) + 1, int(jys.max()) + 1
            ai_ink = Image.fromarray(cell_rgb[by0:by1, bx0:bx1]).convert("RGBA")
            target_iw, target_ih = j_ix1 - j_ix0, j_iy1 - j_iy0
            ai_ink_rz = ai_ink.resize((target_iw, target_ih), Image.Resampling.LANCZOS)
            out_rgb = Image.new("RGBA", (jp_w, jp_h), (0, 0, 0, 0))
            out_rgb.paste(ai_ink_rz, (j_ix0, j_iy0))
            # Apply original JP alpha channel so plate corners/transparent rim stay 100% crisp
            out_arr = np.array(out_rgb)
            out_arr[:, :, 3] = jp_arr[:, :, 3]
            return Image.fromarray(out_arr, "RGBA")
        crop = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize(jp.size, Image.Resampling.LANCZOS).convert("RGBA")
        arr = np.array(crop)
        arr[:, :, 3] = np.array(jp)[:, :, 3]
        return Image.fromarray(arr, "RGBA")

    # Floating effect/glow sprite: crop around paste_box with margin & flood-fill background key
    margin_x = 36
    margin_y = 32
    rx0 = max(6, px - margin_x)
    rx1 = min(cw - 6, px + nw + margin_x)
    ry0 = max(6, py - margin_y)
    ry1 = min(ch - 6, py + nh + margin_y)
    sub = cell_rgb[ry0:ry1, rx0:rx1].copy()
    sub_diff = np.linalg.norm(sub.astype(np.float32) - bg_med[None, None, :], axis=2)

    # Connected-component / flood-fill from borders of sub to find exterior background
    bg_cand = (sub_diff < 22.0).astype(np.uint8)
    ff = bg_cand.copy()
    mask_ff = np.zeros((ff.shape[0] + 2, ff.shape[1] + 2), dtype=np.uint8)
    sh, sw = ff.shape
    for sx in range(sw):
        if ff[0, sx] == 1:
            cv2.floodFill(ff, mask_ff, (sx, 0), 2)
        if ff[sh - 1, sx] == 1:
            cv2.floodFill(ff, mask_ff, (sx, sh - 1), 2)
    for sy in range(sh):
        if ff[sy, 0] == 1:
            cv2.floodFill(ff, mask_ff, (0, sy), 2)
        if ff[sy, sw - 1] == 1:
            cv2.floodFill(ff, mask_ff, (sw - 1, sy), 2)
    ext_bg = (ff == 2)

    # Also treat isolated small background holes inside Hangul loops (ㅇ, ㅁ, ㅎ, etc.) if very close to bg_med and surrounded cleanly
    holes = (sub_diff < 14.0) & ~ext_bg
    # Keep dark outlines (lum < 28 when bg_med ~ 38 -> diff small? Check lum too!)
    lum_sub = 0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]
    bg_lum = float(0.299 * bg_med[0] + 0.587 * bg_med[1] + 0.114 * bg_med[2])
    # Dark black outline has lum < 18, distinct from gray bg_lum ~ 38!
    true_ext_bg = ext_bg & (lum_sub > 20.0)

    # Soft alpha matte around ext_bg boundary using distance to bg_med
    alpha = np.where(true_ext_bg, 0, 255).astype(np.float32)
    # Soft feather 1-2px into glow/edge where close to bg_med
    near_edge = cv2.dilate(true_ext_bg.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    semi = near_edge & ~true_ext_bg & (sub_diff < 42.0) & (lum_sub > 20.0)
    alpha[semi] = np.clip((sub_diff[semi] - 16.0) / 26.0 * 255.0, 0.0, 255.0)
    # Interior holes like ㅇ/ㅁ inside white glyphs
    # Only punch hole if neighbors are white/bright text strokes (avoid punching black outlines!)
    holes_safe = holes & (np.abs(sub[:, :, 0].astype(float) - bg_med[0]) < 12) & (np.abs(sub[:, :, 2].astype(float) - bg_med[2]) < 12)
    alpha[holes_safe] = 0.0

    # Color decontamination on semi-transparent border pixels to remove gray bg halo
    rgba = np.zeros((sh, sw, 4), dtype=np.uint8)
    rgba[:, :, :3] = sub
    a_norm = alpha / 255.0
    nz = (alpha > 8) & (alpha < 245)
    for ch_i in range(3):
        fg = np.where(nz, (sub[:, :, ch_i].astype(np.float32) - (1.0 - a_norm) * bg_med[ch_i]) / np.maximum(a_norm, 0.08), sub[:, :, ch_i].astype(np.float32))
        rgba[:, :, ch_i] = np.clip(np.round(fg), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(np.round(alpha), 0, 255).astype(np.uint8)

    # Fit segmented foreground bbox into original JP ink bbox
    ys, xs = np.where(rgba[:, :, 3] > 20)
    if len(xs) < 10:
        return Image.fromarray(rgba, "RGBA").resize(jp.size, Image.Resampling.LANCZOS)
    fg_crop = Image.fromarray(rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1], "RGBA")

    jp_arr = np.array(jp)
    jys, jxs = np.where(jp_arr[:, :, 3] > 20)
    jx0, jy0 = int(jxs.min()), int(jys.min())
    jw = int(jxs.max() - jxs.min() + 1)
    jh = int(jys.max() - jys.min() + 1)

    scale_y = jh / max(1, fg_crop.height)
    scale_x = min(scale_y, jw / max(1, fg_crop.width))
    fw = max(1, int(round(fg_crop.width * scale_x)))
    fh = max(1, int(round(fg_crop.height * scale_y)))
    fg_rz = fg_crop.resize((fw, fh), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", jp.size, (0, 0, 0, 0))
    out.paste(fg_rz, (jx0 + (jw - fw) // 2, jy0 + (jh - fh) // 2), fg_rz)
    return out


def make_checker(w: int, h: int, sq: int = 8) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w]
    c = ((xx // sq + yy // sq) % 2 == 0)
    arr = np.empty((h, w, 3), dtype=np.uint8)
    arr[c] = (34, 42, 54)
    arr[~c] = (24, 30, 40)
    return Image.fromarray(arr, "RGB")


def paste_fit(canvas: Image.Image, im: Image.Image, box: tuple[int, int, int, int]) -> None:
    x, y, bw, bh = box
    checker = make_checker(bw, bh, 8).convert("RGBA")
    scale = min(1.8 if im.width < 120 and im.height < 60 else 1.0, (bw - 10) / max(1, im.width), (bh - 10) / max(1, im.height))
    nw = max(1, int(round(im.width * scale)))
    nh = max(1, int(round(im.height * scale)))
    rz = im.resize((nw, nh), Image.Resampling.LANCZOS) if abs(scale - 1.0) > 1e-3 else im
    checker.paste(rz, ((bw - nw) // 2, (bh - nh) // 2), rz)
    canvas.paste(checker.convert("RGB"), (x, y))
    ImageDraw.Draw(canvas).rectangle([x, y, x + bw - 1, y + bh - 1], outline=(78, 92, 114), width=1)


def slice_and_build_sheet(gen_path: Path) -> None:
    meta = json.loads(META_JSON.read_text(encoding="utf-8"))
    gen_im = Image.open(gen_path).convert("RGB")
    if gen_im.size != (COLS * CELL_W, ROWS * CELL_H):
        gen_im = gen_im.resize((COLS * CELL_W, ROWS * CELL_H), Image.Resampling.LANCZOS)
    gen_arr = np.array(gen_im)

    sliced_dir = SHEETS_DIR / "ai_grid_test_sliced"
    sliced_dir.mkdir(parents=True, exist_ok=True)

    # Render Sheet 23: 2 columns x 6 rows
    sheet_w = 2160
    header_h = 104
    cols_s = 2
    rows_s = (len(meta) + cols_s - 1) // cols_s
    row_h_s = 132
    total_h = header_h + rows_s * row_h_s + 24

    sheet = Image.new("RGB", (sheet_w, total_h), (14, 18, 25))
    d = ImageDraw.Draw(sheet)
    f_title = R.load_cjk_font(26)
    f_sub = R.load_cjk_font(16)
    f_meta = R.load_cjk_font(14)
    f_small = R.load_cjk_font(12)

    d.rectangle([0, 0, sheet_w, header_h - 4], fill=(22, 32, 44))
    d.text((28, 16), "23. [AI 타일 시트 1회 호출 테스트] 12종 효과·배경 스프라이트 일괄 생성 vs 기존 코드 합성", font=f_title, fill=(242, 246, 255))
    d.text((28, 56), f"원본 격자 1회 호출({gen_path.name}) 분할 결과 — 좌: JP 원본 | 중: 기존 코드 합성/실패본(폐기) | 우: AI 타일 시트 1회 동시 생성본", font=f_sub, fill=(168, 212, 255))

    poly_preview_mod = None
    try:
        import preview_section3_polyfit as P  # noqa: E402
        poly_preview_mod = P
    except Exception:
        pass

    pad_x = 20
    cw = (sheet_w - pad_x * 2 - 14 * (cols_s - 1)) // cols_s
    for idx, entry in enumerate(meta):
        r_idx = idx // cols_s
        c_idx = idx % cols_s
        cx = pad_x + c_idx * (cw + 14)
        cy = header_h + r_idx * row_h_s
        d.rectangle([cx, cy, cx + cw - 1, cy + row_h_s - 8], fill=(20, 26, 36), outline=(62, 84, 108))

        fn = entry["name"]
        gx0, gy0, gcw, gch = entry["cell_box"]
        px, py, nw, nh = entry["paste_box"]
        cell_rgb = gen_arr[gy0 : gy0 + gch, gx0 : gx0 + gcw]
        jp_im = R.resolve_jp_image(fn).convert("RGBA")
        ai_im = extract_sprite_from_cell(cell_rgb, (px - gx0, py - gy0, nw, nh), jp_im, entry["kind"])
        ai_im.save(sliced_dir / fn)

        # Previous discarded comparison image
        if (FLAT_BACKUP_DIR / fn).exists():
            old_im = Image.open(FLAT_BACKUP_DIR / fn).convert("RGBA")
            old_tag = "기존 평면 코드(폐기)"
        elif poly_preview_mod and fn in poly_preview_mod.FAMILY_CFG:
            clean_bg = poly_preview_mod.erase_plate_polyfit(fn, poly_preview_mod.FAMILY_CFG[fn])
            old_im = poly_preview_mod.render_ko_on_clean_plate(fn, clean_bg, entry["ko"], poly_preview_mod.FAMILY_CFG[fn])
            old_tag = "기존 polyfit 시안(폐기)"
        else:
            old_p = ROOT / "build/out/sprite_work/ocrmask_all/erased" / fn
            if not old_p.exists():
                old_p = ROOT / "build/out/sprite_work/ocrmask_all/ko" / fn
            old_im = Image.open(old_p).convert("RGBA") if old_p.exists() else Image.new("RGBA", jp_im.size, (0, 0, 0, 0))
            old_tag = "기존 ocrmask(폐기)"

        ja_disp = entry["ja"].replace("\n", " ")
        ko_disp = entry["ko"].replace("\n", " ")
        d.text(
            (cx + 12, cy + 6),
            f"#{idx+1:02d} (R{entry['row']}C{entry['col']}) {fn} ({jp_im.width}x{jp_im.height}) | JP:{ja_disp} -> KO:{ko_disp}",
            font=f_meta,
            fill=(220, 236, 255),
        )
        slot_w = (cw - 48) // 3
        slot_h = row_h_s - 38
        s1, s2, s3 = cx + 12, cx + 22 + slot_w, cx + 32 + slot_w * 2
        d.text((s1, cy + 25), "JP 원본", font=f_small, fill=(165, 185, 210))
        d.text((s2, cy + 25), old_tag, font=f_small, fill=(255, 150, 150))
        d.text((s3, cy + 25), "AI 타일 1회 호출 결과", font=f_small, fill=(130, 255, 200))
        paste_fit(sheet, jp_im, (s1, cy + 40, slot_w, slot_h - 6))
        paste_fit(sheet, old_im, (s2, cy + 40, slot_w, slot_h - 6))
        paste_fit(sheet, ai_im, (s3, cy + 40, slot_w, slot_h - 6))

    sheet.save(OUT_SHEET)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACT_DIR / OUT_SHEET.name).write_bytes(OUT_SHEET.read_bytes())
    print(f"Wrote {OUT_SHEET} ({sheet.size}) and copied to artifact dir.")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--slice", type=Path, help="Generated AI grid image path")
    args = ap.parse_args()
    if args.prepare:
        build_input_grid()
    if args.slice:
        slice_and_build_sheet(args.slice)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
