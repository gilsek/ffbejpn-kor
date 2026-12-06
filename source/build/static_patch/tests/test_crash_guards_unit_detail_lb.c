// Host unit test for UnitDetailObj::setLayout NULL LimitBurstMst* guard
// (Section 16 of src/jp_crash_guards.c, D1 rowid 42).
//
// Build & run BOTH iOS (__APPLE__) and Android (#else) paths on macOS/macmini:
//   cc -Wall -Wextra -Werror -I build/static_patch/tests/mock_inc -I build/static_patch/src \
//      build/static_patch/tests/test_crash_guards_unit_detail_lb.c -o /tmp/test_cg_lb_ios && /tmp/test_cg_lb_ios
//   cc -Wall -Wextra -Werror -DTEST_ANDROID_PATH -I build/static_patch/tests/mock_inc -I build/static_patch/src \
//      build/static_patch/tests/test_crash_guards_unit_detail_lb.c -o /tmp/test_cg_lb_and && /tmp/test_cg_lb_and
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#if defined(TEST_ANDROID_PATH) && defined(__APPLE__)
// macOS <sys/mman.h> declares mincore(..., char *); Android branch passes unsigned char *.
#define mincore(a, l, v) mincore((a), (l), (char *)(v))
#undef __APPLE__
#endif

#define EXVKR_ORIG_crash_guard_bc_set_lb_id 0x1000u
#define EXVKR_ORIG_crash_guard_bu_auto_skill 0x2000u
#define EXVKR_ORIG_crash_guard_bu_nvx_skill  0x3000u

#include "exvkr.h"

static int g_log_count = 0;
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

uintptr_t exvkr_base(void) { return 0x100000u; }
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

static int is_zero_24(const void *p) {
  const uint8_t *b = (const uint8_t *)p;
  for (size_t i = 0; i < 24; i++) {
    if (b[i] != 0) return 0;
  }
  return 1;
}

int main(void) {
  _Alignas(16) uint8_t dummy_mst[0x100];
  _Alignas(16) uint8_t dummy_str[24];
  memset(dummy_mst, 0x5A, sizeof(dummy_mst));
  memset(dummy_str, 0x41, sizeof(dummy_str));
  exvkr_ctx c;

#if defined(__APPLE__)
  const char *mode = "iOS (__APPLE__)";

  // 1. NULL LimitBurstMst* (x21=0), SkillMstBase::getName() returned x0=0x48
  g_log_count = 0;
  memset(&c, 0, sizeof(c));
  c.x[21] = 0;
  c.x[0] = 0x48;
  check(exvkr_h_crash_guard_unit_detail_lb_name(&c) == 0, "iOS NULL x21 returns 0 (attach)");
  check(c.x[0] >= 0x10000u && (c.x[0] & 15u) == 0u, "iOS substituted x0 is 16B-aligned valid ptr");
  check(is_zero_24((const void *)(uintptr_t)c.x[0]), "iOS substituted std::string is 24 zero bytes");
  check(((const int8_t *)(uintptr_t)c.x[0])[0x17] == 0, "iOS byte[0x17] sign bit is 0 (short SSO)");
  check(c.x[21] == 0 && g_log_count == 1, "iOS preserves x21 and logs once");
  uint64_t empty_ptr = c.x[0];

  // 2. Low invalid LimitBurstMst* (x21=0x200, x0=0x248)
  memset(&c, 0, sizeof(c));
  c.x[21] = 0x200;
  c.x[0] = 0x248;
  check(exvkr_h_crash_guard_unit_detail_lb_name(&c) == 0 && c.x[0] == empty_ptr,
        "iOS low invalid x21 substitutes empty std::string");

  // 3. Valid x21 but low invalid x0 (x0=0x48)
  memset(&c, 0, sizeof(c));
  c.x[21] = (uintptr_t)dummy_mst;
  c.x[0] = 0x48;
  check(exvkr_h_crash_guard_unit_detail_lb_name(&c) == 0 && c.x[0] == empty_ptr,
        "iOS low invalid x0 substitutes empty std::string");

  // 4. Valid x21 and valid x0 (normal unit with LB) -> untouched, no log
  int logs_before = g_log_count;
  memset(&c, 0, sizeof(c));
  c.x[21] = (uintptr_t)dummy_mst;
  c.x[0] = (uintptr_t)dummy_str;
  check(exvkr_h_crash_guard_unit_detail_lb_name(&c) == 0 &&
        c.x[0] == (uintptr_t)dummy_str && c.x[21] == (uintptr_t)dummy_mst &&
        g_log_count == logs_before,
        "iOS valid x21+x0 left untouched without logging");
#else
  const char *mode = "Android (#else)";

  // 1. NULL LimitBurstMst* (x25=0), `add x1, x25, #0x48` produced x1=0x48 (exact D1 rowid 42)
  g_log_count = 0;
  memset(&c, 0, sizeof(c));
  c.x[25] = 0;
  c.x[1] = 0x48;
  check(exvkr_h_crash_guard_unit_detail_lb_name(&c) == 0, "Android NULL x25 returns 0 (attach)");
  check(c.x[1] >= 0x10000u && (c.x[1] & 15u) == 0u, "Android substituted x1 is 16B-aligned valid ptr");
  check(is_zero_24((const void *)(uintptr_t)c.x[1]), "Android substituted std::string is 24 zero bytes");
  check((((const uint8_t *)(uintptr_t)c.x[1])[0] & 1u) == 0u, "Android byte[0] LSB is 0 (NDK short SSO)");
  check(c.x[25] == 0 && g_log_count == 1, "Android preserves x25 and logs once");
  uint64_t empty_ptr = c.x[1];

  // 2. Low invalid LimitBurstMst* (x25=0x200, x1=0x248)
  memset(&c, 0, sizeof(c));
  c.x[25] = 0x200;
  c.x[1] = 0x248;
  check(exvkr_h_crash_guard_unit_detail_lb_name(&c) == 0 && c.x[1] == empty_ptr,
        "Android low invalid x25 substitutes empty std::string");

  // 3. Valid x25 but low invalid x1 (x1=0x48)
  memset(&c, 0, sizeof(c));
  c.x[25] = (uintptr_t)dummy_mst;
  c.x[1] = 0x48;
  check(exvkr_h_crash_guard_unit_detail_lb_name(&c) == 0 && c.x[1] == empty_ptr,
        "Android low invalid x1 substitutes empty std::string");

  // 4. Valid x25 and valid x1 (normal unit with LB) -> untouched, no log
  int logs_before = g_log_count;
  memset(&c, 0, sizeof(c));
  c.x[25] = (uintptr_t)dummy_mst;
  c.x[1] = (uintptr_t)dummy_str;
  check(exvkr_h_crash_guard_unit_detail_lb_name(&c) == 0 &&
        c.x[1] == (uintptr_t)dummy_str && c.x[25] == (uintptr_t)dummy_mst &&
        g_log_count == logs_before,
        "Android valid x25+x1 left untouched without logging");
#endif

  printf("[%s] RESULT: %d passed, %d failed\n", mode, g_pass, g_fail);
  return g_fail == 0 ? 0 : 1;
}
