// Null-pointer guards for client crashes captured by v0.1.18 crash telemetry.
#include <stddef.h>
#include <stdint.h>

#include "exvkr.h"

int exvkr_h_crash_guard_mission_result_play_end(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self) return 1;
  int32_t state = *(const int32_t *)(self + 0x1cc);
  uintptr_t p1 = *(const uintptr_t *)(self + 0x228);
  uintptr_t p2 = *(const uintptr_t *)(self + 0x1f8);
  uintptr_t arg1 = (uintptr_t)c->x[1];
  if (state != 7 && p1 != arg1 && p2 != arg1) {
    if (!*(void *const *)(self + 0x48) || !*(void *const *)(self + 0x40)) {
      EXVKR_LOG("CRASH_GUARD mission_result_play_end skipped NULL player");
      return 1;
    }
  }
  return 0;
}

int exvkr_h_crash_guard_map_load_append(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self || !c->x[1] || !*(void *const *)(self + 0x2540)) {
    EXVKR_LOG("CRASH_GUARD map_load_append skipped NULL layer");
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_party_get_order(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self || !*(void *const *)(self + 0x28)) {
    EXVKR_LOG("CRASH_GUARD party_get_order returned NULL for NULL list");
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_party_scrl_add(exvkr_ctx *c) {
  typedef void *(*shared_fn_t)(void);
  typedef void *(*get_obj_fn_t)(void *, int);
  static shared_fn_t s_shared = NULL;
  static get_obj_fn_t s_get_obj = NULL;
  static int s_resolved = 0;
  if (!s_resolved) {
    s_shared = (shared_fn_t)exvkr_sym("_ZN17UserPartyDeckList6sharedEv");
    s_get_obj = (get_obj_fn_t)exvkr_sym("_ZN17UserPartyDeckList9getObjectEi");
    s_resolved = 1;
  }
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self) return 1;
  if (s_shared && s_get_obj) {
    void *decks = s_shared();
    int32_t deck_idx = *(const int32_t *)(self + 0x348);
    if (!decks || !s_get_obj(decks, deck_idx)) {
      EXVKR_LOG("CRASH_GUARD party_scrl_add skipped NULL deck idx=%d", (int)deck_idx);
      return 1;
    }
  }
  return 0;
}
