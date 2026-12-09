#include "exvkr.h"
#include "exvkr_sites.h"

static void log_key(const void *key) {
  if (!key) { EXVKR_LOG("SEALGUARD key=<null>"); return; }
  size_t n = 0;
  const char *v = exvkr_str_data(key, &n);
  if (!v) { EXVKR_LOG("SEALGUARD key=<bad>"); return; }
  if (n > 256) n = 256;
  EXVKR_LOG("SEALGUARD key=\"%.*s\"", (int)n, v);
}

int exvkr_h_seal_guard_null_insert(exvkr_ctx *c) {
  static unsigned skipped;
  if (c->x[1]) return 0;
  unsigned n = ++skipped;
  c->x[0] = 0;
  if (n <= 40) {
    EXVKR_LOG("SEALGUARD null insert skipped #%u ret=0x%lx", n, (unsigned long)(c->x[30] - exvkr_base()));
    log_key((const void *)(uintptr_t)c->x[2]);
  }
  return 1;
}
