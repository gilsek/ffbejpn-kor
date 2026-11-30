// Hooks moved from build/frida/jp_summon_menu.js (sites/jp_summon_menu.json).
//
// JP summon season chooser: a box in the GachaTopScene sub-header opens a list of the engine's archive groups
// (LocalGameBridge.summonArchive -> android_game.summon_archive -> gacha_archive.menu), stores the choice and
// re-opens the summon list. Also fills the empty gacha detail sub-header title (GachaMst+0x28) and marks the
// narrow sub-header TagString::parse call so jp_talk_wrap (static: none) fits long titles.
//
// The Frida script's chooseSkin() is never called (skin stays undefined), so the panel always draws with
// GraphicUtils::fillRect; the sprite/frame-cache branch is dead code and was not ported.
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#define SUM_LAYER      101
#define SUM_Z          29000
#define SUM_ROW_H      34
#define SUM_HEADER_W   200
#define SUM_HEADER_H   50
#define SUM_DY_SPRITE  48.0f
#define SUM_DY_RECT    35.0f

#define SUM_MAX_SCENES 8
#define SUM_MAX_LABELS 20
#define SUM_MAX_NODES  96
#define SUM_MAX_ROWS   16
#define SUM_MAX_GROUPS 16
#define SUM_MAX_OWNED  64
#define SUM_MAX_TOUCHES 16

#define SUM_NAME_MAX   768
#define SUM_NAME_LEN   96

// ---- resolved game functions ------------------------------------------------------------------------------
typedef void *(*sum_rect_fn)(int, float, float, float, float, const void *, int, int, int);
typedef void *(*sum_label_fn)(void *, int, const void *, float, float, const void *, int, int, int);
typedef void (*sum_add_fn)(void *, int, int, void *);
typedef void (*sum_rm_fn)(void *, int, void *);
typedef void *(*sum_shared_fn)(void);
typedef uint8_t (*sum_bool_fn)(void *);
typedef int (*sum_int_fn)(void *);
typedef void (*sum_settab_fn)(void *, int);
typedef void (*sum_scroll_fn)(int, int, int, int);
typedef void (*sum_void_fn)(void *);
#ifndef __APPLE__
typedef int (*sum_gid_fn)(void *);
typedef const void *(*sum_gname_fn)(void *);
typedef void (*sum_setname_fn)(void *, void *);
#endif
typedef int (*sum_int0_fn)(void);

static sum_rect_fn p_rect;
static sum_label_fn p_label;
static sum_add_fn p_add;
static sum_rm_fn p_rm;
static sum_shared_fn p_layer;
static sum_bool_fn p_touch_enabled;
#ifndef __APPLE__
static sum_int_fn p_scene_state;
static sum_gid_fn p_gacha_id;
static sum_gname_fn p_detail_name;
static sum_setname_fn p_set_name;
#endif
static sum_settab_fn p_settab;
static sum_scroll_fn p_scroll;
static sum_void_fn p_refresh;
static sum_int0_fn p_width;
static sum_int0_fn p_height;
static int sum_state;  // 0 = unresolved, 1 = ready, -1 = disabled

#define SUM_SYM(var, type, name)                     \
  do {                                               \
    var = (type)exvkr_sym(name);                     \
    if (!var) {                                      \
      EXVKR_LOG("JP_SUMMON_MENU missing %s", name);  \
      sum_state = -1;                                \
      return 0;                                      \
    }                                                \
  } while (0)

static int sum_resolve(void) {
  if (sum_state) return sum_state > 0;
  sum_state = 1;
  SUM_SYM(p_layer, sum_shared_fn, "_ZN9GameLayer6sharedEv");
  SUM_SYM(p_add, sum_add_fn, "_ZN9GameLayer8addChildEiiPN7cocos2d4NodeE");
  SUM_SYM(p_rm, sum_rm_fn, "_ZN9GameLayer11removeChildEiPN7cocos2d4NodeE");
  SUM_SYM(p_rect, sum_rect_fn,
          "_ZN12GraphicUtils8fillRectEiffffRKN7cocos2d7Color3BEiib");
  SUM_SYM(p_label, sum_label_fn,
          "_ZN9GameScene14setStringLabelEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEffRKN7cocos2d7Color3BEiii");
  SUM_SYM(p_touch_enabled, sum_bool_fn, "_ZN9GameScene13isTouchEnableEv");
#ifndef __APPLE__
  SUM_SYM(p_scene_state, sum_int_fn, "_ZNK13GachaTopScene13getSceneStateEv");
#endif
  SUM_SYM(p_settab, sum_settab_fn, "_ZN13GachaTopScene6setTabENS_9GACHA_TABE");
  SUM_SYM(p_scroll, sum_scroll_fn, "_ZN9LayerUtil13setScrollPosYEiiii");
  SUM_SYM(p_refresh, sum_void_fn, "_ZN9GameScene24onCheckTouchFooterSummonEv");
  SUM_SYM(p_width, sum_int0_fn, "_ZN11CommonUtils11getWinWidthEv");
  SUM_SYM(p_height, sum_int0_fn, "_ZN11CommonUtils12getWinHeightEv");
#ifndef __APPLE__
  SUM_SYM(p_gacha_id, sum_gid_fn, "_ZNK8GachaMst10getGachaIdEv");
  SUM_SYM(p_detail_name, sum_gname_fn, "_ZNK14GachaDetailMst12getGachaNameEv");
  SUM_SYM(p_set_name, sum_setname_fn,
          "_ZN8GachaMst12setGachaNameENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
#endif
  EXVKR_LOG("JP_SUMMON_MENU installed");
  return 1;
}

// ---- libc++ std::string helpers ---------------------------------------------------------------------------
typedef union {
  uint64_t u[3];
  char raw[24];
} sum_str;

static void sum_str_make(sum_str *s, const char *v) { exvkr_str_init(s->raw, v ? v : ""); }
static void sum_str_free(sum_str *s) { exvkr_str_destroy(s->raw); }

// Read a libc++ std::string object into a C buffer. Returns 0 when the object is not usable.
static int sum_str_read(const void *p, char *out, size_t cap) {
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
static const uint8_t SUM_WHITE[3] = {255, 255, 255};
static const uint8_t SUM_BLACK[3] = {0, 0, 0};
static const uint8_t SUM_POPUP_BG[3] = {0, 17, 38};
static const uint8_t SUM_POPUP_BORDER[3] = {90, 135, 180};
static const uint8_t SUM_POPUP_SELECTED[3] = {22, 64, 105};

typedef struct {
  float x, y, w, h;
} sum_box;

// ---- menu (JSON from LocalGameBridge.summonArchive) -------------------------------------------------------
typedef struct {
  char id[48];
  char label[96];
  int count;
} sum_group;

typedef struct {
  int n;
  sum_group g[SUM_MAX_GROUPS];
  char sel_id[48];
  char sel_label[96];
} sum_menu;

typedef struct {
  long long id;
  char name[SUM_NAME_LEN];
} sum_name_ent;

static sum_name_ent g_names[SUM_NAME_MAX];
static int g_nnames;

static void sum_json_copy(const exvkr_json *j, char *out, size_t cap) {
  const char *s = exvkr_json_str(j, "");
  snprintf(out, cap, "%s", s ? s : "");
}

static int sum_name_lookup(int id) {
  for (int i = g_nnames - 1; i >= 0; i--)
    if (g_names[i].id == (long long)id) return i;
  return -1;
}

static void sum_name_add(long long id, const char *name) {
  if (!name || !name[0]) return;
  for (int i = 0; i < g_nnames; i++) {
    if (g_names[i].id == id) {
      snprintf(g_names[i].name, SUM_NAME_LEN, "%s", name);
      return;
    }
  }
  if (g_nnames >= SUM_NAME_MAX) return;
  g_names[g_nnames].id = id;
  snprintf(g_names[g_nnames].name, SUM_NAME_LEN, "%s", name);
  g_nnames++;
}

static int sum_parse_menu(const char *text, sum_menu *m) {
  exvkr_json *j = exvkr_json_parse(text);
  const exvkr_json *groups, *sel, *names;
  memset(m, 0, sizeof *m);
  if (!j) return 0;
  groups = exvkr_json_get(j, "groups");
  for (int i = 0; i < exvkr_json_len(groups) && m->n < SUM_MAX_GROUPS; i++) {
    const exvkr_json *g = exvkr_json_at(groups, i);
    sum_json_copy(exvkr_json_get(g, "id"), m->g[m->n].id, sizeof m->g[m->n].id);
    sum_json_copy(exvkr_json_get(g, "label"), m->g[m->n].label, sizeof m->g[m->n].label);
    m->g[m->n].count = (int)exvkr_json_num(exvkr_json_get(g, "count"), 0);
    m->n++;
  }
  sel = exvkr_json_get(j, "selected");
  sum_json_copy(exvkr_json_get(sel, "id"), m->sel_id, sizeof m->sel_id);
  sum_json_copy(exvkr_json_get(sel, "label"), m->sel_label, sizeof m->sel_label);
  names = exvkr_json_get(j, "names");
  for (int i = 0; i < exvkr_json_len(names); i++) {
    const char *key = exvkr_json_key_at(names, i);
    const char *val = exvkr_json_str(exvkr_json_at(names, i), NULL);
    if (key && val) sum_name_add(strtoll(key, NULL, 10), val);
  }
  exvkr_json_free(j);
  return 1;
}

static int sum_read_menu(const char *selection, sum_menu *m) {
  const char *args[1];
  char *text;
  int ok;
  args[0] = selection ? selection : "";
  text = exvkr_bridge("summonArchive", "(Ljava/lang/String;)Ljava/lang/String;", 1, args);
  if (!text) return 0;
  ok = sum_parse_menu(text, m);
  free(text);
  return ok;
}

// ---- scene UI state ---------------------------------------------------------------------------------------
typedef struct {
  char key[16];
  void *node;
} sum_label_slot;

typedef struct {
  int used;
  void *scene;
  int open;
  sum_box header;
  sum_label_slot labels[SUM_MAX_LABELS];
  void *nodes[SUM_MAX_NODES];
  int nnodes;
  sum_box rows[SUM_MAX_ROWS];
  int nrows;
  sum_menu menu;
} sum_ui;

static sum_ui g_ui[SUM_MAX_SCENES];

typedef struct {
  void *scene, *touch;
  int ended;
} sum_owned;

static sum_owned g_owned[SUM_MAX_OWNED];

static sum_ui *sum_ui_get(void *scene, int create) {
  if (!scene) return NULL;
  for (int i = 0; i < SUM_MAX_SCENES; i++)
    if (g_ui[i].used && g_ui[i].scene == scene) return &g_ui[i];
  if (!create) return NULL;
  for (int i = 0; i < SUM_MAX_SCENES; i++) {
    if (!g_ui[i].used) {
      memset(&g_ui[i], 0, sizeof g_ui[i]);
      g_ui[i].used = 1;
      g_ui[i].scene = scene;
      return &g_ui[i];
    }
  }
  return NULL;
}

static int sum_header_x(void) { return p_width() - 110; }

static void sum_push_node(sum_ui *ui, void *node) {
  if (ui->nnodes < SUM_MAX_NODES) ui->nodes[ui->nnodes++] = node;
}

static sum_label_slot *sum_label_slot_get(sum_ui *ui, const char *key) {
  if (!key || !key[0]) return NULL;
  for (int i = 0; i < SUM_MAX_LABELS; i++)
    if (ui->labels[i].key[0] && strcmp(ui->labels[i].key, key) == 0) return &ui->labels[i];
  for (int i = 0; i < SUM_MAX_LABELS; i++)
    if (!ui->labels[i].key[0]) {
      snprintf(ui->labels[i].key, sizeof ui->labels[i].key, "%s", key);
      return &ui->labels[i];
    }
  return NULL;
}

static void sum_label_draw(sum_ui *ui, const char *key, const char *text, float x, float y, int size, int depth) {
  sum_label_slot *s = sum_label_slot_get(ui, key);
  if (!s) return;
  if (s->node) {
    p_rm(p_layer(), SUM_LAYER, s->node);
    s->node = NULL;
  }
  if (!text || !text[0]) return;
  {
    sum_str str;
    sum_str_make(&str, text);
    s->node = p_label(ui->scene, SUM_LAYER, str.raw, x, y, SUM_WHITE, 1, size, depth);
    sum_str_free(&str);
  }
}

static void sum_clear(sum_ui *ui) {
  if (p_layer && p_rm) {
    void *layer = p_layer();
    for (int i = 0; i < ui->nnodes; i++)
      if (ui->nodes[i]) p_rm(layer, SUM_LAYER, ui->nodes[i]);
    for (int i = 0; i < SUM_MAX_LABELS; i++)
      if (ui->labels[i].node) p_rm(layer, SUM_LAYER, ui->labels[i].node);
  }
  ui->nnodes = 0;
  for (int i = 0; i < SUM_MAX_LABELS; i++) {
    ui->labels[i].key[0] = 0;
    ui->labels[i].node = NULL;
  }
  ui->nrows = 0;
}

static sum_box sum_panel(sum_ui *ui, float x, float y, float w, float h, int depth) {
  sum_box b = {x, y, w, h};
  sum_push_node(ui, p_rect(SUM_LAYER, x - w / 2, y - h / 2, w, h, SUM_BLACK, depth, 220, 0));
  return b;
}

static void sum_draw_header(sum_ui *ui) {
  char text[160];
  float x = (float)sum_header_x();
  ui->header = sum_panel(ui, x, 188, SUM_HEADER_W, SUM_HEADER_H, SUM_Z + 5);
  ui->header.x = x;
  ui->header.y = 188 + SUM_DY_SPRITE;
  ui->header.w = SUM_HEADER_W + 20;
  ui->header.h = SUM_HEADER_H + 30;
  snprintf(text, sizeof text, "%s  \xE2\x96\xBC", ui->menu.sel_label);
  sum_label_draw(ui, "header", text, x - SUM_HEADER_W / 2 + 16, 188, 20, SUM_Z + 6);
}

static int sum_hit(const sum_box *b, float px, float py) {
  return b && fabsf(px - b->x) <= b->w / 2 && fabsf(py - b->y) <= b->h / 2;
}

static void sum_touch_point(void *t, float *x, float *y) {
  *x = *(const float *)((const char *)t + 0x34);
  *y = *(const float *)((const char *)t + 0x38);
}

static void sum_stop_touch(void *e) {
  if (e) *(uint8_t *)((char *)e + 0x28) = 1;
}

static void sum_close(sum_ui *ui) {
  ui->open = 0;
  ui->nrows = 0;
  sum_clear(ui);
  sum_draw_header(ui);
}

static void sum_open(sum_ui *ui) {
  int n = ui->menu.n;
  float left, top, list_h;
  sum_clear(ui);
  ui->open = 1;
  sum_push_node(ui, p_rect(SUM_LAYER, 0, 0, (float)p_width(), (float)p_height(), SUM_BLACK, SUM_Z, 150, 0));
  sum_draw_header(ui);
  left = (float)sum_header_x() - SUM_HEADER_W / 2;
  top = 188 + SUM_HEADER_H / 2;
  list_h = (float)(n * SUM_ROW_H);
  sum_push_node(ui, p_rect(SUM_LAYER, left - 1, top - 1, SUM_HEADER_W + 2, list_h + 2, SUM_POPUP_BORDER,
                          SUM_Z + 2, 255, 0));
  sum_push_node(ui, p_rect(SUM_LAYER, left, top, SUM_HEADER_W, list_h, SUM_POPUP_BG, SUM_Z + 3, 255, 0));
  for (int i = 0; i < n; i++) {
    char key[16], text[160];
    float y = top + SUM_ROW_H * (i + 0.5f);
    int selected = strcmp(ui->menu.g[i].id, ui->menu.sel_id) == 0;
    if (selected)
      sum_push_node(ui, p_rect(SUM_LAYER, left, top + SUM_ROW_H * i, SUM_HEADER_W, SUM_ROW_H, SUM_POPUP_SELECTED,
                              SUM_Z + 3, 255, 0));
    snprintf(key, sizeof key, "choice%d", i);
    snprintf(text, sizeof text, "%s%s (%d)", selected ? "\xE2\x96\xB6 " : "", ui->menu.g[i].label,
             ui->menu.g[i].count);
    sum_label_draw(ui, key, text, left + 12, y - 12, 17, SUM_Z + 4);
    if (i < SUM_MAX_ROWS) {
      ui->rows[i].x = (float)sum_header_x();
      ui->rows[i].y = y + SUM_DY_RECT;
      ui->rows[i].w = SUM_HEADER_W;
      ui->rows[i].h = SUM_ROW_H;
    }
  }
  ui->nrows = n < SUM_MAX_ROWS ? n : SUM_MAX_ROWS;
}

static int sum_row_find(sum_ui *ui, float px, float py) {
  for (int i = 0; i < ui->nrows; i++)
    if (sum_hit(&ui->rows[i], px, py)) return i;
  return -1;
}

// ---- touch claim bookkeeping (summon owns GameScene onTouch*/onTouches*) ------------------------------------
static sum_owned *sum_owned_find(void *scene, void *touch) {
  if (!scene || !touch) return NULL;
  for (int i = 0; i < SUM_MAX_OWNED; i++)
    if (g_owned[i].scene == scene && g_owned[i].touch == touch) return &g_owned[i];
  return NULL;
}

static void sum_owned_del(void *scene, void *touch) {
  if (!scene || !touch) return;
  for (int i = 0; i < SUM_MAX_OWNED; i++)
    if (g_owned[i].scene == scene && g_owned[i].touch == touch) {
      g_owned[i].scene = NULL;
      g_owned[i].touch = NULL;
      g_owned[i].ended = 0;
    }
}

static void sum_owned_add(void *scene, void *touch) {
  if (!scene || !touch) return;
  sum_owned_del(scene, touch);
  for (int i = 0; i < SUM_MAX_OWNED; i++)
    if (!g_owned[i].scene) {
      g_owned[i].scene = scene;
      g_owned[i].touch = touch;
      g_owned[i].ended = 0;
      return;
    }
}

static sum_ui *sum_claim(void *scene, void *touch) {
  sum_ui *ui = sum_ui_get(scene, 0);
  float px, py;
  if (!ui || !touch) return NULL;
  sum_touch_point(touch, &px, &py);
  return (ui->open || sum_hit(&ui->header, px, py)) ? ui : NULL;
}

static int sum_claim_gesture(void *scene, void *touch, void *event) {
  sum_owned_del(scene, touch);  // JS: owned.delete() before the claim test (Touch objects are reused)
  if (!sum_claim(scene, touch)) return 0;
  sum_owned_add(scene, touch);
  sum_stop_touch(event);
  return 1;
}

#ifdef __APPLE__
static int sum_top_state(void *scene) {
  return scene ? *(const int32_t *)((const char *)scene + EXVKR_SCENE_OFF(0x580)) : -1;
}
static int sum_mst_id(void *mst) {
  return mst ? *(const int32_t *)((const char *)mst + 0x24) : 0;
}
static const void *sum_detail_name(void *detail) {
  return detail ? (const char *)detail + 0x50 : NULL;
}
static void sum_set_mst_name(void *mst, const char *name) {
  if (mst && name) exvkr_str_assign((char *)mst + 0x28, name);
}
#else
static int sum_top_state(void *scene) { return p_scene_state(scene); }
static int sum_mst_id(void *mst) { return p_gacha_id(mst); }
static const void *sum_detail_name(void *detail) { return p_detail_name(detail); }
static void sum_set_mst_name(void *mst, const char *name) {
  // setGachaName takes the string by value: the callee owns (and destroys) the temporary.
  sum_str str;
  sum_str_make(&str, name);
  p_set_name(mst, str.raw);
}
#endif

static int sum_end_logic(void *scene, void *touch, void *event) {
  sum_owned *o = sum_owned_find(scene, touch);
  sum_ui *ui;
  float px, py;
  if (!o) return 0;
  sum_stop_touch(event);
  if (o->ended) return 1;
  o->ended = 1;
  ui = sum_ui_get(scene, 0);
  if (!ui || !p_touch_enabled(scene) || sum_top_state(scene) != 2) return 1;
  sum_touch_point(touch, &px, &py);
  if (!ui->open && sum_hit(&ui->header, px, py)) {
    sum_menu m;
    if (sum_read_menu("", &m)) ui->menu = m;
    sum_open(ui);
  } else if (ui->open) {
    int row = sum_row_find(ui, px, py);
    if (row >= 0) {
      sum_menu m;
      sum_group g = ui->menu.g[row];
      if (sum_read_menu(g.id, &m)) {
        ui->menu = m;
        sum_close(ui);
        p_settab(ui->scene, 0);
        for (int tab = 0; tab < 3; tab++) p_scroll(700, tab, 0, 0);
        p_refresh(ui->scene);
        EXVKR_LOG("JP_SUMMON_GROUP_SELECTED %s", g.id);
      } else {
        EXVKR_LOG("JP_SUMMON_GROUP_ERROR select %s", g.id);
      }
    } else {
      sum_close(ui);
    }
  }
  return 1;
}

static int sum_vector_touches(void *v, void **out, int cap) {
  const char *begin, *end;
  long n;
  int count = 0;
  if (!v) return 0;
  begin = *(const char *const *)v;
  end = *(const char *const *)((const char *)v + 8);
  n = end - begin;
  if (!begin || n < 0 || n > 128 || (n % 8) != 0) return 0;
  for (long off = 0; off < n && count < cap; off += 8)
    out[count++] = *(void *const *)(begin + off);
  return count;
}

// ---- gacha detail title -----------------------------------------------------------------------------------
static void sum_gacha_title(void *scene, uint32_t master_offset, uint32_t detail_offset) {
  void *mst, *detail;
  char name[256];
  int id;
  if (!sum_resolve() || !scene) return;
  mst = *(void **)((char *)scene + master_offset);
  if (!mst) return;
  id = sum_mst_id(mst);
  detail = *(void **)((char *)scene + detail_offset);
  if (!detail) detail = *(void **)((char *)scene + detail_offset + 8);
  name[0] = 0;
  if (detail) sum_str_read(sum_detail_name(detail), name, sizeof name);
  if (!name[0]) {
    if (sum_name_lookup(id) < 0) {
      sum_menu tmp;
      if (sum_read_menu("", &tmp)) (void)tmp;
    }
    {
      int at = sum_name_lookup(id);
      if (at >= 0) snprintf(name, sizeof name, "%s", g_names[at].name);
    }
  }
  if (!name[0]) {
    EXVKR_LOG("JP_GACHA_TITLE_MISSING id=%d", id);
    return;
  }
  sum_set_mst_name(mst, name);
  EXVKR_LOG("JP_GACHA_TITLE id=%d name=%s", id, name);
}

// ---- handlers ---------------------------------------------------------------------------------------------
int exvkr_h_sum_title_pay(exvkr_ctx *c) {
  sum_gacha_title((void *)c->x[0], EXVKR_SCENE_OFF(0x5a0), EXVKR_SCENE_OFF(0x5b0));
  return 0;
}

int exvkr_h_sum_title_detail(exvkr_ctx *c) {
  sum_gacha_title((void *)c->x[0], EXVKR_SCENE_OFF(0x550), EXVKR_SCENE_OFF(0x558));
  return 0;
}

int exvkr_h_sum_title_box(exvkr_ctx *c) {
  sum_gacha_title((void *)c->x[0], EXVKR_SCENE_OFF(0x558), EXVKR_SCENE_OFF(0x560));
  return 0;
}

int exvkr_h_sum_title_ticket(exvkr_ctx *c) {
  sum_gacha_title((void *)c->x[0], EXVKR_SCENE_OFF(0x548), EXVKR_SCENE_OFF(0x550));
  return 0;
}

// setSubHeaderUiLabel wrappers: mark the TagString::parse call inside the narrow sub-header bar.
static int sum_subheader_wrap(exvkr_ctx *c, uintptr_t orig) {
  exvkr_in_gacha_subheader = 1;
  exvkr_call_orig_abs(c, exvkr_base() + orig);
  exvkr_in_gacha_subheader = 0;
  return 1;
}

int exvkr_h_sum_subheader_pay(exvkr_ctx *c) {
  return sum_subheader_wrap(c, EXVKR_ORIG_sum_subheader_pay);
}

int exvkr_h_sum_subheader_detail(exvkr_ctx *c) {
  return sum_subheader_wrap(c, EXVKR_ORIG_sum_subheader_detail);
}

int exvkr_h_sum_subheader_confirm(exvkr_ctx *c) {
  return sum_subheader_wrap(c, EXVKR_ORIG_sum_subheader_confirm);
}

int exvkr_h_sum_subheader_ticket(exvkr_ctx *c) {
  return sum_subheader_wrap(c, EXVKR_ORIG_sum_subheader_ticket);
}

// GachaTopScene::initSubHeader onLeave: read the archive table once and log the window/selection.
int exvkr_h_sum_top_subheader(exvkr_ctx *c) {
  exvkr_call_orig(c, sum_top_subheader);
  if (sum_resolve() && g_nnames == 0) {
    sum_menu m;
    if (sum_read_menu("", &m))
      EXVKR_LOG("JP_SUMMON_3TAB_READY count=%d win=%dx%d selected=%s", g_nnames, p_width(), p_height(),
                m.sel_id);
  }
  return 1;
}

int exvkr_h_sum_touch_ended(exvkr_ctx *c) {
  if (!sum_resolve()) return 0;
  if (!sum_end_logic((void *)c->x[0], (void *)c->x[1], (void *)c->x[2])) return 0;
  c->x[0] = 1;
  return 1;
}

int exvkr_h_sum_touch_began(exvkr_ctx *c) {
  if (!sum_resolve()) return 0;
  if (sum_claim_gesture((void *)c->x[0], (void *)c->x[1], (void *)c->x[2])) {
    c->x[0] = 1;
    return 1;
  }
  exvkr_call_orig(c, sum_touch_began);
  c->x[0] = (c->x[0] & 1) ? 1 : 0;
  return 1;
}

int exvkr_h_sum_touch_moved(exvkr_ctx *c) {
  if (!sum_resolve()) return 0;
  if (sum_owned_find((void *)c->x[0], (void *)c->x[1])) {
    sum_stop_touch((void *)c->x[2]);
    c->x[0] = 1;
    return 1;
  }
  exvkr_call_orig(c, sum_touch_moved);
  c->x[0] = (c->x[0] & 1) ? 1 : 0;
  return 1;
}

int exvkr_h_sum_touch_cancelled(exvkr_ctx *c) {
  void *scene = (void *)c->x[0], *touch = (void *)c->x[1];
  if (!sum_resolve()) return 0;
  if (sum_owned_find(scene, touch)) {
    sum_owned_del(scene, touch);
    sum_stop_touch((void *)c->x[2]);
    return 1;
  }
  exvkr_call_orig(c, sum_touch_cancelled);
  return 1;
}

int exvkr_h_sum_touches_began(exvkr_ctx *c) {
  void *touches[SUM_MAX_TOUCHES];
  int n, claimed = 0;
  if (!sum_resolve()) return 0;
  n = sum_vector_touches((void *)c->x[1], touches, SUM_MAX_TOUCHES);
  for (int i = 0; i < n; i++)
    if (sum_claim_gesture((void *)c->x[0], touches[i], (void *)c->x[2])) claimed = 1;
  if (claimed) return 1;
  exvkr_call_orig(c, sum_touches_began);
  return 1;
}

int exvkr_h_sum_touches_moved(exvkr_ctx *c) {
  void *touches[SUM_MAX_TOUCHES];
  int n, mine = 0;
  if (!sum_resolve()) return 0;
  n = sum_vector_touches((void *)c->x[1], touches, SUM_MAX_TOUCHES);
  for (int i = 0; i < n; i++)
    if (sum_owned_find((void *)c->x[0], touches[i])) mine = 1;
  if (mine) {
    sum_stop_touch((void *)c->x[2]);
    return 1;
  }
  exvkr_call_orig(c, sum_touches_moved);
  return 1;
}

int exvkr_h_sum_touches_ended(exvkr_ctx *c) {
  void *touches[SUM_MAX_TOUCHES];
  int n, mine = 0;
  if (!sum_resolve()) return 0;
  n = sum_vector_touches((void *)c->x[1], touches, SUM_MAX_TOUCHES);
  for (int i = 0; i < n; i++)
    if (sum_owned_find((void *)c->x[0], touches[i])) mine = 1;
  if (mine) {
    sum_stop_touch((void *)c->x[2]);
    for (int i = 0; i < n; i++)
      if (sum_owned_find((void *)c->x[0], touches[i]))
        sum_end_logic((void *)c->x[0], touches[i], (void *)c->x[2]);
    return 1;
  }
  exvkr_call_orig(c, sum_touches_ended);
  return 1;
}

int exvkr_h_sum_scene_invisible(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  sum_ui *ui;
  for (int i = 0; i < SUM_MAX_OWNED; i++)
    if (g_owned[i].scene == scene) {
      g_owned[i].scene = NULL;
      g_owned[i].touch = NULL;
      g_owned[i].ended = 0;
    }
  ui = sum_ui_get(scene, 0);
  if (ui) {
    if (sum_resolve()) sum_clear(ui);
    ui->used = 0;
  }
  return 0;
}

int exvkr_h_sum_scene_dtor(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  for (int i = 0; i < SUM_MAX_OWNED; i++)
    if (g_owned[i].scene == scene) {
      g_owned[i].scene = NULL;
      g_owned[i].touch = NULL;
      g_owned[i].ended = 0;
    }
  sum_ui *ui = sum_ui_get(scene, 0);
  if (ui) ui->used = 0;  // Frida only drops the map entry here (onSceneInvisible cleared it)
  return 0;
}
