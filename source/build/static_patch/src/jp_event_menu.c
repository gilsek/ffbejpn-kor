// Hooks moved from build/frida/jp_event_menu.js (sites/jp_event_menu.json).
//
// JP 次元の狭間 (Vortex / GateScene) season chooser. A box in the gate sub-header shows the chosen season;
// tapping it drops the list LocalGameBridge.eventArchive serves, stores the choice and re-requests the gate rows.
// Also: gate list re-request / relist flags, routine polling suppression, tile-art null guard, the 4 s forced
// relist (moved from a JS setInterval into the next checkRoutineConnect call), and the fragment-trial overlay skip.
//
// The Frida script hooks GateScene's own touch handlers and GameScene::buttonTouchEnded; GameScene onTouch*/
// onTouches* belong to jp_summon_menu, and no symbol is shared between the two scripts, so nothing is merged.
// Install order still matches Frida: this file's GameLayer::addChild guard sits on the symbol jp_summon_menu's
// drawing calls (its NativeFunction resolved the export after this replacement was installed).
#include <dlfcn.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#define EVT_LAYER             101
#define EVT_Z                 29000
#define EVT_ROW_H             28
#define EVT_DY_SPRITE         48.0f
#define EVT_DY_RECT           35.0f
#define EVT_HEADER_W          92.0f
#define EVT_HEADER_H          28.0f
#define EVT_LIST_W            150.0f
#define EVT_BAR_END_FROM_ICON 166.0f
#define EVT_FALLBACK_NAME     "image/ui/common/common.png"

#define EVT_MAX_SCENES  8
#define EVT_MAX_LABELS  20
#define EVT_MAX_NODES   96
#define EVT_MAX_ROWS    16
#define EVT_MAX_GROUPS  16
#define EVT_MAX_OWNED   64
#define EVT_MAX_TOUCHES 16
#define EVT_MAX_PENDING 8
#define EVT_MAX_RELIST  8
#define EVT_MAX_ARTMISS 128
#define EVT_MAX_NULLS   64
#define EVT_NAME_LEN    96

// ---- resolved game functions ------------------------------------------------------------------------------
typedef void *(*evt_rect_fn)(int, float, float, float, float, const void *, int, int, int);
typedef void *(*evt_label_fn)(void *, int, const void *, float, float, const void *, int, int, int);
typedef void (*evt_add_fn)(void *, int, int, void *);
typedef void (*evt_rm_fn)(void *, int, void *);
typedef void *(*evt_shared_fn)(void);
typedef int (*evt_bool_fn)(void *);
typedef int (*evt_int0_fn)(void);
typedef int (*evt_int_fn)(void *);
typedef void *(*evt_layouts_fn)(void *);
typedef void *(*evt_layout_get_fn)(void *, const void *);
typedef float (*evt_float_fn)(void *);

static evt_rect_fn p_rect;
static evt_label_fn p_label;
static evt_add_fn p_add;
static evt_rm_fn p_rm;
static evt_shared_fn p_layer;
static evt_bool_fn p_touch_enabled;
static evt_int0_fn p_width;
static evt_int0_fn p_height;
static evt_layouts_fn p_get_layouts;
static evt_layout_get_fn p_get_layout;
static evt_float_fn p_layout_x, p_layout_y, p_layout_w, p_layout_h;
static int evt_state;  // 0 = unresolved, 1 = ready, -1 = disabled

static int evt_resolve(void) {
  if (evt_state) return evt_state > 0;
  evt_state = 1;
  p_layer = (evt_shared_fn)exvkr_sym("_ZN9GameLayer6sharedEv");
  p_add = (evt_add_fn)exvkr_sym("_ZN9GameLayer8addChildEiiPN7cocos2d4NodeE");
  p_rm = (evt_rm_fn)exvkr_sym("_ZN9GameLayer11removeChildEiPN7cocos2d4NodeE");
  p_rect = (evt_rect_fn)exvkr_sym("_ZN12GraphicUtils8fillRectEiffffRKN7cocos2d7Color3BEiib");
  p_label = (evt_label_fn)exvkr_sym(
      "_ZN9GameScene14setStringLabelEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEff"
      "RKN7cocos2d7Color3BEiii");
  p_touch_enabled = (evt_bool_fn)exvkr_sym("_ZN9GameScene13isTouchEnableEv");
  p_width = (evt_int0_fn)exvkr_sym("_ZN11CommonUtils11getWinWidthEv");
  p_height = (evt_int0_fn)exvkr_sym("_ZN11CommonUtils12getWinHeightEv");
  p_get_layouts = (evt_layouts_fn)exvkr_sym("_ZN9GameScene18getLayoutCacheListEv");
  p_get_layout = (evt_layout_get_fn)exvkr_sym(
      "_ZN15LayoutCacheList9getObjectERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  p_layout_x = (evt_float_fn)exvkr_sym("_ZNK13LayoutControl4getXEv");
  p_layout_y = (evt_float_fn)exvkr_sym("_ZNK13LayoutControl4getYEv");
  p_layout_w = (evt_float_fn)exvkr_sym("_ZNK13LayoutControl8getWidthEv");
  p_layout_h = (evt_float_fn)exvkr_sym("_ZNK13LayoutControl9getHeightEv");
  if (!p_layer || !p_add || !p_rm || !p_rect || !p_label || !p_touch_enabled || !p_width || !p_height ||
      !p_get_layouts || !p_get_layout || !p_layout_x || !p_layout_y || !p_layout_w || !p_layout_h) {
    EXVKR_LOG("JP_EVENT_MENU resolve failed (drawing)");
    evt_state = -1;
    return 0;
  }
  EXVKR_LOG("JP_EVENT_MENU installed");
  return 1;
}

// ---- libc++ std::string helpers ---------------------------------------------------------------------------
typedef union {
  uint64_t u[3];
  char raw[24];
} evt_str;

static void evt_str_make(evt_str *s, const char *v) { exvkr_str_init(s->raw, v ? v : ""); }
static void evt_str_free(evt_str *s) { exvkr_str_destroy(s->raw); }

// Returns 1 when the object is a usable string (empty allowed), 0 for null/garbage.
static int evt_str_read(const void *p, char *out, size_t cap) {
  size_t len = 0;
  const char *d;
  out[0] = 0;
  if (!p) return 0;
  d = exvkr_str_data(p, &len);
  if (!d || len > 4096) return 0;
  if (len >= cap) len = cap - 1;
  memcpy(out, d, len);
  out[len] = 0;
  return 1;
}

// ---- colors / boxes ---------------------------------------------------------------------------------------
static const uint8_t EVT_WHITE[3] = {255, 255, 255};
static const uint8_t EVT_BLACK[3] = {0, 0, 0};
static const uint8_t EVT_POPUP_BG[3] = {0, 17, 38};
static const uint8_t EVT_POPUP_BORDER[3] = {90, 135, 180};
static const uint8_t EVT_POPUP_SELECTED[3] = {22, 64, 105};

typedef struct {
  float x, y, w, h;
} evt_box;

// ---- menu -------------------------------------------------------------------------------------------------
typedef struct {
  char id[48];
  char label[EVT_NAME_LEN];
  int count;
} evt_group;

typedef struct {
  int n;
  int has_sel;
  evt_group g[EVT_MAX_GROUPS];
  char sel_id[48];
  char sel_label[EVT_NAME_LEN];
} evt_menu;

static void evt_json_copy(const exvkr_json *j, char *out, size_t cap) {
  const char *s = exvkr_json_str(j, "");
  snprintf(out, cap, "%s", s ? s : "");
}

static int evt_parse_menu(const char *text, evt_menu *m) {
  exvkr_json *j = exvkr_json_parse(text);
  const exvkr_json *groups, *sel;
  memset(m, 0, sizeof *m);
  if (!j) return 0;
  groups = exvkr_json_get(j, "groups");
  for (int i = 0; i < exvkr_json_len(groups) && m->n < EVT_MAX_GROUPS; i++) {
    const exvkr_json *g = exvkr_json_at(groups, i);
    evt_json_copy(exvkr_json_get(g, "id"), m->g[m->n].id, sizeof m->g[m->n].id);
    evt_json_copy(exvkr_json_get(g, "label"), m->g[m->n].label, sizeof m->g[m->n].label);
    m->g[m->n].count = (int)exvkr_json_num(exvkr_json_get(g, "count"), 0);
    m->n++;
  }
  sel = exvkr_json_get(j, "selected");
  if (exvkr_json_type(sel) == EXVKR_JOBJ) {
    m->has_sel = 1;
    evt_json_copy(exvkr_json_get(sel, "id"), m->sel_id, sizeof m->sel_id);
    evt_json_copy(exvkr_json_get(sel, "label"), m->sel_label, sizeof m->sel_label);
  }
  exvkr_json_free(j);
  return 1;
}

static int evt_read_menu(const char *selection, evt_menu *m) {
  const char *args[1];
  char *text;
  int ok;
  args[0] = selection ? selection : "";
  text = exvkr_bridge("eventArchive", "(Ljava/lang/String;)Ljava/lang/String;", 1, args);
  if (!text) return 0;
  ok = evt_parse_menu(text, m);
  free(text);
  return ok;
}

// ---- state ------------------------------------------------------------------------------------------------
typedef struct {
  char key[16];
  void *node;
} evt_label_slot;

typedef struct {
  int used;
  void *scene;
  int open;
  evt_box header, hit;
  void *header_node;  // the sub-header box alone: redrawn on every layout pass, so replaced instead of stacked
  evt_label_slot labels[EVT_MAX_LABELS];
  void *nodes[EVT_MAX_NODES];
  int nnodes;
  evt_box rows[EVT_MAX_ROWS];
  int nrows;
  evt_menu menu;
} evt_ui;

static evt_ui g_ui[EVT_MAX_SCENES];

typedef struct {
  int used;
  void *scene;
  float x, y, w;
} evt_anchor;

static evt_anchor g_anchor[EVT_MAX_SCENES];

typedef struct {
  void *scene, *touch, *ui;
} evt_owned;

static evt_owned g_owned[EVT_MAX_OWNED];
static int g_touch_log_began, g_touch_log_end;  // device diagnosis: first 12 gestures only

typedef struct {
  int used;
  void *scene;
  int64_t until;
} evt_pending;

static evt_pending g_pending[EVT_MAX_PENDING];

typedef struct {
  void *scene;
  int64_t at;
} evt_relist;

static evt_relist g_relist[EVT_MAX_RELIST];

static char g_artmiss[EVT_MAX_ARTMISS][EVT_NAME_LEN];
static int g_nartmiss;
static char g_iconsub[EVT_MAX_ARTMISS][EVT_NAME_LEN];
static int g_niconsub;
static uint64_t g_nullchild[EVT_MAX_NULLS];
static int g_nnullchild;

static int64_t evt_now_ms(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static evt_ui *evt_ui_get(void *scene, int create) {
  if (!scene) return NULL;
  for (int i = 0; i < EVT_MAX_SCENES; i++)
    if (g_ui[i].used && g_ui[i].scene == scene) return &g_ui[i];
  if (!create) return NULL;
  for (int i = 0; i < EVT_MAX_SCENES; i++) {
    if (!g_ui[i].used) {
      memset(&g_ui[i], 0, sizeof g_ui[i]);
      g_ui[i].used = 1;
      g_ui[i].scene = scene;
      return &g_ui[i];
    }
  }
  return NULL;
}

static evt_anchor *evt_anchor_get(void *scene) {
  for (int i = 0; i < EVT_MAX_SCENES; i++)
    if (g_anchor[i].used && g_anchor[i].scene == scene) return &g_anchor[i];
  return NULL;
}

static void evt_anchor_set(void *scene, float x, float y, float w) {
  evt_anchor *a = evt_anchor_get(scene);
  if (!a) {
    for (int i = 0; i < EVT_MAX_SCENES; i++)
      if (!g_anchor[i].used) {
        a = &g_anchor[i];
        a->used = 1;
        a->scene = scene;
        break;
      }
  }
  if (a) {
    a->x = x;
    a->y = y;
    a->w = w;
  }
}

static void evt_anchor_del(void *scene) {
  for (int i = 0; i < EVT_MAX_SCENES; i++)
    if (g_anchor[i].used && g_anchor[i].scene == scene) g_anchor[i].used = 0;
}

static void evt_push_node(evt_ui *ui, void *node) {
  if (ui->nnodes < EVT_MAX_NODES) ui->nodes[ui->nnodes++] = node;
}

static evt_label_slot *evt_label_slot_get(evt_ui *ui, const char *key) {
  if (!key || !key[0]) return NULL;
  for (int i = 0; i < EVT_MAX_LABELS; i++)
    if (ui->labels[i].key[0] && strcmp(ui->labels[i].key, key) == 0) return &ui->labels[i];
  for (int i = 0; i < EVT_MAX_LABELS; i++)
    if (!ui->labels[i].key[0]) {
      snprintf(ui->labels[i].key, sizeof ui->labels[i].key, "%s", key);
      return &ui->labels[i];
    }
  return NULL;
}

static void evt_label_draw(evt_ui *ui, const char *key, const char *text, float x, float y, int size, int depth) {
  evt_label_slot *s = evt_label_slot_get(ui, key);
  if (!s) return;
  if (s->node) {
    p_rm(p_layer(), EVT_LAYER, s->node);
    s->node = NULL;
  }
  if (!text || !text[0]) return;
  {
    evt_str str;
    evt_str_make(&str, text);
    s->node = p_label(ui->scene, EVT_LAYER, str.raw, x, y, EVT_WHITE, 1, size, depth);
    evt_str_free(&str);
  }
}

static void evt_clear(evt_ui *ui) {
  if (p_layer && p_rm) {
    void *layer = p_layer();
    for (int i = 0; i < ui->nnodes; i++)
      if (ui->nodes[i]) p_rm(layer, EVT_LAYER, ui->nodes[i]);
    if (ui->header_node) p_rm(layer, EVT_LAYER, ui->header_node);
    for (int i = 0; i < EVT_MAX_LABELS; i++)
      if (ui->labels[i].node) p_rm(layer, EVT_LAYER, ui->labels[i].node);
  }
  ui->nnodes = 0;
  ui->header_node = NULL;
  for (int i = 0; i < EVT_MAX_LABELS; i++) {
    ui->labels[i].key[0] = 0;
    ui->labels[i].node = NULL;
  }
  ui->nrows = 0;
}

static int evt_hit(const evt_box *b, float px, float py) {
  return b && fabsf(px - b->x) <= b->w / 2 && fabsf(py - b->y) <= b->h / 2;
}

static void evt_touch_point(void *t, float *x, float *y) {
  if (!t || (uintptr_t)t <= 0x10000) {
    *x = 0.0f;
    *y = 0.0f;
    return;
  }
  *x = *(const float *)((const char *)t + 0x34);
  *y = *(const float *)((const char *)t + 0x38);
}

static void evt_stop_touch(void *e) {
  // Frida: if (e.compare(ptr(0x10000)) > 0) e.add(0x28).writeU8(1) -- skip null/garbage
  if (e && (uintptr_t)e > 0x10000) *(uint8_t *)((char *)e + 0x28) = 1;
}

static evt_box evt_header_box(evt_ui *ui) {
  evt_anchor *a = evt_anchor_get(ui->scene);
  evt_box b;
  b.x = a ? a->x - EVT_BAR_END_FROM_ICON - 4 - EVT_HEADER_W / 2 : (float)p_width() - 120;
  b.y = a ? a->y - 4 : 80;
  b.w = EVT_HEADER_W;
  b.h = EVT_HEADER_H;
  return b;
}

static void evt_draw_header(evt_ui *ui) {
  char text[EVT_NAME_LEN + 16];
  evt_box b;
  if (ui->header_node) {
    p_rm(p_layer(), EVT_LAYER, ui->header_node);
    ui->header_node = NULL;
  }
  ui->header = evt_header_box(ui);
  b = ui->header;
  ui->header_node =
      p_rect(EVT_LAYER, b.x - b.w / 2, b.y - b.h / 2, b.w, b.h, EVT_POPUP_BG, EVT_Z + 5, 230, 0);
  snprintf(text, sizeof text, "%s  \xE2\x96\xBC", ui->menu.has_sel ? ui->menu.sel_label : "\xEC\x8B\x9C\xEC\xA6\x8C 1");
  evt_label_draw(ui, "pick", text, b.x - b.w / 2 + 10, b.y - (EVT_DY_SPRITE - EVT_DY_RECT), 17, EVT_Z + 6);
  ui->hit.x = b.x;
  ui->hit.y = b.y + EVT_DY_RECT;
  ui->hit.w = b.w + 16;
  ui->hit.h = b.h + 24;
}

static void evt_close(evt_ui *ui) {
  ui->open = 0;
  ui->nrows = 0;
  evt_clear(ui);
  evt_draw_header(ui);
}

static void evt_open(evt_ui *ui) {
  int n = ui->menu.n;
  float left, top, list_h;
  evt_clear(ui);
  ui->open = 1;
  evt_push_node(ui, p_rect(EVT_LAYER, 0, 0, (float)p_width(), (float)p_height(), EVT_BLACK, EVT_Z, 150, 0));
  evt_draw_header(ui);
  left = ui->header.x - ui->header.w / 2;
  top = ui->header.y + ui->header.h / 2 + 4;
  list_h = (float)(n * EVT_ROW_H);
  if (list_h < EVT_ROW_H) list_h = EVT_ROW_H;
  evt_push_node(ui, p_rect(EVT_LAYER, left - 1, top - 1, EVT_LIST_W + 2, list_h + 2, EVT_POPUP_BORDER, EVT_Z + 2,
                          255, 0));
  evt_push_node(ui, p_rect(EVT_LAYER, left, top, EVT_LIST_W, list_h, EVT_POPUP_BG, EVT_Z + 3, 255, 0));
  for (int i = 0; i < n; i++) {
    char key[16], text[EVT_NAME_LEN + 16];
    float y = top + EVT_ROW_H * (i + 0.5f);
    int selected = ui->menu.has_sel && strcmp(ui->menu.g[i].id, ui->menu.sel_id) == 0;
    if (selected)
      evt_push_node(ui, p_rect(EVT_LAYER, left, top + EVT_ROW_H * i, EVT_LIST_W, EVT_ROW_H, EVT_POPUP_SELECTED,
                               EVT_Z + 3, 255, 0));
    snprintf(key, sizeof key, "choice%d", i);
    snprintf(text, sizeof text, "%s%s (%d)", selected ? "\xE2\x96\xB6 " : "", ui->menu.g[i].label,
             ui->menu.g[i].count);
    evt_label_draw(ui, key, text, left + 10, y - 10, 15, EVT_Z + 6);
    if (i < EVT_MAX_ROWS) {
      ui->rows[i].x = left + EVT_LIST_W / 2;
      ui->rows[i].y = y + EVT_DY_RECT;
      ui->rows[i].w = EVT_LIST_W;
      ui->rows[i].h = EVT_ROW_H + 4;
    }
  }
  ui->nrows = n < EVT_MAX_ROWS ? n : EVT_MAX_ROWS;
  EXVKR_LOG("JP_EVENT_MENU_OPEN x=%.0f y=%.0f rows=%d", ui->header.x, ui->header.y, n);
}

static int evt_row_find(evt_ui *ui, float px, float py) {
  for (int i = 0; i < ui->nrows; i++)
    if (evt_hit(&ui->rows[i], px, py)) return i;
  return -1;
}

// ---- gate re-request (same calls as GateScene::checkRoutineConnect) ---------------------------------------
static void *p_znew;
static void *p_request_ctor;
static void *p_access_php;
static void *p_update_event;
static int g_refresh_state;

static int evt_refresh_resolve(void) {
  if (g_refresh_state) return g_refresh_state > 0;
  g_refresh_state = -1;
#ifdef __APPLE__
  p_znew = dlsym(RTLD_DEFAULT, "_Znwm");
#else
  {
    // RTLD_DEFAULT does not see libgame's dependencies from the shim's namespace: ask libc++ by handle
    void *cxx = dlopen("libc++_shared.so", RTLD_NOW | RTLD_NOLOAD);
    p_znew = cxx ? dlsym(cxx, "_Znwm") : NULL;
    if (!p_znew) p_znew = dlsym(RTLD_DEFAULT, "_Znwm");
  }
#endif
  p_request_ctor = exvkr_sym("_ZN25RoutineWorldUpdateRequestC1Ev");
  p_access_php = exvkr_sym("_ZN9GameScene9accessPhpEP11RequestData");
  p_update_event = exvkr_sym("_ZN9GateScene11updateEventEv");
  if (!p_znew || !p_request_ctor || !p_access_php || !p_update_event) {
    EXVKR_LOG("JP_EVENT_REFRESH_ERROR missing symbols new=%p ctor=%p php=%p upd=%p", p_znew, p_request_ctor, p_access_php, p_update_event);
    return 0;
  }
  g_refresh_state = 1;
  return 1;
}

static evt_pending *evt_pending_find(void *scene) {
  for (int i = 0; i < EVT_MAX_PENDING; i++)
    if (g_pending[i].used && g_pending[i].scene == scene) return &g_pending[i];
  return NULL;
}

static void evt_pending_set(void *scene, int64_t until) {
  evt_pending *p = evt_pending_find(scene);
  if (!p) {
    for (int i = 0; i < EVT_MAX_PENDING; i++)
      if (!g_pending[i].used) {
        p = &g_pending[i];
        p->used = 1;
        p->scene = scene;
        break;
      }
  }
  if (p) p->until = until;
}

static void evt_pending_del(void *scene) {
  for (int i = 0; i < EVT_MAX_PENDING; i++)
    if (g_pending[i].used && g_pending[i].scene == scene) g_pending[i].used = 0;
}

// Frida's 500 ms setInterval: after 4 s force scene+0x54c so the scene's own update loop rebuilds the list.
static void evt_pending_expire(void) {
  int64_t now = evt_now_ms();
  for (int i = 0; i < EVT_MAX_PENDING; i++) {
    evt_pending *p = &g_pending[i];
    if (!p->used || now < p->until) continue;
    p->used = 0;
    if (!evt_ui_get(p->scene, 0)) continue;
    *(uint8_t *)((char *)p->scene + EXVKR_SCENE_OFF(0x54c)) = 1;
    EXVKR_LOG("JP_EVENT_REFRESH_FORCED scene=%p", p->scene);
  }
}

static void evt_refresh_gate(void *scene) {
  void *request;
  evt_pending_set(scene, evt_now_ms() + 4000);
  if (!evt_refresh_resolve()) {
    evt_pending_del(scene);
    return;
  }
  request = ((void *(*)(size_t))p_znew)(0x30);
  if (!request) {
    evt_pending_del(scene);
    EXVKR_LOG("JP_EVENT_REFRESH_ERROR alloc");
    return;
  }
  memset(request, 0, 0x30);
  ((void (*)(void *))p_request_ctor)(request);
  ((void (*)(void *, void *))p_access_php)(scene, request);
  EXVKR_LOG("JP_EVENT_REFRESH_SENT scene=%p", scene);
}

static void *evt_spcond(void) {
  static void *p_shared;
  static int tried;
  if (!tried) {
    tried = 1;
    p_shared = exvkr_sym("_ZN20SpDungeonCondMstList6sharedEv");
    if (!p_shared) EXVKR_LOG("JP_GATE_ROUTINE_SUPPRESS failed (no SpDungeonCondMstList::shared)");
  }
  return p_shared;
}

static int evt_has_gate_rows(void) {
  void *shared = evt_spcond();
  void *list;
  int *arr;
  if (!shared) return 0;
  list = ((void *(*)(void))shared)();
  if (!list) return 0;
  arr = *(int **)((char *)list + 0x30);
  return arr && *arr > 10;
}

static void evt_choose(evt_ui *ui, int row) {
  evt_menu m;
  evt_group g = ui->menu.g[row];
  if (!evt_read_menu(g.id, &m)) {
    EXVKR_LOG("JP_EVENT_SELECT_ERROR id=%s", g.id);
    return;
  }
  ui->menu = m;
  evt_close(ui);
  evt_refresh_gate(ui->scene);
  EXVKR_LOG("JP_EVENT_SEASON_SELECTED id=%s count=%d selected=%s", g.id, g.count,
            m.has_sel ? m.sel_id : "?");
}

// ---- touch claim bookkeeping ------------------------------------------------------------------------------
static evt_owned *evt_owned_find(void *scene, void *touch) {
  for (int i = 0; i < EVT_MAX_OWNED; i++)
    if (g_owned[i].scene == scene && g_owned[i].touch == touch) return &g_owned[i];
  return NULL;
}

static int evt_owned_del(void *scene, void *touch) {
  evt_owned *o = evt_owned_find(scene, touch);
  if (!o) return 0;
  o->scene = NULL;
  o->touch = NULL;
  o->ui = NULL;
  return 1;
}

static void evt_owned_add(void *scene, void *touch, void *ui) {
  evt_owned_del(scene, touch);
  for (int i = 0; i < EVT_MAX_OWNED; i++)
    if (!g_owned[i].scene) {
      g_owned[i].scene = scene;
      g_owned[i].touch = touch;
      g_owned[i].ui = ui;
      return;
    }
  // Evict slot 0 if table is full so non-button gestures never permanently wedge the menu.
  g_owned[0].scene = scene;
  g_owned[0].touch = touch;
  g_owned[0].ui = ui;
}

static evt_ui *evt_claims(void *scene, void *touch) {
  evt_ui *ui = evt_ui_get(scene, 0);
  float px, py;
  if (!ui || !touch) return NULL;
  evt_touch_point(touch, &px, &py);
  return (ui->open || evt_hit(&ui->hit, px, py)) ? ui : NULL;
}

static void evt_forget(void *scene) {
  for (int i = 0; i < EVT_MAX_OWNED; i++)
    if (g_owned[i].scene == scene) {
      g_owned[i].scene = NULL;
      g_owned[i].touch = NULL;
      g_owned[i].ui = NULL;
    }
  {
    evt_ui *ui = evt_ui_get(scene, 0);
    if (ui) {
      if (evt_resolve()) evt_clear(ui);
      ui->used = 0;
    }
  }
  evt_anchor_del(scene);
}

static int evt_artmiss_has(const char *name) {
  for (int i = 0; i < g_nartmiss; i++)
    if (strcmp(g_artmiss[i], name) == 0) return 1;
  return 0;
}

static void evt_artmiss_add(const char *name) {
  if (g_nartmiss >= EVT_MAX_ARTMISS) return;
  snprintf(g_artmiss[g_nartmiss++], EVT_NAME_LEN, "%s", name);
}

static int evt_iconsub_noted(const char *name) {
  for (int i = 0; i < g_niconsub; i++)
    if (strcmp(g_iconsub[i], name) == 0) return 1;
  return 0;
}

static void evt_iconsub_add(const char *name) {
  if (g_niconsub >= EVT_MAX_ARTMISS) return;
  snprintf(g_iconsub[g_niconsub++], EVT_NAME_LEN, "%s", name);
}

// Fallback names are handed to the engine as std::string objects that must stay valid (the Frida script kept
// them in iconSubs/__jpEventMenuKeep forever). Cache one per name, like Frida.
#define EVT_MAX_SUBSTR 64
static struct {
  char name[EVT_NAME_LEN];
  evt_str str;
  int used;
} g_substr[EVT_MAX_SUBSTR];

static const void *evt_sub_string(const char *sub) {
  int slot = -1;
  for (int i = 0; i < EVT_MAX_SUBSTR; i++) {
    if (g_substr[i].used && strcmp(g_substr[i].name, sub) == 0) return g_substr[i].str.raw;
    if (!g_substr[i].used && slot < 0) slot = i;
  }
  if (slot >= 0) {
    g_substr[slot].used = 1;
    snprintf(g_substr[slot].name, EVT_NAME_LEN, "%s", sub);
    evt_str_make(&g_substr[slot].str, sub);
    return g_substr[slot].str.raw;
  }
  return NULL;  // 64 distinct stand-in names already: leave the original null (crash guard still applies below)
}

// ---- handlers ---------------------------------------------------------------------------------------------
int exvkr_h_evt_connect_result(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  int was_zero = scene && *(int32_t *)((char *)scene + EXVKR_SCENE_OFF(0x544)) == 0;
  exvkr_call_orig(c, evt_connect_result);
  if (was_zero && scene && (uint32_t)c->x[0] != 0) {
    int64_t now = evt_now_ms();
    int64_t last = 0;
    for (int i = 0; i < EVT_MAX_RELIST; i++)
      if (g_relist[i].scene == scene) last = g_relist[i].at;
    if (now - last >= 1500) {
      int slot = -1;
      for (int i = 0; i < EVT_MAX_RELIST; i++)
        if (g_relist[i].scene == scene) slot = i;
      if (slot < 0)
        for (int i = 0; i < EVT_MAX_RELIST; i++)
          if (!g_relist[i].scene) {
            slot = i;
            break;
          }
      if (slot >= 0) {
        g_relist[slot].scene = scene;
        g_relist[slot].at = now;
        *(uint8_t *)((char *)scene + EXVKR_SCENE_OFF(0x54c)) = 1;
        EXVKR_LOG("JP_EVENT_RELIST_AFTER_REPLY scene=%p", scene);
      }
    }
  }
  return 1;
}

int exvkr_h_evt_routine_connect(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  static void *p_refresh_wait;
  static int refresh_wait_tried;
  if (!p_refresh_wait && !refresh_wait_tried) {
    refresh_wait_tried = 1;
    p_refresh_wait = exvkr_sym("_ZN9GateScene13m_refreshWaitE");
  }
  evt_pending_expire();
  if (!evt_spcond()) return 0;  // Frida's installer would have thrown here and kept the original
  if (p_refresh_wait) *(int32_t *)p_refresh_wait = 0x7fffffff;
  if (evt_has_gate_rows()) return 1;
  if (scene && !evt_pending_find(scene)) evt_refresh_gate(scene);
  return 1;
}

int exvkr_h_evt_seal_routine(exvkr_ctx *c) {
  (void)c;
  if (!evt_spcond()) return 0;
  if (evt_has_gate_rows()) return 1;
  return 0;
}

int exvkr_h_evt_layout_list(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  if (evt_pending_find(scene)) {
    evt_pending_del(scene);
    EXVKR_LOG("JP_EVENT_REFRESH_LIST scene=%p", scene);
  }
  return 0;
}

int exvkr_h_evt_subheader_area(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  exvkr_call_orig(c, evt_subheader_area);
  if (!evt_resolve() || !scene) return 1;
  {
    void *layouts = p_get_layouts(scene);
    static const char *const names[2] = {"gate_seal_area_icon", "gate_another_world_icon"};
    if (layouts) {
      for (int i = 0; i < 2; i++) {
        evt_str str;
        void *layout;
        float x, y, w;
        evt_str_make(&str, names[i]);
        layout = p_get_layout(layouts, str.raw);
        evt_str_free(&str);
        if (!layout) continue;
        x = p_layout_x(layout) + p_layout_w(layout) / 2;
        y = p_layout_y(layout) + p_layout_h(layout) / 2;
        if (x == x && y == y && x > 0 && y >= 0 && x < 100000.0f && y < 100000.0f) {
          w = p_layout_w(layout);
          if (!(w == w) || !(w > 0 && w < 200)) w = 64;
          evt_anchor_set(scene, x, y, w);
          EXVKR_LOG("JP_EVENT_ANCHOR %s x=%.0f y=%.0f w=%.0f", names[i], x, y, w);
          break;
        }
      }
    }
    {
      evt_ui *ui = evt_ui_get(scene, 0);
      if (ui) evt_draw_header(ui);
    }
  }
  return 1;
}

int exvkr_h_evt_init_subheader(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  exvkr_call_orig(c, evt_init_subheader);
  if (!evt_resolve() || !scene) return 1;
  {
    evt_ui *ui = evt_ui_get(scene, 1);
    char groups[256];
    int off = 0;
    if (!ui) return 1;
    if (evt_read_menu("", &ui->menu)) {
      evt_close(ui);
      groups[0] = 0;
      for (int i = 0; i < ui->menu.n && off < (int)sizeof groups - 24; i++)
        off += snprintf(groups + off, sizeof groups - off, "%s%s:%d", i ? "," : "",
                        ui->menu.g[i].id, ui->menu.g[i].count);
      EXVKR_LOG("JP_EVENT_MENU_READY selected=%s groups=%s win=%dx%d",
                ui->menu.has_sel ? ui->menu.sel_id : "?", groups, p_width(), p_height());
    } else {
      EXVKR_LOG("JP_EVENT_MENU_ERROR readMenu");
    }
  }
  return 1;
}

int exvkr_h_evt_touch_began(exvkr_ctx *c) {
  void *scene = (void *)c->x[0], *touch = (void *)c->x[1], *event = (void *)c->x[2];
  // Device diagnosis (2026-11-18): the gate tap produced no JP_EVENT_MENU_OPEN. Print the same numbers
  // evt_claims compares for the first 12 gestures, so a miss (x/y outside hdr) is distinguishable from a
  // handler that is never called (no line at all).
  if (g_touch_log_began < 12) {
    evt_ui *dui = evt_ui_get(scene, 0);
    float dx = 0, dy = 0;
    int claim = 0;
    g_touch_log_began++;
    if (touch) evt_touch_point(touch, &dx, &dy);
    if (dui && (dui->open || evt_hit(&dui->hit, dx, dy))) claim = 1;
    if (dui)
      EXVKR_LOG("JP_EVENT_TOUCH x=%.0f y=%.0f ui=%p open=%d hdr=(%.0f,%.0f,%.0f,%.0f) claim=%d", dx, dy,
                (void *)dui, dui->open, dui->hit.x, dui->hit.y, dui->hit.w, dui->hit.h, claim);
    else
      EXVKR_LOG("JP_EVENT_TOUCH x=%.0f y=%.0f ui=(nil) open=0 hdr=(0,0,0,0) claim=0", dx, dy);
  }
  if (evt_resolve()) {
    evt_owned_del(scene, touch);
    {
      evt_ui *ui = evt_claims(scene, touch);
      if (ui) {
        evt_owned_add(scene, touch, ui);
        evt_stop_touch(event);
        c->x[0] = 1;
        return 1;
      }
    }
  }
  exvkr_call_orig(c, evt_touch_began);
  c->x[0] = (c->x[0] & 1) ? 1 : 0;
  return 1;
}

int exvkr_h_evt_touch_moved(exvkr_ctx *c) {
  void *scene = (void *)c->x[0], *touch = (void *)c->x[1], *event = (void *)c->x[2];
  if (evt_resolve() && evt_owned_find(scene, touch)) {
    evt_stop_touch(event);
    c->x[0] = 1;
    return 1;
  }
  exvkr_call_orig(c, evt_touch_moved);
  return 1;
}

int exvkr_h_evt_touch_ended(exvkr_ctx *c) {
  void *scene = (void *)c->x[0], *touch = (void *)c->x[1], *event = (void *)c->x[2];
  evt_owned *rec;
  if (!evt_resolve()) return 0;
  rec = evt_owned_find(scene, touch);
  if (g_touch_log_end < 12) {
    evt_ui *dui = rec ? (evt_ui *)rec->ui : NULL;
    g_touch_log_end++;
    EXVKR_LOG("JP_EVENT_TOUCH_END rec=%p used=%d enabled=%d", (void *)rec, dui ? dui->used : -1,
              scene ? (p_touch_enabled(scene) ? 1 : 0) : 0);
  }
  if (!rec) return 0;
  evt_stop_touch(event);
  {
    evt_ui *ui = (evt_ui *)rec->ui;
    float px, py;
    if (!ui || !ui->used || ui->scene != scene || !p_touch_enabled(scene)) return 1;
    evt_touch_point(touch, &px, &py);
    if (!ui->open && evt_hit(&ui->hit, px, py)) {
      if (ui->menu.n <= 0) {
        evt_menu m;
        if (evt_read_menu("", &m)) ui->menu = m;
      }
      evt_open(ui);
    } else if (ui->open) {
      int row = evt_row_find(ui, px, py);
      if (row >= 0)
        evt_choose(ui, row);
      else
        evt_close(ui);
    }
  }
  return 1;
}

int exvkr_h_evt_button_touch_ended(exvkr_ctx *c) {
  void *scene = (void *)c->x[0], *touch = (void *)c->x[1], *event = (void *)c->x[2];
  if (evt_resolve() && evt_owned_del(scene, touch)) {
    evt_stop_touch(event);
    c->x[0] = 1;
    return 1;
  }
  exvkr_call_orig(c, evt_button_touch_ended);
  c->x[0] = (c->x[0] & 1) ? 1 : 0;
  return 1;
}

int exvkr_h_evt_scene_invisible(exvkr_ctx *c) {
  evt_forget((void *)c->x[0]);
  return 0;
}

int exvkr_h_evt_scene_dtor(exvkr_ctx *c) {
  evt_forget((void *)c->x[0]);
  return 0;
}

int exvkr_h_evt_mission_connect(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  if (scene && *(int32_t *)((char *)scene + EXVKR_SCENE_OFF(0x610)) == 1)
    *(uint8_t *)((char *)scene + EXVKR_SCENE_OFF(0x69c)) = 1;
  return 0;
}

int exvkr_h_evt_layer_add_child(exvkr_ctx *c) {
  void *node = (void *)c->x[3];
  int id = (int)c->x[1], depth = (int)c->x[2];
  if (!node) {
    uint64_t key = ((uint64_t)(uint32_t)id << 32) | (uint32_t)depth;
    int seen = 0;
    for (int i = 0; i < g_nnullchild; i++)
      if (g_nullchild[i] == key) seen = 1;
    if (!seen) {
      if (g_nnullchild < EVT_MAX_NULLS) g_nullchild[g_nnullchild++] = key;
      EXVKR_LOG("JP_EVENT_NULL_CHILD layer=%d depth=%d", id, depth);
    }
    return 1;
  }
  exvkr_call_orig(c, evt_layer_add_child);
  return 1;
}

int exvkr_h_evt_batch_node(exvkr_ctx *c) {
  void *key = (void *)c->x[0], *loader = (void *)c->x[1];
  int layer = (int)c->x[2], depth = (int)c->x[3];
  unsigned flag = (unsigned)c->x[4];
  char name[EVT_NAME_LEN];
  int valid;
  static evt_str fallback;
  static int fallback_ready;
  if (!fallback_ready) {
    evt_str_make(&fallback, EVT_FALLBACK_NAME);
    fallback_ready = 1;
  }
  valid = evt_str_read(key, name, sizeof name);
  if (valid && name[0]) {
    void *node;
    c->x[0] = (uint64_t)key;
    c->x[1] = (uint64_t)loader;
    c->x[2] = (uint32_t)layer;
    c->x[3] = (uint32_t)depth;
    c->x[4] = flag;
    exvkr_call_orig(c, evt_batch_node);
    node = (void *)c->x[0];
    if (node) return 1;
  }
  if (valid) {
    const char *sub = exvkr_icon_fallback(name);
    const void *subkey = sub && sub[0] ? evt_sub_string(sub) : NULL;
    if (subkey) {
      void *node;
      c->x[0] = (uint64_t)subkey;
      c->x[1] = (uint64_t)loader;
      c->x[2] = (uint32_t)layer;
      c->x[3] = (uint32_t)depth;
      c->x[4] = flag;
      exvkr_call_orig(c, evt_batch_node);
      node = (void *)c->x[0];
      if (!evt_iconsub_noted(name)) {
        evt_iconsub_add(name);
        EXVKR_LOG("JP_EVENT_ICON_SUB \"%s\" -> \"%s\" node=%s", name, sub, node ? "ok" : "null");
      }
      if (node) return 1;
    }
  }
  {
    int fresh = 0;
    void *alt;
    if (valid && !evt_artmiss_has(name)) {
      evt_artmiss_add(name);
      fresh = 1;
      EXVKR_LOG("JP_EVENT_ART_MISS \"%s\" layer=%d depth=%d", name, layer, depth);
    }
    c->x[0] = (uint64_t)fallback.raw;
    c->x[1] = (uint64_t)loader;
    c->x[2] = (uint32_t)layer;
    c->x[3] = (uint32_t)depth;
    c->x[4] = flag;
    exvkr_call_orig(c, evt_batch_node);
    alt = (void *)c->x[0];
    if (fresh) EXVKR_LOG("JP_EVENT_BATCH_FALLBACK \"%s\" -> %s node=%s", name, EVT_FALLBACK_NAME,
                         alt ? "ok" : "null");
    return 1;
  }
}

int exvkr_h_evt_broken_piece(exvkr_ctx *c) {
  c->x[0] = 0;  // keep the "99 attempts remaining" Moogle overlay off fragment-trial tiles
  return 0;
}

static int evt_is_special_main_tab(void) {
  static int *p_main;
  if (!p_main) p_main = (int *)exvkr_sym("_ZN9GateScene22m_selectedMainTabIndexE");
  return p_main && *p_main == 3;
}

int exvkr_h_evt_subtab_lbl0(exvkr_ctx *c) {
  if (evt_is_special_main_tab()) c->x[1] = (uint64_t)(uintptr_t)"GATE_TAB_NAME_2_SUB_TAB_4";
  return 0;
}

int exvkr_h_evt_subtab_lbl1(exvkr_ctx *c) {
  if (evt_is_special_main_tab()) c->x[1] = (uint64_t)(uintptr_t)"GATE_TAB_NAME_2_SUB_TAB_5";
  return 0;
}

int exvkr_h_evt_subtab_lbl2(exvkr_ctx *c) {
  if (evt_is_special_main_tab()) c->x[1] = (uint64_t)(uintptr_t)"GATE_TAB_NAME_2";
  return 0;
}
