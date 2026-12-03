// Root-cause fixes & guards for client crashes captured by v0.1.18 crash telemetry.
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#include "exvkr.h"
#include "exvkr_sites.h"

// ---- 1. MissionResultUnitInfo UAF guard -----------------------------------------------------------------
// ~MissionResultUnitInfo() removes this+0x1e0, 0x1e8, 0x1f8 from SS5PlayerList, but forgets this+0x228
// (4th ss::Player* bound to playEndCallback). Track live instances via ctor/dtor hooks so playEndCallback
// never dereferences a freed `this` (android offsets verified in libgame.so; no-op on iOS until matched).
#if defined(__APPLE__)
int exvkr_h_crash_guard_mr_ctor(exvkr_ctx *c) { (void)c; return 0; }
int exvkr_h_crash_guard_mr_dtor(exvkr_ctx *c) { (void)c; return 0; }
int exvkr_h_crash_guard_mission_result_play_end(exvkr_ctx *c) { (void)c; return 0; }
int exvkr_h_crash_guard_map_load_append(exvkr_ctx *c) { (void)c; return 0; }
int exvkr_h_crash_guard_party_get_order(exvkr_ctx *c) { (void)c; return 0; }
int exvkr_h_crash_guard_party_scrl_add(exvkr_ctx *c) { (void)c; return 0; }
int exvkr_h_crash_guard_vc_set_back_info(exvkr_ctx *c) { (void)c; return 0; }
int exvkr_h_crash_guard_vc_clear_infos(exvkr_ctx *c) { (void)c; return 0; }
int exvkr_h_crash_guard_vc_gen_unit_detail(exvkr_ctx *c) { (void)c; return 0; }
#else
#define MR_LIVE_CAP 64
static uintptr_t g_mr_live[MR_LIVE_CAP];
static int g_mr_evict = 0;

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
  g_mr_live[g_mr_evict] = p;
  g_mr_evict = (g_mr_evict + 1) % MR_LIVE_CAP;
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
  // Never call GameLayer::removeChild here: during ResultUnitExpScene::~ResultUnitExpScene()
  // layer_id (this+0x1d8) may be invalid or GameLayer already cleared. Removing `this` from
  // g_mr_live is side-effect-free and prevents playEndCallback from ever touching a freed object.
  mr_live_del((uintptr_t)c->x[0]);
  return 0;
}

int exvkr_h_crash_guard_mission_result_play_end(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self || !mr_is_live((uintptr_t)self)) {
    EXVKR_LOG("CRASH_GUARD mission_result_play_end skipped dead this=%p", self);
    c->x[0] = 0;
    return 1;
  }
  int32_t state = *(const int32_t *)(self + 0x1cc);
  uintptr_t p1 = *(const uintptr_t *)(self + 0x228);
  uintptr_t p2 = *(const uintptr_t *)(self + 0x1f8);
  uintptr_t arg1 = (uintptr_t)c->x[1];
  if (state != 7 && p1 != arg1 && p2 != arg1) {
    if (!*(void *const *)(self + 0x48) || !*(void *const *)(self + 0x40)) {
      EXVKR_LOG("CRASH_GUARD mission_result_play_end skipped NULL bar");
      c->x[0] = 0;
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
    c->x[0] = 0;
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
    if (!s_shared || !s_get_obj) {
      EXVKR_LOG("CRASH_GUARD party_scrl_add symbol resolve failed");
    }
  }
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (!self) {
    c->x[0] = 0;
    return 1;
  }
  if (s_shared && s_get_obj) {
    void *decks = s_shared();
    int32_t deck_idx = *(const int32_t *)(self + 0x348);
    if (!decks || !s_get_obj(decks, deck_idx)) {
      EXVKR_LOG("CRASH_GUARD party_scrl_add skipped NULL deck idx=%d", (int)deck_idx);
      c->x[0] = 0;
      return 1;
    }
  }
  return 0;
}

// ---- 4. VcSceneTransitionManager::generateUnitDetailScene UAF root-cause fix ----------------------------
// Verified in libgame.so disassembly:
//   setBackToUnitDetailSceneInfo(this, info): stores info at [this+0x28]; caller populates *(info+0x0) first.
//   generateUnitDetailScene(this): loads info=[this+0x28], unit=*(info+0x0), passes unit to setUnitInfo.
//   clearInfos(this): frees [this+0x28] and sets [this+0x28]=NULL.
// VisionCardMix updates UserUnitInfoList and frees the old UnitInfoBase*. Save its user_unit_id + info ptr
// on setBackToUnitDetailSceneInfo, clear on clearInfos, and re-resolve fresh UnitInfoBase* before use.
static char g_vc_back_uid[64];
static void *g_vc_back_info = NULL;

int exvkr_h_crash_guard_vc_set_back_info(exvkr_ctx *c) {
  g_vc_back_uid[0] = '\0';
  g_vc_back_info = NULL;
  uint8_t *info = (uint8_t *)(uintptr_t)c->x[1];
  if ((uintptr_t)info < 0x10000u) return 0;
  const uint8_t *unit = *(const uint8_t *const *)info;
  if ((uintptr_t)unit < 0x10000u) return 0;
  size_t len = 0;
  const char *uid = exvkr_str_data(unit + 0x28, &len);
  if (uid && len > 0 && len < sizeof(g_vc_back_uid)) {
    memcpy(g_vc_back_uid, uid, len);
    g_vc_back_uid[len] = '\0';
    g_vc_back_info = info;
  }
  return 0;
}

int exvkr_h_crash_guard_vc_clear_infos(exvkr_ctx *c) {
  (void)c;
  g_vc_back_uid[0] = '\0';
  g_vc_back_info = NULL;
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
    if (!s_uul_shared || !s_get_by_uid) {
      EXVKR_LOG("CRASH_GUARD vc_gen_unit_detail symbol resolve failed");
    }
  }
  if (!g_vc_back_uid[0] || !g_vc_back_info || !s_uul_shared || !s_get_by_uid) return 0;
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if ((uintptr_t)self < 0x10000u) return 0;
  uint8_t *info = *(uint8_t *const *)(self + 0x28);
  if ((uintptr_t)info < 0x10000u || info != (uint8_t *)g_vc_back_info) return 0;
  void *uul = s_uul_shared();
  if (!uul) return 0;

  _Alignas(8) uint8_t tmp_str[24];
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
#endif

// ---- 5. VisionCardGrowMst::getGrowthRate(maxlv, grow_type, lv) OOB guard (Android + iOS) ----------------
// ShopExchangeItemListScene::pushItemDetailScene passes GachaSelectProductMst::targetLv (+0xe8), which can
// be 0 (or exceed maxlv) for 3-field shop tuples or via GachaSelectProductMstList::getObjectWithExchangeID's
// native bug (returns the last element on miss). getGrowthRate indexes arr[lv - 1] with no bounds check.
int exvkr_h_crash_guard_vc_growth_rate(exvkr_ctx *c) {
  int32_t maxlv = (int32_t)(uint32_t)c->x[1];
  int32_t lv = (int32_t)(uint32_t)c->x[3];
  int32_t orig_lv = lv;
  if (lv < 1) lv = 1;
  if (maxlv >= 1 && lv > maxlv) lv = maxlv;
  if (lv != orig_lv) {
    EXVKR_LOG("CRASH_GUARD vc_growth_rate clamped lv=%d -> %d (maxlv=%d grow=%d)",
              (int)orig_lv, (int)lv, (int)maxlv, (int)(int32_t)(uint32_t)c->x[2]);
    c->x[3] = (uint64_t)(uint32_t)lv;
  }
  return 0;
}

// ---- 6. BattleCharacter LimitBurstLvMst NULL deref guard (Android + iOS) --------------------------------
// BattleCharacter::setLimitBurstID(lb_id, lb_lv) leaves LimitBurstLvMst* NULL when LimitBurstLvMstList::
// getObject(lb_id, lb_lv) misses (e.g. lb_lv == 0 or lb_lv > max_lv for that LB id). Subsequent
// BattleCharacter::reserveLimitBurstAction(lb_id, flag) dereferences LimitBurstLvMst* + 0x28 unguarded
// (captured on iOS v0.1.18-hotfix4 at game+0x8fee9c).
#if defined(__APPLE__)
#define BC_LB_MST_OFF    0x1110u
#define BC_LB_LV_MST_OFF 0x1118u
#else
#define BC_LB_MST_OFF    0x1158u
#define BC_LB_LV_MST_OFF 0x1160u
#endif

int exvkr_h_crash_guard_bc_set_lb_id(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if ((uintptr_t)self < 0x10000u) {
    c->x[0] = 0;
    return 1;
  }
  int32_t lb_id = (int32_t)(uint32_t)c->x[1];
  int32_t lb_lv = (int32_t)(uint32_t)c->x[2];
  if (lb_id != 0 && lb_lv < 1) {
    EXVKR_LOG("CRASH_GUARD bc_set_lb_id clamped lb_lv=%d -> 1 (lb_id=%d)", (int)lb_lv, (int)lb_id);
    lb_lv = 1;
    c->x[2] = 1;
  }
  exvkr_call_orig(c, crash_guard_bc_set_lb_id);
  // If original call used lb_lv > 1 and LimitBurstLvMst lookup missed (e.g. lb_lv > max_lv for
  // that LB id), retry once with lb_lv = 1. (If lb_lv was already 1, repeating the same lookup
  // cannot succeed; bc_reserve_lb below skips cleanly if lb_lv_mst remains NULL.)
  if (lb_id != 0 && lb_lv != 1) {
    void *lb_mst = *(void *const *)(self + BC_LB_MST_OFF);
    void *lb_lv_mst = *(void *const *)(self + BC_LB_LV_MST_OFF);
    if (lb_mst && !lb_lv_mst) {
      EXVKR_LOG("CRASH_GUARD bc_set_lb_id fallback lb_id=%d lb_lv=%d -> 1", (int)lb_id, (int)lb_lv);
      c->x[0] = (uintptr_t)self;
      c->x[1] = (uint64_t)(uint32_t)lb_id;
      c->x[2] = 1;
      exvkr_call_orig(c, crash_guard_bc_set_lb_id);
    }
  }
  c->x[0] = 0;
  return 1;
}

int exvkr_h_crash_guard_bc_reserve_lb(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if ((uintptr_t)self < 0x10000u) {
    c->x[0] = 0;
    return 1;
  }
  void *lb_mst = *(void *const *)(self + BC_LB_MST_OFF);
  void *lb_lv_mst = *(void *const *)(self + BC_LB_LV_MST_OFF);
  if (!lb_mst || !lb_lv_mst) {
    int32_t lb_id = (int32_t)(uint32_t)c->x[1];
#if defined(EXVKR_ORIG_crash_guard_bc_set_lb_id)
    if (lb_id != 0 && EXVKR_ORIG_crash_guard_bc_set_lb_id != 0) {
      ((void (*)(void *, int, int))exvkr_orig_fn(crash_guard_bc_set_lb_id))(self, lb_id, 1);
      lb_mst = *(void *const *)(self + BC_LB_MST_OFF);
      lb_lv_mst = *(void *const *)(self + BC_LB_LV_MST_OFF);
    }
#endif
    if (!lb_mst || !lb_lv_mst) {
      EXVKR_LOG("CRASH_GUARD bc_reserve_lb skipped NULL lb_mst=%p lb_lv_mst=%p lb_id=%d",
                lb_mst, lb_lv_mst, (int)lb_id);
      c->x[0] = 0;
      return 1;
    }
    EXVKR_LOG("CRASH_GUARD bc_reserve_lb recovered lb_id=%d via lv=1", (int)lb_id);
  }
  return 0;
}

// ---- 7. MonsterParty::entryMonsterGroup(int, bool) NULL group guard (Android + iOS) ---------------------
// MonsterParty::entryMonsterGroup looks up BattleGroupMstList::shared()->objectForKey(groupId), logs on
// miss, then falls through and dereferences [x20, #0x30] without returning (captured on Android v0.1.18-hf4
// at game+0x13e6134). Skip cleanly when the group ID is missing from BattleGroupMstList.
int exvkr_h_crash_guard_monster_entry_group(exvkr_ctx *c) {
  if ((uintptr_t)c->x[0] < 0x10000u) {
    c->x[0] = 0;
    return 1;
  }
  int32_t group_id = (int32_t)(uint32_t)c->x[1];
  static void *(*fn_shared)(void);
  static void *(*fn_obj_for_key)(void *, long);
  static int resolved;
  if (!__atomic_load_n(&resolved, __ATOMIC_ACQUIRE)) {
    void *s1 = exvkr_sym("_ZN18BattleGroupMstList6sharedEv");
    void *s2 = exvkr_sym("_ZN7cocos2d12__Dictionary12objectForKeyEl");
    __atomic_store_n(&fn_shared, (void *(*)(void))s1, __ATOMIC_RELAXED);
    __atomic_store_n(&fn_obj_for_key, (void *(*)(void *, long))s2, __ATOMIC_RELAXED);
    __atomic_store_n(&resolved, 1, __ATOMIC_RELEASE);
  }
  void *(*shared_fn)(void) = __atomic_load_n(&fn_shared, __ATOMIC_RELAXED);
  void *(*obj_fn)(void *, long) = __atomic_load_n(&fn_obj_for_key, __ATOMIC_RELAXED);
  if (!shared_fn || !obj_fn) return 0;
  void *list = shared_fn();
  if ((uintptr_t)list < 0x10000u || !obj_fn(list, (long)group_id)) {
    EXVKR_LOG("CRASH_GUARD monster_entry_group skipped missing group_id=%d", (int)group_id);
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

// ---- 8. BattleCharacter::isPermitBraveShift() dangling UnitInfoBase* guard (Android + iOS) --------------
// BattleCharacter::initializeStatus stores UnitInfoBase* raw without retain() at +0x1188 (Android) /
// +0x1140 (iOS). If that UnitInfoBase* is freed before BattleCharacter::isPermitBraveShift() runs,
// reading vtable+0x548 crashes (captured on iOS v0.1.18-hotfix4 at game+0x900768).
// Validate both page mapping AND that vtbl lies in the game binary's vtable section and vtbl[+0x548]
// lies in the game binary's __text/.text section (blocks reused-heap UAF where memory is still mapped).
#if defined(__APPLE__)
#define BC_UNIT_INFO_OFF 0x1140u
#define CG_VTBL_LO       0x11fce20u
#define CG_VTBL_HI       0x1464c28u
#define CG_TEXT_LO       0x0004000u
#define CG_TEXT_HI       0x0f44628u
#else
#define BC_UNIT_INFO_OFF 0x1188u
#define CG_VTBL_LO       0x2b53c20u
#define CG_VTBL_HI       0x2e0afe8u
#define CG_TEXT_LO       0x1145000u
#define CG_TEXT_HI       0x256fe3cu
#endif

static int cg_mem_ok(const void *p, size_t n) {
  static size_t pg;
  if (!pg) {
    long ps = sysconf(_SC_PAGESIZE);
    pg = (ps > 0) ? (size_t)ps : 4096u;
  }
  uintptr_t a = (uintptr_t)p;
  if (a < 0x10000u || !n || a + n < a) return 0;
  uintptr_t first = a & ~(uintptr_t)(pg - 1);
  uintptr_t last = (a + n - 1) & ~(uintptr_t)(pg - 1);
#ifdef __APPLE__
  char vec;
#else
  unsigned char vec;
#endif
  for (uintptr_t x = first; x <= last; x += pg) {
    if (mincore((void *)x, pg, &vec) != 0) return 0;
    if (x + pg < x) break;
  }
  return 1;
}

int exvkr_h_crash_guard_bc_permit_bs(exvkr_ctx *c) {
  const uint8_t *self = (const uint8_t *)(uintptr_t)c->x[0];
  if (!cg_mem_ok(self, BC_UNIT_INFO_OFF + sizeof(void *))) {
    EXVKR_LOG("CRASH_GUARD bc_permit_bs skipped invalid self=%p", self);
    c->x[0] = 0;
    return 1;
  }
  const void *unit_info = *(void *const *)(self + BC_UNIT_INFO_OFF);
  if (!unit_info) {
    c->x[0] = 0;
    return 1;
  }
  if (((uintptr_t)unit_info & 7u) != 0 || !cg_mem_ok(unit_info, sizeof(void *))) {
    EXVKR_LOG("CRASH_GUARD bc_permit_bs skipped bad unit_info=%p", unit_info);
    c->x[0] = 0;
    return 1;
  }
  uintptr_t base = exvkr_base();
  uintptr_t vtbl = (uintptr_t)(*(void *const *)unit_info);
  if ((vtbl & 7u) != 0 || vtbl < base + CG_VTBL_LO || vtbl + 0x550u > base + CG_VTBL_HI) {
    EXVKR_LOG("CRASH_GUARD bc_permit_bs skipped out-of-range vtbl=%p (unit_info=%p)", (void *)vtbl, unit_info);
    c->x[0] = 0;
    return 1;
  }
  uintptr_t fn = (uintptr_t)(*(void *const *)(vtbl + 0x548u));
  if ((fn & 3u) != 0 || fn < base + CG_TEXT_LO || fn >= base + CG_TEXT_HI) {
    EXVKR_LOG("CRASH_GUARD bc_permit_bs skipped out-of-range vtbl[0x548]=%p (vtbl=%p)", (void *)fn, (void *)vtbl);
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

// ---- 9. BattleUnit equip "status resist death" NULL guard (Android + iOS) --------------------------------
// BattleUnit::getTotalStatusResistDeath / getEquipStatusResistDeath sum the int16 death resist at +0x16e of
// each equipped item's EquipItemMst. The mst pointer comes from a virtual getter (Android: blr [vtbl+0x728]
// right before the read at 0x136bbb8 / 0x136bc84; iOS: EquipItemMst::getStatusResistDeath accessor, ldrh
// [x8,#0x16e] at 0x10013e238) that returns NULL when an equip id has no EquipItemMst, and the +0x16e load
// then faults (SIGSEGV game+0x136bbb8). Substitute a zero-filled fake mst only when the pointer is NULL so the
// read yields 0; real equips are left untouched, preserving the resist math exactly.
static const unsigned char g_zero_equip_mst[0x200];
static int g_resist_death_null_logs = 0;

static int crash_guard_resist_death_ptr(exvkr_ctx *c, const char *site) {
  if (c->x[0] == 0) {
    c->x[0] = (uint64_t)(uintptr_t)g_zero_equip_mst;
    if (g_resist_death_null_logs < 3) {
      g_resist_death_null_logs++;
      EXVKR_LOG("CRASH_GUARD %s NULL resist-death mst -> zero", site);
    }
  }
  return 0;
}

int exvkr_h_crash_guard_bu_resist_death_total(exvkr_ctx *c) {
  return crash_guard_resist_death_ptr(c, "bu_resist_death_total");
}

int exvkr_h_crash_guard_bu_resist_death_equip(exvkr_ctx *c) {
  return crash_guard_resist_death_ptr(c, "bu_resist_death_equip");
}
