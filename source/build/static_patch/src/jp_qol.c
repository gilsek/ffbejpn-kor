// QoL hooks:
//   1. Login Bonus scenes auto-dismiss after ~0.65s (TotalLoginBonusScene uses stage state machine).
//   2. Battle dialogue respects UserConfigInfo Auto setting (manual wait when OFF, 3.0s Auto;
//      battle speed pauses cleanly during dialogue and auto-releases when script ends).
//   3. LibraryUnitBraveShiftCutinScene instant skip on tap / Android Back (restores zoomed GameLayer + BishamonData).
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
#define QOL_BTALK_AUTO_WAIT_NS 3000000000LL
#define QOL_BTALK_STALE_NS      200000000LL
#define QOL_MISSION_LOOP_LIMIT       99
#define QOL_ESPER_ORE_ID_MIN   106210200
#define QOL_ESPER_ORE_ID_MAX   106211000
#define QOL_ESPER_ORE_SELL_GIL       400
#define QOL_BAG_SLOT_LIMIT         8000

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
    // loopBattleScript runs every frame while a battle script is active; if it stopped for >= 200ms
    // (e.g. script exited or battle aborted without setTalkWindowCursorVisible(false)), report inactive
    // without clearing g_btalk_waiting so a >=200ms frame hitch won't break Auto advance (cleanup is
    // handled by script == NULL and setTalkWindowCursorVisible(false)).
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
  // Auto OFF by default; do not force advance from getMessageSkipMode() (its default is 1).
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
  const char *val = (const char *)(uintptr_t)c->x[4];
  if (!key || !val) return 0;

  if (strcmp(key, "9J6uRe8f") == 0 && strcmp(val, "999") == 0) {
    c->x[4] = (uint64_t)(uintptr_t)"9999";
    return 0;
  }

  if (strcmp(key, "bz6RS3pI") == 0 && strcmp(val, "0") == 0) {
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

  // picojson iterates keys via std::map (alphabetical order), so "bz6RS3pI" often runs before
  // "tL6G9egd" when item+0x24 is still 0; also patch item+0x50 when "tL6G9egd" arrives.
  if (strcmp(key, "tL6G9egd") == 0) {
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
  if (kind == 10 || kind == 20 || kind == 21 || kind == 22) {
    c->x[0] = QOL_BAG_SLOT_LIMIT;
    return 1;
  }
  return 0;
}

// ---- LibraryUnitBraveShiftCutinScene instant skip (touchEnded / backScene) ----
// Verified against JP 11.0.0 libgame.so (0x01b6a5a4..0x01b6bc60):
//   +0x544 m_state: 1=initZoomIn, 2=loopZoomIn, 5=initZoomOut, 6=loopZoomOut,
//                   7=initReleaseShift, 8=loopReleaseShift, 9=popScene(false, true)
//   +0x558 m_edgeAnime (EdgeAnime*), +0x56c m_startLayer, +0x570 m_endLayer,
//   +0x5b0 m_zoomDummyNode (GameSprite* / cocos2d::Node*).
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
  // ScrlLayer::setLayerPosition(cocos2d::Vec2) passes non-trivial Vec2 indirectly via pointer in x1.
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

  // Stop zoom dummy actions if initZoomIn created it (+0x5b0).
  void *dummy = *(void **)((char *)scene + EXVKR_SCENE_OFF(0x5b0));
  if (dummy && p_node_stop_all) {
    p_node_stop_all(dummy);
  }

  // Forward Brave Shift states 2..6 (after initZoomIn) modified GameLayer layers and BishamonData.
  // (state 1 is before initZoomIn; states 7..8 are initReleaseShift/loopReleaseShift with no layer zoom.)
  // 1) Replicate original loopZoomOut completion cleanup (0x01b6b174..0x01b6b228):
  //    restore GameLayer anchor/scale/pos (0x01b6b174..0x01b6b1e0) and BishamonData::setIsChangeAlpha(0)
  //    (0x01b6b1e4..0x01b6b224), followed by EdgeAnime::pauseAnime() at 0x01b6b228 below.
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
          // 2) Additional manual reset for mid-action skip, based on BishamonData::updateOffsetPos
          //    Android (0x015c9bb8): move_dummy +0x4d0, bmfw +0x460 (offset +0x38..+0x40 & alpha +0x50).
          //    iOS     (0x1000ce2ac): move_dummy +0x440, bmfw +0x3d0 (-0x90 shift vs Android; bmfw fields identical).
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
              // Immediately overwritten by p_bdl_update_offset(bdl) below, which recomputes final offset (posX/-posY) and alpha.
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

  // Match original loopZoomOut (0x01b6b228) / loopReleaseShift (0x01b6b324) cleanup:
  // only call EdgeAnime::pauseAnime(); do not call stopEdgeActions (removes child + nulls +0x378).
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

// ---- MissionRepeat quadratic reward-inflation fix (v0.2.1-hotfix3, #118166) ----
// During MissionRepeat, MissionEndScene skips ResultSummaryScene (which normally calls
// ResultBaseScene::clearMissionInfo() -> MissionResultInfoBase::clear()) and jumps via
// MissionRepeatEndScene::changeNextScene() -> MissionStartScene -> moveMapInit().
// moveMapInit() clears MissionChallengeLog / MissionResumeInfo / Archieve*ResultInfo,
// but omits MissionResultInfo::shared()->clear(), causing each repeat run's battle to
// append on top of the previous run's MissionResultInfo (1x, 2x, 3x... = N(N+1)/2).
// MissionResultResponse::readParam() already accumulates each run into MissionRepeatResultInfo
// via addResult(), so clearing MissionResultInfo at moveMapInit() entry resets per-run
// state cleanly without affecting MissionRepeatResultInfo.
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

// Reset stale multi-action state after PlayerUnit::continueRevive().
// BattleUnit::initParam() (called inside PlayerUnit::revive -> BattleUnit::revive) already clears
// m_multiActionList (+0x1060), m_multiActionTargetList (+0x958), and SkillContinueParams (+0x550..0x558),
// but leaves m_lastMultiActionList (+0x1068 Android / +0x1020 iOS) intact. Clear m_lastMultiActionList via
// BattleUnit::clearLastMultiAction() and defensively re-clear BattleUnit::clearMultiAction() with
// TBI-safe pointer guards (neither clear* nor __Array::removeAllObjects checks NULL).
typedef void (*qol_unit_void_fn)(void *);

static qol_unit_void_fn p_bu_clear_multi_action;
static qol_unit_void_fn p_bu_clear_last_multi_action;
static int g_cont_revive_syms_resolved;

static inline int qol_ptr_bad(uintptr_t p) {
  uintptr_t a = p & 0x00FFFFFFFFFFFFFFull;
  return a < 0x10000u || (a >> 48) != 0;
}

static void qol_resolve_cont_revive_syms(void) {
  if (g_cont_revive_syms_resolved) return;
  g_cont_revive_syms_resolved = 1;
  p_bu_clear_multi_action = (qol_unit_void_fn)exvkr_sym("_ZN10BattleUnit16clearMultiActionEv");
  p_bu_clear_last_multi_action = (qol_unit_void_fn)exvkr_sym("_ZN10BattleUnit20clearLastMultiActionEv");
}

int exvkr_h_qol_player_continue_revive(exvkr_ctx *c) {
  uintptr_t unit_p = (uintptr_t)c->x[0];
  exvkr_call_orig(c, qol_player_continue_revive);
  if (qol_ptr_bad(unit_p)) return 1;
  qol_resolve_cont_revive_syms();
  const uint8_t *u = (const uint8_t *)unit_p;
  if (p_bu_clear_multi_action &&
      !qol_ptr_bad(*(const uintptr_t *)(u + EXVKR_NODE_OFF(0x1060))) &&
      !qol_ptr_bad(*(const uintptr_t *)(u + EXVKR_NODE_OFF(0x958)))) {
    p_bu_clear_multi_action((void *)unit_p);
  }
  if (p_bu_clear_last_multi_action &&
      !qol_ptr_bad(*(const uintptr_t *)(u + EXVKR_NODE_OFF(0x1068)))) {
    p_bu_clear_last_multi_action((void *)unit_p);
  }
  return 1;
}
