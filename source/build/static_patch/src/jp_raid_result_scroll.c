#include "exvkr.h"
#include "exvkr_sites.h"

#define SYM_BASE_DROP_COUNT "_ZN18ResultSummaryScene16getDropItemCountEv"

static void *base_drop_count;

int exvkr_h_raid_result_scroll_drop_count(exvkr_ctx *c) {
  static unsigned logged;
  void *self = (void *)(uintptr_t)c->x[0];
  if (!base_drop_count) base_drop_count = exvkr_sym(SYM_BASE_DROP_COUNT);
  exvkr_call_orig(c, raid_result_scroll_drop_count);
  int r = (int32_t)c->x[0];
  int b = r;
  if (base_drop_count) b = ((int (*)(void *))base_drop_count)(self);
  int out = b > r ? b : r;
  c->x[0] = (uint32_t)out;
  if (logged < 20 && (b != r || logged < 3)) {
    logged++;
    EXVKR_LOG("RAIDSCROLL raid=%d summary=%d -> %d n=%u", r, b, out, logged);
  }
  return 1;
}
