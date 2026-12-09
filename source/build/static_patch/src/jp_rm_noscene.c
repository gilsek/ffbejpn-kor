#include <stdint.h>

#include "exvkr.h"
#include "exvkr_sites.h"
#include "exvkr_rm_noscene.h"

#define OFF_USERSTATE_MISSION 0x118
#define SCENE_RM_MISSION_END  13009
#define RM_WAIT_FRAMES        45

static void *rm_scene;
static int rm_frames, rm_done;

int exvkr_h_rm_noscene_ctor(exvkr_ctx *c) {
  rm_scene = (void *)(uintptr_t)c->x[0];
  rm_frames = 0;
  rm_done = 0;
  return 0;
}

static int rm_listed(int mission) {
  for (int i = 0; i < EXVKR_RM_NOSCENE_N; i++) if (EXVKR_RM_NOSCENE[i] == mission) return 1;
  return 0;
}

int exvkr_h_rm_noscene_update(exvkr_ctx *c) {
  static unsigned hits;
  static void *(*user_state)(void);
  static void (*change_scene)(void *, int, int);
  void *self = (void *)(uintptr_t)c->x[0];
  if (rm_done || !rm_scene || self != rm_scene) return 0;
  exvkr_call_orig(c, rm_noscene_update);
  if (++rm_frames < RM_WAIT_FRAMES) return 1;
  rm_done = 1;
  if (!user_state) user_state = (void *(*)(void))exvkr_sym("_ZN9UserState6sharedEv");
  if (!change_scene) change_scene = (void (*)(void *, int, int))exvkr_sym("_ZN9GameScene22changeSceneWithSceneIDEib");
  if (!user_state || !change_scene) { EXVKR_LOG("RM_NOSCENE missing UserState/GameScene export"); return 1; }
  void *us = user_state();
  if (!us) return 1;
  int mission = *(const int32_t *)((const char *)us + OFF_USERSTATE_MISSION);
  if (!rm_listed(mission)) return 1;
  if (exvkr_should_log(++hits)) EXVKR_LOG("RM_NOSCENE_CLEAR %d", mission);
  change_scene(self, SCENE_RM_MISSION_END, 0);
  return 1;
}
