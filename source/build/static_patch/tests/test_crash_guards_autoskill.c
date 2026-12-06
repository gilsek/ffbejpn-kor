// Host unit test for BattleUnit::autoSkill / nvxSkill m_pExecSkill bind+restore
// and BattleUnitSkill::getSkillID NULL guard (Section 14 of src/jp_crash_guards.c).
//
// Build & run on macOS/Linux host (or macmini):
//   cc -Wall -Wextra -Werror -I build/static_patch/tests/mock_inc -I build/static_patch/src \
//      build/static_patch/tests/test_crash_guards_autoskill.c -o /tmp/test_cg_autoskill && /tmp/test_cg_autoskill
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// Provide mock exvkr_sites.h macros before including jp_crash_guards.c directly.
#define EXVKR_ORIG_crash_guard_bc_set_lb_id 0x1000u
#define EXVKR_ORIG_crash_guard_bu_auto_skill 0x2000u
#define EXVKR_ORIG_crash_guard_bu_nvx_skill  0x3000u

// Include exvkr.h first so declarations (including format attributes) precede definitions.
#include "exvkr.h"

// Stub runtime symbols expected by jp_crash_guards.c.
static int g_log_count = 0;
void exvkr_ios_log(const char *fmt, ...) {
  (void)fmt;
  g_log_count++;
}
uintptr_t exvkr_base(void) { return 0x100000u; }
int exvkr_should_log(unsigned n) { return n <= 5; }
void *exvkr_sym(const char *mangled) { (void)mangled; return NULL; }
const char *exvkr_str_data(const void *s, size_t *len) {
  (void)s;
  if (len) *len = 0;
  return "";
}
void exvkr_str_init(void *s, const char *v) { (void)s; (void)v; }
void exvkr_str_destroy(void *s) { (void)s; }

// Forward declaration for simulated original function callback.
typedef void (*sim_orig_fn_t)(void *unit, void *skill_mst);
static sim_orig_fn_t g_sim_auto_fn = NULL;
static sim_orig_fn_t g_sim_nvx_fn = NULL;

void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn) {
  void *unit = (void *)(uintptr_t)c->x[0];
  void *mst = (void *)(uintptr_t)c->x[1];
  if (fn == exvkr_base() + EXVKR_ORIG_crash_guard_bu_auto_skill && g_sim_auto_fn) {
    g_sim_auto_fn(unit, mst);
  } else if (fn == exvkr_base() + EXVKR_ORIG_crash_guard_bu_nvx_skill && g_sim_nvx_fn) {
    g_sim_nvx_fn(unit, mst);
  }
}

// Include production jp_crash_guards.c (with mock empty exvkr_sites.h via -I).
#include "jp_crash_guards.c"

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

static uint8_t g_unit1[0x400];
static uint8_t g_unit2[0x400];
static uint8_t g_skill1[0x280];
static uint8_t g_skill2[0x280];
static uint8_t g_skill3[0x280];
static uint8_t g_ext_skill[0x280];
static uint8_t g_mst_dummy[0x80];

static void *g_seen_during_proc_1 = NULL;
static void *g_seen_during_proc_2 = NULL;
static void *g_seen_after_nested = NULL;

static void invoke_bind(int is_nvx, void *unit, void *skill) {
  exvkr_ctx c;
  memset(&c, 0, sizeof(c));
  c.x[19] = (uintptr_t)unit;
  c.x[20] = (uintptr_t)skill;
  if (is_nvx) {
    exvkr_h_crash_guard_bu_nvx_skill_bind(&c);
  } else {
    exvkr_h_crash_guard_bu_auto_skill_bind(&c);
  }
}

static void sim_normal_auto(void *unit, void *mst) {
  (void)mst;
  invoke_bind(0, unit, g_skill1);
  g_seen_during_proc_1 = *(void **)((uint8_t *)unit + BU_EXEC_SKILL_OFF);
}

static void sim_normal_nvx(void *unit, void *mst) {
  (void)mst;
  invoke_bind(1, unit, g_skill2);
  g_seen_during_proc_2 = *(void **)((uint8_t *)unit + BU_EXEC_SKILL_OFF);
}

static int g_nest_step = 0;
static void sim_nested_same_unit(void *unit, void *mst) {
  if (g_nest_step == 0) {
    g_nest_step = 1;
    invoke_bind(0, unit, g_skill1);
    g_seen_during_proc_1 = *(void **)((uint8_t *)unit + BU_EXEC_SKILL_OFF);
    // Recursive autoSkill on the SAME unit
    exvkr_ctx inner;
    memset(&inner, 0, sizeof(inner));
    inner.x[0] = (uintptr_t)unit;
    inner.x[1] = (uintptr_t)mst;
    exvkr_h_crash_guard_bu_auto_skill(&inner);
    g_seen_after_nested = *(void **)((uint8_t *)unit + BU_EXEC_SKILL_OFF);
  } else {
    invoke_bind(0, unit, g_skill2);
    g_seen_during_proc_2 = *(void **)((uint8_t *)unit + BU_EXEC_SKILL_OFF);
  }
}

static void sim_nested_diff_unit(void *unit, void *mst) {
  if (unit == g_unit1) {
    invoke_bind(0, unit, g_skill1);
    g_seen_during_proc_1 = *(void **)((uint8_t *)unit + BU_EXEC_SKILL_OFF);
    exvkr_ctx inner;
    memset(&inner, 0, sizeof(inner));
    inner.x[0] = (uintptr_t)g_unit2;
    inner.x[1] = (uintptr_t)mst;
    exvkr_h_crash_guard_bu_auto_skill(&inner);
    g_seen_after_nested = *(void **)((uint8_t *)unit + BU_EXEC_SKILL_OFF);
  } else {
    invoke_bind(0, unit, g_skill2);
    g_seen_during_proc_2 = *(void **)((uint8_t *)unit + BU_EXEC_SKILL_OFF);
  }
}

static void sim_external_overwrite(void *unit, void *mst) {
  (void)mst;
  invoke_bind(0, unit, g_skill1);
  // Simulate procCommand replacing m_pExecSkill with another pointer
  *(void **)((uint8_t *)unit + BU_EXEC_SKILL_OFF) = g_ext_skill;
}

static int g_deep_max_seen = 0;
static void sim_deep_recurse(void *unit, void *mst) {
  int cur_depth = g_bu_auto_depth;
  if (cur_depth > g_deep_max_seen) g_deep_max_seen = cur_depth;
  invoke_bind(0, unit, (cur_depth & 1) ? g_skill1 : g_skill2);
  static int remaining = 0;
  if (remaining == 0 && cur_depth == 1) remaining = 20;
  if (remaining > 0) {
    remaining--;
    exvkr_ctx inner;
    memset(&inner, 0, sizeof(inner));
    inner.x[0] = (uintptr_t)unit;
    inner.x[1] = (uintptr_t)mst;
    exvkr_h_crash_guard_bu_auto_skill(&inner);
  }
}

int main(void) {
  exvkr_ctx c;

  // 1. Normal battle-start autoSkill: NULL -> bound to skill1 during procCommand -> restored to NULL
  memset(g_unit1, 0, sizeof(g_unit1));
  g_seen_during_proc_1 = NULL;
  g_sim_auto_fn = sim_normal_auto;
  memset(&c, 0, sizeof(c));
  c.x[0] = (uintptr_t)g_unit1;
  c.x[1] = (uintptr_t)g_mst_dummy;
  check(exvkr_h_crash_guard_bu_auto_skill(&c) == 1, "autoSkill wrapper returns 1");
  check(g_seen_during_proc_1 == g_skill1, "autoSkill binds m_pExecSkill to x20 during procCommand");
  check(*(void **)(g_unit1 + BU_EXEC_SKILL_OFF) == NULL, "autoSkill restores m_pExecSkill to NULL on exit");
  check(g_bu_auto_depth == 0, "autoSkill stack depth returns to 0");

  // 2. Normal nvxSkill: NULL -> bound to skill2 -> restored to NULL
  memset(g_unit1, 0, sizeof(g_unit1));
  g_seen_during_proc_2 = NULL;
  g_sim_nvx_fn = sim_normal_nvx;
  memset(&c, 0, sizeof(c));
  c.x[0] = (uintptr_t)g_unit1;
  c.x[1] = (uintptr_t)g_mst_dummy;
  check(exvkr_h_crash_guard_bu_nvx_skill(&c) == 1, "nvxSkill wrapper returns 1");
  check(g_seen_during_proc_2 == g_skill2, "nvxSkill binds m_pExecSkill to x20 during procCommand");
  check(*(void **)(g_unit1 + BU_EXEC_SKILL_OFF) == NULL, "nvxSkill restores m_pExecSkill to NULL on exit");
  check(g_bu_auto_depth == 0, "nvxSkill stack depth returns to 0");

  // 3. Nested recursive autoSkill on SAME unit with pre-existing m_pExecSkill = g_skill3
  memset(g_unit1, 0, sizeof(g_unit1));
  *(void **)(g_unit1 + BU_EXEC_SKILL_OFF) = g_skill3;
  g_nest_step = 0;
  g_seen_during_proc_1 = g_seen_during_proc_2 = g_seen_after_nested = NULL;
  g_sim_auto_fn = sim_nested_same_unit;
  memset(&c, 0, sizeof(c));
  c.x[0] = (uintptr_t)g_unit1;
  c.x[1] = (uintptr_t)g_mst_dummy;
  exvkr_h_crash_guard_bu_auto_skill(&c);
  check(g_seen_during_proc_1 == g_skill1, "nested same-unit outer sees skill1");
  check(g_seen_during_proc_2 == g_skill2, "nested same-unit inner sees skill2");
  check(g_seen_after_nested == g_skill1, "nested same-unit restores skill1 after inner returns");
  check(*(void **)(g_unit1 + BU_EXEC_SKILL_OFF) == g_skill3, "nested same-unit restores original skill3 on outer exit");
  check(g_bu_auto_depth == 0, "nested same-unit stack depth returns to 0");

  // 4. Nested autoSkill on DIFFERENT unit
  memset(g_unit1, 0, sizeof(g_unit1));
  memset(g_unit2, 0, sizeof(g_unit2));
  g_seen_during_proc_1 = g_seen_during_proc_2 = g_seen_after_nested = NULL;
  g_sim_auto_fn = sim_nested_diff_unit;
  memset(&c, 0, sizeof(c));
  c.x[0] = (uintptr_t)g_unit1;
  c.x[1] = (uintptr_t)g_mst_dummy;
  exvkr_h_crash_guard_bu_auto_skill(&c);
  check(g_seen_during_proc_1 == g_skill1, "nested diff-unit U1 sees skill1");
  check(g_seen_during_proc_2 == g_skill2, "nested diff-unit U2 sees skill2");
  check(g_seen_after_nested == g_skill1, "nested diff-unit U1 still sees skill1 after U2 exits");
  check(*(void **)(g_unit1 + BU_EXEC_SKILL_OFF) == NULL, "nested diff-unit U1 restored to NULL");
  check(*(void **)(g_unit2 + BU_EXEC_SKILL_OFF) == NULL, "nested diff-unit U2 restored to NULL");

  // 5. External overwrite of m_pExecSkill inside procCommand is NOT clobbered on exit
  memset(g_unit1, 0, sizeof(g_unit1));
  g_sim_auto_fn = sim_external_overwrite;
  memset(&c, 0, sizeof(c));
  c.x[0] = (uintptr_t)g_unit1;
  c.x[1] = (uintptr_t)g_mst_dummy;
  exvkr_h_crash_guard_bu_auto_skill(&c);
  check(*(void **)(g_unit1 + BU_EXEC_SKILL_OFF) == g_ext_skill, "external overwrite preserved on exit");

  // 6. NULL unit pointer does not crash and returns cleanly
  memset(&c, 0, sizeof(c));
  c.x[0] = 0;
  c.x[1] = (uintptr_t)g_mst_dummy;
  check(exvkr_h_crash_guard_bu_auto_skill(&c) == 1 && c.x[0] == 0, "NULL unit skipped cleanly");

  // 7. Deep recursion beyond BU_AUTO_STACK_MAX (16) does not overflow or corrupt frame 15
  memset(g_unit1, 0, sizeof(g_unit1));
  g_deep_max_seen = 0;
  g_sim_auto_fn = sim_deep_recurse;
  memset(&c, 0, sizeof(c));
  c.x[0] = (uintptr_t)g_unit1;
  c.x[1] = (uintptr_t)g_mst_dummy;
  exvkr_h_crash_guard_bu_auto_skill(&c);
  check(g_deep_max_seen == BU_AUTO_STACK_MAX, "deep recursion caps stack at BU_AUTO_STACK_MAX");
  check(g_bu_auto_depth == 0, "deep recursion unwinds depth back to 0");
  check(*(void **)(g_unit1 + BU_EXEC_SKILL_OFF) == NULL, "deep recursion restores NULL cleanly");

  // 8. Defense-in-depth BattleUnitSkill::getSkillID NULL/low-addr guard
  memset(&c, 0, sizeof(c));
  c.x[0] = 0;
  c.x[30] = 0x1333378;
  check(exvkr_h_crash_guard_bus_get_skill_id(&c) == 1 && c.x[0] == 0, "getSkillID NULL returns 0 (skip orig)");
  memset(&c, 0, sizeof(c));
  c.x[0] = 0x42;
  check(exvkr_h_crash_guard_bus_get_skill_id(&c) == 1 && c.x[0] == 0, "getSkillID low invalid ptr returns 0");
  memset(&c, 0, sizeof(c));
  c.x[0] = (uintptr_t)g_skill1;
  check(exvkr_h_crash_guard_bus_get_skill_id(&c) == 0 && c.x[0] == (uintptr_t)g_skill1,
        "getSkillID valid pointer falls through to orig");

  printf("RESULT: %d passed, %d failed (BU_EXEC_SKILL_OFF=0x%x)\n", g_pass, g_fail, (unsigned)BU_EXEC_SKILL_OFF);
  return g_fail == 0 ? 0 : 1;
}
