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

static void check_i64(const char *what, int64_t got, int64_t want) {
  if (got != want) {
    printf("FAIL %-40s got=%lld want=%lld\n", what, (long long)got, (long long)want);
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

  check_int("clampi low", morale_clampi(-5, 0, 100), 0);
  check_int("clampi high", morale_clampi(150, 0, 100), 100);
  check_int("clampi in", morale_clampi(42, 0, 100), 42);

  check_int("pct 10000/20000", morale_pct(10000, 20000), 100);
  check_int("pct 20000/20000", morale_pct(20000, 20000), 200);
  check_int("pct clamp high", morale_pct(30000, 20000), 200);
  check_int("pct clamp low", morale_pct(-5, 20000), 0);
  check_int("pct max<=0", morale_pct(1000, 0), 0);

  check_int("scale 100% mode0", morale_scale(10000, 20000, 1, 1, 100, 0), 0);
  check_int("scale 150% mode0", morale_scale(15000, 20000, 1, 1, 100, 0), 50);
  check_int("scale 50% mode0", morale_scale(5000, 20000, 1, 1, 100, 0), 50);
  check_int("scale enemy 150% mode0", morale_scale(15000, 20000, 0, 1, 100, 0), 50);
  check_int("scale 150% mode1", morale_scale(15000, 20000, 1, 1, 100, 1), 50);
  check_int("scale 50% mode1", morale_scale(5000, 20000, 1, 1, 100, 1), 0);
  check_int("scale 50% mode2", morale_scale(5000, 20000, 1, 1, 100, 2), 50);
  check_int("scale 150% mode2", morale_scale(15000, 20000, 1, 1, 100, 2), 0);
  check_int("scale cap", morale_scale(20000, 20000, 1, 1, 50, 0), 50);
  check_int("scale cap+div", morale_scale(20000, 20000, 1, 2, 50, 0), 25);
  check_int("scale div0", morale_scale(20000, 20000, 1, 0, 50, 0), 0);

  check_int("scale max<=0 player", morale_scale(10000, 0, 1, 1, 100, 0), 0);
  check_int("scale max<=0 enemy", morale_scale(10000, 0, 0, 1, 100, 0), 0);
  check_int("scale max<0 player", morale_scale(10000, -20000, 1, 1, 100, 0), 0);
  check_int("scale cap<0 mode0", morale_scale(15000, 20000, 1, 1, -5, 0), 0);
  check_int("scale cap<0 mode1", morale_scale(15000, 20000, 1, 1, -5, 1), 0);
  check_int("scale enemy neg delta mode1", morale_scale(20000, 20000, 0, 1, 100, 1), 0);
  check_int("scale enemy neg delta mode2", morale_scale(0, 20000, 0, 1, 100, 2), 0);
  check_int("scale enemy negative val", morale_scale(-5000, 20000, 0, 1, 100, 1), 100);

  for (op = 0; op <= 30000; op++)
    if (morale_is_gl_active_op(op)) active++;
  check_int("active GL opcode count", active, 25);

  passive = 0;
  for (op = 0; op <= 30000; op++)
    if (morale_is_gl_passive_op(op)) passive++;
  check_int("passive GL opcode count", passive, 6);
  check_int("combined GL opcode count", active + passive, 31);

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

  for (op = 0; op <= 30000; op++) {
    if (morale_is_gl_active_op(op) && morale_op_action(op) == MORALE_ACT_FALLTHROUGH) {
      printf("FAIL active opcode %d fell through\n", op);
      g_fail++;
    }
  }

  check_int("1016 physical -> jp 1", morale_damage_opcode(1016, 1), 1);
  check_int("1016 magic -> jp 15", morale_damage_opcode(1016, 2), 15);
  check_int("1016 hybrid -> jp 40", morale_damage_opcode(1016, 3), 40);
  check_int("1016 unknown -> jp 1", morale_damage_opcode(1016, 0), 1);
  check_int("1024 evocation -> jp 15", morale_damage_opcode(1024, 0), 15);
  check_int("1024 evocation type1 -> jp 15", morale_damage_opcode(1024, 1), 15);
  check_int("1024 evocation type3 -> jp 15", morale_damage_opcode(1024, 3), 15);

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

    check_int("csv 1024 f0 base", morale_csv_int(p1024, strlen(p1024), 0, &v) ? v : -1, 20000);
    check_int("csv 1024 f3 step", morale_csv_int(p1024, strlen(p1024), 3, &v) ? v : -1, 800);
    check_int("csv 1024 f4 div", morale_csv_int(p1024, strlen(p1024), 4, &v) ? v : -1, 5);
    check_int("csv 1024 f5 cap", morale_csv_int(p1024, strlen(p1024), 5, &v) ? v : -1, 100);
    check_int("csv 1024 f6 mode", morale_csv_int(p1024, strlen(p1024), 6, &v) ? v : -1, 1);

    check_int("csv 1018 f0 base", morale_csv_int(p1018, strlen(p1018), 0, &v) ? v : -1, 8000);
    check_int("csv 1018 f5 turns", morale_csv_int(p1018, strlen(p1018), 5, &v) ? v : -1, 5);

    check_int("csv 1003 f1 pct", morale_csv_int(p1003, strlen(p1003), 1, &v) ? v : -1, 100);
    check_int("lb fill 100%", morale_lb_fill_value(0, 100), 99999);
    check_int("lb fill 50%", morale_lb_fill_value(0, 50), 2000);
    check_int("lb fill 20%", morale_lb_fill_value(0, 20), 800);
    check_int("lb fill fallback", morale_lb_fill_value(0, 0), 1000);

    check_int("1016 power @100%", morale_scaled_value(10000, 200, 10000, 20000, 1, 2, 100, 1, 100, 999999), 10000);
    check_int("1016 power @150%", morale_scaled_value(10000, 200, 15000, 20000, 1, 2, 100, 1, 100, 999999), 15000);
    check_int("1016 power @200%", morale_scaled_value(10000, 200, 20000, 20000, 1, 2, 100, 1, 100, 999999), 20000);
    check_int("1018 barrier @150%", morale_scaled_value(8000, 500, 15000, 20000, 1, 5, 100, 1, 100, 999999), 13000);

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

  {
    morale_bar_geom g;
    check_float("offsetY wh=960", morale_bar_offset_y(960), 61.0f);
    check_float("offsetY wh=1024", morale_bar_offset_y(1024), 99.0f);
    check_float("offsetY wh=1136", morale_bar_offset_y(1136), 107.0f);
    check_float("y_gl wh=1136 td=-6", morale_bar_y_gl(1136, 107.0f, -6.0f), 1035.0f);
    check_float("y_gl wh=1136 td=23", morale_bar_y_gl(1136, 107.0f, 23.0f), 1006.0f);

    morale_bar_compute(10000, 10000, 20000, 1136, &g);
    check_float("neutral enemy_ratio", g.enemy_ratio, 0.5f);
    check_float("neutral divider_x", g.divider_x, 319.5f);
    check_int("neutral yellow_vis", g.yellow_visible, 0);
    check_int("neutral player_pct", g.player_pct, 100);
    check_int("neutral enemy_pct", g.enemy_pct, 100);

    morale_bar_compute(14500, 16500, 20000, 1136, &g);
    check_float("gain enemy_ratio", g.enemy_ratio, 0.275f);
    check_float("gain divider_x", g.divider_x, 32.0f + 575.0f * 0.275f);
    check_float("gain yellow_x", g.yellow_x, 32.0f + 575.0f * 0.175f);
    check_float("gain yellow_scale_x", g.yellow_scale_x, 0.10f);
    check_int("gain yellow_vis", g.yellow_visible, 1);
    check_int("gain player_pct", g.player_pct, 145);
    check_int("gain enemy_pct", g.enemy_pct, 55);

    morale_bar_compute(6000, 4000, 20000, 1024, &g);
    check_float("loss offset_y", g.offset_y, 99.0f);
    check_float("loss enemy_ratio", g.enemy_ratio, 0.70f);
    check_float("loss divider_x", g.divider_x, 32.0f + 575.0f * 0.70f);
    check_float("loss yellow_x", g.yellow_x, 32.0f + 575.0f * 0.70f);
    check_float("loss yellow_scale_x", g.yellow_scale_x, 0.10f);
    check_int("loss yellow_vis", g.yellow_visible, 1);
    check_int("loss player_pct", g.player_pct, 60);
    check_int("loss enemy_pct", g.enemy_pct, 140);

    morale_bar_compute(25000, 30000, 20000, 960, &g);
    check_float("clamp hi enemy_ratio", g.enemy_ratio, 0.0f);
    check_int("clamp hi yellow_vis", g.yellow_visible, 0);
    check_int("clamp hi player_pct", g.player_pct, 200);
    check_int("clamp hi enemy_pct", g.enemy_pct, 0);

    morale_bar_compute(10000, 12000, 0, 960, &g);
    check_float("max0 enemy_ratio", g.enemy_ratio, 0.5f);
    check_int("max0 yellow_vis", g.yellow_visible, 0);

    {
      int cur = 10000, pending = 10000;
      pending = morale_clampi(pending + 2000, 0, 20000);
      morale_bar_compute(cur, pending, 20000, 1136, &g);
      check_int("1015 mid-turn yellow_vis", g.yellow_visible, 1);
      check_float("1015 mid-turn yellow_scale", g.yellow_scale_x, 0.10f);
      check_float("1015 mid-turn yellow_x", g.yellow_x, 32.0f + 575.0f * 0.40f);
      check_int("1015 mid-turn player_pct", g.player_pct, 100);
      check_int("1015 mid-turn enemy_pct", g.enemy_pct, 100);
      pending = morale_clampi(pending + 1000, 0, 20000);
      morale_bar_compute(cur, pending, 20000, 1136, &g);
      check_int("1015 accum yellow_vis", g.yellow_visible, 1);
      check_float("1015 accum yellow_scale", g.yellow_scale_x, 0.15f);
      cur = pending;
      morale_bar_compute(cur, pending, 20000, 1136, &g);
      check_int("init_turn yellow_vis", g.yellow_visible, 0);
      check_float("init_turn enemy_ratio", g.enemy_ratio, 0.35f);
      check_int("init_turn player_pct", g.player_pct, 130);
      check_int("init_turn enemy_pct", g.enemy_pct, 70);
    }
  }

  check_int("coeff_bonus normal @150%", morale_coeff_bonus(1, 0, 15000, 20000, 1), 50);
  check_int("coeff_bonus normal @200%", morale_coeff_bonus(1, 0, 20000, 20000, 1), 100);
  check_int("coeff_bonus normal @50%", morale_coeff_bonus(1, 0, 5000, 20000, 1), 0);
  check_int("coeff_bonus enemy @50%", morale_coeff_bonus(1, 0, 5000, 20000, 0), 50);
  check_int("coeff_bonus inactive", morale_coeff_bonus(0, 0, 15000, 20000, 1), 0);
  check_int("coeff_bonus delegating=1", morale_coeff_bonus(1, 1, 15000, 20000, 1), 0);
  check_int("coeff_bonus delegating=2", morale_coeff_bonus(1, 2, 20000, 20000, 1), 0);

  check_int("passive standard -> fallthrough", morale_passive_action(50), MORALE_PASS_FALLTHROUGH);
  check_int("10002 -> ally auto", morale_passive_action(10002), MORALE_PASS_ALLY_AUTO);
  check_int("10003 -> TDH", morale_passive_action(10003), MORALE_PASS_TDH);
  check_int("10004 -> attr", morale_passive_action(10004), MORALE_PASS_ATTR);
  check_int("10006 -> hp buff", morale_passive_action(10006), MORALE_PASS_HP_BUFF);
  check_int("10007 -> morale unlock", morale_passive_action(10007), MORALE_PASS_MORALE_UNLOCK);
  check_int("20001 -> leader", morale_passive_action(20001), MORALE_PASS_LEADER);
  {
    static const char *const leader19_in[19] = {
        "300&850,300&850,300&850,300&850,0,0,90000001,90000001",
        "300&500,300&500,300&500,300&500,0,0,90000001,90000001",
        "300&500,300&500,300&500,300&500,0,0,90000001,90000001",
        "300&500,300&500,300&500,300&500,0,0,90000001,90000001",
        "300&500,300&500,300&500,300&500,0,0,90000001,90000001",
        "300&500,300&500,300&500,300&500,0,0,90000001,90000001",
        "300&500,300&500,300&500,300&500,0,0,90000001,90000001",
        "650&900,200&750,650&900,200&750,0,0,10000002:90000003:90000002:90000010,10000002:90000003:90000002:90000010",
        "300&650,300&500,300&900,300&500,0,0,90000001,90000001",
        "600&900,200&750,600&900,200&750,0,0,10000001:90000002:90000003:90000010,10000001:90000002:90000003:90000010",
        "500&500,200&500,500&500,200&500,0,0,90000001:10000006,90000001:10000006",
        "500&1000,200&750,500&1000,200&750,0,0,10000004:90000001,10000004:90000001",
        "500&500,200&500,500&500,200&500,0,0,10000007:90000001,10000007:90000001",
        "750&1000,200&750,750&1000,200&750,0,0,10000007:90000001,10000007:90000001",
        "750&1000,200&750,750&1000,200&750,0,0,10000008:90000001,10000008:90000001",
        "900&1000,200&750,900&1000,200&750,0,0,90000001,90000001",
        "900&1000,200&750,900&1000,200&750,0,0,90000001,90000001",
        "1250&1250,200&750,1250&1250,200&750,0,0,10000005:90000006:90000010,10000005:90000006:90000010",
        "1250&1250,200&750,1250&1250,200&750,0,0,10000003:90000004:90000010,10000003:90000004:90000010",
    };
    static const char *const leader19_std[19] = {
        "300,300,300,300,0,0",
        "300,300,300,300,0,0",
        "300,300,300,300,0,0",
        "300,300,300,300,0,0",
        "300,300,300,300,0,0",
        "300,300,300,300,0,0",
        "300,300,300,300,0,0",
        "650,200,650,200,0,0",
        "300,300,300,300,0,0",
        "600,200,600,200,0,0",
        "500,200,500,200,0,0",
        "500,200,500,200,0,0",
        "500,200,500,200,0,0",
        "750,200,750,200,0,0",
        "750,200,750,200,0,0",
        "900,200,900,200,0,0",
        "900,200,900,200,0,0",
        "1250,200,1250,200,0,0",
        "1250,200,1250,200,0,0",
    };
    static const char *const leader19_cow[19] = {
        "850,850,850,850,0,0",
        "500,500,500,500,0,0",
        "500,500,500,500,0,0",
        "500,500,500,500,0,0",
        "500,500,500,500,0,0",
        "500,500,500,500,0,0",
        "500,500,500,500,0,0",
        "900,750,900,750,0,0",
        "650,500,900,500,0,0",
        "900,750,900,750,0,0",
        "500,500,500,500,0,0",
        "1000,750,1000,750,0,0",
        "500,500,500,500,0,0",
        "1000,750,1000,750,0,0",
        "1000,750,1000,750,0,0",
        "1000,750,1000,750,0,0",
        "1000,750,1000,750,0,0",
        "1250,750,1250,750,0,0",
        "1250,750,1250,750,0,0",
    };
    int li;
    for (li = 0; li < 19; li++) {
      char lbuf[256];
      int ln = morale_leader_convert(leader19_in[li], strlen(leader19_in[li]), 0, lbuf, sizeof lbuf);
      check_int("leader19 std len", ln, (int)strlen(leader19_std[li]));
      check_int("leader19 std str", strcmp(ln >= 0 ? lbuf : "", leader19_std[li]), 0);
      ln = morale_leader_convert(leader19_in[li], strlen(leader19_in[li]), 1, lbuf, sizeof lbuf);
      check_int("leader19 cow len", ln, (int)strlen(leader19_cow[li]));
      check_int("leader19 cow str", strcmp(ln >= 0 ? lbuf : "", leader19_cow[li]), 0);
    }
    {
      char b[256];
      check_int("leader empty", morale_leader_convert("", 0, 1, b, sizeof b), -1);
      check_int("leader null", morale_leader_convert(NULL, 0, 0, b, sizeof b), -1);
      const char *bad[] = {"300&850,200", "1&2,,3,4,0,0", "1&,2,3,4,0,0",
                           "1&2&3,2,3,4,0,0", "1,2,3,4,0,0,1,2", "1,2,3,4,0,0,",
                           "1,2,3,4,0&1,0", "1,2,3,4,0,0,1::2,1::2", "1,2,3,4,0,0,1,1,2"};
      for (size_t j = 0; j < sizeof bad / sizeof bad[0]; j++)
        check_int("leader malformed", morale_leader_convert(bad[j], strlen(bad[j]), 1, b, sizeof b), -1);
      check_int("leader jp1001 std", morale_leader_convert("750,200,750,200,0,0", 19, 0, b, sizeof b), 19);
      check_int("leader jp1001 str", strcmp(b, "750,200,750,200,0,0"), 0);
      check_int("leader noamp cow", morale_leader_convert("750,200,750,200,0,0", 19, 1, b, sizeof b), 19);
      check_int("leader tiny cap", morale_leader_convert("300&850,200", 11, 0, b, 4), -1);
    }
  }

  {
    check_int("1015 player +600", morale_apply_delta(10000, 20000, 1, 600, 0, 0), 10600);
    check_int("1015 player 0+200*6", morale_apply_delta(10000, 20000, 1, 0, 200, 6), 11200);
    check_int("1015 enemy +500+100*3", morale_apply_delta(10000, 20000, 0, 500, 100, 3), 9200);
    check_int("1015 enemy neg -250-50*2", morale_apply_delta(10000, 20000, 0, -250, -50, 2), 10350);
    check_int("1015 enemy clamp 0", morale_apply_delta(300, 20000, 0, 500, 0, 0), 0);
    check_int("1015 player clamp max", morale_apply_delta(19800, 20000, 1, 600, 0, 0), 20000);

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

  {
    const morale_mission_entry *m;
    const morale_action_skill *sk;
    size_t i;

    for (i = 1; i < sizeof(kMoraleMissions) / sizeof(kMoraleMissions[0]); i++) {
      if (kMoraleMissions[i - 1].mission_id >= kMoraleMissions[i].mission_id) {
        printf("FAIL kMoraleMissions unsorted at idx=%zu\n", i);
        g_fail++;
      }
    }
    check_int("mission table count", (int)(sizeof(kMoraleMissions) / sizeof(kMoraleMissions[0])), 190);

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

    check_int("JP 7100 guard blocks 71000101", morale_mission_lookup(71000101, 7100) == NULL, 1);
    m = morale_mission_lookup(71000101, 9530);
    check_int("CoW 71000101 area 9530 ok", m != NULL && m->max_morale == 4000, 1);
    m = morale_mission_lookup(98000099, 9530);
    check_int("CoW area 9530 fallback ok", m != NULL && m->max_morale > 0, 1);

    m = morale_mission_lookup(95290105, 9529);
    check_int("95290105 found", m != NULL, 1);
    check_int("95290105 max=60000", m ? (int)m->max_morale : 0, 60000);
    check_int("95290105 ko=1000", m ? (int)m->ko_delta : 0, 1000);
    check_int("95290105 will_cnt=5", m ? (int)m->will_cnt : 0, 5);
    check_int("95290105 despair_cnt=4", m ? (int)m->despair_cnt : 0, 4);

    m = morale_mission_lookup(9630601, 963);
    check_int("9630601 max=20000", m ? (int)m->max_morale : 0, 20000);
    m = morale_mission_lookup(99420102, 9942);
    check_int("99420102 max=30000", m ? (int)m->max_morale : 0, 30000);
    check_int("non-CoW 1010101 -> NULL", morale_mission_lookup(1010101, 101) == NULL, 1);

    sk = morale_action_skill_lookup(915968);
    check_int("despair 915968 found", sk != NULL && sk->is_despair == 1, 1);
    check_int("despair 915968 3 steps", sk ? (int)sk->step_cnt : 0, 3);
    check_int("despair 915968 step1 op 140", sk ? (int)kMoraleSkillSteps[sk->step_off + 1].op : 0, 140);

    sk = morale_action_skill_lookup(916116);
    check_int("despair 916116 op 1019", sk ? (int)kMoraleSkillSteps[sk->step_off].op : 0, 1019);

    check_int("despair 14000 ready @cur=6000", morale_despair_ready(6000, 20000, 14000, 0), 1);
    check_int("despair 14000 on cd", morale_despair_ready(6000, 20000, 14000, 1), 0);
    check_int("despair 19000 not ready @cur=6000", morale_despair_ready(6000, 20000, 19000, 0), 0);
    check_int("will 17000 ready @cur=17000", morale_will_ready(17000, 20000, 17000, 0), 1);
    check_int("will 17000 not ready @cur=16999", morale_will_ready(16999, 20000, 17000, 0), 0);
  }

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
    check_int("1017 tri mask=0x45", (int)mask, 0x45);
    check_int("1017 tri turns=3", turns, 3);

    check_int("1017 malformed rejected", morale_parse_1017(bad_cucumber, strlen(bad_cucumber), &mask, &turns), 0);
  }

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

    check_int("1021 scaled ok", morale_parse_1021(inc_scale, strlen(inc_scale), 15000, 20000, 1, &dir, &turns, &kind), 1);
    check_int("1021 scaled dir=0", dir, 0);
    check_int("1021 scaled turns=4", turns, 4);
    check_int("1021 py list f3", morale_csv_field(inc_scale, strlen(inc_scale), 3, &f3, &l3), 1);
    check_int("1021 py list has 5009", morale_amp_contains(f3, l3, 5009), 1);
  }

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

  {
    check_int("10007 <=50% @40%", morale_check_10007(4000, 20000, 1, 50, 0), 1);
    check_int("10007 <=50% @50%", morale_check_10007(5000, 20000, 1, 50, 0), 1);
    check_int("10007 <=50% @60%", morale_check_10007(6000, 20000, 1, 50, 0), 0);
    check_int("10007 >=150% @140%", morale_check_10007(14000, 20000, 1, 150, 1), 0);
    check_int("10007 >=150% @150%", morale_check_10007(15000, 20000, 1, 150, 1), 1);
    check_int("10007 >=150% @200%", morale_check_10007(20000, 20000, 1, 150, 1), 1);
    check_int("10007 enemy >=150% @p40%", morale_check_10007(4000, 20000, 0, 150, 1), 1);

    {
      int dummy_u1 = 1, dummy_u2 = 2;
      morale_pass_10007_slot slots[2];
      int turn, tick, set_buff_u1 = 0, set_buff_u2 = 0;

      slots[0].unit = &dummy_u1;
      slots[0].skill_id = 915167;
      slots[0].thresh_pct = 100;
      slots[0].cmp_mode = 1;
      slots[0].applied_turn = -1;
      slots[0].checked_turn = -1;
      slots[0].checked_morale = -1;

      slots[1].unit = &dummy_u2;
      slots[1].skill_id = 915165;
      slots[1].thresh_pct = 150;
      slots[1].cmp_mode = 1;
      slots[1].applied_turn = -1;
      slots[1].checked_turn = -1;
      slots[1].checked_morale = -1;

      for (turn = 1; turn <= 3; turn++) {
        int morale_val = (turn == 1) ? 10000 : 16000;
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

  {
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

    check_int("apply passive +20%", (int)morale_apply_passive_stat_bonus(3000, 1000, 20), 3200);
    check_int("apply passive +10%", (int)morale_apply_passive_stat_bonus(3000, 850, 10), 3085);
    check_int("apply passive +0%", (int)morale_apply_passive_stat_bonus(3000, 1000, 0), 3000);
    check_int("apply passive total<=0", (int)morale_apply_passive_stat_bonus(0, 1000, 20), 0);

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

      check_int("will ready @100% w/ cd", morale_will_ready_count(10000, 20000, th, cds, 5), 2);
      cds[1] = 0;
      check_int("will ready @100% no cd", morale_will_ready_count(10000, 20000, th, cds, 5), 3);
      check_int("will ready @180%", morale_will_ready_count(18000, 20000, th, cds, 5), 5);
      check_int("will ready @10%", morale_will_ready_count(1000, 20000, th, cds, 5), 0);

      check_int("default wills count=5", MORALE_DEFAULT_WILL_COUNT, 5);
      for (int di = 0; di < MORALE_DEFAULT_WILL_COUNT; di++) {
        const morale_action_skill *dsk = morale_action_skill_lookup(kMoraleDefaultWills[di].skill_id);
        const morale_will_text *dwt = morale_will_text_lookup(kMoraleDefaultWills[di].skill_id);
        check_int("default will has steps", dsk != NULL && dsk->is_despair == 0 && dsk->step_cnt > 0, 1);
        check_int("default will has ko text", dwt != NULL && dwt->name_ko[0] != '\0' && dwt->desc_ko[0] != '\0', 1);
      }
    }

    {
      morale_popup_layout lay;
      float bx = 0.0f, by = 0.0f, bw = 0.0f, bh = 0.0f;
      char b[64];
      int r;

      morale_badge_rect(1136, &bx, &by, &bw, &bh);
      check_float("badge x", bx, 468.0f);
      check_float("badge y wh=1136", by, 153.0f);
      check_float("badge w", bw, 152.0f);
      check_float("badge h", bh, 28.0f);

      // 640px r7u94 layout coordinates (top-down): expanded body, fixed 124px scrolling cards.
      morale_popup_compute_layout(640, 1136, 5, &lay);
      check_int("popup nrows=5", lay.nrows, 5);
      check_int("popup 5-row compact=0", lay.compact, 0);
      check_float("popup disclaimer x", lay.disclaimer_x, 5.0f);
      check_float("popup disclaimer y", lay.disclaimer_y, 48.0f);
      check_float("popup disclaimer w", lay.disclaimer_w, 630.0f);
      check_float("popup disclaimer h", lay.disclaimer_h, 36.0f);
      check_float("popup bar x", lay.bar_x, 0.0f);
      check_float("popup bar y", lay.bar_y, 94.0f);
      check_float("popup bar w", lay.bar_w, 640.0f);
      check_float("popup bar h", lay.bar_h, 70.0f);
      check_float("popup fill x", lay.fill_x, 32.0f);
      check_float("popup fill y", lay.fill_y, 95.0f);
      check_float("popup fill w", lay.fill_w, 575.0f);
      check_float("popup mission y", lay.mission_y, 184.0f);
      check_float("popup mission h", lay.mission_h, 220.0f);
      check_float("popup tab0 x", lay.tab_x[0], 2.0f);
      check_float("popup tab1 x", lay.tab_x[1], 320.0f);
      check_float("popup tab y", lay.tab_y, 416.0f);
      check_float("popup tab w", lay.tab_w, 316.0f);
      check_float("popup tab h", lay.tab_h, 64.0f);
      check_float("popup body y", lay.body_y, 484.0f);
      check_float("popup body h", lay.body_h, 490.0f);
      check_float("popup enemy x", lay.enemy_x, 18.0f);
      check_float("popup enemy w", lay.enemy_w, 292.0f);
      check_float("popup row x", lay.row_x, 330.0f);
      check_float("popup row w", lay.row_w, 292.0f);
      check_float("popup row h", lay.row_h, 124.0f);
      check_float("popup row pitch", lay.row_pitch, 132.0f);
      check_float("popup row0 y", lay.row_y[0], 540.0f);
      check_float("popup row4 y", lay.row_y[4], 1068.0f);
      check_float("popup close x", lay.close_x, 508.0f);
      check_float("popup close y", lay.close_y, 984.0f);
      check_float("popup close w", lay.close_w, 126.0f);
      check_float("popup close h", lay.close_h, 106.0f);
      check_int("popup close right edge fits 640", lay.close_x + lay.close_w <= 640.0f ? 1 : 0, 1);
      check_float("popup help x", lay.help_x, 6.0f);
      check_float("popup help y", lay.help_y, 990.0f);
      check_float("popup help w", lay.help_w, 96.0f);
      check_float("popup help h", lay.help_h, 96.0f);

      check_int("popup hit outside left", morale_popup_hit_test(&lay, -5.0f, 200.0f), MORALE_HIT_CLOSE);
      check_int("popup hit outside right", morale_popup_hit_test(&lay, 645.0f, 200.0f), MORALE_HIT_CLOSE);
      check_int("popup hit outside bottom", morale_popup_hit_test(&lay, 320.0f, 1140.0f), MORALE_HIT_CLOSE);
      check_int("popup hit close btn",
                morale_popup_hit_test(&lay, lay.close_x + lay.close_w * 0.5f, lay.close_y + lay.close_h * 0.5f),
                MORALE_HIT_CLOSE);
      check_int("popup hit help btn",
                morale_popup_hit_test(&lay, lay.help_x + lay.help_w * 0.5f, lay.help_y + lay.help_h * 0.5f),
                MORALE_HIT_HELP);
      check_int("popup hit tab0", morale_popup_hit_test(&lay, lay.tab_x[0] + 158.0f, lay.tab_y + 32.0f),
                MORALE_HIT_TAB0);
      check_int("popup hit tab1", morale_popup_hit_test(&lay, lay.tab_x[1] + 158.0f, lay.tab_y + 32.0f),
                MORALE_HIT_TAB1);
      check_int("popup hit panel idle", morale_popup_hit_test(&lay, 320.0f, 200.0f), MORALE_HIT_PANEL_IDLE);
      check_int("popup hit enemy col idle",
                morale_popup_hit_test(&lay, lay.enemy_x + 40.0f, lay.row_y[0] + lay.row_h * 0.5f),
                MORALE_HIT_PANEL_IDLE);
      check_int("popup ally col right of enemy col", lay.row_x > lay.enemy_x + lay.enemy_w ? 1 : 0, 1);
      for (r = 0; r < 5; r++) {
        check_int("popup row inside body", lay.row_y[r] == 540.0f + (float)r * 132.0f ? 1 : 0, 1);
      }
      check_int("popup first 3 rows fit viewport", lay.row_y[2] + lay.row_h <= 974.0f ? 1 : 0, 1);
      check_int("popup 4th card peeks above footer", lay.row_y[3] < 974.0f && lay.row_y[3] + lay.row_h > 974.0f ? 1 : 0,
                1);
      for (r = 0; r < 3; r++) {
        check_int("popup hit ally row", morale_popup_hit_test(&lay, lay.row_x + 40.0f, lay.row_y[r] + lay.row_h * 0.5f),
                  r);
      }

      // r7u94 scroll math: fixed card size for every row count (no shrinking).
      morale_popup_compute_layout(640, 1136, 4, &lay);
      check_int("4-row compact=0", lay.compact, 0);
      check_float("4-row h=124", lay.row_h, 124.0f);
      check_float("4-row pitch=132", lay.row_pitch, 132.0f);
      check_float("4-row y0=540", lay.row_y[0], 540.0f);
      check_float("4-row y3=936", lay.row_y[3], 936.0f);
      morale_popup_compute_layout(640, 1136, 6, &lay);
      check_int("6-row compact=0", lay.compact, 0);
      check_float("6-row h=124", lay.row_h, 124.0f);
      check_float("6-row y5=1200", lay.row_y[5], 1200.0f);

      // Scroll clamp, max scroll, visibility, group assignment and scrolled hit testing.
      check_float("scroll clamp neg", morale_popup_scroll_clamp(-10.0f, 100.0f), 0.0f);
      check_float("scroll clamp over", morale_popup_scroll_clamp(150.0f, 100.0f), 100.0f);
      check_float("scroll clamp in", morale_popup_scroll_clamp(50.0f, 100.0f), 50.0f);
      check_float("scroll clamp zero max", morale_popup_scroll_clamp(20.0f, 0.0f), 0.0f);
      check_float("scroll max 4 cards=86",
                  morale_popup_scroll_max(4, 540.0f, 132.0f, 124.0f, MORALE_POPUP_TAB0_VIEW_TOP,
                                          MORALE_POPUP_TAB0_VIEW_BOT),
                  86.0f);
      check_float("scroll max 5 cards=218",
                  morale_popup_scroll_max(5, 540.0f, 132.0f, 124.0f, MORALE_POPUP_TAB0_VIEW_TOP,
                                          MORALE_POPUP_TAB0_VIEW_BOT),
                  218.0f);
      check_float("scroll max 0 cards",
                  morale_popup_scroll_max(0, 540.0f, 132.0f, 124.0f, MORALE_POPUP_TAB0_VIEW_TOP,
                                          MORALE_POPUP_TAB0_VIEW_BOT),
                  0.0f);
      check_int("item visible partial", morale_popup_item_visible(540.0f, 664.0f, 86.0f, 538.0f, 974.0f), 1);
      check_int("item hidden above", morale_popup_item_visible(540.0f, 664.0f, 200.0f, 538.0f, 974.0f), 0);
      check_int("item hidden below", morale_popup_item_visible(1000.0f, 1124.0f, 0.0f, 538.0f, 974.0f), 0);
      check_int("scroll group tab0 left", morale_popup_scroll_group_at(0, 100.0f, 600.0f), 0);
      check_int("scroll group tab0 right", morale_popup_scroll_group_at(0, 400.0f, 600.0f), 1);
      check_int("scroll group tab0 above viewport", morale_popup_scroll_group_at(0, 200.0f, 500.0f), -1);
      check_int("scroll group tab1", morale_popup_scroll_group_at(1, 200.0f, 700.0f), 2);
      check_int("scroll group tab1 above viewport", morale_popup_scroll_group_at(1, 200.0f, 600.0f), -1);

      morale_popup_compute_layout(640, 1136, 5, &lay);
      check_int("scrolled hit row0 at scroll0",
                morale_popup_hit_test_scrolled(&lay, lay.row_x + 40.0f, lay.row_y[0] + 60.0f, 0.0f,
                                               MORALE_POPUP_TAB0_VIEW_TOP, MORALE_POPUP_TAB0_VIEW_BOT),
                0);
      check_int("scrolled hit shifted row0",
                morale_popup_hit_test_scrolled(&lay, lay.row_x + 40.0f, 560.0f, 86.0f, MORALE_POPUP_TAB0_VIEW_TOP,
                                               MORALE_POPUP_TAB0_VIEW_BOT),
                0);
      check_int("scrolled hit visible row3",
                morale_popup_hit_test_scrolled(&lay, lay.row_x + 40.0f, 950.0f, 86.0f, MORALE_POPUP_TAB0_VIEW_TOP,
                                               MORALE_POPUP_TAB0_VIEW_BOT),
                3);
      check_int("scrolled tap above viewport blocked",
                morale_popup_hit_test_scrolled(&lay, lay.row_x + 40.0f, 520.0f, 86.0f, MORALE_POPUP_TAB0_VIEW_TOP,
                                               MORALE_POPUP_TAB0_VIEW_BOT),
                MORALE_HIT_PANEL_IDLE);
      check_int("scrolled tap below viewport blocked",
                morale_popup_hit_test_scrolled(&lay, lay.row_x + 40.0f, 1000.0f, 86.0f, MORALE_POPUP_TAB0_VIEW_TOP,
                                               MORALE_POPUP_TAB0_VIEW_BOT),
                MORALE_HIT_PANEL_IDLE);
      check_int("scrolled row0 tap offscreen at scroll 0",
                morale_popup_hit_test_scrolled(&lay, lay.row_x + 40.0f, 1040.0f, 0.0f, 538.0f, 974.0f),
                MORALE_HIT_PANEL_IDLE);

      // Card status strings: never "남은 턴 0".
      check_int("status ally ready code", morale_popup_card_status(1, 1, 0, 80, b, sizeof b), 0);
      check_int("status ally ready text", strcmp(b, "사용 가능") == 0, 1);
      check_int("status ally cd code", morale_popup_card_status(1, 1, 3, 80, b, sizeof b), 1);
      check_int("status ally cd text", strcmp(b, "쿨 3턴") == 0, 1);
      check_int("status ally cd over unmet", morale_popup_card_status(1, 0, 2, 150, b, sizeof b), 1);
      check_int("status ally unmet code", morale_popup_card_status(1, 0, 0, 150, b, sizeof b), 2);
      check_int("status ally unmet text", strcmp(b, "사기 150% 필요") == 0, 1);
      check_int("status enemy ready code", morale_popup_card_status(0, 1, 0, 70, b, sizeof b), 0);
      check_int("status enemy ready text", strcmp(b, "발동 대기") == 0, 1);
      check_int("status enemy cd code", morale_popup_card_status(0, 1, 4, 70, b, sizeof b), 1);
      check_int("status enemy unmet code", morale_popup_card_status(0, 0, 0, 70, b, sizeof b), 2);
      check_int("status enemy unmet text", strcmp(b, "적 사기 70%") == 0, 1);
      check_int("status no 남은 턴 0", strstr(b, "남은 턴") == NULL ? 1 : 0, 1);

      // HUD ready/unready style, cd==0 hide, buff arrow inset.
      {
        uint8_t hop = 0, cr = 0, cg = 0, cb = 0;
        float lx = 0.0f, rx = 0.0f;
        morale_hud_sym_style(1, &hop, &cr, &cg, &cb);
        check_int("hud ready opacity=255", (int)hop, 255);
        check_int("hud ready tint r", (int)cr, 255);
        check_int("hud ready tint g", (int)cg, 255);
        check_int("hud ready tint b", (int)cb, 255);
        morale_hud_sym_style(0, &hop, &cr, &cg, &cb);
        check_int("hud unready opacity=135", (int)hop, 135);
        check_int("hud unready tint r", (int)cr, 150);
        check_int("hud unready tint g", (int)cg, 155);
        check_int("hud unready tint b", (int)cb, 170);
        check_int("hud cd 0 hides number", morale_hud_show_cd(0), 0);
        check_int("hud cd 1 shows number", morale_hud_show_cd(1), 1);
        check_int("hud cd 3 shows number", morale_hud_show_cd(3), 1);
        check_float("hud ready scale pulses", morale_hud_sym_scale(1, 28.0f, 0.5f), 28.0f * 1.07f);
        check_float("hud unready scale static", morale_hud_sym_scale(0, 28.0f, 0.5f), 28.0f);
        morale_hud_buff_arrow_x(&lx, &rx);
        check_float("hud buff arrow left inset", lx, 24.0f);
        check_float("hud buff arrow right inset", rx, 616.0f);
      }

      // Bar direction: left = enemy red, right = ally blue; divider_x tracks actual morale.
      {
        morale_bar_geom geom;
        morale_bar_compute(15000, 15000, 20000, 1136, &geom);
        check_int("bar dir ally pct 150", geom.player_pct, 150);
        check_int("bar dir enemy pct 50", geom.enemy_pct, 50);
        check_float("bar dir enemy fill left ratio", geom.enemy_ratio, 0.25f);
        check_float("bar dir divider_x", geom.divider_x, 32.0f + 575.0f * 0.25f);
        check_float("bar dir ally threshold icon matches divider", morale_skill_icon_x(20000, 15000), geom.divider_x);
        morale_bar_compute(5000, 5000, 20000, 1136, &geom);
        check_int("bar dir enemy adv ally pct 50", geom.player_pct, 50);
        check_int("bar dir enemy adv enemy pct 150", geom.enemy_pct, 150);
        check_float("bar dir enemy adv enemy fill 75%", geom.enemy_ratio, 0.75f);
      }

      // Trigger delta signs & colors.
      {
        char db[48];
        check_int("trigger enemy KO gain", morale_trigger_is_gain(5, 1, 300), 1);
        check_int("trigger ally KO loss", morale_trigger_is_gain(5, 2, 300), 0);
        check_int("trigger enemy heal loss", morale_trigger_is_gain(1, 1, 100), 0);
        check_int("trigger negative loss", morale_trigger_is_gain(2, 0, -5), 0);
        check_int("trigger fmt gain", morale_trigger_format_delta(5, 1, 300, 12000, db, sizeof db), 1);
        check_int("trigger fmt gain text", strcmp(db, "+5.00%") == 0, 1);
        check_int("trigger fmt loss", morale_trigger_format_delta(5, 2, 300, 12000, db, sizeof db), 0);
        check_int("trigger fmt loss text", strcmp(db, "-5.00%") == 0, 1);
      }

      // Card description wrapping stays inside the text width.
      {
        static const char *desc = "아군 전체 방어·정신 +400% (1턴, 해제불가)";
        char lines[3][MORALE_WRAP_LINE_CAP];
        int n = morale_wrap_lines(desc, 182.0f, 12.0f, 2, lines, 3);
        int li;
        check_int("wrap lines>=1", n >= 1 && n <= 2 ? 1 : 0, 1);
        for (li = 0; li < n; li++) {
          float w = morale_text_width(lines[li], 12.0f);
          check_int("wrap line fits width", w <= 182.0f + 0.01f ? 1 : 0, 1);
          check_int("wrap line nonempty", lines[li][0] != '\0' ? 1 : 0, 1);
        }
        check_int("wrap long text truncated to max", morale_wrap_lines(desc, 60.0f, 12.0f, 2, lines, 3), 2);
      }

      // Space-priority wrapping keeps Korean words intact instead of splitting mid-word.
      {
        static const char *clause = "(1턴, 해제불가)";
        char lines[3][MORALE_WRAP_LINE_CAP];
        int n = morale_wrap_lines(clause, 60.0f, 12.0f, 2, lines, 3);
        check_int("wrap space-priority lines=2", n, 2);
        check_int("wrap space-priority line0", strcmp(lines[0], "(1턴,") == 0, 1);
        check_int("wrap space-priority line1", strcmp(lines[1], "해제불가)") == 0, 1);
        check_int("wrap space-priority no midword", strncmp(lines[1], "제불가", 9) != 0, 1);
      }
    }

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

    check_int("p9 MORALE_SAFE_P9_STR valid", morale_validate_hit_frame_p9(MORALE_SAFE_P9_STR), 1);
    check_int("p9 empty valid", morale_validate_hit_frame_p9(""), 1);
    check_int("p9 multi-hit valid", morale_validate_hit_frame_p9("42:50:2:2-50:50:2:2"), 1);
    check_int("p9 legacy '0' REJECTED", morale_validate_hit_frame_p9("0"), 0);
    check_int("p9 3-field REJECTED", morale_validate_hit_frame_p9("0:100:0"), 0);
    check_int("p9 NULL REJECTED", morale_validate_hit_frame_p9(NULL), 0);
  }

  {
    int32_t d_th[3] = {11000, 14000, 19000};
    uint8_t d_cd[3] = {0, 0, 2};
    uint8_t used = 0;

    int p0 = morale_despair_pick_next(4000, 20000, d_th, d_cd, used, 3);
    check_int("despair pick #1 = slot 0 (11000)", p0, 0);
    used |= (uint8_t)(1u << p0);
    int p1 = morale_despair_pick_next(4000, 20000, d_th, d_cd, used, 3);
    check_int("despair pick #2 = slot 1 (14000)", p1, 1);
    used |= (uint8_t)(1u << p1);
    check_int("despair pick #3 = -1 (done)", morale_despair_pick_next(4000, 20000, d_th, d_cd, used, 3), -1);
    check_int("despair slot 2 blocked by cd=2", morale_despair_pick_next(0, 20000, d_th, d_cd, used, 3), -1);
    d_cd[2] = 0;
    check_int("despair slot 2 ready when cd=0", morale_despair_pick_next(0, 20000, d_th, d_cd, used, 3), 2);

    // 2단계: cd==0 slot already used this enemy turn must never re-pick (infinite-loop guard).
    {
      int32_t one_th[1] = {1000};
      uint8_t one_cd[1] = {0};
      check_int("despair cd0 unused picks", morale_despair_pick_next(0, 20000, one_th, one_cd, 0, 1), 0);
      check_int("despair cd0 used blocked", morale_despair_pick_next(0, 20000, one_th, one_cd, 0x01u, 1), -1);
      check_int("despair cd0 used blocked again", morale_despair_pick_next(0, 20000, one_th, one_cd, 0x01u, 1), -1);
    }
    // 2단계: count>6 clamp — slots 6..7 are never returned even when ready and unused.
    {
      int32_t many_th[8] = {1000, 1000, 1000, 1000, 1000, 1000, 1000, 1000};
      uint8_t many_cd[8] = {0, 0, 0, 0, 0, 0, 0, 0};
      uint8_t m = 0;
      int q, expect;
      for (expect = 0; expect < 6; expect++) {
        q = morale_despair_pick_next(0, 20000, many_th, many_cd, m, 8);
        check_int("despair count>6 sequential pick", q, expect);
        if (q >= 0) m |= (uint8_t)(1u << q);
      }
      check_int("despair count>6 stops at 6 slots", morale_despair_pick_next(0, 20000, many_th, many_cd, m, 8), -1);
      check_int("despair count=7 also clamped", morale_despair_pick_next(0, 20000, many_th, many_cd, m, 7), -1);
    }

    check_int("can_tick inactive -> -1", morale_despair_can_tick(0, 1, 0, 2, 0, 0, 0, 180), -1);
    check_int("can_tick not pending -> -1", morale_despair_can_tick(1, 0, 0, 2, 0, 0, 0, 180), -1);
    check_int("can_tick player turn(1) -> -1", morale_despair_can_tick(1, 1, 0, 1, 0, 0, 0, 180), -1);
    check_int("can_tick busy -> 0", morale_despair_can_tick(1, 1, 1, 2, 0, 0, 0, 180), 0);
    check_int("can_tick dmg>0 -> 0", morale_despair_can_tick(1, 1, 0, 2, 3, 0, 0, 180), 0);
    check_int("can_tick bish>0 waiting -> 0", morale_despair_can_tick(1, 1, 0, 2, 0, 2, 50, 180), 0);
    check_int("can_tick bish>0 timeout -> 1", morale_despair_can_tick(1, 1, 0, 2, 0, 2, 180, 180), 1);
    check_int("can_tick dmg>0 ignores timeout -> 0", morale_despair_can_tick(1, 1, 0, 2, 1, 2, 180, 180), 0);
    check_int("can_tick enemy turn & idle -> 1", morale_despair_can_tick(1, 1, 0, 2, 0, 0, 0, 180), 1);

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

  {
    const char *p1021_scaled = "0,2,1,5&6,1,25,100,1";
    int dir = -1, turns = -1, kind = -1;

    check_int("non-CoW vortex 8980102 -> NULL", morale_mission_lookup(8980102, 898) == NULL, 1);
    check_int("non-CoW DV 9250101 -> NULL", morale_mission_lookup(9250101, 925) == NULL, 1);
    check_int("non-CoW chronicle 71000101 -> NULL", morale_mission_lookup(71000101, 7100) == NULL, 1);

    check_int("non-CoW 1016 base power", morale_scaled_value(10000, 200, 20000, 0, 1, 2, 100, 1, 100, 999999), 10000);
    check_int("non-CoW 1024 base power", morale_scaled_value(20000, 800, 20000, 0, 1, 5, 100, 1, 100, 999999), 20000);
    check_int("non-CoW 1018 base barrier", morale_scaled_value(8000, 500, 20000, 0, 1, 5, 100, 1, 100, 999999), 8000);
    check_int("non-CoW 1021 parse ok", morale_parse_1021(p1021_scaled, strlen(p1021_scaled), 20000, 0, 1, &dir, &turns, &kind),
              1);
    check_int("non-CoW 1021 base turns=2", turns, 2);
    check_int("non-CoW coeff_bonus=0", morale_coeff_bonus(0, 0, 20000, 20000, 1), 0);
    check_int("non-CoW passive_stat_bonus=0", morale_passive_stat_bonus(20000, 0, 1), 0);

    check_int("non-CoW 10003 TDH", morale_passive_action(10003), MORALE_PASS_TDH);
    check_int("non-CoW 10004 attr", morale_passive_action(10004), MORALE_PASS_ATTR);
    check_int("non-CoW 20001 leader", morale_passive_action(20001), MORALE_PASS_LEADER);
  }


  // ---- Skill symbols / icons / remaining-turn logic (GL MoraleBarUIObj sync) ----
  {
    morale_bar_geom geom;
    int es = -1, as = -1;
    // Shape mapping and code fallback (0 / out-of-range -> pentagon).
    check_int("sym shape0 circle", strcmp(morale_symbol_shape(0), "circle") == 0, 1);
    check_int("sym shape1 square", strcmp(morale_symbol_shape(1), "square") == 0, 1);
    check_int("sym shape2 triangle", strcmp(morale_symbol_shape(2), "triangle") == 0, 1);
    check_int("sym shape3 pentagon", strcmp(morale_symbol_shape(3), "pentagon") == 0, 1);
    check_int("sym shape4 star", strcmp(morale_symbol_shape(4), "star") == 0, 1);
    check_int("sym shape5 leaf", strcmp(morale_symbol_shape(5), "leaf") == 0, 1);
    check_int("sym shape6 empty", strcmp(morale_symbol_shape(6), "") == 0, 1);
    check_int("sym shape-1 empty", strcmp(morale_symbol_shape(-1), "") == 0, 1);
    check_int("sym code0 pentagon", strcmp(morale_symbol_shape_from_code(0), "pentagon") == 0, 1);
    check_int("sym code1 circle", strcmp(morale_symbol_shape_from_code(1), "circle") == 0, 1);
    check_int("sym code6 leaf", strcmp(morale_symbol_shape_from_code(6), "leaf") == 0, 1);
    check_int("sym code7 pentagon", strcmp(morale_symbol_shape_from_code(7), "pentagon") == 0, 1);
    check_int("sym code255 pentagon", strcmp(morale_symbol_shape_from_code(255), "pentagon") == 0, 1);

    // 915924 orig-idx preservation: mirrors a real despair slice
    // {915769, 915770, 915924, 915924, 915924, 915768} (morale_mst_data.h).
    check_int("915924 enemy even if is_despair=0", morale_skill_is_enemy(915924, 0), 1);
    check_int("will not enemy", morale_skill_is_enemy(915319, 0), 0);
    check_int("915924 slot0 skipped", morale_skill_shape_index(915924, 2, 1), -1);
    check_int("915924 slot2 skipped", morale_skill_shape_index(915924, 4, 1), -1);
    check_int("slot before 915924 kept", morale_skill_shape_index(915769, 0, 1), 0);
    check_int("slot after 915924 keeps idx5", morale_skill_shape_index(915768, 5, 1), 5);
    check_int("shape of kept idx5 leaf", strcmp(morale_symbol_shape(morale_skill_shape_index(915768, 5, 1)), "leaf") == 0, 1);
    check_int("orig_idx6 ignored", morale_skill_shape_index(915319, 6, 0), -1);
    check_int("orig_idx-1 ignored", morale_skill_shape_index(915319, -1, 0), -1);
    check_int("orig_idx5 will kept", morale_skill_shape_index(915319, 5, 0), 5);

    // Icon X must match morale_bar_compute divider_x for the same raw morale coordinate:
    // left = enemy/red, right = player/blue; rising player morale moves divider LEFT.
    morale_bar_compute(10000, 10000, 20000, 1136, &geom);
    check_float("icon_x neutral==divider", morale_skill_icon_x(20000, 10000), geom.divider_x);
    check_float("icon_x field max = left edge", morale_skill_icon_x(20000, 20000), 32.0f);
    check_float("icon_x field 0 = right edge", morale_skill_icon_x(20000, 0), 607.0f);
    morale_bar_compute(1600, 1600, 20000, 1136, &geom);
    check_float("icon_x ally thr==divider", morale_skill_icon_x(20000, 1600), geom.divider_x);
    check_float("icon_x clamp hi", morale_skill_icon_x(20000, 99999), 32.0f);
    check_float("icon_x clamp lo", morale_skill_icon_x(20000, -5), 607.0f);
    check_float("icon_x max0 ->32", morale_skill_icon_x(0, 100), 32.0f);
    check_float("icon_x maxneg ->32", morale_skill_icon_x(-1, 100), 32.0f);
    // Directionality: a higher ally field sits further LEFT (closer to centre) than a lower one.
    check_int("icon_x ally higher thr sits left", morale_skill_icon_x(20000, 16000) < morale_skill_icon_x(20000, 1600), 1);

    // Ready: non-strict inequalities at the exact threshold.
    check_int("ready ally eq", morale_skill_ready(10000, 20000, 1, 10000), 1);
    check_int("ready ally below", morale_skill_ready(9999, 20000, 1, 10000), 0);
    check_int("ready ally above", morale_skill_ready(10001, 20000, 1, 10000), 1);
    check_int("ready enemy eq", morale_skill_ready(10000, 20000, 0, 10000), 1);
    check_int("ready enemy above-field", morale_skill_ready(10001, 20000, 0, 10000), 0);
    check_int("ready enemy below-field", morale_skill_ready(9999, 20000, 0, 10000), 1);
    check_int("ready max0", morale_skill_ready(0, 0, 1, 0), 0);
    check_int("ready cur clamped hi ally", morale_skill_ready(99999, 20000, 1, 20000), 1);
    check_int("ready cur clamped lo enemy", morale_skill_ready(-5, 20000, 0, 0), 1);

    // Tick CD: strict beyond-field only, equality does not tick, floored at 0.
    check_int("tick ally beyond", morale_skill_tick_cd(10001, 1, 10000, 3), 2);
    check_int("tick ally eq holds", morale_skill_tick_cd(10000, 1, 10000, 3), 3);
    check_int("tick ally below holds", morale_skill_tick_cd(9999, 1, 10000, 3), 3);
    check_int("tick enemy beyond", morale_skill_tick_cd(9999, 0, 10000, 3), 2);
    check_int("tick enemy eq holds", morale_skill_tick_cd(10000, 0, 10000, 3), 3);
    check_int("tick enemy above holds", morale_skill_tick_cd(10001, 0, 10000, 3), 3);
    check_int("tick zero stays zero", morale_skill_tick_cd(20000, 1, 0, 0), 0);
    check_int("tick one to zero", morale_skill_tick_cd(20000, 1, 0, 1), 0);

    // 2단계 turn scenario: player-party turn start does NOT finalize pending (and does not tick
    // CDs); enemy-party turn start finalizes pending -> cur, THEN both colors tick inside interval.
    {
      int disp = 5000, pend = 15000;
      check_int("turn player start keeps displayed", morale_turn_finalize_pending(disp, pend, 0), 5000);
      check_int("turn player start leaves pending", pend, 15000);
      disp = morale_turn_finalize_pending(disp, pend, 1);
      check_int("turn enemy start finalizes pending", disp, 15000);
      check_int("turn enemy tick ally inside interval", morale_skill_tick_cd(disp, 1, 10000, 3), 2);
      check_int("turn enemy tick ally at field holds", morale_skill_tick_cd(disp, 1, 15000, 3), 3);
      check_int("turn enemy tick enemy inside interval", morale_skill_tick_cd(disp, 0, 18000, 2), 1);
      check_int("turn enemy tick enemy at field holds", morale_skill_tick_cd(disp, 0, 15000, 2), 2);
      check_int("turn enemy tick cd0 stays 0", morale_skill_tick_cd(disp, 1, 10000, 0), 0);
    }

    // Buff arrows: symmetric up/down with 5pt hysteresis; debuff_zero suppresses down side.
    morale_buff_arrow_states(100, 0, 0, &es, &as);
    check_int("buff neutral enemy", es, 0); check_int("buff neutral ally", as, 0);
    morale_buff_arrow_states(105, 0, 0, &es, &as);
    check_int("buff ally-up enemy down", es, 2); check_int("buff ally-up ally", as, 1);
    morale_buff_arrow_states(104, 0, 0, &es, &as);
    check_int("buff 104 enemy", es, 0); check_int("buff 104 ally", as, 0);
    morale_buff_arrow_states(95, 0, 0, &es, &as);
    check_int("buff enemy-up enemy", es, 1); check_int("buff enemy-up ally down", as, 2);
    morale_buff_arrow_states(200, 0, 1, &es, &as);
    check_int("buff debuff_zero enemy", es, 0); check_int("buff debuff_zero ally up", as, 1);
    morale_buff_arrow_states(0, 0, 1, &es, &as);
    check_int("buff debuff_zero enemy up", es, 1); check_int("buff debuff_zero ally", as, 0);
    morale_buff_arrow_states(114, 10, 0, &es, &as);
    check_int("buff trigger10 at114 enemy", es, 0); check_int("buff trigger10 at114 ally", as, 0);
    morale_buff_arrow_states(115, 10, 0, &es, &as);
    check_int("buff trigger10 at115 ally", as, 1); check_int("buff trigger10 at115 enemy", es, 2);
    morale_buff_arrow_states(84, 10, 0, &es, &as);
    check_int("buff trigger10 at84 enemy", es, 1);
    morale_buff_arrow_states(85, 10, 0, &es, &as);
    check_int("buff trigger10 at85 enemy", es, 1);
    morale_buff_arrow_states(86, 10, 0, &es, &as);
    check_int("buff trigger10 at86 enemy", es, 0);
  }

  // r7u92/r7u94 label Y bias routing + large 124px card metrics (19/16/16).
  {
    float ny, dy, sy, pitch;
    int nl, en;
    check_float("r7u92 label Y bias = 5.3", MORALE_POPUP_LABEL_Y_BIAS, 5.3f);
    check_int("label bias align1 top-left", morale_popup_label_uses_y_bias(1), 1);
    check_int("label bias align2 top-centre", morale_popup_label_uses_y_bias(2), 1);
    check_int("label bias align3 top-right", morale_popup_label_uses_y_bias(3), 1);
    check_int("label bias align4 centre", morale_popup_label_uses_y_bias(4), 0);
    check_int("label bias align5 centre", morale_popup_label_uses_y_bias(5), 0);
    check_int("label bias align6 centre", morale_popup_label_uses_y_bias(6), 0);

    for (nl = 1; nl <= 2; nl++) {
      float y = 540.0f, h = 124.0f;
      float card_sy = h / 108.0f;
      float top_border = y + 10.0f * card_sy;
      float bright_border = y + 92.0f * card_sy;
      float title_top, title_bot, stat_top, stat_bot, desc_top, desc_bot, gap_stat, gap_title;
      morale_popup_card_y_metrics(y, h, 19, 16, 16, nl, &ny, &dy, &sy, &pitch);
      title_top = ny + 0.10f * 19.0f;
      title_bot = ny + 0.90f * 19.0f;
      stat_top = sy + 0.10f * 16.0f;
      stat_bot = sy + 0.90f * 16.0f;
      desc_top = dy + 0.10f * 16.0f;
      desc_bot = dy + (float)(nl - 1) * pitch + 0.90f * 16.0f;
      gap_title = desc_top - title_bot;
      gap_stat = stat_top - desc_bot;
      check_float("card124 name_y = y+14.5*sy", ny, y + 14.5f * card_sy);
      check_float("card124 stat_y = y+92*sy-4-16", sy, y + 92.0f * card_sy - 4.0f - 16.0f);
      check_float("card124 desc pitch = fs+4", pitch, 20.0f);
      check_int("card124 title ink below top border", title_top > top_border + 0.01f ? 1 : 0, 1);
      check_int("card124 title inside title band", title_top > y + 10.0f * card_sy && title_bot < y + 36.0f * card_sy ? 1 : 0, 1);
      check_int("card124 status ink above bright bottom border", stat_bot < bright_border ? 1 : 0, 1);
      check_int("card124 desc/title no overlap", gap_title > 2.0f ? 1 : 0, 1);
      check_int("card124 desc/status >=6px", gap_stat >= 6.0f - 0.01f ? 1 : 0, 1);
      check_int("card124 desc/status no overlap", desc_bot < stat_top ? 1 : 0, 1);
      check_int("card124 title above status", title_bot < stat_top ? 1 : 0, 1);
    }

    for (en = 0; en < 2; en++) {
      float x = 330.0f, y = 540.0f, w = 292.0f, h = 124.0f;
      float card_sy = h / 108.0f;
      float box_r = x + 91.0f * (w / 306.0f);
      float box_t = y + 16.0f * card_sy;
      float box_b = y + 91.0f * card_sy;
      float max_icon = (74.0f * card_sy - 6.0f < 64.0f) ? (74.0f * card_sy - 6.0f) : 64.0f;
      morale_popup_card_geom cg;
      morale_popup_card_geom_compute(x, y, w, h, en, &cg);
      check_int("card124 fs name=19", cg.fs_name, 19);
      check_int("card124 fs desc=16", cg.fs_desc, 16);
      check_int("card124 fs stat=16", cg.fs_stat, 16);
      check_int("card124 max_desc_lines=2", cg.max_desc_lines, 2);
      check_int("card124 sym_sz=44", (int)(cg.sym_sz + 0.5f), 44);
      check_int("card124 stamp_w=90", (int)(cg.stamp_w + 0.5f), 90);
      check_float("card text tx", cg.tx, x + 96.0f);
      check_float("card text tw", cg.tw, 186.0f);
      check_int("card text clears right inner border",
                cg.tx + cg.tw <= x + 297.0f * (w / 306.0f) ? 1 : 0, 1);
      check_int("card icon inside box horizontally",
                cg.icon_x >= x + 16.0f * (w / 306.0f) - 0.01f && cg.icon_x + cg.icon_sz <= box_r + 0.01f ? 1 : 0, 1);
      check_int("card icon inside box vertically",
                cg.icon_y >= box_t - 0.01f && cg.icon_y + cg.icon_sz <= box_b + 0.01f ? 1 : 0, 1);
      check_float("card icon centre x", cg.icon_cx, x + 50.7f);
      check_float("card icon centre y", cg.icon_cy, y + 53.5f * card_sy);
      check_int("card icon size fits box", cg.icon_sz <= max_icon + 0.01f ? 1 : 0, 1);
      check_float("card sym x in box", cg.sym_x, x + 15.0f);
      check_float("card sym y in box", cg.sym_y, y + 16.0f * card_sy);
      check_int("card sym inside box",
                cg.sym_x >= x + 14.99f && cg.sym_x + cg.sym_sz <= box_r + 0.01f &&
                        cg.sym_y >= box_t - 0.01f && cg.sym_y + cg.sym_sz <= box_b + 0.01f
                    ? 1
                    : 0,
                1);
      {
        float ink_bottom = cg.stamp_y + cg.stamp_h * (en ? (24.0f / 31.0f) : (23.0f / 30.0f));
        check_int("card stamp shown h>=78", cg.stamp_show, 1);
        check_float("card stamp centred on icon box x", cg.stamp_x + cg.stamp_w * 0.5f, x + 50.7f);
        check_int("card stamp ink above box bottom line", ink_bottom <= box_b + 0.01f ? 1 : 0, 1);
        check_int("card stamp ink not near top", ink_bottom > box_t + 12.0f ? 1 : 0, 1);
      }
    }

    // Long card names shrink to fit the 186px text cell (918315 "방벽의 의지 (화/수/풍/광)").
    {
      static const char *long_name = "방벽의 의지 (화/수/풍/광)";
      int nfs = morale_popup_fit_name_font(long_name, 19, 186.0f);
      check_int("card name fit 918315 fs=14", nfs, 14);
      check_int("card name fit 918315 width<=186",
                morale_text_width(long_name, (float)nfs) <= 186.0f + 0.01f ? 1 : 0, 1);
      check_int("card name fit short unchanged", morale_popup_fit_name_font("화염", 19, 186.0f), 19);
      check_int("card name fit clamp min 13", morale_popup_fit_name_font(long_name, 19, 100.0f), 13);
    }

    // Legacy compact branch (h=103) keeps its old 15/12/13 scale and non-overlapping metrics.
    {
      morale_popup_card_geom cg;
      float y = 540.0f, h = 103.0f;
      morale_popup_card_geom_compute(18.0f, y, 292.0f, h, 1, &cg);
      check_int("card103 fs name=15", cg.fs_name, 15);
      check_int("card103 fs desc=12", cg.fs_desc, 12);
      check_int("card103 fs stat=13", cg.fs_stat, 13);
      check_int("card103 max_desc_lines=2", cg.max_desc_lines, 2);
      morale_popup_card_y_metrics(y, h, 15, 12, 13, 2, &ny, &dy, &sy, &pitch);
      check_float("card103 pitch=16", pitch, 16.0f);
      check_int("card103 desc/status no overlap", dy + pitch + 0.90f * 12.0f < sy + 0.10f * 13.0f ? 1 : 0, 1);
      check_int("card103 title above status", ny + 0.90f * 15.0f < sy + 0.10f * 13.0f ? 1 : 0, 1);
    }
  }

  // ---- CoW gambit pure logic (Types 1..5, 8 HP Lock, 8003 initial HP 20%, non-CoW isolation) ----
  {
    morale_gambit_state st;
    int32_t ids[4];
    int64_t d;

    // Type 1: 4001 DEF -25 / SPR -25; 4002 ATK -25 (MAG untouched).
    ids[0] = 4001;
    morale_gambit_init(&st, ids, 1);
    check_int("gambit 4001 active", st.active, 1);
    check_int("gambit 4001 DEF -25", st.party_stat_pct[1], -25);
    check_int("gambit 4001 SPR -25", st.party_stat_pct[3], -25);
    check_int("gambit 4001 ATK 0", st.party_stat_pct[0], 0);
    check_int("gambit 4001 stat DEF 1000->750", (int)morale_gambit_apply_party_stat(&st, 1, 1000), 750);
    check_int("gambit 4001 stat SPR 1000->750", (int)morale_gambit_apply_party_stat(&st, 3, 1000), 750);
    check_int("gambit 4001 stat ATK 1000->1000", (int)morale_gambit_apply_party_stat(&st, 0, 1000), 1000);
    check_int("gambit type1 float 1->0 (no floor)", (int)morale_gambit_apply_party_stat(&st, 1, 1), 0);
    check_int("gambit type1 float 3->2", (int)morale_gambit_apply_party_stat(&st, 1, 3), 2);
    check_float("gambit type1 scale -25 = 0.75", morale_gambit_party_stat_scale(-25), 0.75f);
    check_int("gambit stat val<=0 kept", (int)morale_gambit_apply_party_stat(&st, 1, 0), 0);
    check_int("gambit stat neg val kept", (int)morale_gambit_apply_party_stat(&st, 1, -5), -5);

    ids[0] = 4002;
    morale_gambit_init(&st, ids, 1);
    check_int("gambit 4002 ATK -25", st.party_stat_pct[0], -25);
    check_int("gambit 4002 DEF 0", st.party_stat_pct[1], 0);
    check_int("gambit 4002 ATK 1000->750", (int)morale_gambit_apply_party_stat(&st, 0, 1000), 750);

    // Type 2: 2002 -50, 2006 -150, stacking.
    ids[0] = 2002;
    morale_gambit_init(&st, ids, 1);
    check_int("gambit 2002 elem -50", st.party_elem_add, -50);
    check_int("gambit 2002 elem 100->50", morale_gambit_apply_party_elem(&st, 100), 50);
    ids[0] = 2004; morale_gambit_init(&st, ids, 1);
    check_int("gambit 2004 elem -25", st.party_elem_add, -25);
    ids[0] = 2005; morale_gambit_init(&st, ids, 1);
    check_int("gambit 2005 elem -75", st.party_elem_add, -75);
    ids[0] = 2007; morale_gambit_init(&st, ids, 1);
    check_int("gambit 2007 elem -100", st.party_elem_add, -100);
    ids[0] = 2006; morale_gambit_init(&st, ids, 1);
    check_int("gambit 2006 elem -150", st.party_elem_add, -150);
    check_int("gambit 2006 elem 100->-50", morale_gambit_apply_party_elem(&st, 100), -50);
    ids[0] = 2002; ids[1] = 2006;
    morale_gambit_init(&st, ids, 2);
    check_int("gambit 2002+2006 elem -200", st.party_elem_add, -200);
    check_int("gambit 2002+2006 elem 100->-100", morale_gambit_apply_party_elem(&st, 100), -100);

    // Type 3: 3001 -100 all ailments, clamp [-100, 100].
    ids[0] = 3001;
    morale_gambit_init(&st, ids, 1);
    check_int("gambit 3001 status -100", st.party_status_add, -100);
    check_int("gambit 3001 status 100->0", morale_gambit_apply_party_status(&st, 100), 0);
    check_int("gambit 3001 status 50->-50", morale_gambit_apply_party_status(&st, 50), -50);
    check_int("gambit 3001 status -50->-100", morale_gambit_apply_party_status(&st, -50), -100);
    check_int("gambit 3001 status 150->50 (no upper clamp)", morale_gambit_apply_party_status(&st, 150), 50);
    check_int("gambit 3001 status 250->150 (no upper clamp)", morale_gambit_apply_party_status(&st, 250), 150);
    check_int("gambit 3001 status -250->-100 clamp", morale_gambit_apply_party_status(&st, -250), -100);

    // Type 4: 4003 chain cap 400.
    ids[0] = 4003;
    morale_gambit_init(&st, ids, 1);
    check_int("gambit 4003 chain cap 400", st.chain_cap_pct, 400);
    check_int("gambit 4003 display rate 200->100", (int)morale_gambit_chain_display_rate(&st, 1, 200), 100);
    check_int("gambit 4003 display rate 0", (int)morale_gambit_chain_display_rate(&st, 1, 0), 0);
    check_int("gambit 4003 display rate 50", (int)morale_gambit_chain_display_rate(&st, 1, 50), 50);
    check_int("gambit 4003 display rate 100", (int)morale_gambit_chain_display_rate(&st, 1, 100), 100);
    check_int("gambit 4003 display rate 400->100", (int)morale_gambit_chain_display_rate(&st, 1, 400), 100);
    check_int("gambit 4003 enemy display unchanged", (int)morale_gambit_chain_display_rate(&st, 0, 200), 200);
    check_int("gambit 4003 decHp bonus +100", morale_gambit_chain_damage_bonus(&st), 100);
    ids[0] = 4001;
    morale_gambit_init(&st, ids, 1);
    check_int("gambit non-4003 chain cap 0", st.chain_cap_pct, 0);
    check_int("gambit non-4003 display unchanged", (int)morale_gambit_chain_display_rate(&st, 1, 200), 200);
    check_int("gambit non-4003 decHp bonus 0", morale_gambit_chain_damage_bonus(&st), 0);

    // Type 5: 5000 party healing -50%.
    ids[0] = 5000;
    morale_gambit_init(&st, ids, 1);
    check_int("gambit 5000 heal pct -50", st.party_heal_pct, -50);
    check_float("gambit 5000 heal scale 0.5", morale_gambit_heal_scale(-50), 0.5f);
    check_float("gambit heal scale clamps pct<-100 to 0", morale_gambit_heal_scale(-150), 0.0f);
    check_int("gambit 5000 heal 1000->500", (int)morale_gambit_apply_party_heal(&st, 1000), 500);
    check_int("gambit 5000 heal 1->0", (int)morale_gambit_apply_party_heal(&st, 1), 0);
    check_int("gambit 5000 heal 3->1 (float trunc)", (int)morale_gambit_apply_party_heal(&st, 3), 1);
    check_int("gambit 5000 heal 0 kept", (int)morale_gambit_apply_party_heal(&st, 0), 0);
    check_int("gambit 5000 heal neg kept", (int)morale_gambit_apply_party_heal(&st, -100), -100);

    // Type 8 single-tier 8001 (50%): trigger turn 1, held same turn, released next turn.
    {
      int a = 1, b = 2;
      ids[0] = 8001;
      morale_gambit_init(&st, ids, 1);
      check_int("gambit 8001 hp_lock 50", st.hp_lock_cnt == 1 && st.hp_lock_pcts[0] == 50, 1);
      check_int("gambit 8001 no lock below threshold", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 1000, 1000, 300), 300);
      check_int("gambit 8001 trigger clamps to 500hp", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 700, 1000, 400), 200);
      check_int("gambit 8001 triggered flag", st.enemy_slots[0].triggered_this_turn, 1);
      check_int("gambit 8001 same turn second hit 0", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 500, 1000, 100), 0);
      check_int("gambit 8001 slot isolation", (int)morale_gambit_clamp_enemy_dmg(&st, &b, 1000, 1000, 300), 300);
      morale_gambit_on_turn_advance(&st);
      check_int("gambit 8001 turn advance idx=1", st.enemy_slots[0].next_idx, 1);
      check_int("gambit 8001 turn advance reset", st.enemy_slots[0].triggered_this_turn, 0);
      check_int("gambit 8001 next turn can kill", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 500, 1000, 1000), 1000);
    }

    // Type 8 two-tier 8013 (70%/30%).
    {
      int a = 1;
      ids[0] = 8013;
      morale_gambit_init(&st, ids, 1);
      check_int("gambit 8013 2 tiers", st.hp_lock_cnt == 2 && st.hp_lock_pcts[0] == 70 && st.hp_lock_pcts[1] == 30, 1);
      check_int("gambit 8013 turn1 clamp 700", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 1000, 1000, 900), 300);
      check_int("gambit 8013 turn1 hold", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 700, 1000, 500), 0);
      morale_gambit_on_turn_advance(&st);
      check_int("gambit 8013 turn2 idx=1", st.enemy_slots[0].next_idx, 1);
      check_int("gambit 8013 turn2 clamp 300", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 700, 1000, 900), 400);
      check_int("gambit 8013 turn2 hold", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 300, 1000, 100), 0);
      morale_gambit_on_turn_advance(&st);
      check_int("gambit 8013 turn3 idx=2", st.enemy_slots[0].next_idx, 2);
      check_int("gambit 8013 turn3 kill allowed", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 300, 1000, 300), 300);
    }

    // Type 8 HP Lock with post-chain final damage (hplock_final_dmg attach):
    // 8001 50% lock, max 1000, cur 700, base 400 + chain 100% -> final 800 -> clamped 200 -> HP 500 kept.
    {
      int a = 1;
      int64_t cur_hp = 700, max_hp = 1000, base_dmg = 400, chain_pct = 100;
      int64_t chain_final = base_dmg + base_dmg * chain_pct / 100;
      int64_t clamped;
      ids[0] = 8001;
      morale_gambit_init(&st, ids, 1);
      check_int("gambit hplock chain final dmg 800", (int)chain_final, 800);
      clamped = morale_gambit_clamp_enemy_dmg(&st, &a, cur_hp, max_hp, chain_final);
      check_int("gambit hplock chain final clamp 200", (int)clamped, 200);
      cur_hp -= clamped;
      check_int("gambit hplock chain final hp stays 500", (int)cur_hp, 500);
      check_int("gambit hplock chain same-turn hold 0", (int)morale_gambit_clamp_enemy_dmg(&st, &a, cur_hp, 1000, 500), 0);
    }

    // 8013 70%/30% multi-tier with chain overkill: turn1 cur 1000 + chain final 1600 -> 700;
    // turn2 cur 700 + chain final 1400 -> 300; turn3 kill allowed.
    {
      int a = 1;
      int64_t cur_hp = 1000;
      int64_t clamped;
      ids[0] = 8013;
      morale_gambit_init(&st, ids, 1);
      clamped = morale_gambit_clamp_enemy_dmg(&st, &a, cur_hp, 1000, 1600);
      check_int("gambit 8013 chain turn1 overkill clamp 300", (int)clamped, 300);
      cur_hp -= clamped;
      check_int("gambit 8013 chain turn1 hp 700", (int)cur_hp, 700);
      check_int("gambit 8013 chain turn1 hold", (int)morale_gambit_clamp_enemy_dmg(&st, &a, cur_hp, 1000, 500), 0);
      morale_gambit_on_turn_advance(&st);
      clamped = morale_gambit_clamp_enemy_dmg(&st, &a, cur_hp, 1000, 1400);
      check_int("gambit 8013 chain turn2 overkill clamp 400", (int)clamped, 400);
      cur_hp -= clamped;
      check_int("gambit 8013 chain turn2 hp 300", (int)cur_hp, 300);
      check_int("gambit 8013 chain turn2 hold", (int)morale_gambit_clamp_enemy_dmg(&st, &a, cur_hp, 1000, 100), 0);
      morale_gambit_on_turn_advance(&st);
      check_int("gambit 8013 chain turn3 kill allowed", (int)morale_gambit_clamp_enemy_dmg(&st, &a, cur_hp, 1000, 300), 300);
    }

    // Type 8 three-tier 8007 (75%/50%/25%).
    {
      int a = 1;
      ids[0] = 8007;
      morale_gambit_init(&st, ids, 1);
      check_int("gambit 8007 3 tiers", st.hp_lock_cnt == 3 && st.hp_lock_pcts[0] == 75 && st.hp_lock_pcts[1] == 50 &&
                                            st.hp_lock_pcts[2] == 25, 1);
      check_int("gambit 8007 turn1 clamp 750", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 1000, 1000, 900), 250);
      check_int("gambit 8007 turn1 hold", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 750, 1000, 100), 0);
      morale_gambit_on_turn_advance(&st);
      check_int("gambit 8007 turn2 clamp 500", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 750, 1000, 500), 250);
      morale_gambit_on_turn_advance(&st);
      check_int("gambit 8007 turn3 clamp 250", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 500, 1000, 500), 250);
      morale_gambit_on_turn_advance(&st);
      check_int("gambit 8007 turn4 kill allowed", (int)morale_gambit_clamp_enemy_dmg(&st, &a, 250, 1000, 250), 250);
    }

    // 8003: party initial HP 20% (one-shot flag) + enemy 50% lock.
    ids[0] = 8003;
    morale_gambit_init(&st, ids, 1);
    check_int("gambit 8003 init hp pct 20", st.party_init_hp_pct, 20);
    check_int("gambit 8003 init hp done 0", st.party_init_hp_done, 0);
    check_int("gambit 8003 init hp 1000->200", (int)morale_gambit_init_hp_value(&st, 1000), 200);
    check_int("gambit 8003 init hp min 1", (int)morale_gambit_init_hp_value(&st, 1), 1);
    check_int("gambit 8003 lock 50", st.hp_lock_cnt == 1 && st.hp_lock_pcts[0] == 50, 1);
    {
      int64_t t = 0;
      check_int("gambit 8003 full hp applies", morale_gambit_should_set_init_hp(&st, 1000, 1000, &t), 1);
      check_int("gambit 8003 full target 200", (int)t, 200);
      t = 0;
      check_int("gambit 8003 hurt hp applies", morale_gambit_should_set_init_hp(&st, 1000, 500, &t), 1);
      check_int("gambit 8003 hurt target 200", (int)t, 200);
      check_int("gambit 8003 below target skipped", morale_gambit_should_set_init_hp(&st, 1000, 150, &t), 0);
      check_int("gambit 8003 dead skipped", morale_gambit_should_set_init_hp(&st, 1000, 0, &t), 0);
    }

    // S1..S35 CoW mission detection: all 175 served missions active, 15 non-CoW morale entries inactive.
    {
      static const int non_cow[15] = {9630601, 9630602, 9630603, 9630701, 9630702, 9630703,
                                      10320301, 10320302, 99420101, 99420102,
                                      71000101, 71000102, 71000103, 71000104, 71000105};
      int i, n_entries = (int)(sizeof(kMoraleMissions) / sizeof(kMoraleMissions[0]));
      int active_cnt = 0;
      for (i = 0; i < n_entries; i++) {
        int mid = (int)kMoraleMissions[i].mission_id;
        int j, expect_inactive = 0;
        for (j = 0; j < 15; j++)
          if (non_cow[j] == mid) expect_inactive = 1;
        check_int("cow active matches kMoraleMissions", morale_cow_active_mission(mid), expect_inactive ? 0 : 1);
        if (morale_cow_active_mission(mid)) active_cnt++;
      }
      check_int("cow active 175 served missions", active_cnt, 175);
      check_int("cow active S1 served 98000018", morale_cow_active_mission(98000018), 1);
      check_int("cow active S2 71010101", morale_cow_active_mission(71010101), 1);
      check_int("cow active S35 95290105", morale_cow_active_mission(95290105), 1);
      check_int("cow active JP chronicle 71000101 off", morale_cow_active_mission(71000101), 0);
      check_int("cow active normal 10320301 off", morale_cow_active_mission(10320301), 0);
      check_int("cow cur area 98000018->9530", morale_cow_cur_area(98000018), 9530);
      check_int("cow cur area 71010101->9531", morale_cow_cur_area(71010101), 9531);
      check_int("cow cur area 71020103->7102", morale_cow_cur_area(71020103), 7102);
    }

    // cow_gambit_sync.txt parser: normal / empty ids / area mismatch / corrupt.
    {
      int32_t sid[16];
      int season = -1, area = -1, cnt = -1;
      check_int("sync parse normal",
                morale_parse_cow_gambit_sync("season=3;area=7102;ids=4001,4002,5000\r\n", &season, &area, sid, 16, &cnt),
                0);
      check_int("sync normal season", season, 3);
      check_int("sync normal area", area, 7102);
      check_int("sync normal cnt", cnt, 3);
      check_int("sync normal id0", (int)sid[0], 4001);
      check_int("sync normal id2", (int)sid[2], 5000);
      check_int("sync area matches cur area", area == morale_cow_cur_area(71020101), 1);
      check_int("sync area mismatch detected", area == morale_cow_cur_area(71030101), 0);

      check_int("sync parse empty ids",
                morale_parse_cow_gambit_sync("season=1;area=9530;ids=\n", &season, &area, sid, 16, &cnt), 0);
      check_int("sync empty cnt", cnt, 0);
      check_int("sync empty area", area, 9530);
      check_int("sync empty matches 98000018 area", area == morale_cow_cur_area(98000018), 1);

      check_int("sync corrupt garbage", morale_parse_cow_gambit_sync("garbage", &season, &area, sid, 16, &cnt), -1);
      check_int("sync corrupt empty", morale_parse_cow_gambit_sync("", &season, &area, sid, 16, &cnt), -1);
      check_int("sync corrupt bad season",
                morale_parse_cow_gambit_sync("season=x;area=9530;ids=", &season, &area, sid, 16, &cnt), -1);
      check_int("sync corrupt trailing comma",
                morale_parse_cow_gambit_sync("season=1;area=9530;ids=4001,", &season, &area, sid, 16, &cnt), -1);
      check_int("sync corrupt double comma",
                morale_parse_cow_gambit_sync("season=1;area=9530;ids=4001,,5000", &season, &area, sid, 16, &cnt), -1);
      check_int("sync corrupt zero id",
                morale_parse_cow_gambit_sync("season=1;area=9530;ids=0", &season, &area, sid, 16, &cnt), -1);
      check_int("sync corrupt negative id",
                morale_parse_cow_gambit_sync("season=1;area=9530;ids=-4001", &season, &area, sid, 16, &cnt), -1);
      check_int("sync corrupt missing area",
                morale_parse_cow_gambit_sync("season=1;ids=4001", &season, &area, sid, 16, &cnt), -1);
      check_int("sync corrupt overflow ids",
                morale_parse_cow_gambit_sync("season=1;area=9530;ids=1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17",
                                             &season, &area, sid, 16, &cnt), -1);
    }

    // enemy_slots: death removal + slot reuse + multi-wave reset.
    {
      int u[18], i, found;
      ids[0] = 8001;
      morale_gambit_init(&st, ids, 1);
      for (i = 0; i < 16; i++) {
        u[i] = i;
        (void)morale_gambit_clamp_enemy_dmg(&st, &u[i], 1000, 1000, 100);
      }
      check_int("slots full 16", st.enemy_slot_cnt, 16);
      check_int("remove unknown slot 0", morale_gambit_remove_enemy_slot(&st, &u[16]), 0);
      check_int("remove dead slot 5", morale_gambit_remove_enemy_slot(&st, &u[5]), 1);
      check_int("remove dead count 15", st.enemy_slot_cnt, 15);
      found = 0;
      for (i = 0; i < st.enemy_slot_cnt; i++)
        if (st.enemy_slots[i].unit_ptr == &u[5]) found = 1;
      check_int("dead slot pointer gone", found, 0);
      check_int("reuse freed slot clamps 500", (int)morale_gambit_clamp_enemy_dmg(&st, &u[16], 1000, 1000, 900), 500);
      check_int("reuse count back 16", st.enemy_slot_cnt, 16);
      check_int("fresh 17th unclamped again", (int)morale_gambit_clamp_enemy_dmg(&st, &u[17], 1000, 1000, 900), 900);
      morale_gambit_reset_enemy_slots(&st);
      check_int("wave reset count 0", st.enemy_slot_cnt, 0);
      check_int("wave reset slot null", st.enemy_slots[0].unit_ptr == NULL ? 1 : 0, 1);
    }

    // max 16 enemy slots: slots 7..16 clamp normally, 17th+ falls back safely unclamped.
    ids[0] = 8001;
    morale_gambit_init(&st, ids, 1);
    {
      int u[18], k;
      for (k = 0; k < 18; k++) {
        u[k] = k;
        (void)morale_gambit_clamp_enemy_dmg(&st, &u[k], 1000, 1000, 100);
      }
      check_int("gambit max 16 enemy slots", st.enemy_slot_cnt, 16);
      for (k = 6; k < 16; k++) {
        int idx = st.enemy_slots[k].next_idx;
        check_int("gambit slot 7..16 usable index", idx == 0 ? 1 : 0, 1);
        check_int("gambit slot 7..16 clamps to 500", (int)morale_gambit_clamp_enemy_dmg(&st, &u[k], 1000, 1000, 900), 500);
      }
      check_int("gambit 17th enemy unclamped", (int)morale_gambit_clamp_enemy_dmg(&st, &u[16], 1000, 1000, 900), 900);
      check_int("gambit 18th enemy unclamped", (int)morale_gambit_clamp_enemy_dmg(&st, &u[17], 1000, 1000, 900), 900);
    }

    // HP cipher decode roundtrip ((c - b) ^ a) and decHp HP Lock integration path.
    {
      static const int64_t plains[] = {1, 200, 123456, 9999999999LL, 0x123456789ALL};
      int k;
      for (k = 0; k < (int)(sizeof(plains) / sizeof(plains[0])); k++) {
        uint64_t a = 0x9e3779b97f4a7c15ULL + (uint64_t)k * 0x100000001b3ULL;
        uint64_t b = 0x1122334455667788ULL ^ (uint64_t)k;
        uint64_t c = b + ((uint64_t)plains[k] ^ a);
        check_int("cipher decode roundtrip", (int)(morale_decode_cipher_i64(a, b, c) - plains[k]), 0);
      }
      // Known vector: a=0x10, b=0x20, c=0x20 + (500 ^ 0x10) -> plaintext 500.
      check_int("cipher known vector 500", (int)morale_decode_cipher_i64(0x10ULL, 0x20ULL, 0x20ULL + (500ULL ^ 0x10ULL)),
                500);
      // decHp integration: decoded cur_hp feeds morale_gambit_clamp_enemy_dmg (8001 locks 1000 max HP at 500).
      ids[0] = 8001;
      morale_gambit_init(&st, ids, 1);
      {
        int dummy = 0x51;
        uint64_t a = 0xabcdef0123456789ULL, b = 0x7777777777777777ULL;
        uint64_t c = b + ((uint64_t)700 ^ a);
        int64_t cur_hp = morale_decode_cipher_i64(a, b, c);
        check_int("cipher decHp decoded hp 700", (int)cur_hp, 700);
        check_int("cipher decHp HP Lock clamp 700->500", (int)morale_gambit_clamp_enemy_dmg(&st, &dummy, cur_hp, 1000, 400), 200);
        check_int("cipher decHp HP Lock triggered", st.enemy_slots[0].triggered_this_turn, 1);
      }
    }

    // Non-CoW (active=0): zeroed state leaves values untouched.
    memset(&st, 0, sizeof st);
    check_int("gambit inactive stat", (int)morale_gambit_apply_party_stat(&st, 1, 1000), 1000);
    check_int("gambit inactive elem", morale_gambit_apply_party_elem(&st, 100), 100);
    check_int("gambit inactive status", morale_gambit_apply_party_status(&st, 50), 50);
    check_int("gambit inactive heal", (int)morale_gambit_apply_party_heal(&st, 1000), 1000);
    check_int("gambit inactive init hp", (int)morale_gambit_init_hp_value(&st, 1000), 0);
    check_int("gambit inactive lock dmg", (int)morale_gambit_clamp_enemy_dmg(&st, (void *)&d, 1000, 1000, 900), 900);
    morale_gambit_init(&st, NULL, 0);
    check_int("gambit init NULL inactive", st.active, 0);
    check_int("gambit inactive general dmg", (int)(d = 777), 777);
  }

  // GL Grandis (op 1014) limited skill table, multicast block logic, and AoE/W-cast use tracking.
  {
    size_t i, n = sizeof(MORALE_LIMITED_SKILLS) / sizeof(MORALE_LIMITED_SKILLS[0]);
    morale_use_slot slots[8];
    int unit_a = 1, unit_b = 2;
    int used = 0, lim = 0;

    check_int("limited skills count 320", (int)n, 320);
    for (i = 1; i < n; i++) {
      if (MORALE_LIMITED_SKILLS[i - 1].skill_id >= MORALE_LIMITED_SKILLS[i].skill_id) {
        printf("FAIL MORALE_LIMITED_SKILLS not strictly sorted at %u\n", (unsigned)i);
        g_fail++;
        break;
      }
    }
    check_int("limited lookup 908609 (1014-only)", morale_limited_skill_limit(908609u), 1);
    check_int("limited lookup 917062 (enemy AoE)", morale_limited_skill_limit(917062u), 1);
    check_int("limited lookup 917872", morale_limited_skill_limit(917872u), 1);
    check_int("limited lookup 913425 (limit=2)", morale_limited_skill_limit(913425u), 2);
    check_int("limited lookup 913706 (limit=3)", morale_limited_skill_limit(913706u), 3);
    check_int("limited lookup non-limited", morale_limited_skill_limit(100001u), 0);

    check_int("blocked non-limited", morale_limited_skill_is_blocked(0, 5, 5), 0);
    check_int("blocked limit=1 used=0 q=0", morale_limited_skill_is_blocked(1, 0, 0), 0);
    check_int("blocked limit=1 used=0 q=1", morale_limited_skill_is_blocked(1, 0, 1), 1);
    check_int("blocked limit=2 used=1 q=0", morale_limited_skill_is_blocked(2, 1, 0), 0);
    check_int("blocked limit=2 used=1 q=1", morale_limited_skill_is_blocked(2, 1, 1), 1);
    check_int("blocked limit=3 used=1 q=1", morale_limited_skill_is_blocked(3, 1, 1), 0);
    check_int("blocked limit=3 used=1 q=2", morale_limited_skill_is_blocked(3, 1, 2), 1);

    check_int("record target_idx 0", morale_use_count_should_record(0), 1);
    check_int("skip target_idx 1", morale_use_count_should_record(1), 0);
    check_int("skip target_idx -1", morale_use_count_should_record(-1), 0);

    memset(slots, 0, sizeof slots);
    // 917062 enemy AoE (3 enemies, limit=1): target_idx=0 locks immediately, 1 & 2 ignored.
    check_int("917062 idx0 locks", morale_use_record(slots, 8, &unit_a, 917062, 1, 0, &used, &lim), 1);
    check_int("917062 used=1", used, 1);
    check_int("917062 lim=1", lim, 1);
    check_int("917062 idx1 skipped", morale_use_record(slots, 8, &unit_a, 917062, 1, 1, &used, &lim), 0);
    check_int("917062 idx2 skipped", morale_use_record(slots, 8, &unit_a, 917062, 1, 2, &used, &lim), 0);
    check_int("917062 total used still 1", morale_use_get(slots, 8, &unit_a, 917062), 1);
    check_int("917062 other unit still 0", morale_use_get(slots, 8, &unit_b, 917062), 0);

    // W-cast limit=2 AoE skill: cast 1 (idx 0,1,2) -> used=1; cast 2 (idx 0,1,2) -> used=2 & lock.
    check_int("wcast1 idx0 no lock", morale_use_record(slots, 8, &unit_a, 913425, 2, 0, &used, &lim), 0);
    check_int("wcast1 idx1 skip", morale_use_record(slots, 8, &unit_a, 913425, 2, 1, &used, &lim), 0);
    check_int("wcast1 idx2 skip", morale_use_record(slots, 8, &unit_a, 913425, 2, 2, &used, &lim), 0);
    check_int("wcast1 used=1", morale_use_get(slots, 8, &unit_a, 913425), 1);
    check_int("wcast2 idx0 locks", morale_use_record(slots, 8, &unit_a, 913425, 2, 0, &used, &lim), 1);
    check_int("wcast2 idx1 skip", morale_use_record(slots, 8, &unit_a, 913425, 2, 1, &used, &lim), 0);
    check_int("wcast2 used=2", morale_use_get(slots, 8, &unit_a, 913425), 2);

    // Grandis op 1014 alias canonicalization (all 10 aliases -> param_skill_id).
    {
      uint32_t k918109 = morale_limited_skill_key(918109u);
      uint32_t k918111 = morale_limited_skill_key(918111u);
      uint32_t k918609 = morale_limited_skill_key(918609u);
      int lim_918109 = morale_limited_skill_limit(918109u);
      int lim_918111 = morale_limited_skill_limit(918111u);
      int used_alias;

      check_int("alias 915812->915793", (int)morale_limited_skill_key(915812u), 915793);
      check_int("alias 917753->917737", (int)morale_limited_skill_key(917753u), 917737);
      check_int("alias 917755->917737", (int)morale_limited_skill_key(917755u), 917737);
      check_int("alias 918109->918107", (int)k918109, 918107);
      check_int("alias 918111->918107", (int)k918111, 918107);
      check_int("alias 918113->918107", (int)morale_limited_skill_key(918113u), 918107);
      check_int("alias 918115->918107", (int)morale_limited_skill_key(918115u), 918107);
      check_int("alias 918289->918286", (int)morale_limited_skill_key(918289u), 918286);
      check_int("alias 918609->908609", (int)k918609, 908609);
      check_int("alias 950337->950338", (int)morale_limited_skill_key(950337u), 950338);
      check_int("alias canonical passthrough", (int)morale_limited_skill_key(918107u), 918107);
      check_int("alias limit 918109 == 2", lim_918109, 2);
      check_int("alias limit 918111 == 2", lim_918111, 2);
      check_int("alias limit 918609 == 1", morale_limited_skill_limit(918609u), 1);

      // 918109 (-> 918107, limit=2) used once: queuing 918111 (-> 918107) once is allowed, twice is blocked.
      memset(slots, 0, sizeof slots);
      check_int("918109 cast1 no lock", morale_use_record(slots, 8, &unit_a, (int)k918109, lim_918109, 0, &used, &lim), 0);
      used_alias = morale_use_get(slots, 8, &unit_a, (int)k918111);
      check_int("918111 sees shared used=1", used_alias, 1);
      check_int("918111 queue 1 allowed", morale_limited_skill_is_blocked(lim_918111, used_alias, 0), 0);
      check_int("918111 queue 2 blocked", morale_limited_skill_is_blocked(lim_918111, used_alias, 1), 1);
      check_int("918111 cast2 locks group", morale_use_record(slots, 8, &unit_a, (int)k918111, lim_918111, 0, &used, &lim), 1);
      check_int("918107 group used=2", morale_use_get(slots, 8, &unit_a, 918107), 2);

      // 918609 (-> 908609, limit=1) used once blocks 908609 immediately.
      check_int("918609 cast1 locks group", morale_use_record(slots, 8, &unit_a, (int)k918609, 1, 0, &used, &lim), 1);
      check_int("908609 blocked after 918609",
                morale_limited_skill_is_blocked(morale_limited_skill_limit(908609u),
                                                morale_use_get(slots, 8, &unit_a, (int)morale_limited_skill_key(908609u)), 0),
                1);
    }
  }

  // #8: In-battle rule caster allowance & pull delta for enemy actions (side==1 type 2/3 are [양측];
  // 101101..101105 = type=2, side=0, cond_cnt=1, cond_first=19 stone resist are [플레이어] only).
  {
    check_int("rule (1,0) player +", morale_rule_delta(1, 0, 0, 0, 30, 1), 30);
    check_int("rule (1,0) enemy -", morale_rule_delta(1, 0, 0, 0, 30, 0), -30);
    check_int("rule (2,1) player +", morale_rule_delta(2, 1, 4, 95, 20, 1), 20);
    check_int("rule (2,1) enemy -", morale_rule_delta(2, 1, 4, 95, 20, 0), -20);
    check_int("rule (3,1) player +", morale_rule_delta(3, 1, 8, 12, 45, 1), 45);
    check_int("rule (3,1) enemy -", morale_rule_delta(3, 1, 8, 12, 45, 0), -45);
    check_int("rule (4,1) player +", morale_rule_delta(4, 1, 0, 0, 14, 1), 14);
    check_int("rule (4,1) enemy skip", morale_rule_delta(4, 1, 0, 0, 14, 0), 0);
    check_int("rule (2,2) player +", morale_rule_delta(2, 2, 1, 14, 16, 1), 16);
    check_int("rule (2,2) enemy skip", morale_rule_delta(2, 2, 1, 14, 16, 0), 0);
    check_int("rule (3,2) player +", morale_rule_delta(3, 2, 1, 2, 28, 1), 28);
    check_int("rule (3,2) enemy skip", morale_rule_delta(3, 2, 1, 2, 28, 0), 0);
    check_int("rule (5,1) enemy -", morale_rule_delta(5, 1, 0, 0, 300, 0), -300);
    check_int("rule 101101 allows player", morale_rule_allows_caster(2, 0, 1, 19, 1), 1);
    check_int("rule 101101 blocks enemy", morale_rule_allows_caster(2, 0, 1, 19, 0), 0);
    check_int("rule 101101 player +", morale_rule_delta(2, 0, 1, 19, 4, 1), 4);
    check_int("rule 101101 enemy skip", morale_rule_delta(2, 0, 1, 19, 4, 0), 0);
    check_int("rule (2,0) all-ailment enemy -", morale_rule_delta(2, 0, 8, 12, 2, 0), -2);
    {
      int ri;
      for (ri = 80; ri <= 84; ri++) {
        const morale_in_rule *rr = &kMoraleInRules[ri];
        uint16_t cf = rr->cond_cnt > 0 ? kMoraleRuleConds[rr->cond_off] : 0;
        check_int("kMoraleInRules[80..84] enemy skip",
                  morale_rule_allows_caster(rr->type, rr->side, rr->cond_cnt, cf, 0), 0);
        check_int("kMoraleInRules[80..84] player allow",
                  morale_rule_allows_caster(rr->type, rr->side, rr->cond_cnt, cf, 1), 1);
      }
    }
  }

  // #8: 0.5s (30-frame) tug-of-war bar ease-out interpolation boundary tests.
  {
    int done = -1;
    check_int("anim tick=0 -> from", morale_bar_anim_value(10000, 12000, 0, 30, &done), 10000);
    check_int("anim tick=0 done=0", done, 0);
    // t=0.5 -> ease-out cubic = 1 - 0.5^3 = 0.875 -> 10000 + 2000 * 0.875 = 11750.
    check_int("anim tick=15 push", morale_bar_anim_value(10000, 12000, 15, 30, &done), 11750);
    check_int("anim tick=15 done=0", done, 0);
    check_int("anim tick=15 pull", morale_bar_anim_value(10000, 8000, 15, 30, &done), 8250);
    check_int("anim tick=15 pull done=0", done, 0);
    check_int("anim tick=dur -> to", morale_bar_anim_value(10000, 12000, 30, 30, &done), 12000);
    check_int("anim tick=dur done=1", done, 1);
    check_int("anim from==to -> to", morale_bar_anim_value(10000, 10000, 5, 30, &done), 10000);
    check_int("anim from==to done=1", done, 1);
    check_int("anim dur=0 snap", morale_bar_anim_value(10000, 12000, 0, 0, &done), 12000);
    check_int("anim dur=0 done=1", done, 1);
  }

  // DC118366-1: Total Morale Gained pre-clamp accumulator + overflow cap.
  {
    int g = 0;
    g = morale_stat_gain_add(g, 500);
    check_int("gain add +500", g, 500);
    g = morale_stat_gain_add(g, 700);
    check_int("gain add +700", g, 1200);
    check_int("gain add negative ignored", morale_stat_gain_add(g, -200), 1200);
    check_int("gain add zero ignored", morale_stat_gain_add(g, 0), 1200);
    check_int("gain cap at 1000000", morale_stat_gain_add(999990, 50), MORALE_STAT_GAIN_CAP);
    check_int("gain cap exact", morale_stat_gain_add(MORALE_STAT_GAIN_CAP, 1), MORALE_STAT_GAIN_CAP);

    check_i64("scale permille 800*1500", morale_scale_permille_i64(800, 1500), 1200);
    check_i64("scale permille negative -> 0", morale_scale_permille_i64(-5, 1500), 0);
    check_i64("scale permille zero permille -> 0", morale_scale_permille_i64(100, 0), 0);
    check_i64("scale permille INT64_MAX*1000", morale_scale_permille_i64(INT64_MAX, 1000), INT64_MAX);
    check_i64("scale permille INT64_MAX*1500 saturates", morale_scale_permille_i64(INT64_MAX, 1500), INT64_MAX);
  }

  // DC118366-2: heal morale charge per-unit once per turn + 1200 turn cap.
  {
    morale_heal_charge_state hc;
    int u[10], i;
    for (i = 0; i < 10; i++) u[i] = i + 1;
    memset(&hc, 0, sizeof hc);
    check_int("heal charge unit1 150", morale_heal_charge_next(&hc, &u[0], 1), 150);
    check_int("heal charge unit1 duplicate", morale_heal_charge_next(&hc, &u[0], 1), 0);
    check_int("heal charge ineligible", morale_heal_charge_next(&hc, &u[1], 0), 0);
    check_int("heal charge null unit", morale_heal_charge_next(&hc, NULL, 1), 0);
    for (i = 1; i < 8; i++) check_int("heal charge add 150", morale_heal_charge_next(&hc, &u[i], 1), 150);
    check_int("heal charge 8 units total 1200", hc.turn_gain, 1200);
    check_int("heal charge 9th capped 0", morale_heal_charge_next(&hc, &u[8], 1), 0);
    check_int("heal charge turn cap stays 1200", hc.turn_gain, 1200);
    morale_heal_charge_reset(&hc);
    check_int("heal charge reset count", hc.count, 0);
    check_int("heal charge reset cap", hc.turn_gain, 0);
    check_int("heal charge reset unit1 150", morale_heal_charge_next(&hc, &u[0], 1), 150);
  }

  // DC118366-4: S31-S34 Echelon 5 ANOTHER scope + Mania/Focus/Chance Time transitions.
  {
    morale_another_state a;
    int ev;
    check_int("another scope S31 E5", morale_another_scope(95250105, 9525), 1);
    check_int("another scope S31 E5 area0", morale_another_scope(95250105, 0), 1);
    check_int("another scope S32 E5", morale_another_scope(95260105, 9526), 1);
    check_int("another scope S33 E5", morale_another_scope(95270105, 9527), 1);
    check_int("another scope S34 E5", morale_another_scope(95280105, 9528), 1);
    check_int("another scope S31 E4 off", morale_another_scope(95250104, 9525), 0);
    check_int("another scope S31 E1 off", morale_another_scope(95250101, 9525), 0);
    check_int("another scope S35 off", morale_another_scope(95290105, 9529), 0);
    check_int("another scope S2 off", morale_another_scope(95300105, 9530), 0);
    check_int("another scope S1 Morgana off", morale_another_scope(98000022, 9530), 0);
    check_int("another scope 7100 off", morale_another_scope(71000105, 7100), 0);

    morale_another_init(&a, 95250105, 9525);
    check_int("another S31 active", a.active, 1);
    check_int("another S31 season", a.season, 31);
    check_int("another S31 tier", a.tier, 5);
    check_int("another S31 threshold 125", a.mania_threshold_pct, 125);
    morale_another_init(&a, 95260105, 9526);
    check_int("another S32 threshold 150", a.mania_threshold_pct, 150);
    morale_another_init(&a, 95270105, 9527);
    check_int("another S33 threshold 175", a.mania_threshold_pct, 175);
    morale_another_init(&a, 95280105, 9528);
    check_int("another S34 active", a.active, 1);
    check_int("another S34 season", a.season, 34);
    check_int("another S34 threshold 200", a.mania_threshold_pct, 200);
    morale_another_init(&a, 95290105, 9529);
    check_int("another S35 inactive", a.active, 0);

    // Non-ANOTHER mission: every transition is a no-op and all multipliers neutral.
    morale_another_init(&a, 95250104, 9525);
    check_int("another E4 inactive", a.active, 0);
    check_int("another E4 turn ev 0", morale_another_on_player_turn(&a, 200, 1), 0);
    check_int("another E4 focus noop", morale_another_add_focus(&a, 100), 0);
    check_int("another E4 boss dead noop", morale_another_on_boss_dead(&a), 0);
    check_int("another E4 enemy stat 1000", morale_another_stat_permille(&a, 0, 0), 1000);
    check_int("another E4 enemy dmg 1000", morale_another_dmg_permille(&a, 0), 1000);

    morale_another_init(&a, 95250105, 9525);
    check_int("another S31 player stat neutral", morale_another_stat_permille(&a, 1, 0), 1000);
    check_int("another S31 enemy pre-mania stat", morale_another_stat_permille(&a, 0, 0), 1000);
    check_int("another S31 turn1 below thresh", morale_another_on_player_turn(&a, 124, 1), 0);
    check_int("another S31 mania state none", a.mania_state, MORALE_ANOTHER_MANIA_NONE);
    ev = morale_another_on_player_turn(&a, 125, 2);
    check_int("another S31 turn2 mania", ev, MORALE_ANOTHER_EVT_MANIA);
    check_int("another S31 mania active", a.mania_state, MORALE_ANOTHER_MANIA_ACTIVE);
    check_int("another S31 enemy atk mania 1500", morale_another_stat_permille(&a, 0, 0), 1500);
    check_int("another S31 enemy def mania 1250", morale_another_stat_permille(&a, 0, 1), 1250);
    check_int("another S31 enemy intl mania 1500", morale_another_stat_permille(&a, 0, 2), 1500);
    check_int("another S31 enemy mnd mania 1250", morale_another_stat_permille(&a, 0, 3), 1250);
    check_int("another S31 player untouched", morale_another_stat_permille(&a, 1, 0), 1000);
    check_int("another S31 stat_idx -1 neutral", morale_another_stat_permille(&a, 0, -1), 1000);
    check_int("another S31 stat_idx 4 neutral", morale_another_stat_permille(&a, 0, 4), 1000);
    check_int("another S31 mania dmg 1000", morale_another_dmg_permille(&a, 0), 1000);

    check_int("another S31 focus add 1", morale_another_add_focus(&a, 20), 1);
    check_int("another S31 focus 20", a.focus_pts, 20);
    check_int("another S31 focus add 2", morale_another_add_focus(&a, 80), 1);
    check_int("another S31 focus pending", a.chance_time_pending, 1);
    check_int("another S31 focus cap", a.focus_pts, 100);
    check_int("another S31 focus add cap", morale_another_add_focus(&a, 50), 1);
    check_int("another S31 focus clamped", a.focus_pts, 100);

    ev = morale_another_on_player_turn(&a, 160, 3);
    check_int("another S31 CT start", ev, MORALE_ANOTHER_EVT_CT_START);
    check_int("another S31 CT active", a.chance_time_active, 1);
    check_int("another S31 CT turns 2", a.chance_time_turns_left, 2);
    check_int("another S31 CT mania off", a.mania_state, MORALE_ANOTHER_MANIA_NONE);
    check_int("another S31 CT focus reset", a.focus_pts, 0);
    check_int("another S31 CT enemy stat 750", morale_another_stat_permille(&a, 0, 0), 750);
    check_int("another S31 CT stat_idx 4 neutral", morale_another_stat_permille(&a, 0, 4), 1000);
    check_int("another S31 CT enemy dmg 1500", morale_another_dmg_permille(&a, 0), 1500);
    check_int("another S31 CT player dmg 1000", morale_another_dmg_permille(&a, 1), 1000);
    check_int("another S31 CT focus blocked", morale_another_add_focus(&a, 20), 0);
    check_int("another S31 CT dup turn ignored", morale_another_on_player_turn(&a, 160, 3), 0);
    check_int("another S31 CT boss clear", morale_another_on_boss_dead(&a), MORALE_ANOTHER_EVT_CT_CLEAR);
    check_int("another S31 CT clear flag", a.chance_time_clear_armed, 1);
    check_int("another S31 CT boss clear dup ignored", morale_another_on_boss_dead(&a), 0);
    check_int("another S31 CT clear flag stays 1", a.chance_time_clear_armed, 1);

    ev = morale_another_on_player_turn(&a, 160, 4);
    check_int("another S31 CT turn 2 no event", ev, 0);
    check_int("another S31 CT still active", a.chance_time_active, 1);
    check_int("another S31 CT left 1", a.chance_time_turns_left, 1);
    ev = morale_another_on_player_turn(&a, 160, 5);
    check_int("another S31 CT end event", ev, MORALE_ANOTHER_EVT_CT_END);
    check_int("another S31 CT inactive", a.chance_time_active, 0);
    check_int("another S31 CT stat restored", morale_another_stat_permille(&a, 0, 0), 1000);
    check_int("another S31 CT dmg restored", morale_another_dmg_permille(&a, 0), 1000);
    check_int("another S31 CT clear latch reset", a.chance_time_clear_armed, 0);
    check_int("another S31 CT boss dead after end ignored", morale_another_on_boss_dead(&a), 0);
    ev = morale_another_on_player_turn(&a, 150, 6);
    check_int("another S31 mania can re-enter", ev, MORALE_ANOTHER_EVT_MANIA);
    check_int("another S31 reset clears state", (morale_another_reset(&a), a.active), 0);
  }

  /* CoW #2-A / #3-A / #3-B / #3-C regression tests */
  {
    /* (a) S09 8004 solo + S09 tier-5 full options: 50% HP lock -> same-turn block -> turn advance unlock -> HP 0 */
    static const int32_t s09_solo[] = {8004};
    static const int32_t s09_full[] = {1000, 1004, 2004, 1001, 1010, 1005, 8004, 2005};
    morale_gambit_state gs;
    int fake_boss_a = 1, fake_boss_b = 2, fake_boss_c = 3;
    int64_t d;

    morale_gambit_init(&gs, s09_solo, 1);
    d = morale_gambit_clamp_enemy_dmg(&gs, &fake_boss_a, 100000, 100000, 999999);
    check_int("S09 solo 50% lock overkill clamp", (int)d, 50000);
    d = morale_gambit_clamp_enemy_dmg(&gs, &fake_boss_a, 50000, 100000, 40000);
    check_int("S09 solo same-turn follow-up blocked", (int)d, 0);
    morale_gambit_on_turn_advance(&gs);
    d = morale_gambit_clamp_enemy_dmg(&gs, &fake_boss_a, 50000, 100000, 50000);
    check_int("S09 solo next-turn break to HP 0", (int)d, 50000);

    morale_gambit_init(&gs, s09_full, 8);
    d = morale_gambit_clamp_enemy_dmg(&gs, &fake_boss_a, 100000, 100000, 80000);
    check_int("S09 full 50% lock overkill clamp", (int)d, 50000);
    d = morale_gambit_clamp_enemy_dmg(&gs, &fake_boss_a, 50000, 100000, 50000);
    check_int("S09 full same-turn blocked", (int)d, 0);
    morale_gambit_on_turn_advance(&gs);
    d = morale_gambit_clamp_enemy_dmg(&gs, &fake_boss_a, 50000, 100000, 50000);
    check_int("S09 full next-turn break to HP 0", (int)d, 50000);

    /* boundary: exactly 50% and below 50% */
    morale_gambit_init(&gs, s09_solo, 1);
    d = morale_gambit_clamp_enemy_dmg(&gs, &fake_boss_b, 50000, 100000, 10000);
    check_int("S09 exact 50% guarantees 1-turn lock", (int)d, 0);
    morale_gambit_on_turn_advance(&gs);
    d = morale_gambit_clamp_enemy_dmg(&gs, &fake_boss_b, 50000, 100000, 50000);
    check_int("S09 exact 50% unlocks next turn", (int)d, 50000);

    morale_gambit_init(&gs, s09_solo, 1);
    d = morale_gambit_clamp_enemy_dmg(&gs, &fake_boss_c, 40000, 100000, 40000);
    check_int("S09 below 50% guarantees 1-turn lock", (int)d, 0);
    morale_gambit_on_turn_advance(&gs);
    d = morale_gambit_clamp_enemy_dmg(&gs, &fake_boss_c, 40000, 100000, 40000);
    check_int("S09 below 50% unlocks next turn", (int)d, 40000);
  }

  {
    /* (b) 915927 ST gl_target_type==1 + morale_pick_single_target_slot + AoE != 1 */
    const morale_action_skill *sk927 = morale_action_skill_lookup(915927);
    const morale_action_skill *sk926 = morale_action_skill_lookup(915926);
    uint8_t mask_some[6] = {0, 1, 0, 1, 0, 1};
    uint8_t mask_none[6] = {0, 0, 0, 0, 0, 0};
    int seen[6] = {0, 0, 0, 0, 0, 0};
    uint32_t s;
    check_int("915927 exists", sk927 != NULL, 1);
    if (sk927) check_int("915927 gl_target_type is 1 (ST)", kMoraleSkillSteps[sk927->step_off].gl_target_type, 1);
    check_int("915926 exists", sk926 != NULL, 1);
    if (sk926) check_int("915926 AoE gl_target_type != 1", kMoraleSkillSteps[sk926->step_off].gl_target_type != 1, 1);
    check_int("pick ST all dead -> -1", morale_pick_single_target_slot(mask_none, 6, 0), -1);
    check_int("pick ST null -> -1", morale_pick_single_target_slot(NULL, 6, 0), -1);
    for (s = 0; s < 12; s++) {
      int idx = morale_pick_single_target_slot(mask_some, 6, s);
      check_int("pick ST never dead slot", (idx >= 0 && idx < 6 && mask_some[idx] == 1), 1);
      if (idx >= 0 && idx < 6) seen[idx]++;
    }
    check_int("pick ST spreads across alive slots", (seen[1] > 0 && seen[3] > 0 && seen[5] > 0), 1);
    check_int("pick ST dead slots 0 hits", seen[0] + seen[2] + seen[4], 0);
  }

  {
    /* (c) 916530 MP 5000 text and step param */
    const morale_will_text *t530 = morale_despair_text_lookup(916530);
    const morale_action_skill *sk530 = morale_action_skill_lookup(916530);
    check_int("916530 text exists", t530 != NULL, 1);
    if (t530) {
      check_int("916530 text has 5000", strstr(t530->desc_ko, "5000") != NULL, 1);
      check_int("916530 text no 'MP 500 '", strstr(t530->desc_ko, "MP 500 ") == NULL, 1);
    }
    check_int("916530 skill exists", sk530 != NULL, 1);
    if (sk530) check_int("916530 param is 5000", strcmp(kMoraleSkillSteps[sk530->step_off].params, "5000") == 0, 1);
  }

  {
    /* (d) op10 caster resolution */
    int boss = 1, target = 2;
    check_int("op10 uses caster", morale_resolve_step_caster(10, &boss, &target) == &boss, 1);
    check_int("op10 null caster falls back to tu", morale_resolve_step_caster(10, NULL, &target) == &target, 1);
    check_int("op59 keeps tu", morale_resolve_step_caster(59, &boss, &target) == &target, 1);
    check_int("op88 keeps tu", morale_resolve_step_caster(88, &boss, &target) == &target, 1);
  }

  {
    /* (e) morale_popup_card_status combined cd+threshold + UTF-8 truncation boundary */
    char buf[65];
    static const size_t test_caps[] = {0, 1, 4, 8, 12, 16, 20, 24, 32, 64};
    size_t ci;
    int rc;

    rc = morale_popup_card_status(0, 0, 3, 85, buf, sizeof(buf));
    check_int("despair 85% cd+threshold rc=1", rc, 1);
    check_int("despair 85% has cd and req", strstr(buf, "3") != NULL && strstr(buf, "85%") != NULL, 1);

    rc = morale_popup_card_status(0, 0, 2, 140, buf, sizeof(buf));
    check_int("despair 140% cd+threshold rc=1", rc, 1);
    check_int("despair 140% has cd and req", strstr(buf, "2") != NULL && strstr(buf, "140%") != NULL, 1);

    rc = morale_popup_card_status(1, 0, 4, 80, buf, sizeof(buf));
    check_int("ally cd+threshold rc=1", rc, 1);
    check_int("ally cd+threshold has cd and req", strstr(buf, "4") != NULL && strstr(buf, "80%") != NULL, 1);

    rc = morale_popup_card_status(0, 1, 3, 85, buf, sizeof(buf));
    check_int("despair cd only rc=1", rc, 1);
    check_int("despair cd only no %", strchr(buf, '%') == NULL, 1);

    rc = morale_popup_card_status(0, 0, 0, 85, buf, sizeof(buf));
    check_int("despair threshold only rc=2", rc, 2);
    rc = morale_popup_card_status(1, 1, 0, 50, buf, sizeof(buf));
    check_int("ally ready rc=0", rc, 0);

    check_int("status NULL out cd rc=1", morale_popup_card_status(1, 1, 2, 80, NULL, 32), 1);
    check_int("status NULL out unmet rc=2", morale_popup_card_status(1, 0, 0, 80, NULL, 32), 2);
    check_int("status NULL out ready rc=0", morale_popup_card_status(1, 1, 0, 80, NULL, 32), 0);
    check_int("status cap=0 cd rc=1", morale_popup_card_status(0, 1, 2, 80, buf, 0), 1);
    check_int("status cap=0 unmet rc=2", morale_popup_card_status(0, 0, 0, 80, buf, 0), 2);
    check_int("status cap=0 ready rc=0", morale_popup_card_status(0, 1, 0, 80, buf, 0), 0);

    for (ci = 0; ci < sizeof(test_caps) / sizeof(test_caps[0]); ci++) {
      size_t cap = test_caps[ci];
      size_t len, p;
      int utf8_ok = 1;
      memset(buf, 0x5A, sizeof(buf));
      (void)morale_popup_card_status(0, 0, 3, 140, cap == 0 ? NULL : buf, cap);
      if (cap == 0) continue;
      check_int("utf8 cap sentinel intact", (uint8_t)buf[cap], 0x5A);
      len = 0;
      while (len < cap && buf[len] != '\0') len++;
      check_int("utf8 cap nul-terminated", len < cap, 1);
      p = 0;
      while (p < len) {
        uint8_t c = (uint8_t)buf[p];
        if ((c & 0x80u) == 0x00u) {
          p += 1;
        } else if ((c & 0xE0u) == 0xC0u) {
          if (p + 1 >= len || ((uint8_t)buf[p + 1] & 0xC0u) != 0x80u) { utf8_ok = 0; break; }
          p += 2;
        } else if ((c & 0xF0u) == 0xE0u) {
          if (p + 2 >= len || ((uint8_t)buf[p + 1] & 0xC0u) != 0x80u ||
              ((uint8_t)buf[p + 2] & 0xC0u) != 0x80u) { utf8_ok = 0; break; }
          p += 3;
        } else if ((c & 0xF8u) == 0xF0u) {
          if (p + 3 >= len || ((uint8_t)buf[p + 1] & 0xC0u) != 0x80u ||
              ((uint8_t)buf[p + 2] & 0xC0u) != 0x80u ||
              ((uint8_t)buf[p + 3] & 0xC0u) != 0x80u) { utf8_ok = 0; break; }
          p += 4;
        } else {
          utf8_ok = 0;
          break;
        }
      }
      check_int("utf8 cap valid utf8", utf8_ok, 1);
    }
  }

  if (g_fail == 0)
    printf("PASS: all morale logic / dispatch / CoW Phase 0+3+4+Fix3 checks (%d active + %d passive = %d GL opcodes)\n",
           active, passive, active + passive);
  else
    printf("FAILED: %d check(s)\n", g_fail);
  return g_fail ? 1 : 0;
}
