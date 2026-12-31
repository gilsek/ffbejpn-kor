#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <string.h>
#include <strings.h>

#include "exvkr.h"
#include "exvkr_sites.h"
#include "exvkr_rm_noscene.h"

#define OFF_USERSTATE_MISSION    0x118
#define OFF_USERSTATE_AREA       0x120
#define OFF_USERSTATE_FIELD_TYPE 0x130
#define OFF_USERSTATE_PLAYBACK   0x185
#define FIELD_TYPE_MISSION       1
#define SCENE_RM_MISSION_END     13009
#define RM_WAIT_FRAMES           45

#ifdef __APPLE__
#define OFF_RMEVENTINFO_SHARED 0x0047f64c
#define RM_PATH_MAX            512
#else
#define OFF_RMEVENTINFO_SHARED 0x1d13db8
#define RM_PATH_MAX            256
#endif

static void *g_target_scene;
static int rm_armed_mission;
static int rm_armed_rm_area;
static int rm_frames;
static int rm_done = 1;

typedef void *(*us_shared_fn)(void);
typedef int (*us_get_int_fn)(const void *);
typedef unsigned char (*us_get_bool_fn)(const void *);
typedef void (*change_scene_fn)(void *, int, int);

static us_shared_fn fn_user_state;
static us_get_int_fn fn_get_mission;
static us_get_int_fn fn_get_area;
static us_get_int_fn fn_get_field_type;
static us_get_bool_fn fn_get_playback;
static us_shared_fn fn_rm_info;
static us_get_int_fn fn_rm_get_area;
static change_scene_fn fn_change_scene;
static int g_syms_resolved;

static void resolve_syms(void) {
  if (g_syms_resolved) return;
  g_syms_resolved = 1;
  fn_user_state = (us_shared_fn)exvkr_sym("_ZN9UserState6sharedEv");
  fn_get_mission = (us_get_int_fn)exvkr_sym("_ZNK9UserState16getLastMissionIdEv");
  fn_get_area = (us_get_int_fn)exvkr_sym("_ZNK9UserState13getLastAreaIdEv");
  fn_get_field_type = (us_get_int_fn)exvkr_sym("_ZNK9UserState16getLastFieldTypeEv");
  fn_get_playback = (us_get_bool_fn)exvkr_sym("_ZNK9UserState13getIsPlaybackEv");
  fn_rm_info = (us_shared_fn)exvkr_sym("_ZN11RmEventInfo6sharedEv");
  fn_rm_get_area = (us_get_int_fn)exvkr_sym("_ZNK11RmEventInfo9getAreaIdEv");
  fn_change_scene = (change_scene_fn)exvkr_sym("_ZN9GameScene22changeSceneWithSceneIDEib");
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
    if (revision < 26) return 0;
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

static int read_rm_area_file(void) {
  char path[RM_PATH_MAX];
  char *buf;
  int area = 0;
  const char *files = exvkr_files_dir();
  if (!files || !files[0]) return 0;
  snprintf(path, sizeof path, "%sexvius/jp_rm_area.txt", files);
  buf = exvkr_read_file(path, NULL);
  if (!buf) return 0;
  {
    char *p = buf;
    char *end = NULL;
    unsigned long v;
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
    errno = 0;
    v = strtoul(p, &end, 10);
    if (errno == 0 && end != p && v > 0 && v <= INT_MAX) area = (int)v;
  }
  free(buf);
  return area;
}

static int current_rm_area(int allow_file_fallback) {
  void *info = NULL;
  int area = 0;
  if (fn_rm_info) info = fn_rm_info();
  else if (exvkr_base()) info = EXVKR_FN(us_shared_fn, OFF_RMEVENTINFO_SHARED)();
  if (info) {
    if (fn_rm_get_area) area = fn_rm_get_area(info);
#ifndef __APPLE__
    else area = *(const int32_t *)((const char *)info + 8);
#endif
  }
  if (area <= 0 && allow_file_fallback) area = read_rm_area_file();
  return area;
}

static int read_user_mission_state(int *out_mission, int *out_area, int *out_field_type, int *out_playback) {
  const char *us;
  resolve_syms();
  if (!fn_user_state) return 0;
  us = (const char *)fn_user_state();
  if (!us) return 0;
#ifdef __APPLE__
  if (!fn_get_mission) return 0;
  *out_mission = fn_get_mission(us);
  *out_area = fn_get_area ? fn_get_area(us) : 0;
  *out_field_type = fn_get_field_type ? fn_get_field_type(us) : 0;
  *out_playback = fn_get_playback ? (fn_get_playback(us) != 0) : 0;
#else
  *out_mission = fn_get_mission ? fn_get_mission(us) : *(const int32_t *)(us + OFF_USERSTATE_MISSION);
  *out_area = fn_get_area ? fn_get_area(us) : *(const int32_t *)(us + OFF_USERSTATE_AREA);
  *out_field_type = fn_get_field_type ? fn_get_field_type(us) : *(const int32_t *)(us + OFF_USERSTATE_FIELD_TYPE);
  *out_playback = fn_get_playback ? (fn_get_playback(us) != 0) : (*(const uint8_t *)(us + OFF_USERSTATE_PLAYBACK) != 0);
#endif
  return 1;
}

static int is_active_rm_noscene_mission(int mission, int area, int field_type, int playback, int allow_file_fallback) {
  int rm_area;
  if (mission <= 0 || field_type != FIELD_TYPE_MISSION || playback) return 0;
  if (!rm_listed(mission)) return 0;
  rm_area = current_rm_area(allow_file_fallback);
  if (area > 0 && rm_area > 0 && area != rm_area) return 0;
  return 1;
}

static int is_mission_restored_manual(uint32_t mission) {
  char path[RM_PATH_MAX];
  char *buf;
  const char *files = exvkr_files_dir();
  int found = 0;
  if (!files || !files[0]) return 0;
  snprintf(path, sizeof path, "%sexvius/jp_rm_restored_manual.txt", files);
  buf = exvkr_read_file(path, NULL);
  if (!buf) return 0;
  {
    char *p = buf;
    if ((unsigned char)p[0] == 0xEF && (unsigned char)p[1] == 0xBB && (unsigned char)p[2] == 0xBF) p += 3;
    while (*p) {
      char *line = p;
      char *nl = strchr(p, '\n');
      char *hash;
      char *end;
      if (nl) {
        *nl = '\0';
        p = nl + 1;
      } else {
        p += strlen(p);
      }
      hash = strchr(line, '#');
      if (hash) *hash = '\0';
      while (*line == ' ' || *line == '\t' || *line == '\r') line++;
      end = line + strlen(line);
      while (end > line && (end[-1] == ' ' || end[-1] == '\t' || end[-1] == '\r')) *--end = '\0';
      if (!*line) continue;
      if (strcasecmp(line, "ALL") == 0) {
        found = 1;
        break;
      }
      if (*line >= '0' && *line <= '9') {
        char *ep = NULL;
        unsigned long v;
        errno = 0;
        v = strtoul(line, &ep, 10);
        if (errno == 0 && ep != line && *ep == '\0' && v <= UINT32_MAX && (uint32_t)v == mission) {
          found = 1;
          break;
        }
      }
    }
  }
  free(buf);
  return found;
}

int exvkr_h_rm_noscene_ctor(exvkr_ctx *c) {
  int mission = 0, area = 0, field_type = 0, playback = 0;
  g_target_scene = NULL;
  rm_armed_mission = 0;
  rm_armed_rm_area = 0;
  rm_frames = 0;
  rm_done = 1;
  if (!read_user_mission_state(&mission, &area, &field_type, &playback)) return 0;
  if (!is_active_rm_noscene_mission(mission, area, field_type, playback, 1)) return 0;
  if (rm_restored(mission) || is_mission_restored_manual((uint32_t)mission)) {
    EXVKR_LOG("RM_NOSCENE_RESTORED %d (skip 13009)", mission);
    return 0;
  }
  g_target_scene = (void *)(uintptr_t)c->x[0];
  rm_armed_mission = mission;
  /* Reset baseline is the in-memory RmEventInfo area only (no file fallback),
     symmetric with the update guard current_rm_area(0) <= 0. File fallback is
     still allowed above for arming, so a degraded path only using the file is not
     misdetected as an RmEventInfo reset. */
  rm_armed_rm_area = current_rm_area(0);
  rm_frames = 0;
  rm_done = 0;
  return 0;
}

int exvkr_h_rm_noscene_update(exvkr_ctx *c) {
  static unsigned hits;
  void *self = (void *)(uintptr_t)c->x[0];
  int mission = 0, area = 0, field_type = 0, playback = 0;
  if (rm_done || !g_target_scene || self != g_target_scene) return 0;
  exvkr_call_orig(c, rm_noscene_update);
  if (++rm_frames < RM_WAIT_FRAMES) return 1;
  rm_done = 1;
  g_target_scene = NULL;
  if (!read_user_mission_state(&mission, &area, &field_type, &playback)) return 1;
  if (mission != rm_armed_mission || !is_active_rm_noscene_mission(mission, area, field_type, playback, 0)) return 1;
  if (rm_armed_rm_area > 0 && current_rm_area(0) <= 0) return 1;
  if (!fn_change_scene) {
    EXVKR_LOG("RM_NOSCENE missing GameScene::changeSceneWithSceneID export");
    return 1;
  }
  if (exvkr_should_log(++hits)) EXVKR_LOG("RM_NOSCENE_CLEAR %d", mission);
  fn_change_scene(self, SCENE_RM_MISSION_END, 0);
  return 1;
}
