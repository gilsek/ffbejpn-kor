#include <stdint.h>
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#define OFF_GACHA_ID              0x24
#define OFF_GACHA_TYPE            0xbc
#define STEPUP_TYPE               5
#ifdef __APPLE__
#define OFF_PAY_LIST_TICKET_RET   0x008dd28
#define OFF_FREE_LIST_TICKET_RET  0x008e174
#define OFF_LIST_BADGE_RET        0x008ec94
#define OFF_TICKET_SET_LAYOUT_RET 0x05b7884
#define OFF_SUMMON_RIGHT_BTN_STR  0x10ec2c7
#else
#define OFF_PAY_LIST_TICKET_RET   0x1ab49d8
#define OFF_FREE_LIST_TICKET_RET  0x1ab4c50
#define OFF_LIST_BADGE_RET        0x1ab5254
#define OFF_TICKET_SET_LAYOUT_RET 0x1b03a84
#define OFF_SUMMON_RIGHT_BTN_STR  0x25e0bc4
#endif

static int gacha_id(uint64_t self) {
  return self ? *(const int32_t *)((const char *)(uintptr_t)self + OFF_GACHA_ID) : 0;
}

static int gacha_type(uint64_t self) {
  return self ? *(const int32_t *)((const char *)(uintptr_t)self + OFF_GACHA_TYPE) : -1;
}

static int caller_is(const exvkr_ctx *c, uint32_t offset) {
  return (uint32_t)(c->x[30] - exvkr_base()) == offset;
}

int exvkr_h_stepup_pay_type(exvkr_ctx *c) {
  static unsigned hits;
  if (caller_is(c, OFF_PAY_LIST_TICKET_RET)) { c->x[0] = 0; return 1; }
  if (exvkr_gacha_in_top_list()) {
    int f = exvkr_gacha_tab_filter(gacha_id(c->x[0]), 0);
    if (f >= 0) { c->x[0] = (uint32_t)f; return 1; }
  }
  int t = gacha_type(c->x[0]);
  int r = t == 1;
  c->x[0] = (uint32_t)r;
  if (exvkr_should_log(++hits)) EXVKR_LOG("STEPUP_TAB isPayType type=%d -> %d", t, r);
  return 1;
}

int exvkr_h_stepup_free_type(exvkr_ctx *c) {
  static unsigned hits;
  if (caller_is(c, OFF_FREE_LIST_TICKET_RET)) { c->x[0] = 0; return 1; }
  if (exvkr_gacha_in_top_list()) {
    int f = exvkr_gacha_tab_filter(gacha_id(c->x[0]), 1);
    if (f >= 0) { c->x[0] = (uint32_t)f; return 1; }
  }
  int t = gacha_type(c->x[0]);
  int r = (t == 2 || t == 0 || t == 7);
  c->x[0] = (uint32_t)r;
  if (exvkr_should_log(++hits)) EXVKR_LOG("STEPUP_TAB isFreeType type=%d -> %d", t, r);
  return 1;
}

int exvkr_h_stepup_exchange_type(exvkr_ctx *c) {
  static unsigned hits;
  if (caller_is(c, OFF_LIST_BADGE_RET)) { c->x[0] = 0; return 1; }
  if (exvkr_gacha_in_top_list()) {
    int f = exvkr_gacha_tab_filter(gacha_id(c->x[0]), 2);
    if (f >= 0) { c->x[0] = (uint32_t)f; return 1; }
  }
  int t = gacha_type(c->x[0]);
  int r = (t == 3 || t == STEPUP_TYPE || t == 6 || t == 8);
  c->x[0] = (uint32_t)r;
  if (exvkr_should_log(++hits)) EXVKR_LOG("STEPUP_TAB isExchangeType type=%d -> %d", t, r);
  return 1;
}

int exvkr_h_stepup_right_btn(exvkr_ctx *c) {
  static unsigned hits;
  c->x[1] = (uint64_t)(uintptr_t)EXVKR_PTR(OFF_SUMMON_RIGHT_BTN_STR);
  if (exvkr_should_log(++hits)) EXVKR_LOG("STEPUP_TAB right btn x1=%p", (void *)(uintptr_t)c->x[1]);
  return 0;
}

int exvkr_h_stepup_ticket_only(exvkr_ctx *c) {
  static unsigned hits;
  if (!caller_is(c, OFF_TICKET_SET_LAYOUT_RET)) return 0;
  exvkr_call_orig(c, stepup_ticket_only);
  c->x[0] = 1;
  if (exvkr_should_log(++hits)) EXVKR_LOG("STEPUP_TAB isTicketOnlyGacha -> 1 (ticket confirm)");
  return 1;
}

int exvkr_h_stepup_ex_ticket_limit(exvkr_ctx *c) {
  static unsigned hits;
  const char *key = (const char *)(uintptr_t)c->x[1];
  if (!key || strcmp(key, "GACHA_EX_TICKET_USE_LIMIT") != 0) return 0;
  exvkr_call_orig(c, stepup_ex_ticket_limit);
  c->x[0] = 11;
  if (exvkr_should_log(++hits)) EXVKR_LOG("STEPUP_TAB getIntValue(%s) -> 11", key);
  return 1;
}

int exvkr_h_stepup_footer_update_badge(exvkr_ctx *c) {
  static unsigned hits;
  c->x[1] = 0;
  if (exvkr_should_log(++hits)) EXVKR_LOG("STEPUP_TAB UIFooter::updateBadge badge -> 0");
  return 0;
}

int exvkr_h_stepup_footer_need_badge(exvkr_ctx *c) {
  static unsigned hits;
  c->x[1] = 0;
  if (exvkr_should_log(++hits)) EXVKR_LOG("STEPUP_TAB UIFooter::needUpdateBadge badge -> 0");
  return 0;
}
