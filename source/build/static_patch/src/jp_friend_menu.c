// Companion category selector overlay on FriendSuggestScene (Android + iOS static patch).
//
// Reads <exvius>/friend_menu.json written by jp_friends.py (categories, selected group, un-added
// unit counts), draws a sub-header dropdown button and popup list, writes the user's selection to
// <exvius>/friend_cat.txt, and triggers FriendSuggestRequest on FriendSuggestScene.
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#define FRD_LAYER 101
#define FRD_Z 29000
#define FRD_DY_SPRITE 48.0f
#define FRD_DY_RECT 35.0f
#define FRD_ROW_H 30.0f
#define FRD_LIST_W 200.0f
#define FRD_HEADER_W 175.0f
#define FRD_HEADER_H 30.0f

#define FRD_MAX_GROUPS 16
#define FRD_MAX_NODES 64
#define FRD_MAX_LABELS 24
#define FRD_MAX_UIS 4
#define FRD_MAX_OWNED 16
#define FRD_NAME_LEN 96

#ifdef __APPLE__
#define FRD_OFF_CONNECTING 0x344
#define FRD_OFF_STATE 0x544
#else
#define FRD_OFF_CONNECTING 0x38c
#define FRD_OFF_STATE 0x5ac
#endif

// ---- symbol resolution ------------------------------------------------------------------------------------
typedef void *(*frd_shared_fn)(void);
typedef void (*frd_rm_fn)(void *, int, void *);
typedef void *(*frd_rect_fn)(int, float, float, float, float, const uint8_t *, int, int, int);
typedef void *(*frd_label_fn)(void *, int, const void *, float, float, const uint8_t *, int, int, int);
typedef int (*frd_bool_fn)(void *);
typedef int (*frd_int0_fn)(void);

static frd_shared_fn p_layer;
static frd_rm_fn p_rm;
static frd_rect_fn p_rect;
static frd_label_fn p_label;
static frd_bool_fn p_touch_enabled;
static frd_int0_fn p_width;
static frd_int0_fn p_height;
static int g_frd_state;  // 0 = unresolved, 1 = ready, -1 = disabled

#define FRD_SYM(var, type, name)                     \
  do {                                               \
    var = (type)exvkr_sym(name);                     \
    if (!var) {                                      \
      EXVKR_LOG("JP_FRIEND_MENU missing %s", name);  \
      g_frd_state = -1;                              \
      return 0;                                      \
    }                                                \
  } while (0)

static int frd_resolve(void) {
  if (g_frd_state) return g_frd_state > 0;
  g_frd_state = 1;
  FRD_SYM(p_layer, frd_shared_fn, "_ZN9GameLayer6sharedEv");
  FRD_SYM(p_rm, frd_rm_fn, "_ZN9GameLayer11removeChildEiPN7cocos2d4NodeE");
  FRD_SYM(p_rect, frd_rect_fn, "_ZN12GraphicUtils8fillRectEiffffRKN7cocos2d7Color3BEiib");
  FRD_SYM(p_label, frd_label_fn,
          "_ZN9GameScene14setStringLabelEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEffRKN7cocos2d7Color3BEiii");
  FRD_SYM(p_touch_enabled, frd_bool_fn, "_ZN9GameScene13isTouchEnableEv");
  FRD_SYM(p_width, frd_int0_fn, "_ZN11CommonUtils11getWinWidthEv");
  FRD_SYM(p_height, frd_int0_fn, "_ZN11CommonUtils12getWinHeightEv");
  EXVKR_LOG("JP_FRIEND_MENU installed");
  return 1;
}

typedef void *(*frd_new_fn)(size_t);
typedef void (*frd_ctor_fn)(void *);
typedef void (*frd_php_fn)(void *, void *);

static frd_new_fn p_znew;
static frd_ctor_fn p_req_ctor;
static frd_php_fn p_access_php;
static int g_refresh_state;

static int frd_refresh_resolve(void) {
  if (g_refresh_state) return g_refresh_state > 0;
  g_refresh_state = -1;
#ifdef __APPLE__
  p_znew = (frd_new_fn)dlsym(RTLD_DEFAULT, "_Znwm");
#else
  {
    void *cxx = dlopen("libc++_shared.so", RTLD_NOW | RTLD_NOLOAD);
    p_znew = cxx ? (frd_new_fn)dlsym(cxx, "_Znwm") : NULL;
    if (!p_znew) p_znew = (frd_new_fn)dlsym(RTLD_DEFAULT, "_Znwm");
  }
#endif
  p_req_ctor = (frd_ctor_fn)exvkr_sym("_ZN20FriendSuggestRequestC1Ev");
  p_access_php = (frd_php_fn)exvkr_sym("_ZN9GameScene9accessPhpEP11RequestData");
  if (!p_znew || !p_req_ctor || !p_access_php) {
    EXVKR_LOG("JP_FRIEND_REFRESH_ERROR missing new=%p ctor=%p php=%p",
              (void *)p_znew, (void *)p_req_ctor, (void *)p_access_php);
    return 0;
  }
  g_refresh_state = 1;
  return 1;
}

// ---- libc++ std::string helper ----------------------------------------------------------------------------
typedef union {
  uint64_t u[3];
  char raw[24];
} frd_str;

// ---- colors / types ---------------------------------------------------------------------------------------
static const uint8_t FRD_WHITE[3] = {255, 255, 255};
static const uint8_t FRD_BLACK[3] = {0, 0, 0};
static const uint8_t FRD_POPUP_BG[3] = {0, 17, 38};
static const uint8_t FRD_POPUP_BORDER[3] = {90, 135, 180};
static const uint8_t FRD_POPUP_SELECTED[3] = {22, 64, 105};

typedef struct {
  float x, y, w, h;
} frd_box;

typedef struct {
  char id[48];
  char label[FRD_NAME_LEN];
  int count;
} frd_group;

typedef struct {
  int n;
  frd_group g[FRD_MAX_GROUPS];
  char sel_id[48];
  char sel_label[FRD_NAME_LEN];
} frd_menu;

typedef struct {
  char key[16];
  void *node;
} frd_lbl;

typedef struct {
  int used;
  void *scene;
  int open;
  uint8_t was_connecting;
  frd_menu menu;
  frd_box header;
  frd_box hit;
  void *header_border;
  void *header_bg;
  void *nodes[FRD_MAX_NODES];
  int nnodes;
  frd_lbl labels[FRD_MAX_LABELS];
  frd_box rows[FRD_MAX_GROUPS];
  int nrows;
} frd_ui;

typedef struct {
  void *scene;
  void *touch;
  void *ui;
} frd_owned;

static frd_ui g_uis[FRD_MAX_UIS];
static frd_owned g_owned[FRD_MAX_OWNED];

static frd_ui *frd_ui_get(void *scene, int create) {
  if (!scene) return NULL;
  for (int i = 0; i < FRD_MAX_UIS; i++)
    if (g_uis[i].used && g_uis[i].scene == scene) return &g_uis[i];
  if (!create) return NULL;
  for (int i = 0; i < FRD_MAX_UIS; i++)
    if (!g_uis[i].used) {
      memset(&g_uis[i], 0, sizeof g_uis[i]);
      g_uis[i].used = 1;
      g_uis[i].scene = scene;
      return &g_uis[i];
    }
  return NULL;
}

// ---- shared file I/O (<exvius>/friend_menu.json & friend_cat.txt) -----------------------------------------
static int frd_data_path(const char *name, char *out, size_t cap) {
  const char *dir = exvkr_exvius_dir();
  size_t dlen;
  int n;
  if (!dir || !dir[0] || !name) return 0;
  dlen = strlen(dir);
  n = snprintf(out, cap, (dir[dlen - 1] == '/') ? "%s%s" : "%s/%s", dir, name);
  return n > 0 && (size_t)n < cap;
}

static void frd_json_copy(const exvkr_json *j, char *out, size_t cap) {
  const char *s = exvkr_json_str(j, "");
  snprintf(out, cap, "%s", s ? s : "");
}

static void frd_default_menu(frd_menu *m) {
  static const struct {
    const char *id;
    const char *label;
    int count;
  } defs[] = {
      {"nvp", "NV+ \xEC\xA0\x84\xEC\xB2\xB4", 144},
      {"ffbe12", "FFBE 1~2\xEB\xB6\x80", 41},
      {"ffbe35", "FFBE 3~5\xEB\xB6\x80", 51},
      {"ffbe_etc", "FFBE \xEA\xB8\xB0\xED\x83\x80", 98},
      {"ff1_5", "FF 1~5", 54},
      {"ff6_7", "FF 6~7", 45},
      {"ff8_9", "FF 8~9", 30},
      {"ff10", "FF 10", 24},
      {"ff11_13", "FF 11~13", 32},
      {"ff14_t0", "FF 14~16\xC2\xB7""FFT\xC2\xB7\xEC\x98\x81\xEC\x8B\x9D", 38},
      {"collab", "\xEC\xBD\x9C\xEB\x9D\xBC\xEB\xB3\xB4\xC2\xB7\xEC\x99\xB8\xEC\xA0\x84", 106},
  };
  int n = (int)(sizeof defs / sizeof defs[0]);
  memset(m, 0, sizeof *m);
  if (n > FRD_MAX_GROUPS) n = FRD_MAX_GROUPS;
  m->n = n;
  for (int i = 0; i < n; i++) {
    snprintf(m->g[i].id, sizeof m->g[i].id, "%s", defs[i].id);
    snprintf(m->g[i].label, sizeof m->g[i].label, "%s", defs[i].label);
    m->g[i].count = defs[i].count;
  }
  snprintf(m->sel_id, sizeof m->sel_id, "%s", defs[0].id);
  snprintf(m->sel_label, sizeof m->sel_label, "%s", defs[0].label);
}

static int frd_read_menu(frd_menu *m) {
  char path[512];
  char *text;
  exvkr_json *j;
  const exvkr_json *groups;
  frd_default_menu(m);
  if (!frd_data_path("friend_menu.json", path, sizeof path)) return 0;
  text = exvkr_read_file(path, NULL);
  if (!text) return 0;
  j = exvkr_json_parse(text);
  free(text);
  if (!j) return 0;
  groups = exvkr_json_get(j, "groups");
  if (exvkr_json_len(groups) > 0) {
    m->n = 0;
    for (int i = 0; i < exvkr_json_len(groups) && m->n < FRD_MAX_GROUPS; i++) {
      const exvkr_json *g = exvkr_json_at(groups, i);
      frd_json_copy(exvkr_json_get(g, "id"), m->g[m->n].id, sizeof m->g[m->n].id);
      frd_json_copy(exvkr_json_get(g, "label"), m->g[m->n].label, sizeof m->g[m->n].label);
      m->g[m->n].count = (int)exvkr_json_num(exvkr_json_get(g, "count"), 0);
      m->n++;
    }
    frd_json_copy(exvkr_json_get(j, "selected"), m->sel_id, sizeof m->sel_id);
    frd_json_copy(exvkr_json_get(j, "selected_label"), m->sel_label, sizeof m->sel_label);
    if (!m->sel_id[0] && m->n > 0) snprintf(m->sel_id, sizeof m->sel_id, "%s", m->g[0].id);
    if (!m->sel_label[0]) {
      for (int i = 0; i < m->n; i++) {
        if (strcmp(m->g[i].id, m->sel_id) == 0) {
          snprintf(m->sel_label, sizeof m->sel_label, "%s", m->g[i].label);
          break;
        }
      }
      if (!m->sel_label[0] && m->n > 0) snprintf(m->sel_label, sizeof m->sel_label, "%s", m->g[0].label);
    }
    exvkr_json_free(j);
    return 1;
  }
  exvkr_json_free(j);
  return 0;
}

static int frd_write_cat(const char *cat_id) {
  char final_path[512];
  char tmp_path[512];
  size_t len, off = 0;
  int fd;
  if (!cat_id || !cat_id[0]) return 0;
  if (!frd_data_path("friend_cat.txt", final_path, sizeof final_path)) return 0;
  if (!frd_data_path(".friend_cat.tmp", tmp_path, sizeof tmp_path)) return 0;
  len = strlen(cat_id);
  fd = open(tmp_path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
  if (fd < 0) return 0;
  while (off < len) {
    ssize_t w = write(fd, cat_id + off, len - off);
    if (w < 0) {
      if (errno == EINTR) continue;
      close(fd);
      unlink(tmp_path);
      return 0;
    }
    off += (size_t)w;
  }
  if (close(fd) != 0) {
    unlink(tmp_path);
    return 0;
  }
  if (rename(tmp_path, final_path) != 0) {
    unlink(tmp_path);
    return 0;
  }
  return 1;
}

// ---- drawing ----------------------------------------------------------------------------------------------
static void frd_push_node(frd_ui *ui, void *n) {
  if (!n) return;
  if (ui->nnodes < FRD_MAX_NODES)
    ui->nodes[ui->nnodes++] = n;
  else
    p_rm(p_layer(), FRD_LAYER, n);
}

static void frd_label_draw(frd_ui *ui, const char *key, const char *text, float x, float y, int size, int depth) {
  void *layer = p_layer();
  int slot = -1;
  for (int i = 0; i < FRD_MAX_LABELS; i++) {
    if (ui->labels[i].node && strcmp(ui->labels[i].key, key) == 0) {
      p_rm(layer, FRD_LAYER, ui->labels[i].node);
      ui->labels[i].node = NULL;
      slot = i;
      break;
    }
    if (slot < 0 && !ui->labels[i].node) slot = i;
  }
  if (!text || !text[0] || slot < 0) return;
  {
    frd_str s;
    exvkr_str_init(s.raw, text);
    ui->labels[slot].node = p_label(ui->scene, FRD_LAYER, s.raw, x, y, FRD_WHITE, 1, size, depth);
    exvkr_str_destroy(s.raw);
    snprintf(ui->labels[slot].key, sizeof ui->labels[slot].key, "%s", key);
  }
}

static void frd_clear(frd_ui *ui) {
  void *layer = p_layer();
  if (layer) {
    if (ui->header_border) p_rm(layer, FRD_LAYER, ui->header_border);
    if (ui->header_bg) p_rm(layer, FRD_LAYER, ui->header_bg);
    for (int i = 0; i < ui->nnodes; i++)
      if (ui->nodes[i]) p_rm(layer, FRD_LAYER, ui->nodes[i]);
    for (int i = 0; i < FRD_MAX_LABELS; i++)
      if (ui->labels[i].node) p_rm(layer, FRD_LAYER, ui->labels[i].node);
  }
  ui->header_border = NULL;
  ui->header_bg = NULL;
  ui->nnodes = 0;
  for (int i = 0; i < FRD_MAX_LABELS; i++) {
    ui->labels[i].key[0] = 0;
    ui->labels[i].node = NULL;
  }
  ui->nrows = 0;
}

static frd_box frd_header_box(void) {
  frd_box b;
  b.x = (float)p_width() - 215.0f;
  b.y = 180.0f;
  b.w = FRD_HEADER_W;
  b.h = FRD_HEADER_H;
  return b;
}

static void frd_draw_header(frd_ui *ui) {
  char text[FRD_NAME_LEN + 16];
  void *layer = p_layer();
  frd_box b = frd_header_box();
  if (layer) {
    if (ui->header_border) p_rm(layer, FRD_LAYER, ui->header_border);
    if (ui->header_bg) p_rm(layer, FRD_LAYER, ui->header_bg);
  }
  ui->header_border = NULL;
  ui->header_bg = NULL;
  ui->header = b;
  ui->header_border =
      p_rect(FRD_LAYER, b.x - b.w / 2.0f - 1.0f, b.y - b.h / 2.0f - 1.0f, b.w + 2.0f, b.h + 2.0f,
             FRD_POPUP_BORDER, FRD_Z + 4, 255, 0);
  ui->header_bg =
      p_rect(FRD_LAYER, b.x - b.w / 2.0f, b.y - b.h / 2.0f, b.w, b.h, FRD_POPUP_BG, FRD_Z + 5, 230, 0);
  snprintf(text, sizeof text, "%s  \xE2\x96\xBC",
           ui->menu.sel_label[0] ? ui->menu.sel_label : "NV+ \xEC\xA0\x84\xEC\xB2\xB4");
  frd_label_draw(ui, "pick", text, b.x - b.w / 2.0f + 10.0f, b.y - (FRD_DY_SPRITE - FRD_DY_RECT), 15, FRD_Z + 6);
  ui->hit.x = b.x;
  ui->hit.y = b.y + FRD_DY_RECT;
  ui->hit.w = b.w + 16.0f;
  ui->hit.h = b.h + 24.0f;
}

static void frd_close(frd_ui *ui) {
  ui->open = 0;
  ui->nrows = 0;
  frd_clear(ui);
  frd_draw_header(ui);
}

static void frd_open(frd_ui *ui) {
  int n = ui->menu.n;
  float win_w = (float)p_width();
  float win_h = (float)p_height();
  float left, top, list_h;
  frd_clear(ui);
  ui->open = 1;
  frd_push_node(ui, p_rect(FRD_LAYER, 0.0f, 0.0f, win_w, win_h, FRD_BLACK, FRD_Z, 150, 0));
  frd_draw_header(ui);
  left = ui->header.x - ui->header.w / 2.0f;
  if (left + FRD_LIST_W > win_w - 10.0f) left = win_w - 10.0f - FRD_LIST_W;
  if (left < 10.0f) left = 10.0f;
  top = ui->header.y + ui->header.h / 2.0f + 4.0f;
  list_h = (float)(n * FRD_ROW_H);
  if (list_h < FRD_ROW_H) list_h = FRD_ROW_H;
  frd_push_node(ui, p_rect(FRD_LAYER, left - 1.0f, top - 1.0f, FRD_LIST_W + 2.0f, list_h + 2.0f,
                           FRD_POPUP_BORDER, FRD_Z + 2, 255, 0));
  frd_push_node(ui, p_rect(FRD_LAYER, left, top, FRD_LIST_W, list_h, FRD_POPUP_BG, FRD_Z + 3, 255, 0));
  for (int i = 0; i < n && i < FRD_MAX_GROUPS; i++) {
    char key[16], text[FRD_NAME_LEN + 24];
    float y = top + FRD_ROW_H * ((float)i + 0.5f);
    int selected = strcmp(ui->menu.g[i].id, ui->menu.sel_id) == 0;
    if (selected)
      frd_push_node(ui, p_rect(FRD_LAYER, left, top + FRD_ROW_H * (float)i, FRD_LIST_W, FRD_ROW_H,
                               FRD_POPUP_SELECTED, FRD_Z + 3, 255, 0));
    snprintf(key, sizeof key, "choice%d", i);
    snprintf(text, sizeof text, "%s%s (%d)", selected ? "\xE2\x96\xB6 " : "", ui->menu.g[i].label,
             ui->menu.g[i].count);
    frd_label_draw(ui, key, text, left + 10.0f, y - 10.0f, 15, FRD_Z + 6);
    ui->rows[i].x = left + FRD_LIST_W / 2.0f;
    ui->rows[i].y = y + FRD_DY_RECT;
    ui->rows[i].w = FRD_LIST_W;
    ui->rows[i].h = FRD_ROW_H + 4.0f;
  }
  ui->nrows = n < FRD_MAX_GROUPS ? n : FRD_MAX_GROUPS;
  EXVKR_LOG("JP_FRIEND_MENU_OPEN x=%.0f y=%.0f rows=%d", ui->header.x, ui->header.y, n);
}

// ---- touch & scene refresh --------------------------------------------------------------------------------
static int frd_hit(const frd_box *b, float px, float py) {
  return b && fabsf(px - b->x) <= b->w / 2.0f && fabsf(py - b->y) <= b->h / 2.0f;
}

static void frd_touch_point(void *t, float *x, float *y) {
  if (!t || (uintptr_t)t <= 0x10000) {
    *x = 0.0f;
    *y = 0.0f;
    return;
  }
  *x = *(const float *)((const char *)t + 0x34);
  *y = *(const float *)((const char *)t + 0x38);
}

static void frd_stop_touch(void *e) {
  if (e && (uintptr_t)e > 0x10000) *(uint8_t *)((char *)e + 0x28) = 1;
}

static int frd_row_find(frd_ui *ui, float px, float py) {
  for (int i = 0; i < ui->nrows; i++)
    if (frd_hit(&ui->rows[i], px, py)) return i;
  return -1;
}

static frd_owned *frd_owned_find(void *scene, void *touch) {
  for (int i = 0; i < FRD_MAX_OWNED; i++)
    if (g_owned[i].scene == scene && g_owned[i].touch == touch) return &g_owned[i];
  return NULL;
}

static void frd_owned_del(void *scene, void *touch) {
  for (int i = 0; i < FRD_MAX_OWNED; i++)
    if (g_owned[i].scene == scene && g_owned[i].touch == touch) {
      g_owned[i].scene = NULL;
      g_owned[i].touch = NULL;
      g_owned[i].ui = NULL;
    }
}

static void frd_owned_add(void *scene, void *touch, void *ui) {
  frd_owned_del(scene, touch);
  for (int i = 0; i < FRD_MAX_OWNED; i++)
    if (!g_owned[i].scene) {
      g_owned[i].scene = scene;
      g_owned[i].touch = touch;
      g_owned[i].ui = ui;
      return;
    }
}

static void frd_owned_clear_scene(void *scene) {
  for (int i = 0; i < FRD_MAX_OWNED; i++)
    if (g_owned[i].scene == scene) {
      g_owned[i].scene = NULL;
      g_owned[i].touch = NULL;
      g_owned[i].ui = NULL;
    }
}

static uint8_t frd_is_connecting(const void *scene) {
  return scene ? *(const uint8_t *)((const char *)scene + FRD_OFF_CONNECTING) : 0;
}

static void frd_refresh(void *scene) {
  void *req;
  if (!scene || !frd_refresh_resolve()) return;
  *(uint8_t *)((char *)scene + FRD_OFF_CONNECTING) = 1;
  *(int32_t *)((char *)scene + FRD_OFF_STATE) = 2;
  req = p_znew(0x30);
  if (!req) {
    EXVKR_LOG("JP_FRIEND_REFRESH_ERROR alloc");
    return;
  }
  memset(req, 0, 0x30);
  p_req_ctor(req);
  p_access_php(scene, req);
  EXVKR_LOG("JP_FRIEND_REFRESH_SENT scene=%p", scene);
}

// ---- hooks ------------------------------------------------------------------------------------------------
int exvkr_h_frd_init_subheader(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  exvkr_call_orig(c, frd_init_subheader);
  if (!frd_resolve() || !scene) return 1;
  {
    frd_ui *ui = frd_ui_get(scene, 1);
    if (!ui) return 1;
    frd_read_menu(&ui->menu);
    ui->was_connecting = frd_is_connecting(scene);
    frd_close(ui);
    EXVKR_LOG("JP_FRIEND_MENU_READY selected=%s groups=%d win=%dx%d", ui->menu.sel_id, ui->menu.n,
              p_width(), p_height());
  }
  return 1;
}

int exvkr_h_frd_check_connect(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  exvkr_call_orig(c, frd_check_connect);
  if (!frd_resolve() || !scene) return 1;
  {
    frd_ui *ui = frd_ui_get(scene, 0);
    uint8_t cur;
    if (!ui || !ui->used) return 1;
    cur = frd_is_connecting(scene);
    if (ui->was_connecting && !cur) {
      frd_menu m;
      frd_read_menu(&m);
      if (memcmp(&m, &ui->menu, sizeof m) != 0) {
        ui->menu = m;
        if (!ui->open) frd_close(ui);
      }
    }
    ui->was_connecting = cur;
  }
  return 1;
}

int exvkr_h_frd_touch_began(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  void *touch = (void *)c->x[1];
  void *event = (void *)c->x[2];
  if (frd_resolve() && scene && touch) {
    frd_owned_del(scene, touch);
    {
      frd_ui *ui = frd_ui_get(scene, 0);
      if (ui && ui->used && !frd_is_connecting(scene)) {
        float px, py;
        frd_touch_point(touch, &px, &py);
        if (ui->open || frd_hit(&ui->hit, px, py)) {
          frd_owned_add(scene, touch, ui);
          frd_stop_touch(event);
          c->x[0] = 1;
          return 1;
        }
      }
    }
  }
  exvkr_call_orig(c, frd_touch_began);
  c->x[0] = (c->x[0] & 1) ? 1 : 0;
  return 1;
}

int exvkr_h_frd_touch_moved(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  void *touch = (void *)c->x[1];
  void *event = (void *)c->x[2];
  if (frd_resolve() && frd_owned_find(scene, touch)) {
    frd_stop_touch(event);
    c->x[0] = 1;
    return 1;
  }
  exvkr_call_orig(c, frd_touch_moved);
  return 1;
}

int exvkr_h_frd_touch_ended(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  void *touch = (void *)c->x[1];
  void *event = (void *)c->x[2];
  frd_owned *rec;
  frd_ui *ui;
  float px, py;
  if (!frd_resolve()) return 0;
  rec = frd_owned_find(scene, touch);
  if (!rec) return 0;
  ui = (frd_ui *)rec->ui;
  frd_owned_del(scene, touch);
  frd_stop_touch(event);
  if (ui && ui->used && ui->scene == scene && p_touch_enabled(scene) && !frd_is_connecting(scene)) {
    frd_touch_point(touch, &px, &py);
    if (!ui->open && frd_hit(&ui->hit, px, py)) {
      frd_read_menu(&ui->menu);
      frd_open(ui);
    } else if (ui->open) {
      int row = frd_row_find(ui, px, py);
      if (row >= 0) {
        frd_group g = ui->menu.g[row];
        if (frd_write_cat(g.id)) {
          snprintf(ui->menu.sel_id, sizeof ui->menu.sel_id, "%s", g.id);
          snprintf(ui->menu.sel_label, sizeof ui->menu.sel_label, "%s", g.label);
          frd_close(ui);
          ui->was_connecting = 1;
          frd_refresh(scene);
          EXVKR_LOG("JP_FRIEND_CAT_SELECTED %s", g.id);
        } else {
          EXVKR_LOG("JP_FRIEND_CAT_WRITE_ERROR %s", g.id);
          frd_close(ui);
        }
      } else {
        frd_close(ui);
      }
    }
  }
  c->x[0] = 1;
  return 1;
}

int exvkr_h_frd_scene_invisible(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  frd_ui *ui = frd_ui_get(scene, 0);
  frd_owned_clear_scene(scene);
  if (ui) {
    if (frd_resolve()) frd_clear(ui);
    ui->used = 0;
  }
  return 0;
}

int exvkr_h_frd_scene_dtor(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  frd_ui *ui = frd_ui_get(scene, 0);
  frd_owned_clear_scene(scene);
  if (ui) ui->used = 0;
  return 0;
}

// ---- self-companion hooks (999990001..999990005) ----------------------------------------------------------
// SortUtil::compReinforceInfo (date-added sort) calls isFriend(a) && isFriend(b), then dereferences
// getObjectByFriendID(a/b)->getStateChangeDate() with no NULL check. Self-companions are intentionally
// absent from FriendUnitInfoList, so let those two call sites fall back to the tiebreaker.
//
// iOS Mach-O (FF EXVIUS, plain ARM64: cputype=0x100000c, cpusubtype=0x0, non-PAC):
//   0x10012d2a4 (off 0x12d2a4): 0x940c63b0  bl #0x100446164 (FriendUnitInfoList::isFriend)
//   0x10012d2a8 (off 0x12d2a8): 0x34001d00  cbz w0, #0x10012d648  -> LR = base + 0x12d2a8
//   0x10012d2cc (off 0x12d2cc): 0x940c63a6  bl #0x100446164 (FriendUnitInfoList::isFriend)
//   0x10012d2d0 (off 0x12d2d0): 0x34001bc0  cbz w0, #0x10012d648  -> LR = base + 0x12d2d0
#ifdef __APPLE__
#define FRD_SORT_ISFRIEND_RET1 0x12d2a8u
#define FRD_SORT_ISFRIEND_RET2 0x12d2d0u
#else
#define FRD_SORT_ISFRIEND_RET1 0x14c8d88u
#define FRD_SORT_ISFRIEND_RET2 0x14c8db0u
#endif

static int frd_is_self_companion(const void *std_str) {
  size_t len = 0;
  const char *s = exvkr_str_data(std_str, &len);
  if (!s || len != 9) return 0;
  if (memcmp(s, "99999000", 8) != 0) return 0;
  return s[8] >= '1' && s[8] <= '5';
}

int exvkr_h_frd_delete_use_support(exvkr_ctx *c) {
  if (frd_is_self_companion((const void *)c->x[1])) return 1;
  return 0;
}

int exvkr_h_frd_is_friend(exvkr_ctx *c) {
  if (frd_is_self_companion((const void *)c->x[1])) {
    uintptr_t base = exvkr_base();
    if (c->x[30] == base + FRD_SORT_ISFRIEND_RET1 || c->x[30] == base + FRD_SORT_ISFRIEND_RET2) {
      c->x[0] = 0;
      return 1;
    }
    c->x[0] = 1;
    return 1;
  }
  return 0;
}

typedef const void *(*frd_get_id_fn)(const void *);

static const void *frd_reinforce_friend_id(const void *info) {
  uintptr_t vtbl, fn;
  if (!info || (uintptr_t)info <= 0x10000u) return NULL;
  vtbl = *(const uintptr_t *)info;
  if (vtbl <= 0x10000u || (vtbl & 7u) != 0) return NULL;
  fn = *(const uintptr_t *)(vtbl + 0x630u);
  if (fn <= 0x10000u || (fn & 3u) != 0) return NULL;
  return ((frd_get_id_fn)fn)(info);
}

int exvkr_h_frd_comp_reinforce(exvkr_ctx *c) {
  const void *a = (const void *)c->x[0];
  const void *b = (const void *)c->x[1];
  const void *id_a, *id_b;
  int sa, sb;
  if (!a || !b) return 0;
  if (a == b) {
    c->x[0] = 0;
    return 1;
  }
  id_a = frd_reinforce_friend_id(a);
  id_b = frd_reinforce_friend_id(b);
  sa = frd_is_self_companion(id_a);
  sb = frd_is_self_companion(id_b);
  if (!sa && !sb) return 0;
  if (sa != sb) {
    c->x[0] = sa ? 1 : 0;
    return 1;
  }
  {
    size_t la = 0, lb = 0;
    const char *pa = exvkr_str_data(id_a, &la);
    const char *pb = exvkr_str_data(id_b, &lb);
    c->x[0] = (pa && pb && la == 9 && lb == 9 && pa[8] < pb[8]) ? 1 : 0;
    return 1;
  }
}
