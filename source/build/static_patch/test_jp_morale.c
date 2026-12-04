// Host self-test for the pure morale math and GL-only opcode dispatch (src/jp_morale_logic.h).
//
// Build (any host C compiler):
//   cc -I build/static_patch/src build/static_patch/test_jp_morale.c -o test_jp_morale && ./test_jp_morale
// Exits non-zero on the first failed check so CI / scripts can gate on it.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "jp_morale_logic.h"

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

  // ---- active opcode set: exactly the 26 GL-only active opcodes -----------------------------------------
  for (op = 0; op <= 30000; op++)
    if (morale_is_gl_active_op(op)) active++;
  check_int("active GL opcode count", active, 26);

  passive = 0;
  for (op = 0; op <= 30000; op++)
    if (morale_is_gl_passive_op(op)) passive++;
  check_int("passive GL opcode count", passive, 6);
  check_int("combined GL opcode count", active + passive, 32);

  // JP-shared / standard opcodes must NOT be classified GL-only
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
  check_int("1022 -> resonance A", morale_op_action(1022), MORALE_ACT_RESONANCE_A);
  check_int("1023 -> resonance B", morale_op_action(1023), MORALE_ACT_RESONANCE_B);
  check_int("1028 -> tier buff", morale_op_action(1028), MORALE_ACT_TIER_BUFF);
  check_int("1029 -> tier buff", morale_op_action(1029), MORALE_ACT_TIER_BUFF);
  check_int("1030 -> tier buff", morale_op_action(1030), MORALE_ACT_TIER_BUFF);
  check_int("140 -> consume", morale_op_action(140), MORALE_ACT_CONSUME);
  check_int("1002 -> consume", morale_op_action(1002), MORALE_ACT_CONSUME);
  check_int("1017 -> consume", morale_op_action(1017), MORALE_ACT_CONSUME);
  check_int("1027 -> consume", morale_op_action(1027), MORALE_ACT_CONSUME);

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
  check_int("10002 -> consume", morale_passive_action(10002), MORALE_PASS_CONSUME);
  check_int("10003 -> TDH", morale_passive_action(10003), MORALE_PASS_TDH);
  check_int("10004 -> attr", morale_passive_action(10004), MORALE_PASS_ATTR);
  check_int("10006 -> consume", morale_passive_action(10006), MORALE_PASS_CONSUME);
  check_int("10007 -> consume", morale_passive_action(10007), MORALE_PASS_CONSUME);
  check_int("20001 -> leader", morale_passive_action(20001), MORALE_PASS_LEADER);

  if (g_fail == 0)
    printf("PASS: all morale logic / dispatch checks (%d active + %d passive = 32 GL opcodes)\n", active, passive);
  else
    printf("FAILED: %d check(s)\n", g_fail);
  return g_fail ? 1 : 0;
}
