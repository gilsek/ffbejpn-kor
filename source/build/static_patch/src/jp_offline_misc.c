#include <stdint.h>

#include "exvkr.h"
#include "exvkr_sites.h"

int exvkr_h_offline_rm_resume_ctor(exvkr_ctx *c) {
  uint64_t self = c->x[0];
  exvkr_call_orig(c, offline_rm_resume_ctor);
  if (self) *(int32_t *)((char *)(uintptr_t)self + 0x30) = -1;
  return 1;
}

int exvkr_h_offline_rm_resume_shared(exvkr_ctx *c) {
  static int fixed;
  char *r;
  exvkr_call_orig(c, offline_rm_resume_shared);
  r = (char *)(uintptr_t)c->x[0];
  if (fixed || !r) return 1;
  fixed = 1;
  if (*(int32_t *)(r + 0x30) == 0) {
    *(int32_t *)(r + 0x30) = -1;
    EXVKR_LOG("RM_RESUME_STATE_INIT -1");
  }
  return 1;
}

int exvkr_h_offline_download_confirm(exvkr_ctx *c) {
  char *t = (char *)(uintptr_t)c->x[0];
  if (t && *(uint8_t *)(t + EXVKR_SCENE_OFF(0x545)) == 0) {
    *(uint8_t *)(t + EXVKR_SCENE_OFF(0x545)) = 1;
    *(uint8_t *)(t + EXVKR_SCENE_OFF(0x546)) = 1;
    EXVKR_LOG("DOWNLOAD_CONFIRM_AUTO_YES");
  }
  return 0;
}

int exvkr_h_offline_ticket_no_group(exvkr_ctx *c) {
  static unsigned guarded;
  const char *self = (const char *)(uintptr_t)c->x[0];
  if (!self || *(const int32_t *)(self + 0x88) > 0) return 0;
  exvkr_call_orig(c, offline_ticket_no_group);
  if ((int32_t)c->x[0]) {
    c->x[0] = 0;
    if (++guarded <= 5) EXVKR_LOG("GACHA_TICKET_NO_GROUP_GUARD");
  }
  return 1;
}

#ifdef __APPLE__
#define OFF_OPELOGIN_SHARED  0x04c5cb0
#define OFF_CHANGE_SCENE_1I  0x00d6674
#else
#define OFF_OPELOGIN_SHARED  0x1d6db3c
#define OFF_CHANGE_SCENE_1I  0x1a29184
#endif

int exvkr_h_offline_login_bonus_next_scene(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[19];
  exvkr_call_orig(c, offline_login_bonus_next_scene);
  if ((int32_t)c->x[0] == 0x4652) {
    typedef void *(*shared_fn)(void);
    typedef void (*change_fn)(void *, int32_t);
    void *ope = EXVKR_FN(shared_fn, OFF_OPELOGIN_SHARED)();
    int32_t serial = ope ? *(int32_t *)((char *)ope + 0x24) : 0;
    if (serial <= 0 && self) {
      EXVKR_FN(change_fn, OFF_CHANGE_SCENE_1I)(self, 0x64);
      c->x[0] = 0x64;
      EXVKR_LOG("LOGIN_BONUS_SKIP_WEEKLY -> HomeScene(100)");
    }
  }
  return 1;
}
