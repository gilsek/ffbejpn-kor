// Hooks moved from build/frida/jp_hide_lump.js (sites/jp_hide_lump.json).
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

// MenuTopScene::setBtn(self, batch1, batch2, x, y, label, img1, img2, img3)
// Skip only the call that builds the 「데이터 일괄 다운로드」 button (label == "menu_top_lump"); every other
// button runs the original. All 9 arguments are in registers x0..x8, so `return 0` runs the original untouched
// (void return; x0 is ignored by the caller, but zero it for the skipped path).
static const char LUMP_LABEL[] = "menu_top_lump";

int exvkr_h_hide_lump_set_btn(exvkr_ctx *c) {
  static unsigned hits;
  const void *s1 = (const void *)(uintptr_t)c->x[5];
  if (!s1) return 0;
  size_t n = 0;
  const char *v = exvkr_str_data(s1, &n);
  if (!v || n != sizeof LUMP_LABEL - 1 || memcmp(v, LUMP_LABEL, n) != 0) return 0;
  c->x[0] = 0;
  if (exvkr_should_log(++hits)) EXVKR_LOG("LUMP hidden menu_top_lump n=%u", hits);
  return 1;
}

// HomeScene::checkAllResourceDownload() -> bool
// Suppress the one-time "데이터 일괄 다운로드 (용량: 0MB)" prompt shown on Home entry once
// LUMP_DOWNLOAD_CHECK_SWITCH_ID (10011001) is set (e.g. after syncing an existing account to a new device).
int exvkr_h_hide_lump_home_check(exvkr_ctx *c) {
  static unsigned hits;
  c->x[0] = 0;
  if (exvkr_should_log(++hits)) EXVKR_LOG("LUMP suppressed HomeScene::checkAllResourceDownload n=%u", hits);
  return 1;
}
