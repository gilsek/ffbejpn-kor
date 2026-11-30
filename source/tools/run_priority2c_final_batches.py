#!/usr/bin/env python3
"""Batch Priority 2-C pipeline: final 191 sprites in common.cpk & resources.cpk.

Breakdown of the 191 targets:
  - 19 Already clean & verified in translations/ui-ko/sprites/labels/
  - 6  Non-text / false-OCR or English-in-JP originals (restore untouched JP orig)
  - 98 Deterministic 4x vector / template synthesis (debuff icons, limitup/up arrow
       badges, largebutton_round_label_*, small overlays/campaign/status/party/wave,
       and 26 wide header/frame/logo panels)
  - 68 AI grid batches across 4 4x4 grids (p2c_grid_01..04 on 1536x1536) and 1 2x2
       large tutorial grid (p2c_grid_05_large on 1408x1024)

CLI:
  python -I -X utf8 tools/run_priority2c_final_batches.py --prepare
  python -I -X utf8 tools/run_priority2c_final_batches.py --slice
  python -I -X utf8 tools/run_priority2c_final_batches.py --sheet
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_remaining_sprite_sheets as R  # noqa: E402
import build_style_benchmark as B  # noqa: E402
import fix_custom_and_skipped_sprites as FC  # noqa: E402
import run_priority1_ai_batches as P1  # noqa: E402
import run_priority2_dicon_batches as P2  # noqa: E402
import run_priority2b_plates_batches as P2B  # noqa: E402

SHEETS_DIR = ROOT / "build/out/button_sprites/sheets"
P2C_GRIDS_DIR = SHEETS_DIR / "p2c_grids"
LABELS_DIR = P1.LABELS_DIR
MANIFEST_PATH = P1.MANIFEST_PATH
ARTIFACT_DIR = P1.ARTIFACT_DIR

CANVAS_W = P1.CANVAS_W
CANVAS_H = P1.CANVAS_H
BG_RGB = P1.BG_RGB
GRID_RGB = P1.GRID_RGB

# 1. 19 already clean & verified in labels/
KEEP_CLEAN_19: dict[str, str] = {
    "campaign_time_info.png": "남음",
    "eg_orbcost.png": "소비",
    "eg_orbcost_large.png": "소비",
    "eg_rareability_line.png": "레어 어빌리티",
    "eg_uniqueability_line.png": "유니크 어빌리티",
    "explore_bonus_value_1.png": "1.0배",
    "mogmeter_num.png": "x",
    "quest_raid_orbcost.png": "소비",
    "quest_raid_orbcost_large.png": "소비",
    "quest_text_rank_diamond.png": "다이아몬드",
    "quest_text_rank_gold.png": "골드",
    "quest_text_rank_platinum.png": "플래티넘",
    "quest_text_rank_silver.png": "실버",
    "unit_leaderskillbg.png": "리더 스킬",
    "unit_resistbg.png": "속성 내성 / 상태이상 내성",
    "unit_resistbg_s.png": "속성 내성 / 상태이상 내성",
    "unit_skillbg2.png": "슈퍼 리미트 버스트",
    "unit_skillbg_mini.png": "리미트 버스트",
    "unit_skillbg_mini2.png": "슈퍼 리미트 버스트",
}

# 2. 6 non-text / false-OCR / already-EN JP originals -> restore untouched JP
RESTORE_NON_TEXT_6: dict[str, str] = {
    "mypage_header_line.png": "(비텍스트 구분선)",
    "quest_plate_summon.png": "(비텍스트 장식 프레임)",
    "quest_raid_enemyhpbg2.png": "(비텍스트 HP 바 프레임)",
    "summon_lv_gauge.png": "(비텍스트 소환수 LV 게이지)",
    "unit_label_drop_bonus.png": "DROP BONUS!",
    "unit_moogle_explanation.png": "(비텍스트 모그리 일러스트)",
}

# 3. 98 local deterministic 4x vector / template synthesis items
DEBUFF_15: list[tuple[str, str]] = [
    ("battle_icon_debuff_attack_1.png", "공"),
    ("battle_icon_debuff_attack_2.png", "공"),
    ("battle_icon_debuff_attack_3.png", "공"),
    ("battle_icon_debuff_attack_4.png", "공"),
    ("battle_icon_debuff_defense_1.png", "방"),
    ("battle_icon_debuff_defense_3.png", "방"),
    ("battle_icon_debuff_defense_4.png", "방"),
    ("battle_icon_debuff_magic_1.png", "마"),
    ("battle_icon_debuff_magic_2.png", "마"),
    ("battle_icon_debuff_magic_3.png", "마"),
    ("battle_icon_debuff_magic_4.png", "마"),
    ("battle_icon_debuff_mind_1.png", "정"),
    ("battle_icon_debuff_mind_2.png", "정"),
    ("battle_icon_debuff_mind_3.png", "정"),
    ("battle_icon_debuff_mind_4.png", "정"),
]

# (name, ko, bot_rgb, arrow_cx)
LIMITUP_16: list[tuple[str, str, tuple[int, int, int], int]] = [
    ("unit_all_limitup.png", "ALL 한계돌파 상한 UP!!", (116, 206, 255), 198),
    ("unit_atk_limitup.png", "공격 한계돌파 상한 UP!!", (255, 128, 146), 198),
    ("unit_def_limitup.png", "방어 한계돌파 상한 UP!!", (116, 206, 255), 198),
    ("unit_hp_limitup.png", "HP 한계돌파 상한 UP!!", (255, 214, 96), 198),
    ("unit_mag_limitup.png", "마력 한계돌파 상한 UP!!", (206, 146, 255), 198),
    ("unit_mnd_limitup.png", "정신 한계돌파 상한 UP!!", (104, 232, 198), 198),
    ("unit_mp_limitup.png", "MP 한계돌파 상한 UP!!", (148, 236, 98), 198),
    ("unit_all_limitup_s.png", "ALL 상한 UP!!", (116, 206, 255), 100),
    ("unit_atk_limitup_s.png", "공격 상한 UP!!", (255, 128, 146), 100),
    ("unit_hp_limitup_s.png", "HP 상한 UP!!", (255, 214, 96), 100),
    ("unit_mag_limitup_s.png", "마력 상한 UP!!", (206, 146, 255), 100),
    ("unit_mnd_limitup_s.png", "정신 상한 UP!!", (104, 232, 198), 100),
    ("unit_atkup.png", "공격 UP!!", (255, 128, 146), 86),
    ("unit_defup.png", "방어 UP!!", (116, 206, 255), 86),
    ("unit_magup.png", "마력 UP!!", (206, 146, 255), 86),
    ("unit_mndup.png", "정신 UP!!", (104, 232, 198), 86),
]

LARGEBTN_ROUND_14: dict[str, tuple[str, int]] = {
    "largebutton_round_label_ability_evo.png": ("어빌리티 강화", 99),
    "largebutton_round_label_beast.png": ("환수 강화", 98),
    "largebutton_round_label_bundlesynthetic.png": ("일괄 합성", 97),
    "largebutton_round_label_buy_key.png": ("마법의 열쇠 구매", 99),
    "largebutton_round_label_evo.png": ("유닛 각성", 98),
    "largebutton_round_label_fragmentshop.png": ("조각 상점", 95),
    "largebutton_round_label_gilshop.png": ("길 상점", 93),
    "largebutton_round_label_item_exchange.png": ("아이템 교환", 94),
    "largebutton_round_label_list.png": ("목록", 93),
    "largebutton_round_label_powerup.png": ("유닛 강화", 98),
    "largebutton_round_label_recov_stamina.png": ("체력 회복", 99),
    "largebutton_round_label_sale.png": ("매각", 101),
    "largebutton_round_label_unit_conversion.png": ("코인 변환", 94),
    "largebutton_round_label_warehouse.png": ("보관함", 102),
}

SMALL_27_NAMES: list[str] = [
    "common_label_shifton.png",
    "explore_bonus_value_2.png",
    "footer_gacha_ad.png",
    "quest_ranking_num_white.png",
    "quest_ranking_num_yellow.png",
    "unit_awakening_unique.png",
    "unit_campaign_gilhalf_awaking.png",
    "unit_campaign_success.png",
    "unit_campaign_success_confirm.png",
    "unit_campaign_success_confirm_mini.png",
    "unit_campaign_success_mini.png",
    "unit_ex_completion.png",
    "unit_ex_possible.png",
    "unit_plusrecipe.png",
    "unit_status_completion.png",
    "unit_status_materialshortage.png",
    "unit_status_possible.png",
    "unit_party_arena.png",
    "unit_party_arena_atk.png",
    "unit_party_arena_def.png",
    "unit_party_colosseum.png",
    "unit_party_helper.png",
    "unit_vc_category_uniqueability.png",
    "unit_wave1_party.png",
    "unit_wave2_party.png",
    "unit_wave3_party.png",
    "unit_wave_party.png",
]

WIDE_26_NAMES: list[str] = [
    "ffbe_logo_8th.png",
    "ffbe_logo_9th.png",
    "ffbe_logo_9th_2.png",
    "dic_summon_info.png",
    "dic_unit_info.png",
    "eg_abilitybg.png",
    "eg_frame_big.png",
    "eg_frame_small.png",
    "eg_growable_frame.png",
    "eg_nextfloor_frame.png",
    "eg_search_long_g_bg3.png",
    "explore_start_comment.png",
    "gacha_movieframe_top.png",
    "libra_registbg.png",
    "mypage_header2.png",
    "quest_missionplate_achieving.png",
    "rb_attendancerule_frame_top.png",
    "rb_reward_frame_top.png",
    "rb_specialrule_frame_top.png",
    "rb_unitbonusrule_frame_top.png",
    "sq_purpose_cap.png",
    "sq_reward_cap.png",
    "summoning_bg.png",
    "unit_evodetail_bg.png",
    "unit_exawakeningbg.png",
    "unit_infoup_bg.png",
]

LOCAL_SYNTH_98: list[str] = (
    [n for n, _ in DEBUFF_15]
    + [n for n, _, _, _ in LIMITUP_16]
    + sorted(LARGEBTN_ROUND_14.keys())
    + SMALL_27_NAMES
    + WIDE_26_NAMES
)

# 4. 68 AI grid targets across 5 grids
P2C_KO: dict[str, str] = {
    "party_load_icon1.png": "불러오기",
    "party_load_icon2.png": "불러오기",
    "paste_party_icon2.png": "파티 붙여넣기",
    "lapis_icon2.png": "라피스",
    "fieldback_icon1.png": "필드로 돌아가기",
    "fieldback_icon2.png": "필드로 돌아가기",
    "mypage_icon_wiki1.png": "공략 wiki",
    "mypage_icon_wiki2.png": "공략 wiki",
    "mypage_icon_wikibeginner1.png": "초보자 wiki",
    "mypage_icon_wikibeginner2.png": "초보자 wiki",
    "mypage_icon_wikireturn1.png": "복귀 wiki",
    "mypage_icon_wikireturn2.png": "복귀 wiki",
    "mypage_icon_sino_eg1.png": "SINoALICE\n콜라보 개최 중",
    "mypage_icon_sino_eg2.png": "SINoALICE\n콜라보 개최 중",
    "mypage_icon_ultimania1.png": "얼티매니아",
    "mypage_icon_ultimania2.png": "얼티매니아",
    "mypage_icon_ultimania3.png": "얼티매니아",
    "mypage_icon_ultimania4.png": "얼티매니아",
    "mypage_colosseum4.png": "PVP\n아레나",
    "mypage_colosseum5.png": "PVP\n아레나",
    "mypage_colosseum6.png": "PVP\n아레나",
    "mypage_darkvisions1.png": "랭킹전\n다크 비전즈",
    "mypage_darkvisions2.png": "랭킹전\n다크 비전즈",
    "mypage_darkvisions3.png": "랭킹전\n다크 비전즈",
    "mypage_icon_eg3.png": "무구 강화",
    "mypage_icon_eg4.png": "무구 강화",
    "mypage_icon_eg5.png": "무구 강화",
    "mypage_world3.png": "스토리\n월드",
    "mypage_world4.png": "스토리\n월드",
    "home_spdungeon3.png": "이벤트\n차원의 틈새",
    "home_spdungeon4.png": "이벤트\n차원의 틈새",
    "home_spdungeon5.png": "이벤트\n차원의 틈새",
    "home_spdungeon2.png": "차원의 틈새",
    "mypage_world1.png": "월드",
    "homeBanner_01_blank.png": "아레나",
    "homeBanner_03_blank.png": "차원의 틈새",
    "homeBanner_04_blank.png": "무기 강화",
    "rb_board_gridinfo_acquired.png": "획득 완료",
    "sumboard_gridinfo_learned.png": "습득 완료",
    "unit_awakening_frame.png": "선택",
    "unit_awakening_frame_cursor.png": "선택",
    "unit_awakening_frame_off.png": "선택",
    "friend_support_functionalrestriction.png": "기능 제한 중\n설정 불가",
    # Visually verified on p2c_inspect_g3g4_all.png (#031): JP text is クエストエリア効果
    "battle_areaeffect_list_headline_2.png": "퀘스트 에어리어 효과",
    "battle_baloon_count.png": "카운트 중",
    "unit_tower_editing.png": "편집 중",
    "spd_bn_lock_lapis.png": "100으로 개방 가능",
    "world_title.png": "월드를 선택해 주세요",
    "eg_probabilityup_banner.png": "특정 어빌리티\n획득 확률",
    "explore_bonus_title.png": "트러스트 획득 보너스",
    "explore_bonus_valuebg.png": "트러스트\n획득치",
    "expt_bg2_top.png": "EXVIUS 포인트",
    "lgb_title.png": "연속 로그인 보너스",
    "lgb_title_sp.png": "스페셜 로그인 보너스",
    "lgb_title_total.png": "누적 로그인 보너스",
    "gacha_select_title.png": "유닛 셀렉트",
    "mission_clearwindow_top.png": "그랜드 미션 클리어!",
    "eg_chooseability_bg_top.png": "어빌리티 선택",
    "friendlv_bg_top.png": "친구 Lv",
    "friendlv_resultbg.png": "친구 Lv 효과",
    "lgb_total_bg.png": "누적 로그인 보너스",
    "lgb_total_window_top.png": "누적 로그인 보너스",
    "shop_bonus_balloon_ticket1.png": "상세",
    "shop_bonus_balloon_ticket2.png": "상세",
    "unit_awakening_rarity7.png": "휘원에 대하여",
    "unit_window_awakeningmaterials.png": "유닛 각성 소재",
    "unit_window_awakeningmaterials_ability.png": "어빌리티 각성 소재",
    "unit_window_powerupmaterials_braveability.png": "어빌리티 강화 소재",
}

# Sub-region crop boxes (x0, y0, x1, y1) inside full JP sprite -> paste back after extraction
CROP_RECTS: dict[str, tuple[int, int, int, int]] = {
    "unit_tower_editing.png": (0, 0, 210, 40),
    "spd_bn_lock_lapis.png": (16, 160, 304, 232),
    "unit_awakening_frame.png": (40, 128, 118, 162),
    "unit_awakening_frame_cursor.png": (40, 128, 118, 162),
    "unit_awakening_frame_off.png": (40, 128, 118, 162),
    "eg_probabilityup_banner.png": (0, 0, 255, 128),
    "explore_bonus_valuebg.png": (16, 12, 248, 138),
    "expt_bg2_top.png": (110, 38, 530, 118),
    "gacha_select_title.png": (90, 0, 530, 66),
    "eg_chooseability_bg_top.png": (150, 0, 490, 68),
    "friendlv_bg_top.png": (110, 22, 530, 92),
    "friendlv_resultbg.png": (130, 0, 510, 66),
    "lgb_total_bg.png": (60, 10, 572, 72),
    "lgb_total_window_top.png": (24, 8, 618, 88),
    "shop_bonus_balloon_ticket1.png": (432, 8, 584, 52),
    "shop_bonus_balloon_ticket2.png": (432, 8, 584, 52),
}

# (sheet_id, cols, rows, canvas_w, canvas_h, items)
P2C_SHEET_SPECS: list[tuple[str, int, int, int, int, list[str]]] = [
    ("p2c_grid_01", 4, 4, 1536, 1536, [
        "party_load_icon1.png", "party_load_icon2.png",
        "paste_party_icon2.png", "lapis_icon2.png",
        "fieldback_icon1.png", "fieldback_icon2.png",
        "mypage_icon_wiki1.png", "mypage_icon_wiki2.png",
        "mypage_icon_wikibeginner1.png", "mypage_icon_wikibeginner2.png",
        "mypage_icon_wikireturn1.png", "mypage_icon_wikireturn2.png",
        "mypage_icon_sino_eg1.png", "mypage_icon_sino_eg2.png",
        "mypage_icon_ultimania1.png", "mypage_icon_ultimania2.png",
    ]),
    ("p2c_grid_02", 4, 4, 1536, 1536, [
        "mypage_icon_ultimania3.png", "mypage_icon_ultimania4.png",
        "mypage_colosseum4.png", "mypage_colosseum5.png",
        "mypage_colosseum6.png", "mypage_darkvisions1.png",
        "mypage_darkvisions2.png", "mypage_darkvisions3.png",
        "mypage_icon_eg3.png", "mypage_icon_eg4.png",
        "mypage_icon_eg5.png", "mypage_world3.png",
        "mypage_world4.png", "home_spdungeon3.png",
        "home_spdungeon4.png", "home_spdungeon5.png",
    ]),
    ("p2c_grid_03", 4, 4, 1536, 1536, [
        "home_spdungeon2.png", "mypage_world1.png",
        "homeBanner_01_blank.png", "homeBanner_03_blank.png",
        "homeBanner_04_blank.png", "rb_board_gridinfo_acquired.png",
        "sumboard_gridinfo_learned.png", "unit_awakening_frame.png",
        "unit_awakening_frame_cursor.png", "unit_awakening_frame_off.png",
        "friend_support_functionalrestriction.png", "battle_areaeffect_list_headline_2.png",
        "battle_baloon_count.png", "unit_tower_editing.png",
        "spd_bn_lock_lapis.png", "world_title.png",
    ]),
    ("p2c_grid_04", 4, 4, 1536, 1536, [
        "eg_probabilityup_banner.png", "explore_bonus_title.png",
        "explore_bonus_valuebg.png", "expt_bg2_top.png",
        "lgb_title.png", "lgb_title_sp.png",
        "lgb_title_total.png", "gacha_select_title.png",
        "mission_clearwindow_top.png", "eg_chooseability_bg_top.png",
        "friendlv_bg_top.png", "friendlv_resultbg.png",
        "lgb_total_bg.png", "lgb_total_window_top.png",
        "shop_bonus_balloon_ticket1.png", "shop_bonus_balloon_ticket2.png",
    ]),
    ("p2c_grid_05_large", 2, 2, 1408, 1024, [
        "unit_awakening_rarity7.png",
        "unit_window_awakeningmaterials.png",
        "unit_window_awakeningmaterials_ability.png",
        "unit_window_powerupmaterials_braveability.png",
    ]),
]

P2C_ICON_CAPTION = {
    "party_load_icon1.png", "party_load_icon2.png",
    "paste_party_icon2.png", "lapis_icon2.png",
    "fieldback_icon1.png", "fieldback_icon2.png",
    "mypage_icon_wiki1.png", "mypage_icon_wiki2.png",
    "mypage_icon_wikibeginner1.png", "mypage_icon_wikibeginner2.png",
    "mypage_icon_wikireturn1.png", "mypage_icon_wikireturn2.png",
    "mypage_icon_sino_eg1.png", "mypage_icon_sino_eg2.png",
    "mypage_icon_ultimania1.png", "mypage_icon_ultimania2.png",
    "mypage_icon_ultimania3.png", "mypage_icon_ultimania4.png",
}

P2C_PLATE_FULL = {
    "home_spdungeon2.png",
    "mypage_world1.png", "homeBanner_01_blank.png", "homeBanner_03_blank.png", "homeBanner_04_blank.png",
    "mypage_colosseum4.png", "mypage_colosseum5.png", "mypage_colosseum6.png",
    "mypage_darkvisions1.png", "mypage_darkvisions2.png", "mypage_darkvisions3.png",
    "mypage_icon_eg3.png", "mypage_icon_eg4.png", "mypage_icon_eg5.png",
    "mypage_world3.png", "mypage_world4.png",
    "home_spdungeon3.png", "home_spdungeon4.png", "home_spdungeon5.png",
    "rb_board_gridinfo_acquired.png", "sumboard_gridinfo_learned.png",
    "friend_support_functionalrestriction.png",
    "battle_areaeffect_list_headline_2.png", "battle_baloon_count.png",
    "explore_bonus_title.png", "lgb_title.png", "lgb_title_sp.png",
    "lgb_title_total.png", "mission_clearwindow_top.png",
    "unit_awakening_rarity7.png", "unit_window_awakeningmaterials.png",
    "unit_window_awakeningmaterials_ability.png", "unit_window_powerupmaterials_braveability.png",
}

P2C_SEMI_PLATES = {
    "unit_tower_editing.png",
    "friendlv_bg_top.png",
    "lgb_total_window_top.png",
    "world_title.png",
    "battle_areaeffect_list_headline_2.png",
    "rb_board_gridinfo_acquired.png",
    "sumboard_gridinfo_learned.png",
}


def _verify_plan_coverage() -> list[str]:
    keep_s = set(KEEP_CLEAN_19)
    rest_s = set(RESTORE_NON_TEXT_6)
    loc_s = set(LOCAL_SYNTH_98)
    ai_list = [fn for *_, items in P2C_SHEET_SPECS for fn in items]
    ai_s = set(ai_list)
    assert len(keep_s) == 19
    assert len(rest_s) == 6
    assert len(loc_s) == 98 and len(LOCAL_SYNTH_98) == 98
    assert len(ai_s) == 68 and len(ai_list) == 68
    all_items = keep_s | rest_s | loc_s | ai_s
    assert len(all_items) == 191, f"Overlap found: {len(all_items)}"
    return sorted(all_items)


# ---------------------------------------------------------------------------
# Local Synthesis Helpers
# ---------------------------------------------------------------------------

def _render_vector_text_boxed(
    text: str,
    box_w: int,
    box_h: int,
    *,
    font_px: float,
    top_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    stroke_rgb: tuple[int, int, int] = (10, 10, 14),
    stroke_px: float = 1.8,
    weight: int = 850,
    tracking_px: float = -0.5,
    max_width_ratio: float = 0.94,
    y_center_ratio: float = 0.50,
    line_gap_px: float = 1.5,
    shadow_alpha: float = 0.65,
) -> Image.Image:
    if stroke_px <= 0.0:
        fill_m, _, _ = B.render_text_mask_hr(
            text,
            box_w,
            box_h,
            font_px=font_px,
            weight=weight,
            tracking_px=tracking_px,
            max_width_ratio=max_width_ratio,
            y_center_ratio=y_center_ratio,
            stroke_px=0.0,
            line_gap_px=line_gap_px,
        )
        return B.make_vertical_gradient(box_w, box_h, top_rgb, bot_rgb, fill_m)
    return P2B._render_vector_text(
        text,
        box_w,
        box_h,
        font_px=font_px,
        top_rgb=top_rgb,
        bot_rgb=bot_rgb,
        stroke_rgb=stroke_rgb,
        stroke_px=stroke_px,
        weight=weight,
        tracking_px=tracking_px,
        max_width_ratio=max_width_ratio,
        y_center_ratio=y_center_ratio,
        line_gap_px=line_gap_px,
        shadow_alpha=shadow_alpha,
    )


def _render_debuff_icon(jp: Image.Image, ko_char: str) -> Image.Image:
    """Erase JP kanji inside the 36x36 debuff shield using dynamic interior sampling."""
    arr = np.array(jp.convert("RGBA"))
    zone = np.zeros((36, 36), dtype=bool)
    zone[6:29, 3:21] = True
    # Sample clean dark shield interior RGB inside zone so each variant keeps its tint
    interior = arr[zone & (arr[:, :, 3] > 200) & (arr[:, :, :3].max(axis=2) < 145)]
    if len(interior):
        fill_rgb = tuple(int(v) for v in np.median(interior[:, :3], axis=0))
    else:
        fill_rgb = (68, 36, 12)
    bright = (arr[:, :, :3].max(axis=2) > 155) & (arr[:, :, 3] > 140)
    erase = cv2.dilate((bright & zone).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    arr[erase & zone] = np.array([*fill_rgb, 255], dtype=np.uint8)
    out = Image.fromarray(arr, "RGBA")
    st_rgb = tuple(max(0, c // 2) for c in fill_rgb)
    txt = _render_vector_text_boxed(
        ko_char,
        18,
        24,
        font_px=15.0,
        top_rgb=(255, 255, 255),
        bot_rgb=(242, 246, 250),
        stroke_rgb=st_rgb,
        stroke_px=1.5,
        weight=880,
        max_width_ratio=0.90,
        shadow_alpha=0.45,
    )
    out.alpha_composite(txt, (3, 6))
    return out


def _render_arrow_badge(w: int, h: int, ko: str, bot_rgb: tuple[int, int, int], arrow_cx: int) -> Image.Image:
    """Draw 4x vector glowing green upward arrow + 1-line outlined gradient Korean text."""
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    s_arrow = Image.new("RGBA", (w * 4, h * 4), (0, 0, 0, 0))
    ad = ImageDraw.Draw(s_arrow)
    cx = arrow_cx * 4
    cy_top = (3 if h <= 40 else 4) * 4
    cy_bot = (h - (3 if h <= 40 else 4)) * 4
    head_w = 50 if h <= 40 else 56
    head_h = 52 if h <= 40 else 60
    shaft_w = 22 if h <= 40 else 26
    poly = [
        (cx, cy_top),
        (cx + head_w, cy_top + head_h),
        (cx + shaft_w, cy_top + head_h),
        (cx + shaft_w, cy_bot),
        (cx - shaft_w, cy_bot),
        (cx - shaft_w, cy_top + head_h),
        (cx - head_w, cy_top + head_h),
    ]
    ad.polygon(poly, fill=(46, 204, 64, 215), outline=(18, 92, 24, 225))
    out.alpha_composite(s_arrow.resize((w, h), Image.Resampling.LANCZOS), (0, 0))
    fpx = 18.0 if w >= 200 else 19.0
    txt = _render_vector_text_boxed(
        ko,
        w,
        h,
        font_px=fpx,
        top_rgb=(255, 255, 255),
        bot_rgb=bot_rgb,
        stroke_rgb=(8, 14, 18),
        stroke_px=2.0,
        weight=880,
        tracking_px=-0.8,
        max_width_ratio=0.95,
        y_center_ratio=0.50,
        shadow_alpha=0.75,
    )
    out.alpha_composite(txt, (0, 0))
    return out


def _find_left_icon_cut_x(jp_arr: np.ndarray, lo: int, hi: int, fallback: int) -> int:
    col_opaq = (jp_arr[:, :, 3] > 20).sum(axis=0)
    sub = col_opaq[lo:hi]
    if not len(sub):
        return fallback
    best_x = lo + int(np.argmin(sub))
    return best_x if int(sub.min()) <= 6 else fallback


def _synthesize_local_98(cat_by_name: dict, manifest: dict, ocr_by_name: dict, unit_rev: dict) -> None:
    count = 0

    def _pin(fn: str, im: Image.Image, ko: str, origin: str) -> None:
        nonlocal count
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        assert im.size == jp.size, f"{fn} size {im.size} != {jp.size}"
        dst = LABELS_DIR / fn
        im.save(dst)
        P1.update_manifest_file(manifest, fn, dst, ko, origin)
        count += 1

    # A. 15 debuff icons (36x36)
    for fn, ko_char in DEBUFF_15:
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        _pin(fn, _render_debuff_icon(jp, ko_char), ko_char, "p2c_debuff_icon_vector")

    # B. 16 limitup / up arrow badges
    for fn, ko, bot_rgb, arrow_cx in LIMITUP_16:
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        _pin(fn, _render_arrow_badge(jp.width, jp.height, ko, bot_rgb, arrow_cx), ko, "p2c_arrow_badge_vector")

    # C. 14 largebutton_round_label_* (145x142): preserve upper round icon, clean bottom caption
    for fn, (ko, split_y) in LARGEBTN_ROUND_14.items():
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        arr = np.array(jp)
        arr[split_y:, :, :] = 0
        out = Image.fromarray(arr, "RGBA")
        txt = _render_vector_text_boxed(
            ko,
            jp.width,
            38,
            font_px=15.0 if len(ko) <= 7 else 13.8,
            top_rgb=(255, 255, 255),
            bot_rgb=(236, 242, 255),
            stroke_rgb=(10, 22, 56),
            stroke_px=1.6,
            weight=860,
            tracking_px=-0.5,
            max_width_ratio=0.92,
            y_center_ratio=0.48,
            shadow_alpha=0.70,
        )
        out.alpha_composite(txt, (0, 99))
        _pin(fn, out, ko, "p2c_round_btn_vector")

    # D. 27 Small pure / icon-left / pill labels
    # D1. common_label_shifton.png (bright cyan)
    jp = R.resolve_jp_image("common_label_shifton.png").convert("RGBA")
    _pin("common_label_shifton.png", _render_vector_text_boxed(
        "시프트 후", jp.width, jp.height,
        font_px=14.0, top_rgb=(196, 248, 255), bot_rgb=(104, 214, 255),
        stroke_rgb=(8, 22, 46), stroke_px=1.1, weight=880, max_width_ratio=0.92,
    ), "시프트 후", "p2c_pure_vector")

    # D2. explore_bonus_value_2.png (190x84): keep '1.5' (x < 122), add golden-orange '배'
    jp = R.resolve_jp_image("explore_bonus_value_2.png").convert("RGBA")
    arr = np.array(jp)
    arr[:, 122:, :] = 0
    out_ev2 = Image.fromarray(arr, "RGBA")
    bae = _render_vector_text_boxed(
        "배", 62, 68,
        font_px=42.0, top_rgb=(255, 232, 112), bot_rgb=(244, 146, 16),
        stroke_rgb=(36, 14, 0), stroke_px=2.4, weight=880, max_width_ratio=0.90,
        y_center_ratio=0.52, shadow_alpha=0.75,
    )
    out_ev2.alpha_composite(bae, (118, 12))
    _pin("explore_bonus_value_2.png", out_ev2, "1.5배", "p2c_bonus_vector")

    # D3. footer_gacha_ad.png (100x24): keep left play icon (x < 22)
    jp = R.resolve_jp_image("footer_gacha_ad.png").convert("RGBA")
    arr = np.array(jp)
    arr[:, 22:, :] = 0
    out_fg = Image.fromarray(arr, "RGBA")
    out_fg.alpha_composite(_render_vector_text_boxed(
        "소환 가능!", 78, 24,
        font_px=14.0, top_rgb=(245, 252, 255), bot_rgb=(210, 234, 255),
        stroke_rgb=(6, 25, 94), stroke_px=2.1, weight=860, max_width_ratio=0.94,
    ), (21, 0))
    _pin("footer_gacha_ad.png", out_fg, "소환 가능!", "p2c_strip_vector")

    # D4. quest_ranking_num_white / yellow (32x32)
    _pin("quest_ranking_num_white.png", _render_vector_text_boxed(
        "위", 32, 32,
        font_px=21.0, top_rgb=(255, 255, 255), bot_rgb=(230, 235, 242),
        stroke_rgb=(10, 12, 16), stroke_px=1.8, weight=860, max_width_ratio=0.84,
    ), "위", "p2c_pure_vector")
    _pin("quest_ranking_num_yellow.png", _render_vector_text_boxed(
        "위", 32, 32,
        font_px=21.0, top_rgb=(255, 232, 120), bot_rgb=(238, 166, 24),
        stroke_rgb=(22, 10, 0), stroke_px=1.8, weight=860, max_width_ratio=0.84,
    ), "위", "p2c_pure_vector")

    # D5. unit_awakening_unique.png (80x44)
    _pin("unit_awakening_unique.png", _render_vector_text_boxed(
        "고유", 80, 44,
        font_px=20.0, top_rgb=(255, 255, 255), bot_rgb=(230, 236, 244),
        stroke_rgb=(10, 12, 16), stroke_px=1.8, weight=860, max_width_ratio=0.88,
    ), "고유", "p2c_pure_vector")

    # D6. 5 unit_campaign_*.png (gold gradient)
    for fn, ko, fpx in [
        ("unit_campaign_gilhalf_awaking.png", "각성 시 길 반액 중!", 17.0),
        ("unit_campaign_success.png", "대성공 확률 UP 중!", 17.0),
        ("unit_campaign_success_confirm.png", "대성공 이상 확정 중!", 16.5),
        ("unit_campaign_success_confirm_mini.png", "대성공 확정 중!", 15.5),
        ("unit_campaign_success_mini.png", "대성공 UP 중!", 16.0),
    ]:
        jp = R.resolve_jp_image(fn).convert("RGBA")
        _pin(fn, _render_vector_text_boxed(
            ko, jp.width, jp.height,
            font_px=fpx, top_rgb=(255, 238, 128), bot_rgb=(252, 160, 18),
            stroke_rgb=(24, 10, 0), stroke_px=2.0, weight=880, max_width_ratio=0.94,
            shadow_alpha=0.80,
        ), ko, "p2c_campaign_vector")

    # D7. 6 status / plusrecipe keeping JP left symbol
    status_6 = [
        ("unit_ex_completion.png", "강화 완료", (128, 224, 255), (68, 178, 245), (6, 18, 34), 20, 29, 22),
        ("unit_ex_possible.png", "강화 가능!", (255, 206, 92), (244, 134, 24), (24, 10, 0), 20, 29, 22),
        ("unit_plusrecipe.png", "+레시피 습득", (245, 248, 252), (210, 220, 232), (10, 14, 22), 24, 34, 26),
        ("unit_status_completion.png", "각성 완료", (128, 224, 255), (68, 178, 245), (6, 18, 34), 20, 29, 22),
        ("unit_status_materialshortage.png", "재료 부족", (255, 136, 136), (228, 56, 56), (26, 4, 4), 20, 29, 22),
        ("unit_status_possible.png", "각성 가능!", (255, 206, 92), (244, 134, 24), (24, 10, 0), 20, 29, 22),
    ]
    for fn, ko, t_rgb, b_rgb, s_rgb, lo, hi, fb in status_6:
        jp = R.resolve_jp_image(fn).convert("RGBA")
        arr = np.array(jp)
        cx = _find_left_icon_cut_x(arr, lo, hi, fb)
        label_txt = ko.lstrip("+") if fn == "unit_plusrecipe.png" else ko
        arr[:, cx:, :] = 0
        out_st = Image.fromarray(arr, "RGBA")
        txt = _render_vector_text_boxed(
            label_txt, jp.width - cx - 2, jp.height,
            font_px=15.5, top_rgb=t_rgb, bot_rgb=b_rgb, stroke_rgb=s_rgb,
            stroke_px=1.6, weight=860, max_width_ratio=0.95, y_center_ratio=0.50,
        )
        out_st.alpha_composite(txt, (cx, 0))
        _pin(fn, out_st, ko, "p2c_status_icon_vector")

    # D8. 5 unit_party_*.png (96x25): keep metallic side brackets, inpaint colored inner bar
    for fn, ko in [
        ("unit_party_arena.png", "아레나"),
        ("unit_party_arena_atk.png", "아레나 공격"),
        ("unit_party_arena_def.png", "아레나 방어"),
        ("unit_party_colosseum.png", "콜로세움"),
        ("unit_party_helper.png", "동행자"),
    ]:
        jp = R.resolve_jp_image(fn).convert("RGBA")
        arr = P2B._inpaint_inner_box(np.array(jp), 11, 2, 85, 23, [10, 11, 84, 85])
        out_p = Image.fromarray(arr, "RGBA")
        out_p.alpha_composite(_render_vector_text_boxed(
            ko, 74, 25,
            font_px=13.0 if len(ko) <= 4 else 11.8,
            top_rgb=(255, 255, 255), bot_rgb=(236, 240, 248),
            stroke_rgb=(8, 10, 16), stroke_px=1.4, weight=860, max_width_ratio=0.96,
        ), (11, 0))
        _pin(fn, out_p, ko, "p2c_party_badge_vector")

    # D9. unit_vc_category_uniqueability.png (92x18) teal pill -> black crisp text
    jp = R.resolve_jp_image("unit_vc_category_uniqueability.png").convert("RGBA")
    arr = np.array(jp)
    arr[2:16, 4:88] = np.array([64, 191, 206, 255], dtype=np.uint8)
    out_vc = Image.fromarray(arr, "RGBA")
    out_vc.alpha_composite(_render_vector_text_boxed(
        "특정 어빌리티 발동", 86, 18,
        font_px=11.0, top_rgb=(10, 16, 20), bot_rgb=(10, 16, 20),
        stroke_rgb=(64, 191, 206), stroke_px=0.0, weight=820, max_width_ratio=0.96, shadow_alpha=0.0,
    ), (3, 0))
    _pin("unit_vc_category_uniqueability.png", out_vc, "특정 어빌리티 발동", "p2c_pill_vector")

    # D10. 4 unit_wave*_party.png: keep left crossed swords icon
    for fn, ko, t_rgb, b_rgb in [
        ("unit_wave1_party.png", "파티 1", (255, 196, 196), (240, 112, 112)),
        ("unit_wave2_party.png", "파티 2", (196, 255, 204), (110, 232, 130)),
        ("unit_wave3_party.png", "파티 3", (255, 244, 186), (242, 208, 92)),
        ("unit_wave_party.png", "파티", (245, 248, 252), (218, 224, 234)),
    ]:
        jp = R.resolve_jp_image(fn).convert("RGBA")
        arr = np.array(jp)
        cx = _find_left_icon_cut_x(arr, 26, 38, 32)
        arr[:, cx:, :] = 0
        out_w = Image.fromarray(arr, "RGBA")
        out_w.alpha_composite(_render_vector_text_boxed(
            ko, jp.width - cx - 4, jp.height,
            font_px=18.5, top_rgb=t_rgb, bot_rgb=b_rgb, stroke_rgb=(12, 14, 18),
            stroke_px=1.8, weight=860, max_width_ratio=0.94, y_center_ratio=0.56,
        ), (cx + 2, 0))
        _pin(fn, out_w, ko, "p2c_wave_party_vector")

    # E. 26 Wide Header / Frame / Logo Panels
    # E1. 3 FFBE Logos (keep top English logo y < 82, clean subtitle below)
    for fn, ko, t_rgb, b_rgb, s_rgb in [
        ("ffbe_logo_8th.png", "파멸의 환수", (226, 248, 255), (140, 204, 232), (10, 28, 48)),
        ("ffbe_logo_9th.png", "망국의 역습", (255, 232, 210), (222, 146, 118), (36, 10, 10)),
        ("ffbe_logo_9th_2.png", "궁극의 소환", (246, 232, 255), (186, 152, 220), (24, 12, 40)),
    ]:
        jp = R.resolve_jp_image(fn).convert("RGBA")
        arr = np.array(jp)
        arr[82:, :, :] = 0
        out_lg = Image.fromarray(arr, "RGBA")
        out_lg.alpha_composite(_render_vector_text_boxed(
            ko, jp.width, 58,
            font_px=34.0, top_rgb=t_rgb, bot_rgb=b_rgb, stroke_rgb=s_rgb,
            stroke_px=2.2, weight=880, max_width_ratio=0.88, y_center_ratio=0.46, shadow_alpha=0.80,
        ), (0, 80))
        _pin(fn, out_lg, ko, "p2c_logo_subtitle_vector")

    # E2. 12 FINAL_LOCAL clean-base frames + vector text overlays
    def _load_fl_or_jp(name: str) -> Image.Image:
        fl = R.FINAL_LOCAL_DIR / name
        if fl.exists():
            return Image.open(fl).convert("RGBA")
        return R.resolve_jp_image(name, cat_by_name.get(name)).convert("RGBA")

    # (fn, ko_summary, list of (text, x, y, bw, bh, fpx, top_rgb, bot_rgb, stroke_rgb, spx, align_left))
    def _paste_regions(base_im: Image.Image, regions: list[tuple]) -> Image.Image:
        out = base_im.copy()
        for text, x, y, bw, bh, fpx, t_rgb, b_rgb, s_rgb, spx, left_align in regions:
            txt = _render_vector_text_boxed(
                text, bw, bh,
                font_px=fpx, top_rgb=t_rgb, bot_rgb=b_rgb, stroke_rgb=s_rgb,
                stroke_px=spx, weight=860, max_width_ratio=0.96, y_center_ratio=0.50,
            )
            if left_align:
                trim = FC._trim_alpha_bbox(txt, thresh=6)
                out.alpha_composite(trim, (x, y + (bh - trim.height) // 2))
            else:
                out.alpha_composite(txt, (x, y))
        return out

    GOLD_T, GOLD_B, GOLD_S = (255, 224, 110), (242, 164, 24), (36, 16, 0)
    WHITE_T, WHITE_B, WHITE_S = (255, 255, 255), (234, 240, 248), (12, 16, 24)
    CYAN_T, CYAN_B, CYAN_S = (176, 244, 255), (104, 206, 240), (6, 28, 42)

    fl_specs = [
        ("dic_unit_info.png", "성별 / 종족", [
            ("성별", 18, 4, 72, 32, 17.5, GOLD_T, GOLD_B, GOLD_S, 1.4, True),
            ("종족", 154, 4, 72, 32, 17.5, GOLD_T, GOLD_B, GOLD_S, 1.4, True),
        ]),
        ("eg_abilitybg.png", "어빌리티 상태", [
            ("어빌리티 상태", 12, 92, 170, 30, 17.0, CYAN_T, CYAN_B, CYAN_S, 1.5, True),
        ]),
        ("eg_growable_frame.png", "강화 가능 장비", [
            ("강화 가능 장비", 200, 10, 210, 36, 19.0, (248, 226, 160), (214, 176, 86), GOLD_S, 1.6, False),
        ]),
        ("eg_search_long_g_bg3.png", "소재 선택 가능", [
            ("소재 선택 가능", 180, 0, 190, 30, 16.0, (220, 255, 228), (168, 232, 184), (14, 42, 24), 1.4, False),
        ]),
        ("explore_start_comment.png", "탐험 파티 보상 안내", [
            ("획득한 보상 아이템은 탐험 파티 슬롯의 해방 기간이\n끝난 후에도 받을 수 있습니다. ※해방 기간이 끝나면\n편성한 탐험 파티는 자동으로 해방됩니다.",
             22, 14, 426, 104, 15.0, WHITE_T, WHITE_B, (8, 22, 32), 1.0, False),
        ]),
        ("quest_missionplate_achieving.png", "달성 중 ➜ 에어리어 맵 클리어로 획득 가능!", [
            ("달성 중", 82, 46, 76, 38, 17.5, WHITE_T, WHITE_B, (88, 6, 10), 1.4, False),
            ("에어리어 맵 클리어로 획득 가능!", 186, 46, 404, 38, 17.5, WHITE_T, WHITE_B, (88, 6, 10), 1.4, False),
        ]),
        ("sq_purpose_cap.png", "목적", [
            ("목적", 4, 0, 74, 32, 16.5, (218, 255, 248), (156, 235, 220), (8, 42, 38), 1.5, False),
        ]),
        ("sq_reward_cap.png", "보상", [
            ("보상", 4, 0, 74, 32, 16.5, (218, 255, 248), (156, 235, 220), (8, 42, 38), 1.5, False),
        ]),
        ("summoning_bg.png", "소환 마법", [
            ("소환 마법", 6, 6, 120, 34, 17.5, (186, 255, 210), (110, 224, 150), (8, 36, 18), 1.5, True),
        ]),
        ("unit_evodetail_bg.png", "각성+1 / 각성+2", [
            ("각성+1", 6, 146, 98, 32, 17.5, WHITE_T, WHITE_B, (8, 18, 52), 1.6, True),
            ("각성+2", 6, 311, 98, 32, 17.5, WHITE_T, WHITE_B, (8, 18, 52), 1.6, True),
        ]),
        ("unit_exawakeningbg.png", "EX 강화 수치", [
            ("EX 강화 수치", 14, 10, 150, 34, 17.5, (242, 212, 255), (196, 148, 235), (28, 10, 42), 1.5, True),
        ]),
        ("unit_infoup_bg.png", "강화 유닛 특성", [
            ("강화 유닛 특성", 8, 13, 184, 34, 17.5, (255, 244, 190), (232, 206, 108), (24, 20, 8), 1.5, True),
        ]),
    ]
    for fn, ko, regs in fl_specs:
        base_fl = _load_fl_or_jp(fn)
        _pin(fn, _paste_regions(base_fl, regs), ko, "p2c_final_local_frame_vector")

    # E3. 11 non-FL frames (targeted horizontal row-median inpaint over JP text box)
    # dic_summon_info.png
    jp = R.resolve_jp_image("dic_summon_info.png").convert("RGBA")
    arr = P2B._inpaint_inner_box(np.array(jp), 20, 4, 132, 35, list(range(150, 260)))
    _pin("dic_summon_info.png", _paste_regions(Image.fromarray(arr, "RGBA"), [
        ("소환 마법", 24, 4, 130, 32, 17.5, GOLD_T, GOLD_B, GOLD_S, 1.4, True),
    ]), "소환 마법", "p2c_frame_inpaint_vector")

    # eg_frame_big.png & eg_frame_small.png
    for fn in ("eg_frame_big.png", "eg_frame_small.png"):
        jp = R.resolve_jp_image(fn).convert("RGBA")
        arr = P2B._inpaint_inner_box(np.array(jp), 235, 42, 396, 76, list(range(205, 230)) + list(range(400, 425)))
        cx = (jp.width - 200) // 2
        _pin(fn, _paste_regions(Image.fromarray(arr, "RGBA"), [
            ("강화 장비품", cx, 43, 200, 32, 18.5, (255, 252, 244), (242, 232, 212), (48, 8, 8), 1.2, False),
        ]), "강화 장비품", "p2c_frame_inpaint_vector")

    # eg_nextfloor_frame.png
    jp = R.resolve_jp_image("eg_nextfloor_frame.png").convert("RGBA")
    arr = P2B._inpaint_inner_box(np.array(jp), 36, 108, 124, 140, list(range(140, 260)))
    _pin("eg_nextfloor_frame.png", _paste_regions(Image.fromarray(arr, "RGBA"), [
        ("난이도", 40, 108, 110, 32, 18.0, WHITE_T, WHITE_B, (16, 18, 22), 1.3, True),
    ]), "난이도", "p2c_frame_inpaint_vector")

    # gacha_movieframe_top.png: clear bottom-right cyan pill text (x>=552, y>=55)
    jp = R.resolve_jp_image("gacha_movieframe_top.png").convert("RGBA")
    arr = np.array(jp)
    arr[55:, 552:, :] = 0
    _pin("gacha_movieframe_top.png", _paste_regions(Image.fromarray(arr, "RGBA"), [
        ("트러스트 마스터", 548, 54, 92, 24, 12.5, (148, 236, 255), (56, 198, 248), (6, 22, 42), 1.3, False),
    ]), "트러스트 마스터", "p2c_frame_inpaint_vector")

    # libra_registbg.png
    jp = R.resolve_jp_image("libra_registbg.png").convert("RGBA")
    arr = np.array(jp)
    arr = P2B._inpaint_inner_box(arr, 2, 2, 120, 32, list(range(220, 400)))
    arr = P2B._inpaint_inner_box(arr, 2, 106, 210, 136, list(range(220, 400)))
    _pin("libra_registbg.png", _paste_regions(Image.fromarray(arr, "RGBA"), [
        ("속성 내성", 6, 3, 140, 28, 18.0, WHITE_T, WHITE_B, WHITE_S, 1.1, True),
        ("상태이상 내성", 6, 107, 190, 28, 18.0, WHITE_T, WHITE_B, WHITE_S, 1.1, True),
    ]), "속성 내성 / 상태이상 내성", "p2c_frame_inpaint_vector")

    # mypage_header2.png: keep RANK (x<70) and right counters (x>=128); replace x=70..128 ('体力 / あと')
    jp = R.resolve_jp_image("mypage_header2.png").convert("RGBA")
    arr = P2B._inpaint_inner_box(np.array(jp), 70, 8, 128, 52, list(range(132, 168)))
    _pin("mypage_header2.png", _paste_regions(Image.fromarray(arr, "RGBA"), [
        ("체력", 69, 10, 58, 20, 14.0, (140, 244, 255), (84, 212, 248), (4, 18, 38), 1.1, False),
        ("남음", 69, 30, 58, 20, 13.0, WHITE_T, WHITE_B, (4, 18, 38), 1.1, False),
    ]), "RANK 체력 남음", "p2c_frame_inpaint_vector")

    # 4 rb_*_frame_top.png
    for fn, ko, x0, x1 in [
        ("rb_attendancerule_frame_top.png", "참가 규칙", 230, 410),
        ("rb_reward_frame_top.png", "오늘의 참가 보상", 200, 440),
        ("rb_specialrule_frame_top.png", "특별 룰", 230, 410),
        ("rb_unitbonusrule_frame_top.png", "유닛 보너스 규칙", 170, 470),
    ]:
        jp = R.resolve_jp_image(fn).convert("RGBA")
        sample_cols = list(range(100, x0 - 10)) + list(range(x1 + 10, jp.width - 100))
        arr = P2B._inpaint_inner_box(np.array(jp), x0, 18, x1, 56, sample_cols)
        _pin(fn, _paste_regions(Image.fromarray(arr, "RGBA"), [
            (ko, x0, 19, x1 - x0, 36, 19.0, GOLD_T, GOLD_B, (42, 8, 8), 1.2, False),
        ]), ko, "p2c_frame_inpaint_vector")

    assert count == 98, f"Expected 98 local synth items, got {count}"
    print(f"Synthesized & pinned {count} local P2-C sprites into {LABELS_DIR}.")


# ---------------------------------------------------------------------------
# AI Grid Preparation & Extraction
# ---------------------------------------------------------------------------

def _classify_p2c_kind(fn: str) -> str:
    if fn in P2C_ICON_CAPTION:
        return "icon_caption"
    if fn in P2C_SEMI_PLATES:
        return "semi_plate"
    return "plate"


def _p2c_extra_prompt(fn: str, kind: str) -> str:
    if fn.startswith("party_load_icon"):
        return "purple folder with yellow UP arrow & people icon; keep folder/arrow/people 100% intact, replace ONLY bottom caption `呼出` with `불러오기`"
    if fn in ("paste_party_icon2.png", "lapis_icon2.png", "fieldback_icon2.png") or fn.endswith(("2.png", "4.png", "6.png")):
        if fn in P2C_ICON_CAPTION and fn.endswith("2.png") and not fn.startswith("mypage_icon_ultimania"):
            return "pressed white-glow icon button: keep upper glowing artwork 100% intact, replace bottom glowing caption text cleanly (zero English/JP leftovers)"
    if fn.startswith("mypage_colosseum"):
        return "keep card background intact; replace TOP-LEFT cyan-trimmed badge `PVP` -> `PVP` and BOTTOM caption `アリーナ` -> `아레나`"
    if fn.startswith("mypage_darkvisions"):
        return "keep card background intact; replace TOP-LEFT cyan badge `ランキング戦` -> `랭킹전` and BOTTOM caption `ダークビジョンズ` -> `다크 비전즈`"
    if fn.startswith(("mypage_world3", "mypage_world4")):
        return "keep card background intact; replace TOP-LEFT badge `ストーリー` -> `스토리` and BOTTOM caption `ワールド` -> `월드`"
    if fn.startswith(("home_spdungeon3", "home_spdungeon4", "home_spdungeon5")):
        return "keep card background intact; replace TOP-LEFT cyan badge `イベント` -> `이벤트` and BOTTOM caption `次元の狭間` -> `차원의 틈새`"
    if fn.startswith("mypage_icon_eg"):
        return "keep card background intact; replace TOP-LEFT cyan pill `武具強化` -> `무구 강화` AND BOTTOM caption `武具強化` -> `무구 강화`"
    if fn in ("rb_board_gridinfo_acquired.png", "sumboard_gridinfo_learned.png"):
        return "preserve ornate dark/gold diamond banner border & star pattern; replace center gold text with crisp Korean"
    if fn.startswith("unit_awakening_frame"):
        return "keep glowing blue/gray rounded frame button border; replace `選択` with crisp white `선택`"
    if fn == "friend_support_functionalrestriction.png":
        return "keep dark vertical box with glowing red frame; replace `機能制限中設定できません` with centered 2-line `기능 제한 중` / `설정 불가` in red/white"
    if fn == "battle_areaeffect_list_headline_2.png":
        return "keep dark cyan metallic parallelogram plate & cyan rim; replace Japanese `クエストエリア効果` (6 kanji) cleanly with `퀘스트 에어리어 효과`"
    if fn == "battle_baloon_count.png":
        return "keep green/yellow jagged speech bubble shape intact; replace `カウント中` with crisp white-outlined dark text `카운트 중`"
    if fn == "spd_bn_lock_lapis.png":
        return "keep left blue Lapis crystal gem icon & diamond pill frame 100% intact; replace `100で開放できます` with crisp white `100으로 개방 가능`"
    if fn == "world_title.png":
        return "keep faint horizontal wing lines on left/right & `#22262E` bg; replace `ワールドを選択してください` with crisp white `월드를 선택해 주세요`"
    if fn in ("shop_bonus_balloon_ticket1.png", "shop_bonus_balloon_ticket2.png"):
        return "keep cyan button & magnifying glass icon on left 100% intact; replace `詳細` with crisp `상세`"
    if fn in ("unit_awakening_rarity7.png", "unit_window_awakeningmaterials.png",
              "unit_window_awakeningmaterials_ability.png", "unit_window_powerupmaterials_braveability.png"):
        return (
            "translate ALL visible Japanese headings, banner labels, button labels, and footnotes inside this tutorial diagram "
            "into crisp, sharp, readable Korean while keeping all characters, crystals, portals, frames, and layout boxes intact"
        )
    if kind == "icon_caption":
        return "keep upper icon artwork 100% intact pixel-for-pixel; replace ONLY bottom caption text on `#22262E` bg (no box)"
    return "keep ornate banner ribbon, metallic bevels & dark background 100% intact; replace ONLY Japanese text with crisp Korean"


def prepare_all() -> None:
    all_191 = _verify_plan_coverage()
    _, cat_by_name, manifest, ocr_by_name, unit_rev = R.load_lookups()
    P2C_GRIDS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Keep 19 already clean labels (assert valid & register)
    for fn, ko in KEEP_CLEAN_19.items():
        dst = LABELS_DIR / fn
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        assert dst.exists(), f"Missing KEEP_CLEAN_19 file: {dst}"
        assert Image.open(dst).size == jp.size, f"{fn} size mismatch"
        P1.update_manifest_file(manifest, fn, dst, ko, "p2c_keep_clean")

    # 2. Restore 6 non-text / already-EN JP originals
    for fn, ko in RESTORE_NON_TEXT_6.items():
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        dst = LABELS_DIR / fn
        jp.save(dst)
        P1.update_manifest_file(manifest, fn, dst, ko, "p2c_restore_jp_nontext")

    # 3. Synthesize 98 local deterministic sprites
    _synthesize_local_98(cat_by_name, manifest, ocr_by_name, unit_rev)
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 4. Prepare 5 AI grids (68 cells)
    for sheet_id, cols, rows, cw, ch, items in P2C_SHEET_SPECS:
        assert len(items) == cols * rows
        cell_w = cw // cols
        cell_h = ch // rows
        pad_x = int(round(cell_w * 0.08))
        pad_y = int(round(cell_h * 0.10))
        max_w = cell_w - pad_x * 2
        max_h = cell_h - pad_y * 2

        canvas = Image.new("RGBA", (cw, ch), BG_RGB + (255,))
        draw = ImageDraw.Draw(canvas)
        for c in range(1, cols):
            x = c * cell_w
            draw.line([(x, 0), (x, ch)], fill=GRID_RGB + (255,), width=2)
        for r in range(1, rows):
            y = r * cell_h
            draw.line([(0, y), (cw, y)], fill=GRID_RGB + (255,), width=2)
        draw.rectangle([0, 0, cw - 1, ch - 1], outline=GRID_RGB + (255,), width=2)

        meta_cells = []
        prompt_lines = []
        for idx, fn in enumerate(items):
            r = idx // cols + 1
            c = idx % cols + 1
            entry = cat_by_name.get(fn)
            jp_full = R.resolve_jp_image(fn, entry).convert("RGBA")
            crop_rect = CROP_RECTS.get(fn)
            jp = jp_full.crop(crop_rect) if crop_rect else jp_full
            ja, _ = R.resolve_texts(fn, entry, manifest, ocr_by_name, unit_rev)
            ko = P2C_KO[fn]
            kind = _classify_p2c_kind(fn)

            scale = min(max_w / jp.width, max_h / jp.height)
            nw = max(1, int(round(jp.width * scale)))
            nh = max(1, int(round(jp.height * scale)))
            scaled = jp.resize((nw, nh), Image.Resampling.LANCZOS)

            cx0 = (c - 1) * cell_w
            cy0 = (r - 1) * cell_h
            px = cx0 + (cell_w - nw) // 2
            py = cy0 + (cell_h - nh) // 2
            canvas.paste(scaled, (px, py), scaled)

            target_jp_h = 16 if jp.height <= 120 else 22
            target_grid_h = max(10, int(round(target_jp_h * scale)))
            meta_cells.append({
                "row": r, "col": c, "name": fn, "ja": ja, "ko": ko, "kind": kind,
                "full_size": [jp_full.width, jp_full.height],
                "crop_rect": list(crop_rect) if crop_rect else None,
                "orig_size": [jp.width, jp.height],
                "target_jp_h": target_jp_h, "target_grid_h": target_grid_h,
                "cell_box": [cx0, cy0, cell_w, cell_h], "paste_box": [px, py, nw, nh],
            })
            ja_s = ja.replace("\n", " / ") if ja else "-"
            ko_s = ko.replace("\n", " / ")
            prompt_lines.append(
                f"- Row {r}, Col {c} (`{fn}`, {jp.width}x{jp.height}): localize `{ja_s}` to `{ko_s}` | "
                f"FONT HEIGHT LOCK: ~{target_grid_h}px | {_p2c_extra_prompt(fn, kind)}"
            )

        sheet_path = P2C_GRIDS_DIR / f"{sheet_id}_input.png"
        meta_path = P2C_GRIDS_DIR / f"{sheet_id}_meta.json"
        prompt_path = P2C_GRIDS_DIR / f"{sheet_id}_prompt.txt"
        canvas.convert("RGB").save(sheet_path)
        meta_path.write_text(json.dumps({
            "sheet_id": sheet_id, "cols": cols, "rows": rows,
            "canvas": [cw, ch], "cells": meta_cells,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        extra_large = ""
        if sheet_id == "p2c_grid_05_large":
            extra_large = (
                "\nLARGE TUTORIAL DIAGRAM DETAILS:\n"
                "- R1C1 (`unit_awakening_rarity7.png`, ★7 각성 소재 「휘원」): top ribbon `「휘원」에 대하여`, headline `★7 각성 소재 「휘원」이란`, body:\n"
                "  `휘원은 ★6 유닛을 ★7로 각성시키는 데 필요한 소재입니다.`\n"
                "  `각성하려는 유닛과 같은 종류의 ★5 또는 ★6 유닛을 각성 변환하여 입수할 수 있습니다.`\n"
                "  `[각성 변환할 유닛 선택]`\n"
                "  `유닛 각성 > 베이스 선택 화면 우측 상단의 「각성 변환」 버튼으로 각성 변환할 유닛을 선택할 수 있습니다.`\n"
                "  footnote: `※★7 각성이 개방된 유닛만 각성 변환할 수 있습니다.` (keep UI screenshot strip legible in Korean).\n"
                "- R1C2 (`unit_window_awakeningmaterials.png`, 유닛 각성 소재): top `유닛 각성 소재는 월드맵 외에\\n[차원의 틈새] 이벤트에서도 입수 가능합니다.`, "
                "left brown buttons: `이벤트`, glowing purple portal `차원의 틈새`, dark green button `육성`, right mini banners `유닛 각성용 소재 획득! / 각성의 틈`, `강화·각성 대찬스! / 몽환의 미궁`, footnote `※개최 중인 이벤트 상세는 「공지」를 확인해 주세요`, bottom `차원의 틈새로 이동하시겠습니까?`.\n"
                "- R2C1 (`unit_window_awakeningmaterials_ability.png`, 어빌리티 각성 소재): top `어빌리티 각성 소재는 [차원의 틈새]의\\n이벤트 등에서 입수 가능합니다.`, "
                "buttons: `이벤트`, badge `스토리 이벤트`, portal `차원의 틈새`, `육성`, right caption `각종 이벤트 보상`, bottom banner `어빌리티 각성용 소재 획득! / 정석의 틈`, footnote & bottom `차원의 틈새로 이동하시겠습니까?`.\n"
                "- R2C2 (`unit_window_powerupmaterials_braveability.png`, 어빌리티 강화 소재): top `어빌리티 강화 소재는 [차원의 틈새]의\\n이벤트 등에서 입수 가능합니다.`, "
                "buttons: `이벤트`, portal `차원의 틈새`, `크로니클`, caption `시리즈 이벤트 및 각종 이벤트 보상`, banner `크로니클 배틀 / 오츄전`, footnotes `※이 이미지는 「크로니클 배틀 오츄전」 예시입니다\\n※개최 중인 이벤트 상세는 「공지」를 확인해 주세요`, bottom `차원의 틈새로 이동하시겠습니까?`.\n"
            )

        header = (
            f"Edit the {cw}x{ch} {rows}x{cols} sprite sheet `{sheet_path}` to localize all {len(items)} cells into clean Korean FFBE UI typography.\n\n"
            "STRICT RULES:\n"
            "1. Keep the exact grid geometry, `#22262E` slate background, `#485060` divider lines, and exact positions & borders of every plate/icon/diagram intact.\n"
            "2. NEVER insert literal `/` characters where `/` separates top/bottom or 2-line strings below.\n"
            "3. Enforce consistent Korean sans-serif bold UI typography matching FFBE's style and preserve all non-text icons, moogles, crystals, and glowing frames pixel-clean.\n"
            + extra_large
            + "\nCELL SPECIFICATIONS:\n"
        )
        prompt_path.write_text(header + "\n".join(prompt_lines) + "\n", encoding="utf-8")

    print(f"Prepared 5 AI grids (68 cells) + 123 local/verified sprites = {len(all_191)} total in {P2C_GRIDS_DIR}.")


def _polish_rarity7_diagram(res_crop: Image.Image, jp_full: Image.Image) -> Image.Image:
    """Render razor-sharp native 640x755 Korean text & buttons onto untouched JP crystal/moogle art."""
    arr = np.array(jp_full.convert("RGBA"))
    side_cols = list(range(38, 50)) + list(range(598, 610))
    # Exact JP text mask bounds from connectedComponents:
    # comp1 ribbon: x=222..435, y=6..40
    # comp2 headline: x=134..585, y=102..149 (keep silver border at y=150..169 untouched!)
    # comp3+4 body: x=50..608, y=184..456
    # comp13 footnote: x=50..560, y=655..685
    arr = P2B._inpaint_inner_box(arr, 218, 8, 438, 40, list(range(200, 216)) + list(range(440, 456)))
    arr = P2B._inpaint_inner_box(arr, 134, 100, 588, 150, list(range(588, 608)))
    arr = P2B._inpaint_inner_box(arr, 50, 184, 608, 458, side_cols)
    arr = P2B._inpaint_inner_box(arr, 50, 655, 565, 686, side_cols)

    # Exact screenshot UI button boxes from comps 5..12 (y=490..635)
    shot_boxes = [
        (36, 504, 136, 538, [137, 138], "일람·매각", 12.0),
        (36, 584, 136, 616, [137, 138], "유닛 강화", 12.0),
        (36, 616, 136, 634, [137, 138], "확률 UP 중!", 9.5),
        (190, 504, 312, 538, [313, 314], "어빌리티 각성", 12.0),
        (190, 584, 312, 620, [313, 314], "유닛 각성", 12.5),
        (320, 492, 406, 518, [407, 408], "유닛 각성", 11.5),
        (410, 492, 458, 518, [407, 408], "표시순 Lv", 9.0),
        (464, 496, 518, 534, [462, 463], "필터\n사용중", 9.5),
        (526, 516, 594, 536, [522, 524], "각성 변환", 10.5),
        (376, 552, 470, 578, [355, 365], "강화·매각", 11.0),
        (498, 548, 578, 578, [482, 488], "모두", 12.0),
    ]
    for x0, y0, x1, y1, scols, _, _ in shot_boxes:
        arr = P2B._inpaint_inner_box(arr, x0, y0, x1, y1, scols)
    out = Image.fromarray(arr, "RGBA")

    CYAN_T, CYAN_B, CYAN_S = (118, 226, 255), (56, 186, 245), (4, 18, 36)
    WHITE_T, WHITE_B, WHITE_S = (255, 255, 255), (236, 242, 248), (6, 12, 20)
    lines: list[tuple[str, int, int, int, int, float, tuple, tuple, tuple, float, bool]] = [
        ("「휘원」에 대하여", 218, 8, 218, 32, 14.5, WHITE_T, WHITE_B, WHITE_S, 1.2, False),
        ("★7 각성 소재 「휘원」이란", 138, 102, 450, 46, 24.5, WHITE_T, WHITE_B, WHITE_S, 1.6, False),
        ("휘원은 ★6 유닛을 ★7로 각성시키는 데", 54, 188, 540, 30, 18.0, CYAN_T, CYAN_B, CYAN_S, 1.3, True),
        ("필요한 소재입니다.", 54, 218, 540, 30, 18.0, CYAN_T, CYAN_B, CYAN_S, 1.3, True),
        ("각성하려는 유닛과 같은 종류의 ★5 또는 ★6", 54, 252, 540, 30, 18.0, WHITE_T, WHITE_B, WHITE_S, 1.3, True),
        ("유닛을 각성 변환하여 입수할 수 있습니다.", 54, 282, 540, 30, 18.0, WHITE_T, WHITE_B, WHITE_S, 1.3, True),
        ("[각성 변환할 유닛 선택]", 54, 334, 540, 30, 17.5, (240, 248, 255), (210, 224, 238), WHITE_S, 1.3, True),
        ("유닛 각성 > 베이스 선택 화면 우측 상단의 「각성 변환」", 54, 368, 548, 30, 17.5, CYAN_T, CYAN_B, CYAN_S, 1.3, True),
        ("버튼으로 각성 변환할 유닛을 선택할 수 있습니다.", 54, 400, 548, 30, 17.5, WHITE_T, WHITE_B, WHITE_S, 1.3, True),
        ("※★7 각성이 개방된 유닛만 각성 변환할 수 있습니다.", 50, 656, 540, 28, 15.0, WHITE_T, WHITE_B, WHITE_S, 1.2, False),
    ]
    for text, x, y, bw, bh, fpx, tr, br, sr, spx, left_align in lines:
        im_t = _render_vector_text_boxed(
            text, bw, bh, font_px=fpx, top_rgb=tr, bot_rgb=br, stroke_rgb=sr,
            stroke_px=spx, weight=850, max_width_ratio=0.98, y_center_ratio=0.50,
        )
        if left_align:
            trim = FC._trim_alpha_bbox(im_t, thresh=6)
            out.alpha_composite(trim, (x, y + (bh - trim.height) // 2))
        else:
            out.alpha_composite(im_t, (x, y))
    for x0, y0, x1, y1, _, label, fpx in shot_boxes:
        t_col = (255, 224, 110) if "확률" in label else WHITE_T
        b_col = (242, 164, 24) if "확률" in label else WHITE_B
        im_b = _render_vector_text_boxed(
            label, x1 - x0, y1 - y0, font_px=fpx, top_rgb=t_col, bot_rgb=b_col,
            stroke_rgb=WHITE_S, stroke_px=1.0, weight=860, max_width_ratio=0.94,
            y_center_ratio=0.50, line_gap_px=1.0,
        )
        out.alpha_composite(im_b, (x0, y0))
    return out


def _extract_p2c_cell(
    fn: str,
    cell_rgb: np.ndarray,
    paste_box_rel: tuple[int, int, int, int],
    jp_full: Image.Image,
    crop_rect: tuple[int, int, int, int] | None,
    kind: str,
) -> Image.Image:
    px, py, nw, nh = paste_box_rel
    jp_crop = jp_full.crop(crop_rect) if crop_rect else jp_full
    jw, jh = jp_crop.size
    jc_arr = np.array(jp_crop)

    if kind == "icon_caption":
        if fn == "home_spdungeon2.png":
            cut_ratio = 0.68
        elif fn.startswith("fieldback_icon"):
            cut_ratio = 0.40
        elif fn.startswith("mypage_icon_ultimania"):
            cut_ratio = 0.25 if fn.endswith(("1.png", "2.png")) else 0.48
        elif fn.startswith("mypage_icon_wiki"):
            cut_ratio = 0.52
        elif fn.startswith("party_load_icon"):
            cut_ratio = 0.52
        else:
            cut_ratio = 0.54
        # Reuse P2B's ghost-free icon_caption floodfill extraction with custom cut_ratio
        ch, cw = cell_rgb.shape[:2]
        border_pixels = np.concatenate([
            cell_rgb[:10, :40].reshape(-1, 3),
            cell_rgb[:10, -40:].reshape(-1, 3),
            cell_rgb[-10:, :40].reshape(-1, 3),
            cell_rgb[-10:, -40:].reshape(-1, 3),
        ], axis=0)
        bg_med = np.median(border_pixels, axis=0).astype(np.float32)
        cut_y = int(round(jh * cut_ratio))
        base_arr = np.array(
            Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jw, jh), Image.Resampling.LANCZOS).convert("RGBA")
        )
        y0_out = py + int(round(nh * cut_ratio))
        y1_out = min(ch - 3, py + nh + 10)
        x0_out = max(3, px - 24)
        x1_out = min(cw - 3, px + nw + 24)
        cap_rgb = cell_rgb[y0_out:y1_out, x0_out:x1_out].astype(np.float32)
        diff = np.linalg.norm(cap_rgb - bg_med[None, None, :], axis=2)
        lum = 0.299 * cap_rgb[:, :, 0] + 0.587 * cap_rgb[:, :, 1] + 0.114 * cap_rgb[:, :, 2]

        bg_cand = ((diff < 26.0) | ((diff < 36.0) & (lum < 44.0) & (np.ptp(cap_rgb, axis=2) < 18.0))).astype(np.uint8)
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
            fg = np.where(nz, (cap_rgb[:, :, c_i] - (1.0 - a_norm) * bg_med[c_i]) / np.maximum(a_norm, 0.08), cap_rgb[:, :, c_i])
            cap_rgba[:, :, c_i] = np.clip(np.round(fg), 0, 255).astype(np.uint8)
        cap_rgba[:, :, 3] = np.clip(np.round(alpha), 0, 255).astype(np.uint8)
        cap_im = Image.fromarray(cap_rgba, "RGBA")

        rel_x0 = px - x0_out
        cap_in = cap_im.crop((rel_x0, 0, rel_x0 + nw, y1_out - y0_out))
        cap_in_rz = cap_in.resize((jw, max(1, int(round(cap_in.height * (jw / nw))))), Image.Resampling.LANCZOS)
        in_arr = np.array(cap_in_rz)
        use_h = min(jh - cut_y, in_arr.shape[0])
        base_arr[:cut_y, :, :] = jc_arr[:cut_y, :, :]
        base_arr[cut_y : cut_y + use_h, :, :] = in_arr[:use_h, :, :]
        if cut_y + use_h < jh:
            base_arr[cut_y + use_h :, :, :] = 0
        return Image.fromarray(base_arr, "RGBA")

    crop_rgb = np.array(
        Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jw, jh), Image.Resampling.LANCZOS).convert("RGB")
    )
    if kind == "semi_plate":
        res_crop = P2B._extract_semi_transparent_plate(crop_rgb, jc_arr)
    else:
        res_arr = np.dstack([crop_rgb, jc_arr[:, :, 3]])
        if fn in ("mypage_world1.png", "homeBanner_01_blank.png", "homeBanner_03_blank.png", "homeBanner_04_blank.png"):
            cut_y = int(round(jh * 0.72))
            res_arr[:cut_y] = jc_arr[:cut_y]
        elif fn == "home_spdungeon2.png":
            cut_y = int(round(jh * 0.68))
            res_arr[:cut_y] = jc_arr[:cut_y]
        res_crop = Image.fromarray(res_arr, "RGBA")

    if not crop_rect:
        if fn == "unit_awakening_rarity7.png":
            return _polish_rarity7_diagram(res_crop, jp_full)
        return res_crop

    out_full = jp_full.copy()
    x0, y0, _, _ = crop_rect
    out_arr = np.array(out_full)
    rc_arr = np.array(res_crop)
    out_arr[y0 : y0 + jh, x0 : x0 + jw] = rc_arr
    return Image.fromarray(out_arr, "RGBA")


def _find_p2c_output(sheet_id: str) -> Path | None:
    for p in (
        P2C_GRIDS_DIR / f"{sheet_id}_out.png",
        P2C_GRIDS_DIR / f"{sheet_id}_out.jpg",
        P2C_GRIDS_DIR / f"{sheet_id}_output.png",
        P2C_GRIDS_DIR / f"{sheet_id}_output.jpg",
    ):
        if p.exists():
            return p
    hits = sorted(ARTIFACT_DIR.glob(f"{sheet_id}*out*.*"), key=lambda x: x.stat().st_mtime, reverse=True)
    return hits[0] if hits else None


def slice_completed() -> None:
    _, cat_by_name, manifest, _, _ = R.load_lookups()
    sliced = 0
    for sheet_id, _, _, cw, ch, _ in P2C_SHEET_SPECS:
        out_p = _find_p2c_output(sheet_id)
        if not out_p:
            print(f"[SKIP] No output image yet for {sheet_id}")
            continue
        meta_doc = json.loads((P2C_GRIDS_DIR / f"{sheet_id}_meta.json").read_text(encoding="utf-8"))
        gen_im = Image.open(out_p).convert("RGB")
        if gen_im.size != (cw, ch):
            gen_im = gen_im.resize((cw, ch), Image.Resampling.LANCZOS)
        gen_arr = np.array(gen_im)

        for cell in meta_doc["cells"]:
            fn = cell["name"]
            gx0, gy0, gcw, gch = cell["cell_box"]
            px, py, nw, nh = cell["paste_box"]
            cell_rgb = gen_arr[gy0 : gy0 + gch, gx0 : gx0 + gcw]
            jp_full = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
            crop_rect = tuple(cell["crop_rect"]) if cell.get("crop_rect") else None
            res = _extract_p2c_cell(fn, cell_rgb, (px - gx0, py - gy0, nw, nh), jp_full, crop_rect, cell["kind"])
            assert res.size == jp_full.size, f"{fn} size {res.size} != {jp_full.size}"
            dst = LABELS_DIR / fn
            res.save(dst)
            P1.update_manifest_file(manifest, fn, dst, cell["ko"], f"ai_grid_{sheet_id}")
            sliced += 1

    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Sliced & pinned {sliced} AI sprites into {LABELS_DIR}.")


def render_review_sheets() -> list[Path]:
    all_191 = _verify_plan_coverage()
    _, cat_by_name, manifest, ocr_by_name, unit_rev = R.load_lookups()
    records = [
        R.make_record(i, fn, cat_by_name.get(fn), manifest, ocr_by_name, unit_rev)
        for i, fn in enumerate(all_191, 1)
    ]
    paths = R.render_paginated_sheets(
        records,
        "30_p2c_final_sprites",
        f"30. [2-C 최종 완료] 메인 CPK 잔여 전수 한국어화 ({len(records)}종)",
        "좌: JP 원본 | 우: 최종 적용 (불러오기 포함 AI 타일 68종 + 로컬 정밀 합성 98종 + 유지/비텍스트 복구 25종)",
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
    ap.add_argument("--slice", "--slice-all", dest="do_slice", action="store_true")
    ap.add_argument("--sheet", "--review", dest="do_sheet", action="store_true")
    args = ap.parse_args()
    if args.prepare:
        prepare_all()
    if args.do_slice:
        slice_completed()
    if args.do_sheet:
        render_review_sheets()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
