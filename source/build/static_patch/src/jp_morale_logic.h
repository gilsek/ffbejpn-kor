// Pure, host-testable morale math and GL-only opcode classification.
//
// No game / Android / cocos2d dependencies: this header is included both by the device build (src/jp_morale.c,
// compiled into libexvkr.so) and by the host self-test (build/static_patch/test_jp_morale.c). Mirrors the GL
// 9.0.0 MoraleBarManager::calcProcessTypeScaleMultiplier formula (verified by disassembly at 0x239a7d4).
#pragma once

#include <limits.h>
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

// BattleUnit::getHp() on JP 11.0.0 returns a 24-byte sret cipher {a, b, c};
// plaintext is (int64_t)((c - b) ^ a) (verified at 0x131ca9c / 0x138f404..0x138f410).
static inline int64_t morale_decode_cipher_i64(uint64_t a, uint64_t b, uint64_t c) {
  return (int64_t)((c - b) ^ a);
}

// Action codes for the active-skill opcode dispatcher (BattleUnit::procCommand).
enum {
  MORALE_ACT_FALLTHROUGH = 0,  // standard JP opcode: handler returns 0 so the original stub runs (p9 intact)
  MORALE_ACT_CONSUME,          // GL-only opcode with no JP equivalent: consume safely (return 1, no effect)
  MORALE_ACT_DELTA,            // 1015 morale gauge change (player +delta, enemy -delta, conditional p1..p6)
  MORALE_ACT_USE_COUNT,        // 1014 per-battle use counter & enforcement
  MORALE_ACT_DAMAGE,           // 1016 / 1024 morale-scaled damage -> JP 1 (phys) / 15 (magic) / 40 (hybrid)
  MORALE_ACT_BARRIER,          // 1018 morale-scaled barrier -> JP 127 (HP barrier)
  MORALE_ACT_LB_CHARGE,        // 1003 -> JP 125 (LB gauge recovery)
  MORALE_ACT_ELEM_ABSORB,      // 1017 10-param elemental damage -> HP absorb (buffId 5001..5008)
  MORALE_ACT_HEAL_REDUCE,      // 1019 4-param healing reduction (buffId 5009)
  MORALE_ACT_TURN_MOD,         // 1021 8-param active buff / skill cooldown turn modification
  MORALE_ACT_COND_UNLOCK,      // 1027 11-param conditional skill unlock -> JP setBuff(203, ...)
  MORALE_ACT_RESONANCE_A,      // 1022 GL resonance (consumed safely; JP 84 is Runic)
  MORALE_ACT_RESONANCE_B,      // 1023 GL resonance (consumed safely; JP 68 is Berserk)
  MORALE_ACT_TIER_BUFF         // 1028..1030 GL tiered buff (consumed safely; JP 73 is skill-ID mod)
};

// Action codes for the passive registration hook (BattleUnit::setPassiveParam).
enum {
  MORALE_PASS_FALLTHROUGH = 0,  // standard JP passive: return 0 (original runs)
  MORALE_PASS_CONSUME,          // GL-only passive with no JP equivalent: consume safely
  MORALE_PASS_TDH,              // 10003 -> JP 13 (two-hand stat)
  MORALE_PASS_ATTR,             // 10004 -> JP 40 (attribute/weapon stat)
  MORALE_PASS_LEADER,           // 20001 -> JP 1001 (GL leader skill f0..f5)
  MORALE_PASS_ALLY_AUTO,        // 10002 partner unit present -> auto-skill
  MORALE_PASS_HP_BUFF,          // 10006 HP-threshold passive buff
  MORALE_PASS_MORALE_UNLOCK     // 10007 morale % threshold skill unlock -> JP setBuff(203, ...)
};

static inline int morale_clampi(int v, int lo, int hi) {
  if (v < lo) return lo;
  if (v > hi) return hi;
  return v;
}

// Display percentage = clamp(val,0,max) * 200 / max (0..200), per spec 3-3.
static inline int morale_pct(int val, int max) {
  int v;
  if (max <= 0) return 0;
  v = morale_clampi(val, 0, max);
  return v * 200 / max;
}

// r7u64: 940007 summary passive bonus, mirrored for both sides.
// Player pct > 100: (pct - 100) / 5; enemy pct = 200 - pct > 100:
// (enemy_pct - 100) / 5 == (100 - pct) / 5. Both clamped to 20 (GL cap).
// *out_side: 0 neutral, 1 player advantaged, 2 enemy advantaged.
static inline int morale_passive_bonus(int val, int max, int *out_side) {
  int pct, bonus;
  if (out_side) *out_side = 0;
  if (max <= 0) return 0;
  pct = morale_pct(val, max);
  if (pct > 100) {
    bonus = (pct - 100) / 5;
    if (out_side) *out_side = 1;
  } else if (pct < 100) {
    bonus = (100 - pct) / 5;
    if (out_side) *out_side = 2;
  } else {
    return 0;
  }
  return morale_clampi(bonus, 0, 20);
}

// r7u64: official GL trigger delta display percent. One morale point of a
// 20000-max gauge is 0.01%, half-gauge (10000) is the 100% reference:
// pct = |delta| * 200.0 / max (20 -> 0.20%, 25 -> 0.25% at max 20000).
static inline double morale_delta_pct(int delta, int max) {
  if (max <= 0) return 0.0;
  if (delta < 0) delta = -delta;
  return (double)delta * 200.0 / (double)max;
}

// r7u64: Influences-tab condition label per F_MORALE_IN_BATTLE_RULE_MST rule.
// type/side/cond_* mirror morale_in_rule (morale_mst_data.h); cond_first is
// the first condition (buff) id of the rule, cond_cnt its condition count.
// Type-2 buff groups follow morale_jp_op_to_rule_buff_id anchors in
// jp_morale.c: 1..4 stat buff (+11 mitigation), 5..8 stat break,
// 12..19 ailment resist, 23..30 elemental resist, 31..38 elemental imperil,
// 95..98 stat-break resist. Unknown groups keep their first buff id so no
// two rules of a mission ever print the same label.
static inline void morale_trigger_label(int type, int side, int cond_first, int cond_cnt, char *out, size_t cap) {
  const char *pre = side == 1 ? "[적] " : (side == 2 ? "[아군] " : "[양측] ");
  const char *noun = "기타";
  char unk[40];
  if (!out || cap == 0) return;
  switch (type) {
    case 1:
      noun = "HP·MP 회복";
      break;
    case 3:
      noun = "상태이상 부여";
      break;
    case 4:
      noun = "약점 속성 피격";
      break;
    case 5:
      noun = "전투 불능(KO)";
      break;
    case 2:
      if (cond_first == 1) {
        noun = "능력치 상승·피해 경감";
      } else if (cond_first == 5) {
        noun = "적 능력치 감소";
      } else if (cond_first >= 12 && cond_first <= 19) {
        noun = cond_cnt >= 8 ? "상태이상 내성 상승" : "특정 상태이상 내성 상승";
      } else if (cond_first >= 23 && cond_first <= 30) {
        noun = cond_cnt >= 8 ? "속성 내성 상승" : "일부 속성 내성 상승";
      } else if (cond_first >= 31 && cond_first <= 38) {
        noun = cond_cnt >= 4 ? "적 속성 내성 감소" : "일부 적 속성 내성 감소";
      } else if (cond_first >= 95 && cond_first <= 98) {
        noun = "능력치 감소 내성 상승";
      } else {
        snprintf(unk, sizeof unk, "기타 버프(%d)", cond_first);
        noun = unk;
      }
      break;
    default:
      break;
  }
  snprintf(out, cap, "%s%s", pre, noun);
}

// GL MoraleBarManager::calcProcessTypeScaleMultiplier body:
//   p     = is_player ? pct : 200 - pct
//   delta = mode==1 ? p-100 : mode==2 ? 100-p : abs(p-100)
//   delta = clamp(delta, 0, cap)
//   return divisor >= 1 ? delta / divisor : 0
static inline int morale_scale(int val, int max, int is_player, int divisor, int cap, int mode) {
  int p, d;
  if (max <= 0) return 0;  // no morale gauge -> no scaling (also avoids the pct/200 artifact)
  p = is_player ? morale_pct(val, max) : (200 - morale_pct(val, max));
  if (mode == 1) {
    d = p - 100;
  } else if (mode == 2) {
    d = 100 - p;
  } else {
    d = p - 100;
    if (d < 0) d = -d;
  }
  if (d > cap) d = cap;  // clamp to cap first so a negative cap degrades to 0 rather than a negative bonus
  if (d < 0) d = 0;
  return divisor >= 1 ? d / divisor : 0;
}

// Morale bonus applied by BattleUnit::getCoefficientUp. Suppressed while delegating a pre-scaled morale opcode
// (1016/1024/1018/1003) so BattleCalc::calcAttack / calcMagic never double-apply morale scaling.
static inline int morale_coeff_bonus(int active, int delegating, int val, int max, int is_player) {
  if (!active || delegating > 0) return 0;
  return morale_scale(val, max, is_player, 1, 100, 1);
}

// Exactly the 25 GL-only ACTIVE opcodes (|GL \ JP| minus the 6 passive ones).
// 140 (ValidateCmdBNegateUnitBadStateResist) and 1004/1008/1009/1010 are JP-shared and MUST NOT be here.
static inline int morale_is_gl_active_op(int op) {
  switch (op) {
    case 1002:
    case 1003:
    case 1005:
    case 1006:
    case 1007:
      return 1;
    default:
      return op >= 1011 && op <= 1030;
  }
}

// Exactly the 6 GL-only PASSIVE opcodes (setPassiveParam).
static inline int morale_is_gl_passive_op(int op) {
  switch (op) {
    case 10002:
    case 10003:
    case 10004:
    case 10006:
    case 10007:
    case 20001:
      return 1;
    default:
      return 0;
  }
}

static inline int morale_is_gl_op(int op) {
  return morale_is_gl_active_op(op) || morale_is_gl_passive_op(op);
}

static inline int morale_op_action(int op) {
  switch (op) {
    case 1015:
      return MORALE_ACT_DELTA;
    case 1014:
      return MORALE_ACT_USE_COUNT;
    case 1016:
    case 1024:
      return MORALE_ACT_DAMAGE;
    case 1018:
      return MORALE_ACT_BARRIER;
    case 1003:
      return MORALE_ACT_LB_CHARGE;
    case 1017:
      return MORALE_ACT_ELEM_ABSORB;
    case 1019:
      return MORALE_ACT_HEAL_REDUCE;
    case 1021:
      return MORALE_ACT_TURN_MOD;
    case 1027:
      return MORALE_ACT_COND_UNLOCK;
    case 1022:
      return MORALE_ACT_RESONANCE_A;
    case 1023:
      return MORALE_ACT_RESONANCE_B;
    case 1028:
    case 1029:
    case 1030:
      return MORALE_ACT_TIER_BUFF;
    default:
      return morale_is_gl_active_op(op) ? MORALE_ACT_CONSUME : MORALE_ACT_FALLTHROUGH;
  }
}

// JP process opcode to delegate a GL morale-scaling damage opcode to (verified in JP 11.0.0 procCommand +
// F_PROCESS_TYPE_MST): 1 = physical damage, 15 = magic damage, 40 = hybrid damage (BattleCalc::calcAttackAndMagic).
// 1016 selects on its damage-type param (1 = Physical, 2 = Magic, 3 = Hybrid); 1024 is Evocation damage, always
// MAG/SPR based (magic). Unknown damage types fall back to physical (1) so the hit still lands.
static inline int morale_damage_opcode(int op, int dtype) {
  if (op == 1024) return 15;
  if (dtype == 2) return 15;
  if (dtype == 3) return 40;
  return 1;
}

// Pure GL 9.0.0 MoraleBarUIObj layout math (layout_moralebar.csv, 640px design width).
// Uses non-negative yellow_scale_x + yellow_x = min(cur_x, pend_x) to avoid negative Sprite::setScaleX
// winding/culling issues while covering the exact same [min, max] pixel interval.
typedef struct {
  float offset_y;
  float enemy_ratio;     // (max - cur) / max (0.0 .. 1.0)
  float divider_x;       // 32.0 + 575.0 * enemy_ratio
  float yellow_x;        // min(cur_divider_x, pend_divider_x)
  float yellow_scale_x;  // |pend_enemy_ratio - cur_enemy_ratio| (>= 0.0)
  int yellow_visible;    // 1 if clamped pending != clamped cur, else 0
  int player_pct;        // 0 .. 200
  int enemy_pct;         // 200 - player_pct
} morale_bar_geom;

static inline float morale_bar_offset_y(int win_height) {
  if (win_height >= 1100) return 107.0f;
  if (win_height >= 1000) return 99.0f;
  return 61.0f;
}

static inline float morale_bar_y_gl(int win_height, float offset_y, float y_td) {
  return (float)win_height - (offset_y + y_td);
}

static inline void morale_bar_compute(int cur, int pending, int max, int win_height, morale_bar_geom *g) {
  int c, p;
  float cur_er, pend_er, cur_x, pend_x, diff;
  g->offset_y = morale_bar_offset_y(win_height);
  if (max <= 0) {
    g->enemy_ratio = 0.5f;
    g->divider_x = 32.0f + 575.0f * 0.5f;
    g->yellow_x = g->divider_x;
    g->yellow_scale_x = 0.0f;
    g->yellow_visible = 0;
    g->player_pct = 100;
    g->enemy_pct = 100;
    return;
  }
  c = morale_clampi(cur, 0, max);
  p = morale_clampi(pending, 0, max);
  cur_er = (float)(max - c) / (float)max;
  pend_er = (float)(max - p) / (float)max;
  cur_x = 32.0f + 575.0f * cur_er;
  pend_x = 32.0f + 575.0f * pend_er;
  g->enemy_ratio = cur_er;
  g->divider_x = cur_x;
  if (c == p) {
    g->yellow_x = cur_x;
    g->yellow_scale_x = 0.0f;
    g->yellow_visible = 0;
  } else {
    diff = pend_er - cur_er;
    if (diff < 0.0f) diff = -diff;
    g->yellow_x = (cur_x < pend_x) ? cur_x : pend_x;
    g->yellow_scale_x = diff;
    g->yellow_visible = 1;
  }
  g->player_pct = morale_pct(c, max);
  g->enemy_pct = 200 - g->player_pct;
}


// ---- Battle skill symbols / icons / arrows (GL MoraleBarUIObj, layout_moralebar.csv) ----
// Direction verified against morale_bar_compute() above and jp_morale.c morale_gl_apply():
//   enemy_ratio = (max - cur) / max, divider_x = 32 + 575 * enemy_ratio.
// GL_RED is anchored at x=32 scaled by enemy_ratio (left segment = enemy/red) over GL_BLUE
// (full width, right remainder = player/blue). So left = red/enemy, right = blue/player, and
// as player morale rises divider_x moves LEFT (cur=max -> 32, cur=0 -> 607). A skill whose
// raw morale-coordinate field is F sits at morale_skill_icon_x(max, F) = 32 + 575*(max-F)/max,
// i.e. exactly the divider_x morale_bar_compute() reports for cur==F. For enemy Despair the
// caller converts its threshold T (enemy morale needed) to the cur-space field max - T.
static inline const char *morale_symbol_shape(int orig_idx) {
  switch (orig_idx) {
    case 0: return "circle";
    case 1: return "square";
    case 2: return "triangle";
    case 3: return "pentagon";
    case 4: return "star";
    case 5: return "leaf";
    default: return "";
  }
}

static inline const char *morale_symbol_shape_from_code(uint8_t code) {
  if (code >= 1 && code <= 6) return morale_symbol_shape((int)code - 1);
  return "pentagon";
}

// 915924 (Empty Skill dummy) is, in the original F_MORALE_MISSION_MST, always an enemy
// Despair slot, so it is classified enemy even if a caller passes is_despair==0.
static inline int morale_skill_is_enemy(int skill_id, int is_despair) {
  return (is_despair || skill_id == 915924) ? 1 : 0;
}

// Deterministic display traversal: the loop index i is the ORIGINAL per-side slot index
// (orig_idx 0..5 inside the mission's will/despair slice). Skipping 915924 (or any slot at
// or beyond 6) must never renumber later slots, so this returns orig_idx unchanged for a
// displayable slot and -1 for a skipped / out-of-range slot. Displaying callers index their
// node arrays by the returned value, which keeps each icon's shape bound to its orig_idx.
static inline int morale_skill_shape_index(int skill_id, int orig_idx, int is_despair) {
  if (orig_idx < 0 || orig_idx >= 6) return -1;
  if (morale_skill_is_enemy(skill_id, is_despair) && skill_id == 915924) return -1;
  return orig_idx;
}

static inline float morale_skill_icon_x(int max_m, int field) {
  int f;
  if (max_m <= 0) return 32.0f;
  f = morale_clampi(field, 0, max_m);
  return 32.0f + 575.0f * (float)(max_m - f) / (float)max_m;
}

// HUD symbol visual state (ready pulse vs dimmed static) and cooldown number visibility:
// cd==0 hides the number completely (no "0" over the silhouette); cd>0 shows it.
static inline void morale_hud_sym_style(int ready, uint8_t *opacity, uint8_t *r, uint8_t *g, uint8_t *b) {
  if (ready) {
    if (opacity) *opacity = 255;
    if (r) *r = 255;
    if (g) *g = 255;
    if (b) *b = 255;
  } else {
    if (opacity) *opacity = 135;
    if (r) *r = 150;
    if (g) *g = 155;
    if (b) *b = 170;
  }
}

static inline int morale_hud_show_cd(int cd) { return cd > 0 ? 1 : 0; }

static inline float morale_hud_sym_scale(int ready, float base_scale, float wave) {
  return ready ? base_scale * (1.0f + 0.14f * wave) : base_scale;
}

// Buff/debuff arrow centers: inset 6px from the 640px design edges so arrows never touch the bezel
// (previous 18 / 622 sat within ~10px of the edge).
static inline void morale_hud_buff_arrow_x(float *left_x, float *right_x) {
  if (left_x) *left_x = 24.0f;
  if (right_x) *right_x = 616.0f;
}

// Pick one alive slot (0..max_slots-1) using seed; returns -1 if none alive.
static inline int morale_pick_single_target_slot(const uint8_t *alive_mask, int max_slots, uint32_t seed) {
  int alive_slots[16];
  int n = 0;
  int i;
  if (!alive_mask || max_slots <= 0) return -1;
  if (max_slots > 16) max_slots = 16;
  for (i = 0; i < max_slots; i++) {
    if (alive_mask[i]) alive_slots[n++] = i;
  }
  if (n == 0) return -1;
  seed ^= seed >> 16;
  seed *= 0x7feb352du;
  seed ^= seed >> 15;
  return alive_slots[seed % (uint32_t)n];
}

// Keep tu as caster for JP procCommand compatibility; only op10 (MP drain) needs the real caster.
static inline void *morale_resolve_step_caster(int16_t op, void *caster, void *tu) {
  if (op == 10) return caster ? caster : tu;
  return tu;
}

// Strip a trailing incomplete UTF-8 sequence if snprintf truncated inside a multibyte char.
static inline void morale_utf8_trim_incomplete(char *out, size_t cap) {
  size_t len;
  size_t i;
  if (!out || cap == 0) return;
  out[cap - 1] = '\0';
  len = 0;
  while (len < cap - 1 && out[len] != '\0') len++;
  if (len == 0) return;
  i = len;
  while (i > 0 && ((uint8_t)out[i - 1] & 0xC0u) == 0x80u) i--;
  if (i == 0) {
    out[0] = '\0';
    return;
  }
  {
    uint8_t lead = (uint8_t)out[i - 1];
    size_t expected = 1;
    if ((lead & 0x80u) == 0x00u) expected = 1;
    else if ((lead & 0xE0u) == 0xC0u) expected = 2;
    else if ((lead & 0xF0u) == 0xE0u) expected = 3;
    else if ((lead & 0xF8u) == 0xF0u) expected = 4;
    else {
      out[i - 1] = '\0';
      return;
    }
    if ((len - (i - 1)) < expected) out[i - 1] = '\0';
  }
}

// Popup card status line. Returns 0 ready, 1 cooldown, 2 morale insufficient.
// Never emits the old "남은 턴 0" placeholder.
static inline int morale_popup_card_status(int is_ally, int threshold_met, int cd, int req_pct, char *out, size_t cap) {
  if (cd > 0) {
    if (out && cap > 0) {
      if (!threshold_met) {
        if (is_ally)
          snprintf(out, cap, "쿨 %d턴 · 사기 %d%%", cd, req_pct);
        else
          snprintf(out, cap, "쿨 %d턴 · 적 사기 %d%%", cd, req_pct);
      } else {
        snprintf(out, cap, "쿨 %d턴", cd);
      }
      morale_utf8_trim_incomplete(out, cap);
    }
    return 1;
  }
  if (!threshold_met) {
    if (out && cap > 0) {
      if (is_ally)
        snprintf(out, cap, "사기 %d%% 필요", req_pct);
      else
        snprintf(out, cap, "적 사기 %d%%", req_pct);
      morale_utf8_trim_incomplete(out, cap);
    }
    return 2;
  }
  if (out && cap > 0) {
    snprintf(out, cap, "%s", is_ally ? "사용 가능" : "발동 대기");
    morale_utf8_trim_incomplete(out, cap);
  }
  return 0;
}

// r7u92: verified label-Y correction for GameScene::setStringLabel -> StringLabel::init/setPosition.
// Disassembly (JP 11.0.0 libgame.so 0x1a2b338 -> 0x15ba654/0x15baa1c):
//   StringLabel::setPosition applies a 3x3 alignment table to getContentSize (w,h):
//   align1 = top-left (x+w/2, y+h/2), align5 = center (x, y); then Director::convertToGL flips
//   top-down Y to bottom-left and Node anchorPoint is set to Vec2::ANCHOR_MIDDLE (0.5,0.5).
//   Because the TTF ink box sits above that nominal anchor centre by a constant ~5.3 design px
//   (measured on r7u91: 12+ centred labels all render 5.3 +/- 0.6 px high), every popup label
//   gets +MORALE_POPUP_LABEL_Y_BIAS so align1 y = visual top and align5 y = visual centre.
#define MORALE_POPUP_LABEL_Y_BIAS 5.3f

// The +5.3px compensation belongs ONLY to top-anchored alignments (align1 = top-left,
// align2 = top-centre, align3 = top-right). Vertical-centre alignments (align4/5/6) are
// already ink-centred by StringLabel, so adding the bias there shifts them ~5px down
// onto the plate/ribbon/frame borders (r7u94).
static inline int morale_popup_label_uses_y_bias(int align) {
  return (align == 1 || align == 2 || align == 3) ? 1 : 0;
}

// Card art geometry for 306x108 frames (button_item1.png / monster_ability_btn1.png) stretched to w x h.
// The left icon cell silver lines scale to x+16*sx..x+91*sx / y+16*sy..y+91*sy (w=290 -> x+15.16..86.24,
// centre x+50.70). Text starts at tx=x+96 with width 182 for every row height, staying 9.76px right of the
// icon box line and 3.5px inside the right inner border (297*sx = 281.5). Icons/symbols/stamps stay inside
// the icon cell; READY/WARNING stamps only appear for h>=78 and align their opaque bottom inside y+91*sy.
typedef struct {
  float sy, sx;
  int fs_name, fs_desc, fs_stat, max_desc_lines;
  float tx, tw;
  float icon_cx, icon_cy, icon_sz, icon_x, icon_y;
  float sym_x, sym_y, sym_sz;
  float stamp_w, stamp_h, stamp_x, stamp_y, stamp_ink_bottom;
  int stamp_show;
} morale_popup_card_geom;

static inline void morale_popup_card_geom_compute(float x, float y, float w, float h, int is_enemy,
                                                  morale_popup_card_geom *g) {
  float sy, sx, box_b, max_h, max_w, sw;
  if (!g) return;
  sy = (h > 0.0f) ? h / 108.0f : 1.0f;
  sx = (w > 0.0f) ? w / 306.0f : 1.0f;
  g->sy = sy;
  g->sx = sx;
  if (h >= 120.0f) {
    g->fs_name = 19;
    g->fs_desc = 16;
    g->fs_stat = 16;
    sw = 90.0f;
  } else if (h >= 100.0f) {
    g->fs_name = 15;
    g->fs_desc = 12;
    g->fs_stat = 13;
    sw = 90.0f;
  } else if (h >= 78.0f) {
    g->fs_name = 13;
    g->fs_desc = 11;
    g->fs_stat = 12;
    sw = 72.0f;
  } else if (h < 60.0f) {
    g->fs_name = 11;
    g->fs_desc = 9;
    g->fs_stat = 10;
    sw = 0.0f;
  } else {
    g->fs_name = 12;
    g->fs_desc = 10;
    g->fs_stat = 11;
    sw = 0.0f;
  }
  g->max_desc_lines = (h < 60.0f) ? 1 : 2;
  g->tx = x + 96.0f;
  g->tw = 186.0f;
  box_b = y + 91.0f * sy;
  g->icon_cx = x + 50.7f;
  g->icon_cy = y + 53.5f * sy;
  max_h = 74.0f * sy - 6.0f;
  max_w = 70.0f - 6.0f;
  g->icon_sz = (max_h < max_w) ? max_h : max_w;
  if (g->icon_sz < 8.0f) g->icon_sz = 8.0f;
  g->icon_x = g->icon_cx - g->icon_sz * 0.5f;
  g->icon_y = g->icon_cy - g->icon_sz * 0.5f;
  if (h >= 100.0f) {
    g->sym_sz = 44.0f;
  } else if (h >= 78.0f) {
    g->sym_sz = 34.0f;
  } else if (h < 60.0f) {
    g->sym_sz = h - 8.0f;
    if (g->sym_sz > 28.0f) g->sym_sz = 28.0f;
    if (g->sym_sz < 8.0f) g->sym_sz = 8.0f;
  } else {
    g->sym_sz = 28.0f;
  }
  g->sym_x = x + 15.0f;
  g->sym_y = y + 16.0f * sy;
  g->stamp_show = sw > 0.0f ? 1 : 0;
  g->stamp_w = sw;
  if (sw > 0.0f) {
    g->stamp_h = sw * ((is_enemy ? 31.0f : 30.0f) / 108.0f);
    /* READY opaque y=6..23 of 30; WARNING opaque y=6..24 of 31. Keep ink 1px above the box bottom line. */
    g->stamp_ink_bottom = box_b - 1.0f;
    g->stamp_y = g->stamp_ink_bottom - g->stamp_h * (is_enemy ? (24.0f / 31.0f) : (23.0f / 30.0f));
    g->stamp_x = g->icon_cx - sw * 0.5f;
  } else {
    g->stamp_h = 0.0f;
    g->stamp_ink_bottom = box_b;
    g->stamp_y = box_b;
    g->stamp_x = g->icon_cx;
  }
}

// Card text vertical metrics (visual top-down design px; renderer adds MORALE_POPUP_LABEL_Y_BIAS to the
// engine anchor so align1 y is the visual top). Ink model derived from the same measurement set: ink
// occupies about [y+0.10*fs, y+0.90*fs]. The art is scaled 108 -> h, so the top inner border is at
// y+10*sy and the bottom dark border starts at y+100*sy (3-row y+95.37, 4-row y+77.78). Guarantees for
// every row height h (103/84/66.8/55.33): title ink top > y+10*sy, description not overlapping title or
// status (pitch fs+2), and status ink bottom <= y+100*sy - 6.0 (never touching the bottom border).
static inline void morale_popup_card_y_metrics(float y, float h, int fs_name, int fs_desc, int fs_stat, int nlines,
                                               float *out_name_y, float *out_desc_y, float *out_stat_y,
                                               float *out_desc_pitch) {
  float sy = (h > 0.0f) ? h / 108.0f : 1.0f;
  /* r7u94: title sits at the centre of the top title band (y+10*sy..y+36*sy);
     status is anchored fs_stat above the bright bottom border zone (y+92*sy), and the
     description block is centred in the gap between title and status (pitch fs+4). */
  float name_y = y + 14.5f * sy;
  float stat_y = y + 92.0f * sy - 4.0f - (float)fs_stat;
  float pitch = (float)fs_desc + 4.0f;
  float title_bottom = name_y + (float)fs_name + 4.0f;
  float stat_top = stat_y - 4.0f;
  float block_h, free_h, desc_y;
  if (nlines < 1) nlines = 1;
  if (nlines > 2) nlines = 2;
  block_h = (float)fs_desc + (float)(nlines - 1) * pitch;
  free_h = stat_top - title_bottom - block_h;
  if (free_h < 0.0f) free_h = 0.0f;
  desc_y = title_bottom + free_h * 0.5f;
  if (out_name_y) *out_name_y = name_y;
  if (out_stat_y) *out_stat_y = stat_y;
  if (out_desc_y) *out_desc_y = desc_y;
  if (out_desc_pitch) *out_desc_pitch = pitch;
}

// Trigger delta direction relative to the player side: enemy-target buffs/KO/weakness/ailment and
// neutral player actions are player gains (+); ally KO / enemy recovery / negative values are losses (-).
static inline int morale_trigger_is_gain(int type, int side, int value) {
  if (value < 0) return 0;
  if (type == 5 && side == 2) return 0;
  if (type == 1 && side == 1) return 0;
  return 1;
}

static inline int morale_trigger_format_delta(int type, int side, int value, int max, char *out, size_t cap) {
  int gain = morale_trigger_is_gain(type, side, value);
  if (!out || cap == 0) return gain;
  snprintf(out, cap, "%s%.2f%%", gain ? "+" : "-", morale_delta_pct(value, max));
  return gain;
}

// Conservative UTF-8 text wrapping for fixed-width popup cards. CJK/Hangul = 1.0*fs,
// ASCII = 0.58*fs, space = 0.35*fs. Output lines are NUL-terminated and capped at 95 bytes;
// overflow beyond max_lines is terminated with a UTF-8 ellipsis (U+2026).
#define MORALE_WRAP_LINE_CAP 96
static inline float morale_text_cp_width(unsigned cp, float fs) {
  if (cp == ' ') return fs * 0.35f;
  if (cp < 0x80u) return fs * 0.58f;
  return fs;
}

static inline int morale_utf8_next(const char *s, size_t *idx, unsigned *out_cp) {
  size_t i = *idx;
  unsigned char c = (unsigned char)s[i];
  unsigned v;
  int n, k;
  if (c < 0x80u) {
    *out_cp = (unsigned)c;
    *idx = i + 1;
    return 1;
  }
  if ((c & 0xE0u) == 0xC0u) {
    n = 2;
    v = (unsigned)(c & 0x1Fu);
  } else if ((c & 0xF0u) == 0xE0u) {
    n = 3;
    v = (unsigned)(c & 0x0Fu);
  } else if ((c & 0xF8u) == 0xF0u) {
    n = 4;
    v = (unsigned)(c & 0x07u);
  } else {
    *out_cp = (unsigned)c;
    *idx = i + 1;
    return 1;
  }
  for (k = 1; k < n; k++) {
    unsigned char cc = (unsigned char)s[i + (size_t)k];
    if ((cc & 0xC0u) != 0x80u) {
      *out_cp = (unsigned)c;
      *idx = i + 1;
      return 1;
    }
    v = (v << 6) | (unsigned)(cc & 0x3Fu);
  }
  *out_cp = v;
  *idx = i + (size_t)n;
  return n;
}

static inline float morale_text_width(const char *s, float fs) {
  size_t i = 0;
  float w = 0.0f;
  unsigned cp;
  if (!s) return 0.0f;
  while (s[i] != '\0') {
    (void)morale_utf8_next(s, &i, &cp);
    w += morale_text_cp_width(cp, fs);
  }
  return w;
}

// Shrink a card title's base font size so its measured width fits max_w; returns base_fs unchanged
// when it already fits (or the text is empty), otherwise floor-scales down to a minimum of 13.
static inline int morale_popup_fit_name_font(const char *s, int base_fs, float max_w) {
  float w = morale_text_width(s, (float)base_fs);
  int fs;
  if (!(w > 0.0f) || w <= max_w) return base_fs;
  fs = (int)floorf((float)base_fs * max_w / w);
  if (fs < 13) fs = 13;
  return fs;
}

static inline int morale_wrap_lines(const char *src, float max_w, float fs, int max_lines, char out_lines[][MORALE_WRAP_LINE_CAP],
                                    int out_cap) {
  size_t i = 0, cur_len = 0, start;
  int nlines = 0, line = 0, k;
  float cur_w = 0.0f;
  unsigned cp;
  if (!src || !src[0] || max_lines <= 0 || out_cap <= 0 || max_w <= 0.0f || fs <= 0.0f) return 0;
  if (max_lines > out_cap) max_lines = out_cap;
  out_lines[0][0] = '\0';
  while (src[i] != '\0') {
    float w;
    start = i;
    (void)morale_utf8_next(src, &i, &cp);
    if (cp == '\r') continue;
    if (cp == '\n') {
      out_lines[line][cur_len] = '\0';
      if (line + 1 >= max_lines) return line + 1;
      line++;
      nlines = line;
      cur_len = 0;
      cur_w = 0.0f;
      out_lines[line][0] = '\0';
      continue;
    }
    w = morale_text_cp_width(cp, fs);
    if (cur_len > 0 && cur_w + w > max_w) {
      if (line + 1 >= max_lines) {
        if (cur_len + 3 < MORALE_WRAP_LINE_CAP) {
          static const char kEll[4] = "\xE2\x80\xA6";
          for (k = 0; k < 3; k++) out_lines[line][cur_len++] = kEll[k];
        }
        out_lines[line][cur_len] = '\0';
        return line + 1;
      }
      {
        /* Space-priority wrap: when the overflow point splits a word, break at the last
           space of the current line if it sits at/after 50% of max_w, carrying the trailing
           word to the next line (e.g. "(1턴,\n해제불가)", never "해\n제불가"). */
        size_t old_len = cur_len;
        size_t sp = 0, tail_start = 0, tail_len = 0, j = 0;
        float prefix_w = 0.0f, sp_w = 0.0f, tail_w = 0.0f;
        int found = 0;
        while (j < old_len) {
          size_t prev = j;
          unsigned pcp;
          (void)morale_utf8_next(out_lines[line], &j, &pcp);
          if (pcp == ' ') {
            sp = prev;
            sp_w = prefix_w;
            found = 1;
          }
          prefix_w += morale_text_cp_width(pcp, fs);
        }
        if (found && sp > 0 && sp_w >= max_w * 0.5f) {
          tail_start = sp + 1;
          tail_len = old_len - tail_start;
          out_lines[line][sp] = '\0';
          line++;
          nlines = line;
          if (tail_len > 0) memcpy(out_lines[line], out_lines[line - 1] + tail_start, tail_len);
          out_lines[line][tail_len] = '\0';
          cur_len = tail_len;
          j = 0;
          while (j < tail_len) {
            unsigned tcp;
            (void)morale_utf8_next(out_lines[line], &j, &tcp);
            tail_w += morale_text_cp_width(tcp, fs);
          }
          cur_w = tail_w;
          if (cp == ' ') continue;
          if (cur_len > 0 && cur_w + w > max_w) {
            out_lines[line][cur_len] = '\0';
            if (line + 1 >= max_lines) {
              if (cur_len + 3 < MORALE_WRAP_LINE_CAP) {
                static const char kEll[4] = "\xE2\x80\xA6";
                for (k = 0; k < 3; k++) out_lines[line][cur_len++] = kEll[k];
              }
              out_lines[line][cur_len] = '\0';
              return line + 1;
            }
            line++;
            nlines = line;
            cur_len = 0;
            cur_w = 0.0f;
            out_lines[line][0] = '\0';
          }
        } else {
          out_lines[line][old_len] = '\0';
          line++;
          nlines = line;
          cur_len = 0;
          cur_w = 0.0f;
          out_lines[line][0] = '\0';
          if (cp == ' ') continue;
        }
      }
    }
    if (cur_len + (i - start) + 4 >= MORALE_WRAP_LINE_CAP) {
      if (line + 1 >= max_lines) {
        if (cur_len + 3 < MORALE_WRAP_LINE_CAP) {
          static const char kEll[4] = "\xE2\x80\xA6";
          for (k = 0; k < 3; k++) out_lines[line][cur_len++] = kEll[k];
        }
        out_lines[line][cur_len] = '\0';
        return line + 1;
      }
      out_lines[line][cur_len] = '\0';
      line++;
      nlines = line;
      cur_len = 0;
      cur_w = 0.0f;
      out_lines[line][0] = '\0';
    }
    for (k = 0; k < (int)(i - start); k++) out_lines[line][cur_len++] = src[start + (size_t)k];
    cur_w += w;
  }
  if (cur_len > 0 || line == 0) {
    out_lines[line][cur_len] = '\0';
    nlines = line + 1;
  } else {
    nlines = line + 1;
  }
  if (nlines < 1) nlines = 1;
  return nlines;
}

static inline int morale_skill_ready(int cur, int max_m, int is_ally, int field) {
  int c;
  if (max_m <= 0) return 0;
  c = morale_clampi(cur, 0, max_m);
  return is_ally ? (c >= field) : (c <= field);
}

static inline int morale_skill_tick_cd(int cur, int is_ally, int field, int remaining) {
  if (remaining <= 0) return 0;
  return (is_ally ? (cur > field) : (cur < field)) ? remaining - 1 : remaining;
}

// GL BattleParty::initTurn / BattleManager::changeNextTurn(2) timing: pending morale is
// finalized (pending -> displayed) ONLY at enemy-party turn start. At player-party turn
// start the displayed value must stay unchanged (pending keeps accumulating from the
// enemy turn and is finalized when the NEXT enemy turn begins).
static inline int morale_turn_finalize_pending(int cur_morale, int pending_morale, int is_enemy_party) {
  return is_enemy_party ? pending_morale : cur_morale;
}

// F_MORALE_IN_BATTLE_RULE_MST side semantics (verified across all 205 rows):
//   side==0 -> [양측] (types 1..4), EXCEPT 101101..101105 (MST_MORALE_IN_BATTLE_RULE_11,
//              type=2, cond_cnt=1, cond_first=19 stone resist), which is [플레이어] only.
//   side==1 -> [양측] for types 2 (102801..102805) and 3 (100101301);
//              [플레이어] for type 4 (weakness hit, 100201..); [적] for type 5 (KO, 100101..)
//   side==2 -> [플레이어] only (types 2/3)
static inline int morale_rule_allows_caster(uint8_t rtype, uint8_t side, uint8_t cond_cnt, uint16_t cond_first,
                                            int caster_is_player) {
  if (side == 2 && !caster_is_player) return 0;
  if (rtype == 4 && side == 1 && !caster_is_player) return 0;
  // 101101..101105: the only (type=2, side=0) rules with a single condition buffId 19 (stone resist).
  if (rtype == 2 && side == 0 && cond_cnt == 1 && cond_first == 19 && !caster_is_player) return 0;
  return 1;
}

static inline int morale_rule_delta(uint8_t rtype, uint8_t side, uint8_t cond_cnt, uint16_t cond_first,
                                    int16_t value, int caster_is_player) {
  if (!morale_rule_allows_caster(rtype, side, cond_cnt, cond_first, caster_is_player)) return 0;
  return caster_is_player ? (int)value : -(int)value;
}

// Ease-out cubic interpolation for the 0.5s (30-frame @60fps) tug-of-war bar transition.
#define MORALE_BAR_ANIM_FRAMES 30

static inline int morale_bar_anim_value(int from, int to, int tick, int dur, int *out_done) {
  float t, inv, e, dv;
  if (dur <= 0 || from == to || tick >= dur) {
    if (out_done) *out_done = 1;
    return to;
  }
  if (tick <= 0) {
    if (out_done) *out_done = 0;
    return from;
  }
  t = (float)tick / (float)dur;
  inv = 1.0f - t;
  e = 1.0f - inv * inv * inv;
  dv = (float)(to - from) * e;
  if (out_done) *out_done = 0;
  return from + (int)(dv >= 0.0f ? dv + 0.5f : dv - 0.5f);
}

// End buff arrows. State per side: 0 = hidden, 1 = up arrow, 2 = down arrow.
// pct is player morale pct (0..200; 100 = neutral). trigger_gauge is the extra
// trigger margin beyond the 5-point passive-bonus step hysteresis.
// debuff_zero != 0 suppresses the disadvantaged side's down arrow (the GL
// F_MORALE_BONUS_RULE_MST enemy rule is all-zero, i.e. no enemy debuff row).
static inline void morale_buff_arrow_states(int pct, int trigger_gauge, int debuff_zero, int *out_enemy_state,
                                            int *out_ally_state) {
  int enemy = 0, ally = 0;
  if (pct >= 100 + trigger_gauge + 5) {
    ally = 1;
    enemy = debuff_zero ? 0 : 2;
  } else if (pct <= 100 - trigger_gauge - 5) {
    enemy = 1;
    ally = debuff_zero ? 0 : 2;
  }
  if (out_enemy_state) *out_enemy_state = enemy;
  if (out_ally_state) *out_ally_state = ally;
}

// Parse the leading signed base-10 integer of the `field_idx`-th comma-separated field in `s[0..len)`.
// Handles compound GL tokens like "800:0" (1024 evocation step) by stopping at ':' or any non-digit,
// and respects bracketed list tokens "[2, 4, 7]" so commas inside brackets never shift field indices.
static inline int morale_csv_field(const char *s, size_t len, int field_idx, const char **out_ptr, size_t *out_len) {
  size_t i = 0, start;
  int cur = 0, brk = 0;
  if (!s || len == 0 || len > 4096 || field_idx < 0) return 0;
  while (cur < field_idx) {
    while (i < len) {
      if (s[i] == '[') brk++;
      else if (s[i] == ']' && brk > 0) brk--;
      else if (s[i] == ',' && brk == 0) break;
      i++;
    }
    if (i >= len) return 0;
    i++;  // skip ','
    cur++;
  }
  start = i;
  brk = 0;
  while (i < len) {
    if (s[i] == '[') brk++;
    else if (s[i] == ']' && brk > 0) brk--;
    else if (s[i] == ',' && brk == 0) break;
    i++;
  }
  if (out_ptr) *out_ptr = s + start;
  if (out_len) *out_len = i - start;
  return 1;
}

static inline int morale_csv_count(const char *s, size_t len) {
  size_t i = 0;
  int cnt = 1, brk = 0;
  if (!s || len == 0 || len > 4096) return 0;
  for (i = 0; i < len; i++) {
    if (s[i] == '[') brk++;
    else if (s[i] == ']' && brk > 0) brk--;
    else if (s[i] == ',' && brk == 0) cnt++;
  }
  return cnt;
}

static inline int morale_parse_int_prefix(const char *s, size_t len, int *out) {
  size_t i = 0;
  int neg = 0, have = 0;
  long long acc = 0;
  if (!s || len == 0) return 0;
  while (i < len && (s[i] == ' ' || s[i] == '\t' || s[i] == '[')) i++;
  if (i < len && s[i] == '-') {
    neg = 1;
    i++;
  } else if (i < len && s[i] == '+') {
    i++;
  }
  while (i < len && s[i] >= '0' && s[i] <= '9') {
    have = 1;
    if (acc < 10000000000LL) acc = acc * 10 + (s[i] - '0');
    i++;
  }
  if (!have) return 0;
  if (neg) acc = -acc;
  if (acc > 2147483647LL) acc = 2147483647LL;
  if (acc < -2147483647LL) acc = -2147483647LL;
  *out = (int)acc;
  return 1;
}

static inline int morale_csv_int(const char *s, size_t len, int field_idx, int *out) {
  const char *f = NULL;
  size_t flen = 0;
  if (!morale_csv_field(s, len, field_idx, &f, &flen)) return 0;
  return morale_parse_int_prefix(f, flen, out);
}

// Parse `&`-separated (or `,`-separated inside `[...]`) integer lists, e.g. "2&4&7" or "[2, 4, 7]".
static inline int morale_amp_int(const char *f, size_t len, int item_idx, int *out) {
  size_t i = 0, start;
  int cur = 0;
  if (!f || len == 0 || item_idx < 0) return 0;
  while (i < len && (f[i] == ' ' || f[i] == '\t' || f[i] == '[')) i++;
  while (cur < item_idx) {
    while (i < len && f[i] != '&' && f[i] != ',') i++;
    if (i >= len) return 0;
    i++;
    cur++;
  }
  start = i;
  while (i < len && f[i] != '&' && f[i] != ',' && f[i] != ']') i++;
  return morale_parse_int_prefix(f + start, i - start, out);
}

static inline int morale_amp_count(const char *f, size_t len) {
  int cnt = 0, dummy = 0;
  while (cnt < 64 && morale_amp_int(f, len, cnt, &dummy)) cnt++;
  return cnt;
}

static inline int morale_amp_has_nonzero(const char *f, size_t len) {
  int i, v = 0, n = morale_amp_count(f, len);
  for (i = 0; i < n; i++) {
    if (morale_amp_int(f, len, i, &v) && v != 0) return 1;
  }
  return 0;
}

static inline int morale_amp_contains(const char *f, size_t len, int needle) {
  int i, v = 0, n = morale_amp_count(f, len);
  if (needle == 0) return 0;
  for (i = 0; i < n; i++) {
    if (morale_amp_int(f, len, i, &v) && v == needle) return 1;
  }
  return 0;
}

// Compute base + morale_scale(...) * step with safe clamping (used for 1016/1024 power and 1018 barrier HP).
static inline int morale_scaled_value(int base, int step, int val, int max, int is_player, int divisor, int cap,
                                      int mode, int lo, int hi) {
  int steps = morale_scale(val, max, is_player, divisor, cap, mode);
  long long total = (long long)base + (long long)steps * (long long)step;
  if (total < (long long)lo) total = lo;
  if (total > (long long)hi) total = hi;
  return (int)total;
}

// Convert GL 1003 LB% charge params ("0,100" / "0,20" / "0,50") into JP 125 LB recovery units (100 = 1 crystal;
// 99999 = full gauge, matching JP 110000 "99999,99999").
static inline int morale_lb_fill_value(int p0, int p1) {
  int pct = (p1 > 0) ? p1 : p0;
  if (pct <= 0) return 1000;
  if (pct >= 100) return 99999;
  return morale_clampi(pct * 40, 100, 99999);
}

// Phase 0 fix: op 1015 sign inversion for enemy casters (GL 9.0.0 DamageData::update 0x1b2d2bc).
// Player caster: pending += (p0 + count * p1). Enemy caster: pending -= (p0 + count * p1).
static inline int morale_apply_delta(int cur_pending, int max, int is_player_caster, int base_p0, int bonus_p1,
                                     int match_count) {
  long long total = (long long)base_p0 + (long long)match_count * (long long)bonus_p1;
  long long signed_d = is_player_caster ? total : -total;
  long long next = (long long)cur_pending + signed_d;
  if (next < 0) next = 0;
  if (next > (long long)max) next = max;
  return (int)next;
}

// Phase 3: op 1017 (GL 0x1ba064c) 10-param elemental damage -> HP absorb.
// Requires params.size() >= 10 so malformed 2-param data (e.g. 901592 "1,500") is rejected cleanly.
static inline int morale_parse_1017(const char *s, size_t len, uint8_t *out_mask, int *out_turns) {
  int i, v = 0, turns = 1;
  uint8_t mask = 0;
  if (morale_csv_count(s, len) < 10) return 0;
  for (i = 0; i < 8; i++) {
    if (morale_csv_int(s, len, i, &v) && v != 0) mask |= (uint8_t)(1u << i);
  }
  if (mask == 0) return 0;
  morale_csv_int(s, len, 8, &turns);
  turns = morale_clampi(turns, 1, 99);
  if (out_mask) *out_mask = mask;
  if (out_turns) *out_turns = turns;
  return 1;
}

// Phase 3: op 1019 (GL 0x1ba0984) 4-param healing reduction ("pct,dispellable,turns,stack").
static inline int morale_parse_1019(const char *s, size_t len, int *out_pct, int *out_dispellable, int *out_turns,
                                    int *out_stack) {
  int pct = 0, disp = 0, turns = 1, stack = 1;
  if (morale_csv_count(s, len) < 4) return 0;
  if (!morale_csv_int(s, len, 0, &pct)) return 0;
  morale_csv_int(s, len, 1, &disp);
  morale_csv_int(s, len, 2, &turns);
  morale_csv_int(s, len, 3, &stack);
  if (out_pct) *out_pct = morale_clampi(pct, 0, 100);
  if (out_dispellable) *out_dispellable = disp ? 1 : 0;
  if (out_turns) *out_turns = morale_clampi(turns, 1, 99);
  if (out_stack) *out_stack = stack;
  return 1;
}

static inline int64_t morale_apply_heal_reduce(int64_t amount, int reduce_pct) {
  if (amount <= 0 || reduce_pct <= 0) return amount;
  if (reduce_pct >= 100) return 0;
  return (amount * (int64_t)(100 - reduce_pct)) / 100;
}

// Phase 3: op 1021 (GL 0x1ba144c) 8-param buff/cooldown turn modification.
// p0=dir (0: increase, 1: decrease), p1=base_turns, p2=kind (0: skill CD, 1: active buffs), p3=IDs,
// p4..p7 = morale scaling (step, div, cap, mode).
static inline int morale_parse_1021(const char *s, size_t len, int val, int max, int is_player, int *out_dir,
                                    int *out_turns, int *out_kind) {
  int dir = 0, base_t = 0, kind = 0, step = 0, div = 0, cap = 0, mode = 0, turns;
  if (morale_csv_count(s, len) < 8) return 0;
  if (!morale_csv_int(s, len, 0, &dir)) return 0;
  morale_csv_int(s, len, 1, &base_t);
  morale_csv_int(s, len, 2, &kind);
  morale_csv_int(s, len, 4, &step);
  morale_csv_int(s, len, 5, &div);
  morale_csv_int(s, len, 6, &cap);
  morale_csv_int(s, len, 7, &mode);
  turns = base_t;
  if (step != 0 && div > 0) turns += morale_scale(val, max, is_player, div, cap, mode) * step;
  turns = morale_clampi(turns, 0, 99);
  if (out_dir) *out_dir = dir ? 1 : 0;
  if (out_turns) *out_turns = turns;
  if (out_kind) *out_kind = kind ? 1 : 0;
  return 1;
}

// Phase 3: op 1027 (GL 0x1ba3ba0) 11-param conditional skill unlock payload for JP setBuff(203, ...).
static inline int morale_format_1027_unlock(char *out, size_t cap, int mode_p3, int cmd_type, int skill_id, int turns) {
  int n;
  if (!out || cap < 16 || skill_id <= 0) return 0;
  n = snprintf(out, cap, "%d,%d,%d,%d", mode_p3, cmd_type, skill_id, turns);
  return n > 0 && (size_t)n < cap;
}

// Phase 3: passive 10007 morale % threshold check (p2==0: pct <= thresh, p2==1: pct >= thresh).
static inline int morale_check_10007(int cur_morale, int max_morale, int is_player, int threshold_pct, int cmp_mode) {
  int pct;
  if (max_morale <= 0) return 0;
  pct = is_player ? morale_pct(cur_morale, max_morale) : (200 - morale_pct(cur_morale, max_morale));
  return (cmp_mode == 0) ? (pct <= threshold_pct) : (pct >= threshold_pct);
}

// Per-slot passive 10007 state with per-turn deduplication guard.
// BattleUnit::checkPassiveBuff() runs at 60~120Hz inside BattleUnit::update(bool), while
// BattleUnitBuffList::set() appends without deduplicating. Tracking `applied_turn` ensures
// BattleUnit::setBuff(203, ...) fires at most ONCE per turn per slot.
typedef struct {
  void *unit;
  int skill_id;
  int thresh_pct;
  int cmp_mode;
  int applied_turn;
  int checked_turn;
  int checked_morale;
} morale_pass_10007_slot;

static inline int morale_pass_10007_try_trigger(morale_pass_10007_slot *p, int turn_seq, int cur_morale,
                                                int max_morale, int is_player) {
  if (!p || p->applied_turn == turn_seq) return 0;
  p->checked_turn = turn_seq;
  p->checked_morale = cur_morale;
  if (!morale_check_10007(cur_morale, max_morale, is_player, p->thresh_pct, p->cmp_mode)) return 0;
  p->applied_turn = turn_seq;
  return 1;
}

static inline int morale_pass_10007_slot_settled(const morale_pass_10007_slot *p, int slot_turn, int cur_morale,
                                                 int is_dead) {
  if (!p || is_dead) return 1;
  return (p->applied_turn == slot_turn) || (p->checked_turn == slot_turn && p->checked_morale == cur_morale);
}

// Phase 3: Single tug-of-war gauge Morale Actions threshold checks.
// enemy_morale = max_morale - cur_morale; Enemy Despair fires when cd==0 && enemy_morale >= threshold.
static inline int morale_despair_ready(int cur_morale, int max_morale, int threshold, int cur_cd) {
  int c, enemy_m;
  if (max_morale <= 0 || cur_cd > 0) return 0;
  c = morale_clampi(cur_morale, 0, max_morale);
  enemy_m = max_morale - c;
  return enemy_m >= threshold;
}

// CoW Fix #3A: Pick the FIRST unused, ready Enemy Despair slot for this enemy turn (at most 1 per loopBattle tick,
// matching GL 9.0.0 MoraleBarManager::useNextEnemySkill @ 0x239a768). Returns slot index 0..5 or -1 if none ready.
// Ready = slot not yet used this enemy turn ((used_mask & (1u<<i)) == 0), cd == 0, and
// cur <= max_morale - thresholds[i] (enemy morale >= threshold). Each skill fires at most
// once per enemy turn via used_mask, which also blocks the cd==0 infinite re-pick loop.
static inline int morale_despair_pick_next(int cur_morale, int max_morale, const int32_t *thresholds,
                                           const uint8_t *cds, uint8_t used_mask, int count) {
  int i;
  if (!thresholds || !cds || count <= 0 || max_morale <= 0) return -1;
  if (count > 6) count = 6; // per-side skill slots are orig_idx 0..5 (shape-bound)
  for (i = 0; i < count; i++) {
    if (used_mask & (uint8_t)(1u << i)) continue;
    if (morale_despair_ready(cur_morale, max_morale, (int)thresholds[i], (int)cds[i])) return i;
  }
  return -1;
}

// CoW Fix #3A: Gate Enemy Despair execution inside BattleScene::loopBattle (matching GL states 0x60->0x61->0x08).
// Returns:
//   -1 = abort/clear pending turn (not active, not pending, or no longer Enemy Turn == 2),
//    0 = wait (busy, DamageList active, or Bishamon VFX active within safety timeout),
//    1 = ready to execute at most ONE Enemy Despair skill on this loopBattle tick.
static inline int morale_despair_can_tick(int active, int pending_turn, int action_busy, int now_turn, int dmg_cnt,
                                          int bish_cnt, int wait_ticks, int max_wait_ticks) {
  if (!active || !pending_turn || now_turn != 2) return -1;
  if (action_busy || dmg_cnt > 0) return 0;
  if (bish_cnt > 0 && (max_wait_ticks <= 0 || wait_ticks < max_wait_ticks)) return 0;
  return 1;
}

// CoW Fix #3B: JP BattleUnit::procCommand handles opcodes <= 0xb0 (176) across its 4 switch tables; any op >= 1000
// cleanly falls into the harmless default branch (0x133208c -> 0x1332888 BattleUnit::checkReserveState()) without
// executing any unintended JP opcode. Non-delegated GL-only active opcodes MUST fall through so the epilogue runs.
static inline int morale_op_should_run_orig_epilogue(int op) {
  return (op >= 1000 && morale_is_gl_active_op(op)) ? 1 : 0;
}

// Player Will is ready when cd==0 && cur_morale >= threshold.
static inline int morale_will_ready(int cur_morale, int max_morale, int threshold, int cur_cd) {
  int c;
  if (max_morale <= 0 || cur_cd > 0) return 0;
  c = morale_clampi(cur_morale, 0, max_morale);
  return c >= threshold;
}

// F_MORALE_BONUS_RULE_MST ("5:1,5:1,5:1,5:1" player, "0,0,0,0" enemy; GL MoraleBonusRuleMst::getBuffPer @ 0x1c843d0):
// Player units gain +(morale_pct - 100) / 5 % ATK/DEF/MAG/SPR when morale > 100% (up to +20% at 200%).
static inline int morale_passive_stat_bonus(int cur_morale, int max_morale, int is_player) {
  int pct;
  if (!is_player || max_morale <= 0) return 0;
  pct = morale_pct(cur_morale, max_morale);
  if (pct <= 100) return 0;
  return (pct - 100) / 5;
}

static inline int64_t morale_apply_passive_stat_bonus(int64_t total_stat, int64_t base_stat, int bonus_pct) {
  if (total_stat <= 0 || base_stat <= 0 || bonus_pct <= 0) return total_stat;
  return total_stat + (base_stat * (int64_t)bonus_pct) / 100;
}

// Sort Will skill indices [0..count-1] by threshold ascending (stable insertion sort; count <= 8).
static inline int morale_will_sort_indices(const int32_t *thresholds, int count, int *out_order) {
  int i, j;
  if (!thresholds || !out_order || count <= 0) return 0;
  if (count > 8) count = 8;
  for (i = 0; i < count; i++) out_order[i] = i;
  for (i = 1; i < count; i++) {
    int key = out_order[i];
    int32_t kt = thresholds[key];
    j = i - 1;
    while (j >= 0 && thresholds[out_order[j]] > kt) {
      out_order[j + 1] = out_order[j];
      j--;
    }
    out_order[j + 1] = key;
  }
  return count;
}

static inline int morale_will_ready_count(int cur_morale, int max_morale, const int32_t *thresholds,
                                          const uint8_t *cds, int count) {
  int i, ready = 0;
  if (!thresholds || !cds || count <= 0 || max_morale <= 0) return 0;
  if (count > 8) count = 8;
  for (i = 0; i < count; i++) {
    if (morale_will_ready(cur_morale, max_morale, (int)thresholds[i], (int)cds[i])) ready++;
  }
  return ready;
}

// Compact HUD "[사기스킬 N]" pill badge placed right below the right side of the Morale Bar (640px design width).
static inline void morale_badge_rect(int win_height, float *out_x, float *out_y, float *out_w, float *out_h) {
  float oy = morale_bar_offset_y(win_height);
  if (out_x) *out_x = 468.0f;
  if (out_y) *out_y = oy + 46.0f;
  if (out_w) *out_w = 152.0f;
  if (out_h) *out_h = 28.0f;
}

// Pure layout & hit-testing for the in-battle morale popup (r7u94 compact-to-large redesign).
// All coordinates are top-down in 640x1136 design space. Summary box bottom whitespace is
// reclaimed so the body panel grows to 490px; cards keep a fixed comfortable 124px height
// and scroll vertically instead of shrinking.
enum {
  MORALE_HIT_CLOSE = -1,       // Back button or tap outside the screen -> close popup
  MORALE_HIT_PANEL_IDLE = -2,  // Inside screen but not an interactive target -> idle
  MORALE_HIT_TAB0 = -3,        // Left tab: 사기 어빌리티
  MORALE_HIT_TAB1 = -4,        // Right tab: 사기 변동 조건
  MORALE_HIT_HELP = -5         // Help icon -> toggle footer tips
};

#define MORALE_POPUP_TAB0_VIEW_TOP 538.0f
#define MORALE_POPUP_TAB0_VIEW_BOT 974.0f
#define MORALE_POPUP_TAB1_VIEW_TOP 612.0f
#define MORALE_POPUP_TAB1_VIEW_BOT 974.0f

typedef struct {
  int nrows;
  int compact;                 // always 0 now (cards no longer shrink; body scrolls instead)
  float win_w, win_h;
  float disclaimer_x, disclaimer_y, disclaimer_w, disclaimer_h;
  float bar_x, bar_y, bar_w, bar_h;
  float fill_x, fill_y, fill_w, fill_h;
  float mission_x, mission_y, mission_w, mission_h;
  float body_x, body_y, body_w, body_h;
  float tab_x[2], tab_y, tab_w, tab_h;
  float enemy_x, enemy_w;              // enemy (left, view-only) card column
  float row_x, row_w, row_h, row_pitch; // player (right, tappable) card column
  float row_y[8];
  float close_x, close_y, close_w, close_h;
  float help_x, help_y, help_w, help_h;
} morale_popup_layout;

static inline void morale_popup_compute_layout(int win_width, int win_height, int nrows, morale_popup_layout *lay) {
  float y0 = 540.0f; // 2px below the tab0 viewport top (538)
  int i;

  if (!lay) return;
  if (nrows < 0) nrows = 0;
  if (nrows > 8) nrows = 8;
  lay->nrows = nrows;
  lay->win_w = (win_width > 0) ? (float)win_width : 640.0f;
  lay->win_h = (win_height > 0) ? (float)win_height : 1136.0f;
  lay->disclaimer_x = 5.0f;
  lay->disclaimer_y = 48.0f;
  lay->disclaimer_w = 630.0f;
  lay->disclaimer_h = 36.0f;
  lay->bar_x = 0.0f;
  lay->bar_y = 94.0f;
  lay->bar_w = 640.0f;
  lay->bar_h = 70.0f;
  lay->fill_x = 32.0f;
  lay->fill_y = 95.0f;
  lay->fill_w = 575.0f;
  lay->fill_h = 70.0f;
  lay->mission_x = 0.0f;
  lay->mission_y = 184.0f;
  lay->mission_w = 640.0f;
  lay->mission_h = 220.0f;
  lay->tab_x[0] = 2.0f;
  lay->tab_x[1] = 320.0f;
  lay->tab_y = 416.0f;
  lay->tab_w = 316.0f;
  lay->tab_h = 64.0f;
  lay->body_x = 0.0f;
  lay->body_y = 484.0f;
  lay->body_w = 640.0f;
  lay->body_h = 490.0f;
  lay->enemy_x = 18.0f;
  lay->enemy_w = 292.0f;
  lay->row_x = 330.0f;
  lay->row_w = 292.0f;
  lay->close_x = 508.0f;
  lay->close_y = 984.0f;
  lay->close_w = 126.0f;
  lay->close_h = 106.0f;
  lay->help_x = 6.0f;
  lay->help_y = 990.0f;
  lay->help_w = 96.0f;
  lay->help_h = 96.0f;
  lay->compact = 0;
  lay->row_h = 124.0f;
  lay->row_pitch = 132.0f;
  for (i = 0; i < 8; i++) lay->row_y[i] = y0 + (float)i * lay->row_pitch;
}

static inline int morale_rect_contains(float rx, float ry, float rw, float rh, float px, float py) {
  return px >= rx && px <= rx + rw && py >= ry && py <= ry + rh;
}

static inline int morale_popup_hit_test(const morale_popup_layout *lay, float px, float py) {
  int i;
  if (!lay) return MORALE_HIT_CLOSE;
  if (!morale_rect_contains(0.0f, 0.0f, lay->win_w, lay->win_h, px, py)) return MORALE_HIT_CLOSE;
  if (morale_rect_contains(lay->close_x, lay->close_y, lay->close_w, lay->close_h, px, py)) return MORALE_HIT_CLOSE;
  if (morale_rect_contains(lay->help_x, lay->help_y, lay->help_w, lay->help_h, px, py)) return MORALE_HIT_HELP;
  if (lay->tab_w > 0.0f) {
    if (morale_rect_contains(lay->tab_x[0], lay->tab_y, lay->tab_w, lay->tab_h, px, py)) return MORALE_HIT_TAB0;
    if (morale_rect_contains(lay->tab_x[1], lay->tab_y, lay->tab_w, lay->tab_h, px, py)) return MORALE_HIT_TAB1;
  }
  for (i = 0; i < lay->nrows; i++) {
    if (morale_rect_contains(lay->row_x, lay->row_y[i], lay->row_w, lay->row_h, px, py)) return i;
  }
  return MORALE_HIT_PANEL_IDLE;
}

// Clamp a vertical scroll offset to [0, max_scroll]; negative / empty ranges collapse to 0.
static inline float morale_popup_scroll_clamp(float scroll, float max_scroll) {
  if (!(max_scroll > 0.0f)) return 0.0f;
  if (scroll < 0.0f) return 0.0f;
  if (scroll > max_scroll) return max_scroll;
  return scroll;
}

// Scroll max for a content column whose items start at first_top and step by pitch, where the
// first item's visual top is first_top and the last item's bottom is first_top + (n-1)*pitch + item_h.
static inline float morale_popup_scroll_max(int count, float first_top, float pitch, float item_h, float view_top,
                                            float view_bot) {
  float content_h;
  if (count <= 0) return 0.0f;
  content_h = (first_top - view_top) + (float)(count - 1) * pitch + item_h;
  return morale_popup_scroll_clamp(content_h - (view_bot - view_top), 1e9f);
}

// Whether an item with unscrolled [item_top, item_bot] intersects the viewport at scroll.
static inline int morale_popup_item_visible(float item_top, float item_bot, float scroll, float view_top,
                                             float view_bot) {
  float vt = item_top - scroll;
  float vb = item_bot - scroll;
  if (vb < view_top) return 0;
  if (vt > view_bot) return 0;
  return 1;
}

// Which scroll group a touch starting at (px, py) belongs to:
//   0 = tab0 enemy column (left), 1 = tab0 ally column (right), 2 = tab1 condition rows, -1 = none.
static inline int morale_popup_scroll_group_at(int tab, float px, float py) {
  if (tab == 0) {
    if (py < MORALE_POPUP_TAB0_VIEW_TOP || py > MORALE_POPUP_TAB0_VIEW_BOT) return -1;
    return (px < 320.0f) ? 0 : 1;
  }
  if (tab == 1) {
    if (py < MORALE_POPUP_TAB1_VIEW_TOP || py > MORALE_POPUP_TAB1_VIEW_BOT) return -1;
    return 2;
  }
  return -1;
}

// Layout hit test for the vertically scrolled body: only rows inside [view_top, view_bot] can
// be hit, and a touch at py maps to the unscrolled layout at py + row_scroll.
static inline int morale_popup_hit_test_scrolled(const morale_popup_layout *lay, float px, float py,
                                                  float row_scroll, float view_top, float view_bot) {
  int i;
  if (!lay) return MORALE_HIT_CLOSE;
  if (!morale_rect_contains(0.0f, 0.0f, lay->win_w, lay->win_h, px, py)) return MORALE_HIT_CLOSE;
  if (morale_rect_contains(lay->close_x, lay->close_y, lay->close_w, lay->close_h, px, py)) return MORALE_HIT_CLOSE;
  if (morale_rect_contains(lay->help_x, lay->help_y, lay->help_w, lay->help_h, px, py)) return MORALE_HIT_HELP;
  if (lay->tab_w > 0.0f) {
    if (morale_rect_contains(lay->tab_x[0], lay->tab_y, lay->tab_w, lay->tab_h, px, py)) return MORALE_HIT_TAB0;
    if (morale_rect_contains(lay->tab_x[1], lay->tab_y, lay->tab_w, lay->tab_h, px, py)) return MORALE_HIT_TAB1;
  }
  if (py >= view_top && py <= view_bot) {
    for (i = 0; i < lay->nrows; i++) {
      if (morale_rect_contains(lay->row_x, lay->row_y[i], lay->row_w, lay->row_h, px, py + row_scroll)) return i;
    }
  }
  return MORALE_HIT_PANEL_IDLE;
}

// Safe 4-field single-hit frame string ("frame:weight_pct:v2:v3") for BattleUnit::procCommand p9 (a9DvZ70c).
// BattleUnit::getDamageList (JP 0x1365134) splits p9 by '-' then ':' and reads v[0..3] with no bounds check;
// passing "0" caused OOB SIGSEGV (D1 76538a56bd) when Enemy Despair 915969 (op 40) ran getDamageList.
#define MORALE_SAFE_P9_STR "0:100:0:0"

// Validate that a procCommand p9 hit-frame string is safe for BattleUnit::getDamageList:
// either empty "" (early-out at 0x13651c8) or every '-'-delimited entry has >= 4 ':'-delimited integers.
static inline int morale_validate_hit_frame_p9(const char *s) {
  size_t i = 0;
  if (!s) return 0;
  if (s[0] == '\0') return 1;
  while (s[i] != '\0') {
    int fields = 0;
    while (1) {
      int dummy = 0;
      size_t start = i;
      while (s[i] != '\0' && s[i] != ':' && s[i] != '-') i++;
      if (i == start || !morale_parse_int_prefix(s + start, i - start, &dummy)) return 0;
      fields++;
      if (s[i] == ':') {
        i++;
        continue;
      }
      break;
    }
    if (fields < 4) return 0;
    if (s[i] == '-') {
      i++;
      if (s[i] == '\0') return 0;
    }
  }
  return 1;
}

static inline int morale_passive_action(int op) {
  switch (op) {
    case 10002:
      return MORALE_PASS_ALLY_AUTO;
    case 10003:
      return MORALE_PASS_TDH;
    case 10004:
      return MORALE_PASS_ATTR;
    case 10006:
      return MORALE_PASS_HP_BUFF;
    case 10007:
      return MORALE_PASS_MORALE_UNLOCK;
    case 20001:
      return MORALE_PASS_LEADER;
    default:
      return MORALE_PASS_FALLTHROUGH;
  }
}

// GL 20001 has six numeric JP fields and, when present, two identical
// category lists. LeaderSkillMst already selected the unit by category.
// Refuse unfamiliar layouts rather than applying an ambiguous bonus.
static inline int morale_leader_convert(const char *s, size_t len, int morale_active, char *out, size_t cap) {
  size_t pos = 0, used = 0;
  if (!s || !out || !cap || !len || len > 4096) return -1;
  for (int field = 0; field < 6; field++) {
    size_t start = pos;
    while (pos < len && s[pos] >= '0' && s[pos] <= '9') pos++;
    size_t end = pos;
    if (end == start || end - start > 9) return -1;
    if (field < 4 && pos < len && s[pos] == '&') {
      size_t second = ++pos;
      while (pos < len && s[pos] >= '0' && s[pos] <= '9') pos++;
      if (pos == second || pos - second > 9) return -1;
      if (morale_active) { start = second; end = pos; }
    }
    if (field < 5 && (pos == len || s[pos++] != ',')) return -1;
    if (used + (field != 0) + end - start >= cap) return -1;
    if (field) out[used++] = ',';
    memcpy(out + used, s + start, end - start);
    used += end - start;
  }
  if (pos < len) {
    if (s[pos++] != ',') return -1;
    size_t tags = pos;
    while (pos < len && s[pos] != ',') {
      if (s[pos] == ':') {
        if (pos == tags || s[pos - 1] == ':') return -1;
      } else if (s[pos] < '0' || s[pos] > '9') return -1;
      pos++;
    }
    size_t n = pos - tags;
    if (!n || s[pos - 1] == ':' || pos == len || len - pos - 1 != n ||
        memcmp(s + tags, s + pos + 1, n)) return -1;
  }
  out[used] = '\0';
  return (int)used;
}

// ---- CoW gambit (challenge options) pure state & math ------------------------------------------------
// Selected gambit ids (snapshot at BattleManager::initialize, CoW missions only):
//   Type 1 party stat: 4001 (DEF -25, SPR -25), 4002 (ATK -25)
//   Type 2 party elemental resist: 2002 -50, 2004 -25, 2005 -75, 2006 -150, 2007 -100
//   Type 3 party ailment resist: 3001 -100
//   Type 4 chain damage limit cap: 4003 -> 400%
//   Type 5 party healing: 5000 -> -50%
//   Type 8 enemy HP lock: 8001..8020 (8007 {75,50,25}, 8013 {70,30}, others {50})
//           + 8003 also sets party initial HP to 20% (one-shot at first player turn).
#define MORALE_GAMBIT_MAX_ENEMY_SLOTS 16
#define MORALE_GAMBIT_MAX_LOCK_TIERS 3

// True for the 175 CoW served missions (35 seasons: 7101..7104, 9500..9529, 98000018..22).
// Excludes the 15 non-CoW morale entries (JP chronicle 7100xxxx, 9630xxxx, 1032xxxx, 9942xxxx).
static inline int morale_cow_active_mission(int mid) {
  int area, tail;
  if (mid >= 98000018 && mid <= 98000022) return 1;
  if (mid <= 0) return 0;
  area = mid / 10000;
  tail = mid % 10000;
  if ((area >= 7101 && area <= 7104) || (area >= 9500 && area <= 9529))
    return (tail >= 101 && tail <= 105) ? 1 : 0;
  return 0;
}

// Current CoW area id used for cow_gambit_sync.txt matching: S1 served ids map to 9530, S2 (7101xxxx) to 9531,
// else mid / 10000.
static inline int morale_cow_cur_area(int mid) {
  int area;
  if (mid >= 98000018 && mid <= 98000022) return 9530;
  area = mid > 0 ? mid / 10000 : 0;
  if (area == 7101) return 9531;
  return area;
}

// Parse cow_gambit_sync.txt: single ASCII line "season=<int>;area=<int>;ids=<csv>" (ids empty allowed).
// Strict: rejects malformed/truncated lines and invalid ids. Returns 0 on success, -1 on corrupt input.
static inline int morale_parse_cow_gambit_sync(const char *s, int *out_season, int *out_area, int32_t *out_ids,
                                               int cap, int *out_cnt) {
  const char *p = s;
  size_t len;
  long long season = 0, area = 0;
  int cnt = 0;
  if (out_season) *out_season = 0;
  if (out_area) *out_area = 0;
  if (out_cnt) *out_cnt = 0;
  if (!s || !out_ids || cap <= 0) return -1;
  len = strlen(s);
  if (len == 0 || len > 512) return -1;
  while (len > 0 && (s[len - 1] == '\n' || s[len - 1] == '\r')) len--;
  if (len < 7 || memcmp(p, "season=", 7) != 0) return -1;
  p += 7; len -= 7;
  if (len == 0 || *p < '0' || *p > '9') return -1;
  while (len > 0 && *p >= '0' && *p <= '9') {
    season = season * 10 + (*p - '0');
    if (season > 2147483647LL) return -1;
    p++; len--;
  }
  if (len == 0 || *p != ';') return -1;
  p++; len--;
  if (len < 5 || memcmp(p, "area=", 5) != 0) return -1;
  p += 5; len -= 5;
  if (len == 0 || *p < '0' || *p > '9') return -1;
  while (len > 0 && *p >= '0' && *p <= '9') {
    area = area * 10 + (*p - '0');
    if (area > 2147483647LL) return -1;
    p++; len--;
  }
  if (len == 0 || *p != ';') return -1;
  p++; len--;
  if (len < 4 || memcmp(p, "ids=", 4) != 0) return -1;
  p += 4; len -= 4;
  while (len > 0) {
    long long v = 0;
    int digits = 0;
    if (cnt >= cap || *p < '0' || *p > '9') return -1;
    while (len > 0 && *p >= '0' && *p <= '9') {
      v = v * 10 + (*p - '0');
      if (v > 2147483647LL) return -1;
      p++; len--; digits++;
    }
    if (digits == 0 || v <= 0) return -1;
    out_ids[cnt++] = (int32_t)v;
    if (len == 0) break;
    if (*p != ',') return -1;
    p++; len--;
    if (len == 0) return -1;
  }
  if (out_season) *out_season = (int)season;
  if (out_area) *out_area = (int)area;
  if (out_cnt) *out_cnt = cnt;
  return 0;
}

typedef struct {
  void *unit_ptr;
  int next_idx;
  int triggered_this_turn;
} morale_gambit_enemy_slot;

typedef struct morale_gambit_state {
  int active;
  int party_stat_pct[4]; /* 0=ATK 1=DEF 2=MAG 3=SPR */
  int party_elem_add;
  int party_status_add;
  int chain_cap_pct;
  int party_heal_pct;
  int party_init_hp_pct;
  int party_init_hp_done;
  int hp_lock_pcts[MORALE_GAMBIT_MAX_LOCK_TIERS];
  int hp_lock_cnt;
  int enemy_slot_cnt;
  morale_gambit_enemy_slot enemy_slots[MORALE_GAMBIT_MAX_ENEMY_SLOTS];
} morale_gambit_state;

static inline void morale_gambit_init(morale_gambit_state *st, const int32_t *ids, int cnt) {
  int i;
  if (!st) return;
  memset(st, 0, sizeof *st);
  if (!ids || cnt <= 0) return;
  st->active = 1;
  for (i = 0; i < cnt; i++) {
    int32_t id = ids[i];
    switch (id) {
      case 4001:
        st->party_stat_pct[1] -= 25; /* DEF */
        st->party_stat_pct[3] -= 25; /* SPR */
        break;
      case 4002:
        st->party_stat_pct[0] -= 25; /* ATK */
        break;
      case 2002:
        st->party_elem_add -= 50;
        break;
      case 2004:
        st->party_elem_add -= 25;
        break;
      case 2005:
        st->party_elem_add -= 75;
        break;
      case 2006:
        st->party_elem_add -= 150;
        break;
      case 2007:
        st->party_elem_add -= 100;
        break;
      case 3001:
        st->party_status_add -= 100;
        break;
      case 4003:
        st->chain_cap_pct = 400;
        break;
      case 5000:
        st->party_heal_pct = -50;
        break;
      case 8003:
        st->party_init_hp_pct = 20;
        if (st->hp_lock_cnt == 0) {
          st->hp_lock_pcts[0] = 50;
          st->hp_lock_cnt = 1;
        }
        break;
      case 8007:
        st->hp_lock_pcts[0] = 75;
        st->hp_lock_pcts[1] = 50;
        st->hp_lock_pcts[2] = 25;
        st->hp_lock_cnt = 3;
        break;
      case 8013:
        st->hp_lock_pcts[0] = 70;
        st->hp_lock_pcts[1] = 30;
        st->hp_lock_cnt = 2;
        break;
      default:
        if (id >= 8001 && id <= 8020 && st->hp_lock_cnt == 0) {
          st->hp_lock_pcts[0] = 50;
          st->hp_lock_cnt = 1;
        }
        break;
    }
  }
}

// GL 1:1 Type 1 ratio formula: float m = (100 + pct) / 100.0f; if (m < 0) m = 0; total = (int64_t)(m * (float)total);
static inline float morale_gambit_party_stat_scale(int pct) {
  float m = (float)(100 + pct) / 100.0f;
  if (m < 0.0f) m = 0.0f;
  return m;
}

static inline int64_t morale_gambit_apply_party_stat(const morale_gambit_state *st, int stat_idx, int64_t val) {
  int pct;
  float m;
  if (!st || !st->active || stat_idx < 0 || stat_idx >= 4 || val <= 0) return val;
  pct = st->party_stat_pct[stat_idx];
  if (pct == 0) return val;
  m = morale_gambit_party_stat_scale(pct);
  return (int64_t)(m * (float)val);
}

static inline int morale_gambit_apply_party_elem(const morale_gambit_state *st, int resist) {
  if (!st || !st->active) return resist;
  return resist + st->party_elem_add;
}

static inline int morale_gambit_apply_party_status(const morale_gambit_state *st, int resist) {
  int v;
  if (!st || !st->active) return resist;
  v = resist + st->party_status_add;
  if (v < -100) v = -100;  // GL 0x1bd2bc4 clamps -100 only
  return v;
}

// GL 1:1 Type 5 healing multiplier: fmaxf((100 + pct) / 100.0f, 0.0f)
static inline float morale_gambit_heal_scale(int pct) {
  return fmaxf((float)(100 + pct) / 100.0f, 0.0f);
}

static inline int64_t morale_gambit_apply_party_heal(const morale_gambit_state *st, int64_t amount) {
  if (!st || !st->active || amount <= 0) return amount;
  return (int64_t)((double)morale_gambit_heal_scale(st->party_heal_pct) * (double)amount);
}

static inline int64_t morale_gambit_init_hp_value(const morale_gambit_state *st, int64_t max_hp) {
  int64_t v;
  if (!st || !st->active || st->party_init_hp_pct <= 0 || max_hp <= 0) return 0;
  v = max_hp * (int64_t)st->party_init_hp_pct / 100;
  if (v < 1) v = 1;
  return v;
}

// 8003: applies at the first valid turn to any living player unit above the 20% target (damaged or full).
static inline int morale_gambit_should_set_init_hp(const morale_gambit_state *st, int64_t max_hp, int64_t cur_hp,
                                                   int64_t *out_target) {
  int64_t target;
  if (out_target) *out_target = 0;
  if (!st || !st->active || st->party_init_hp_pct <= 0 || max_hp <= 0 || cur_hp <= 0) return 0;
  target = morale_gambit_init_hp_value(st, max_hp);
  if (target <= 0 || cur_hp <= target) return 0;
  if (out_target) *out_target = target;
  return 1;
}

static inline void morale_gambit_reset_enemy_slots(morale_gambit_state *st) {
  if (!st) return;
  st->enemy_slot_cnt = 0;
  memset(st->enemy_slots, 0, sizeof st->enemy_slots);
}

static inline int morale_gambit_remove_enemy_slot(morale_gambit_state *st, void *unit_ptr) {
  int i;
  if (!st || !unit_ptr) return 0;
  for (i = 0; i < st->enemy_slot_cnt; i++) {
    if (st->enemy_slots[i].unit_ptr == unit_ptr) {
      st->enemy_slots[i] = st->enemy_slots[st->enemy_slot_cnt - 1];
      memset(&st->enemy_slots[st->enemy_slot_cnt - 1], 0, sizeof st->enemy_slots[0]);
      st->enemy_slot_cnt--;
      return 1;
    }
  }
  return 0;
}

static inline morale_gambit_enemy_slot *morale_gambit_find_enemy_slot(morale_gambit_state *st, void *unit_ptr,
                                                                       int create) {
  int i;
  if (!st || !unit_ptr) return NULL;
  for (i = 0; i < st->enemy_slot_cnt; i++) {
    if (st->enemy_slots[i].unit_ptr == unit_ptr) return &st->enemy_slots[i];
  }
  if (!create) return NULL;
  for (i = 0; i < st->enemy_slot_cnt; i++) {
    if (!st->enemy_slots[i].unit_ptr) {
      st->enemy_slots[i].unit_ptr = unit_ptr;
      st->enemy_slots[i].next_idx = 0;
      st->enemy_slots[i].triggered_this_turn = 0;
      return &st->enemy_slots[i];
    }
  }
  if (st->enemy_slot_cnt >= MORALE_GAMBIT_MAX_ENEMY_SLOTS) return NULL;
  i = st->enemy_slot_cnt++;
  st->enemy_slots[i].unit_ptr = unit_ptr;
  st->enemy_slots[i].next_idx = 0;
  st->enemy_slots[i].triggered_this_turn = 0;
  return &st->enemy_slots[i];
}

static inline int64_t morale_gambit_clamp_enemy_dmg(morale_gambit_state *st, void *unit_ptr, int64_t cur_hp,
                                                    int64_t max_hp, int64_t dmg) {
  morale_gambit_enemy_slot *slot;
  int pct;
  int64_t lock_hp;
  if (!st || !st->active || st->hp_lock_cnt <= 0 || !unit_ptr || cur_hp <= 0 || max_hp <= 0 || dmg <= 0) return dmg;
  slot = morale_gambit_find_enemy_slot(st, unit_ptr, 1);
  if (!slot || slot->next_idx >= st->hp_lock_cnt) return dmg;
  pct = st->hp_lock_pcts[slot->next_idx];
  lock_hp = max_hp * (int64_t)pct / 100;
  if (lock_hp < 1) lock_hp = 1;
  if (slot->triggered_this_turn) {
    if (cur_hp <= lock_hp) return 0;
    if (cur_hp - dmg < lock_hp) return cur_hp - lock_hp;
    return dmg;
  }
  if (cur_hp <= lock_hp) {
    /* Already at/below the tier without a recorded trigger: guarantee the 1-turn lock. */
    slot->triggered_this_turn = 1;
    return 0;
  }
  if (cur_hp - dmg <= lock_hp) {
    slot->triggered_this_turn = 1;
    return cur_hp - lock_hp;
  }
  return dmg;
}

// GL 4003 (Type 4 chain cap) ground truth:
//  - BattleChainDetailManager::update (0x1b174f8): display chain is capped to min(chain, capPercent=400)
//    while the JP caller adds 300 after BattleUnit::getChainDamageLimitUpRate (rate+300); returning cap-300
//    reproduces min(rate+300, 400).
//  - BattleUnit::decHp (0x1bd0768): w21 = limitUpRate + capPercent (400) instead of +300, i.e. the additive
//    chain cap constant becomes 400 (up to 800% total); the attach hook at 0x1365ff4 adds the +100 delta.
static inline int64_t morale_gambit_chain_display_rate(const morale_gambit_state *st, int is_player,
                                                       int64_t orig_rate) {
  int64_t lim;
  if (!st || !st->active || !is_player || st->chain_cap_pct <= 0) return orig_rate;
  lim = st->chain_cap_pct > 300 ? (int64_t)(st->chain_cap_pct - 300) : 0;
  if (orig_rate < 0) orig_rate = 0;
  return orig_rate < lim ? orig_rate : lim;
}

static inline int morale_gambit_chain_damage_bonus(const morale_gambit_state *st) {
  if (!st || !st->active || st->chain_cap_pct != 400) return 0;
  return st->chain_cap_pct - 300;
}

static inline void morale_gambit_on_turn_advance(morale_gambit_state *st) {
  int i;
  if (!st) return;
  for (i = 0; i < st->enemy_slot_cnt; i++) {
    morale_gambit_enemy_slot *slot = &st->enemy_slots[i];
    if (slot->triggered_this_turn) {
      slot->next_idx++;
      if (slot->next_idx > st->hp_lock_cnt) slot->next_idx = st->hp_lock_cnt;
      slot->triggered_this_turn = 0;
    }
  }
}

// Per-battle GL Grandis (op 1014) use-limit tracking.
// Verified in JP 11.0.0 BattleUnit::procSkill (0x134c218/0x134c244/0x134cd1c): w7 is the
// target loop index (0..getTargetCnt()-1), while autoSkill/nvxSkill pass w7=0. Counting only
// target_idx==0 records AoE/self/all-ally skills exactly once per cast and still records each
// separate cast of a W-casted limit>=2 skill.
typedef struct {
  void *unit;
  int skill_id;
  int used;
  int limit;
} morale_use_slot;

static inline int morale_use_count_should_record(int target_idx) {
  return target_idx == 0;
}

static inline int morale_limited_skill_is_blocked(int limit, int used, int queued) {
  return (limit > 0 && used + queued >= limit) ? 1 : 0;
}

static inline int morale_use_get(const morale_use_slot *slots, int max_slots, const void *unit, int skill_id) {
  int i;
  if (!slots || max_slots <= 0 || skill_id <= 0) return 0;
  for (i = 0; i < max_slots; i++) {
    if (slots[i].unit == unit && slots[i].skill_id == skill_id) return slots[i].used;
  }
  return 0;
}

// Returns 1 when the skill reached its limit after recording and should be locked.
static inline int morale_use_record(morale_use_slot *slots, int max_slots, void *unit, int skill_id, int limit,
                                    int target_idx, int *out_used, int *out_limit) {
  int i, slot = -1;
  if (out_used) *out_used = 0;
  if (out_limit) *out_limit = 0;
  if (!slots || max_slots <= 0 || skill_id <= 0 || !morale_use_count_should_record(target_idx)) return 0;
  if (limit <= 0) limit = 1;
  for (i = 0; i < max_slots; i++) {
    if (slots[i].unit == unit && slots[i].skill_id == skill_id) {
      slot = i;
      break;
    }
    if (slot < 0 && !slots[i].unit) slot = i;
  }
  if (slot < 0) return 0;
  if (!slots[slot].unit) {
    slots[slot].unit = unit;
    slots[slot].skill_id = skill_id;
    slots[slot].used = 0;
    slots[slot].limit = limit;
  }
  slots[slot].used++;
  if (out_used) *out_used = slots[slot].used;
  if (out_limit) *out_limit = slots[slot].limit;
  return (slots[slot].used >= slots[slot].limit) ? 1 : 0;
}

// ---- DC118366-1: total morale gained accumulator (pre-clamp positive delta, capped) ----
#define MORALE_STAT_GAIN_CAP 1000000
static inline int morale_stat_gain_add(int cur, int delta) {
  long long v;
  if (delta <= 0) return cur;
  v = (long long)cur + (long long)delta;
  if (v < 0) v = 0;
  if (v > MORALE_STAT_GAIN_CAP) v = MORALE_STAT_GAIN_CAP;
  return (int)v;
}

// Saturating (v * permille) / 1000 with a 128-bit intermediate (no i64 overflow).
static inline int64_t morale_scale_permille_i64(int64_t v, int permille) {
  if (v <= 0 || permille <= 0) return 0;
#if defined(__SIZEOF_INT128__)
  {
    __int128 scaled = ((__int128)v * (__int128)permille) / 1000;
    if (scaled > (__int128)INT64_MAX) return INT64_MAX;
    return (int64_t)scaled;
  }
#else
  {
    uint64_t q = (uint64_t)v / 1000u;
    uint64_t r = (uint64_t)v % 1000u;
    uint64_t p = (uint64_t)permille;
    uint64_t r_part = (r * p) / 1000u;
    if (q > ((uint64_t)INT64_MAX - r_part) / p) return INT64_MAX;
    return (int64_t)(q * p + r_part);
  }
#endif
}

// ---- DC118366-2: HP-heal morale charge (per-unit once per turn, turn total cap) ----
#define MORALE_HEAL_CHARGE_PER      150
#define MORALE_HEAL_CHARGE_TURN_CAP 1200
#define MORALE_HEAL_CHARGE_MAX_UNITS 16
typedef struct {
  void *units[MORALE_HEAL_CHARGE_MAX_UNITS];
  int count;
  int turn_gain;
} morale_heal_charge_state;

static inline void morale_heal_charge_reset(morale_heal_charge_state *st) {
  if (st) memset(st, 0, sizeof *st);
}

static inline int morale_heal_charge_next(morale_heal_charge_state *st, void *unit, int eligible) {
  int i, gain;
  if (!st || !unit || !eligible) return 0;
  for (i = 0; i < st->count; i++)
    if (st->units[i] == unit) return 0;
  if (st->turn_gain >= MORALE_HEAL_CHARGE_TURN_CAP) return 0;
  if (st->count < MORALE_HEAL_CHARGE_MAX_UNITS) st->units[st->count++] = unit;
  gain = MORALE_HEAL_CHARGE_PER;
  if (st->turn_gain + gain > MORALE_HEAL_CHARGE_TURN_CAP) gain = MORALE_HEAL_CHARGE_TURN_CAP - st->turn_gain;
  st->turn_gain += gain;
  return gain;
}

// ---- DC118366-4: S31-S34 Echelon 5 ANOTHER system (pure state machine, 0 regression outside scope) ----
#define MORALE_ANOTHER_MANIA_NONE   0
#define MORALE_ANOTHER_MANIA_ACTIVE 1
#define MORALE_ANOTHER_EVT_MANIA     1
#define MORALE_ANOTHER_EVT_CT_START  2
#define MORALE_ANOTHER_EVT_CT_END    4
#define MORALE_ANOTHER_EVT_CT_CLEAR  8
#define MORALE_ANOTHER_FOCUS_PER_CMD 20
#define MORALE_ANOTHER_CT_TURNS      2
#define MORALE_ANOTHER_CT_STAT_PERMILLE   750
#define MORALE_ANOTHER_CT_DMG_PERMILLE    1500
#define MORALE_ANOTHER_MANIA_OFF_PERMILLE 1500
#define MORALE_ANOTHER_MANIA_DEF_PERMILLE 1250

typedef struct {
  int active;
  int season;
  int tier;
  int mania_state;
  int mania_threshold_pct;
  int focus_pts;
  int focus_cap;
  int focus_threshold;
  int chance_time_active;
  int chance_time_turns_left;
  int chance_time_pending;
  int chance_time_clear_armed;
  int prev_player_turn_seq;
} morale_another_state;

static inline int morale_another_scope(int mid, int area) {
  int a;
  if (mid <= 0) return 0;
  if ((mid % 100) != 5) return 0;
  a = mid / 10000;
  if (a < 9525 || a > 9528) a = area;
  return (a >= 9525 && a <= 9528) ? 1 : 0;
}

static inline void morale_another_init(morale_another_state *st, int mid, int area) {
  int a;
  if (!st) return;
  memset(st, 0, sizeof *st);
  if (!morale_another_scope(mid, area)) return;
  a = mid / 10000;
  if (a < 9525 || a > 9528) a = area;
  st->active = 1;
  st->season = a - 9494; /* 9525->31, 9526->32, 9527->33, 9528->34 */
  st->tier = 5;
  st->mania_state = MORALE_ANOTHER_MANIA_NONE;
  st->mania_threshold_pct = 125 + (st->season - 31) * 25; /* 125 / 150 / 175 / 200 */
  st->focus_pts = 0;
  st->focus_cap = 100;
  st->focus_threshold = 100;
  st->chance_time_active = 0;
  st->chance_time_turns_left = 0;
  st->chance_time_pending = 0;
  st->chance_time_clear_armed = 0;
  st->prev_player_turn_seq = 0;
}

static inline void morale_another_reset(morale_another_state *st) {
  if (st) memset(st, 0, sizeof *st);
}

static inline int morale_another_add_focus(morale_another_state *st, int amount) {
  if (!st || !st->active || !st->mania_state || st->chance_time_active || amount <= 0) return 0;
  st->focus_pts = morale_clampi(st->focus_pts + amount, 0, st->focus_cap);
  if (st->focus_pts >= st->focus_threshold) st->chance_time_pending = 1;
  return 1;
}

/* Called at player-party turn start. Returns event bitmask. */
static inline int morale_another_on_player_turn(morale_another_state *st, int pct, int player_turn_seq) {
  int ev = 0;
  if (!st || !st->active) return 0;
  if (player_turn_seq != 0 && player_turn_seq == st->prev_player_turn_seq) return 0;
  st->prev_player_turn_seq = player_turn_seq;
  if (st->chance_time_active) {
    if (st->chance_time_turns_left > 0) st->chance_time_turns_left--;
    if (st->chance_time_turns_left <= 0) {
      st->chance_time_active = 0;
      st->chance_time_turns_left = 0;
      st->chance_time_clear_armed = 0;
      ev |= MORALE_ANOTHER_EVT_CT_END;
    }
    return ev;
  }
  if (st->chance_time_pending || st->focus_pts >= st->focus_threshold) {
    st->chance_time_active = 1;
    st->chance_time_turns_left = MORALE_ANOTHER_CT_TURNS;
    st->chance_time_pending = 0;
    st->focus_pts = 0;
    st->mania_state = MORALE_ANOTHER_MANIA_NONE;
    ev |= MORALE_ANOTHER_EVT_CT_START;
  } else if (st->mania_state == MORALE_ANOTHER_MANIA_NONE && pct >= st->mania_threshold_pct) {
    st->mania_state = MORALE_ANOTHER_MANIA_ACTIVE;
    ev |= MORALE_ANOTHER_EVT_MANIA;
  }
  return ev;
}

static inline int morale_another_on_boss_dead(morale_another_state *st) {
  if (!st || !st->active || !st->chance_time_active || st->chance_time_clear_armed) return 0;
  st->chance_time_clear_armed = 1;
  return MORALE_ANOTHER_EVT_CT_CLEAR;
}

static inline int morale_another_stat_permille(const morale_another_state *st, int is_player, int stat_idx) {
  if (stat_idx < 0 || stat_idx > 3) return 1000;
  if (!st || !st->active || is_player) return 1000;
  if (st->chance_time_active) return MORALE_ANOTHER_CT_STAT_PERMILLE;
  if (st->mania_state == MORALE_ANOTHER_MANIA_ACTIVE)
    return (stat_idx == 0 || stat_idx == 2) ? MORALE_ANOTHER_MANIA_OFF_PERMILLE : MORALE_ANOTHER_MANIA_DEF_PERMILLE;
  return 1000;
}

static inline int morale_another_dmg_permille(const morale_another_state *st, int is_player_target) {
  if (!st || !st->active || is_player_target) return 1000;
  if (st->chance_time_active) return MORALE_ANOTHER_CT_DMG_PERMILLE;
  return 1000;
}
