// Hooks moved from build/frida/jp_title_menu.js (sites/jp_title_menu.json).
//
// JP 11.0.0 has no text buttons on the title: the info label sprite (repainted as NEW GAME in the CPK) is the
// button. Tapping it used to open GetTitleInfo + NoticeScene, which fails offline. This turns it into the title's
// own exit confirmation (ConfirmScene id 102) with TITLE_CONFIRM_APP_EXIT's text swapped for a New Game question;
// Yes runs LocalGameBridge.titleAction("new") (offline_menu.new_game backs the save up, jp_offline_build.py
// re-grants the start-up switches) and then lets the original end the app, so the user relaunches.
//
// The Frida script deliberately does not hook getText (nested calls inside a Frida callback never fired). The
// static patch could hook it, but the entry swap below is smaller and keeps every other getText caller untouched:
// getText returns a reference to the stored std::string (long mode, because the JP exit text is longer than 22
// bytes); word0 (capacity|flag) is kept, size and data pointer are pointed at a static string for the duration of
// backScene (which copies it into ConfirmSceneSetting), then the original 24 bytes are put back.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#define TM_OFF_DIALOG_FLAG EXVKR_SCENE_OFF(0x575)  // TitleScene +0x575 (iOS +0x50d): confirmation dialog is open
#define TM_CONFIRM_EXIT      102    // ConfirmScene id of the title's exit confirmation
#define TM_INFO_TAG          100    // button tag of the title's info (NEW GAME) button
#define TM_RECOVER_TAG       101    // button tag of the title's restore (ACCOUNT MANAGE) button
#define TM_MENU_TRANSFER_TAG 12     // MenuTopScene data transfer (데이터 연동) button tag
#define TM_STR_SIZE          24     // libc++ std::string

#define TM_BACK_SCENE_SYM "_ZN10TitleScene9backSceneEv"
#define TM_GET_TEXT_SYM \
  "_ZN9GameScene7getTextERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE"
#define TM_TEXT_KEY "TITLE_CONFIRM_APP_EXIT"

// Game texts break lines with <br>; a "\n" left the dialog text empty (jp_title_menu.js:19). Korean font:
// build/make_ko_font.py.
static const char TM_MESSAGE[] =
    "처음부터 새로 시작할까요?<br>지금 데이터는 백업되고 게임이 종료됩니다.<br>다시 실행해 주세요.";

_Static_assert(sizeof TM_TEXT_KEY - 1 <= 22, "libc++ short-string capacity");

typedef void *(*tm_get_text_fn)(void *, const void *);
typedef void (*tm_back_scene_fn)(void *);

static tm_get_text_fn p_get_text;
static tm_back_scene_fn p_back_scene;
static unsigned char tm_exit_key[TM_STR_SIZE] __attribute__((aligned(8)));
static int tm_key_ready;

static volatile int tm_title_touch;          // depth of TitleScene::touchEnded
static volatile uintptr_t tm_title_touch_scene;
static volatile int tm_pending_new;          // our New Game question is on screen
static volatile uintptr_t tm_ask_scene;      // scene waiting for the next updateEvent
static volatile uintptr_t tm_manage_scene;   // scene waiting to open the account manager
static volatile int tm_menu_touch;           // depth of MenuTopScene::touchEnded
static volatile int tm_menu_open_manage;     // open account manager after MenuTopScene::touchEnded

static int tm_resolve(void) {
  if (p_get_text && p_back_scene) return 1;
  if (!p_back_scene) p_back_scene = (tm_back_scene_fn)exvkr_sym(TM_BACK_SCENE_SYM);
  if (!p_get_text) p_get_text = (tm_get_text_fn)exvkr_sym(TM_GET_TEXT_SYM);
  return p_get_text && p_back_scene;
}

// The key is 22 bytes, i.e. a valid libc++ short string.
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

// jp_title_menu.js:44 ask(): show the title's own exit confirmation, with the text table entry swapped.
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
  if (saved[23] & 0x80u) {  // long mode: p+0=data, p+8=size, p+16=cap|flag (kept)
    uint64_t len = strlen(TM_MESSAGE);
    const char *text = TM_MESSAGE;
    memcpy((void *)entry, &text, sizeof text);
    memcpy((void *)(entry + 8), &len, sizeof len);
  } else {
    EXVKR_LOG("TITLE_NEW_GAME_ASK entry is a short string, text not swapped");
  }
#else
  if (saved[0] & 1) {  // long mode: keep capacity|flag, point size/data at our static text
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

// TitleScene::touchEnded(Touch*, Event*): the info tap is decided inside, which calls isTouchButton(100).
int exvkr_h_title_menu_touch_ended(exvkr_ctx *c) {
  tm_title_touch++;
  tm_title_touch_scene = (uintptr_t)c->x[0];
  exvkr_call_orig(c, title_menu_touch_ended);
  tm_title_touch--;
  return 1;
}

// GameScene::isTouchButton(int tag, Touch*): report "not hit" for tag 100/101 (title) and tag 12 (menu transfer).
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

// TitleScene::onTouchInfoButton(): the original opens GetTitleInfo + NoticeScene (fails offline). Replaced.
int exvkr_h_title_menu_info_button(exvkr_ctx *c) {
  tm_ask((void *)(uintptr_t)c->x[0]);
  return 1;
}

// TitleScene::confirmAnswerYes(int): id 102 would end the app; create a new save first, then let it end.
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
      // Same as the Frida catch: not 102 (no Director::end) and clear what confirmAnswerNo would clear.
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

// TitleScene::updateEvent(): run the queued ask once the touch handler has returned.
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

// MenuTopScene::touchEnded(Touch*, Event*): intercept data-transfer (tag 12) and open Account Manager.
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
