#!/usr/bin/env python3
"""Batch Priority 2-A AI grid pipeline: D_icon (113) + largebutton (7) + A_bg icons (8) = 128 sprites."""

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
import build_style_benchmark as B  # noqa: E402
import run_priority1_ai_batches as P1  # noqa: E402

SHEETS_DIR = ROOT / "build/out/button_sprites/sheets"
P2_GRIDS_DIR = SHEETS_DIR / "p2_grids"
LABELS_DIR = P1.LABELS_DIR
MANIFEST_PATH = P1.MANIFEST_PATH
ARTIFACT_DIR = P1.ARTIFACT_DIR

CANVAS_W = P1.CANVAS_W
CANVAS_H = P1.CANVAS_H
BG_RGB = P1.BG_RGB
GRID_RGB = P1.GRID_RGB

PLATE_BANNERS = {
    "conditions_small_icon1.png", "conditions_small_icon2.png",
    "mypage_colosseum1.png", "mypage_colosseum2.png",
    "mypage_craft1.png", "mypage_craft2.png",
    "mypage_summon1.png", "mypage_summon2.png",
    "mypage_world2.png", "mypage_world_cplabel.png",
    "mypage_icon_storydigest1.png", "mypage_icon_storydigest2.png",
    "largebutton_label_unit_conversion.png",
}

EFFECT_ITEMS = {
    "campaignAnnounce_1-off.png",
    "campaignAnnounce_1-on.png",
}

P2_SERIES_HEIGHT_OVERRIDE: list[tuple[str, int]] = [
    ("advent_icon", 16),
    ("another_icon", 16),
    ("arena_party_icon", 16),
    ("batchselection_party_icon", 15),
    ("bonus_icon", 15),
    ("bt_exclusive_party_icon", 16),
    ("campaignAnnounce_", 13),
    ("conditions_small_icon", 22),
    ("conditions_icon", 16),
    ("copy_party_icon", 15),
    ("eg_iconButton_unitbonus_info", 15),
    ("eg_uniqueability_icon", 15),
    ("escape_icon", 15),
    ("eventpt_icon", 16),
    ("footer_btn_", 14),
    ("menu_icon", 16),
    ("mypage_colosseum", 24),
    ("mypage_craft1", 24),
    ("mypage_craft2", 24),
    ("mypage_craft", 14),
    ("mypage_summon", 24),
    ("mypage_world2", 24),
    ("mypage_world_cplabel", 20),
    ("mypage_icon_storydigest", 18),
    ("mypage_icon_breakthrough", 14),
    ("mypage_icon_eg", 14),
    ("mypage_icon_explore", 14),
    ("mypage_icon_limitedshop", 14),
    ("mypage_icon_mail", 13),
    ("mypage_icon_menu", 14),
    ("mypage_icon_mission", 14),
    ("mypage_icon_news", 14),
    ("mypage_icon_tower_event", 15),
    ("normal_party_icon", 15),
    ("paste_party_icon", 15),
    ("quest_iconButton_party", 16),
    ("quest_iconButton_", 15),
    ("largebutton_label_unit_conversion", 28),
    ("largebutton_label_", 22),
    ("awakening_transform_icon", 15),
    ("exclusive_gacha_icon", 15),
    ("lapis_icon", 16),
    ("minimap_icon", 15),
    ("moogleking_icon", 16),
]

P2_KO_OVERRIDE: dict[str, str] = {
    "campaignAnnounce_1-off.png": "체력 1/2",
    "campaignAnnounce_1-on.png": "체력 1/2",
    "eg_iconButton_unitbonus_info1.png": "유닛 보너스\n정보",
    "eg_iconButton_unitbonus_info2.png": "유닛 보너스\n정보",
    "eg_uniqueability_icon1.png": "이번 유니크\n어빌리티",
    "eg_uniqueability_icon2.png": "이번 유니크\n어빌리티",
    "mypage_icon_storydigest1.png": "먼저\n여기 쿠포!\n스토리 다이제스트",
    "mypage_icon_storydigest2.png": "먼저\n여기 쿠포!\n스토리 다이제스트",
    "largebutton_label_unit_conversion.png": "유닛 변환\n코인으로 변환!",
    "batchselection_party_icon1.png": "일괄 선택",
    "batchselection_party_icon2.png": "일괄 선택",
    "mypage_icon_tower_event1.png": "3파티 던전",
    "mypage_icon_tower_event2.png": "3파티 던전",
    "mypage_icon_breakthrough1.png": "영웅의 탑 β판",
}

P2_SHEET_SPECS: list[tuple[str, int, int, str, list[str]]] = [
    (
        "p2_dicon_01", 4, 4, "dicon",
        [
            "advent_icon1_1.png", "advent_icon1_2.png",
            "advent_icon2_1.png", "advent_icon2_2.png",
            "another_icon1.png", "another_icon2.png",
            "arena_party_icon1.png", "arena_party_icon2.png",
            "batchselection_party_icon1.png", "batchselection_party_icon2.png",
            "bonus_icon1.png", "bonus_icon2.png",
            "bt_exclusive_party_icon1.png", "bt_exclusive_party_icon2.png",
            "campaignAnnounce_1-off.png", "campaignAnnounce_1-on.png",
        ],
    ),
    (
        "p2_dicon_02", 4, 4, "dicon",
        [
            "conditions_icon1.png", "conditions_icon2.png",
            "conditions_small_icon1.png", "conditions_small_icon2.png",
            "copy_party_icon1.png", "copy_party_icon2.png",
            "eg_iconButton_unitbonus_info1.png", "eg_iconButton_unitbonus_info2.png",
            "eg_uniqueability_icon1.png", "eg_uniqueability_icon2.png",
            "escape_icon1.png", "escape_icon2.png",
            "eventpt_icon1.png", "eventpt_icon2.png",
            "footer_btn_box1.png", "footer_btn_box2.png",
        ],
    ),
    (
        "p2_dicon_03", 4, 4, "dicon",
        [
            "footer_btn_craft1.png", "footer_btn_craft2.png",
            "footer_btn_highscore_off.png", "footer_btn_highscore_on.png",
            "footer_btn_mission_off.png", "footer_btn_mission_on.png",
            "footer_btn_party1.png", "footer_btn_party2.png",
            "footer_btn_popularUnits1.png", "footer_btn_popularUnits2.png",
            "footer_btn_rankborder_off.png", "footer_btn_rankborder_on.png",
            "footer_btn_ranking1.png", "footer_btn_ranking2.png",
            "footer_btn_ranking_off.png", "footer_btn_ranking_on.png",
        ],
    ),
    (
        "p2_dicon_04", 4, 4, "dicon",
        [
            "footer_btn_reward1.png", "footer_btn_reward2.png",
            "footer_btn_reward_off.png", "footer_btn_reward_on.png",
            "footer_btn_trade1.png", "footer_btn_trade2.png",
            "footer_btn_trade_off.png", "footer_btn_trade_on.png",
            "menu_icon1.png", "menu_icon2.png",
            "mypage_colosseum1.png", "mypage_colosseum2.png",
            "mypage_craft1.png", "mypage_craft2.png",
            "mypage_craft4.png", "mypage_craft5.png",
        ],
    ),
    (
        "p2_dicon_05", 4, 4, "dicon",
        [
            "mypage_icon_breakthrough1.png", "mypage_icon_breakthrough2.png",
            "mypage_icon_breakthrough3.png", "mypage_icon_breakthrough4.png",
            "mypage_icon_breakthrough5.png", "mypage_icon_breakthrough6.png",
            "mypage_icon_eg1.png", "mypage_icon_eg2.png",
            "mypage_icon_explore1.png", "mypage_icon_explore2.png",
            "mypage_icon_explore3.png", "mypage_icon_explore4.png",
            "mypage_icon_explore_event1.png", "mypage_icon_explore_event2.png",
            "mypage_icon_limitedshop1.png", "mypage_icon_limitedshop2.png",
        ],
    ),
    (
        "p2_dicon_06", 4, 4, "dicon",
        [
            "mypage_icon_limitedshop5.png", "mypage_icon_limitedshop6.png",
            "mypage_icon_mail3.png", "mypage_icon_mail4.png",
            "mypage_icon_menu3.png", "mypage_icon_menu4.png",
            "mypage_icon_mission3.png", "mypage_icon_mission4.png",
            "mypage_icon_news3.png", "mypage_icon_news4.png",
            "mypage_icon_storydigest1.png", "mypage_icon_storydigest2.png",
            "mypage_icon_tower_event1.png", "mypage_icon_tower_event2.png",
            "mypage_summon1.png", "mypage_summon2.png",
        ],
    ),
    (
        "p2_dicon_07", 4, 4, "dicon",
        [
            "mypage_world2.png", "mypage_world_cplabel.png",
            "normal_party_icon1.png", "normal_party_icon2.png",
            "paste_party_icon1.png", "lapis_icon1.png",
            "quest_iconButton_gacha_box1.png", "quest_iconButton_gacha_box2.png",
            "quest_iconButton_mission.png", "quest_iconButton_mission_2.png",
            "quest_iconButton_party1.png", "quest_iconButton_party2.png",
            "quest_iconButton_sealeddungeon.png", "quest_iconButton_sealeddungeon_2.png",
            "quest_iconButton_treasurebox.png", "quest_iconButton_treasurebox_2.png",
        ],
    ),
    (
        "p2_dicon_08", 4, 4, "dicon",
        [
            "quest_iconButton_treasurebox_comp.png", "quest_iconButton_treasurebox_comp_2.png",
            "largebutton_label_ability_powerup.png", "largebutton_label_evo.png",
            "largebutton_label_list.png", "largebutton_label_powerup.png",
            "largebutton_label_sale.png", "largebutton_label_warehouse.png",
            "largebutton_label_unit_conversion.png", "awakening_transform_icon1.png",
            "awakening_transform_icon2.png", "exclusive_gacha_icon1.png",
            "exclusive_gacha_icon2.png", "minimap_icon1.png",
            "minimap_icon2.png", "moogleking_icon1.png",
        ],
    ),
]

LOCAL_UNIT_13 = [
    "unit_resist_normal.png", "unit_resist_high.png", "unit_resist_low.png",
    "unit_attack_normal.png", "unit_attack_high.png",
    "unit_ability_rank1.png", "unit_ability_rank2.png", "unit_ability_rank3.png", "unit_ability_rank4.png",
    "largebutton_label_buy_key.png", "largebutton_label_inc_abilitycapa.png",
    "largebutton_label_inc_unitcapa.png", "largebutton_label_item_exchange.png",
]


def classify_p2_kind(fn: str) -> str:
    if fn in EFFECT_ITEMS:
        return "effect"
    if fn in PLATE_BANNERS:
        return "plate"
    return "icon_caption"


def measure_p2_target_jp_h(fn: str, im: Image.Image) -> int:
    for prefix, override_h in P2_SERIES_HEIGHT_OVERRIDE:
        if fn.startswith(prefix):
            return override_h
    return P1.measure_target_jp_h(fn, im)


def _cell_extra_instruction(fn: str, kind: str) -> str:
    if fn.startswith("mypage_icon_storydigest"):
        return "keep moogle & crystal intact; put `먼저 / 여기 쿠포!` (2 lines, no `/`) in the cream speech bubble, and `스토리 다이제스트` on the lower gold-trimmed dark banner"
    if fn == "largebutton_label_unit_conversion.png":
        return "keep left Rain/coin icon intact; render large white navy-stroked `유닛 변환` on upper line and small sub-text `코인으로 변환!` below it (no `/`)"
    if fn.startswith("eventpt_icon"):
        return "keep top English `EVENT POINT` badge & ring intact; replace ONLY bottom `報酬` with `보상`"
    if fn.startswith("quest_iconButton_treasurebox_comp"):
        return "keep chest & English `COMPLETE!` banner intact; replace ONLY bottom `宝箱` with `보상 상자` or `보물상자` cleanly (`보물상자`)"
    if fn.startswith("campaignAnnounce_"):
        return "keep glowing cyan Korean text `체력 ` + warm yellow `1/2` floating with soft outer glow against `#22262E` (same colors/font weight, single line)"
    if fn.startswith(("mypage_colosseum", "mypage_craft1", "mypage_craft2", "mypage_summon", "mypage_world2")):
        return "keep all character art, borders & upper emblems 100% intact; replace ONLY the ribbon text at the bottom"
    if kind == "plate":
        return "keep banner plate, glow, borders & art 100% intact; replace only the Japanese text"
    return "keep upper icon/emblem & button frame 100% intact; replace only the bottom caption text preserving outline/glow (no `/` in multi-line text)"


def prepare_all() -> None:
    catalog, cat_by_name, manifest, ocr_by_name, unit_rev = R.load_lookups()
    P2_GRIDS_DIR.mkdir(parents=True, exist_ok=True)
    all_seen: list[str] = []

    for sheet_id, cols, rows, grp, items in P2_SHEET_SPECS:
        assert len(items) == cols * rows, f"{sheet_id} has {len(items)} != {cols * rows}"
        cell_w = CANVAS_W // cols
        cell_h = CANVAS_H // rows
        pad_x = max(24, int(round(cell_w * 0.10)))
        pad_y = max(24, int(round(cell_h * 0.14)))
        max_w = cell_w - pad_x * 2
        max_h = cell_h - pad_y * 2

        canvas = Image.new("RGBA", (CANVAS_W, CANVAS_H), BG_RGB + (255,))
        draw = ImageDraw.Draw(canvas)
        for c in range(1, cols):
            x = c * cell_w
            draw.line([(x, 0), (x, CANVAS_H)], fill=GRID_RGB + (255,), width=2)
        for r in range(1, rows):
            y = r * cell_h
            draw.line([(0, y), (CANVAS_W, y)], fill=GRID_RGB + (255,), width=2)
        draw.rectangle([0, 0, CANVAS_W - 1, CANVAS_H - 1], outline=GRID_RGB + (255,), width=2)

        meta_cells = []
        prompt_lines = []
        for idx, fn in enumerate(items):
            all_seen.append(fn)
            r = idx // cols + 1
            c = idx % cols + 1
            entry = cat_by_name.get(fn)
            jp = R.resolve_jp_image(fn, entry).convert("RGBA")
            ja, ko = R.resolve_texts(fn, entry, manifest, ocr_by_name, unit_rev)
            ko = P2_KO_OVERRIDE.get(fn, ko)
            kind = classify_p2_kind(fn)
            target_jp_h = measure_p2_target_jp_h(fn, jp)

            scale = min(max_w / jp.width, max_h / jp.height)
            nw = max(1, int(round(jp.width * scale)))
            nh = max(1, int(round(jp.height * scale)))
            scaled = jp.resize((nw, nh), Image.Resampling.LANCZOS)

            cx0 = (c - 1) * cell_w
            cy0 = (r - 1) * cell_h
            px = cx0 + (cell_w - nw) // 2
            py = cy0 + (cell_h - nh) // 2
            canvas.paste(scaled, (px, py), scaled)

            target_grid_h = max(8, int(round(target_jp_h * scale)))
            h_pct = int(round(100.0 * target_jp_h / max(1, jp.height)))

            meta_cells.append({
                "row": r,
                "col": c,
                "name": fn,
                "ja": ja,
                "ko": ko,
                "kind": kind,
                "group": grp,
                "orig_size": [jp.width, jp.height],
                "target_jp_h": target_jp_h,
                "target_grid_h": target_grid_h,
                "h_pct": h_pct,
                "cell_box": [cx0, cy0, cell_w, cell_h],
                "paste_box": [px, py, nw, nh],
            })
            ja_s = ja.replace("\n", " / ")
            ko_s = ko.replace("\n", " / ")
            extra = _cell_extra_instruction(fn, kind)
            prompt_lines.append(
                f"- Row {r}, Col {c} (`{fn}`, {jp.width}x{jp.height}): replace `{ja_s}` with `{ko_s}` | "
                f"FONT HEIGHT LOCK: {target_grid_h}px on 1536 sheet ({target_jp_h}px native = {h_pct}% of height) | {extra}"
            )

        sheet_path = P2_GRIDS_DIR / f"{sheet_id}.png"
        meta_path = P2_GRIDS_DIR / f"{sheet_id}_meta.json"
        prompt_path = P2_GRIDS_DIR / f"{sheet_id}_prompt.txt"
        canvas.convert("RGB").save(sheet_path)

        meta_doc = {
            "sheet_id": sheet_id,
            "group": grp,
            "cols": cols,
            "rows": rows,
            "canvas": [CANVAS_W, CANVAS_H],
            "cells": meta_cells,
        }
        meta_path.write_text(json.dumps(meta_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        header_prompt = (
            f"Edit the 1536x1536 {cols}x{rows} button sprite sheet `{sheet_path}` to localize Japanese text in all 16 cells into clean Korean FFBE UI typography.\n\n"
            "STRICT RULES:\n"
            f"1. Keep the exact {cols}x{rows} 1:1 grid geometry, `#22262E` flat slate background, `#485060` divider lines, and exact button/icon positions & outer glows intact.\n"
            "2. Enforce identical font sizes across paired states (`1`/`2`, `off`/`on`) matching each FONT HEIGHT LOCK (`%` of height), and keep captions horizontally compact within the button/icon width without spilling into neighbor cells.\n"
            "3. Never insert literal `/` characters where `/` denotes line breaks below, and keep all upper icons, borders, and art untouched pixel-for-pixel.\n\n"
            "CELL SPECIFICATIONS:\n"
        )
        prompt_path.write_text(header_prompt + "\n".join(prompt_lines) + "\n", encoding="utf-8")

    assert len(all_seen) == 128 and len(set(all_seen)) == 128
    print(f"Prepared {len(P2_SHEET_SPECS)} grids covering {len(all_seen)} sprites in {P2_GRIDS_DIR}.")


def _render_unit_conversion_button(jp: Image.Image) -> Image.Image:
    """Keep left Rain/coin icon 1:1 from JP and render crisp 2-line vector KO matching largebutton styling."""
    arr = np.array(jp.convert("RGBA"))
    # Icon reaches x~97; clear right text area x >= 98 cleanly
    arr[:, 98:, :] = 0
    base = Image.fromarray(arr, "RGBA")
    slot_w = 296 - 98
    fill_m1, stroke_m1, _ = B.render_text_mask_hr(
        "유닛 변환", slot_w, 66,
        font_px=40.0, weight=820, tracking_px=-0.9,
        max_width_ratio=0.90, y_center_ratio=0.58, stroke_px=2.5,
    )
    sh1 = Image.eval(stroke_m1.transform((slot_w, 66), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.2)), lambda p: int(p * 0.55))
    main_im = B.alpha_composite_all(
        B.make_solid_layer((2, 24, 72), sh1),
        B.make_solid_layer((2, 36, 104), stroke_m1),
        B.make_vertical_gradient(slot_w, 66, (255, 255, 255), (218, 222, 232), fill_m1),
    )
    base.alpha_composite(main_im, (98, 2))

    fill_m2, stroke_m2, _ = B.render_text_mask_hr(
        "코인으로 변환!", slot_w, 30,
        font_px=15.0, weight=820, tracking_px=-0.4,
        max_width_ratio=0.90, y_center_ratio=0.50, stroke_px=1.9,
    )
    sub_im = B.alpha_composite_all(
        B.make_solid_layer((4, 34, 96), stroke_m2),
        B.make_vertical_gradient(slot_w, 30, (230, 248, 255), (140, 220, 255), fill_m2),
    )
    base.alpha_composite(sub_im, (98, 66))
    return base


def extract_p2_sprite(
    fn: str,
    cell_rgb: np.ndarray,
    paste_box_rel: tuple[int, int, int, int],
    jp: Image.Image,
    kind: str,
) -> Image.Image:
    """Slice plate directly by paste_box, effect via P1 floating extractor, or icon_caption cleanly."""
    if fn == "largebutton_label_unit_conversion.png":
        return _render_unit_conversion_button(jp)
    if kind == "effect":
        return P1.extract_sprite_generic(fn, cell_rgb, paste_box_rel, jp, "effect")
    px, py, nw, nh = paste_box_rel
    ch, cw = cell_rgb.shape[:2]
    jp_arr = np.array(jp)
    jp_w, jp_h = jp.size

    if kind == "plate":
        crop = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jp_w, jp_h), Image.Resampling.LANCZOS).convert("RGBA")
        arr = np.array(crop)
        arr[:, :, 3] = jp_arr[:, :, 3]
        return Image.fromarray(arr, "RGBA")

    # icon_caption: preserve upper 60% from paste_box + jp_alpha; handle wide bottom captions cleanly
    border_pixels = np.concatenate([
        cell_rgb[:10, :40].reshape(-1, 3),
        cell_rgb[:10, -40:].reshape(-1, 3),
        cell_rgb[-10:, :40].reshape(-1, 3),
        cell_rgb[-10:, -40:].reshape(-1, 3),
    ], axis=0)
    bg_med = np.median(border_pixels, axis=0).astype(np.float32)

    cut_ratio = 0.60
    cut_y = int(round(jp_h * cut_ratio))

    base = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jp_w, jp_h), Image.Resampling.LANCZOS).convert("RGBA")
    base_arr = np.array(base)

    # Extract wide bottom caption band from cell_rgb with clean distance matting from #22262E
    y0_out = py + int(round(nh * cut_ratio))
    y1_out = min(ch - 3, py + nh + 14)
    x0_out = max(3, px - 44)
    x1_out = min(cw - 3, px + nw + 44)
    cap_rgb = cell_rgb[y0_out:y1_out, x0_out:x1_out].astype(np.float32)
    diff = np.linalg.norm(cap_rgb - bg_med[None, None, :], axis=2)

    lum = 0.299 * cap_rgb[:, :, 0] + 0.587 * cap_rgb[:, :, 1] + 0.114 * cap_rgb[:, :, 2]
    bg_cand = (
        (diff < 26.0)
        | ((diff < 36.0) & (lum < 44.0) & (np.ptp(cap_rgb, axis=2) < 18.0))
    ).astype(np.uint8)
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
    ext_bg = (ff == 2) & (lum > 18.0)

    alpha = np.where(ext_bg, 0.0, 255.0).astype(np.float32)
    near_edge = cv2.dilate(ext_bg.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    semi = near_edge & ~ext_bg & (diff < 40.0) & (lum > 18.0)
    alpha[semi] = np.clip((diff[semi] - 14.0) / 26.0 * 255.0, 0.0, 255.0)
    holes = (diff < 12.0) & ~ext_bg & (np.abs(cap_rgb[:, :, 0] - bg_med[0]) < 10) & (np.abs(cap_rgb[:, :, 2] - bg_med[2]) < 10)
    alpha[holes] = 0.0

    # Unpremultiply near soft edges
    cap_rgba = np.zeros((sh, sw, 4), dtype=np.uint8)
    a_norm = alpha / 255.0
    nz = (alpha > 8) & (alpha < 245)
    for c_i in range(3):
        fg = np.where(
            nz,
            (cap_rgb[:, :, c_i] - (1.0 - a_norm) * bg_med[c_i]) / np.maximum(a_norm, 0.08),
            cap_rgb[:, :, c_i],
        )
        cap_rgba[:, :, c_i] = np.clip(np.round(fg), 0, 255).astype(np.uint8)
    cap_rgba[:, :, 3] = np.clip(np.round(alpha), 0, 255).astype(np.uint8)
    cap_im = Image.fromarray(cap_rgba, "RGBA")

    bbox = cap_im.getbbox()
    rel_paste_x0 = px - x0_out
    rel_paste_x1 = rel_paste_x0 + nw
    extends_wide = bool(bbox and (bbox[0] < rel_paste_x0 + 2 or bbox[2] > rel_paste_x1 - 2) and (bbox[2] - bbox[0]) > nw * 0.94)

    if extends_wide and bbox:
        # Fit wide bottom caption horizontally into jp_w - 2 over top-60% masked base
        base_arr[:cut_y, :, 3] = jp_arr[:cut_y, :, 3]
        base_arr[cut_y:, :, :] = 0
        res = Image.fromarray(base_arr, "RGBA")
        cap_t = cap_im.crop(bbox)
        scale_y = jp_h / max(1, nh)
        nh_cap = min(jp_h - cut_y, max(1, int(round(cap_t.height * scale_y))))
        nw_cap = min(jp_w - 2, max(1, int(round(cap_t.width * scale_y))))
        cap_rz = cap_t.resize((nw_cap, nh_cap), Image.Resampling.LANCZOS)
        dst_x = (jp_w - nw_cap) // 2
        dst_y = min(jp_h - nh_cap, cut_y + int(round(bbox[1] * scale_y)))
        res.alpha_composite(cap_rz, (dst_x, dst_y))
        return res

    # Inside paste_box width: keep upper 60% jp_alpha and use extracted bottom alpha directly (no old JP text ghost union)
    cap_in = cap_im.crop((rel_paste_x0, 0, rel_paste_x1, y1_out - y0_out))
    bot_target_h = jp_h - cut_y
    cap_in_rz = cap_in.resize((jp_w, max(1, int(round(cap_in.height * (jp_w / nw))))), Image.Resampling.LANCZOS)
    in_arr = np.array(cap_in_rz)
    use_h = min(bot_target_h, in_arr.shape[0])
    base_arr[:cut_y, :, 3] = jp_arr[:cut_y, :, 3]
    base_arr[cut_y : cut_y + use_h, :, :] = in_arr[:use_h, :, :]
    if cut_y + use_h < jp_h:
        base_arr[cut_y + use_h :, :, :] = 0
    return Image.fromarray(base_arr, "RGBA")


def find_grid_output(sheet_id: str) -> Path | None:
    for ext in ("png", "jpg", "jpeg"):
        p = P2_GRIDS_DIR / f"{sheet_id}_output.{ext}"
        if p.exists():
            return p
    hits = sorted(ARTIFACT_DIR.glob(f"{sheet_id}_output*.*"), key=lambda x: x.stat().st_mtime, reverse=True)
    return hits[0] if hits else None


def slice_completed() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    catalog, cat_by_name, _, ocr_by_name, unit_rev = R.load_lookups()
    sliced_count = 0

    for sheet_id, cols, rows, grp, _ in P2_SHEET_SPECS:
        out_p = find_grid_output(sheet_id)
        if not out_p:
            print(f"[SKIP] No output image yet for {sheet_id}")
            continue
        meta_doc = json.loads((P2_GRIDS_DIR / f"{sheet_id}_meta.json").read_text(encoding="utf-8"))
        gen_im = Image.open(out_p).convert("RGB")
        if gen_im.size != (CANVAS_W, CANVAS_H):
            gen_im = gen_im.resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)
        gen_arr = np.array(gen_im)

        for cell in meta_doc["cells"]:
            fn = cell["name"]
            gx0, gy0, gcw, gch = cell["cell_box"]
            px, py, nw, nh = cell["paste_box"]
            cell_rgb = gen_arr[gy0 : gy0 + gch, gx0 : gx0 + gcw]
            jp_im = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
            res = extract_p2_sprite(fn, cell_rgb, (px - gx0, py - gy0, nw, nh), jp_im, cell["kind"])
            dst = LABELS_DIR / fn
            res.save(dst)
            P1.update_manifest_file(manifest, fn, dst, cell["ko"], f"ai_grid_{sheet_id}")
            sliced_count += 1

    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Sliced & pinned {sliced_count} sprites into {LABELS_DIR}.")


def render_review_sheets() -> list[Path]:
    catalog, cat_by_name, manifest, ocr_by_name, unit_rev = R.load_lookups()
    all_names = [fn for _, _, _, _, items in P2_SHEET_SPECS for fn in items] + LOCAL_UNIT_13
    records = [
        R.make_record(i, fn, cat_by_name.get(fn), manifest, ocr_by_name, unit_rev)
        for i, fn in enumerate(sorted(set(all_names)), 1)
    ]
    paths = R.render_paginated_sheets(
        records,
        "27_p2_dicon_buttons",
        "27. [2순위 완료 ①] D_icon 메뉴·푸터·대형 버튼 & 유닛 내성/슬롯 보정 (141종)",
        "좌: JP 원본 | 우: 신규 한글 (AI 타일 일괄 128종 + 로컬 정밀 보정 13종)",
        cols=2,
        row_h=88,
        max_sheet_h=3600,
        card_width=1020,
    )
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    for p in paths:
        (ARTIFACT_DIR / p.name).write_bytes(p.read_bytes())
    print("Wrote review sheets:", [p.name for p in paths])
    return paths


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--slice-all", action="store_true")
    ap.add_argument("--review", action="store_true")
    args = ap.parse_args()
    if args.prepare:
        prepare_all()
    if args.slice_all:
        slice_completed()
    if args.review or args.slice_all:
        render_review_sheets()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
