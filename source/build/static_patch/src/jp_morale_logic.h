// Pure, host-testable morale math and GL-only opcode classification.
//
// No game / Android / cocos2d dependencies: this header is included both by the device build (src/jp_morale.c,
// compiled into libexvkr.so) and by the host self-test (build/static_patch/test_jp_morale.c). Mirrors the GL
// 9.0.0 MoraleBarManager::calcProcessTypeScaleMultiplier formula (verified by disassembly at 0x239a7d4).
#pragma once

#include <stddef.h>

// Action codes for the active-skill opcode dispatcher (BattleUnit::procCommand).
enum {
  MORALE_ACT_FALLTHROUGH = 0,  // standard JP opcode: handler returns 0 so the original stub runs (p9 intact)
  MORALE_ACT_CONSUME,          // GL-only opcode with no JP equivalent: consume safely (return 1, no effect)
  MORALE_ACT_DELTA,            // 1015 morale gauge change
  MORALE_ACT_USE_COUNT,        // 1014 per-battle use counter
  MORALE_ACT_DAMAGE,           // 1016 / 1024 morale-scaled damage -> JP 1 (phys) / 15 (magic) / 40 (hybrid)
  MORALE_ACT_BARRIER,          // 1018 morale-scaled barrier -> JP 127 (HP barrier)
  MORALE_ACT_LB_CHARGE,        // 1003 -> JP 125 (LB gauge recovery)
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
  MORALE_PASS_LEADER            // 20001 -> JP 1001 (GL leader skill f0..f5)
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

// Exactly the 26 GL-only ACTIVE opcodes (|GL \\ JP| minus the 6 passive ones). 1004/1008/1009/1010 are
// JP-shared and therefore NOT here.
static inline int morale_is_gl_active_op(int op) {
  switch (op) {
    case 140:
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

// Parse the leading signed base-10 integer of the `field_idx`-th comma-separated field in `s[0..len)`.
// Handles compound GL tokens like "800:0" (1024 evocation step) by stopping at ':' or any non-digit.
static inline int morale_csv_int(const char *s, size_t len, int field_idx, int *out) {
  size_t i = 0;
  int cur = 0, neg = 0, have = 0;
  long long acc = 0;
  if (!s || len == 0 || len > 4096 || field_idx < 0) return 0;
  while (cur < field_idx) {
    while (i < len && s[i] != ',') i++;
    if (i >= len) return 0;
    i++;  // skip ','
    cur++;
  }
  while (i < len && (s[i] == ' ' || s[i] == '\t')) i++;
  if (i < len && s[i] == '-') {
    neg = 1;
    i++;
  } else if (i < len && s[i] == '+') {
    i++;
  }
  while (i < len && s[i] >= '0' && s[i] <= '9') {
    have = 1;
    if (acc < 100000000LL) acc = acc * 10 + (s[i] - '0');
    i++;
  }
  if (!have) return 0;
  if (neg) acc = -acc;
  if (acc > 2147483647LL) acc = 2147483647LL;
  if (acc < -2147483647LL) acc = -2147483647LL;
  *out = (int)acc;
  return 1;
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

static inline int morale_passive_action(int op) {
  switch (op) {
    case 10003:
      return MORALE_PASS_TDH;
    case 10004:
      return MORALE_PASS_ATTR;
    case 20001:
      return MORALE_PASS_LEADER;
    case 10002:
    case 10006:
    case 10007:
      return MORALE_PASS_CONSUME;
    default:
      return MORALE_PASS_FALLTHROUGH;
  }
}
