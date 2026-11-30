#!/usr/bin/env python3
"""Batch Priority 2-B pipeline: remaining normal-size A_label_overlay plates, badges & icons (261 targets).

Breakdown of the 261 targets in Sheet 18 p1..p4:
  - 33 Already clean & verified (28 largebutton*_label + titlebutton_label_info + unit_awakening_unique_* + rank)
  - 68 Local deterministic 4x vector / template synthesis (19 gacha_boxtab, 9 quest warning, 8 red unavailable,
       17 pure/strip labels, 15 separable icon/frame badges)
  - 160 AI 4x4 grid batches (`p2b_grid_01`..`p2b_grid_10`, 16 cells each) with ghost-free plate/icon slicing
"""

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
import fix_custom_and_skipped_sprites as FC  # noqa: E402
import render_step5_pure_and_twoline as S5  # noqa: E402
import run_priority1_ai_batches as P1  # noqa: E402
import run_priority2_dicon_batches as P2  # noqa: E402

SHEETS_DIR = ROOT / "build/out/button_sprites/sheets"
P2B_GRIDS_DIR = SHEETS_DIR / "p2b_grids"
LABELS_DIR = P1.LABELS_DIR
MANIFEST_PATH = P1.MANIFEST_PATH
ARTIFACT_DIR = P1.ARTIFACT_DIR

CANVAS_W = P1.CANVAS_W
CANVAS_H = P1.CANVAS_H
BG_RGB = P1.BG_RGB
GRID_RGB = P1.GRID_RGB

ALREADY_CLEAN_33 = {
    "largebutton_label_abilitycrystallist.png",
    "largebutton_label_buy_lapis.png",
    "largebutton_label_createequip.png",
    "largebutton_label_createitem.png",
    "largebutton_label_equiplist.png",
    "largebutton_label_friendlv.png",
    "largebutton_label_friendperformance.png",
    "largebutton_label_friendrecommend.png",
    "largebutton_label_friendrequest.png",
    "largebutton_label_friendsearch.png",
    "largebutton_label_gift.png",
    "largebutton_label_inc_equipcapa.png",
    "largebutton_label_inc_itemcapa.png",
    "largebutton_label_inc_materialcapa.png",
    "largebutton_label_inc_top.png",
    "largebutton_label_inc_warehouse.png",
    "largebutton_label_itemlist.png",
    "largebutton_label_materiallist.png",
    "largebutton_label_nvshop.png",
    "largebutton_label_playerperformance.png",
    "largebutton_label_recov_stamina.png",
    "largebutton_label_strengthen.png",
    "largebutton_label_support.png",
    "largebutton_label_vcstrengthen.png",
    "largebutton_label_visioncardlist.png",
    "largebutton_slim_label_abilitycrystallist.png",
    "largebutton_slim_label_equiplist.png",
    "largebutton_slim_label_materiallist.png",
    "largebutton_slim_label_visioncardlist.png",
    "rank.png",
    "titlebutton_label_info.png",
    "unit_awakening_unique_cursor.png",
    "unit_awakening_unique_off.png",
}

LOCAL_SYNTH_68 = [
    # 19 gacha box tabs (red_2_1 already done in P1)
    "gacha_boxtab_green_1_1.png", "gacha_boxtab_green_1_2.png",
    "gacha_boxtab_green_2_1.png", "gacha_boxtab_green_2_2.png",
    "gacha_boxtab_green_3_1.png", "gacha_boxtab_green_3_2.png",
    "gacha_boxtab_green_4_1.png", "gacha_boxtab_green_4_2.png",
    "gacha_boxtab_green_5_1.png", "gacha_boxtab_green_5_2.png",
    "gacha_boxtab_red_1_1.png", "gacha_boxtab_red_1_2.png",
    "gacha_boxtab_red_2_2.png",
    "gacha_boxtab_red_3_1.png", "gacha_boxtab_red_3_2.png",
    "gacha_boxtab_red_4_1.png", "gacha_boxtab_red_4_2.png",
    "gacha_boxtab_red_5_1.png", "gacha_boxtab_red_5_2.png",
    # 9 quest warning triangle labels
    "quest_limit.png", "quest_unit_limit2.png",
    "quest_unavailable_ability.png", "quest_unavailable_attack.png",
    "quest_unavailable_item.png", "quest_unavailable_limit.png",
    "quest_unavailable_magic.png", "quest_unavailable_special.png",
    "quest_unavailable_summon.png",
    # 8 battle red unavailable labels
    "attackonly.png", "lack_limit.png", "lack_mp.png", "lack_summon.png",
    "notfriend.png", "od_limit.png", "silence.png", "unavailable_summon.png",
    # 17 pure / strip text labels
    "common_label_shiftoff.png", "dic_totalkillnum.png", "home_text_monthlypass.png",
    "mypage_stamina_gauge.png", "rb_medalnum.png", "spd_time_day.png",
    "sq_label_episode1.png", "sq_label_quest1.png", "sq_label_quest2.png",
    "thenumberof_area.png", "thenumberof_stage.png", "unit_chara_label_activeskill2.png",
    "unit_ff3.png", "unit_ffreisiki.png", "unit_label_activeskill.png",
    "unit_label_limit_break.png", "unit_lvup_info.png",
    # 15 separable icon/frame badges
    "explore_bn_lock_openlabel.png", "spd_bn_lock_openlabel.png",
    "eg_base_number_of_materials.png", "gacha_select_ticketbg.png",
    "quest_point_bg.png", "quest_ranking_bg.png",
    "mission_plate_challenge_perioddisplay.png", "mission_plate_challenge_upper_limit.png",
    "unit_bondsup.png", "unit_def_limitup_s.png", "unit_mp_limitup_s.png",
    "unit_list_skin.png",
    "battle_icon_buff_magic.png", "battle_icon_buff_mind.png", "battle_icon_debuff_defense_2.png",
]

P2B_KO_OVERRIDE: dict[str, str] = {
    "attackonly.png": "아군 타깃 중에는\n선택할 수 없습니다",
    "ballon_limited_half_1.png": "기간 한정!\n체력 1/2",
    "ballon_limited_half_2.png": "기간 한정!\n체력 1/2",
    "balloon_half.png": "기간 한정!\n체력 1/2",
    "balloon_half_1.png": "체력 1/2",
    "balloon_half_2.png": "체력 1/2",
    "balloon_half_big.png": "체력 1/2",
    "battle_buff_list_headline_0.png": "업 효과",
    "battle_buff_list_headline_1.png": "상태 이상",
    "battle_buff_list_headline_2.png": "다운 효과",
    "battle_buff_list_headline_3.png": "기타 효과",
    "explore_bonus_value_3.png": "2.0배",
    "gacha_2ndannivticketinfo_1.png": "2주년 스페셜 소환 티켓\n상세",
    "gacha_2ndannivticketinfo_2.png": "2주년 스페셜 소환 티켓\n상세",
    "gacha_ad_balloon_count.png": "남은 횟수   회!",
    "gacha_ad_balloon_time.png": "0:00에 가능!",
    "gacha_arenaticketinfo.png": "보유 아레나 소환 티켓",
    "gacha_bondsinfo.png": "보유 인연 포인트",
    "gacha_ex_ticketinfo_1.png": "보유 EX 소환 티켓 수\n상세",
    "gacha_ex_ticketinfo_2.png": "보유 EX 소환 티켓 수\n상세",
    "gacha_panel_stamp.png": "획득\n완료",
    "gacha_selectticketinfo.png": "보유 셀렉트 소환 티켓",
    "gacha_stepup_plate.png": "남은    주!",
    "gacha_ticketinfo_1.png": "보유 티켓 수\n상세",
    "gacha_ticketinfo_2.png": "보유 티켓 수\n상세",
    "home_icon_adgacha.png": "영상 시청\n소환!",
    "home_icon_adgacha_off.png": "영상 시청\n소환!",
    "home_icon_breakthrough.png": "영웅의 탑",
    "home_icon_darkvisions.png": "다크 비전즈",
    "home_icon_darkvisions_2.png": "다크 비전즈",
    "home_icon_limitedshop.png": "한정 상점",
    "home_icon_monthlypass.png": "먼슬리 패스",
    "home_icon_monthlypass_2.png": "먼슬리 패스",
    "home_icon_spmission.png": "스페셜 미션",
    "home_text_monthlypass.png": "먼슬리\n패스",
    "lack_limit.png": "LB 게이지\n부족",
    "lack_mp.png": "MP\n부족",
    "lack_summon.png": "소환 게이지\n부족",
    "mission_reset_1.png": "미션\n리셋",
    "mission_reset_2.png": "미션\n리셋",
    "notfriend.png": "친구만\n사용 가능",
    "od_limit.png": "발동 제한\n초과",
    "quest_unit_limit2.png": "유닛 제한 퀘스트 / 동행자 있음",
    "rareability_icon1.png": "이번 레어\n어빌리티",
    "rareability_icon2.png": "이번 레어\n어빌리티",
    "shop_bonus_limitedfirstpress.png": "첫 구매\n한정",
    "shop_bonus_limitedtimeoffer.png": "기간\n한정",
    "shop_bonus_special.png": "특별 기념",
    "shop_exptinfo_1.png": "EX 포인트\n상세",
    "shop_exptinfo_2.png": "EX 포인트\n상세",
    "skinoff.png": "스킨\n해제",
    "skinoff2.png": "스킨\n해제",
    "unavailable_summon.png": "소환 마법\n사용 불가",
    "unit_badge_rb_dropbonus.png": "드롭\n보너스",
    "unit_badge_rb_epbonus.png": "EP\n보너스",
    "unit_badge_rb_unitbonus.png": "보너스",
    "unit_badge_rb_unitbonus2.png": "보너스",
    "unit_bonds_releasecondition.png": "트러스트 마스터 보상을\n획득 후 해방",
    "unit_bondsup.png": "트러스트 UP!!",
    "unit_campaign_expup.png": "획득 EXP UP 중!",
    "unit_campaign_expup_mini.png": "EXP UP 중!",
    "unit_campaign_gilhalf.png": "강화 길 반액 중!",
    "unit_campaign_gilhalf_mini.png": "길 반액 중!",
    "unit_def_limitup_s.png": "방어 상한 UP!!",
    "unit_formation_limit.png": "금지 유닛",
    "unit_gachalabel_nvplus.png": "NV+\n각성 해방",
    "unit_mp_limitup_s.png": "MP 상한 UP!!",
    "unit_notequipped.png": "전용 장비\n미장착",
}

# 10 visually grouped 4x4 grids (160 items total)
P2B_SHEET_SPECS: list[tuple[str, int, int, list[str]]] = [
    # 01: Balloons & battle headlines (16)
    ("p2b_grid_01", 4, 4, [
        "ballon_limited_half_1.png", "ballon_limited_half_2.png",
        "balloon_half.png", "balloon_half_1.png",
        "balloon_half_2.png", "balloon_half_big.png",
        "battle_areaeffect_list_headline_0.png", "battle_areaeffect_list_headline_1.png",
        "battle_buff_list_headline_0.png", "battle_buff_list_headline_1.png",
        "battle_buff_list_headline_2.png", "battle_buff_list_headline_3.png",
        "battle_buff_list_headline_6.png", "battle_buff_list_headline_8.png",
        "battle_buff_list_headline_9.png", "battle_buff_list_headline_10.png",
    ]),
    # 02: Explore, Battle/Tower plates & Friend Performance (16)
    ("p2b_grid_02", 4, 4, [
        "battle_baloon_lbselect.png", "battle_chain_damage_mag_bg.png",
        "battle_multipleparty_replace_choosing.png",
        "battle_tower_change_party1.png", "battle_tower_change_party2.png",
        "bt_friend_support.png", "bt_ranking_plate1.png", "bt_ranking_plate2.png",
        "achieve_noreceipt.png", "achieve_receipt.png",
        "quest_mission_achieving.png", "badge_bonus.png",
        "explore_bonus_value_3.png", "explore_txt_exploring.png",
        "multipleparty_sortieunit_plate.png", "multipleparty_waitunit_plate.png",
    ]),
    # 03: Explore party/place/time + Friend support/performance (16)
    ("p2b_grid_03", 4, 4, [
        "explore_party.png", "explore_party1.png",
        "explore_party2.png", "explore_party3.png",
        "explore_party4.png", "explore_party5.png",
        "explore_place.png", "explore_time.png",
        "friend_performance_battle1.png", "friend_performance_battle2.png",
        "friend_performance_summons1.png", "friend_performance_summons2.png",
        "friend_performance_training1.png", "friend_performance_training2.png",
        "friend_support_enemy1st.png", "friend_support_enemy2nd.png",
    ]),
    # 04: Friend support/lv + Gacha info plates & balloons (16)
    ("p2b_grid_04", 4, 4, [
        "friend_support_event1st.png", "friend_support_event2nd.png",
        "friend_support_favorite.png", "friendlv_lvbg.png",
        "gacha_2ndannivticketinfo_1.png", "gacha_2ndannivticketinfo_2.png",
        "gacha_ad_balloon_count.png", "gacha_ad_balloon_time.png",
        "gacha_arenaticketinfo.png", "gacha_bondsinfo.png",
        "gacha_confirm_reward.png", "gacha_box_last.png",
        "gacha_ex_ticketinfo_1.png", "gacha_ex_ticketinfo_2.png",
        "gacha_info_1.png", "gacha_info_2.png",
    ]),
    # 05: Gacha tickets/stamp + Home icons (16)
    ("p2b_grid_05", 4, 4, [
        "gacha_lapisticketinfo_1.png", "gacha_lapisticketinfo_2.png",
        "gacha_selectticketinfo.png", "gacha_stepup_plate.png",
        "gacha_ticketinfo_1.png", "gacha_ticketinfo_2.png",
        "gacha_panel_stamp.png", "home_icon_spmission.png",
        "home_icon_adgacha.png", "home_icon_adgacha_off.png",
        "home_icon_breakthrough.png", "home_icon_darkvisions.png",
        "home_icon_darkvisions_2.png", "home_icon_darkvisionsabyss.png",
        "home_icon_limitedshop.png", "home_icon_monthlypass.png",
    ]),
    # 06: Home icons/submenu + Mission + Quest ranks + RunningEvent (16)
    ("p2b_grid_06", 4, 4, [
        "home_icon_monthlypass_2.png", "home_icon_news.png",
        "home_icon_ultimania.png", "home_submenu_mail_off.png",
        "home_submenu_mail_gold_1.png", "home_submenu_mail_gold_2.png",
        "home_submenu_mission_off.png", "runningevent_magiccircle.png",
        "mission_reset_1.png", "mission_reset_2.png",
        "runningevent_missioncheck_1.png", "runningevent_missioncheck_2.png",
        "quest_text_rank_bronz.png", "quest_text_rank_crystal.png",
        "sq_complete.png", "sq_current.png",
    ]),
    # 07: Shop badges/info + Unit badges/campaigns (16)
    ("p2b_grid_07", 4, 4, [
        "shop_bonus_limited.png", "shop_bonus_limitedfirstpress.png",
        "shop_bonus_limitedonceaday.png", "shop_bonus_limitedtimeoffer.png",
        "shop_bonus_special.png", "shop_exptinfo_1.png",
        "shop_exptinfo_2.png", "unit_gachalabel_nvplus.png",
        "unit_badge_rare.png", "unit_badge_rb_dropbonus.png",
        "unit_badge_rb_epbonus.png", "unit_badge_rb_unitbonus.png",
        "unit_badge_rb_unitbonus2.png", "unit_bonds_releasecondition.png",
        "unit_campaign_expup.png", "unit_campaign_expup_mini.png",
    ]),
    # 08: Unit plates/stamps + Skinoff (16)
    ("p2b_grid_08", 4, 4, [
        "unit_campaign_gilhalf.png", "unit_campaign_gilhalf_mini.png",
        "unit_equipment_limit.png", "unit_formation_limit.png",
        "unit_get_M.png", "unit_notequipped.png",
        "unit_sealed.png", "unit_ptpower_plate.png",
        "unit_partyload.png", "unit_partysave.png",
        "unit_visioncard_decorate_icon.png", "skinoff.png",
        "skinoff2.png", "party_save_icon1.png",
        "party_save_icon2.png", "moogleking_icon2.png",
    ]),
    # 09: 104x104 Icon buttons Group 1 (16)
    ("p2b_grid_09", 4, 4, [
        "paladia_icon1.png", "paladia_icon2.png",
        "playerinfo_icon1.png", "playerinfo_icon2.png",
        "progress_icon1.png", "progress_icon2.png",
        "quicksave_icon1.png", "quicksave_icon2.png",
        "raid_gacha_icon1.png", "raid_gacha_icon2.png",
        "rareability_icon1.png", "rareability_icon2.png",
        "rb_colosseum_icon1.png", "rb_colosseum_icon2.png",
        "rb_point_icon1.png", "rb_point_icon2.png",
    ]),
    # 10: 104x104 Icon buttons Group 2 (16)
    ("p2b_grid_10", 4, 4, [
        "rule_icon1.png", "rule_icon2.png",
        "settingequipment_icon1.png", "settingequipment_icon2.png",
        "sp_dungeon_icon1.png", "sp_dungeon_icon2.png",
        "stop_icon1.png", "stop_icon2.png",
        "townmenu_icon1.png", "townmenu_icon2.png",
        "unit_awakening_icon1.png", "unit_awakening_icon2.png",
        "worldchoice_icon_1.png", "worldchoice_icon_2.png",
        "worldmap_icon1.png", "worldmap_icon2.png",
    ]),
]

ICON_CAPTION_50 = {
    "home_icon_adgacha.png", "home_icon_adgacha_off.png",
    "home_icon_breakthrough.png", "home_icon_darkvisions.png",
    "home_icon_darkvisions_2.png", "home_icon_darkvisionsabyss.png",
    "home_icon_limitedshop.png", "home_icon_monthlypass.png",
    "home_icon_monthlypass_2.png", "home_icon_news.png",
    "home_icon_spmission.png", "home_icon_ultimania.png",
    "home_submenu_mail_gold_1.png", "home_submenu_mail_gold_2.png",
    "home_submenu_mail_off.png", "home_submenu_mission_off.png",
    "moogleking_icon2.png",
    "paladia_icon1.png", "paladia_icon2.png",
    "party_save_icon1.png", "party_save_icon2.png",
    "playerinfo_icon1.png", "playerinfo_icon2.png",
    "progress_icon1.png", "progress_icon2.png",
    "quicksave_icon1.png", "quicksave_icon2.png",
    "raid_gacha_icon1.png", "raid_gacha_icon2.png",
    "rareability_icon1.png", "rareability_icon2.png",
    "rb_colosseum_icon1.png", "rb_colosseum_icon2.png",
    "rb_point_icon1.png", "rb_point_icon2.png",
    "rule_icon1.png", "rule_icon2.png",
    "settingequipment_icon1.png", "settingequipment_icon2.png",
    "sp_dungeon_icon1.png", "sp_dungeon_icon2.png",
    "stop_icon1.png", "stop_icon2.png",
    "townmenu_icon1.png", "townmenu_icon2.png",
    "unit_awakening_icon1.png", "unit_awakening_icon2.png",
    "unit_gachalabel_nvplus.png",
    "worldchoice_icon_1.png", "worldchoice_icon_2.png",
    "worldmap_icon1.png", "worldmap_icon2.png",
}

EFFECT_19 = {
    "battle_multipleparty_replace_choosing.png",
    "explore_bonus_value_3.png",
    "explore_txt_exploring.png",
    "gacha_confirm_reward.png",
    "gacha_panel_stamp.png",
    "quest_text_rank_bronz.png",
    "quest_text_rank_crystal.png",
    "runningevent_magiccircle.png",
    "unit_campaign_expup.png",
    "unit_campaign_expup_mini.png",
    "unit_campaign_gilhalf.png",
    "unit_campaign_gilhalf_mini.png",
    "unit_equipment_limit.png",
    "unit_formation_limit.png",
    "unit_get_M.png",
    "unit_notequipped.png",
    "unit_sealed.png",
}

SEMI_TRANSPARENT_PLATES = {
    "battle_chain_damage_mag_bg.png",
    "bt_ranking_plate1.png",
    "skinoff.png",
    "skinoff2.png",
    "unit_badge_rare.png",
    "unit_badge_rb_dropbonus.png",
    "unit_badge_rb_epbonus.png",
    "unit_badge_rb_unitbonus.png",
    "unit_badge_rb_unitbonus2.png",
    "unit_bonds_releasecondition.png",
    "unit_partyload.png",
    "unit_partysave.png",
    "unit_visioncard_decorate_icon.png",
}

SERIES_HEIGHT_OVERRIDE_P2B: list[tuple[str, int]] = [
    ("ballon_limited_half_", 15),
    ("balloon_half.png", 17),
    ("balloon_half_", 16),
    ("battle_areaeffect_list_headline_", 16),
    ("battle_buff_list_headline_", 16),
    ("battle_tower_change_party", 22),
    ("bt_ranking_plate", 20),
    ("explore_party", 21),
    ("explore_place", 21),
    ("explore_time", 21),
    ("friend_performance_", 18),
    ("friend_support_", 18),
    ("friendlv_lvbg", 16),
    ("gacha_2ndannivticketinfo_", 16),
    ("gacha_ad_balloon_", 17),
    ("gacha_arenaticketinfo", 16),
    ("gacha_bondsinfo", 16),
    ("gacha_ex_ticketinfo_", 16),
    ("gacha_info_", 16),
    ("gacha_lapisticketinfo_", 16),
    ("gacha_selectticketinfo", 16),
    ("gacha_ticketinfo_", 16),
    ("home_icon_", 12),
    ("home_submenu_", 13),
    ("mission_reset_", 16),
    ("moogleking_icon2", 16),
    ("multipleparty_", 16),
    ("paladia_icon", 16),
    ("party_save_icon", 16),
    ("playerinfo_icon", 16),
    ("progress_icon", 16),
    ("quicksave_icon", 16),
    ("raid_gacha_icon", 16),
    ("rareability_icon", 14),
    ("rb_colosseum_icon", 16),
    ("rb_point_icon", 16),
    ("rule_icon", 16),
    ("runningevent_magiccircle", 24),
    ("runningevent_missioncheck_", 22),
    ("settingequipment_icon", 16),
    ("shop_bonus_limited", 14),
    ("shop_bonus_special", 19),
    ("shop_exptinfo_", 16),
    ("skinoff", 16),
    ("sp_dungeon_icon", 16),
    ("sq_", 18),
    ("stop_icon", 16),
    ("townmenu_icon", 16),
    ("unit_awakening_icon", 16),
    ("unit_badge_rare", 18),
    ("unit_badge_rb_", 14),
    ("unit_bonds_releasecondition", 16),
    ("unit_campaign_", 16),
    ("unit_equipment_limit", 18),
    ("unit_formation_limit", 18),
    ("unit_gachalabel_nvplus", 16),
    ("unit_get_M", 28),
    ("unit_notequipped", 18),
    ("unit_partyload", 22),
    ("unit_partysave", 22),
    ("unit_ptpower_plate", 18),
    ("unit_sealed", 26),
    ("unit_visioncard_decorate_icon", 16),
    ("worldchoice_icon_", 16),
    ("worldmap_icon", 16),
]


def _render_vector_text(
    text: str,
    w: int,
    h: int,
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
        line_gap_px=line_gap_px,
    )
    sh_m = stroke_m.transform((w, h), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.0))
    sh_m = Image.eval(sh_m, lambda p: int(p * shadow_alpha))
    return B.alpha_composite_all(
        B.make_solid_layer((0, 0, 0), sh_m),
        B.make_solid_layer(stroke_rgb, stroke_m),
        B.make_vertical_gradient(w, h, top_rgb, bot_rgb, fill_m),
    )


def _sample_gradient_rgb(im: Image.Image, x0: int = 0) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Sample clean top/bot foreground glyph RGB from JP original."""
    arr = np.array(im.convert("RGBA"))[:, x0:, :]
    bright = (arr[:, :, 3] > 200) & (arr[:, :, :3].max(axis=2) > 130)
    ys, _ = np.where(bright)
    if len(ys) < 4:
        return (248, 248, 250), (220, 224, 232)
    ymid = (ys.min() + ys.max()) / 2.0
    row_grid = np.arange(arr.shape[0])[:, None]
    top_px = arr[bright & (row_grid <= ymid), :3]
    bot_px = arr[bright & (row_grid >= ymid), :3]
    t = tuple(int(v) for v in np.median(top_px, axis=0)) if len(top_px) else (248, 248, 250)
    b = tuple(int(v) for v in np.median(bot_px, axis=0)) if len(bot_px) else t
    return t, b


def _inpaint_inner_box(arr: np.ndarray, x0: int, y0: int, x1: int, y1: int, sample_cols: list[int]) -> np.ndarray:
    """Reconstruct horizontally uniform plate interior row-by-row from clean side columns."""
    out = arr.copy()
    clean_strip = arr[y0:y1, sample_cols, :]
    row_med = np.median(clean_strip, axis=1).astype(np.uint8)
    out[y0:y1, x0:x1, :] = row_med[:, None, :]
    return out


def _synthesize_local_68(cat_by_name: dict, manifest: dict, ocr_by_name: dict, unit_rev: dict) -> None:
    """Deterministically synthesize all 68 local template/vector sprites and pin to manifest."""
    count = 0

    def _pin(fn: str, im: Image.Image, ko: str, origin: str = "p2b_local_vector") -> None:
        nonlocal count
        dst = LABELS_DIR / fn
        im.save(dst)
        P1.update_manifest_file(manifest, fn, dst, ko, origin)
        count += 1

    # 1. 19 Gacha box tabs
    for fn in LOCAL_SYNTH_68:
        if not fn.startswith("gacha_boxtab_"):
            continue
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        arr = np.array(jp)
        num = fn.split("_")[3]
        ko = f"{num} 박스"
        is_active = fn.endswith("_1.png")
        sample_cols = list(range(16, 25)) + list(range(111, 120))
        if is_active:
            clean_arr = _inpaint_inner_box(arr, 18, 13, 118, 50, sample_cols)
            base = Image.fromarray(clean_arr, "RGBA")
            txt = _render_vector_text(
                ko, 136, 64,
                font_px=20.0, top_rgb=(255, 255, 255), bot_rgb=(232, 238, 245),
                stroke_rgb=(10, 14, 16), stroke_px=2.0, weight=850,
                max_width_ratio=0.68, y_center_ratio=0.50,
            )
            base.alpha_composite(txt, (0, 0))
            _pin(fn, base, ko, "p2b_boxtab_vector")
        else:
            s2 = list(range(12, 21)) + list(range(109, 118))
            clean_arr = _inpaint_inner_box(arr, 14, 10, 116, 40, s2)
            base = Image.fromarray(clean_arr, "RGBA")
            txt = _render_vector_text(
                ko, 130, 50,
                font_px=18.0, top_rgb=(238, 242, 245), bot_rgb=(210, 216, 224),
                stroke_rgb=(12, 16, 18), stroke_px=1.6, weight=820,
                max_width_ratio=0.68, y_center_ratio=0.50, shadow_alpha=0.5,
            )
            base.alpha_composite(txt, (0, 0))
            _pin(fn, base, ko, "p2b_boxtab_vector")

    # 2. 9 Quest warning triangle labels (preserve left triangle x<25 and exact top/bot RGB gradient)
    quest_9 = [fn for fn in LOCAL_SYNTH_68 if fn.startswith(("quest_limit", "quest_unit_limit", "quest_unavailable_"))]
    for fn in quest_9:
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        w, h = jp.size
        _, ko = R.resolve_texts(fn, cat_by_name.get(fn), manifest, ocr_by_name, unit_rev)
        ko = P2B_KO_OVERRIDE.get(fn, ko).replace(" / ", "\n")
        top_rgb, bot_rgb = _sample_gradient_rgb(jp, x0=34)
        jp_a = np.array(jp)[:, :, 3]
        opaq_cols = np.where(jp_a.max(axis=0) > 20)[0]
        tx0 = int(opaq_cols[0]) if len(opaq_cols) else 0
        tri_w = 21 if fn == "quest_unit_limit2.png" else 19
        tri = FC._trim_alpha_bbox(jp.crop((tx0, 0, tx0 + tri_w, h)), thresh=12)
        txt = FC._trim_alpha_bbox(
            _render_vector_text(
                ko.replace("\n", " / "),
                w - tri.width - 8,
                h,
                font_px=14.0 if len(ko) < 15 else 13.0,
                top_rgb=top_rgb,
                bot_rgb=bot_rgb,
                stroke_rgb=(10, 10, 12),
                stroke_px=1.8,
                weight=850,
                tracking_px=-0.5,
                max_width_ratio=0.96,
                y_center_ratio=0.50,
            ),
            thresh=12,
        )
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        x0 = 4 if fn == "quest_unit_limit2.png" else 2
        out.alpha_composite(tri, (x0, (h - tri.height) // 2))
        out.alpha_composite(txt, (x0 + tri.width + 2, (h - txt.height) // 2))
        _pin(fn, out, ko, "p2b_quest_vector")

    # 3. 8 Battle red unavailable overlay labels
    red_8 = ["attackonly.png", "lack_limit.png", "lack_mp.png", "lack_summon.png", "notfriend.png", "od_limit.png", "silence.png", "unavailable_summon.png"]
    for fn in red_8:
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        w, h = jp.size
        _, ko = R.resolve_texts(fn, cat_by_name.get(fn), manifest, ocr_by_name, unit_rev)
        ko = P2B_KO_OVERRIDE.get(fn, ko)
        n_lines = len(ko.split("\n"))
        fpx = 18.0 if fn == "attackonly.png" else (21.0 if n_lines == 1 else 18.5)
        out = _render_vector_text(
            ko,
            w,
            h,
            font_px=fpx,
            top_rgb=(255, 130, 142),
            bot_rgb=(232, 34, 52),
            stroke_rgb=(14, 0, 4),
            stroke_px=2.1,
            weight=860,
            tracking_px=-0.5,
            max_width_ratio=0.90,
            y_center_ratio=0.50,
            line_gap_px=2.0,
            shadow_alpha=0.75,
        )
        _pin(fn, out, ko, "p2b_red_unavailable_vector")

    # 4. 17 Pure / strip text labels
    # 4a. unit_ff3.png -> exact white FF III from jp_orig
    jp_ff3 = R.resolve_jp_image("unit_ff3.png", cat_by_name.get("unit_ff3.png")).convert("RGBA")
    _pin("unit_ff3.png", jp_ff3, "FFIII", "p2b_jp_keep_en")

    # 4b. mypage_stamina_gauge.png (250x28): keep right empty gauge box x >= 47
    jp_sg = R.resolve_jp_image("mypage_stamina_gauge.png", cat_by_name.get("mypage_stamina_gauge.png")).convert("RGBA")
    sg_arr = np.array(jp_sg)
    sg_arr[:, :47, :] = 0
    out_sg = Image.fromarray(sg_arr, "RGBA")
    txt_sg = _render_vector_text(
        "체력", 45, 28,
        font_px=15.0, top_rgb=(176, 248, 255), bot_rgb=(110, 218, 245),
        stroke_rgb=(6, 16, 24), stroke_px=1.8, weight=860, max_width_ratio=0.92,
    )
    out_sg.alpha_composite(txt_sg, (1, 0))
    _pin("mypage_stamina_gauge.png", out_sg, "체력", "p2b_strip_vector")

    pure_15_specs = [
        ("common_label_shiftoff.png", "시프트 전", 13.5, (255, 198, 210), (242, 134, 158), (22, 6, 12), 1.6),
        ("dic_totalkillnum.png", "누적 토벌 수", 15.0, (255, 206, 60), (240, 146, 0), (20, 8, 0), 1.8),
        ("home_text_monthlypass.png", "먼슬리\n패스", 15.0, (255, 250, 224), (235, 226, 178), (12, 10, 6), 1.8),
        ("rb_medalnum.png", "장", 18.0, (255, 255, 255), (225, 232, 242), (10, 12, 16), 2.0),
        ("spd_time_day.png", "일", 15.5, (255, 255, 255), (225, 232, 242), (10, 12, 16), 1.6),
        ("sq_label_episode1.png", "에피소드", 22.0, (192, 188, 196), (146, 140, 148), (16, 14, 18), 1.8),
        ("sq_label_quest1.png", "퀘스트", 22.0, (192, 188, 196), (146, 140, 148), (16, 14, 18), 1.8),
        ("sq_label_quest2.png", "퀘스트", 22.0, (255, 255, 255), (232, 242, 255), (18, 42, 118), 2.2),
        ("thenumberof_area.png", "에어리어 수", 17.5, (255, 206, 44), (242, 150, 0), (18, 8, 0), 1.8),
        ("thenumberof_stage.png", "스테이지 수", 17.5, (255, 206, 44), (242, 150, 0), (18, 8, 0), 1.8),
        ("unit_chara_label_activeskill2.png", "SKILL 대상", 14.5, (148, 230, 255), (68, 186, 238), (6, 16, 26), 1.8),
        ("unit_ffreisiki.png", "FF 영식", 21.0, (255, 255, 255), (236, 240, 248), (10, 12, 16), 2.0),
        ("unit_label_activeskill.png", "발동 중", 13.0, (255, 198, 48), (242, 140, 0), (20, 8, 0), 1.6),
        ("unit_label_limit_break.png", "한돌", 13.0, (238, 168, 48), (192, 114, 0), (20, 8, 0), 1.6),
        ("unit_lvup_info.png", "남음", 11.5, (255, 255, 255), (235, 240, 245), (10, 12, 16), 1.4),
    ]
    for fn, ko, fpx, top_c, bot_c, st_c, spx in pure_15_specs:
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        # For sq_label_*keep subtle dark strip or transparent clean vector
        out = _render_vector_text(
            ko, jp.width, jp.height,
            font_px=fpx, top_rgb=top_c, bot_rgb=bot_c, stroke_rgb=st_c, stroke_px=spx,
            weight=860, max_width_ratio=0.88, y_center_ratio=0.50,
        )
        _pin(fn, out, ko, "p2b_pure_vector")

    # 5. 15 Separable icon/frame badges
    # 5a. explore_bn_lock_openlabel (340x46) & spd_bn_lock_openlabel (370x50)
    for fn, keep_x, end_x, ko in [
        ("explore_bn_lock_openlabel.png", 103, 298, "으로 개방할 수 있습니다"),
        ("spd_bn_lock_openlabel.png", 118, 328, "으로 개방할 수 있습니다"),
    ]:
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        arr = np.array(jp)
        w, h = jp.size
        # Keep top/bottom silver rails 100% intact; fill ONLY interior text rows [14:h-8] per column from clean row y=10
        row_clean = np.median(arr[9:13, keep_x:end_x, :], axis=0).astype(np.uint8)
        arr[14 : h - 8, keep_x:end_x, :] = row_clean[None, :, :]
        base = Image.fromarray(arr, "RGBA")
        txt = _render_vector_text(
            ko, w - keep_x - 16, h,
            font_px=19.0, top_rgb=(255, 255, 255), bot_rgb=(236, 240, 248),
            stroke_rgb=(8, 10, 14), stroke_px=1.6, weight=850, max_width_ratio=0.96, y_center_ratio=0.52,
        )
        base.alpha_composite(txt, (keep_x + 2, 0))
        _pin(fn, base, ko, "p2b_lock_banner_vector")

    # 5b. eg_base_number_of_materials.png (226x36): keep right '/' & dark strip, replace x=12..140
    jp_eg = R.resolve_jp_image("eg_base_number_of_materials.png", cat_by_name.get("eg_base_number_of_materials.png")).convert("RGBA")
    arr_eg = np.array(jp_eg)
    clean_eg = np.median(arr_eg[:, 128:150, :], axis=1).astype(np.uint8)
    arr_eg[:, 12:142, :] = clean_eg[:, None, :]
    out_eg = Image.fromarray(arr_eg, "RGBA")
    txt_eg = _render_vector_text(
        "필요 소재", 128, 36,
        font_px=20.0, top_rgb=(255, 206, 48), bot_rgb=(244, 152, 0),
        stroke_rgb=(18, 8, 0), stroke_px=1.8, weight=860, max_width_ratio=0.92,
    )
    out_eg.alpha_composite(txt_eg, (10, 0))
    _pin("eg_base_number_of_materials.png", out_eg, "필요 소재", "p2b_strip_vector")

    # 5c. gacha_select_ticketbg.png (224x60)
    jp_gs = R.resolve_jp_image("gacha_select_ticketbg.png", cat_by_name.get("gacha_select_ticketbg.png")).convert("RGBA")
    arr_gs = np.array(jp_gs)
    gap1 = np.median(arr_gs[:, 150:160, :], axis=1).astype(np.uint8)
    arr_gs[:, 14:154, :] = gap1[:, None, :]
    gap2 = np.median(arr_gs[:, 192:202, :], axis=1).astype(np.uint8)
    arr_gs[:, 160:196, :] = gap2[:, None, :]
    out_gs = Image.fromarray(arr_gs, "RGBA")
    out_gs.alpha_composite(_render_vector_text(
        "필요 티켓 수", 140, 60,
        font_px=19.0, top_rgb=(255, 246, 92), bot_rgb=(240, 224, 48),
        stroke_rgb=(16, 12, 0), stroke_px=1.8, weight=860, max_width_ratio=0.94,
    ), (12, 0))
    out_gs.alpha_composite(_render_vector_text(
        "장", 36, 60,
        font_px=19.0, top_rgb=(255, 255, 255), bot_rgb=(235, 240, 245),
        stroke_rgb=(12, 12, 16), stroke_px=1.8, weight=860, max_width_ratio=0.90,
    ), (160, 0))
    _pin("gacha_select_ticketbg.png", out_gs, "필요 티켓 수 / 장", "p2b_strip_vector")

    # 5d. quest_point_bg.png & quest_ranking_bg.png (306x58)
    for fn, ko in [("quest_point_bg.png", "개인 달성 pt"), ("quest_ranking_bg.png", "현재 순위")]:
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        arr = _inpaint_inner_box(np.array(jp), 12, 10, 166, 48, list(range(175, 255)))
        out = Image.fromarray(arr, "RGBA")
        txt = _render_vector_text(
            ko, 152, 58,
            font_px=19.0, top_rgb=(176, 232, 255), bot_rgb=(110, 198, 242),
            stroke_rgb=(8, 16, 24), stroke_px=1.6, weight=850, max_width_ratio=0.92,
        )
        out.alpha_composite(txt, (12, 0))
        _pin(fn, out, ko, "p2b_plate_vector")

    # 5e. mission_plate_challenge_perioddisplay.png & _upper_limit.png (248x32)
    for fn, ko in [
        ("mission_plate_challenge_perioddisplay.png", "기간 한정"),
        ("mission_plate_challenge_upper_limit.png", "상한 변경"),
    ]:
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        arr = _inpaint_inner_box(np.array(jp), 10, 5, 140, 27, list(range(150, 230)))
        out = Image.fromarray(arr, "RGBA")
        txt = _render_vector_text(
            ko, 118, 32,
            font_px=17.5, top_rgb=(248, 214, 110), bot_rgb=(218, 166, 56),
            stroke_rgb=(18, 10, 0), stroke_px=1.6, weight=850, max_width_ratio=0.90,
        )
        out.alpha_composite(txt, (10, 0))
        _pin(fn, out, ko, "p2b_plate_vector")

    # 5f. unit_bondsup.png (112x48), unit_def_limitup_s.png (128x48), unit_mp_limitup_s.png (128x48)
    for fn, ax_cx, bot_col, ko in [
        ("unit_bondsup.png", 86, (96, 224, 198), "트러스트 UP!!"),
        ("unit_def_limitup_s.png", 100, (130, 210, 255), "방어 상한 UP!!"),
        ("unit_mp_limitup_s.png", 100, (148, 232, 92), "MP 상한 UP!!"),
    ]:
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        w, h = jp.size
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        # Draw clean 4x-antialiased glowing upward lime-green arrow on right side (zero UP!! JP ghost)
        s_arrow = Image.new("RGBA", (w * 4, h * 4), (0, 0, 0, 0))
        ad = ImageDraw.Draw(s_arrow)
        cx, cy_top, cy_bot = ax_cx * 4, 4 * 4, (h - 4) * 4
        poly = [
            (cx, cy_top),
            (cx + 56, cy_top + 60),
            (cx + 26, cy_top + 60),
            (cx + 26, cy_bot),
            (cx - 26, cy_bot),
            (cx - 26, cy_top + 60),
            (cx - 56, cy_top + 60),
        ]
        ad.polygon(poly, fill=(46, 204, 64, 210), outline=(18, 92, 24, 220))
        out.alpha_composite(s_arrow.resize((w, h), Image.Resampling.LANCZOS), (0, 0))
        txt = _render_vector_text(
            ko, w, h,
            font_px=19.0, top_rgb=(255, 255, 255), bot_rgb=bot_col,
            stroke_rgb=(8, 16, 14), stroke_px=2.0, weight=860, max_width_ratio=0.94,
        )
        out.alpha_composite(txt, (0, 0))
        _pin(fn, out, ko, "p2b_arrow_badge_vector")

    # 5g. unit_list_skin.png (26x26): preserve glossy blue circle rim, render centered white '스킨'
    jp_sk = R.resolve_jp_image("unit_list_skin.png", cat_by_name.get("unit_list_skin.png")).convert("RGBA")
    arr_sk = np.array(jp_sk)
    yy, xx = np.ogrid[:26, :26]
    inner_circle = ((xx - 12.5) ** 2 + (yy - 12.5) ** 2) <= 8.2 ** 2
    arr_sk[inner_circle] = np.array([16, 120, 206, 255], dtype=np.uint8)
    out_sk = Image.fromarray(arr_sk, "RGBA")
    out_sk.alpha_composite(_render_vector_text(
        "스킨", 26, 26,
        font_px=10.5, top_rgb=(255, 255, 255), bot_rgb=(240, 246, 255),
        stroke_rgb=(10, 48, 108), stroke_px=1.0, weight=860, tracking_px=-0.8,
        max_width_ratio=0.84, shadow_alpha=0.4,
    ), (0, 0))
    _pin("unit_list_skin.png", out_sk, "스킨", "p2b_badge_vector")

    # 5h. battle_icon_buff_{magic,mind} & battle_icon_debuff_defense_2 (36x36)
    for fn, ko, fill_col, st_col in [
        ("battle_icon_buff_magic.png", "마", (10, 74, 42, 255), (0, 42, 18)),
        ("battle_icon_buff_mind.png", "정", (10, 74, 42, 255), (0, 42, 18)),
        ("battle_icon_debuff_defense_2.png", "방", (72, 42, 8, 255), (36, 16, 0)),
    ]:
        jp = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
        arr = np.array(jp)
        # Clear bright white JP character inside left shield [x=4..20, y=6..28]
        bright_char = (arr[:, :, 0] > 165) & (arr[:, :, 1] > 165) & (arr[:, :, 2] > 155)
        zone = np.zeros((36, 36), dtype=bool)
        zone[6:29, 3:21] = True
        erase = (bright_char & zone).astype(np.uint8)
        erase = cv2.dilate(erase, np.ones((3, 3), np.uint8)) > 0
        arr[erase & zone] = np.array(fill_col, dtype=np.uint8)
        out = Image.fromarray(arr, "RGBA")
        txt = _render_vector_text(
            ko, 18, 24,
            font_px=15.0, top_rgb=(255, 255, 255), bot_rgb=(242, 248, 245),
            stroke_rgb=st_col, stroke_px=1.5, weight=880, max_width_ratio=0.90,
        )
        out.alpha_composite(txt, (3, 6))
        _pin(fn, out, ko, "p2b_buff_icon_vector")

    assert count == 68, f"Expected 68 local synth items, got {count}"
    print(f"Synthesized & pinned {count} local P2-B sprites into {LABELS_DIR}.")


def _classify_p2b_kind(fn: str) -> str:
    if fn in EFFECT_19:
        return "effect"
    if fn in ICON_CAPTION_50:
        return "icon_caption"
    return "plate"


def _measure_p2b_target_h(fn: str, im: Image.Image) -> int:
    for prefix, ov_h in SERIES_HEIGHT_OVERRIDE_P2B:
        if fn.startswith(prefix) or fn == prefix:
            return ov_h
    return P2.measure_p2_target_jp_h(fn, im)


def _cell_extra_instruction(fn: str, kind: str) -> str:
    if fn.startswith(("ballon_limited_half_", "balloon_half_")):
        return "keep right Moogle character 100% intact; replace speech bubble JP text with crisp dark-brown text on cream bubble"
    if fn.startswith("unit_badge_rb_"):
        return "replace ONLY the Japanese text on the LEFT side before '+'; keep '+' and '%' on the right 100% untouched"
    if fn == "runningevent_magiccircle.png":
        return "keep left glowing cyan magic circle 100% intact; replace/place crisp white-cyan glowing Korean `까지` at the right edge (`x=72%..98%, y=35%..80%`)"
    if fn.startswith(("gacha_2ndannivticketinfo_", "gacha_ex_ticketinfo_", "gacha_ticketinfo_", "shop_exptinfo_")):
        return "keep plate border & ticket icon intact; replace top label with 1st line and bottom-right teal/green button text `詳細` with `상세`"
    if fn in ("gacha_ad_balloon_count.png", "gacha_stepup_plate.png"):
        return "keep left icon & numeric blank gap (`   회!`/`   주!`) so game digits overlay cleanly; do NOT invent numbers"
    if fn == "quest_text_rank_crystal.png" or fn == "quest_text_rank_bronz.png":
        return "keep exact metallic 3D bevel, shine & thick dark navy/blue/gold outline against `#22262E` bg"
    if kind == "icon_caption":
        return "keep upper icon artwork 100% intact pixel-for-pixel; replace ONLY bottom caption text on `#22262E` / transparent bg (no rectangular box)"
    if kind == "effect":
        return "floating badge/effect text over `#22262E`: preserve ribbons, burst shapes, outlines & colors cleanly"
    return "keep banner plate, frame borders, inner artwork & transparent spacing 100% intact; replace ONLY Japanese text"


def prepare_all() -> None:
    _, cat_by_name, manifest, ocr_by_name, unit_rev = R.load_lookups()
    P2B_GRIDS_DIR.mkdir(parents=True, exist_ok=True)

    _synthesize_local_68(cat_by_name, manifest, ocr_by_name, unit_rev)
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    all_ai: list[str] = []
    for sheet_id, cols, rows, items in P2B_SHEET_SPECS:
        assert len(items) == cols * rows == 16
        cell_w = CANVAS_W // cols
        cell_h = CANVAS_H // rows
        pad_x = int(round(cell_w * 0.10))
        pad_y = int(round(cell_h * 0.14))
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
            all_ai.append(fn)
            r = idx // cols + 1
            c = idx % cols + 1
            entry = cat_by_name.get(fn)
            jp = R.resolve_jp_image(fn, entry).convert("RGBA")
            ja, ko = R.resolve_texts(fn, entry, manifest, ocr_by_name, unit_rev)
            ko = P2B_KO_OVERRIDE.get(fn, ko)
            kind = _classify_p2b_kind(fn)
            target_jp_h = _measure_p2b_target_h(fn, jp)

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
                "row": r, "col": c, "name": fn, "ja": ja, "ko": ko, "kind": kind,
                "orig_size": [jp.width, jp.height],
                "target_jp_h": target_jp_h, "target_grid_h": target_grid_h, "h_pct": h_pct,
                "cell_box": [cx0, cy0, cell_w, cell_h], "paste_box": [px, py, nw, nh],
            })
            ja_s = ja.replace("\n", " / ")
            ko_s = ko.replace("\n", " / ")
            prompt_lines.append(
                f"- Row {r}, Col {c} (`{fn}`, {jp.width}x{jp.height}): replace `{ja_s}` with `{ko_s}` | "
                f"FONT HEIGHT LOCK: {target_grid_h}px on 1536 sheet ({target_jp_h}px native = {h_pct}% of height) | {_cell_extra_instruction(fn, kind)}"
            )

        sheet_path = P2B_GRIDS_DIR / f"{sheet_id}.png"
        meta_path = P2B_GRIDS_DIR / f"{sheet_id}_meta.json"
        prompt_path = P2B_GRIDS_DIR / f"{sheet_id}_prompt.txt"
        canvas.convert("RGB").save(sheet_path)
        meta_path.write_text(json.dumps({
            "sheet_id": sheet_id, "cols": cols, "rows": rows,
            "canvas": [CANVAS_W, CANVAS_H], "cells": meta_cells,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        header = (
            f"Edit the 1536x1536 4x4 sprite sheet `{sheet_path}` to localize Japanese UI text in all 16 cells into clean Korean FFBE UI typography.\n\n"
            "STRICT RULES:\n"
            "1. Keep the exact 4x4 grid geometry, `#22262E` slate background, `#485060` divider lines, and exact positions & borders of every plate/icon intact.\n"
            "2. NEVER insert literal `/` characters where `/` separates top/bottom or 2-line strings below.\n"
            "3. Enforce consistent font sizes matching each FONT HEIGHT LOCK across paired states (`1`/`2`, `_off`/`_on`), and keep all borders/icons/moogles untouched.\n\n"
            "CELL SPECIFICATIONS:\n"
        )
        prompt_path.write_text(header + "\n".join(prompt_lines) + "\n", encoding="utf-8")

    assert len(all_ai) == 160 and len(set(all_ai)) == 160
    print(f"Prepared 10 AI grids covering {len(all_ai)} sprites in {P2B_GRIDS_DIR}.")


def _extract_semi_transparent_plate(crop_rgb: np.ndarray, jp_arr: np.ndarray) -> Image.Image:
    """Apply JP outer border alpha + smoothed base plate interior alpha + opaque foreground text alpha."""
    jp_a = jp_arr[:, :, 3].copy()
    # Compute smooth baseline plate interior alpha by morphological opening/minimum away from opaque text strokes
    bg_a = cv2.erode(jp_a, np.ones((11, 11), np.uint8))
    # Combine: near outer border keep jp_a, inside keep at least bg_a
    # Detect foreground KO text/stroke pixels where crop_rgb differs significantly from local smooth background
    med_rgb = cv2.medianBlur(crop_rgb, 15).astype(np.float32)
    diff = np.linalg.norm(crop_rgb.astype(np.float32) - med_rgb, axis=2)
    fg = diff > 22.0
    fg = cv2.dilate(fg.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0

    out_a = bg_a.copy()
    # Outer edge band (within 4px of jp_a > 10 transition) preserves jp_a
    outside = (jp_a <= 12)
    edge_band = cv2.dilate(outside.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    edge_band = edge_band & (jp_a > 12)
    out_a[edge_band] = jp_a[edge_band]
    out_a[fg & (jp_a > 24)] = np.maximum(out_a[fg & (jp_a > 24)], 250)
    out_a[outside] = 0
    return Image.fromarray(np.dstack([crop_rgb, out_a]), "RGBA")


def extract_p2b_sprite(
    fn: str,
    cell_rgb: np.ndarray,
    paste_box_rel: tuple[int, int, int, int],
    jp: Image.Image,
    kind: str,
) -> Image.Image:
    px, py, nw, nh = paste_box_rel
    jp_arr = np.array(jp)
    jp_w, jp_h = jp.size

    # runningevent_magiccircle.png는 소환진 무늬 때문에 이 배치에서 제외한다(slice_completed의 건너뛰기 참고).

    if kind == "effect":
        return P1.extract_sprite_generic(fn, cell_rgb, paste_box_rel, jp, "effect")

    if kind == "icon_caption":
        # Lock upper icon cleanly without ghost JP alpha below cut_ratio
        ch, cw = cell_rgb.shape[:2]
        border_pixels = np.concatenate([
            cell_rgb[:10, :40].reshape(-1, 3),
            cell_rgb[:10, -40:].reshape(-1, 3),
            cell_rgb[-10:, :40].reshape(-1, 3),
            cell_rgb[-10:, -40:].reshape(-1, 3),
        ], axis=0)
        bg_med = np.median(border_pixels, axis=0).astype(np.float32)

        if fn.startswith("home_icon_adgacha"):
            cut_ratio = 0.40
        elif fn.startswith("rareability_icon") or fn in ("home_icon_ultimania.png", "home_icon_limitedshop.png"):
            cut_ratio = 0.44
        elif fn == "unit_gachalabel_nvplus.png":
            cut_ratio = 0.50
        elif fn.startswith("home_icon_"):
            cut_ratio = 0.48
        else:
            cut_ratio = 0.56
        cut_y = int(round(jp_h * cut_ratio))
        base_arr = np.array(
            Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jp_w, jp_h), Image.Resampling.LANCZOS).convert("RGBA")
        )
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

        base_arr[:cut_y, :, :] = jp_arr[:cut_y, :, :]
        base_arr[cut_y : cut_y + use_h, :, :] = in_arr[:use_h, :, :]
        if cut_y + use_h < jp_h:
            base_arr[cut_y + use_h :, :, :] = 0
        return Image.fromarray(base_arr, "RGBA")

    # plate mode: direct paste_box resize + optional JP locks & ghost-free alpha
    crop_rgb = np.array(
        Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jp_w, jp_h), Image.Resampling.LANCZOS).convert("RGB")
    )
    if fn in SEMI_TRANSPARENT_PLATES:
        res_im = _extract_semi_transparent_plate(crop_rgb, jp_arr)
    else:
        res_arr = np.dstack([crop_rgb, jp_arr[:, :, 3]])
        res_im = Image.fromarray(res_arr, "RGBA")

    arr = np.array(res_im)
    if fn in ("ballon_limited_half_1.png", "ballon_limited_half_2.png"):
        arr[32:, 106:, :] = jp_arr[32:, 106:, :]
    elif fn.startswith("balloon_half_") and fn != "balloon_half.png":
        arr[44:, 98:, :] = jp_arr[44:, 98:, :]
    elif fn in ("unit_badge_rb_epbonus.png", "unit_badge_rb_dropbonus.png"):
        arr[:, 57:, :] = jp_arr[:, 57:, :]
    elif fn in ("unit_badge_rb_unitbonus.png", "unit_badge_rb_unitbonus2.png"):
        arr[:, 62:, :] = jp_arr[:, 62:, :]
    elif fn == "shop_bonus_special.png":
        arr[48:, :, :] = jp_arr[48:, :, :]
    return Image.fromarray(arr, "RGBA")


def find_grid_output(sheet_id: str) -> Path | None:
    for ext in ("png", "jpg", "jpeg"):
        p = P2B_GRIDS_DIR / f"{sheet_id}_output.{ext}"
        if p.exists():
            return p
    hits = sorted(ARTIFACT_DIR.glob(f"{sheet_id}_output*.*"), key=lambda x: x.stat().st_mtime, reverse=True)
    return hits[0] if hits else None


def slice_completed() -> None:
    _, cat_by_name, manifest, _, _ = R.load_lookups()
    sliced = 0
    for sheet_id, cols, rows, _ in P2B_SHEET_SPECS:
        out_p = find_grid_output(sheet_id)
        if not out_p:
            print(f"[SKIP] No output image yet for {sheet_id}")
            continue
        meta_doc = json.loads((P2B_GRIDS_DIR / f"{sheet_id}_meta.json").read_text(encoding="utf-8"))
        gen_im = Image.open(out_p).convert("RGB")
        if gen_im.size != (CANVAS_W, CANVAS_H):
            gen_im = gen_im.resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)
        gen_arr = np.array(gen_im)

        for cell in meta_doc["cells"]:
            fn = cell["name"]
            if fn == "runningevent_magiccircle.png":
                # 소환진 무늬가 핵심인 그림이라 AI 시트로 덮으면 평판+`까지`만 남아 손상된다(2026-11-17 재발).
                # translations/ui-ko/sprites/labels/runningevent_magiccircle.png(git HEAD 복구본)를 그대로 둔다.
                continue
            gx0, gy0, gcw, gch = cell["cell_box"]
            px, py, nw, nh = cell["paste_box"]
            cell_rgb = gen_arr[gy0 : gy0 + gch, gx0 : gx0 + gcw]
            jp_im = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
            res = extract_p2b_sprite(fn, cell_rgb, (px - gx0, py - gy0, nw, nh), jp_im, _classify_p2b_kind(fn))
            dst = LABELS_DIR / fn
            res.save(dst)
            P1.update_manifest_file(manifest, fn, dst, cell["ko"], f"ai_grid_{sheet_id}")
            sliced += 1

    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Sliced & pinned {sliced} AI sprites into {LABELS_DIR}.")


def render_review_sheets() -> list[Path]:
    _, cat_by_name, manifest, ocr_by_name, unit_rev = R.load_lookups()
    all_names = sorted(set(LOCAL_SYNTH_68) | {fn for _, _, _, items in P2B_SHEET_SPECS for fn in items})
    records = [
        R.make_record(i, fn, cat_by_name.get(fn), manifest, ocr_by_name, unit_rev)
        for i, fn in enumerate(all_names, 1)
    ]
    paths = R.render_paginated_sheets(
        records,
        "29_p2b_plates_and_badges",
        f"29. [2순위 완료 ②] A_label_overlay 배경판·배지·아이콘 보정 ({len(records)}종)",
        "좌: JP 원본 | 우: 신규 한글 (AI 타일 일괄 160종 + 로컬 정밀 보정 68종)",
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
