#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <string.h>

#include "exvkr.h"

#ifdef __APPLE__
#define COW_OFF_BASE_SCENE 0x18u
#define COW_OFF_SHOP_TYPE  0x5f4u
#define COW_NV_SHOP_SIZE   0x5f8u
#define COW_RET_LAPIS_BUY  0x65e1e0u
#define COW_RET_SUBHEADER  0x6510u
#define COW_RET_PUSH_EOS   0x65fa64u
#else
#define COW_OFF_BASE_SCENE 0x20u
#define COW_OFF_SHOP_TYPE  0x664u
#define COW_NV_SHOP_SIZE   0x670u
#define COW_RET_LAPIS_BUY  0x19404e8u
#define COW_RET_SUBHEADER  0x1929bfcu
#define COW_RET_PUSH_EOS   0x19433d8u
#endif

static const char COW_TITLE[] =
    "\xec\x9d\xb4\xea\xb3\x84\xec\x9d\x98 \xea\xb2\xb0\xec\xa0\x84 \xec\x83\x81\xec\xa0\x90";
_Static_assert(sizeof(COW_TITLE) - 1 == 23, "CoW title UTF-8 byte length must be 23");

static pthread_once_t g_cow_title_once = PTHREAD_ONCE_INIT;
static uint64_t g_cow_title_str[3] __attribute__((aligned(16)));

static void cow_init_title(void) {
  exvkr_str_init(g_cow_title_str, COW_TITLE);
}

typedef void *(*cow_new_fn)(size_t);
typedef void (*cow_nv_ctor_fn)(void *, int, int);
typedef void (*cow_change_step_fn)(void *, void *, int);

static cow_new_fn p_znew;
static cow_nv_ctor_fn p_nv_ctor;
static cow_change_step_fn p_change_step;
static pthread_once_t g_cow_resolve_once = PTHREAD_ONCE_INIT;

static void cow_resolve_syms(void) {
#ifdef __APPLE__
  p_znew = (cow_new_fn)dlsym(RTLD_DEFAULT, "_Znwm");
#else
  void *cxx = dlopen("libc++_shared.so", RTLD_NOW | RTLD_NOLOAD);
  p_znew = cxx ? (cow_new_fn)dlsym(cxx, "_Znwm") : NULL;
  if (!p_znew) p_znew = (cow_new_fn)dlsym(RTLD_DEFAULT, "_Znwm");
#endif
  p_nv_ctor = (cow_nv_ctor_fn)exvkr_sym("_ZN19NVShopItemListSceneC1Eii");
  p_change_step = (cow_change_step_fn)exvkr_sym("_ZN9GameScene15changeStepSceneEPS_b");
  if (!p_znew || !p_nv_ctor || !p_change_step) {
    EXVKR_LOG("COW_SHOP_RESOLVE_ERROR new=%p ctor=%p step=%p",
              (void *)p_znew, (void *)p_nv_ctor, (void *)p_change_step);
  }
}

int exvkr_h_cow_shop_get_text(exvkr_ctx *c) {
  uintptr_t base = exvkr_base();
  uintptr_t lr = (uintptr_t)c->x[30];
  uintptr_t ret_off;
  if (!base || lr < base) return 0;
  ret_off = lr - base;
  if (ret_off == COW_RET_SUBHEADER) {
    uintptr_t base_scene = (uintptr_t)c->x[0];
    const char *scene;
    if (!base_scene || base_scene <= COW_OFF_BASE_SCENE) return 0;
    scene = (const char *)(base_scene - COW_OFF_BASE_SCENE);
    if (*(const int32_t *)(scene + COW_OFF_SHOP_TYPE) != 7) return 0;
  } else if (ret_off != COW_RET_LAPIS_BUY) {
    return 0;
  }
  pthread_once(&g_cow_title_once, cow_init_title);
  c->x[0] = (uint64_t)(uintptr_t)g_cow_title_str;
  return 1;
}

int exvkr_h_cow_shop_push_end_of_sales(exvkr_ctx *c) {
  uintptr_t base = exvkr_base();
  uintptr_t lr = (uintptr_t)c->x[30];
  void *self;
  void *scene;
  if (!base || lr < base || (lr - base) != COW_RET_PUSH_EOS) return 0;
  self = (void *)(uintptr_t)c->x[0];
  if (!self) return 0;
  pthread_once(&g_cow_resolve_once, cow_resolve_syms);
  if (!p_znew || !p_nv_ctor || !p_change_step) return 0;
  scene = p_znew(COW_NV_SHOP_SIZE);
  if (!scene) {
    EXVKR_LOG("COW_SHOP_ALLOC_ERROR size=%u", (unsigned)COW_NV_SHOP_SIZE);
    return 0;
  }
  p_nv_ctor(scene, -1, 7);
  p_change_step(self, (char *)scene + COW_OFF_BASE_SCENE, 0);
  return 1;
}
