// Battle-only speed-up (1x / 2x / 4x Multi-Tick on cocos2d::Scheduler::update).
#include <stdint.h>
#include <time.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#ifndef __APPLE__
#include <jni.h>
#endif

static volatile int g_speed_mult = 1;
static volatile uintptr_t g_battle_scene = 0;
static volatile int g_in_tick = 0;
static volatile int g_scene_changed = 0;
static volatile int g_push_depth = 0;
static volatile int g_in_wave_switch = 0;
static float g_accum = 0.0f;

int exvkr_battle_speed_mult(void) { return g_speed_mult; }

void exvkr_battle_speed_set_mult(int mult) {
  int v = (mult == 2 || mult == 4) ? mult : 1;
  g_speed_mult = v;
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
#else
static void notify_in_battle(int active) { exvkr_ios_set_in_battle(active); }
#endif

int exvkr_h_battle_speed_enter(exvkr_ctx *c) {
  uintptr_t scene = (uintptr_t)c->x[1];
  if (scene && g_battle_scene != scene) {
    g_battle_scene = scene;
    g_push_depth = 0;
    g_in_wave_switch = 0;
    g_accum = 0.0f;
    EXVKR_LOG("BATTLE_SPEED enter scene=0x%llx speed=%dx", (unsigned long long)scene, g_speed_mult);
    notify_in_battle(1);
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
    EXVKR_LOG("BATTLE_SPEED exit scene=0x%llx", (unsigned long long)scene);
    notify_in_battle(0);
  }
  return 0;
}

int exvkr_h_battle_speed_wave_progress(exvkr_ctx *c) {
  g_in_wave_switch = 1;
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

static int64_t bs_now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (int64_t)ts.tv_sec * 1000000000LL + (int64_t)ts.tv_nsec;
}

int exvkr_h_battle_speed_sched_update(exvkr_ctx *c) {
  int mult = g_speed_mult;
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
