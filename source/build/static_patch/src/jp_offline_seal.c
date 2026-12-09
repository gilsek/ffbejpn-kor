#include <stdint.h>

#include "exvkr.h"
#include "exvkr_sites.h"

static volatile int g_from_seal_room;

static const int32_t seal_story_bodies[] = {
  5100, 5155, 5160, 5170, 5180, 5190, 5200, 5210, 5220, 5230, 5240, 5260, 5280, 5290
};

static int is_story_body(int32_t area) {
  unsigned i;
  for (i = 0; i < sizeof seal_story_bodies / sizeof seal_story_bodies[0]; i++)
    if (seal_story_bodies[i] == area) return 1;
  return 0;
}

int exvkr_h_offline_sealroom_enter(exvkr_ctx *c) {
  (void)c;
  g_from_seal_room = 1;
  return 0;
}

int exvkr_h_offline_sealroom_clear(exvkr_ctx *c) {
  (void)c;
  g_from_seal_room = 0;
  return 0;
}

int exvkr_h_offline_seal_story_area(exvkr_ctx *c) {
  char *scene = (char *)(uintptr_t)c->x[0];
  int32_t area;
  if (!scene) return 0;
  exvkr_call_orig(c, offline_seal_story_area);
  area = *(int32_t *)(scene + EXVKR_SCENE_OFF(0x548));
  if (g_from_seal_room || is_story_body(area)) {
    *(uint8_t *)(scene + EXVKR_SCENE_OFF(0x581)) = 1;
    EXVKR_LOG("SEAL_STORY_AREA_INIT area=%d -> m_isSealArea=1", area);
  }
  return 1;
}

int exvkr_h_offline_seal_story_tab(exvkr_ctx *c) {
  int32_t area = (int32_t)c->x[0];
  if (!g_from_seal_room && !is_story_body(area)) return 0;
  exvkr_call_orig(c, offline_seal_story_tab);
  if ((int32_t)c->x[0] < 0) c->x[0] = 0;
  return 1;
}
