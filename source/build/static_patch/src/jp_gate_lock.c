#include <stdint.h>

#include "exvkr.h"
#include "exvkr_gate_lock_areas.h"

static int32_t gate_lock_area_id(uint64_t ptr) {
  if (ptr < 0x10000) {
    return 0;
  }
  return *(const int32_t *)((const char *)(uintptr_t)ptr + 0x88);
}

static int gate_lock_has(int32_t area_id) {
  int i;
  if (area_id <= 0) {
    return 0;
  }
  for (i = 0; i < EXVKR_GATE_LOCK_AREAS_N; i++) {
    if (EXVKR_GATE_LOCK_AREAS[i] == area_id) {
      return 1;
    }
  }
  return 0;
}

int exvkr_h_gate_lock_force_check(exvkr_ctx *c) {
  if (gate_lock_has(gate_lock_area_id(c->x[20]))) {
    c->x[0] = 1;
  }
  return 0;
}

int exvkr_h_gate_lock_is_open_move_area(exvkr_ctx *c) {
  if (gate_lock_has(gate_lock_area_id(c->x[0]))) {
    c->x[0] = 0;
    return 1;
  }
  return 0;
}
