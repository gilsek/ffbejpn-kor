#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#ifndef EXVKR_ORIG_qol_player_continue_revive
#define EXVKR_ORIG_qol_player_continue_revive 0u
#endif

#define QOL_LB_WAIT_NS       650000000LL
#define QOL_LB_RETRY_NS      400000000LL
#define QOL_LB_MAX_TRIES             6
#define QOL_LB_TOTAL_RETRY_NS 500000000LL
#define QOL_LB_TOTAL_MAX_TRIES        4
#define QOL_BTALK_AUTO_WAIT_NS 2000000000LL
#define QOL_BTALK_STALE_NS      200000000LL
#define QOL_MISSION_LOOP_LIMIT       99
#define QOL_ESPER_ORE_ID_MIN   106210200
#define QOL_ESPER_ORE_ID_MAX   106211000
#define QOL_ESPER_ORE_SELL_GIL       400
#define QOL_BAG_SLOT_LIMIT         8000
#define QOL_VC_FRAME_LIMIT         6000
#define QOL_SHOP_BUY_MAX            999

typedef int (*qol_lb_is_anim_fn)(void *);
typedef void (*qol_lb_void_fn)(void *);

static qol_lb_is_anim_fn p_lb_is_animated;
static qol_lb_void_fn p_lb_force_finish;
static qol_lb_void_fn p_lb_total_back;
static int g_lb_syms_resolved;

static uintptr_t g_lb_scene;
static int64_t g_lb_t0;
static int64_t g_lb_last_seen;
static int64_t g_lb_last_try;
static int g_lb_tries;
static int g_lb_in_call;
static int g_lb_total_stage0_done;
static int64_t g_lb_total_stage1_t0;
static int g_lb_total_stage1_tries;

static volatile int g_btalk_waiting;
static volatile uintptr_t g_btalk_scene;
static int64_t g_btalk_t0;
static int64_t g_btalk_script_last_ns;

static int64_t qol_now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (int64_t)ts.tv_sec * 1000000000LL + (int64_t)ts.tv_nsec;
}

static void qol_resolve_lb_syms(void) {
  if (g_lb_syms_resolved) return;
  g_lb_syms_resolved = 1;
  p_lb_is_animated = (qol_lb_is_anim_fn)exvkr_sym("_ZN19LoginBonusBaseScene16isObjectAnimatedEv");
  p_lb_force_finish = (qol_lb_void_fn)exvkr_sym("_ZN19LoginBonusBaseScene26forceFinishAnimationAllObjEv");
  p_lb_total_back = (qol_lb_void_fn)exvkr_sym("_ZN20TotalLoginBonusScene9backSceneEv");
}

static int qol_lb_tick(void *scene, int is_total) {
  if (!scene || g_lb_in_call) return 0;
  int64_t now = qol_now_ns();
  uintptr_t sid = (uintptr_t)scene;
  if (g_lb_scene != sid || (g_lb_last_seen && (now - g_lb_last_seen > 2000000000LL))) {
    g_lb_scene = sid;
    g_lb_t0 = now;
    g_lb_last_seen = now;
    g_lb_last_try = 0;
    g_lb_tries = 0;
    g_lb_total_stage0_done = 0;
    g_lb_total_stage1_t0 = 0;
    g_lb_total_stage1_tries = 0;
    return 0;
  }
  g_lb_last_seen = now;

  if (is_total) {
    qol_resolve_lb_syms();
    if (!p_lb_total_back) return 0;
    int32_t stage = *(int32_t *)((char *)scene + EXVKR_SCENE_OFF(0x588));
    int32_t anim_step = *(int32_t *)((char *)scene + EXVKR_SCENE_OFF(0x584));
    if (stage == 0) {
      if (now - g_lb_t0 < QOL_LB_WAIT_NS) return 0;
      if (anim_step == 3 && !g_lb_total_stage0_done) {
        g_lb_in_call = 1;
        g_lb_total_stage0_done = 1;
        g_lb_total_stage1_t0 = now;
        EXVKR_LOG("QOL_LB auto-dismiss total stage0->1 scene=0x%llx", (unsigned long long)sid);
        p_lb_total_back(scene);
        g_lb_in_call = 0;
      }
      return 0;
    }
    if (stage == 1) {
      if (!g_lb_total_stage1_t0) {
        g_lb_total_stage1_t0 = now;
        return 0;
      }
      if (now - g_lb_total_stage1_t0 < QOL_LB_WAIT_NS) return 0;
      if (g_lb_total_stage1_tries >= QOL_LB_TOTAL_MAX_TRIES) return 0;
      if (g_lb_last_try && (now - g_lb_last_try < QOL_LB_TOTAL_RETRY_NS)) return 0;
      g_lb_in_call = 1;
      g_lb_last_try = now;
      g_lb_total_stage1_tries++;
      EXVKR_LOG("QOL_LB auto-dismiss total stage1 scene=0x%llx try=%d", (unsigned long long)sid, g_lb_total_stage1_tries);
      p_lb_total_back(scene);
      g_lb_in_call = 0;
      return 0;
    }
    return 0;
  }

  if (now - g_lb_t0 < QOL_LB_WAIT_NS) return 0;
  if (g_lb_tries >= QOL_LB_MAX_TRIES) return 0;
  if (g_lb_last_try && (now - g_lb_last_try < QOL_LB_RETRY_NS)) return 0;

  qol_resolve_lb_syms();
  g_lb_in_call = 1;
  g_lb_last_try = now;
  g_lb_tries++;
  if (p_lb_is_animated && !p_lb_is_animated(scene) && p_lb_force_finish) {
    p_lb_force_finish(scene);
  }
  if (!p_lb_is_animated || p_lb_is_animated(scene)) {
    void (**vt)(void *) = *(void (***)(void *))scene;
    EXVKR_LOG("QOL_LB auto-dismiss base scene=0x%llx try=%d", (unsigned long long)sid, g_lb_tries);
    vt[0x798 / sizeof(void *)](scene);
  }
  g_lb_in_call = 0;
  return 0;
}

int exvkr_h_qol_lb_base_update(exvkr_ctx *c) {
  return qol_lb_tick((void *)(uintptr_t)c->x[0], 0);
}

int exvkr_h_qol_lb_total_update(exvkr_ctx *c) {
  return qol_lb_tick((void *)(uintptr_t)c->x[0], 1);
}

typedef void *(*qol_cfg_shared_fn)(void);
typedef int (*qol_cfg_mode_fn)(void *);

static qol_cfg_shared_fn p_cfg_shared;
static qol_cfg_mode_fn p_cfg_auto_mode;
static int g_btalk_cfg_resolved;

static void qol_resolve_btalk_cfg_syms(void) {
  if (g_btalk_cfg_resolved) return;
  g_btalk_cfg_resolved = 1;
  p_cfg_shared = (qol_cfg_shared_fn)exvkr_sym("_ZN14UserConfigInfo6sharedEv");
  p_cfg_auto_mode = (qol_cfg_mode_fn)exvkr_sym("_ZN14UserConfigInfo18getMessageAutoModeEv");
}

int exvkr_h_qol_btalk_cursor(exvkr_ctx *c) {
  uintptr_t scene = (uintptr_t)c->x[0];
  int visible = (int)(c->x[1] & 1u);
  if (visible) {
    if (!g_btalk_waiting || g_btalk_scene != scene) {
      g_btalk_waiting = 1;
      g_btalk_scene = scene;
      g_btalk_t0 = qol_now_ns();
    }
  } else {
    g_btalk_waiting = 0;
  }
  return 0;
}

int exvkr_qol_btalk_active(void) {
  int64_t now = qol_now_ns();
  if (g_btalk_script_last_ns && (now - g_btalk_script_last_ns) < QOL_BTALK_STALE_NS) return 1;
  if (g_btalk_waiting) {
    if ((now - g_btalk_t0) >= QOL_BTALK_STALE_NS) return 0;
    return 1;
  }
  return 0;
}

int exvkr_h_qol_btalk_loop(exvkr_ctx *c) {
  static int g_btalk_last_auto = 0;
  char *scene = (char *)(uintptr_t)c->x[0];
  if (!scene) return 0;
  char *script = *(char **)(scene + EXVKR_SCENE_OFF(0x698));
  int64_t now = qol_now_ns();
  if (script) {
    g_btalk_script_last_ns = now;
  } else {
    g_btalk_waiting = 0;
    g_btalk_last_auto = 0;
    return 0;
  }
  if (!g_btalk_waiting || (uintptr_t)scene != g_btalk_scene) {
    g_btalk_last_auto = 0;
    return 0;
  }

  qol_resolve_btalk_cfg_syms();
  void *cfg = p_cfg_shared ? p_cfg_shared() : NULL;
  int auto_on = (cfg && p_cfg_auto_mode) ? (p_cfg_auto_mode(cfg) != 0) : 0;
  if (auto_on && !g_btalk_last_auto) {
    g_btalk_t0 = qol_now_ns();
  }
  g_btalk_last_auto = auto_on;
  if (!auto_on) return 0;

  if (now - g_btalk_t0 >= QOL_BTALK_AUTO_WAIT_NS) {
    *(uint8_t *)(script + 0x34) = 1;
    g_btalk_waiting = 0;
    g_btalk_last_auto = 0;
    EXVKR_LOG("QOL_BTALK auto-advance");
  }
  return 0;
}

int exvkr_h_qol_mission_loop_limit(exvkr_ctx *c) {
  c->x[0] = QOL_MISSION_LOOP_LIMIT;
  return 1;
}

int exvkr_h_qol_mission_loop_limit_raid(exvkr_ctx *c) {
  c->x[0] = QOL_MISSION_LOOP_LIMIT;
  return 1;
}

int exvkr_h_qol_item_mst_read_param(exvkr_ctx *c) {
  const char *key = (const char *)(uintptr_t)c->x[3];
  if (!key) return 0;
  char k0 = key[0];
  if (k0 != '9' && k0 != 'b' && k0 != 't') return 0;
  const char *val = (const char *)(uintptr_t)c->x[4];
  if (!val) return 0;

  if (k0 == '9' && strcmp(key, "9J6uRe8f") == 0 && strcmp(val, "999") == 0) {
    c->x[4] = (uint64_t)(uintptr_t)"9999";
    return 0;
  }

  if (k0 == 'b' && strcmp(key, "bz6RS3pI") == 0 && strcmp(val, "0") == 0) {
    int32_t col = (int32_t)(c->x[2] & 0xffffffffu);
    const char *self = (const char *)(uintptr_t)c->x[0];
    if (col > 0 && self) {
      const char *item = *(const char *const *)(self + 0x28);
      if (item) {
        int32_t item_id = *(const int32_t *)(item + 0x24);
        if (item_id >= QOL_ESPER_ORE_ID_MIN && item_id <= QOL_ESPER_ORE_ID_MAX) {
          c->x[4] = (uint64_t)(uintptr_t)"400";
        }
      }
    }
  }

  if (k0 == 't' && strcmp(key, "tL6G9egd") == 0) {
    int32_t col = (int32_t)(c->x[2] & 0xffffffffu);
    const char *self = (const char *)(uintptr_t)c->x[0];
    if (col > 0 && self) {
      int32_t item_id = atoi(val);
      if (item_id >= QOL_ESPER_ORE_ID_MIN && item_id <= QOL_ESPER_ORE_ID_MAX) {
        char *item = *(char **)(self + 0x28);
        if (item && *(int32_t *)(item + 0x50) == 0) {
          *(int32_t *)(item + 0x50) = QOL_ESPER_ORE_SELL_GIL;
          static int logged;
          if (!logged) {
            logged = 1;
            EXVKR_LOG("QOL_ESPER_ORE patched sellGil=%d for item_id=%d (col=%d)",
                      QOL_ESPER_ORE_SELL_GIL, item_id, col);
          }
        }
      }
    }
  }
  return 0;
}

int exvkr_h_qol_bag_limit_frame(exvkr_ctx *c) {
  int32_t kind = (int32_t)(c->x[0] & 0xffffffffu);
  if (kind == 27) { /* VisionCard: 1,500 per page x 4 native pages */
    c->x[0] = QOL_VC_FRAME_LIMIT;
    return 1;
  }
  if (kind == 10 || kind == 20 || kind == 21 || kind == 22) {
    c->x[0] = QOL_BAG_SLOT_LIMIT;
    return 1;
  }
  return 0;
}

/* Android-only sites (VisionCardUtils dynsym 0x14792a0 / 0x14792e8);
   iOS is skip_ios - the shared GameUtils kind 27 branch above applies there. */
int exvkr_h_qol_vc_max_frame(exvkr_ctx *c) {
  c->x[0] = QOL_VC_FRAME_LIMIT;
  return 1;
}

int exvkr_h_qol_vc_limit_frame(exvkr_ctx *c) {
  c->x[0] = QOL_VC_FRAME_LIMIT;
  return 1;
}

int exvkr_h_qol_shop_buy_max(exvkr_ctx *c) {
  static const int32_t ids[] = {
    905000102, 905000103, 905000104,
    903001101, 903001102, 903001201, 903001202, 903001301, 903001302,
    903001401, 903001402, 903001501, 903001502, 903001601, 903001602,
  };
  int32_t kind = (int32_t)(c->x[1] & 0xffffffffu);
  int32_t item_id = (int32_t)(c->x[2] & 0xffffffffu);
  exvkr_call_orig(c, qol_shop_buy_max);
  if (kind != 10) return 1;
  for (size_t i = 0; i < sizeof(ids) / sizeof(ids[0]); i++) {
    if (ids[i] != item_id) continue;
    int32_t got = (int32_t)(c->x[0] & 0xffffffffu);
    if (got < QOL_SHOP_BUY_MAX) c->x[0] = (uint32_t)QOL_SHOP_BUY_MAX;
    break;
  }
  return 1;
}

typedef struct {
  float x;
  float y;
} qol_vec2;

typedef void *(*qol_shared_fn)(void);
typedef void *(*qol_gl_get_layer_fn)(void *, int32_t);
typedef void (*qol_scrl_set_pos_fn)(void *, const qol_vec2 *);
typedef void (*qol_node_void_fn)(void *);
typedef int32_t (*qol_bdl_count_fn)(void *, uint8_t);
typedef void *(*qol_bdl_get_fn)(void *, int32_t);
typedef void (*qol_node_set_anchor_fn)(void *, const qol_vec2 *);
typedef void (*qol_node_set_scale_fn)(void *, float);
typedef void (*qol_bd_set_change_alpha_fn)(void *, uint8_t);

static qol_shared_fn p_gl_shared;
static qol_gl_get_layer_fn p_gl_get_layer;
static qol_scrl_set_pos_fn p_scrl_set_pos;
static qol_node_void_fn p_node_stop_all;
static qol_shared_fn p_bdl_shared;
static qol_bdl_count_fn p_bdl_get_count;
static qol_bdl_get_fn p_bdl_get_data;
static qol_node_void_fn p_bdl_update_offset;
static qol_node_void_fn p_edge_pause;
static int g_bs_syms_resolved;

static void qol_resolve_bs_syms(void) {
  if (g_bs_syms_resolved) return;
  g_bs_syms_resolved = 1;
  p_gl_shared = (qol_shared_fn)exvkr_sym("_ZN9GameLayer6sharedEv");
  p_gl_get_layer = (qol_gl_get_layer_fn)exvkr_sym("_ZN9GameLayer8getLayerEi");
  p_scrl_set_pos = (qol_scrl_set_pos_fn)exvkr_sym("_ZN9ScrlLayer16setLayerPositionEN7cocos2d4Vec2E");
  p_node_stop_all = (qol_node_void_fn)exvkr_sym("_ZN7cocos2d4Node14stopAllActionsEv");
  p_bdl_shared = (qol_shared_fn)exvkr_sym("_ZN16BishamonDataList6sharedEv");
  p_bdl_get_count = (qol_bdl_count_fn)exvkr_sym("_ZN16BishamonDataList8getCountEb");
  p_bdl_get_data = (qol_bdl_get_fn)exvkr_sym("_ZN16BishamonDataList15getBishamonDataEi");
  p_bdl_update_offset = (qol_node_void_fn)exvkr_sym("_ZN16BishamonDataList15updateOffsetPosEv");
  p_edge_pause = (qol_node_void_fn)exvkr_sym("_ZN9EdgeAnime10pauseAnimeEv");
}

static int qol_bs_cutin_skip(void *scene, const char *via) {
  if (!scene) return 0;
  int32_t *state_p = (int32_t *)((char *)scene + EXVKR_SCENE_OFF(0x544));
  int32_t state = *state_p;
  if (state < 1 || state > 8) return 0;

  qol_resolve_bs_syms();

  void *dummy = *(void **)((char *)scene + EXVKR_SCENE_OFF(0x5b0));
  if (dummy && p_node_stop_all) {
    p_node_stop_all(dummy);
  }

  if (state >= 2 && state <= 6) {
    int32_t start_layer = *(int32_t *)((char *)scene + EXVKR_SCENE_OFF(0x56c));
    int32_t end_layer = *(int32_t *)((char *)scene + EXVKR_SCENE_OFF(0x570));
    if (p_gl_shared && p_gl_get_layer && start_layer >= 0 && end_layer >= start_layer &&
        (end_layer - start_layer) <= 64) {
      void *gl = p_gl_shared();
      if (gl) {
        const qol_vec2 anchor = {0.5f, 0.5f};
        const qol_vec2 zero = {0.0f, 0.0f};
        for (int32_t i = start_layer; i <= end_layer; i++) {
          void *layer = p_gl_get_layer(gl, i);
          if (!layer) continue;
          void **vt = *(void ***)layer;
          if (vt) {
            qol_node_set_anchor_fn set_anchor = (qol_node_set_anchor_fn)vt[0x148 / sizeof(void *)];
            if (set_anchor) set_anchor(layer, &anchor);
            qol_node_set_scale_fn set_scale = (qol_node_set_scale_fn)vt[0x80 / sizeof(void *)];
            if (set_scale) set_scale(layer, 1.0f);
          }
          if (p_scrl_set_pos) {
            p_scrl_set_pos(layer, &zero);
          }
        }
      }
    }

    if (p_bdl_shared && p_bdl_get_count && p_bdl_get_data) {
      void *bdl = p_bdl_shared();
      if (bdl) {
        int32_t cnt = p_bdl_get_count(bdl, 0);
        for (int32_t i = 0; i < cnt; i++) {
          void *bd = p_bdl_get_data(bdl, i);
          if (!bd) continue;
          void **bd_vt = *(void ***)bd;
          if (bd_vt) {
            qol_bd_set_change_alpha_fn set_ca = (qol_bd_set_change_alpha_fn)bd_vt[0x5a8 / sizeof(void *)];
            if (set_ca) set_ca(bd, 0);
          }
#if defined(__APPLE__)
          void *move_dummy = *(void **)((char *)bd + 0x440u);
#else
          void *move_dummy = *(void **)((char *)bd + 0x4d0u);
#endif
          if (move_dummy) {
            if (p_node_stop_all) p_node_stop_all(move_dummy);
#if defined(__APPLE__)
            char *bmfw = *(char **)((char *)bd + 0x3d0u);
#else
            char *bmfw = *(char **)((char *)bd + 0x460u);
#endif
            if (bmfw) {
              *(float *)(bmfw + 0x38) = 0.0f;
              *(float *)(bmfw + 0x3c) = 0.0f;
              *(float *)(bmfw + 0x40) = 0.0f;
              *(float *)(bmfw + 0x50) = 1.0f;
            }
          }
        }
        if (cnt > 0 && p_bdl_update_offset) {
          p_bdl_update_offset(bdl);
        }
      }
    }
  }

  void *edge = *(void **)((char *)scene + EXVKR_SCENE_OFF(0x558));
  if (edge && p_edge_pause) {
    p_edge_pause(edge);
  }

  *state_p = 9;
  EXVKR_LOG("QOL_BS_CUTIN skip via=%s prev_state=%d scene=0x%llx",
            via, state, (unsigned long long)(uintptr_t)scene);
  return 1;
}

int exvkr_h_qol_bs_cutin_touch_ended(exvkr_ctx *c) {
  if (qol_bs_cutin_skip((void *)(uintptr_t)c->x[0], "touch")) {
    c->x[0] = 1;
    return 1;
  }
  return 0;
}

int exvkr_h_qol_bs_cutin_back_scene(exvkr_ctx *c) {
  qol_bs_cutin_skip((void *)(uintptr_t)c->x[0], "back");
  return 1;
}

typedef void *(*qol_mri_shared_fn)(void);
typedef void (*qol_mri_clear_fn)(void *);

static qol_mri_shared_fn p_mri_shared;
static qol_mri_clear_fn p_mri_clear;
static int g_mri_syms_resolved;

static void qol_resolve_mri_syms(void) {
  if (g_mri_syms_resolved) return;
  g_mri_syms_resolved = 1;
  p_mri_shared = (qol_mri_shared_fn)exvkr_sym("_ZN17MissionResultInfo6sharedEv");
  p_mri_clear = (qol_mri_clear_fn)exvkr_sym("_ZN21MissionResultInfoBase5clearEv");
}

int exvkr_h_qol_mission_start_move_map_init(exvkr_ctx *c) {
  (void)c;
  qol_resolve_mri_syms();
  if (p_mri_shared && p_mri_clear) {
    void *mri = p_mri_shared();
    if (mri) {
      p_mri_clear(mri);
    }
  }
  return 0;
}

typedef void (*qol_unit_void_fn)(void *);
typedef int (*qol_unit_int_fn)(void *);

static qol_unit_void_fn p_bu_clear_multi_action;
static qol_unit_void_fn p_bu_repeat_multi_action;
static qol_unit_int_fn p_bu_get_repeat_multi_action_cnt;
static int g_cont_revive_syms_resolved;

static inline int qol_ptr_bad(uintptr_t p) {
  uintptr_t a = p & 0x00FFFFFFFFFFFFFFull;
  return a < 0x10000u || (a >> 48) != 0;
}

static void qol_resolve_cont_revive_syms(void) {
  if (g_cont_revive_syms_resolved) return;
  g_cont_revive_syms_resolved = 1;
  p_bu_clear_multi_action = (qol_unit_void_fn)exvkr_sym("_ZN10BattleUnit16clearMultiActionEv");
  p_bu_repeat_multi_action = (qol_unit_void_fn)exvkr_sym("_ZN10BattleUnit17repeatMultiActionEv");
  p_bu_get_repeat_multi_action_cnt =
      (qol_unit_int_fn)exvkr_sym("_ZN10BattleUnit23getRepeatMultiActionCntEv");
}

int exvkr_h_qol_player_continue_revive(exvkr_ctx *c) {
  uintptr_t unit_p = (uintptr_t)c->x[0];
  exvkr_call_orig(c, qol_player_continue_revive);
  if (qol_ptr_bad(unit_p)) return 1;
  qol_resolve_cont_revive_syms();
  const uint8_t *u = (const uint8_t *)unit_p;
  int active_ok = !qol_ptr_bad(*(const uintptr_t *)(u + EXVKR_NODE_OFF(0x1060))) &&
                  !qol_ptr_bad(*(const uintptr_t *)(u + EXVKR_NODE_OFF(0x958)));
  int last_ok = !qol_ptr_bad(*(const uintptr_t *)(u + EXVKR_NODE_OFF(0x1068)));
  if (active_ok && last_ok && p_bu_repeat_multi_action && p_bu_get_repeat_multi_action_cnt &&
      p_bu_get_repeat_multi_action_cnt((void *)unit_p) >= 1) {
    p_bu_repeat_multi_action((void *)unit_p);
  } else if (active_ok && p_bu_clear_multi_action) {
    p_bu_clear_multi_action((void *)unit_p);
  }
  return 1;
}

// ---- Post-battle RESULT overlay auto-advance (RmBattleScene / EncountBattleScene) ----
// Verified against JP 11.0.0 libgame.so (Android) and FF EXVIUS (iOS):
//   Both scenes store m_state at EXVKR_SCENE_OFF(0x550) (Android +0x550, iOS +0x4e8),
//   BaseScene::m_isPushing at EXVKR_NODE_OFF(0x379) (Android +0x379, iOS +0x331),
//   BaseScene::m_nextScene at EXVKR_NODE_OFF(0x3a8) (Android +0x3a8, iOS +0x360).
//   - RmBattleScene:      0x4d -> dispBattleRewardInfo() -> 0x4e (infinite wait) -> 0x4f -> exitRmWaveResult()
//   - EncountBattleScene: 0x35 -> dispBattleRewardInfo() -> 0x36 (infinite wait) -> 0x37 -> exitBattleResultReward()
#ifdef EXVKR_STORY_DEBUG
#define QOL_BATTLE_RESULT_WAIT_NS 1200000000LL
#define QOL_BATTLE_RESULT_GAP_NS   500000000LL

typedef struct {
  uintptr_t scene;
  int64_t t0;
  int64_t last_tick;
  int fired;
} qol_result_timer;

static qol_result_timer g_rm_result_timer;
static qol_result_timer g_encount_result_timer;

static int qol_battle_result_tick(void *scene, qol_result_timer *st,
                                  int32_t wait_state, int32_t next_state,
                                  const char *tag) {
  if (!scene) return 0;
  uintptr_t sid = (uintptr_t)scene;
  int32_t *state_p = (int32_t *)((char *)scene + EXVKR_SCENE_OFF(0x550));
  int32_t state = *state_p;

  if (state != wait_state) {
    // Reset if this scene pointer is in normal battle states (handles heap slot reuse across battles).
    if (st->scene == sid && state != next_state) {
      st->t0 = 0;
      st->last_tick = 0;
      st->fired = 0;
    }
    return 0;
  }

  if (st->scene != sid) {
    st->scene = sid;
    st->t0 = 0;
    st->last_tick = 0;
    st->fired = 0;
  }
  if (st->fired) return 0;

  // Guard while MissionResultDamageLogScene push or any scene transition is queued/in-flight.
  uint8_t pushing = *(const uint8_t *)((const char *)scene + EXVKR_NODE_OFF(0x379));
  void *next_scene = *(void *const *)((const char *)scene + EXVKR_NODE_OFF(0x3a8));
  if (pushing || next_scene) {
    st->t0 = 0;
    st->last_tick = 0;
    return 0;
  }

  int64_t now = qol_now_ns();
  if (!st->t0 || (st->last_tick && (now - st->last_tick > QOL_BATTLE_RESULT_GAP_NS))) {
    st->t0 = now;
    st->last_tick = now;
    return 0;
  }
  st->last_tick = now;

  if (now - st->t0 >= QOL_BATTLE_RESULT_WAIT_NS) {
    *state_p = next_state;
    st->fired = 1;
    EXVKR_LOG("QOL_RESULT auto-advance %s state=0x%x->0x%x scene=0x%llx",
              tag, wait_state, next_state, (unsigned long long)sid);
  }
  return 0;
}

#endif  /* EXVKR_STORY_DEBUG */

int exvkr_h_qol_rm_result_update(exvkr_ctx *c) {
#ifdef EXVKR_STORY_DEBUG
  return qol_battle_result_tick((void *)(uintptr_t)c->x[0], &g_rm_result_timer, 0x4e, 0x4f, "rm");
#else
  (void)c;
  return 0;
#endif
}

int exvkr_h_qol_encount_result_update(exvkr_ctx *c) {
#ifdef EXVKR_STORY_DEBUG
  return qol_battle_result_tick((void *)(uintptr_t)c->x[0], &g_encount_result_timer, 0x36, 0x37, "encount");
#else
  (void)c;
  return 0;
#endif
}
