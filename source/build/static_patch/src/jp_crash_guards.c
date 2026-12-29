#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#ifdef __APPLE__
#include <mach/mach.h>
#endif
#include <unistd.h>

#include "exvkr.h"
#include "exvkr_sites.h"

static inline int cg_ptr_bad(uintptr_t p) {
  uintptr_t a = p & 0x00FFFFFFFFFFFFFFull;
  return a < 0x10000u || (a >> 48) != 0;
}

int exvkr_h_crash_guard_map_load_append(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if (cg_ptr_bad((uintptr_t)self) || cg_ptr_bad((uintptr_t)c->x[1]) ||
      cg_ptr_bad(*(const uintptr_t *)(self + 0x2540))) {
    EXVKR_LOG("CRASH_GUARD map_load_append skipped NULL layer");
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

#if defined(__APPLE__)
int exvkr_h_crash_guard_mr_ctor(exvkr_ctx *c) { (void)c; return 0; }
int exvkr_h_crash_guard_mr_dtor(exvkr_ctx *c) { (void)c; return 0; }
int exvkr_h_crash_guard_mission_result_play_end(exvkr_ctx *c) { (void)c; return 0; }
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

int exvkr_h_crash_guard_monster_reserve_special(exvkr_ctx *c) {
  if ((uintptr_t)c->x[0] < 0x10000u) {
    c->x[0] = 0;
    return 1;
  }
  int32_t skill_id = (int32_t)(uint32_t)c->x[1];
  static void *(*fn_shared)(void);
  static void *(*fn_obj_for_key)(void *, long);
  static int resolved;
  int state = __atomic_load_n(&resolved, __ATOMIC_ACQUIRE);
  if (state != 2) {
    int expected = 0;
    if (__atomic_compare_exchange_n(&resolved, &expected, 1, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
      void *s1 = exvkr_sym("_ZN19MonsterSkillMstList6sharedEv");
      void *s2 = exvkr_sym("_ZN7cocos2d12__Dictionary12objectForKeyEl");
      if (s1 && s2) {
        __atomic_store_n(&fn_shared, (void *(*)(void))s1, __ATOMIC_RELAXED);
        __atomic_store_n(&fn_obj_for_key, (void *(*)(void *, long))s2, __ATOMIC_RELAXED);
        __atomic_store_n(&resolved, 2, __ATOMIC_RELEASE);
      } else {
        __atomic_store_n(&resolved, 0, __ATOMIC_RELEASE);
        return 0;
      }
    } else if (expected != 2) {
      return 0;
    }
  }
  void *(*shared_fn)(void) = __atomic_load_n(&fn_shared, __ATOMIC_RELAXED);
  void *(*obj_fn)(void *, long) = __atomic_load_n(&fn_obj_for_key, __ATOMIC_RELAXED);
  if (!shared_fn || !obj_fn) return 0;
  void *list = shared_fn();
  if ((uintptr_t)list < 0x10000u || !obj_fn(list, (long)skill_id)) {
    EXVKR_LOG("CRASH_GUARD monster_reserve_special skipped missing skill_id=%d self=%p",
              (int)skill_id, (void *)(uintptr_t)c->x[0]);
    c->x[0] = 0; /* void fn: replace-hook skip convention */
    return 1;
  }
  return 0;
}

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

#if defined(__ANDROID__) || defined(__linux__)
/* Succeed only when the whole [first, last) range is continuously covered by
   readable ('r') mappings in /proc/self/maps. Fail-closed on any gap, partial
   read, parse error, or an unavailable maps file. */
static int cg_maps_readable(uintptr_t first, uintptr_t last) {
#ifdef __aarch64__
  first &= ((uintptr_t)1u << 56) - 1u;
  last &= ((uintptr_t)1u << 56) - 1u;
#endif
  if (last <= first) return 0;
  FILE *f = fopen("/proc/self/maps", "r");
  if (!f) return 0;
  uintptr_t cur = first;
  char line[512];
  int ok = 0;
  while (fgets(line, sizeof line, f)) {
    if (!strchr(line, '\n')) {
      int ch;
      while ((ch = fgetc(f)) != EOF && ch != '\n') {
      }
      if (ch == EOF) break; /* partial final line: incomplete, fail-closed */
    }
    char *dash = strchr(line, '-');
    if (!dash) break;
    char *sp = strchr(dash, ' ');
    if (!sp) break;
    char *endp = NULL;
    unsigned long long lo = strtoull(line, &endp, 16);
    if (endp != dash) break;
    unsigned long long hi = strtoull(dash + 1, &endp, 16);
    if (endp != sp) break;
    const char *perm = sp + 1;
    while (*perm == ' ') perm++;
    if (hi <= (unsigned long long)cur) continue;
    if ((uint64_t)lo > (uint64_t)cur) break; /* gap before coverage */
    if (perm[0] != 'r') break;               /* non-readable segment */
    cur = (uintptr_t)hi;
    if (cur >= last) {
      ok = 1;
      break;
    }
  }
  fclose(f);
  return ok;
}

/* One-shot stack-local readable ('r') VMA snapshot for a single Node::onEnter
   entry. Adjacent readable VMAs are merged so a range crossing a VMA boundary
   stays covered. Any miss, truncation, open/parse/partial-read failure falls
   back to cg_maps_readable() (fail-closed) rather than trusting mincore. */
#define CG_VMA_SNAP_CAP 256
typedef struct {
  uintptr_t lo[CG_VMA_SNAP_CAP];
  uintptr_t hi[CG_VMA_SNAP_CAP];
  int n;
  int truncated;
  int loaded;
} cg_vma_snap;

static int cg_vma_snap_load(cg_vma_snap *s) {
  s->n = 0;
  s->truncated = 0;
  s->loaded = 0;
  FILE *f = fopen("/proc/self/maps", "r");
  if (!f) return 0;
  s->loaded = 1;
  char line[512];
  while (fgets(line, sizeof line, f)) {
    if (!strchr(line, '\n')) {
      int ch;
      while ((ch = fgetc(f)) != EOF && ch != '\n') {
      }
      if (ch == EOF) { /* partial final line */
        s->truncated = 1;
        break;
      }
    }
    char *dash = strchr(line, '-');
    if (!dash) { s->truncated = 1; break; }
    char *sp = strchr(dash, ' ');
    if (!sp) { s->truncated = 1; break; }
    char *endp = NULL;
    unsigned long long lo = strtoull(line, &endp, 16);
    if (endp != dash) { s->truncated = 1; break; }
    unsigned long long hi = strtoull(dash + 1, &endp, 16);
    if (endp != sp) { s->truncated = 1; break; }
    const char *perm = sp + 1;
    while (*perm == ' ') perm++;
    if (perm[0] != 'r') continue;
    uintptr_t l = (uintptr_t)lo;
    uintptr_t h = (uintptr_t)hi;
#ifdef __aarch64__
    l &= ((uintptr_t)1u << 56) - 1u;
    h &= ((uintptr_t)1u << 56) - 1u;
#endif
    if (h <= l) continue;
    if (s->n > 0 && l <= s->hi[s->n - 1]) {
      if (h > s->hi[s->n - 1]) s->hi[s->n - 1] = h;
      continue;
    }
    if (s->n < CG_VMA_SNAP_CAP) {
      s->lo[s->n] = l;
      s->hi[s->n] = h;
      s->n++;
    } else {
      s->truncated = 1;
    }
  }
  if (ferror(f)) s->truncated = 1;
  fclose(f);
  return 1;
}

static int cg_vma_snap_has(const cg_vma_snap *s, uintptr_t addr, size_t n) {
  uintptr_t a = addr;
#ifdef __aarch64__
  a &= ((uintptr_t)1u << 56) - 1u;
#endif
  if (a < 0x10000u || !n || a + n < a) return 0;
  uintptr_t end = a + n;
  for (int i = 0; i < s->n; i++) {
    if (a >= s->lo[i] && end <= s->hi[i]) return 1;
  }
  return 0;
}

static int cg_range_readable(uintptr_t addr, size_t n) {
  uintptr_t a = addr;
#ifdef __aarch64__
  a &= ((uintptr_t)1u << 56) - 1u;
#endif
  if (a < 0x10000u || !n || a + n < a) return 0;
  return cg_maps_readable(a, a + n);
}

static int cg_snap_readable(const cg_vma_snap *s, uintptr_t addr, size_t n) {
  if (s->loaded && cg_vma_snap_has(s, addr, n)) return 1;
  /* Snapshot miss, truncation, open failure, or partial parse: verify the
     full byte range against readable mappings and fail-closed if unavailable. */
  return cg_range_readable(addr, n);
}
#endif

#if defined(__ANDROID__) || defined(__linux__)
/* Return 1 when every page in [addr, addr + n) passes mincore() and is
   resident, 0 on hard failure (invalid input or ENOMEM/EINVAL/EFAULT etc.),
   -1 when mincore() is blocked (ENOSYS/EPERM/EACCES/EAGAIN), the range spans
   more than 16 pages, or any page is non-resident, so caller falls back to maps.
   mincore(2) limit: an un-faulted/non-resident PROT_NONE page yields vec[i]&1==0
   and hits the maps perm[0]=='r' fallback, but an already-resident PROT_NONE/XOM
   page can yield vec[i]&1==1 (residency is not readability). */
static int cg_mincore_pages_ok(const void *p, size_t n) {
  static size_t pg;
  if (!pg) {
    long ps = sysconf(_SC_PAGESIZE);
    pg = (ps > 0) ? (size_t)ps : 4096u;
  }
#ifdef __aarch64__
  uintptr_t a = (uintptr_t)p & (((uintptr_t)1u << 56) - 1u);
#else
  uintptr_t a = (uintptr_t)p;
#endif
  if (a < 0x10000u || !n) return 0;
  uintptr_t end = a + n - 1u;
  if (end < a || end > (uintptr_t)0x0000ffffffffffffULL) return 0;
  uintptr_t first = a & ~(uintptr_t)(pg - 1);
  uintptr_t last = end & ~(uintptr_t)(pg - 1);
  size_t np = (size_t)((last - first) / pg) + 1u;
  unsigned char vec[16];
  if (np == 0) return 0;
  if (np > 16u) return -1; /* beyond 16 pages (64KB @ 4KB): fall back to maps */
  if (mincore((void *)first, np * pg, vec) != 0) {
    int err = errno;
    if (err == ENOSYS || err == EPERM || err == EACCES || err == EAGAIN) return -1;
    return 0; /* ENOMEM/EINVAL/EFAULT etc.: fail-closed */
  }
  for (size_t i = 0; i < np; i++) {
    if ((vec[i] & 1u) == 0u) return -1;
  }
  return 1;
}
#endif

static int cg_mem_ok(const void *p, size_t n) {
#if defined(__ANDROID__) || defined(__linux__)
  int rc = cg_mincore_pages_ok(p, n);
  if (rc >= 0) return rc;
#ifdef __aarch64__
  uintptr_t a = (uintptr_t)p & (((uintptr_t)1u << 56) - 1u);
#else
  uintptr_t a = (uintptr_t)p;
#endif
  if (a < 0x10000u || !n || a + n < a) return 0;
  return cg_range_readable(a, n);
#else
  static size_t pg;
  if (!pg) {
    long ps = sysconf(_SC_PAGESIZE);
    pg = (ps > 0) ? (size_t)ps : 4096u;
  }
#ifdef __aarch64__
  uintptr_t a = (uintptr_t)p & (((uintptr_t)1u << 56) - 1u);
#else
  uintptr_t a = (uintptr_t)p;
#endif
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
#endif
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

int exvkr_h_crash_guard_uul_update_user_unit_info(exvkr_ctx *c) {
  static unsigned hits;
  uintptr_t base = exvkr_base();
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  uint8_t *node = NULL;
  int bad = 0;
  if (!base || !cg_mem_ok(self, 0x38)) {
    bad = 1;
  } else {
    node = *(uint8_t *const *)(self + 0x30);
    if (node && !cg_mem_ok(node, 0x128)) bad = 1;
  }
  for (int i = 0; node && !bad; i++) {
    if (i >= 65536) {
      bad = 1;
      break;
    }
    uint8_t *ui = *(uint8_t *const *)(node + 0x108);
    uint8_t *next = *(uint8_t *const *)(node + 0x120);
    if (!cg_mem_ok(ui, 0x250)) {
      bad = 1;
      break;
    }
    const void *info = *(void *const *)(ui + 0x248);
    if (!info || ((uintptr_t)info & 7u) != 0 || !cg_mem_ok(info, sizeof(void *))) {
      bad = 1;
      break;
    }
    uintptr_t vtbl = *(const uintptr_t *)info;
    if ((vtbl & 7u) != 0 || vtbl < base + CG_VTBL_LO || vtbl + 0x220u > base + CG_VTBL_HI) {
      bad = 1;
      break;
    }
    uintptr_t fn = *(const uintptr_t *)(vtbl + 0x218u);
    if ((fn & 3u) != 0 || fn < base + CG_TEXT_LO || fn >= base + CG_TEXT_HI) {
      bad = 1;
      break;
    }
    node = next;
    if (node && !cg_mem_ok(node, 0x128)) bad = 1;
  }
  if (!bad) return 0;
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD uul_update_user_unit_info skipped invalid entry (self=%p)", self);
  }
  c->x[0] = 0;
  return 1;
}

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

#define VCMD_BASE_CARD_OFF    EXVKR_SCENE_OFF(0x550)
#define VCMD_BASE_UI_OFF      EXVKR_SCENE_OFF(0x558)
#define VCMD_PLAY_END_OFF     EXVKR_SCENE_OFF(0x570)
#define VCMD_CHANGED_NEXT_OFF EXVKR_SCENE_OFF(0x571)
#define VCMD_STATE_OFF        EXVKR_SCENE_OFF(0x574)
#define VCMD_RESULT_UID_OFF   0x28u
#define VCMD_SCENE_HOME       0x64

static void *(*g_vcmd_mix_res_shared)(void);
static void *(*g_vcmd_vc_list_shared)(void);
static void *(*g_vcmd_obj_for_key)(void *, const void *);
static void *(*g_vcmd_get_mst)(void *);
static void (*g_vcmd_change_scene)(void *, int);
static int g_vcmd_resolved;

static void vcmd_resolve_syms(void) {
  if (__atomic_load_n(&g_vcmd_resolved, __ATOMIC_ACQUIRE)) return;
  __atomic_store_n(&g_vcmd_mix_res_shared,
                   (void *(*)(void))exvkr_sym("_ZN23UserVisionCardMixResult6sharedEv"),
                   __ATOMIC_RELAXED);
  __atomic_store_n(&g_vcmd_vc_list_shared,
                   (void *(*)(void))exvkr_sym("_ZN22UserVisionCardInfoList6sharedEv"),
                   __ATOMIC_RELAXED);
  __atomic_store_n(
      &g_vcmd_obj_for_key,
      (void *(*)(void *, const void *))exvkr_sym(
          "_ZN7cocos2d12__Dictionary12objectForKeyERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE"),
      __ATOMIC_RELAXED);
  __atomic_store_n(&g_vcmd_get_mst,
                   (void *(*)(void *))exvkr_sym("_ZN18UserVisionCardInfo6getMstEv"),
                   __ATOMIC_RELAXED);
  __atomic_store_n(&g_vcmd_change_scene,
                   (void (*)(void *, int))exvkr_sym("_ZN9GameScene22changeSceneWithSceneIDEi"),
                   __ATOMIC_RELAXED);
  __atomic_store_n(&g_vcmd_resolved, 1, __ATOMIC_RELEASE);
}

static void vcmd_mark_aborted(uint8_t *self) {
  *(void **)(self + VCMD_BASE_CARD_OFF) = NULL;
  *(void **)(self + VCMD_BASE_UI_OFF) = NULL;
  *(uint8_t *)(self + VCMD_PLAY_END_OFF) = 0;
  *(uint8_t *)(self + VCMD_CHANGED_NEXT_OFF) = 1;
  *(int32_t *)(self + VCMD_STATE_OFF) = 2;
}

int exvkr_h_crash_guard_vc_mix_dir_init(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if ((uintptr_t)self < 0x10000u) {
    c->x[0] = 0;
    return 1;
  }
  vcmd_resolve_syms();
  void *(*mix_shared)(void) = __atomic_load_n(&g_vcmd_mix_res_shared, __ATOMIC_RELAXED);
  void *(*list_shared)(void) = __atomic_load_n(&g_vcmd_vc_list_shared, __ATOMIC_RELAXED);
  void *(*obj_for_key)(void *, const void *) = __atomic_load_n(&g_vcmd_obj_for_key, __ATOMIC_RELAXED);
  void *(*get_mst)(void *) = __atomic_load_n(&g_vcmd_get_mst, __ATOMIC_RELAXED);
  if (!mix_shared || !list_shared || !obj_for_key) return 0;

  void *res = mix_shared();
  void *list = list_shared();
  void *base = ((uintptr_t)res >= 0x10000u && (uintptr_t)list >= 0x10000u)
                   ? obj_for_key(list, (const uint8_t *)res + VCMD_RESULT_UID_OFF)
                   : NULL;
  void *mst = ((uintptr_t)base >= 0x10000u && get_mst) ? get_mst(base) : NULL;
  if ((uintptr_t)res < 0x10000u || (uintptr_t)base < 0x10000u || (get_mst && (uintptr_t)mst < 0x10000u)) {
    EXVKR_LOG("CRASH_GUARD vc_mix_dir_init aborted NULL baseCard (res=%p base=%p mst=%p)", res, base, mst);
    vcmd_mark_aborted(self);
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_vc_mix_dir_base(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if ((uintptr_t)self < 0x10000u) {
    c->x[0] = 0;
    return 1;
  }
  vcmd_resolve_syms();
  void *base = *(void *const *)(self + VCMD_BASE_CARD_OFF);
  void *(*get_mst)(void *) = __atomic_load_n(&g_vcmd_get_mst, __ATOMIC_RELAXED);
  void *mst = ((uintptr_t)base >= 0x10000u && get_mst) ? get_mst(base) : NULL;
  if ((uintptr_t)base < 0x10000u || (get_mst && (uintptr_t)mst < 0x10000u)) {
    EXVKR_LOG("CRASH_GUARD vc_mix_dir_base skipped NULL baseCard (base=%p mst=%p)", base, mst);
    vcmd_mark_aborted(self);
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_vc_mix_dir_update(exvkr_ctx *c) {
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  if ((uintptr_t)self < 0x10000u) {
    c->x[0] = 0;
    return 1;
  }
  void *base = *(void *const *)(self + VCMD_BASE_CARD_OFF);
  void *base_ui = *(void *const *)(self + VCMD_BASE_UI_OFF);
  if ((uintptr_t)base < 0x10000u || (uintptr_t)base_ui < 0x10000u) {
    int32_t *state = (int32_t *)(self + VCMD_STATE_OFF);
    if (*state != 3) {
      *state = 3;
      *(uint8_t *)(self + VCMD_PLAY_END_OFF) = 0;
      *(uint8_t *)(self + VCMD_CHANGED_NEXT_OFF) = 1;
      vcmd_resolve_syms();
      void (*change_scene)(void *, int) = __atomic_load_n(&g_vcmd_change_scene, __ATOMIC_RELAXED);
      EXVKR_LOG("CRASH_GUARD vc_mix_dir_update redirecting to HomeScene (base=%p base_ui=%p fn=%p)",
                base, base_ui, (void *)change_scene);
      if (change_scene) change_scene(self, VCMD_SCENE_HOME);
    }
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_unit_detail_push_item(exvkr_ctx *c) {
  static unsigned hits;
  if ((uintptr_t)c->x[0] < 0x10000u || (uintptr_t)c->x[1] < 0x10000u) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD unit_detail_push_item skipped NULL/bad ptr (self=%p baseItem=%p)",
                (void *)(uintptr_t)c->x[0], (void *)(uintptr_t)c->x[1]);
    }
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

#define MAPMGR_PLAYER_OFF 0x2738u
#define CCARRAY_DATA_OFF  0x30u

int exvkr_h_crash_guard_map_update_player_chip(exvkr_ctx *c) {
  static unsigned hits;
  uint8_t *map_data = (uint8_t *)(uintptr_t)c->x[8];
  if (!map_data) return 0;
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[19];
  if ((uintptr_t)self < 0x10000u || (uintptr_t)map_data < 0x10000u) {
    c->x[8] = 0;
    return 0;
  }
  uint8_t *player = *(uint8_t *const *)(self + MAPMGR_PLAYER_OFF);
  if ((uintptr_t)player < 0x10000u) {
    c->x[8] = 0;
    return 0;
  }

  typedef const float *(*get_pos_fn_t)(void *);
  typedef int32_t (*get_w_fn_t)(void *);
  typedef void *(*get_list_fn_t)(void *);

  void *const *p_vtbl = *(void *const *const *)player;
  void *const *m_vtbl = *(void *const *const *)map_data;
  if ((uintptr_t)p_vtbl < 0x10000u || (uintptr_t)m_vtbl < 0x10000u) {
    c->x[8] = 0;
    return 0;
  }

  get_pos_fn_t get_pos = (get_pos_fn_t)(*(void *const *)((const uint8_t *)p_vtbl + 0x138u));
  get_w_fn_t get_w = (get_w_fn_t)(*(void *const *)((const uint8_t *)m_vtbl + 0x30u));
  get_list_fn_t get_list = (get_list_fn_t)(*(void *const *)((const uint8_t *)m_vtbl + 0x60u));
  if ((uintptr_t)get_pos < 0x10000u || (uintptr_t)get_w < 0x10000u || (uintptr_t)get_list < 0x10000u) {
    c->x[8] = 0;
    return 0;
  }

  const float *pos = get_pos(player);
  int32_t map_w = get_w(map_data);
  void *arr_obj = get_list(map_data);
  if ((uintptr_t)pos < 0x10000u || map_w <= 0 || (uintptr_t)arr_obj < 0x10000u) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD map_update_player_chip skipped bad header (pos=%p w=%d arr=%p)",
                (const void *)pos, (int)map_w, arr_obj);
    }
    c->x[8] = 0;
    return 0;
  }

  const uint8_t *cc = *(const uint8_t *const *)((const uint8_t *)arr_obj + CCARRAY_DATA_OFF);
  if ((uintptr_t)cc < 0x10000u) {
    c->x[8] = 0;
    return 0;
  }
  int64_t num = *(const int64_t *)cc;
  void *const *buf = *(void *const *const *)(cc + 0x10u);

  float fx = pos[0];
  float fy = pos[1];
  int bad = 0;
  int32_t px = -1, py = -1;
  int64_t idx = -1;
  void *chip = NULL;
  if (!(fx > -100000.0f && fx < 100000.0f) || !(fy > -100000.0f && fy < 100000.0f) ||
      num <= 0 || (uintptr_t)buf < 0x10000u) {
    bad = 1;
  } else {
    px = (int32_t)fx;
    py = (int32_t)fy;
    if (px < 0 || py < 0 || px >= map_w) {
      bad = 1;
    } else {
      idx = (int64_t)map_w * (int64_t)py + (int64_t)px;
      if (idx < 0 || idx >= num) {
        bad = 1;
      } else {
        chip = buf[idx];
        if ((uintptr_t)chip < 0x10000u) bad = 1;
      }
    }
  }
  if (bad) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD map_update_player_chip skipped NULL/OOB chip (px=%d py=%d w=%d idx=%lld num=%lld chip=%p)",
                (int)px, (int)py, (int)map_w, (long long)idx, (long long)num, chip);
    }
    c->x[8] = 0;
  }
  return 0;
}

static _Alignas(16) const unsigned char g_zero_rule_mst[0xc0];
static unsigned g_rule_mst_null_hits = 0;

static int crash_guard_rule_mst_ptr(exvkr_ctx *c, const char *site) {
  if ((uintptr_t)c->x[0] < 0x10000u) {
    c->x[0] = (uint64_t)(uintptr_t)g_zero_rule_mst;
    if (exvkr_should_log(++g_rule_mst_null_hits)) {
      EXVKR_LOG("CRASH_GUARD %s NULL RuleMst* -> empty", site);
    }
  }
  return 0;
}

int exvkr_h_crash_guard_rule_broken_piece(exvkr_ctx *c) {
  return crash_guard_rule_mst_ptr(c, "rule_broken_piece");
}

int exvkr_h_crash_guard_rule_static_party(exvkr_ctx *c) {
  return crash_guard_rule_mst_ptr(c, "rule_static_party");
}

int exvkr_h_crash_guard_rule_type_mission(exvkr_ctx *c) {
  return crash_guard_rule_mst_ptr(c, "rule_type_mission");
}

int exvkr_h_crash_guard_rule_type_cond(exvkr_ctx *c) {
  return crash_guard_rule_mst_ptr(c, "rule_type_cond");
}

#define BU_EXEC_SKILL_OFF EXVKR_NODE_OFF(0x360u)
#define BU_AUTO_STACK_MAX 16

typedef struct {
  uint8_t *unit;
  void *prev_exec;
  void *bound_skill;
} bu_auto_frame_t;

static bu_auto_frame_t g_bu_auto_stack[BU_AUTO_STACK_MAX];
static int g_bu_auto_depth = 0;
static unsigned g_bu_auto_bind_hits = 0;
static unsigned g_bu_get_skill_id_null_hits = 0;

static int bu_run_with_exec_skill_guard(exvkr_ctx *c, uintptr_t orig_fn_abs) {
  uint8_t *unit = (uint8_t *)(uintptr_t)c->x[0];
  if ((uintptr_t)unit < 0x10000u) {
    c->x[0] = 0;
    return 1;
  }
  int pushed = 0;
  int idx = -1;
  if (g_bu_auto_depth < BU_AUTO_STACK_MAX) {
    idx = g_bu_auto_depth++;
    g_bu_auto_stack[idx].unit = unit;
    g_bu_auto_stack[idx].prev_exec = *(void *const *)(unit + BU_EXEC_SKILL_OFF);
    g_bu_auto_stack[idx].bound_skill = NULL;
    pushed = 1;
  }
  exvkr_call_orig_abs(c, orig_fn_abs);
  if (pushed) {
    g_bu_auto_depth = idx;
    void *bound = g_bu_auto_stack[idx].bound_skill;
    if (bound && *(void *const *)(unit + BU_EXEC_SKILL_OFF) == bound) {
      *(void **)(unit + BU_EXEC_SKILL_OFF) = g_bu_auto_stack[idx].prev_exec;
    }
  }
  c->x[0] = 0;
  return 1;
}

static int bu_bind_exec_skill(exvkr_ctx *c, const char *site) {
  if (g_bu_auto_depth <= 0) return 0;
  bu_auto_frame_t *top = &g_bu_auto_stack[g_bu_auto_depth - 1];
  uint8_t *unit = (uint8_t *)(uintptr_t)c->x[19];
  void *skill = (void *)(uintptr_t)c->x[20];
  if (unit != top->unit || top->bound_skill != NULL || (uintptr_t)skill < 0x10000u) {
    return 0;
  }
  void *cur = *(void *const *)(unit + BU_EXEC_SKILL_OFF);
  *(void **)(unit + BU_EXEC_SKILL_OFF) = skill;
  top->bound_skill = skill;
  if (!cur && exvkr_should_log(++g_bu_auto_bind_hits)) {
    EXVKR_LOG("CRASH_GUARD %s bound NULL m_pExecSkill=%p for unit=%p", site, skill, unit);
  }
  return 0;
}

int exvkr_h_crash_guard_bu_auto_skill(exvkr_ctx *c) {
#if defined(EXVKR_ORIG_crash_guard_bu_auto_skill)
  if (EXVKR_ORIG_crash_guard_bu_auto_skill != 0) {
    return bu_run_with_exec_skill_guard(c, exvkr_base() + EXVKR_ORIG_crash_guard_bu_auto_skill);
  }
#endif
  return 0;
}

int exvkr_h_crash_guard_bu_auto_skill_bind(exvkr_ctx *c) {
  return bu_bind_exec_skill(c, "bu_auto_skill_bind");
}

int exvkr_h_crash_guard_bu_nvx_skill(exvkr_ctx *c) {
#if defined(EXVKR_ORIG_crash_guard_bu_nvx_skill)
  if (EXVKR_ORIG_crash_guard_bu_nvx_skill != 0) {
    return bu_run_with_exec_skill_guard(c, exvkr_base() + EXVKR_ORIG_crash_guard_bu_nvx_skill);
  }
#endif
  return 0;
}

int exvkr_h_crash_guard_bu_nvx_skill_bind(exvkr_ctx *c) {
  return bu_bind_exec_skill(c, "bu_nvx_skill_bind");
}

int exvkr_h_crash_guard_bus_get_skill_id(exvkr_ctx *c) {
  if ((uintptr_t)c->x[0] < 0x10000u) {
    if (exvkr_should_log(++g_bu_get_skill_id_null_hits)) {
      EXVKR_LOG("CRASH_GUARD bus_get_skill_id NULL/bad this=%p lr=%p -> 0",
                (void *)(uintptr_t)c->x[0], (void *)(uintptr_t)c->x[30]);
    }
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

#define MAPMGR_MAPDATA_OFF 0x2540u
#define MAPOBJ_POS_OFF     0x24u
#define MAP_CHIP_TILE_PX   58.0f

static int map_obj_footprint_chip_valid(uint8_t *obj, uint8_t *map_data, const char *site, unsigned *hits) {
  if ((uintptr_t)obj < 0x10000u || (uintptr_t)map_data < 0x10000u) {
    if (exvkr_should_log(++(*hits))) {
      EXVKR_LOG("CRASH_GUARD %s skipped NULL/bad ptr (obj=%p map=%p)", site, (void *)obj, (void *)map_data);
    }
    return 0;
  }

  typedef int32_t (*get_dim_fn_t)(void *);
  typedef void *(*get_list_fn_t)(void *);

  void *const *m_vtbl = *(void *const *const *)map_data;
  if ((uintptr_t)m_vtbl < 0x10000u) return 0;

  get_dim_fn_t get_w = (get_dim_fn_t)(*(void *const *)((const uint8_t *)m_vtbl + 0x30u));
  get_dim_fn_t get_h = (get_dim_fn_t)(*(void *const *)((const uint8_t *)m_vtbl + 0x40u));
  get_list_fn_t get_list = (get_list_fn_t)(*(void *const *)((const uint8_t *)m_vtbl + 0x60u));
  if ((uintptr_t)get_w < 0x10000u || (uintptr_t)get_h < 0x10000u || (uintptr_t)get_list < 0x10000u) {
    return 0;
  }

  int32_t map_w = get_w(map_data);
  int32_t map_h = get_h(map_data);
  void *arr_obj = get_list(map_data);
  if (map_w <= 0 || map_h <= 0 || (uintptr_t)arr_obj < 0x10000u) {
    if (exvkr_should_log(++(*hits))) {
      EXVKR_LOG("CRASH_GUARD %s skipped bad map header (w=%d h=%d arr=%p)", site, (int)map_w, (int)map_h, arr_obj);
    }
    return 0;
  }

  const uint8_t *cc = *(const uint8_t *const *)((const uint8_t *)arr_obj + CCARRAY_DATA_OFF);
  if ((uintptr_t)cc < 0x10000u) return 0;
  int64_t num = *(const int64_t *)cc;
  void *const *buf = *(void *const *const *)(cc + 0x10u);
  if (num <= 0 || (uintptr_t)buf < 0x10000u) return 0;

  float pos_x = 0.0f, pos_y = 0.0f;
  memcpy(&pos_x, obj + MAPOBJ_POS_OFF, sizeof(pos_x));
  memcpy(&pos_y, obj + MAPOBJ_POS_OFF + sizeof(float), sizeof(pos_y));
  float fx = pos_x / MAP_CHIP_TILE_PX;
  float fy = pos_y / MAP_CHIP_TILE_PX;
  if (!(fx >= 0.0f && fx < 100000.0f) || !(fy >= 0.0f && fy < 100000.0f)) {
    if (exvkr_should_log(++(*hits))) {
      EXVKR_LOG("CRASH_GUARD %s skipped OOB/NaN pos (x=%.2f y=%.2f w=%d h=%d)",
                site, (double)pos_x, (double)pos_y, (int)map_w, (int)map_h);
    }
    return 0;
  }

  int32_t px = (int32_t)fx;
  int32_t py = (int32_t)fy;
  if (px < 0 || py < 0 || px >= map_w || py >= map_h) {
    if (exvkr_should_log(++(*hits))) {
      EXVKR_LOG("CRASH_GUARD %s skipped OOB tile (px=%d py=%d w=%d h=%d)",
                site, (int)px, (int)py, (int)map_w, (int)map_h);
    }
    return 0;
  }

  int64_t idx = (int64_t)map_w * (int64_t)py + (int64_t)px;
  if (idx < 0 || idx > 0x7fffffffLL || idx >= num) {
    if (exvkr_should_log(++(*hits))) {
      EXVKR_LOG("CRASH_GUARD %s skipped OOB idx (px=%d py=%d w=%d idx=%lld num=%lld)",
                site, (int)px, (int)py, (int)map_w, (long long)idx, (long long)num);
    }
    return 0;
  }

  void *chip = buf[idx];
  if ((uintptr_t)chip < 0x10000u) {
    if (exvkr_should_log(++(*hits))) {
      EXVKR_LOG("CRASH_GUARD %s skipped NULL chip (px=%d py=%d w=%d idx=%lld chip=%p)",
                site, (int)px, (int)py, (int)map_w, (long long)idx, chip);
    }
    return 0;
  }
  return 1;
}

int exvkr_h_crash_guard_map_char_update_anime_chip(exvkr_ctx *c) {
  static unsigned hits;
#if defined(__APPLE__)
  if ((uint32_t)c->x[22] == 0u) return 0;
  uint8_t *map_data = (uint8_t *)(uintptr_t)c->x[0];
#else
  if ((c->x[22] & 1u) == 0u) return 0;
  uint8_t *map_data = (uint8_t *)(uintptr_t)c->x[23];
#endif
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[19];
  if (!map_obj_footprint_chip_valid(self, map_data, "map_char_update_anime", &hits)) {
    c->x[22] = 0;
  }
  return 0;
}

int exvkr_h_crash_guard_map_event_update_chip(exvkr_ctx *c) {
  static unsigned hits;
#if defined(__APPLE__)
  if ((uint32_t)c->x[0] == 0u) return 0;
#else
  if ((c->x[0] & 1u) == 0u) return 0;
#endif
  typedef void *(*map_mgr_shared_fn_t)(void);
  static map_mgr_shared_fn_t s_map_mgr_shared = NULL;
  if (!s_map_mgr_shared) {
    s_map_mgr_shared = (map_mgr_shared_fn_t)exvkr_sym("_ZN10MapManager6sharedEv");
  }
  if (!s_map_mgr_shared) return 0;
  uint8_t *mgr = (uint8_t *)s_map_mgr_shared();
  uint8_t *map_data = ((uintptr_t)mgr >= 0x10000u)
      ? *(uint8_t *const *)(mgr + MAPMGR_MAPDATA_OFF)
      : NULL;
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[19];
  if (!map_obj_footprint_chip_valid(self, map_data, "map_event_update", &hits)) {
    c->x[0] = 0;
  }
  return 0;
}

int exvkr_h_crash_guard_unit_detail_lb_name(exvkr_ctx *c) {
  static _Alignas(16) const uint64_t s_empty_std_str[3] = {0, 0, 0};
  static unsigned hits;
#if defined(__APPLE__)
  if ((uintptr_t)c->x[21] < 0x10000u || (uintptr_t)c->x[0] < 0x10000u) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD unit_detail_lb_name NULL LimitBurstMst* (x21=%p x0=%p) -> empty",
                (void *)(uintptr_t)c->x[21], (void *)(uintptr_t)c->x[0]);
    }
    c->x[0] = (uint64_t)(uintptr_t)s_empty_std_str;
  }
#else
  if ((uintptr_t)c->x[25] < 0x10000u || (uintptr_t)c->x[1] < 0x10000u) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD unit_detail_lb_name NULL LimitBurstMst* (x25=%p x1=%p) -> empty",
                (void *)(uintptr_t)c->x[25], (void *)(uintptr_t)c->x[1]);
    }
    c->x[1] = (uint64_t)(uintptr_t)s_empty_std_str;
  }
#endif
  return 0;
}

int exvkr_h_crash_guard_edge_cgg_read(exvkr_ctx *c) {
  static unsigned hits;
  const uint8_t *arr = (const uint8_t *)(uintptr_t)c->x[1];
  if ((uintptr_t)c->x[0] < 0x10000u || (uintptr_t)arr < 0x10000u ||
      (uintptr_t)(*(void *const *)(arr + CCARRAY_DATA_OFF)) < 0x10000u) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD edge_cgg_read skipped NULL/empty array (self=%p arr=%p)",
                (void *)(uintptr_t)c->x[0], (const void *)arr);
    }
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_edge_cgs_read(exvkr_ctx *c) {
  static unsigned hits;
  const uint8_t *arr = (const uint8_t *)(uintptr_t)c->x[1];
  if ((uintptr_t)c->x[0] < 0x10000u || (uintptr_t)arr < 0x10000u ||
      (uintptr_t)(*(void *const *)(arr + CCARRAY_DATA_OFF)) < 0x10000u) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD edge_cgs_read skipped NULL/empty array (self=%p arr=%p)",
                (void *)(uintptr_t)c->x[0], (const void *)arr);
    }
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

typedef struct {
  int64_t num;
  int64_t max;
  void **arr;
} cg_empty_cc_data_t;

typedef struct {
  uint8_t pad[CCARRAY_DATA_OFF];
  const cg_empty_cc_data_t *data;
} cg_empty_cc_array_t;

static const cg_empty_cc_data_t g_cg_empty_cc_data = {0, 0, NULL};
static const cg_empty_cc_array_t g_cg_empty_cc_array = {{0}, &g_cg_empty_cc_data};

int exvkr_h_crash_guard_edge_init_tex(exvkr_ctx *c) {
  static unsigned hits;
  void *self = (void *)(uintptr_t)c->x[0];
  if ((uintptr_t)self < 0x10000u) {
    c->x[0] = 0;
    return 1;
  }
  void *tex = (void *)(uintptr_t)c->x[2];
  void *cgg = (void *)(uintptr_t)c->x[3];
  if ((uintptr_t)tex >= 0x10000u && (uintptr_t)cgg >= 0x10000u) {
    return 0;
  }
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD edge_init_tex NULL tex=%p cgg=%p -> empty init", tex, cgg);
  }
  typedef void (*edge_init_arr_fn_t)(void *, int, const void *, void *, int, int);
  static edge_init_arr_fn_t s_init_arr = NULL;
  static int s_init_arr_resolved = 0;
  if (!__atomic_load_n(&s_init_arr_resolved, __ATOMIC_ACQUIRE)) {
    void *fn = exvkr_sym("_ZN9EdgeAnime4initEiPN7cocos2d7__ArrayEP12EdgeAnimeCggbb");
    __atomic_store_n(&s_init_arr, (edge_init_arr_fn_t)fn, __ATOMIC_RELAXED);
    __atomic_store_n(&s_init_arr_resolved, 1, __ATOMIC_RELEASE);
  }
  edge_init_arr_fn_t init_arr = __atomic_load_n(&s_init_arr, __ATOMIC_RELAXED);
  if (init_arr) {
    init_arr(self, (int)(int32_t)(uint32_t)c->x[1], &g_cg_empty_cc_array, cgg, 0, (int)(c->x[5] & 1u));
  }
  c->x[0] = 0;
  return 1;
}

static _Alignas(16) const uint64_t g_cg_empty_explain_str[3] = {0, 0, 0};

static const void *cg_empty_explain_get_str(void *self) {
  (void)self;
  return g_cg_empty_explain_str;
}

static void cg_empty_explain_noop(void *self) { (void)self; }

static const void *const g_cg_empty_explain_vtbl[8] = {
    (const void *)cg_empty_explain_noop,
    (const void *)cg_empty_explain_noop,
    (const void *)cg_empty_explain_get_str,
    (const void *)cg_empty_explain_noop,
    (const void *)cg_empty_explain_get_str,
    (const void *)cg_empty_explain_noop,
    NULL,
    NULL,
};

typedef struct {
  const void *const *vtbl;
  uint64_t pad[12];
} cg_fake_explain_mst_t;

static const cg_fake_explain_mst_t g_cg_empty_explain_mst = {g_cg_empty_explain_vtbl, {0}};

int exvkr_h_crash_guard_monster_explain_get(exvkr_ctx *c) {
  static unsigned hits;
#if defined(EXVKR_ORIG_crash_guard_monster_explain_get)
  if (EXVKR_ORIG_crash_guard_monster_explain_get != 0) {
    int32_t monster_id = (int32_t)(uint32_t)c->x[1];
    exvkr_call_orig(c, crash_guard_monster_explain_get);
    if ((uintptr_t)c->x[0] < 0x10000u) {
      if (exvkr_should_log(++hits)) {
        EXVKR_LOG("CRASH_GUARD monster_explain_get missing monster_id=%d -> empty", (int)monster_id);
      }
      c->x[0] = (uint64_t)(uintptr_t)&g_cg_empty_explain_mst;
    }
    return 1;
  }
#endif
  return 0;
}

int exvkr_h_crash_guard_party_deck_linked_info(exvkr_ctx *c) {
  static unsigned hits;
  if (cg_ptr_bad((uintptr_t)c->x[0]) || cg_ptr_bad((uintptr_t)c->x[1])) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD party_deck_linked_info skipped NULL/bad arg (deck=%p info=%p)",
                (void *)(uintptr_t)c->x[0], (void *)(uintptr_t)c->x[1]);
    }
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_layout_cache_get_point(exvkr_ctx *c) {
#if defined(__APPLE__)
  (void)c;
  return 0;
#else
  static unsigned hits;
  if (cg_ptr_bad((uintptr_t)c->x[0]) || cg_ptr_bad((uintptr_t)c->x[1])) {
    if (!cg_ptr_bad((uintptr_t)c->x[8])) {
      *(uint64_t *)(uintptr_t)c->x[8] = 0;
    }
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD layout_cache_get_point skipped NULL/bad arg (self=%p pos=%p ret=%p)",
                (void *)(uintptr_t)c->x[0], (void *)(uintptr_t)c->x[1], (void *)(uintptr_t)c->x[8]);
    }
    return 1;
  }
  return 0;
#endif
}

typedef int (*cg_scrl_count_t)(void *);
typedef void *(*cg_scrl_get_t)(void *, int);

static cg_scrl_count_t cg_scrl_counter(void) {
  static cg_scrl_count_t fn;
  if (!fn) fn = (cg_scrl_count_t)exvkr_sym("_ZN14ScrlObjectList8getCountEv");
  return fn;
}

static cg_scrl_get_t cg_scrl_getter(void) {
  static cg_scrl_get_t fn;
  if (!fn) fn = (cg_scrl_get_t)exvkr_sym("_ZN14ScrlObjectList9getObjectEi");
  return fn;
}

static int cg_scrl_count(void *list) {
  cg_scrl_count_t fn = cg_scrl_counter();
  if (!fn || cg_ptr_bad((uintptr_t)list)) return -1;
  return fn(list);
}

static void *cg_scrl_object(void *list, int i) {
  cg_scrl_get_t fn = cg_scrl_getter();
  if (!fn || cg_ptr_bad((uintptr_t)list)) return NULL;
  return fn(list, i);
}

int exvkr_h_crash_guard_scene_change_null(exvkr_ctx *c) {
  static unsigned hits;
  if (c->x[1] == 0 || cg_ptr_bad((uintptr_t)c->x[0])) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD scene_change skipped NULL scene (self=%p next=%p)",
                (void *)(uintptr_t)c->x[0], (void *)(uintptr_t)c->x[1]);
    }
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_party_active_deck(exvkr_ctx *c) {
  static unsigned hits;
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  int want = (int)(int32_t)c->x[1];
  void *list;
  int n;
  if (cg_ptr_bad((uintptr_t)self)) {
    c->x[0] = 0;
    return 1;
  }
  list = *(void *const *)(self + EXVKR_SCENE_OFF(0x578));
  if (cg_ptr_bad((uintptr_t)list)) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD party_active_deck skipped NULL list (self=%p)",
                (void *)(uintptr_t)c->x[0]);
    }
    c->x[0] = 0;
    return 1;
  }
  {
    n = cg_scrl_count(list);
    if (n < 0 || !cg_scrl_getter()) return 0;
    for (int i = 0; i < n; i++) {
      void *obj = cg_scrl_object(list, i);
      void *const *vt;
      int id;
      if (cg_ptr_bad((uintptr_t)obj)) continue;
      vt = *(void *const *const *)obj;
      if (cg_ptr_bad((uintptr_t)vt)) continue;
      id = ((int (*)(void *))vt[0x578 / 8])(obj);
      if (id == want) return 0;
    }
  }
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD party_active_deck skipped missing deck id=%d (self=%p)",
              want, (void *)(uintptr_t)c->x[0]);
  }
  c->x[0] = 0;
  return 1;
}

int exvkr_h_crash_guard_party_get_count(exvkr_ctx *c) {
  static unsigned hits;
  if (cg_ptr_bad((uintptr_t)c->x[0])) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD party_get_count NULL/bad this=%p -> 0",
                (void *)(uintptr_t)c->x[0]);
    }
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_party_slot_count(exvkr_ctx *c) {
  static unsigned hits;
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[19];
  int want;
  int have;
  void *list;
  if (cg_ptr_bad((uintptr_t)self)) return 0;
  list = *(void *const *)(self + EXVKR_SCENE_OFF(0x578));
  want = (int)(int32_t)c->x[0];
  have = cg_scrl_count(list);
  if (have < 0 || want <= have) return 0;
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD party_slot_count clamped %d -> %d (self=%p)",
              want, have, (void *)(uintptr_t)self);
  }
  c->x[0] = (uint64_t)(uint32_t)have;
  return 0;
}

int exvkr_h_crash_guard_convert_world_space(exvkr_ctx *c) {
  static unsigned hits;
  uintptr_t node = (uintptr_t)c->x[0];
  uintptr_t pos = (uintptr_t)c->x[1];
  uintptr_t out = (uintptr_t)c->x[8];
  int bad = cg_ptr_bad(node) || cg_ptr_bad(pos);
  if (!bad) bad = cg_ptr_bad(*(const uintptr_t *)node);
  if (!bad) return 0;
  if (!cg_ptr_bad(out)) *(uint64_t *)out = 0;
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD convert_world_space skipped bad node=%p pos=%p",
              (void *)node, (void *)pos);
  }
  c->x[0] = 0;
  return 1;
}

int exvkr_h_crash_guard_area_map_mission(exvkr_ctx *c) {
  static unsigned hits;
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  uintptr_t mst;
  int id = 0;
  if (cg_ptr_bad((uintptr_t)self)) {
    c->x[0] = 0;
    return 1;
  }
  mst = *(uintptr_t *)(self + EXVKR_SCENE_OFF(0x5b0));
  if (!cg_ptr_bad(mst)) return 0;
  {
    typedef void *(*cg_shared_t)(void);
    typedef void *(*cg_get_mst_t)(void *, int);
    typedef void (*cg_retain_t)(void *);
    cg_shared_t shared = (cg_shared_t)exvkr_sym("_ZN14MissionMstList6sharedEv");
    cg_get_mst_t get_mst = (cg_get_mst_t)exvkr_sym("_ZN14MissionMstList13getMissionMstEi");
#ifdef __APPLE__
    id = (int)*(const int32_t *)EXVKR_PTR(0x15eda18);
#else
    uintptr_t idp = *(uintptr_t *)EXVKR_PTR(0x2e4d850);
    if (!cg_ptr_bad(idp)) id = (int)*(int32_t *)idp;
#endif
    void *inst;
    inst = shared ? shared() : NULL;
    if (!cg_ptr_bad((uintptr_t)inst) && get_mst && id >= 1) {
      void *found = get_mst(inst, id);
      if (!cg_ptr_bad((uintptr_t)found)) {
        cg_retain_t retain_fn = (cg_retain_t)exvkr_sym("_ZN7cocos2d3Ref6retainEv");
        *(uintptr_t *)(self + EXVKR_SCENE_OFF(0x5b0)) = (uintptr_t)found;
        if (retain_fn) retain_fn(found);
        return 0;
      }
    }
  }
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD area_map skipped missing MissionMst id=%d (self=%p)",
              id, (void *)(uintptr_t)c->x[0]);
  }
  c->x[0] = 0;
  return 1;
}

#ifdef __APPLE__
#define CG_SHOP_CUR_SAFE_OFF 0x6fe11cu
#define CG_SHOP_CUR_LAYOUT_SAFE_OFF 0x6fd7a8u
#else
#define CG_SHOP_CUR_SAFE_OFF 0x1927504u
#define CG_SHOP_CUR_LAYOUT_SAFE_OFF 0x19268e4u
#endif

static int cg_shop_exchange_currency_guard(exvkr_ctx *c, uintptr_t safe_off,
                                           const char *tag, unsigned *hits) {
  if (!cg_ptr_bad((uintptr_t)c->x[0])) return 0;
  uintptr_t base = exvkr_base();
  if (!base) return 0;
  if (exvkr_should_log(++(*hits))) {
    uintptr_t scene = (uintptr_t)c->x[19];
    uint32_t kind = 0, id = 0;
    if (!cg_ptr_bad(scene)) {
      kind = *(const uint32_t *)((const uint8_t *)scene + 8u);
      id = *(const uint32_t *)((const uint8_t *)scene + 0xcu);
    }
    EXVKR_LOG("CRASH_GUARD %s NULL mst=%p kind=%u id=%u",
              tag, (void *)(uintptr_t)c->x[0], (unsigned)kind, (unsigned)id);
  }
  c->x[30] = (uint64_t)(base + safe_off);
  return 1;
}

int exvkr_h_crash_guard_shop_exchange_currency_item(exvkr_ctx *c) {
  static unsigned hits;
  return cg_shop_exchange_currency_guard(c, CG_SHOP_CUR_SAFE_OFF,
                                          "shop_exchange_currency_item", &hits);
}

int exvkr_h_crash_guard_shop_exchange_currency_layout(exvkr_ctx *c) {
  static unsigned hits;
  return cg_shop_exchange_currency_guard(c, CG_SHOP_CUR_LAYOUT_SAFE_OFF,
                                          "shop_exchange_currency_layout", &hits);
}

int exvkr_h_crash_guard_battle_bg_sprite_tex(exvkr_ctx *c) {
  static unsigned hits;
  if (cg_ptr_bad((uintptr_t)c->x[0])) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD battle_bg_sprite_tex skipped NULL texture=%p",
                (void *)(uintptr_t)c->x[0]);
    }
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

typedef void *(*cg_new_fn_t)(size_t);
typedef void (*cg_tex_ctor_fn_t)(void *);

static void cg_dummy_fail_log(void) {
  static int s_logged;
  if (!__atomic_exchange_n(&s_logged, 1, __ATOMIC_RELAXED)) {
    EXVKR_LOG("CRASH_GUARD battle_bg dummy texture unavailable");
  }
}

static void *cg_dummy_texture(void) {
  static cg_new_fn_t s_new;
  static cg_tex_ctor_fn_t s_ctor;
  static void *s_dummy;
  static int s_resolved;
  if (!__atomic_load_n(&s_resolved, __ATOMIC_ACQUIRE)) {
    __atomic_store_n(&s_new, (cg_new_fn_t)exvkr_sym("_Znwm"), __ATOMIC_RELAXED);
    __atomic_store_n(&s_ctor,
                     (cg_tex_ctor_fn_t)exvkr_sym("_ZN7cocos2d9Texture2DC1Ev"),
                     __ATOMIC_RELAXED);
    __atomic_store_n(&s_resolved, 1, __ATOMIC_RELEASE);
  }
  if (s_dummy) return s_dummy;
  cg_new_fn_t new_fn = __atomic_load_n(&s_new, __ATOMIC_RELAXED);
  cg_tex_ctor_fn_t ctor_fn = __atomic_load_n(&s_ctor, __ATOMIC_RELAXED);
  if (!new_fn || !ctor_fn) {
    __atomic_store_n(&s_resolved, 0, __ATOMIC_RELAXED);
    cg_dummy_fail_log();
    return NULL;
  }
  uint8_t *tex = (uint8_t *)new_fn(0x100);
  if (cg_ptr_bad((uintptr_t)tex)) {
    cg_dummy_fail_log();
    return NULL;
  }
  memset(tex, 0, 0x100);
  ctor_fn(tex);
  *(int32_t *)(tex + 0x28) = 1;
  *(int32_t *)(tex + 0x2c) = 1;
  *(float *)(tex + 0x3c) = 1.0f;
  *(float *)(tex + 0x40) = 1.0f;
  s_dummy = tex;
  return s_dummy;
}

int exvkr_h_crash_guard_ss_cell_add_texture(exvkr_ctx *c) {
  static unsigned hits;
  if (!cg_ptr_bad((uintptr_t)c->x[20])) return 0;
  void *dummy = cg_dummy_texture();
  if (!dummy) return 0;
  if (exvkr_should_log(++hits)) {
    size_t len = 0;
    const char *path;
#if defined(__APPLE__)
    path = exvkr_str_data((const void *)(uintptr_t)(c->sp + 0x18), &len);
#else
    path = exvkr_str_data((const void *)(uintptr_t)(c->sp + 0x20), &len);
#endif
    if (path && len > 0) {
      char buf[192];
      size_t n = len < sizeof(buf) - 1 ? len : sizeof(buf) - 1;
      memcpy(buf, path, n);
      buf[n] = '\0';
      EXVKR_LOG("CRASH_GUARD ss_cell_add_texture NULL texture path=%s -> dummy", buf);
    } else {
      EXVKR_LOG("CRASH_GUARD ss_cell_add_texture NULL texture -> dummy");
    }
  }
  c->x[20] = (uint64_t)(uintptr_t)dummy;
  return 0;
}

int exvkr_h_crash_guard_battle_bg_effect_tex(exvkr_ctx *c) {
  static unsigned hits;
  if (cg_ptr_bad((uintptr_t)c->x[22])) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD battle_bg_effect_tex skipped effect NULL texture=%p",
                (void *)(uintptr_t)c->x[22]);
    }
    c->x[9] = 0;
  }
  return 0;
}

int exvkr_h_crash_guard_battle_bg_set_tex(exvkr_ctx *c) {
  static unsigned hits;
  if (!cg_ptr_bad((uintptr_t)c->x[0])) return 0;
  void *dummy = cg_dummy_texture();
  if (!dummy) return 0;
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD battle_bg_set_tex NULL texture=%p -> dummy",
              (void *)(uintptr_t)c->x[0]);
  }
  c->x[0] = (uint64_t)(uintptr_t)dummy;
  return 0;
}

#ifdef __APPLE__
#define CG_GACHA_PAY_DETAIL_ANIME_SAFE_OFF 0x00846850ULL
#else
#define CG_GACHA_PAY_DETAIL_ANIME_SAFE_OFF 0x01ad2fbcULL
#endif

int exvkr_h_crash_guard_gacha_pay_detail_anime_vec(exvkr_ctx *c) {
  static unsigned hits;
  if (!cg_ptr_bad((uintptr_t)c->x[8])) return 0;
  uintptr_t base = exvkr_base();
  if (!base) return 0;
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD gacha_pay_detail_anime_vec bad vec=%p",
              (void *)(uintptr_t)c->x[8]);
  }
  c->x[30] = (uint64_t)(base + CG_GACHA_PAY_DETAIL_ANIME_SAFE_OFF);
  return 1;
}

#ifdef __APPLE__
#define CG_PARSE_LIST_STRTOK_NULL_SAFE_OFF 0x0068039cULL
#else
#define CG_PARSE_LIST_STRTOK_NULL_SAFE_OFF 0x0159a408ULL
#endif

/* CommonUtils::parseList feeds the first strtok result straight to std::string(const char*). */
int exvkr_h_crash_guard_parse_list_strtok_null(exvkr_ctx *c) {
  static unsigned hits;
  if (c->x[0] != 0) return 0;
  uintptr_t base = exvkr_base();
  if (!base) return 0;
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD parse_list_strtok_null skipped NULL first token");
  }
  c->x[30] = (uint64_t)(base + CG_PARSE_LIST_STRTOK_NULL_SAFE_OFF);
  return 1;
}

#ifdef __APPLE__
#define CG_AIMST_INNER_SP_OFF      0x50u
#define CG_AIMST_SKIP_FREE_OFF     0x0019e23cULL
#define CG_AIMST_SKIP_NEXT_OFF     0x0019e248ULL
#else
#define CG_AIMST_INNER_SP_OFF      0x48u
#define CG_AIMST_SKIP_FREE_OFF     0x01c62948ULL
#define CG_AIMST_SKIP_NEXT_OFF     0x01c6288cULL
#endif

/* AIMst::getActTermList copies inner[0] and inner[1] (sizeof(std::string)==0x18)
 * right after CommonUtils::parseList(elem, ":") without checking inner.size() >= 2.
 * AITerm::AITerm() already calls Ref::autorelease(), so skipping addObject does not leak. */
int exvkr_h_crash_guard_aimst_get_act_term_list_short(exvkr_ctx *c) {
  static unsigned hits;
  uintptr_t base = exvkr_base();
  if (!base) return 0;
  const uintptr_t *vec = (const uintptr_t *)(uintptr_t)(c->sp + CG_AIMST_INNER_SP_OFF);
  if (!cg_mem_ok(vec, sizeof(uintptr_t) * 2u)) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD aimst_get_act_term_list_short unreadable inner vec=%p",
                (const void *)vec);
    }
    c->x[30] = (uint64_t)(base + CG_AIMST_SKIP_NEXT_OFF);
    return 1;
  }
  uintptr_t begin = vec[0];
  uintptr_t end = vec[1];
  if (begin != 0 && end >= begin && (end - begin) >= 0x30u) return 0;
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD aimst_get_act_term_list_short skipped short inner begin=%p end=%p",
              (void *)begin, (void *)end);
  }
  uintptr_t safe_off = (begin != 0 && end < begin)
      ? CG_AIMST_SKIP_NEXT_OFF
      : CG_AIMST_SKIP_FREE_OFF;
  c->x[30] = (uint64_t)(base + safe_off);
  return 1;
}

#ifdef __APPLE__
#define CG_SPRBTN_SPR0_OFF 0x308u
#define CG_SPRBTN_SPR1_OFF 0x318u
#define CG_SPRBTN_SPR2_OFF 0x328u
#else
#define CG_SPRBTN_SPR0_OFF 0x360u
#define CG_SPRBTN_SPR1_OFF 0x370u
#define CG_SPRBTN_SPR2_OFF 0x380u
#endif

#define CG_HOME_MAIL_BTN_OFF      EXVKR_SCENE_OFF(0x748u)
#define CG_HOME_MAIL_ALT_OFF      EXVKR_SCENE_OFF(0x750u)
#define CG_HOME_MAIL_ICO_OFF      EXVKR_SCENE_OFF(0x758u)
#define CG_MAP_CHEST_BTN_OFF      0x25c8u
#define CG_MAP_CHEST_COMP_BTN_OFF 0x25d0u
#define CG_MAP_CHEST_ARR_OFF      0x2680u

static int cg_vtbl_target_ok(uintptr_t base, uintptr_t vtbl, size_t vtbl_off) {
  if ((vtbl & 7u) != 0 || vtbl < base + CG_VTBL_LO ||
      vtbl >= base + CG_VTBL_HI ||
      vtbl + vtbl_off + sizeof(void *) > base + CG_VTBL_HI) {
    return 0;
  }
  uintptr_t fn = *(const uintptr_t *)(vtbl + vtbl_off);
  return (fn & 3u) == 0 && fn >= base + CG_TEXT_LO && fn < base + CG_TEXT_HI;
}

static int cg_vtbl_slot_ok(uintptr_t base, const void *obj, size_t vtbl_off) {
  if (!base || !obj || ((uintptr_t)obj & 7u) != 0 || !cg_mem_ok(obj, sizeof(void *))) {
    return 0;
  }
  return cg_vtbl_target_ok(base, *(const uintptr_t *)obj, vtbl_off);
}

static int cg_slb_read(uintptr_t ptr, void *dst, size_t size) {
  if (cg_ptr_bad(ptr) || (ptr & 7u)) return 0;
  uintptr_t addr = ptr & 0x00FFFFFFFFFFFFFFull;
#ifdef __APPLE__
  vm_size_t n = 0;
  return vm_read_overwrite(mach_task_self(), addr, size, (vm_address_t)dst, &n) == KERN_SUCCESS && n == size;
#else
  if (!cg_mem_ok((const void *)addr, size)) return 0;
#if defined(__aarch64__)
  memcpy(dst, (const void *)ptr, size);
#else
  memcpy(dst, (const void *)addr, size);
#endif
  return 1;
#endif
}

int exvkr_h_crash_guard_slb_brave_shift_update(exvkr_ctx *c) {
  static unsigned hits;
  uintptr_t base = exvkr_base(), self = (uintptr_t)c->x[0];
  uintptr_t frame[0xb0 / sizeof(uintptr_t)];
  size_t off = 0;
  if (base && cg_slb_read(self, frame, sizeof frame) && cg_vtbl_target_ok(base, frame[0], 0)) {
    for (off = 0x88; off < sizeof frame; off += sizeof(uintptr_t)) {
      uintptr_t vtbl;
      if (!cg_slb_read(frame[off / sizeof(uintptr_t)], &vtbl, sizeof vtbl) ||
          !cg_vtbl_target_ok(base, vtbl, 0x170u)) break;
    }
    if (off == sizeof frame) return 0;
  }
  if (exvkr_should_log(++hits)) {
    EXVKR_LOG("CRASH_GUARD slb_brave_shift_update skipped frame=%p slot=%zu", (void *)self, off);
  }
  c->x[0] = 0;
  return 1;
}

/* SpriteButton::setIsVisible derefs btn+SPR0 unconditionally; setIsEnable derefs btn+SPR2. */
static int cg_sprite_btn_ok(uintptr_t base, const uint8_t *btn) {
  if (!cg_vtbl_slot_ok(base, btn, 0x538u)) return 0;
  if (!cg_mem_ok(btn, CG_SPRBTN_SPR2_OFF + sizeof(void *))) return 0;
  const void *spr0 = *(void *const *)(btn + CG_SPRBTN_SPR0_OFF);
  if (!cg_vtbl_slot_ok(base, spr0, 0x170u)) return 0;
  const void *spr1 = *(void *const *)(btn + CG_SPRBTN_SPR1_OFF);
  if (spr1 && !cg_vtbl_slot_ok(base, spr1, 0x170u)) return 0;
  const void *spr2 = *(void *const *)(btn + CG_SPRBTN_SPR2_OFF);
  return cg_vtbl_slot_ok(base, spr2, 0x170u);
}

int exvkr_h_crash_guard_home_update_mail_icon(exvkr_ctx *c) {
  static unsigned hits;
  uintptr_t base = exvkr_base();
  const uint8_t *self = (const uint8_t *)(uintptr_t)c->x[0];
  if (!base || !cg_mem_ok(self, CG_HOME_MAIL_ICO_OFF + sizeof(void *))) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD home_update_mail_icon skipped invalid self=%p", self);
    }
    c->x[0] = 0;
    return 1;
  }
  const uint8_t *btn1 = *(const uint8_t *const *)(self + CG_HOME_MAIL_BTN_OFF);
  const uint8_t *btn2 = *(const uint8_t *const *)(self + CG_HOME_MAIL_ALT_OFF);
  const void *ico = *(void *const *)(self + CG_HOME_MAIL_ICO_OFF);
  if (!cg_sprite_btn_ok(base, btn1) || !cg_sprite_btn_ok(base, btn2) ||
      !cg_vtbl_slot_ok(base, ico, 0x170u)) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD home_update_mail_icon skipped bad mail UI (self=%p btn1=%p btn2=%p ico=%p)",
                self, btn1, btn2, ico);
    }
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

int exvkr_h_crash_guard_map_update_treasure_chest_btn(exvkr_ctx *c) {
  static unsigned hits;
  uintptr_t base = exvkr_base();
  const uint8_t *self = (const uint8_t *)(uintptr_t)c->x[0];
  if (!base || !cg_mem_ok(self, CG_MAP_CHEST_ARR_OFF + sizeof(void *))) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD map_update_treasure_chest_btn skipped invalid self=%p", self);
    }
    c->x[0] = 0;
    return 1;
  }
  const void *arr = *(void *const *)(self + CG_MAP_CHEST_ARR_OFF);
  const uint8_t *btn1 = *(const uint8_t *const *)(self + CG_MAP_CHEST_BTN_OFF);
  const uint8_t *btn2 = *(const uint8_t *const *)(self + CG_MAP_CHEST_COMP_BTN_OFF);
  if (!cg_vtbl_slot_ok(base, arr, 0x0u) || !cg_mem_ok(arr, 0x38u) ||
      !cg_sprite_btn_ok(base, btn1) || !cg_sprite_btn_ok(base, btn2)) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD map_update_treasure_chest_btn skipped bad chest UI (self=%p arr=%p btn1=%p btn2=%p)",
                self, arr, btn1, btn2);
    }
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

/* P0-4: Android arm64 only (0x2123924 = cocos2d::Node::onEnter, 0x21239b8 is
   the lr after the child vtable+0x320 call). Sanitize Node::_children in place
   before the original onEnter loop runs: drop any child whose pointer/vptr
   or onEnter slot is NULL / out of range, and log the faulty child. The
   original iterator semantics (begin/end at this+0x178/0x180) are preserved
   because the original function still performs the traversal itself. */
#if defined(__ANDROID__) && defined(__aarch64__)
static int cg_node_readable(cg_vma_snap *snap, int *snap_attempted,
                            uintptr_t addr, size_t n) {
  if (!*snap_attempted) {
    int rc = cg_mincore_pages_ok((const void *)addr, n);
    if (rc >= 0) return rc;
    *snap_attempted = 1;
    cg_vma_snap_load(snap);
  }
  return cg_snap_readable(snap, addr, n);
}

static __attribute__((noinline)) int cg_node_on_enter_check_children(
    uint8_t *self, uintptr_t begin, uintptr_t end, unsigned *hits) {
  size_t n = (size_t)(end - begin) / sizeof(uintptr_t);
  size_t w = 0;
  int removed = 0, why = 0;
  cg_vma_snap snap;
  int snap_attempted = 0;
#define CG_SNAP_READABLE(ptr, len) \
  cg_node_readable(&snap, &snap_attempted, (uintptr_t)(ptr), (size_t)(len))
  if (!CG_SNAP_READABLE(begin, (size_t)(end - begin))) {
    if (exvkr_should_log(++(*hits))) {
      EXVKR_LOG("CRASH_GUARD node_on_enter skipped bad children list self=%p begin=%p end=%p",
                self, (void *)begin, (void *)end);
    }
    return 1;
  }
  for (size_t i = 0; i < n; i++) {
    uintptr_t child = *(const uintptr_t *)(begin + i * sizeof(uintptr_t));
    uintptr_t vptr = 0, fn = 0;
    if (!child || (child & 7u) != 0 || !CG_SNAP_READABLE(child, sizeof(void *))) {
      why = 1;
    } else {
      vptr = *(const uintptr_t *)child;
      if (!vptr || (vptr & 7u) != 0 || vptr < 0x10000u ||
          vptr > (UINTPTR_MAX - 0x328u) ||
          !CG_SNAP_READABLE(vptr + 0x320u, sizeof(void *))) {
        why = 2;
      } else {
        fn = *(const uintptr_t *)(vptr + 0x320u);
        if (!fn || (fn & 3u) != 0 || fn < 0x10000u ||
            !CG_SNAP_READABLE(fn, 4u)) why = 3;
      }
    }
    if (why) {
      removed++;
      if (exvkr_should_log(++(*hits))) {
        EXVKR_LOG("CRASH_GUARD node_on_enter dropped bad child self=%p child=%p vptr=%p onEnter=%p reason=%d",
                  self, (void *)child, (void *)vptr, (void *)fn, why);
      }
      why = 0;
    } else {
      if (w != i) *(uintptr_t *)(begin + w * sizeof(uintptr_t)) = child;
      w++;
    }
  }
  if (removed) {
    *(uintptr_t *)(self + 0x180u) = begin + w * sizeof(uintptr_t);
    if (*hits < 128u) {
      EXVKR_LOG("CRASH_GUARD node_on_enter sanitized self=%p removed=%d remain=%d", self, removed,
                (int)w);
    }
  }
#undef CG_SNAP_READABLE
  return 0;
}

int exvkr_h_crash_guard_node_on_enter(exvkr_ctx *c) {
  static unsigned hits;
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  uintptr_t begin, end;
  size_t n;
  if (!self || ((uintptr_t)self & 7u) != 0 || !cg_mem_ok(self, 0x190u)) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD node_on_enter skipped invalid self=%p", self);
    }
    c->x[0] = 0;
    return 1;
  }
  begin = *(const uintptr_t *)(self + 0x178u);
  end = *(const uintptr_t *)(self + 0x180u);
  if (begin == end) return 0;
  if ((begin & 7u) != 0 || begin > end || ((end - begin) & 7u) != 0) {
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD node_on_enter skipped bad children list self=%p begin=%p end=%p",
                self, (void *)begin, (void *)end);
    }
    c->x[0] = 0;
    return 1;
  }
  n = (size_t)(end - begin) / sizeof(uintptr_t);
  if (n > 4096) {
    /* Oversized list: stop without dereferencing children (fail-closed). */
    if (exvkr_should_log(++hits)) {
      EXVKR_LOG("CRASH_GUARD node_on_enter skipped oversized children list self=%p begin=%p end=%p n=%d",
                self, (void *)begin, (void *)end, (int)n);
    }
    c->x[0] = 0;
    return 1;
  }
  if (cg_node_on_enter_check_children(self, begin, end, &hits)) {
    c->x[0] = 0;
    return 1;
  }
  return 0;
}
#else
int exvkr_h_crash_guard_node_on_enter(exvkr_ctx *c) { (void)c; return 0; }
#endif
