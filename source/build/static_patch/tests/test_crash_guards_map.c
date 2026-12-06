// Host unit test for MapCharacter::updateAnime & MapEventData::update NULL/OOB MapChipData* guards
// (Section 15 of src/jp_crash_guards.c, D1 rowid 39).
//
// Build & run on macOS/Linux host (or macmini):
//   cc -Wall -Wextra -Werror -I build/static_patch/tests/mock_inc -I build/static_patch/src \
//      build/static_patch/tests/test_crash_guards_map.c -o /tmp/test_cg_map && /tmp/test_cg_map
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define EXVKR_ORIG_crash_guard_bc_set_lb_id 0x1000u
#define EXVKR_ORIG_crash_guard_bu_auto_skill 0x2000u
#define EXVKR_ORIG_crash_guard_bu_nvx_skill  0x3000u

#include "exvkr.h"

static int g_log_count = 0;
void exvkr_ios_log(const char *fmt, ...) {
  (void)fmt;
  g_log_count++;
}
uintptr_t exvkr_base(void) { return 0x100000u; }
int exvkr_should_log(unsigned n) { return n <= 10; }
const char *exvkr_str_data(const void *s, size_t *len) {
  (void)s;
  if (len) *len = 0;
  return "";
}
void exvkr_str_init(void *s, const char *v) { (void)s; (void)v; }
void exvkr_str_destroy(void *s) { (void)s; }
void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn) { (void)c; (void)fn; }

// Mock MapManager singleton buffer (+0x2540 holds m_mapData*).
static uint8_t g_mock_mgr[0x2600];
static void *mock_map_mgr_shared(void) { return g_mock_mgr; }

void *exvkr_sym(const char *mangled) {
  if (mangled && strcmp(mangled, "_ZN10MapManager6sharedEv") == 0) {
    return (void *)(uintptr_t)mock_map_mgr_shared;
  }
  return NULL;
}

#include "jp_crash_guards.c"

static int g_pass = 0;
static int g_fail = 0;
static void check(int cond, const char *msg) {
  if (cond) {
    g_pass++;
  } else {
    fprintf(stderr, "FAIL: %s\n", msg);
    g_fail++;
  }
}

// Mock MapData + CCArray + ccArray + MapObjCommon
typedef struct {
  void **vtbl;
  int32_t w;
  int32_t h;
  void *chip_list;
  int calls;
} mock_map_data_t;

typedef struct {
  uint8_t pad[CCARRAY_DATA_OFF];
  void *data;
} mock_ccarray_obj_t;

typedef struct {
  int64_t num;
  int64_t max;
  void **arr;
} mock_ccarray_data_t;

static int32_t mock_get_w(void *p) {
  mock_map_data_t *m = (mock_map_data_t *)p;
  m->calls++;
  return m->w;
}
static int32_t mock_get_h(void *p) {
  mock_map_data_t *m = (mock_map_data_t *)p;
  m->calls++;
  return m->h;
}
static void *mock_get_list(void *p) {
  mock_map_data_t *m = (mock_map_data_t *)p;
  m->calls++;
  return m->chip_list;
}

static void set_obj_pos(uint8_t *obj, float x, float y) {
  memcpy(obj + MAPOBJ_POS_OFF, &x, sizeof(x));
  memcpy(obj + MAPOBJ_POS_OFF + sizeof(float), &y, sizeof(y));
}

static void init_char_ctx(exvkr_ctx *c, uint8_t *obj, void *map_data, uint64_t draw_fp) {
  memset(c, 0, sizeof(*c));
  c->x[19] = (uintptr_t)obj;
  c->x[22] = draw_fp;
#if defined(__APPLE__)
  c->x[0] = (uintptr_t)map_data;
#else
  c->x[23] = (uintptr_t)map_data;
#endif
}

int main(void) {
  void *vtbl[16];
  memset(vtbl, 0, sizeof(vtbl));
  vtbl[0x30 / 8] = (void *)(uintptr_t)mock_get_w;
  vtbl[0x40 / 8] = (void *)(uintptr_t)mock_get_h;
  vtbl[0x60 / 8] = (void *)(uintptr_t)mock_get_list;

  uint8_t dummy_chip[64];
  memset(dummy_chip, 0xAB, sizeof(dummy_chip));

  void *chips[12];
  for (int i = 0; i < 12; i++) chips[i] = dummy_chip;
  chips[5] = NULL;  // tile (1, 1) on 4x3 map is NULL!

  mock_ccarray_data_t cc = { .num = 12, .max = 12, .arr = chips };
  mock_ccarray_obj_t arr_obj;
  memset(&arr_obj, 0, sizeof(arr_obj));
  arr_obj.data = &cc;

  mock_map_data_t map = { .vtbl = vtbl, .w = 4, .h = 3, .chip_list = &arr_obj, .calls = 0 };

  uint8_t obj[0x100];
  memset(obj, 0, sizeof(obj));
  exvkr_ctx c;

  // 1. Valid in-bounds tile (2, 1) -> idx 6 -> non-NULL chip -> keeps drawFootPrint=1
  set_obj_pos(obj, 2.5f * 58.0f, 1.2f * 58.0f);
  init_char_ctx(&c, obj, &map, 1);
  check(exvkr_h_crash_guard_map_char_update_anime_chip(&c) == 0 && c.x[22] == 1,
        "char valid tile (2,1) keeps w22=1");
#if defined(__APPLE__)
  check(c.x[0] == (uintptr_t)&map, "char valid tile preserves x0 m_mapData on iOS");
#else
  check(c.x[23] == (uintptr_t)&map, "char valid tile preserves x23 m_mapData on Android");
#endif

  // 2. drawFootPrint==0 fast path does not call any vtable methods
  map.calls = 0;
  init_char_ctx(&c, obj, &map, 0);
  check(exvkr_h_crash_guard_map_char_update_anime_chip(&c) == 0 && c.x[22] == 0 && map.calls == 0,
        "char drawFootPrint=0 takes fast path without vtable calls");

  // 3. In-bounds tile (1, 1) with NULL MapChipData* (exact D1 rowid 39 fault!) -> clears w22=0
  set_obj_pos(obj, 1.0f * 58.0f, 1.0f * 58.0f);
  init_char_ctx(&c, obj, &map, 1);
  check(exvkr_h_crash_guard_map_char_update_anime_chip(&c) == 0 && c.x[22] == 0,
        "char NULL chip at (1,1) clears w22=0");

  // 4. Boundary off-by-one px == mapW (4.0 * 58.0f) -> clears w22=0
  set_obj_pos(obj, 4.0f * 58.0f, 0.0f);
  init_char_ctx(&c, obj, &map, 1);
  check(exvkr_h_crash_guard_map_char_update_anime_chip(&c) == 0 && c.x[22] == 0,
        "char px==mapW clears w22=0");

  // 5. Boundary off-by-one py == mapH (3.0 * 58.0f) -> clears w22=0
  set_obj_pos(obj, 0.0f, 3.0f * 58.0f);
  init_char_ctx(&c, obj, &map, 1);
  check(exvkr_h_crash_guard_map_char_update_anime_chip(&c) == 0 && c.x[22] == 0,
        "char py==mapH clears w22=0");

  // 6. Negative position (-0.5f, 0.0f) -> clears w22=0
  set_obj_pos(obj, -0.5f, 0.0f);
  init_char_ctx(&c, obj, &map, 1);
  check(exvkr_h_crash_guard_map_char_update_anime_chip(&c) == 0 && c.x[22] == 0,
        "char negative x clears w22=0");

  // 7. NaN / Inf / huge position -> clears w22=0
  set_obj_pos(obj, NAN, 10.0f);
  init_char_ctx(&c, obj, &map, 1);
  check(exvkr_h_crash_guard_map_char_update_anime_chip(&c) == 0 && c.x[22] == 0,
        "char NaN x clears w22=0");

  set_obj_pos(obj, 10.0f, INFINITY);
  init_char_ctx(&c, obj, &map, 1);
  check(exvkr_h_crash_guard_map_char_update_anime_chip(&c) == 0 && c.x[22] == 0,
        "char +Inf y clears w22=0");

  // 8. Truncated ccArray->num (num=4, tile (0,1) idx=4 >= num) -> clears w22=0
  cc.num = 4;
  set_obj_pos(obj, 0.0f, 1.0f * 58.0f);
  init_char_ctx(&c, obj, &map, 1);
  check(exvkr_h_crash_guard_map_char_update_anime_chip(&c) == 0 && c.x[22] == 0,
        "char idx >= ccArray->num clears w22=0");
  cc.num = 12;

  // 9. MapEventData::update with NULL m_mapData -> clears w0=0
  memset(g_mock_mgr, 0, sizeof(g_mock_mgr));
  set_obj_pos(obj, 0.0f, 0.0f);
  memset(&c, 0, sizeof(c));
  c.x[0] = 1;
  c.x[19] = (uintptr_t)obj;
  check(exvkr_h_crash_guard_map_event_update_chip(&c) == 0 && c.x[0] == 0,
        "event NULL m_mapData clears w0=0");

  // 10. MapEventData::update with valid m_mapData & valid tile (0,0) -> keeps w0=1
  *(void **)(g_mock_mgr + MAPMGR_MAPDATA_OFF) = &map;
  memset(&c, 0, sizeof(c));
  c.x[0] = 1;
  c.x[19] = (uintptr_t)obj;
  check(exvkr_h_crash_guard_map_event_update_chip(&c) == 0 && c.x[0] == 1,
        "event valid tile (0,0) keeps w0=1");

  // 11. MapEventData::update with OOB tile (4,0) -> clears w0=0
  set_obj_pos(obj, 4.0f * 58.0f, 0.0f);
  memset(&c, 0, sizeof(c));
  c.x[0] = 1;
  c.x[19] = (uintptr_t)obj;
  check(exvkr_h_crash_guard_map_event_update_chip(&c) == 0 && c.x[0] == 0,
        "event OOB tile (4,0) clears w0=0");

  // 12. MapEventData::update with isFootPrint=0 -> fast path, no vtable calls
  map.calls = 0;
  memset(&c, 0, sizeof(c));
  c.x[0] = 0;
  c.x[19] = (uintptr_t)obj;
  check(exvkr_h_crash_guard_map_event_update_chip(&c) == 0 && c.x[0] == 0 && map.calls == 0,
        "event isFootPrint=0 takes fast path");

  printf("RESULT: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail == 0 ? 0 : 1;
}
