#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#if defined(TEST_ANDROID_PATH) && defined(__APPLE__)
#define mincore(a, l, v) mincore((a), (l), (char *)(v))
#undef __APPLE__
#endif

#define EXVKR_ORIG_crash_guard_bc_set_lb_id 0x1000u
#define EXVKR_ORIG_crash_guard_bu_auto_skill 0x2000u
#define EXVKR_ORIG_crash_guard_bu_nvx_skill  0x3000u
#define EXVKR_ORIG_crash_guard_monster_explain_get 0x4000u

#include "exvkr.h"

static int g_log_count = 0;
static uintptr_t g_base = 0x100000u;

#if defined(__APPLE__)
void exvkr_ios_log(const char *fmt, ...) {
  (void)fmt;
  g_log_count++;
}
#else
int __android_log_print(int prio, const char *tag, const char *fmt, ...) {
  (void)prio;
  (void)tag;
  (void)fmt;
  g_log_count++;
  return 0;
}
#endif

uintptr_t exvkr_base(void) { return g_base; }
int exvkr_should_log(unsigned n) { return n <= 10; }
void *exvkr_sym(const char *mangled) { (void)mangled; return NULL; }
const char *exvkr_str_data(const void *s, size_t *len) {
  (void)s;
  if (len) *len = 0;
  return "";
}
void exvkr_str_init(void *s, const char *v) { (void)s; (void)v; }
void exvkr_str_destroy(void *s) { (void)s; }
void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn) { (void)c; (void)fn; }

#include "jp_crash_guards.c"

static int g_pass = 0;
static int g_fail = 0;
static void check(int cond, const char *msg) {
  if (cond) {
    g_pass++;
  } else {
    fprintf(stderr, "FAIL: %s\n", msg);
    g_fail++;
  }
}

typedef int (*shop_cur_fn)(exvkr_ctx *);

static void test_handler(shop_cur_fn fn, const char *name, uintptr_t safe_off) {
  _Alignas(16) uint8_t dummy_mst[0x40];
  _Alignas(16) uint8_t dummy_scene[0x20];
  memset(dummy_mst, 0x5A, sizeof(dummy_mst));
  memset(dummy_scene, 0, sizeof(dummy_scene));
  *(uint32_t *)(dummy_scene + 8u) = 20u;
  *(uint32_t *)(dummy_scene + 0xcu) = 1209001426u;

  exvkr_ctx c;
  uint64_t sentinel_lr = 0xdeadbeefULL;
  (void)name;

  g_base = 0x100000u;
  g_log_count = 0;

  memset(&c, 0, sizeof(c));
  c.x[0] = 0;
  c.x[19] = (uint64_t)(uintptr_t)dummy_scene;
  c.x[30] = sentinel_lr;
  check(fn(&c) == 1, "NULL x0 returns 1 (skip)");
  check(c.x[30] == (uint64_t)(g_base + safe_off), "NULL x0 sets x30 to safe point");
  check(c.x[0] == 0 && g_log_count == 1, "NULL x0 preserves x0 and logs once");

  memset(&c, 0, sizeof(c));
  c.x[0] = 0x1234u;
  c.x[19] = 0x1234u;
  c.x[30] = sentinel_lr;
  check(fn(&c) == 1, "low bad x0 and bad scene returns 1 without dereferencing scene");
  check(c.x[30] == (uint64_t)(g_base + safe_off), "low bad x0 sets x30 to safe point");

  int logs_before = g_log_count;
  memset(&c, 0, sizeof(c));
  c.x[0] = (uint64_t)(uintptr_t)dummy_mst;
  c.x[19] = (uint64_t)(uintptr_t)dummy_scene;
  c.x[30] = sentinel_lr;
  check(fn(&c) == 0, "valid x0 returns 0 (orig)");
  check(c.x[30] == sentinel_lr && c.x[0] == (uint64_t)(uintptr_t)dummy_mst && g_log_count == logs_before,
        "valid x0 leaves x30/x0 untouched without logging");

  memset(&c, 0, sizeof(c));
  c.x[0] = (uint64_t)(uintptr_t)dummy_mst | (0xb4ULL << 56);
  c.x[19] = (uint64_t)(uintptr_t)dummy_scene;
  c.x[30] = sentinel_lr;
  check(fn(&c) == 0 && c.x[30] == sentinel_lr,
        "TBI-tagged valid x0 returns 0 without altering x30");

  g_base = 0;
  memset(&c, 0, sizeof(c));
  c.x[0] = 0;
  c.x[30] = sentinel_lr;
  check(fn(&c) == 0 && c.x[30] == sentinel_lr,
        "zero base falls back to original without jumping to NULL+off");
}

int main(void) {
#if defined(__APPLE__)
  const char *mode = "iOS (__APPLE__)";
  const uintptr_t item_safe_off = 0x6fe11cu;
  const uintptr_t layout_safe_off = 0x6fd7a8u;
#else
  const char *mode = "Android (#else)";
  const uintptr_t item_safe_off = 0x1927504u;
  const uintptr_t layout_safe_off = 0x19268e4u;
#endif

  test_handler(exvkr_h_crash_guard_shop_exchange_currency_item, "item", item_safe_off);
  test_handler(exvkr_h_crash_guard_shop_exchange_currency_layout, "layout", layout_safe_off);

  printf("shop_currency test [%s]: %d passed, %d failed\n", mode, g_pass, g_fail);
  return g_fail == 0 ? 0 : 1;
}
