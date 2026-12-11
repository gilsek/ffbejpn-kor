#include <dlfcn.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "exvkr.h"

static uintptr_t g_base = 0x100000u;
static int g_log_count = 0;

#ifdef __APPLE__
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
static int g_str_init_calls = 0;
static void *g_str_init_ptr = NULL;
static char g_str_init_val[64];

const char *exvkr_str_data(const void *s, size_t *len) {
  (void)s;
  if (len) *len = 0;
  return "";
}
void exvkr_str_init(void *s, const char *v) {
  unsigned char *b = (unsigned char *)s;
  size_t n = v ? strlen(v) : 0;
  g_str_init_calls++;
  g_str_init_ptr = s;
  if (v && n < sizeof(g_str_init_val)) {
    memcpy(g_str_init_val, v, n + 1);
  } else {
    g_str_init_val[0] = 0;
  }
  memset(b, 0, 24);
  if (n <= 22) {
#ifdef __APPLE__
    if (n) memcpy(b, v, n);
    b[23] = (unsigned char)n;
#else
    b[0] = (unsigned char)(n << 1);
    if (n) memcpy(b + 1, v, n);
#endif
  } else {
    uint64_t cap = (uint64_t)((n + 16u) & ~15u);
    uint64_t sz = (uint64_t)n;
    const char *ptr = g_str_init_val;
#ifdef __APPLE__
    uint64_t cap_word = cap | ((uint64_t)1u << 63);
    memcpy(b, &ptr, sizeof(ptr));
    memcpy(b + 8, &sz, sizeof(sz));
    memcpy(b + 16, &cap_word, sizeof(cap_word));
#else
    uint64_t cap_word = cap | 1u;
    memcpy(b, &cap_word, sizeof(cap_word));
    memcpy(b + 8, &sz, sizeof(sz));
    memcpy(b + 16, &ptr, sizeof(ptr));
#endif
  }
}
void exvkr_str_destroy(void *s) { (void)s; }
void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn) { (void)c; (void)fn; }

static _Alignas(16) uint8_t g_scene_alloc[0x800];
static int g_znew_null = 0;
static size_t g_znew_size = 0;
static int g_znew_calls = 0;

static int g_ctor_calls = 0;
static void *g_ctor_scene = NULL;
static int g_ctor_arg1 = 0;
static int g_ctor_arg2 = 0;

static int g_step_calls = 0;
static void *g_step_self = NULL;
static void *g_step_scene = NULL;
static int g_step_flag = -1;

static int g_hide_znew = 0;
static int g_hide_ctor = 0;
static int g_hide_step = 0;
#ifndef __APPLE__
static int g_dlopen_null = 0;
#endif

static void *mock_znew(size_t sz) {
  g_znew_calls++;
  g_znew_size = sz;
  if (g_znew_null) return NULL;
  memset(g_scene_alloc, 0, sizeof(g_scene_alloc));
  return g_scene_alloc;
}

static void mock_nv_ctor(void *scene, int a1, int a2) {
  g_ctor_calls++;
  g_ctor_scene = scene;
  g_ctor_arg1 = a1;
  g_ctor_arg2 = a2;
}

static void mock_change_step(void *self, void *scene, int flag) {
  g_step_calls++;
  g_step_self = self;
  g_step_scene = scene;
  g_step_flag = flag;
}

#ifndef __APPLE__
static void *test_dlopen(const char *filename, int flag) {
  (void)filename;
  (void)flag;
  return g_dlopen_null ? NULL : (void *)(uintptr_t)0x1234u;
}
#endif

static void *test_dlsym(void *handle, const char *symbol) {
  (void)handle;
  if (!g_hide_znew && symbol && strcmp(symbol, "_Znwm") == 0) {
    return (void *)(uintptr_t)mock_znew;
  }
  return NULL;
}

void *exvkr_sym(const char *mangled) {
  if (!mangled) return NULL;
  if (!g_hide_ctor && strcmp(mangled, "_ZN19NVShopItemListSceneC1Eii") == 0) {
    return (void *)(uintptr_t)mock_nv_ctor;
  }
  if (!g_hide_step && strcmp(mangled, "_ZN9GameScene15changeStepSceneEPS_b") == 0) {
    return (void *)(uintptr_t)mock_change_step;
  }
  return NULL;
}

#define dlopen test_dlopen
#define dlsym test_dlsym
#include "jp_cow_shop.c"
#undef dlopen
#undef dlsym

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

static void reset_resolve_state(void) {
  pthread_once_t init = PTHREAD_ONCE_INIT;
  g_cow_resolve_once = init;
  p_znew = NULL;
  p_nv_ctor = NULL;
  p_change_step = NULL;
  g_znew_null = 0;
  g_znew_size = 0;
  g_znew_calls = 0;
  g_ctor_calls = 0;
  g_ctor_scene = NULL;
  g_ctor_arg1 = 0;
  g_ctor_arg2 = 0;
  g_step_calls = 0;
  g_step_self = NULL;
  g_step_scene = NULL;
  g_step_flag = -1;
  g_hide_znew = 0;
  g_hide_ctor = 0;
  g_hide_step = 0;
#ifndef __APPLE__
  g_dlopen_null = 0;
#endif
}

int main(void) {
  exvkr_ctx c;
  _Alignas(16) uint8_t scene[COW_NV_SHOP_SIZE];
  _Alignas(16) uint8_t self_buf[64];

  g_base = 0;
  memset(&c, 0, sizeof(c));
  c.x[30] = 0x1000u;
  check(exvkr_h_cow_shop_get_text(&c) == 0, "get_text base=0 returns 0");

  g_base = 0x100000u;
  memset(&c, 0, sizeof(c));
  c.x[30] = g_base - 4u;
  check(exvkr_h_cow_shop_get_text(&c) == 0, "get_text lr<base returns 0");

  memset(&c, 0, sizeof(c));
  c.x[30] = g_base + 0x1234u;
  c.x[0] = 0x5555u;
  check(exvkr_h_cow_shop_get_text(&c) == 0 && c.x[0] == 0x5555u,
        "get_text unrelated caller returns 0");

  memset(&c, 0, sizeof(c));
  c.x[30] = g_base + COW_RET_LAPIS_BUY;
  c.x[0] = 0x5555u;
  check(exvkr_h_cow_shop_get_text(&c) == 1, "get_text lapis buy returns 1");
  check(g_str_init_calls == 1 && g_str_init_ptr == g_cow_title_str,
        "get_text initializes title once via exvkr_str_init");
  check(strcmp(g_str_init_val,
               "\xec\x9d\xb4\xea\xb3\x84\xec\x9d\x98 \xea\xb2\xb0\xec\xa0\x84 \xec\x83\x81\xec\xa0\x90") == 0 &&
        strlen(g_str_init_val) == 23,
        "get_text passes 23-byte UTF-8 title");
  check(c.x[0] == (uint64_t)(uintptr_t)g_cow_title_str && (c.x[0] & 15u) == 0u,
        "get_text lapis buy sets 16B-aligned string");
  {
    const unsigned char *b = (const unsigned char *)(uintptr_t)c.x[0];
    const char *d = NULL;
    uint64_t sz = 0;
#ifdef __APPLE__
    memcpy(&d, b, sizeof(d));
    memcpy(&sz, b + 8, sizeof(sz));
    check((b[23] & 0x80u) != 0 && sz == 23u && d != NULL &&
          memcmp(d, "\xec\x9d\xb4\xea\xb3\x84\xec\x9d\x98 \xea\xb2\xb0\xec\xa0\x84 \xec\x83\x81\xec\xa0\x90", 24) == 0,
          "iOS libc++ long layout matches title");
#else
    memcpy(&sz, b + 8, sizeof(sz));
    memcpy(&d, b + 16, sizeof(d));
    check((b[0] & 1u) != 0 && sz == 23u && d != NULL &&
          memcmp(d, "\xec\x9d\xb4\xea\xb3\x84\xec\x9d\x98 \xea\xb2\xb0\xec\xa0\x84 \xec\x83\x81\xec\xa0\x90", 24) == 0,
          "Android libc++ long layout matches title");
#endif
  }

  memset(&c, 0, sizeof(c));
  c.x[30] = g_base + COW_RET_SUBHEADER;
  c.x[0] = 0;
  check(exvkr_h_cow_shop_get_text(&c) == 0, "get_text subheader null base_scene returns 0");

  memset(&c, 0, sizeof(c));
  c.x[30] = g_base + COW_RET_SUBHEADER;
  c.x[0] = COW_OFF_BASE_SCENE;
  check(exvkr_h_cow_shop_get_text(&c) == 0, "get_text subheader low base_scene returns 0");

  {
    const int32_t non_cow[3] = {4, 5, 6};
    for (int i = 0; i < 3; i++) {
      memset(scene, 0, sizeof(scene));
      memcpy(scene + COW_OFF_SHOP_TYPE, &non_cow[i], sizeof(int32_t));
      memset(&c, 0, sizeof(c));
      c.x[30] = g_base + COW_RET_SUBHEADER;
      c.x[0] = (uint64_t)(uintptr_t)(scene + COW_OFF_BASE_SCENE);
      check(exvkr_h_cow_shop_get_text(&c) == 0 &&
            c.x[0] == (uint64_t)(uintptr_t)(scene + COW_OFF_BASE_SCENE),
            "get_text subheader shopType 4/5/6 passes through");
    }
  }

  {
    const int32_t cow_type = 7;
    memset(scene, 0, sizeof(scene));
    memcpy(scene + COW_OFF_SHOP_TYPE, &cow_type, sizeof(int32_t));
    memset(&c, 0, sizeof(c));
    c.x[30] = g_base + COW_RET_SUBHEADER;
    c.x[0] = (uint64_t)(uintptr_t)(scene + COW_OFF_BASE_SCENE);
    check(exvkr_h_cow_shop_get_text(&c) == 1 &&
          c.x[0] == (uint64_t)(uintptr_t)g_cow_title_str &&
          g_str_init_calls == 1,
          "get_text subheader shopType 7 replaces title without re-init");
  }

  g_base = 0;
  memset(&c, 0, sizeof(c));
  c.x[30] = 0x1000u;
  c.x[0] = (uint64_t)(uintptr_t)self_buf;
  check(exvkr_h_cow_shop_push_end_of_sales(&c) == 0, "push_eos base=0 returns 0");

  g_base = 0x100000u;
  memset(&c, 0, sizeof(c));
  c.x[30] = g_base - 4u;
  c.x[0] = (uint64_t)(uintptr_t)self_buf;
  check(exvkr_h_cow_shop_push_end_of_sales(&c) == 0, "push_eos lr<base returns 0");

  memset(&c, 0, sizeof(c));
  c.x[30] = g_base + 0x1234u;
  c.x[0] = (uint64_t)(uintptr_t)self_buf;
  check(exvkr_h_cow_shop_push_end_of_sales(&c) == 0, "push_eos wrong lr returns 0");

  memset(&c, 0, sizeof(c));
  c.x[30] = g_base + COW_RET_PUSH_EOS;
  c.x[0] = 0;
  check(exvkr_h_cow_shop_push_end_of_sales(&c) == 0, "push_eos null self returns 0");

  reset_resolve_state();
  g_hide_znew = 1;
  memset(&c, 0, sizeof(c));
  c.x[30] = g_base + COW_RET_PUSH_EOS;
  c.x[0] = (uint64_t)(uintptr_t)self_buf;
  check(exvkr_h_cow_shop_push_end_of_sales(&c) == 0 && g_ctor_calls == 0 && g_step_calls == 0,
        "push_eos missing _Znwm returns 0");

  reset_resolve_state();
  g_hide_ctor = 1;
  check(exvkr_h_cow_shop_push_end_of_sales(&c) == 0 && g_znew_calls == 0 && g_step_calls == 0,
        "push_eos missing NVShopItemListScene ctor returns 0");

  reset_resolve_state();
  g_hide_step = 1;
  check(exvkr_h_cow_shop_push_end_of_sales(&c) == 0 && g_znew_calls == 0 && g_ctor_calls == 0,
        "push_eos missing changeStepScene returns 0");

  reset_resolve_state();
  g_znew_null = 1;
  check(exvkr_h_cow_shop_push_end_of_sales(&c) == 0 && g_znew_calls == 1 &&
        g_ctor_calls == 0 && g_step_calls == 0,
        "push_eos _Znwm NULL returns 0 without ctor/changeStep");

#ifndef __APPLE__
  reset_resolve_state();
  g_dlopen_null = 0;
  check(exvkr_h_cow_shop_push_end_of_sales(&c) == 1 &&
        g_znew_calls == 1 && g_znew_size == COW_NV_SHOP_SIZE &&
        g_ctor_calls == 1 && g_ctor_scene == g_scene_alloc &&
        g_ctor_arg1 == -1 && g_ctor_arg2 == 7 &&
        g_step_calls == 1 && g_step_self == self_buf &&
        g_step_scene == (void *)(g_scene_alloc + COW_OFF_BASE_SCENE) && g_step_flag == 0,
        "push_eos dlopen primary path creates shopType 7 and transitions");
#endif

  reset_resolve_state();
#ifndef __APPLE__
  g_dlopen_null = 1;
#endif
  check(exvkr_h_cow_shop_push_end_of_sales(&c) == 1 &&
        g_znew_calls == 1 && g_znew_size == COW_NV_SHOP_SIZE &&
        g_ctor_calls == 1 && g_ctor_scene == g_scene_alloc &&
        g_ctor_arg1 == -1 && g_ctor_arg2 == 7 &&
        g_step_calls == 1 && g_step_self == self_buf &&
        g_step_scene == (void *)(g_scene_alloc + COW_OFF_BASE_SCENE) && g_step_flag == 0,
        "push_eos RTLD_DEFAULT fallback creates shopType 7 and transitions");

  printf("RESULT: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail == 0 ? 0 : 1;
}
