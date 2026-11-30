// Hooks moved from build/frida/jp_orientation.js (sites/jp_orientation.json).
//
// Large-screen Android does not rotate the display for a portrait-locked app, so turning the tablet upright grows
// the window and Cocos2dxRenderer calls nativeOnSurfaceChanged while cocos2d-x only applied the size once
// (nativeInit). After every surface change whose size differs from the GL view frame, set the new frame size and
// re-run the design-resolution update (resets viewport/projection).
#include <math.h>

#include "exvkr.h"
#include "exvkr_sites.h"

// libgame 11.0.0 offsets (export check anchors, same as the Frida script).
#define ORIENT_OFF_GET_INSTANCE  0x21766b0
#define ORIENT_OFF_SET_FRAME     0x215a61c
#define ORIENT_OFF_UPDATE_DESIGN 0x215a47c
#define ORIENT_OFF_SET_VIEWPORT  0x2179044

#define ORIENT_GET_INSTANCE_SYM  "_ZN7cocos2d8Director11getInstanceEv"
#define ORIENT_SET_FRAME_SYM     "_ZN7cocos2d6GLView12setFrameSizeEff"
#define ORIENT_UPDATE_DESIGN_SYM "_ZN7cocos2d6GLView26updateDesignResolutionSizeEv"
#define ORIENT_SET_VIEWPORT_SYM  "_ZN7cocos2d8Director11setViewportEv"

// Field offsets in the Frida script's comments.
#define DIRECTOR_OPENGLVIEW  0x110  // Director::_openGLView
#define GLVIEW_SCREEN_W      0x24   // GLView::_screenSize.width
#define GLVIEW_SCREEN_H      0x28   // GLView::_screenSize.height
#define GLVIEW_DESIGN_W      0x2c   // GLView::_designResolutionSize.width
#define GLVIEW_DESIGN_H      0x30
#define GLVIEW_POLICY        0x68   // GLView::_resolutionPolicy

typedef void *(*orient_get_instance_fn)(void);
typedef void (*orient_set_frame_fn)(void *, float, float);
typedef void (*orient_update_design_fn)(void *);
typedef void (*orient_set_viewport_fn)(void *);

static orient_get_instance_fn p_get_instance;
static orient_set_frame_fn p_set_frame;
static orient_update_design_fn p_update_design;
static orient_set_viewport_fn p_set_viewport;
static int orient_state;  // 0 = not resolved, 1 = ready, -1 = disabled

static void *orient_sym(const char *name, uintptr_t off) {
  void *p = exvkr_sym(name);
#ifdef __APPLE__
  (void)off;
  if (!p) {
    EXVKR_LOG("ORIENT missing %s, not installed", name);
    return NULL;
  }
#else
  if (p != EXVKR_PTR(off)) {
    EXVKR_LOG("ORIENT missing/mismatched %s (%p vs %p), not installed", name, p, EXVKR_PTR(off));
    return NULL;
  }
#endif
  return p;
}

static int orient_resolve(void) {
  if (orient_state) return orient_state > 0;
  orient_state = -1;
  p_get_instance = (orient_get_instance_fn)orient_sym(ORIENT_GET_INSTANCE_SYM, ORIENT_OFF_GET_INSTANCE);
  p_set_frame = (orient_set_frame_fn)orient_sym(ORIENT_SET_FRAME_SYM, ORIENT_OFF_SET_FRAME);
  p_update_design = (orient_update_design_fn)orient_sym(ORIENT_UPDATE_DESIGN_SYM, ORIENT_OFF_UPDATE_DESIGN);
  p_set_viewport = (orient_set_viewport_fn)orient_sym(ORIENT_SET_VIEWPORT_SYM, ORIENT_OFF_SET_VIEWPORT);
  if (!p_get_instance || !p_set_frame || !p_update_design || !p_set_viewport) return 0;
  orient_state = 1;
  EXVKR_LOG("ORIENT hook installed");
  return 1;
}

// Java_org_cocos2dx_lib_Cocos2dxRenderer_nativeOnSurfaceChanged(env, thiz, jint w, jint h), onLeave:
// Frida read args[2]/args[3] as int32 onEnter and resized after the original returned.
int exvkr_h_orientation_surface_changed(exvkr_ctx *c) {
  static unsigned resizes;
  int w = (int32_t)c->x[2], h = (int32_t)c->x[3];
  exvkr_call_orig(c, orientation_surface_changed);
  if (!orient_resolve()) return 1;

  void *dir = p_get_instance();
  if (!dir) return 1;
  void *view = *(void **)((char *)dir + DIRECTOR_OPENGLVIEW);
  if (!view) return 1;

  float fw = *(float *)((char *)view + GLVIEW_SCREEN_W);
  float fh = *(float *)((char *)view + GLVIEW_SCREEN_H);
  if (lroundf(fw) == w && lroundf(fh) == h) return 1;  // already in step with the window

  float dw = *(float *)((char *)view + GLVIEW_DESIGN_W);
  float dh = *(float *)((char *)view + GLVIEW_DESIGN_H);
  uint32_t policy = *(uint32_t *)((char *)view + GLVIEW_POLICY);
  p_set_frame(view, (float)w, (float)h);
  p_update_design(view);
  p_set_viewport(dir);
  if (exvkr_should_log(++resizes))
    EXVKR_LOG("ORIENT resize frame %gx%g -> %dx%d design %gx%g policy %u", (double)fw, (double)fh, w, h,
              (double)dw, (double)dh, policy);
  return 1;
}
