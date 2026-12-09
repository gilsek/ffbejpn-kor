#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#define TM_OFF_DIALOG_FLAG EXVKR_SCENE_OFF(0x575)
#define TM_CONFIRM_EXIT      102
#define TM_INFO_TAG          100
#define TM_RECOVER_TAG       101
#define TM_MENU_TRANSFER_TAG 12
#define TM_STR_SIZE          24

#define TM_BACK_SCENE_SYM "_ZN10TitleScene9backSceneEv"
#define TM_GET_TEXT_SYM \
  "_ZN9GameScene7getTextERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE"
#define TM_TEXT_KEY "TITLE_CONFIRM_APP_EXIT"

static const char TM_MESSAGE[] =
    "처음부터 새로 시작할까요?<br>지금 데이터는 백업되고 게임이 종료됩니다.<br>다시 실행해 주세요.";

_Static_assert(sizeof TM_TEXT_KEY - 1 <= 22, "libc++ short-string capacity");

typedef void *(*tm_get_text_fn)(void *, const void *);
typedef void (*tm_back_scene_fn)(void *);

static tm_get_text_fn p_get_text;
static tm_back_scene_fn p_back_scene;
static unsigned char tm_exit_key[TM_STR_SIZE] __attribute__((aligned(8)));
static int tm_key_ready;

static volatile int tm_title_touch;
static volatile uintptr_t tm_title_touch_scene;
static volatile int tm_pending_new;
static volatile uintptr_t tm_ask_scene;
static volatile uintptr_t tm_manage_scene;
static volatile int tm_menu_touch;
static volatile int tm_menu_open_manage;

static int tm_resolve(void) {
  if (p_get_text && p_back_scene) return 1;
  if (!p_back_scene) p_back_scene = (tm_back_scene_fn)exvkr_sym(TM_BACK_SCENE_SYM);
  if (!p_get_text) p_get_text = (tm_get_text_fn)exvkr_sym(TM_GET_TEXT_SYM);
  return p_get_text && p_back_scene;
}

static const void *tm_key(void) {
  if (!tm_key_ready) {
    size_t n = strlen(TM_TEXT_KEY);
    tm_key_ready = 1;
    memset(tm_exit_key, 0, sizeof tm_exit_key);
#ifdef __APPLE__
    memcpy(tm_exit_key, TM_TEXT_KEY, n + 1);
    tm_exit_key[23] = (unsigned char)n;
#else
    tm_exit_key[0] = (unsigned char)(n << 1);
    memcpy(tm_exit_key + 1, TM_TEXT_KEY, n + 1);
#endif
  }
  return tm_exit_key;
}

static void tm_ask(void *self) {
  const unsigned char *entry;
  unsigned char saved[TM_STR_SIZE];
  if (!self) return;
  if (!tm_resolve()) {
    EXVKR_LOG("TITLE_NEW_GAME_ASK getText/backScene missing");
    return;
  }
  tm_pending_new = 1;
  entry = (const unsigned char *)p_get_text(self, tm_key());
  if (!entry) {
    tm_pending_new = 0;
    EXVKR_LOG("TITLE_NEW_GAME_ASK getText entry=null");
    return;
  }
  memcpy(saved, entry, sizeof saved);
#ifdef __APPLE__
  if (saved[23] & 0x80u) {
    uint64_t len = strlen(TM_MESSAGE);
    const char *text = TM_MESSAGE;
    memcpy((void *)entry, &text, sizeof text);
    memcpy((void *)(entry + 8), &len, sizeof len);
  } else {
    EXVKR_LOG("TITLE_NEW_GAME_ASK entry is a short string, text not swapped");
  }
#else
  if (saved[0] & 1) {
    uint64_t len = strlen(TM_MESSAGE);
    const char *text = TM_MESSAGE;
    memcpy((void *)(entry + 8), &len, sizeof len);
    memcpy((void *)(entry + 16), &text, sizeof text);
  } else {
    EXVKR_LOG("TITLE_NEW_GAME_ASK entry is a short string, text not swapped");
  }
#endif
  p_back_scene(self);
  memcpy((void *)entry, saved, sizeof saved);
  if (((const unsigned char *)self)[TM_OFF_DIALOG_FLAG] == 0) tm_pending_new = 0;
  EXVKR_LOG("TITLE_NEW_GAME_ASK shown=%d", tm_pending_new);
}

int exvkr_h_title_menu_touch_ended(exvkr_ctx *c) {
  tm_title_touch++;
  tm_title_touch_scene = (uintptr_t)c->x[0];
  exvkr_call_orig(c, title_menu_touch_ended);
  tm_title_touch--;
  return 1;
}

int exvkr_h_title_menu_is_touch_button(exvkr_ctx *c) {
  static unsigned hits;
  int raw_tag = (int32_t)c->x[1];
  int tag = tm_title_touch ? raw_tag : 0;
  int in_menu = tm_menu_touch;
  exvkr_call_orig(c, title_menu_is_touch_button);
  if (!((int)c->x[0] & 1)) return 1;
  if (tag == TM_INFO_TAG) {
    c->x[0] = 0;
    tm_ask_scene = tm_title_touch_scene;
    if (exvkr_should_log(++hits)) EXVKR_LOG("TITLE_MENU info button tag=%d -> 0 scene=%p", tag, (void *)tm_ask_scene);
  } else if (tag == TM_RECOVER_TAG) {
    c->x[0] = 0;
    tm_manage_scene = tm_title_touch_scene;
    if (exvkr_should_log(++hits)) EXVKR_LOG("TITLE_MENU manage button tag=%d -> 0 scene=%p", tag, (void *)tm_manage_scene);
  } else if (in_menu && raw_tag == TM_MENU_TRANSFER_TAG) {
    c->x[0] = 0;
    tm_menu_open_manage = 1;
    if (exvkr_should_log(++hits)) EXVKR_LOG("MENU_TOP transfer button tag=%d -> account manager", raw_tag);
  }
  return 1;
}

int exvkr_h_title_menu_info_button(exvkr_ctx *c) {
  tm_ask((void *)(uintptr_t)c->x[0]);
  return 1;
}

int exvkr_h_title_menu_confirm_yes(exvkr_ctx *c) {
  static unsigned hits;
  void *self = (void *)(uintptr_t)c->x[0];
  if (!tm_pending_new || (int32_t)c->x[1] != TM_CONFIRM_EXIT) return 0;
  tm_pending_new = 0;
  {
    static const char *const no_args[1] = {"new"};
    char *r = exvkr_bridge("titleAction", "(Ljava/lang/String;)Ljava/lang/String;", 1, no_args);
    if (r) {
      free(r);
      if (exvkr_should_log(++hits)) EXVKR_LOG("TITLE_NEW_GAME done -> app exit");
    } else {
      c->x[1] = 0;
      if (self) ((unsigned char *)self)[TM_OFF_DIALOG_FLAG] = 0;
      EXVKR_LOG("TITLE_NEW_GAME_ERROR bridge titleAction failed (save unchanged, staying on the title)");
    }
  }
  return 0;
}

int exvkr_h_title_menu_confirm_no(exvkr_ctx *c) {
  if (tm_pending_new && (int32_t)c->x[1] == TM_CONFIRM_EXIT) tm_pending_new = 0;
  return 0;
}

int exvkr_h_title_menu_update_event(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  exvkr_call_orig(c, title_menu_update_event);
  if (tm_ask_scene && tm_ask_scene == (uintptr_t)self) {
    tm_ask_scene = 0;
    tm_ask(self);
  }
  if (tm_manage_scene && tm_manage_scene == (uintptr_t)self) {
    tm_manage_scene = 0;
    exvkr_open_account_manager();
  }
  return 1;
}

int exvkr_h_menu_top_touch_ended(exvkr_ctx *c) {
  tm_menu_touch++;
  exvkr_call_orig(c, menu_top_touch_ended);
  tm_menu_touch--;
  if (tm_menu_open_manage) {
    tm_menu_open_manage = 0;
    exvkr_open_account_manager();
  }
  return 1;
}
