#include <math.h>
#include <stdio.h>
#include <string.h>

#include "../src/jp_label_marquee_logic.h"

static int passed;
static int failed;

static void check(const char *name, int ok) {
  if (ok) {
    passed++;
    printf("PASS %s\n", name);
  } else {
    failed++;
    printf("FAIL %s\n", name);
  }
}

static int feq(float a, float b) {
  float d = a - b;
  if (d < 0.0f) d = -d;
  return d <= 0.01f;
}

int main(void) {
  float w = 10.0f;
  float h = 10.0f;
  marquee_clamp_clip(&w, &h);
  check("clip positive kept", w == 10.0f && h == 10.0f);
  w = -1.0f;
  h = 5.0f;
  marquee_clamp_clip(&w, &h);
  check("clip empty zeroed", w == 0.0f && h == 0.0f);
  w = 5.0f;
  h = 0.0f;
  marquee_clamp_clip(&w, &h);
  check("clip zero height zeroed", w == 0.0f && h == 0.0f);

  check("speed constant", MARQUEE_SPEED_PX == 40.0f);
  check("dx delay start", feq(marquee_dx_at(0.0f, 100.0f), 0.0f));
  check("dx delay end", feq(marquee_dx_at(1.99f, 100.0f), 0.0f));
  check("dx scroll midpoint", feq(marquee_dx_at(2.0f + 1.25f, 100.0f), -50.0f));
  check("dx scroll end", feq(marquee_dx_at(2.0f + 2.5f, 100.0f), -100.0f));
  check("dx end hold", feq(marquee_dx_at(2.0f + 2.5f + 1.0f, 100.0f), -100.0f));
  check("dx return midpoint", feq(marquee_dx_at(2.0f + 2.5f + 2.0f + 0.05f, 100.0f), -50.0f));
  check("dx cycle wraps", feq(marquee_dx_at(2.0f + 2.5f + 2.0f + 0.1f, 100.0f), 0.0f));
  check("dx zero dist", feq(marquee_dx_at(3.0f, 0.0f), 0.0f));
  check("ease endpoints", feq(marquee_ease_in_out(0.0f, 1.5f), 0.0f) && feq(marquee_ease_in_out(1.0f, 1.5f), 1.0f));
  check("ease midpoint", feq(marquee_ease_in_out(0.5f, 1.5f), 0.5f));

  check("nl detected", marquee_has_nl_or_br("ab\ncd", 5));
  check("br detected", marquee_has_nl_or_br("ab<br>cd", 8));
  check("BR detected", marquee_has_nl_or_br("ab<BR>cd", 8));
  check("plain not detected", !marquee_has_nl_or_br("abcd", 4));
  check("truncated br not detected", !marquee_has_nl_or_br("ab<b", 4));

  check("fixsize single line", marquee_fixsize_is_single(100.0f, 26.0f, 18, 0));
  check("fixsize boundary single", marquee_fixsize_is_single(100.0f, 27.0f, 18, 0));
  check("fixsize two line excluded", !marquee_fixsize_is_single(100.0f, 36.0f, 18, 0));
  check("fixsize zero h excluded", !marquee_fixsize_is_single(100.0f, 0.0f, 18, 0));
  check("fixsize zero w excluded", !marquee_fixsize_is_single(0.0f, 26.0f, 18, 0));
  check("fixsize zero fs excluded", !marquee_fixsize_is_single(100.0f, 26.0f, 0, 0));
  check("fixsize nl excluded", !marquee_fixsize_is_single(100.0f, 26.0f, 18, 1));

  check("fnv empty", marquee_fnv1a64("", 0) == UINT64_C(1469598103934665603));
  check("fnv stable", marquee_fnv1a64("abc", 3) == marquee_fnv1a64("abc", 3));
  check("fnv distinct", marquee_fnv1a64("abc", 3) != marquee_fnv1a64("abd", 3));

  {
    float parent[16] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 10, 20, 0, 1};
    float child[16] = {2, 0, 0, 0, 0, 3, 0, 0, 0, 0, 1, 0, 1, 2, 0, 1};
    float out[16];
    marquee_mat4_mul(parent, child, out);
    check("mat4 scale x", feq(out[0], 2.0f));
    check("mat4 scale y", feq(out[5], 3.0f));
    check("mat4 translate x", feq(out[12], 11.0f));
    check("mat4 translate y", feq(out[13], 22.0f));
  }
  {
    marquee_rect a = {0, 0, 100, 50};
    marquee_rect b = {50, 25, 100, 50};
    marquee_rect r = marquee_rect_intersect(a, b);
    check("rect intersect", feq(r.x, 50.0f) && feq(r.y, 25.0f) && feq(r.w, 50.0f) && feq(r.h, 25.0f));
    marquee_rect c = {200, 0, 10, 10};
    r = marquee_rect_intersect(a, c);
    check("rect empty clamped", r.x == 0.0f && r.y == 0.0f && r.w == 0.0f && r.h == 0.0f);
  }

  {
    marquee_table t;
    int i;
    int ok = 1;
    memset(&t, 0, sizeof t);
    for (i = 0; i < 3000; i++) {
      void *key = marquee_ptr_arg((uintptr_t)(UINT64_C(0x10000) + (uint64_t)i * UINT64_C(0x1010)));
      if (!marquee_table_create(&t, key, i == 7)) ok = 0;
    }
    check("table bulk insert 3000", ok && t.live == 3000);
    check("table rehash grew cap", t.cap == 8192);
    ok = 1;
    for (i = 0; i < 3000; i++) {
      void *key = marquee_ptr_arg((uintptr_t)(UINT64_C(0x10000) + (uint64_t)i * UINT64_C(0x1010)));
      marquee_entry *e = marquee_table_find(&t, key);
      if (!e || (i == 7 && !e->synthetic) || (i != 7 && e->synthetic)) ok = 0;
      if (e && e->generation == 0) ok = 0;
    }
    check("table find all after rehash", ok);
    {
      marquee_entry *dup = marquee_table_create(
          &t, marquee_ptr_arg((uintptr_t)(UINT64_C(0x10000) + UINT64_C(0x1010))), 1);
      check("table duplicate create returns existing",
            dup != NULL && !dup->synthetic && t.live == 3000);
    }
    ok = 1;
    for (i = 0; i < 3000; i += 2) {
      void *key = marquee_ptr_arg((uintptr_t)(UINT64_C(0x10000) + (uint64_t)i * UINT64_C(0x1010)));
      if (!marquee_table_remove(&t, key)) ok = 0;
    }
    check("table remove half tombstones", ok && t.live == 1500 && t.tomb == 1500);
    ok = 1;
    for (i = 0; i < 3000; i++) {
      void *key = marquee_ptr_arg((uintptr_t)(UINT64_C(0x10000) + (uint64_t)i * UINT64_C(0x1010)));
      marquee_entry *e = marquee_table_find(&t, key);
      if ((i % 2 == 0 && e) || (i % 2 == 1 && !e)) ok = 0;
    }
    check("table tombstone find semantics", ok);
    check("table remove missing", !marquee_table_remove(
                                     &t, marquee_ptr_arg((uintptr_t)UINT64_C(0xdead0000))));
    ok = 1;
    for (i = 3000; i < 6000; i++) {
      void *key = marquee_ptr_arg((uintptr_t)(UINT64_C(0x10000) + (uint64_t)i * UINT64_C(0x1010)));
      if (!marquee_table_create(&t, key, 0)) ok = 0;
    }
    check("table grow after tombstones", ok && t.live == 4500);
    ok = 1;
    for (i = 1; i < 3000; i += 2) {
      void *key = marquee_ptr_arg((uintptr_t)(UINT64_C(0x10000) + (uint64_t)i * UINT64_C(0x1010)));
      if (!marquee_table_find(&t, key)) ok = 0;
    }
    for (i = 3000; i < 6000; i++) {
      void *key = marquee_ptr_arg((uintptr_t)(UINT64_C(0x10000) + (uint64_t)i * UINT64_C(0x1010)));
      if (!marquee_table_find(&t, key)) ok = 0;
    }
    check("table find all after second grow stage", ok);
    free(t.slots);
  }
  {
    marquee_table t;
    void *live_keys[300];
    size_t head = 0;
    size_t max_cap = 0;
    uint64_t seq = 0;
    int i;
    int ok = 1;
    memset(&t, 0, sizeof t);
    for (i = 0; i < 300; i++) {
      void *key = marquee_ptr_arg((uintptr_t)(UINT64_C(0x100000000) + seq * UINT64_C(0x1010)));
      seq++;
      live_keys[i] = key;
      if (!marquee_table_create(&t, key, 0)) ok = 0;
      if (t.cap > max_cap) max_cap = t.cap;
    }
    for (i = 0; i < 1000000; i++) {
      void *key = marquee_ptr_arg((uintptr_t)(UINT64_C(0x100000000) + seq * UINT64_C(0x1010)));
      seq++;
      if (!marquee_table_create(&t, key, 0)) ok = 0;
      if (!marquee_table_remove(&t, live_keys[head])) ok = 0;
      live_keys[head] = key;
      head = (head + 1) % 300;
      if (t.cap > max_cap) max_cap = t.cap;
    }
    check("table churn 1000000 create/remove all succeed", ok && t.live == 300);
    check("table churn cap bounded by same-size rehash", max_cap == 1024 && t.cap == 1024);
    ok = 1;
    for (i = 0; i < 300; i++) {
      if (!marquee_table_find(&t, live_keys[i])) ok = 0;
    }
    check("table churn live entries still findable", ok);
    free(t.slots);
  }
  {
    marquee_table t;
    uintptr_t ctx_x0 = (uintptr_t)UINT64_C(0x12345000);
    void *saved;
    marquee_entry *entry;
    memset(&t, 0, sizeof t);
    check("changeString fixture entry created",
          marquee_table_create(&t, marquee_ptr_arg(ctx_x0), 0) != NULL);
    saved = marquee_ptr_arg(ctx_x0);
    ctx_x0 = (uintptr_t)UINT64_C(0x99999000);
    entry = marquee_table_find(&t, saved);
    check("changeString captured pointer finds entry after orig clobbers x0",
          entry != NULL && marquee_table_find(&t, marquee_ptr_arg(ctx_x0)) == NULL);
    check("changeString reevaluate when registered",
          marquee_reevaluate_ok(0, entry, entry ? (int)entry->synthetic : 1));
    check("changeString blocked in init", !marquee_reevaluate_ok(1, entry, 0));
    check("changeString blocked when synthetic", !marquee_reevaluate_ok(0, entry, 1));
    check("changeString blocked when unregistered", !marquee_reevaluate_ok(0, NULL, 0));
    free(t.slots);
  }
  {
    uint8_t used[4] = {0, 0, 0, 0};
    uint32_t frames[4] = {10, 10, 10, 10};
    check("ring picks first free", marquee_ring_pick(used, frames, 4, 10) == 0);
    used[0] = 1;
    check("ring skips fresh slot", marquee_ring_pick(used, frames, 4, 11) == 1);
    check("ring reuses after two frames", marquee_ring_pick(used, frames, 4, 12) == 0);
    used[0] = used[1] = used[2] = used[3] = 1;
    check("ring saturated fallback", marquee_ring_pick(used, frames, 4, 11) == -1);
    check("ring saturated reuses oldest eligible",
          marquee_ring_pick(used, frames, 4, 12) == 0);
    frames[0] = UINT32_C(0xffffffff);
    check("ring frame wrap reuses", marquee_ring_pick(used, frames, 4, 1) == 0);
    check("ring frame wrap fresh held", marquee_ring_pick(used, frames, 4, 0) == 1);
  }
  {
    marquee_entry e;
    memset(&e, 0, sizeof e);
    marquee_box_update(&e, 0.0f, 162.0f, 0.0f, 3.0f, 21.0f);
    check("box at creation origin", feq(e.box_left, 0.0f) && feq(e.box_right, 162.0f));
    check("box vertical margin", feq(e.box_bottom, -1.0f) && feq(e.box_top, 25.0f));
    check("box align fix zero at origin", feq(e.align_fix_dx, 0.0f));
    marquee_box_update(&e, 102.0f, 162.0f, 102.0f, 18.0f, 36.0f);
    check("box follows base after setPosition", feq(e.box_left, 102.0f) && feq(e.box_right, 264.0f));
    check("box vertical follows moved children", feq(e.box_bottom, 14.0f) && feq(e.box_top, 40.0f));
    check("box align fix zero when children track base", feq(e.align_fix_dx, 0.0f));
    marquee_box_update(&e, 102.0f, 162.0f, 90.0f, 18.0f, 36.0f);
    check("box align fix compensates child offset", feq(e.align_fix_dx, 12.0f));
  }
  {
    marquee_table t;
    marquee_entry *e;
    void *key = marquee_ptr_arg((uintptr_t)UINT64_C(0x50000));
    memset(&t, 0, sizeof t);
    e = marquee_table_create(&t, key, 0);
    check("new entry has no recorded position", e && !e->pos_valid && e->pos_logs == 0);
    e->pos_valid = 1;
    e->pos_logs = 2;
    marquee_table_remove(&t, key);
    e = marquee_table_create(&t, key, 0);
    check("recycled entry position state reset", e && !e->pos_valid && e->pos_logs == 0);
    free(t.slots);
  }
  check("setpos first call evaluates", marquee_setpos_should_eval(0, 1, 0, 0, 0.0f, 0.0f, 102.0f, 15.0f));
  check("setpos same position skipped", !marquee_setpos_should_eval(0, 1, 0, 1, 102.0f, 15.0f, 102.0f, 15.0f));
  check("setpos moved x evaluates", marquee_setpos_should_eval(0, 1, 0, 1, 0.0f, 15.0f, 102.0f, 15.0f));
  check("setpos moved y evaluates", marquee_setpos_should_eval(0, 1, 0, 1, 102.0f, 15.0f, 102.0f, 40.0f));
  check("setpos unregistered untouched", !marquee_setpos_should_eval(0, 0, 0, 0, 0.0f, 0.0f, 5.0f, 5.0f));
  check("setpos synthetic untouched", !marquee_setpos_should_eval(0, 1, 1, 0, 0.0f, 0.0f, 5.0f, 5.0f));
  check("setpos inside init or changeString skipped", !marquee_setpos_should_eval(1, 1, 0, 0, 0.0f, 0.0f, 5.0f, 5.0f));
  check("keeps t0 on same text and width", marquee_keeps_t0(1, 7, 7, 162.0f, 162.0f, 100));
  check("restart t0 when inactive", !marquee_keeps_t0(0, 7, 7, 162.0f, 162.0f, 100));
  check("restart t0 when text changed", !marquee_keeps_t0(1, 8, 7, 162.0f, 162.0f, 100));
  check("restart t0 when width changed", !marquee_keeps_t0(1, 7, 7, 200.0f, 162.0f, 100));
  check("restart t0 when never started", !marquee_keeps_t0(1, 7, 7, 162.0f, 162.0f, 0));
  check("pos log allowed for active label", marquee_pos_log_allowed(1, 0, 0));
  check("pos log skipped for inactive label", !marquee_pos_log_allowed(0, 0, 0));
  check("pos log capped per label", !marquee_pos_log_allowed(1, MARQUEE_POS_LOG_PER_LABEL, 0));
  check("pos log capped globally", !marquee_pos_log_allowed(1, 0, MARQUEE_POS_LOG_MAX));
  check("item name keeps original when marquee on", marquee_item_name_keeps_original(1, 0));
  check("item name legacy when marquee off", !marquee_item_name_keeps_original(0, 0));
  check("item name legacy during talk", !marquee_item_name_keeps_original(1, 1));
  check("item name legacy off and talk", !marquee_item_name_keeps_original(0, 2));
  check("gl both available", marquee_gl_available((const void *)(uintptr_t)1,
                                                   (const void *)(uintptr_t)2));
  check("gl enable missing disables",
        !marquee_gl_available(NULL, (const void *)(uintptr_t)2));
  check("gl disable missing disables",
        !marquee_gl_available((const void *)(uintptr_t)1, NULL));
  check("gl both missing disables", !marquee_gl_available(NULL, NULL));
  check("singleline within measured width skipped",
        !marquee_singleline_should_evaluate(1, 90.0f, 100.0f));
  check("singleline equal measured width skipped",
        !marquee_singleline_should_evaluate(1, 100.0f, 100.0f));
  check("singleline overflow measured width evaluated",
        marquee_singleline_should_evaluate(1, 100.5f, 100.0f));
  check("singleline unmeasured skipped", !marquee_singleline_should_evaluate(0, 200.0f, 100.0f));
  check("exclude talk", marquee_is_excluded(1, 0, 0));
  check("exclude gacha subheader", marquee_is_excluded(0, 1, 0));
  check("exclude action sprite", marquee_is_excluded(0, 0, 1));
  check("not excluded clean", !marquee_is_excluded(0, 0, 0));

  printf("RESULT: %d passed, %d failed\n", passed, failed);
  return failed ? 1 : 0;
}
