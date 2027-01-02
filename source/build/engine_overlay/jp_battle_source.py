"""JP-first battle bundle selection, derivation guards, and v0.2.1 GL Event / CoW support.

Installed by jp_compat.install(server). The upstream engine (ffbe_offline_modfix) is NOT edited; this
module wraps `battle_content.assemble` and `battle_content.field_mission_bundle` in place.

RULES:
  1. Ported GL missions (remapped via `gl_remap.json` or belonging to ported GL areas/dungeons)
     bypass `_jp_derived` so the JP index never intercepts them. Lookup uses `orig_mid` when
     remapped, applies Clash of Wills (CoW) Tier 1~5 scaling (direct Lv.1..99 selection;
     unified tier ranges 1-19 / 20-39 / 40-59 / 60-79 / 80-99), rewrites
     colliding IDs (`qo3PECw6`, `8a6gAwN9`, monster/part/skill/ability/drop IDs) and normalizes
     `Wp39QX52.Ha9G5sCS` list syntax (`[a, b]` -> `a&b`) BEFORE `_passes(bundle, new_mid)`.
  2. Standard JP missions keep strict JP-first priority: Authored `responses.json` wins first,
     then `_jp_derived` (cached when `mode != 'on'`), then upstream GL fallback (with CoW scaling,
     `Ha9G5sCS` normalization, and `gl_remap` rewriting applied).
  3. Any exception (SystemExit included) while deriving a bundle becomes "nothing derivable" so
     capture_server sends its ordinary refusal reply.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys

_installed = False
_warned: set[str] = set()
_jp_cache: dict[str, dict] = {}
served_groups_by_mission: dict[str, list[str]] = {}
_authored_cache: dict | None = None
_jp_break_cache: dict[str, dict] | None = None
_jp_ai_fixes_cache: dict[str, dict] | None = None
_gl_remap_cache: tuple[tuple[str, int | None, int | None], dict] | None = None
_gl_cow_meta_cache: tuple[tuple[str, int | None, int | None], dict] | None = None
_gl_battle_text_ko_cache: tuple[tuple[str, int | None, int | None], dict] | None = None
_gl_encounters_raw_cache: dict | None = None
_cow_gambit_ai_cache: dict | None = None
_s3_kyros_ai_installed: set[str] = set()

# S3 Kyros (71020101..71020105, parts/AI 900011100..900011104):
# - 4Y2DGP7m is '1,1' in event_encounters.json; raise to '30,30' so counter + normal AI both run.
# - Counter Kick Physical (901074) and Magic (901075) exist in each tier's skillset but lack AI rows.
#   JP BattleUnit::checkAiActionTerm (0x1375484) recognises:
#     * 1:0:before_turn_special_attack:1  (vtable[0x10]()==3 && vtable[0x20]()==1, all elements)
#     * 5:0:before_turn_attack:1          (normal attack history)
#     * 1:0:before_turn_magic_attack:1    (vtable[0x10]()==2 && vtable[0x20]()==1, all elements)
#   Flag1 11..20 are turn-reset flags in F_AI_MST; Kyros uses 11..18, so 19 (phys) and 20 (mag)
#   are unused across all 5 tiers and cap each counter at once per turn.
_COW_S3_KYROS_PART_IDS = (
    '900011100', '900011101', '900011102', '900011103', '900011104',
)
_COW_S3_KYROS_PART_ID_SET = frozenset(_COW_S3_KYROS_PART_IDS)
_COW_S3_KYROS_AI_REMAP = {
    pid: str(2070000100 + idx) for idx, pid in enumerate(_COW_S3_KYROS_PART_IDS)
}
_COW_S3_KYROS_COUNTER_PHYS_SKILL = '901074'
_COW_S3_KYROS_COUNTER_MAG_SKILL = '901075'
_COW_S3_KYROS_COUNTER_PHYS_FLAG = 19
_COW_S3_KYROS_COUNTER_MAG_FLAG = 20

_RAID_INCREASE_NORMALIZE_AREAS = frozenset({'6380', '6390', '6410', '6530'})
_RAID_INCREASE_IDS = frozenset({'36', '37', '38'})
_RAID_BASE_HP_THRESHOLD = 100_000_000
_RAID_NORMALIZED_BASE = {
    'fh31sk7B': '100',
    '9NBV1XCS': '100',
    'Pn5w9dfh': '5',
    '84FJM3PD': '100',
    'T8xMDAZ4': '5',
}

# DC118366-4 / v0.2.8-hotfix4: S31-S34 Echelon 5 ANOTHER system single source.
# Mirrors build/static_patch/src/jp_morale_logic.h (C) constants 1:1.
COW_ANOTHER_SEASONS = (31, 32, 33, 34)
COW_ANOTHER_ECHELON = 5
COW_ANOTHER_CONFIG = {
    31: {'season': 31, 'echelon': 5, 'mania_threshold_pct': 125,
         'focus_cap': 100, 'focus_threshold': 100, 'focus_per_cmd': 20,
         'chance_time_turns': 2, 'ct_stat_permille': 750, 'ct_dmg_permille': 1500,
         'mania_off_permille': 1500, 'mania_def_permille': 1250},
    32: {'season': 32, 'echelon': 5, 'mania_threshold_pct': 150,
         'focus_cap': 100, 'focus_threshold': 100, 'focus_per_cmd': 20,
         'chance_time_turns': 2, 'ct_stat_permille': 750, 'ct_dmg_permille': 1500,
         'mania_off_permille': 1500, 'mania_def_permille': 1250},
    33: {'season': 33, 'echelon': 5, 'mania_threshold_pct': 175,
         'focus_cap': 100, 'focus_threshold': 100, 'focus_per_cmd': 20,
         'chance_time_turns': 2, 'ct_stat_permille': 750, 'ct_dmg_permille': 1500,
         'mania_off_permille': 1500, 'mania_def_permille': 1250},
    34: {'season': 34, 'echelon': 5, 'mania_threshold_pct': 200,
         'focus_cap': 100, 'focus_threshold': 100, 'focus_per_cmd': 20,
         'chance_time_turns': 2, 'ct_stat_permille': 750, 'ct_dmg_permille': 1500,
         'mania_off_permille': 1500, 'mania_def_permille': 1250},
}


def cow_another_config(season, tier) -> dict | None:
    """Return ANOTHER config for S31-S34 E5 only, else None."""
    try:
        season_i = int(season)
        tier_i = int(tier)
    except (TypeError, ValueError):
        return None
    if season_i not in COW_ANOTHER_SEASONS or tier_i != COW_ANOTHER_ECHELON:
        return None
    cfg = COW_ANOTHER_CONFIG.get(season_i)
    return dict(cfg) if cfg is not None else None


# CoW Tier 1..5 -> tier start level (1/20/40/60/80); player selections can be any Lv 1..99.
_COW_MIN_TO_TIER = {1: 1, 20: 2, 40: 3, 60: 4, 80: 5}
_COW_TIER_START_LEVELS = {1: 1, 2: 20, 3: 40, 4: 60, 5: 80}
# Official GL echelon level ranges per tier; a cow_levels selection is only
# honoured for a mission whose tier range contains it (no cross-tier/season leak).
_COW_TIER_RANGES = {1: (1, 19), 2: (20, 39), 3: (40, 59), 4: (60, 79), 5: (80, 99)}
# CoW Stage 1..5 ratios in permille (parts per 1000) of the season's Lv.99 (Stage 5) target:
#   (level, hp_permille, def_spr_permille, atk_mag_mp_permille)
_COW_LEVEL_CURVE = (
    (15, 15, 40, 150),      # Stage 1 (Lv.15): HP 1.5%, DEF/SPR 4%, ATK/MAG 15%
    (35, 60, 120, 350),     # Stage 2 (Lv.35): HP 6.0%, DEF/SPR 12%, ATK/MAG 35%
    (60, 200, 300, 550),    # Stage 3 (Lv.60): HP 20.0%, DEF/SPR 30%, ATK/MAG 55%
    (80, 500, 600, 750),    # Stage 4 (Lv.80): HP 50.0%, DEF/SPR 60%, ATK/MAG 75%
    (99, 1000, 1000, 1000), # Stage 5 (Lv.99): HP 100%, DEF/SPR 100%, ATK/MAG 100%
)
# Season-specific normalized Lv.99 base HP / ATK-MAG (gambit HP multipliers apply once in
# _apply_cow_gambit_effects). Baselines match the 118357 check table.
_COW_BASE_HP_99 = {
    1: 800_000_000,     # S01 Morgana (gambit multiplier applied once)
    2: 550_000_000,     # S02 Osta (x3.25 max gambit = 1.7875B)
    3: 1_100_000_000,   # S03 Kyros (x3.25 max gambit = 3.575B)
    4: 1_100_000_000,
    5: 1_100_000_000,
    6: 1_100_000_000,
    7: 1_100_000_000,
    8: 1_100_000_000,
    9: 1_100_000_000,
    10: 1_100_000_000,
    11: 1_100_000_000,
    12: 2_500_000_000,  # S12 Thranothor (x6.0 max gambit = 15B)
    13: 1_100_000_000,  # S13 (x3.25 max gambit = 3.575B)
    14: 1_500_000_000,  # S14-S15 (x3.25 max gambit = 4.875B)
    15: 1_500_000_000,
    16: 1_800_000_000,  # S16-S23 (x3.25 max gambit = 5.85B)
    17: 1_800_000_000,
    18: 1_800_000_000,
    19: 1_800_000_000,
    20: 1_800_000_000,
    21: 1_800_000_000,
    22: 1_800_000_000,
    23: 1_800_000_000,
    24: 3_000_000_000,  # S24 (x6.5 max gambit = 19.5B)
    25: 3_000_000_000,  # S25-S26 (x3.25 max gambit = 9.75B)
    26: 3_000_000_000,
    27: 3_000_000_000,  # S27-S34 (x5.0 max gambit = 15B)
    28: 3_000_000_000,
    29: 3_000_000_000,
    30: 3_000_000_000,
    31: 3_000_000_000,
    32: 3_000_000_000,
    33: 3_000_000_000,
    34: 3_000_000_000,
    35: 5_300_000_000,  # S35 Kag-Drekas (3-round boss; 3 waves x 48% = 2.544B each)
}
# S01 Vestige of Morgana (area 710001 / served 98000018..22) boss elemental resists:
# fire, ice, thunder, water, wind, earth, light, dark, non-elemental.
# Fire/Light are weak (-50%), Wind/Dark are resistant (+85%).
_COW_S1_BOSS_RES = '-50,30,30,30,85,30,-50,85,0'
_COW_S1_BOSS_RAW_MIDS = frozenset(('71000101', '71000102', '71000103', '71000104', '71000105'))
_COW_S1_BOSS_SERVED_MIDS = frozenset(('98000018', '98000019', '98000020', '98000021', '98000022'))
_COW_BASE_ATK_MAG_99 = {
    1: 1_598,  # S01 Morgana
    2: 1_600,  # S02 Osta (replaces broken 200 placeholder)
    3: 1_700,  # S03 Kyros (replaces broken 190 placeholder)
    4: 2_000,  # S04
    5: 2_500,  # S05 Treshen
    6: 2_600,  # S06-S11 (1.1B HP / 350k DEF·SPR era)
    7: 2_600,
    8: 2_600,  # S08 Eggsterminator (replaces 20/2000 donor-scale residue)
    9: 2_600,
    10: 2_600,
    11: 2_600,
    12: 3_600,  # S12 Thranothor (2.5B HP / 500k DEF·SPR)
    13: 3_000,
    14: 3_200,
    15: 3_200,
    16: 3_600,  # S16-S23 (1.8B HP / 500k DEF·SPR)
    17: 3_600,
    18: 3_600,
    19: 3_600,
    20: 3_600,
    21: 3_600,
    22: 3_600,
    23: 3_600,
    24: 5_000,  # S24 Vestige of Eithne (3B HP / 750k DEF·SPR)
    25: 4_500,
    26: 4_500,
    27: 5_500,  # S27-S34 (3B HP / 750k DEF·SPR era; includes S31 Kumochi)
    28: 5_500,
    29: 5_500,
    30: 5_500,
    31: 5_500,  # S31 Kumochi
    32: 5_500,
    33: 5_500,
    34: 5_500,
    35: 6_500,  # S35 Kag-Drekas (5.3B HP / 750k DEF·SPR)
}
# S08/S24 reconstructed part rows inherited unrelated donor normal-attack/EXP/steal columns.
# Normalize them to safe neutral JP values so donor skills/drops never leak into battle.
_COW_DONOR_PART_NEUTRAL = {
    '5A8SmwyC': '40:1000770:1',
    'a9DvZ70c': '42:100:2:2',
    'B6H34Mea': '0',
    'jmKe42Yg': '0',
    'n0UEb71s': '0,100',
}
_COW_MULTI_BODY_HP_PCT = 55  # 0.55x per equal major body (e.g. S35 Kag-Drekas 3 bodies -> 2.915B each)
# Sequential multi-wave CoW encounters (each phase spawns exactly 1 boss) use per-wave
# single-boss HP ratios instead of simultaneous multi-body splitting.
_COW_MULTI_WAVE_HP_PCT = {2: 60, 3: 48}
# S35 (9529) T3/T4/T5 upstream encounter bundles contain every wave's boss in
# wbet57nF/bV34YIJQ but only phase 1 in an6TB4WS/y35YvQjZ and one Bi6hVv34 spawn.
# Synthesize the full GL multi-phase rows from the existing bundle templates.
_COW_S35_WAVE_MONSTERS = {
    '95290103': ('900011403', '900011424'),
    '95290104': ('900011404', '900011425'),
    '95290105': ('900011405', '900011406', '900011407'),
}
# Collision-free 2fY1IomW/6uIYE15X group IDs (1709000173..175 are official phase-1 IDs).
_COW_S35_WAVE_GROUP_IDS = {
    '95290103': ('1709000173', '1709000176'),
    '95290104': ('1709000174', '1709000177'),
    '95290105': ('1709000175', '1709000178', '1709000179'),
}

# CoW boss `7KYufEd5` effect display rect overrides keyed by monster sprite id (wbet57nF.V9j8wJcC).
# Reconstructed CoW bundles inherited donor JP rows' 7KYufEd5, whose rect is far smaller/offset from the boss's
# own monster_cgg bbox (`centerX:bottomY:width:height`; getEffectDispRect(false) centers at
# (unitX + centerX, unitY + bottomY - height / 2)). Values below are derived from the union CGG bbox of each
# CoW form sprite in tfa_cow.cpk/monster_gl.cpk (anchor-normalized for S09/S19/S33). CoW-only: JP/DV untouched.
_COW_BOSS_EFFECT_RECT_FIX = {
    '900000017': '5:28:248:248',
    '900000018': '5:28:248:248',
    '900000025': '1:28:372:372',
    '900000026': '1:28:372:372',
    '900000031': '-1:25:232:256',
    '900000032': '-1:25:232:256',
    '900000035': '1:32:216:264',
    '900000036': '1:32:216:264',
    '900000038': '5:21:176:216',
    '900000039': '7:32:194:234',
    '900000046': '-3:11:192:192',
    '900000047': '0:11:197:208',
    '900000054': '-2:7:254:245',
    '900000055': '-2:7:254:245',
    '900000056': '-2:11:193:146',
    '900000057': '5:19:224:200',
    '900000058': '-2:10:186:187',
    '900000059': '5:20:224:218',
    '900000062': '-5:13:228:237',
    '900000063': '-7:21:216:234',
    '900000064': '2:19:165:192',
    '900000065': '-3:19:229:241',
    '900000070': '1:21:250:250',
    '900000071': '1:21:250:250',
    '900000072': '-6:5:199:180',
    '900000073': '-14:8:219:196',
    '900000074': '-6:10:138:208',
    '900000075': '-7:21:196:237',
    '900000077': '0:12:161:129',
    '900000078': '2:33:181:208',
    '900000079': '1:20:248:248',
    '900000080': '1:20:248:248',
    '900000086': '-7:1:207:146',
    '900000087': '2:1:243:178',
    '900000090': '2:19:236:290',
    '900000091': '-2:25:232:301',
    '900000094': '-1:16:190:248',
    '900000095': '-1:40:212:275',
    '900000096': '4:21:162:241',
    '900000097': '1:21:208:251',
    '900000101': '-4:15:222:275',
    '900000102': '3:39:258:300',
    '900000103': '-2:34:232:290',
    '900000104': '-2:34:232:290',
    '900000107': '2:40:243:210',
    '900000108': '-3:41:248:217',
    '900000109': '0:12:165:222',
    '900000110': '1:17:196:239',
    '900000111': '-3:20:207:242',
    '900000112': '-2:21:209:246',
    '900000115': '-6:22:178:186',
    '900000116': '-1:22:195:183',
    '900000117': '-5:3:156:200',
    '900000118': '-3:3:170:218',
    '900000119': '-5:5:135:218',
    '900000120': '-20:5:180:216',
    '900000121': '4:21:190:168',
    '900000122': '2:21:221:239',
    '900000123': '4:21:201:203',
    '900000124': '4:21:201:203',
    '900000125': '-6:21:153:167',
    '900000126': '-3:28:243:224',
    '900000127': '2:31:240:300',
    '900000128': '2:31:240:300',
    '900000129': '5:30:192:160',
    '900000130': '1:20:192:160',
    '900000131': '0:30:120:160',
    '900000132': '0:11:152:184',
    '900000133': '2:1:256:472',
    '900000134': '2:1:256:472',
    '900000135': '2:1:256:472',
}


# Tight body-centered effect rect caps (r7u88 follow-up): the donor/full CGG bbox can be
# up to 472px tall, and BattleUnit::setDamage proc=4 multi-hit scatter spreads ±(tw/2, th/2)
# across the whole 7KYufEd5 rect. Keep the full CGG center while capping the body rect at
# 136x144 so hits stay inside the torso and never climb into the morale HUD (y=100..170).
_COW_EFFECT_RECT_MAX_W = 136
_COW_EFFECT_RECT_MAX_H = 144
# BattleUnit::getStateIconPoint().y = rect.y + w04FtZqB.y; the morale HUD frame occupies
# y=100..170, so keep status/debuff icons at least 24px below it (target 196).
_COW_STATE_ICON_MIN_Y = 194
_COW_STATE_ICON_TARGET_Y = 196
# event_encounters.json hardcodes CoW boss MxLFKZ13="170,310"; jp_equip_grow's
# _cow_pos_reply_pipeline (jnw49dUq/BSq28mwY, r7u52) moves it to the official single-boss
# median "156,357". Use the effective in-battle posY for OverHeadPos/rect_y math.
_COW_BOSS_DEFAULT_POS_Y = 357
_COW_RAW_POS_KEYS = frozenset({'170,310'})


def _parse_pair(text, sep: str):
    parts = [p.strip() for p in str(text or '').split(sep)]
    if len(parts) != 2:
        return None
    try:
        return int(parts[0]), int(parts[1])
    except (TypeError, ValueError):
        return None


def _cow_tight_effect_rect(raw_spec: str) -> tuple[int, int, int, int, int, int]:
    """Return (tx, ty, tw, th, raw_w, raw_h) preserving the raw CGG bbox center."""
    tx, ty, raw_w, raw_h = (int(v) for v in str(raw_spec).split(':'))
    tw = min(raw_w, _COW_EFFECT_RECT_MAX_W)
    th = min(raw_h, _COW_EFFECT_RECT_MAX_H)
    tx += (raw_w - tw) // 2
    ty += (raw_h - th) // 2
    return tx, ty, tw, th, raw_w, raw_h


def _apply_cow_boss_effect_rects(bundle: dict) -> None:
    """Tighten CoW boss effect rects and lift status-icon OverHeadPos above the morale HUD."""
    if not isinstance(bundle, dict):
        return
    monsters = bundle.get('wbet57nF')
    parts = bundle.get('bV34YIJQ')
    if not isinstance(monsters, list) or not isinstance(parts, list):
        return
    part_sprite: dict[str, str] = {}
    for mon in monsters:
        if not isinstance(mon, dict):
            continue
        pid = str(mon.get('xqartN26') or '')
        sprite = str(mon.get('V9j8wJcC') or '')
        if pid and sprite in _COW_BOSS_EFFECT_RECT_FIX:
            part_sprite[pid] = sprite
    if not part_sprite:
        return
    group_pos_y: dict[str, int] = {}
    groups = bundle.get('Bi6hVv34')
    if isinstance(groups, list):
        for grp in groups:
            if not isinstance(grp, dict):
                continue
            pid = str(grp.get('xqartN26') or '')
            raw_pos = str(grp.get('MxLFKZ13') or '').strip()
            pos = _parse_pair(raw_pos, ',')
            if not pid or pos is None:
                continue
            # Mirror jp_equip_grow's CoW spawn correction (156,357) for the raw placeholder.
            group_pos_y[pid] = _COW_BOSS_DEFAULT_POS_Y if raw_pos in _COW_RAW_POS_KEYS else pos[1]
    for row in parts:
        if not isinstance(row, dict):
            continue
        pid = str(row.get('xqartN26') or '')
        sprite = part_sprite.get(pid)
        if not sprite:
            continue
        tx, ty, tw, th, raw_w, raw_h = _cow_tight_effect_rect(_COW_BOSS_EFFECT_RECT_FIX[sprite])
        pos_y = group_pos_y.get(pid, _COW_BOSS_DEFAULT_POS_Y)
        rect_y = pos_y + ty - raw_h
        # Large bodies (e.g. 900000135 raw_h=472 at pos_y=357) would leave rect_y at 50,
        # letting proc=4 damage/VFX scatter across the morale HUD (y=100..170). Push the
        # actual 7KYufEd5 ty down so rect_y >= 180 (floor 184) BEFORE computing w04FtZqB.
        if rect_y < 180:
            ty += 184 - rect_y
            rect_y = pos_y + ty - raw_h
        row['7KYufEd5'] = f'{tx}:{ty}:{tw}:{th}'
        over = _parse_pair(row.get('w04FtZqB'), ':') or (0, 0)
        over_x, over_y = over
        if rect_y + over_y < _COW_STATE_ICON_MIN_Y:
            over_y = _COW_STATE_ICON_TARGET_Y - rect_y
            row['w04FtZqB'] = f'{over_x}:{over_y}'

# Deterministic fallback remap tables when gl_remap.json has not yet been generated by Track 3.
_DEFAULT_AREA_ORIG_TO_NEW = {
    '7100': '9530', '7101': '9531',
    '912': '9800', '967': '9801', '970': '9802', '975': '9803',
    '979': '9804', '981': '9805', '983': '9806', '985': '9807',
    '1004': '9808', '1007': '9809', '1104': '9810', '1108': '9811',
}
_DEFAULT_MISSION_ORIG_TO_NEW = {
    '2220105': '98000001', '9670101': '98000002', '9670102': '98000003',
    '9700101': '98000004', '9700102': '98000005', '9750101': '98000006',
    '9750102': '98000007', '9790101': '98000008', '9790102': '98000009',
    '9810101': '98000010', '9810102': '98000011', '9830101': '98000012',
    '9830102': '98000013', '9850101': '98000014', '9850102': '98000015',
    '10040101': '98000016', '11080101': '98000017',
    '71000101': '98000018', '71000102': '98000019', '71000103': '98000020',
    '71000104': '98000021', '71000105': '98000022',
}
_DEFAULT_AI_ORIG_TO_NEW = {
    '106': '2070000001',
    '109': '2070000002',
    '325141004': '2070000003',
    '508001000': '2070000004',
}

_BRACKET_RE = re.compile(r'\[([^\[\]]+)\]')
_KILLER_COLON_RE = re.compile(r'^(\d+):(\d+)$')
_KILLER_PAIR_OPS = frozenset({'92', '93', '153', '154'})
_MST_TOKEN_RE = re.compile(r'MST_[A-Z0-9_]+')
_MST_SKILL_NAME_RE = re.compile(r'^MST_MONSTER_SKILL_NAME_(\d+)$')

# `Wp39QX52.Ha9G5sCS` is parsed natively by BattleUnit::procCommand / callSkillFromSkill:
#   '@' separates one parameter blob per entry in `2kq0BpnD`,
#   ',' separates the fields inside a blob,
#   '&' joins the two halves of a killer `race&pct` pair,
#   ':' separates `race:pct` before align_ha9g5scs_to_ops rewrites it.
# Korean display text substituted into Ha9G5sCS must never smuggle any of these characters,
# otherwise split() counts drift and the engine indexes past the vector (OOB read/crash).
# Keep the structure 100% invariant by folding every delimiter to a middle dot (U+00B7),
# a character already used throughout jp_monster_skills_ko.json / gl_battle_text_ko.json.
_HA9_DELIMITERS = (',', '@', '&', ':')
_HA9_DELIMITER_SAFE = str.maketrans({ch: '\u00b7' for ch in _HA9_DELIMITERS})


def _same_delimiter_counts(original: str, replaced: str) -> bool:
    """True when `replaced` keeps every Ha9G5sCS delimiter count of `original`."""
    return all(original.count(ch) == replaced.count(ch) for ch in _HA9_DELIMITERS)


def sanitize_ha9_text(text: str) -> str:
    """Fold Ha9G5sCS parser delimiters (`,` `@` `&` `:`) to a middle dot.

    Display text injected into `Ha9G5sCS` must not change `split(',')` / `split('@')` /
    `split('&')` counts, so every delimiter becomes U+00B7 instead of being parsed as syntax.
    """
    if not isinstance(text, str) or not text:
        return text
    return text.translate(_HA9_DELIMITER_SAFE)

# Complete F_MISSION_PHASE_MST defaults (matches JP F_MISSION_PHASE_MST.tsv & complete event_encounters rows).
# MissionPhaseMst::MissionPhaseMst() only zeroes up to +0xd8, leaving +0xdc (m_turnLimit <- k6Y8ysMA)
# and +0x80/+0x84/+0x90/+0x9c uninitialized on the heap when keys are omitted from an6TB4WS.
_MISSION_PHASE_DEFAULTS = {
    'i2ar9yXM': '1',
    '5LZN8C9I': '0',
    'T03qgLWA': '1',
    'J9gafF0t': '0',
    'V2mCH5UR': '',
    'juA0Z4m7': '',
    '1C7GDEv4': '',
    'Us0znif6': '0',
    'k6Y8ysMA': '0',
    'wTMK0x5p': '0:0:0:0',
    '4K8t5dVh': '0',
}

# Verified enemy-preemptive missions (`4K8t5dVh` = '1' on combat phases):
# 33 CoW seasons (S04 71030101..05 and S08 95020101..05 intentionally excluded) + 1 non-CoW GL boss.
# JP-colliding IDs (71000101..05 Behemoth, 9470101 Do Ink Lv1) are excluded; S01 uses served remap 98000018..22.
_PREEMPTIVE_MISSION_IDS = frozenset({
    # CoW T1-T5 (S01 served remap only, S02, S03, S05, S06)
    '98000018', '98000019', '98000020', '98000021', '98000022',
    '71010101', '71010102', '71010103', '71010104', '71010105',
    '71020101', '71020102', '71020103', '71020104', '71020105',
    '71040101', '71040102', '71040103', '71040104', '71040105',
    '95000101', '95000102', '95000103', '95000104', '95000105',
    # CoW T2-T5 (S10 Dream Wraith)
    '95040102', '95040103', '95040104', '95040105',
    # CoW T3-T5 (S12 Thranothor, S16 The Crumblier)
    '95060103', '95060104', '95060105',
    '95100103', '95100104', '95100105',
    # CoW T5 only (25 seasons: S07, S09, S11, S13-S15, S17-S35)
    '95010105', '95030105', '95050105', '95070105', '95080105',
    '95090105', '95110105', '95120105', '95130105', '95140105',
    '95150105', '95160105', '95170105', '95180105', '95190105',
    '95200105', '95210105', '95220105', '95230105', '95240105',
    '95250105', '95260105', '95270105', '95280105', '95290105',
    # Non-CoW GL confirmed preemptive boss without JP mission ID collision (Tel-Fulsanis)
    '9960101',
})


def ensure_mission_phase_defaults(bundle):
    """Populate missing F_MISSION_PHASE_MST fields and verified preemptive flags on an6TB4WS."""
    if not isinstance(bundle, dict):
        return bundle
    rows = bundle.get('an6TB4WS')
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict):
                for key, val in _MISSION_PHASE_DEFAULTS.items():
                    if key not in row or row[key] is None:
                        row[key] = val
                if (str(row.get('qo3PECw6') or '') in _PREEMPTIVE_MISSION_IDS
                        and str(row.get('gou39JeI') or '2') == '2'):
                    row['4K8t5dVh'] = '1'
    return bundle


def _extract_map(doc: dict, *keys: str) -> dict[str, str]:
    """Read a string->string remap dict from flat or nested gl_remap.json structures."""
    for key in keys:
        val = doc.get(key)
        if isinstance(val, dict):
            if 'orig_to_new' in val and isinstance(val['orig_to_new'], dict):
                return {str(k): str(v) for k, v in val['orig_to_new'].items()}
            if 'raw_to_served' in val and isinstance(val['raw_to_served'], dict):
                return {str(k): str(v) for k, v in val['raw_to_served'].items()}
            if all(not isinstance(v, (dict, list)) for v in val.values()):
                return {str(k): str(v) for k, v in val.items()}
    return {}


def _file_sig(path: str) -> tuple[str, int | None, int | None]:
    try:
        st = os.stat(path)
        return (path, st.st_mtime_ns, st.st_size)
    except OSError:
        return (path, None, None)


def _load_gl_remap() -> dict:
    """Load `gl_remap.json` beside this module with clean fallback defaults."""
    global _gl_remap_cache
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gl_remap.json')
    sig = _file_sig(path)
    if _gl_remap_cache is not None and _gl_remap_cache[0] == sig:
        return _gl_remap_cache[1]

    raw: dict = {}
    if sig[1] is not None:
        try:
            with open(path, encoding='utf-8') as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                raw = loaded
        except (OSError, ValueError, TypeError):
            raw = {}

    area_o2n = _extract_map(raw, 'area_orig_to_new', 'area_raw_to_served', 'areas', 'area') or dict(_DEFAULT_AREA_ORIG_TO_NEW)
    dungeon_o2n = _extract_map(raw, 'dungeon_orig_to_new', 'dungeon_raw_to_served', 'dungeons', 'dungeon')
    mission_o2n = _extract_map(raw, 'mission_orig_to_new', 'mission_raw_to_served', 'missions', 'mission') or dict(_DEFAULT_MISSION_ORIG_TO_NEW)
    mission_n2o_raw = raw.get('mission_new_to_orig') or raw.get('mission_served_to_raw')
    if isinstance(mission_n2o_raw, dict) and mission_n2o_raw:
        mission_n2o = {str(k): str(v) for k, v in mission_n2o_raw.items()}
    else:
        mission_n2o = {v: k for k, v in mission_o2n.items()}
    for k, v in mission_o2n.items():
        mission_n2o.setdefault(v, k)

    ai_o2n = dict(_DEFAULT_AI_ORIG_TO_NEW)
    ai_o2n.update(_extract_map(raw, 'ai_orig_to_new', 'ai_remap', 'ai'))

    monster_o2n = _extract_map(raw, 'monster_orig_to_new', 'monsters', 'monster')
    part_o2n = _extract_map(raw, 'monster_part_orig_to_new', 'part_orig_to_new', 'monster_parts', 'parts')
    skill_set_o2n = _extract_map(raw, 'skill_set_orig_to_new', 'monster_skill_set_orig_to_new', 'skill_sets')
    skill_o2n = _extract_map(raw, 'skill_orig_to_new', 'monster_skill_orig_to_new', 'skills')
    ability_o2n = _extract_map(raw, 'ability_orig_to_new', 'abilities', 'ability')

    reward_by_kind = {
        10: _extract_map(raw, 'unit_orig_to_new', 'units', 'unit'),
        20: _extract_map(raw, 'item_orig_to_new', 'items', 'item'),
        21: _extract_map(raw, 'equip_orig_to_new', 'equip_item_orig_to_new', 'equips', 'equip'),
        22: _extract_map(raw, 'materia_orig_to_new', 'materias', 'materia'),
        23: _extract_map(raw, 'important_orig_to_new', 'important_item_orig_to_new', 'important_items'),
        26: _extract_map(raw, 'emblem_orig_to_new', 'emblems', 'emblem'),
        27: _extract_map(raw, 'vc_orig_to_new', 'vision_card_orig_to_new', 'vision_cards', 'vc'),
        60: _extract_map(raw, 'recipe_orig_to_new', 'recipes', 'recipe'),
    }

    ported_gl_missions = frozenset(
        str(x) for x in (raw.get('ported_gl_missions') or raw.get('gl_missions') or ())
        if str(x)
    )

    parsed = {
        'area_orig_to_new': area_o2n,
        'area_new_to_orig': {v: k for k, v in area_o2n.items()},
        'dungeon_orig_to_new': dungeon_o2n,
        'mission_orig_to_new': mission_o2n,
        'mission_new_to_orig': mission_n2o,
        'ai_orig_to_new': ai_o2n,
        'monster_orig_to_new': monster_o2n,
        'monster_part_orig_to_new': part_o2n,
        'skill_set_orig_to_new': skill_set_o2n,
        'skill_orig_to_new': skill_o2n,
        'ability_orig_to_new': ability_o2n,
        'reward_by_kind': reward_by_kind,
        'ported_gl_missions': ported_gl_missions,
    }
    _gl_remap_cache = (sig, parsed)
    return parsed


def _load_cow_meta() -> dict:
    global _gl_cow_meta_cache
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gl_cow_rewards.json')
    sig = _file_sig(path)
    if _gl_cow_meta_cache is not None and _gl_cow_meta_cache[0] == sig:
        return _gl_cow_meta_cache[1]
    meta: dict = {}
    if sig[1] is not None:
        try:
            with open(path, encoding='utf-8') as fh:
                doc = json.load(fh)
            if isinstance(doc, dict) and isinstance(doc.get('mission_to_cow'), dict):
                area_to_season: dict[str, int] = {}
                seasons = doc.get('seasons')
                if isinstance(seasons, dict):
                    for sa, s_obj in seasons.items():
                        if isinstance(s_obj, dict) and s_obj.get('cow_season') is not None:
                            try:
                                sn = int(s_obj['cow_season'])
                            except (TypeError, ValueError):
                                continue
                            area_to_season[str(sa)] = sn
                            raw_sa = str(s_obj.get('raw_area_id') or '')
                            if raw_sa:
                                area_to_season.setdefault(raw_sa, sn)
                enriched: dict = {}
                for mid_k, info_v in doc['mission_to_cow'].items():
                    if isinstance(info_v, dict):
                        row = dict(info_v)
                        if row.get('cow_season') is None:
                            sa = str(row.get('served_area_id') or '')
                            ra = str(row.get('raw_area_id') or '')
                            sn = area_to_season.get(sa) or area_to_season.get(ra)
                            if sn is not None:
                                row['cow_season'] = sn
                        enriched[str(mid_k)] = row
                meta = enriched
        except (OSError, ValueError, TypeError):
            meta = {}
    _gl_cow_meta_cache = (sig, meta)
    return meta


def _load_gl_battle_text_ko() -> dict:
    """Load `gl_battle_text_ko.json` beside this module with mtime/size caching."""
    global _gl_battle_text_ko_cache
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gl_battle_text_ko.json')
    sig = _file_sig(path)
    if _gl_battle_text_ko_cache is not None and _gl_battle_text_ko_cache[0] == sig:
        return _gl_battle_text_ko_cache[1]
    empty = {
        'monsters_by_id': {},
        'monsters_by_name': {},
        'skills_by_id': {},
        'skills_by_name': {},
        'param_tokens': {},
    }
    parsed = empty
    if sig[1] is not None:
        try:
            with open(path, encoding='utf-8') as fh:
                doc = json.load(fh)
            if isinstance(doc, dict):
                parsed = {
                    k: (doc.get(k) if isinstance(doc.get(k), dict) else {})
                    for k in empty
                }
        except (OSError, ValueError, TypeError):
            parsed = empty
    _gl_battle_text_ko_cache = (sig, parsed)
    return parsed


def localize_gl_battle_bundle(
    bundle: dict,
    *,
    orig_part_mon_ids: dict[int, str] | None = None,
    orig_skill_ids: dict[int, str] | None = None,
) -> dict:
    """Localize GL/CoW monster names (wbet57nF, bV34YIJQ), skill cast names (Wp39QX52.G4L0YIB2),
    and raw MST_* placeholder tokens in Wp39QX52.Ha9G5sCS to Korean in place."""
    if not isinstance(bundle, dict):
        return bundle
    text_ko = _load_gl_battle_text_ko()
    mon_by_id = text_ko['monsters_by_id']
    mon_by_name = text_ko['monsters_by_name']
    sk_by_id = text_ko['skills_by_id']
    sk_by_name = text_ko['skills_by_name']
    param_tokens = text_ko['param_tokens']
    if not (mon_by_id or mon_by_name or sk_by_id or sk_by_name or param_tokens):
        return bundle

    def _replace_mst_tokens(val: str, *, ha9: bool = False) -> str:
        """Swap raw `MST_*` placeholder tokens for Korean display text.

        `ha9=True` marks a `Wp39QX52.Ha9G5sCS` parameter blob, where the native parser splits on
        `@`/`,`/`&`/`:`. In that context only delimiter-free text may be substituted, so every
        delimiter is folded to a middle dot and the delimiter counts are re-verified against the
        original string; on any mismatch the raw token is kept rather than corrupting the blob.
        """
        if 'MST_' not in val:
            return val

        def _safe(text: str) -> str:
            return sanitize_ha9_text(text) if ha9 else text

        def _repl(match):
            tok = match.group(0)
            hit = param_tokens.get(tok)
            if hit:
                return _safe(hit)
            m_sk = _MST_SKILL_NAME_RE.match(tok)
            if m_sk:
                sk_hit = sk_by_id.get(m_sk.group(1))
                if sk_hit:
                    return _safe(sk_hit)
            return tok

        out = _MST_TOKEN_RE.sub(_repl, val)
        if ha9 and not _same_delimiter_counts(val, out):
            return val
        return out

    for grp in ('wbet57nF', 'bV34YIJQ'):
        rows = bundle.get(grp)
        if not isinstance(rows, list):
            continue
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            raw_name = row.get('G4L0YIB2')
            if not isinstance(raw_name, str) or not raw_name:
                continue
            orig_id = orig_part_mon_ids.get(idx) if (grp == 'bV34YIJQ' and orig_part_mon_ids) else None
            cur_id = str(row.get('xqartN26') or '')
            ko = (
                (mon_by_id.get(orig_id) if orig_id else None)
                or (mon_by_id.get(cur_id) if cur_id else None)
                or mon_by_name.get(raw_name)
            )
            if ko:
                row['G4L0YIB2'] = ko
            elif 'MST_' in raw_name:
                row['G4L0YIB2'] = _replace_mst_tokens(raw_name)

    sk_rows = bundle.get('Wp39QX52')
    if isinstance(sk_rows, list):
        for idx, sk in enumerate(sk_rows):
            if not isinstance(sk, dict):
                continue
            orig_sid = orig_skill_ids.get(idx) if orig_skill_ids else None
            cur_sid = str(sk.get('6E5u1xrs') or '')
            raw_name = sk.get('G4L0YIB2')
            if isinstance(raw_name, str) and raw_name:
                ko = (
                    (sk_by_id.get(orig_sid) if orig_sid else None)
                    or (sk_by_id.get(cur_sid) if cur_sid else None)
                    or sk_by_name.get(raw_name)
                )
                if ko:
                    sk['G4L0YIB2'] = ko
                elif 'MST_' in raw_name:
                    sk['G4L0YIB2'] = _replace_mst_tokens(raw_name)
            ha9 = sk.get('Ha9G5sCS')
            if isinstance(ha9, str) and 'MST_' in ha9:
                sk['Ha9G5sCS'] = _replace_mst_tokens(ha9, ha9=True)

    return bundle


def cow_progressive_bg_id(raw_area_id: str, tier: int) -> str:
    t = max(1, min(5, int(tier)))
    return str(1000059 + t) if str(raw_area_id) == '9500' else str(1000051 + t)


def _cow_mission_info(
    new_mid: str | None = None,
    orig_mid: str | None = None,
    remap: dict | None = None,
) -> dict | None:
    cow_meta = _load_cow_meta()
    if not cow_meta:
        return None
    for cand in (new_mid, orig_mid):
        if cand is not None:
            info = cow_meta.get(str(cand))
            if isinstance(info, dict):
                return info
    if orig_mid is not None:
        rm = _load_gl_remap() if remap is None else remap
        mapped = (rm.get('mission_orig_to_new') or {}).get(str(orig_mid))
        if mapped:
            info = cow_meta.get(str(mapped))
            if isinstance(info, dict):
                return info
    return None


def normalize_ha9g5scs(val):
    """Normalize Wp39QX52.Ha9G5sCS Python list syntax (`[2, 4, 7]` or list obj) into JP `a&b&c` string."""
    if isinstance(val, list):
        parts = []
        for elem in val:
            if isinstance(elem, list):
                parts.append(normalize_ha9g5scs(elem))
            else:
                parts.append(str(elem).strip().strip("'\""))
        return '&'.join(parts)
    if not isinstance(val, str) or '[' not in val:
        return val

    def _repl(match):
        items = [tok.strip().strip("'\"") for tok in match.group(1).split(',')]
        return '&'.join(items)

    out = val
    # Handle any nested brackets defensively
    for _ in range(4):
        nxt = _BRACKET_RE.sub(_repl, out)
        if nxt == out:
            break
        out = nxt
    return out


def align_ha9g5scs_to_ops(ha9_val, ops_val):
    """Normalize Wp39QX52.Ha9G5sCS for JP BattleUnit::callSkillFromSkill & procCommand:
      1. Convert Python list syntax (`[5, 50]`) into JP `&`-separated syntax (`5&50`).
      2. For killer ops (92/93/153/154), convert any `race:pct` colon token in killer slots to `race&pct`
         matching native JP F_ABILITY_MST (`4&125,5&125,-1,...`).
      3. Pad `@`-delimited parameter segments with `'0'` whenever C++ split count < `len(2kq0BpnD.split('@'))`
         (fixes S28 901977/901978 `2kq0BpnD="0", Ha9G5sCS=""` OOB read in callSkillFromSkill 0x1357df8).
    """
    norm = normalize_ha9g5scs(ha9_val)
    if norm is None:
        norm = ''
    elif not isinstance(norm, str):
        norm = str(norm)

    ops_s = '' if ops_val is None else str(ops_val).strip()
    if not ops_s:
        return norm
    ops_list = [tok.strip() for tok in ops_s.split('@')]
    # Match C++ CommonUtils::split("", '@') -> empty vector (size 0), not Python [""] (size 1).
    par_list = norm.split('@') if norm != '' else []
    changed = False

    if len(par_list) < len(ops_list):
        par_list.extend(['0'] * (len(ops_list) - len(par_list)))
        changed = True

    for idx, op in enumerate(ops_list):
        seg = par_list[idx]
        if seg == '':
            par_list[idx] = '0'
            changed = True
            continue
        if op in _KILLER_PAIR_OPS and ':' in seg:
            fields = seg.split(',')
            slot_limit = 8 if op in ('92', '93') else 6
            seg_changed = False
            for fi in range(min(slot_limit, len(fields))):
                m = _KILLER_COLON_RE.match(fields[fi].strip())
                if m:
                    fields[fi] = f'{m.group(1)}&{m.group(2)}'
                    seg_changed = True
            if seg_changed:
                par_list[idx] = ','.join(fields)
                changed = True

    return '@'.join(par_list) if changed else norm


def _rewrite_reward_csv(raw_csv, reward_by_kind: dict[int, dict[str, str]]):
    if not isinstance(raw_csv, str) or not raw_csv.strip():
        return raw_csv
    if not any(reward_by_kind.values()):
        return raw_csv
    changed = False
    out_parts = []
    for entry in raw_csv.split(','):
        tok = entry.strip()
        if not tok:
            continue
        fields = tok.split(':')
        if len(fields) >= 2 and fields[0].isdigit():
            k = int(fields[0])
            kmap = reward_by_kind.get(k)
            if kmap and fields[1] in kmap:
                fields[1] = kmap[fields[1]]
                tok = ':'.join(fields)
                changed = True
        out_parts.append(tok)
    return ','.join(out_parts) if changed else raw_csv


def rewrite_gl_bundle(bundle: dict, new_mid: str, remap: dict | None = None) -> dict:
    """Rewrite colliding GL IDs and normalize Ha9G5sCS in a battle bundle BEFORE _passes()."""
    if not isinstance(bundle, dict):
        return bundle
    rm = _load_gl_remap() if remap is None else remap
    mid_s = str(new_mid)
    out = copy.deepcopy(bundle)

    # 1. Rewrite qo3PECw6 across all 3 mission-keyed bundle arrays and fill missing an6TB4WS fields
    for arr_key in ('an6TB4WS', 'y35YvQjZ', '1IfDqR4n'):
        rows = out.get(arr_key)
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    row['qo3PECw6'] = mid_s
    ensure_mission_phase_defaults(out)

    # 1b. Replace hardcoded Earth Shrine BG ('100022') on CoW missions with 5-tier progressive CoW BG
    cow_info = _cow_mission_info(new_mid=mid_s, remap=rm)
    if isinstance(cow_info, dict):
        cow_bg = str(cow_info.get('battle_bg_id') or '').strip()
        if not cow_bg and cow_info.get('raw_area_id') and cow_info.get('tier') is not None:
            try:
                cow_bg = cow_progressive_bg_id(str(cow_info['raw_area_id']), int(cow_info['tier']))
            except (TypeError, ValueError):
                cow_bg = ''
        if cow_bg:
            for arr_key in ('an6TB4WS', '1IfDqR4n'):
                rows = out.get(arr_key)
                if isinstance(rows, list):
                    for row in rows:
                        if isinstance(row, dict):
                            row['DYTx1Is3'] = cow_bg

    area_map = rm.get('area_orig_to_new') or {}
    dungeon_map = rm.get('dungeon_orig_to_new') or {}
    reward_by_kind = rm.get('reward_by_kind') or {}

    # 2. Rewrite 1IfDqR4n area/dungeon/rewards and normalize CoW subType/costType 50 -> 0
    if isinstance(out.get('1IfDqR4n'), list):
        for row in out['1IfDqR4n']:
            if not isinstance(row, dict):
                continue
            aid = str(row.get('uv60hgDW') or '')
            if aid in area_map:
                row['uv60hgDW'] = area_map[aid]
            did = str(row.get('U9iHsau3') or '')
            if did in dungeon_map:
                row['U9iHsau3'] = dungeon_map[did]
            if str(row.get('gQR24kST') or '') == '50':
                row['gQR24kST'] = '0'
            if str(row.get('CQN15Hgr') or '') == '50':
                row['CQN15Hgr'] = '0'
            for col in ('1x4bG2J8', 'dX6cor8j'):
                if col in row:
                    row[col] = _rewrite_reward_csv(row[col], reward_by_kind)

    # 3. Rewrite wave drops in y35YvQjZ
    if isinstance(out.get('y35YvQjZ'), list):
        for row in out['y35YvQjZ']:
            if isinstance(row, dict) and '9BetM2Ds' in row:
                row['9BetM2Ds'] = _rewrite_reward_csv(row['9BetM2Ds'], reward_by_kind)

    # 4. Rewrite monster/part/AI/skillset IDs in bV34YIJQ
    ai_map = rm.get('ai_orig_to_new') or {}
    mon_map = rm.get('monster_orig_to_new') or {}
    part_map = rm.get('monster_part_orig_to_new') or {}
    ss_map = rm.get('skill_set_orig_to_new') or {}
    orig_part_mon_ids: dict[int, str] = {}
    if isinstance(out.get('bV34YIJQ'), list):
        for idx, part in enumerate(out['bV34YIJQ']):
            if not isinstance(part, dict):
                continue
            ai = str(part.get('8a6gAwN9') or '')
            if ai in ai_map:
                part['8a6gAwN9'] = ai_map[ai]
            mid_mon = str(part.get('xqartN26') or '')
            if mid_mon:
                orig_part_mon_ids[idx] = mid_mon
            if mid_mon in mon_map:
                part['xqartN26'] = mon_map[mid_mon]
            pid_mon = str(part.get('6Yc4RkdM') or '')
            if pid_mon in part_map:
                part['6Yc4RkdM'] = part_map[pid_mon]
            ssid = str(part.get('A5x02C6a') or '')
            if ssid in ss_map:
                part['A5x02C6a'] = ss_map[ssid]

    # 5. Rewrite monster IDs in Bi6hVv34
    if mon_map and isinstance(out.get('Bi6hVv34'), list):
        for spawn in out['Bi6hVv34']:
            if isinstance(spawn, dict):
                mid_mon = str(spawn.get('xqartN26') or '')
                if mid_mon in mon_map:
                    spawn['xqartN26'] = mon_map[mid_mon]

    # 6. Rewrite skill/ability IDs and normalize Ha9G5sCS in Wp39QX52
    sk_map = rm.get('skill_orig_to_new') or {}
    ab_map = rm.get('ability_orig_to_new') or {}
    orig_skill_ids: dict[int, str] = {}
    if isinstance(out.get('Wp39QX52'), list):
        for idx, sk in enumerate(out['Wp39QX52']):
            if not isinstance(sk, dict):
                continue
            sid = str(sk.get('6E5u1xrs') or '')
            if sid:
                orig_skill_ids[idx] = sid
            if sid in sk_map:
                sk['6E5u1xrs'] = sk_map[sid]
            elif sid in ab_map:
                sk['6E5u1xrs'] = ab_map[sid]
            if 'Ha9G5sCS' in sk or '2kq0BpnD' in sk:
                sk['Ha9G5sCS'] = align_ha9g5scs_to_ops(sk.get('Ha9G5sCS', ''), sk.get('2kq0BpnD', ''))

    # 7. Localize GL/CoW monster names (wbet57nF/bV34YIJQ), enemy skill cast banners (Wp39QX52.G4L0YIB2),
    # and embedded MST_* placeholder tokens in Wp39QX52.Ha9G5sCS to Korean.
    localize_gl_battle_bundle(
        out,
        orig_part_mon_ids=orig_part_mon_ids,
        orig_skill_ids=orig_skill_ids,
    )

    return out


def resolve_cow_target_level(clash_scale: dict | None, orig_mid: str | None = None,
                             new_mid: str | None = None) -> int | None:
    """Resolve the CoW target echelon level from the player's direct Lv 1..99 selection.

    Priority: matching exvius_tfa.active.boss_level (requires mission_id/season
    ownership; legacy unowned arms are ignored), range-checked cow_levels[season],
    then the tier's start level (1/20/40/60/80).
    """
    tier = None
    if isinstance(clash_scale, dict) and clash_scale.get('minimum') is not None:
        try:
            tier = _COW_MIN_TO_TIER.get(int(clash_scale['minimum']))
        except (TypeError, ValueError):
            tier = None
    if tier is None:
        info = _cow_mission_info(new_mid=new_mid, orig_mid=orig_mid)
        if isinstance(info, dict) and info.get('tier') is not None:
            try:
                tier = int(info['tier'])
            except (TypeError, ValueError):
                tier = None
    if tier is None:
        return None

    # Allow an explicit player boss_level override if set in exvius_tfa.active.
    # An arm only applies when its mission_id/season actually owns this battle
    # AND its level falls inside this mission tier's unified range; legacy
    # entries carrying only boss_level (no mission_id/season) are ignored so a
    # stale selection can never leak into another mission/season/tier.
    tier_range = _COW_TIER_RANGES.get(tier)
    try:
        from ffbe_state import State
        player = getattr(State, 'player', None)
        data = getattr(player, 'data', None) or {}
        active = ((data.get('exvius_tfa') or {}).get('active') or {})
        info = _cow_mission_info(new_mid=new_mid, orig_mid=orig_mid)
        season = None
        if isinstance(info, dict) and info.get('cow_season') is not None:
            try:
                season = int(info['cow_season'])
            except (TypeError, ValueError):
                season = None
        if season is None:
            for cand in (new_mid, orig_mid):
                if cand is not None:
                    season = _cow_season_from_area(str(cand).strip()[:4])
                    if season is not None:
                        break
        if isinstance(active, dict) and active.get('boss_level') is not None:
            armed_mid = active.get('mission_id')
            armed_season = active.get('season', active.get('cow_season'))
            has_mission = armed_mid not in (None, '')
            has_season = armed_season is not None
            mismatch = False
            if has_mission:
                cands = {str(c) for c in (new_mid, orig_mid) if c is not None}
                if not cands or str(armed_mid) not in cands:
                    mismatch = True
            if has_season:
                if season is None:
                    mismatch = True
                else:
                    try:
                        if int(armed_season) != season:
                            mismatch = True
                    except (TypeError, ValueError):
                        mismatch = True
            if not (has_mission or has_season):
                print('JP: [COW_LV] ignored legacy unowned active boss_level=%r orig=%r new=%r season=%r'
                      % (active.get('boss_level'), orig_mid, new_mid, season), flush=True)
            elif mismatch:
                print('JP: [COW_LV] ownership mismatch armed_mid=%r armed_season=%r '
                      'orig=%r new=%r season=%r boss_level=%r'
                      % (armed_mid, armed_season, orig_mid, new_mid, season,
                         active.get('boss_level')), flush=True)
            else:
                boss_lv = active['boss_level']
                boss_lv_int = None
                if not isinstance(boss_lv, bool):
                    try:
                        boss_lv_int = int(boss_lv)
                    except (TypeError, ValueError):
                        boss_lv_int = None
                if boss_lv_int is not None and 1 <= boss_lv_int <= 99:
                    if tier_range is None or tier_range[0] <= boss_lv_int <= tier_range[1]:
                        return boss_lv_int
                    print('JP: [COW_LV] armed boss_level=%r out of tier=%r range=%r '
                          'orig=%r new=%r season=%r'
                          % (boss_lv_int, tier, tier_range, orig_mid, new_mid, season), flush=True)
                else:
                    print('JP: [COW_LV] invalid armed boss_level=%r orig=%r new=%r season=%r'
                          % (boss_lv, orig_mid, new_mid, season), flush=True)
        # Safe fallback: the persisted UI selection for this season, honoured
        # only when it falls inside this mission's unified tier range. Out-of-range
        # residues (other tier/season) fall through to the tier start level.
        levels = data.get('cow_levels')
        if season is not None and tier_range is not None and isinstance(levels, dict):
            sel = levels.get(str(season))
            if sel is None:
                sel = levels.get(season)
            if sel is not None and not isinstance(sel, bool):
                try:
                    sel_lv = int(sel)
                except (TypeError, ValueError):
                    sel_lv = None
                if sel_lv is not None and 1 <= sel_lv <= 99 and tier_range[0] <= sel_lv <= tier_range[1]:
                    print('JP: [COW_LV] fallback cow_levels[%r]=%r tier=%r orig=%r new=%r'
                          % (str(season), sel_lv, tier, orig_mid, new_mid), flush=True)
                    return sel_lv
                print('JP: [COW_LV] cow_levels[%r]=%r out of tier=%r range=%r orig=%r new=%r'
                      % (str(season), sel, tier, tier_range, orig_mid, new_mid), flush=True)
    except Exception as exc:  # noqa: BLE001
        print('JP: [COW_LV] resolve_cow_target_level failed orig=%r new=%r err=%r'
              % (orig_mid, new_mid, exc), flush=True)

    fallback_lv = _COW_TIER_START_LEVELS.get(tier, 1)
    print('JP: [COW_LV] fallback tier_start=%r tier=%r orig=%r new=%r'
          % (fallback_lv, tier, orig_mid, new_mid), flush=True)
    return fallback_lv


def _cow_season_from_area(area_id: str | None) -> int | None:
    """Map canonical CoW area ID to season 1..35 (7100..7104 / 9530..9531 -> S01..S05, 9500..9529 -> S06..S35)."""
    if not area_id:
        return None
    s = str(area_id).strip()
    if s in ('7100', '9530'):
        return 1
    if s in ('7101', '9531'):
        return 2
    if not s.isdigit():
        return None
    aid = int(s)
    if 7102 <= aid <= 7104:
        return aid - 7100 + 1
    if 9500 <= aid <= 9529:
        return aid - 9500 + 6
    return None


def _resolve_cow_season(
    cow_info: dict | None,
    bundle: dict,
    orig_mid: str | None = None,
    new_mid: str | None = None,
) -> int | None:
    """Resolve exact CoW season number (1..35) from gl_cow_rewards metadata or canonical area IDs."""
    if isinstance(cow_info, dict):
        if cow_info.get('cow_season') is not None:
            try:
                sn = int(cow_info['cow_season'])
                if 1 <= sn <= 35:
                    return sn
            except (TypeError, ValueError):
                pass
        for key in ('raw_area_id', 'served_area_id'):
            sn = _cow_season_from_area(cow_info.get(key))
            if sn is not None:
                return sn
    m_rows = bundle.get('1IfDqR4n')
    if isinstance(m_rows, list):
        for row in m_rows:
            if isinstance(row, dict):
                sn = _cow_season_from_area(row.get('uv60hgDW'))
                if sn is not None:
                    return sn
    for cand in (orig_mid, new_mid):
        if cand is not None:
            cs = str(cand).strip()
            if len(cs) == 8 and cs.isdigit():
                sn = _cow_season_from_area(cs[:4])
                if sn is not None:
                    return sn
    return None


def _cow_lv99_targets(season: int | None) -> tuple[int, int, int]:
    """Return era-calibrated Lv.99 (Stage 5) base (HP, DEF/SPR, ATK/MAG) targets for CoW season 1..35.

    Gambit HP multipliers are applied exactly once in `_apply_cow_gambit_effects()` when selected.
    """
    s = 1 if season is None else int(season)
    base_hp = _COW_BASE_HP_99.get(s, 800_000_000)
    if s <= 11:
        def_spr_99 = 350_000
    elif s == 12:
        def_spr_99 = 500_000
    elif s == 24:
        def_spr_99 = 750_000
    elif s <= 26:
        def_spr_99 = 500_000
    else:
        def_spr_99 = 750_000
    atk_mag_99 = _COW_BASE_ATK_MAG_99.get(s, 2_000)
    return base_hp, def_spr_99, atk_mag_99


def _cow_tier_permille(level: int) -> tuple[int, int, int]:
    """Return (hp_permille, def_spr_permille, atk_mag_mp_permille) for target CoW level 1..99."""
    lv = max(1, min(99, int(level)))
    first_lv, first_hp, first_def, first_atk = _COW_LEVEL_CURVE[0]
    if lv < first_lv:
        return (
            max(1, first_hp * lv // first_lv),
            max(1, first_def * lv // first_lv),
            max(1, first_atk * lv // first_lv),
        )
    for idx, (cur_lv, cur_hp, cur_def, cur_atk) in enumerate(_COW_LEVEL_CURVE):
        if lv == cur_lv:
            return cur_hp, cur_def, cur_atk
        if lv < cur_lv:
            prev_lv, prev_hp, prev_def, prev_atk = _COW_LEVEL_CURVE[idx - 1]
            span = cur_lv - prev_lv
            delta = lv - prev_lv
            return (
                prev_hp + (cur_hp - prev_hp) * delta // span,
                prev_def + (cur_def - prev_def) * delta // span,
                prev_atk + (cur_atk - prev_atk) * delta // span,
            )
    return 1000, 1000, 1000


def _scale_paired_target(target: int, raw_a: int, raw_b: int) -> tuple[int, int]:
    """Preserve raw_a:raw_b ratio around `target` when both are positive and unequal."""
    if raw_a > 0 and raw_b > 0 and raw_a != raw_b:
        total = raw_a + raw_b
        return (
            max(1, (target * 2 * raw_a + total // 2) // total),
            max(1, (target * 2 * raw_b + total // 2) // total),
        )
    return target, target


def _safe_int(val, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _ensure_cow_boss_immunities(row: dict) -> None:
    """Enforce CoW boss hidden immunities: Charm/Stop/Berserk >= 100 (Rcqa1Zt7[4..6]) and Death/Gravity ('1','2' in zPu2iUK8)."""
    raw_rcq = str(row.get('Rcqa1Zt7') or '').strip()
    rcq_tokens = [tok.strip() for tok in raw_rcq.split(',')] if raw_rcq else []
    vals = [_safe_int(tok, 0) for tok in rcq_tokens]
    if len(vals) < 7:
        vals.extend([0] * (7 - len(vals)))
    for idx in (4, 5, 6):
        if vals[idx] < 100:
            vals[idx] = 100
    row['Rcqa1Zt7'] = ','.join(str(v) for v in vals)

    raw_zpu = str(row.get('zPu2iUK8') or '').strip()
    existing = [tok.strip() for tok in raw_zpu.split(',') if tok.strip()] if raw_zpu else []
    merged = list(dict.fromkeys(['1', '2', *existing]))
    row['zPu2iUK8'] = ','.join(merged)


def _sanitize_cow_donor_part_rows(season: int | None, parts: list) -> None:
    """Clear S08/S24 donor normal-attack/EXP/steal residue on reconstructed part rows."""
    if season not in (8, 24) or not isinstance(parts, list):
        return
    for row in parts:
        if isinstance(row, dict):
            row.update(_COW_DONOR_PART_NEUTRAL)


def _cow_sequential_wave_parts(bundle: dict) -> tuple[int, set[str]]:
    """Return (wave_count, part_ids) when each phase spawns exactly one distinct boss."""
    phases = bundle.get('an6TB4WS')
    spawns = bundle.get('Bi6hVv34')
    if not isinstance(phases, list) or not isinstance(spawns, list):
        return 0, set()
    combat = [
        r for r in phases
        if isinstance(r, dict) and str(r.get('gou39JeI') or '2') == '2'
    ]
    if len(combat) < 2:
        return 0, set()
    groups: list[str] = []
    for ph in combat:
        gid = str(ph.get('2fY1IomW') or '')
        if not gid or gid in groups:
            return 0, set()
        groups.append(gid)
    if len(spawns) != len(groups):
        return 0, set()
    part_ids: set[str] = set()
    for gid in groups:
        matches = [
            s for s in spawns
            if isinstance(s, dict) and str(s.get('2fY1IomW') or '') == gid
        ]
        if len(matches) != 1:
            return 0, set()
        pid = str(matches[0].get('xqartN26') or '')
        if not pid or pid in part_ids:
            return 0, set()
        part_ids.add(pid)
    return len(groups), part_ids


def _apply_cow_s35_multi_wave(bundle: dict, wave_key: str, row_mid: str | None = None) -> dict:
    """Synthesize S35 T3/T4/T5 multi-wave phases/spawns/drops from the existing boss roster.

    The GL client resolves each combat phase's group ID directly from `Bi6hVv34`, and both the
    official phase-1 IDs (1709000173..175) and the synthesized follow-up IDs (1709000176..179)
    are absent from the JP `F_BATTLE_GROUP_MST` master, so no synthetic ID collides with master
    rows. The GL mission row still carries the single-wave `8xi6Xvyk=1` and the upstream phase
    template carries the final-phase `i2ar9yXM=1`; without rewriting both, the client stops after
    wave 1. Keep every synthesized phase/spawn/drop row aligned with its wave.
    """
    if not isinstance(bundle, dict):
        return bundle
    targets = _COW_S35_WAVE_MONSTERS.get(str(wave_key))
    group_ids = _COW_S35_WAVE_GROUP_IDS.get(str(wave_key))
    if not targets or not group_ids or len(targets) != len(group_ids):
        return bundle
    parts = bundle.get('bV34YIJQ')
    phases = bundle.get('an6TB4WS')
    spawns = bundle.get('Bi6hVv34')
    if not isinstance(parts, list) or not isinstance(phases, list) or not phases:
        return bundle
    if not isinstance(spawns, list) or not spawns:
        return bundle
    part_ids = {
        str(p.get('xqartN26') or '')
        for p in parts if isinstance(p, dict)
    }
    if not set(targets).issubset(part_ids):
        return bundle
    phase_tpl = phases[0] if isinstance(phases[0], dict) else None
    spawn_tpl = spawns[0] if isinstance(spawns[0], dict) else None
    if not isinstance(phase_tpl, dict) or not isinstance(spawn_tpl, dict):
        return bundle
    wave_count = len(targets)
    drops = bundle.get('y35YvQjZ')
    drop_tpl = drops[0] if isinstance(drops, list) and drops and isinstance(drops[0], dict) else None
    mid = str(row_mid if row_mid is not None else wave_key)
    new_phases = []
    new_spawns = []
    new_drops = []
    for idx, (mon, gid) in enumerate(zip(targets, group_ids), 1):
        ph = copy.deepcopy(phase_tpl)
        ph.update({
            'qo3PECw6': mid,
            '6v7y3QcJ': str(idx),
            'gou39JeI': '2',
            '6uIYE15X': gid,
            '2fY1IomW': gid,
            'i2ar9yXM': '1' if idx == wave_count else '0',
        })
        new_phases.append(ph)
        sp = copy.deepcopy(spawn_tpl)
        sp.update({
            '2fY1IomW': gid,
            'xqartN26': mon,
            'MxLFKZ13': '170,310',
            'Z0EN6jSh': '1',
            '3t7pZM5V': '2',
            'WJdBp9f0': '1',
            'm9BvFk2X': '1',
        })
        new_spawns.append(sp)
        if drop_tpl is not None:
            dr = copy.deepcopy(drop_tpl)
            dr.update({
                'qo3PECw6': mid,
                '6v7y3QcJ': str(idx),
                'xqartN26': mon,
                '6Yc4RkdM': '1',
                'Z0EN6jSh': '1',
            })
            new_drops.append(dr)
    bundle['an6TB4WS'] = new_phases
    bundle['Bi6hVv34'] = new_spawns
    if drop_tpl is not None:
        bundle['y35YvQjZ'] = new_drops
    # Align the served mission row's BattleWaves with the synthesized combat waves.
    mission_rows = bundle.get('1IfDqR4n')
    if isinstance(mission_rows, list):
        for row in mission_rows:
            if isinstance(row, dict) and str(row.get('qo3PECw6') or '') == mid:
                row['8xi6Xvyk'] = str(wave_count)
    return bundle


# Type 7 gambit AI ids are season-specific (9000/900011203 -> S12, 9001/900011317 -> S24).
_COW_GAMBIT_TYPE7_SEASONS = {
    '9000': 12,
    '900011203': 12,
    '9001': 24,
    '900011317': 24,
}


def _cow_gambit_type7_seasons() -> dict[str, int]:
    """Return the Type 7 gambit/AI-id -> allowed season map (JSON metadata overrides defaults)."""
    out = dict(_COW_GAMBIT_TYPE7_SEASONS)
    meta = _load_cow_gambit_ai().get('type7_seasons')
    if isinstance(meta, dict):
        for k, v in meta.items():
            try:
                out[str(k)] = int(v)
            except (TypeError, ValueError):
                continue
    return out


def _cow_gambit_season_mismatch(gid, season) -> bool:
    """True when Type 7 `gid` is restricted to a season different from `season`."""
    allowed = _cow_gambit_type7_seasons().get(str(gid))
    if allowed is None:
        return False
    if season is None:
        return True
    season_val = _strict_int_value(season)
    if season_val is None:
        return True
    return season_val != allowed


def _strict_int_value(value) -> int | None:
    """Accept only int (excluding bool) or a pure decimal integer string."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and re.fullmatch(r'-?[0-9]+', value):
        return int(value)
    return None


def _active_cow_gambit_ids(season: int | None = None, area_id=None) -> list[int]:
    try:
        if season is None:
            return []
        season_val = _strict_int_value(season)
        if season_val is None or season_val == 0:
            return []
        from ffbe_state import State
        player = getattr(State, 'player', None)
        data = getattr(player, 'data', None)
        if not isinstance(data, dict):
            return []
        stored_season = _strict_int_value(data.get('cow_tfa_gambit_season'))
        if stored_season is None or stored_season == 0 or stored_season != season_val:
            if data.get('cow_tfa_gambit_ids'):
                print('JP: [COW_GAMBIT] season mismatch stored=%r target=%r ids=%r'
                      % (stored_season, season_val, data.get('cow_tfa_gambit_ids')), flush=True)
            return []
        if area_id is not None:
            stored_area = _strict_int_value(data.get('cow_tfa_gambit_area'))
            if stored_area is None or stored_area == 0:
                if data.get('cow_tfa_gambit_ids'):
                    print('JP: [COW_GAMBIT] missing stored area for season=%r target_area=%r'
                          % (season_val, area_id), flush=True)
                return []
            if isinstance(area_id, (list, tuple, set, frozenset)):
                allowed_areas = {str(a) for a in area_id if a not in (None, '')}
            elif area_id not in (None, ''):
                allowed_areas = {str(area_id)}
            else:
                allowed_areas = set()
            if not allowed_areas or str(stored_area) not in allowed_areas:
                if data.get('cow_tfa_gambit_ids'):
                    print('JP: [COW_GAMBIT] area mismatch stored=%r allowed=%r season=%r'
                          % (stored_area, sorted(allowed_areas), season_val), flush=True)
                return []
        raw = data.get('cow_tfa_gambit_ids')
        if isinstance(raw, str):
            raw = raw.split(',')
        if not isinstance(raw, (list, tuple)):
            return []
        out: list[int] = []
        seen: set[int] = set()
        for val in raw:
            try:
                gid = _strict_int_value(val)
            except Exception as exc:  # noqa: BLE001
                print('JP: [COW_GAMBIT] skipped invalid element=%r season=%r err=%r'
                      % (val, season_val, exc), flush=True)
                continue
            if gid is None or gid <= 0:
                if val not in (None, ''):
                    print('JP: [COW_GAMBIT] skipped bad gambit id=%r season=%r'
                          % (val, season_val), flush=True)
                continue
            if gid not in seen:
                seen.add(gid)
                out.append(gid)
        return out
    except Exception as exc:  # noqa: BLE001
        print('JP: [COW_GAMBIT] _active_cow_gambit_ids failed season=%r area=%r err=%r'
              % (season, area_id, exc), flush=True)
        return []


def _parse_gambit_param_ints(param) -> list[int] | None:
    out: list[int] = []
    for tok in str(param or '').split(','):
        try:
            out.append(int(tok.strip()))
        except (TypeError, ValueError):
            return None
    return out


def _load_cow_gambit_ai() -> dict:
    """Load bundled CoW Type 7 AI/skill-set/master rows (cached)."""
    global _cow_gambit_ai_cache
    if _cow_gambit_ai_cache is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cow_gambit_ai.json')
        try:
            with open(path, encoding='utf-8') as fh:
                raw = json.load(fh)
            _cow_gambit_ai_cache = raw if isinstance(raw, dict) else {}
        except (OSError, ValueError, TypeError):
            _cow_gambit_ai_cache = {}
    return _cow_gambit_ai_cache


def _apply_cow_gambit_ai(bundle: dict, gambit_ai_ids: list[str],
                         season: int | None = None) -> None:
    """Type 7: swap boss part AI/skill-set to the gambit AI and inject its skill rows."""
    if not isinstance(bundle, dict) or not gambit_ai_ids:
        return
    parts = bundle.get('bV34YIJQ')
    if not isinstance(parts, list):
        return
    ids: list[str] = []
    for x in gambit_ai_ids:
        val = _strict_int_value(x)
        if val is None or val <= 0:
            continue
        if _cow_gambit_season_mismatch(val, season):
            continue
        sid = str(val)
        if sid not in ids:
            ids.append(sid)
    if not ids:
        return
    targets = [
        row for row in parts
        if isinstance(row, dict) and str(row.get('8a6gAwN9') or '0') not in ('', '0')
    ]
    if not targets:
        targets = [row for row in parts if isinstance(row, dict)]
    for idx, row in enumerate(targets):
        gid = ids[idx] if len(ids) == len(targets) else ids[0]
        row['8a6gAwN9'] = gid
        row['A5x02C6a'] = gid

    data = _load_cow_gambit_ai()
    if not data:
        return
    skill_rows = data.get('skill_rows') if isinstance(data.get('skill_rows'), dict) else {}
    skill_sets = data.get('skill_set_rows') if isinstance(data.get('skill_set_rows'), dict) else {}
    skills = bundle.get('Wp39QX52')
    if not isinstance(skills, list):
        skills = []
    existing = {
        str(sk.get('6E5u1xrs'))
        for sk in skills if isinstance(sk, dict) and sk.get('6E5u1xrs') is not None
    }
    changed = False
    for gid in dict.fromkeys(ids):
        ss = skill_sets.get(gid)
        if not isinstance(ss, dict):
            continue
        for sid in str(ss.get('7qxLC5hP') or '').split(','):
            sid = sid.strip()
            if not sid or sid in existing:
                continue
            row = skill_rows.get(sid)
            # Runtime guard: only bundled/defined skill rows may enter Wp39QX52.
            if not isinstance(row, dict) or str(row.get('6E5u1xrs') or '') != sid:
                continue
            skills.append(copy.deepcopy(row))
            existing.add(sid)
            changed = True
    if changed:
        bundle['Wp39QX52'] = skills


def _apply_cow_gambit_effects(bundle, gambit_ids: list[int],
                              season: int | None = None) -> None:
    """Apply selected F_TFA_GAMBIT_MST enemy stat (type 1), resist (type 2), and AI (type 7) effects.

    Accepts either a battle bundle dict (preferred; enables Type 7 AI/skill-set swap and
    Wp39QX52 skill-row injection) or a bare bV34YIJQ part list for backward compatibility.
    """
    if not gambit_ids:
        return
    is_bundle = isinstance(bundle, dict)
    parts = bundle.get('bV34YIJQ') if is_bundle else bundle
    if not isinstance(parts, list):
        return
    try:
        import jp_cow_ui as _cu
        tbl = _cu._gambit_tables()
    except Exception:  # noqa: BLE001
        return
    mst = tbl.get('mst') or {}
    stat_pct = {
        '9NBV1XCS': 0,  # ATK
        'Pn5w9dfh': 0,  # DEF
        '84FJM3PD': 0,  # MAG
        'T8xMDAZ4': 0,  # SPR
        'fh31sk7B': 0,  # HP
    }
    elem_add = [0] * 8
    gambit_ai_ids: list[str] = []
    seen_gids: set[int] = set()
    for raw_gid in gambit_ids:
        try:
            gid = int(raw_gid)
        except (TypeError, ValueError):
            continue
        if gid in seen_gids:
            continue
        seen_gids.add(gid)
        row = mst.get(str(gid))
        if not isinstance(row, dict):
            continue
        # a4hXTIm0: 1 = enemy target, 0 = party target (party debuffs are not boss buffs).
        if str(row.get('a4hXTIm0') or '') != '1':
            continue
        gtype = str(row.get('sx4kyW0i') or '')
        param = row.get('xHZj7Va5')
        if gtype == '1':
            # xHZj7Va5 order: ATK,DEF,MAG,SPR,HP,?,?
            vals = _parse_gambit_param_ints(param)
            if not vals or len(vals) < 5:
                continue
            stat_pct['9NBV1XCS'] += vals[0]
            stat_pct['Pn5w9dfh'] += vals[1]
            stat_pct['84FJM3PD'] += vals[2]
            stat_pct['T8xMDAZ4'] += vals[3]
            stat_pct['fh31sk7B'] += vals[4]
        elif gtype == '2':
            vals = _parse_gambit_param_ints(param)
            if not vals:
                continue
            for idx, val in enumerate(vals[:8]):
                elem_add[idx] += val
        elif gtype == '7':
            if _cow_gambit_season_mismatch(gid, season):
                continue
            # xHZj7Va5: comma-separated gambit AI/skill-set IDs (e.g. 900011203,900011203,900011203).
            vals = _parse_gambit_param_ints(param)
            if not vals:
                continue
            for val in vals:
                if val > 0:
                    aid = str(val)
                    if aid not in gambit_ai_ids:
                        gambit_ai_ids.append(aid)
    if any(stat_pct.values()) or any(elem_add):
        for row in parts:
            if not isinstance(row, dict):
                continue
            for key, pct in stat_pct.items():
                if not pct or key not in row:
                    continue
                val = _safe_int(row.get(key))
                if val <= 0:
                    continue
                row[key] = str(int(val * (100 + pct) // 100))
            if any(elem_add) and 'hn42BL3Q' in row:
                raw = str(row.get('hn42BL3Q') or '')
                tokens = [t.strip() for t in raw.split(',')] if raw else []
                changed = False
                for idx, add in enumerate(elem_add):
                    if not add or idx >= len(tokens):
                        continue
                    try:
                        cur = int(tokens[idx])
                    except ValueError:
                        continue
                    tokens[idx] = str(cur + add)
                    changed = True
                if changed:
                    row['hn42BL3Q'] = ','.join(tokens)
    if gambit_ai_ids:
        if is_bundle:
            _apply_cow_gambit_ai(bundle, gambit_ai_ids, season=season)
        else:
            allowed_ai_ids = [
                gid for gid in gambit_ai_ids
                if not _cow_gambit_season_mismatch(gid, season)
            ]
            if allowed_ai_ids:
                targets = [
                    row for row in parts
                    if isinstance(row, dict) and str(row.get('8a6gAwN9') or '0') not in ('', '0')
                ] or [row for row in parts if isinstance(row, dict)]
                for idx, row in enumerate(targets):
                    gid = allowed_ai_ids[idx] if len(allowed_ai_ids) == len(targets) else allowed_ai_ids[0]
                    row['8a6gAwN9'] = gid
                    row['A5x02C6a'] = gid


def _find_skill_indices_1based(skill_ids: list[str], targets: tuple[str, ...]) -> dict[str, int]:
    """Return {skill_id: 1-based index} for the first occurrence of each target skill ID."""
    want = set(targets)
    found: dict[str, int] = {}
    for idx, sid in enumerate(skill_ids, 1):
        s = str(sid).strip()
        if s in want and s not in found:
            found[s] = idx
            if len(found) == len(want):
                break
    return found


def _make_kyros_counter_ai_row(ai_id: str, seq: int, label: str,
                               cond_prefix: str, flag_id: int, skill_idx: int) -> dict:
    return {
        '8a6gAwN9': str(ai_id),
        'w7VR6ypY': str(seq),
        'WhQL5ev9': label,
        'B2FW5Qjq': (
            f'{cond_prefix}@0:non:non:non@0:non:non:non@0:non:non:non@#'
            f'flg_off:{flag_id}@skill:{skill_idx}@non:0@non:0@non:0@'
        ),
        'ry3J4UNG': '0',
        '9Fe2mBtK': 'flg_off',
        '0wEykBj5': str(flag_id),
        'J38o4DRA': 'skill',
        '8vTj4XRb': str(skill_idx),
        'piK07TV4': '2',
        'VuUTL8v6': 'random:0',
        'z5hB3P01': (
            f'skill@{flag_id},1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,@'
            '-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,'
        ),
        'ixDq7yJ8': '100.00',
    }


def build_cow_s3_kyros_counter_ai_rows(
    base_rows: list[dict],
    new_ai_id: str,
    phys_idx: int | None,
    mag_idx: int | None,
) -> list[dict]:
    """Clone S3 Kyros AI rows under `new_ai_id` with physical/magic counter rows prepended.

    Counters share turn-reset flag 19 (phys: special_attack or normal attack) and flag 20
    (magic_attack) so each counter fires at most once per turn without blocking normal AI.
    """
    ordered = sorted(
        (dict(r) for r in base_rows if isinstance(r, dict)),
        key=lambda r: _safe_int(r.get('w7VR6ypY'), 0),
    )
    label = str(ordered[0].get('WhQL5ev9') or f'TFA 3: Kyros ({new_ai_id})') if ordered else f'TFA 3: Kyros ({new_ai_id})'
    existing_conds = {str(r.get('B2FW5Qjq') or '') for r in ordered}
    counters: list[dict] = []
    specs = []
    if phys_idx is not None and phys_idx >= 1:
        specs.append(('1:0:before_turn_special_attack:1', _COW_S3_KYROS_COUNTER_PHYS_FLAG, phys_idx))
        specs.append(('5:0:before_turn_attack:1', _COW_S3_KYROS_COUNTER_PHYS_FLAG, phys_idx))
    if mag_idx is not None and mag_idx >= 1:
        specs.append(('1:0:before_turn_magic_attack:1', _COW_S3_KYROS_COUNTER_MAG_FLAG, mag_idx))
    for cond_prefix, flag_id, sk_idx in specs:
        marker = f'{cond_prefix}@'
        skill_marker = f'skill:{sk_idx}@'
        if any(marker in c and skill_marker in c for c in existing_conds):
            continue
        counters.append(_make_kyros_counter_ai_row(
            new_ai_id, len(counters) + 1, label, cond_prefix, flag_id, sk_idx,
        ))
    if not counters:
        for row in ordered:
            row['8a6gAwN9'] = str(new_ai_id)
        return ordered
    shift = len(counters)
    out = list(counters)
    for row in ordered:
        row['8a6gAwN9'] = str(new_ai_id)
        row['w7VR6ypY'] = str(_safe_int(row.get('w7VR6ypY'), 0) + shift)
        out.append(row)
    return out


def _apply_cow_s3_kyros_fixes(bundle: dict) -> None:
    """Fix S3 Kyros per-turn action count ('1,1' -> '30,30') and wire counter AI rows."""
    parts = bundle.get('bV34YIJQ')
    if not isinstance(parts, list):
        return
    kyros_parts = [
        row for row in parts
        if isinstance(row, dict) and (
            str(row.get('xqartN26') or '') in _COW_S3_KYROS_PART_ID_SET
            or str(row.get('8a6gAwN9') or '') in _COW_S3_KYROS_PART_ID_SET
        )
    ]
    if not kyros_parts:
        return
    for row in kyros_parts:
        if str(row.get('4Y2DGP7m') or '').strip() == '1,1':
            row['4Y2DGP7m'] = '30,30'

    skills = bundle.get('Wp39QX52')
    skill_ids = [
        str(sk.get('6E5u1xrs') or '') if isinstance(sk, dict) else ''
        for sk in (skills if isinstance(skills, list) else [])
    ]
    idx_map = _find_skill_indices_1based(
        skill_ids,
        (_COW_S3_KYROS_COUNTER_PHYS_SKILL, _COW_S3_KYROS_COUNTER_MAG_SKILL),
    )
    phys_idx = idx_map.get(_COW_S3_KYROS_COUNTER_PHYS_SKILL)
    mag_idx = idx_map.get(_COW_S3_KYROS_COUNTER_MAG_SKILL)

    ai_list = bundle.get('ai')
    if isinstance(ai_list, list):
        for row in kyros_parts:
            orig_ai = str(row.get('8a6gAwN9') or '')
            if orig_ai not in _COW_S3_KYROS_AI_REMAP:
                continue
            new_ai = _COW_S3_KYROS_AI_REMAP[orig_ai]
            if any(isinstance(r, dict) and str(r.get('8a6gAwN9') or '') == new_ai for r in ai_list):
                row['8a6gAwN9'] = new_ai
                continue
            base_rows = [
                r for r in ai_list
                if isinstance(r, dict) and str(r.get('8a6gAwN9') or '') == orig_ai
            ]
            if base_rows and (phys_idx is not None or mag_idx is not None):
                ai_list.extend(build_cow_s3_kyros_counter_ai_rows(
                    base_rows, new_ai, phys_idx, mag_idx,
                ))
                row['8a6gAwN9'] = new_ai
                continue
            if new_ai in _s3_kyros_ai_installed:
                row['8a6gAwN9'] = new_ai
    else:
        for row in kyros_parts:
            orig_ai = str(row.get('8a6gAwN9') or '')
            new_ai = _COW_S3_KYROS_AI_REMAP.get(orig_ai)
            if new_ai and new_ai in _s3_kyros_ai_installed:
                row['8a6gAwN9'] = new_ai


def install_cow_s3_kyros_ai_master(server) -> int:
    """Clone S3 Kyros (900011100..900011104) AI rows in Ver*_PCm9K3no.dat with counter rows.

    Reads the exact 1-based indices of 901074/901075 dynamically from Ver*_B9K8ULHc.dat so the
    counter rows never drift across tiers. Reuses jp_compat's DAT cipher helpers and records a
    stamp file so subsequent boots skip decryption/scanning.
    """
    from pathlib import Path
    try:
        import jp_compat as _jc
        import jp_korean as _jk
    except Exception:  # noqa: BLE001
        return 0
    native_files = _jk._resolve_native_files(server)
    if native_files is None:
        return 0
    native_files = Path(native_files)
    dirs = (
        native_files / 'res' / 'mst',
        native_files / 'ffbe' / 'mst_ko',
        native_files / 'ffbe' / 'mst',
        native_files,
    )
    ai_targets: list[Path] = []
    ss_targets: list[Path] = []
    seen_ai: set[str] = set()
    seen_ss: set[str] = set()
    for folder in dirs:
        if not folder.is_dir():
            continue
        for p in sorted(folder.glob('Ver*_PCm9K3no.dat')):
            rp = str(p.resolve())
            if rp not in seen_ai:
                seen_ai.add(rp)
                ai_targets.append(p)
        for p in sorted(folder.glob('Ver*_B9K8ULHc.dat')):
            rp = str(p.resolve())
            if rp not in seen_ss:
                seen_ss.add(rp)
                ss_targets.append(p)
    if not ai_targets or not ss_targets:
        return 0

    stamp_dir = next((d for d in dirs if d.is_dir()), None)
    if stamp_dir is None:
        return 0
    stamp_path = stamp_dir / '.cow_s3_kyros_ai_stamp.json'
    stamp_ver = 'v1-f19f20'

    def _target_stats():
        stats = {}
        for target in ai_targets + ss_targets:
            try:
                st = target.stat()
            except OSError:
                return None
            stats[str(target.resolve())] = [st.st_size, st.st_mtime_ns]
        return stats

    current_stats = _target_stats()
    if current_stats is not None:
        try:
            stamp = json.loads(stamp_path.read_text(encoding='utf-8'))
        except (OSError, ValueError, TypeError):
            stamp = None
        if (
            isinstance(stamp, dict)
            and stamp.get('version') == stamp_ver
            and stamp.get('files') == current_stats
        ):
            _s3_kyros_ai_installed.update(str(v) for v in (stamp.get('installed') or ()))
            return 0

    # Resolve 1-based 901074/901075 indices dynamically from Ver*_B9K8ULHc.dat.
    skill_indices: dict[str, dict[str, int]] = {}
    for target in ss_targets:
        try:
            raw = target.read_bytes().decode('ascii')
        except (OSError, UnicodeDecodeError):
            continue
        for ln in raw.splitlines():
            if not ln.strip():
                continue
            try:
                row = _jc._cow_dat_decode_row(ln, 'p6iXmLh4')
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(row, dict):
                continue
            ssid = str(row.get('A5x02C6a') or '')
            if ssid not in _COW_S3_KYROS_PART_ID_SET or ssid in skill_indices:
                continue
            toks = [t.strip() for t in str(row.get('7qxLC5hP') or '').split(',') if t.strip()]
            found = _find_skill_indices_1based(
                toks,
                (_COW_S3_KYROS_COUNTER_PHYS_SKILL, _COW_S3_KYROS_COUNTER_MAG_SKILL),
            )
            if found:
                skill_indices[ssid] = found
    if not skill_indices:
        return 0

    total = 0
    all_ok = True
    ready_ids: set[str] | None = None
    for target in ai_targets:
        try:
            raw_bytes = target.read_bytes()
            eol = b'\r\n' if b'\r\n' in raw_bytes else b'\n'
            raw = raw_bytes.decode('ascii')
        except (OSError, UnicodeDecodeError):
            all_ok = False
            continue
        lines = [ln for ln in raw.splitlines() if ln.strip()]
        if not lines:
            continue
        try:
            first_inner = _jc._cow_dat_decrypt_layer(lines[0], 'yFr6Kj3P')
            pad = first_inner[-1] if first_inner else 0
            double_pad = bool(first_inner) and 1 <= pad <= 16 and first_inner[-pad:] == bytes([pad]) * pad
        except Exception:  # noqa: BLE001
            double_pad = False
        existing_ids: set[str] = set()
        base_by_id: dict[str, list[dict]] = {}
        for ln in lines:
            try:
                row = _jc._cow_dat_decode_row(ln, 'yFr6Kj3P')
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(row, dict):
                continue
            aid = str(row.get('8a6gAwN9') or '')
            if not aid:
                continue
            existing_ids.add(aid)
            if aid in _COW_S3_KYROS_PART_ID_SET:
                base_by_id.setdefault(aid, []).append(row)

        additions: list[dict] = []
        target_ready: set[str] = set()
        for orig_ai, new_ai in _COW_S3_KYROS_AI_REMAP.items():
            if new_ai in existing_ids:
                target_ready.add(new_ai)
                continue
            base_rows = base_by_id.get(orig_ai)
            idx_map = skill_indices.get(orig_ai)
            if not base_rows or not idx_map:
                continue
            phys_idx = idx_map.get(_COW_S3_KYROS_COUNTER_PHYS_SKILL)
            mag_idx = idx_map.get(_COW_S3_KYROS_COUNTER_MAG_SKILL)
            if phys_idx is None and mag_idx is None:
                continue
            additions.extend(build_cow_s3_kyros_counter_ai_rows(
                base_rows, new_ai, phys_idx, mag_idx,
            ))
            target_ready.add(new_ai)
        if not additions:
            ready_ids = target_ready if ready_ids is None else (ready_ids & target_ready)
            continue
        try:
            new_lines = [_jc._cow_dat_encrypt_row(r, 'yFr6Kj3P', double_pad) for r in additions]
        except Exception as exc:  # noqa: BLE001
            all_ok = False
            print('JP battle source: S3 Kyros AI encrypt skipped (%r)' % (exc,), flush=True)
            continue
        out_bytes = eol.join(ln.encode('ascii') for ln in lines + new_lines) + eol
        try:
            _jk._write_dat_atomic(target, out_bytes)
            _jk._unlink_index_files(native_files, 'PCm9K3no', target.name)
            total = max(total, len(additions))
            ready_ids = target_ready if ready_ids is None else (ready_ids & target_ready)
        except OSError as exc:
            all_ok = False
            print('JP battle source: S3 Kyros AI write failed %s (%r)' % (target.name, exc), flush=True)
    final_ready = ready_ids or set()
    if total:
        _jk._LAST_MST_SCAN_SIG.pop(str(native_files.resolve()), None)
        print(
            'JP battle source: S3 Kyros counter AI injected rows=%d ids=%s'
            % (total, sorted(final_ready)),
            flush=True,
        )
    if all_ok and final_ready:
        _s3_kyros_ai_installed.update(final_ready)
        final_stats = _target_stats()
        if final_stats is not None:
            try:
                stamp = {
                    'version': stamp_ver,
                    'installed': sorted(final_ready),
                    'files': final_stats,
                }
                _jk._write_dat_atomic(
                    stamp_path,
                    (json.dumps(stamp, sort_keys=True) + '\n').encode('utf-8'),
                )
            except OSError:
                pass
    elif not all_ok:
        try:
            stamp_path.unlink(missing_ok=True)
        except OSError:
            pass
    return total



# v0.2.8-hotfix4: CoW boss attack-effect variety catalog.
# Every (5A8SmwyC, a9DvZ70c) pair below is a verbatim JP F_ABILITY_MST row whose
# 40:<id> effects all exist in JP F_EFFECT_MST. Placeholder values themselves are
# excluded. Selection uses crc32(f'{skill_id}|{pool_key}') % len(pool).
_COW_SKILL_EFFECT_PLACEHOLDERS = frozenset({
    '40:5002530:1:1:0',
    '40:4000010:1:1:0',
    '40:2000240:2:4:0&40:2000241:1:2:0',
})
_COW_EFFECT_MAGIC_OPS = frozenset({'9', '15', '40', '72', '84', '139', '140', '144', '146'})
_COW_EFFECT_PHYS_OPS = frozenset({'1', '21', '35', '41', '43', '52', '70', '112', '1016'})
_COW_EFFECT_DRAIN_OPS = frozenset({'10', '25'})
_COW_EFFECT_STATUS_OPS = frozenset({'6', '29', '81', '88', '89', '95', '128', '155', '156'})
_COW_EFFECT_DEBUFF_OPS = frozenset({'24', '59', '68', '69'})
# Ops that actually deal damage (used only to gate empty-effect placeholder repair;
# pure passive/meta skills with '' stay untouched).
_COW_DAMAGE_OPS = frozenset({
    '1', '9', '10', '15', '21', '25', '35', '40', '41', '43', '52', '70', '72',
    '84', '112', '139', '140', '144', '146', '1016',
})

_COW_EFFECT_CATALOG: dict[str, tuple[tuple[str, str], ...]] = {
    'buff_all_e0': (('40:1003140:1:1:0&40:1003140:1:1:0', '42:100:2:2'), ('40:3000560:1:1:0&40:3000561:2:1:0', '120:100:2:2'), ('40:3000570:1:2:0', '120:100:2:2'), ('40:3000570:1:2:0', '80:100:2:2')),
    'buff_all_e1': (('40:5019660:2:4:0&40:5019670:1:4:0', '365:100:2:2'), ('40:5033250:1:1:0&40:5033260:1:1:0&40:5009630:2:4:0', '70:12:2:2-76:12:2:2-82:12:2:2-88:12:2:2-94:12:2:2-100:12:2:2-106:12:2:2-112:16:2:2')),
    'buff_all_e2': (('40:5006250:1:2:0', '80:100:2:2'), ('40:5012730:1:2:0', '240:100:2:2')),
    'buff_all_e4': (('40:2000190:2:4:0&40:2000191:1:4:0', '133:11:2:2-145:11:2:2-157:11:2:2-169:11:2:2-181:11:2:2-193:11:2:2-205:11:2:2-217:11:2:2-229:12:2:2'), ('40:5028850:1:1:0&40:5028850:1:1:0&40:5028850:1:1:0', '42:100:2:2'), ('40:5032890:2:4:0@40:5032891:1:4:0@40:99999999:1:1:0@40:5015790:1:1:0&40:5015780:2:1:0&40:5017510:1:1:0&40:5017500:2:1:0', '70:14:2:2-76:14:2:2-82:14:2:2-88:14:2:2-94:14:2:2-100:14:2:2-106:16:2:2@112:100:2:2@70:100:2:2@70:100:2:2')),
    'buff_all_e6': (('40:5023110:1:2:0@40:5017850:2:1:0&40:5017860:1:1:0', '140:100:2:2@80:100:2:2'),),
    'buff_all_e7': (('40:5000090:1:3:0', '40:100:3:2'), ('40:5000091:1:3:0', '50:20:2:2-55:20:2:2-60:20:2:2-65:20:2:2-70:20:2:2'), ('40:5020700:2:4:0&40:5020690:1:4:0', '140:14:2:2-170:14:2:2-200:14:2:2-230:14:2:2-260:14:2:2-290:14:2:2-320:16:2:2'), ('40:5032890:2:4:0@40:5032891:1:4:0@40:5015710:1:1:0&40:5015700:2:1:0&40:5017410:1:1:0&40:5017400:2:1:0', '70:14:2:2-76:14:2:2-82:14:2:2-88:14:2:2-94:14:2:2-100:14:2:2-106:16:2:2@112:100:2:2@70:100:2:2@112:100:2:2')),
    'buff_all_e8': (('40:2000360:1:4:0&40:2000361:2:4:0', '350:100:2:2'), ('40:5007140:1:4:0&40:5003740:2:4:0&40:5003740:2:4:0', '120:100:2:2')),
    'buff_all_emulti': (('40:5003670:2:4:0&40:5024480:1:2:0', '100:100:2:2'),),
    'buff_ally_e0': (('40:2000150:1:1:0&40:3000340:1:2:0&40:3000341:2:2:0', '100:100:3:2'), ('40:3000000:1:1:0&40:3000001:2:1:0', '100:100:3:2'), ('40:3000000:1:1:0&40:3000001:2:1:0', '110:100:3:2'), ('40:3000000:1:1:0&40:3000001:2:1:0', '40:100:2:2')),
    'buff_ally_e7': (('40:3000020:1:1:0&40:3000021:2:1:0', '120:100:2:2'), ('40:3000580:1:1:0&40:3000581:2:1:0&40:5002090:2:4:0', '120:100:2:2')),
    'buff_self_e0': (('40:3000000:1:1:0&40:3000001:2:1:0', '110:100:3:2'), ('40:3000000:1:1:0&40:3000001:2:1:0', '90:100:2:2'), ('40:3000000:1:1:0&40:3000001:2:1:0&40:5017370:1:1:0', '90:100:2:2'), ('40:3000000:1:3:0&40:3000001:2:3:0', '90:100:2:2')),
    'buff_single_e0': (('40:1000152:1:1:0', '42:100:2:2'), ('40:2000310:1:3:0&40:2000311:1:8:40', '130:100:3:2'), ('40:2000470:1:1:0', '120:100:2:2'), ('40:3000000:1:1:0&40:3000001:2:1:0', '110:100:3:2')),
    'buff_single_e1': (('40:2000040:1:1:0&40:2000041:2:4:0', '240:100:2:2'), ('40:5028300:1:1:0', '52:10:2:2-60:10:2:2-68:10:2:2-76:10:2:2-84:10:2:2-92:10:2:2-100:40:2:2')),
    'buff_single_e2': (('40:5033980:1:1:0', '130:100:2:2'),),
    'buff_single_e3': (('40:5002760:1:1:0@40:3000300:1:3:0', '70:100:2:2'), ('40:5009050:2:4:0@40:5039607:1:1:0', '42:100:2:2@42:7:2:2-48:7:2:2-54:7:2:2-60:7:2:2-66:7:2:2-72:7:2:2-78:7:2:2-84:7:2:2-90:44:2:2')),
    'buff_single_e4': (('40:5018750:1:1:0@40:3000330:1:3:0', '42:100:2:2'),),
    'buff_single_e6': (('40:5028310:1:1:0', '52:10:2:2-60:10:2:2-68:10:2:2-76:10:2:2-84:10:2:2-92:10:2:2-100:40:2:2'),),
    'buff_single_e7': (('40:2000420:1:1:0&40:2000421:2:4:0', '450:100:2:2'), ('40:3000720:1:1:0', '80:100:2:2'), ('40:5009050:2:4:0@40:5039608:1:1:0', '42:100:2:2@42:7:2:2-48:7:2:2-54:7:2:2-60:7:2:2-66:7:2:2-72:7:2:2-78:7:2:2-84:7:2:2-90:44:2:2')),
    'buff_single_e8': (('40:5031790:1:1:0&40:5003720:2:4:0&40:5003720:2:4:0', '60:100:2:2'),),
    'buff_single_emulti': (('40:5028320:1:1:0&40:5005330:2:4:0', '42:7:2:2-48:7:2:2-54:7:2:2-60:7:2:2-66:7:2:2-72:7:2:2-78:7:2:2-84:7:2:2-90:44:2:2'), ('40:5028320:1:1:0&40:5009700:2:4:0', '42:7:2:2-48:7:2:2-54:7:2:2-60:7:2:2-66:7:2:2-72:7:2:2-78:7:2:2-84:7:2:2-90:44:2:2'), ('40:5031920:1:1:0', '150:100:2:2')),
    'debuff_all_e0': (('40:2000111:1:1:0&40:5000330:1:1:0', '80:100:3:2'), ('40:3000110:1:1:0', '120:100:2:2'), ('40:3000110:1:1:0@120:3000100:1:2:0', '120:100:2:2@120:100:2:2'), ('40:3000120:1:2:0&40:3000121:2:2:0', '120:100:2:2')),
    'debuff_all_e4': (('40:2000190:2:4:0&40:2000191:1:4:0', '133:11:2:2-145:11:2:2-157:11:2:2-169:11:2:2-181:11:2:2-193:11:2:2-205:11:2:2-217:11:2:2-229:12:2:2'),),
    'debuff_ally_e0': (('40:3000110:1:1:0', '120:100:2:2'), ('40:3000510:1:1:0&40:3000511:2:1:0', '130:100:3:2'), ('40:3000580:1:1:0&40:3000581:2:1:0', '120:100:2:2'), ('40:3000580:1:1:0&40:3000581:2:1:0', '120:100:3:2')),
    'debuff_self_e0': (('40:3000020:1:1:0&40:3000021:2:1:0', '120:100:2:2'), ('40:3000580:1:1:0&40:3000581:2:1:0', '120:100:2:2'), ('40:3000590:1:1:0&40:3000591:2:1:0', '130:100:3:2'), ('40:5000060:1:1:0', '120:100:3:2')),
    'debuff_single_e0': (('40:3000110:1:1:0', '120:100:2:2'), ('40:3000110:1:1:0', '120:100:3:2'), ('40:3000230:1:1:0', '130:100:2:2'), ('40:3000230:1:1:0&40:3000560:1:1:0&40:3000561:2:1:0', '130:100:2:2')),
    'drain_all_e0': (('40:5010140:1:2:0&100:2000310:1:1:0&100:2000311:1:9:40&125:2000312:1:7:0', '200:100:2:2'),),
    'drain_self_e0': (('40:3000000:1:1:0&40:3000001:2:1:0', '90:100:2:2'),),
    'magic_all_e0': (('40:2000000:1:1:0', '80:100:2:2'), ('40:2000010:1:2:0', '80:100:2:2'), ('40:2000010:1:2:0', '95:100:2:2'), ('40:2000020:1:2:0', '150:100:2:2')),
    'magic_all_e1': (('40:2000000:1:1:0@40:5028060:2:1:0&40:5028070:1:1:0', '80:100:2:2'), ('40:2000010:1:2:0', '95:100:2:2'), ('40:2000010:1:2:0&40:5001770:2:4:0', '95:100:2:2'), ('40:2000010:1:2:0&40:5001930:2:4:0', '95:100:2:2')),
    'magic_all_e2': (('40:2000060:1:2:0', '145:100:2:2'), ('40:2000070:1:2:0@40:3000280:1:2:0&40:3000281:2:2:0', '50:25:2:2-80:25:2:2-110:25:2:2-140:25:2:2@120:100:2:2'), ('40:2000080:1:2:0', '240:100:2:2'), ('40:5012660:1:2:0&40:5003710:2:4:0', '240:100:2:2')),
    'magic_all_e3': (('40:2000100:1:1:0', '70:100:2:2'), ('40:2000110:1:2:0&40:5002080:2:4:0', '80:100:2:2'), ('40:2000120:1:2:0', '70:100:2:2'), ('40:2000130:1:2:0', '150:100:2:2')),
    'magic_all_e4': (('40:2000170:1:2:0', '110:100:2:2'), ('40:2000180:1:2:0', '190:100:2:2'), ('40:2000190:2:4:0&40:2000191:1:4:0', '133:11:2:2-145:11:2:2-157:11:2:2-169:11:2:2-181:11:2:2-193:11:2:2-205:11:2:2-217:11:2:2-229:12:2:2'), ('40:2000190:2:4:0&40:2000191:1:4:0&40:5008650:1:4:0', '133:12:2:2-145:12:2:2-157:12:2:2-169:12:2:2-181:13:2:2-193:13:2:2-205:13:2:2-217:13:2:2@229:100:2:2')),
    'magic_all_e5': (('40:12000000:1:2:0&40:12000001:2:2:0', '80:8:2:2-92:8:2:2-104:8:2:2-116:8:2:2-128:8:2:2-140:8:2:2-152:8:2:2-164:8:2:2-176:8:2:2-188:8:2:2-200:8:2:2-212:12:2:2'), ('40:2000200:1:1:0', '100:100:2:2'), ('40:2000211:1:1:0', '100:100:2:2'), ('40:2000220:1:2:0@40:3000370:1:2:0&40:3000371:2:2:0', '50:25:2:2-80:25:2:2-110:25:2:2-140:25:2:2@120:100:2:2')),
    'magic_all_e6': (('40:2000260:1:2:0', '160:100:2:2'), ('40:2000270:1:2:0', '180:100:2:2'), ('40:2000270:1:2:0&40:5006400:1:2:0', '180:100:2:2'), ('40:2000290:2:4:0&40:2000291:1:4:0', '160:12:2:2-182:13:2:2-203:12:2:2-225:13:2:2-248:12:2:2-271:13:2:2-293:12:2:2-316:13:2:2')),
    'magic_all_e7': (('40:2000422:1:2:0&40:2000421:2:4:0', '370:20:2:2-390:20:2:2-410:20:2:2-430:20:2:2-450:20:2:2'), ('40:3000710:1:1:0@40:3000650:1:2:0', '80:100:3:2'), ('40:3000730:1:2:0', '90:25:2:2-100:25:2:2-110:25:2:2-120:25:2:2'), ('40:3000730:1:2:0@120:3000650:1:2:0', '90:25:2:2-110:25:2:2-130:25:2:2-150:25:2:2@120:100:2:2')),
    'magic_all_e8': (('40:2000240:2:4:0&40:2000241:1:2:0&40:5017790:2:7:0&40:5017800:1:7:0&40:5009250:1:4:0', '80:11:2:2-92:11:2:2-104:11:2:2-116:11:2:2-128:11:2:2-140:11:2:2-152:11:2:2-164:11:2:2-176:12:2:2@80:100:2:2@80:100:2:2'), ('40:2000450:1:2:0', '210:100:2:2@40:100:2:2'), ('40:5000480:1:2:0', '130:100:3:2'), ('40:5007140:1:4:0&40:5003740:2:4:0&40:5003740:2:4:0', '120:100:2:2')),
    'magic_all_emulti': (('40:2000241:1:2:0&40:2000240:2:2:0&40:5027050:2:2:0', '42:3:3:2-46:3:3:2-50:3:3:2-54:3:3:2-58:3:3:2-62:3:3:2-66:3:3:2-70:3:3:2-74:3:3:2-78:3:3:2-82:3:3:2-86:3:3:2-90:3:3:2-94:3:3:2-98:3:3:2-102:3:3:2-106:3:3:2-110:3:3:2-114:3:3:2-118:3:3:2-122:4:3:2-126:4:3:2-130:4:3:2-134:4:3:2-138:4:3:2-142:4:3:2-146:4:3:2-150:4:3:2-154:4:3:2-158:4:3:2'), ('40:5011060:1:1:0', '42:5:3:2-46:5:3:2-50:5:3:2-54:5:3:2-58:5:3:2-62:5:3:2-66:5:3:2-70:5:3:2-74:5:3:2-78:5:3:2-82:5:3:2-86:5:3:2-90:5:3:2-94:5:3:2-98:5:3:2-102:5:3:2-106:5:3:2-110:5:3:2-114:5:3:2-118:5:3:2'), ('40:5011061:1:1:0', '42:3:3:2-46:3:3:2-50:3:3:2-54:3:3:2-58:3:3:2-62:3:3:2-66:3:3:2-70:3:3:2-74:3:3:2-78:3:3:2-82:3:3:2-86:3:3:2-90:3:3:2-94:3:3:2-98:3:3:2-102:3:3:2-106:3:3:2-110:3:3:2-114:3:3:2-118:3:3:2-122:4:3:2-126:4:3:2-130:4:3:2-134:4:3:2-138:4:3:2-142:4:3:2-146:4:3:2-150:4:3:2-154:4:3:2-158:4:3:2'), ('40:5026480:1:1:0', '42:12:2:2-50:12:2:2-58:12:2:2-66:12:2:2-74:12:2:2-82:12:2:2-90:12:2:2-98:16:2:2')),
    'magic_ally_e0': (('40:2000111:1:1:0', '80:100:2:2'), ('40:2000470:1:1:0', '100:100:2:2@100:100:2:2'), ('40:5021080:1:1:0&40:5021070:2:1:0', '120:100:2:2')),
    'magic_self_e0': (('40:3000440:2:1:0@40:5009920:2:4:0&40:5015750:1:1:0&40:5015740:2:1:0', '70:100:2:2@90:100:2:2'), ('40:5015810:1:1:0&40:5015800:2:1:0', '90:100:2:2'), ('40:5017810:2:1:0&40:5017820:1:1:0', '40:100:2:2')),
    'magic_single_e0': (('40:1000541:1:1:0&40:1000541:1:1:0&40:1000541:1:1:0&40:1000541:1:1:0', '42:100:2:2'), ('40:2000360:1:4:0&40:5008460:1:4:0&40:2000361:2:4:0', '350:100:2:2'), ('40:2000360:1:4:0&40:5008460:1:4:0&40:2000361:2:4:0', '42:10:2:2-62:10:2:2-82:10:2:2-102:10:2:2-122:10:2:2-142:10:2:2-162:10:2:2-182:30:2:2'), ('40:3000560:1:1:0&40:3000561:2:1:0&40:5027920:1:1:0', '90:100:2:2')),
    'magic_single_e1': (('40:2000000:1:1:0', '80:100:2:2'), ('40:2000040:1:1:0&40:2000041:2:4:0', '240:100:2:2'), ('40:5000400:1:1:0', '80:100:3:2'), ('40:5002370:1:1:0', '150:100:2:2')),
    'magic_single_e2': (('40:2000050:1:1:0', '130:100:2:2'), ('40:2000050:1:1:0&40:5006030:1:1:0', '130:100:2:2'), ('40:5000420:1:1:0', '80:100:3:2'), ('40:5011800:1:1:0', '130:100:2:2')),
    'magic_single_e3': (('40:2000111:1:1:0', '80:100:2:2'), ('40:5000410:1:1:0', '80:100:3:2'), ('40:5002760:1:1:0', '70:100:2:2'), ('40:5003451:1:1:0', '70:100:2:2')),
    'magic_single_e4': (('40:2000061:1:1:0', '145:100:2:2'), ('40:2000150:1:1:0', '130:100:2:2'), ('40:5012070:1:1:0', '80:100:2:2'), ('40:5012100:1:1:0&40:2000430:1:1:0', '80:100:2:2')),
    'magic_single_e5': (('40:2000200:1:1:0', '100:100:2:2'), ('40:5005720:1:1:0', '100:100:2:2'), ('40:5005820:1:1:0', '100:100:2:2'), ('40:5006050:1:1:0', '100:100:2:2')),
    'magic_single_e6': (('40:5022960:1:1:0', '120:100:2:2'), ('40:5029100:1:1:0', '200:100:2:2')),
    'magic_single_e7': (('40:4000040:1:1:0', '50:100:2:2'), ('40:5000180:1:1:0&40:5031760:1:1:0&40:5009670:2:4:0', '70:14:2:2-77:14:2:2-82:14:2:2-89:14:2:2-96:14:2:2-103:14:2:2-110:16:2:2'), ('40:5017300:2:1:0&40:5017310:1:1:0@0:3000640:1:1:0', '80:100:2:2'), ('40:5026220:1:1:0&40:5003680:2:4:0', '70:7:2:2-77:7:2:2-82:7:2:2-89:7:2:2-96:7:2:2-103:7:2:2-110:58:2:2')),
    'magic_single_e8': (('40:2000320:1:1:0', '150:100:2:2'), ('40:2000320:1:1:0&40:5005730:1:1:0', '100:100:2:2'), ('40:2000490:1:1:0', '160:100:2:2'), ('40:2000501:1:1:0', '170:100:2:2')),
    'magic_single_emulti': (('40:5031920:1:1:0', '150:100:2:2'), ('40:5031920:1:1:0&40:5008450:2:4:0', '150:100:2:2')),
    'phys_all_e0': (('40:1000152:1:1:0', '42:100:2:2'), ('40:1000700:1:1:0', '42:100:2:2'), ('40:1002281:1:2:0&40:3000200:1:1:0', '60:100:2:2'), ('40:1003150:1:1:0', '42:100:2:2')),
    'phys_all_e1': (('40:2000000:1:1:0', '80:100:2:2'), ('40:2000020:1:2:0', '110:100:2:2'), ('40:2000020:1:2:0', '150:100:2:2'), ('40:2000021:1:2:0', '150:100:3:2')),
    'phys_all_e2': (('40:2000070:1:2:0', '110:100:2:2'), ('40:2000070:1:2:0', '150:100:2:2'), ('40:2000071:1:2:0', '130:100:3:2'), ('40:5000420:1:1:0', '50:33:3:2-65:33:3:2-80:34:3:2')),
    'phys_all_e3': (('40:2000110:1:2:0', '80:100:2:2'), ('40:2000120:1:2:0', '70:100:2:2'), ('40:2000121:1:2:0', '70:100:3:2'), ('40:5000410:1:1:0', '50:33:3:2-65:33:3:2-80:34:3:2')),
    'phys_all_e4': (('40:2000180:1:2:0', '190:100:2:2'), ('40:2000190:2:4:0&40:2000191:1:4:0', '133:11:2:2-145:11:2:2-157:11:2:2-169:11:2:2-181:11:2:2-193:11:2:2-205:11:2:2-217:11:2:2-229:12:2:2'), ('40:5009180:2:4:0&40:2000190:2:4:0&40:2000191:1:4:0', '133:11:2:2-145:11:2:2-157:11:2:2-169:11:2:2-181:11:2:2-193:11:2:2-205:11:2:2-217:11:2:2-229:12:2:2'), ('40:5012910:1:1:0&40:5008780:1:4:0', '42:20:2:2-57:20:2:2-72:20:2:2-87:20:2:2-102:20:2:2')),
    'phys_all_e5': (('40:2000220:1:2:0', '110:100:2:2'), ('40:2000220:1:2:0', '70:100:2:2'), ('40:5033720:1:1:0', '47:100:2:2@67:100:2:2')),
    'phys_all_e6': (('40:2000290:2:4:0&40:2000291:1:4:0', '160:12:2:2-182:13:2:2-203:12:2:2-225:13:2:2-248:12:2:2-271:13:2:2-293:12:2:2-316:13:2:2'), ('40:5010180:1:4:0', '220:100:2:2'), ('40:5012890:1:2:0&40:5012880:2:2:0', '60:20:2:2-68:20:2:2-76:20:2:2-84:20:2:2-92:20:2:2'), ('40:5029410:1:2:0', '100:100:2:2')),
    'phys_all_e7': (('40:1000111:1:1:0&40:1002350:1:1:0', '42:100:2:2'), ('40:2000480:1:4:0&40:5003690:2:4:0&40:5003690:2:4:0', '142:100:2:2'), ('40:3000080:1:2:0&40:3000081:2:2:0', '72:100:2:2')),
    'phys_all_e8': (('40:3000440:1:1:0', '80:100:2:2'), ('40:5000410:1:1:0&40:5009240:2:4:0', '50:33:3:2-65:33:3:2-80:34:3:2'), ('40:5008110:1:4:0', '145:100:3:2')),
    'phys_all_emulti': (('40:12000402:1:2:0&40:12000403:2:2:0', '42:3:3:2-46:3:3:2-50:3:3:2-54:3:3:2-58:3:3:2-62:3:3:2-66:3:3:2-70:3:3:2-74:3:3:2-78:3:3:2-82:3:3:2-86:3:3:2-90:3:3:2-94:3:3:2-98:3:3:2-102:3:3:2-106:3:3:2-110:3:3:2-114:3:3:2-118:3:3:2-122:4:3:2-126:4:3:2-130:4:3:2-134:4:3:2-138:4:3:2-142:4:3:2-146:4:3:2-150:4:3:2-154:4:3:2-158:4:3:2'), ('40:5034420:1:2:0', '170:100:2:2')),
    'phys_ally_e0': (('40:5021080:1:1:0&40:5021070:2:1:0', '120:100:2:2'),),
    'phys_ally_e4': (('40:2000170:1:2:0', '110:100:2:2'),),
    'phys_self_e0': (('40:3000000:1:1:0&40:3000001:2:1:0', '90:100:2:2'), ('40:3000010:1:2:0&40:3000011:2:2:0', '100:100:2:2'), ('40:3000020:1:1:0&40:3000021:2:1:0', '120:100:2:2'), ('40:3000250:1:2:0&40:3000251:2:2:0', '120:100:2:2')),
    'phys_single_e0': (('40:1000010:1:1:0&40:5000340:1:1:0&40:5000350:2:1:0', '40:100:3:2'), ('40:1000562:1:1:0&40:1001540:1:1:0', '42:100:2:2'), ('40:1000840:1:1:0&40:5018660:1:1:0&40:5031290:1:1:0', '80:100:2:2@80:100:2:2'), ('40:1002270:1:1:0&40:5017850:2:3:0&40:5017860:1:3:0', '42:100:2:2')),
    'phys_single_e1': (('40:2000000:1:1:0@80:3000240:1:1:0', '80:100:2:2@120:100:2:2'), ('40:2000002:1:1:0', '80:100:3:2'), ('40:2000011:1:1:0', '80:100:3:2'), ('40:2000040:1:1:0&40:2000041:2:4:0', '224:100:2:2@232:100:2:2@240:100:2:2')),
    'phys_single_e2': (('40:2000050:1:1:0', '130:100:3:2'), ('40:2000050:1:1:0@80:3000270:1:1:0', '130:100:2:2@120:100:2:2'), ('40:2000061:1:1:0', '130:100:3:2'), ('40:5033980:1:1:0', '130:100:2:2')),
    'phys_single_e3': (('40:2000100:1:1:0@80:3000300:1:1:0', '70:100:2:2@120:100:2:2'), ('40:2000101:1:1:0', '70:100:3:2'), ('40:2000111:1:1:0', '70:100:3:2'), ('40:5000410:1:1:0', '80:100:2:2')),
    'phys_single_e4': (('40:2000150:1:1:0', '80:100:2:2'), ('40:2000150:1:1:0@80:3000330:1:1:0', '80:100:2:2@120:100:2:2'), ('40:2000151:1:1:0', '110:100:3:2'), ('40:2000161:1:1:0', '130:100:3:2')),
    'phys_single_e5': (('40:2000200:1:1:0', '100:100:2:2'), ('40:2000200:1:1:0@80:3000360:1:1:0', '100:100:2:2@120:100:2:2'), ('40:2000201:1:1:0', '100:100:3:2'), ('40:2000211:1:1:0', '100:100:3:2')),
    'phys_single_e6': (('40:2000250:1:1:0', '120:100:2:2'), ('40:2000250:1:1:0', '120:100:3:2'), ('40:2000250:1:1:0@80:3000390:1:1:0', '120:100:2:2@120:100:2:2'), ('40:2000261:1:1:0', '150:100:3:2')),
    'phys_single_e7': (('40:1002081:1:1:0&40:5002090:2:4:0', '42:100:3:2'), ('40:2000420:1:1:0&40:2000421:2:4:0', '450:100:2:2'), ('40:3000070:1:1:0&40:3000071:2:1:0@80:3000640:1:1:0', '80:100:2:2@120:100:2:2'), ('40:5000120:1:1:0', '70:100:3:2')),
    'phys_single_e8': (('40:2000430:1:1:0', '120:100:2:2'), ('40:2000490:1:1:0@80:3000670:1:1:0', '160:100:2:2@120:100:2:2'), ('40:5001770:2:4:0&40:4000010:1:1:0', '42:100:2:2'), ('40:5003720:2:4:0&40:5013271:1:1:0', '40:100:2:2')),
    'status_all_e0': (('40:2000430:1:1:0', '120:100:2:2'), ('40:3000170:1:1:0&40:1001061:1:1:0', '62:100:2:2'), ('40:3000200:1:1:0', '120:100:2:2'), ('40:3000440:1:1:0', '0:100:2:2')),
    'status_all_e1': (('40:5013770:1:1:0&40:5008300:2:4:0', '42:10:3:2-52:10:3:2-62:10:3:2-72:10:3:2-82:10:3:2-92:50:3:2'),),
    'status_all_e8': (('40:5000070:1:2:0&40:5000071:2:4:0', '80:100:3:2'), ('40:5003730:2:4:0&40:5003730:2:4:0&40:5011560:1:2:0', '120:100:3:2'), ('40:5003730:2:4:0&40:5003730:2:4:0&40:5011560:1:2:0&40:5001930:1:4:0', '120:100:3:2')),
    'status_ally_e0': (('40:1002520:1:1:0&40:5034330:1:1:0@40:3000240:1:1:0', '42:100:2:2'), ('40:2000000:2:1:0&40:5017820:1:1:0&40:5017810:2:1:0', '120:100:2:2'), ('40:2000000:2:1:0&40:5017820:1:1:0&40:5017810:2:1:0&40:5008970:2:4:0', '120:100:2:2'), ('40:2000100:2:1:0&40:3000300:1:1:0', '120:100:2:2')),
    'status_self_e0': (('40:2000151:1:3:0', '100:100:2:2'), ('40:3000050:1:3:0', '100:100:2:2'), ('40:3000240:1:3:0', '100:100:2:2'), ('40:3000270:1:3:0', '100:100:2:2')),
    'status_single_e0': (('40:2000430:1:1:0', '120:100:2:2'), ('40:3000200:1:1:0', '120:100:2:2'), ('40:3000240:1:1:0&40:3000240:1:7:0&40:5005460:2:4:0', '120:100:2:2'), ('40:3000440:1:1:0', '120:100:2:2')),
    'status_single_e8': (('40:3000560:1:1:0&40:3000561:2:1:0', '60:100:2:2'),),
}


def _cow_block_ops(block: str) -> set[str]:
    out: set[str] = set()
    tok = str(block or '').strip().split(',')[0]
    try:
        out.add(str(int(tok)))
    except (TypeError, ValueError):
        pass
    return out


def _cow_skill_ops(row: dict) -> set[str]:
    out: set[str] = set()
    for blk in str(row.get('2kq0BpnD') or '').split('@'):
        out |= _cow_block_ops(blk)
    return out


def _cow_effect_element_key(row: dict) -> str:
    try:
        flags = [int(x) for x in str(row.get('Jn6BbR2P') or '').split(',')[:8]]
    except (TypeError, ValueError):
        return '0'
    active = [i for i, v in enumerate(flags) if v > 0]
    if not active:
        return '0'
    if len(active) == 1:
        return str(active[0] + 1)
    return 'multi'


def _cow_effect_target_key(row: dict, kind=None) -> str:
    blocks = str(row.get('2kq0BpnD') or '').split('@')
    bi = 0
    if kind is not None:
        for i, blk in enumerate(blocks):
            if _cow_block_kind(blk) == kind:
                bi = i
                break

    def _pick(value) -> str:
        parts = str(value or '').split('@')
        if not parts:
            return ''
        if 0 <= bi < len(parts):
            return parts[bi].strip()
        return parts[0].strip()

    a = _pick(row.get('a4hXTIm0'))
    if a == '4':
        return 'all'
    if a == '3':
        return 'self'
    if a == '2':
        o = _pick(row.get('oPD4yL58'))
        return 'all' if o == '2' else 'ally'
    if a == '1':
        o = _pick(row.get('oPD4yL58'))
        return 'all' if o == '2' else 'single'
    return 'single'


def _cow_ops_kind(ops: set[str]) -> str:
    if ops & _COW_EFFECT_DRAIN_OPS:
        return 'drain'
    if ops & _COW_EFFECT_MAGIC_OPS:
        return 'magic'
    if ops & _COW_EFFECT_PHYS_OPS:
        return 'phys'
    if ops & _COW_EFFECT_STATUS_OPS:
        return 'status'
    if ops & _COW_EFFECT_DEBUFF_OPS:
        return 'debuff'
    return 'buff'


def _cow_block_kind(block: str) -> str:
    return _cow_ops_kind(_cow_block_ops(block))


def _cow_effect_kind(row: dict) -> str:
    return _cow_ops_kind(_cow_skill_ops(row))


def _cow_effect_pool_key(row: dict) -> str:
    kind = _cow_effect_kind(row)
    return '%s_%s_e%s' % (
        kind,
        _cow_effect_target_key(row, kind=kind),
        _cow_effect_element_key(row),
    )


def _cow_skill_has_damage_op(row: dict) -> bool:
    return bool(_cow_skill_ops(row) & _COW_DAMAGE_OPS)


def _diversify_cow_skill_effects(bundle):
    """Replace the 4 GL boss attack-effect placeholders with deterministic JP pairs.

    Non-mutating and idempotent: returns a new bundle with a new Wp39QX52 list
    (only replaced skill rows are copied). A replaced skill no longer carries a
    placeholder 5A8SmwyC and is skipped on subsequent calls. Pure passive/meta
    skills with '' are preserved; an existing custom hit-frame a9DvZ70c is kept.
    """
    if not isinstance(bundle, dict):
        return bundle
    skills = bundle.get('Wp39QX52')
    if not isinstance(skills, list):
        return bundle
    import zlib
    out_skills = []
    changed = False
    for sk_idx, sk in enumerate(skills):
        if not isinstance(sk, dict):
            out_skills.append(sk)
            continue
        eff = str(sk.get('5A8SmwyC') or '').strip()
        if eff in _COW_SKILL_EFFECT_PLACEHOLDERS:
            replace = True
        elif eff == '' and _cow_skill_has_damage_op(sk):
            replace = True
        else:
            replace = False
        if not replace:
            out_skills.append(sk)
            continue
        skill_id = str(sk.get('6E5u1xrs') or sk.get('Ga5V42LZ') or '').strip()
        if not skill_id:
            skill_id = 'idx:%d:%s' % (sk_idx, sk.get('2kq0BpnD', ''))
        kind = _cow_effect_kind(sk)
        pool_key = _cow_effect_pool_key(sk)
        pool = _COW_EFFECT_CATALOG.get(pool_key)
        if not pool:
            target = _cow_effect_target_key(sk, kind=kind)
            for alt in (
                '%s_%s_e0' % (kind, target),
                '%s_all_e0' % kind,
                '%s_self_e0' % kind,
                '%s_single_e0' % kind,
                'buff_single_e0',
            ):
                alt_parts = alt.split('_')
                alt_target = alt_parts[1] if len(alt_parts) >= 3 else ''
                # Never rescue a missing pool with a mismatched target: an all-enemy
                # drain falling back to self/low-target (or vice versa) changes the
                # battle effect semantics. Single-target drains may still use the
                # catalog's drain_all_e0 animation pair.
                if target == 'all' and alt_target != 'all':
                    continue
                if target != 'self' and alt_target == 'self':
                    continue
                pool = _COW_EFFECT_CATALOG.get(alt)
                if pool:
                    pool_key = alt
                    break
        if not pool:
            out_skills.append(sk)
            continue
        idx = zlib.crc32(('%s|%s' % (skill_id, pool_key)).encode('utf-8')) % len(pool)
        new_eff, new_a9 = pool[idx]
        new_sk = dict(sk)
        new_sk['5A8SmwyC'] = new_eff
        if str(sk.get('a9DvZ70c') or '').strip() == '' or eff in _COW_SKILL_EFFECT_PLACEHOLDERS:
            new_sk['a9DvZ70c'] = new_a9
        out_skills.append(new_sk)
        changed = True
    if not changed:
        return bundle
    return {**bundle, 'Wp39QX52': out_skills}


def apply_cow_tier_scaling(bundle: dict, clash_scale: dict | None,
                           orig_mid: str | None = None, new_mid: str | None = None) -> dict:
    """Apply CoW S01~S35 era-calibrated scaling for direct Lv.1..99 selection
    (unified tier ranges 1-19 / 20-39 / 40-59 / 60-79 / 80-99) and Form-2 sprite swap."""
    if not isinstance(bundle, dict) or not isinstance(bundle.get('bV34YIJQ'), list):
        return bundle
    level = resolve_cow_target_level(clash_scale, orig_mid=orig_mid, new_mid=new_mid)
    if level is None:
        return bundle
    out = copy.deepcopy(bundle)
    wave_key = ''
    for cand in (new_mid, orig_mid):
        if cand is not None and str(cand) in _COW_S35_WAVE_MONSTERS:
            wave_key = str(cand)
            break
    if wave_key:
        _apply_cow_s35_multi_wave(
            out, wave_key, str(new_mid) if new_mid is not None else wave_key)
    cow_info = _cow_mission_info(new_mid=new_mid, orig_mid=orig_mid)
    season = _resolve_cow_season(cow_info, out, orig_mid=orig_mid, new_mid=new_mid)
    target_hp_99, target_def_spr_99, target_atk_mag_99 = _cow_lv99_targets(season)
    hp_pm, def_spr_pm, atk_mag_pm = _cow_tier_permille(level)

    parts = out['bV34YIJQ']
    raw_hps = [
        _safe_int(row.get('fh31sk7B')) if isinstance(row, dict) else 0
        for row in parts
    ]
    max_raw_hp = max((h for h in raw_hps if h > 0), default=0)
    # Only apply multi-body HP adjustment on equal/major multi-boss encounters (e.g. S35 Kag-Drekas 2~3 bodies),
    # never halving a main boss that only has a small sub-part/helper (< 50% of main body HP).
    major_bodies = sum(1 for h in raw_hps if max_raw_hp > 0 and h * 2 >= max_raw_hp)
    wave_count, wave_part_ids = _cow_sequential_wave_parts(out)
    is_multi_wave = (
        wave_count > 1
        and len(wave_part_ids) == len(parts)
        and all(
            isinstance(row, dict) and str(row.get('xqartN26') or '') in wave_part_ids
            for row in parts
        )
    )
    wave_hp_pct = _COW_MULTI_WAVE_HP_PCT.get(wave_count, 50)

    for row, raw_hp in zip(parts, raw_hps):
        if not isinstance(row, dict):
            continue
        if raw_hp > 0:
            if is_multi_wave:
                part_hp_99 = target_hp_99 * wave_hp_pct // 100
            elif major_bodies > 1 and raw_hp * 2 >= max_raw_hp:
                part_hp_99 = target_hp_99 * _COW_MULTI_BODY_HP_PCT * raw_hp // (100 * max_raw_hp)
            elif max_raw_hp > 0 and raw_hp != max_raw_hp:
                part_hp_99 = max(1, target_hp_99 * raw_hp // max_raw_hp)
            else:
                part_hp_99 = target_hp_99
            row['fh31sk7B'] = str(max(1, part_hp_99 * hp_pm // 1000))

        raw_def = _safe_int(row.get('Pn5w9dfh'))
        raw_spr = _safe_int(row.get('T8xMDAZ4'))
        def_99, spr_99 = _scale_paired_target(target_def_spr_99, raw_def, raw_spr)
        if 'Pn5w9dfh' in row and raw_def > 0:
            row['Pn5w9dfh'] = str(max(1, def_99 * def_spr_pm // 1000))
        if 'T8xMDAZ4' in row and raw_spr > 0:
            row['T8xMDAZ4'] = str(max(1, spr_99 * def_spr_pm // 1000))

        raw_atk = _safe_int(row.get('9NBV1XCS'))
        raw_mag = _safe_int(row.get('84FJM3PD'))
        atk_99, mag_99 = _scale_paired_target(target_atk_mag_99, raw_atk, raw_mag)
        if '9NBV1XCS' in row and raw_atk > 0:
            row['9NBV1XCS'] = str(max(1, atk_99 * atk_mag_pm // 1000))
        if '84FJM3PD' in row and raw_mag > 0:
            row['84FJM3PD'] = str(max(1, mag_99 * atk_mag_pm // 1000))

        raw_mp = _safe_int(row.get('PC97pWQj'))
        if 'PC97pWQj' in row and raw_mp > 0:
            row['PC97pWQj'] = str(max(1, raw_mp * atk_mag_pm // 1000))

        row['7wV3QZ80'] = str(level)
        _ensure_cow_boss_immunities(row)

    _sanitize_cow_donor_part_rows(season, parts)

    # S01 Vestige of Morgana weakness correction (fire/light -50%, wind/dark +85%).
    if str(orig_mid or '') in _COW_S1_BOSS_RAW_MIDS or str(new_mid or '') in _COW_S1_BOSS_SERVED_MIDS:
        for row in parts:
            if isinstance(row, dict) and 'hn42BL3Q' in row:
                row['hn42BL3Q'] = _COW_S1_BOSS_RES

    # Swap single-boss Form-1 (< Lv.51) / Form-2 (>= Lv.51) sprite on wbet57nF
    if isinstance(cow_info, dict) and isinstance(out.get('wbet57nF'), list):
        f1 = str(cow_info.get('form1_sprite') or '').strip()
        f2 = str(cow_info.get('form2_sprite') or '').strip()
        if f1 and f2:
            target_sprite = f2 if level >= 51 else f1
            for mon in out['wbet57nF']:
                if isinstance(mon, dict):
                    mon['V9j8wJcC'] = target_sprite
    # CoW-only effect-display rect alignment (after Form-2 sprite swap so the active form's CGG is used)
    _apply_cow_boss_effect_rects(out)
    # S3 Kyros per-turn action count ('1,1' -> '30,30') and counter AI remap/injection.
    _apply_cow_s3_kyros_fixes(out)
    area_ids = set()
    if isinstance(cow_info, dict):
        for key in ('served_area_id', 'raw_area_id'):
            val = cow_info.get(key)
            if val not in (None, ''):
                area_ids.add(str(val))
    for cand in (new_mid, orig_mid):
        if cand is not None and str(cand).strip():
            area_ids.add(str(cand).strip()[:4])
    gambit_ids = _active_cow_gambit_ids(season=season, area_id=area_ids or None)
    if gambit_ids:
        _apply_cow_gambit_effects(out, gambit_ids, season=season)
    sync_area = None
    if isinstance(cow_info, dict):
        for key in ('served_area_id', 'raw_area_id'):
            val = cow_info.get(key)
            if val not in (None, '') and str(val).strip().isdigit():
                sync_area = int(str(val).strip())
                break
    if sync_area is None:
        for cand in (new_mid, orig_mid):
            if cand is not None and len(str(cand).strip()) >= 4 and str(cand).strip()[:4].isdigit():
                sync_area = int(str(cand).strip()[:4])
                break
    if season is not None and sync_area is not None:
        try:
            import jp_cow_ui as _cu
            if callable(getattr(_cu, '_write_cow_gambit_sync', None)):
                _cu._write_cow_gambit_sync(season, sync_area, gambit_ids)
        except Exception as exc:  # noqa: BLE001
            print('JP: [COW_GAMBIT] sync write failed season=%r area=%r err=%r'
                  % (season, sync_area, exc), flush=True)
    boss_atk = parts[0].get('9NBV1XCS') if parts and isinstance(parts[0], dict) else None
    boss_mag = parts[0].get('84FJM3PD') if parts and isinstance(parts[0], dict) else None
    print('JP: [COW_BATTLE] season=%r mid=%r lv=%r gambits=%r atk=%r mag=%r'
          % (season, new_mid or orig_mid, level, gambit_ids, boss_atk, boss_mag), flush=True)
    out = _diversify_cow_skill_effects(out)
    return out


def _raw_event_encounter_entry(bc, mid: str) -> dict | None:
    """Read raw (unscaled) event_encounters.json entry for `mid`, without invoking bc's Lv.1..80 scaling."""
    global _gl_encounters_raw_cache
    enc = getattr(bc, '_EVENT_ENCOUNTERS', None)
    if enc is None:
        if _gl_encounters_raw_cache is None:
            here = getattr(bc, 'HERE', None) or os.path.dirname(os.path.abspath(bc.__file__))
            path = os.path.join(here, 'event_encounters.json')
            try:
                with open(path, encoding='utf-8') as fh:
                    _gl_encounters_raw_cache = json.load(fh).get('missions') or {}
            except (OSError, ValueError, TypeError):
                _gl_encounters_raw_cache = {}
        enc = _gl_encounters_raw_cache
    return enc.get(str(mid)) if isinstance(enc, dict) else None


def _is_ported_gl_mission(mid: str, remap: dict) -> bool:
    """True when `mid` is a ported GL mission (remapped or belonging to a ported GL area/dungeon)."""
    mid_s = str(mid)
    if mid_s in (remap.get('mission_new_to_orig') or {}):
        return True
    if mid_s in (remap.get('ported_gl_missions') or ()):
        return True
    if mid_s in _load_cow_meta():
        return True
    try:
        from player_state import mission_row
        row = mission_row(mid_s)
    except Exception:  # noqa: BLE001
        row = None
    if isinstance(row, dict):
        try:
            import jp_event_archive as jea
            aid = str(row.get('uv60hgDW') or '')
            did = str(row.get('U9iHsau3') or '')
            if aid and aid in jea.gl_area_ids():
                return True
            if did and did in jea.shared_gl_dungeons():
                return True
        except Exception:  # noqa: BLE001
            pass
    return False


def _jp_break_parts() -> dict[str, dict]:
    global _jp_break_cache
    if _jp_break_cache is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_break_status.json')
        try:
            if os.path.isfile(path):
                with open(path, encoding='utf-8') as fh:
                    raw = json.load(fh)
                parts = raw.get('parts') if isinstance(raw, dict) else {}
                _jp_break_cache = parts if isinstance(parts, dict) else {}
            else:
                _jp_break_cache = {}
        except (OSError, ValueError, TypeError, AttributeError):
            _jp_break_cache = {}
    return _jp_break_cache


def _jp_part_ai_fixes() -> dict[str, dict]:
    global _jp_ai_fixes_cache
    if _jp_ai_fixes_cache is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_part_ai_fixes.json')
        try:
            if os.path.isfile(path):
                with open(path, encoding='utf-8') as fh:
                    raw = json.load(fh)
                parts = raw.get('parts') if isinstance(raw, dict) else {}
                _jp_ai_fixes_cache = parts if isinstance(parts, dict) else {}
            else:
                _jp_ai_fixes_cache = {}
        except (OSError, ValueError, TypeError, AttributeError):
            _jp_ai_fixes_cache = {}
    return _jp_ai_fixes_cache


def _apply_part_ai_fixes(bundle):
    if not isinstance(bundle, dict) or not isinstance(bundle.get('bV34YIJQ'), list):
        return bundle
    fixes = _jp_part_ai_fixes()
    if not fixes:
        return bundle
    new_parts = []
    changed = False
    for row in bundle['bV34YIJQ']:
        if isinstance(row, dict):
            fix = fixes.get(str(row.get('xqartN26') or ''))
            if fix is not None:
                updated = dict(row)
                updated['8a6gAwN9'] = fix['8a6gAwN9']
                updated['4Y2DGP7m'] = fix['4Y2DGP7m']
                new_parts.append(updated)
                changed = True
                continue
        new_parts.append(row)
    if changed:
        bundle['bV34YIJQ'] = new_parts
    return bundle


def _normalize_raid_increase_stats(bundle, mission):
    """Normalize inflated raid boss base stats when MissionIncreaseMst (36/37/38) scales Lv1-3."""
    if not isinstance(bundle, dict) or not isinstance(bundle.get('bV34YIJQ'), list):
        return bundle
    from player_state import mission_row
    row = mission_row(str(mission))
    if not isinstance(row, dict):
        return bundle
    area = str(row.get('uv60hgDW') or '')
    inc = str(row.get('9Ahc8Vqn') or '')
    if (
        area not in _RAID_INCREASE_NORMALIZE_AREAS
        or str(row.get('Esxe71j3') or '') != '21'
        or inc not in _RAID_INCREASE_IDS
    ):
        return bundle
    new_parts = []
    changed = False
    for part in bundle['bV34YIJQ']:
        if isinstance(part, dict):
            try:
                hp = int(part.get('fh31sk7B') or 0)
            except (TypeError, ValueError):
                hp = 0
            if hp >= _RAID_BASE_HP_THRESHOLD:
                updated = dict(part)
                updated.update(_RAID_NORMALIZED_BASE)
                new_parts.append(updated)
                changed = True
                continue
        new_parts.append(part)
    if changed:
        bundle['bV34YIJQ'] = new_parts
        _note(f'battle: normalized raid base stats for {mission} (area={area}, inc={inc})')
    return bundle


def _load_authored(authored, default_path):
    global _authored_cache
    if authored is not None:
        return authored
    if _authored_cache is None:
        with open(default_path, encoding='utf-8') as fh:
            _authored_cache = {k: v for k, v in json.load(fh).items() if not k.startswith('_')}
    return _authored_cache


def _wave_count(mission):
    """The exact value capture_server's judge compares against (type 3/5 -> 0 via jp_compat)."""
    cs = sys.modules.get('capture_server')
    fn = getattr(cs, 'mission_wave_count', None) if cs is not None else None
    if fn is not None:
        return fn(mission)
    import player_state as ps
    row = ps.mission_row(mission)
    if row is not None and str(row.get('gQR24kST')) in ('3', '5'):
        return 0
    return ps.mission_wave_count(mission)


def turn_limit_groups(bundle):
    rows = bundle.get('an6TB4WS') if isinstance(bundle, dict) else None
    if not isinstance(rows, list) or not rows:
        return []
    # 2fY1IomW joins a combat phase to its enemies. YS9kfCX7 is the BGM,
    # and 6uIYE15X can differ from the resolved group in JP battles.
    enemies = bundle.get('Bi6hVv34')
    if not isinstance(enemies, list) or not enemies:
        return []
    known = {str(r.get('2fY1IomW')) for r in enemies if isinstance(r, dict)}
    groups = []
    for row in rows:
        if not isinstance(row, dict) or str(row.get('gou39JeI')) not in ('1', '2'):
            return []
        if str(row['gou39JeI']) == '1':
            continue
        gid = str(row.get('2fY1IomW') or '')
        if not gid.isdecimal() or gid == '0' or gid not in known:
            return []
        groups.append(gid)  # Keep repeated group IDs as distinct waves.
    return groups if set(groups) == known else []


def _record_served(mid, bundle):
    if mid:
        groups = turn_limit_groups(bundle)
        if groups or (isinstance(bundle, dict) and bundle.get('an6TB4WS')):
            served_groups_by_mission[str(mid)] = groups
        else:
            served_groups_by_mission.pop(str(mid), None)
    return bundle


def _passes(spec, mission):
    """Mirror of capture_server.py's missing_battle judge; True when the bundle would be accepted."""
    if not isinstance(spec, dict):
        return False
    mid = str(mission)
    rows = spec.get('an6TB4WS') or spec.get('1IfDqR4n')
    if not isinstance(rows, list) or not rows:
        return False
    if any(not isinstance(row, dict) or str(row.get('qo3PECw6')) != mid for row in rows):
        return False
    expected = _wave_count(mid)
    combat = sum(str(row.get('gou39JeI')) == '2' for row in rows)
    if expected == 0 and combat > 0:
        return False
    if spec.get('an6TB4WS') and expected is not None and combat < expected:
        return False
    return True


def _jp_derived(mission, authored):
    """Derive from the JP battle index only: no event_encounters, no event_battles binding."""
    import battle_content as bc
    from player_state import mission_row
    mid = str(mission)
    bundle = bc.derive_mission(int(mid), bc._default_index_source())
    bundle = bc.wire_bundle(bundle, authored)
    if bc.event_binding(mid):     # same row override assemble() applies to binding missions
        row = mission_row(mid)
        if row:
            bundle['1IfDqR4n'] = [copy.deepcopy(row)]
    return ensure_mission_phase_defaults(_normalize_raid_increase_stats(_apply_part_ai_fixes(bundle), mid))


# Vengeful CoW 96306/96307: event_encounters.json wrongly shipped Calca AI/skills
# (104151000 / 193520) in these Vestige of Morgana encounters. Rebuild each bundle
# from the native Morgana tier profile (71000101..105) while keeping 963 HP/level,
# then pin sprite/BGM/background as required for the 96306/96307 tiers.
_COW_963_MORGANA_MIDS = {
    '9630601': (1, '900000017'),
    '9630602': (2, '900000017'),
    '9630603': (3, '900000018'),
    '9630701': (1, '900000017'),
    '9630702': (2, '900000017'),
    '9630703': (3, '900000018'),
}
_COW_963_MORGANA_BGM = '400330'
_COW_963_MORGANA_BG = '1000025'


def _apply_cow_963_morgana_profile(bc, bundle: dict, mid: str) -> dict:
    """Replace the Calca-derived 96306/96307 boss data with native Morgana profile."""
    if not isinstance(bundle, dict):
        return bundle
    spec = _COW_963_MORGANA_MIDS.get(str(mid))
    if not spec:
        return bundle
    tier, sprite = spec
    entry = _raw_event_encounter_entry(bc, '7100010%d' % tier)
    donor_bundle = entry.get('bundle') if isinstance(entry, dict) else None
    if not isinstance(donor_bundle, dict):
        return bundle
    donor = copy.deepcopy(donor_bundle)
    localize_gl_battle_bundle(donor)

    t_parts = [r for r in (bundle.get('bV34YIJQ') or []) if isinstance(r, dict)]
    t_part = t_parts[0] if t_parts else {}
    old_mon_ids = {
        str(r.get('xqartN26') or '')
        for key in ('bV34YIJQ', 'wbet57nF', 'Bi6hVv34')
        for r in (bundle.get(key) or [])
        if isinstance(r, dict) and r.get('xqartN26')
    }
    t_name = str(t_part.get('G4L0YIB2') or '')
    donor_parts = [r for r in (donor.get('bV34YIJQ') or []) if isinstance(r, dict)]
    donor_wbet = [r for r in (donor.get('wbet57nF') or []) if isinstance(r, dict)]
    donor_bi = [r for r in (donor.get('Bi6hVv34') or []) if isinstance(r, dict)]
    donor_skills = [r for r in (donor.get('Wp39QX52') or []) if isinstance(r, dict)]
    if not donor_parts:
        return bundle

    new_parts = []
    for idx, row in enumerate(donor_parts):
        part = copy.deepcopy(row)
        if idx == 0:
            if t_part.get('fh31sk7B'):
                part['fh31sk7B'] = t_part['fh31sk7B']
            if t_part.get('7wV3QZ80'):
                part['7wV3QZ80'] = t_part['7wV3QZ80']
            if t_name:
                part['G4L0YIB2'] = t_name
        new_parts.append(part)
    bundle['bV34YIJQ'] = new_parts

    new_wbet = []
    for idx, row in enumerate(donor_wbet):
        mon = copy.deepcopy(row)
        if idx == 0 or str(mon.get('xqartN26') or '') == str(donor_parts[0].get('xqartN26') or ''):
            mon['V9j8wJcC'] = sprite
            if t_name:
                mon['G4L0YIB2'] = t_name
        new_wbet.append(mon)
    if new_wbet:
        bundle['wbet57nF'] = new_wbet

    t_bi = [r for r in (bundle.get('Bi6hVv34') or []) if isinstance(r, dict)]
    new_bi = []
    for idx, row in enumerate(donor_bi):
        spawn = copy.deepcopy(row)
        if idx < len(t_bi) and t_bi[idx].get('2fY1IomW'):
            spawn['2fY1IomW'] = t_bi[idx]['2fY1IomW']
        if idx < len(new_parts) and new_parts[idx].get('xqartN26'):
            spawn['xqartN26'] = new_parts[idx]['xqartN26']
        new_bi.append(spawn)
    if new_bi:
        bundle['Bi6hVv34'] = new_bi

    if donor_skills:
        bundle['Wp39QX52'] = donor_skills

    main_mon_id = str(new_parts[0].get('xqartN26') or '')
    for row in bundle.get('y35YvQjZ') or []:
        if isinstance(row, dict) and str(row.get('xqartN26') or '') in old_mon_ids and main_mon_id:
            row['xqartN26'] = main_mon_id
    for row in bundle.get('an6TB4WS') or []:
        if isinstance(row, dict):
            row['YS9kfCX7'] = _COW_963_MORGANA_BGM
            row['DYTx1Is3'] = _COW_963_MORGANA_BG
    return bundle


def _assemble_gl_bundle(bc, inner_assemble, mid: str, lookup_mid: str, authored: dict,
                        remap: dict, args, kwargs):
    """Load, scale (CoW Tier 1~5), rewrite IDs + Ha9G5sCS, and validate a GL battle bundle."""
    origin = kwargs.get('origin')

    # 1. Authored bundle in responses.json (lookup_mid first, then mid)
    for cand in dict.fromkeys((lookup_mid, mid)):
        key = f'{bc.BATTLE_BUNDLE_REPLY_ID}@{cand}'
        if key in authored:
            cand_bundle = copy.deepcopy(authored[key])
            cand_bundle = apply_cow_tier_scaling(cand_bundle, None, orig_mid=lookup_mid, new_mid=mid)
            cand_bundle = rewrite_gl_bundle(cand_bundle, mid, remap)
            cand_bundle = _apply_cow_963_morgana_profile(bc, cand_bundle, mid)
            cand_bundle = _diversify_cow_skill_effects(cand_bundle)
            if _passes(cand_bundle, mid):
                if origin is not None:
                    origin['where'] = 'authored'
                return cand_bundle

    # 2. Raw GL event_encounters.json (with CoW Tier 1~5 scaling + rewrite BEFORE _passes)
    entry = _raw_event_encounter_entry(bc, lookup_mid)
    if entry is not None and isinstance(entry.get('bundle'), dict):
        cand_bundle = copy.deepcopy(entry['bundle'])
        if entry.get('clash_scale') or _cow_mission_info(new_mid=mid, orig_mid=lookup_mid, remap=remap):
            cand_bundle = apply_cow_tier_scaling(cand_bundle, entry.get('clash_scale'),
                                                 orig_mid=lookup_mid, new_mid=mid)
        cand_bundle = bc.wire_bundle(cand_bundle, authored)
        cand_bundle = rewrite_gl_bundle(cand_bundle, mid, remap)
        cand_bundle = _apply_cow_963_morgana_profile(bc, cand_bundle, mid)
        cand_bundle = _diversify_cow_skill_effects(cand_bundle)
        if _passes(cand_bundle, mid):
            if origin is not None:
                origin['where'] = 'global-reconstruction'
                origin.pop('path', None)
            return cand_bundle

    # 3. Upstream inner_assemble(lookup_mid) (handles event_battles.json EventSource bindings)
    try:
        raw_bundle = inner_assemble(lookup_mid, *args, **kwargs)
    except (SystemExit, Exception) as exc:
        _note('battle: GL bundle unavailable for %s (orig=%s, %r)' % (mid, lookup_mid, exc))
        return None
    if raw_bundle is None:
        return None
    cand_bundle = apply_cow_tier_scaling(raw_bundle, None, orig_mid=lookup_mid, new_mid=mid)
    cand_bundle = rewrite_gl_bundle(cand_bundle, mid, remap)
    cand_bundle = _apply_cow_963_morgana_profile(bc, cand_bundle, mid)
    cand_bundle = _diversify_cow_skill_effects(cand_bundle)
    if _passes(cand_bundle, mid):
        return _normalize_raid_increase_stats(_apply_part_ai_fixes(cand_bundle), mid)
    _note('battle: GL bundle failed _passes for %s (orig=%s)' % (mid, lookup_mid))
    return None


def install(server=None):
    """Wrap battle_content.assemble / field_mission_bundle (idempotent)."""
    global _installed
    if server is not None:
        try:
            install_cow_s3_kyros_ai_master(server)
        except Exception as exc:  # noqa: BLE001
            print('JP battle source: S3 Kyros AI master injection skipped (%r)' % (exc,), flush=True)
    if _installed:
        return
    import battle_content as bc

    inner_assemble = bc.assemble
    inner_field = bc.field_mission_bundle

    def assemble(mission, *args, **kwargs):
        mid = str(mission)
        origin = kwargs.get('origin')
        authored = _load_authored(kwargs.get('authored'), bc.DEFAULT_RESPONSES)
        mode = kwargs.get('mode') or bc.derive_mode()
        remap = _load_gl_remap()
        orig_mid = remap['mission_new_to_orig'].get(mid)

        # Ported GL missions (remapped colliding missions or active GL area/dungeon missions)
        # bypass JP index derivation and go through the GL bundle rewrite + CoW scaling pipeline.
        if kwargs.get('source') is None and mode != 'off' and _is_ported_gl_mission(mid, remap):
            lookup_mid = orig_mid or mid
            return _record_served(mid, _assemble_gl_bundle(bc, inner_assemble, mid, lookup_mid, authored, remap, args, kwargs))

        # Standard JP path: authored -> mode=='off' -> JP index -> GL/upstream fallback
        key = f'{bc.BATTLE_BUNDLE_REPLY_ID}@{mid}'
        if key in authored and not mid.startswith('970') and _passes(authored[key], mid):
            if origin is not None:
                origin['where'] = 'authored'
            return _record_served(mid, ensure_mission_phase_defaults(copy.deepcopy(authored[key])))

        if mode == 'off':
            return _record_served(mid, ensure_mission_phase_defaults(inner_assemble(mission, *args, **kwargs)))

        if kwargs.get('source') is None:
            if mode != 'on' and mid in _jp_cache:
                if origin is not None:
                    origin['where'] = 'index-jp'
                    origin.pop('path', None)
                return _record_served(mid, copy.deepcopy(_jp_cache[mid]))
            try:
                derived = _jp_derived(mid, authored)
            except (SystemExit, Exception) as exc:
                _note('battle: JP derivation unavailable for %s (%r); falling back to upstream'
                      % (mid, exc))
            else:
                if _passes(derived, mid):
                    if mode != 'on':
                        _jp_cache[mid] = copy.deepcopy(derived)
                    if origin is not None:
                        origin['where'] = 'index-jp'
                        origin.pop('path', None)
                    return _record_served(mid, derived)
                _note('battle: JP derivation failed the wave judge for %s; falling back to upstream'
                      % mid)

            # Fallback for non-colliding GL missions (including before Track 3 master merge):
            # check raw event_encounters first so CoW Tier 1~5 scaling & Ha9G5sCS normalization apply.
            gl_fallback = _assemble_gl_bundle(bc, inner_assemble, mid, mid, authored, remap, args, kwargs)
            if gl_fallback is not None:
                return _record_served(mid, gl_fallback)

        try:
            res = inner_assemble(mission, *args, **kwargs)
            if isinstance(res, dict):
                res = rewrite_gl_bundle(res, mid, remap)
            return _record_served(mid, _normalize_raid_increase_stats(_apply_part_ai_fixes(res), mid))
        except (SystemExit, Exception) as exc:  # defensively: the upstream call already catches these
            _note('battle: derived bundle unavailable for %s (%r)' % (mid, exc))
            return None

    def field_mission_bundle(carrier, mission):
        try:
            return inner_field(carrier, mission)
        except (SystemExit, Exception) as exc:
            mid = str((mission or {}).get('qo3PECw6') or '?')
            _note('battle: field bundle unavailable for %s (%r); refusing normally' % (mid, exc))
            return {}

    inner_load_break = bc.load_break_status

    def load_break_status(path):
        merged = dict(inner_load_break(path) or {})
        for k, v in _jp_break_parts().items():
            if k not in merged:
                merged[k] = copy.deepcopy(v)
        return merged

    bc.load_break_status = load_break_status
    bc.assemble = assemble
    bc.field_mission_bundle = field_mission_bundle
    _installed = True
    print('JP battle source: JP-index priority, v0.2.1 GL remap/CoW scaling, and derivation guard installed', flush=True)


def _note(message):
    if message in _warned:
        return
    _warned.add(message)
    print(message, flush=True)
