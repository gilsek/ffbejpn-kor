// Hooks moved from build/frida/jp_raid_result_scroll.js (sites/jp_raid_result_scroll.json).
#include "exvkr.h"
#include "exvkr_sites.h"

#define SYM_BASE_DROP_COUNT "_ZN18ResultSummaryScene16getDropItemCountEv"

static void *base_drop_count;

// RaidResultSummaryScene::getDropItemCount(self) counts MissionResultInfo::shared() (one battle), while the
// ResultSummaryScene override counts the summed repeat result. Return max(raid override, base) so the repeat
// (周回) result list scrolls to the last row; a single battle gives the same count for both.
// self is copied before call_orig (it clobbers x0/x1, q0-q3); the base function is called through its export.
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
