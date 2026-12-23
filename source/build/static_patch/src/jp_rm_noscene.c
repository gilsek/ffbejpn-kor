#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>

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

static int rm_restored(int mission) {
  for (int i = 0; i < EXVKR_RM_RESTORED_N; ++i) {
    if (EXVKR_RM_RESTORED[i].mission != mission) continue;
    const char *dir = exvkr_files_dir();
    if (!dir || !*dir) return 0;
    char path[768];
    struct stat st;
    int n = snprintf(path, sizeof path, "%sexvius/data/install-progress.json", dir);
    if (n < 0 || (size_t)n >= sizeof path || !stat(path, &st)) return 0;
    n = snprintf(path, sizeof path, "%sexvius/data/installed.json", dir);
    if (n < 0 || (size_t)n >= sizeof path) return 0;
    char *text = exvkr_read_file(path, NULL);
    if (!text) return 0;
    exvkr_json *manifest = exvkr_json_parse(text);
    double revision = exvkr_json_num(exvkr_json_get(manifest, "revision"), 0);
    exvkr_json_free(manifest);
    free(text);
    if (revision < 24) return 0;
    for (int j = 0; j < (int)(sizeof(EXVKR_RM_RESTORED[i].cpks) / sizeof(EXVKR_RM_RESTORED[i].cpks[0])); ++j) {
      int id = EXVKR_RM_RESTORED[i].cpks[j];
      if (!id) break;
      n = snprintf(path, sizeof path, "%s%d.cpk", dir, id);
      if (n < 0 || (size_t)n >= sizeof path || stat(path, &st) || !S_ISREG(st.st_mode) || st.st_size < 2048) return 0;
    }
    return 1;
  }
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
  if (!rm_listed(mission) || rm_restored(mission)) return 1;
  if (exvkr_should_log(++hits)) EXVKR_LOG("RM_NOSCENE_CLEAR %d", mission);
  change_scene(self, SCENE_RM_MISSION_END, 0);
  return 1;
}
