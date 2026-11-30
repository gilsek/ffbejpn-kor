// Hooks moved from build/frida/jp_parade_res.js (sites/jp_parade_res.json).
//
// 봉인의 방 -> "Battle at Visectrum's Peak" (area 954) crashes offline: ParadeEntryRequest enters the area
// outside the normal area/gate flow, so the area pack is never mounted and the first map draw asks the loader for
// map954_1.jpg, gets null, and Texture2D::getContentSize(null) SIGSEGVs. This repeats the area bind at the parade
// entry points (and right before the map layout), from the staged release folder, and redirects un-installed CPK
// binds to the staged folder.
//
// The area -> CPK table is build/engine_overlay/area_resource_cpk.json (make_area_resource_cpk_map.py, from
// F_RESOURCE_MAP_MST), copied to files/exvius/ by jp_offline_build.py. The client's own path:
//   AreaScene::initialize -> AreaMapManager::bindAreaMapCpkAsync -> CriFileLoader::bindCpk(name, 2) -> sync()
// Local (non-export) offsets are used exactly as in the script; their first instruction words are checked before
// any use (like the script's ANCHOR words).
//
// State (the three entry points fire in a row for one area): the loader's own bound-file map is the authority
// (isExist(<area map image>)); on top of that a small per-loader/area cache remembers what we already mounted, so
// the entry-point burst (initialize -> loadFiles -> initialize) does not bind the same CPKs again, and a
// re-entrancy flag keeps the bindAreaMapCpkAsync hook from re-entering the mount while it runs.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

// AreaMst / AreaMapManager / ParadeEventInfoList fields (jp_parade_res.js:156, 166, 290, 291, 368, 374).
#define PR_OFF_AREA_ID      0x88
#define PR_OFF_AREA_IDS     0x28
#define PR_OFF_MGR_FLAG     0x50
#define PR_OFF_MGR_AREA_ID  0x9c
#define PR_OFF_EVENT_AREA   0xf4
#define PR_OFF_EVENT_SUB    0xf8
#define PR_OFF_LIST_ARRAY   0x30
#define PR_CCARRAY_ITEMS    0x10

// Local functions (no export), verified by PR_W_* below on Android.
#ifdef __APPLE__
#define PR_OFF_BIND_CPK     0x00a0bc4  // CriFileLoader::bindCpk(std::string const&, int)
#define PR_OFF_MGR_GET      0x007bb14  // CriFileLoader holder accessor ([holder] = CriFileLoader*)
#define PR_OFF_IS_EXIST     0x00a1908  // CriFileLoader::isExist(char const*) -> bool
#define PR_OFF_LOADER_SYNC  0x00a0c94  // CriFileLoader::sync()
#else
#define PR_OFF_BIND_CPK     0x15dc78c  // CriFileLoader::bindCpk(std::string const&, int)
#define PR_OFF_MGR_GET      0x15a246c  // CriFileLoader holder accessor ([holder] = CriFileLoader*)
#define PR_OFF_IS_EXIST     0x15ddafc  // CriFileLoader::isExist(char const*) -> bool
#define PR_OFF_LOADER_SYNC  0x15dc894  // CriFileLoader::sync()

static const uint32_t PR_W_BIND[] = {0xd101c3ff, 0xf9001bf7, 0xa90457f6, 0xa9054ff4, 0xa9067bfd, 0x910183fd,
                                     0xd53bd056};
static const uint32_t PR_W_MGR[] = {0xa9bf7bfd, 0x910003fd, 0xf000c6e8, 0x9118a108, 0x8dffd08, 0x360000a8,
                                    0xf000c6e0};
static const uint32_t PR_W_EXIST[] = {0xa9be4ff4, 0xa9017bfd, 0x910043fd, 0xaa0103f3, 0xaa0003f4, 0x97ffe159};
static const uint32_t PR_W_SYNC[] = {0xa9be4ff4, 0xa9017bfd, 0x910043fd, 0xf9401414, 0x9100c013, 0xeb13029f};
#endif

#define PR_SYM_NOW_AREA   "_ZN10ParadeUtil13getNowAreaMstEv"
#define PR_SYM_AREA_SHARED "_ZN14AreaMapManager6sharedEv"
#define PR_SYM_BIND_AREA   "_ZN14AreaMapManager19bindAreaMapCpkAsyncEP7AreaMst"
#define PR_SYM_LIST_SHARED "_ZN19ParadeEventInfoList6sharedEv"
#ifdef __APPLE__
#define PR_SYM_STR_ASSIGN \
  "_ZNSt3__112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKcm"
#else
#define PR_SYM_STR_ASSIGN \
  "_ZNSt6__ndk112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKcm"
#endif

#define PR_POOL_SIZE 384
#define PR_POOL_N    8
#define PR_MAX_NAMES 16
#define PR_CACHE_MAX 8

typedef void *(*pr_get_area_fn)(void);
typedef void *(*pr_shared_fn)(void);
typedef void (*pr_bind_area_fn)(void *, void *);
typedef void (*pr_bind_cpk_fn)(void *, const void *, int);
typedef void (*pr_sync_fn)(void *);
typedef uint8_t (*pr_is_exist_fn)(void *, const char *);
typedef void *(*pr_str_assign_fn)(void *, const char *, size_t);
typedef void *(*pr_list_shared_fn)(void);

static pr_get_area_fn p_get_now_area;
static pr_shared_fn p_area_shared;
static pr_shared_fn p_mgr_get;
static pr_bind_area_fn p_bind_area_orig;  // resolved lazily from EXVKR_ORIG_parade_bind_area_map
static pr_bind_cpk_fn p_bind_cpk;
static pr_sync_fn p_loader_sync;
static pr_is_exist_fn p_is_exist;
static pr_str_assign_fn p_str_assign;
static pr_list_shared_fn p_list_shared;
static void *p_bind_area_sym;  // availability test only; calls go through the orig trampoline
static int pr_state;           // 0 = unknown, 1 = ready, -1 = disabled

static volatile int pr_busy;  // mount / ensure is running

// ---- small helpers ----------------------------------------------------------------------------------------
static char g_pool[PR_POOL_N][PR_POOL_SIZE];
static unsigned g_pool_i;

static char *pr_pool_take(void) {
  char *p = g_pool[g_pool_i++ % PR_POOL_N];
  p[0] = 0;
  return p;
}

// Persistent copy of a path handed to CRI as char* (JS pooledCstr kept them alive forever). Few distinct cpks.
static const char *pr_intern(const char *s) {
  static const char *tab[256];
  static int n;
  int i;
  for (i = 0; i < n; i++)
    if (strcmp(tab[i], s) == 0) return tab[i];
  char *d = strdup(s);
  if (!d) return s;
  if (n < 256) tab[n++] = d;
  return d;
}

static int pr_ready(void) {
  if (pr_state) return pr_state > 0;
  pr_state = -1;
#ifndef __APPLE__
  if (memcmp(EXVKR_PTR(PR_OFF_BIND_CPK), PR_W_BIND, sizeof PR_W_BIND) != 0 ||
      memcmp(EXVKR_PTR(PR_OFF_MGR_GET), PR_W_MGR, sizeof PR_W_MGR) != 0 ||
      memcmp(EXVKR_PTR(PR_OFF_IS_EXIST), PR_W_EXIST, sizeof PR_W_EXIST) != 0 ||
      memcmp(EXVKR_PTR(PR_OFF_LOADER_SYNC), PR_W_SYNC, sizeof PR_W_SYNC) != 0) {
    EXVKR_LOG("PARADE_RES ANCHOR MISMATCH (local offsets), not installed");
    return 0;
  }
#endif
  p_get_now_area = (pr_get_area_fn)exvkr_sym(PR_SYM_NOW_AREA);
  if (!p_get_now_area) {
    EXVKR_LOG("PARADE_RES ANCHOR MISSING ParadeUtil::getNowAreaMst");
    return 0;
  }
  p_area_shared = (pr_shared_fn)exvkr_sym(PR_SYM_AREA_SHARED);
  p_bind_area_sym = exvkr_sym(PR_SYM_BIND_AREA);
  p_bind_cpk = (pr_bind_cpk_fn)EXVKR_PTR(PR_OFF_BIND_CPK);
  p_mgr_get = (pr_shared_fn)EXVKR_PTR(PR_OFF_MGR_GET);
  p_is_exist = (pr_is_exist_fn)EXVKR_PTR(PR_OFF_IS_EXIST);
  p_loader_sync = (pr_sync_fn)EXVKR_PTR(PR_OFF_LOADER_SYNC);
  pr_state = 1;
  return 1;
}

// libc++ std::string (std::string const& or std::string*) -> NUL-terminated copy.
static void pr_stdstr_key(const void *s, char *out, size_t cap) {
  size_t n = 0;
  const char *d;
  if (!out || !cap) return;
  out[0] = 0;
  d = exvkr_str_data(s, &n);
  if (!d || !n) return;
  if (n >= cap) n = cap - 1;
  memcpy(out, d, n);
  out[n] = 0;
}

static void pr_trim(char *s) {
  size_t n;
  while (*s == ' ' || *s == '\t' || *s == '\r' || *s == '\n') memmove(s, s + 1, strlen(s));
  n = strlen(s);
  while (n && (s[n - 1] == ' ' || s[n - 1] == '\t' || s[n - 1] == '\r' || s[n - 1] == '\n')) s[--n] = 0;
}

static void *pr_loader(void) {
  void *holder;
  if (!p_mgr_get) return NULL;
  holder = p_mgr_get();
  if (!holder) return NULL;
  return *(void **)holder;
}

static void pr_sync(void *loader) {
  if (!loader || !p_loader_sync) return;
  p_loader_sync(loader);
}

static int pr_is_exist(void *loader, const char *name) {
  if (!loader || !name || !name[0] || !p_is_exist) return 0;
  return p_is_exist(loader, name);
}

// Staged release folder first (flat_ko = Korean rebuild, then flat), then the installed files dir (release packs
// unpack straight into files/, 2026-11-17).
static const char *pr_staged_path(const char *name) {
  const char *flat = exvkr_ffbe_dir();
  const char *files = exvkr_files_dir();
  char *p;
  if (!name || !name[0]) return NULL;
  if (flat) {
    p = pr_pool_take();
    snprintf(p, PR_POOL_SIZE, "%sflat_ko/%s", flat, name);
    if (exvkr_file_exists(p)) return p;
    p = pr_pool_take();
    snprintf(p, PR_POOL_SIZE, "%sflat/%s", flat, name);
    if (exvkr_file_exists(p)) return p;
  }
  if (files) {
    p = pr_pool_take();
    snprintf(p, PR_POOL_SIZE, "%s%s", files, name);
    if (exvkr_file_exists(p)) return p;
  }
  return NULL;
}

// CriFileLoader::bindCpk(path, 2) with a real libc++ std::string temporary (char* raises bad_alloc, :71).
static int pr_bind_one(void *loader, const char *path) {
  _Alignas(8) unsigned char ss[24];
  size_t n = 0;
  const char *d;
  if (!loader || !path || !p_bind_cpk) return 0;
  exvkr_str_init(ss, path);
  d = exvkr_str_data(ss, &n);
  if (!d || n != strlen(path)) {  // libc++_shared missing: do not hand an empty name to the binder
    exvkr_str_destroy(ss);
    EXVKR_LOG("PARADE_RES std::string unavailable for %s", path);
    return 0;
  }
  p_bind_cpk(loader, ss, 2);
  exvkr_str_destroy(ss);
  return 1;
}

// ---- area_resource_cpk.json -------------------------------------------------------------------------------
static exvkr_json *g_map;
static int g_map_tried;

static exvkr_json *pr_map(void) {
  char paths[2][PR_POOL_SIZE];
  int npaths = 0;
  const char *exvius = exvkr_exvius_dir();
  const char *flat = exvkr_ffbe_dir();
  if (g_map) return g_map;
  if (exvius) snprintf(paths[npaths++], PR_POOL_SIZE, "%sarea_resource_cpk.json", exvius);
  if (flat) snprintf(paths[npaths++], PR_POOL_SIZE, "%sexvius/area_resource_cpk.json", flat);
  for (int i = 0; i < npaths; i++) {
    char *text = exvkr_read_file(paths[i], NULL);
    exvkr_json *j;
    if (!text) continue;
    j = exvkr_json_parse(text);
    free(text);
    if (j) {
      g_map = j;
      EXVKR_LOG("PARADE_RES map=%d areas from %s", exvkr_json_len(exvkr_json_get(j, "areas")), paths[i]);
      return j;
    }
    EXVKR_LOG("PARADE_RES map parse failed %s", paths[i]);
  }
  if (!g_map_tried) {
    g_map_tried = 1;
    EXVKR_LOG("PARADE_RES map file absent (%s | %s) -> fallback AreaMapManager::bindAreaMapCpkAsync",
              npaths > 0 ? paths[0] : "?", npaths > 1 ? paths[1] : "?");
  }
  return NULL;
}

typedef struct {
  const char *name[PR_MAX_NAMES];
  int n;
} pr_names;

static void pr_add(pr_names *l, const char *name) {
  if (!name || !name[0]) return;
  for (int i = 0; i < l->n; i++)
    if (strcmp(l->name[i], name) == 0) return;
  if (l->n < PR_MAX_NAMES) l->name[l->n++] = name;
}

// Areas whose packs the master forgot (jp_parade_res.js:229).
typedef struct {
  int id;
  const char *cpk;
  const char *map;
} pr_extra;

static const pr_extra PR_EXTRA[] = {
    {5155, "area_ex_mG73tpLd.cpk", "map725_1.jpg"},  {725, "area_ex_mG73tpLd.cpk", "map725_1.jpg"},
    {5220, "area_ex2_4pIfNrj3.cpk", "map729_1.jpg"}, {729, "area_ex2_4pIfNrj3.cpk", "map729_1.jpg"},
    {866, "area_ex15_Kgd7Ni5y.cpk", "map796_1.jpg"}, {1599, "area37_32IGc6S0.cpk", "map99_1.jpg"},
    {1000, "area_bt1.cpk", "map9850_1.jpg"},         {1001, "area_bt1.cpk", "map9850_1.jpg"},
    {1002, "area_bt1.cpk", "map9850_1.jpg"},         {1003, "area_bt1.cpk", "map9850_1.jpg"},
    {1004, "area_bt1.cpk", "map9850_1.jpg"},         {1005, "area_bt1.cpk", "map9850_1.jpg"},
    {1006, "area_bt1.cpk", "map9850_1.jpg"},         {1007, "area_bt1.cpk", "map9850_1.jpg"},
};

static const pr_extra *pr_extra_find(int area_id) {
  for (size_t i = 0; i < sizeof PR_EXTRA / sizeof PR_EXTRA[0]; i++)
    if (PR_EXTRA[i].id == area_id) return &PR_EXTRA[i];
  return NULL;
}

static const exvkr_json *pr_by_area(const exvkr_json *table, int area_id) {
  char key[16];
  if (!table) return NULL;
  snprintf(key, sizeof key, "%d", area_id);
  return exvkr_json_get(exvkr_json_get(table, "areas"), key);
}

// "108600,400716" -> resource rows -> cpk names (jp_parade_res.js:159).
static void pr_add_ids(pr_names *l, const char *ids, const exvkr_json *table) {
  char buf[256];
  char *p;
  size_t n;
  const exvkr_json *res;
  if (!ids || !ids[0]) return;
  n = strlen(ids);
  if (n >= sizeof buf) n = sizeof buf - 1;
  memcpy(buf, ids, n);
  buf[n] = 0;
  res = exvkr_json_get(table, "resources");
  for (p = buf; p && *p;) {
    char *comma = strchr(p, ',');
    if (comma) *comma = 0;
    pr_trim(p);
    if (*p) pr_add(l, exvkr_json_str(exvkr_json_get(res, p), NULL));
    p = comma ? comma + 1 : NULL;
  }
}

static void pr_collect_names(const exvkr_json *table, int area_id, const char *ids, pr_names *l) {
  const pr_extra *ex = pr_extra_find(area_id);
  const exvkr_json *by, *cpks;
  if (ex) pr_add(l, ex->cpk);
  by = pr_by_area(table, area_id);
  cpks = exvkr_json_get(by, "cpks");
  for (int i = 0; i < exvkr_json_len(cpks); i++) pr_add(l, exvkr_json_str(exvkr_json_at(cpks, i), NULL));
  if (ids) pr_add_ids(l, ids, table);
}

// First name of a possibly comma-separated map list (the script's isExist check; see the memo).
static const char *pr_first_component(const char *m, char *out, size_t cap) {
  size_t n, s = 0;
  if (!m || !out || !cap) return NULL;
  n = strcspn(m, ",");
  while (s < n && (m[s] == ' ' || m[s] == '\t')) s++;
  while (n > s && (m[n - 1] == ' ' || m[n - 1] == '\t')) n--;
  n -= s;
  if (!n || n >= cap) return NULL;
  memcpy(out, m + s, n);
  out[n] = 0;
  return out;
}

static const char *pr_first_map(int area_id, const exvkr_json *by, char *out, size_t cap) {
  const pr_extra *ex = pr_extra_find(area_id);
  const char *m = ex ? ex->map : NULL;
  if (!m) m = exvkr_json_str(exvkr_json_get(by, "map"), "");
  return pr_first_component(m, out, cap);
}

// ---- mounted-area state -----------------------------------------------------------------------------------
typedef struct {
  uintptr_t loader;
  int area;
  char map[96];  // first map image we verified (empty = bound, nothing to verify with)
} pr_cache_entry;

static pr_cache_entry g_cache[PR_CACHE_MAX];
static int g_cache_used;
static unsigned g_cache_rr;

static pr_cache_entry *pr_cache_find(uintptr_t loader, int area) {
  for (int i = 0; i < g_cache_used; i++)
    if (g_cache[i].loader == loader && g_cache[i].area == area) return &g_cache[i];
  return NULL;
}

static void pr_cache_drop(pr_cache_entry *e) {
  if (e) memset(e, 0, sizeof *e);
}

static void pr_cache_put(uintptr_t loader, int area, const char *map) {
  pr_cache_entry *e = pr_cache_find(loader, area);
  size_t n = 0;
  if (!e) {
    if (g_cache_used < PR_CACHE_MAX) {
      e = &g_cache[g_cache_used++];
    } else {
      e = &g_cache[g_cache_rr++ % PR_CACHE_MAX];
    }
  }
  memset(e, 0, sizeof *e);
  e->loader = loader;
  e->area = area;
  if (map) {
    n = strlen(map);
    if (n >= sizeof e->map) n = sizeof e->map - 1;
    memcpy(e->map, map, n);
    e->map[n] = 0;
  }
}

// The loader's own bound-file map is authoritative; the cache only covers areas with no map image name and
// avoids re-binding during the entry-point burst.
static int pr_already_mounted(uintptr_t loader, int area_id, const char *map_name) {
  pr_cache_entry *e = pr_cache_find(loader, area_id);
  if (e) {
    if (!e->map[0]) return 1;
    if (pr_is_exist((void *)loader, e->map)) return 1;
    pr_cache_drop(e);
  }
  if (map_name && pr_is_exist((void *)loader, map_name)) {
    pr_cache_put(loader, area_id, map_name);
    return 1;
  }
  return 0;
}

// ---- mount ------------------------------------------------------------------------------------------------
static void pr_call_bind_area_map(void *area) {
  if (!p_bind_area_sym || !p_area_shared || !area) return;
  if (!p_bind_area_orig) p_bind_area_orig = (pr_bind_area_fn)exvkr_orig_fn(parade_bind_area_map);
  p_bind_area_orig(p_area_shared(), area);
}

static int pr_bind_names(const char *site, const pr_names *l, void *loader) {
  int bound = 0;
  for (int i = 0; i < l->n; i++) {
    const char *src = pr_staged_path(l->name[i]);
    if (!src) {
      EXVKR_LOG("PARADE_RES %s MISSING staged %s", site, l->name[i]);
      continue;
    }
    if (pr_bind_one(loader, src)) {
      bound++;
      EXVKR_LOG("PARADE_RES %s bind %s <- %s", site, l->name[i], src);
    } else {
      EXVKR_LOG("PARADE_RES %s bind failed %s", site, l->name[i]);
    }
  }
  return bound;
}

// jp_parade_res.js:152 mountInner
static void pr_mount_inner(const char *site) {
  void *area_p, *loader;
  const exvkr_json *table;
  pr_names names;
  char ids[256], mapbuf[160], seen[128];
  const char *map_name;
  int area_id, bound = 0, visible = 0;

  if (!pr_ready()) return;
  area_p = p_get_now_area();
  if (!area_p) {
    EXVKR_LOG("PARADE_RES %s area mst=null (skip)", site);
    return;
  }
  area_id = *(const int32_t *)((const char *)area_p + PR_OFF_AREA_ID);
  pr_stdstr_key(*(const void *const *)((const char *)area_p + PR_OFF_AREA_IDS), ids, sizeof ids);
  table = pr_map();
  names.n = 0;
  if (table) pr_collect_names(table, area_id, ids, &names);
  if (!names.n) {
    if (p_bind_area_sym && p_area_shared) {
      pr_call_bind_area_map(area_p);
      loader = pr_loader();
      if (loader) pr_sync(loader);
      EXVKR_LOG("PARADE_RES %s area=%d fallback bindAreaMapCpkAsync done (ids=%s)", site, area_id, ids);
    } else {
      EXVKR_LOG("PARADE_RES %s area=%d ids=%s no cpk in map (and no fallback)", site, area_id, ids);
    }
    return;
  }
  loader = pr_loader();
  if (!loader) {
    EXVKR_LOG("PARADE_RES %s loader=null (skip)", site);
    return;
  }
  map_name = pr_first_map(area_id, pr_by_area(table, area_id), mapbuf, sizeof mapbuf);
  if (pr_already_mounted((uintptr_t)loader, area_id, map_name)) {
    EXVKR_LOG("PARADE_RES %s area=%d already mounted (%s)", site, area_id, map_name ? map_name : "state");
    return;
  }
  bound = pr_bind_names(site, &names, loader);
  if (bound) pr_sync(loader);
  visible = map_name ? pr_is_exist(loader, map_name) : 0;
  if (map_name && !visible && p_bind_area_sym && p_area_shared) {
    // The staged path did not reach the binder (e.g. the app cannot open the staged folder): bind again through
    // the client's own area bind, which resolves the cpk from the installed files dir (jp_parade_res.js:204).
    pr_call_bind_area_map(area_p);
    pr_sync(loader);
    EXVKR_LOG("PARADE_RES %s area=%d staged bind not visible -> bindAreaMapCpkAsync", site, area_id);
    visible = pr_is_exist(loader, map_name);
  }
  if (map_name && visible) pr_cache_put((uintptr_t)loader, area_id, map_name);
  seen[0] = 0;
  if (map_name) snprintf(seen, sizeof seen, " isExist(%s)=%d", map_name, visible);
  EXVKR_LOG("PARADE_RES %s area=%d ids=%s cpk=%d/%d%s", site, area_id, ids, bound, names.n, seen);
}

static void pr_mount(const char *site) {
  if (pr_busy) return;
  pr_busy = 1;
  pr_mount_inner(site);
  pr_busy = 0;
}

// jp_parade_res.js:239 ensureAreaMounted
static void pr_ensure_inner(const char *site, int area_id, void *area_p, int sync_first) {
  const exvkr_json *table, *by;
  pr_names names;
  char ids[256], mapbuf[160];
  const char *first_map;
  void *loader;
  int bound;

  if (!pr_ready() || area_id <= 0) return;
  table = pr_map();
  if (!table) return;
  by = pr_by_area(table, area_id);
  names.n = 0;
  pr_collect_names(table, area_id, NULL, &names);
  if (area_p) {
    pr_stdstr_key(*(const void *const *)((const char *)area_p + PR_OFF_AREA_IDS), ids, sizeof ids);
    pr_add_ids(&names, ids, table);
  }
  if (!names.n) return;
  loader = pr_loader();
  if (!loader) return;
  if (sync_first) pr_sync(loader);
  first_map = pr_first_map(area_id, by, mapbuf, sizeof mapbuf);
  if (pr_already_mounted((uintptr_t)loader, area_id, first_map)) return;
  bound = pr_bind_names(site, &names, loader);
  if (bound) pr_sync(loader);
  if (first_map && bound) pr_cache_put((uintptr_t)loader, area_id, first_map);
}

static void pr_ensure(const char *site, int area_id, void *area_p, int sync_first) {
  if (pr_busy) return;
  pr_busy = 1;
  pr_ensure_inner(site, area_id, area_p, sync_first);
  pr_busy = 0;
}

// ---- hook handlers ----------------------------------------------------------------------------------------
int exvkr_h_parade_area_init(exvkr_ctx *c) {
  (void)c;
  pr_mount("ParadeAreaScene::initialize");
  return 0;
}

int exvkr_h_parade_dungeon_load_files(exvkr_ctx *c) {
  (void)c;
  pr_mount("ParadeDungeonScene::loadFiles");
  return 0;
}

int exvkr_h_parade_dungeon_init(exvkr_ctx *c) {
  (void)c;
  pr_mount("ParadeDungeonScene::initialize");
  return 0;
}

// onLeave of the client's own area bind: fill in the packs its table forgot.
int exvkr_h_parade_bind_area_map(exvkr_ctx *c) {
  void *area = (void *)(uintptr_t)c->x[1];
  exvkr_call_orig(c, parade_bind_area_map);
  if (area) pr_ensure("bindAreaMapCpkAsync", *(const int32_t *)((const char *)area + PR_OFF_AREA_ID), area, 1);
  return 1;
}

int exvkr_h_parade_set_layout_area_map(exvkr_ctx *c) {
  const void *mgr = (const void *)(uintptr_t)c->x[0];
  if (!mgr || ((const unsigned char *)mgr)[PR_OFF_MGR_FLAG] != 0) return 0;
  pr_ensure("setLayoutAreaMap", *(const int32_t *)((const char *)mgr + PR_OFF_MGR_AREA_ID), NULL, 0);
  return 0;
}

// Redirect un-installed CPK binds to the staged folder (jp_parade_res.js:302).
int exvkr_h_parade_cri_bind_cpk(exvkr_ctx *c) {
  static unsigned hits;
  const char *orig = (const char *)(uintptr_t)c->x[2];
  const char *flat;
  const char *base;
  char basebuf[160];
  char *slot;
  size_t n;
  if (!pr_ready() || !orig) return 0;
  flat = exvkr_ffbe_dir();
  if (!flat) return 0;
  base = strrchr(orig, '/');
  base = base ? base + 1 : orig;
  n = strlen(base);
  if (n < 5 || n >= sizeof basebuf || strcmp(base + n - 4, ".cpk") != 0) return 0;
  memcpy(basebuf, base, n + 1);
  slot = pr_pool_take();
  snprintf(slot, PR_POOL_SIZE, "%sflat_ko/%s", flat, basebuf);
  if (!exvkr_file_exists(slot)) {
    if (exvkr_file_exists(orig)) return 0;
    snprintf(slot, PR_POOL_SIZE, "%sflat/%s", flat, basebuf);
    if (!exvkr_file_exists(slot)) return 0;
  }
  if (strcmp(slot, orig) == 0) return 0;
  c->x[2] = (uint64_t)(uintptr_t)pr_intern(slot);  // the binder may keep the char*: never reuse the buffer
  if (exvkr_should_log(++hits))
    EXVKR_LOG("PARADE_RES criFsBinder_BindCpk %s -> %s", basebuf, slot);
  return 0;
}

// onLeave of CriUtils::getCpkPathWithFileName: an empty result becomes the staged path (jp_parade_res.js:334).
int exvkr_h_parade_cpk_path(exvkr_ctx *c) {
  static unsigned hits;
  void *sret = (void *)(uintptr_t)c->x[8];
  char name[192];
  const char *src;
  size_t n = 0;
  const char *d;
  if (!pr_ready()) return 0;
  pr_stdstr_key((const void *)(uintptr_t)c->x[0], name, sizeof name);
  exvkr_call_orig(c, parade_cpk_path);
  if (!sret || !name[0]) return 1;
  d = exvkr_str_data(sret, &n);
  if (d && n) return 1;
  src = pr_staged_path(name);
  if (!src) return 1;
  if (!p_str_assign) p_str_assign = (pr_str_assign_fn)exvkr_sym(PR_SYM_STR_ASSIGN);
  if (!p_str_assign) return 1;
  p_str_assign(sret, src, strlen(src));
  if (exvkr_should_log(++hits)) EXVKR_LOG("PARADE_RES getCpkPathWithFileName %s -> %s", name, src);
  return 1;
}

// ParadeEntryScene::setAreaMst: move this area's row to index 0 so the first-match sub-type scan returns it
// (jp_parade_res.js:362; the offline gate serves one row per parade tile, all sub-type 1, so 954 always won).
int exvkr_h_parade_entry_area(exvkr_ctx *c) {
  static unsigned hits;
  const void *area = (const void *)(uintptr_t)c->x[1];
  void *list;
  void *arr;
  int64_t num;
  void **items;
  if (!pr_ready() || !area) return 0;
  if (!p_list_shared) p_list_shared = (pr_list_shared_fn)exvkr_sym(PR_SYM_LIST_SHARED);
  if (!p_list_shared) return 0;
  list = p_list_shared();
  if (!list) return 0;
  arr = *(void **)((const char *)list + PR_OFF_LIST_ARRAY);
  if (!arr) return 0;
  num = *(const int64_t *)arr;
  items = *(void ***)((const char *)arr + PR_CCARRAY_ITEMS);
  if (num <= 0 || num > 100000 || !items) {
    if (exvkr_should_log(++hits)) EXVKR_LOG("PARADE_RES entry num=%lld (skip)", (long long)num);
    return 0;
  }
  {
    int area_id = *(const int32_t *)((const char *)area + PR_OFF_AREA_ID);
    for (int64_t i = 0; i < num; i++) {
      void *row = items[i];
      if (!row) continue;
      if (*(const int32_t *)((const char *)row + PR_OFF_EVENT_AREA) != area_id) continue;
      if (i > 0) {
        items[i] = items[0];
        items[0] = row;
      }
      if (exvkr_should_log(++hits))
        EXVKR_LOG("PARADE_RES entry area=%d row %lld->0 of %lld subtype=%d", area_id, (long long)i,
                  (long long)num, *(const int32_t *)((const char *)row + PR_OFF_EVENT_SUB));
      return 0;
    }
    if (exvkr_should_log(++hits))
      EXVKR_LOG("PARADE_RES entry area=%d no row in %lld", area_id, (long long)num);
  }
  return 0;
}

// Block Dark Visions / Abyss departure when the selected parade deck has 0 units.
int exvkr_h_parade_touch_mission_start(exvkr_ctx *c) {
  typedef int (*get_active_deck_fn)(void *);
  typedef void *(*deck_list_shared_fn)(void);
  typedef void *(*deck_at_fn)(void *, int);
  typedef int (*deck_count_fn)(void *);
  typedef void (*play_ok_se_fn)(void *, int);
  typedef void (*notice_fn)(void *, int, const void *, int);
  static const char *k_notice_sym =
      "_ZN9GameScene17changeNoticeSceneEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEb";
  void *self = (void *)(uintptr_t)c->x[0];
  get_active_deck_fn fn_active = (get_active_deck_fn)exvkr_sym("_ZN22ParadePartyCommonScene15getActiveDeckNoEv");
  deck_list_shared_fn fn_shared = (deck_list_shared_fn)exvkr_sym("_ZN17UserPartyDeckList6sharedEv");
  deck_at_fn fn_at = (deck_at_fn)exvkr_sym("_ZN17UserPartyDeckList16getObjectAtIndexEi");
  deck_count_fn fn_count = (deck_count_fn)exvkr_sym("_ZN17BasePartyInfoList8getCountEv");
  if (!self || !fn_active || !fn_shared || !fn_at || !fn_count) return 0;

  int deck_no = fn_active(self);
  if (deck_no < 0) return 0;
  void *list = fn_shared();
  if (!list) return 0;
  void *deck = fn_at(list, deck_no);
  if (!deck) return 0;
  int count = fn_count(deck);
  if (count > 0) return 0;

  play_ok_se_fn fn_se = (play_ok_se_fn)exvkr_sym("_ZN9GameScene8playOkSeEb");
  notice_fn fn_notice = (notice_fn)exvkr_sym(k_notice_sym);
  if (fn_se) fn_se(self, 1);
  if (fn_notice) {
    unsigned char msg[24];
    exvkr_str_init(msg, "파티에 유닛을 편성해 주십시오.");
    fn_notice(self, 0, msg, 1);
    exvkr_str_destroy(msg);
  }
  EXVKR_LOG("PARADE_RES blocked empty deck departure (deck=%d)", deck_no);
  return 1;
}
