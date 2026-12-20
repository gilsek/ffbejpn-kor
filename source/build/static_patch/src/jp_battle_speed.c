#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "exvkr.h"
#include "exvkr_sites.h"
#include "jp_battle_speed_logic.h"

#ifndef __APPLE__
#include <jni.h>
#endif

static volatile int g_speed_mult = 1;
static volatile int g_speed_touched = 0;
static volatile uintptr_t g_battle_scene = 0;
static volatile int g_in_tick = 0;
static volatile int g_scene_changed = 0;
static volatile int g_push_depth = 0;
static volatile int g_in_wave_switch = 0;
static float g_accum = 0.0f;
static volatile uintptr_t g_speed_btn_addr = 0;
static volatile uintptr_t g_speed_btn_mgr = 0;
static volatile uintptr_t g_speed_batch_addr = 0;
static volatile int g_speed_node_active = 0;
static volatile int g_speed_overlay_pending = 0;
static volatile int64_t g_speed_pending_since = 0;
static volatile int g_speed_sync_vis = 1;
static volatile int g_speed_sync_mask_en = 1;
static volatile uintptr_t g_speed_touch_mgr = 0;
static volatile uintptr_t g_speed_touch_ptr = 0;
static float g_speed_touch_x = 0.0f;
static float g_speed_touch_y = 0.0f;
static volatile int64_t g_speed_touch_ns = 0;
static volatile int64_t g_speed_last_tap_ns = 0;
static float g_speed_btn_x = 0.0f;
static float g_speed_btn_y = 0.0f;
static int g_speed_node_disabled_state = 0;

static int64_t bs_now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (int64_t)ts.tv_sec * 1000000000LL + (int64_t)ts.tv_nsec;
}

#ifdef __APPLE__
#define BS_BTN_BASE_OFF 0x308
#define BS_BTN_ANIME_OFF 0x310
#define BS_BTN_SUB_OFF 0x318
#define BS_SCENE_MODAL_PTR_OFF 0x360
#define BS_SCENE_MODAL_CNT_OFF 0x37c
#else
#define BS_BTN_BASE_OFF 0x360
#define BS_BTN_ANIME_OFF 0x368
#define BS_BTN_SUB_OFF 0x370
#define BS_SCENE_MODAL_PTR_OFF 0x3a8
#define BS_SCENE_MODAL_CNT_OFF 0x3c4
#endif

__attribute__((weak)) int exvkr_qol_btalk_active(void) { return 0; }

int exvkr_battle_speed_mult(void) { return g_speed_mult; }

int exvkr_battle_speed_touched(void) { return g_speed_touched; }

void exvkr_battle_speed_set_mult(int mult) {
  int v = (mult == 2 || mult == 4) ? mult : 1;
  g_speed_mult = v;
  g_speed_touched = 1;
  EXVKR_LOG("BATTLE_SPEED speed=%dx", v);
}

#ifndef __APPLE__
typedef struct {
  JNIEnv *env;
  jclass classID;
  jmethodID methodID;
} bs_jni_info;

typedef unsigned char (*bs_get_static_fn)(bs_jni_info *, const char *, const char *, const char *);
static bs_get_static_fn g_bs_get_static;
static int g_bs_jni_failed;

static void notify_in_battle(int active) {
  bs_jni_info info;
  JNIEnv *env;
  if (!g_bs_get_static) {
    if (g_bs_jni_failed) return;
    g_bs_get_static = (bs_get_static_fn)exvkr_sym(
        "_ZN7cocos2d9JniHelper19getStaticMethodInfoERNS_14JniMethodInfo_EPKcS4_S4_");
    if (!g_bs_get_static) {
      g_bs_jni_failed = 1;
      EXVKR_LOG("BATTLE_SPEED missing JniHelper::getStaticMethodInfo");
      return;
    }
  }
  info.env = NULL;
  info.classID = NULL;
  info.methodID = NULL;
  if (!g_bs_get_static(&info, "com/exvius/jp/BattleSpeedOverlay", "setInBattle", "(Z)V") || !info.env) {
    return;
  }
  env = info.env;
  (*env)->CallStaticVoidMethod(env, info.classID, info.methodID, (jboolean)(active ? JNI_TRUE : JNI_FALSE));
  if ((*env)->ExceptionCheck(env)) {
    (*env)->ExceptionClear(env);
  }
  if (info.classID) {
    (*env)->DeleteLocalRef(env, info.classID);
  }
}

__attribute__((visibility("default"))) JNIEXPORT void JNICALL
Java_com_exvius_jp_BattleSpeedOverlay_nativeSetSpeed(JNIEnv *env, jclass cls, jint mult) {
  (void)env;
  (void)cls;
  exvkr_battle_speed_set_mult((int)mult);
}

__attribute__((visibility("default"))) JNIEXPORT jint JNICALL
Java_com_exvius_jp_BattleSpeedOverlay_nativeGetSpeed(JNIEnv *env, jclass cls) {
  (void)env;
  (void)cls;
  return (jint)exvkr_battle_speed_mult();
}
#else
static void notify_in_battle(int active) { exvkr_ios_set_in_battle(active); }
#endif

static void bs_release_speed_btn(uintptr_t btn);

static void bs_node_clear(void) {
  uintptr_t btn = g_speed_btn_addr;
  if (btn) bs_release_speed_btn(btn);
  g_speed_btn_addr = 0;
  g_speed_btn_mgr = 0;
  g_speed_batch_addr = 0;
  g_speed_node_active = 0;
  g_speed_overlay_pending = 0;
  g_speed_pending_since = 0;
  g_speed_sync_vis = 1;
  g_speed_sync_mask_en = 1;
  g_speed_touch_mgr = 0;
  g_speed_touch_ptr = 0;
  g_speed_touch_ns = 0;
  g_speed_last_tap_ns = 0;
  g_speed_btn_x = 0.0f;
  g_speed_btn_y = 0.0f;
}

static int bs_speed_node_disabled(void) {
  const char *dir;
  const char *env;
  char path[512];
  if (g_speed_node_disabled_state != 0) return g_speed_node_disabled_state > 0;
  dir = exvkr_exvius_dir();
  if (!dir || !dir[0]) return 0;
  g_speed_node_disabled_state = -1;
  env = getenv("EXVKR_SPEED_NODE");
  if (env && strcmp(env, "0") == 0) {
    g_speed_node_disabled_state = 1;
  } else {
    snprintf(path, sizeof path, "%sdisable_speed_node", dir);
    if (exvkr_file_exists(path)) g_speed_node_disabled_state = 1;
  }
  return bs_speed_node_killswitch(g_speed_node_disabled_state > 0, 0);
}

static int bs_speed_node_enabled(void) { return !bs_speed_node_disabled(); }

static void bs_node_failed(const char *reason) {
  EXVKR_LOG("BATTLE_SPEED node create fail: %s", reason ? reason : "unknown");
  if (g_speed_overlay_pending) {
    g_speed_overlay_pending = 0;
    g_speed_pending_since = 0;
    if (g_battle_scene) notify_in_battle(1);
    EXVKR_LOG("BATTLE_SPEED overlay fallback on");
  }
}

typedef void *(*bs_str_fn)(void *, void *);
typedef void *(*bs_list_fn)(void *);
typedef float (*bs_f_fn)(void *);
typedef void *(*bs_batch_fn)(void *, int);
typedef void *(*bs_create_fn)(void *);
typedef void *(*bs_init_change_fn)(int, float, float, int, void *, void *, int, int);
typedef void (*bs_v_fn)(void *);
typedef void (*bs_vv_fn)(void *, void *);
typedef void (*bs_vi_fn)(void *, int);
typedef void (*bs_vvu_fn)(void *, void *, unsigned short);
typedef unsigned int (*bs_touch_fn)(void *, int, void *);
typedef void *(*bs_get_instance_fn)(void);
typedef void *(*bs_get_frame_fn)(void *, void *);

static bs_list_fn bs_get_layout_cache_list;
static bs_str_fn bs_get_object;
static bs_f_fn bs_layout_get_x;
static bs_f_fn bs_layout_get_y;
static bs_batch_fn bs_get_batch_node;
static bs_create_fn bs_create_sprite;
static bs_init_change_fn bs_init_change_sprite;
static bs_v_fn bs_stop_anime;
static bs_vv_fn bs_change_sprite_frame;
static bs_vi_fn bs_set_is_visible;
static bs_vvu_fn bs_add_sprite_button_list;
static bs_touch_fn bs_is_touch_button;
static bs_v_fn bs_retain;
static bs_v_fn bs_release;
static bs_v_fn bs_play_anime;
static bs_v_fn bs_set_mask;
static bs_v_fn bs_clear_mask;
static bs_get_instance_fn bs_frame_cache_instance;
static bs_get_frame_fn bs_frame_cache_get_frame;
static bs_v_fn bs_touch_get_location_in_view;
static int bs_syms_tried;
static int bs_syms_ok;

static int bs_resolve_syms(void);

static void bs_release_speed_btn(uintptr_t btn) {
  if (!btn) return;
  if (!bs_release) bs_resolve_syms();
  if (bs_release) bs_release((void *)btn);
}

static int bs_resolve_syms(void) {
  if (bs_syms_tried) return bs_syms_ok;
  bs_syms_tried = 1;
  bs_get_layout_cache_list = (bs_list_fn)exvkr_sym("_ZN9GameScene18getLayoutCacheListEv");
  bs_get_object = (bs_str_fn)exvkr_sym(
      "_ZN15LayoutCacheList9getObjectERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  bs_layout_get_x = (bs_f_fn)exvkr_sym("_ZN11LayoutCache4getXEv");
  bs_layout_get_y = (bs_f_fn)exvkr_sym("_ZN11LayoutCache4getYEv");
  bs_get_batch_node = (bs_batch_fn)exvkr_sym("_ZN20MissionBattleManager12getBatchNodeEi");
  bs_create_sprite = (bs_create_fn)exvkr_sym(
      "_ZN10GameSprite25createWithSpriteFrameNameERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  bs_init_change_sprite = (bs_init_change_fn)exvkr_sym(
      "_ZN12SpriteButton19initForChangeSpriteEiffiP10GameSpriteS1_ib");
  bs_stop_anime = (bs_v_fn)exvkr_sym("_ZN12SpriteButton9stopAnimeEv");
  bs_change_sprite_frame = (bs_vv_fn)exvkr_sym(
      "_ZN10GameSprite17changeSpriteFrameERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  bs_set_is_visible = (bs_vi_fn)exvkr_sym("_ZN12SpriteButton12setIsVisibleEb");
  bs_add_sprite_button_list = (bs_vvu_fn)exvkr_sym("_ZN9GameScene19addSpriteButtonListEP12SpriteButtont");
  bs_is_touch_button = (bs_touch_fn)exvkr_sym("_ZN9GameScene13isTouchButtonEiPN7cocos2d5TouchE");
  bs_retain = (bs_v_fn)exvkr_sym("_ZN7cocos2d3Ref6retainEv");
  bs_release = (bs_v_fn)exvkr_sym("_ZN7cocos2d3Ref7releaseEv");
  bs_play_anime = (bs_v_fn)exvkr_sym("_ZN12SpriteButton9playAnimeEv");
  bs_set_mask = (bs_v_fn)exvkr_sym("_ZN10GameSprite7setMaskEv");
  bs_clear_mask = (bs_v_fn)exvkr_sym("_ZN10GameSprite9clearMaskEv");
  bs_frame_cache_instance = (bs_get_instance_fn)exvkr_sym("_ZN7cocos2d16SpriteFrameCache11getInstanceEv");
  bs_frame_cache_get_frame = (bs_get_frame_fn)exvkr_sym(
      "_ZN7cocos2d16SpriteFrameCache20getSpriteFrameByNameERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE");
  bs_touch_get_location_in_view = (bs_v_fn)exvkr_sym("_ZNK7cocos2d5Touch17getLocationInViewEv");
  bs_syms_ok = bs_get_layout_cache_list && bs_get_object && bs_layout_get_x && bs_layout_get_y &&
             bs_get_batch_node && bs_create_sprite && bs_init_change_sprite && bs_stop_anime &&
             bs_change_sprite_frame && bs_set_is_visible && bs_add_sprite_button_list &&
             bs_is_touch_button && bs_retain && bs_release && bs_play_anime && bs_set_mask &&
             bs_clear_mask && bs_frame_cache_instance && bs_frame_cache_get_frame &&
             bs_touch_get_location_in_view;
  if (!bs_syms_ok) EXVKR_LOG("BATTLE_SPEED node symbols incomplete");
  return bs_syms_ok;
}

static int bs_vcall_is_visible(void *obj) {
  void **vt = obj ? *(void ***)obj : NULL;
  typedef int (*bs_vis_fn)(void *);
  if (!vt || !vt[0x178 / sizeof(void *)]) return 0;
  return ((bs_vis_fn)vt[0x178 / sizeof(void *)])(obj);
}

static void bs_vcall_add_child(void *obj, void *child) {
  void **vt = obj ? *(void ***)obj : NULL;
  if (!vt || !vt[0x208 / sizeof(void *)]) return;
  ((bs_vv_fn)vt[0x208 / sizeof(void *)])(obj, child);
}

static void bs_vcall_set_scale(void *obj, float scale) {
  void **vt = obj ? *(void ***)obj : NULL;
  typedef void (*bs_scale_fn)(void *, float);
  if (!vt || !vt[0x80 / sizeof(void *)]) return;
  ((bs_scale_fn)vt[0x80 / sizeof(void *)])(obj, scale);
}

static void *bs_make_speed_sprite(int mult, int btn) {
  char name[32];
  char strbuf[32];
  void *spr;
  if (!bs_speed_frame_name(mult, btn, name, sizeof name)) return NULL;
  exvkr_str_init(strbuf, name);
  spr = bs_create_sprite(strbuf);
  exvkr_str_destroy(strbuf);
  return spr;
}

static void *bs_btn_field(void *btn, size_t off) {
  return btn ? *(void **)((char *)btn + off) : NULL;
}

static int bs_vcall_scene_guard(void *scene) {
  void **vt = scene ? *(void ***)scene : NULL;
  typedef int (*bs_guard_fn)(void *);
  if (!vt || !vt[0x960 / sizeof(void *)]) return 1;
  return ((bs_guard_fn)vt[0x960 / sizeof(void *)])(scene) & 1;
}

typedef struct {
  float x;
  float y;
} bs_vec2;

static int bs_touch_location(void *touch, float *x, float *y) {
  bs_vec2 v;
  if (!touch || !bs_touch_get_location_in_view) return 0;
  exvkr_call_sret1((uintptr_t)bs_touch_get_location_in_view, touch, &v);
  *x = v.x;
  *y = v.y;
  return 1;
}

static int bs_scene_modal_blocked(void *scene) {
  int32_t cnt;
  void *ptr;
  if (!scene) return 1;
  cnt = *(int32_t *)((char *)scene + BS_SCENE_MODAL_CNT_OFF);
  ptr = *(void **)((char *)scene + BS_SCENE_MODAL_PTR_OFF);
  return bs_modal_blocked(cnt, ptr != NULL);
}

static void bs_vcall_change_normal(void *btn) {
  void **vt = btn ? *(void ***)btn : NULL;
  if (!vt || !vt[0x550 / sizeof(void *)]) return;
  ((bs_v_fn)vt[0x550 / sizeof(void *)])(btn);
}

static int bs_frame_exists(int mult, int btn) {
  char name[32];
  char strbuf[32];
  void *cache;
  void *frame;
  if (!bs_speed_frame_name(mult, btn, name, sizeof name)) return 0;
  cache = bs_frame_cache_instance();
  if (!cache) return 0;
  exvkr_str_init(strbuf, name);
  frame = bs_frame_cache_get_frame(cache, strbuf);
  exvkr_str_destroy(strbuf);
  return frame != NULL;
}

static void bs_set_sprite_frame_name(void *spr, int mult, int btn) {
  char name[32];
  char strbuf[32];
  if (!spr || !bs_speed_frame_name(mult, btn, name, sizeof name)) return;
  exvkr_str_init(strbuf, name);
  bs_change_sprite_frame(spr, strbuf);
  exvkr_str_destroy(strbuf);
}

static int bs_apply_speed_frames(void *btn, int mult) {
  void *base;
  void *anime;
  if (!btn || !bs_frame_exists(mult, 1) || !bs_frame_exists(mult, 2)) return 0;
  base = bs_btn_field(btn, BS_BTN_BASE_OFF);
  anime = bs_btn_field(btn, BS_BTN_ANIME_OFF);
  if (!base || !anime) return 0;
  bs_set_sprite_frame_name(base, mult, 1);
  bs_set_sprite_frame_name(anime, mult, 2);
  return 1;
}

static void bs_reset_pressed(void *btn) {
  void *anime;
  if (!btn) return;
  anime = bs_btn_field(btn, BS_BTN_ANIME_OFF);
  if (anime && bs_vcall_is_visible(anime)) bs_vcall_change_normal(btn);
}

int exvkr_h_battle_speed_enter(exvkr_ctx *c) {
  uintptr_t scene = (uintptr_t)c->x[1];
  if (scene && g_battle_scene != scene) {
    g_battle_scene = scene;
    g_push_depth = 0;
    g_in_wave_switch = 0;
    g_accum = 0.0f;
    bs_node_clear();
    EXVKR_LOG("BATTLE_SPEED enter scene=0x%llx speed=%dx", (unsigned long long)scene, g_speed_mult);
    if (bs_speed_node_enabled()) {
      g_speed_overlay_pending = 1;
      g_speed_pending_since = bs_now_ns();
    } else {
      notify_in_battle(1);
      EXVKR_LOG("BATTLE_SPEED overlay fallback on");
    }
  }
  return 0;
}

int exvkr_h_battle_speed_exit(exvkr_ctx *c) {
  uintptr_t scene = (uintptr_t)c->x[0];
  if (g_battle_scene != 0 && scene == g_battle_scene) {
    g_battle_scene = 0;
    g_push_depth = 0;
    g_in_wave_switch = 0;
    g_scene_changed = 1;
    g_accum = 0.0f;
    bs_node_clear();
    EXVKR_LOG("BATTLE_SPEED exit scene=0x%llx", (unsigned long long)scene);
    notify_in_battle(0);
  }
  return 0;
}

__attribute__((weak)) void exvkr_morale_on_wave_switch(void) {}

int exvkr_h_battle_speed_wave_progress(exvkr_ctx *c) {
  g_in_wave_switch = 1;
  exvkr_morale_on_wave_switch();
  exvkr_call_orig(c, battle_speed_wave_progress);
  g_in_wave_switch = 0;
  return 1;
}

int exvkr_h_battle_speed_clear_battle(exvkr_ctx *c) {
  uintptr_t scene = (uintptr_t)c->x[0];
  if (g_battle_scene != 0 && scene == g_battle_scene) {
    g_scene_changed = 1;
    g_accum = 0.0f;
    if (g_in_wave_switch) {
      EXVKR_LOG("BATTLE_SPEED clearBattle (wave switch, keep) scene=0x%llx", (unsigned long long)scene);
      return 0;
    }
    g_battle_scene = 0;
    g_push_depth = 0;
    bs_node_clear();
    EXVKR_LOG("BATTLE_SPEED clearBattle scene=0x%llx", (unsigned long long)scene);
    notify_in_battle(0);
  }
  return 0;
}

int exvkr_h_battle_speed_replace_scene(exvkr_ctx *c) {
  uintptr_t next_scene = (uintptr_t)c->x[1];
  g_scene_changed = 1;
  g_accum = 0.0f;
  if (g_battle_scene != 0 && next_scene != g_battle_scene) {
    g_battle_scene = 0;
    g_push_depth = 0;
    g_in_wave_switch = 0;
    bs_node_clear();
    EXVKR_LOG("BATTLE_SPEED exit via replaceScene next=0x%llx", (unsigned long long)next_scene);
    notify_in_battle(0);
  }
  return 0;
}

int exvkr_h_battle_speed_push_scene(exvkr_ctx *c) {
  (void)c;
  g_scene_changed = 1;
  g_accum = 0.0f;
  if (g_battle_scene) {
    g_push_depth++;
  }
  return 0;
}

int exvkr_h_battle_speed_pop_scene(exvkr_ctx *c) {
  (void)c;
  g_scene_changed = 1;
  g_accum = 0.0f;
  if (g_push_depth > 0) {
    g_push_depth--;
  }
  return 0;
}

int exvkr_h_battle_speed_access_php(exvkr_ctx *c) {
  (void)c;
  if (g_battle_scene) {
    g_scene_changed = 1;
    g_accum = 0.0f;
  }
  return 0;
}

int exvkr_h_battle_speed_sched_update(exvkr_ctx *c) {
  int mult = g_speed_mult;
  if (g_speed_overlay_pending && g_battle_scene &&
      bs_pending_timed_out(bs_now_ns(), g_speed_pending_since)) {
    bs_node_failed("timeout waiting for node_init");
  }
  if (!g_battle_scene || g_push_depth > 0 || mult <= 1 || g_in_tick || exvkr_qol_btalk_active()) {
    g_accum = 0.0f;
    return 0;
  }
  void *sched = (void *)(uintptr_t)c->x[0];
  float raw_dt = c->q[0].s;
  if (!(raw_dt > 0.0f)) {
    return 0;
  }
  if (raw_dt > 0.033333f) {
    raw_dt = 0.033333f;
  }
  const float step = 0.0166667f;
  g_accum += raw_dt * (float)mult;
  if (g_accum > step * (float)mult) {
    g_accum = step * (float)mult;
  }
  int ticks = (int)(g_accum / step + 1e-4f);
  float tick_dt;
  int subtract_per_tick = 0;
  if (ticks < 1) {
    ticks = 1;
    tick_dt = raw_dt * (float)mult;
    g_accum = 0.0f;
  } else {
    if (ticks > mult) {
      ticks = mult;
    }
    tick_dt = step;
    subtract_per_tick = 1;
  }
  typedef void (*sched_update_fn)(void *, float);
  sched_update_fn orig = (sched_update_fn)exvkr_orig_fn(battle_speed_sched_update);
  int64_t t0 = bs_now_ns();
  g_in_tick = 1;
  g_scene_changed = 0;
  for (int i = 0; i < ticks; i++) {
    orig(sched, tick_dt);
    if (subtract_per_tick) {
      g_accum -= step;
      if (g_accum < 0.0f) {
        g_accum = 0.0f;
      }
    }
    if (!g_battle_scene || g_push_depth > 0 || g_scene_changed || g_speed_mult <= 1 || exvkr_qol_btalk_active()) {
      break;
    }
    if (i + 1 < ticks && (bs_now_ns() - t0) >= 35000000LL) {
      break;
    }
  }
  g_in_tick = 0;
  return 1;
}

int exvkr_h_battle_speed_node_init(exvkr_ctx *c) {
  void *mgr = (void *)(uintptr_t)c->x[0];
  void *scene;
  void *list;
  void *obj;
  void *btn;
  void *spr1;
  void *spr2;
  void *batch;
  char strbuf[32];
  float x;
  float y;
  int mult;
  exvkr_call_orig(c, battle_speed_node_init);
  if (!mgr || !bs_speed_node_enabled()) return 1;
  if (!bs_resolve_syms()) {
    bs_node_failed("symbols incomplete");
    return 1;
  }
  if (g_speed_btn_addr && g_speed_btn_mgr == (uintptr_t)mgr) {
    batch = bs_get_batch_node(mgr, 58);
    if (batch && (uintptr_t)batch == g_speed_batch_addr) {
      EXVKR_LOG("BATTLE_SPEED node already exists btn=0x%llx",
                (unsigned long long)g_speed_btn_addr);
      return 1;
    }
    EXVKR_LOG("BATTLE_SPEED node recreate: batch changed");
    bs_node_clear();
    g_speed_overlay_pending = 1;
    g_speed_pending_since = bs_now_ns();
  }
  scene = *(void **)((char *)mgr + EXVKR_BMGR_OFF(0x308));
  if (!scene) {
    bs_node_failed("scene null");
    return 1;
  }
  list = bs_get_layout_cache_list(scene);
  if (!list) {
    bs_node_failed("layout list null");
    return 1;
  }
  exvkr_str_init(strbuf, "reset_btn");
  obj = bs_get_object(list, strbuf);
  exvkr_str_destroy(strbuf);
  if (!obj) {
    bs_node_failed("reset_btn layout missing");
    return 1;
  }
  x = bs_layout_get_x(obj) + 73.0f;
  y = bs_layout_get_y(obj);
  mult = exvkr_battle_speed_mult();
  if (!bs_frame_exists(mult, 1) || !bs_frame_exists(mult, 2)) {
    bs_node_failed("speed frame cache miss");
    return 1;
  }
  spr1 = bs_make_speed_sprite(mult, 1);
  spr2 = bs_make_speed_sprite(mult, 2);
  if (!spr1 || !spr2) {
    bs_node_failed("speed sprite create null");
    return 1;
  }
  batch = bs_get_batch_node(mgr, 58);
  if (!batch) {
    bs_node_failed("batch node null");
    return 1;
  }
  bs_vcall_add_child(batch, spr1);
  bs_vcall_add_child(batch, spr2);
  btn = bs_init_change_sprite(19, x, y, 2124, spr1, spr2, 0, 1);
  if (!btn) {
    bs_node_failed("initForChangeSprite null");
    return 1;
  }
  bs_vcall_set_scale(btn, 1.0f);
  bs_stop_anime(btn);
  bs_add_sprite_button_list(scene, btn, 0);
  bs_retain(btn);
  g_speed_btn_addr = (uintptr_t)btn;
  g_speed_btn_mgr = (uintptr_t)mgr;
  g_speed_batch_addr = (uintptr_t)batch;
  g_speed_node_active = 1;
  g_speed_overlay_pending = 0;
  g_speed_pending_since = 0;
  g_speed_sync_vis = 1;
  g_speed_sync_mask_en = 1;
  g_speed_btn_x = x;
  g_speed_btn_y = y;
  EXVKR_LOG("BATTLE_SPEED node create ok btn=0x%llx mult=%dx x=%.1f y=%.1f",
            (unsigned long long)(uintptr_t)btn, mult, (double)x, (double)y);
  EXVKR_LOG("BATTLE_SPEED overlay fallback off");
  return 1;
}

int exvkr_h_battle_speed_node_began(exvkr_ctx *c) {
  void *mgr = (void *)(uintptr_t)c->x[0];
  void *touch = (void *)(uintptr_t)c->x[1];
  void *btn = (void *)(uintptr_t)g_speed_btn_addr;
  exvkr_call_orig(c, battle_speed_node_began);
  if (btn && g_speed_btn_mgr == (uintptr_t)mgr && touch && bs_speed_node_enabled()) {
    g_speed_touch_mgr = (uintptr_t)mgr;
    g_speed_touch_ptr = (uintptr_t)touch;
    g_speed_touch_x = *(float *)((char *)mgr + EXVKR_BMGR_OFF(0x388));
    g_speed_touch_y = *(float *)((char *)mgr + EXVKR_BMGR_OFF(0x38c));
    g_speed_touch_ns = bs_now_ns();
    EXVKR_LOG("BATTLE_SPEED node began x=%.1f y=%.1f dx=%.1f dy=%.1f",
              (double)g_speed_touch_x, (double)g_speed_touch_y,
              (double)(g_speed_touch_x - g_speed_btn_x),
              (double)(g_speed_touch_y - g_speed_btn_y));
  }
  return 1;
}

int exvkr_h_battle_speed_node_touch(exvkr_ctx *c) {
  void *mgr = (void *)(uintptr_t)c->x[0];
  void *touch = (void *)(uintptr_t)c->x[1];
  void *btn = (void *)(uintptr_t)g_speed_btn_addr;
  if (btn && g_speed_btn_mgr == (uintptr_t)mgr && touch && bs_speed_node_enabled() && bs_resolve_syms()) {
    void *scene = *(void **)((char *)mgr + EXVKR_BMGR_OFF(0x308));
    int64_t now_ns = bs_now_ns();
    float ex = 0.0f;
    float ey = 0.0f;
    int have_loc = bs_touch_location(touch, &ex, &ey);
    int flag548 = *(uint8_t *)((char *)mgr + EXVKR_BMGR_OFF(0x548)) ? 1 : 0;
    int visible = bs_vcall_is_visible(btn) ? 1 : 0;
    int modal = bs_scene_modal_blocked(scene);
    int guard = scene ? bs_vcall_scene_guard(scene) : 1;
    int hit = (scene && touch && bs_is_touch_button(scene, 2124, touch)) ? 1 : 0;
    int rec = bs_touch_rec_match(g_speed_touch_mgr, g_speed_touch_ptr, g_speed_touch_ns,
                                 (uintptr_t)mgr, (uintptr_t)touch, now_ns);
    int dist_ok = (have_loc && rec) ? bs_touch_dist_ok(ex - g_speed_touch_x, ey - g_speed_touch_y) : 0;
    int dup = bs_is_duplicate_tap(now_ns, g_speed_last_tap_ns);
    if (rec) {
      g_speed_touch_mgr = 0;
      g_speed_touch_ptr = 0;
      g_speed_touch_ns = 0;
    }
    if (bs_tap_should_preempt2(flag548, visible, hit, rec, dist_ok, modal, guard) && !dup) {
      int next;
      *(uint8_t *)((char *)mgr + EXVKR_BMGR_OFF(0x548)) = 0;
      next = bs_next_mult(g_speed_mult);
      if (bs_apply_speed_frames(btn, next)) {
        exvkr_battle_speed_set_mult(next);
        bs_play_anime(btn);
        g_speed_last_tap_ns = now_ns;
        EXVKR_LOG("BATTLE_SPEED node tap speed=%dx x=%.1f y=%.1f", next, (double)ex, (double)ey);
      } else {
        bs_reset_pressed(btn);
        EXVKR_LOG("BATTLE_SPEED node tap frame swap failed speed=%dx unchanged", next);
      }
      return 1;
    }
    if (hit) {
      const char *reason = !flag548    ? "no-flag"
                           : !visible  ? "hidden"
                           : modal     ? "modal"
                           : guard     ? "script"
                           : !rec      ? "no-began"
                           : !dist_ok  ? "moved"
                           : dup       ? "duplicate"
                                        : "miss";
      EXVKR_LOG("BATTLE_SPEED node tap ignore reason=%s x=%.1f y=%.1f", reason, (double)ex, (double)ey);
    }
    bs_reset_pressed(btn);
  }
  exvkr_call_orig(c, battle_speed_node_touch);
  return 1;
}

int exvkr_h_battle_speed_node_sync(exvkr_ctx *c) {
  void *mgr = (void *)(uintptr_t)c->x[0];
  void *btn;
  void *auto_btn;
  int vis;
  int mask_en;
  int apply_vis;
  int apply_mask;
  exvkr_call_orig(c, battle_speed_node_sync);
  btn = (void *)(uintptr_t)g_speed_btn_addr;
  if (!btn || g_speed_btn_mgr != (uintptr_t)mgr) return 1;
  if (!bs_resolve_syms()) return 1;
  auto_btn = *(void **)((char *)mgr + EXVKR_BMGR_OFF(0x510));
  if (!auto_btn) return 1;
  vis = bs_vcall_is_visible(auto_btn) ? 1 : 0;
  mask_en = *(uint8_t *)((char *)auto_btn + EXVKR_NODE_OFF(0x310)) ? 1 : 0;
  bs_sync_plan(g_speed_sync_vis, g_speed_sync_mask_en, vis, mask_en, &apply_vis, &apply_mask);
  if (apply_vis) {
    bs_set_is_visible(btn, vis);
    g_speed_sync_vis = vis;
  }
  if (apply_mask) {
    void *base = bs_btn_field(btn, BS_BTN_BASE_OFF);
    void *sub = bs_btn_field(btn, BS_BTN_SUB_OFF);
    if (mask_en) {
      if (base) bs_clear_mask(base);
      if (sub) bs_clear_mask(sub);
    } else {
      if (base) bs_set_mask(base);
      if (sub) bs_set_mask(sub);
    }
    g_speed_sync_mask_en = mask_en;
  }
  if (apply_vis || apply_mask) {
    EXVKR_LOG("BATTLE_SPEED node sync visible=%d mask=%d", vis, mask_en);
  }
  return 1;
}
