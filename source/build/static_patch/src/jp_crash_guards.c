// Root-cause fixes & guards for client crashes captured by v0.1.18 crash telemetry.
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "exvkr.h"

// ---- 1. MissionResultUnitInfo UAF root-cause fix --------------------------------------------------------
// ~MissionResultUnitInfo() removes this+0x1e0, 0x1e8, 0x1f8 from SS5PlayerList, but forgets this+0x228
// (4th ss::Player* bound to playEndCallback) and passes 0x1e0 instead of 0x1f8 to GameLayer::removeChild.
// Clean up 0x228 / 0x1f8 on destruction AND track live instances so playEndCallback never runs on freed this.
#define MR_LIVE_CAP 32
static uintptr_t g_mr_live[MR_LIVE_CAP];

static void mr_live_add(uintptr_t p) {
  if (!p) return;
  for (int i = 0; i < MR_LIVE_CAP; i++) {
    if (g_mr_live[i] == p) return;
  }
  for (int i = 0; i < MR_LIVE_CAP; i++) {
    if (g_mr_live[i] == 0) {
      g_mr_live[i] = p;
      return;
    }
  }
  g_mr_live[0] = p;
}

static void mr_live_del(uintptr_t p) {
  if (!p) return;
  for (int i = 0; i < MR_LIVE_CAP; i++) {
    if (g_mr_live[i] == p) g_mr_live[i] = 0;
  }
}

static int mr_is_live(uintptr_t p) {
  if (!p) return 0;
  for (int i = 0; i < MR_LIVE_CAP; i++) {
    if (g_mr_live[i] == p) return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_mr_ctor(exvkr_ctx *c) {
  mr_live_add((uintptr_t)c->x[0]);
  return 0;
}

int exvkr_h_crash_guard_mr_dtor(exvkr_ctx *c) {
  typedef void *(*shared_fn_t)(void);
  typedef void (*remove_anime_fn_t)(void *, void *);
  typedef void (*remove_child_fn_t)(void *, int, void *);
  static shared_fn_t s_ss5_shared = NULL;
  static remove_anime_fn_t s_remove_anime = NULL;
  static shared_fn_t s_gl_shared = NULL;
  static remove_child_fn_t s_remove_child = NULL;
  static int s_resolved = 0;
  if (!s_resolved) {
    s_ss5_shared = (shared_fn_t)exvkr_sym("_ZN13SS5PlayerList6sharedEv");
    s_remove_anime = (remove_anime_fn_t)exvkr_sym("_ZN13SS5PlayerList11removeAnimeEPN2ss6PlayerE");
    s_gl_shared = (shared_fn_t)exvkr_sym("_ZN9GameLayer6sharedEv");
    s_remove_child = (remove_child_fn_t)exvkr_sym("_ZN9GameLayer11removeChildEiPN7cocos2d4NodeE");
    s_resolved = 1;
  }
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self) return 0;
  mr_live_del((uintptr_t)self);

  int32_t layer_id = *(const int32_t *)(self + 0x1d8);
  void *p228 = *(void *const *)(self + 0x228);
  if (p228) {
    if (s_ss5_shared && s_remove_anime) {
      void *ss5 = s_ss5_shared();
      if (ss5) s_remove_anime(ss5, p228);
    }
    if (s_gl_shared && s_remove_child) {
      void *gl = s_gl_shared();
      if (gl) s_remove_child(gl, layer_id, p228);
    }
    *(void **)(self + 0x228) = NULL;
  }
  void *p1f8 = *(void *const *)(self + 0x1f8);
  if (p1f8 && s_gl_shared && s_remove_child) {
    void *gl = s_gl_shared();
    if (gl) s_remove_child(gl, layer_id, p1f8);
  }
  return 0;
}

int exvkr_h_crash_guard_mission_result_play_end(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self || !mr_is_live((uintptr_t)self)) {
    EXVKR_LOG("CRASH_GUARD mission_result_play_end skipped dead this=%p", self);
    return 1;
  }
  int32_t state = *(const int32_t *)(self + 0x1cc);
  uintptr_t p1 = *(const uintptr_t *)(self + 0x228);
  uintptr_t p2 = *(const uintptr_t *)(self + 0x1f8);
  uintptr_t arg1 = (uintptr_t)c->x[1];
  if (state != 7 && p1 != arg1 && p2 != arg1) {
    if (!*(void *const *)(self + 0x48) || !*(void *const *)(self + 0x40)) {
      EXVKR_LOG("CRASH_GUARD mission_result_play_end skipped NULL bar");
      return 1;
    }
  }
  return 0;
}

// ---- 2. MapDrawManager::loadAppendData NULL layer guard -------------------------------------------------
int exvkr_h_crash_guard_map_load_append(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self || !c->x[1] || !*(void *const *)(self + 0x2540)) {
    EXVKR_LOG("CRASH_GUARD map_load_append skipped NULL layer");
    return 1;
  }
  return 0;
}

// ---- 3. Arena party deck NULL defense-in-depth (primary fix in jp_arena.py) -----------------------------
int exvkr_h_crash_guard_party_get_order(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self || !*(void *const *)(self + 0x28)) {
    EXVKR_LOG("CRASH_GUARD party_get_order returned NULL for NULL list");
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_party_scrl_add(exvkr_ctx *c) {
  typedef void *(*shared_fn_t)(void);
  typedef void *(*get_obj_fn_t)(void *, int);
  static shared_fn_t s_shared = NULL;
  static get_obj_fn_t s_get_obj = NULL;
  static int s_resolved = 0;
  if (!s_resolved) {
    s_shared = (shared_fn_t)exvkr_sym("_ZN17UserPartyDeckList6sharedEv");
    s_get_obj = (get_obj_fn_t)exvkr_sym("_ZN17UserPartyDeckList9getObjectEi");
    s_resolved = 1;
  }
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self) return 1;
  if (s_shared && s_get_obj) {
    void *decks = s_shared();
    int32_t deck_idx = *(const int32_t *)(self + 0x348);
    if (!decks || !s_get_obj(decks, deck_idx)) {
      EXVKR_LOG("CRASH_GUARD party_scrl_add skipped NULL deck idx=%d", (int)deck_idx);
      return 1;
    }
  }
  return 0;
}

// ---- 4. VcSceneTransitionManager::generateUnitDetailScene UAF root-cause fix ----------------------------
// VisionCardMix updates UserUnitInfoList and frees the old UnitInfoBase* cached in BackToUnitDetailSceneInfo+0x0.
// Save its user_unit_id (UnitInfoBase+0x28 std::string) on setBackToUnitDetailSceneInfo, then re-resolve a fresh
// UnitInfoBase* from UserUnitInfoList::shared()->getObjectWithUserUnitID before generateUnitDetailScene runs.
static char g_vc_back_uid[64];

int exvkr_h_crash_guard_vc_set_back_info(exvkr_ctx *c) {
  g_vc_back_uid[0] = '\0';
  uint8_t *info = (uint8_t *)(uintptr_t)c->x[1];
  if ((uintptr_t)info < 0x10000u) return 0;
  const uint8_t *unit = *(const uint8_t *const *)info;
  if ((uintptr_t)unit < 0x10000u) return 0;
  size_t len = 0;
  const char *uid = exvkr_str_data(unit + 0x28, &len);
  if (uid && len > 0 && len < sizeof(g_vc_back_uid)) {
    memcpy(g_vc_back_uid, uid, len);
    g_vc_back_uid[len] = '\0';
  }
  return 0;
}

int exvkr_h_crash_guard_vc_gen_unit_detail(exvkr_ctx *c) {
  typedef void *(*shared_fn_t)(void);
  typedef void *(*get_by_uid_fn_t)(void *, const void *);
  static shared_fn_t s_uul_shared = NULL;
  static get_by_uid_fn_t s_get_by_uid = NULL;
  static int s_resolved = 0;
  if (!s_resolved) {
    s_uul_shared = (shared_fn_t)exvkr_sym("_ZN16UserUnitInfoList6sharedEv");
    s_get_by_uid = (get_by_uid_fn_t)exvkr_sym(
        "_ZN16UserUnitInfoList23getObjectWithUserUnitIDERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
    s_resolved = 1;
  }
  if (!g_vc_back_uid[0] || !s_uul_shared || !s_get_by_uid) return 0;
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if ((uintptr_t)self < 0x10000u) return 0;
  uint8_t *info = *(uint8_t *const *)(self + 0x28);
  if ((uintptr_t)info < 0x10000u) return 0;
  void *uul = s_uul_shared();
  if (!uul) return 0;

  uint8_t tmp_str[24];
  exvkr_str_init(tmp_str, g_vc_back_uid);
  void *fresh = s_get_by_uid(uul, tmp_str);
  exvkr_str_destroy(tmp_str);
  if (fresh) {
    void *old_p = *(void **)info;
    if (old_p != fresh) {
      EXVKR_LOG("CRASH_GUARD vc_gen_unit_detail refreshed stale unit %p -> %p uid=%s", old_p, fresh, g_vc_back_uid);
      *(void **)info = fresh;
    }
  }
  return 0;
}
