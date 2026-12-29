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
#define SUM_DY_RECT    35.0f

#define SUM_MAX_SCENES 8
#define SUM_MAX_LABELS 20
#define SUM_MAX_NODES  96
#define SUM_MAX_ROWS   16
#define SUM_MAX_GROUPS 16
#define SUM_MAX_OWNED  64
#define SUM_MAX_TOUCHES 16

#define SUM_NAME_MAX   2048
#define SUM_NAME_LEN   96
#define SUM_MAX_PARENTS 512
#define SUM_MAX_FOLDERS 128
#define SUM_MAX_SPECIAL 256
#define SUM_MAX_RAID_BOX 512

#define SUM_TITLE_DEFAULT "\xEC\x86\x8C\xED\x99\x98" /* 소환 */
#define SUM_TITLE_RAID_BOX "\xEB\xA0\x88\xEC\x9D\xB4\xEB\x93\x9C \xEB\xB0\x95\xEC\x8A\xA4 \xEC\x86\x8C\xED\x99\x98" /* 레이드 박스 소환 */
#define SUM_BTN_RAID_BOX "\xEB\xA0\x88\xEC\x9D\xB4\xEB\x93\x9C \xEB\xB0\x95\xEC\x8A\xA4" /* 레이드 박스 */
#define SUM_BTN_NORMAL "\xEC\x9D\xBC\xEB\xB0\x98 \xEC\x86\x8C\xED\x99\x98" /* 일반 소환 */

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
static sum_settab_fn p_update_tab_btn;
static sum_scroll_fn p_scroll;
static sum_void_fn p_refresh;
static sum_int0_fn p_width;
static sum_int0_fn p_height;
static void *p_get_touch_point;
static int sum_state;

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
  p_get_touch_point = exvkr_sym("_ZN9GameUtils13getTouchPointEPN7cocos2d5TouchE");
  if (!p_get_touch_point) EXVKR_LOG("JP_SUMMON_MENU: getTouchPoint missing, using fallback");
#ifndef __APPLE__
  SUM_SYM(p_gacha_id, sum_gid_fn, "_ZNK8GachaMst10getGachaIdEv");
  SUM_SYM(p_detail_name, sum_gname_fn, "_ZNK14GachaDetailMst12getGachaNameEv");
  SUM_SYM(p_set_name, sum_setname_fn,
          "_ZN8GachaMst12setGachaNameENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
#endif
  EXVKR_LOG("JP_SUMMON_MENU installed");
  return 1;
}

typedef union {
  uint64_t u[3];
  char raw[24];
} sum_str;

static void sum_str_make(sum_str *s, const char *v) { exvkr_str_init(s->raw, v ? v : ""); }
static void sum_str_free(sum_str *s) { exvkr_str_destroy(s->raw); }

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

/* UTF-8 멀티바이트 문자가 버퍼 끝에서 깨지지 않도록 continuation byte 경계에서 절단 */
static void sum_copy_utf8(char *dst, size_t cap, const char *src) {
  size_t len = 0;
  if (!dst || cap == 0) return;
  dst[0] = 0;
  if (!src) return;
  len = strlen(src);
  if (len >= cap) len = cap - 1;
  if (src[len]) {
    while (len > 0 && ((unsigned char)src[len] & 0xC0) == 0x80) len--;
  }
  memcpy(dst, src, len);
  dst[len] = 0;
}

static const uint8_t SUM_WHITE[3] = {255, 255, 255};
static const uint8_t SUM_BLACK[3] = {0, 0, 0};
static const uint8_t SUM_POPUP_BG[3] = {0, 17, 38};
static const uint8_t SUM_POPUP_BORDER[3] = {90, 135, 180};
static const uint8_t SUM_POPUP_SELECTED[3] = {22, 64, 105};

typedef struct {
  float x, y, w, h;
} sum_box;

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

typedef struct {
  int32_t child_id;
  int32_t parent_id;
} sum_parent_ent;

typedef enum {
  GACHA_VIEW_TOP      = 0,
  GACHA_VIEW_SUB      = 1,
  GACHA_VIEW_SPECIAL  = 2,
  GACHA_VIEW_RAID_BOX = 3,
} gacha_view_mode_t;

typedef struct {
  gacha_view_mode_t mode;
  int sub_return_mode;
  int32_t parent_id;
  int32_t parent_tab;
  int in_box_detail;
  int saved_top_tab;
  int raid_tab;
  void *active_scene;
  void *returning_scene;
  float saved_scroll_y;
  float saved_raid_scroll_y;
  char header_title[SUM_NAME_LEN];
} gacha_view_ctx_t;

static sum_name_ent g_names[SUM_NAME_MAX];
static int g_nnames;
static sum_parent_ent g_parents[SUM_MAX_PARENTS];
static int g_nparents;
static int32_t g_folders[SUM_MAX_FOLDERS];
static int g_nfolders;
static int32_t g_specials[SUM_MAX_SPECIAL];
static int g_nspecials;
static int32_t g_raid_box_ids[SUM_MAX_RAID_BOX];
static int32_t g_raid_box_tabs[SUM_MAX_RAID_BOX];
static int g_nraid_boxes;
static int g_hierarchy_loaded;
static gacha_view_ctx_t g_gview;

typedef struct {
  void *scene;
  void *nodes[4];
  int nnodes;
  void *label;
  sum_box hit;
  int drawn_mode;
} sum_raid_btn_t;

static sum_raid_btn_t g_raid_btn;

static const uint8_t SUM_BTN_GOLD[3] = {230, 194, 107};
static const uint8_t SUM_BTN_BEVEL[3] = {26, 8, 12};
static const uint8_t SUM_BTN_CRIMSON[3] = {122, 30, 44};
static const uint8_t SUM_BTN_CRIMSON_HI[3] = {217, 140, 108};
static const uint8_t SUM_BTN_BLUE[3] = {29, 78, 137};
static const uint8_t SUM_BTN_BLUE_HI[3] = {126, 200, 227};

typedef void (*sum_se_fn)(void *, int);
typedef void (*sum_slide_fn)(void *);
typedef void *(*sum_get_layer_fn)(void *, int);
typedef uint8_t (*sum_touch_obj_fn)(void *, int, void *, float, float, float, float, int);
typedef uint8_t (*sum_touch_btn_id_fn)(void *, int, void *);
typedef uint8_t (*sum_touch_btn_spr_fn)(void *, void *, void *);
typedef uint8_t (*sum_touch_scrl_fn)(void *, void *, void *, int);
typedef void *(*sum_lc_get_fn)(void *, const void *);
typedef uint8_t (*sum_touch_rect_fn)(void *, void *);
typedef void (*sum_upd_subhdr_fn)(void *, void *);

static sum_se_fn p_play_ok;
static sum_se_fn p_play_cancel;
static sum_slide_fn p_slide_out;
static sum_get_layer_fn p_get_layer;
static void *p_get_scroll_pos;
static sum_touch_obj_fn p_is_touch_obj;
static sum_touch_btn_id_fn p_is_touch_btn_id;
static sum_touch_btn_spr_fn p_is_touch_btn_spr;
static sum_touch_scrl_fn p_touch_scrl_ended;
static sum_lc_get_fn p_lc_get_obj;
static sum_touch_rect_fn p_is_touch_rect;
static sum_upd_subhdr_fn p_upd_subhdr;
static int *p_selected_tab;
static int sum_2tier_state;

#define SUM_SYM2(var, type, name)                       \
  do {                                                  \
    var = (type)exvkr_sym(name);                        \
    if (!var) {                                         \
      EXVKR_LOG("JP_GACHA_2TIER missing %s", name);     \
      sum_2tier_state = -1;                             \
      return 0;                                         \
    }                                                   \
  } while (0)

static int sum_resolve_2tier(void) {
  if (sum_2tier_state) return sum_2tier_state > 0;
  if (!sum_resolve()) {
    sum_2tier_state = -1;
    return 0;
  }
  sum_2tier_state = 1;
  SUM_SYM2(p_play_ok, sum_se_fn, "_ZN9GameScene8playOkSeEb");
  SUM_SYM2(p_play_cancel, sum_se_fn, "_ZN9GameScene12playCancelSeEb");
  SUM_SYM2(p_slide_out, sum_slide_fn, "_ZN13GachaTopScene17slideOutListLayerEv");
  SUM_SYM2(p_get_layer, sum_get_layer_fn, "_ZN9GameLayer8getLayerEi");
  SUM_SYM2(p_get_scroll_pos, void *, "_ZN9ScrlLayer17getScrollPositionEv");
  SUM_SYM2(p_is_touch_obj, sum_touch_obj_fn,
           "_ZN9BaseScene13isTouchObjectEiPN7cocos2d5TouchEffffb");
  SUM_SYM2(p_is_touch_btn_id, sum_touch_btn_id_fn,
           "_ZN9GameScene13isTouchButtonEiPN7cocos2d5TouchE");
  SUM_SYM2(p_is_touch_btn_spr, sum_touch_btn_spr_fn,
           "_ZN9GameScene13isTouchButtonEP12SpriteButtonPN7cocos2d5TouchE");
  SUM_SYM2(p_touch_scrl_ended, sum_touch_scrl_fn,
           "_ZN9GameScene14touchScrlEndedEPN7cocos2d5TouchEPNS0_5EventEi");
  SUM_SYM2(p_lc_get_obj, sum_lc_get_fn,
           "_ZN15LayoutCacheList9getObjectERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  SUM_SYM2(p_is_touch_rect, sum_touch_rect_fn,
           "_ZN9GameUtils11isTouchRectEPN7cocos2d5TouchEP11LayoutCache");
  p_upd_subhdr = (sum_upd_subhdr_fn)exvkr_sym(
      "_ZN9GameScene24updateSubHeaderLabelTextENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  p_update_tab_btn = (sum_settab_fn)exvkr_sym(
      "_ZN13GachaTopScene12updateTabBtnENS_9GACHA_TABE");
#ifdef __APPLE__
  /* 실측: iOS m_selectedTab 0x15ed5cc (setTab 0x10008cb5c) */
  p_selected_tab = (int *)EXVKR_PTR(0x15ed5cc);
#else
  SUM_SYM2(p_selected_tab, int *, "_ZN13GachaTopScene13m_selectedTabE");
#endif
  EXVKR_LOG("JP_GACHA_2TIER installed (upd_subhdr=%p)", (void *)p_upd_subhdr);
  return 1;
}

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
      sum_copy_utf8(g_names[i].name, SUM_NAME_LEN, name);
      return;
    }
  }
  if (g_nnames >= SUM_NAME_MAX) return;
  g_names[g_nnames].id = id;
  sum_copy_utf8(g_names[g_nnames].name, SUM_NAME_LEN, name);
  g_nnames++;
}

static int sum_parse_menu(const char *text, sum_menu *m) {
  exvkr_json *j = exvkr_json_parse(text);
  const exvkr_json *groups, *sel, *names, *parents, *folders, *specials, *raid_boxes;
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
  parents = exvkr_json_get(j, "parents");
  if (parents && exvkr_json_type(parents) == EXVKR_JOBJ) {
    g_nparents = 0;
    for (int i = 0; i < exvkr_json_len(parents) && g_nparents < SUM_MAX_PARENTS; i++) {
      const char *key = exvkr_json_key_at(parents, i);
      int32_t pid = (int32_t)exvkr_json_num(exvkr_json_at(parents, i), 0);
      if (key && pid > 0) {
        int32_t cid = (int32_t)strtoll(key, NULL, 10);
        if (cid > 0 && cid != pid) {
          g_parents[g_nparents].child_id = cid;
          g_parents[g_nparents].parent_id = pid;
          g_nparents++;
        }
      }
    }
    if (exvkr_json_len(parents) > SUM_MAX_PARENTS)
      EXVKR_LOG("JP_GACHA_2TIER warn parents=%d exceeds cap %d (truncated)",
                exvkr_json_len(parents), SUM_MAX_PARENTS);
  }
  folders = exvkr_json_get(j, "has_children");
  if (folders && exvkr_json_type(folders) == EXVKR_JARR) {
    g_nfolders = 0;
    for (int i = 0; i < exvkr_json_len(folders) && g_nfolders < SUM_MAX_FOLDERS; i++) {
      int32_t fid = (int32_t)exvkr_json_num(exvkr_json_at(folders, i), 0);
      if (fid > 0) g_folders[g_nfolders++] = fid;
    }
    if (exvkr_json_len(folders) > SUM_MAX_FOLDERS)
      EXVKR_LOG("JP_GACHA_2TIER warn has_children=%d exceeds cap %d (truncated)",
                exvkr_json_len(folders), SUM_MAX_FOLDERS);
  }
  specials = exvkr_json_get(j, "special_ids");
  if (specials && exvkr_json_type(specials) == EXVKR_JARR) {
    g_nspecials = 0;
    for (int i = 0; i < exvkr_json_len(specials) && g_nspecials < SUM_MAX_SPECIAL; i++) {
      int32_t sid = (int32_t)exvkr_json_num(exvkr_json_at(specials, i), 0);
      if (sid > 0) g_specials[g_nspecials++] = sid;
    }
    if (exvkr_json_len(specials) > SUM_MAX_SPECIAL)
      EXVKR_LOG("JP_GACHA_2TIER warn special_ids=%d exceeds cap %d (truncated)",
                exvkr_json_len(specials), SUM_MAX_SPECIAL);
  }
  raid_boxes = exvkr_json_get(j, "raid_boxes");
  if (raid_boxes && exvkr_json_type(raid_boxes) == EXVKR_JARR) {
    g_nraid_boxes = 0;
    for (int i = 0; i < exvkr_json_len(raid_boxes) && g_nraid_boxes < SUM_MAX_RAID_BOX; i++) {
      const exvkr_json *ent = exvkr_json_at(raid_boxes, i);
      int32_t rid = (int32_t)exvkr_json_num(exvkr_json_get(ent, "id"), 0);
      int32_t rtab = (int32_t)exvkr_json_num(exvkr_json_get(ent, "tab"), 0);
      if (rid > 0) {
        if (rtab < 0) rtab = 0;
        if (rtab > 2) rtab = 2;
        g_raid_box_ids[g_nraid_boxes] = rid;
        g_raid_box_tabs[g_nraid_boxes] = rtab;
        g_nraid_boxes++;
      }
    }
    if (exvkr_json_len(raid_boxes) > SUM_MAX_RAID_BOX)
      EXVKR_LOG("JP_GACHA_2TIER warn raid_boxes=%d exceeds cap %d (truncated)",
                exvkr_json_len(raid_boxes), SUM_MAX_RAID_BOX);
  }
  g_hierarchy_loaded = 1;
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
  ui->header.w = SUM_HEADER_W + 20;
  ui->header.h = SUM_HEADER_H + 30;
  snprintf(text, sizeof text, "%s  \xE2\x96\xBC", ui->menu.sel_label);
  sum_label_draw(ui, "header", text, x - SUM_HEADER_W / 2 + 16, 188, 20, SUM_Z + 6);
}

static int sum_hit(const sum_box *b, float px, float py) {
  return b && fabsf(px - b->x) <= b->w / 2 && fabsf(py - b->y) <= b->h / 2;
}

static void sum_touch_point(void *t, float *x, float *y) {
  if (!t) {
    *x = 0.0f;
    *y = 0.0f;
    return;
  }
  if (p_get_touch_point) {
    _Alignas(8) float pt[2] = {0.0f, 0.0f};
    exvkr_call_sret1((uintptr_t)p_get_touch_point, t, pt);
    *x = pt[0];
    *y = pt[1];
    return;
  }
  *x = *(const float *)((const char *)t + 0x34);
  *y = *(const float *)((const char *)t + 0x38) - SUM_DY_RECT;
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
      ui->rows[i].y = y;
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
  sum_owned_del(scene, touch);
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

int exvkr_h_sum_title_pay(exvkr_ctx *c) {
  sum_gacha_title((void *)c->x[0], EXVKR_SCENE_OFF(0x5a0), EXVKR_SCENE_OFF(0x5b0));
  return 0;
}

int exvkr_h_sum_title_detail(exvkr_ctx *c) {
  sum_gacha_title((void *)c->x[0], EXVKR_SCENE_OFF(0x550), EXVKR_SCENE_OFF(0x558));
  if (g_gview.mode == GACHA_VIEW_RAID_BOX ||
      (g_gview.mode == GACHA_VIEW_SUB && g_gview.sub_return_mode == GACHA_VIEW_RAID_BOX))
    g_gview.in_box_detail = 1;
  return 0;
}

int exvkr_h_sum_title_box(exvkr_ctx *c) {
  sum_gacha_title((void *)c->x[0], EXVKR_SCENE_OFF(0x558), EXVKR_SCENE_OFF(0x560));
  if (g_gview.mode == GACHA_VIEW_RAID_BOX ||
      (g_gview.mode == GACHA_VIEW_SUB && g_gview.sub_return_mode == GACHA_VIEW_RAID_BOX))
    g_gview.in_box_detail = 1;
  return 0;
}

int exvkr_h_sum_title_ticket(exvkr_ctx *c) {
  sum_gacha_title((void *)c->x[0], EXVKR_SCENE_OFF(0x548), EXVKR_SCENE_OFF(0x550));
  return 0;
}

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

void exvkr_gacha_ensure_hierarchy(void) {
  if (g_hierarchy_loaded) return;
  {
    sum_menu m;
    if (sum_read_menu("", &m)) {
      EXVKR_LOG("JP_GACHA_2TIER loaded names=%d parents=%d folders=%d specials=%d",
                g_nnames, g_nparents, g_nfolders, g_nspecials);
    }
  }
}

void exvkr_gacha_reset_view(void) {
  g_gview.mode = GACHA_VIEW_TOP;
  g_gview.sub_return_mode = GACHA_VIEW_TOP;
  g_gview.parent_id = 0;
  g_gview.in_box_detail = 0;
  g_gview.saved_raid_scroll_y = 0.0f;
  g_gview.header_title[0] = 0;
  g_gview.returning_scene = NULL;
  g_gview.active_scene = NULL;
}

/* setTab 경유 복귀(SUB 유지) vs 외부 신규 진입(TOP 리셋)을 새 씬 포인터로 판정 */
void exvkr_gacha_on_top_scene(void *scene) {
  if (!scene) return;
  if (scene != g_gview.active_scene) {
    if (g_gview.in_box_detail &&
        (g_gview.mode == GACHA_VIEW_RAID_BOX ||
         (g_gview.mode == GACHA_VIEW_SUB && g_gview.sub_return_mode == GACHA_VIEW_RAID_BOX))) {
      g_gview.in_box_detail = 0;
      g_gview.active_scene = scene;
      g_gview.returning_scene = NULL;
      return;
    }
    if (scene == g_gview.returning_scene) {
      g_gview.returning_scene = NULL;
    } else {
      g_gview.mode = GACHA_VIEW_TOP;
      g_gview.sub_return_mode = GACHA_VIEW_TOP;
      g_gview.parent_id = 0;
      g_gview.in_box_detail = 0;
      g_gview.saved_raid_scroll_y = 0.0f;
      g_gview.header_title[0] = 0;
      g_gview.returning_scene = NULL;
    }
    g_gview.active_scene = scene;
  }
}

int exvkr_gacha_parent_of(int gacha_id) {
  if (gacha_id <= 0) return 0;
  for (int i = 0; i < g_nparents; i++) {
    if (g_parents[i].child_id == (int32_t)gacha_id) return (int)g_parents[i].parent_id;
  }
  return 0;
}

static int sum_has_children(int gacha_id) {
  if (gacha_id <= 0) return 0;
  for (int i = 0; i < g_nfolders; i++) {
    if (g_folders[i] == (int32_t)gacha_id) return 1;
  }
  return 0;
}

static int sum_is_special(int gacha_id) {
  if (gacha_id <= 0) return 0;
  for (int i = 0; i < g_nspecials; i++) {
    if (g_specials[i] == (int32_t)gacha_id) return 1;
  }
  return 0;
}

static int sum_raid_box_tab(int gid) {
  if (gid <= 0) return -1;
  for (int i = 0; i < g_nraid_boxes; i++) {
    if (g_raid_box_ids[i] == (int32_t)gid) return (int)g_raid_box_tabs[i];
  }
  return -1;
}

int exvkr_gacha_tab_filter(int gacha_id, int tab_slot) {
  /* GachaTopScene::setListLayout uses exclusion checks (tbnz -> skip):
   *   tab 0 skips if isFreeType() || isExchangeType()
   *   tab 1 skips if isPayType()  || isExchangeType()
   *   tab 2 skips if isFreeType() || isPayType()
   * Therefore: return 1 to HIDE in all tabs; return (tab_slot == target_tab ? 1 : 0) to SHOW only in target_tab. */
  if (!g_hierarchy_loaded || gacha_id <= 0) return -1;
  if (g_gview.mode == GACHA_VIEW_TOP) {
    if (sum_raid_box_tab(gacha_id) >= 0) return 1;
    if (exvkr_gacha_parent_of(gacha_id) != 0) return 1;
    return -1;
  }
  if (g_gview.mode == GACHA_VIEW_SUB) {
    int pid = exvkr_gacha_parent_of(gacha_id);
    if (pid > 0 && pid == g_gview.parent_id) return (tab_slot == g_gview.parent_tab) ? 1 : 0;
    return 1;
  }
  if (g_gview.mode == GACHA_VIEW_SPECIAL) {
    return sum_is_special(gacha_id) ? ((tab_slot == 0) ? 1 : 0) : 1;
  }
  if (g_gview.mode == GACHA_VIEW_RAID_BOX) {
    int rtab = sum_raid_box_tab(gacha_id);
    if (rtab < 0) return 1;
    if (exvkr_gacha_parent_of(gacha_id) != 0) return 1;
    return (tab_slot == rtab) ? 1 : 0;
  }
  return -1;
}

static void sum_set_subheader_title(void *scene, const char *title) {
  void *lbl;
  sum_str s;
  if (!scene || !title || !title[0] || !p_upd_subhdr) return;
  /* 실측: Android 0x450, iOS 0x408 (0x1000da960) */
  lbl = *(void **)((char *)scene + EXVKR_NODE_OFF(0x450));
  if (!lbl) return;
  sum_str_make(&s, title);
  p_upd_subhdr(scene, s.raw);
  sum_str_free(&s);
}

static float sum_get_scroll_y(void) {
  void *gl, *sl;
  float pos[2] = {0.0f, 0.0f};
  if (!p_layer || !p_get_layer || !p_get_scroll_pos) return 0.0f;
  gl = p_layer();
  if (!gl) return 0.0f;
  sl = p_get_layer(gl, 3);
  if (!sl) return 0.0f;
  exvkr_call_sret1((uintptr_t)p_get_scroll_pos, sl, pos);
  return pos[1];
}

static int sum_touch_is_drag(void *t) {
  float sx, sy, px, py;
  if (!t) return 0;
  sx = *(const float *)((const char *)t + 0x2c);
  sy = *(const float *)((const char *)t + 0x30);
  px = *(const float *)((const char *)t + 0x34);
  py = *(const float *)((const char *)t + 0x38);
  return fabsf(px - sx) > 18.0f || fabsf(py - sy) > 18.0f;
}

static int sum_in_common_area(void *scene, void *touch) {
  void *lcl, *lc;
  sum_str key;
  uint8_t hit;
  if (!scene || !touch || !p_lc_get_obj || !p_is_touch_rect) return 1;
  /* 실측: Android 0x3e0, iOS 0x398 (0x10008fd44) */
  lcl = *(void **)((char *)scene + EXVKR_NODE_OFF(0x3e0));
  if (!lcl) return 1;
  sum_str_make(&key, "common_area");
  lc = p_lc_get_obj(lcl, key.raw);
  sum_str_free(&key);
  if (!lc) return 1;
  hit = p_is_touch_rect(touch, lc);
  return hit != 0;
}

static int sum_find_hit_folder(void *scene, void *touch) {
  void *arr, *data;
  int32_t n;
  void *const *elems;
  if (!scene || !touch || !p_is_touch_btn_spr) return 0;
  arr = *(void **)((char *)scene + EXVKR_SCENE_OFF(0x550));
  if (!arr) return 0;
  data = *(void **)((char *)arr + 0x30);
  if (!data) return 0;
  n = *(const int32_t *)data;
  elems = *(void *const **)((char *)data + 0x10);
  if (!elems || n <= 0) return 0;
  if (n > 4096) {
    EXVKR_LOG("JP_GACHA sum_find_hit_folder n=%d > 4096", (int)n);
    return 0;
  }
  for (int32_t i = 0; i < n; i++) {
    void *item = elems[i];
    void **vt;
    void *btn;
    int gid;
    if (!item) continue;
    vt = *(void ***)item;
    if (!vt) continue;
    /* 실측(양 플랫폼): vt[2]=getGachaId, vt[12]=getButton */
    /* isTouchButton은 히트 시 SpriteButton의 pushed 상태를 소비하므로
     * 폴더(자식 있는 배너)일 때만 호출해야 직행 배너 클릭이 원본으로 정상 전달됨 */
    gid = ((int (*)(void *))vt[2])(item);
    if (!sum_has_children(gid)) continue;
    btn = ((void *(*)(void *))vt[12])(item);
    if (!btn) continue;
    if (!p_is_touch_btn_spr(scene, btn, touch)) continue;
    return gid;
  }
  return 0;
}

static void sum_raid_btn_clear(void) {
  if (p_layer && p_rm) {
    void *layer = p_layer();
    if (layer) {
      for (int i = 0; i < g_raid_btn.nnodes; i++)
        if (g_raid_btn.nodes[i]) p_rm(layer, SUM_LAYER, g_raid_btn.nodes[i]);
      if (g_raid_btn.label) p_rm(layer, SUM_LAYER, g_raid_btn.label);
    }
  }
  memset(&g_raid_btn, 0, sizeof g_raid_btn);
}

static void sum_raid_btn_draw(void *scene) {
  float bx, by_draw, bw, bh, left, top;
  int is_raid;
  const uint8_t *bg, *hi;
  const char *text;
  sum_str str;
  if (!scene || !sum_resolve()) return;
  if (g_nraid_boxes <= 0) {
    sum_raid_btn_clear();
    return;
  }
  sum_raid_btn_clear();
  bx = (float)p_width() - 104.0f;
  by_draw = 196.0f;
  bw = 184.0f;
  bh = 54.0f;
  left = bx - bw / 2.0f;
  top = by_draw - bh / 2.0f;
  is_raid = (g_gview.mode == GACHA_VIEW_RAID_BOX) ||
            (g_gview.mode == GACHA_VIEW_SUB && g_gview.sub_return_mode == GACHA_VIEW_RAID_BOX);
  bg = is_raid ? SUM_BTN_BLUE : SUM_BTN_CRIMSON;
  hi = is_raid ? SUM_BTN_BLUE_HI : SUM_BTN_CRIMSON_HI;
  text = is_raid ? SUM_BTN_NORMAL : SUM_BTN_RAID_BOX;
  g_raid_btn.scene = scene;
  g_raid_btn.drawn_mode = (int)g_gview.mode;
  g_raid_btn.nodes[0] = p_rect(SUM_LAYER, left, top, bw, bh, SUM_BTN_GOLD, SUM_Z + 1, 255, 0);
  g_raid_btn.nodes[1] = p_rect(SUM_LAYER, left + 2.0f, top + 2.0f, bw - 4.0f, bh - 4.0f, SUM_BTN_BEVEL, SUM_Z + 2, 255, 0);
  g_raid_btn.nodes[2] = p_rect(SUM_LAYER, left + 4.0f, top + 4.0f, bw - 8.0f, bh - 8.0f, bg, SUM_Z + 3, 255, 0);
  g_raid_btn.nodes[3] = p_rect(SUM_LAYER, left + 4.0f, top + 4.0f, bw - 8.0f, 3.0f, hi, SUM_Z + 4, 220, 0);
  g_raid_btn.nnodes = 4;
  sum_str_make(&str, text);
  g_raid_btn.label = p_label(scene, SUM_LAYER, str.raw, bx, by_draw, SUM_WHITE, 5, 20, SUM_Z + 5);
  sum_str_free(&str);
  g_raid_btn.hit.x = bx;
  g_raid_btn.hit.y = by_draw;
  g_raid_btn.hit.w = bw + 16.0f;
  g_raid_btn.hit.h = bh + 16.0f;
}

static int sum_raid_btn_hit(float px, float py) {
  return g_nraid_boxes > 0 && g_raid_btn.scene != NULL && sum_hit(&g_raid_btn.hit, px, py);
}

static void sum_enter_raid_box(void *scene) {
  int cur_tab = p_selected_tab ? *p_selected_tab : 0;
  if (cur_tab < 0 || cur_tab > 2) cur_tab = 0;
  if (g_gview.mode == GACHA_VIEW_SUB) {
    int ptab = g_gview.parent_tab;
    g_gview.saved_top_tab = (ptab >= 0 && ptab <= 2) ? ptab : 0;
  } else {
    g_gview.saved_top_tab = cur_tab;
    g_gview.saved_scroll_y = sum_get_scroll_y();
  }
  g_gview.mode = GACHA_VIEW_RAID_BOX;
  g_gview.sub_return_mode = GACHA_VIEW_TOP;
  g_gview.parent_id = 0;
  g_gview.in_box_detail = 0;
  g_gview.raid_tab = 0;
  g_gview.saved_raid_scroll_y = 0.0f;
  sum_copy_utf8(g_gview.header_title, sizeof g_gview.header_title, SUM_TITLE_RAID_BOX);
  sum_set_subheader_title(scene, g_gview.header_title);
  sum_raid_btn_draw(scene);
  p_play_ok(scene, 1);
  if (p_update_tab_btn) p_update_tab_btn(scene, 0);
  else if (p_settab) p_settab(scene, 0);
  p_scroll(700, 0, 0, 0);
  p_slide_out(scene);
  EXVKR_LOG("JP_GACHA_RAID_BOX enter saved_tab=%d saved_y=%.1f count=%d",
            g_gview.saved_top_tab, g_gview.saved_scroll_y, g_nraid_boxes);
}

static void sum_exit_raid_box(void *scene) {
  int restore_tab = g_gview.saved_top_tab;
  int restore_y = (int)g_gview.saved_scroll_y;
  if (restore_tab < 0 || restore_tab > 2) restore_tab = 0;
  g_gview.mode = GACHA_VIEW_TOP;
  g_gview.sub_return_mode = GACHA_VIEW_TOP;
  g_gview.parent_id = 0;
  g_gview.in_box_detail = 0;
  g_gview.saved_raid_scroll_y = 0.0f;
  g_gview.header_title[0] = 0;
  sum_set_subheader_title(scene, SUM_TITLE_DEFAULT);
  sum_raid_btn_draw(scene);
  if (p_update_tab_btn) p_update_tab_btn(scene, restore_tab);
  else if (p_settab) p_settab(scene, restore_tab);
  p_scroll(700, restore_tab, 0, restore_y);
  p_slide_out(scene);
  EXVKR_LOG("JP_GACHA_RAID_BOX exit -> top tab=%d y=%d", restore_tab, restore_y);
}

static void sum_exit_sub(void *scene) {
  int restore_tab = g_gview.parent_tab;
  int restore_y = (int)g_gview.saved_scroll_y;
  if (restore_tab < 0 || restore_tab > 2) restore_tab = 0;
  if (g_gview.sub_return_mode == GACHA_VIEW_RAID_BOX) {
    int raid_restore_y = (int)g_gview.saved_raid_scroll_y;
    g_gview.mode = GACHA_VIEW_RAID_BOX;
    g_gview.raid_tab = restore_tab;
    g_gview.parent_id = 0;
    g_gview.sub_return_mode = GACHA_VIEW_TOP;
    sum_copy_utf8(g_gview.header_title, sizeof g_gview.header_title, SUM_TITLE_RAID_BOX);
    sum_set_subheader_title(scene, g_gview.header_title);
    sum_raid_btn_draw(scene);
    if (p_update_tab_btn) p_update_tab_btn(scene, restore_tab);
    p_scroll(700, restore_tab, 0, raid_restore_y);
    p_slide_out(scene);
    EXVKR_LOG("JP_GACHA_RAID_BOX exit sub -> raid_box tab=%d y=%d", restore_tab, raid_restore_y);
    return;
  }
  g_gview.mode = GACHA_VIEW_TOP;
  g_gview.sub_return_mode = GACHA_VIEW_TOP;
  g_gview.parent_id = 0;
  g_gview.header_title[0] = 0;
  p_scroll(700, restore_tab, 0, restore_y);
  sum_set_subheader_title(scene, SUM_TITLE_DEFAULT);
  p_slide_out(scene);
  EXVKR_LOG("JP_GACHA_2TIER exit sub -> top tab=%d y=%d", restore_tab, restore_y);
}

int exvkr_h_sum_top_subheader(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  exvkr_call_orig(c, sum_top_subheader);
  if (sum_resolve()) {
    int was_empty = (g_nnames == 0);
    exvkr_gacha_ensure_hierarchy();
    if (was_empty && g_nnames > 0)
      EXVKR_LOG("JP_SUMMON_3TAB_READY count=%d win=%dx%d folders=%d raid_boxes=%d",
                g_nnames, p_width(), p_height(), g_nfolders, g_nraid_boxes);
    exvkr_gacha_on_top_scene(scene);
    if ((g_gview.mode == GACHA_VIEW_SUB || g_gview.mode == GACHA_VIEW_SPECIAL ||
         g_gview.mode == GACHA_VIEW_RAID_BOX) &&
        g_gview.header_title[0] && sum_resolve_2tier()) {
      sum_set_subheader_title(scene, g_gview.header_title);
    }
    sum_raid_btn_draw(scene);
  }
  return 1;
}

int exvkr_h_sum_top_touch_ended(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  void *touch = (void *)c->x[1];
  void *event = (void *)c->x[2];
  int cur_tab;
  float px, py;
  if (!scene || !touch || !sum_resolve_2tier()) return 0;
  exvkr_gacha_ensure_hierarchy();
  if (g_nfolders == 0 && g_nraid_boxes == 0 && g_gview.mode == GACHA_VIEW_TOP) return 0;
  if (*(const uint8_t *)((const char *)scene + EXVKR_SCENE_OFF(0x5b0)) != 0) return 0;
  if (*(const int32_t *)((const char *)scene + EXVKR_SCENE_OFF(0x5a0)) != 0) {
    c->x[0] = 1;
    return 1;
  }
  if (sum_top_state(scene) != 2) return 0;
  if (sum_touch_is_drag(touch)) return 0;

  sum_touch_point(touch, &px, &py);
  if (sum_raid_btn_hit(px, py)) {
    if (g_gview.mode == GACHA_VIEW_RAID_BOX ||
        (g_gview.mode == GACHA_VIEW_SUB && g_gview.sub_return_mode == GACHA_VIEW_RAID_BOX)) {
      p_play_cancel(scene, 1);
      sum_exit_raid_box(scene);
    } else {
      sum_enter_raid_box(scene);
    }
    sum_stop_touch(event);
    c->x[0] = 1;
    return 1;
  }

  cur_tab = p_selected_tab ? *p_selected_tab : 0;

  if (g_gview.mode == GACHA_VIEW_RAID_BOX) {
    if (p_is_touch_btn_id(scene, -2000, touch)) {
      p_play_cancel(scene, 1);
      sum_exit_raid_box(scene);
      c->x[0] = 1;
      return 1;
    }
    for (int t = 0; t < 3; t++) {
      if (p_is_touch_obj(scene, 0xb + t, touch, 0.0f, 0.0f, 0.0f, 0.0f, 1)) {
        g_gview.raid_tab = t;
        return 0;
      }
    }
    {
      int folder_id = sum_in_common_area(scene, touch) ? sum_find_hit_folder(scene, touch) : 0;
      if (folder_id > 0) {
        if (p_touch_scrl_ended(scene, touch, event, 3)) {
          c->x[0] = 1;
          return 1;
        }
        int name_at = sum_name_lookup(folder_id);
        g_gview.saved_raid_scroll_y = sum_get_scroll_y();
        g_gview.mode = GACHA_VIEW_SUB;
        g_gview.sub_return_mode = GACHA_VIEW_RAID_BOX;
        g_gview.parent_id = folder_id;
        g_gview.parent_tab = (g_gview.raid_tab >= 0 && g_gview.raid_tab <= 2) ? g_gview.raid_tab : 0;
        if (name_at >= 0)
          sum_copy_utf8(g_gview.header_title, sizeof g_gview.header_title, g_names[name_at].name);
        else
          sum_copy_utf8(g_gview.header_title, sizeof g_gview.header_title, SUM_TITLE_RAID_BOX);
        p_scroll(700, g_gview.parent_tab, 0, 0);
        sum_set_subheader_title(scene, g_gview.header_title);
        p_play_ok(scene, 1);
        p_slide_out(scene);
        EXVKR_LOG("JP_GACHA_RAID_BOX enter_sub folder=%d tab=%d title=%s",
                  folder_id, g_gview.parent_tab, g_gview.header_title);
        c->x[0] = 1;
        return 1;
      }
    }
    return 0;
  }

  /* 1. Back button (-2000) while in SUB/SPECIAL -> return to TOP */
  if (g_gview.mode != GACHA_VIEW_TOP && p_is_touch_btn_id(scene, -2000, touch)) {
    p_play_cancel(scene, 1);
    sum_exit_sub(scene);
    c->x[0] = 1;
    return 1;
  }

  /* 2. Same active tab re-click while in SUB -> return to TOP */
  if (g_gview.mode == GACHA_VIEW_SUB && g_gview.parent_tab >= 0 && g_gview.parent_tab <= 2) {
    if (p_is_touch_obj(scene, 0xb + g_gview.parent_tab, touch, 0.0f, 0.0f, 0.0f, 0.0f, 1)) {
      p_play_ok(scene, 1);
      sum_exit_sub(scene);
      c->x[0] = 1;
      return 1;
    }
  }

  /* 3. Other tab click while in SUB/SPECIAL -> switch RAID_BOX tab if sub_return_mode==RAID_BOX, else reset to TOP */
  if (g_gview.mode != GACHA_VIEW_TOP) {
    for (int t = 0; t < 3; t++) {
      if (t == cur_tab) continue;
      if (p_is_touch_obj(scene, 0xb + t, touch, 0.0f, 0.0f, 0.0f, 0.0f, 1)) {
        if (g_gview.mode == GACHA_VIEW_SUB && g_gview.sub_return_mode == GACHA_VIEW_RAID_BOX) {
          g_gview.mode = GACHA_VIEW_RAID_BOX;
          g_gview.raid_tab = t;
          g_gview.parent_id = 0;
          g_gview.sub_return_mode = GACHA_VIEW_TOP;
          sum_copy_utf8(g_gview.header_title, sizeof g_gview.header_title, SUM_TITLE_RAID_BOX);
          sum_set_subheader_title(scene, g_gview.header_title);
          sum_raid_btn_draw(scene);
          if (p_update_tab_btn) p_update_tab_btn(scene, t);
          p_scroll(700, t, 0, 0);
          p_play_ok(scene, 1);
          p_slide_out(scene);
          EXVKR_LOG("JP_GACHA_RAID_BOX sub other tab=%d -> raid_box", t);
          c->x[0] = 1;
          return 1;
        }
        g_gview.mode = GACHA_VIEW_TOP;
        g_gview.sub_return_mode = GACHA_VIEW_TOP;
        g_gview.parent_id = 0;
        g_gview.header_title[0] = 0;
        sum_set_subheader_title(scene, SUM_TITLE_DEFAULT);
        EXVKR_LOG("JP_GACHA_2TIER other tab=%d -> reset top", t);
        return 0;
      }
    }
  }

  /* 4. Top-level folder banner click -> drill down to SUB */
  if (g_gview.mode == GACHA_VIEW_TOP && sum_in_common_area(scene, touch)) {
    int folder_id = sum_find_hit_folder(scene, touch);
    if (folder_id > 0) {
      if (p_touch_scrl_ended(scene, touch, event, 3)) {
        c->x[0] = 1;
        return 1;
      }
      int name_at = sum_name_lookup(folder_id);
      g_gview.saved_scroll_y = sum_get_scroll_y();
      g_gview.mode = GACHA_VIEW_SUB;
      g_gview.sub_return_mode = GACHA_VIEW_TOP;
      g_gview.parent_id = folder_id;
      g_gview.parent_tab = (cur_tab >= 0 && cur_tab <= 2) ? cur_tab : 0;
      if (name_at >= 0)
        sum_copy_utf8(g_gview.header_title, sizeof g_gview.header_title, g_names[name_at].name);
      else
        sum_copy_utf8(g_gview.header_title, sizeof g_gview.header_title, SUM_TITLE_DEFAULT);
      p_scroll(700, g_gview.parent_tab, 0, 0);
      sum_set_subheader_title(scene, g_gview.header_title);
      p_play_ok(scene, 1);
      p_slide_out(scene);
      EXVKR_LOG("JP_GACHA_2TIER enter sub parent=%d tab=%d saved_y=%.1f title=%s",
                folder_id, g_gview.parent_tab, g_gview.saved_scroll_y, g_gview.header_title);
      c->x[0] = 1;
      return 1;
    }
  }

  return 0;
}

int exvkr_h_sum_top_back_scene(exvkr_ctx *c) {
  void *scene = (void *)c->x[0];
  if (!scene || g_gview.mode == GACHA_VIEW_TOP || !sum_resolve_2tier()) return 0;
  if (*(const int32_t *)((const char *)scene + EXVKR_SCENE_OFF(0x5a0)) != 0 || sum_top_state(scene) != 2)
    return 1;
  p_play_cancel(scene, 1);
  if (g_gview.mode == GACHA_VIEW_RAID_BOX) {
    sum_exit_raid_box(scene);
  } else {
    sum_exit_sub(scene);
  }
  return 1;
}

int exvkr_h_sum_top_set_tab(exvkr_ctx *c) {
  if (g_gview.in_box_detail) {
    if (g_gview.mode == GACHA_VIEW_RAID_BOX && g_gview.raid_tab >= 0 && g_gview.raid_tab <= 2) {
      c->x[1] = (uint64_t)(uint32_t)g_gview.raid_tab;
    } else if (g_gview.mode == GACHA_VIEW_SUB &&
               g_gview.sub_return_mode == GACHA_VIEW_RAID_BOX &&
               g_gview.parent_tab >= 0 && g_gview.parent_tab <= 2) {
      c->x[1] = (uint64_t)(uint32_t)g_gview.parent_tab;
    }
  }
  g_gview.returning_scene = (void *)c->x[0];
  return 0;
}

int exvkr_h_sum_entry_reset(exvkr_ctx *c) {
  (void)c;
  exvkr_gacha_reset_view();
  return 0;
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
  if (g_raid_btn.scene == scene) sum_raid_btn_clear();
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
  if (g_raid_btn.scene == scene) sum_raid_btn_clear();
  if (g_gview.active_scene == scene) g_gview.active_scene = NULL;
  if (g_gview.returning_scene == scene) g_gview.returning_scene = NULL;
  for (int i = 0; i < SUM_MAX_OWNED; i++)
    if (g_owned[i].scene == scene) {
      g_owned[i].scene = NULL;
      g_owned[i].touch = NULL;
      g_owned[i].ended = 0;
    }
  sum_ui *ui = sum_ui_get(scene, 0);
  if (ui) ui->used = 0;
  return 0;
}
