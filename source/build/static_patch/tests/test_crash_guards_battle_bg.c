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

static void *fake_new(size_t n) { return malloc(n); }
static void fake_tex_ctor(void *p) { memset(p, 0xAA, 0x18); }

static int g_sym_fail = 0;

void *exvkr_sym(const char *mangled) {
  if (g_sym_fail) return NULL;
  if (strcmp(mangled, "_Znwm") == 0) return (void *)fake_new;
  if (strcmp(mangled, "_ZN7cocos2d9Texture2DC1Ev") == 0) return (void *)fake_tex_ctor;
  return NULL;
}

const char *exvkr_str_data(const void *s, size_t *len) {
  static const char *path = "bg/missing_bg.png";
  (void)s;
  if (len) *len = strlen(path);
  return path;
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

static void test_sprite_tex(void) {
  _Alignas(16) uint8_t dummy_tex[0x60];
  memset(dummy_tex, 0, sizeof(dummy_tex));
  exvkr_ctx c;
  int logs_before;

  memset(&c, 0, sizeof(c));
  c.x[0] = 0;
  logs_before = g_log_count;
  check(exvkr_h_crash_guard_battle_bg_sprite_tex(&c) == 1, "sprite NULL returns 1 (skip)");
  check(c.x[0] == 0, "sprite NULL keeps x0 zero");
  check(g_log_count > logs_before, "sprite NULL logs once");

  memset(&c, 0, sizeof(c));
  c.x[0] = (uint64_t)(uintptr_t)dummy_tex;
  logs_before = g_log_count;
  check(exvkr_h_crash_guard_battle_bg_sprite_tex(&c) == 0, "sprite valid returns 0 (orig)");
  check(c.x[0] == (uint64_t)(uintptr_t)dummy_tex && g_log_count == logs_before,
        "sprite valid leaves x0 untouched without logging");

  memset(&c, 0, sizeof(c));
  c.x[0] = (uint64_t)(uintptr_t)dummy_tex | (0xb4ULL << 56);
  check(exvkr_h_crash_guard_battle_bg_sprite_tex(&c) == 0, "sprite TBI-tagged valid returns 0");
}

static void test_cell_add_texture(void) {
  _Alignas(16) uint8_t dummy_tex[0x60];
  memset(dummy_tex, 0, sizeof(dummy_tex));
  exvkr_ctx c;
  int logs_before;
  void *first_dummy;

  memset(&c, 0, sizeof(c));
  c.x[20] = (uint64_t)(uintptr_t)dummy_tex;
  c.sp = (uint64_t)(uintptr_t)dummy_tex;
  logs_before = g_log_count;
  check(exvkr_h_crash_guard_ss_cell_add_texture(&c) == 0, "add_texture valid returns 0 (attach)");
  check(c.x[20] == (uint64_t)(uintptr_t)dummy_tex && g_log_count == logs_before,
        "add_texture valid leaves x20 untouched without logging");

  memset(&c, 0, sizeof(c));
  c.x[20] = 0;
  c.sp = (uint64_t)(uintptr_t)dummy_tex;
  logs_before = g_log_count;
  check(exvkr_h_crash_guard_ss_cell_add_texture(&c) == 0, "add_texture NULL returns 0 (attach)");
  check((uintptr_t)c.x[20] >= 0x10000u, "add_texture NULL substitutes dummy texture");
  check(g_log_count > logs_before, "add_texture NULL logs once");
  first_dummy = (void *)(uintptr_t)c.x[20];
  if (first_dummy) {
    const uint8_t *tex = (const uint8_t *)first_dummy;
    check(*(const int32_t *)(tex + 0x28) == 1, "dummy pixelsWide is 1");
    check(*(const int32_t *)(tex + 0x2c) == 1, "dummy pixelsHigh is 1");
    check(*(const float *)(tex + 0x3c) == 1.0f, "dummy content width is 1");
    check(*(const float *)(tex + 0x40) == 1.0f, "dummy content height is 1");
  }

  memset(&c, 0, sizeof(c));
  c.x[20] = 0;
  c.sp = (uint64_t)(uintptr_t)dummy_tex;
  check(exvkr_h_crash_guard_ss_cell_add_texture(&c) == 0, "add_texture NULL again returns 0");
  check((void *)(uintptr_t)c.x[20] == first_dummy, "dummy texture is created once and reused");
}

static void test_dummy_unavailable(void) {
  _Alignas(16) uint8_t dummy_tex[0x60];
  memset(dummy_tex, 0, sizeof(dummy_tex));
  exvkr_ctx c;
  int logs_before;

  g_sym_fail = 1;
  memset(&c, 0, sizeof(c));
  c.x[20] = 0;
  c.sp = (uint64_t)(uintptr_t)dummy_tex;
  logs_before = g_log_count;
  check(exvkr_h_crash_guard_ss_cell_add_texture(&c) == 0, "dummy unavailable add_texture returns 0");
  check(c.x[20] == 0, "dummy unavailable add_texture leaves x20 NULL");
  check(g_log_count > logs_before, "dummy unavailable logs once");

  memset(&c, 0, sizeof(c));
  c.x[20] = 0;
  c.sp = (uint64_t)(uintptr_t)dummy_tex;
  logs_before = g_log_count;
  check(exvkr_h_crash_guard_ss_cell_add_texture(&c) == 0, "dummy unavailable again returns 0");
  check(g_log_count == logs_before, "dummy unavailable does not log again");

  memset(&c, 0, sizeof(c));
  c.x[0] = 0;
  check(exvkr_h_crash_guard_battle_bg_set_tex(&c) == 0, "dummy unavailable set_tex returns 0");
  check(c.x[0] == 0, "dummy unavailable set_tex leaves x0 NULL");
  g_sym_fail = 0;
}

static void test_effect_tex(void) {
  _Alignas(16) uint8_t dummy_tex[0x60];
  memset(dummy_tex, 0, sizeof(dummy_tex));
  exvkr_ctx c;
  int logs_before;

  memset(&c, 0, sizeof(c));
  c.x[22] = 0;
  c.x[9] = 0x1234;
  logs_before = g_log_count;
  check(exvkr_h_crash_guard_battle_bg_effect_tex(&c) == 0, "effect_tex NULL returns 0 (attach)");
  check(c.x[9] == 0, "effect_tex NULL forces x9 zero to skip effect");
  check(g_log_count > logs_before, "effect_tex NULL logs once");

  memset(&c, 0, sizeof(c));
  c.x[22] = (uint64_t)(uintptr_t)dummy_tex;
  c.x[9] = 0x1234;
  logs_before = g_log_count;
  check(exvkr_h_crash_guard_battle_bg_effect_tex(&c) == 0, "effect_tex valid returns 0");
  check(c.x[9] == 0x1234 && g_log_count == logs_before,
        "effect_tex valid leaves x9 untouched without logging");

  memset(&c, 0, sizeof(c));
  c.x[22] = (uint64_t)(uintptr_t)dummy_tex | (0xb4ULL << 56);
  c.x[9] = 0x1234;
  check(exvkr_h_crash_guard_battle_bg_effect_tex(&c) == 0, "effect_tex TBI-tagged valid returns 0");
  check(c.x[9] == 0x1234, "effect_tex TBI-tagged valid leaves x9 untouched");
}

static void test_set_tex(void) {
  _Alignas(16) uint8_t dummy_tex[0x60];
  memset(dummy_tex, 0, sizeof(dummy_tex));
  exvkr_ctx c;
  int logs_before;

  memset(&c, 0, sizeof(c));
  c.x[0] = (uint64_t)(uintptr_t)dummy_tex;
  logs_before = g_log_count;
  check(exvkr_h_crash_guard_battle_bg_set_tex(&c) == 0, "set_tex valid returns 0 (attach)");
  check(c.x[0] == (uint64_t)(uintptr_t)dummy_tex && g_log_count == logs_before,
        "set_tex valid leaves x0 untouched without logging");

  memset(&c, 0, sizeof(c));
  c.x[0] = 0;
  logs_before = g_log_count;
  check(exvkr_h_crash_guard_battle_bg_set_tex(&c) == 0, "set_tex NULL returns 0 (attach)");
  check((uintptr_t)c.x[0] >= 0x10000u, "set_tex NULL substitutes dummy texture in x0");
  check(g_log_count > logs_before, "set_tex NULL logs once");
}

int main(void) {
#if defined(__APPLE__)
  const char *mode = "iOS (__APPLE__)";
#else
  const char *mode = "Android (#else)";
#endif

  test_dummy_unavailable();
  test_sprite_tex();
  test_cell_add_texture();
  test_effect_tex();
  test_set_tex();

  printf("battle_bg test [%s]: %d passed, %d failed\n", mode, g_pass, g_fail);
  return g_fail == 0 ? 0 : 1;
}
