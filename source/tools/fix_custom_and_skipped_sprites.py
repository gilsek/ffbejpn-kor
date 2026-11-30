#!/usr/bin/env python3
"""Fix previously modified sprites (custom/ and gmarket_footer) skipped by earlier passes.

Covers 43 sprites:
  - Part 1 (14): battle_* baked buttons via AI 4x4 grid `p2_custom_01` + safe border/icon locks
  - Part 2 (17): `offline_btnDiamondM_bgswitch_on.png` via Crisp Diamond synth + 16 footer icons via AI 4x4 grid `p2_custom_02`
  - Part 3 (12): Quest / Memory / Campaign / Offline text labels via 4x supersampled vector synth from CPK JP originals

Writes fixed PNGs to translations/ui-ko/sprites/labels/ (pinned in labels_manifest.json)
and updates matching filenames in translations/ui-ko/sprites/custom/ after backing up originals.
"""

from __future__ import annotations

import argparse
import io
import json
import plistlib
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools/vendor"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "build"))

from cricodecs import cpk  # noqa: E402
import apply_ko_ui as AK  # noqa: E402
import build_remaining_sprite_sheets as R  # noqa: E402
import build_style_benchmark as B  # noqa: E402
import run_priority1_ai_batches as P1  # noqa: E402
import run_priority2_dicon_batches as P2  # noqa: E402

SHEETS_DIR = ROOT / "build/out/button_sprites/sheets"
GRIDS_DIR = SHEETS_DIR / "p2_custom_grids"
JP_CPK_DIR = ROOT / "build/out/button_sprites/jp_orig/custom_cpk"
BACKUP_DIR = ROOT / "build/out/button_sprites/old_broken_custom_backup"
CUSTOM_DIR = ROOT / "translations/ui-ko/sprites/custom"
LABELS_DIR = P1.LABELS_DIR
MANIFEST_PATH = P1.MANIFEST_PATH
ARTIFACT_DIR = P1.ARTIFACT_DIR

CANVAS_W = P1.CANVAS_W
CANVAS_H = P1.CANVAS_H
BG_RGB = P1.BG_RGB
GRID_RGB = P1.GRID_RGB

PART1_BATTLE_14 = [
    "battle_list_return_btn1.png", "battle_list_return_btn2.png",
    "battle_flick_ability_btn1.png", "battle_flick_ability_btn2.png",
    "battle_flick_item_btn1.png", "battle_flick_item_btn2.png",
    "battle_flick_limit_btn1.png", "battle_flick_limit_btn2.png",
    "battle_flick_attackt_btn1.png", "battle_flick_attackt_btn2.png",
    "battle_flick_attackb_btn1.png", "battle_flick_attackb_btn2.png",
    "battle_flick_defense_btn1.png", "battle_flick_defense_btn2.png",
]

PART2_FOOTER_16 = [
    "offline_footerbtn_library_off.png", "offline_footerbtn_library_on.png",
    "offline_footerbtn_recollection_off.png", "offline_footerbtn_recollection_on.png",
    "footer_btn_home_off.png", "footer_btn_home_on.png",
    "footer_btn_unit_off.png", "footer_btn_unit_on.png",
    "footer_btn_friend_off.png", "footer_btn_friend_on.png",
    "footer_btn_gacha_off.png", "footer_btn_gacha_on.png",
    "footer_btn_item_off.png", "footer_btn_item_on.png",
    "footer_btn_shop_off.png", "footer_btn_shop_on.png",
]

PART3_LOCAL_12 = [
    "quest_nocontinue.png",
    "quest_required_items.png",
    "quest_unit_limit.png",
    "quest_required.png",
    "campaign_stamina.png",
    "memory_plate_battle.png",
    "memory_plate_battle_n.png",
    "memory_plate_battle_y.png",
    "quest_stamina.png",
    "quest_stamina_large.png",
    "offline_txtlabel_homedecorate.png",
    "offline_txtlabel_remove.png",
]

DIAMOND_1 = ["offline_btnDiamondM_bgswitch_on.png"]

ALL_43 = PART1_BATTLE_14 + DIAMOND_1 + PART2_FOOTER_16 + PART3_LOCAL_12

CUSTOM_KO_TEXTS: dict[str, tuple[str, str]] = {
    "battle_list_return_btn1.png": ("もどる", "뒤로"),
    "battle_list_return_btn2.png": ("もどる", "뒤로"),
    "battle_flick_ability_btn1.png": ("アビリティ", "어빌리티"),
    "battle_flick_ability_btn2.png": ("アビリティ", "어빌리티"),
    "battle_flick_item_btn1.png": ("アイテム", "아이템"),
    "battle_flick_item_btn2.png": ("アイテム", "아이템"),
    "battle_flick_limit_btn1.png": ("リミット", "리미트"),
    "battle_flick_limit_btn2.png": ("リミット", "리미트"),
    "battle_flick_attackt_btn1.png": ("たたかう", "공격"),
    "battle_flick_attackt_btn2.png": ("たたかう", "공격"),
    "battle_flick_attackb_btn1.png": ("たたかう", "공격"),
    "battle_flick_attackb_btn2.png": ("たたかう", "공격"),
    "battle_flick_defense_btn1.png": ("ぼうぎょ", "방어"),
    "battle_flick_defense_btn2.png": ("ぼうぎょ", "방어"),
    "offline_btnDiamondM_bgswitch_on.png": ("背景切替", "배경\n전환"),
    "offline_footerbtn_library_off.png": ("図鑑", "도감"),
    "offline_footerbtn_library_on.png": ("図鑑", "도감"),
    "offline_footerbtn_recollection_off.png": ("追憶の間", "추억의 방"),
    "offline_footerbtn_recollection_on.png": ("追憶の間", "추억의 방"),
    "footer_btn_home_off.png": ("ホーム", "홈"),
    "footer_btn_home_on.png": ("ホーム", "홈"),
    "footer_btn_unit_off.png": ("ユニット", "유닛"),
    "footer_btn_unit_on.png": ("ユニット", "유닛"),
    "footer_btn_friend_off.png": ("フレンド", "친구"),
    "footer_btn_friend_on.png": ("フレンド", "친구"),
    "footer_btn_gacha_off.png": ("召喚", "소환"),
    "footer_btn_gacha_on.png": ("召喚", "소환"),
    "footer_btn_item_off.png": ("アイテム", "아이템"),
    "footer_btn_item_on.png": ("アイテム", "아이템"),
    "footer_btn_shop_off.png": ("ショップ", "상점"),
    "footer_btn_shop_on.png": ("ショップ", "상점"),
    "quest_nocontinue.png": ("コンティニュー不可", "컨티뉴 불가"),
    "quest_required_items.png": ("アイテム必要", "아이템 필요"),
    "quest_unit_limit.png": ("ユニット制限クエスト", "유닛 제한 퀘스트"),
    "quest_required.png": ("必要", "필요"),
    "campaign_stamina.png": ("体力", "체력"),
    "memory_plate_battle.png": ("バトル", "배틀"),
    "memory_plate_battle_n.png": ("なし", "없음"),
    "memory_plate_battle_y.png": ("あり", "있음"),
    "quest_stamina.png": ("消費体力", "소비 체력"),
    "quest_stamina_large.png": ("消費体力", "소비 체력"),
    "offline_txtlabel_homedecorate.png": ("ホームに飾る", "홈에 장식하기"),
    "offline_txtlabel_remove.png": ("ホームから外す", "홈에서 해제하기"),
}

GRID_SPECS: list[tuple[str, int, int, str, list[str]]] = [
    ("p2_custom_01", 4, 4, "battle", PART1_BATTLE_14),
    ("p2_custom_02", 4, 4, "footer", PART2_FOOTER_16),
]


def backup_existing_broken_files() -> None:
    """Snapshot the pre-fix custom/ and labels/ versions once for before/after comparison."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    for fn in ALL_43:
        bak = BACKUP_DIR / fn
        if bak.exists():
            continue
        lbl = LABELS_DIR / fn
        cst = CUSTOM_DIR / fn
        src = lbl if lbl.exists() else (cst if cst.exists() else None)
        if src is not None:
            shutil.copy2(src, bak)


def extract_cpk_jp_originals() -> dict[str, Image.Image]:
    """Extract untouched JP originals for Part 3 labels from resources.cpk into JP_CPK_DIR."""
    JP_CPK_DIR.mkdir(parents=True, exist_ok=True)
    need = set(PART3_LOCAL_12)
    cached: dict[str, Image.Image] = {}
    for fn in list(need):
        p = JP_CPK_DIR / fn
        if p.exists():
            cached[fn] = Image.open(p).convert("RGBA")
            need.discard(fn)
    if not need:
        return cached

    cpk_path = ROOT / "build/out/jp_offline/dec/assets/cpk/resources.cpk"
    c = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
    infos = list(c.file_infos())
    by_path = {i.full_path: i for i in infos}
    for info in infos:
        if not info.full_path.endswith(".plist"):
            continue
        try:
            pl = plistlib.loads(c.file_bytes(info.toc_index))
        except Exception:
            continue
        if not isinstance(pl, dict) or not isinstance(pl.get("frames"), dict):
            continue
        frames = pl["frames"]
        hits = [m for m in list(need) if m in frames]
        if not hits:
            continue
        tex = (pl.get("metadata") or {}).get("textureFileName") or Path(info.full_path).with_suffix(".png").name
        png_path = str(Path(info.full_path).parent / tex).replace("\\", "/")
        atlas = Image.open(io.BytesIO(c.file_bytes(by_path[png_path].toc_index))).convert("RGBA")
        for m in hits:
            (x, y, w, h), rot = AK.frame_info(frames[m])
            sub = atlas.crop((x, y, x + (h if rot else w), y + (w if rot else h)))
            if rot:
                sub = sub.rotate(90, expand=True)
            sub.save(JP_CPK_DIR / m)
            cached[m] = sub
            need.discard(m)
        if not need:
            break
    if need:
        raise RuntimeError(f"Missing CPK frames: {sorted(need)}")
    return cached


def resolve_jp(fn: str, cat_by_name: dict) -> Image.Image:
    cpk_p = JP_CPK_DIR / fn
    if cpk_p.exists():
        return Image.open(cpk_p).convert("RGBA")
    im = R.resolve_jp_image(fn, cat_by_name.get(fn))
    if im is None:
        raise FileNotFoundError(f"JP original not found for {fn}")
    return im.convert("RGBA")


def save_and_pin(manifest: dict, fn: str, im: Image.Image, ko_text: str, origin: str) -> None:
    """Write sprite to labels/, update manifest entry, and sync custom/ if already present there."""
    LABELS_DIR.mkdir(parents=True, exist_ok=True)
    dst_lbl = LABELS_DIR / fn
    im.save(dst_lbl)
    P1.update_manifest_file(manifest, fn, dst_lbl, ko_text, origin)
    dst_cst = CUSTOM_DIR / fn
    if dst_cst.exists():
        im.save(dst_cst)


def _render_crisp_text(
    text: str,
    w: int,
    h: int,
    *,
    font_px: float,
    top_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    stroke_rgb: tuple[int, int, int] = (8, 8, 12),
    stroke_px: float = 2.0,
    weight: int = 850,
    tracking_px: float = -0.6,
    max_width_ratio: float = 0.94,
    y_center_ratio: float = 0.50,
    shadow_offset_y: float = -1.0,
    shadow_alpha: float = 0.65,
) -> Image.Image:
    fill_m, stroke_m, _ = B.render_text_mask_hr(
        text,
        w,
        h,
        font_px=font_px,
        weight=weight,
        tracking_px=tracking_px,
        max_width_ratio=max_width_ratio,
        y_center_ratio=y_center_ratio,
        stroke_px=stroke_px,
    )
    sh_m = stroke_m.transform((w, h), Image.Transform.AFFINE, (1, 0, 0, 0, 1, shadow_offset_y))
    sh_m = Image.eval(sh_m, lambda p: int(p * shadow_alpha))
    return B.alpha_composite_all(
        B.make_solid_layer((0, 0, 0), sh_m),
        B.make_solid_layer(stroke_rgb, stroke_m),
        B.make_vertical_gradient(w, h, top_rgb, bot_rgb, fill_m),
    )


def _trim_alpha_bbox(im: Image.Image, thresh: int = 16) -> Image.Image:
    arr = np.array(im.convert("RGBA"))
    ys, xs = np.where(arr[:, :, 3] > thresh)
    return im.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))


def synthesize_part3_and_diamond(cat_by_name: dict, manifest: dict) -> None:
    """Synthesize offline_btnDiamondM_bgswitch_on + all 12 Part 3 vector labels at 4x."""
    # 1. Diamond button: offline_btnDiamondM_bgswitch_on.png (112x112)
    fn_dia = DIAMOND_1[0]
    jp_dia = resolve_jp(fn_dia, cat_by_name)
    res_dia = P1._build_crisp_diamond_sprite(fn_dia, jp_dia, "배경\n전환")
    # Re-center slightly tighter inside 112x112 diamond lower triangle
    arr_d = np.array(jp_dia.convert("RGBA"))
    a = arr_d[:, :, 3].copy()
    cy = max(((y, (a[y, :] > 20).sum()) for y in range(28, 68)), key=lambda x: x[1])[0]
    diam_a = a.copy()
    for y in range(cy + 1, 112):
        my = 2 * cy - y
        diam_a[y, :] = np.minimum(a[y, :], a[my, :]) if 0 <= my < 112 else 0
    dist_edge = cv2.distanceTransform((diam_a > 20).astype(np.uint8), cv2.DIST_L2, 3)
    rgb = arr_d[:, :, :3].copy()
    r_c, g_c, b_c = rgb[:, :, 0].astype(int), rgb[:, :, 1].astype(int), rgb[:, :, 2].astype(int)
    lum = 0.299 * r_c + 0.587 * g_c + 0.114 * b_c
    txt_zone = np.zeros((112, 112), dtype=np.uint8)
    txt_zone[56:84, :] = (((lum[56:84, :] > 105) & (r_c[56:84, :] >= b_c[56:84, :] - 15)) | ((lum[56:84, :] < 50) & (b_c[56:84, :] < 78))) & (diam_a[56:84, :] > 10)
    mask_inp = cv2.dilate(txt_zone, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    for y in range(56, 112):
        my = max(0, min(111, 2 * cy - y))
        for x in range(112):
            if diam_a[y, x] > 0 and (dist_edge[y, x] <= 7.0 or y >= 82) and my < 56:
                rgb[y, x] = arr_d[my, x, :3]
                mask_inp[y, x] = 0
    base_dia = Image.fromarray(np.dstack([cv2.inpaint(rgb, mask_inp, 3, cv2.INPAINT_TELEA), diam_a]), "RGBA")
    fill_m, stroke_m, _ = B.render_text_mask_hr(
        "배경\n전환", 112, 28, font_px=13.5, weight=850, tracking_px=-0.6,
        max_width_ratio=0.72, y_center_ratio=0.46, stroke_px=2.0, line_gap_px=1.0,
    )
    sh_m = Image.eval(stroke_m.transform((112, 28), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.0)), lambda p: int(p * 0.80))
    txt_dia = B.alpha_composite_all(
        B.make_solid_layer((0, 0, 0), sh_m),
        B.make_solid_layer((10, 10, 12), stroke_m),
        B.make_vertical_gradient(112, 28, (255, 252, 236), (228, 214, 180), fill_m),
    )
    base_dia.alpha_composite(txt_dia, (0, 54))
    save_and_pin(manifest, fn_dia, base_dia, "배경 전환", "custom_diamond_vector")

    # 2. Warning labels: keep warning triangle flush with KO text (no awkward horizontal gap)
    jp_nc = resolve_jp("quest_nocontinue.png", cat_by_name)
    tri_nc = _trim_alpha_bbox(jp_nc.crop((0, 0, 22, 24)), thresh=12)
    txt_nc = _trim_alpha_bbox(_render_crisp_text(
        "컨티뉴 불가", 120, 24,
        font_px=14.8, top_rgb=(252, 72, 92), bot_rgb=(242, 42, 66),
        stroke_rgb=(12, 0, 4), stroke_px=2.0, weight=850, tracking_px=-0.5,
        max_width_ratio=0.96, y_center_ratio=0.50,
    ), thresh=12)
    out_nc = Image.new("RGBA", (144, 24), (0, 0, 0, 0))
    out_nc.alpha_composite(tri_nc, (2, (24 - tri_nc.height) // 2))
    out_nc.alpha_composite(txt_nc, (2 + tri_nc.width + 2, (24 - txt_nc.height) // 2))
    save_and_pin(manifest, "quest_nocontinue.png", out_nc, "컨티뉴 불가", "custom_vector_4x")

    # 3. quest_required_items.png (144x24): center [yellow warning triangle + '아이템 필요']
    jp_ri = resolve_jp("quest_required_items.png", cat_by_name)
    tri_ri = _trim_alpha_bbox(jp_ri.crop((14, 0, 35, 24)), thresh=12)
    txt_ri = _trim_alpha_bbox(_render_crisp_text(
        "아이템 필요", 114, 24,
        font_px=14.8, top_rgb=(254, 246, 68), bot_rgb=(244, 232, 40),
        stroke_rgb=(12, 10, 0), stroke_px=2.0, weight=850, tracking_px=-0.5,
        max_width_ratio=0.96, y_center_ratio=0.50,
    ), thresh=12)
    total_ri_w = tri_ri.width + 2 + txt_ri.width
    x_ri0 = max(1, (144 - total_ri_w) // 2)
    out_ri = Image.new("RGBA", (144, 24), (0, 0, 0, 0))
    out_ri.alpha_composite(tri_ri, (x_ri0, (24 - tri_ri.height) // 2))
    out_ri.alpha_composite(txt_ri, (x_ri0 + tri_ri.width + 2, (24 - txt_ri.height) // 2))
    save_and_pin(manifest, "quest_required_items.png", out_ri, "아이템 필요", "custom_vector_4x")

    # 4. quest_unit_limit.png (176x24): flush warning triangle + '유닛 제한 퀘스트'
    jp_ul = resolve_jp("quest_unit_limit.png", cat_by_name)
    tri_ul = _trim_alpha_bbox(jp_ul.crop((0, 0, 26, 24)), thresh=12)
    txt_ul = _trim_alpha_bbox(_render_crisp_text(
        "유닛 제한 퀘스트", 146, 24,
        font_px=14.8, top_rgb=(246, 228, 36), bot_rgb=(236, 208, 16),
        stroke_rgb=(12, 10, 0), stroke_px=2.0, weight=850, tracking_px=-0.6,
        max_width_ratio=0.96, y_center_ratio=0.50,
    ), thresh=12)
    out_ul = Image.new("RGBA", (176, 24), (0, 0, 0, 0))
    out_ul.alpha_composite(tri_ul, (5, (24 - tri_ul.height) // 2))
    out_ul.alpha_composite(txt_ul, (5 + tri_ul.width + 2, (24 - txt_ul.height) // 2))
    save_and_pin(manifest, "quest_unit_limit.png", out_ul, "유닛 제한 퀘스트", "custom_vector_4x")

    # 5. quest_required.png (52x34): keep yellow rounded outer border & fill inner dark box
    jp_qr = resolve_jp("quest_required.png", cat_by_name)
    qr_arr = np.array(jp_qr)
    qr_arr[7:27, 8:44] = np.array([0, 0, 0, 204], dtype=np.uint8)
    out_qr = Image.fromarray(qr_arr, "RGBA")
    txt_qr = _render_crisp_text(
        "필요", 40, 22,
        font_px=14.5, top_rgb=(246, 246, 164), bot_rgb=(234, 222, 98),
        stroke_rgb=(14, 12, 0), stroke_px=1.6, weight=850, tracking_px=-0.4,
        max_width_ratio=0.90, y_center_ratio=0.50, shadow_alpha=0.5,
    )
    out_qr.alpha_composite(txt_qr, (6, 6))
    save_and_pin(manifest, "quest_required.png", out_qr, "필요", "custom_vector_4x")

    # 6. campaign_stamina.png (36x24): fiery gold->orange gradient + dark brown outline
    txt_cs = _render_crisp_text(
        "체력", 36, 24,
        font_px=14.5, top_rgb=(255, 224, 120), bot_rgb=(246, 106, 32),
        stroke_rgb=(42, 14, 0), stroke_px=1.8, weight=880, tracking_px=-0.6,
        max_width_ratio=0.92, y_center_ratio=0.50, shadow_alpha=0.55,
    )
    save_and_pin(manifest, "campaign_stamina.png", txt_cs, "체력", "custom_vector_4x")

    # 7. Ice-cyan series: memory_plate_battle (48x24), quest_stamina (72x22), quest_stamina_large (80x32)
    for fn, ko, fpx, spx in [
        ("memory_plate_battle.png", "배틀", 15.0, 1.8),
        ("quest_stamina.png", "소비 체력", 14.2, 1.8),
        ("quest_stamina_large.png", "소비 체력", 16.5, 2.0),
    ]:
        jp_im = resolve_jp(fn, cat_by_name)
        im_out = _render_crisp_text(
            ko, jp_im.width, jp_im.height,
            font_px=fpx, top_rgb=(210, 242, 248), bot_rgb=(170, 210, 222),
            stroke_rgb=(6, 12, 18), stroke_px=spx, weight=860, tracking_px=-0.6,
            max_width_ratio=0.92, y_center_ratio=0.50,
        )
        save_and_pin(manifest, fn, im_out, ko, "custom_vector_4x")

    # 8. Left-aligned crisp white memory flags: memory_plate_battle_n/y (36x16)
    for fn, ko in [
        ("memory_plate_battle_n.png", "없음"),
        ("memory_plate_battle_y.png", "있음"),
    ]:
        txt_m = _trim_alpha_bbox(_render_crisp_text(
            ko, 36, 16,
            font_px=13.0, top_rgb=(255, 255, 255), bot_rgb=(242, 245, 250),
            stroke_rgb=(16, 18, 22), stroke_px=0.9, weight=800, tracking_px=-0.3,
            max_width_ratio=0.92, y_center_ratio=0.50, shadow_alpha=0.55,
        ), thresh=12)
        out_m = Image.new("RGBA", (36, 16), (0, 0, 0, 0))
        out_m.alpha_composite(txt_m, (2, max(0, (16 - txt_m.height) // 2)))
        save_and_pin(manifest, fn, out_m, ko, "custom_vector_4x")

    # 9. Chunky bold offline labels: offline_txtlabel_homedecorate/remove (192x36)
    for fn, ko in [
        ("offline_txtlabel_homedecorate.png", "홈에 장식하기"),
        ("offline_txtlabel_remove.png", "홈에서 해제하기"),
    ]:
        im_out = _render_crisp_text(
            ko, 192, 36,
            font_px=24.0, top_rgb=(255, 255, 255), bot_rgb=(240, 244, 250),
            stroke_rgb=(10, 12, 18), stroke_px=1.6, weight=860, tracking_px=-0.8,
            max_width_ratio=0.92, y_center_ratio=0.45, shadow_alpha=0.70,
        )
        save_and_pin(manifest, fn, im_out, ko, "custom_vector_4x")


def _cell_instruction(fn: str) -> str:
    if fn == "battle_list_return_btn1.png":
        return "normal dark-purple button: keep curved cyan-white arrow on top & silver border 100% intact; replace ONLY bottom `もどる` cleanly with white dark-outlined `뒤로` on the purple gradient (NO flat box)"
    if fn == "battle_list_return_btn2.png":
        return "pressed bright-glowing button: keep white outer glow, curved bright arrow & bright frame 100% intact; replace ONLY bottom `もどる` cleanly with `뒤로` in the same bright lavender/white pressed style (NO flat box)"
    if fn.startswith(("battle_flick_ability_", "battle_flick_item_", "battle_flick_limit_", "battle_flick_attackt_")):
        return "TOP-label diamond/octagonal card: keep center/bottom icon & frame 100% intact; replace ONLY top JP header text with crisp white black-outlined Korean text matching size & weight"
    if fn.startswith(("battle_flick_attackb_", "battle_flick_defense_")):
        return "BOTTOM-label card: keep upper weapon/shield icon & frame 100% intact; replace ONLY bottom JP caption with crisp white black-outlined Korean text (NO rectangular patch)"
    if fn.endswith("_on.png"):
        return "active ON glowing footer icon: keep upper icon artwork 100% intact; replace ONLY bottom glowing JP caption with bright white-cyan/blue-glowing Korean text on transparent/`#22262E` bg (NO rectangular box)"
    return "inactive OFF footer icon: keep upper icon artwork 100% intact; replace ONLY bottom JP caption with white dark-outlined Korean text on transparent/`#22262E` bg (NO rectangular box)"


def prepare_all() -> None:
    backup_existing_broken_files()
    extract_cpk_jp_originals()
    catalog, cat_by_name, manifest, _, _ = R.load_lookups()
    GRIDS_DIR.mkdir(parents=True, exist_ok=True)

    # Synthesize & pin the 13 local vector/diamond items right away
    synthesize_part3_and_diamond(cat_by_name, manifest)
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Prepare the two 4x4 AI grids
    for sheet_id, cols, rows, grp, items in GRID_SPECS:
        cell_w = CANVAS_W // cols
        cell_h = CANVAS_H // rows
        pad_x = int(round(cell_w * 0.10))
        pad_y = int(round(cell_h * 0.12))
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
            r = idx // cols + 1
            c = idx % cols + 1
            jp = resolve_jp(fn, cat_by_name)
            ja, ko = CUSTOM_KO_TEXTS[fn]
            target_jp_h = 24 if fn.startswith("battle_list_return_") else (18 if fn.startswith("battle_flick_") else 16)

            scale = min(max_w / jp.width, max_h / jp.height)
            nw = max(1, int(round(jp.width * scale)))
            nh = max(1, int(round(jp.height * scale)))
            scaled = jp.resize((nw, nh), Image.Resampling.LANCZOS)

            cx0 = (c - 1) * cell_w
            cy0 = (r - 1) * cell_h
            px = cx0 + (cell_w - nw) // 2
            py = cy0 + (cell_h - nh) // 2
            canvas.paste(scaled, (px, py), scaled)

            target_grid_h = max(10, int(round(target_jp_h * scale)))
            h_pct = int(round(100.0 * target_jp_h / max(1, jp.height)))
            meta_cells.append({
                "row": r, "col": c, "name": fn, "ja": ja, "ko": ko, "group": grp,
                "orig_size": [jp.width, jp.height],
                "target_jp_h": target_jp_h, "target_grid_h": target_grid_h, "h_pct": h_pct,
                "cell_box": [cx0, cy0, cell_w, cell_h], "paste_box": [px, py, nw, nh],
            })
            prompt_lines.append(
                f"- Row {r}, Col {c} (`{fn}`, {jp.width}x{jp.height}): replace `{ja}` with `{ko}` | "
                f"FONT HEIGHT LOCK: {target_grid_h}px on 1536 sheet ({target_jp_h}px native = {h_pct}% of height) | {_cell_instruction(fn)}"
            )

        if len(items) < cols * rows:
            prompt_lines.append("- Row 4, Cols 3-4: intentionally empty — keep solid flat `#22262E` slate background.")

        sheet_path = GRIDS_DIR / f"{sheet_id}.png"
        meta_path = GRIDS_DIR / f"{sheet_id}_meta.json"
        prompt_path = GRIDS_DIR / f"{sheet_id}_prompt.txt"
        canvas.convert("RGB").save(sheet_path)
        meta_path.write_text(json.dumps({
            "sheet_id": sheet_id, "group": grp, "cols": cols, "rows": rows,
            "canvas": [CANVAS_W, CANVAS_H], "cells": meta_cells,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        header = (
            f"Edit the 1536x1536 4x4 sprite sheet `{sheet_path}` to localize Japanese text cleanly into Korean FFBE UI typography.\n\n"
            "STRICT RULES:\n"
            "1. Keep exact 4x4 grid geometry, `#22262E` background, `#485060` grid lines, and all icons/arrows/borders pixel-for-pixel intact.\n"
            "2. NEVER draw solid/opaque rectangular cover boxes behind Korean text — render the Korean letters cleanly directly on the original button gradient/background or `#22262E` footer glow.\n"
            "3. Enforce identical font sizes across paired states (`btn1`/`btn2`, `off`/`on`) matching each FONT HEIGHT LOCK.\n\n"
            "CELL SPECIFICATIONS:\n"
        )
        prompt_path.write_text(header + "\n".join(prompt_lines) + "\n", encoding="utf-8")

    print(f"Prepared diamond + 12 vector labels and 2 AI grids in {GRIDS_DIR}.")


def extract_custom_sprite(
    fn: str,
    cell_rgb: np.ndarray,
    paste_box_rel: tuple[int, int, int, int],
    jp: Image.Image,
    group: str,
) -> Image.Image:
    px, py, nw, nh = paste_box_rel
    jp_arr = np.array(jp)
    jp_w, jp_h = jp.size

    if group == "battle":
        crop = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jp_w, jp_h), Image.Resampling.LANCZOS).convert("RGBA")
        arr = np.array(crop)
        # Lock safe icon + outer frame zones pixel-for-pixel from JP original
        mask_jp = np.zeros((jp_h, jp_w), dtype=bool)
        if fn.startswith("battle_list_return_"):
            mask_jp[:84, :] = True
            mask_jp[124:, :] = True
            mask_jp[:, :36] = True
            mask_jp[:, 142:] = True
        elif fn.startswith(("battle_flick_ability_", "battle_flick_item_", "battle_flick_limit_", "battle_flick_attackt_")):
            mask_jp[:12, :] = True
            mask_jp[48:, :] = True
        elif fn.startswith(("battle_flick_attackb_", "battle_flick_defense_")):
            mask_jp[:78, :] = True
            mask_jp[118:, :] = True
            mask_jp[:, :16] = True
            mask_jp[:, 112:] = True
        arr[mask_jp, :3] = jp_arr[mask_jp, :3]
        arr[:, :, 3] = jp_arr[:, :, 3]
        return Image.fromarray(arr, "RGBA")

    # Footer icon_caption (100x100): lock upper 56% JP alpha & icon, extract bottom 44% cleanly without JP ghosts
    ch, cw = cell_rgb.shape[:2]
    border_pixels = np.concatenate([
        cell_rgb[:10, :40].reshape(-1, 3),
        cell_rgb[:10, -40:].reshape(-1, 3),
        cell_rgb[-10:, :40].reshape(-1, 3),
        cell_rgb[-10:, -40:].reshape(-1, 3),
    ], axis=0)
    bg_med = np.median(border_pixels, axis=0).astype(np.float32)

    cut_ratio = 0.56
    cut_y = int(round(jp_h * cut_ratio))
    base = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jp_w, jp_h), Image.Resampling.LANCZOS).convert("RGBA")
    base_arr = np.array(base)

    y0_out = py + int(round(nh * cut_ratio))
    y1_out = min(ch - 3, py + nh + 12)
    x0_out = max(3, px - 32)
    x1_out = min(cw - 3, px + nw + 32)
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

    rel_paste_x0 = px - x0_out
    rel_paste_x1 = rel_paste_x0 + nw
    cap_in = cap_im.crop((rel_paste_x0, 0, rel_paste_x1, y1_out - y0_out))
    cap_in_rz = cap_in.resize((jp_w, max(1, int(round(cap_in.height * (jp_w / nw))))), Image.Resampling.LANCZOS)
    in_arr = np.array(cap_in_rz)
    use_h = min(jp_h - cut_y, in_arr.shape[0])

    # Keep exact JP pixels above cut_y (no AI halo drift on upper icon), clean AI caption below cut_y
    base_arr[:cut_y, :, :] = jp_arr[:cut_y, :, :]
    base_arr[cut_y : cut_y + use_h, :, :] = in_arr[:use_h, :, :]
    if cut_y + use_h < jp_h:
        base_arr[cut_y + use_h :, :, :] = 0
    return Image.fromarray(base_arr, "RGBA")


def find_grid_output(sheet_id: str) -> Path | None:
    for ext in ("png", "jpg", "jpeg"):
        p = GRIDS_DIR / f"{sheet_id}_output.{ext}"
        if p.exists():
            return p
    hits = sorted(ARTIFACT_DIR.glob(f"{sheet_id}_output*.*"), key=lambda x: x.stat().st_mtime, reverse=True)
    return hits[0] if hits else None


def slice_completed() -> None:
    _, cat_by_name, manifest, _, _ = R.load_lookups()
    sliced = 0
    for sheet_id, cols, rows, grp, _ in GRID_SPECS:
        out_p = find_grid_output(sheet_id)
        if not out_p:
            print(f"[SKIP] Missing AI output for {sheet_id}")
            continue
        meta_doc = json.loads((GRIDS_DIR / f"{sheet_id}_meta.json").read_text(encoding="utf-8"))
        gen_im = Image.open(out_p).convert("RGB")
        if gen_im.size != (CANVAS_W, CANVAS_H):
            gen_im = gen_im.resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)
        gen_arr = np.array(gen_im)

        for cell in meta_doc["cells"]:
            fn = cell["name"]
            gx0, gy0, gcw, gch = cell["cell_box"]
            px, py, nw, nh = cell["paste_box"]
            cell_rgb = gen_arr[gy0 : gy0 + gch, gx0 : gx0 + gcw]
            jp_im = resolve_jp(fn, cat_by_name)
            res = extract_custom_sprite(fn, cell_rgb, (px - gx0, py - gy0, nw, nh), jp_im, grp)
            save_and_pin(manifest, fn, res, cell["ko"], f"ai_grid_{sheet_id}")
            sliced += 1

    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Sliced, saved & pinned {sliced} AI grid sprites into labels/ (+ custom/ sync).")


def render_comparison_sheet() -> Path:
    """Render 3-column comparison: JP Original | Old Broken Custom/Skipped | New Fixed KO."""
    _, cat_by_name, _, _, _ = R.load_lookups()
    cols = 2
    card_w = 1040
    row_h = 108
    header_h = 84
    pad = 16
    rows = (len(ALL_43) + cols - 1) // cols
    canvas = Image.new("RGB", (pad * 2 + cols * card_w + (cols - 1) * 16, header_h + rows * row_h + pad), (20, 24, 32))
    draw = ImageDraw.Draw(canvas)
    f_title = B.load_ui_font(24, bold=True)
    f_sub = B.load_ui_font(15, bold=False)
    f_lbl = B.load_ui_font(13, bold=True)

    draw.text((pad, 14), "28. 기존 custom / gmarket_footer 누락분 일괄 보정 비교 (43종)", fill=(245, 248, 255), font=f_title)
    draw.text((pad, 48), "좌: JP 원본  |  중: 기존 문제본 (박스 패치/배경 훼손)  |  우: 신규 수정본 (AI 타일 보정 30종 + 4x 벡터 정밀 합성 13종)", fill=(165, 210, 245), font=f_sub)

    slot_w = 290
    slot_h = 74
    for idx, fn in enumerate(ALL_43):
        c = idx % cols
        r = idx // cols
        x0 = pad + c * (card_w + 16)
        y0 = header_h + r * row_h
        draw.rectangle([x0, y0, x0 + card_w - 1, y0 + row_h - 6], fill=(32, 37, 46), outline=(66, 76, 94), width=1)

        jp_im = resolve_jp(fn, cat_by_name)
        ko_text = CUSTOM_KO_TEXTS[fn][1].replace("\n", " / ")
        draw.text((x0 + 10, y0 + 5), f"#{idx+1:02d} {fn}  ({jp_im.width}x{jp_im.height})  →  {ko_text}", fill=(235, 240, 250), font=f_lbl)

        old_p = BACKUP_DIR / fn
        new_p = LABELS_DIR / fn
        for s_idx, (tag, src_im) in enumerate([
            ("JP", jp_im),
            ("OLD", Image.open(old_p).convert("RGBA") if old_p.exists() else None),
            ("NEW", Image.open(new_p).convert("RGBA") if new_p.exists() else None),
        ]):
            sx = x0 + 14 + s_idx * (slot_w + 18)
            sy = y0 + 26
            draw.rectangle([sx, sy, sx + slot_w, sy + slot_h], fill=(42, 46, 56), outline=(58, 66, 80), width=1)
            if src_im is not None:
                th = src_im.copy()
                th.thumbnail((slot_w - 8, slot_h - 6), Image.Resampling.LANCZOS)
                canvas.paste(th, (sx + (slot_w - th.width) // 2, sy + (slot_h - th.height) // 2), th)
            else:
                draw.text((sx + 10, sy + 26), "(missing)", fill=(140, 140, 150), font=f_lbl)

    out_sheet = SHEETS_DIR / "28_custom_and_skipped_fixes.png"
    canvas.save(out_sheet)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACT_DIR / out_sheet.name).write_bytes(out_sheet.read_bytes())
    print("Wrote comparison sheet:", out_sheet, canvas.size)
    return out_sheet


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
        render_comparison_sheet()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
