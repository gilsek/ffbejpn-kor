#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../src/jp_battle_speed_logic.h"

static int failures;

static void check_int(const char *label, long got, long want) {
  if (got != want) {
    printf("FAIL %s: got %ld want %ld\n", label, got, want);
    failures++;
  }
}

static void copy_str(char *dst, const char *src) {
  size_t i = 0;
  while (src[i]) {
    dst[i] = src[i];
    i++;
  }
  dst[i] = 0;
}

static void check_str(const char *label, const char *got, const char *want) {
  if (strcmp(got, want) != 0) {
    printf("FAIL %s: got '%s' want '%s'\n", label, got, want);
    failures++;
  }
}

int main(void) {
  char name[32];

  check_int("cycle 1->2", bs_next_mult(1), 2);
  check_int("cycle 2->4", bs_next_mult(2), 4);
  check_int("cycle 4->1", bs_next_mult(4), 1);
  check_int("cycle 0->1", bs_next_mult(0), 1);
  check_int("cycle 99->1", bs_next_mult(99), 1);
  check_int("cycle -1->1", bs_next_mult(-1), 1);

  check_int("name x1 btn1 ok", bs_speed_frame_name(1, 1, name, sizeof name) > 0, 1);
  check_str("name x1 btn1", name, "battle_com_speed_x1_btn1.png");
  check_int("name x2 btn2 ok", bs_speed_frame_name(2, 2, name, sizeof name) > 0, 1);
  check_str("name x2 btn2", name, "battle_com_speed_x2_btn2.png");
  check_int("name x4 btn1 ok", bs_speed_frame_name(4, 1, name, sizeof name) > 0, 1);
  check_str("name x4 btn1", name, "battle_com_speed_x4_btn1.png");
  check_int("name bad mult", bs_speed_frame_name(3, 1, name, sizeof name), 0);
  check_int("name bad btn", bs_speed_frame_name(1, 3, name, sizeof name), 0);
  check_int("name small cap", bs_speed_frame_name(1, 1, name, 28), 0);
  check_int("name exact cap", bs_speed_frame_name(1, 1, name, 29) > 0, 1);
  check_int("name null out", bs_speed_frame_name(1, 1, NULL, sizeof name), 0);

  check_int("killswitch none", bs_speed_node_killswitch(0, 0), 0);
  check_int("killswitch env", bs_speed_node_killswitch(1, 0), 1);
  check_int("killswitch file", bs_speed_node_killswitch(0, 1), 1);
  check_int("killswitch both", bs_speed_node_killswitch(1, 1), 1);

  check_int("preempt all", bs_tap_should_preempt(1, 1, 1), 1);
  check_int("preempt no flag", bs_tap_should_preempt(0, 1, 1), 0);
  check_int("preempt hidden", bs_tap_should_preempt(1, 0, 1), 0);
  check_int("preempt miss", bs_tap_should_preempt(1, 1, 0), 0);
  check_int("preempt none", bs_tap_should_preempt(0, 0, 0), 0);

  check_int("preempt2 all", bs_tap_should_preempt2(1, 1, 1, 1, 1, 0, 0), 1);
  check_int("preempt2 no flag", bs_tap_should_preempt2(0, 1, 1, 1, 1, 0, 0), 0);
  check_int("preempt2 hidden", bs_tap_should_preempt2(1, 0, 1, 1, 1, 0, 0), 0);
  check_int("preempt2 miss", bs_tap_should_preempt2(1, 1, 0, 1, 1, 0, 0), 0);
  check_int("preempt2 no began record", bs_tap_should_preempt2(1, 1, 1, 0, 1, 0, 0), 0);
  check_int("preempt2 moved", bs_tap_should_preempt2(1, 1, 1, 1, 0, 0, 0), 0);
  check_int("preempt2 modal", bs_tap_should_preempt2(1, 1, 1, 1, 1, 1, 0), 0);
  check_int("preempt2 script guard", bs_tap_should_preempt2(1, 1, 1, 1, 1, 0, 1), 0);
  check_int("preempt2 popup began miss stays ignored",
            bs_tap_should_preempt2(1, 1, 1, 0, 0, 0, 0), 0);
  check_int("preempt2 second ended after consume ignored",
            bs_tap_should_preempt2(1, 1, 1, 0, 1, 0, 0), 0);

  check_int("preempt2 popup began on other button capture miss",
            bs_tap_should_preempt2(1, 1, 0, 1, 1, 0, 0), 0);
  check_int("preempt2 popup open blocks even when capture hit",
            bs_tap_should_preempt2(1, 1, 1, 1, 1, 1, 0), 0);

  check_int("rec match fresh same touch",
            bs_touch_rec_match(0x1000, 0x2000, 1000000000LL, 0x1000, 0x2000, 1100000000LL), 1);
  check_int("rec match just under window",
            bs_touch_rec_match(0x1000, 0x2000, 1000000000LL, 0x1000, 0x2000, 3999999999LL), 1);
  check_int("rec match at window boundary expired",
            bs_touch_rec_match(0x1000, 0x2000, 1000000000LL, 0x1000, 0x2000, 4000000000LL), 0);
  check_int("rec no began record",
            bs_touch_rec_match(0, 0, 0, 0x1000, 0x2000, 1100000000LL), 0);
  check_int("rec touch ptr mismatch",
            bs_touch_rec_match(0x1000, 0x2000, 1000000000LL, 0x1000, 0x3000, 1100000000LL), 0);
  check_int("rec mgr mismatch",
            bs_touch_rec_match(0x1000, 0x2000, 1000000000LL, 0x9000, 0x2000, 1100000000LL), 0);

  {
    int rec_ns_set = bs_touch_rec_match(0, 0, 0, 0x1000, 0x2000, 1100000000LL);
    int accepted = bs_tap_should_preempt2(1, 1, 1, rec_ns_set, rec_ns_set, 0, 0);
    check_int("sequence began never called ignored", accepted, 0);
  }

  {
    int64_t last_tap = 0;
    int accepted = 0;
    int rec = bs_touch_rec_match(0x1000, 0x2000, 1000000000LL, 0x1000, 0x2000, 1050000000LL);
    int dist_ok = bs_touch_dist_ok(434.0f - 434.0f, 1097.4f - 1097.4f);
    int first = bs_tap_should_preempt2(1, 1, 1, rec, dist_ok, 0, 0) &&
                !bs_is_duplicate_tap(1050000000LL, last_tap);
    if (first) {
      accepted++;
      last_tap = 1050000000LL;
      rec = 0;
    }
    int second = bs_tap_should_preempt2(1, 1, 1, rec, 1, 0, 0) &&
                 !bs_is_duplicate_tap(1103000000LL, last_tap);
    if (second) accepted++;
    check_int("sequence began recorded then duplicate pair accepted once", accepted, 1);
    check_int("sequence began recorded first accepted", first, 1);
    check_int("sequence duplicate pair second ignored", second, 0);
  }

  {
    int rec = bs_touch_rec_match(0x1000, 0x2000, 1000000000LL, 0x1000, 0x2000, 1050000000LL);
    int dist_ok = bs_touch_dist_ok(515.0f - 434.0f, 1097.4f - 1097.4f);
    check_int("sequence began recorded but finger moved out ignored",
              bs_tap_should_preempt2(1, 1, 1, rec, dist_ok, 0, 0), 0);
  }

  check_int("modal none", bs_modal_blocked(0, 0), 0);
  check_int("modal negative cnt", bs_modal_blocked(-1, 0), 0);
  check_int("modal cnt", bs_modal_blocked(1, 0), 1);
  check_int("modal cnt large", bs_modal_blocked(7, 0), 1);
  check_int("modal ptr", bs_modal_blocked(0, 1), 1);
  check_int("modal both", bs_modal_blocked(2, 1), 1);

  check_int("dist zero", bs_touch_dist_ok(0.0f, 0.0f), 1);
  check_int("dist axis 80", bs_touch_dist_ok(80.0f, 0.0f), 1);
  check_int("dist axis 81", bs_touch_dist_ok(81.0f, 0.0f), 0);
  check_int("dist neg 80", bs_touch_dist_ok(-80.0f, 0.0f), 1);
  check_int("dist diag inside", bs_touch_dist_ok(56.0f, 56.0f), 1);
  check_int("dist diag outside", bs_touch_dist_ok(57.0f, 57.0f), 0);
  check_int("dist y 80", bs_touch_dist_ok(0.0f, 80.0f), 1);
  check_int("dist y 81", bs_touch_dist_ok(0.0f, 81.0f), 0);

  check_int("dup no last", bs_is_duplicate_tap(1000000000LL, 0), 0);
  check_int("dup 45ms", bs_is_duplicate_tap(1045000000LL, 1000000000LL), 1);
  check_int("dup 172ms", bs_is_duplicate_tap(1172000000LL, 1000000000LL), 1);
  check_int("dup just under 300ms", bs_is_duplicate_tap(1299999999LL, 1000000000LL), 1);
  check_int("dup at 300ms", bs_is_duplicate_tap(1300000000LL, 1000000000LL), 0);
  check_int("dup 1.6s later", bs_is_duplicate_tap(2600000000LL, 1000000000LL), 0);

  {
    int rec = 1;
    int accepted = 0;
    int64_t last_tap = 0;
    int64_t t0 = 1000000000LL;
    int first = bs_tap_should_preempt2(1, 1, rec, rec, 1, 0, 0) && !bs_is_duplicate_tap(t0, last_tap);
    if (first) {
      accepted++;
      last_tap = t0;
      rec = 0;
    }
    t0 += 47000000LL;
    int second = bs_tap_should_preempt2(1, 1, 1, rec, 1, 0, 0) && !bs_is_duplicate_tap(t0, last_tap);
    if (second) accepted++;
    check_int("sequence duplicate pair accepted once", accepted, 1);
    check_int("sequence first accepted", first, 1);
    check_int("sequence second ignored", second, 0);
    check_int("sequence record consumed", rec, 0);
  }

  {
    int av = -1;
    int am = -1;
    bs_sync_plan(1, 1, 1, 1, &av, &am);
    check_int("sync steady vis", av, 0);
    check_int("sync steady mask", am, 0);
    bs_sync_plan(1, 1, 0, 1, &av, &am);
    check_int("sync hide vis", av, 1);
    check_int("sync hide mask", am, 0);
    bs_sync_plan(1, 1, 1, 0, &av, &am);
    check_int("sync dim vis", av, 0);
    check_int("sync dim mask", am, 1);
    bs_sync_plan(0, 0, 0, 1, &av, &am);
    check_int("sync undim vis", av, 0);
    check_int("sync undim mask", am, 1);
  }

  check_int("timeout no since", bs_pending_timed_out(9000000000LL, 0), 0);
  check_int("timeout under", bs_pending_timed_out(2999999999LL, 0), 0);
  check_int("timeout at boundary", bs_pending_timed_out(3000000001LL, 1), 0);
  check_int("timeout over", bs_pending_timed_out(3000000002LL, 1), 1);
  check_int("timeout offset over", bs_pending_timed_out(8000000001LL, 5000000000LL), 1);

  {
    struct fake_ctx {
      uint64_t x[4];
    };
    struct fake_ctx ctx;
    uint64_t saved_mgr;
    ctx.x[0] = 0x1001b615cULL;
    ctx.x[1] = 0xaaaaULL;
    ctx.x[2] = 0xbbbbULL;
    ctx.x[3] = 0xccccULL;
    saved_mgr = ctx.x[0];
    ctx.x[0] = 0;
    ctx.x[1] = 0xdeadbeefULL;
    check_int("call_orig saved mgr survives", (long)(saved_mgr == 0x1001b615cULL), 1);
    check_int("call_orig x0 overwritten", (long)(ctx.x[0] != saved_mgr), 1);
    check_int("call_orig read-after would miss", (long)(ctx.x[0] == 0), 1);
  }

  {
    struct fake_spr {
      int attached;
      void *parent;
      char frame[32];
    };
    struct fake_btn {
      struct fake_spr *base;
      struct fake_spr *anime;
    };
    struct fake_spr batch_obj;
    struct fake_spr spr1;
    struct fake_spr spr2;
    struct fake_btn btn;
    char nm[32];
    batch_obj.attached = 1;
    batch_obj.parent = NULL;
    batch_obj.frame[0] = 0;
    spr1.attached = 1;
    spr1.parent = &batch_obj;
    spr2.attached = 1;
    spr2.parent = &batch_obj;
    copy_str(spr1.frame, "battle_com_speed_x1_btn1.png");
    copy_str(spr2.frame, "battle_com_speed_x1_btn2.png");
    btn.base = &spr1;
    btn.anime = &spr2;
    bs_speed_frame_name(2, 1, nm, sizeof nm);
    copy_str(spr1.frame, nm);
    bs_speed_frame_name(2, 2, nm, sizeof nm);
    copy_str(spr2.frame, nm);
    check_int("inplace base identity", (long)(btn.base == &spr1), 1);
    check_int("inplace anime identity", (long)(btn.anime == &spr2), 1);
    check_int("inplace base attached", spr1.attached, 1);
    check_int("inplace anime attached", spr2.attached, 1);
    check_int("inplace base parent", (long)(spr1.parent == &batch_obj), 1);
    check_int("inplace anime parent", (long)(spr2.parent == &batch_obj), 1);
    check_str("inplace base frame", spr1.frame, "battle_com_speed_x2_btn1.png");
    check_str("inplace anime frame", spr2.frame, "battle_com_speed_x2_btn2.png");
  }

  if (failures) {
    printf("RESULT: %d failed\n", failures);
    return 1;
  }
  printf("RESULT: all passed\n");
  return 0;
}
