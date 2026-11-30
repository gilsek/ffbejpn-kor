// Hooks moved from build/frida/jp_offline.js (gacha banner paths): rematch label, and the gacha list/detail
// banner fit (jp_offline.js:47-64, 157-246).
#include <stdint.h>
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

static float fabsf_(float v) { return v < 0 ? -v : v; }

// ---- ResultBaseScene::setRematchBtn: one-line label for reinforcement (jp_offline.js:47-64) -----------
// JP 11.0.0 draws the reinforcement variant as <size=20>helper</size><br><size=26>rematch</size>, even with
// an empty helper. The call inside setRematchBtn only selects the label/arrow layout; returning 0 to that
// single caller falls back to the game's one-line layout (Y - 5). Every other query, the retry action
// included, stays original.
#ifdef __APPLE__
#define OFF_REMATCH_RET 0x328
#else
#define OFF_REMATCH_RET 0x314
#endif

static int g_rematch = -1;          // -1 unresolved, 1 ready, 0 layout differs
static const char *g_rematch_ret;   // setRematchBtn + OFF_REMATCH_RET (`tbz` on Android; `cbz` on iOS)

static int rematch_ok(void) {
  void *fn;
  uint32_t w = 0;
  if (g_rematch >= 0) return g_rematch;
  g_rematch = 0;
  fn = exvkr_sym("_ZN15ResultBaseScene13setRematchBtnEiiiii");
  if (fn) {
    memcpy(&w, (const char *)fn + OFF_REMATCH_RET, sizeof w);
#ifdef __APPLE__
    if ((w & 0x7e000000u) == 0x36000000u || (w & 0x7e000000u) == 0x34000000u) {  // tbz/tbnz or cbz/cbnz
#else
    if ((w & 0x7e000000u) == 0x36000000u) {  // tbz / tbnz
#endif
      g_rematch_ret = (const char *)fn + OFF_REMATCH_RET;
      g_rematch = 1;
    }
  }
  if (!g_rematch) EXVKR_LOG("KO_REMATCH_LABEL layout differs, left unchanged");
  return g_rematch;
}

int exvkr_h_offline_rematch_label(exvkr_ctx *c) {
  static int reported;
  uint64_t lr;
  if (!rematch_ok()) return 0;  // original (same as the Frida hook not being installed)
  lr = c->x[30];
  exvkr_call_orig(c, offline_rematch_label);
  if ((const char *)(uintptr_t)lr == g_rematch_ret) {
    c->x[0] = 0;
    if (!reported) {
      reported = 1;
      EXVKR_LOG("KO_REMATCH_LABEL single-line layout");
    }
  }
  return 1;
}

// ---- Gacha list / detail banner fit (jp_offline.js:157-246) -------------------------------------------
// Fit & center the banner proportionally inside each scene's LayoutCache box and sync GachaTopScene
// pressed overlays.
typedef int (*gs_geti)(void *);
typedef void (*gs_setff)(void *, float, float);
typedef float (*gs_getf)(void *);
typedef void (*gs_setf)(void *, float);
typedef void *(*gs_ptr)(void *);

static gs_geti p_sprite_w, p_sprite_h;
static gs_setff p_sprite_size;
static gs_ptr p_anchor, p_get_banner;
static gs_getf p_getx, p_gety, p_lc_w, p_lc_h;
static gs_setf p_setx, p_sety;
static int g_fns;  // 0 unresolved, 1 ready, -1 failed

static int gacha_fns(void) {
  if (g_fns) return g_fns > 0;
  g_fns = -1;
  p_sprite_w = (gs_geti)exvkr_sym("_ZN10GameSprite8getWidthEv");
  p_sprite_h = (gs_geti)exvkr_sym("_ZN10GameSprite9getHeightEv");
  p_sprite_size = (gs_setff)exvkr_sym("_ZN10GameSprite7setSizeEff");
  p_anchor = (gs_ptr)exvkr_sym("_ZNK7cocos2d4Node14getAnchorPointEv");
  p_getx = (gs_getf)exvkr_sym("_ZNK7cocos2d4Node12getPositionXEv");
  p_gety = (gs_getf)exvkr_sym("_ZNK7cocos2d4Node12getPositionYEv");
  p_setx = (gs_setf)exvkr_sym("_ZN7cocos2d4Node12setPositionXEf");
  p_sety = (gs_setf)exvkr_sym("_ZN7cocos2d4Node12setPositionYEf");
  p_lc_w = (gs_getf)exvkr_sym("_ZN11LayoutCache8getWidthEv");
  p_lc_h = (gs_getf)exvkr_sym("_ZN11LayoutCache9getHeightEv");
  p_get_banner = (gs_ptr)exvkr_sym("_ZNK18GachaDetailScrlObj9getBannerEv");
  if (!p_sprite_w || !p_sprite_h || !p_sprite_size || !p_anchor || !p_getx || !p_gety || !p_setx ||
      !p_sety || !p_lc_w || !p_lc_h || !p_get_banner) {
    EXVKR_LOG("GACHA_ART_FIT missing game export, hooks disabled");
    return 0;
  }
  g_fns = 1;
  return 1;
}

static volatile int g_top_list_depth;  // GachaTopScene::setListLayout nesting
static int g_in_scrl_add;              // inside GachaDetailScrlObj::addObject
static void *g_last_lc;                // last LayoutCacheList::getObject result during addObject
static unsigned g_fit_reports;

// Per-object (dx, dy) box slack, the Frida script's scrlOffsets Map.
#define SCRL_MAX 64
static struct { void *obj; float dx, dy; } g_offs[SCRL_MAX];
static int g_offs_n;

static void offs_del(void *obj) {
  int i;
  for (i = 0; i < g_offs_n; i++) {
    if (g_offs[i].obj == obj) { g_offs[i] = g_offs[--g_offs_n]; return; }
  }
}

static void offs_set(void *obj, float dx, float dy) {
  int i;
  for (i = 0; i < g_offs_n; i++) {
    if (g_offs[i].obj == obj) { g_offs[i].dx = dx; g_offs[i].dy = dy; return; }
  }
  if (g_offs_n >= SCRL_MAX) offs_del(g_offs[0].obj);  // keep the newest
  g_offs[g_offs_n].obj = obj;
  g_offs[g_offs_n].dx = dx;
  g_offs[g_offs_n].dy = dy;
  g_offs_n++;
}

static int offs_get(void *obj, float *dx) {
  int i;
  for (i = 0; i < g_offs_n; i++) {
    if (g_offs[i].obj == obj) { *dx = g_offs[i].dx; return 1; }
  }
  return 0;
}

int exvkr_h_offline_gacha_list_depth(exvkr_ctx *c) {
  g_top_list_depth++;
  exvkr_call_orig(c, offline_gacha_list_depth);
  g_top_list_depth--;
  return 1;
}

// SpriteButton::initForChangeSprite(int, float, float, int, GameSprite*, GameSprite*, int, bool):
// x2 = the banner art sprite, x3 = the change/light sprite (the Frida script's a[2]/a[3]). The button's
// height comes from the art sprite, so the light frame takes the art sprite's size.
int exvkr_h_offline_gacha_sprite_size(exvkr_ctx *c) {
  void *art = (void *)(uintptr_t)c->x[2];
  void *change = (void *)(uintptr_t)c->x[3];
  int w, h;
  if (g_top_list_depth <= 0 || !art || !change) return 0;
  if (!gacha_fns()) return 0;
  w = p_sprite_w(art);
  h = p_sprite_h(art);
  if (w > 0 && h > 0 && (p_sprite_w(change) != w || p_sprite_h(change) != h))
    p_sprite_size(change, (float)w, (float)h);
  return 0;
}

int exvkr_h_offline_gacha_last_lc(exvkr_ctx *c) {
  if (!g_in_scrl_add) return 0;  // original, untouched
  exvkr_call_orig(c, offline_gacha_last_lc);
  g_last_lc = (void *)(uintptr_t)c->x[0];
  return 1;
}

static void gacha_fit(void *obj) {
  void *node;
  int src_w, src_h;
  float lc_w = 0, lc_h = 0, scale, fit_w, fit_h, dx, dy;
  const float *pt;

  node = p_get_banner(obj);
  if (!node) return;
  src_w = p_sprite_w(node);
  src_h = p_sprite_h(node);
  if (src_w <= 0 || src_h <= 0) return;
  if (*(const uint8_t *)((const char *)obj + EXVKR_NODE_OFF(0x350)) != 0) {  // key-item banner box
    lc_w = 640;
    lc_h = 268;
  } else if (g_last_lc) {
    lc_w = p_lc_w(g_last_lc);
    lc_h = p_lc_h(g_last_lc);
  }
  if (lc_w <= 0 || lc_h <= 0) return;
  scale = lc_w / (float)src_w;
  if (lc_h / (float)src_h < scale) scale = lc_h / (float)src_h;
  fit_w = (float)src_w * scale;
  fit_h = (float)src_h * scale;
  if (fabsf_(fit_w - (float)src_w) > 0.5f || fabsf_(fit_h - (float)src_h) > 0.5f)
    p_sprite_size(node, fit_w, fit_h);
  dx = lc_w - fit_w;
  dy = lc_h - fit_h;
  offs_set(obj, dx, dy);
  pt = (const float *)p_anchor(node);
  if (!pt) return;
  if (fabsf_(dx) > 0.5f) p_setx(node, p_getx(node) + (0.5f - pt[0]) * dx);
  if (fabsf_(dy) > 0.5f) p_sety(node, p_gety(node) + (0.5f - pt[1]) * dy);
  if (__atomic_add_fetch(&g_fit_reports, 1, __ATOMIC_RELAXED) <= 16)
    EXVKR_LOG("GACHA_ART_FIT src=%dx%d box=%.0fx%.0f fit=%.1fx%.1f", src_w, src_h, lc_w, lc_h, fit_w, fit_h);
}

int exvkr_h_offline_gacha_scrl_add(exvkr_ctx *c) {
  void *obj = (void *)(uintptr_t)c->x[0];
  g_in_scrl_add = 1;
  g_last_lc = NULL;
  if (obj) offs_del(obj);
  exvkr_call_orig(c, offline_gacha_scrl_add);
  g_in_scrl_add = 0;
  if (obj && gacha_fns()) gacha_fit(obj);
  return 1;
}

int exvkr_h_offline_gacha_scrl_pos(exvkr_ctx *c) {
  void *obj = (void *)(uintptr_t)c->x[0];
  float dx, *pt;
  void *node;
  exvkr_call_orig(c, offline_gacha_scrl_pos);
  if (!obj || !gacha_fns()) return 1;
  if (!offs_get(obj, &dx) || fabsf_(dx) <= 0.5f) return 1;
  node = p_get_banner(obj);
  if (!node) return 1;
  pt = (float *)p_anchor(node);
  if (!pt) return 1;
  p_setx(node, p_getx(node) + (0.5f - pt[0]) * dx);
  return 1;
}

int exvkr_h_offline_gacha_scrl_del(exvkr_ctx *c) {
  void *obj = (void *)(uintptr_t)c->x[0];
  if (obj) offs_del(obj);
  return 0;
}

// ---- Multi-ticket summon 10 -> 11 label & TicketMstList collab/EX injection ----------------------------

// GachaTicketConfirmScene::setLayout at 0x1b04144 (bl ParamList::setValue("num", w2)):
// Keep w22 at 10 for the cost badge (`IntToString(w22)` at 0x1b042c0), while showing "11회 소환" on the
// button label when 10 tickets are used (`10+1` 연차); 2..9 tickets show 2..9 draws as before.
int exvkr_h_offline_gacha_ticket_multi_label(exvkr_ctx *c) {
  if ((uint32_t)c->x[2] == 10u) c->x[2] = 11u;
  return 0;
}

typedef struct {
  int32_t gacha_id;   // 0 = universal EX ticket (any banner with ticket_group_id > 0)
  int32_t ticket_id;
  int32_t item_type;
  int32_t item_id;
  const char *rank_color;
} exvkr_extra_ticket_t;

static const exvkr_extra_ticket_t k_extra_tickets[] = {
  // Universal EX tickets (allow on all banners with a ticket group so players can spend EX tickets too)
  {0,        10,   23, 160,       "BLUE"},
  {0,        11,   23, 170,       "YELLOW"},
  {0,        12,   23, 180,       "RED"},
  // Banner-matched Collab & FF Series tickets (mirrors jp_gacha.py EXTRA_TICKETS)
  {99920030, 9001, 20, 106224700, "BLUE"},    // SINoALICEコラボ記念召喚チケット
  {99920024, 9002, 20, 106223500, "RED"},     // ゼノギアスユニット確定召喚チケット
  {99920037, 9003, 20, 106232020, "RED"},     // ダイの大冒険コラボユニット1体確定召喚チケット2023/5
  {99920037, 9011, 20, 106232010, "BLUE"},    // 魔宮の心臓 ピックアップ召喚チケット
  {99920006, 1516, 23, 10117,     "BLUE"},    // ピックアップDQMSL召喚フェスチケット2021/6
  {99211010, 9004, 20, 106212250, "YELLOW"},  // FFBE幻影戦争リリース記念 10連召喚チケット
  {99210005, 9005, 20, 106223100, "RED"},     // FFVユニット確定召喚チケット
  {99210007, 9006, 20, 106212210, "RED"},     // FFVIIユニット★5確定スペシャルチケット
  {99210007, 9007, 20, 106216600, "YELLOW"},  // [再会の花]召喚チケット
  {99210007, 9008, 20, 106216800, "YELLOW"},  // [片翼の天使]召喚チケット
  {99210008, 1048, 23, 10010,     "BLUE"},    // FFVIIIピックアップ召喚チケット
  {99210008, 1616, 23, 10165,     "BLUE"},    // ピックアップFFVIII召喚フェスチケット2021/11/10
  {99210009, 1109, 23, 10016,     "BLUE"},    // FFIXピックアップ召喚チケット
  {99210010, 1543, 23, 10125,     "BLUE"},    // ピックアップFFX -アルベド族の少女リュック- 召喚フェスチケット
  {99210012, 1089, 23, 10014,     "BLUE"},    // FFXIIピックアップ召喚チケット
  {99210013, 1032, 23, 10009,     "BLUE"},    // FFXIII-2ピックアップ召喚チケット
  {99210013, 9009, 20, 106231620, "RED"},     // 【FFXIII】・【叛旗を翻す者たち】カテゴリ NV確定召喚チケット2023/4
  {99211003, 9010, 20, 106212660, "RED"},     // FF零式ユニット★5確定スペシャルチケット
  {99211003, 1069, 23, 10012,     "BLUE"},    // FF零式ピックアップ召喚チケット
};

static int array_has_ticket(void *arr, int32_t ticket_id, int32_t item_type, int32_t item_id) {
  uintptr_t data;
  int32_t n, i;
  void *const *elems;
  if (!arr) return 0;
  data = *(const uintptr_t *)((const char *)arr + 0x30);
  if (!data) return 0;
  n = *(const int32_t *)data;
  elems = *(void *const **)(data + 0x10);
  if (!elems || n <= 0) return 0;
  for (i = 0; i < n; i++) {
    const char *t = (const char *)elems[i];
    if (!t) continue;
    if (*(const int32_t *)(t + 0x24) == ticket_id) return 1;
    if (*(const int32_t *)(t + 0x2c) == item_type && *(const int32_t *)(t + 0x30) == item_id) return 1;
  }
  return 0;
}

#ifdef __APPLE__
#define GACHA_OFF_NEW_OP      0x0f45f6c
#define GACHA_OFF_TICKET_CTOR 0x02b6d98
#else
#define GACHA_OFF_NEW_OP      0x10efd30
#define GACHA_OFF_TICKET_CTOR 0x1cdf400
#endif

static void append_extra_ticket(void *arr, int32_t group_id, const exvkr_extra_ticket_t *e) {
  typedef void *(*new_fn)(size_t);
  typedef void (*ctor_fn)(void *);
  typedef void (*rel_fn)(void *);
  typedef void (*add_fn)(void *, void *);
  static rel_fn p_autorelease;
  static add_fn p_add_obj;
  char *t;
  if (!p_autorelease) p_autorelease = (rel_fn)exvkr_sym("_ZN7cocos2d3Ref11autoreleaseEv");
  if (!p_add_obj) p_add_obj = (add_fn)exvkr_sym("_ZN7cocos2d7__Array9addObjectEPNS_3RefE");
  if (!p_autorelease || !p_add_obj) return;
  if (array_has_ticket(arr, e->ticket_id, e->item_type, e->item_id)) return;
  t = (char *)EXVKR_FN(new_fn, GACHA_OFF_NEW_OP)(0x80);
  if (!t) return;
  EXVKR_FN(ctor_fn, GACHA_OFF_TICKET_CTOR)(t);
  p_autorelease(t);
  *(int32_t *)(t + 0x24) = e->ticket_id;
  *(int32_t *)(t + 0x28) = 0;
  *(int32_t *)(t + 0x2c) = e->item_type;
  *(int32_t *)(t + 0x30) = e->item_id;
  *(int32_t *)(t + 0x34) = group_id;
  *(int32_t *)(t + 0x38) = 1;
  exvkr_str_assign(t + 0x40, e->rank_color);
  p_add_obj(arr, t);
}

int exvkr_h_offline_ticket_mst_list(exvkr_ctx *c) {
  const char *detail = (const char *)(uintptr_t)c->x[1];
  int32_t gacha_id = detail ? *(const int32_t *)(detail + 0x40) : 0;
  int32_t group_id = detail ? *(const int32_t *)(detail + 0x88) : 0;
  size_t tid_list_len = 0;
  void *arr;
  size_t i;

  if (detail) exvkr_str_data(detail + 0x108, &tid_list_len);
  exvkr_call_orig(c, offline_ticket_mst_list);
  arr = (void *)(uintptr_t)c->x[0];
  if (!arr || group_id <= 0 || gacha_id <= 0 || tid_list_len > 0) return 1;

  for (i = 0; i < sizeof(k_extra_tickets) / sizeof(k_extra_tickets[0]); i++) {
    const exvkr_extra_ticket_t *e = &k_extra_tickets[i];
    if (e->gacha_id == 0 || (group_id == 10020 && e->gacha_id == gacha_id))
      append_extra_ticket(arr, group_id, e);
  }
  return 1;
}
