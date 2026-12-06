// Host unit test for MissionStartScene::moveMapInit() MissionResultInfo::shared()->clear() hook
// (build/static_patch/src/jp_qol.c, v0.2.1-hotfix3 #118166).
//
// Build & run on macOS/Linux host (or macmini):
//   cc -Wall -Wextra -Werror -I build/static_patch/tests/mock_inc -I build/static_patch/src \
//      build/static_patch/tests/test_qol_mission_repeat.c -o /tmp/test_qol_mr && /tmp/test_qol_mr
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "exvkr.h"

void exvkr_ios_log(const char *fmt, ...) { (void)fmt; }
uintptr_t exvkr_base(void) { return 0x100000u; }
int exvkr_should_log(unsigned n) { return n <= 10; }
const char *exvkr_str_data(const void *s, size_t *len) {
  (void)s;
  if (len) *len = 0;
  return "";
}
void exvkr_str_init(void *s, const char *v) { (void)s; (void)v; }
void exvkr_str_destroy(void *s) { (void)s; }
void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn) { (void)c; (void)fn; }

typedef struct {
  int accumulated_items;
  int clear_calls;
} mock_mri_t;

static mock_mri_t g_mock_mri;
static int g_return_null_singleton;
static int g_hide_syms;
static int g_shared_calls;

static void *mock_mri_shared(void) {
  g_shared_calls++;
  return g_return_null_singleton ? NULL : &g_mock_mri;
}

static void mock_mri_clear(void *mri) {
  mock_mri_t *m = (mock_mri_t *)mri;
  m->accumulated_items = 0;
  m->clear_calls++;
}

void *exvkr_sym(const char *mangled) {
  if (g_hide_syms || !mangled) return NULL;
  if (strcmp(mangled, "_ZN17MissionResultInfo6sharedEv") == 0) {
    return (void *)(uintptr_t)mock_mri_shared;
  }
  if (strcmp(mangled, "_ZN21MissionResultInfoBase5clearEv") == 0) {
    return (void *)(uintptr_t)mock_mri_clear;
  }
  return NULL;
}

#include "jp_qol.c"

static int g_pass = 0;
static int g_fail = 0;
static void check(int cond, const char *msg) {
  if (cond) {
    g_pass++;
  } else {
    fprintf(stderr, "FAIL: %s\n", msg);
    g_fail++;
  }
}

int main(void) {
  exvkr_ctx c;
  memset(&c, 0, sizeof(c));

  // 1. Missing symbols must be a safe no-op returning 0 (attach continues original moveMapInit).
  g_hide_syms = 1;
  g_mri_syms_resolved = 0;
  p_mri_shared = NULL;
  p_mri_clear = NULL;
  g_mock_mri.accumulated_items = 42;
  g_mock_mri.clear_calls = 0;
  check(exvkr_h_qol_mission_start_move_map_init(&c) == 0 && g_mock_mri.accumulated_items == 42,
        "missing symbols safe no-op returns 0");

  // 2. Normal MissionRepeat transition: clears previous run's accumulated MissionResultInfo
  //    before Run 2..N starts, preventing N(N+1)/2 quadratic reward inflation.
  g_hide_syms = 0;
  g_mri_syms_resolved = 0;
  g_return_null_singleton = 0;
  g_shared_calls = 0;
  g_mock_mri.clear_calls = 0;
  int repeat_total_sent = 0;
  for (int run = 1; run <= 10; run++) {
    int ret = exvkr_h_qol_mission_start_move_map_init(&c);
    check(ret == 0, "moveMapInit attach hook returns 0");
    check(g_mock_mri.accumulated_items == 0, "MissionResultInfo cleared before battle start");
    // Simulate 1x drops earned in battle & sent via MissionEndRequest.
    g_mock_mri.accumulated_items += 20;
    repeat_total_sent += g_mock_mri.accumulated_items;
    // Simulate MissionResultResponse leaving 1x in MissionResultInfo (which MissionRepeatEndScene
    // does NOT clear before looping back to MissionStartScene).
  }
  check(repeat_total_sent == 200, "10 repeat runs send exact linear 10x (200), not 55x (1100)");
  check(g_shared_calls == 10 && g_mock_mri.clear_calls == 10,
        "shared() and clear() invoked once per moveMapInit");

  // 3. NULL singleton pointer must not crash or call clear().
  g_return_null_singleton = 1;
  int prev_clears = g_mock_mri.clear_calls;
  check(exvkr_h_qol_mission_start_move_map_init(&c) == 0 && g_mock_mri.clear_calls == prev_clears,
        "NULL MissionResultInfo::shared() skips clear safely");

  printf("RESULT: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail == 0 ? 0 : 1;
}
