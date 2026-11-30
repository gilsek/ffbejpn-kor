#!/usr/bin/env python3
"""Batch Priority 1 AI grid pipeline: prepare 16 font-size-locked grids and slice outputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_remaining_sprite_sheets as R  # noqa: E402
import build_style_benchmark as B  # noqa: E402

SHEETS_DIR = ROOT / "build/out/button_sprites/sheets"
P1_GRIDS_DIR = SHEETS_DIR / "p1_grids"
FLAT_BACKUP_DIR = ROOT / "build/out/button_sprites/step5_flat_backup"
SLICED_TEST_DIR = SHEETS_DIR / "ai_grid_test_sliced"
LABELS_DIR = ROOT / "translations/ui-ko/sprites/labels"
MANIFEST_PATH = ROOT / "translations/ui-ko/sprites/labels_manifest.json"
ARTIFACT_DIR = Path(
    r"C:\Users\USER\.gemini\antigravity\brain\af0e94c4-9f1d-4fec-9bee-6455d436e2b0"
)

# Summon tabs are FFBE / FF SERIES / COLLAB (build/make_stepup_tab_label.py, user decision 2026-11-16).
# The AI grid slices must not overwrite them with the JP meaning (유료/무료/교환소).
PROTECTED_LABELS = {
    "gacha_tab_pay_1.png", "gacha_tab_pay_2.png",
    "gacha_tab_free_1.png", "gacha_tab_free_2.png",
    "gacha_tab_exchange_1.png", "gacha_tab_exchange_2.png",
}

CANVAS_W = 1536
CANVAS_H = 1536
BG_RGB = (34, 38, 46)
GRID_RGB = (72, 80, 96)

PLAIN_31_IN_S21 = {
    "eg_breakthrough_large.png",
    "eg_difficulty.png",
    "eg_difficulty_large.png",
    "eg_text_unitbonus.png",
    "eg_text_unitbonusrule.png",
    "explore_period_extension.png",
    "expt_accumulated.png",
    "expt_earn.png",
    "home_raid_full.png",
    "home_raid_info.png",
    "libra_label_weakweapon.png",
    "mission_sp_text_achieve.png",
    "mission_sp_text_item_count.png",
    "mogmeter_info.png",
    "mypage_stamina_full.png",
    "mypage_stamina_info.png",
    "quest_raid_full.png",
    "quest_raid_info.png",
    "quest_raid_stamina_large.png",
    "quest_running_totalstamina.png",
    "quest_story.png",
    "rb_rate.png",
    "rb_rewards.png",
    "result_txt_attribute_attack_defense.png",
    "result_txt_dead.png",
    "spd_time_hour.png",
    "unit_ffbewotv.png",
    "unit_rating_attribute_damage_up.png",
    "unit_rating_chain_down.png",
    "unit_rating_chain_up.png",
    "unit_rating_elementchain_down.png",
}

ALREADY_DONE_12 = {
    "cre_status_complete.png",
    "explore_txt_return.png",
    "expt_achieved.png",
    "gacha_executed.png",
    "home_label_cp.png",
    "rb_winningstreak.png",
    "unit_saleonly.png",
    "achieve_tab_total_1.png",
    "achieve_tab_achieve_1.png",
    "gacha_boxtab_red_2_1.png",
    "quest_button_raid_ranking1.png",
    "quest_button_mission_details1.png",
}

# Series font height overrides (native JP pixel height) so sibling states/tabs share identical font scale
SERIES_HEIGHT_OVERRIDE: list[tuple[str, int]] = [
    ("achieve_tab_", 19),   # _1=19..20, _2=17..19 -> keep consistent
    ("battle_multipleparty_tab_", 20),
    ("gacha_tab_", 20),
    ("quest_tab_raid_", 20),
    ("quest_tab_wave_", 20),
    ("quest_tab_", 19),
    ("rb_tabbutton_", 19),
    ("shop_tab_", 20),
    ("sort_tab_", 22),
    ("spd_tab_", 19),
    ("unit_tab_", 19),
    ("cre_status_", 26),
    ("battle_result_", 19),
    ("unit_btn9_text_", 18),
    ("battle_buff_", 22),
    ("battle_com_target", 22),
    ("battle_multipleparty_decision_", 24),
    ("battle_multipleparty_reset_", 24),
    ("battle_multipleparty_shift_", 22),
    ("cre_button_", 22),
    ("eg_button_", 26),
    ("rb_button_detail", 20),
    ("rb_button_", 18),
    ("unit_tower_button_", 21),
    ("gacha_detial_log_btn", 18),
    ("gacha_reward_detial_btn", 19),
    ("shop_bonus_balloon_button", 19),
    ("quest_button_mission_details", 18),
    ("quest_button_raid_ranking", 17),
    ("unit_arena_party", 18),
    ("unit_eg_party", 18),
    ("unit_explore_party", 18),
    ("unit_forbidden_ability", 18),
    ("unit_rb_ngunit", 18),
    ("unit_sameunit_limit", 18),
    ("unit_trust_mismatch", 18),
    ("unit_btn_ex_ability", 14),
    ("unit_btn_normal_ability", 14),
    ("battle_com_item_", 22),
    ("battle_com_magic_", 22),
    ("battle_com_quest_", 22),
    ("commonR_btnDiamondM_", 14),
    ("event_optionbutton", 26),
    ("libra_close_btn", 26),
    ("gacha_btn_ad_free", 20),
    ("gacha_btn_visioncard_", 16),
    ("gacha_btn_", 13),
    ("middlebutton_", 22),
    ("unit_slot_button_", 12),
    ("quest_ev_btn_party_or", 20),
]

# Translation normalization overrides for 2-line / compact fit on small badges
KO_OVERRIDE: dict[str, str] = {
    "ability_bonus.png": "어빌리티\nBONUS!",
    "friend_bonus.png": "친구\nBONUS!",
    "friendlv_exevo_bonus.png": "EX 각성\nBONUS!!",
    "unit_btn9_text_statussupport_1.png": "능력치\n보조",
    "unit_btn9_text_statussupport_2.png": "능력치\n보조",
    "quest_button_raid_ranking2.png": "랭킹\n상세",
    "gacha_btn_raritymax_info_normal.png": "MAX 각성\n스테이터스",
    "gacha_btn_raritymax_info_on.png": "MAX 각성\n스테이터스",
    "gacha_btn_sptrust_normal.png": "슈퍼 트러스트\n마스터",
    "gacha_btn_sptrust_on.png": "슈퍼 트러스트\n마스터",
    "gacha_btn_trust_normal.png": "트러스트\n마스터",
    "gacha_btn_trust_on.png": "트러스트\n마스터",
    "gacha_btn_lbmovie_normal.png": "CG 무비\n재생",
    "gacha_btn_lbmovie_on.png": "CG 무비\n재생",
    "gacha_btn_ad_free.png": "영상 시청으로\n소환!",
    "sort_tab_categoryfilter_s_off.png": "카테고리\n필터",
    "sort_tab_categoryfilter_s_on.png": "카테고리\n필터",
    "unit_btn_ex_ability.png": "EX 어빌리티",
    "unit_btn_ex_ability_2.png": "EX 어빌리티",
    "unit_btn_normal_ability.png": "일반 어빌리티",
    "unit_btn_normal_ability_2.png": "일반 어빌리티",
    "unit_tower_button_party1_off.png": "파티 1",
    "unit_tower_button_party1_on.png": "파티 1",
    "unit_tower_button_party2_off.png": "파티 2",
    "unit_tower_button_party2_on.png": "파티 2",
    "unit_tower_button_party3_off.png": "파티 3",
    "unit_tower_button_party3_on.png": "파티 3",
    "gacha_reward_detial_btn1.png": "현재 보상 상세는 여기\n박스          /",
    "gacha_reward_detial_btn2.png": "현재 보상 상세는 여기\n박스          /",
}

SHEET_SPECS: list[tuple[str, int, int, str, list[str]]] = [
    # Group 1: s21 effect / glow / bar items (56 items, 4 sheets)
    (
        "p1_s21_01", 4, 4, "s21",
        [
            "cre_status_creating.png", "cre_status_empty.png",
            "explore_txt_start.png", "gacha_executed_exchange.png",
            "quest_label_lock_rtg.png", "ability_bonus.png",
            "friend_bonus.png", "friendlv_exevo_bonus.png",
            "battle_result_all.png", "battle_result_complex.png",
            "battle_result_etc.png", "battle_result_magic.png",
            "battle_result_physics.png", "eg_acquire.png",
            "eg_text_eventdate.png", "campaign_time_hour.png",
        ],
    ),
    (
        "p1_s21_02", 2, 8, "s21",
        [
            "rb_arenapt.png", "rb_bonus.png",
            "rb_period.png", "rb_rankingpt.png",
            "rb_result_arenapt.png", "rb_result_bonus.png",
            "rb_result_rankingpt.png", "rb_result_unitbonus.png",
            "rb_unitbonus.png", "result_txt_1turndamage.png",
            "shop_campaign_bonusup.png", "shop_campaign_expt.png",
            "unit_label_unacquired.png", "unit_label_unique.png",
            "unit_chara_label_activeskill.png", "mission_sp_textmoogle.png",
        ],
    ),
    (
        "p1_s21_03", 3, 4, "s21",
        [
            "unit_btn9_text_buttlesupport_1.png", "unit_btn9_text_buttlesupport_2.png",
            "unit_btn9_text_magic_1.png", "unit_btn9_text_magic_2.png",
            "unit_btn9_text_special_1.png", "unit_btn9_text_special_2.png",
            "unit_btn9_text_statussupport_1.png", "unit_btn9_text_statussupport_2.png",
            "mypage_rankup_info.png", "result_rankup_info.png",
            "sq_label_episode2.png", "battle_txt_wac.png",
        ],
    ),
    (
        "p1_s21_04", 2, 6, "s21",
        [
            "unit_arena_party.png", "unit_eg_party.png",
            "unit_explore_party.png", "unit_forbidden_ability.png",
            "unit_rb_ngunit.png", "unit_sameunit_limit.png",
            "unit_trust_mismatch.png", "unit_chara_label_unitfix.png",
            "colo_roundpoint.png", "colo_roundpoint_big.png",
            "colo_nextpoint.png", "eg_getcoin.png",
        ],
    ),
    # Group 2: ctab (92 items, 6 sheets)
    (
        "p1_ctab_01", 2, 7, "ctab",
        [
            "achieve_tab_achieve_2.png", "achieve_tab_arena_1.png",
            "achieve_tab_arena_2.png", "achieve_tab_colosseum_1.png",
            "achieve_tab_colosseum_2.png", "achieve_tab_enemy_1.png",
            "achieve_tab_enemy_2.png", "achieve_tab_quest_1.png",
            "achieve_tab_quest_2.png", "achieve_tab_total_2.png",
            "battle_multipleparty_tab_sortie_1.png", "battle_multipleparty_tab_sortie_2.png",
            "battle_multipleparty_tab_wait_1.png", "battle_multipleparty_tab_wait_2.png",
        ],
    ),
    (
        "p1_ctab_02", 2, 8, "ctab",
        [
            "gacha_tab_exchange_1.png", "gacha_tab_exchange_2.png",
            "gacha_tab_free_1.png", "gacha_tab_free_2.png",
            "gacha_tab_pay_1.png", "gacha_tab_pay_2.png",
            "quest_tab_enemy1st_1.png", "quest_tab_enemy1st_2.png",
            "quest_tab_enemy2nd_1.png", "quest_tab_enemy2nd_2.png",
            "quest_tab_event1st_1.png", "quest_tab_event1st_2.png",
            "quest_tab_event2nd_1.png", "quest_tab_event2nd_2.png",
            "quest_tab_favorite_1.png", "quest_tab_favorite_2.png",
        ],
    ),
    (
        "p1_ctab_03", 2, 8, "ctab",
        [
            "quest_tab_raid_achievement_fee_off.png", "quest_tab_raid_achievement_fee_on.png",
            "quest_tab_raid_ranking_reward_off.png", "quest_tab_raid_ranking_reward_on.png",
            "quest_tab_wave_challenge_off.png", "quest_tab_wave_challenge_on.png",
            "quest_tab_wave_normal_off.png", "quest_tab_wave_normal_on.png",
            "shop_tab_buylapis_off.png", "shop_tab_buylapis_on.png",
            "shop_tab_specialshop_off.png", "shop_tab_specialshop_on.png",
            "spd_tab_enemy1.png", "spd_tab_enemy2.png",
            "spd_tab_event1.png", "spd_tab_event2.png",
        ],
    ),
    (
        "p1_ctab_04", 4, 4, "ctab",
        [
            "spd_tab_special1.png", "spd_tab_special2.png",
            "spd_tab_training1.png", "spd_tab_training2.png",
            "spd_tab_trial1.png", "spd_tab_trial2.png",
            "sort_tab_categoryfilter_s_off.png", "sort_tab_categoryfilter_s_on.png",
            "sort_tab_filter_1.png", "sort_tab_filter_2.png",
            "sort_tab_filter_s_off.png", "sort_tab_filter_s_on.png",
            "sort_tab_sort_1.png", "sort_tab_sort_2.png",
            "sort_tab_sort_s_off.png", "sort_tab_sort_s_on.png",
        ],
    ),
    (
        "p1_ctab_05", 2, 6, "ctab",
        [
            "rb_tabbutton_monthly1.png", "rb_tabbutton_monthly2.png",
            "rb_tabbutton_monthly_reward1.png", "rb_tabbutton_monthly_reward2.png",
            "rb_tabbutton_reward1.png", "rb_tabbutton_reward2.png",
            "rb_tabbutton_rule1.png", "rb_tabbutton_rule2.png",
            "rb_tabbutton_weekly1.png", "rb_tabbutton_weekly2.png",
            "rb_tabbutton_weekly_reward1.png", "rb_tabbutton_weekly_reward2.png",
        ],
    ),
    (
        "p1_ctab_06", 3, 6, "ctab",
        [
            "unit_tab_all_1.png", "unit_tab_all_2.png",
            "unit_tab_awakening_1.png", "unit_tab_awakening_2.png",
            "unit_tab_classupprism_transform_1.png", "unit_tab_classupprism_transform_2.png",
            "unit_tab_fragment_transform_1.png", "unit_tab_fragment_transform_2.png",
            "unit_tab_gilchange_1.png", "unit_tab_gilchange_2.png",
            "unit_tab_normal_1.png", "unit_tab_normal_2.png",
            "unit_tab_nvcoin_transform_1.png", "unit_tab_nvcoin_transform_2.png",
            "unit_tab_other_1.png", "unit_tab_other_2.png",
            "unit_tab_trustcoin_transform_1.png", "unit_tab_trustcoin_transform_2.png",
        ],
    ),
    # Group 3: bbaked (90 items, 6 sheets)
    (
        "p1_bbaked_01", 4, 4, "bbaked",
        [
            "battle_buff_releasetarget_btn1.png", "battle_buff_releasetarget_btn2.png",
            "battle_buff_settarget_btn1.png", "battle_buff_settarget_btn2.png",
            "battle_com_item_btn1.png", "battle_com_item_btn2.png",
            "battle_com_magic_btn1.png", "battle_com_magic_btn2.png",
            "battle_com_quest_btn1.png", "battle_com_quest_btn2.png",
            "battle_com_targetmonster_btn1.png", "battle_com_targetmonster_btn2.png",
            "battle_com_targetparty_btn1.png", "battle_com_targetparty_btn2.png",
            "battle_com_targetrival_btn1.png", "battle_com_targetrival_btn2.png",
        ],
    ),
    (
        "p1_bbaked_02", 4, 4, "bbaked",
        [
            "battle_multipleparty_decision_btn1.png", "battle_multipleparty_decision_btn2.png",
            "battle_multipleparty_reset_btn1.png", "battle_multipleparty_reset_btn2.png",
            "battle_multipleparty_shift_btn1.png", "battle_multipleparty_shift_btn2.png",
            "commonR_btnDiamondM_all_reset_off.png", "commonR_btnDiamondM_anotherworld-off.png",
            "commonR_btnDiamondM_home-off.png", "commonR_btnDiamondM_howtoplay-off.png",
            "commonR_btnDiamondM_sealeddungeon-off.png", "event_optionbutton1.png",
            "event_optionbutton2.png", "libra_close_btn1.png",
            "libra_close_btn2.png",
        ],
    ),
    (
        "p1_bbaked_03", 2, 7, "bbaked",
        [
            "cre_button_ability1.png", "cre_button_ability2.png",
            "cre_button_blacksmith1.png", "cre_button_blacksmith2.png",
            "cre_button_prepare1.png", "cre_button_prepare2.png",
            "eg_button_depart1.png", "eg_button_depart2.png",
            "eg_button_select_eg1.png", "eg_button_select_eg2.png",
            "eg_button_to_battle1.png", "eg_button_to_battle2.png",
            "quest_ev_btn_party_or1.png", "quest_ev_btn_party_or2.png",
        ],
    ),
    (
        "p1_bbaked_04", 4, 4, "bbaked",
        [
            "gacha_btn_lbmovie_normal.png", "gacha_btn_lbmovie_on.png",
            "gacha_btn_notice_normal.png", "gacha_btn_notice_on.png",
            "gacha_btn_raritymax_info_normal.png", "gacha_btn_raritymax_info_on.png",
            "gacha_btn_ratio_normal.png", "gacha_btn_ratio_on.png",
            "gacha_btn_sptrust_normal.png", "gacha_btn_sptrust_on.png",
            "gacha_btn_trust_normal.png", "gacha_btn_trust_on.png",
            "gacha_btn_visioncard_normal.png", "gacha_btn_visioncard_on.png",
            "gacha_btn_ad_free.png",
        ],
    ),
    (
        "p1_bbaked_05", 4, 4, "bbaked",
        [
            "rb_button_detail1.png", "rb_button_detail2.png",
            "rb_button_friend1.png", "rb_button_friend2.png",
            "rb_button_oneself1.png", "rb_button_oneself2.png",
            "rb_button_ranker1.png", "rb_button_ranker2.png",
            "quest_button_mission_details2.png", "quest_button_raid_ranking2.png",
            "middlebutton_acquired.png", "middlebutton_lackgil.png",
            "unit_slot_button_violet1.png", "unit_slot_button_violet2.png",
        ],
    ),
    (
        "p1_bbaked_06", 2, 8, "bbaked",
        [
            "unit_btn_ex_ability.png", "unit_btn_ex_ability_2.png",
            "unit_btn_normal_ability.png", "unit_btn_normal_ability_2.png",
            "unit_tower_button_party1_off.png", "unit_tower_button_party1_on.png",
            "unit_tower_button_party2_off.png", "unit_tower_button_party2_on.png",
            "unit_tower_button_party3_off.png", "unit_tower_button_party3_on.png",
            "gacha_detial_log_btn1.png", "gacha_detial_log_btn2.png",
            "gacha_reward_detial_btn1.png", "gacha_reward_detial_btn2.png",
            "shop_bonus_balloon_button1.png", "shop_bonus_balloon_button2.png",
        ],
    ),
]


def classify_extract_kind(fn: str, im: Image.Image) -> str:
    if fn.startswith((
        "achieve_tab_", "battle_multipleparty_tab_", "gacha_tab_", "quest_tab_",
        "rb_tabbutton_", "shop_tab_", "sort_tab_", "spd_tab_", "unit_tab_",
        "battle_buff_", "battle_com_target", "battle_multipleparty_decision_",
        "battle_multipleparty_reset_", "battle_multipleparty_shift_",
        "cre_button_", "eg_button_", "event_optionbutton", "gacha_btn_visioncard_",
        "gacha_detial_log_btn", "gacha_reward_detial_btn", "libra_close_btn",
        "quest_button_", "quest_ev_btn_", "rb_button_",
        "shop_bonus_balloon_button", "unit_slot_button_", "unit_tower_button_",
        "battle_com_item_", "battle_com_magic_", "battle_com_quest_",
        "unit_btn_ex_", "unit_btn_normal_",
    )):
        return "plate"
    if fn.startswith(("commonR_btnDiamondM_", "gacha_btn_")):
        return "icon_caption"
    if fn.startswith((
        "unit_arena_party", "unit_eg_party", "unit_explore_party", "unit_forbidden_ability",
        "unit_rb_ngunit", "unit_sameunit_limit", "unit_trust_mismatch",
        "unit_chara_label_unitfix", "colo_", "eg_getcoin",
    )):
        return "bar_label"
    return "effect"


def measure_target_jp_h(fn: str, im: Image.Image) -> int:
    for prefix, override_h in SERIES_HEIGHT_OVERRIDE:
        if fn.startswith(prefix):
            return override_h
    arr = np.array(im)
    ys, _ = np.where(arr[:, :, 3] > 80)
    if len(ys) == 0:
        return max(12, im.height // 2)
    span_h = int(ys.max() - ys.min() + 1)
    if im.height <= 42:
        return max(12, min(span_h, int(round(im.height * 0.72))))
    return max(14, min(span_h, int(round(im.height * 0.56))))


def update_manifest_file(manifest: dict, name: str, path: Path, translation: str, source: str) -> None:
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    w, h = Image.open(path).size
    manifest[name] = {
        "translation": translation,
        "sha256": sha,
        "source": source,
        "name": name,
        "size": [w, h],
    }


def prepare_all() -> None:
    catalog, cat_by_name, manifest, ocr_by_name, unit_rev = R.load_lookups()

    # 1a. Restore 31 plain white/cyan items in s21 from step5_flat_backup
    restored_plain = 0
    for fn in sorted(PLAIN_31_IN_S21):
        src = FLAT_BACKUP_DIR / fn
        dst = LABELS_DIR / fn
        assert src.exists(), f"Missing step5_flat_backup for plain item: {fn}"
        shutil.copyfile(src, dst)
        _, ko = R.resolve_texts(fn, cat_by_name.get(fn), manifest, ocr_by_name, unit_rev)
        update_manifest_file(
            manifest,
            fn,
            dst,
            ko or (manifest.get(fn, {}).get("translation", "")),
            "render_step5_pure_and_twoline",
        )
        restored_plain += 1

    # 1b. Copy the 12 verified AI grid test sprites into labels/
    copied_12 = 0
    for fn in sorted(ALREADY_DONE_12):
        src = SLICED_TEST_DIR / fn
        dst = LABELS_DIR / fn
        assert src.exists(), f"Missing sliced test sprite: {src}"
        shutil.copyfile(src, dst)
        _, ko = R.resolve_texts(fn, cat_by_name.get(fn), manifest, ocr_by_name, unit_rev)
        update_manifest_file(
            manifest,
            fn,
            dst,
            KO_OVERRIDE.get(fn, ko),
            "ai_grid_batch_test_v2",
        )
        copied_12 += 1

    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Restored {restored_plain} plain s21 items + installed {copied_12} test sprites into labels/.")

    # 2. Build all 16 Priority 1 grid sheets
    P1_GRIDS_DIR.mkdir(parents=True, exist_ok=True)
    all_seen: list[str] = []
    for sheet_id, cols, rows, grp, items in SHEET_SPECS:
        assert len(items) <= cols * rows, f"{sheet_id} has {len(items)} > {cols*rows}"
        cell_w = CANVAS_W // cols
        cell_h = CANVAS_H // rows
        pad_x = max(18, int(round(cell_w * 0.06)))
        pad_y = max(18, int(round(cell_h * 0.14)))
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
            ko = KO_OVERRIDE.get(fn, ko)
            kind = classify_extract_kind(fn, jp)
            target_jp_h = measure_target_jp_h(fn, jp)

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

            meta_cells.append(
                {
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
                }
            )
            ja_s = ja.replace("\n", " / ")
            ko_s = ko.replace("\n", " / ")
            extra = ""
            if fn.startswith("gacha_reward_detial_btn"):
                extra = "keep blue plate & black bottom number box gap intact; replace line 1 with `현재 보상 상세는 여기` and replace ONLY `ボックス` on line 2 with `박스` keeping empty dark slot and `/` intact"
            elif fn.startswith("shop_bonus_balloon_button"):
                extra = "keep wide yellow speech balloon empty on left; replace ONLY tiny `詳細` next to magnifying glass on bottom-right button with `상세`"
            elif fn.startswith("unit_tower_button_"):
                extra = "keep crossed-swords emblem on left and glowing metallic plate intact; replace ONLY `パーティ1/2/3` with `파티 1/2/3` (do NOT render sword icon as text)"
            elif fn.startswith("unit_slot_button_violet"):
                extra = "keep empty violet panel intact; replace ONLY tiny yellow badge `保存済` at top-right corner with `저장 완료`"
            elif kind == "plate":
                extra = "keep button plate, borders, filigree, icons & highlights 100% intact"
            elif kind == "icon_caption":
                extra = "keep upper icon/emblem 100% intact; replace only bottom caption text preserving glow & outline"
            elif kind == "bar_label":
                extra = "keep bar/underline/shadow backing intact; match original style, glow & vertical placement"
            else:
                extra = "preserve exact neon glow, double outline, metallic gradient, tilt & shadow effects"
            prompt_lines.append(
                f"- Row {r}, Col {c} (`{fn}`, {jp.width}x{jp.height}): replace `{ja_s}` with `{ko_s}` | "
                f"FONT HEIGHT LOCK: {target_grid_h}px on 1536 sheet ({target_jp_h}px native = {h_pct}% of height) | {extra}"
            )

        sheet_path = P1_GRIDS_DIR / f"{sheet_id}.png"
        meta_path = P1_GRIDS_DIR / f"{sheet_id}_meta.json"
        prompt_path = P1_GRIDS_DIR / f"{sheet_id}_prompt.txt"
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
            f"Edit the existing {cols}x{rows} grid sprite sheet image at `{sheet_path}` in-place to localize ONLY "
            f"the Japanese text in all {len(items)} populated cells into clean, crisp Korean FFBE mobile RPG UI typography "
            f"with STRICT FONT-SIZE UNIFORMITY, and save the edited image to `{P1_GRIDS_DIR / (sheet_id + '_output.png')}`.\n\n"
            "STRICT RULES:\n"
            f"1. Keep exact {cols}x{rows} square 1:1 grid structure (1536x1536 or exact proportional 1:1 aspect), exact `#22262E` dark slate background, exact `#485060` grid divider lines, and exact sprite positions/scales in each cell. Leave empty bottom-right cells (if any) solid `#22262E`.\n"
            "2. NEVER shrink font height for longer Korean strings: keep the EXACT specified FONT HEIGHT LOCK (`%` of sprite height / px on sheet) and match identical font height across paired states (`1`/`2`, `off`/`on`, `normal`/`on`) and same-height button series; condense horizontal width/tracking slightly if needed.\n"
            "3. Preserve 100% of original icons, metallic borders, corner filigree, neon glows, double outlines, drop shadows, gradients, and angles.\n\n"
            "CELL-BY-CELL SPECIFICATIONS:\n"
        )
        prompt_path.write_text(header_prompt + "\n".join(prompt_lines) + "\n", encoding="utf-8")

    assert len(all_seen) == 238, f"Expected 238 grid items, got {len(all_seen)}"
    assert len(set(all_seen)) == 238, "Duplicate item in SHEET_SPECS"
    print(f"Prepared all {len(SHEET_SPECS)} grids covering {len(all_seen)} unique sprites in {P1_GRIDS_DIR}.")


def fn_is_112x48_badge(jp_w: int, jp_h: int) -> bool:
    return jp_w == 112 and jp_h == 48


def _extract_ability_orb_button(
    cell_rgb: np.ndarray,
    paste_box_rel: tuple[int, int, int, int],
    jp: Image.Image,
    bg_med: np.ndarray,
) -> Image.Image:
    """Keep round JP orb emblem at 1:1 and composite unclipped wide bottom caption."""
    px, py, nw, nh = paste_box_rel
    ch, cw = cell_rgb.shape[:2]
    jp_w, jp_h = jp.size
    base_arr = np.array(jp.convert("RGBA"))
    base_arr[72:, :, :] = 0
    base = Image.fromarray(base_arr, "RGBA")

    y0 = py + int(round(nh * 0.68))
    y1 = min(ch, py + nh + 14)
    x0 = max(0, px - 54)
    x1 = min(cw, px + nw + 54)
    cap = cell_rgb[y0:y1, x0:x1].astype(np.float32)
    diff = np.linalg.norm(cap - bg_med[None, None, :], axis=2)
    alpha = np.clip((diff - 12.0) / 28.0 * 255.0, 0.0, 255.0)
    res = np.zeros((cap.shape[0], cap.shape[1], 4), dtype=np.uint8)
    res[:, :, :3] = np.clip(cap, 0, 255).astype(np.uint8)
    res[:, :, 3] = alpha.astype(np.uint8)
    cap_rgba = Image.fromarray(res, "RGBA")
    bbox = cap_rgba.getbbox()
    if bbox:
        cap_t = cap_rgba.crop(bbox)
        scale = jp_w / nw
        nh_cap = max(1, int(round(cap_t.height * scale)))
        nw_cap = min(100, max(1, int(round(cap_t.width * scale))))
        cap_rz = cap_t.resize((nw_cap, nh_cap), Image.Resampling.LANCZOS)
        dst_x = (jp_w - nw_cap) // 2
        dst_y = min(jp_h - nh_cap, int(round(0.68 * jp_h)) + int(round(bbox[1] * scale)))
        base.alpha_composite(cap_rz, (dst_x, dst_y))
    return base


def _render_violet_slot_badge(fn: str, jp: Image.Image) -> Image.Image:
    """Keep JP violet panel 1:1 and draw crisp native Korean badge text."""
    arr = np.array(jp.convert("RGBA"))
    sub = arr[13:27, 244:286]
    ym = (sub[:, :, 0] > 150) & (sub[:, :, 1] > 140) & (sub[:, :, 2] < 130)
    bg_est = np.median(sub[~ym, :3], axis=0).astype(np.uint8)
    arr[14:27, 244:285, :3] = bg_est
    arr[14:27, 244:285, 3] = 255
    im = Image.fromarray(arr, "RGBA")
    dr = ImageDraw.Draw(im)
    font_v = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 10)
    txt = "저장완료"
    tb = dr.textbbox((0, 0), txt, font=font_v)
    tx = (244 + 285) // 2 - (tb[0] + tb[2]) // 2
    ty = (14 + 27) // 2 - (tb[1] + tb[3]) // 2
    fg_col = (255, 240, 0, 255) if fn == "unit_slot_button_violet1.png" else (255, 255, 128, 255)
    dr.text((tx, ty), txt, font=font_v, fill=fg_col)
    return im


def _render_shop_balloon_button(fn: str, jp: Image.Image) -> Image.Image:
    """Keep JP balloon and magnifying glass 1:1 and draw crisp native Korean caption."""
    arr = np.array(jp.convert("RGBA"))
    for y in range(22, 42):
        c0 = arr[y, 512, :3].astype(float)
        c1 = arr[y, 535, :3].astype(float)
        c2 = arr[y, 557, :3].astype(float)
        for x in range(513, 557):
            if x <= 535:
                t = (x - 512) / (535 - 512)
                val = (1 - t) * c0 + t * c1
            else:
                t = (x - 535) / (557 - 535)
                val = (1 - t) * c1 + t * c2
            arr[y, x, :3] = np.clip(val, 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, "RGBA")
    dr = ImageDraw.Draw(im)
    font_b = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 16)
    tb = dr.textbbox((0, 0), "상세", font=font_b)
    tx = 535 - (tb[0] + tb[2]) // 2
    ty = 31 - (tb[1] + tb[3]) // 2
    stroke_col = (12, 48, 70, 220) if fn == "shop_bonus_balloon_button1.png" else (85, 165, 205, 220)
    dr.text((tx, ty), "상세", font=font_b, fill=(255, 255, 255, 255), stroke_width=1, stroke_fill=stroke_col)
    return im


def _build_crisp_diamond_sprite(fn: str, jp: Image.Image, ko: str) -> Image.Image:
    """Reconstruct text-free diamond plate from JP top symmetry + render 4x vector KO caption."""
    jp_w, jp_h = jp.size
    jp_arr = np.array(jp.convert("RGBA"))
    a = jp_arr[:, :, 3].copy()
    widths = [(y, (a[y, :] > 20).sum()) for y in range(int(jp_h * 0.25), int(jp_h * 0.60))]
    cy = max(widths, key=lambda x: x[1])[0]
    diam_a = a.copy()
    for y in range(cy + 1, jp_h):
        my = 2 * cy - y
        diam_a[y, :] = np.minimum(a[y, :], a[my, :]) if 0 <= my < jp_h else 0

    inside_diam = (diam_a > 20).astype(np.uint8)
    dist_edge = cv2.distanceTransform(inside_diam, cv2.DIST_L2, 3)

    lines = ko.split("\n")
    is_on = fn.endswith("_on.png")
    if jp_w >= 100:
        y_cut = 59
        cap_y0 = 57
        cap_h = 28
        font_px = 15.5
        stroke_px = 2.2
        bot_tip_y = 84
    elif len(lines) == 2:
        y_cut = int(round(jp_h * 0.43))
        cap_y0 = int(round(jp_h * (0.38 if "lbmovie" in fn else 0.40)))
        cap_h = jp_h - cap_y0 - 2
        font_px = 12.6
        stroke_px = 2.1
        bot_tip_y = int(round(jp_h * 0.70))
    else:
        y_cut = int(round(jp_h * 0.52))
        cap_y0 = int(round(jp_h * 0.47))
        cap_h = jp_h - cap_y0 - 4
        font_px = 14.2
        stroke_px = 2.1
        bot_tip_y = int(round(jp_h * 0.70))

    rgb = jp_arr[:, :, :3].copy()
    r, g, b = rgb[:, :, 0].astype(int), rgb[:, :, 1].astype(int), rgb[:, :, 2].astype(int)
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    warm_bright = (lum > 105) & (r >= b - 15)
    dark_stroke = (lum < 50) & (b < 78)
    txt_zone = np.zeros((jp_h, jp_w), dtype=np.uint8)
    txt_zone[y_cut : bot_tip_y + 4, :] = (
        (warm_bright[y_cut : bot_tip_y + 4, :] | dark_stroke[y_cut : bot_tip_y + 4, :])
        & (diam_a[y_cut : bot_tip_y + 4, :] > 10)
    ).astype(np.uint8)
    inpaint_mask = cv2.dilate(txt_zone, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))

    for y in range(y_cut, jp_h):
        my = max(0, min(jp_h - 1, 2 * cy - y))
        for x in range(jp_w):
            if diam_a[y, x] > 0 and (dist_edge[y, x] <= 7.0 or y >= bot_tip_y) and my < y_cut:
                rgb[y, x] = jp_arr[my, x, :3]
                inpaint_mask[y, x] = 0

    inpainted_rgb = cv2.inpaint(rgb, inpaint_mask, inpaintRadius=3, flags=cv2.INPAINT_TELEA)
    base_arr = np.dstack([inpainted_rgb, diam_a])
    base = Image.fromarray(base_arr, "RGBA")

    fill_m, stroke_m, _ = B.render_text_mask_hr(
        ko,
        jp_w,
        cap_h,
        font_px=font_px,
        weight=850,
        tracking_px=-0.6,
        max_width_ratio=0.96,
        y_center_ratio=0.50,
        stroke_px=stroke_px,
        line_gap_px=1.0,
    )
    sh_m = stroke_m.transform((jp_w, cap_h), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.0))
    sh_m = Image.eval(sh_m, lambda p: int(p * 0.80))
    sh_layer = B.make_solid_layer((0, 0, 0), sh_m)
    st_layer = B.make_solid_layer((10, 10, 12), stroke_m)
    top_col = (195, 190, 175) if is_on else (255, 252, 236)
    bot_col = (158, 150, 132) if is_on else (228, 214, 180)
    fc_layer = B.make_vertical_gradient(jp_w, cap_h, top_col, bot_col, fill_m)
    txt_im = B.alpha_composite_all(sh_layer, st_layer, fc_layer)
    base.alpha_composite(txt_im, (0, cap_y0))
    return base


def extract_sprite_generic(
    fn: str,
    cell_rgb: np.ndarray,
    paste_box_rel: tuple[int, int, int, int],
    jp: Image.Image,
    kind: str,
    ko: str = "",
) -> Image.Image:
    px, py, nw, nh = paste_box_rel
    ch, cw = cell_rgb.shape[:2]

    border_pixels = np.concatenate([
        cell_rgb[:10, :40].reshape(-1, 3),
        cell_rgb[:10, -40:].reshape(-1, 3),
        cell_rgb[-10:, :40].reshape(-1, 3),
        cell_rgb[-10:, -40:].reshape(-1, 3),
    ], axis=0)
    bg_med = np.median(border_pixels, axis=0).astype(np.float32)

    if fn.startswith("commonR_btnDiamondM_") or (
        fn.startswith("gacha_btn_") and not fn.startswith("gacha_btn_visioncard_") and fn != "gacha_btn_ad_free.png"
    ):
        return _build_crisp_diamond_sprite(fn, jp, KO_OVERRIDE.get(fn, ko or fn))
    if fn in ("unit_btn_ex_ability.png", "unit_btn_ex_ability_2.png", "unit_btn_normal_ability.png", "unit_btn_normal_ability_2.png"):
        return _extract_ability_orb_button(cell_rgb, paste_box_rel, jp, bg_med)
    if fn in ("unit_slot_button_violet1.png", "unit_slot_button_violet2.png"):
        return _render_violet_slot_badge(fn, jp)
    if fn in ("shop_bonus_balloon_button1.png", "shop_bonus_balloon_button2.png"):
        return _render_shop_balloon_button(fn, jp)

    jp_arr = np.array(jp)
    jp_w, jp_h = jp.size
    jys, jxs = np.where(jp_arr[:, :, 3] > 16)
    j_ix0, j_iy0 = int(jxs.min()), int(jys.min())
    j_ix1, j_iy1 = int(jxs.max()) + 1, int(jys.max()) + 1

    if kind == "plate":
        crop = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jp_w, jp_h), Image.Resampling.LANCZOS).convert("RGBA")
        arr = np.array(crop)
        arr[:, :, 3] = jp_arr[:, :, 3]
        return Image.fromarray(arr, "RGBA")

    # Flood-fill background removal for effect / bar_label / icon_caption
    mx = min(28, px - 4) if px > 6 else 0
    my = min(24, py - 4) if py > 6 else 0
    rx0, rx1 = max(3, px - mx), min(cw - 3, px + nw + mx)
    ry0, ry1 = max(3, py - my), min(ch - 3, py + nh + my)
    sub = cell_rgb[ry0:ry1, rx0:rx1].copy()
    sub_diff = np.linalg.norm(sub.astype(np.float32) - bg_med[None, None, :], axis=2)
    lum_sub = 0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]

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
    ext_bg = (ff == 2) & (lum_sub > 20.0)

    alpha = np.where(ext_bg, 0, 255).astype(np.float32)
    near_edge = cv2.dilate(ext_bg.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    semi = near_edge & ~ext_bg & (sub_diff < 40.0) & (lum_sub > 20.0)
    alpha[semi] = np.clip((sub_diff[semi] - 16.0) / 24.0 * 255.0, 0.0, 255.0)
    holes = (sub_diff < 12.0) & ~ext_bg & (np.abs(sub[:, :, 0].astype(float) - bg_med[0]) < 10) & (np.abs(sub[:, :, 2].astype(float) - bg_med[2]) < 10)
    alpha[holes] = 0.0

    rgba = np.zeros((sh, sw, 4), dtype=np.uint8)
    rgba[:, :, :3] = sub
    a_norm = alpha / 255.0
    nz = (alpha > 8) & (alpha < 245)
    for ch_i in range(3):
        fg = np.where(
            nz,
            (sub[:, :, ch_i].astype(np.float32) - (1.0 - a_norm) * bg_med[ch_i]) / np.maximum(a_norm, 0.08),
            sub[:, :, ch_i].astype(np.float32),
        )
        rgba[:, :, ch_i] = np.clip(np.round(fg), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(np.round(alpha), 0, 255).astype(np.uint8)

    if kind == "icon_caption":
        # Resize pasted box tightly back and keep upper JP alpha without reviving old JP caption ghosts
        crop_icon = Image.fromarray(rgba[py - ry0 : py - ry0 + nh, px - rx0 : px - rx0 + nw], "RGBA").resize((jp_w, jp_h), Image.Resampling.LANCZOS)
        c_arr = np.array(crop_icon)
        cut_y = int(round(jp_h * 0.62))
        c_arr[:cut_y, :, 3] = jp_arr[:cut_y, :, 3]
        return Image.fromarray(c_arr, "RGBA")

    if kind == "bar_label":
        if fn_is_112x48_badge(jp_w, jp_h):
            # Fit full extracted text+shadow bbox into full horizontal width [2..jp_w-2] at JP vertical ink band [j_iy0..j_iy1]
            ys, xs = np.where(rgba[:, :, 3] > 20)
            if len(xs) >= 10:
                fg_crop = Image.fromarray(rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1], "RGBA")
                max_bw = jp_w - 4
                jh = max(14, j_iy1 - j_iy0)
                scale_y = jh / max(1, fg_crop.height)
                scale_x = min(scale_y, max_bw / max(1, fg_crop.width))
                fw = max(1, int(round(fg_crop.width * scale_x)))
                fh = max(1, int(round(fg_crop.height * scale_y)))
                fg_rz = fg_crop.resize((fw, fh), Image.Resampling.LANCZOS)
                out = Image.new("RGBA", (jp_w, jp_h), (0, 0, 0, 0))
                out.paste(fg_rz, ((jp_w - fw) // 2, j_iy0 + (jh - fh) // 2), fg_rz)
                return out
        # Preserve original paste rect directly (keeps underline / wide spans intact)
        crop_bar = Image.fromarray(rgba[py - ry0 : py - ry0 + nh, px - rx0 : px - rx0 + nw], "RGBA").resize((jp_w, jp_h), Image.Resampling.LANCZOS)
        b_arr = np.array(crop_bar)
        b_arr[:, :, 3] = np.maximum(b_arr[:, :, 3], np.where(jp_arr[:, :, 3] > 30, np.minimum(jp_arr[:, :, 3], 255), 0))
        return Image.fromarray(b_arr, "RGBA")

    # Floating effect label: vertical-locked fitting inside JP ink bbox
    ys, xs = np.where(rgba[:, :, 3] > 20)
    if len(xs) < 10:
        return Image.fromarray(rgba, "RGBA").resize((jp_w, jp_h), Image.Resampling.LANCZOS)
    fg_crop = Image.fromarray(rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1], "RGBA")
    jw = j_ix1 - j_ix0
    jh = j_iy1 - j_iy0
    scale_y = jh / max(1, fg_crop.height)
    scale_x = min(scale_y, jw / max(1, fg_crop.width))
    fw = max(1, int(round(fg_crop.width * scale_x)))
    fh = max(1, int(round(fg_crop.height * scale_y)))
    fg_rz = fg_crop.resize((fw, fh), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (jp_w, jp_h), (0, 0, 0, 0))
    out.paste(fg_rz, (j_ix0 + (jw - fw) // 2, j_iy0 + (jh - fh) // 2), fg_rz)
    return out


def find_grid_output(sheet_id: str) -> Path | None:
    for ext in ("png", "jpg", "jpeg"):
        p = P1_GRIDS_DIR / f"{sheet_id}_output.{ext}"
        if p.exists():
            return p
    hits = sorted(ARTIFACT_DIR.glob(f"{sheet_id}_output*.*"), key=lambda x: x.stat().st_mtime, reverse=True)
    return hits[0] if hits else None


def slice_completed(group_filter: str | None = None) -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    catalog, cat_by_name, _, ocr_by_name, unit_rev = R.load_lookups()
    sliced_count = 0

    for sheet_id, cols, rows, grp, _ in SHEET_SPECS:
        if group_filter and grp != group_filter:
            continue
        out_p = find_grid_output(sheet_id)
        if not out_p:
            print(f"[SKIP] No output image yet for {sheet_id}")
            continue
        meta_doc = json.loads((P1_GRIDS_DIR / f"{sheet_id}_meta.json").read_text(encoding="utf-8"))
        gen_im = Image.open(out_p).convert("RGB")
        if gen_im.size != (CANVAS_W, CANVAS_H):
            gen_im = gen_im.resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)
        gen_arr = np.array(gen_im)

        for cell in meta_doc["cells"]:
            fn = cell["name"]
            if fn in PROTECTED_LABELS:  # drawn by another script; never overwrite
                continue
            gx0, gy0, gcw, gch = cell["cell_box"]
            px, py, nw, nh = cell["paste_box"]
            cell_rgb = gen_arr[gy0 : gy0 + gch, gx0 : gx0 + gcw]
            jp_im = R.resolve_jp_image(fn, cat_by_name.get(fn)).convert("RGBA")
            res = extract_sprite_generic(fn, cell_rgb, (px - gx0, py - gy0, nw, nh), jp_im, cell["kind"], cell["ko"])
            dst = LABELS_DIR / fn
            res.save(dst)
            update_manifest_file(manifest, fn, dst, cell["ko"], f"ai_grid_{sheet_id}")
            sliced_count += 1

    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Sliced & pinned {sliced_count} sprites into {LABELS_DIR}.")


def render_review_group_sheets() -> list[Path]:
    catalog, cat_by_name, manifest, ocr_by_name, unit_rev = R.load_lookups()
    generated_sheets: list[Path] = []

    groups_to_render = [
        ("24_p1_s21_effect_labels", "24. [1순위 완료 ①] 시트 21 효과·네온·배경바 94종 (AI 타일 일괄 + 단색 31종)", "좌: JP 원본 | 우: 신규 한글 (효과/기울기/네온 보존)", [fn for s_id, _, _, grp, items in SHEET_SPECS if grp == "s21" for fn in items] + sorted(ALREADY_DONE_12 & {k for k in manifest if k in ("cre_status_complete.png", "explore_txt_return.png", "expt_achieved.png", "gacha_executed.png", "home_label_cp.png", "rb_winningstreak.png", "unit_saleonly.png")}) + sorted(PLAIN_31_IN_S21)),
        ("25_p1_ctab_buttons", "25. [1순위 완료 ②] 시트 15 배경판 탭 버튼 94종 (AI 타일 일괄 생성)", "좌: JP 원본 | 우: 신규 한글 (배경판·코너장식·폰트 높이 통일)", [fn for s_id, _, _, grp, items in SHEET_SPECS if grp == "ctab" for fn in items] + ["achieve_tab_total_1.png", "achieve_tab_achieve_1.png"]),
        ("26_p1_bbaked_buttons", "26. [1순위 완료 ③] 시트 16 배경·아이콘 일체형 버튼 92종 (AI 타일 일괄 생성)", "좌: JP 원본 | 우: 신규 한글 (아이콘·금테·광택 보존)", [fn for s_id, _, _, grp, items in SHEET_SPECS if grp == "bbaked" for fn in items] + ["quest_button_raid_ranking1.png", "quest_button_mission_details1.png"]),
    ]

    for prefix, title, subtitle, names in groups_to_render:
        records = []
        for i, fn in enumerate(sorted(set(names)), 1):
            records.append(R.make_record(i, fn, cat_by_name.get(fn), manifest, ocr_by_name, unit_rev))
        paths = R.render_paginated_sheets(
            records,
            prefix,
            title,
            subtitle,
            cols=2 if prefix == "24_p1_s21_effect_labels" else 3,
            row_h=84,
            max_sheet_h=3600,
            card_width=1020 if prefix == "24_p1_s21_effect_labels" else 690,
        )
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        for p in paths:
            (ARTIFACT_DIR / p.name).write_bytes(p.read_bytes())
        generated_sheets.extend(paths)
        print("Wrote review sheets:", [p.name for p in paths])
    return generated_sheets


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--slice-all", action="store_true")
    ap.add_argument("--group", help="Optional filter: s21, ctab, bbaked")
    ap.add_argument("--review", action="store_true")
    args = ap.parse_args()
    if args.prepare:
        prepare_all()
    if args.slice_all:
        slice_completed(args.group)
    if args.review or args.slice_all:
        render_review_group_sheets()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
