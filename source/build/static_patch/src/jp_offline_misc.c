#include <stdint.h>
#include <string.h>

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

typedef void (*exvkr_set_scale_fn)(void *, float);
typedef void (*exvkr_set_opacity_fn)(void *, uint8_t);
typedef void (*exvkr_run_action_fn)(void *, void *);
typedef void *(*exvkr_delay_time_fn)(float);
typedef void *(*exvkr_scale_to_fn)(float, float);
typedef void *(*exvkr_fade_in_fn)(float);
typedef void *(*exvkr_fade_to_fn)(float, uint8_t);
typedef void *(*exvkr_spawn_two_fn)(void *, void *);
typedef void *(*exvkr_seq_two_fn)(void *, void *);

typedef struct {
  exvkr_set_scale_fn set_scale;
  exvkr_set_opacity_fn set_opacity;
  exvkr_run_action_fn run_action;
  exvkr_delay_time_fn delay_time;
  exvkr_scale_to_fn scale_to;
  exvkr_fade_in_fn fade_in;
  exvkr_fade_to_fn fade_to;
  exvkr_spawn_two_fn spawn_two;
  exvkr_seq_two_fn seq_two;
} exvkr_home_icon_anim_fns;

static int exvkr_home_icon_anim_resolve(exvkr_home_icon_anim_fns *f) {
  static exvkr_home_icon_anim_fns cached;
  static int ready;
  if (ready) {
    *f = cached;
    return 1;
  }
  f->set_scale = (exvkr_set_scale_fn)exvkr_sym("_ZN7cocos2d6Sprite8setScaleEf");
  f->set_opacity = (exvkr_set_opacity_fn)exvkr_sym("_ZN7cocos2d4Node10setOpacityEh");
  f->run_action = (exvkr_run_action_fn)exvkr_sym("_ZN7cocos2d4Node9runActionEPNS_6ActionE");
  f->delay_time = (exvkr_delay_time_fn)exvkr_sym("_ZN7cocos2d9DelayTime6createEf");
  f->scale_to = (exvkr_scale_to_fn)exvkr_sym("_ZN7cocos2d7ScaleTo6createEff");
  f->fade_in = (exvkr_fade_in_fn)exvkr_sym("_ZN7cocos2d6FadeIn6createEf");
  f->fade_to = (exvkr_fade_to_fn)exvkr_sym("_ZN7cocos2d6FadeTo6createEfh");
  f->spawn_two = (exvkr_spawn_two_fn)exvkr_sym(
      "_ZN7cocos2d5Spawn20createWithTwoActionsEPNS_16FiniteTimeActionES2_");
  f->seq_two = (exvkr_seq_two_fn)exvkr_sym(
      "_ZN7cocos2d8Sequence20createWithTwoActionsEPNS_16FiniteTimeActionES2_");
  if (!f->set_scale || !f->set_opacity || !f->run_action || !f->delay_time || !f->scale_to ||
      !f->fade_in || !f->fade_to || !f->spawn_two || !f->seq_two) {
    return 0;
  }
  cached = *f;
  ready = 1;
  return 1;
}

static void *exvkr_home_icon_build_action(const exvkr_home_icon_anim_fns *f, float delay) {
  static const float snap = 0.001f;
  static const float pop = 0.2f;
  void *fade0 = f->fade_to(snap, 0);
  void *scale02 = f->scale_to(snap, 0.2f);
  void *to_1 = f->scale_to(pop, 1.0f);
  void *fade_in = f->fade_in(pop);
  void *pop_spawn;
  void *step_scale;
  void *step_prep;
  void *delay_a;
  if (!fade0 || !scale02 || !to_1 || !fade_in) return 0;
  pop_spawn = f->spawn_two(to_1, fade_in);
  if (!pop_spawn) return 0;
  step_scale = f->seq_two(scale02, pop_spawn);
  if (!step_scale) return 0;
  step_prep = f->seq_two(fade0, step_scale);
  if (!step_prep) return 0;
  if (delay > 0.0f) {
    delay_a = f->delay_time(delay);
    if (!delay_a) return 0;
    return f->seq_two(delay_a, step_prep);
  }
  return step_prep;
}

int exvkr_h_home_icon_anim_safe(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  float delay;
  exvkr_home_icon_anim_fns f;
  void *bg;
  void *icon;
  void *icon_action;
  void *bg_action;
  if (!self) return 1;
  memcpy(&delay, &c->q[0], sizeof(float));
  icon = *(void **)((char *)self + 0x60);
  bg = *(void **)((char *)self + 0x28);
  if (!icon || !bg) return 1;
  if (!exvkr_home_icon_anim_resolve(&f)) return 0;
  icon_action = exvkr_home_icon_build_action(&f, delay);
  bg_action = exvkr_home_icon_build_action(&f, delay);
  if (!icon_action || !bg_action) return 0;
  f.set_opacity(icon, 255);
  f.set_scale(icon, 0.0f);
  f.set_opacity(bg, 255);
  f.set_scale(bg, 0.0f);
  f.run_action(icon, icon_action);
  f.run_action(bg, bg_action);
  return 1;
}
