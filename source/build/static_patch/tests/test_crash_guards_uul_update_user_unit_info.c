#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define EXVKR_ORIG_crash_guard_bc_set_lb_id 0x1000u
#define EXVKR_ORIG_crash_guard_bu_auto_skill 0x2000u
#define EXVKR_ORIG_crash_guard_bu_nvx_skill  0x3000u
#define EXVKR_ORIG_crash_guard_monster_explain_get 0x4000u

#include "exvkr.h"

static int g_log_count = 0;
static uintptr_t g_base = 0;

int __android_log_print(int prio, const char *tag, const char *fmt, ...) {
  (void)prio;
  (void)tag;
  (void)fmt;
  g_log_count++;
  return 0;
}

uintptr_t exvkr_base(void) { return g_base; }
int exvkr_should_log(unsigned n) { return n <= 10; }
void *exvkr_sym(const char *mangled) { (void)mangled; return NULL; }
const char *exvkr_str_data(const void *s, size_t *len) { (void)s; (void)len; return NULL; }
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

static uintptr_t g_fake_vtbl;
static uintptr_t g_fake_fn;

static uint8_t *make_info(int valid) {
  uint8_t *info = calloc(1, 0x100);
  if (valid) {
    *(uintptr_t *)info = g_fake_vtbl;
  } else {
    *(uintptr_t *)info = (uintptr_t)0xdead1000u;
  }
  return info;
}

static uint8_t *make_ui(uint8_t *info) {
  uint8_t *ui = calloc(1, 0x300);
  *(void **)(ui + 0x248) = info;
  return ui;
}

static uint8_t *make_node(uint8_t *ui, uint8_t *next) {
  uint8_t *node = calloc(1, 0x200);
  *(void **)(node + 0x108) = ui;
  *(void **)(node + 0x120) = next;
  return node;
}

static uint8_t *make_self(uint8_t *dict) {
  uint8_t *self = calloc(1, 0x100);
  *(void **)(self + 0x30) = dict;
  return self;
}

static int run_guard(uint8_t *self, exvkr_ctx *c) {
  memset(c, 0, sizeof(*c));
  c->x[0] = (uint64_t)(uintptr_t)self;
  return exvkr_h_crash_guard_uul_update_user_unit_info(c);
}

static void test_valid(void) {
  uint8_t *node2 = make_node(make_ui(make_info(1)), NULL);
  uint8_t *node1 = make_node(make_ui(make_info(1)), node2);
  uint8_t *self = make_self(node1);
  exvkr_ctx c;
  int logs_before = g_log_count;
  check(run_guard(self, &c) == 0, "valid entries return 0 (orig)");
  check(c.x[0] == (uint64_t)(uintptr_t)self, "valid leaves x0 untouched");
  check(g_log_count == logs_before, "valid does not log");
}

static void test_stale_vtbl(void) {
  uint8_t *node2 = make_node(make_ui(make_info(0)), NULL);
  uint8_t *node1 = make_node(make_ui(make_info(1)), node2);
  uint8_t *self = make_self(node1);
  exvkr_ctx c;
  int logs_before = g_log_count;
  check(run_guard(self, &c) == 1, "second entry stale vtbl returns 1 (skip)");
  check(c.x[0] == 0, "stale vtbl zeroes x0");
  check(g_log_count > logs_before, "stale vtbl logs once");
}

static void test_bad_slot_fn(void) {
  uint8_t *info = make_info(1);
  *(uintptr_t *)(g_fake_vtbl + 0x218) = (uintptr_t)info;
  uint8_t *self = make_self(make_node(make_ui(info), NULL));
  exvkr_ctx c;
  check(run_guard(self, &c) == 1, "slot fn outside text returns 1 (skip)");
  check(c.x[0] == 0, "bad slot fn zeroes x0");
  *(uintptr_t *)(g_fake_vtbl + 0x218) = g_fake_fn;
}

static void test_null_info(void) {
  uint8_t *self = make_self(make_node(make_ui(NULL), NULL));
  exvkr_ctx c;
  check(run_guard(self, &c) == 1, "NULL info returns 1 (skip)");
  check(c.x[0] == 0, "NULL info zeroes x0");
}

static void test_null_dict_and_self(void) {
  exvkr_ctx c;
  uint8_t *self = make_self(NULL);
  check(run_guard(self, &c) == 0, "NULL dict returns 0 (orig early-out)");
  check(run_guard(NULL, &c) == 1, "NULL self returns 1 (skip)");
  check(c.x[0] == 0, "NULL self zeroes x0");
}

int main(void) {
  size_t span = (size_t)CG_VTBL_HI + 0x1000;
  void *base = mmap(NULL, span, PROT_READ | PROT_WRITE,
                    MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (base == MAP_FAILED) {
    fprintf(stderr, "FAIL: mmap fake image\n");
    return 1;
  }
  g_base = (uintptr_t)base;
  g_fake_vtbl = g_base + CG_VTBL_LO + 0x1000;
  g_fake_fn = g_base + CG_TEXT_LO + 0x100;
  *(uintptr_t *)(g_fake_vtbl + 0x218) = g_fake_fn;

  test_valid();
  test_stale_vtbl();
  test_bad_slot_fn();
  test_null_info();
  test_null_dict_and_self();

  printf("uul_update_user_unit_info test: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail == 0 ? 0 : 1;
}
