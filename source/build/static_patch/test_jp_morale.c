// Host self-test for the pure morale math and GL-only opcode dispatch (src/jp_morale_logic.h).
//
// Build (any host C compiler):
//   cc -I build/static_patch/src build/static_patch/test_jp_morale.c -o test_jp_morale && ./test_jp_morale
// Exits non-zero on the first failed check so CI / scripts can gate on it.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "jp_morale_logic.h"
#include "morale_mst_data.h"

static int g_fail;

static void check_int(const char *what, int got, int want) {
  if (got != want) {
    printf("FAIL %-40s got=%d want=%d\n", what, got, want);
    g_fail++;
  }
}

static void check_float(const char *what, float got, float want) {
  float diff = got - want;
  if (diff < 0.0f) diff = -diff;
  if (diff > 0.01f) {
    printf("FAIL %-40s got=%.4f want=%.4f\n", what, (double)got, (double)want);
    g_fail++;
  }
}

int main(void) {
  int op, active = 0, passive = 0;

  // ---- clamp / percent -----------------------------------------------------------------------------------
  check_int("clampi low", morale_clampi(-5, 0, 100), 0);
  check_int("clampi high", morale_clampi(150, 0, 100), 100);
  check_int("clampi in", morale_clampi(42, 0, 100), 42);

  check_int("pct 10000/20000", morale_pct(10000, 20000), 100);
  check_int("pct 20000/20000", morale_pct(20000, 20000), 200);
  check_int("pct clamp high", morale_pct(30000, 20000), 200);
  check_int("pct clamp low", morale_pct(-5, 20000), 0);
  check_int("pct max<=0", morale_pct(1000, 0), 0);

  // ---- calcProcessTypeScaleMultiplier (verified GL 0x239a7d4) --------------------------------------------
  // player at 100%: no deviation
  check_int("scale 100% mode0", morale_scale(10000, 20000, 1, 1, 100, 0), 0);
  // player at 150%: +50
  check_int("scale 150% mode0", morale_scale(15000, 20000, 1, 1, 100, 0), 50);
  // player at 50%: |50-100| = 50
  check_int("scale 50% mode0", morale_scale(5000, 20000, 1, 1, 100, 0), 50);
  // enemy view at 150% player morale -> enemy pct 50 -> 50
  check_int("scale enemy 150% mode0", morale_scale(15000, 20000, 0, 1, 100, 0), 50);
  // mode 1 = p-100 (only a bonus above 100%)
  check_int("scale 150% mode1", morale_scale(15000, 20000, 1, 1, 100, 1), 50);
  check_int("scale 50% mode1", morale_scale(5000, 20000, 1, 1, 100, 1), 0);
  // mode 2 = 100-p (only a penalty below 100%)
  check_int("scale 50% mode2", morale_scale(5000, 20000, 1, 1, 100, 2), 50);
  check_int("scale 150% mode2", morale_scale(15000, 20000, 1, 1, 100, 2), 0);
  // cap then divisor
  check_int("scale cap", morale_scale(20000, 20000, 1, 1, 50, 0), 50);
  check_int("scale cap+div", morale_scale(20000, 20000, 1, 2, 50, 0), 25);
  check_int("scale div0", morale_scale(20000, 20000, 1, 0, 50, 0), 0);

  // ---- parameter boundaries (must never yield a negative / nonsensical bonus) ------------------------------
  // max<=0: no gauge -> 0 scaling for both the player and the (200 - pct) enemy view
  check_int("scale max<=0 player", morale_scale(10000, 0, 1, 1, 100, 0), 0);
  check_int("scale max<=0 enemy", morale_scale(10000, 0, 0, 1, 100, 0), 0);
  check_int("scale max<0 player", morale_scale(10000, -20000, 1, 1, 100, 0), 0);
  // cap<0 clamps the deviation to 0 instead of a negative bonus
  check_int("scale cap<0 mode0", morale_scale(15000, 20000, 1, 1, -5, 0), 0);
  check_int("scale cap<0 mode1", morale_scale(15000, 20000, 1, 1, -5, 1), 0);
  // is_player=0 against a degenerate/negative accumulator: negative delta is clamped to 0
  check_int("scale enemy neg delta mode1", morale_scale(20000, 20000, 0, 1, 100, 1), 0);
  check_int("scale enemy neg delta mode2", morale_scale(0, 20000, 0, 1, 100, 2), 0);
  check_int("scale enemy negative val", morale_scale(-5000, 20000, 0, 1, 100, 1), 100);

  // ---- active opcode set: exactly the 25 GL-only active opcodes (op 140 is JP-native!) -------------------
  for (op = 0; op <= 30000; op++)
    if (morale_is_gl_active_op(op)) active++;
  check_int("active GL opcode count", active, 25);

  passive = 0;
  for (op = 0; op <= 30000; op++)
    if (morale_is_gl_passive_op(op)) passive++;
  check_int("passive GL opcode count", passive, 6);
  check_int("combined GL opcode count", active + passive, 31);

  // JP-shared / standard opcodes (including op 140!) must NOT be classified GL-only
  check_int("140 is JP-native (Phase 0 fix)", morale_is_gl_op(140), 0);
  check_int("140 -> fallthrough", morale_op_action(140), MORALE_ACT_FALLTHROUGH);
  check_int("1004 is JP-shared", morale_is_gl_op(1004), 0);
  check_int("1008 is JP-shared", morale_is_gl_op(1008), 0);
  check_int("1009 is JP-shared", morale_is_gl_op(1009), 0);
  check_int("1010 is JP-shared", morale_is_gl_op(1010), 0);
  check_int("opcode 1 standard", morale_is_gl_op(1), 0);
  check_int("opcode 130 standard", morale_is_gl_op(130), 0);
  check_int("opcode 157 standard", morale_is_gl_op(157), 0);
  check_int("opcode 1001 standard", morale_is_gl_op(1001), 0);

  // ---- procCommand dispatch table ------------------------------------------------------------------------
  check_int("standard -> fallthrough", morale_op_action(130), MORALE_ACT_FALLTHROUGH);
  check_int("1004 -> fallthrough", morale_op_action(1004), MORALE_ACT_FALLTHROUGH);
  check_int("1015 -> delta", morale_op_action(1015), MORALE_ACT_DELTA);
  check_int("1014 -> use count", morale_op_action(1014), MORALE_ACT_USE_COUNT);
  check_int("1016 -> damage", morale_op_action(1016), MORALE_ACT_DAMAGE);
  check_int("1024 -> damage", morale_op_action(1024), MORALE_ACT_DAMAGE);
  check_int("1018 -> barrier", morale_op_action(1018), MORALE_ACT_BARRIER);
  check_int("1003 -> lb charge", morale_op_action(1003), MORALE_ACT_LB_CHARGE);
  check_int("1017 -> elem absorb", morale_op_action(1017), MORALE_ACT_ELEM_ABSORB);
  check_int("1019 -> heal reduce", morale_op_action(1019), MORALE_ACT_HEAL_REDUCE);
  check_int("1021 -> turn mod", morale_op_action(1021), MORALE_ACT_TURN_MOD);
  check_int("1027 -> cond unlock", morale_op_action(1027), MORALE_ACT_COND_UNLOCK);
  check_int("1022 -> resonance A", morale_op_action(1022), MORALE_ACT_RESONANCE_A);
  check_int("1023 -> resonance B", morale_op_action(1023), MORALE_ACT_RESONANCE_B);
  check_int("1028 -> tier buff", morale_op_action(1028), MORALE_ACT_TIER_BUFF);
  check_int("1029 -> tier buff", morale_op_action(1029), MORALE_ACT_TIER_BUFF);
  check_int("1030 -> tier buff", morale_op_action(1030), MORALE_ACT_TIER_BUFF);
  check_int("1002 -> consume", morale_op_action(1002), MORALE_ACT_CONSUME);

  // every GL-only active opcode must map to a non-fallthrough action
  for (op = 0; op <= 30000; op++) {
    if (morale_is_gl_active_op(op) && morale_op_action(op) == MORALE_ACT_FALLTHROUGH) {
      printf("FAIL active opcode %d fell through\n", op);
      g_fail++;
    }
  }

  // ---- damage delegation opcode (JP process 1 physical / 15 magic / 40 hybrid) ---------------------------
  // 1016 selects on the damage-type param: 1=Physical -> 1, 2=Magic -> 15, 3=Hybrid -> 40.
  check_int("1016 physical -> jp 1", morale_damage_opcode(1016, 1), 1);
  check_int("1016 magic -> jp 15", morale_damage_opcode(1016, 2), 15);
  check_int("1016 hybrid -> jp 40", morale_damage_opcode(1016, 3), 40);
  check_int("1016 unknown -> jp 1", morale_damage_opcode(1016, 0), 1);
  // 1024 (evocation) is always MAG/SPR based -> magic, regardless of the parsed type.
  check_int("1024 evocation -> jp 15", morale_damage_opcode(1024, 0), 15);
  check_int("1024 evocation type1 -> jp 15", morale_damage_opcode(1024, 1), 15);
  check_int("1024 evocation type3 -> jp 15", morale_damage_opcode(1024, 3), 15);

  // ---- CSV field parsing & morale-scaled power/barrier/LB helpers ----------------------------------------
  {
    const char *p1016 = "10000,2,3,200,2,100,1";
    const char *p1024 = "20000,0,100:0,800:0,5,100,1";
    const char *p1018 = "8000,500,5,100,1,5,1";
    const char *p1003 = "0,100";
    int v = -1;
    check_int("csv 1016 f0 ok", morale_csv_int(p1016, strlen(p1016), 0, &v), 1);
    check_int("csv 1016 f0 val", v, 10000);
    check_int("csv 1016 f1 dtype", morale_csv_int(p1016, strlen(p1016), 1, &v) ? v : -1, 2);
    check_int("csv 1016 f3 step", morale_csv_int(p1016, strlen(p1016), 3, &v) ? v : -1, 200);
    check_int("csv 1016 f4 div", morale_csv_int(p1016, strlen(p1016), 4, &v) ? v : -1, 2);
    check_int("csv 1016 f5 cap", morale_csv_int(p1016, strlen(p1016), 5, &v) ? v : -1, 100);
    check_int("csv 1016 f6 mode", morale_csv_int(p1016, strlen(p1016), 6, &v) ? v : -1, 1);
    check_int("csv 1016 f7 oob", morale_csv_int(p1016, strlen(p1016), 7, &v), 0);

    // 1024 has "100:0" and "800:0" tokens; field 3 must yield 800, field 4 -> 5, field 5 -> 100, field 6 -> 1
    check_int("csv 1024 f0 base", morale_csv_int(p1024, strlen(p1024), 0, &v) ? v : -1, 20000);
    check_int("csv 1024 f3 step", morale_csv_int(p1024, strlen(p1024), 3, &v) ? v : -1, 800);
    check_int("csv 1024 f4 div", morale_csv_int(p1024, strlen(p1024), 4, &v) ? v : -1, 5);
    check_int("csv 1024 f5 cap", morale_csv_int(p1024, strlen(p1024), 5, &v) ? v : -1, 100);
    check_int("csv 1024 f6 mode", morale_csv_int(p1024, strlen(p1024), 6, &v) ? v : -1, 1);

    // 1018 barrier: base 8000, step 500, div 5, cap 100, mode 1, turns 5
    check_int("csv 1018 f0 base", morale_csv_int(p1018, strlen(p1018), 0, &v) ? v : -1, 8000);
    check_int("csv 1018 f5 turns", morale_csv_int(p1018, strlen(p1018), 5, &v) ? v : -1, 5);

    // 1003 LB%: "0,100" -> 99999; "0,20" -> 800; "0,50" -> 2000
    check_int("csv 1003 f1 pct", morale_csv_int(p1003, strlen(p1003), 1, &v) ? v : -1, 100);
    check_int("lb fill 100%", morale_lb_fill_value(0, 100), 99999);
    check_int("lb fill 50%", morale_lb_fill_value(0, 50), 2000);
    check_int("lb fill 20%", morale_lb_fill_value(0, 20), 800);
    check_int("lb fill fallback", morale_lb_fill_value(0, 0), 1000);

    // Scaled values: Merciless Waterfall (10000 + 200 * scale(div=2,cap=100,mode=1))
    check_int("1016 power @100%", morale_scaled_value(10000, 200, 10000, 20000, 1, 2, 100, 1, 100, 999999), 10000);
    check_int("1016 power @150%", morale_scaled_value(10000, 200, 15000, 20000, 1, 2, 100, 1, 100, 999999), 15000);
    check_int("1016 power @200%", morale_scaled_value(10000, 200, 20000, 20000, 1, 2, 100, 1, 100, 999999), 20000);
    check_int("1018 barrier @150%", morale_scaled_value(8000, 500, 15000, 20000, 1, 5, 100, 1, 100, 999999), 13000);

    // Elena (401008407) hybrid 1016: 915267 ("7500,3,0,2700,5,100,1") and 915278 ("15000,3,0,3000,5,100,1")
    {
      const char *p_elena = "7500,3,0,2700,5,100,1";
      int base = 0, dtype = 0, step = 0, div = 0, cap = 0, mode = 0;
      check_int("elena f0 base", morale_csv_int(p_elena, strlen(p_elena), 0, &base) ? base : -1, 7500);
      check_int("elena f1 dtype", morale_csv_int(p_elena, strlen(p_elena), 1, &dtype) ? dtype : -1, 3);
      check_int("elena f3 step", morale_csv_int(p_elena, strlen(p_elena), 3, &step) ? step : -1, 2700);
      check_int("elena f4 div", morale_csv_int(p_elena, strlen(p_elena), 4, &div) ? div : -1, 5);
      check_int("elena f5 cap", morale_csv_int(p_elena, strlen(p_elena), 5, &cap) ? cap : -1, 100);
      check_int("elena f6 mode", morale_csv_int(p_elena, strlen(p_elena), 6, &mode) ? mode : -1, 1);
      check_int("elena op -> jp 40", morale_damage_opcode(1016, dtype), 40);
      check_int("elena power @100%", morale_scaled_value(base, step, 10000, 20000, 1, div, cap, mode, 100, 999999),
                7500);
      check_int("elena power @150%", morale_scaled_value(base, step, 15000, 20000, 1, div, cap, mode, 100, 999999),
                34500);
      check_int("elena power @200%", morale_scaled_value(base, step, 20000, 20000, 1, div, cap, mode, 100, 999999),
                61500);
    }
  }

  // ---- GL 9.0.0 MoraleBarUIObj geometry & yellow preview bar ---------------------------------------------
  {
    morale_bar_geom g;
    check_float("offsetY wh=960", morale_bar_offset_y(960), 61.0f);
    check_float("offsetY wh=1024", morale_bar_offset_y(1024), 99.0f);
    check_float("offsetY wh=1136", morale_bar_offset_y(1136), 107.0f);
    check_float("y_gl wh=1136 td=-6", morale_bar_y_gl(1136, 107.0f, -6.0f), 1035.0f);
    check_float("y_gl wh=1136 td=23", morale_bar_y_gl(1136, 107.0f, 23.0f), 1006.0f);

    // Neutral 100%/100%, no pending delta
    morale_bar_compute(10000, 10000, 20000, 1136, &g);
    check_float("neutral enemy_ratio", g.enemy_ratio, 0.5f);
    check_float("neutral divider_x", g.divider_x, 319.5f);
    check_int("neutral yellow_vis", g.yellow_visible, 0);
    check_int("neutral player_pct", g.player_pct, 100);
    check_int("neutral enemy_pct", g.enemy_pct, 100);

    // Player gaining morale (cur 145% -> pending 165%): yellow spans [pendX, curX] with positive scaleX
    morale_bar_compute(14500, 16500, 20000, 1136, &g);
    check_float("gain enemy_ratio", g.enemy_ratio, 0.275f);
    check_float("gain divider_x", g.divider_x, 32.0f + 575.0f * 0.275f);
    check_float("gain yellow_x", g.yellow_x, 32.0f + 575.0f * 0.175f);
    check_float("gain yellow_scale_x", g.yellow_scale_x, 0.10f);
    check_int("gain yellow_vis", g.yellow_visible, 1);
    check_int("gain player_pct", g.player_pct, 145);
    check_int("gain enemy_pct", g.enemy_pct, 55);

    // Player losing morale (cur 60% -> pending 40%): yellow spans [curX, pendX] with positive scaleX
    morale_bar_compute(6000, 4000, 20000, 1024, &g);
    check_float("loss offset_y", g.offset_y, 99.0f);
    check_float("loss enemy_ratio", g.enemy_ratio, 0.70f);
    check_float("loss divider_x", g.divider_x, 32.0f + 575.0f * 0.70f);
    check_float("loss yellow_x", g.yellow_x, 32.0f + 575.0f * 0.70f);
    check_float("loss yellow_scale_x", g.yellow_scale_x, 0.10f);
    check_int("loss yellow_vis", g.yellow_visible, 1);
    check_int("loss player_pct", g.player_pct, 60);
    check_int("loss enemy_pct", g.enemy_pct, 140);

    // Clamped extremes & max<=0 guard
    morale_bar_compute(25000, 30000, 20000, 960, &g);
    check_float("clamp hi enemy_ratio", g.enemy_ratio, 0.0f);
    check_int("clamp hi yellow_vis", g.yellow_visible, 0);
    check_int("clamp hi player_pct", g.player_pct, 200);
    check_int("clamp hi enemy_pct", g.enemy_pct, 0);

    morale_bar_compute(10000, 12000, 0, 960, &g);
    check_float("max0 enemy_ratio", g.enemy_ratio, 0.5f);
    check_int("max0 yellow_vis", g.yellow_visible, 0);

    // 1015 pending-only turn lifecycle: mid-turn yellow bar visible + labels stay at cur (GL updateMoraleLabel),
    // then init_turn finalizes cur=pending (yellow bar hides, divider & labels move).
    {
      int cur = 10000, pending = 10000;
      pending = morale_clampi(pending + 2000, 0, 20000);
      morale_bar_compute(cur, pending, 20000, 1136, &g);
      check_int("1015 mid-turn yellow_vis", g.yellow_visible, 1);
      check_float("1015 mid-turn yellow_scale", g.yellow_scale_x, 0.10f);
      check_float("1015 mid-turn yellow_x", g.yellow_x, 32.0f + 575.0f * 0.40f);
      check_int("1015 mid-turn player_pct", g.player_pct, 100);
      check_int("1015 mid-turn enemy_pct", g.enemy_pct, 100);
      // Second 1015 in the same turn accumulates into pending
      pending = morale_clampi(pending + 1000, 0, 20000);
      morale_bar_compute(cur, pending, 20000, 1136, &g);
      check_int("1015 accum yellow_vis", g.yellow_visible, 1);
      check_float("1015 accum yellow_scale", g.yellow_scale_x, 0.15f);
      // Turn transition (BattleParty::initTurn) finalizes cur = pending
      cur = pending;
      morale_bar_compute(cur, pending, 20000, 1136, &g);
      check_int("init_turn yellow_vis", g.yellow_visible, 0);
      check_float("init_turn enemy_ratio", g.enemy_ratio, 0.35f);
      check_int("init_turn player_pct", g.player_pct, 130);
      check_int("init_turn enemy_pct", g.enemy_pct, 70);
    }
  }

  // ---- getCoefficientUp double-scaling suppression during delegation -------------------------------------
  check_int("coeff_bonus normal @150%", morale_coeff_bonus(1, 0, 15000, 20000, 1), 50);
  check_int("coeff_bonus normal @200%", morale_coeff_bonus(1, 0, 20000, 20000, 1), 100);
  check_int("coeff_bonus normal @50%", morale_coeff_bonus(1, 0, 5000, 20000, 1), 0);
  check_int("coeff_bonus enemy @50%", morale_coeff_bonus(1, 0, 5000, 20000, 0), 50);
  check_int("coeff_bonus inactive", morale_coeff_bonus(0, 0, 15000, 20000, 1), 0);
  check_int("coeff_bonus delegating=1", morale_coeff_bonus(1, 1, 15000, 20000, 1), 0);
  check_int("coeff_bonus delegating=2", morale_coeff_bonus(1, 2, 20000, 20000, 1), 0);

  // ---- passive dispatch table ----------------------------------------------------------------------------
  check_int("passive standard -> fallthrough", morale_passive_action(50), MORALE_PASS_FALLTHROUGH);
  check_int("10002 -> ally auto", morale_passive_action(10002), MORALE_PASS_ALLY_AUTO);
  check_int("10003 -> TDH", morale_passive_action(10003), MORALE_PASS_TDH);
  check_int("10004 -> attr", morale_passive_action(10004), MORALE_PASS_ATTR);
  check_int("10006 -> hp buff", morale_passive_action(10006), MORALE_PASS_HP_BUFF);
  check_int("10007 -> morale unlock", morale_passive_action(10007), MORALE_PASS_MORALE_UNLOCK);
  check_int("20001 -> leader", morale_passive_action(20001), MORALE_PASS_LEADER);

  // ---- Phase 0: op 1015 player vs enemy sign inversion + conditional params ------------------------------
  {
    // Player caster +600 base -> pending increases
    check_int("1015 player +600", morale_apply_delta(10000, 20000, 1, 600, 0, 0), 10600);
    // Player caster Dance of Revival (0, +200, 6 matching allies) -> +1200
    check_int("1015 player 0+200*6", morale_apply_delta(10000, 20000, 1, 0, 200, 6), 11200);
    // Enemy boss Osta's willpower (+500, +100, 3 matching roles) -> enemy gains 800 => player pending -800!
    check_int("1015 enemy +500+100*3", morale_apply_delta(10000, 20000, 0, 500, 100, 3), 9200);
    // Enemy boss Allies' willpower (-250, -50, 2 matching roles) -> -(-350) => player pending +350!
    check_int("1015 enemy neg -250-50*2", morale_apply_delta(10000, 20000, 0, -250, -50, 2), 10350);
    // Clamping at 0 and max
    check_int("1015 enemy clamp 0", morale_apply_delta(300, 20000, 0, 500, 0, 0), 0);
    check_int("1015 player clamp max", morale_apply_delta(19800, 20000, 1, 600, 0, 0), 20000);

    // Bracketed Python list "[2, 4, 7]" vs normalized "2&4&7" must NOT shift CSV indices!
    {
      const char *raw_py = "500,100,[2, 4, 7],0,0,1,0";
      const char *norm_s = "500,100,2&4&7,0,0,1,0";
      const char *f2 = NULL;
      size_t l2 = 0;
      int p0 = 0, p1 = 0, p5 = -1, p6 = -1;
      check_int("1015 py csv_count", morale_csv_count(raw_py, strlen(raw_py)), 7);
      check_int("1015 py p0", morale_csv_int(raw_py, strlen(raw_py), 0, &p0) ? p0 : -1, 500);
      check_int("1015 py p1", morale_csv_int(raw_py, strlen(raw_py), 1, &p1) ? p1 : -1, 100);
      check_int("1015 py p5 scope", morale_csv_int(raw_py, strlen(raw_py), 5, &p5) ? p5 : -1, 1);
      check_int("1015 py p6 logic", morale_csv_int(raw_py, strlen(raw_py), 6, &p6) ? p6 : -1, 0);
      check_int("1015 py f2 ok", morale_csv_field(raw_py, strlen(raw_py), 2, &f2, &l2), 1);
      check_int("1015 py f2 has 4", morale_amp_contains(f2, l2, 4), 1);
      check_int("1015 py f2 has 7", morale_amp_contains(f2, l2, 7), 1);
      check_int("1015 py f2 no 3", morale_amp_contains(f2, l2, 3), 0);

      check_int("1015 norm csv_count", morale_csv_count(norm_s, strlen(norm_s)), 7);
      check_int("1015 norm f2 ok", morale_csv_field(norm_s, strlen(norm_s), 2, &f2, &l2), 1);
      check_int("1015 norm f2 count", morale_amp_count(f2, l2), 3);
      check_int("1015 norm f2 has 2", morale_amp_contains(f2, l2, 2), 1);
    }
  }

  // ---- Phase 3: F_MORALE_MISSION_MST lookup, JP 7100 guard, EX bonus, Morale Actions ---------------------
  {
    const morale_mission_entry *m;
    const morale_action_skill *sk;
    size_t i;

    // Verify table strictly sorted
    for (i = 1; i < sizeof(kMoraleMissions) / sizeof(kMoraleMissions[0]); i++) {
      if (kMoraleMissions[i - 1].mission_id >= kMoraleMissions[i].mission_id) {
        printf("FAIL kMoraleMissions unsorted at idx=%zu\n", i);
        g_fail++;
      }
    }
    check_int("mission table count", (int)(sizeof(kMoraleMissions) / sizeof(kMoraleMissions[0])), 190);

    // Remapped CoW S1 Morgana (71000101..05 -> 98000018..22)
    m = morale_mission_lookup(98000018, 9530);
    check_int("morgana T1 found", m != NULL, 1);
    check_int("morgana T1 max=4000", m ? (int)m->max_morale : 0, 4000);
    check_int("morgana T1 ko=100", m ? (int)m->ko_delta : 0, 100);
    check_int("morgana T1 EX0", morale_calc_before_battle_bonus(m, 0), 0);
    check_int("morgana T1 EX18", morale_calc_before_battle_bonus(m, 18), 700);

    m = morale_mission_lookup(98000022, 9530);
    check_int("morgana T5 found", m != NULL, 1);
    check_int("morgana T5 max=20000", m ? (int)m->max_morale : 0, 20000);
    check_int("morgana T5 init_off=-9000", m ? (int)m->init_offset : 0, -9000);
    check_int("morgana T5 EX0=-9000", morale_calc_before_battle_bonus(m, 0), -9000);
    check_int("morgana T5 EX18=+1500", morale_calc_before_battle_bonus(m, 18), 1500);

    // JP Chronicle Battle 7100 regression guard: raw 71000101 with area_id=7100 MUST return NULL!
    check_int("JP 7100 guard blocks 71000101", morale_mission_lookup(71000101, 7100) == NULL, 1);
    // Raw 71000101 with CoW area 9530 (or area 0) still resolves cleanly
    m = morale_mission_lookup(71000101, 9530);
    check_int("CoW 71000101 area 9530 ok", m != NULL && m->max_morale == 4000, 1);
    // Fallback for any 980000xx in remapped Morgana area 9530
    m = morale_mission_lookup(98000099, 9530);
    check_int("CoW area 9530 fallback ok", m != NULL && m->max_morale > 0, 1);

    // CoW S35 Evil Deity (95290105): max_morale=60000, ko=1000, 5 Will, 4 Despair
    m = morale_mission_lookup(95290105, 9529);
    check_int("95290105 found", m != NULL, 1);
    check_int("95290105 max=60000", m ? (int)m->max_morale : 0, 60000);
    check_int("95290105 ko=1000", m ? (int)m->ko_delta : 0, 1000);
    check_int("95290105 will_cnt=5", m ? (int)m->will_cnt : 0, 5);
    check_int("95290105 despair_cnt=4", m ? (int)m->despair_cnt : 0, 4);

    // Area 963 (Chamber of the Vengeful) & Area 9942 & Non-CoW
    m = morale_mission_lookup(9630601, 963);
    check_int("9630601 max=20000", m ? (int)m->max_morale : 0, 20000);
    m = morale_mission_lookup(99420102, 9942);
    check_int("99420102 max=30000", m ? (int)m->max_morale : 0, 30000);
    check_int("non-CoW 1010101 -> NULL", morale_mission_lookup(1010101, 101) == NULL, 1);

    // Morale Action skill step lookup (Enemy Despair 915968 has 3 steps: 59@140@10; 916116 has op 1019)
    sk = morale_action_skill_lookup(915968);
    check_int("despair 915968 found", sk != NULL && sk->is_despair == 1, 1);
    check_int("despair 915968 3 steps", sk ? (int)sk->step_cnt : 0, 3);
    check_int("despair 915968 step1 op 140", sk ? (int)kMoraleSkillSteps[sk->step_off + 1].op : 0, 140);

    sk = morale_action_skill_lookup(916116);
    check_int("despair 916116 op 1019", sk ? (int)kMoraleSkillSteps[sk->step_off].op : 0, 1019);

    // Single tug-of-war readiness: max=20000, cur=6000 -> enemy_morale=14000
    check_int("despair 14000 ready @cur=6000", morale_despair_ready(6000, 20000, 14000, 0), 1);
    check_int("despair 14000 on cd", morale_despair_ready(6000, 20000, 14000, 1), 0);
    check_int("despair 19000 not ready @cur=6000", morale_despair_ready(6000, 20000, 19000, 0), 0);
    check_int("will 17000 ready @cur=17000", morale_will_ready(17000, 20000, 17000, 0), 1);
    check_int("will 17000 not ready @cur=16999", morale_will_ready(16999, 20000, 17000, 0), 0);
  }

  // ---- Phase 3: op 1017 (element absorb) -----------------------------------------------------------------
  {
    const char *fire = "1,0,0,0,0,0,0,0,1,1";
    const char *tri = "1,0,1,0,0,0,1,0,3,1";
    const char *bad_cucumber = "1,500";
    uint8_t mask = 0;
    int turns = 0;
    check_int("1017 fire ok", morale_parse_1017(fire, strlen(fire), &mask, &turns), 1);
    check_int("1017 fire mask=0x01", (int)mask, 0x01);
    check_int("1017 fire turns=1", turns, 1);

    check_int("1017 tri ok", morale_parse_1017(tri, strlen(tri), &mask, &turns), 1);
    check_int("1017 tri mask=0x45", (int)mask, 0x45);  // bits 0 (Fire), 2 (Ltg), 6 (Light)
    check_int("1017 tri turns=3", turns, 3);

    // Malformed 2-param Fresh Cucumber 901592 MUST be rejected cleanly
    check_int("1017 malformed rejected", morale_parse_1017(bad_cucumber, strlen(bad_cucumber), &mask, &turns), 0);
  }

  // ---- Phase 3: op 1019 (healing reduction) --------------------------------------------------------------
  {
    const char *scar = "90,0,3,1";
    const char *disp50 = "50,1,2,1";
    int pct = 0, disp = -1, turns = 0, stack = 0;
    check_int("1019 scar ok", morale_parse_1019(scar, strlen(scar), &pct, &disp, &turns, &stack), 1);
    check_int("1019 scar pct=90", pct, 90);
    check_int("1019 scar undispellable", disp, 0);
    check_int("1019 scar turns=3", turns, 3);
    check_int("1019 heal 10000 @90%->1000", (int)morale_apply_heal_reduce(10000, 90), 1000);

    check_int("1019 disp50 ok", morale_parse_1019(disp50, strlen(disp50), &pct, &disp, &turns, &stack), 1);
    check_int("1019 disp50 dispellable", disp, 1);
    check_int("1019 heal 5000 @50%->2500", (int)morale_apply_heal_reduce(5000, 50), 2500);
    check_int("1019 heal 5000 @100%->0", (int)morale_apply_heal_reduce(5000, 100), 0);
    check_int("1019 bad <4 params", morale_parse_1019("50,0", 4, &pct, &disp, &turns, &stack), 0);
  }

  // ---- Phase 3: op 1021 (buff / cooldown turn mod) -------------------------------------------------------
  {
    const char *dec_buff = "1,3,1,1&2&3&4,0,0,0,0";
    const char *inc_scale = "0,2,1,[5, 6, 5009],1,25,100,1";
    int dir = -1, turns = -1, kind = -1;
    const char *f3 = NULL;
    size_t l3 = 0;
    check_int("1021 dec_buff ok", morale_parse_1021(dec_buff, strlen(dec_buff), 10000, 20000, 1, &dir, &turns, &kind), 1);
    check_int("1021 dec_buff dir=1", dir, 1);
    check_int("1021 dec_buff turns=3", turns, 3);
    check_int("1021 dec_buff kind=1", kind, 1);

    // At 150% player morale: scale(div=25, cap=100, mode=1) = 50/25 = 2 -> turns = 2 + 2*1 = 4
    check_int("1021 scaled ok", morale_parse_1021(inc_scale, strlen(inc_scale), 15000, 20000, 1, &dir, &turns, &kind), 1);
    check_int("1021 scaled dir=0", dir, 0);
    check_int("1021 scaled turns=4", turns, 4);
    check_int("1021 py list f3", morale_csv_field(inc_scale, strlen(inc_scale), 3, &f3, &l3), 1);
    check_int("1021 py list has 5009", morale_amp_contains(f3, l3, 5009), 1);
  }

  // ---- Phase 3: op 1027 (conditional skill unlock -> setBuff(203, ...)) ----------------------------------
  {
    const char *p1027 = "2&2,918284&918285,3,1,0,0,0,401014807&401014907,0,1,918589";
    const char *f0 = NULL, *f1 = NULL, *f7 = NULL;
    size_t l0 = 0, l1 = 0, l7 = 0;
    int cmd0 = 0, sid1 = 0;
    char buf[48];
    check_int("1027 csv_count=11", morale_csv_count(p1027, strlen(p1027)), 11);
    check_int("1027 f0 ok", morale_csv_field(p1027, strlen(p1027), 0, &f0, &l0), 1);
    check_int("1027 f1 ok", morale_csv_field(p1027, strlen(p1027), 1, &f1, &l1), 1);
    check_int("1027 f7 ok", morale_csv_field(p1027, strlen(p1027), 7, &f7, &l7), 1);
    check_int("1027 pair count=2", morale_amp_count(f1, l1), 2);
    check_int("1027 cmd0=2", morale_amp_int(f0, l0, 0, &cmd0) ? cmd0 : -1, 2);
    check_int("1027 sid1=918285", morale_amp_int(f1, l1, 1, &sid1) ? sid1 : -1, 918285);
    check_int("1027 unit filter hit", morale_amp_contains(f7, l7, 401014807), 1);
    check_int("1027 format ok", morale_format_1027_unlock(buf, sizeof buf, 1, 2, 918285, 3), 1);
    check_int("1027 format str", strcmp(buf, "1,2,918285,3") == 0, 1);
  }

  // ---- Phase 3: passive 10007 (morale % threshold unlock) ------------------------------------------------
  {
    // School of the Phoenix: 915165,50,0,1 (mode=0: <= 50%)
    check_int("10007 <=50% @40%", morale_check_10007(4000, 20000, 1, 50, 0), 1);
    check_int("10007 <=50% @50%", morale_check_10007(5000, 20000, 1, 50, 0), 1);
    check_int("10007 <=50% @60%", morale_check_10007(6000, 20000, 1, 50, 0), 0);
    // School of the Dragon: 915167,150,1,1 (mode=1: >= 150%)
    check_int("10007 >=150% @140%", morale_check_10007(14000, 20000, 1, 150, 1), 0);
    check_int("10007 >=150% @150%", morale_check_10007(15000, 20000, 1, 150, 1), 1);
    check_int("10007 >=150% @200%", morale_check_10007(20000, 20000, 1, 150, 1), 1);
    // Enemy view (200 - player_pct): at player 40%, enemy is 160% >= 150%
    check_int("10007 enemy >=150% @p40%", morale_check_10007(4000, 20000, 0, 150, 1), 1);

    // Per-turn dedup guard: 1,000 consecutive checkPassiveBuff ticks within the same turn and
    // across 3 turns must trigger setBuff at most ONCE per turn per 10007 slot (fixes 60->0.7 FPS collapse).
    {
      int dummy_u1 = 1, dummy_u2 = 2;
      morale_pass_10007_slot slots[2];
      int turn, tick, set_buff_u1 = 0, set_buff_u2 = 0;

      slots[0].unit = &dummy_u1;
      slots[0].skill_id = 915167;
      slots[0].thresh_pct = 100;  // >= 100% (met on all 3 turns)
      slots[0].cmp_mode = 1;
      slots[0].applied_turn = -1;
      slots[0].checked_turn = -1;
      slots[0].checked_morale = -1;

      slots[1].unit = &dummy_u2;
      slots[1].skill_id = 915165;
      slots[1].thresh_pct = 150;  // >= 150% (met only on turns 2 and 3)
      slots[1].cmp_mode = 1;
      slots[1].applied_turn = -1;
      slots[1].checked_turn = -1;
      slots[1].checked_morale = -1;

      for (turn = 1; turn <= 3; turn++) {
        int morale_val = (turn == 1) ? 10000 : 16000;  // T1=100%, T2=160%, T3=160%
        int t_u1 = 0, t_u2 = 0;
        for (tick = 0; tick < 1000; tick++) {
          if (morale_pass_10007_try_trigger(&slots[0], turn, morale_val, 20000, 1)) {
            t_u1++;
            set_buff_u1++;
          }
          if (morale_pass_10007_try_trigger(&slots[1], turn, morale_val, 20000, 1)) {
            t_u2++;
            set_buff_u2++;
          }
        }
        check_int("10007 u1 once per turn", t_u1, 1);
        check_int("10007 u2 threshold gated", t_u2, (turn == 1) ? 0 : 1);
      }
      check_int("10007 u1 total across 3 turns", set_buff_u1, 3);
      check_int("10007 u2 total across 3 turns", set_buff_u2, 2);

      // Dead-unit settlement: an unchecked slot whose owner died mid-battle counts as settled
      // so the per-turn dirty cache (g_p10007_done_*) settles in O(1) instead of rescanning forever.
      {
        int dead_u = 3;
        morale_pass_10007_slot dead_slot;
        dead_slot.unit = &dead_u;
        dead_slot.skill_id = 915167;
        dead_slot.thresh_pct = 150;
        dead_slot.cmp_mode = 1;
        dead_slot.applied_turn = -1;
        dead_slot.checked_turn = -1;
        dead_slot.checked_morale = -1;
        check_int("10007 alive unchecked not settled", morale_pass_10007_slot_settled(&dead_slot, 4, 16000, 0), 0);
        check_int("10007 dead unchecked settled", morale_pass_10007_slot_settled(&dead_slot, 4, 16000, 1), 1);
      }
    }
  }

  // ---- CoW Fix #4: Passive stat bonus, popup layout/hit-test, Will gating, 40 KO descs, safe p9 ----------
  {
    // 1. F_MORALE_BONUS_RULE_MST passive stat bonus (+1% per +5% morale above 100%, up to +20%, player-only)
    check_int("passive bonus 0% player", morale_passive_stat_bonus(0, 20000, 1), 0);
    check_int("passive bonus 50% player", morale_passive_stat_bonus(5000, 20000, 1), 0);
    check_int("passive bonus 100% player", morale_passive_stat_bonus(10000, 20000, 1), 0);
    check_int("passive bonus 104% player", morale_passive_stat_bonus(10400, 20000, 1), 0);
    check_int("passive bonus 105% player", morale_passive_stat_bonus(10500, 20000, 1), 1);
    check_int("passive bonus 150% player", morale_passive_stat_bonus(15000, 20000, 1), 10);
    check_int("passive bonus 199% player", morale_passive_stat_bonus(19900, 20000, 1), 19);
    check_int("passive bonus 200% player", morale_passive_stat_bonus(20000, 20000, 1), 20);
    check_int("passive bonus enemy 0%->0", morale_passive_stat_bonus(0, 20000, 0), 0);
    check_int("passive bonus enemy 200%->0", morale_passive_stat_bonus(20000, 20000, 0), 0);
    check_int("passive bonus max=0->0", morale_passive_stat_bonus(20000, 0, 1), 0);

    // Apply passive stat bonus onto total stat using base stat (base=1000, total=3000, +20% -> 3200)
    check_int("apply passive +20%", (int)morale_apply_passive_stat_bonus(3000, 1000, 20), 3200);
    check_int("apply passive +10%", (int)morale_apply_passive_stat_bonus(3000, 850, 10), 3085);
    check_int("apply passive +0%", (int)morale_apply_passive_stat_bonus(3000, 1000, 0), 3000);
    check_int("apply passive total<=0", (int)morale_apply_passive_stat_bonus(0, 1000, 20), 0);

    // 2. Will ascending threshold sort + ready count + cooldown gating
    {
      int32_t th[5] = {18000, 5000, 15000, 2000, 8000};
      uint8_t cds[5] = {0, 2, 0, 0, 0};
      int order[8];
      int n = morale_will_sort_indices(th, 5, order);
      check_int("will sort count", n, 5);
      check_int("will sort[0]=idx3(2000)", order[0], 3);
      check_int("will sort[1]=idx1(5000)", order[1], 1);
      check_int("will sort[2]=idx4(8000)", order[2], 4);
      check_int("will sort[3]=idx2(15000)", order[3], 2);
      check_int("will sort[4]=idx0(18000)", order[4], 0);

      // At cur=10000 (100%): idx3(2000,cd=0) and idx4(8000,cd=0) are ready; idx1(5000,cd=2) is on cooldown -> 2 ready
      check_int("will ready @100% w/ cd", morale_will_ready_count(10000, 20000, th, cds, 5), 2);
      // Clear cooldown on idx1 -> 3 ready
      cds[1] = 0;
      check_int("will ready @100% no cd", morale_will_ready_count(10000, 20000, th, cds, 5), 3);
      // At cur=18000 (180%) -> all 5 ready
      check_int("will ready @180%", morale_will_ready_count(18000, 20000, th, cds, 5), 5);
      // At cur=1000 (10%) -> 0 ready
      check_int("will ready @10%", morale_will_ready_count(1000, 20000, th, cds, 5), 0);

      // Non-CoW default Will 5-skill set validity
      check_int("default wills count=5", MORALE_DEFAULT_WILL_COUNT, 5);
      for (int di = 0; di < MORALE_DEFAULT_WILL_COUNT; di++) {
        const morale_action_skill *dsk = morale_action_skill_lookup(kMoraleDefaultWills[di].skill_id);
        const morale_will_text *dwt = morale_will_text_lookup(kMoraleDefaultWills[di].skill_id);
        check_int("default will has steps", dsk != NULL && dsk->is_despair == 0 && dsk->step_cnt > 0, 1);
        check_int("default will has ko text", dwt != NULL && dwt->name_ko[0] != '\0' && dwt->desc_ko[0] != '\0', 1);
      }
    }

    // 3. Popup layout & row hit-testing (16:9 640x1136 and tall 640x1386)
    {
      morale_popup_layout lay;
      float bx = 0.0f, by = 0.0f, bw = 0.0f, bh = 0.0f;
      int r;

      morale_badge_rect(1136, &bx, &by, &bw, &bh);
      check_float("badge x", bx, 468.0f);
      check_float("badge y wh=1136", by, 153.0f);
      check_float("badge w", bw, 152.0f);
      check_float("badge h", bh, 28.0f);

      morale_popup_compute_layout(640, 1136, 5, &lay);
      check_int("popup nrows=5", lay.nrows, 5);
      check_float("popup panel_w", lay.panel_w, 580.0f);
      check_float("popup panel_x", lay.panel_x, 30.0f);
      // Outside panel (top/bottom/left/right) -> MORALE_HIT_CLOSE
      check_int("popup hit outside top", morale_popup_hit_test(&lay, 320.0f, lay.panel_y - 10.0f), MORALE_HIT_CLOSE);
      check_int("popup hit outside left", morale_popup_hit_test(&lay, lay.panel_x - 5.0f, lay.panel_y + 100.0f),
                MORALE_HIT_CLOSE);
      check_int("popup hit outside bot", morale_popup_hit_test(&lay, 320.0f, lay.panel_y + lay.panel_h + 10.0f),
                MORALE_HIT_CLOSE);
      // Header inside panel -> MORALE_HIT_PANEL_IDLE
      check_int("popup hit header idle", morale_popup_hit_test(&lay, 320.0f, lay.panel_y + 20.0f),
                MORALE_HIT_PANEL_IDLE);
      // Each row center -> exact row index 0..4
      for (r = 0; r < 5; r++) {
        check_int("popup hit row", morale_popup_hit_test(&lay, lay.row_x + 40.0f, lay.row_y[r] + lay.row_h * 0.5f), r);
      }
      // Close button center -> MORALE_HIT_CLOSE
      check_int("popup hit close btn",
                morale_popup_hit_test(&lay, lay.close_x + lay.close_w * 0.5f, lay.close_y + lay.close_h * 0.5f),
                MORALE_HIT_CLOSE);

      // Tall screen (640x1386) with 6 rows stays inside viewport
      morale_popup_compute_layout(640, 1386, 6, &lay);
      check_int("tall popup fits vertically", lay.panel_y >= 80.0f && lay.panel_y + lay.panel_h < 1386.0f, 1);
      check_int("tall popup row 5 hit",
                morale_popup_hit_test(&lay, lay.row_x + 10.0f, lay.row_y[5] + lay.row_h * 0.5f), 5);
    }

    // 4. All 40 Player Will skills have non-empty, accurate Korean names & descriptions (no placeholder text)
    {
      size_t i;
      int will_cnt = 0;
      check_int("kMoraleWillTexts count=40", (int)(sizeof(kMoraleWillTexts) / sizeof(kMoraleWillTexts[0])), 40);
      for (i = 1; i < sizeof(kMoraleWillTexts) / sizeof(kMoraleWillTexts[0]); i++) {
        if (kMoraleWillTexts[i - 1].skill_id >= kMoraleWillTexts[i].skill_id) {
          printf("FAIL kMoraleWillTexts unsorted at idx=%zu\n", i);
          g_fail++;
        }
      }
      for (i = 0; i < sizeof(kMoraleActionSkills) / sizeof(kMoraleActionSkills[0]); i++) {
        const morale_action_skill *sk = &kMoraleActionSkills[i];
        if (sk->is_despair == 0) {
          const morale_will_text *wt = morale_will_text_lookup(sk->skill_id);
          will_cnt++;
          if (!wt || !wt->name_ko || wt->name_ko[0] == '\0' || !wt->desc_ko || wt->desc_ko[0] == '\0') {
            printf("FAIL missing Korean Will metadata for skill_id=%d\n", sk->skill_id);
            g_fail++;
          } else if (strstr(wt->desc_ko, "\xEC\x83\x81\xEC\x84\xB8 \xEC\x84\xA4\xEB\xAA\x85 \xEC\xB0\xB8\xEC\xA1\xB0") !=
                     NULL) {
            printf("FAIL placeholder description left for skill_id=%d\n", sk->skill_id);
            g_fail++;
          }
        }
      }
      check_int("Player Will skills covered=40", will_cnt, 40);
    }

    // 5. Safe procCommand p9 hit-frame validation (D1 76538a56bd OOB SIGSEGV regression guard)
    check_int("p9 MORALE_SAFE_P9_STR valid", morale_validate_hit_frame_p9(MORALE_SAFE_P9_STR), 1);
    check_int("p9 empty valid", morale_validate_hit_frame_p9(""), 1);
    check_int("p9 multi-hit valid", morale_validate_hit_frame_p9("42:50:2:2-50:50:2:2"), 1);
    check_int("p9 legacy '0' REJECTED", morale_validate_hit_frame_p9("0"), 0);
    check_int("p9 3-field REJECTED", morale_validate_hit_frame_p9("0:100:0"), 0);
    check_int("p9 NULL REJECTED", morale_validate_hit_frame_p9(NULL), 0);
  }

  // ---- CoW Fix #3A & #3B: loopBattle Despair queue & 1000+ procCommand epilogue fallthrough --------------
  {
    int32_t d_th[3] = {11000, 14000, 19000};
    uint8_t d_cd[3] = {0, 0, 2};
    uint8_t used = 0;

    // 3A-1: morale_despair_pick_next picks FIRST unused ready slot one-by-one (enemy_m = 20000 - 4000 = 16000)
    int p0 = morale_despair_pick_next(4000, 20000, d_th, d_cd, used, 3);
    check_int("despair pick #1 = slot 0 (11000)", p0, 0);
    used |= (uint8_t)(1u << p0);
    int p1 = morale_despair_pick_next(4000, 20000, d_th, d_cd, used, 3);
    check_int("despair pick #2 = slot 1 (14000)", p1, 1);
    used |= (uint8_t)(1u << p1);
    // slot 2 has threshold 19000 > 16000 AND cd=2 -> no more ready
    check_int("despair pick #3 = -1 (done)", morale_despair_pick_next(4000, 20000, d_th, d_cd, used, 3), -1);
    // even at cur=0 (enemy_m=20000 >= 19000), cd=2 blocks slot 2; cd=0 unlocks it
    check_int("despair slot 2 blocked by cd=2", morale_despair_pick_next(0, 20000, d_th, d_cd, used, 3), -1);
    d_cd[2] = 0;
    check_int("despair slot 2 ready when cd=0", morale_despair_pick_next(0, 20000, d_th, d_cd, used, 3), 2);

    // 3A-2: morale_despair_can_tick gating (Enemy Turn==2, DamageList==0, Bishamon==0 + safety timeout)
    check_int("can_tick inactive -> -1", morale_despair_can_tick(0, 1, 0, 2, 0, 0, 0, 180), -1);
    check_int("can_tick not pending -> -1", morale_despair_can_tick(1, 0, 0, 2, 0, 0, 0, 180), -1);
    check_int("can_tick player turn(1) -> -1", morale_despair_can_tick(1, 1, 0, 1, 0, 0, 0, 180), -1);
    check_int("can_tick busy -> 0", morale_despair_can_tick(1, 1, 1, 2, 0, 0, 0, 180), 0);
    check_int("can_tick dmg>0 -> 0", morale_despair_can_tick(1, 1, 0, 2, 3, 0, 0, 180), 0);
    check_int("can_tick bish>0 waiting -> 0", morale_despair_can_tick(1, 1, 0, 2, 0, 2, 50, 180), 0);
    check_int("can_tick bish>0 timeout -> 1", morale_despair_can_tick(1, 1, 0, 2, 0, 2, 180, 180), 1);
    check_int("can_tick dmg>0 ignores timeout -> 0", morale_despair_can_tick(1, 1, 0, 2, 1, 2, 180, 180), 0);
    check_int("can_tick enemy turn & idle -> 1", morale_despair_can_tick(1, 1, 0, 2, 0, 0, 0, 180), 1);

    // 3B: EVERY GL active opcode is >= 1000 (safely above JP's max procCommand case 0xb0=176) and falls through
    int ep_cnt = 0;
    for (op = 0; op <= 30000; op++) {
      if (morale_is_gl_active_op(op)) {
        if (op < 1000 || !morale_op_should_run_orig_epilogue(op)) {
          printf("FAIL GL active op=%d failed >=1000 epilogue safety check\n", op);
          g_fail++;
        }
        ep_cnt++;
      } else {
        if (morale_op_should_run_orig_epilogue(op)) {
          printf("FAIL non-GL op=%d unexpectedly flagged for GL epilogue\n", op);
          g_fail++;
        }
      }
    }
    check_int("3B all 25 GL active ops >= 1000", ep_cnt, 25);
    check_int("3B 1015 runs orig epilogue", morale_op_should_run_orig_epilogue(1015), 1);
    check_int("3B 1019 runs orig epilogue", morale_op_should_run_orig_epilogue(1019), 1);
    check_int("3B JP op 35 not GL epilogue", morale_op_should_run_orig_epilogue(35), 0);
    check_int("3B JP shared 1004 not GL epilogue", morale_op_should_run_orig_epilogue(1004), 0);
  }

  // ---- #118172: Non-CoW Vortex / Chamber battles stay inactive (0 morale scaling, GL skills keep base) ---
  {
    const char *p1021_scaled = "0,2,1,5&6,1,25,100,1";
    int dir = -1, turns = -1, kind = -1;

    // Non-CoW missions resolve to NULL (never activate morale gauge / HUD)
    check_int("non-CoW vortex 8980102 -> NULL", morale_mission_lookup(8980102, 898) == NULL, 1);
    check_int("non-CoW DV 9250101 -> NULL", morale_mission_lookup(9250101, 925) == NULL, 1);
    check_int("non-CoW chronicle 71000101 -> NULL", morale_mission_lookup(71000101, 7100) == NULL, 1);

    // When !g_morale_active (effective_max = 0): 1016/1024/1018/1021 return exact base values (0 morale bonus)
    check_int("non-CoW 1016 base power", morale_scaled_value(10000, 200, 20000, 0, 1, 2, 100, 1, 100, 999999), 10000);
    check_int("non-CoW 1024 base power", morale_scaled_value(20000, 800, 20000, 0, 1, 5, 100, 1, 100, 999999), 20000);
    check_int("non-CoW 1018 base barrier", morale_scaled_value(8000, 500, 20000, 0, 1, 5, 100, 1, 100, 999999), 8000);
    check_int("non-CoW 1021 parse ok", morale_parse_1021(p1021_scaled, strlen(p1021_scaled), 20000, 0, 1, &dir, &turns, &kind),
              1);
    check_int("non-CoW 1021 base turns=2", turns, 2);
    check_int("non-CoW coeff_bonus=0", morale_coeff_bonus(0, 0, 20000, 20000, 1), 0);
    check_int("non-CoW passive_stat_bonus=0", morale_passive_stat_bonus(20000, 0, 1), 0);

    // GL passives / leader skills still classify identically for JP remapping outside CoW
    check_int("non-CoW 10003 TDH", morale_passive_action(10003), MORALE_PASS_TDH);
    check_int("non-CoW 10004 attr", morale_passive_action(10004), MORALE_PASS_ATTR);
    check_int("non-CoW 20001 leader", morale_passive_action(20001), MORALE_PASS_LEADER);
  }

  if (g_fail == 0)
    printf("PASS: all morale logic / dispatch / CoW Phase 0+3+4+Fix3 checks (%d active + %d passive = %d GL opcodes)\n",
           active, passive, active + passive);
  else
    printf("FAILED: %d check(s)\n", g_fail);
  return g_fail ? 1 : 0;
}
