#!/usr/bin/env python3
"""Pure AI regeneration of 96 oversized/broken UI sprites with compact 1:1 JP sizing.

Replaces local inpainting/vector-font compositing and oversized AI text passes
across 6 uniform 4x4 grids (1536x1536, #22262E slate, #485060 grid dividers):
  - regen_grid_01: Party screen icons (불러오기/저장/아레나 파티) + Footer home~gacha (16)
  - regen_grid_02: Footer friend/library/recollection + Battle return + Party copy/paste/batch (16)
  - regen_grid_03: Unit Menu round buttons (14) + Gacha Trust/SP Trust normal diamonds (16)
  - regen_grid_04: Gacha Diamonds (4) + Fieldback/Wiki/SINoALICE/Ultimania1-2 icons (16)
  - regen_grid_05: Ultimania3-4 + Mypage Colosseum/DarkVisions/EG/World + Spdungeon3-5 cards (16)
  - regen_grid_06: Spdungeon2/World1/HomeBanner + Grids/Frames/Restriction/Headline/Count/Lapis/WorldTitle (16)

CLI:
  python -I -X utf8 tools/run_compact_ai_regeneration.py --prepare
  python -I -X utf8 tools/run_compact_ai_regeneration.py --slice
  python -I -X utf8 tools/run_compact_ai_regeneration.py --sheet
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
import fix_custom_and_skipped_sprites as FC  # noqa: E402
import run_priority1_ai_batches as P1  # noqa: E402
import run_priority2c_final_batches as P2C  # noqa: E402

SHEETS_DIR = ROOT / "build/out/button_sprites/sheets"
REGEN_GRIDS_DIR = SHEETS_DIR / "regen_grids"
LABELS_DIR = P1.LABELS_DIR
CUSTOM_DIR = FC.CUSTOM_DIR
MANIFEST_PATH = P1.MANIFEST_PATH
ARTIFACT_DIR = P1.ARTIFACT_DIR

CANVAS_W = 1536
CANVAS_H = 1536
BG_RGB = P1.BG_RGB  # (34, 38, 46)
GRID_RGB = P1.GRID_RGB  # (72, 80, 96)

# User-confirmed HEAD sprites that must never be overwritten by compact AI regeneration slicing.
PRESERVE_HEAD_SPRITES: set[str] = {
    *(f"footer_btn_{n}_{s}.png" for n in ("home", "unit", "item", "shop", "gacha", "friend") for s in ("off", "on")),
    *(f"offline_footerbtn_{n}_{s}.png" for n in ("library", "recollection") for s in ("off", "on")),
    "homeBanner_01_blank.png",
    "homeBanner_03_blank.png",
    "homeBanner_04_blank.png",
    "thenumberof_area.png",
    "thenumberof_stage.png",
}

# (name, ja, ko, target_ko_h_native, max_w_note, mode, extra_prompt_note)
# target_ko_h_native is set at ~75-85% of true JP character height so Hangul never overflows layout bounds.
ITEM_SPECS: dict[str, tuple[str, str, int, str, str, str]] = {
    # --- Grid 01: Party Screen & Footer Home..Gacha (16) ---
    "party_load_icon1.png": (
        "呼出", "불러오기", 14, "<=56px (strictly inside purple folder edges)", "icon_caption:0.58",
        "keep purple folder, yellow UP arrow & people art 100% intact; compact 14px white-cream black-outlined `불러오기` strictly inside folder width (MUST match `저장` baseline & height, zero overlap)"
    ),
    "party_load_icon2.png": (
        "呼出", "불러오기", 14, "<=56px (strictly inside white-glow folder edges)", "icon_caption:0.58",
        "pressed bright white-glow folder: keep folder glow & people art intact; replace ONLY `呼出` with compact 14px `불러오기` matching `party_load_icon1` exact position & size (NO big blown-up text)"
    ),
    "party_save_icon1.png": (
        "保存", "저장", 14, "<=54px (centered inside purple folder)", "icon_caption:0.58",
        "keep purple folder, yellow DOWN arrow & people art 100% intact; replace ONLY `保存` with crisp 14px `저장` centered inside folder edges"
    ),
    "party_save_icon2.png": (
        "保存", "저장", 14, "<=54px (centered inside white-glow folder)", "icon_caption:0.58",
        "pressed bright white-glow folder: keep folder glow intact; replace ONLY `保存` with compact 14px `저장` matching `party_save_icon1`"
    ),
    "arena_party_icon1.png": (
        "アリーナパーティ", "아레나 파티", 15, "<=88px (within emblem width)", "icon_caption:0.58",
        "keep red group emblem & yellow curved arrows 100% intact; replace ONLY bottom `アリーナパーティ` with compact 15px white black-outlined `아레나 파티`"
    ),
    "arena_party_icon2.png": (
        "アリーナパーティ", "아레나 파티", 15, "<=88px (within glow emblem width)", "icon_caption:0.58",
        "pressed bright white-glow emblem: keep emblem & arrows intact; replace ONLY bottom caption with compact 15px `아레나 파티` matching `arena_party_icon1`"
    ),
    "footer_btn_home_off.png": (
        "ホーム", "홈", 15, "<=58px (centered under crossed red swords)", "icon_caption:0.56",
        "inactive footer: keep crossed red swords 100% intact; replace ONLY `ホーム` with small, crisp 15px white dark-outlined `홈` directly on transparent/`#22262E` bg (NO black box, NO huge poster letter)"
    ),
    "footer_btn_home_on.png": (
        "ホーム", "홈", 15, "<=58px (centered under glowing swords)", "icon_caption:0.56",
        "active glowing footer: keep red swords glow intact; replace ONLY `ホーム` with crisp 15px white-cyan glowing `홈` matching `off` position & size"
    ),
    "footer_btn_unit_off.png": (
        "ユニット", "유닛", 15, "<=68px (under dark Rain silhouette)", "icon_caption:0.56",
        "inactive footer: keep upper sprite artwork 100% intact; replace ONLY `ユニット` with small 15px white dark-outlined `유닛` (NO box)"
    ),
    "footer_btn_unit_on.png": (
        "ユニット", "유닛", 15, "<=68px (under cyan-glowing Rain silhouette)", "icon_caption:0.56",
        "active cyan-glowing footer: keep upper sprite & blue aura intact; replace ONLY `ユニット` with crisp 15px glowing white-cyan `유닛` matching `off` size"
    ),
    "footer_btn_item_off.png": (
        "アイテム", "아이템", 15, "<=72px (under green potion bottle)", "icon_caption:0.56",
        "inactive footer: keep green potion bottle intact; replace ONLY `アイテム` with compact 15px white dark-outlined `아이템` (NO dark rectangle)"
    ),
    "footer_btn_item_on.png": (
        "アイテム", "아이템", 15, "<=72px (under glowing green potion)", "icon_caption:0.56",
        "active glowing footer: keep green potion glow intact; replace ONLY `アイテム` with crisp 15px glowing `아이템` matching `off` size"
    ),
    "footer_btn_shop_off.png": (
        "ショップ", "상점", 15, "<=68px (under purple shop awning)", "icon_caption:0.56",
        "inactive footer: keep shop awning intact; replace ONLY `ショップ` with compact 15px white dark-outlined `상점` (NO dark silhouette from wider JP text)"
    ),
    "footer_btn_shop_on.png": (
        "ショップ", "상점", 15, "<=68px (under glowing purple shop awning)", "icon_caption:0.56",
        "active glowing footer: keep glowing shop awning intact; replace ONLY `ショップ` with crisp 15px glowing `상점` matching `off` size"
    ),
    "footer_btn_gacha_off.png": (
        "召喚", "소환", 15, "<=62px (under blue crystals)", "icon_caption:0.56",
        "inactive footer: keep blue crystals intact; replace ONLY `召喚` with compact 15px white dark-outlined `소환` (NO dark box)"
    ),
    "footer_btn_gacha_on.png": (
        "召喚", "소환", 15, "<=62px (under glowing blue crystals)", "icon_caption:0.56",
        "active glowing footer: keep glowing crystals intact; replace ONLY `召喚` with crisp 15px glowing `소환` matching `off` size"
    ),

    # --- Grid 02: Footer Friend/Library/Recollection + Battle Return + Party Icons (16) ---
    "footer_btn_friend_off.png": (
        "フレンド", "친구", 15, "<=64px (under pink silhouettes)", "icon_caption:0.56",
        "inactive footer: keep pink friend silhouettes intact; replace ONLY `フレンド` with compact 15px white dark-outlined `친구` (NO dark silhouette left/right)"
    ),
    "footer_btn_friend_on.png": (
        "フレンド", "친구", 15, "<=64px (under glowing pink silhouettes)", "icon_caption:0.56",
        "active glowing footer: keep glowing pink silhouettes intact; replace ONLY `フレンド` with crisp 15px glowing `친구` matching `off` size"
    ),
    "offline_footerbtn_library_off.png": (
        "図鑑", "도감", 15, "<=64px (under green open book)", "icon_caption:0.56",
        "inactive footer: keep green open book artwork intact; replace ONLY `図鑑` with compact 15px white dark-outlined `도감`"
    ),
    "offline_footerbtn_library_on.png": (
        "図鑑", "도감", 15, "<=64px (under glowing green open book)", "icon_caption:0.56",
        "active glowing footer: keep glowing book artwork intact; replace ONLY `図鑑` with crisp 15px glowing `도감` matching `off` size"
    ),
    "offline_footerbtn_recollection_off.png": (
        "追憶の間", "추억의 방", 15, "<=78px (under sepia room/moogle icon)", "icon_caption:0.56",
        "inactive footer: keep upper moogle/room emblem intact; replace ONLY `追憶の間` with compact 15px white dark-outlined `추억의 방`"
    ),
    "offline_footerbtn_recollection_on.png": (
        "追憶の間", "추억의 방", 15, "<=78px (under glowing sepia room/moogle icon)", "icon_caption:0.56",
        "active glowing footer: keep glowing moogle/room emblem intact; replace ONLY `追憶の間` with crisp 15px glowing `추억의 방` matching `off` size"
    ),
    "battle_list_return_btn1.png": (
        "もどる", "뒤로", 20, "<=96px (centered on purple bottom gradient)", "plate_return",
        "normal purple silver-rimmed button: keep top curved cyan-white arrow & silver frame 100% intact; remove `もどる` cleanly and draw compact 20px white dark-outlined `뒤로` directly over the smooth dark purple gradient (STRICTLY NO flat gray/dark cover rectangle!)"
    ),
    "battle_list_return_btn2.png": (
        "もどる", "뒤로", 20, "<=96px (centered on glowing pressed purple gradient)", "plate_return",
        "pressed bright glowing button: keep glowing arrow & outer frame 100% intact; remove `もどる` and draw compact 20px bright white/lavender `뒤로` directly on the glowing purple gradient (STRICTLY NO opaque cover box!)"
    ),
    "copy_party_icon1.png": (
        "パーティコピー", "파티 복사", 15, "<=86px (bottom caption)", "icon_caption:0.58",
        "keep blue/purple copy-party emblem intact; replace ONLY bottom `パーティコピー` with compact 15px white black-outlined `파티 복사`"
    ),
    "copy_party_icon2.png": (
        "パーティコピー", "파티 복사", 15, "<=86px (bottom caption)", "icon_caption:0.58",
        "pressed glowing icon: keep emblem glow intact; replace ONLY bottom `パーティコピー` with compact 15px `파티 복사` matching `icon1`"
    ),
    "paste_party_icon1.png": (
        "パーティ貼付", "파티 붙여넣기", 14, "<=92px (compact single or 2-line)", "icon_caption:0.58",
        "keep emblem & arrow intact; replace ONLY `パーティ貼付` with compact 14px white black-outlined `파티 붙여넣기` fitting inside icon width"
    ),
    "paste_party_icon2.png": (
        "パーティ貼付", "파티 붙여넣기", 14, "<=92px (compact single or 2-line)", "icon_caption:0.58",
        "pressed bright white-glow icon: keep glowing emblem intact; replace ONLY `パーティ貼付` with compact 14px `파티 붙여넣기` matching `icon1`"
    ),
    "batchselection_party_icon1.png": (
        "一括選択", "일괄 선택", 14, "<=68px (bottom caption)", "icon_caption:0.53",
        "keep silver/blue check people icon intact; replace ONLY `一括選択` with compact 14px white dark-outlined `일괄 선택`"
    ),
    "batchselection_party_icon2.png": (
        "一括選択", "일괄 선택", 14, "<=68px (bottom caption)", "icon_caption:0.53",
        "pressed bright glowing icon: keep white-glow people icon intact; replace ONLY `一括選択` with compact 14px `일괄 선택` matching `icon1`"
    ),
    "bt_exclusive_party_icon1.png": (
        "編成", "편성", 15, "<=60px (bottom caption)", "icon_caption:0.58",
        "keep orange/brown party emblem intact; replace ONLY `編成` with compact 15px white black-outlined `편성`"
    ),
    "bt_exclusive_party_icon2.png": (
        "編成", "편성", 15, "<=60px (bottom caption)", "icon_caption:0.58",
        "pressed white-glow emblem: keep glowing emblem intact; replace ONLY `編成` with compact 15px `편성` matching `icon1`"
    ),

    # --- Grid 03: Unit Menu Round Buttons (14) + Gacha Trust Diamonds (2) (16) ---
    "largebutton_round_label_list.png": (
        "一覧", "목록", 14, "<=72px at y=104..122", "round_btn:93",
        "keep open book artwork & top transparent margins intact; replace ONLY bottom `一覧` at y=104..122 with compact 14px crisp white blue-black-outlined `목록`"
    ),
    "largebutton_round_label_unit_conversion.png": (
        "コイン変換", "코인 변환", 14, "<=96px at y=104..122", "round_btn:94",
        "keep coin/crystal artwork intact; replace ONLY bottom `コイン変換` with compact 14px crisp `코인 변환`"
    ),
    "largebutton_round_label_bundlesynthetic.png": (
        "一括合成", "일괄 합성", 14, "<=92px at y=104..122", "round_btn:97",
        "keep twin sprite artwork intact; replace ONLY bottom `一括合成` with compact 14px crisp `일괄 합성`"
    ),
    "largebutton_round_label_powerup.png": (
        "ユニット強化", "유닛 강화", 14, "<=104px at y=104..122", "round_btn:98",
        "keep fiery warrior sprite intact; replace ONLY bottom `ユニット強化` with compact 14px crisp `유닛 강화`"
    ),
    "largebutton_round_label_beast.png": (
        "幻獣強化", "환수 강화", 14, "<=92px at y=104..122", "round_btn:98",
        "keep Ifrit esper artwork intact; replace ONLY bottom `幻獣強化` with compact 14px crisp `환수 강화`"
    ),
    "largebutton_round_label_buy_key.png": (
        "魔法の鍵購入", "마법의 열쇠 구매", 13, "<=118px at y=104..122", "round_btn:99",
        "keep yellow tome & keys artwork intact; replace ONLY bottom `魔法の鍵購入` with compact 13px crisp `마법의 열쇠 구매`"
    ),
    "largebutton_round_label_ability_evo.png": (
        "アビリティ強化", "어빌리티 강화", 13, "<=114px at y=104..122", "round_btn:99",
        "keep crystal/sword artwork intact; replace ONLY bottom `アビリティ強化` with compact 13px crisp `어빌리티 강화`"
    ),
    "largebutton_round_label_evo.png": (
        "ユニット覚醒", "유닛 각성", 14, "<=104px at y=104..122", "round_btn:98",
        "keep blue awakening aura artwork intact; replace ONLY bottom `ユニット覚醒` with compact 14px crisp `유닛 각성`"
    ),
    "largebutton_round_label_fragmentshop.png": (
        "欠片ショップ", "조각 상점", 14, "<=98px at y=104..122", "round_btn:95",
        "keep glowing shard chest intact; replace ONLY bottom `欠片ショップ` with compact 14px crisp `조각 상점`"
    ),
    "largebutton_round_label_gilshop.png": (
        "ギルショップ", "길 상점", 14, "<=96px at y=104..122", "round_btn:93",
        "keep gold gil bag intact; replace ONLY bottom `ギルショップ` with compact 14px crisp `길 상점`"
    ),
    "largebutton_round_label_item_exchange.png": (
        "アイテム交換", "아이템 교환", 14, "<=102px at y=104..122", "round_btn:94",
        "keep ticket/item swap icon intact; replace ONLY bottom `アイテム交換` with compact 14px crisp `아이템 교환`"
    ),
    "largebutton_round_label_recov_stamina.png": (
        "体力回復", "체력 회복", 14, "<=92px at y=104..122", "round_btn:99",
        "keep green potion icon intact; replace ONLY bottom `体力回復` with compact 14px crisp `체력 회복`"
    ),
    "largebutton_round_label_sale.png": (
        "売却", "매각", 14, "<=72px at y=104..122", "round_btn:101",
        "keep gil coin icon intact; replace ONLY bottom `売却` with compact 14px crisp `매각`"
    ),
    "largebutton_round_label_warehouse.png": (
        "保管庫", "보관함", 14, "<=82px at y=104..122", "round_btn:102",
        "keep wooden chest/house icon intact; replace ONLY bottom `保管庫` with compact 14px crisp `보관함`"
    ),
    "gacha_btn_trust_normal.png": (
        "トラストマスター", "트러스트 / 마스터", 10, "<=74px inside diamond lower half (y=40..64)", "icon_caption:0.38",
        "88x80 cyan diamond: keep top glowing star intact; render 2 TINY compact lines (`트러스트` above `마스터`, ONLY 10px per line, matching crisp JP weight) centered neatly inside bottom half y=40..64 so NOTHING touches bottom rim!"
    ),
    "gacha_btn_sptrust_normal.png": (
        "スーパートラストマスター", "슈퍼 트러스트 / 마스터", 10, "<=78px inside diamond lower half (y=39..64)", "icon_caption:0.38",
        "88x80 rainbow diamond: keep top rainbow starburst intact; render 2 TINY compact lines (`슈퍼 트러스트` above `마스터`, ONLY 10px per line, crisp white dark-outlined) inside y=39..64 so NOTHING gets clipped at the bottom!"
    ),

    # --- Grid 04: Gacha Diamonds (4) + Fieldback / Wiki / SINoALICE / Ultimania 1-2 (16) ---
    "gacha_btn_trust_on.png": (
        "トラストマスター", "트러스트 / 마스터", 10, "<=74px inside dimmed pressed diamond (y=40..64)", "icon_caption:0.38",
        "pressed darker cyan diamond: match `gacha_btn_trust_normal` exact TINY 10px/line 2-line placement inside y=40..64 with subtle darker pressed contrast"
    ),
    "gacha_btn_sptrust_on.png": (
        "スーパートラストマスター", "슈퍼 트러스트 / 마스터", 10, "<=78px inside dimmed pressed diamond (y=39..64)", "icon_caption:0.38",
        "pressed darker rainbow diamond: match `gacha_btn_sptrust_normal` exact TINY 10px/line 2-line placement inside y=39..64 with pressed tone"
    ),
    "gacha_btn_raritymax_info_normal.png": (
        "MAX覚醒ステータス", "MAX 각성 / 스테이터스", 10, "<=66px in bottom half y=36..61 of 72x78 diamond", "icon_caption:0.36",
        "72x78 blue crystal diamond: keep top glowing crystal bust untouched (y<32)! Render 2 TINY compact lines (`MAX 각성` above `스테이터스`, ONLY 10px per line) cleanly at y=36..61 inside the diamond"
    ),
    "gacha_btn_raritymax_info_on.png": (
        "MAX覚醒ステータス", "MAX 각성 / 스테이터스", 10, "<=66px in bottom half y=36..61 of pressed diamond", "icon_caption:0.36",
        "pressed darker crystal diamond: match `gacha_btn_raritymax_info_normal` exact TINY 10px/line placement at y=36..61"
    ),
    "fieldback_icon1.png": (
        "フィールドに戻る", "필드로 / 돌아가기", 16, "<=98px centered on map scroll", "icon_caption:0.44",
        "144x144 map scroll icon: keep top torn scroll & teal glow intact; replace `フィールドに / 戻る` with compact 16px/line cream-gold dark-outlined `필드로` / `돌아가기`"
    ),
    "fieldback_icon2.png": (
        "フィールドに戻る", "필드로 / 돌아가기", 16, "<=98px centered on glowing scroll", "icon_caption:0.44",
        "pressed bright white-glow scroll: keep scroll glow intact; replace `フィールドに / 戻る` with compact 16px/line `필드로` / `돌아가기` matching `fieldback_icon1`"
    ),
    "mypage_icon_wiki1.png": (
        "攻略wiki", "공략 wiki", 14, "<=76px bottom caption", "icon_caption:0.56",
        "moogle pointing badge: keep moogle mascot & blue halo intact; replace bottom `攻略wiki` with compact 14px cream-white black-outlined `공략 wiki`"
    ),
    "mypage_icon_wiki2.png": (
        "攻略wiki", "공략 wiki", 14, "<=76px bottom caption", "icon_caption:0.56",
        "pressed white-glow moogle badge: keep moogle glow intact; replace `攻略wiki` with compact 14px `공략 wiki` matching `wiki1`"
    ),
    "mypage_icon_wikibeginner1.png": (
        "初心者wiki", "초보자 wiki", 14, "<=80px bottom caption", "icon_caption:0.56",
        "moogle beginner badge: keep moogle artwork intact; replace bottom `初心者wiki` with compact 14px cream-white black-outlined `초보자 wiki`"
    ),
    "mypage_icon_wikibeginner2.png": (
        "初心者wiki", "초보자 wiki", 14, "<=80px bottom caption", "icon_caption:0.56",
        "pressed white-glow moogle badge: keep moogle glow intact; replace `初心者wiki` with compact 14px `초보자 wiki` matching `wikibeginner1`"
    ),
    "mypage_icon_wikireturn1.png": (
        "復帰wiki", "복귀 wiki", 14, "<=76px bottom caption", "icon_caption:0.56",
        "moogle return badge: keep moogle artwork intact; replace bottom `復帰wiki` with compact 14px cream-white black-outlined `복귀 wiki`"
    ),
    "mypage_icon_wikireturn2.png": (
        "復帰wiki", "복귀 wiki", 14, "<=76px bottom caption", "icon_caption:0.56",
        "pressed white-glow moogle badge: keep moogle glow intact; replace `復帰wiki` with compact 14px `복귀 wiki` matching `wikireturn1`"
    ),
    "mypage_icon_sino_eg1.png": (
        "SINoALICEコラボ開催中", "SINoALICE / 콜라보 개최 중", 12, "<=88px 2-line bottom caption", "icon_caption:0.60",
        "Alice pixel badge: keep pixel character & blue horns intact; render 2 TINY crisp 12px lines (`SINoALICE` / `콜라보 개최 중`) neatly at bottom y=66..98"
    ),
    "mypage_icon_sino_eg2.png": (
        "SINoALICEコラボ開催中", "SINoALICE / 콜라보 개최 중", 12, "<=88px 2-line bottom caption", "icon_caption:0.60",
        "pressed white-glow Alice badge: match `sino_eg1` exact TINY 12px/line layout over white glow"
    ),
    "mypage_icon_ultimania1.png": (
        "アルティマニア", "얼티매니아", 15, "<=84px centered at y=26..48 over pink tome", "icon_caption:0.20",
        "pink/purple open Ultimania book: keep top/bottom pink tome cover 100% intact; replace middle `アルティマニア` at y=26..48 with compact 15px gold-cream black-outlined `얼티매니아`"
    ),
    "mypage_icon_ultimania2.png": (
        "アルティマニア", "얼티매니아", 15, "<=84px centered at y=26..48 over glowing tome", "icon_caption:0.20",
        "pressed bright white-glow tome: keep glowing book intact; match `ultimania1` compact 15px `얼티매니아` at y=26..48"
    ),

    # --- Grid 05: Ultimania 3-4 + Mypage Cards & Spdungeon Cards (16) ---
    "mypage_icon_ultimania3.png": (
        "アルティマニア", "얼티매니아", 11, "<=64px across bottom half y=40..56 of blue diamond", "icon_caption:0.36",
        "72x78 blue diamond with pink book: keep top book & cyan diamond intact; replace `アルティマニア` at y=40..56 with TINY compact 11px `얼티매니아` inside diamond"
    ),
    "mypage_icon_ultimania4.png": (
        "アルティマニア", "얼티매니아", 11, "<=64px across pressed diamond y=40..56", "icon_caption:0.36",
        "72x78 pressed darker diamond: match `ultimania3` exact TINY 11px `얼티매니아` at y=40..56"
    ),
    "mypage_colosseum4.png": (
        "PVP / アリーナ", "PVP / 아레나", 17, "compact top pill + bottom 17px label inside 120x146 card", "plate_card",
        "gray rounded card overlay: preserve exact card gradients/borders/corners; replace ONLY top-left `PVP` pill & bottom `アリーナ` with compact 15px cyan `PVP` & 17px white dark-outlined `아레나`"
    ),
    "mypage_colosseum5.png": (
        "PVP / アリーナ", "PVP / 아레나", 17, "compact labels on white-glow border card", "plate_card",
        "pressed bright white-glow card border: preserve white inner rim glow; match `colosseum4` exact compact `PVP` + `아레나` sizing"
    ),
    "mypage_colosseum6.png": (
        "PVP / アリーナ", "PVP / 아레나", 17, "compact labels on dark disabled card", "plate_card",
        "dimmed dark gray disabled card: match `colosseum4` exact compact `PVP` + `아레나` sizing with dimmed tone"
    ),
    "mypage_darkvisions1.png": (
        "ランキング戦 / ダークビジョンズ", "랭킹전 / 다크 비전즈", 16, "top pill + compact 2-line bottom title inside 120x148 card", "plate_card",
        "keep gray card exact; replace top-left cyan `ランキング戦` with compact 14px `랭킹전`, bottom `ダーク / ビジョンズ` with compact 15px 2-line `다크 / 비전즈`"
    ),
    "mypage_darkvisions2.png": (
        "ランキング戦 / ダークビジョンズ", "랭킹전 / 다크 비전즈", 16, "pressed white-glow card", "plate_card",
        "pressed bright white-glow card border: preserve glow rim; match `darkvisions1` exact compact sizing"
    ),
    "mypage_darkvisions3.png": (
        "ランキング戦 / ダークビジョンズ", "랭킹전 / 다크 비전즈", 16, "dimmed disabled card", "plate_card",
        "dimmed disabled card: match `darkvisions1` exact compact sizing with dimmed tone"
    ),
    "mypage_icon_eg3.png": (
        "武具強化 / 武具強化", "무구 강화 / 무구 강화", 15, "top pill + compact bottom title inside 120x146 card", "plate_card",
        "keep gray card exact; replace top cyan `武具強化` with compact 13px `무구 강화` and bottom white `武具強化` with compact 15px `무구 강화`"
    ),
    "mypage_icon_eg4.png": (
        "武具強化 / 武具強化", "무구 강화 / 무구 강화", 15, "pressed white-glow card", "plate_card",
        "pressed bright white-glow card border: match `eg3` exact compact sizing"
    ),
    "mypage_icon_eg5.png": (
        "武具強化 / 武具強化", "무구 강화 / 무구 강화", 15, "dimmed disabled card", "plate_card",
        "dimmed disabled card: match `eg3` exact compact sizing with dimmed tone"
    ),
    "mypage_world3.png": (
        "ストーリー / ワールド", "스토리 / 월드", 16, "top pill + compact bottom title inside 120x146 card", "plate_card",
        "keep gray card exact; replace top cyan `ストーリー` with compact 13px `스토리` and bottom white `ワールド` with compact 16px `월드`"
    ),
    "mypage_world4.png": (
        "ストーリー / ワールド", "스토리 / 월드", 16, "pressed white-glow card", "plate_card",
        "pressed bright white-glow card border: match `world3` exact compact sizing"
    ),
    "home_spdungeon3.png": (
        "イベント / 次元の狭間", "이벤트 / 차원의 틈새", 15, "top pill + compact bottom title inside 120x146 card", "plate_card",
        "keep gray card exact; replace top cyan `イベント` with compact 13px `이벤트` and bottom white `次元の狭間` with compact 15px `차원의 틈새`"
    ),
    "home_spdungeon4.png": (
        "イベント / 次元の狭間", "이벤트 / 차원의 틈새", 15, "pressed white-glow card", "plate_card",
        "pressed bright white-glow card border: match `spdungeon3` exact compact sizing"
    ),
    "home_spdungeon5.png": (
        "イベント / 次元の狭間", "이벤트 / 차원의 틈새", 15, "dimmed disabled card", "plate_card",
        "dimmed disabled card: match `spdungeon3` exact compact sizing with dimmed tone"
    ),

    # --- Grid 06: Home Banners, Frames, Badges & Headlines (16) ---
    "home_spdungeon2.png": (
        "次元の狭間", "차원의 틈새", 22, "<=168px bottom caption below vortex", "plate_bottom:0.68",
        "240x236 purple vortex artwork: keep upper vortex swirls 100% intact; replace ONLY bottom `次元の狭間` with compact 22px crisp white cyan-blue glowing `차원의 틈새` (MUST match `homeBanner_03_blank` style cleanly)"
    ),
    "mypage_world1.png": (
        "ワールド", "월드", 22, "<=110px in bottom metallic plaque", "plate_bottom:0.72",
        "314x250 world map/book art: keep top scroll & fiery crystal intact; replace bottom dark plaque `ワールド` with compact 22px crisp white black-outlined `월드`"
    ),
    "homeBanner_01_blank.png": (
        "アリーナ", "아레나", 16, "<=76px in bottom strip of 92x112 banner", "plate_bottom:0.72",
        "keep crossed arena swords 100% intact; replace ONLY bottom `アリーナ` with compact 16px glowing `아레나`"
    ),
    "homeBanner_03_blank.png": (
        "次元の狭間", "차원의 틈새", 17, "<=118px in bottom strip of 166x112 banner", "plate_bottom:0.72",
        "keep purple swirling vortex 100% intact; replace ONLY bottom `次元の狭間` with compact 17px crisp cyan-white glowing `차원의 틈새`"
    ),
    "homeBanner_04_blank.png": (
        "武具強化", "무기 강화", 16, "<=80px in bottom strip of 92x112 banner", "plate_bottom:0.72",
        "keep moogle smith artwork 100% intact; replace ONLY bottom `武具強化` with compact 16px glowing `무기 강화`"
    ),
    "rb_board_gridinfo_acquired.png": (
        "獲得済み", "획득 완료", 18, "<=88px centered in dark amber-glow ribbon", "glow_center",
        "160x160 grid badge: keep subtle amber-gold horizontal glow band intact; replace `獲得済み` cleanly with compact 18px crisp gold-white dark-outlined `획득 완료` on `#22262E` bg"
    ),
    "sumboard_gridinfo_learned.png": (
        "習得済み", "습득 완료", 18, "<=88px centered in dark amber-glow ribbon", "glow_center",
        "160x160 grid badge: match `rb_board_gridinfo_acquired` compact 18px crisp `습득 완료`"
    ),
    "unit_awakening_frame.png": (
        "選択", "선택", 14, "<=46px centered in cropped blue pill", "plate",
        "cropped blue pill from awakening slot frame: replace `選択` with compact 14px crisp white dark-outlined `선택`"
    ),
    "unit_awakening_frame_cursor.png": (
        "選択", "선택", 14, "<=46px centered in cropped bright cyan pill", "plate",
        "cropped bright cyan pill: replace `選択` with compact 14px crisp `선택` matching `frame`"
    ),
    "unit_awakening_frame_off.png": (
        "選択", "선택", 14, "<=46px centered in cropped dim gray pill", "plate",
        "cropped dim gray pill: replace `選択` with compact 14px crisp `선택` matching `frame`"
    ),
    "friend_support_functionalrestriction.png": (
        "機能制限中 / 設定できません", "기능 제한 중 / 설정 불가", 12, "2 compact 12px lines in center of 112x270 red panel", "plate",
        "vertical dark translucent panel with red hairline border: keep frame exact; replace red/white `機能制限中 / 設定できません` cleanly with 2 compact 12px centered lines `기능 제한 중` / `설정 불가` in matching red ink"
    ),
    "battle_areaeffect_list_headline_2.png": (
        "クエストエリア効果", "퀘스트 에어리어 효과", 14, "<=156px inside teal parallelogram bar", "plate",
        "217x30 slanted teal bar: keep parallelogram edges intact; replace `クエストエリア効果` neatly with compact 14px crisp white dark-outlined `퀘스트 에어리어 효과` (NOT enemy/ally, exact `퀘스트 에어리어 효과`)"
    ),
    "battle_baloon_count.png": (
        "カウント中", "카운트 중", 15, "<=66px inside lime-green speech bubble", "plate",
        "88x34 neon-green outlined dark speech bubble: keep green speech tail & rim intact; replace `カウント中` cleanly with compact 15px bright lime-white `카운트 중`"
    ),
    "unit_tower_editing.png": (
        "編集中", "편집 중", 16, "<=70px inside teal diamond badge crop", "plate",
        "teal diamond badge crop on dark header strip: keep diamond frame & patterns intact; replace `編集中` with compact 16px white dark-outlined `편집 중`"
    ),
    "spd_bn_lock_lapis.png": (
        "100で開放できます", "100으로 개방 가능", 15, "<=200px beside blue lapis gem crop", "plate",
        "keep blue lapis gem & black dark bar with chains intact; replace `100で開放できます` with compact 15px crisp white `100으로 개방 가능`"
    ),
    "world_title.png": (
        "ワールドを選択してください", "월드를 선택해 주세요", 20, "<=310px centered over horizontal blue glow bar", "glow_center",
        "477x151 soft horizontal blue glow banner: keep soft blue horizontal light band & flanking dashes intact; replace `ワールドを選択してください` with compact 20px crisp white `월드를 선택해 주세요` on `#22262E` bg"
    ),
}

REGEN_SHEETS: list[tuple[str, str, list[str]]] = [
    (
        "regen_grid_01",
        "Party screen top-right buttons (`불러오기`, `저장`, `아레나 파티`) & Main bottom footer bar (`홈`, `유닛`, `아이템`, `상점`, `소환`)",
        [
            "party_load_icon1.png", "party_load_icon2.png", "party_save_icon1.png", "party_save_icon2.png",
            "arena_party_icon1.png", "arena_party_icon2.png",
            "footer_btn_home_off.png", "footer_btn_home_on.png", "footer_btn_unit_off.png", "footer_btn_unit_on.png",
            "footer_btn_item_off.png", "footer_btn_item_on.png", "footer_btn_shop_off.png", "footer_btn_shop_on.png",
            "footer_btn_gacha_off.png", "footer_btn_gacha_on.png",
        ],
    ),
    (
        "regen_grid_02",
        "Remaining footer buttons (`친구`, `도감`, `추억의 방`), Battle Return (`뒤로`), & Party copy/paste/batch/exclusive icons",
        [
            "footer_btn_friend_off.png", "footer_btn_friend_on.png",
            "offline_footerbtn_library_off.png", "offline_footerbtn_library_on.png",
            "offline_footerbtn_recollection_off.png", "offline_footerbtn_recollection_on.png",
            "battle_list_return_btn1.png", "battle_list_return_btn2.png",
            "copy_party_icon1.png", "copy_party_icon2.png", "paste_party_icon1.png", "paste_party_icon2.png",
            "batchselection_party_icon1.png", "batchselection_party_icon2.png",
            "bt_exclusive_party_icon1.png", "bt_exclusive_party_icon2.png",
        ],
    ),
    (
        "regen_grid_03",
        "Unit Menu 14 round buttons (`목록`, `코인 변환`, ..., `보관함`) & Gacha Trust/SP Trust normal diamonds",
        [
            "largebutton_round_label_list.png", "largebutton_round_label_unit_conversion.png",
            "largebutton_round_label_bundlesynthetic.png", "largebutton_round_label_powerup.png",
            "largebutton_round_label_beast.png", "largebutton_round_label_buy_key.png",
            "largebutton_round_label_ability_evo.png", "largebutton_round_label_evo.png",
            "largebutton_round_label_fragmentshop.png", "largebutton_round_label_gilshop.png",
            "largebutton_round_label_item_exchange.png", "largebutton_round_label_recov_stamina.png",
            "largebutton_round_label_sale.png", "largebutton_round_label_warehouse.png",
            "gacha_btn_trust_normal.png", "gacha_btn_sptrust_normal.png",
        ],
    ),
    (
        "regen_grid_04",
        "Gacha diamond pressed/raritymax buttons (4) + Fieldback/Wiki/SINoALICE/Ultimania1-2 icons",
        [
            "gacha_btn_trust_on.png", "gacha_btn_sptrust_on.png",
            "gacha_btn_raritymax_info_normal.png", "gacha_btn_raritymax_info_on.png",
            "fieldback_icon1.png", "fieldback_icon2.png",
            "mypage_icon_wiki1.png", "mypage_icon_wiki2.png",
            "mypage_icon_wikibeginner1.png", "mypage_icon_wikibeginner2.png",
            "mypage_icon_wikireturn1.png", "mypage_icon_wikireturn2.png",
            "mypage_icon_sino_eg1.png", "mypage_icon_sino_eg2.png",
            "mypage_icon_ultimania1.png", "mypage_icon_ultimania2.png",
        ],
    ),
    (
        "regen_grid_05",
        "Ultimania3-4 diamonds & Mypage Colosseum/DarkVisions/EG/World + Spdungeon3-5 cards",
        [
            "mypage_icon_ultimania3.png", "mypage_icon_ultimania4.png",
            "mypage_colosseum4.png", "mypage_colosseum5.png", "mypage_colosseum6.png",
            "mypage_darkvisions1.png", "mypage_darkvisions2.png", "mypage_darkvisions3.png",
            "mypage_icon_eg3.png", "mypage_icon_eg4.png", "mypage_icon_eg5.png",
            "mypage_world3.png", "mypage_world4.png",
            "home_spdungeon3.png", "home_spdungeon4.png", "home_spdungeon5.png",
        ],
    ),
    (
        "regen_grid_06",
        "Home Banners, Selection Frames, Badges & Headlines",
        [
            "home_spdungeon2.png", "mypage_world1.png",
            "homeBanner_01_blank.png", "homeBanner_03_blank.png", "homeBanner_04_blank.png",
            "rb_board_gridinfo_acquired.png", "sumboard_gridinfo_learned.png",
            "unit_awakening_frame.png", "unit_awakening_frame_cursor.png", "unit_awakening_frame_off.png",
            "friend_support_functionalrestriction.png", "battle_areaeffect_list_headline_2.png",
            "battle_baloon_count.png", "unit_tower_editing.png",
            "spd_bn_lock_lapis.png", "world_title.png",
        ],
    ),
]


def _all_96_names() -> list[str]:
    names = [fn for _, _, items in REGEN_SHEETS for fn in items]
    assert len(names) == 96 and len(set(names)) == 96, f"Expected 96 unique sprites, got {len(names)}"
    assert set(names) == set(ITEM_SPECS), "Mismatch between REGEN_SHEETS and ITEM_SPECS"
    return names


def prepare_all() -> None:
    _all_96_names()
    _, cat_by_name, _, _, _ = R.load_lookups()
    REGEN_GRIDS_DIR.mkdir(parents=True, exist_ok=True)

    cols, rows = 4, 4
    cell_w = CANVAS_W // cols  # 384
    cell_h = CANVAS_H // rows  # 384
    pad_x = 38
    pad_y = 44
    max_w = cell_w - pad_x * 2  # 308
    max_h = cell_h - pad_y * 2  # 296

    for sheet_id, subtitle, items in REGEN_SHEETS:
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
            jp_full = FC.resolve_jp(fn, cat_by_name).convert("RGBA")
            crop_rect = P2C.CROP_RECTS.get(fn)
            jp_crop = jp_full.crop(crop_rect) if crop_rect else jp_full

            # Use 3.2x zoom (up to 330x330 inside 384x384) for regen_grid_01 small icons so AI Hangul stroke
            # floor divides down cleanly to 12-15px native; keep 2.0x for grids 02..06 so outputs stay aligned.
            if sheet_id == "regen_grid_01":
                max_w_c, max_h_c, scale_cap = cell_w - 54, cell_h - 54, 3.2
            else:
                max_w_c, max_h_c, scale_cap = max_w, max_h, 2.0
            scale = min(max_w_c / jp_crop.width, max_h_c / jp_crop.height, scale_cap)
            nw = max(1, int(round(jp_crop.width * scale)))
            nh = max(1, int(round(jp_crop.height * scale)))
            scaled = jp_crop.resize((nw, nh), Image.Resampling.LANCZOS)

            cx0 = (c - 1) * cell_w
            cy0 = (r - 1) * cell_h
            px = cx0 + (cell_w - nw) // 2
            py = cy0 + (cell_h - nh) // 2
            canvas.paste(scaled, (px, py), scaled)

            ja, ko, ko_h_native, max_w_note, mode, note = ITEM_SPECS[fn]
            ko_h_grid = max(14, int(round(ko_h_native * scale)))
            meta_cells.append({
                "row": r,
                "col": c,
                "name": fn,
                "ja": ja,
                "ko": ko,
                "orig_size": [jp_full.width, jp_full.height],
                "crop_rect": list(crop_rect) if crop_rect else None,
                "scale": round(scale, 4),
                "ko_h_native": ko_h_native,
                "ko_h_grid": ko_h_grid,
                "mode": mode,
                "cell_box": [cx0, cy0, cell_w, cell_h],
                "paste_box": [px, py, nw, nh],
            })
            prompt_lines.append(
                f"- Row {r}, Col {c} (`{fn}`, crop {jp_crop.width}x{jp_crop.height} -> {nw}x{nh} in 384x384 cell): "
                f"replace `{ja}` with `{ko}` | COMPACT FONT LOCK: {ko_h_grid}px tall on 1536 sheet ({ko_h_native}px native, 75-85% of JP height), "
                f"max width {max_w_note} | {note}"
            )

        sheet_path = REGEN_GRIDS_DIR / f"{sheet_id}_input.png"
        meta_path = REGEN_GRIDS_DIR / f"{sheet_id}_meta.json"
        prompt_path = REGEN_GRIDS_DIR / f"{sheet_id}_prompt.txt"
        canvas.convert("RGB").save(sheet_path)
        meta_path.write_text(
            json.dumps(
                {
                    "sheet_id": sheet_id,
                    "subtitle": subtitle,
                    "cols": cols,
                    "rows": rows,
                    "canvas": [CANVAS_W, CANVAS_H],
                    "cells": meta_cells,
                },
                ensure_ascii=False,
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
        header = (
            f"Edit the 1536x1536 4x4 sprite sheet `{sheet_path}` ({subtitle}) to localize Japanese UI labels into crisp, COMPACT Korean FFBE typography.\n\n"
            "CRITICAL LAYOUT & TYPOGRAPHY RULES (READ CAREFULLY):\n"
            "1. Keep exact 4x4 grid geometry, solid `#22262E` dark-slate cell background, `#485060` 2px grid lines, and EVERY non-text icon artwork / crystal / arrow / moogle / sword / frame pixel-for-pixel intact.\n"
            "2. COMPACT FONT SIZE LOCK (MOST IMPORTANT): Korean Hangul square blocks look visually bigger than kana/kanji at equal px, so make every Korean caption SLIGHTLY SMALLER than the Japanese text it replaces (~75-85% of JP height, matching each cell's COMPACT FONT LOCK pixel size — small, dainty game UI typography, NEVER large chunky poster headlines!).\n"
            "3. STRICT HORIZONTAL WIDTH CONTAINMENT: The Korean caption width must NEVER overflow outside the icon body width above it! Especially `불러오기` (`party_load_icon1/2`) MUST stay compact enough to fit cleanly inside the left & right edges of the purple folder icon (`<=56px` native, matching `저장`'s exact vertical height & baseline so adjacent buttons never collide in game).\n"
            "4. ZERO COVER BOXES OR DARK SILHOUETTES: NEVER draw black, dark-gray, or solid rectangular patches behind Korean text. When Korean text is narrower than the original Japanese text (e.g. `홈`, `상점`, `친구`, `도감`, `뒤로`), cleanly restore the smooth transparent `#22262E` slate or original button gradient beside the text with NO dark ghost silhouettes.\n"
            "5. Paired states (`1`/`2`, `off`/`on`, `normal`/`on`) MUST have the EXACT same Korean font size, tracking, line breaks, and baseline alignment.\n"
            "6. NEVER insert literal `/` characters where `/` indicates a top-vs-bottom or 2-line split.\n\n"
            "CELL SPECIFICATIONS:\n"
        )
        prompt_path.write_text(header + "\n".join(prompt_lines) + "\n", encoding="utf-8")

    print(f"Prepared 6 compact AI regeneration grids (96 cells) in {REGEN_GRIDS_DIR}.")


def _extract_foreground_clean(
    sub_rgb: np.ndarray,
    bg_med: np.ndarray,
    scale_cell_to_native: float,
) -> Image.Image:
    """Flood-fill external `#22262E` and darkened slate ghosts without eating text strokes.

    Fixes the `lum_sub > 20.0` bug from P1/FC where darkened slate shadows (`#10141C`)
    were trapped opaque behind narrower Korean captions (`홈`, `상점`, `친구`, `저장`, etc.).
    """
    sh, sw = sub_rgb.shape[:2]
    rgb_f = sub_rgb.astype(np.float32)
    diff = np.linalg.norm(rgb_f - bg_med[None, None, :], axis=2)
    lum = 0.299 * rgb_f[:, :, 0] + 0.587 * rgb_f[:, :, 1] + 0.114 * rgb_f[:, :, 2]
    ptp = np.ptp(rgb_f, axis=2)

    # Protect bright text fills and a 3.5px-native stroke radius around them so dark
    # black outlines directly hugging Korean glyphs stay 100% opaque.
    bright_glyph = (lum >= 115.0).astype(np.uint8)
    stroke_r = max(3, int(round(3.5 * scale_cell_to_native)))
    k_stroke = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (stroke_r * 2 + 1, stroke_r * 2 + 1))
    near_glyph = cv2.dilate(bright_glyph, k_stroke, iterations=1) > 0

    bg_cand = (
        (diff < 30.0)
        | ((lum < 44.0) & (ptp < 18.0) & (~near_glyph))
    ).astype(np.uint8)
    ff = bg_cand.copy()
    mask_ff = np.zeros((sh + 2, sw + 2), dtype=np.uint8)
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

    ext_bg = ff == 2
    # Strip any isolated darkened neutral slate ghosts outside the glyph stroke radius & colored artwork
    # while keeping saturated blue/purple diamond & folder interiors untouched.
    isolated_dark = (lum < 38.0) & (ptp < 12.0) & (~near_glyph)
    bg_all = ext_bg | isolated_dark

    alpha = np.where(bg_all, 0.0, 255.0).astype(np.float32)
    near_edge = cv2.dilate(bg_all.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    semi = near_edge & ~bg_all & (diff < 44.0) & (ptp < 22.0) & (~near_glyph | (diff < 24.0))
    alpha[semi] = np.clip((diff[semi] - 16.0) / 28.0 * 255.0, 0.0, 255.0)
    outer_halo = cv2.dilate(ext_bg.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))) > 0
    glow_semi = outer_halo & ~bg_all & ~near_glyph & (lum < 85.0) & (diff < 78.0)
    alpha[glow_semi] = np.minimum(alpha[glow_semi], np.clip((diff[glow_semi] - 18.0) / 56.0 * 255.0, 0.0, 255.0))
    holes = (diff < 14.0) & ~bg_all & (ptp < 16.0) & (~near_glyph)
    alpha[holes] = 0.0

    rgba = np.zeros((sh, sw, 4), dtype=np.uint8)
    a_norm = alpha / 255.0
    nz = (alpha > 8.0) & (alpha < 245.0)
    for ci in range(3):
        fg = np.where(
            nz,
            (rgb_f[:, :, ci] - (1.0 - a_norm) * bg_med[ci]) / np.maximum(a_norm, 0.08),
            rgb_f[:, :, ci],
        )
        rgba[:, :, ci] = np.clip(np.round(fg), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(np.round(alpha), 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def _extract_foreground_full_cell(
    cell_rgb: np.ndarray,
    bg_med: np.ndarray,
    scale_c2n: float,
) -> Image.Image:
    """Run clean foreground extraction on cell interior [6:378, 6:378] padded back to 384x384."""
    ch, cw = cell_rgb.shape[:2]
    fg_inner = _extract_foreground_clean(cell_rgb[6 : ch - 6, 6 : cw - 6], bg_med, scale_c2n)
    out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    out.paste(fg_inner, (6, 6))
    return out


def _align_ai_fg_to_jp_upper(
    fg_cell: Image.Image,
    jc_arr: np.ndarray,
    cut_y: int,
    paste_box_rel: tuple[int, int, int, int],
) -> np.ndarray:
    """Map AI foreground onto jp_crop at exact 1:1 nominal scale (never upscale)."""
    jw, jh = jc_arr.shape[1], jc_arr.shape[0]
    px, py, nw, nh = paste_box_rel
    scale_x_nom = jw / float(nw)
    scale_y_nom = jh / float(nh)

    fg_arr = np.array(fg_cell)
    p_cut_y = max(0, min(fg_cell.height, int(round(py + cut_y / max(1e-6, scale_y_nom)))))
    low_start = max(0, p_cut_y - 4)
    low_ys, low_xs = np.where(fg_arr[low_start:, :, 3] > 32)
    if len(low_ys) == 0:
        return np.array(fg_cell.crop((px, py, px + nw, py + nh)).resize((jw, jh), Image.Resampling.LANCZOS))

    lax0, lax1 = int(low_xs.min()), int(low_xs.max()) + 1
    lay1 = low_start + int(low_ys.max()) + 1

    # Fast path: AI caption stays inside the exact 1:1 native paste box [px, px + nw] x [py, py + nh]
    if lax0 >= px and lax1 <= px + nw and lay1 <= py + nh:
        return np.array(fg_cell.crop((px, py, px + nw, py + nh)).resize((jw, jh), Image.Resampling.LANCZOS))

    # Only shrink (s <= scale_nom) if the AI lower caption spills past [px, px + nw] or below py + nh
    cx_cell = px + nw / 2.0
    half_need_x = max(nw / 2.0, cx_cell - lax0 + 2.0, lax1 - cx_cell + 2.0)
    need_below = max(jh - cut_y, int(round((lay1 - p_cut_y) * scale_y_nom)))
    s = min(
        scale_x_nom,
        (jw - 2) / (2.0 * half_need_x),
        (jh - cut_y - 1) / max(1.0, float(lay1 - p_cut_y)) if lay1 > py + nh else scale_y_nom,
    )
    x0 = max(0, min(px, lax0 - 2))
    x1 = min(fg_cell.width, max(px + nw, lax1 + 2))
    y0 = min(py, p_cut_y)
    y1 = min(fg_cell.height, max(py + nh, lay1 + 2))
    tw = max(1, int(round((x1 - x0) * s)))
    th = max(1, int(round((y1 - y0) * s)))
    if tw > jw:
        s = min(s, jw / float(max(1, x1 - x0)))
        tw = max(1, int(round((x1 - x0) * s)))
        th = max(1, int(round((y1 - y0) * s)))

    patch = fg_cell.crop((x0, y0, x1, y1)).resize((tw, th), Image.Resampling.LANCZOS)
    dx = int(round(jw / 2.0 - (cx_cell - x0) * s))
    dx = max(0, min(jw - tw, dx))
    dy = int(round(cut_y - (p_cut_y - y0) * s))
    dy = max(0, min(jh - th, dy))
    canvas = Image.new("RGBA", (jw, jh), (0, 0, 0, 0))
    canvas.paste(patch, (dx, dy), patch)
    return np.array(canvas)


_PARTY_ERASED_CACHE: dict[str, np.ndarray] | None = None


def _get_party_erased_base(fn: str, jc_arr: np.ndarray) -> np.ndarray:
    """Return seamless 104x104 text-free folder base from 5x AI-inpainted party_erased_out.jpg."""
    global _PARTY_ERASED_CACHE
    if _PARTY_ERASED_CACHE is None:
        _PARTY_ERASED_CACHE = {}
        er_path = REGEN_GRIDS_DIR / "party_erased_out.jpg"
        meta_path = REGEN_GRIDS_DIR / "party_erased_meta.json"
        if er_path.exists() and meta_path.exists():
            er_im = Image.open(er_path).convert("RGB").resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)
            er_arr_full = np.array(er_im)
            er_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            for cell in er_meta["cells"]:
                cname = cell["name"]
                gx0, gy0, gcw, gch = cell["cell_box"]
                px, py, nw, nh = cell["paste_box"]
                cell_rgb = er_arr_full[gy0 : gy0 + gch, gx0 : gx0 + gcw]
                bg_med = np.median(cell_rgb[12:36, 12:36].reshape(-1, 3), axis=0).astype(np.float32)
                rx, ry_p = px - gx0, py - gy0
                sub = cell_rgb[ry_p : ry_p + nh, rx : rx + nw]
                if cname.endswith("1.png"):
                    fg = _extract_foreground_clean(sub, bg_med, 5.0)
                    _PARTY_ERASED_CACHE[cname] = np.array(fg.resize((104, 104), Image.Resampling.LANCZOS))
                else:
                    sub_f = sub.astype(np.float32)
                    bg_lum = float(0.299 * bg_med[0] + 0.587 * bg_med[1] + 0.114 * bg_med[2])
                    lum = 0.299 * sub_f[:, :, 0] + 0.587 * sub_f[:, :, 1] + 0.114 * sub_f[:, :, 2]
                    a = np.clip((lum - bg_lum - 6.0) / max(1.0, 205.0 - bg_lum) * 255.0, 0.0, 255.0)
                    a_norm = a / 255.0
                    rgba = np.zeros((nh, nw, 4), dtype=np.uint8)
                    nz = a > 8.0
                    for ci in range(3):
                        unblend = (sub_f[:, :, ci] - (1.0 - a_norm) * bg_med[ci]) / np.maximum(a_norm, 0.08)
                        rgba[:, :, ci] = np.where(nz, np.clip(np.maximum(np.round(unblend), 155), 0, 255), 255).astype(np.uint8)
                    rgba[:, :, 3] = np.clip(np.round(a), 0, 255).astype(np.uint8)
                    _PARTY_ERASED_CACHE[cname] = np.array(
                        Image.fromarray(rgba, "RGBA").resize((104, 104), Image.Resampling.LANCZOS)
                    )

    er_raw = _PARTY_ERASED_CACHE.get(fn)
    if er_raw is None:
        return jc_arr.copy()

    # Keep authentic JP folder height (folder bottom edge at y=69..70, soft shadow to y=74) by
    # smoothly fitting the AI-inpainted lower folder [59:90] into [59:75] with zero horizontal seam.
    er_fitted = np.zeros_like(jc_arr)
    er_fitted[:59] = er_raw[:59]
    lower_bevel = np.array(
        Image.fromarray(er_raw[59:90], "RGBA").resize((104, 16), Image.Resampling.LANCZOS)
    )
    er_fitted[59:75] = lower_bevel

    # Feather untouched JP upper silhouettes/folder [0..58] into AI-erased bottom folder across y=55..60.
    ys_grid = np.arange(104, dtype=np.float32)[:, None]
    w_er = np.clip((ys_grid - 55.0) / 5.0, 0.0, 1.0)
    w_er = 0.5 - 0.5 * np.cos(np.pi * w_er)
    base_f = jc_arr.astype(np.float32) * (1.0 - w_er[:, :, None]) + er_fitted.astype(np.float32) * w_er[:, :, None]

    # Preserve JP outer drop-shadow on left/right sides (x < 26, x > 77) cleanly down to y=70.
    side_mask = (np.arange(104)[None, :] < 26) | (np.arange(104)[None, :] > 77)
    taper = np.clip(1.0 - (ys_grid - 56.0) / 14.0, 0.0, 1.0)
    side_a = jc_arr[:, :, 3].astype(np.float32) * taper
    use_side = side_mask & (ys_grid < 71) & (side_a > base_f[:, :, 3])
    base_f[:, :, :3] = np.where(use_side[:, :, None], jc_arr[:, :, :3].astype(np.float32), base_f[:, :, :3])
    base_f[:, :, 3] = np.where(use_side, side_a, base_f[:, :, 3])
    base_f[75:, :] = 0.0
    return np.clip(np.round(base_f), 0, 255).astype(np.uint8)


def _extract_regen_cell(
    fn: str,
    cell_rgb: np.ndarray,
    paste_box_rel: tuple[int, int, int, int],
    jp_full: Image.Image,
    crop_rect: tuple[int, int, int, int] | None,
    mode: str,
) -> Image.Image:
    px, py, nw, nh = paste_box_rel
    ch, cw = cell_rgb.shape[:2]
    jp_crop = jp_full.crop(crop_rect) if crop_rect else jp_full
    jw, jh = jp_crop.size
    jc_arr = np.array(jp_crop.convert("RGBA"))
    scale_c2n = nw / max(1.0, jw)

    # Sample slate bg from outer cell corners away from 2px border line and centered paste box
    border_pixels = np.concatenate([
        cell_rgb[6:18, 6:34].reshape(-1, 3),
        cell_rgb[6:18, -34:-6].reshape(-1, 3),
        cell_rgb[-18:-6, 6:34].reshape(-1, 3),
        cell_rgb[-18:-6, -34:-6].reshape(-1, 3),
    ], axis=0)
    bg_med = np.median(border_pixels, axis=0).astype(np.float32)

    if mode == "plate":
        crop = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jw, jh), Image.Resampling.LANCZOS)
        res_arr = np.dstack([np.array(crop), jc_arr[:, :, 3]])
        res_crop = Image.fromarray(res_arr, "RGBA")
    elif mode == "plate_return":
        # Lock upper arrow zone & outer rim frame from untouched JP original while keeping
        # the full AI-rendered button interior where `뒤로` sits (no flat rectangle!).
        crop = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jw, jh), Image.Resampling.LANCZOS)
        res_arr = np.dstack([np.array(crop), jc_arr[:, :, 3]])
        lock = np.zeros((jh, jw), dtype=bool)
        lock[:84, :] = True
        lock[124:, :] = True
        lock[:, :34] = True
        lock[:, 144:] = True
        res_arr[lock] = jc_arr[lock]
        res_crop = Image.fromarray(res_arr, "RGBA")
    elif mode == "plate_card":
        # 120x146..150 overlay cards: align AI card outer box to JP card outer box before masking alpha
        diff_c = np.linalg.norm(cell_rgb[6 : ch - 6, 6 : cw - 6].astype(np.float32) - bg_med[None, None, :], axis=2)
        ays, axs = np.where(diff_c > 24.0)
        jys, jxs = np.where(jc_arr[:, :, 3] > 32)
        if len(ays) > 20 and len(jys) > 20:
            ax0, ax1 = int(axs.min()) + 6, int(axs.max()) + 7
            ay0, ay1 = int(ays.min()) + 6, int(ays.max()) + 7
            jx0, jx1 = int(jxs.min()), int(jxs.max()) + 1
            jy0, jy1 = int(jys.min()), int(jys.max()) + 1
            if abs((ax1 - ax0) - nw) > 6 or abs((ay1 - ay0) - nh) > 6:
                card_rz = Image.fromarray(cell_rgb[ay0:ay1, ax0:ax1]).resize(
                    (jx1 - jx0, jy1 - jy0), Image.Resampling.LANCZOS
                )
                rgb_full = Image.new("RGB", (jw, jh), tuple(int(v) for v in bg_med))
                rgb_full.paste(card_rz, (jx0, jy0))
                res_arr = np.dstack([np.array(rgb_full), jc_arr[:, :, 3]])
            else:
                crop = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jw, jh), Image.Resampling.LANCZOS)
                res_arr = np.dstack([np.array(crop), jc_arr[:, :, 3]])
        else:
            crop = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jw, jh), Image.Resampling.LANCZOS)
            res_arr = np.dstack([np.array(crop), jc_arr[:, :, 3]])
        res_crop = Image.fromarray(res_arr, "RGBA")
    elif mode.startswith("plate_bottom:"):
        ratio = float(mode.split(":", 1)[1])
        cut_y = int(round(jh * ratio))
        crop = Image.fromarray(cell_rgb[py : py + nh, px : px + nw]).resize((jw, jh), Image.Resampling.LANCZOS)
        res_arr = np.dstack([np.array(crop), jc_arr[:, :, 3]])
        res_arr[:cut_y] = jc_arr[:cut_y]
        res_crop = Image.fromarray(res_arr, "RGBA")
    elif mode == "glow_center":
        fg_cell = _extract_foreground_full_cell(cell_rgb, bg_med, scale_c2n)
        fg_arr = np.array(fg_cell)
        ays, axs = np.where(fg_arr[:, :, 3] > 32)
        if len(ays) > 10:
            x0, x1 = min(px, int(axs.min())), max(px + nw, int(axs.max()) + 1)
            y0, y1 = min(py, int(ays.min())), max(py + nh, int(ays.max()) + 1)
        else:
            x0, x1, y0, y1 = px, px + nw, py, py + nh
        res_crop = fg_cell.crop((x0, y0, x1, y1)).resize((jw, jh), Image.Resampling.LANCZOS)
        if fn in ("rb_board_gridinfo_acquired.png", "sumboard_gridinfo_learned.png"):
            arr = np.array(res_crop)
            arr[:62] = jc_arr[:62]
            res_crop = Image.fromarray(arr, "RGBA")
    elif fn.startswith("gacha_btn_") or fn in ("mypage_icon_ultimania3.png", "mypage_icon_ultimania4.png"):
        # (u, v) = (x + y, x - y) 45-degree rhombus extraction: keeps dark diamond interiors
        # 100% solid (alpha=255) while cleanly trimming outer dark purple/rainbow smoke.
        rgb_f = cell_rgb.astype(np.float32)
        diff_cell = np.linalg.norm(rgb_f - bg_med[None, None, :], axis=2)
        ptp_cell = np.ptp(rgb_f, axis=2)
        lum_cell = 0.299 * rgb_f[:, :, 0] + 0.587 * rgb_f[:, :, 1] + 0.114 * rgb_f[:, :, 2]

        rim = (diff_cell > 36.0) & ((ptp_cell > 18.0) | (lum_cell > 65.0))
        rim[:10, :] = rim[-10:, :] = rim[:, :10] = rim[:, -10:] = False
        ys_r, xs_r = np.where(rim)
        if len(ys_r) >= 20:
            u = xs_r + ys_r
            v = xs_r - ys_r
            u0, u1 = np.percentile(u, [1.5, 98.5])
            v0, v1 = np.percentile(v, [1.5, 98.5])
            yy, xx = np.mgrid[0:ch, 0:cw]
            uu = xx + yy
            vv = xx - yy
            d_in = np.minimum(np.minimum(uu - u0, u1 - uu), np.minimum(vv - v0, v1 - vv))
            rhombus_a = np.clip((d_in + 1.5) / 2.5 * 255.0, 0.0, 255.0)

            y_top_c = int(round((u0 - v1) / 2.0))
            y_bot_c = int(round((u1 - v0) / 2.0))
            cx_c = (u0 + u1 + v0 + v1) / 4.0
            lower_fill = (
                (lum_cell > 135.0)
                & (yy >= y_top_c + 0.35 * (y_bot_c - y_top_c))
                & (np.abs(xx - cx_c) <= (u1 - u0) * 0.42)
            ).astype(np.uint8) * 255
            txt_keep = cv2.dilate(lower_fill, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)), iterations=1).astype(np.float32)
            cell_a = np.maximum(rhombus_a, txt_keep)
            cell_rgba = Image.fromarray(
                np.dstack([cell_rgb, np.clip(np.round(cell_a), 0, 255).astype(np.uint8)]),
                "RGBA",
            )
        else:
            cell_rgba = _extract_foreground_full_cell(cell_rgb, bg_med, scale_c2n)
            cell_a = np.array(cell_rgba)[:, :, 3].astype(np.float32)

        ays, axs = np.where(cell_a > 16.0)
        jys, _ = np.where(jc_arr[:, :, 3] > 80)
        ax0, ax1 = int(axs.min()), int(axs.max()) + 1
        ay0, ay1 = int(ays.min()), int(ays.max()) + 1
        jy0 = int(jys.min()) if len(jys) else 4
        jy1 = int(jys.max()) + 1 if len(jys) else jh - 4
        aw, ah = ax1 - ax0, ay1 - ay0
        s = min((jw - 4) / max(1, aw), (jy1 - jy0) / max(1, ah))
        tw, th = max(1, int(round(aw * s))), max(1, int(round(ah * s)))
        patch = cell_rgba.crop((ax0, ay0, ax1, ay1)).resize((tw, th), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (jw, jh), (0, 0, 0, 0))
        dx = max(0, min(jw - tw, (jw - tw) // 2))
        canvas.paste(patch, (dx, jy0), patch)
        ai_arr = np.array(canvas)

        if fn.startswith(("gacha_btn_raritymax_", "mypage_icon_ultimania")):
            y_start = int(round(jh * 0.24))
            y_end = max(y_start + 1, int(round(jh * 0.34)))
            ys_grid = np.arange(jh, dtype=np.float32)[:, None]
            w_ai = np.clip((ys_grid - y_start) / float(y_end - y_start), 0.0, 1.0)
            w_ai = 0.5 - 0.5 * np.cos(np.pi * w_ai)
            inside = (jc_arr[:, :, 3] > 20) & (ai_arr[:, :, 3] > 20)
            out_f = ai_arr.astype(np.float32)
            b_rgb = jc_arr[:, :, :3].astype(np.float32) * (1.0 - w_ai[:, :, None]) + out_f[:, :, :3] * w_ai[:, :, None]
            b_a = jc_arr[:, :, 3].astype(np.float32) * (1.0 - w_ai) + out_f[:, :, 3] * w_ai
            out_f[:, :, :3] = np.where(inside[:, :, None] & (ys_grid[:, :, None] < y_end), b_rgb, out_f[:, :, :3])
            out_f[:, :, 3] = np.where(inside & (ys_grid < y_end), b_a, out_f[:, :, 3])
            res_crop = Image.fromarray(np.clip(np.round(out_f), 0, 255).astype(np.uint8), "RGBA")
        else:
            res_crop = canvas
    elif mode.startswith("round_btn:") or mode.startswith("icon_caption:"):
        if mode.startswith("round_btn:"):
            cut_y = int(mode.split(":", 1)[1])
        else:
            cut_y = int(round(jh * float(mode.split(":", 1)[1])))

        fg_cell = _extract_foreground_full_cell(cell_rgb, bg_med, scale_c2n)
        ai_arr = _align_ai_fg_to_jp_upper(fg_cell, jc_arr, cut_y, paste_box_rel)

        # Feather transition cleanly over [cut_y - 3 .. cut_y + 3] and stop shadow taper
        # before JP text outline starts (~cut_y + 5) so no wide JP text shadow leaks behind KO text.
        t0 = max(0, cut_y - 3)
        t1 = min(jh, cut_y + 3)
        t_end = min(jh, t1 + 1)
        ys_grid = np.arange(jh, dtype=np.float32)[:, None]
        w_ai = np.clip((ys_grid - t0) / max(1.0, float(t1 - t0)), 0.0, 1.0)
        w_ai = 0.5 - 0.5 * np.cos(np.pi * w_ai)

        out_f = jc_arr.astype(np.float32) * (1.0 - w_ai[:, :, None]) + ai_arr.astype(np.float32) * w_ai[:, :, None]
        glow_taper = np.clip(1.0 - (ys_grid - t0) / max(1.0, float(t_end - t0)), 0.0, 1.0)
        soft_shadow_a = jc_arr[:, :, 3].astype(np.float32) * glow_taper
        use_shadow = (ys_grid < t_end) & (soft_shadow_a > out_f[:, :, 3])
        out_f[:, :, :3] = np.where(use_shadow[:, :, None], jc_arr[:, :, :3].astype(np.float32), out_f[:, :, :3])
        out_f[:, :, 3] = np.where(use_shadow, soft_shadow_a, out_f[:, :, 3])
        res_crop = Image.fromarray(np.clip(np.round(out_f), 0, 255).astype(np.uint8), "RGBA")

        if fn in ("party_load_icon1.png", "party_load_icon2.png", "party_save_icon1.png", "party_save_icon2.png"):
            base_arr = _get_party_erased_base(fn, jc_arr)

            if fn.endswith("1.png"):
                patch_arr = ai_arr[64:89, 12:92].copy()
                top_r = patch_arr[:8, :, 0].astype(np.int16)
                top_g = patch_arr[:8, :, 1].astype(np.int16)
                top_b = patch_arr[:8, :, 2].astype(np.int16)
                purple_mask = (top_b > top_r + 18) & (top_g < 115)
                patch_arr[:8][purple_mask] = 0
                p_lum = 0.299 * patch_arr[:, :, 0] + 0.587 * patch_arr[:, :, 1] + 0.114 * patch_arr[:, :, 2]
                core = ((p_lum >= 165.0) & (patch_arr[:, :, 3] > 140)).astype(np.uint8)
                near = cv2.dilate(core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))) > 0
                patch_arr[~near] = 0
            else:
                # Luminance un-blending for white-glow hover caption so zero dark-gray box remains.
                px_r, py_r, nw_r, nh_r = paste_box_rel
                raw_1x = np.array(
                    Image.fromarray(cell_rgb[py_r : py_r + nh_r, px_r : px_r + nw_r]).resize(
                        (104, 104), Image.Resampling.LANCZOS
                    )
                ).astype(np.float32)
                sub_f = raw_1x[65:89, 12:92].copy()
                bg_lum = float(0.299 * bg_med[0] + 0.587 * bg_med[1] + 0.114 * bg_med[2])
                lum = 0.299 * sub_f[:, :, 0] + 0.587 * sub_f[:, :, 1] + 0.114 * sub_f[:, :, 2]
                # Mask white-glow folder top corners above text rows before core detection
                x_pad = 4 if fn.startswith("party_load_") else 16
                sub_lum_for_core = lum.copy()
                sub_lum_for_core[:6, :x_pad] = 0
                sub_lum_for_core[:6, sub_f.shape[1] - x_pad :] = 0
                core2 = (sub_lum_for_core >= 195.0).astype(np.uint8)
                near2 = cv2.dilate(core2, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))) > 0

                a2 = np.clip((lum - bg_lum - 10.0) / max(1.0, 215.0 - bg_lum) * 255.0, 0.0, 255.0)
                a2[~near2] = 0.0
                a2[:5, :x_pad] = 0.0
                a2[:5, a2.shape[1] - x_pad :] = 0.0
                patch_arr = np.zeros((sub_f.shape[0], sub_f.shape[1], 4), dtype=np.uint8)
                is_core = lum >= 210.0
                for ci in range(3):
                    glow_val = np.clip(np.maximum(sub_f[:, :, ci], 160.0), 160.0, 255.0)
                    patch_arr[:, :, ci] = np.where(is_core, 255, glow_val).astype(np.uint8)
                patch_arr[:, :, 3] = np.clip(np.round(a2), 0, 255).astype(np.uint8)

            s_txt = 0.74 if fn.startswith("party_load_") else 0.76
            tw = max(1, int(round(patch_arr.shape[1] * s_txt)))
            th = max(1, int(round(patch_arr.shape[0] * s_txt)))
            patch_im = Image.fromarray(patch_arr, "RGBA").resize((tw, th), Image.Resampling.LANCZOS)
            out_im = Image.fromarray(base_arr, "RGBA")
            out_im.alpha_composite(patch_im, (52 - tw // 2, 65))
            res_crop = out_im
    else:
        raise ValueError(f"Unknown mode {mode} for {fn}")

    if not crop_rect:
        return res_crop

    out_full = np.array(jp_full.convert("RGBA"))
    x0, y0, _, _ = crop_rect
    out_full[y0 : y0 + jh, x0 : x0 + jw] = np.array(res_crop)
    return Image.fromarray(out_full, "RGBA")


def _find_output(sheet_id: str) -> Path | None:
    for p in (
        REGEN_GRIDS_DIR / f"{sheet_id}_out.png",
        REGEN_GRIDS_DIR / f"{sheet_id}_out.jpg",
        REGEN_GRIDS_DIR / f"{sheet_id}_output.png",
        REGEN_GRIDS_DIR / f"{sheet_id}_output.jpg",
    ):
        if p.exists():
            return p
    hits = sorted(ARTIFACT_DIR.glob(f"{sheet_id}*out*.*"), key=lambda x: x.stat().st_mtime, reverse=True)
    return hits[0] if hits else None


def slice_completed() -> None:
    _, cat_by_name, manifest, _, _ = R.load_lookups()
    sliced = 0
    for sheet_id, _, _ in REGEN_SHEETS:
        out_p = _find_output(sheet_id)
        if not out_p:
            print(f"[SKIP] No output image yet for {sheet_id}")
            continue
        meta_doc = json.loads((REGEN_GRIDS_DIR / f"{sheet_id}_meta.json").read_text(encoding="utf-8"))
        gen_im = Image.open(out_p).convert("RGB")
        if gen_im.size != (CANVAS_W, CANVAS_H):
            gen_im = gen_im.resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)
        gen_arr = np.array(gen_im)

        for cell in meta_doc["cells"]:
            fn = cell["name"]
            if fn in PRESERVE_HEAD_SPRITES:
                continue
            gx0, gy0, gcw, gch = cell["cell_box"]
            px, py, nw, nh = cell["paste_box"]
            cell_rgb = gen_arr[gy0 : gy0 + gch, gx0 : gx0 + gcw]
            jp_full = FC.resolve_jp(fn, cat_by_name).convert("RGBA")
            crop_rect = tuple(cell["crop_rect"]) if cell.get("crop_rect") else None
            res = _extract_regen_cell(fn, cell_rgb, (px - gx0, py - gy0, nw, nh), jp_full, crop_rect, cell["mode"])
            assert res.size == jp_full.size, f"{fn} size {res.size} != {jp_full.size}"
            FC.save_and_pin(manifest, fn, res, cell["ko"], f"compact_ai_{sheet_id}")
            sliced += 1

    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Sliced & pinned {sliced} compact AI sprites into {LABELS_DIR} (+ synced custom/).")


def render_review_sheets() -> list[Path]:
    all_names = _all_96_names()
    _, cat_by_name, manifest, ocr_by_name, unit_rev = R.load_lookups()
    records = [
        R.make_record(i, fn, cat_by_name.get(fn), manifest, ocr_by_name, unit_rev)
        for i, fn in enumerate(all_names, 1)
    ]
    paths = R.render_paginated_sheets(
        records,
        "31_compact_ai_regeneration",
        f"31. [순수 AI 크기 교정] 컴팩트 1:1 비율 재생성 ({len(records)}종)",
        "좌: JP 원본 | 우: 순수 AI 재생성 (합성 없음 · JP 글자 높이 75~85% · 배경 잔상 제거)",
        cols=2,
        row_h=92,
        max_sheet_h=2400,
        card_width=1020,
    )
    for stale_dir in (SHEETS_DIR, ARTIFACT_DIR):
        stale = stale_dir / "31_compact_ai_regeneration_all.png"
        if stale.exists():
            stale.unlink()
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
