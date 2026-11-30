#!/usr/bin/env python3
"""Render ALL pure-text KO UI button/panel labels (Steps 1-5: ~832 sprites) calibrated
to each JP original's exact vertical ink bounds (y0..y1, height, and vertical center cy).

Solves vertical position and height mismatches against JP layout slots:
  - Steps 1-4 1-line button labels (295 items, regenerating Sheets 09-12)
  - Group A 2-line button labels (16 items, regenerating Sheet 19, incl. 118->166 equipfav/takeout)
  - Group B sort_label / tabNavi_txt / cre_label (298 items, Sheet 20 p1..p2, _l/_s split fixed)
  - Group C pure status/rating/battle/equip_category labels (223 items, Sheet 21 p1..p3)

Updates translations/ui-ko/sprites/labels/*.png + labels_manifest.json only.
Does NOT rebuild CPK/APK or overwrite icon/plate/logo sprites.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_font_showcase as F  # noqa: E402
import build_remaining_sprite_sheets as R  # noqa: E402
import build_style_benchmark as B  # noqa: E402
import render_ko_labels as RL  # noqa: E402
import render_step1_middlebuttons as S1  # noqa: E402
import render_step2_3_button_labels as S23  # noqa: E402
import render_step4_official_buttons as S4  # noqa: E402

FONT_SPEC = {
    "name": "Noto Sans KR ExtraBold",
    "path": "C:/Windows/Fonts/NotoSansKR-VF.ttf",
    "weight_axis": 850,
}
FONT_SPEC_800 = {
    "name": "Noto Sans KR Bold800",
    "path": "C:/Windows/Fonts/NotoSansKR-VF.ttf",
    "weight_axis": 800,
}

LABELS_DIR = ROOT / "translations/ui-ko/sprites/labels"
MANIFEST_PATH = ROOT / "translations/ui-ko/sprites/labels_manifest.json"
SHEETS_DIR = ROOT / "build/out/button_sprites/sheets"
JP_ORIG_ROOT = ROOT / "build/out/button_sprites/jp_orig"
SPRITE_WORK_IN = ROOT / "build/out/sprite_work/in"

SKIP_SUB = (
    "official_direct",
    "official_relocated",
    "image_gen",
    "gmarket_footer",
    "campaign_override",
)

# ---------------------------------------------------------------------------
# Group A: 16 Two-Line Button Labels
# ---------------------------------------------------------------------------

TWO_LINE_SPECS: list[tuple[str, str, str, bool]] = [
    ("Step1", "middlebutton_label_equipfav.png", "즐겨찾기\n장비", True),
    ("Step5", "middlebutton_label_takeout.png", "보관함에서\n꺼내기", True),
    ("Step1", "middlebutton_label_favorite_save.png", "즐겨찾기\n등록", False),
    ("Step1", "middlebutton_label_owneqp_remove.png", "이 유닛만\n장비 해제", False),
    ("Step1", "middlebutton_label_partyuniteqp_except_remove.png", "파티 외 유닛\n장비 해제", False),
    ("Step1", "middlebutton_label_partyuniteqp_remove.png", "파티 유닛\n장비 해제", False),
    ("Step1", "middlebutton_label_powerup_braveability.png", "브레이브\n어빌리티 강화", False),
    ("Step1", "middlebutton_s_label_equipfav.png", "즐겨찾기\n등록", False),
    ("Step2", "minibutton_label_batchselection.png", "매각 유닛\n일괄 선택", False),
    ("Step2", "minibutton_label_campaign.png", "캠페인\n상세", False),
    ("Step2", "minibutton_label_possession_lapis.png", "라피스\n소지 내용", False),
    ("Step2", "minibutton_label_storage_switch.png", "보관함\n전환", False),
    ("Step2", "minibutton_label_unitlist.png", "출현 유닛\n목록", False),
    ("Step2", "minibutton_long_label_boardreset.png", "육성 보드\n리셋", False),
    ("Step4", "minibutton_label_filtering.png", "필터\n사용중", False),
    ("Step4", "minibutton_label_sortfilter.png", "정렬\n필터", False),
    ("Step4", "exlargebutton_label_playerinfo.png", "플레이어\n정보", False),
]
TWO_LINE_MAP = {name: (step, ko, stretch) for step, name, ko, stretch in TWO_LINE_SPECS}

# ---------------------------------------------------------------------------
# Group B: Sort / TabNavi / Cre Fixes & True 2-Line Wraps Only
# ---------------------------------------------------------------------------

GROUP_B_TEXT_OVERRIDES: dict[str, str] = {
    "cre_label_strecovery_1.png": "상태 이상\n회복",
    "cre_label_strecovery_2.png": "상태 이상\n회복",
    "sort_label_strecovery_s1.png": "상태 이상\n회복",
    "sort_label_strecovery_s2.png": "상태 이상\n회복",
    "sort_label_exbonus_s1.png": "EX 보너스\n강화 대상",
    "sort_label_exbonus_s2.png": "EX 보너스\n강화 대상",
    "sort_label_ffbewotv_s1.png": "FFBE\n환영전쟁",
    "sort_label_ffbewotv_s2.png": "FFBE\n환영전쟁",
    "sort_label_nomax_s1.png": "MAX\n이외",
    "sort_label_nomax_s2.png": "MAX\n이외",
    "sort_label_nvawake_s1.png": "NV\n각성 가능",
    "sort_label_nvawake_s2.png": "NV\n각성 가능",
    "sort_label_nvplusawake_s1.png": "NV+\n각성 가능",
    "sort_label_nvplusawake_s2.png": "NV+\n각성 가능",
    "sort_label_nvstart_s1.png": "NV\n시작",
    "sort_label_nvstart_s2.png": "NV\n시작",
    "sort_label_status_auxiliary_s1.png": "능력치\n보조",
    "sort_label_status_auxiliary_s2.png": "능력치\n보조",
    "sort_label_unitlist_s1.png": "유닛\n목록",
    "sort_label_unitlist_s2.png": "유닛\n목록",
    # 1-line in JP (98x40): keep 1 line so height matches JP y=8..31
    "sort_label_exability1_s1.png": "EX 어빌리티 1",
    "sort_label_exability1_s2.png": "EX 어빌리티 1",
    "sort_label_exability2_s1.png": "EX 어빌리티 2",
    "sort_label_exability2_s2.png": "EX 어빌리티 2",
    "sort_label_limitover_release_s1.png": "EX Lv 해제",
    "sort_label_limitover_release_s2.png": "EX Lv 해제",
    # Vocabulary fixes
    "sort_label_body_s1.png": "몸",
    "sort_label_body_s2.png": "몸",
    "sort_label_warehouse_s1.png": "보관함",
    "sort_label_warehouse_s2.png": "보관함",
    "sort_label_reinforced_material_l1.png": "강화 소재",
    "sort_label_reinforced_material_l2.png": "강화 소재",
    "sort_label_trustname_l1.png": "트러스트 이름",
    "sort_label_trustname_l2.png": "트러스트 이름",
    "sort_label_spirit_l1.png": "정령계",
    "sort_label_spirit_l2.png": "정령계",
    "sort_label_stone_l1.png": "암석계",
    "sort_label_stone_l2.png": "암석계",
}
for _i in range(1, 6):
    GROUP_B_TEXT_OVERRIDES[f"sort_label_rare{_i}start_s1.png"] = f"★{_i}\n시작"
    GROUP_B_TEXT_OVERRIDES[f"sort_label_rare{_i}start_s2.png"] = f"★{_i}\n시작"

PURE_STAR_NAMES = {
    "sort_label_rare3_s1.png",
    "sort_label_rare3_s2.png",
    "sort_label_rare4_s1.png",
    "sort_label_rare5_s2.png",
    "sort_label_rare7_s2.png",
    "sort_label_rare8_s2.png",
    "sort_label_rare9_s1.png",
    "sort_label_rare9_s2.png",
}

# ---------------------------------------------------------------------------
# Group C: Pure-Text Transparent Labels + 15 unit_equip_category_*
# ---------------------------------------------------------------------------

GROUP_C_EXPLICIT_APURE = [
    "ability_bonus.png",
    "battle_result_all.png",
    "battle_result_complex.png",
    "battle_result_etc.png",
    "battle_result_magic.png",
    "battle_result_physics.png",
    "battle_txt_1turndamage.png",
    "battle_txt_lbc.png",
    "battle_txt_wac.png",
    "campaign_time_hour.png",
    "colo_nextpoint.png",
    "colo_roundpoint.png",
    "colo_roundpoint_big.png",
    "cre_status_complete.png",
    "cre_status_creating.png",
    "cre_status_empty.png",
    "cre_time_label_hour.png",
    "cre_time_label_info.png",
    "cre_time_label_sec.png",
    "eg_acquire.png",
    "eg_breakthrough_large.png",
    "eg_difficulty.png",
    "eg_difficulty_large.png",
    "eg_getcoin.png",
    "eg_text_eventdate.png",
    "eg_text_unitbonus.png",
    "eg_text_unitbonusrule.png",
    "explore_period_extension.png",
    "explore_txt_return.png",
    "explore_txt_start.png",
    "expt_accumulated.png",
    "expt_achieved.png",
    "expt_earn.png",
    "friend_bonus.png",
    "friendlv_exevo_bonus.png",
    "friendlv_label.png",
    "gacha_executed.png",
    "gacha_executed_exchange.png",
    "home_label_cp.png",
    "home_raid_full.png",
    "home_raid_info.png",
    "libra_label_weakweapon.png",
    "mission_sp_text_achieve.png",
    "mission_sp_text_item_count.png",
    "mission_sp_textmoogle.png",
    "mogmeter_info.png",
    "mypage_rankup_info.png",
    "mypage_stamina_full.png",
    "mypage_stamina_info.png",
    "quest_label_lock_rtg.png",
    "quest_raid_full.png",
    "quest_raid_info.png",
    "quest_raid_stamina_large.png",
    "quest_running_totalstamina.png",
    "quest_story.png",
    "rb_arenapt.png",
    "rb_bonus.png",
    "rb_period.png",
    "rb_rankingpt.png",
    "rb_rate.png",
    "rb_result_arenapt.png",
    "rb_result_bonus.png",
    "rb_result_rankingpt.png",
    "rb_result_unitbonus.png",
    "rb_rewards.png",
    "rb_unitbonus.png",
    "rb_winningstreak.png",
    "result_rankup_info.png",
    "result_txt_1hitmaxdamage.png",
    "result_txt_1turndamage.png",
    "result_txt_attribute_attack_defense.png",
    "result_txt_clearturn.png",
    "result_txt_dead.png",
    "result_txt_dmg.png",
    "result_txt_exunitbonus.png",
    "result_txt_maxchain.png",
    "result_txt_maxelementchain.png",
    "result_txt_maxsparkchain.png",
    "result_txt_questclear.png",
    "result_txt_stamina_turn.png",
    "result_txt_totaldamage.png",
    "shop_campaign_bonusup.png",
    "shop_campaign_expt.png",
    "spd_time_hour.png",
    "sq_label_episode2.png",
    "sys_nosignal.png",
    "unit_arena_party.png",
    "unit_btn9_text_buttlesupport_1.png",
    "unit_btn9_text_buttlesupport_2.png",
    "unit_btn9_text_magic_1.png",
    "unit_btn9_text_magic_2.png",
    "unit_btn9_text_special_1.png",
    "unit_btn9_text_special_2.png",
    "unit_btn9_text_statussupport_1.png",
    "unit_btn9_text_statussupport_2.png",
    "unit_chara_label_activeskill.png",
    "unit_chara_label_have.png",
    "unit_chara_label_unitfix.png",
    "unit_eg_party.png",
    "unit_explore_party.png",
    "unit_ffbewotv.png",
    "unit_forbidden_ability.png",
    "unit_item-noUnit_label_have.png",
    "unit_item_label_have.png",
    "unit_label_exlv_reset.png",
    "unit_label_unacquired.png",
    "unit_label_unique.png",
    "unit_rb_ngunit.png",
    "unit_saleonly.png",
    "unit_sameunit_limit.png",
    "unit_trust_mismatch.png",
]

GROUP_C_TEXT_OVERRIDES: dict[str, str] = {
    "unit_rating_chain_down.png": "체인\n하한 UP",
    "unit_rating_chain_up.png": "체인\n상한 UP",
    "unit_rating_elementchain_down.png": "엘리먼트 체인\n하한 UP",
    "unit_rating_label_burststone.png": "버스트 스톤\n상승량",
    "unit_rating_label_equipmag.png": "장비 배율",
    "unit_status_label_abilitymag.png": "어빌리티\n배율",
    "unit_status_label_base-exlv.png": "기본\n(EX Lv 포함)",
    "unit_status_label_equipmag_weapon1.png": "장비 배율\n무기 1개",
    "unit_status_label_equipmag_weapon2.png": "장비 배율\n무기 2개",
    "unit_status_label_equipmag_weapon3.png": "장비 배율\n무기 1개/2개",
    "unit_status_label_flvbonus.png": "친구 Lv\nBONUS",
    "unit_status_label_totalstatus.png": "총합\n스테이터스",
    "unit_status_label_visioncard.png": "비전\n카드",
    "unit_btn9_text_statussupport_1.png": "능력치\n보조",
    "unit_btn9_text_statussupport_2.png": "능력치\n보조",
    "ability_bonus.png": "어빌리티\nBONUS!",
    "friend_bonus.png": "친구\nBONUS!",
    "friendlv_exevo_bonus.png": "EX 각성\nBONUS!!",
    # 1-line in JP (y=20..44 h=25): keep 1 line
    "unit_ffbewotv.png": "FFBE 환영전쟁",
    "battle_txt_lbc.png": "LB 사용 횟수",
    "battle_txt_wac.png": "약점 속성 공격 횟수",
    "fellow_status_label_defense.png": "방어",
    "unit_label_unique.png": "고유",
    "sys_nosignal.png": "권외",
    "result_txt_1turndamage.png": "1T 최대 데미지",
    "unit_rating_label_deadspirit.png": "사령",
    "unit_rating_label_insect.png": "곤충",
    "unit_rating_label_plant.png": "식물",
}

UNIT_EQUIP_BOX = (21, 3, 94, 19)
UNIT_EQUIP_KOREAN = {
    "unit_equip_category_accessory1.png": "액세서리 1",
    "unit_equip_category_accessory2.png": "액세서리 2",
    "unit_equip_category_body.png": "몸",
    "unit_equip_category_bothhand.png": "양손",
    "unit_equip_category_head.png": "머리",
    "unit_equip_category_lhand.png": "왼손",
    "unit_equip_category_rhand.png": "오른손",
    "unit_equip_category_materia1.png": "어빌리티 1",
    "unit_equip_category_materia2.png": "어빌리티 2",
    "unit_equip_category_materia3.png": "어빌리티 3",
    "unit_equip_category_materia4.png": "어빌리티 4",
    "unit_equip_category_materia5.png": "어빌리티 5",
    "unit_equip_category_materia6.png": "어빌리티 6",
    "unit_equip_category_ex1.png": "EX 어빌리티 1",
    "unit_equip_category_ex2.png": "EX 어빌리티 2",
}


# ---------------------------------------------------------------------------
# JP Vertical Box & Pair-Key Measurement Helpers
# ---------------------------------------------------------------------------

def pair_key_for_group_b(name: str) -> str:
    """Pair key preserving _l vs _s size variants while grouping _1/_2 and -off/-on."""
    return re.sub(
        r"(?:_([sl]?)[12]|-on|-off|_on|_off)(?=\.png$)",
        lambda m: f"_{m.group(1)}" if m.group(1) else "",
        name,
    )


def measure_jp_vertical_box(im: Image.Image, thresh: int = 60) -> tuple[int, int, int, float]:
    """Return exact (y0, y1, height, cy) of visible JP ink/stroke rows."""
    a = np.array(im.convert("RGBA"))[..., 3]
    for t in (thresh, 25, 5):
        ys = np.where(a.max(axis=1) > t)[0]
        if len(ys):
            y0, y1 = int(ys.min()), int(ys.max())
            return y0, y1, y1 - y0 + 1, (y0 + y1) / 2.0
    h = im.height
    return 0, h - 1, h, (h - 1) / 2.0


def measure_jp_two_band_heights(jp_im: Image.Image) -> tuple[int, int] | None:
    """If jp_im clearly splits near vertical center into 2 bands, return (h1, h2)."""
    a = np.array(jp_im.convert("RGBA"))[..., 3]
    _, _, jh, _ = measure_jp_vertical_box(jp_im, thresh=60)
    for t in (120, 150, 180):
        rows = np.where(a.max(axis=1) > t)[0]
        if len(rows) < 6:
            continue
        bands = []
        s = p = int(rows[0])
        for r in rows[1:]:
            r = int(r)
            if r > p + 1:
                bands.append((s, p))
                s = r
            p = r
        bands.append((s, p))
        big = [(y0, y1) for (y0, y1) in bands if (y1 - y0 + 1) >= max(5, jh * 0.20)]
        if len(big) == 2:
            return big[0][1] - big[0][0] + 1, big[1][1] - big[1][0] + 1
    return None


def mask_bounds(mask: Image.Image, thresh: int = 60) -> tuple[int, int, int, int]:
    """Return (x0, y0, x1, y1) inclusive bounds where mask > thresh."""
    arr = np.array(mask)
    ys, xs = np.where(arr > thresh)
    if len(ys) == 0:
        ys, xs = np.where(arr > 20)
    if len(ys) == 0:
        return 0, 0, mask.width - 1, mask.height - 1
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


# ---------------------------------------------------------------------------
# Exact Vertical-Box Single-Line & Two-Line Fitters
# ---------------------------------------------------------------------------

def vertical_gradient_over_fill(
    fill_mask: Image.Image,
    top_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
) -> Image.Image:
    """Create RGBA layer with top->bottom gradient mapped strictly across opaque fill rows."""
    m = np.array(fill_mask, dtype=np.uint8)
    h, w = m.shape
    rows = np.where(m.max(axis=1) > 40)[0]
    y0, y1 = (int(rows.min()), int(rows.max())) if len(rows) else (0, max(1, h - 1))
    t = np.clip((np.arange(h, dtype=np.float32) - y0) / max(1, y1 - y0), 0.0, 1.0)[:, None, None]
    top = np.array(top_rgb, dtype=np.float32)
    bot = np.array(bot_rgb, dtype=np.float32)
    rgb = np.clip(top * (1.0 - t) + bot * t, 0, 255).astype(np.uint8)
    arr = np.empty((h, w, 4), dtype=np.uint8)
    arr[..., :3] = np.broadcast_to(rgb, (h, w, 3))
    arr[..., 3] = m
    return Image.fromarray(arr, "RGBA")


def make_glow_layer(
    mask: Image.Image,
    color: tuple[int, int, int],
    radius: float,
    alpha_scale: float,
) -> Image.Image:
    """Create isotropic outer glow RGBA layer from an L-mode mask."""
    blurred = mask.filter(ImageFilter.GaussianBlur(radius=max(0.5, radius)))
    arr = np.array(blurred, dtype=np.float32) / 255.0
    mx = float(arr.max())
    if mx > 1e-4:
        arr = np.clip(arr / mx * alpha_scale, 0.0, 1.0)
    h, w = arr.shape
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[..., 0], out[..., 1], out[..., 2] = color
    out[..., 3] = np.clip(arr * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def composite_layer_with_effects(
    fill_m: Image.Image,
    stroke_m: Image.Image | None,
    *,
    fill_top: tuple[int, int, int],
    fill_bot: tuple[int, int, int],
    outline_rgb: tuple[int, int, int],
    glow: tuple[tuple[int, int, int], float, float] | None = None,
    shadow: tuple[tuple[int, int, int], int, float] | None = None,
) -> Image.Image:
    """Composite optional glow, drop shadow, outline stroke, and gradient fill."""
    layers: list[Image.Image] = []
    core_m = stroke_m if stroke_m is not None else fill_m
    if glow is not None:
        g_col, g_rad, g_alpha = glow
        layers.append(make_glow_layer(core_m, g_col, g_rad, g_alpha))
    if shadow is not None:
        sh_col, sh_dy, sh_alpha = shadow
        sh = Image.new("L", fill_m.size, 0)
        sh.paste(core_m, (0, sh_dy))
        if abs(sh_alpha - 1.0) > 1e-3:
            sh = Image.eval(sh, lambda p: int(p * sh_alpha))
        layers.append(B.make_solid_layer(sh_col, sh))
    if stroke_m is not None:
        layers.append(B.make_solid_layer(outline_rgb, stroke_m))
    layers.append(vertical_gradient_over_fill(fill_m, fill_top, fill_bot))
    return B.alpha_composite_all(*layers)


def _calibrate_unclipped_masks(
    text: str,
    target_core_h: float,
    max_w: float,
    stroke_px: float,
    tracking_px: float,
    spec: dict,
    min_squeeze_x: float = 0.66,
) -> tuple[Image.Image, Image.Image | None]:
    """Render (fill_m, stroke_m) calibrated so alpha>60 core height == target_core_h."""
    est_work_w = max(int(max_w * 3.0) + 120, int(len(text) * target_core_h * 2.0) + 120, 480)
    work_h = max(int(target_core_h * 2.6) + 40, 140)
    eff_stroke = stroke_px

    def _run(ink_try: float, st_px: float) -> tuple[Image.Image, Image.Image | None, int, int]:
        fm, sm = F.render_mask_by_ink_h(
            spec,
            text,
            est_work_w,
            work_h,
            target_ink_h=max(4.0, ink_try),
            tracking_px=tracking_px,
            max_width_ratio=10.0,
            y_center_ratio=0.5,
            stroke_px=st_px,
        )
        cm = sm if sm is not None else fm
        x0, y0, x1, y1 = mask_bounds(cm, 60)
        return fm, sm, x1 - x0 + 1, y1 - y0 + 1

    ink_try = max(4.5, target_core_h - 2.0 * eff_stroke)
    fm, sm, rw, rh = _run(ink_try, eff_stroke)
    for _ in range(4):
        delta = target_core_h - rh
        if abs(delta) <= 0.45:
            break
        ink_try = max(4.5, ink_try + delta * 0.90)
        fm, sm, rw, rh = _run(ink_try, eff_stroke)

    if rw > max_w:
        need_ratio = max_w / float(rw)
        if need_ratio < min_squeeze_x:
            shrink = need_ratio / min_squeeze_x
            eff_stroke = max(0.5, eff_stroke * shrink) if eff_stroke > 0 else 0.0
            ink_try = max(4.5, (target_core_h * shrink) - 2.0 * eff_stroke)
            fm, sm, rw, rh = _run(ink_try, eff_stroke)
            for _ in range(3):
                delta = (target_core_h * shrink) - rh
                if abs(delta) <= 0.45:
                    break
                ink_try = max(4.5, ink_try + delta * 0.90)
                fm, sm, rw, rh = _run(ink_try, eff_stroke)
        scale_x = min(1.0, max(min_squeeze_x, max_w / float(max(1, rw))))
        if scale_x < 0.998:
            new_w = max(8, int(round(fm.width * scale_x)))
            fm = fm.resize((new_w, fm.height), Image.Resampling.LANCZOS)
            if sm is not None:
                sm = sm.resize((new_w, sm.height), Image.Resampling.LANCZOS)
    return fm, sm


def _safe_alpha_composite_at(dst: Image.Image, src: Image.Image, dx: int, dy: int) -> None:
    """Alpha-composite src onto dst at possibly negative (dx, dy) without ValueError."""
    sx0 = max(0, -dx)
    sy0 = max(0, -dy)
    sx1 = min(src.width, dst.width - dx)
    sy1 = min(src.height, dst.height - dy)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    dst.alpha_composite(src.crop((sx0, sy0, sx1, sy1)), (sx0 + dx, sy0 + dy))


def fit_single_line_to_jp_box(
    text: str,
    target_w: int,
    target_h: int,
    *,
    target_jp_h: float,
    target_jp_cy: float,
    stroke_px: float,
    fill_top: tuple[int, int, int],
    fill_bot: tuple[int, int, int],
    outline_rgb: tuple[int, int, int] = (10, 16, 28),
    glow: tuple[tuple[int, int, int], float, float] | None = None,
    shadow: tuple[tuple[int, int, int], int, float] | None = None,
    max_width_ratio: float = 0.90,
    tracking_px: float = -0.6,
    target_cx: float | None = None,
    spec: dict = FONT_SPEC,
) -> Image.Image:
    """Render one line calibrated strictly to JP height target_jp_h and center target_jp_cy."""
    max_w = max(8.0, target_w * max_width_ratio)
    fm, sm = _calibrate_unclipped_masks(
        text, target_jp_h, max_w, stroke_px, tracking_px, spec,
    )
    work_rgba = composite_layer_with_effects(
        fm, sm,
        fill_top=fill_top, fill_bot=fill_bot, outline_rgb=outline_rgb,
        glow=glow, shadow=shadow,
    )
    cm = sm if sm is not None else fm
    rx0, ry0, rx1, ry1 = mask_bounds(cm, 60)

    cx_dest = target_w / 2.0 if target_cx is None else target_cx
    dx = int(round(cx_dest - (rx0 + rx1) / 2.0))
    dy = int(round(target_jp_cy - (ry0 + ry1) / 2.0))

    # Only prevent hard edge clipping if core text overflows [0..target_h-1]
    if ry0 + dy < 0:
        dy = -ry0
    elif ry1 + dy >= target_h:
        dy = (target_h - 1) - ry1

    out = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    _safe_alpha_composite_at(out, work_rgba, dx, dy)
    return out


def fit_two_lines_to_jp_box(
    line1: str,
    line2: str,
    target_w: int,
    target_h: int,
    *,
    h1: float,
    h2: float,
    gap_px: int,
    target_jp_cy: float,
    stroke_px: float,
    fill_top: tuple[int, int, int],
    fill_bot: tuple[int, int, int],
    outline_rgb: tuple[int, int, int] = (10, 16, 28),
    glow: tuple[tuple[int, int, int], float, float] | None = None,
    shadow: tuple[tuple[int, int, int], int, float] | None = None,
    max_width_ratio: float = 0.90,
    tracking_px: float = -0.6,
    spec: dict = FONT_SPEC,
) -> Image.Image:
    """Render two lines independently calibrated to (h1, h2) and stacked at exact target_jp_cy."""
    max_w = max(8.0, target_w * max_width_ratio)
    fm1, sm1 = _calibrate_unclipped_masks(line1, h1, max_w, stroke_px, tracking_px, spec)
    fm2, sm2 = _calibrate_unclipped_masks(line2, h2, max_w, stroke_px, tracking_px, spec)

    layer1 = composite_layer_with_effects(
        fm1, sm1,
        fill_top=fill_top, fill_bot=fill_bot, outline_rgb=outline_rgb,
        glow=glow, shadow=shadow,
    )
    layer2 = composite_layer_with_effects(
        fm2, sm2,
        fill_top=fill_top, fill_bot=fill_bot, outline_rgb=outline_rgb,
        glow=glow, shadow=shadow,
    )

    x0_1, y0_1, x1_1, y1_1 = mask_bounds(sm1 if sm1 is not None else fm1, 60)
    x0_2, y0_2, x1_2, y1_2 = mask_bounds(sm2 if sm2 is not None else fm2, 60)
    actual_h1 = y1_1 - y0_1 + 1
    actual_h2 = y1_2 - y0_2 + 1
    block_h = actual_h1 + gap_px + actual_h2

    top_y = int(round(target_jp_cy - (block_h - 1) / 2.0))
    if top_y < 0:
        top_y = 0
    elif top_y + block_h > target_h:
        top_y = max(0, target_h - block_h)

    dx1 = int(round(target_w / 2.0 - (x0_1 + x1_1) / 2.0))
    dx2 = int(round(target_w / 2.0 - (x0_2 + x1_2) / 2.0))
    dy1 = top_y - y0_1
    dy2 = (top_y + actual_h1 + gap_px) - y0_2

    out = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    _safe_alpha_composite_at(out, layer1, dx1, dy1)
    _safe_alpha_composite_at(out, layer2, dx2, dy2)
    return out


def compute_two_line_split(jp_im: Image.Image, target_jp_h: int) -> tuple[int, int, int]:
    """Compute (h1, h2, gap_px) so h1 + gap_px + h2 == target_jp_h cleanly."""
    gap = 2 if target_jp_h <= 34 else (3 if target_jp_h <= 62 else 4)
    avail = max(14, target_jp_h - gap)
    bands = measure_jp_two_band_heights(jp_im)
    if bands is not None:
        b1, b2 = bands
        ratio = float(np.clip(b1 / float(b1 + b2), 0.36, 0.64))
        h1 = max(7, int(round(avail * ratio)))
        h2 = max(7, avail - h1)
    else:
        h1 = avail // 2
        h2 = avail - h1
    return h1, h2, gap


def composite_centered(base_im: Image.Image, fg_im: Image.Image) -> Image.Image:
    out = base_im.convert("RGBA").copy()
    x = (out.width - fg_im.width) // 2
    y = (out.height - fg_im.height) // 2
    out.alpha_composite(fg_im.convert("RGBA"), (x, y))
    return out


# ---------------------------------------------------------------------------
# Group Renderers (Steps 1-4 1-Line, Group A 2-Line, Group B, Group C)
# ---------------------------------------------------------------------------

def render_step1to4_single_line(
    name: str,
    ko_text: str,
    jp_im: Image.Image,
    outlined: bool,
) -> Image.Image:
    """Render one of the 295 1-line button labels from Steps 1-4 matched to JP vertical box."""
    w, h = jp_im.size
    _, _, jp_h, jp_cy = measure_jp_vertical_box(jp_im, thresh=60)

    if name == "minibutton_label_bt_return.png":
        return fit_single_line_to_jp_box(
            ko_text, w, h,
            target_jp_h=jp_h, target_jp_cy=jp_cy,
            stroke_px=1.6, fill_top=(255, 255, 255), fill_bot=(255, 255, 255),
            outline_rgb=(82, 4, 16), max_width_ratio=0.90, tracking_px=-0.6,
        )

    if not outlined:
        return fit_single_line_to_jp_box(
            ko_text, w, h,
            target_jp_h=jp_h, target_jp_cy=jp_cy,
            stroke_px=0.0, fill_top=(255, 255, 255), fill_bot=(255, 255, 255),
            max_width_ratio=0.90, tracking_px=-0.6,
        )

    dark_rgb = S23.sample_dark_outline_rgb(jp_im)
    shadow_rgb = tuple(max(0, int(c * 0.65)) for c in dark_rgb)
    stroke_px = 1.4 if h <= 24 else (1.7 if h <= 34 else (2.1 if h <= 52 else 2.4))
    return fit_single_line_to_jp_box(
        ko_text, w, h,
        target_jp_h=jp_h, target_jp_cy=jp_cy,
        stroke_px=stroke_px,
        fill_top=(255, 255, 255), fill_bot=(230, 234, 242),
        outline_rgb=dark_rgb, shadow=(shadow_rgb, 1, 0.50),
        max_width_ratio=0.90, tracking_px=-0.6,
    )


def render_group_a_twoline(name: str, ko_text: str, jp_im: Image.Image, stretch_118: bool) -> Image.Image:
    """Render one of the 16 fixed two-line button labels matched to JP vertical box."""
    w, h = jp_im.size
    logical_w = 118 if stretch_118 else w
    l1, l2 = ko_text.split("\n", 1)
    _, _, jp_h, jp_cy = measure_jp_vertical_box(jp_im, thresh=60)

    if name == "middlebutton_label_equipfav.png":
        out = fit_two_lines_to_jp_box(
            l1, l2, logical_w, h,
            h1=19.0, h2=23.0, gap_px=3, target_jp_cy=jp_cy,
            stroke_px=1.3, fill_top=(255, 255, 255), fill_bot=(232, 240, 250),
            outline_rgb=(10, 16, 30), shadow=((0, 4, 12), 1, 0.50),
            max_width_ratio=0.88, tracking_px=-0.6,
        )
    elif name == "middlebutton_label_takeout.png":
        out = fit_two_lines_to_jp_box(
            l1, l2, logical_w, h,
            h1=18.0, h2=18.0, gap_px=3, target_jp_cy=25.0,
            stroke_px=1.2, fill_top=(255, 255, 255), fill_bot=(232, 240, 250),
            outline_rgb=(10, 16, 30), shadow=((0, 4, 12), 1, 0.50),
            max_width_ratio=0.88, tracking_px=-0.6,
        )
    elif name == "exlargebutton_label_playerinfo.png":
        h1, h2, gap = compute_two_line_split(jp_im, jp_h)
        out = fit_two_lines_to_jp_box(
            l1, l2, logical_w, h,
            h1=float(h1), h2=float(h2), gap_px=gap, target_jp_cy=jp_cy,
            stroke_px=2.3, fill_top=(255, 255, 255), fill_bot=(228, 244, 255),
            outline_rgb=(8, 22, 46), glow=((35, 165, 255), 2.8, 0.75),
            max_width_ratio=0.88, tracking_px=-0.6,
        )
    else:
        h1, h2, gap = compute_two_line_split(jp_im, jp_h)
        max_wr = 0.80 if name == "middlebutton_label_powerup_braveability.png" else 0.90
        out = fit_two_lines_to_jp_box(
            l1, l2, logical_w, h,
            h1=float(h1), h2=float(h2), gap_px=gap, target_jp_cy=jp_cy,
            stroke_px=1.1, fill_top=(255, 255, 255), fill_bot=(234, 242, 252),
            outline_rgb=(10, 16, 30), shadow=((0, 4, 12), 1, 0.45),
            max_width_ratio=max_wr, tracking_px=-0.6,
        )

    if stretch_118:
        out = out.resize((w, h), Image.Resampling.LANCZOS)
    return out


def is_group_b_active(name: str) -> bool:
    stem = name[:-4]
    return stem.endswith(("_s2", "_l2", "_2", "-on", "_on"))


def render_group_b_item(name: str, text: str, jp_im: Image.Image, ref_jp: Image.Image) -> Image.Image:
    """Render a Group B sprite matched strictly to ref_jp (_1/-off) vertical bounds."""
    w, h = jp_im.size
    active = is_group_b_active(name)
    is_tab_red = name.startswith("tabNavi_txt-") and active
    _, _, ref_h, ref_cy = measure_jp_vertical_box(ref_jp, thresh=60)

    if active:
        fill_top, fill_bot = (255, 255, 255), (238, 246, 255)
        outline_rgb = (24, 6, 8) if is_tab_red else (8, 20, 42)
        glow_col = (255, 65, 45) if is_tab_red else (35, 145, 255)
        glow = (glow_col, 2.5 if h >= 48 else 2.0, 0.78)
        shadow = None
    else:
        fill_top, fill_bot = (232, 238, 248), (186, 198, 214)
        outline_rgb = (10, 14, 22)
        glow = None
        shadow = ((0, 4, 12), 1, 0.45)

    if "\n" in text:
        l1, l2 = text.split("\n", 1)
        h1, h2, gap = compute_two_line_split(ref_jp, ref_h)
        st_px = 1.3 if h >= 48 else 1.0
        return fit_two_lines_to_jp_box(
            l1, l2, w, h,
            h1=float(h1), h2=float(h2), gap_px=gap, target_jp_cy=ref_cy,
            stroke_px=st_px, fill_top=fill_top, fill_bot=fill_bot,
            outline_rgb=outline_rgb, glow=glow, shadow=shadow,
            max_width_ratio=0.90, tracking_px=-0.6,
        )

    st_px = float(np.clip(ref_h * 0.065, 1.0, 1.7))
    return fit_single_line_to_jp_box(
        text, w, h,
        target_jp_h=float(ref_h), target_jp_cy=ref_cy,
        stroke_px=st_px, fill_top=fill_top, fill_bot=fill_bot,
        outline_rgb=outline_rgb, glow=glow, shadow=shadow,
        max_width_ratio=0.90, tracking_px=-0.6,
    )


def render_unit_equip_category(name: str, ko_text: str, jp_im: Image.Image) -> Image.Image:
    """Replace ONLY [21, 3, 94, 19] inside unit_equip_category_* while preserving icons/borders 100%."""
    x0, y0, x1, y1 = UNIT_EQUIP_BOX
    out = jp_im.copy()
    is_ex = name in ("unit_equip_category_ex1.png", "unit_equip_category_ex2.png")

    if is_ex:
        jp_arr = np.array(jp_im.convert("RGB"))
        tile_arr = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.uint8)
        for row_idx, y in enumerate(range(y0, y1)):
            row_px = jp_arr[y, 20:x1]
            amber = row_px[row_px[:, 2] < 25]
            c = np.median(amber, axis=0).astype(np.uint8) if len(amber) else jp_arr[y, 20]
            tile_arr[row_idx, :, :3] = c
            tile_arr[row_idx, :, 3] = 255
        tile_bg = Image.fromarray(tile_arr, "RGBA")
        outline_rgb = (55, 22, 0)
    else:
        tile_bg = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 255))
        outline_rgb = (0, 0, 0)

    tw, th = tile_bg.size
    fg = fit_single_line_to_jp_box(
        ko_text, tw, th,
        target_jp_h=12.0, target_jp_cy=7.5,
        stroke_px=0.8, fill_top=(255, 255, 255), fill_bot=(242, 245, 250),
        outline_rgb=outline_rgb, max_width_ratio=0.92, tracking_px=-0.5,
        spec=FONT_SPEC_800,
    )
    tile_bg.alpha_composite(fg)
    out.paste(tile_bg, (x0, y0))

    restored = out.copy()
    restored.paste(jp_im.crop(UNIT_EQUIP_BOX), (x0, y0))
    assert restored.tobytes() == jp_im.tobytes(), f"Outer pixels mutated on {name}!"
    return out


def measure_c2_style(jp_im: Image.Image) -> dict:
    """Measure fill gradient, outline, and glow from a pure-text JP sprite."""
    arr = np.array(jp_im.convert("RGBA"))
    a = arr[..., 3]
    text_mask = a > 12
    if text_mask.sum() < 10:
        return {
            "fill_top": (255, 255, 255),
            "fill_bot": (228, 236, 246),
            "outline": (12, 16, 24),
            "has_outline": True,
            "ow": 1.2,
            "glow": None,
        }
    st = RL.style_of(jp_im.convert("RGBA"), text_mask)
    rgb = arr[..., :3].astype(np.float32)
    lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
    op = a > 160
    if op.sum() < 10:
        op = a > 60
    L = lum[op]
    has_outline = bool(L.min() < 115 or np.percentile(L, 15) < 125)

    if np.percentile(L, 95) >= 120 and np.percentile(L, 55) < 105:
        hi = op & (lum >= max(110.0, np.percentile(L, 72)))
        ys_hi = np.where(hi.any(1))[0]
        if len(ys_hi):
            y0_h, y1_h = ys_hi.min(), ys_hi.max()
            top_m = hi.copy()
            top_m[int(y0_h + (y1_h - y0_h) * 0.45) + 1:] = False
            bot_m = hi.copy()
            bot_m[:int(y0_h + (y1_h - y0_h) * 0.55)] = False
            f_top_arr = np.median(rgb[top_m], 0) if top_m.sum() else np.median(rgb[hi], 0)
            f_bot_arr = np.median(rgb[bot_m], 0) if bot_m.sum() else np.median(rgb[hi], 0)
        else:
            f_top_arr = f_bot_arr = np.array([235, 240, 248], np.float32)
        fill_top = tuple(int(np.clip(round(v), 0, 255)) for v in f_top_arr)
        fill_bot = tuple(int(np.clip(round(v), 0, 255)) for v in f_bot_arr)
    else:
        fill_top = tuple(int(np.clip(round(v), 0, 255)) for v in st["fill_top"])
        fill_bot = tuple(int(np.clip(round(v), 0, 255)) for v in st["fill_bot"])

    lo = op & (lum <= min(95.0, np.percentile(L, 25)))
    if has_outline and lo.sum():
        out_col = tuple(int(np.clip(round(v), 0, 255)) for v in np.median(rgb[lo], 0))
    else:
        out_col = tuple(int(np.clip(round(v), 0, 255)) for v in st["outline"]) if has_outline else (10, 14, 22)

    glow = None
    if st.get("glow"):
        gc = tuple(int(np.clip(round(v), 0, 255)) for v in st["glow"]["color"])
        if max(gc) >= 55:
            glow = (gc, float(np.clip(st["glow"]["radius"], 1.2, 3.6)), float(np.clip(st["glow"]["alpha"], 0.25, 0.80)))
    return {
        "fill_top": fill_top,
        "fill_bot": fill_bot,
        "outline": out_col,
        "has_outline": has_outline,
        "ow": float(np.clip(st["ow"], 0.8, 2.2)),
        "glow": glow,
    }


def render_group_c2_item(
    name: str,
    ko_text: str,
    jp_im: Image.Image,
    pair_ref: Image.Image | None = None,
) -> Image.Image:
    """Render a Group C pure-text sprite matched strictly to JP vertical box."""
    if name.startswith("unit_btn9_text_"):
        return render_group_b_item(name, ko_text, jp_im, pair_ref or jp_im)

    if name == "eg_getcoin.png":
        w, h = jp_im.size
        top_zone = jp_im.crop((0, 0, 140, 28))
        _, _, jp_h, jp_cy = measure_jp_vertical_box(top_zone, thresh=60)
        st = measure_c2_style(top_zone)
        text_part = fit_single_line_to_jp_box(
            ko_text, 128, 28,
            target_jp_h=float(jp_h), target_jp_cy=jp_cy,
            stroke_px=min(st["ow"], 1.5) if st["has_outline"] else 0.0,
            fill_top=st["fill_top"], fill_bot=st["fill_bot"], outline_rgb=st["outline"],
            glow=st["glow"], max_width_ratio=0.92, tracking_px=-0.5,
        )
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.paste(text_part, (2, 0))
        out.paste(jp_im.crop((0, 29, w, h)), (0, 29))
        restored = out.copy()
        restored.paste(jp_im.crop((0, 0, w, 29)), (0, 0))
        assert restored.tobytes() == jp_im.tobytes(), "Underline region mutated on eg_getcoin.png!"
        return out

    if name == "battle_multipleparty_shift.png":
        w, h = jp_im.size
        left_jp = jp_im.crop((0, 0, 88, h))
        _, _, jp_h, jp_cy = measure_jp_vertical_box(left_jp, thresh=60)
        st = measure_c2_style(left_jp)
        left = fit_single_line_to_jp_box(
            ko_text, 88, h,
            target_jp_h=float(jp_h), target_jp_cy=jp_cy,
            stroke_px=st["ow"] if st["has_outline"] else 0.0,
            fill_top=st["fill_top"], fill_bot=st["fill_bot"], outline_rgb=st["outline"],
            glow=st["glow"], max_width_ratio=0.90, tracking_px=-0.5,
        )
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.paste(left, (0, 0))
        out.paste(jp_im.crop((90, 0, w, h)), (90, 0))
        restored = out.copy()
        restored.paste(jp_im.crop((0, 0, 90, h)), (0, 0))
        assert restored.tobytes() == jp_im.tobytes(), f"Icon region mutated on {name}!"
        return out

    w, h = jp_im.size
    st = measure_c2_style(jp_im)
    _, _, jp_h, jp_cy = measure_jp_vertical_box(jp_im, thresh=60)
    stroke_px = min(st["ow"], max(0.7, h * 0.055)) if st["has_outline"] else 0.0
    compact_rating = name.startswith("unit_rating_label_") and h <= 24 and w <= 42
    if compact_rating:
        stroke_px = min(stroke_px, 0.70)

    if "\n" in ko_text:
        l1, l2 = ko_text.split("\n", 1)
        h1, h2, gap = compute_two_line_split(jp_im, jp_h)
        shadow = ((0, 4, 12), 1, 0.45) if (not st["has_outline"] and st["glow"] is None) else None
        return fit_two_lines_to_jp_box(
            l1, l2, w, h,
            h1=float(h1), h2=float(h2), gap_px=gap, target_jp_cy=jp_cy,
            stroke_px=min(stroke_px, 1.2),
            fill_top=st["fill_top"], fill_bot=st["fill_bot"], outline_rgb=st["outline"],
            glow=st["glow"], shadow=shadow,
            max_width_ratio=0.92, tracking_px=-0.6,
        )

    shadow = ((0, 4, 12), 1, 0.45) if (not st["has_outline"] and st["glow"] is None and not compact_rating) else None
    return fit_single_line_to_jp_box(
        ko_text, w, h,
        target_jp_h=float(jp_h), target_jp_cy=jp_cy,
        stroke_px=stroke_px,
        fill_top=st["fill_top"], fill_bot=st["fill_bot"], outline_rgb=st["outline"],
        glow=st["glow"], shadow=shadow,
        max_width_ratio=0.92, tracking_px=-0.5,
    )


# ---------------------------------------------------------------------------
# Saving & Manifest Sync
# ---------------------------------------------------------------------------

def save_sprite_and_record(name: str, im: Image.Image, ko_text: str, manifest: dict) -> str:
    out_p = LABELS_DIR / name
    im.save(out_p, optimize=True)
    sha = hashlib.sha256(out_p.read_bytes()).hexdigest()
    rec = manifest.get(name, {}) if isinstance(manifest.get(name), dict) else {}
    rec = dict(rec)
    rec["name"] = name
    rec["size"] = [im.width, im.height]
    rec["translation"] = ko_text.replace("\n", " / ")
    rec["sha256"] = sha
    rec["source"] = "render_step5_pure_and_twoline"
    rec["font"] = FONT_SPEC["name"]
    manifest[name] = rec
    return sha


def verify_all_manifest_hashes(manifest: dict) -> tuple[int, list[str]]:
    mismatches: list[str] = []
    if "middlebutton_label_delete.png" in manifest and "middleButton_label_delete.png" in manifest:
        manifest["middleButton_label_delete.png"]["sha256"] = manifest["middlebutton_label_delete.png"]["sha256"]
    for k, v in manifest.items():
        if not isinstance(v, dict) or "sha256" not in v:
            continue
        p = LABELS_DIR / k
        if not p.exists():
            mismatches.append(f"MISSING: {k}")
            continue
        actual = hashlib.sha256(p.read_bytes()).hexdigest()
        if actual != v["sha256"]:
            mismatches.append(f"SHA_MISMATCH: {k}")
    return len(manifest), mismatches


# ---------------------------------------------------------------------------
# Button Base Finders & Sheet Generators (19, 20, 21)
# ---------------------------------------------------------------------------

def find_button_bases() -> dict[str, Image.Image]:
    def _load(p: Path | None) -> Image.Image | None:
        return Image.open(p).convert("RGBA") if (p and p.exists()) else None

    bases = {
        "equip_btn": _load(JP_ORIG_ROOT / "B_baked_button/unit_equip_button1.png"),
        "unit_mini": _load(JP_ORIG_ROOT / "B_baked_button/unit_minibutton1.png"),
        "mid": _load(B.find_first(JP_ORIG_ROOT, "button_middle1.png")),
        "mid_long": _load(B.find_first(JP_ORIG_ROOT, "button_middle_long1.png")),
        "mid_vlong": _load(B.find_first(JP_ORIG_ROOT, "button_middle_verylong1.png")),
        "mini_long": _load(B.find_first(JP_ORIG_ROOT, "button_mini_long1.png")),
        "large": _load(B.find_first(JP_ORIG_ROOT, "button_large1.png")),
        "exlarge": _load(B.find_first(JP_ORIG_ROOT, "button_exlarge1.png")),
        "rating_bg": _load(SPRITE_WORK_IN / "unit_rating_bg_1_1.png"),
    }
    for prefix in (
        "sort_btn2", "sort_btn3", "sort_btn4", "sort_btn4slim2",
        "sort_btn5", "sort_btn6", "sort_btn8", "sort_btn9",
        "cre_btn3", "cre_btn4", "cre_btn5",
    ):
        bases[f"{prefix}_1"] = _load(SPRITE_WORK_IN / f"{prefix}_1.png")
        bases[f"{prefix}_2"] = _load(SPRITE_WORK_IN / f"{prefix}_2.png")
    bases["tab_off"] = _load(SPRITE_WORK_IN / "tabNavi_bar-off.png")
    bases["tab_on"] = _load(SPRITE_WORK_IN / "tabNavi_bar-on.png")
    return {k: v for k, v in bases.items() if v is not None}


def pick_group_a_base(name: str, w: int, h: int, bases: dict[str, Image.Image]) -> Image.Image:
    if name in ("middlebutton_label_equipfav.png", "middlebutton_label_takeout.png"):
        return bases["equip_btn"]
    if w == 168:
        return bases["exlarge"]
    if h <= 48:
        return bases["unit_mini"] if w <= 96 else bases["mini_long"]
    return bases["mid"] if w <= 118 else bases["mid_long"]


def make_tab_composite(bar_im: Image.Image, txt_im: Image.Image) -> Image.Image:
    canvas = Image.new("RGBA", (bar_im.width, 60), (14, 18, 28, 255))
    canvas.alpha_composite(bar_im, (0, 60 - bar_im.height))
    canvas.alpha_composite(txt_im, ((bar_im.width - txt_im.width) // 2, 4))
    return canvas


def pick_group_b_bases(name_1: str, w: int, h: int, bases: dict[str, Image.Image]) -> tuple[Image.Image, Image.Image]:
    if name_1.startswith("tabNavi_txt-"):
        return bases["tab_off"], bases["tab_on"]
    if name_1.startswith("cre_label_"):
        key = "cre_btn3" if w >= 140 else "cre_btn5"
        return bases[f"{key}_1"], bases[f"{key}_2"]
    if w >= 220:
        key = "sort_btn2"
    elif w >= 160:
        key = "sort_btn3"
    elif w >= 100 and h >= 58:
        key = "sort_btn5"
    elif w >= 86 and h >= 58:
        key = "sort_btn6"
    elif w >= 78:
        key = "sort_btn9"
    else:
        key = "sort_btn8"
    return bases[f"{key}_1"], bases[f"{key}_2"]


def build_sheet_19_twoline_on_buttons(
    group_a_records: list[dict],
    bases: dict[str, Image.Image],
) -> Path:
    out_path = SHEETS_DIR / "19_step5_twoline_fixed_on_buttons.png"
    f_h1 = B.load_ui_font(20, bold=True)
    f_h2 = B.load_ui_font(15, bold=True)
    f_bd = B.load_ui_font(12, bold=True)
    f_sm = B.load_ui_font(11, bold=False)
    f_cjk = R.load_cjk_font(12)

    width = 1860
    pad = 18
    top_box_h = 370
    cols = 2
    card_w = (width - pad * 2 - 16) // cols
    row_h = 92
    n_rows = (len(group_a_records) + cols - 1) // cols
    height = pad + 62 + top_box_h + 38 + n_rows * row_h + pad

    canvas = Image.new("RGBA", (width, height), (16, 19, 25, 255))
    draw = ImageDraw.Draw(canvas)
    draw.text((pad, pad), f"19. 2줄 라벨 {len(group_a_records)}종 — JP 높이(h)·중심(cy) 일치 + 118x52 가로 역보정 버튼 이식", font=f_h1, fill=(244, 247, 252))
    draw.text((pad, pad + 30), "Font #2 (Noto Sans KR ExtraBold 850) + JP alpha>60 박스 1:1 높이/중심 보정 + equipfav/takeout 118->166 역보정", font=f_sm, fill=(172, 184, 204))

    ty = pad + 60
    draw.rounded_rectangle((pad, ty, width - pad, ty + top_box_h), radius=8, fill=(22, 26, 34), outline=(70, 150, 230), width=2)
    draw.text((pad + 14, ty + 10), "[인게임 118x52 레이아웃 노드 역보정] unit_equip_button1.png (170x72) 중앙 118x52 이식 (JP | 수정 전 | 수정 후)", font=f_h2, fill=(150, 220, 255))

    eq_base = bases["equip_btn"]
    highlight_items = [r for r in group_a_records if r["name"] in ("middlebutton_label_equipfav.png", "middlebutton_label_takeout.png")]
    half_w = (width - pad * 2 - 42) // 2
    for idx, rec in enumerate(highlight_items):
        hx = pad + 14 + idx * (half_w + 14)
        hy = ty + 42
        draw.rounded_rectangle((hx, hy, hx + half_w, hy + top_box_h - 56), radius=6, fill=(28, 33, 42), outline=(56, 66, 84))
        draw.text((hx + 10, hy + 8), f"{rec['name']}  |  {rec['ko'].replace(chr(10), ' / ')}", font=f_bd, fill=(255, 226, 130))

        jp_118 = composite_centered(eq_base, rec["jp_im"].resize((118, 52), Image.Resampling.LANCZOS))
        bef_118 = composite_centered(eq_base, rec["before_im"].resize((118, 52), Image.Resampling.LANCZOS))
        aft_166 = rec["after_im"]
        aft_118_fg = aft_166.resize((118, 52), Image.Resampling.LANCZOS)
        aft_118 = composite_centered(eq_base, aft_118_fg)
        _, _, ah, acy = measure_jp_vertical_box(aft_118_fg, 60)
        _, _, bh, bcy = measure_jp_vertical_box(rec["before_im"].resize((118, 52), Image.Resampling.LANCZOS), 60)
        _, _, g = R.measure_ink_stats(aft_118_fg)

        draw.text((hx + 10, hy + 26), f"118x52 실제: 전 H={bh}(cy={bcy:.1f}) -> 후 H={ah}(cy={acy:.1f}, gap={g})", font=f_sm, fill=(165, 225, 175))
        sub_cols = [
            ("JP 118x52", jp_118, 1.0, (175, 205, 240)),
            ("수정 전 118x52", bef_118, 1.0, (255, 160, 160)),
            ("수정 후 원본(166x52)", aft_166, 1.0, (205, 220, 240)),
            ("수정 후 이식(1x)", aft_118, 1.0, (150, 240, 170)),
            ("수정 후 이식(1.6x)", aft_118, 1.6, (150, 240, 170)),
        ]
        sw = (half_w - 20) // 5
        for c_i, (lbl, im, sc, col) in enumerate(sub_cols):
            sx = hx + 10 + c_i * sw
            sy = hy + 52
            draw.text((sx, sy), lbl, font=f_sm, fill=col)
            B.paste_fit(canvas, im, (sx, sy + 18, sx + sw - 6, hy + top_box_h - 68), max_scale=sc)

    gy_title = ty + top_box_h + 12
    draw.text((pad, gy_title), f"Step 1·2·4·5 전체 2줄 라벨 {len(group_a_records)}종 (JP | 수정 전 | 수정 후 투명 | 수정 후 버튼 이식)", font=f_h2, fill=(140, 210, 255))
    gy = gy_title + 28

    for idx, rec in enumerate(group_a_records):
        c_idx = idx // n_rows
        r_idx = idx % n_rows
        bx = pad + c_idx * (card_w + 16)
        by = gy + r_idx * row_h
        draw.rectangle((bx, by, bx + card_w, by + row_h - 6), fill=(24, 28, 36), outline=(52, 60, 74))

        name = rec["name"]
        w, h = rec["after_im"].size
        _, _, jh, jcy = measure_jp_vertical_box(rec["jp_im"], 60)
        eval_im = rec["after_im"].resize((118, 52), Image.Resampling.LANCZOS) if rec["stretch"] else rec["after_im"]
        _, _, ah, acy = measure_jp_vertical_box(eval_im, 60)
        _, _, ag = R.measure_ink_stats(eval_im)

        base_im = pick_group_a_base(name, w, h, bases)
        comp_im = composite_centered(base_im, eval_im)

        draw.text((bx + 8, by + 6), f"#{idx+1:02d} [{rec['step']}] {name}", font=f_bd, fill=(238, 242, 248))
        draw.text((bx + 8, by + 24), f"{w}x{h} | JP H={jh}(cy={jcy:.1f}) -> 후 H={ah}(cy={acy:.1f}, g={ag})", font=f_sm, fill=(150, 215, 175))
        draw.text((bx + 8, by + 42), f"KO: {rec['ko'].replace(chr(10), ' / ')}", font=f_cjk, fill=(255, 224, 130))

        x_start = bx + 345
        box_w = (card_w - 355 - 18) // 4
        for i, (tag, im) in enumerate([("JP", rec["jp_im"]), ("전", rec["before_im"]), ("후", rec["after_im"]), ("이식", comp_im)]):
            x0 = x_start + i * (box_w + 6)
            B.paste_fit(canvas, im, (x0, by + 6, x0 + box_w, by + row_h - 14), max_scale=1.25)
            draw.text((x0 + 2, by + 6), tag, font=f_sm, fill=(210, 225, 245))

    canvas.convert("RGB").save(out_path, optimize=True)
    return out_path


def build_sheet_20_group_b(
    group_b_records: list[dict],
    bases: dict[str, Image.Image],
) -> list[Path]:
    pairs: dict[str, list[dict]] = {}
    for rec in group_b_records:
        pairs.setdefault(pair_key_for_group_b(rec["name"]), []).append(rec)

    pair_cards = [{"pair_key": pk, "rows": sorted(pairs[pk], key=lambda x: x["name"].lower())} for pk in sorted(pairs.keys(), key=str.lower)]

    f_h1 = B.load_ui_font(19, bold=True)
    f_sub = B.load_ui_font(12, bold=False)
    f_bd = B.load_ui_font(12, bold=True)
    f_sm = B.load_ui_font(11, bold=False)
    f_cjk = R.load_cjk_font(12)

    width = 1860
    pad = 16
    gutter_x = 14
    cols = 2
    card_w = (width - pad * 2 - gutter_x) // cols
    row_h = 88
    header_h = 74
    max_sheet_h = 3650
    max_rows_per_page = max(1, (max_sheet_h - header_h - pad) // row_h)
    per_page = max_rows_per_page * cols
    pages = [pair_cards[i:i + per_page] for i in range(0, len(pair_cards), per_page)]

    out_paths: list[Path] = []
    for p_idx, page_cards in enumerate(pages, 1):
        out_path = SHEETS_DIR / f"20_step6_sort_tab_cre_on_buttons_p{p_idx}.png"
        n_rows = (len(page_cards) + cols - 1) // cols
        height = header_h + n_rows * row_h + pad
        canvas = Image.new("RGBA", (width, height), (18, 21, 28, 255))
        draw = ImageDraw.Draw(canvas)

        draw.text((pad, 14), f"20. sort / tabNavi / cre 순수 라벨 {len(group_b_records)}종 버튼 이식 시트 ({p_idx}/{len(pages)})", font=f_h1, fill=(244, 247, 252))
        draw.text((pad, 42), "좌: JP 원본 | 중: 수정 후 비활성(_1/-off) 버튼 이식 | 우: 수정 후 활성(_2/-on) 버튼 이식 — JP 높이·중심(cy) 일치", font=f_sub, fill=(172, 184, 204))

        for idx, card in enumerate(page_cards):
            c_idx = idx // n_rows
            r_idx = idx % n_rows
            bx = pad + c_idx * (card_w + gutter_x)
            by = header_h + r_idx * row_h
            draw.rectangle((bx, by, bx + card_w, by + row_h - 6), fill=(25, 29, 37) if r_idx % 2 == 0 else (21, 25, 32), outline=(50, 58, 72))

            rows = card["rows"]
            r0 = rows[0]
            r1 = rows[1] if len(rows) > 1 else rows[0]
            w, h = r0["after_im"].size
            b1, b2 = pick_group_b_bases(r0["name"], w, h, bases)

            if r0["name"].startswith("tabNavi_txt-"):
                comp_off = make_tab_composite(b1, r0["after_im"])
                comp_on = make_tab_composite(b2, r1["after_im"])
            else:
                comp_off = composite_centered(b1, r0["after_im"])
                comp_on = composite_centered(b2, r1["after_im"])

            _, _, jh, jcy = measure_jp_vertical_box(r0["jp_im"], 60)
            _, _, ah, acy = measure_jp_vertical_box(r0["after_im"], 60)

            g_idx = (p_idx - 1) * per_page + idx + 1
            draw.text((bx + 8, by + 6), f"#{g_idx:03d} {card['pair_key']} ({len(rows)})", font=f_bd, fill=(238, 242, 248))
            tag = "★보존" if r0["name"] in PURE_STAR_NAMES else f"H {jh}->{ah} cy {jcy:.1f}->{acy:.1f}"
            draw.text((bx + 8, by + 23), f"{w}x{h} | {tag}", font=f_sm, fill=(150, 225, 165))
            draw.text((bx + 8, by + 40), f"JP: {R.truncate_text(r0['ja'], 22)}", font=f_cjk, fill=(165, 185, 210))
            draw.text((bx + 8, by + 57), f"KO: {R.truncate_text(r0['ko'].replace(chr(10), ' / '), 22)}", font=f_cjk, fill=(255, 226, 135))

            x_img = bx + 280
            box_w = (card_w - 290 - 12) // 3
            for i, (lbl, im) in enumerate([("JP", r0["jp_im"]), ("_1 이식", comp_off), ("_2 이식", comp_on)]):
                x0 = x_img + i * (box_w + 6)
                B.paste_fit(canvas, im, (x0, by + 5, x0 + box_w, by + row_h - 12), max_scale=1.2)
                draw.text((x0 + 2, by + 5), lbl, font=f_sm, fill=(200, 220, 245))

        canvas.convert("RGB").save(out_path, optimize=True)
        out_paths.append(out_path)
    return out_paths


def make_group_c_panel_composite(name: str, fg_im: Image.Image, bases: dict[str, Image.Image]) -> Image.Image:
    if name.startswith("unit_btn9_text_"):
        key = "sort_btn9_2" if is_group_b_active(name) else "sort_btn9_1"
        return composite_centered(bases[key], fg_im)
    if name.startswith("unit_equip_category_"):
        bg = Image.new("RGBA", (fg_im.width + 12, fg_im.height + 10), (14, 20, 34, 255))
        ImageDraw.Draw(bg).rectangle((0, 0, bg.width - 1, bg.height - 1), outline=(58, 78, 112))
        bg.alpha_composite(fg_im, (6, 5))
        return bg
    if name.startswith("unit_rating_") and "rating_bg" in bases:
        crop_h = max(fg_im.height + 10, 32)
        crop_w = max(fg_im.width + 16, 60)
        rbg = bases["rating_bg"]
        panel = rbg.crop((8, 8, min(rbg.width, 8 + crop_w), min(rbg.height, 8 + crop_h))).resize((crop_w, crop_h), Image.Resampling.BILINEAR)
        return composite_centered(panel, fg_im)
    bg = Image.new("RGBA", (fg_im.width + 16, max(fg_im.height + 10, 28)), (18, 28, 48, 255))
    ImageDraw.Draw(bg).rounded_rectangle((0, 0, bg.width - 1, bg.height - 1), radius=4, fill=(18, 28, 48, 255), outline=(60, 88, 130))
    return composite_centered(bg, fg_im)


def build_sheet_21_group_c(
    group_c_records: list[dict],
    bases: dict[str, Image.Image],
) -> list[Path]:
    f_h1 = B.load_ui_font(19, bold=True)
    f_sub = B.load_ui_font(12, bold=False)
    f_bd = B.load_ui_font(12, bold=True)
    f_sm = B.load_ui_font(11, bold=False)
    f_cjk = R.load_cjk_font(12)

    width = 1860
    pad = 16
    gutter_x = 14
    cols = 2
    card_w = (width - pad * 2 - gutter_x) // cols
    row_h = 84
    header_h = 74
    max_sheet_h = 3650
    max_rows_per_page = max(1, (max_sheet_h - header_h - pad) // row_h)
    per_page = max_rows_per_page * cols
    pages = [group_c_records[i:i + per_page] for i in range(0, len(group_c_records), per_page)]

    out_paths: list[Path] = []
    for p_idx, page_items in enumerate(pages, 1):
        out_path = SHEETS_DIR / f"21_step7_status_battle_pure_labels_p{p_idx}.png"
        n_rows = (len(page_items) + cols - 1) // cols
        height = header_h + n_rows * row_h + pad
        canvas = Image.new("RGBA", (width, height), (18, 21, 28, 255))
        draw = ImageDraw.Draw(canvas)

        draw.text((pad, 14), f"21. 능력치·내성·전투·장비슬롯 순수 라벨 {len(group_c_records)}종 ({p_idx}/{len(pages)})", font=f_h1, fill=(244, 247, 252))
        draw.text((pad, 42), "JP | 수정 전 | 수정 후(투명) | 수정 후(이식) — 모든 라벨 JP 높이·중심(cy) 일치", font=f_sub, fill=(172, 184, 204))

        for idx, rec in enumerate(page_items):
            c_idx = idx // n_rows
            r_idx = idx % n_rows
            bx = pad + c_idx * (card_w + gutter_x)
            by = header_h + r_idx * row_h
            draw.rectangle((bx, by, bx + card_w, by + row_h - 6), fill=(25, 29, 37) if r_idx % 2 == 0 else (21, 25, 32), outline=(50, 58, 72))

            g_idx = (p_idx - 1) * per_page + idx + 1
            w, h = rec["after_im"].size
            _, _, jh, jcy = measure_jp_vertical_box(rec["jp_im"], 60)
            _, _, ah, acy = measure_jp_vertical_box(rec["after_im"], 60)
            draw.text((bx + 8, by + 6), f"#{g_idx:03d} {R.truncate_text(rec['name'], 34)}", font=f_bd, fill=(238, 242, 248))
            draw.text((bx + 8, by + 23), f"{w}x{h} | H {jh}->{ah} cy {jcy:.1f}->{acy:.1f}", font=f_sm, fill=(150, 225, 165))
            draw.text((bx + 8, by + 39), f"JP: {R.truncate_text(rec['ja'], 22)}", font=f_cjk, fill=(165, 185, 210))
            draw.text((bx + 8, by + 56), f"KO: {R.truncate_text(rec['ko'].replace(chr(10), ' / '), 22)}", font=f_cjk, fill=(255, 226, 135))

            comp_im = make_group_c_panel_composite(rec["name"], rec["after_im"], bases)
            x_img = bx + 280
            box_w = (card_w - 290 - 18) // 4
            for i, (lbl, im) in enumerate([("JP", rec["jp_im"]), ("전", rec["before_im"]), ("후", rec["after_im"]), ("이식", comp_im)]):
                x0 = x_img + i * (box_w + 6)
                B.paste_fit(canvas, im, (x0, by + 5, x0 + box_w, by + row_h - 12), max_scale=1.35)
                draw.text((x0 + 2, by + 5), lbl, font=f_sm, fill=(200, 220, 245))

        canvas.convert("RGB").save(out_path, optimize=True)
        out_paths.append(out_path)
    return out_paths


# ---------------------------------------------------------------------------
# Alignment Audit Helper
# ---------------------------------------------------------------------------

def report_alignment_stats(tag: str, pairs: list[tuple[str, Image.Image, Image.Image]]) -> tuple[int, float, float]:
    """Print summary alignment stats (max |dh|, max |dcy|, outlier count) for a batch."""
    outliers = []
    max_dh = 0
    max_dcy = 0.0
    for name, jp_im, ko_im in pairs:
        _, _, jh, jcy = measure_jp_vertical_box(jp_im, 60)
        _, _, kh, kcy = measure_jp_vertical_box(ko_im, 60)
        dh = abs(kh - jh)
        dcy = abs(kcy - jcy)
        max_dh = max(max_dh, dh)
        max_dcy = max(max_dcy, dcy)
        if dh > 2 or dcy > 1.2:
            outliers.append((name, jh, kh, jcy, kcy))
    print(f"Alignment [{tag}] ({len(pairs)}): max|dh|={max_dh}, max|dcy|={max_dcy:.1f}, outliers(>2px h or >1.2px cy)={len(outliers)}")
    for n, jh, kh, jcy, kcy in outliers[:15]:
        print(f"  OUTLIER {n:44s} JP(h={jh},cy={jcy:.1f}) KO(h={kh},cy={kcy:.1f})")
    return len(outliers), float(max_dh), max_dcy


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------

def main() -> int:
    LABELS_DIR.mkdir(parents=True, exist_ok=True)
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    for glob_pat in ("19_step5_*.png", "20_step6_*.png", "21_step7_*.png"):
        for stale in SHEETS_DIR.glob(glob_pat):
            stale.unlink()

    catalog, cat_by_name, _, ocr_by_name, unit_rev = R.load_lookups()
    manifest_raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest = manifest_raw.get("entries", manifest_raw) if isinstance(manifest_raw, dict) else {}
    ocr_map = S1.load_ocr_map(S1.OCR_PATH)
    bases = find_button_bases()

    # Track updated images across Steps 1-4 + Group A + Group B + Group C
    all_rendered: dict[str, tuple[Image.Image, Image.Image, Image.Image, str]] = {}

    # 1. Render Group A (16 2-line button labels)
    group_a_records: list[dict] = []
    for step_tag, name, ko_text, stretch in TWO_LINE_SPECS:
        jp_im = R.resolve_jp_image(name, cat_by_name.get(name))
        assert jp_im is not None, f"Missing JP image for Group A {name}"
        before_im, _ = R.resolve_cur_image(name, cat_by_name.get(name))
        before_im = before_im or jp_im
        after_im = render_group_a_twoline(name, ko_text, jp_im, stretch)
        save_sprite_and_record(name, after_im, ko_text, manifest)
        all_rendered[name] = (jp_im, before_im, after_im, ko_text)
        group_a_records.append({
            "step": step_tag, "name": name, "ko": ko_text, "stretch": stretch,
            "jp_im": jp_im, "before_im": before_im, "after_im": after_im,
        })

    # 2. Render Steps 1-4 1-line button labels (295 items, regenerating Sheets 09-12)
    step1_entries = {
        e["name"]: e for e in catalog
        if e.get("source") in ("common.cpk", "resources.cpk")
        and e.get("name")
        and re.match(r"^(middlebutton_|middleButton_).*labe", e["name"], re.I)
        and (e.get("sub_origin") in S1.TARGET_SUB_ORIGINS or e["name"] == "middlebutton_label_return.png")
    }
    step2_entries = {
        e["name"]: e for e in catalog
        if e.get("source") in ("common.cpk", "resources.cpk")
        and e.get("sub_origin") in S23.TARGET_SUB_ORIGINS
        and S23.GROUP_A_RE.match(e["name"])
    }
    step3_entries = {
        e["name"]: e for e in catalog
        if e.get("source") in ("common.cpk", "resources.cpk")
        and e.get("sub_origin") in S23.TARGET_SUB_ORIGINS
        and not S23.GROUP_A_RE.match(e["name"])
        and ((e["name"].startswith("largebutton_label_") and e.get("h", 0) <= 64) or e["name"].startswith(S23.GROUP_B_PREFIXES))
    }

    s14_1line_pairs: list[tuple[str, Image.Image, Image.Image]] = []

    def _get_or_render_step1to4(name: str, ko_text: str, outlined: bool) -> tuple[Image.Image, Image.Image, Image.Image]:
        if name in all_rendered:
            jp_im, before_im, after_im, _ = all_rendered[name]
            return jp_im, before_im, after_im
        jp_im = R.resolve_jp_image(name, cat_by_name.get(name))
        assert jp_im is not None, f"Missing JP for Step1-4 {name}"
        before_im, _ = R.resolve_cur_image(name, cat_by_name.get(name))
        before_im = before_im or jp_im
        after_im = render_step1to4_single_line(name, ko_text, jp_im, outlined)
        save_sprite_and_record(name, after_im, ko_text, manifest)
        all_rendered[name] = (jp_im, before_im, after_im, ko_text)
        s14_1line_pairs.append((name, jp_im, after_im))
        return jp_im, before_im, after_im

    # Build Sheet 09 (Step 1)
    s1_records: list[dict] = []
    for name in sorted(step1_entries):
        entry = step1_entries[name]
        ko_text = TWO_LINE_MAP[name][1] if name in TWO_LINE_MAP else S23.lookup_ko(name, entry, S1.EXPLICIT_KO, manifest, ocr_map)
        jp_im, before_im, after_im = _get_or_render_step1to4(name, ko_text, outlined=False)
        _, _, jh, jcy = measure_jp_vertical_box(jp_im, 60)
        _, _, ah, _ = measure_jp_vertical_box(after_im, 60)
        b_im = bases["mid"] if after_im.width <= 96 else (bases["mid_long"] if after_im.width <= 174 else bases["mid_vlong"])
        s1_records.append({
            "name": name, "w": after_im.width, "h": after_im.height,
            "jp_ink_h": float(jh), "new_ink_h": float(ah), "cy": jcy,
            "ko_text": ko_text, "jp_im": jp_im, "cur_im": before_im, "new_im": after_im,
            "comp_im": composite_centered(b_im, after_im),
        })
    S1.build_contact_sheet(s1_records, {})

    # Build Sheet 10 (Step 2)
    s2_records: list[dict] = []
    for name in sorted(step2_entries):
        entry = step2_entries[name]
        ko_text = TWO_LINE_MAP[name][1] if name in TWO_LINE_MAP else S23.lookup_ko(name, entry, S23.EXPLICIT_KO_A, manifest, ocr_map)
        jp_im, before_im, after_im = _get_or_render_step1to4(name, ko_text, outlined=False)
        _, _, jh, jcy = measure_jp_vertical_box(jp_im, 60)
        _, _, ah, _ = measure_jp_vertical_box(after_im, 60)
        if name in ("middlebtn_label_release.png", "minibutton_label_repeatsetting.png") or after_im.height == 52:
            b_im = bases["mid"]
        elif after_im.width > 180:
            b_im = bases["mid_vlong"]
        elif after_im.width <= 96:
            b_im = bases["unit_mini"]
        else:
            b_im = bases["mini_long"]
        s2_records.append({
            "name": name, "w": after_im.width, "h": after_im.height,
            "jp_ink_h": float(jh), "new_ink_h": float(ah), "cy": jcy,
            "ko_text": ko_text, "extra": "2-line" if "\n" in ko_text else "",
            "jp_im": jp_im, "cur_im": before_im, "new_im": after_im,
            "comp_im": composite_centered(b_im, after_im),
        })
    S23.build_contact_sheet(
        s2_records, S23.SHEET_A_PATH,
        f"Step 2 (height/cy matched): minibutton white labels ({len(s2_records)} sprites)",
        "Columns: Metadata | JP 원본 | 수정 전 | 신규(JP 높이·중심 일치) | 버튼 베이스 이식",
        wide_mode=False,
    )

    # Build Sheet 11 (Step 3)
    s3_records: list[dict] = []
    for name in sorted(step3_entries):
        entry = step3_entries[name]
        ko_text = S23.lookup_ko(name, entry, S23.EXPLICIT_KO_B, manifest, ocr_map)
        jp_im, before_im, after_im = _get_or_render_step1to4(name, ko_text, outlined=True)
        _, _, jh, jcy = measure_jp_vertical_box(jp_im, 60)
        _, _, ah, _ = measure_jp_vertical_box(after_im, 60)
        if name.startswith("largebutton_label_"):
            b_im = bases["exlarge"] if after_im.width >= 280 else bases["large"]
        else:
            b_im = bases["unit_mini"] if after_im.width <= 96 else bases["mini_long"]
        s3_records.append({
            "name": name, "w": after_im.width, "h": after_im.height,
            "jp_ink_h": float(jh), "new_ink_h": float(ah), "cy": jcy,
            "ko_text": ko_text, "extra": "",
            "jp_im": jp_im, "cur_im": before_im, "new_im": after_im,
            "comp_im": composite_centered(b_im, after_im),
        })
    S23.build_contact_sheet(
        s3_records, S23.SHEET_B_PATH,
        f"Step 3 (height/cy matched): large & unit button labels ({len(s3_records)} sprites)",
        "Columns: Metadata | JP 원본 | 수정 전 | 신규(JP 높이·중심 일치) | 버튼 베이스 이식",
        wide_mode=True,
    )

    # Build Sheet 12 (Step 4)
    s4_items = (
        [("M", n, TWO_LINE_MAP[n][1] if n in TWO_LINE_MAP else t, False) for n, t in sorted(S4.GROUP_M.items())]
        + [("S", n, TWO_LINE_MAP[n][1] if n in TWO_LINE_MAP else t, False) for n, t in sorted(S4.GROUP_S.items())]
        + [("L", n, TWO_LINE_MAP[n][1] if n in TWO_LINE_MAP else t, True) for n, t in sorted(S4.GROUP_L.items())]
    )
    s4_records: list[dict] = []
    for grp, name, ko_text, outlined in s4_items:
        jp_im, before_im, after_im = _get_or_render_step1to4(name, ko_text, outlined=outlined)
        _, _, jh, jcy = measure_jp_vertical_box(jp_im, 60)
        _, _, ah, _ = measure_jp_vertical_box(after_im, 60)
        w = after_im.width
        if grp == "M":
            b_im = bases["mid"] if w <= 96 else (bases["mid_long"] if w <= 174 else bases["mid_vlong"])
        elif grp == "S":
            b_im = bases["mid_vlong"] if w > 180 else (bases["unit_mini"] if w <= 96 else bases["mini_long"])
        else:
            b_im = bases["exlarge"] if w <= 176 else bases["large"]
        s4_records.append({
            "name": name, "w": w, "h": after_im.height,
            "jp_ink_h": float(jh), "new_ink_h": float(ah), "cy": jcy,
            "ko_text": ko_text, "extra": f"{grp}-2line" if "\n" in ko_text else grp,
            "jp_im": jp_im, "cur_im": before_im, "new_im": after_im,
            "comp_im": composite_centered(b_im, after_im),
        })
    S23.build_contact_sheet(
        s4_records, S4.SHEET_PATH,
        f"Step 4 (height/cy matched): Official SD & Custom Button Labels ({len(s4_records)} sprites)",
        "Columns: Metadata | JP 원본 | 수정 전 | 신규(JP 높이·중심 일치) | 버튼 베이스 이식",
        wide_mode=True,
    )

    # 3. Render Group B (298 items: sort_label_ 266 + tabNavi_txt- 6 + cre_label_ 26)
    step1to4 = R.get_step1_to_4_names(catalog)
    rem_text = [
        r for r in catalog
        if r["name"] not in step1to4
        and r.get("status") != "NON_TEXT_OR_ORIG_EN"
        and r.get("sub_origin") not in SKIP_SUB
    ]
    gb_items = sorted(
        [r for r in rem_text if r["name"].startswith(("sort_label_", "tabNavi_txt-", "cre_label_"))],
        key=lambda x: x["name"].lower(),
    )
    pair_ref_jp: dict[str, Image.Image] = {}
    for r in gb_items:
        pk = pair_key_for_group_b(r["name"])
        if pk not in pair_ref_jp or not is_group_b_active(r["name"]):
            pair_ref_jp[pk] = R.resolve_jp_image(r["name"], r)

    group_b_records: list[dict] = []
    gb_pairs_for_stats: list[tuple[str, Image.Image, Image.Image]] = []
    for r in gb_items:
        name = r["name"]
        jp_im = R.resolve_jp_image(name, r)
        before_im, _ = R.resolve_cur_image(name, r)
        before_im = before_im or jp_im
        ja, ko_raw = R.resolve_texts(name, r, manifest, ocr_by_name, unit_rev)
        ko_text = GROUP_B_TEXT_OVERRIDES.get(name, ko_raw.replace(" / ", " "))
        assert ko_text and not ko_text.startswith("EN<-"), f"Missing KO text for {name}"
        ref_jp = pair_ref_jp[pair_key_for_group_b(name)]
        after_im = jp_im.copy() if name in PURE_STAR_NAMES else render_group_b_item(name, ko_text, jp_im, ref_jp)
        save_sprite_and_record(name, after_im, ko_text, manifest)
        group_b_records.append({
            "name": name, "ja": ja, "ko": ko_text,
            "jp_im": jp_im, "before_im": before_im, "after_im": after_im,
        })
        if name not in PURE_STAR_NAMES:
            # Measure active items against paired inactive ref_jp (core geometry reference)
            gb_pairs_for_stats.append((name, ref_jp, after_im))

    # 4. Render Group C (223 items: 15 unit_equip_category_ + 208 pure/partial-icon)
    c_status = sorted({
        *(n for n in ocr_by_name if n.startswith("unit_status_label_")),
        *(n for n in manifest if n.startswith("unit_status_label_")),
    })
    c_rating = sorted({
        *(r["name"] for r in rem_text if r["name"].startswith("unit_rating_")),
        *(n for n in ocr_by_name if n.startswith("unit_rating_")),
        *(n for n in manifest if n.startswith("unit_rating_")),
    })
    c_fellow = [f"fellow_status_label_{s}.png" for s in ("attack", "defense", "magic", "mind")]
    c_equip = sorted(UNIT_EQUIP_KOREAN.keys())
    c_names = sorted(
        set(c_status) | set(c_rating) | set(c_fellow) | set(c_equip) | set(GROUP_C_EXPLICIT_APURE) | {"battle_multipleparty_shift.png"},
        key=str.lower,
    )

    btn9_refs: dict[str, Image.Image] = {}
    for n in c_names:
        if n.startswith("unit_btn9_text_"):
            pk = pair_key_for_group_b(n)
            if pk not in btn9_refs or not is_group_b_active(n):
                btn9_refs[pk] = R.resolve_jp_image(n, cat_by_name.get(n))

    group_c_records: list[dict] = []
    gc_pairs_for_stats: list[tuple[str, Image.Image, Image.Image]] = []
    for name in c_names:
        cat_e = cat_by_name.get(name)
        jp_im = R.resolve_jp_image(name, cat_e)
        assert jp_im is not None, f"Missing JP image for Group C {name}"
        before_im, _ = R.resolve_cur_image(name, cat_e)
        before_im = before_im or jp_im
        ja, ko_raw = R.resolve_texts(name, cat_e, manifest, ocr_by_name, unit_rev)

        if name in UNIT_EQUIP_KOREAN:
            ko_text = UNIT_EQUIP_KOREAN[name]
            kind = "장비슬롯(아이콘보존)"
            after_im = render_unit_equip_category(name, ko_text, jp_im)
        else:
            ko_text = GROUP_C_TEXT_OVERRIDES.get(name, ko_raw.replace(" / ", " "))
            assert ko_text and not ko_text.startswith("EN<-"), f"Missing KO text for {name}: {ko_text!r}"
            kind = "일부아이콘보존" if name == "battle_multipleparty_shift.png" else "순수텍스트"
            ref = btn9_refs.get(pair_key_for_group_b(name)) if name.startswith("unit_btn9_text_") else jp_im
            after_im = render_group_c2_item(name, ko_text, jp_im, pair_ref=ref)
            gc_pairs_for_stats.append((name, ref or jp_im, after_im))

        save_sprite_and_record(name, after_im, ko_text, manifest)
        group_c_records.append({
            "name": name, "ja": ja, "ko": ko_text, "kind": kind,
            "jp_im": jp_im, "before_im": before_im, "after_im": after_im,
        })

    # Verify manifest SHA-256
    total_keys, mismatches = verify_all_manifest_hashes(manifest)
    assert not mismatches, f"Manifest SHA mismatches: {mismatches[:10]}"
    if isinstance(manifest_raw, dict) and "entries" in manifest_raw:
        manifest_raw["entries"] = manifest
        MANIFEST_PATH.write_text(json.dumps(manifest_raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Build sheets 19, 20, 21
    s19 = build_sheet_19_twoline_on_buttons(group_a_records, bases)
    s20_list = build_sheet_20_group_b(group_b_records, bases)
    s21_list = build_sheet_21_group_c(group_c_records, bases)

    # Alignment checks across all groups
    ga_pairs = [
        (
            r["name"],
            r["jp_im"],
            r["after_im"].resize((118, 52), Image.Resampling.LANCZOS) if r["stretch"] else r["after_im"],
        )
        for r in group_a_records
        if r["name"] != "middlebutton_label_takeout.png"
    ]
    o_a, _, _ = report_alignment_stats(f"Group A ({len(ga_pairs)})", ga_pairs)
    o_s14, _, _ = report_alignment_stats("Steps 1-4 1-line", s14_1line_pairs)
    o_b, _, _ = report_alignment_stats("Group B (290 non-star)", gb_pairs_for_stats)
    o_c, _, _ = report_alignment_stats("Group C (208 pure)", gc_pairs_for_stats)

    print(f"Manifest verified: {total_keys} keys, mismatches={len(mismatches)}, total_outliers={o_a + o_s14 + o_b + o_c}")
    for p in [S1.SHEET_PATH, S23.SHEET_A_PATH, S23.SHEET_B_PATH, S4.SHEET_PATH, s19, *s20_list, *s21_list]:
        im = Image.open(p)
        print(f"Sheet {p.name}: {im.size[0]}x{im.size[1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
