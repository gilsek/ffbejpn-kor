// Pure, host-testable morale math and GL-only opcode classification.
//
// No game / Android / cocos2d dependencies: this header is included both by the device build (src/jp_morale.c,
// compiled into libexvkr.so) and by the host self-test (build/static_patch/test_jp_morale.c). Mirrors the GL
// 9.0.0 MoraleBarManager::calcProcessTypeScaleMultiplier formula (verified by disassembly at 0x239a7d4).
#pragma once

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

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
// matching GL 9.0.0 MoraleBarManager::useNextEnemySkill @ 0x239a768). Returns slot index 0..7 or -1 if none ready.
static inline int morale_despair_pick_next(int cur_morale, int max_morale, const int32_t *thresholds,
                                           const uint8_t *cds, uint8_t used_mask, int count) {
  int i;
  if (!thresholds || !cds || count <= 0 || max_morale <= 0) return -1;
  if (count > 8) count = 8;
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

// Pure layout & hit-testing for the native Korean Morale Will selection modal popup (640px design width).
enum {
  MORALE_HIT_CLOSE = -1,       // Close button or outside panel -> close popup
  MORALE_HIT_PANEL_IDLE = -2,  // Inside panel header/padding -> ignore (do not close or pass through)
};

typedef struct {
  int nrows;
  float panel_x, panel_y, panel_w, panel_h;
  float header_h;
  float row_x, row_w, row_h, row_gap;
  float row_y[8];
  float close_x, close_y, close_w, close_h;
} morale_popup_layout;

static inline void morale_popup_compute_layout(int win_width, int win_height, int nrows, morale_popup_layout *lay) {
  float ww = (win_width > 0) ? (float)win_width : 640.0f;
  float wh = (win_height > 0) ? (float)win_height : 1136.0f;
  float header_h = 78.0f;
  float row_h = 74.0f;
  float row_gap = 6.0f;
  float pad_top = 8.0f;
  float pad_bot = 8.0f;
  float footer_h = 54.0f;
  float rows_h;
  int i;

  if (!lay) return;
  if (nrows < 0) nrows = 0;
  if (nrows > 8) nrows = 8;
  lay->nrows = nrows;
  lay->panel_w = (ww >= 600.0f) ? 580.0f : (ww - 24.0f);
  lay->panel_x = (ww - lay->panel_w) * 0.5f;
  lay->header_h = header_h;
  lay->row_x = lay->panel_x + 12.0f;
  lay->row_w = lay->panel_w - 24.0f;
  lay->row_h = row_h;
  lay->row_gap = row_gap;
  rows_h = (nrows > 0) ? ((float)nrows * row_h + (float)(nrows - 1) * row_gap) : 0.0f;
  lay->panel_h = header_h + pad_top + rows_h + pad_bot + footer_h;
  lay->panel_y = (wh - lay->panel_h) * 0.5f;
  if (lay->panel_y < 80.0f) lay->panel_y = 80.0f;
  for (i = 0; i < nrows; i++) {
    lay->row_y[i] = lay->panel_y + header_h + pad_top + (float)i * (row_h + row_gap);
  }
  lay->close_w = 180.0f;
  lay->close_h = 38.0f;
  lay->close_x = lay->panel_x + (lay->panel_w - lay->close_w) * 0.5f;
  lay->close_y = lay->panel_y + lay->panel_h - footer_h + (footer_h - lay->close_h) * 0.5f;
}

static inline int morale_rect_contains(float rx, float ry, float rw, float rh, float px, float py) {
  return px >= rx && px <= rx + rw && py >= ry && py <= ry + rh;
}

static inline int morale_popup_hit_test(const morale_popup_layout *lay, float px, float py) {
  int i;
  if (!lay) return MORALE_HIT_CLOSE;
  if (!morale_rect_contains(lay->panel_x, lay->panel_y, lay->panel_w, lay->panel_h, px, py)) {
    return MORALE_HIT_CLOSE;
  }
  if (morale_rect_contains(lay->close_x, lay->close_y, lay->close_w, lay->close_h, px, py)) {
    return MORALE_HIT_CLOSE;
  }
  for (i = 0; i < lay->nrows; i++) {
    if (morale_rect_contains(lay->row_x, lay->row_y[i], lay->row_w, lay->row_h, px, py)) {
      return i;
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
