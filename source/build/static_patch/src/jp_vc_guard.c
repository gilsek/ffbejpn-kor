// Hooks moved from build/frida/jp_vc_guard.js (sites/jp_vc_guard.json).
//
// Prevents the use-after-free (SIGILL at _ZTSN7cocos2d3RefE) that happens when a UserVisionCardInfo owned by
// UserVisionCardInfoList is destroyed and the vision-card mix scene / response object keeps a pointer to it.
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

// libgame 11.0.0 offsets of the exports the Frida script anchors on (kept for the same anchor check).
#define VC_OFF_LIST_SHARED         0x1d2fa10
#define VC_OFF_UPDATE_OBJECT       0x1d3023c
#define VC_OFF_ADD_USER_VC_OBJECT  0x1d3015c
#define VC_OFF_CALC_USER_VC_STATUS 0x1d3018c
#define VC_OFF_OBJECT_FOR_KEY      0x21d3fdc
#define VC_OFF_REF_RETAIN          0x218ca7c
#define VC_OFF_RESP_CTOR           0x1dc8f48
#define VC_OFF_SET_LAYOUT_BASE     0x197df44
#define VC_OFF_VTABLE              0x2da4d88

#define VC_LIST_SHARED_SYM    "_ZN22UserVisionCardInfoList6sharedEv"
#define VC_ADD_USER_VC_SYM    "_ZN22UserVisionCardInfoList15addUserVcObjectEP18UserVisionCardInfoRKNSt6__ndk112basic_stringIcNS2_11char_traitsIcEENS2_9allocatorIcEEEE"
#define VC_CALC_STATUS_SYM    "_ZN22UserVisionCardInfoList16calcUserVcStatusEP18UserVisionCardInfo"
#define VC_OBJECT_FOR_KEY_SYM "_ZN7cocos2d12__Dictionary12objectForKeyERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE"
#define VC_REF_RETAIN_SYM     "_ZN7cocos2d3Ref6retainEv"
#define VC_VTABLE_SYM         "_ZTV18UserVisionCardInfo"

// UserVisionCardInfo / VisionCardMixMainScene field offsets, exactly as in the Frida script.
#define VC_FIELD_KEY   0x28  // member id string used as the list key
#define VC_FIELD_MODE  0x24  // mode; 1 keeps UserVisionCardInfoResponse from removeAllObjects
#define VC_FIELD_COPY  0x40  // copied block
#define VC_COPY_LEN    0x41
#define VC_SCENE_COMMONUI  EXVKR_SCENE_OFF(0x560)  // VisionCardMixMainScene -> common UI part
#define VC_COMMONUI_BASE   0x28   // common UI part -> base card pointer

typedef void *(*vc_shared_fn)(void);
typedef void (*vc_add_user_vc_fn)(void *, void *, const void *);
typedef void *(*vc_calc_status_fn)(void *, void *);
typedef void *(*vc_object_for_key_fn)(void *, const void *);
typedef void (*vc_retain_fn)(void *);

static vc_shared_fn p_shared;
static vc_add_user_vc_fn p_add_user_vc_object;
static vc_calc_status_fn p_calc_status;
static vc_object_for_key_fn p_object_for_key;
static vc_retain_fn p_retain;
static void *p_vptr;  // UserVisionCardInfo vtable slot 0
static int vc_state;  // 0 = not resolved, 1 = ready, -1 = disabled

// Same anchor check as the Frida script: export must be the expected address or the hook stays off.
static void *vc_anchor(const char *name, uintptr_t off) {
  void *p = exvkr_sym(name);
#ifdef __APPLE__
  (void)off;
  if (!p) {
    EXVKR_LOG("VCGUARD missing %s, not installed", name);
    return NULL;
  }
#else
  if (p != EXVKR_PTR(off)) {
    EXVKR_LOG("VCGUARD anchor mismatch on %s (%p vs %p), not installed", name, p, EXVKR_PTR(off));
    return NULL;
  }
#endif
  return p;
}

static int vc_resolve(void) {
  if (vc_state) return vc_state > 0;
  vc_state = -1;
  p_shared = (vc_shared_fn)vc_anchor(VC_LIST_SHARED_SYM, VC_OFF_LIST_SHARED);
  p_add_user_vc_object = (vc_add_user_vc_fn)vc_anchor(VC_ADD_USER_VC_SYM, VC_OFF_ADD_USER_VC_OBJECT);
  p_calc_status = (vc_calc_status_fn)vc_anchor(VC_CALC_STATUS_SYM, VC_OFF_CALC_USER_VC_STATUS);
  p_object_for_key = (vc_object_for_key_fn)vc_anchor(VC_OBJECT_FOR_KEY_SYM, VC_OFF_OBJECT_FOR_KEY);
  p_retain = (vc_retain_fn)vc_anchor(VC_REF_RETAIN_SYM, VC_OFF_REF_RETAIN);
  void *vtable = vc_anchor(VC_VTABLE_SYM, VC_OFF_VTABLE);
  p_vptr = vtable ? (char *)vtable + 0x10 : NULL;  // skip offset-to-top and typeinfo
  if (!p_shared || !p_add_user_vc_object || !p_calc_status || !p_object_for_key || !p_retain || !p_vptr) return 0;
  vc_state = 1;
  EXVKR_LOG("VCGUARD installed");
  return 1;
}

// (A) UserVisionCardInfoList::updateObject — refresh the card already held by the list in place instead of
// replacing (and destroying) it. The Frida replace callback never ran the original, so neither do we.
int exvkr_h_vc_guard_update_object(exvkr_ctx *c) {
  if (!vc_resolve()) return 0;  // dependencies missing: fall back to the original
  void *list = (void *)c->x[0];
  void *card = (void *)c->x[1];
  if (!list || !card) return 1;
  void *old = p_object_for_key(list, (char *)card + VC_FIELD_KEY);
  if (!old) {
    p_add_user_vc_object(list, card, (char *)card + VC_FIELD_KEY);
    return 1;
  }
  p_calc_status(list, card);
  if (old != card) {
    if (*(void **)old != p_vptr) *(void **)old = p_vptr;
    *(uint32_t *)((char *)old + VC_FIELD_MODE) = *(uint32_t *)((char *)card + VC_FIELD_MODE);
    memcpy((char *)old + VC_FIELD_COPY, (char *)card + VC_FIELD_COPY, VC_COPY_LEN);
  }
  return 1;
}

// (B) UserVisionCardInfoList::addUserVcObject — one extra reference so the object outlives the caller's release.
int exvkr_h_vc_guard_add_user_vc_object(exvkr_ctx *c) {
  if (!vc_resolve()) return 0;
  void *card = (void *)c->x[1];
  if (card) p_retain(card);
  return 0;
}

// (C) UserVisionCardInfoResponse ctor onLeave — force mode 1 so the response does not removeAllObjects.
int exvkr_h_vc_guard_resp_ctor(exvkr_ctx *c) {
  void *self = (void *)c->x[0];
  exvkr_call_orig(c, vc_guard_resp_ctor);  // clobbers x0/x1/q0~q3, self is already copied
  if (self) *(int32_t *)((char *)self + VC_FIELD_MODE) = 1;
  return 1;
}

// (D) VisionCardMixMainScene::setLayoutBaseCard — point the scene at the live card and repair its vptr.
int exvkr_h_vc_guard_set_layout_base_card(exvkr_ctx *c) {
  static unsigned rebound, restored;
  if (!vc_resolve()) return 0;
  void *scene = (void *)c->x[0];
  if (!scene) return 0;
  void *common = *(void **)((char *)scene + VC_SCENE_COMMONUI);
  if (!common) return 0;
  void *base = *(void **)((char *)common + VC_COMMONUI_BASE);
  if (!base) return 0;

  void *list = p_shared();
  void *live = NULL;
  if (list) {
    live = p_object_for_key(list, (char *)base + VC_FIELD_KEY);
    if (live && live != base) {
      *(void **)((char *)common + VC_COMMONUI_BASE) = live;
      if (exvkr_should_log(++rebound)) EXVKR_LOG("VCGUARD rebound baseCard %p -> %p", base, live);
      base = live;
    }
  }
  if (!live) return 0;

  void *vptr = *(void **)base;
  if (vptr != p_vptr) {
    *(void **)base = p_vptr;
    if (exvkr_should_log(++restored)) EXVKR_LOG("VCGUARD restored baseCard vptr %p -> %p", vptr, p_vptr);
  }
  return 0;
}
