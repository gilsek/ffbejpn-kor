// Pure Native 5x5 Vortex (GateScene) sub-tab dispatch + crash/art guards (sites/jp_event_menu.json).
//
// v0.2.1 replaces the old custom season dropdown (~700 lines of overlay drawing, touch interception,
// and LocalGameBridge.eventArchive polling) with JP 11.0.0's native 5 main tabs x 5 sub-tabs = 25 sub-tabs
// (wire = 11 + 10*main + sub, 11..55). This file retains only:
//   - first-visit relist & routine-polling suppression (evt_connect_result / evt_routine_connect / evt_seal_routine)
//   - per-entry raid menu refresh (evt_mission_connect)
//   - null-child crash guard (evt_layer_add_child), tile-art fallback (evt_batch_node), fragment overlay skip (evt_broken_piece)
//   - 5x5 sub-tab label key dispatch (evt_subtab_lbl0..4) + lazy TextManager seeding for new keys absent from stock text_ja.csv
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#define EVT_FALLBACK_NAME "image/ui/common/common.png"
#define EVT_MAX_RELIST    8
#define EVT_MAX_ARTMISS   128
#define EVT_MAX_NULLS     64
#define EVT_MAX_SUBSTR    64
#define EVT_NAME_LEN      96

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

// ---- state ------------------------------------------------------------------------------------------------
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

static struct {
  char name[EVT_NAME_LEN];
  evt_str str;
  int used;
} g_substr[EVT_MAX_SUBSTR];

static int64_t evt_now_ms(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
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

// Fallback names are handed to the engine as std::string objects that must stay valid.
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

// ---- 5x5 sub-tab label dispatch ---------------------------------------------------------------------------
static const char *const EVT_SUBTAB_KEYS[5][5] = {
    {"GATE_TAB_NAME_1_SUB_TAB_1", "GATE_TAB_NAME_1_SUB_TAB_2", "GATE_TAB_NAME_1_SUB_TAB_3",
     "GATE_TAB_NAME_1_SUB_TAB_4", "GATE_TAB_NAME_1_SUB_TAB_5"},
    {"GATE_TAB_NAME_2_SUB_TAB_1", "GATE_TAB_NAME_2_SUB_TAB_2", "GATE_TAB_NAME_2_SUB_TAB_3",
     "GATE_TAB_NAME_2_SUB_TAB_4", "GATE_TAB_NAME_2_SUB_TAB_5"},
    {"GATE_TAB_NAME_3_SUB_TAB_1", "GATE_TAB_NAME_3_SUB_TAB_2", "GATE_TAB_NAME_3_SUB_TAB_3",
     "GATE_TAB_NAME_3_SUB_TAB_4", "GATE_TAB_NAME_3_SUB_TAB_5"},
    {"GATE_TAB_NAME_4_SUB_TAB_1", "GATE_TAB_NAME_4_SUB_TAB_2", "GATE_TAB_NAME_4_SUB_TAB_3",
     "GATE_TAB_NAME_4_SUB_TAB_4", "GATE_TAB_NAME_4_SUB_TAB_5"},
    {"GATE_TAB_NAME_5_SUB_TAB_1", "GATE_TAB_NAME_5_SUB_TAB_2", "GATE_TAB_NAME_5_SUB_TAB_3",
     "GATE_TAB_NAME_5_SUB_TAB_4", "GATE_TAB_NAME_5_SUB_TAB_5"},
};

#ifndef __APPLE__
// Fallback Korean labels matching build/out/v021_gl_events/vortex_5x5_manifest.json.
// Only inserted into TextManager's dictionary when a key is absent from text_ja.csv (so text_ja.csv wins if present).
static const char *const EVT_SUBTAB_FALLBACK_KO[5][5] = {
    {"스토리", "계절", "주년·대형", "에피소드", "레이드·소재"},
    {"FF I~IV", "FF V~VII", "FF VIII~X", "FF XI~XV", "FF XVI·외전"},
    {"드래곤 퀘스트", "성검·사가", "니어·제노·VP", "KH·스퀘어", "액션·아티스트"},
    {"상시 파밍", "특훈·보물고", "심기의 시련", "크로니클", "캐릭터 배틀"},
    {"강림·연전", "도전·복수", "글로벌 이벤트", "이계의 결전", "비전즈·탑"},
};

typedef void *(*evt_tm_shared_fn)(void);
typedef void (*evt_tm_load_fn)(void *);
typedef void *(*evt_dict_get_fn)(void *, const void *);
typedef void (*evt_dict_set_fn)(void *, void *, const void *);
typedef void *(*evt_alim_str_create_fn)(const void *);

static void evt_subtab_seed_missing_texts(void) {
  static int seeded;
  evt_tm_shared_fn p_tm_shared;
  evt_tm_load_fn p_tm_load;
  evt_dict_get_fn p_dict_get;
  evt_dict_set_fn p_dict_set;
  evt_alim_str_create_fn p_str_create;
  void *tm, *dict;
  int added = 0;

  if (seeded) return;
  p_tm_shared = (evt_tm_shared_fn)exvkr_sym("_ZN11TextManager6sharedEv");
  p_tm_load = (evt_tm_load_fn)exvkr_sym("_ZN11TextManager11loadCsvListEv");
  p_dict_get = (evt_dict_get_fn)exvkr_sym(
      "_ZN7cocos2d12__Dictionary12objectForKeyERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE");
  p_dict_set = (evt_dict_set_fn)exvkr_sym(
      "_ZN7cocos2d12__Dictionary9setObjectEPNS_3RefERKNSt6__ndk112basic_stringIcNS3_11char_traitsIcEENS3_9allocatorIcEEEE");
  p_str_create = (evt_alim_str_create_fn)exvkr_sym(
      "_ZN4alim6String6createERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE");
  if (!p_tm_shared || !p_tm_load || !p_dict_get || !p_dict_set || !p_str_create) {
    seeded = 1;
    return;
  }
  tm = p_tm_shared();
  if (!tm) return;
  p_tm_load(tm);
  dict = *(void **)((char *)tm + 0x28);
  if (!dict) return;
  seeded = 1;
  for (int m = 0; m < 5; m++) {
    for (int s = 0; s < 5; s++) {
      evt_str k;
      evt_str_make(&k, EVT_SUBTAB_KEYS[m][s]);
      if (!p_dict_get(dict, k.raw)) {
        evt_str v;
        void *obj;
        evt_str_make(&v, EVT_SUBTAB_FALLBACK_KO[m][s]);
        obj = p_str_create(v.raw);
        if (obj) {
          p_dict_set(dict, obj, k.raw);
          added++;
        }
        evt_str_free(&v);
      }
      evt_str_free(&k);
    }
  }
  if (added > 0) EXVKR_LOG("JP_EVENT_5X5 seeded %d missing sub-tab keys into TextManager", added);
}
#else
static void evt_subtab_seed_missing_texts(void) {}
#endif

// Override GATE_TAB_NAME_5_SUB_TAB_3 in-place on both Android & iOS so existing ui-ko packs
// (which still carry "무기·크라운") display "글로벌 이벤트" without requiring a data-pack redownload.
#define EVT_SUBTAB_5_3_KEY   "GATE_TAB_NAME_5_SUB_TAB_3"
#define EVT_SUBTAB_5_3_LABEL "글로벌 이벤트"
#define EVT_GET_TEXT_SYM \
  "_ZN9GameScene7getTextERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE"

typedef void *(*evt_get_text_fn)(void *, const void *);

static void evt_subtab_override_5_3(void *scene) {
  static evt_get_text_fn p_get_text;
  static int sym_tried;
  static int logged;
  evt_str k;
  void *entry;
  char cur[EVT_NAME_LEN];

  if (!sym_tried) {
    sym_tried = 1;
    p_get_text = (evt_get_text_fn)exvkr_sym(EVT_GET_TEXT_SYM);
  }
  if (!p_get_text) return;
  evt_str_make(&k, EVT_SUBTAB_5_3_KEY);
  entry = p_get_text(scene, k.raw);
  evt_str_free(&k);
  // Require non-empty existing text so we never mutate TextManager's static empty-string fallback.
  if (entry && evt_str_read(entry, cur, sizeof cur) && cur[0] != 0 && strcmp(cur, EVT_SUBTAB_5_3_LABEL) != 0) {
    exvkr_str_assign(entry, EVT_SUBTAB_5_3_LABEL);
    if (!logged) {
      logged = 1;
      EXVKR_LOG("JP_EVENT_5X5 overrode %s -> %s", EVT_SUBTAB_5_3_KEY, EVT_SUBTAB_5_3_LABEL);
    }
  }
}

static int evt_main_tab_index(void) {
  static int *p_main;
  if (!p_main) p_main = (int *)exvkr_sym("_ZN9GateScene22m_selectedMainTabIndexE");
  return p_main ? *p_main : -1;
}

static int evt_subtab_set_label(exvkr_ctx *c, int slot) {
  int main_tab = evt_main_tab_index();
  evt_subtab_seed_missing_texts();
  if (main_tab == 4 && slot == 2) evt_subtab_override_5_3((void *)c->x[19]);
  if (main_tab >= 0 && main_tab < 5 && slot >= 0 && slot < 5)
    c->x[1] = (uint64_t)(uintptr_t)EVT_SUBTAB_KEYS[main_tab][slot];
  return 0;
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
  static void *p_refresh_wait;
  static int refresh_wait_tried;
  (void)c;
  if (!p_refresh_wait && !refresh_wait_tried) {
    refresh_wait_tried = 1;
    p_refresh_wait = exvkr_sym("_ZN9GateScene13m_refreshWaitE");
  }
  if (!evt_spcond()) return 0;
  if (p_refresh_wait) *(int32_t *)p_refresh_wait = 0x7fffffff;
  return evt_has_gate_rows() ? 1 : 0;
}

int exvkr_h_evt_seal_routine(exvkr_ctx *c) {
  (void)c;
  if (!evt_spcond()) return 0;
  return evt_has_gate_rows() ? 1 : 0;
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

int exvkr_h_evt_subtab_lbl0(exvkr_ctx *c) { return evt_subtab_set_label(c, 0); }
int exvkr_h_evt_subtab_lbl1(exvkr_ctx *c) { return evt_subtab_set_label(c, 1); }
int exvkr_h_evt_subtab_lbl2(exvkr_ctx *c) { return evt_subtab_set_label(c, 2); }
int exvkr_h_evt_subtab_lbl3(exvkr_ctx *c) { return evt_subtab_set_label(c, 3); }
int exvkr_h_evt_subtab_lbl4(exvkr_ctx *c) { return evt_subtab_set_label(c, 4); }
