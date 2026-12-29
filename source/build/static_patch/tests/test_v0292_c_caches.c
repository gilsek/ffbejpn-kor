#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>

#define EXVKR_ORIG_offline_refund_period 0x7000u

#include "exvkr.h"
#include "jp_offline.c"

static const char *g_test_dir = "/tmp/exv_test_v0292_caches/";
const char *exvkr_files_dir(void) { return g_test_dir; }
int exvkr_should_log(unsigned n) { return n <= 10; }
uintptr_t exvkr_base(void) { return 0x1000u; }
void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn) { (void)c; (void)fn; }
void exvkr_call_orig_stack3(exvkr_ctx *c, uintptr_t fn, uint64_t a, uint64_t b, uint64_t d) {
  (void)c; (void)fn; (void)a; (void)b; (void)d;
}
void exvkr_call_orig_stack1(exvkr_ctx *c, uintptr_t fn, uint64_t a) { (void)c; (void)fn; (void)a; }

static int g_pass, g_fail;
static void check(int cond, const char *msg) {
  if (cond) { g_pass++; printf("  PASS: %s\n", msg); }
  else { g_fail++; printf("  FAIL: %s\n", msg); }
}

static void write_areas(const char *text) {
  FILE *f = fopen("/tmp/exv_test_v0292_caches/exvius/jp_rm_areas.json", "w");
  if (!f) { printf("  FAIL: cannot write jp_rm_areas.json\n"); g_fail++; return; }
  fputs(text, f);
  fclose(f);
}

int main(void) {
  mkdir("/tmp/exv_test_v0292_caches", 0700);
  mkdir("/tmp/exv_test_v0292_caches/exvius", 0700);
  write_areas("100\\n200\\n");
  check(rm_listed(100) == 1 && rm_listed(725) == 1, "initial load reads jp_rm_areas.json plus defaults");
  check(rm_listed(555) == 0, "unknown area not listed");

  write_areas("999\\n");
  check(rm_listed(999) == 0 && rm_listed(100) == 1, "list stays cached until explicit reset");

  exvkr_offline_rm_reset();
  check(rm_listed(999) == 1 && rm_listed(100) == 0, "exvkr_offline_rm_reset reloads updated area file");
  check(rm_listed(725) == 1, "defaults remain after reset");

  exvkr_offline_rm_reset();
  write_areas("300\\n");
  check(rm_listed(300) == 1 && rm_listed(999) == 0, "second reset picks up new file contents");

  exvkr_offline_rm_reset();
  write_areas("999999999999\\n200\\n");
  check(rm_listed(200) == 1 && rm_listed(999) == 0, "overflowing numeric token is ignored");

  printf("\\ntest_v0292_c_caches: %d passed, %d failed\\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
