// Hooks moved from build/frida/jp_seal_guard.js (sites/jp_seal_guard.json).
#include "exvkr.h"
#include "exvkr_sites.h"

// cocos2d::__Dictionary::setObjectUnSafe(self, obj, key) — the 3 seal-room crashes (build/out/seal_crash/notes.md)
// shared the path Ref::retain(this=NULL) <- __Dictionary::setObjectUnSafe(obj=NULL, key) from the UI cache.
// Skip only the null insert (the key then stays missing = getObject miss) and log the key + caller offset to
// find which UI resource is absent. Frida's Thread.backtrace/DebugSymbol symbolization is not ported: the shim
// logs the return address offset (x30 at the function entry) instead. Void return; zero x0 for the skipped path.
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
  if (c->x[1]) return 0;                 // non-null object: run the original untouched
  unsigned n = ++skipped;
  c->x[0] = 0;
  if (n <= 40) {
    EXVKR_LOG("SEALGUARD null insert skipped #%u ret=0x%lx", n, (unsigned long)(c->x[30] - exvkr_base()));
    log_key((const void *)(uintptr_t)c->x[2]);
  }
  return 1;                              // skip the original: nothing to insert
}
