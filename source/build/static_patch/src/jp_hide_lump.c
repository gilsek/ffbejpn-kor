#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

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

int exvkr_h_hide_lump_home_check(exvkr_ctx *c) {
  static unsigned hits;
  c->x[0] = 0;
  if (exvkr_should_log(++hits)) EXVKR_LOG("LUMP suppressed HomeScene::checkAllResourceDownload n=%u", hits);
  return 1;
}
