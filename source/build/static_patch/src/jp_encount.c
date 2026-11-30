// Hooks moved from build/frida/jp_encount.js (sites/jp_encount.json).
#include "exvkr.h"
#include "exvkr_sites.h"

// EncountLogList::getEncountNum(self, field, group) — pin the encounter count to 0 so a field group can be met
// again. MapManager::checkEncountFiled(field) asks EncountInfoList::checkEnable(field, group, n) with
// n = getEncountNum(field, group); the offline engine sends one row per field+group (h4Sjf96p = 0), so n must
// stay 0 for encounters to fire. Int return is w0.
int exvkr_h_encount_num_zero(exvkr_ctx *c) {
  static unsigned calls;
  int field = (int32_t)c->x[1], group = (int32_t)c->x[2];
  c->x[0] = 0;
  if (++calls <= 3) EXVKR_LOG("ENCOUNT getEncountNum(%d,%d) -> 0 n=%u", field, group, calls);
  return 1;
}
