#define _CRT_SECURE_NO_WARNINGS
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _MSC_VER
#define __attribute__(x)
typedef struct {
  uint64_t lo;
  uint64_t hi;
} __uint128_t;
#endif

#define EXVKR_ORIG_minimap_draw_event 0x5000u

#include "exvkr.h"

static int g_pass;
static int g_fail;

static void check(int cond, const char *msg) {
  if (cond) {
    g_pass++;
  } else {
    g_fail++;
    printf("FAIL %s\n", msg);
  }
}

/* ---------- malloc/free tracker (verifies iOS immediate free & Android retention) ---------- */
static int g_malloc_calls;
static int g_free_calls;
static int g_malloc_fail;
static void *g_last_malloc_ptr;
static void *g_last_free_ptr;

static void *test_malloc(size_t sz) {
  void *p;
  g_malloc_calls++;
  if (g_malloc_fail) return NULL;
  p = malloc(sz);
  g_last_malloc_ptr = p;
  return p;
}

static void test_free(void *p) {
  if (!p) return;
  g_free_calls++;
  g_last_free_ptr = p;
  free(p);
}

/* ---------- exvkr mocks ---------- */
uintptr_t exvkr_base(void) { return 0x1000u; }
int exvkr_should_log(unsigned n) {
  (void)n;
  return 0;
}

static int g_call_orig_calls;
static void *g_call_orig_fn;
void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn) {
  g_call_orig_calls++;
  g_call_orig_fn = (void *)(uintptr_t)fn;
  /* Simulate the call_orig.S ABI clobber of x0..x7. */
  c->x[0] = 0xdeadbeefu;
  c->x[1] = 0xcafebabeu;
  c->x[2] = 0x11111111u;
  c->x[3] = 0x22222222u;
  c->x[4] = 0x33333333u;
  c->x[5] = 0x44444444u;
  c->x[6] = 0x55555555u;
  c->x[7] = 0x66666666u;
}

typedef void (*mock_sret1_fn)(void *self, void *out);
static int g_sret1_calls;
void exvkr_call_sret1(uintptr_t fn, void *self, void *out) {
  mock_sret1_fn f = (mock_sret1_fn)fn;
  g_sret1_calls++;
  if (f) f(self, out);
}

static int g_kill_file_exists;
static int g_dir_null;
static int g_file_exists_calls;
static char g_dir[64];
const char *exvkr_exvius_dir(void) { return g_dir_null ? NULL : g_dir; }
int exvkr_file_exists(const char *path) {
  const char *want = "/tmp/test_exvius/disable_minimap_chest";
  g_file_exists_calls++;
  if (g_kill_file_exists && path && strcmp(path, want) == 0) return 1;
  return 0;
}

#ifdef __APPLE__
void exvkr_ios_log(const char *fmt, ...) { (void)fmt; }
#else
int __android_log_print(int prio, const char *tag, const char *fmt, ...) {
  (void)prio;
  (void)tag;
  (void)fmt;
  return 0;
}
#endif

/* ---------- fake engine objects ---------- */
#define MAX_FT 80
#define MAX_SW 80
#define MAX_MOCK_SPRITES 96
#define MAX_MOCK_BATCHES 8

typedef struct {
  int tid;
  void *ft;
} ft_entry_t;

typedef struct {
  int sw;
  void *mst;
} sw_entry_t;

static uint64_t g_ft_list_obj[8];
static uint64_t g_sw_list_obj[8];
static uint64_t g_ft_objs[MAX_FT][0x70 / 8];
static ft_entry_t g_ft_entries[MAX_FT];
static int g_ft_entry_count;
static uint64_t g_sw_objs[MAX_SW][8 / 8];
static sw_entry_t g_sw_entries[MAX_SW];
static int g_sw_entry_count;
#ifndef __APPLE__
static uint64_t g_map_mgr_obj[0x140 / 8];
#endif

static int g_ft_shared_null;
static int g_sw_shared_null;
static int g_sw_obj_null;
static int g_mm_null;
static int g_missing_check_sym;
static int g_missing_ft_sym;
static int g_missing_dict_sym;
static int g_missing_sw_shared_sym;
static int g_missing_sw_obj_sym;
static int g_missing_mm_shared_sym;

/* Icon rendering mock state */
typedef struct {
  float x, y;
} mock_vec2_t;
typedef struct {
  float w, h;
} mock_size_t;
typedef struct {
  float x, y, w, h;
} mock_rect_t;

static int g_icon_mode_enabled; /* 1 = icon syms present, 0 = force fallback mode */
static int g_tex_init_fail;
static int g_op_new_fail;
static int g_sbn_create_fail;
static int g_game_sprite_init_fail;
static int g_game_layer_null;
static int g_layer31_null;
static int g_missing_vtm_sym;

/* Call order tracking: 1=initWithData, 2=addDataTexture, 3=setAliasTexParameters */
static int g_tex_call_log[8];
static int g_tex_call_log_n;
static int g_op_new_calls;
static size_t g_op_new_last_size;
static int g_tex_ctor_calls;
static int g_tex_init_calls;
static int g_tex_init_w, g_tex_init_h, g_tex_init_fmt;
static intptr_t g_tex_init_len;
static mock_size_t g_tex_init_sz;
static uint8_t g_tex_sample_px[3][4]; /* center-ish sample pixel per variant */
static uint8_t g_tex_gutter_alpha_max;
static int g_tex_set_alias_calls;
static int g_vtm_add_calls;
static int g_vtm_last_len;
static int g_vtm_last_fmt;
static mock_size_t g_vtm_last_sz;

static uint64_t g_mock_tex_obj[0x100 / 8];
static uint64_t g_mock_gl_shared_obj[8];
static uint64_t g_mock_layer31_obj[8];

typedef struct {
  void **vtable;
  void *parent;
  int visible;
  int visible_calls;
  int add_child_calls;
  int remove_all_calls;
  int remove_from_parent_calls;
  int ref_count;
  int retain_calls;
  int release_calls;
  int teardown_order[4];
  int teardown_order_n;
} mock_batch_t;

typedef struct {
  void **vtable;
  void *tex;
  float pos_x, pos_y;
  int pos_calls;
  mock_vec2_t anchor;
  int anchor_calls;
  mock_rect_t rect;
  int rect_calls;
  int visible;
  int visible_calls;
} mock_icon_sprite_t;

static mock_batch_t g_mock_batches[MAX_MOCK_BATCHES];
static int g_mock_batch_count;
static mock_icon_sprite_t g_mock_icon_sprites[MAX_MOCK_SPRITES];
static int g_mock_icon_sprite_count;
static int g_layer31_add_child_calls;
static void *g_layer31_last_child;
static int g_layer31_last_z;
static int g_last_layer_id;
static int g_tex_release_calls;
static int g_sbn_create_calls;
static intptr_t g_sbn_last_cap;

static void *g_batch_vt[0x600 / sizeof(void *) + 1];
static void *g_layer_vt[0x600 / sizeof(void *) + 1];
static void *g_icon_spr_vt[0x600 / sizeof(void *) + 1];

static int g_check_result;
static int g_deny_sw;
static int g_check_calls;
static int g_check_last_x0_null;
static int g_check_last_sw;
static int g_check_last_flag;
static void *g_check_last_mm;

static void *mock_ft_shared(void) { return g_ft_shared_null ? NULL : (void *)g_ft_list_obj; }
static void *mock_sw_shared(void) { return g_sw_shared_null ? NULL : (void *)g_sw_list_obj; }
#ifndef __APPLE__
static void *mock_map_mgr_shared(void) { return g_mm_null ? NULL : (void *)g_map_mgr_obj; }
#endif

static void *mock_dict_object_for_key(void *list, long key) {
  int i;
  if (list != (void *)g_ft_list_obj) return NULL;
  for (i = 0; i < g_ft_entry_count; i++) {
    if (g_ft_entries[i].tid == (int)key) return g_ft_entries[i].ft;
  }
  return NULL;
}

static void *mock_switch_object_for_key(void *list, int key) {
  int i;
  if (list != (void *)g_sw_list_obj) return NULL;
  if (g_sw_obj_null) return NULL;
  for (i = 0; i < g_sw_entry_count; i++) {
    if (g_sw_entries[i].sw == key) return g_sw_entries[i].mst;
  }
  return NULL;
}

#ifndef __APPLE__
static int mock_check_event_switch(void *mm, int sw, int flag) {
  g_check_calls++;
  g_check_last_mm = mm;
  g_check_last_x0_null = (mm == NULL);
  g_check_last_sw = sw;
  g_check_last_flag = flag;
  if (sw == g_deny_sw) return 0;
  return g_check_result;
}
#endif

#ifdef __APPLE__
/* Matches real iOS user_switch_check_int (0x1003657b4): 1 = opened ('1'), 0 = unopened ('0'). */
static int mock_user_switch_check_int(void *unused, int sw, int flag) {
  (void)unused;
  g_check_calls++;
  g_check_last_mm = unused;
  g_check_last_x0_null = (unused == NULL);
  g_check_last_sw = sw;
  g_check_last_flag = flag;
  if (sw == g_deny_sw) return 1;
  return g_check_result ? 0 : 1;
}
#endif

/* ---------- mock Texture2D / SBN / GameSprite / GameLayer / Ref ---------- */
static void *mock_op_new(size_t sz) {
  g_op_new_calls++;
  g_op_new_last_size = sz;
  if (g_op_new_fail) return NULL;
  memset(g_mock_tex_obj, 0, sizeof g_mock_tex_obj);
  return (void *)g_mock_tex_obj;
}

static void mock_tex2d_ctor(void *tex) {
  (void)tex;
  g_tex_ctor_calls++;
}

static uint8_t mock_tex2d_init_with_data(void *tex, const void *data, intptr_t data_len,
                                         int fmt, int w, int h, const mock_size_t *sz) {
  const uint8_t *px = (const uint8_t *)data;
  int v, i;
  (void)tex;
  g_tex_init_calls++;
  if (g_tex_call_log_n < 8) g_tex_call_log[g_tex_call_log_n++] = 1;
  g_tex_init_len = data_len;
  g_tex_init_fmt = fmt;
  g_tex_init_w = w;
  g_tex_init_h = h;
  if (sz) g_tex_init_sz = *sz;
  if (px && w == 128 && h == 32 && data_len == 128 * 32 * 4) {
    g_tex_gutter_alpha_max = 0;
    for (v = 0; v < 3; v++) {
      /* Sample pixel (v*24 + 12, 2) = top bright rim of octagon */
      size_t off = ((size_t)2 * 128u + (size_t)(v * 24 + 12)) * 4u;
      memcpy(g_tex_sample_px[v], px + off, 4);
      /* Verify 1px transparent gutter on top/bottom/left/right of each 24x24 cell */
      for (i = 0; i < 24; i++) {
        uint8_t a_top = px[((size_t)0 * 128u + (size_t)(v * 24 + i)) * 4u + 3];
        uint8_t a_bot = px[((size_t)23 * 128u + (size_t)(v * 24 + i)) * 4u + 3];
        uint8_t a_l = px[((size_t)i * 128u + (size_t)(v * 24 + 0)) * 4u + 3];
        uint8_t a_r = px[((size_t)i * 128u + (size_t)(v * 24 + 23)) * 4u + 3];
        if (a_top > g_tex_gutter_alpha_max) g_tex_gutter_alpha_max = a_top;
        if (a_bot > g_tex_gutter_alpha_max) g_tex_gutter_alpha_max = a_bot;
        if (a_l > g_tex_gutter_alpha_max) g_tex_gutter_alpha_max = a_l;
        if (a_r > g_tex_gutter_alpha_max) g_tex_gutter_alpha_max = a_r;
      }
    }
  }
  return g_tex_init_fail ? 0 : 1;
}

static void mock_tex2d_set_alias(void *tex) {
  (void)tex;
  g_tex_set_alias_calls++;
  if (g_tex_call_log_n < 8) g_tex_call_log[g_tex_call_log_n++] = 3;
}

#ifndef __APPLE__
static void mock_vtm_add_data_tex(void *tex, void *data, int data_len, int fmt,
                                  const mock_size_t *sz) {
  (void)tex;
  (void)data;
  g_vtm_add_calls++;
  if (g_tex_call_log_n < 8) g_tex_call_log[g_tex_call_log_n++] = 2;
  g_vtm_last_len = data_len;
  g_vtm_last_fmt = fmt;
  if (sz) g_vtm_last_sz = *sz;
}
#endif

static void *mock_sbn_create_with_tex(void *tex, intptr_t cap) {
  mock_batch_t *b;
  (void)tex;
  g_sbn_create_calls++;
  g_sbn_last_cap = cap;
  if (g_sbn_create_fail || g_mock_batch_count >= MAX_MOCK_BATCHES) return NULL;
  b = &g_mock_batches[g_mock_batch_count++];
  memset(b, 0, sizeof *b);
  b->vtable = g_batch_vt;
  b->visible = 1;
  b->ref_count = 0; /* autoreleased; retain() bumps to 1 */
  return b;
}

static void *mock_game_sprite_init(void *tex) {
  mock_icon_sprite_t *sp;
  if (g_game_sprite_init_fail || g_mock_icon_sprite_count >= MAX_MOCK_SPRITES) return NULL;
  sp = &g_mock_icon_sprites[g_mock_icon_sprite_count++];
  memset(sp, 0, sizeof *sp);
  sp->vtable = g_icon_spr_vt;
  sp->tex = tex;
  sp->visible = 1;
  return sp;
}

static void *mock_game_layer_shared(void) {
  return g_game_layer_null ? NULL : (void *)g_mock_gl_shared_obj;
}

static void *mock_game_layer_get_layer(void *gl, int id) {
  (void)gl;
  g_last_layer_id = id;
  return g_layer31_null ? NULL : (void *)g_mock_layer31_obj;
}

static void mock_ref_retain(void *obj) {
  int i;
  for (i = 0; i < g_mock_batch_count; i++) {
    if (obj == &g_mock_batches[i]) {
      g_mock_batches[i].retain_calls++;
      g_mock_batches[i].ref_count++;
      return;
    }
  }
}

static void mock_ref_release(void *obj) {
  int i;
  if (obj == (void *)g_mock_tex_obj) {
    g_tex_release_calls++;
    return;
  }
  for (i = 0; i < g_mock_batch_count; i++) {
    if (obj == &g_mock_batches[i]) {
      mock_batch_t *b = &g_mock_batches[i];
      b->release_calls++;
      b->ref_count--;
      if (b->teardown_order_n < 4) b->teardown_order[b->teardown_order_n++] = 3;
      return;
    }
  }
}

static void mock_batch_set_visible(void *self, uint8_t vis) {
  mock_batch_t *b = (mock_batch_t *)self;
  b->visible = vis ? 1 : 0;
  b->visible_calls++;
}

static void mock_batch_add_child_z(void *self, void *child, int z) {
  mock_batch_t *b = (mock_batch_t *)self;
  (void)child;
  (void)z;
  b->add_child_calls++;
}

static void *mock_batch_get_parent(void *self) {
  mock_batch_t *b = (mock_batch_t *)self;
  return b->parent;
}

static void mock_batch_remove_from_parent(void *self) {
  mock_batch_t *b = (mock_batch_t *)self;
  b->remove_from_parent_calls++;
  b->parent = NULL;
  if (b->teardown_order_n < 4) b->teardown_order[b->teardown_order_n++] = 2;
}

static void mock_batch_remove_all_children(void *self) {
  mock_batch_t *b = (mock_batch_t *)self;
  b->remove_all_calls++;
  if (b->teardown_order_n < 4) b->teardown_order[b->teardown_order_n++] = 1;
}

static void mock_layer_add_child_z(void *self, void *child, int z) {
  mock_batch_t *b = (mock_batch_t *)child;
  g_layer31_add_child_calls++;
  g_layer31_last_child = child;
  g_layer31_last_z = z;
  if (b) b->parent = self;
}

static void mock_icon_set_pos(void *self, float x, float y) {
  mock_icon_sprite_t *sp = (mock_icon_sprite_t *)self;
  sp->pos_x = x;
  sp->pos_y = y;
  sp->pos_calls++;
}

static void mock_icon_set_anchor(void *self, const mock_vec2_t *v) {
  mock_icon_sprite_t *sp = (mock_icon_sprite_t *)self;
  if (v) sp->anchor = *v;
  sp->anchor_calls++;
}

static void mock_icon_set_visible(void *self, uint8_t vis) {
  mock_icon_sprite_t *sp = (mock_icon_sprite_t *)self;
  sp->visible = vis ? 1 : 0;
  sp->visible_calls++;
}

static void mock_icon_set_rect(void *self, const mock_rect_t *r) {
  mock_icon_sprite_t *sp = (mock_icon_sprite_t *)self;
  if (r) sp->rect = *r;
  sp->rect_calls++;
}

void *exvkr_sym(const char *name) {
  if (!name) return NULL;
  if (strcmp(name, "_ZN20FieldTreasureMstList6sharedEv") == 0)
    return g_missing_ft_sym ? NULL : (void *)(uintptr_t)&mock_ft_shared;
  if (strcmp(name, "_ZN7cocos2d12__Dictionary12objectForKeyEl") == 0)
    return g_missing_dict_sym ? NULL : (void *)(uintptr_t)&mock_dict_object_for_key;
  if (strcmp(name, "_ZN13SwitchMstList6sharedEv") == 0)
    return g_missing_sw_shared_sym ? NULL : (void *)(uintptr_t)&mock_sw_shared;
  if (strcmp(name, "_ZN13SwitchMstList12objectForKeyEi") == 0)
    return g_missing_sw_obj_sym ? NULL : (void *)(uintptr_t)&mock_switch_object_for_key;
#ifndef __APPLE__
  if (strcmp(name, "_ZN10MapManager6sharedEv") == 0)
    return g_missing_mm_shared_sym ? NULL : (void *)(uintptr_t)&mock_map_mgr_shared;
  if (strcmp(name, "_ZN10MapManager16checkEventSwitchEib") == 0)
    return g_missing_check_sym ? NULL : (void *)(uintptr_t)&mock_check_event_switch;
  if (strcmp(name, "_ZN7cocos2d18VolatileTextureMgr14addDataTextureEPNS_9Texture2DEPviNS1_11PixelFormatERKNS_4SizeE") == 0)
    return (!g_icon_mode_enabled || g_missing_vtm_sym) ? NULL : (void *)(uintptr_t)&mock_vtm_add_data_tex;
#else
  if (strcmp(name, "_exvkr:cri:user_switch_check_int") == 0)
    return g_missing_check_sym ? NULL : (void *)(uintptr_t)&mock_user_switch_check_int;
#endif
  if (!g_icon_mode_enabled) return NULL;
  if (strcmp(name, "_Znwm") == 0) return (void *)(uintptr_t)&mock_op_new;
  if (strcmp(name, "_ZN7cocos2d9Texture2DC1Ev") == 0) return (void *)(uintptr_t)&mock_tex2d_ctor;
  if (strcmp(name, "_ZN7cocos2d9Texture2D12initWithDataEPKvlNS0_11PixelFormatEiiRKNS_4SizeE") == 0)
    return (void *)(uintptr_t)&mock_tex2d_init_with_data;
  if (strcmp(name, "_ZN7cocos2d9Texture2D21setAliasTexParametersEv") == 0)
    return (void *)(uintptr_t)&mock_tex2d_set_alias;
  if (strcmp(name, "_ZN7cocos2d15SpriteBatchNode17createWithTextureEPNS_9Texture2DEl") == 0)
    return (void *)(uintptr_t)&mock_sbn_create_with_tex;
  if (strcmp(name, "_ZN10GameSprite4initEPN7cocos2d9Texture2DE") == 0)
    return (void *)(uintptr_t)&mock_game_sprite_init;
  if (strcmp(name, "_ZN9GameLayer6sharedEv") == 0) return (void *)(uintptr_t)&mock_game_layer_shared;
  if (strcmp(name, "_ZN9GameLayer8getLayerEi") == 0) return (void *)(uintptr_t)&mock_game_layer_get_layer;
  if (strcmp(name, "_ZN7cocos2d3Ref6retainEv") == 0) return (void *)(uintptr_t)&mock_ref_retain;
  if (strcmp(name, "_ZN7cocos2d3Ref7releaseEv") == 0) return (void *)(uintptr_t)&mock_ref_release;
  return NULL;
}

#define malloc(sz) test_malloc(sz)
#define free(p) test_free(p)
#include "jp_minimap_chest.c"
#undef malloc
#undef free

/* Test-only layout offsets no longer referenced by production code. */
#define EVT_PAGES_ARRAY_OFF 0x148u
#define MAPDATA_OBJ_ARRAY_OFF 0x40u
#define PAGE_DEFAULT_VISIBLE_OFF 0x70u
#define PAGE_SWITCHES_OFF 0x88u
#define BA_POS_OFF 0x30u

/* ---------- scene buffers ---------- */
#define VT_ARR(name, bytes) static void *name[(bytes) / sizeof(void *) + 1]

VT_ARR(g_evt_vt, 0x100);
VT_ARR(g_spr_vt, 0x700);
VT_ARR(g_map_vt, 0x80);

static uint64_t g_manager_buf[0x140 / 8];
static uint64_t g_sq_batch_a[8];
static uint64_t g_sq_batch_b[8];
static uint64_t g_map_data_buf[0x60 / 8];
static uint64_t g_map_objarr_buf[8];
static uint64_t g_event_array_buf[0x40 / 8];
static uint64_t g_event_array_inner[0x40 / 8];
static uint64_t g_pages_array_buf[0x40 / 8];
static uint64_t g_events_buf[80];
static uint64_t g_event_buf[0x160 / 8];
static uint64_t g_page_buf[0xc0 / 8];
static uint64_t g_page_switches_buf[8];
static uint64_t g_script_obj[0x40 / 8];
static unsigned char g_script_data[512];
static uint64_t g_sprite_buf[0x700 / 8];

static int g_enable_result;
static int g_suspend_result;
static int g_icon_result;
static int g_sprite_null;
static int g_get_sprite_null;

static int g_opacity;
static int g_opacity_calls;
static int g_color_calls;
static uint8_t g_color_rgb[3];
static int g_set_size_calls;
static chest_rect g_mock_hit_rect;

static void mock_get_hit_rect(void *e, void *out) {
  (void)e;
  if (out) memcpy(out, &g_mock_hit_rect, sizeof g_mock_hit_rect);
}

static void *mock_get_sprite(void *e) {
  (void)e;
  return (g_sprite_null || g_get_sprite_null) ? NULL : (void *)g_sprite_buf;
}
static void mock_set_opacity(void *sp, uint8_t v) {
  (void)sp;
  g_opacity = (int)v;
  g_opacity_calls++;
}
static void mock_set_color(void *sp, const void *c) {
  (void)sp;
  if (c) memcpy(g_color_rgb, c, sizeof g_color_rgb);
  g_color_calls++;
}
static void mock_set_size(void *sp, int a, int b) {
  (void)sp;
  (void)a;
  (void)b;
  g_set_size_calls++;
}

static void st_ptr(void *base, size_t off, void *v) {
  memcpy((char *)base + off, &v, sizeof v);
}
static void st_i32(void *base, size_t off, int v) {
  memcpy((char *)base + off, &v, sizeof v);
}
static void st_u16(void *base, size_t off, uint16_t v) {
  memcpy((char *)base + off, &v, sizeof v);
}
static void st_u8(void *base, size_t off, unsigned char v) {
  memcpy((char *)base + off, &v, sizeof v);
}

static void add_ft(int tid, int open_switch, int object_type) {
  int idx;
  if (g_ft_entry_count >= MAX_FT) return;
  idx = g_ft_entry_count++;
  memset(g_ft_objs[idx], 0, sizeof g_ft_objs[idx]);
  st_i32(g_ft_objs[idx], FT_OPEN_SWITCH_OFF, open_switch);
  st_i32(g_ft_objs[idx], FT_OBJECT_TYPE_OFF, object_type);
  g_ft_entries[idx].tid = tid;
  g_ft_entries[idx].ft = (void *)g_ft_objs[idx];
}

static void add_sw(int sw_no, uint16_t domain) {
  int idx;
  if (g_sw_entry_count >= MAX_SW) return;
  idx = g_sw_entry_count++;
  memset(g_sw_objs[idx], 0, sizeof g_sw_objs[idx]);
  st_u16(g_sw_objs[idx], SWITCH_MST_TYPE_OFF, domain);
  g_sw_entries[idx].sw = sw_no;
  g_sw_entries[idx].mst = (void *)g_sw_objs[idx];
}

static void finish_script(int size) {
  if (size < 0) size = 0;
  if (size > (int)sizeof g_script_data) size = (int)sizeof g_script_data;
  st_i32(g_script_obj, BA_SIZE_OFF, size);
  st_ptr(g_script_obj, BA_DATA_OFF, g_script_data);
}

static int script_append_cmd(int pos, int op, const unsigned char *payload, int len) {
  if (pos + 3 + len > (int)sizeof g_script_data) return pos;
  g_script_data[pos++] = (unsigned char)op;
  g_script_data[pos++] = (unsigned char)((len >> 8) & 0xff);
  g_script_data[pos++] = (unsigned char)(len & 0xff);
  if (len > 0) {
    memcpy(g_script_data + pos, payload, (size_t)len);
    pos += len;
  }
  return pos;
}

static int script_append_treasure(int pos, int op, int tid, int flag) {
  unsigned char payload[5];
  uint32_t v = (uint32_t)tid;
  payload[0] = (unsigned char)(v >> 24);
  payload[1] = (unsigned char)(v >> 16);
  payload[2] = (unsigned char)(v >> 8);
  payload[3] = (unsigned char)v;
  payload[4] = (unsigned char)flag;
  return script_append_cmd(pos, op, payload, 5);
}

static void reset_scene_mode(int icon_mode) {
#ifndef __APPLE__
  if (g_chest_tex_buf) {
    free(g_chest_tex_buf);
    g_chest_tex_buf = NULL;
  }
#endif
  memset(g_evt_vt, 0, sizeof g_evt_vt);
  memset(g_spr_vt, 0, sizeof g_spr_vt);
  memset(g_map_vt, 0, sizeof g_map_vt);
  memset(g_batch_vt, 0, sizeof g_batch_vt);
  memset(g_layer_vt, 0, sizeof g_layer_vt);
  memset(g_icon_spr_vt, 0, sizeof g_icon_spr_vt);
  memset(g_ft_entries, 0, sizeof g_ft_entries);
  memset(g_sw_entries, 0, sizeof g_sw_entries);
  memset(g_ft_objs, 0, sizeof g_ft_objs);
  memset(g_sw_objs, 0, sizeof g_sw_objs);
  memset(g_manager_buf, 0, sizeof g_manager_buf);
  memset(g_map_data_buf, 0, sizeof g_map_data_buf);
  memset(g_map_objarr_buf, 0, sizeof g_map_objarr_buf);
  memset(g_event_array_buf, 0, sizeof g_event_array_buf);
  memset(g_event_array_inner, 0, sizeof g_event_array_inner);
  memset(g_pages_array_buf, 0, sizeof g_pages_array_buf);
  memset(g_events_buf, 0, sizeof g_events_buf);
  memset(g_event_buf, 0, sizeof g_event_buf);
  memset(g_page_buf, 0, sizeof g_page_buf);
  memset(g_page_switches_buf, 0, sizeof g_page_switches_buf);
  memset(g_script_obj, 0, sizeof g_script_obj);
  memset(g_script_data, 0, sizeof g_script_data);
  memset(g_sprite_buf, 0, sizeof g_sprite_buf);
  memset(g_mock_batches, 0, sizeof g_mock_batches);
  memset(g_mock_icon_sprites, 0, sizeof g_mock_icon_sprites);
  g_ft_entry_count = 0;
  g_sw_entry_count = 0;
  g_mock_batch_count = 0;
  g_mock_icon_sprite_count = 0;

  g_malloc_calls = 0;
  g_free_calls = 0;
  g_malloc_fail = 0;
  g_last_malloc_ptr = NULL;
  g_last_free_ptr = NULL;

  g_call_orig_calls = 0;
  g_call_orig_fn = NULL;
  g_sret1_calls = 0;
  g_kill_file_exists = 0;
  g_file_exists_calls = 0;
  g_dir_null = 0;
  strcpy(g_dir, "/tmp/test_exvius/");
  g_ft_shared_null = 0;
  g_sw_shared_null = 0;
  g_sw_obj_null = 0;
  g_mm_null = 0;
  g_missing_check_sym = 0;
  g_missing_ft_sym = 0;
  g_missing_dict_sym = 0;
  g_missing_sw_shared_sym = 0;
  g_missing_sw_obj_sym = 0;
  g_missing_mm_shared_sym = 0;

  g_icon_mode_enabled = icon_mode;
  g_tex_init_fail = 0;
  g_op_new_fail = 0;
  g_sbn_create_fail = 0;
  g_game_sprite_init_fail = 0;
  g_game_layer_null = 0;
  g_layer31_null = 0;
  g_missing_vtm_sym = 0;
  g_tex_call_log_n = 0;
  memset(g_tex_call_log, 0, sizeof g_tex_call_log);
  g_op_new_calls = 0;
  g_op_new_last_size = 0;
  g_tex_ctor_calls = 0;
  g_tex_init_calls = 0;
  g_tex_init_w = 0;
  g_tex_init_h = 0;
  g_tex_init_fmt = 0;
  g_tex_init_len = 0;
  memset(&g_tex_init_sz, 0, sizeof g_tex_init_sz);
  memset(g_tex_sample_px, 0, sizeof g_tex_sample_px);
  g_tex_gutter_alpha_max = 255;
  g_tex_set_alias_calls = 0;
  g_vtm_add_calls = 0;
  g_vtm_last_len = 0;
  g_vtm_last_fmt = 0;
  memset(&g_vtm_last_sz, 0, sizeof g_vtm_last_sz);
  g_layer31_add_child_calls = 0;
  g_layer31_last_child = NULL;
  g_layer31_last_z = -1;
  g_last_layer_id = -1;
  g_tex_release_calls = 0;
  g_sbn_create_calls = 0;
  g_sbn_last_cap = 0;

  g_check_result = 1;
  g_deny_sw = -1;
  g_check_calls = 0;
  g_check_last_x0_null = 0;
  g_check_last_sw = -1;
  g_check_last_flag = -1;
  g_check_last_mm = NULL;

  g_enable_result = 1;
  g_suspend_result = 0;
  g_icon_result = 1;
  g_sprite_null = 0;
  g_get_sprite_null = 0;
  g_opacity = 77;
  g_opacity_calls = 0;
  g_color_calls = 0;
  memset(g_color_rgb, 0, sizeof g_color_rgb);
  g_set_size_calls = 0;

  /* Default hit rect: 1 tile at (580, 290), size 58x58 -> scaled 80+4=84, 40+4=44 */
  g_mock_hit_rect.x = 580.0f;
  g_mock_hit_rect.y = 290.0f;
  g_mock_hit_rect.w = 58.0f;
  g_mock_hit_rect.h = 58.0f;

  /* event vtable: getHitCheckRect (+0x30), getMiniMapSprite (+0xe8) */
  g_evt_vt[EVT_VTABLE_GET_HIT_RECT / sizeof(void *)] = (void *)(uintptr_t)&mock_get_hit_rect;
  g_evt_vt[EVT_VTABLE_GET_SPRITE / sizeof(void *)] = (void *)(uintptr_t)&mock_get_sprite;

  /* vanilla sprite vtable: setOpacity (+0x490), setColor (+0x4c0), poison setSize (+0x6d8) */
  g_spr_vt[SPRITE_VTABLE_SET_OPACITY / sizeof(void *)] = (void *)(uintptr_t)&mock_set_opacity;
  g_spr_vt[SPRITE_VTABLE_SET_COLOR / sizeof(void *)] = (void *)(uintptr_t)&mock_set_color;
  g_spr_vt[0x6d8 / sizeof(void *)] = (void *)(uintptr_t)&mock_set_size;

  /* batch / layer / icon sprite vtables */
  g_batch_vt[NODE_VTABLE_SET_VISIBLE / sizeof(void *)] = (void *)(uintptr_t)&mock_batch_set_visible;
  g_batch_vt[NODE_VTABLE_ADD_CHILD_Z / sizeof(void *)] = (void *)(uintptr_t)&mock_batch_add_child_z;
  g_batch_vt[NODE_VTABLE_GET_PARENT / sizeof(void *)] = (void *)(uintptr_t)&mock_batch_get_parent;
  g_batch_vt[NODE_VTABLE_REMOVE_FROM_PARENT / sizeof(void *)] =
      (void *)(uintptr_t)&mock_batch_remove_from_parent;
  g_batch_vt[NODE_VTABLE_REMOVE_ALL_CHILDREN / sizeof(void *)] =
      (void *)(uintptr_t)&mock_batch_remove_all_children;

  g_layer_vt[NODE_VTABLE_ADD_CHILD_Z / sizeof(void *)] = (void *)(uintptr_t)&mock_layer_add_child_z;
  st_ptr(g_mock_layer31_obj, 0, g_layer_vt);

  g_icon_spr_vt[SPRITE_VTABLE_SET_POS / sizeof(void *)] = (void *)(uintptr_t)&mock_icon_set_pos;
  g_icon_spr_vt[SPRITE_VTABLE_SET_ANCHOR / sizeof(void *)] =
      (void *)(uintptr_t)&mock_icon_set_anchor;
  g_icon_spr_vt[NODE_VTABLE_SET_VISIBLE / sizeof(void *)] =
      (void *)(uintptr_t)&mock_icon_set_visible;
  g_icon_spr_vt[SPRITE_VTABLE_SET_TEX_RECT / sizeof(void *)] =
      (void *)(uintptr_t)&mock_icon_set_rect;

  /* MiniMapManager */
  st_ptr(g_manager_buf, MGR_BATCH_NODE_OFF, g_spr_vt);
  st_ptr(g_manager_buf, MGR_ICON_SOURCE_OFF, g_sq_batch_a);
  st_i32(g_manager_buf, MGR_MODE_OFF, 1);

  /* MapData +0x40 object list, +0x48 event list (__Array) */
  st_ptr(g_map_data_buf, MAPDATA_OBJ_ARRAY_OFF, g_map_objarr_buf);
  st_ptr(g_map_data_buf, MAPDATA_EVENT_ARRAY_OFF, g_event_array_buf);
  st_ptr(g_event_array_buf, ARRAY_IMPL_OFF, g_event_array_inner);
  st_i32(g_event_array_inner, ARRAY_IMPL_COUNT_OFF, 1);
  st_ptr(g_event_array_inner, ARRAY_IMPL_DATA_OFF, g_events_buf);

  /* MapEventData */
  st_ptr(g_event_buf, 0, g_evt_vt);
  st_i32(g_event_buf, EVT_EVENT_TYPE_OFF, 2);
  st_u8(g_event_buf, EVT_FLAG_ENABLE_OFF, 1);
  st_u8(g_event_buf, EVT_FLAG_SUSPEND_OFF, 0);
  st_u8(g_event_buf, EVT_FLAG_ICON_OFF, 1);
  st_ptr(g_event_buf, EVT_CUR_PAGE_OFF, g_page_buf);
  st_ptr(g_event_buf, EVT_PAGES_ARRAY_OFF, g_pages_array_buf);

  /* MapEventPage */
  st_ptr(g_page_buf, 0, g_spr_vt);
  st_u8(g_page_buf, PAGE_DEFAULT_VISIBLE_OFF, 1);
  st_ptr(g_page_buf, PAGE_SCRIPT_OFF, g_script_obj);
  st_ptr(g_page_buf, PAGE_SWITCHES_OFF, g_page_switches_buf);

  /* ByteArray: vtable, data, cursor, size */
  st_ptr(g_script_obj, 0, g_spr_vt);
  st_i32(g_script_obj, BA_POS_OFF, 0);
  script_append_treasure(0, 0x4d, 4001, 1);
  finish_script(8);

  /* Sprite */
  st_ptr(g_sprite_buf, 0, g_spr_vt);
  g_events_buf[0] = (uint64_t)(uintptr_t)g_event_buf;

  /* default chest: tid 4001 -> open switch 400 -> domain 400; unopened */
  add_ft(4001, 400, 0);
  add_sw(400, 400);

  /* reset library state */
  g_ft_list_shared = NULL;
  g_dict_object_for_key = NULL;
  g_switch_list_shared = NULL;
  g_switch_object_for_key = NULL;
#ifndef __APPLE__
  g_map_mgr_shared = NULL;
  g_vtm_add_data_tex = NULL;
#endif
  g_check_switch = NULL;
  g_op_new = NULL;
  g_tex2d_ctor = NULL;
  g_tex2d_init_with_data = NULL;
  g_tex2d_set_alias = NULL;
  g_sbn_create_with_tex = NULL;
  g_game_sprite_init = NULL;
  g_game_layer_shared = NULL;
  g_game_layer_get_layer = NULL;
  g_ref_retain = NULL;
  g_ref_release = NULL;

  g_chest_tex = NULL;
  g_tex_failed = 0;
  g_chest_batch = NULL;
  g_last_square_batch = NULL;
  memset(g_icon_slots, 0, sizeof g_icon_slots);
  g_frame_seq = 1;

  g_disabled_cached = -1;
  chest_cache_invalidate();
}

static void reset_scene(void) { reset_scene_mode(0); }
static void reset_scene_icon(void) { reset_scene_mode(1); }

static exvkr_ctx make_ctx_args(void *manager, void *map_data, int i0, int i1, int i2, int i3,
                               int i4, int i5) {
  exvkr_ctx c;
  memset(&c, 0, sizeof c);
  c.x[0] = (uintptr_t)manager;
  c.x[1] = (uintptr_t)map_data;
  c.x[2] = (uint64_t)(uint32_t)i0;
  c.x[3] = (uint64_t)(uint32_t)i1;
  c.x[4] = (uint64_t)(uint32_t)i2;
  c.x[5] = (uint64_t)(uint32_t)i3;
  c.x[6] = (uint64_t)(uint32_t)i4;
  c.x[7] = (uint64_t)(uint32_t)i5;
  return c;
}

static exvkr_ctx make_ctx(void *manager, void *map_data) {
  return make_ctx_args(manager, map_data, 0, 0, 0, 0, 0, 0);
}

static int run_draw_args(void *manager, void *map_data, int i0, int i1, int i2, int i3, int i4,
                         int i5) {
  exvkr_ctx c = make_ctx_args(manager, map_data, i0, i1, i2, i3, i4, i5);
  int r = exvkr_h_minimap_draw_event(&c);
  /* The handler must survive exvkr_call_orig's x0..x7 clobber. */
  if (c.x[0] != 0xdeadbeefu || c.x[1] != 0xcafebabeu) return 0;
  return r;
}

static int run_draw_full(void *manager, void *map_data) {
  return run_draw_args(manager, map_data, 0, 0, 0, 0, 0, 0);
}

static int run_draw(void *map_data) { return run_draw_full(g_manager_buf, map_data); }

static int count_used_slots(void) {
  int i;
  int n = 0;
  for (i = 0; i < CHEST_CACHE_SLOTS; i++) n += g_cache[i].used ? 1 : 0;
  return n;
}

static void set_single_tid_script(int tid) {
  int pos = 0;
  memset(g_script_data, 0, sizeof g_script_data);
  pos = script_append_treasure(pos, 0x4d, tid, 1);
  st_i32(g_script_obj, BA_POS_OFF, 0);
  finish_script(pos);
}

/* ---------- Mode 1 + Mode 2 & Icon Batch Tests (010/REPORT.md §6.1) ---------- */
static void test_icon_mode1_mode2_variants(void) {
  static const struct {
    uint16_t domain;
    int tid;
    float expect_rx;
    uint8_t rim_r, rim_g, rim_b;
  } cases[] = {
      {400, 4001, 0.0f, 244, 248, 255},
      {401, 4002, 0.0f, 244, 248, 255},
      {500, 4003, 24.0f, 128, 255, 214},
      {501, 4004, 24.0f, 128, 255, 214},
      {410, 4005, 48.0f, 142, 226, 255},
      {411, 4006, 48.0f, 142, 226, 255},
  };
  int m, i;
  for (m = 1; m <= 2; m++) {
    for (i = 0; i < (int)(sizeof cases / sizeof cases[0]); i++) {
      reset_scene_icon();
      st_i32(g_manager_buf, MGR_MODE_OFF, m);
      g_ft_entry_count = 0;
      g_sw_entry_count = 0;
      set_single_tid_script(cases[i].tid);
      add_ft(cases[i].tid, 100 + i, 0);
      add_sw(100 + i, cases[i].domain);
      /* Mode 1: i0=58, i1=58, i2=-20, i3=-20, i4=2, i5=4
       * cx = ((580-58)*8/58 + (-20) - 2) + 4 = 72 - 22 + 4 = 54
       * cy = ((290-58)*8/58 + (-20) - 4) + 4 = 32 - 24 + 4 = 12
       * Mode 2: i0=0, i1=0, i2=-30, i3=50, i4=0, i5=0
       * cx = (80 - 30) + 4 = 54, cy = (40 + 50) + 4 = 94 */
      {
        int r = (m == 1) ? run_draw_args(g_manager_buf, g_map_data_buf, 58, 58, -20, -20, 2, 4)
                         : run_draw_args(g_manager_buf, g_map_data_buf, 0, 0, -30, 50, 0, 0);
        int expect_cx = 54;
        int expect_cy = (m == 1) ? 12 : 94;
        check(r == 1, "icon-mode: returns 1");
        check(g_sret1_calls == 1, "icon-mode: getHitCheckRect called via exvkr_call_sret1");
        check(g_tex_init_calls == 1 && g_tex_init_w == 128 && g_tex_init_h == 32 &&
                  g_tex_init_fmt == 2 && g_tex_init_len == 16384 &&
                  g_tex_init_sz.w == 128.0f && g_tex_init_sz.h == 32.0f,
              "icon-mode: POT 128x32 RGBA8888 Texture2D initialized");
        check(g_op_new_last_size == 0x100u && g_tex_ctor_calls == 1,
              "icon-mode: Texture2D allocated 0x100 and constructed");
        check(g_tex_gutter_alpha_max == 0, "icon-mode: 1px transparent gutter preserved");
        check(g_tex_sample_px[(int)(cases[i].expect_rx / 24.0f)][0] == cases[i].rim_r &&
                  g_tex_sample_px[(int)(cases[i].expect_rx / 24.0f)][1] == cases[i].rim_g &&
                  g_tex_sample_px[(int)(cases[i].expect_rx / 24.0f)][2] == cases[i].rim_b &&
                  g_tex_sample_px[(int)(cases[i].expect_rx / 24.0f)][3] == 255,
              "icon-mode: decoded variant rim RGBA matches spec");
        check(g_last_layer_id == 31 && g_layer31_add_child_calls == 1 && g_layer31_last_z == 2,
              "icon-mode: attached to GameLayer 31 at z=2");
        check(g_mock_batch_count == 1 && g_mock_batches[0].retain_calls == 1 &&
                  g_mock_batches[0].visible == 1,
              "icon-mode: batch retained and visible");
        check(g_mock_icon_sprite_count == 1, "icon-mode: 1 icon sprite created");
        check(g_mock_icon_sprites[0].anchor_calls == 1 &&
                  g_mock_icon_sprites[0].anchor.x == 0.5f &&
                  g_mock_icon_sprites[0].anchor.y == 0.5f,
              "icon-mode: setAnchorPoint(0.5,0.5) via x1 pointer");
        check(g_mock_icon_sprites[0].rect_calls == 1 &&
                  g_mock_icon_sprites[0].rect.x == cases[i].expect_rx &&
                  g_mock_icon_sprites[0].rect.y == 0.0f &&
                  g_mock_icon_sprites[0].rect.w == 24.0f &&
                  g_mock_icon_sprites[0].rect.h == 24.0f,
              "icon-mode: setTextureRect(variant*24,0,24,24) via x1 pointer");
        check(g_mock_icon_sprites[0].pos_calls == 1 &&
                  g_mock_icon_sprites[0].pos_x == (float)expect_cx &&
                  g_mock_icon_sprites[0].pos_y == (float)expect_cy,
              "icon-mode: setPosition(cx,cy) matches Mode 1/2 formula");
        check(g_mock_icon_sprites[0].visible == 1, "icon-mode: sprite visible");
        check(g_opacity == 77 && g_opacity_calls == 0 && g_color_calls == 0,
              "icon-mode: vanilla sprite untouched when icon rendered");
#ifndef __APPLE__
        /* Android: initWithData (1) -> VolatileTextureMgr::addDataTexture (2) -> setAlias (3) */
        check(g_tex_call_log_n == 3 && g_tex_call_log[0] == 1 && g_tex_call_log[1] == 2 &&
                  g_tex_call_log[2] == 3,
              "icon-mode: Android call order initWithData -> addDataTexture -> setAlias");
        check(g_vtm_add_calls == 1 && g_vtm_last_len == 16384 && g_vtm_last_fmt == 2 &&
                  g_vtm_last_sz.w == 128.0f && g_vtm_last_sz.h == 32.0f,
              "icon-mode: Android VolatileTextureMgr registered");
        check(g_free_calls == 0, "icon-mode: Android retains data buffer for VolatileTextureMgr");
#else
        /* iOS: initWithData (1) -> setAlias (3), no addDataTexture, immediate free(buf) */
        check(g_tex_call_log_n == 2 && g_tex_call_log[0] == 1 && g_tex_call_log[1] == 3,
              "icon-mode: iOS call order initWithData -> setAlias (no VolatileTextureMgr)");
        check(g_free_calls == 1 && g_last_free_ptr == g_last_malloc_ptr,
              "icon-mode: iOS frees temporary 16KB RGBA buffer immediately (0 B persistent RAM)");
#endif
      }
    }
  }
}

static void test_mode0_set_invisible_and_recovery(void) {
  exvkr_ctx c;
  reset_scene_icon();
  check(run_draw(g_map_data_buf) == 1 && g_mock_batch_count == 1 &&
            g_mock_batches[0].visible == 1,
        "vis: Mode 1 creates and shows batch");

  /* setInVisible hook hides batch and returns 0 (attach). */
  c = make_ctx(g_manager_buf, g_map_data_buf);
  check(exvkr_h_minimap_set_invisible(&c) == 0, "vis: setInVisible returns 0 (attach)");
  check(g_mock_batches[0].visible == 0, "vis: setInVisible sets batch visible=0");

  /* Next Mode 2 drawMiniMapEvent must explicitly recover visible=1. */
  st_i32(g_manager_buf, MGR_MODE_OFF, 2);
  check(run_draw(g_map_data_buf) == 1 && g_mock_batches[0].visible == 1,
        "vis: Mode 2 recovers batch visible=1 after setInVisible");

  /* Mode 0 hides batch. */
  st_i32(g_manager_buf, MGR_MODE_OFF, 0);
  check(run_draw(g_map_data_buf) == 1 && g_mock_batches[0].visible == 0,
        "vis: Mode 0 hides batch");

  /* Mode 1 recovers visible=1. */
  st_i32(g_manager_buf, MGR_MODE_OFF, 1);
  check(run_draw(g_map_data_buf) == 1 && g_mock_batches[0].visible == 1,
        "vis: Mode 1 recovers batch visible=1 after Mode 0");

  /* setInVisible when g_chest_batch == NULL is safe no-op. */
  reset_scene_icon();
  c = make_ctx(g_manager_buf, g_map_data_buf);
  check(exvkr_h_minimap_set_invisible(&c) == 0, "vis: setInVisible safe when batch NULL");
}

static void test_icon_dynamic_updates_and_disappear(void) {
  static uint64_t page2[0xc0 / 8];
  static uint64_t script2[0x40 / 8];
  static unsigned char data2[16];
  int pos;

  reset_scene_icon();
  add_ft(4002, 500, 0);
  add_sw(500, 500); /* variant 1 (Rect x=24) */
  check(run_draw(g_map_data_buf) == 1 && g_mock_icon_sprite_count == 1 &&
            g_mock_icon_sprites[0].visible == 1 && g_mock_icon_sprites[0].rect.x == 0.0f,
        "dyn: frame 1 shows variant 0");

  /* Page switches to variant 1 -> reuses same sprite slot and updates setTextureRect! */
  memset(page2, 0, sizeof page2);
  memset(script2, 0, sizeof script2);
  memset(data2, 0, sizeof data2);
  pos = 0;
  data2[pos++] = 0x4d;
  data2[pos++] = 0x00;
  data2[pos++] = 0x05;
  data2[pos++] = 0x00;
  data2[pos++] = 0x00;
  data2[pos++] = 0x0f;
  data2[pos++] = 0xa2; /* 4002 */
  data2[pos++] = 0x01;
  st_ptr(script2, 0, g_spr_vt);
  st_ptr(script2, BA_DATA_OFF, data2);
  st_i32(script2, BA_SIZE_OFF, pos);
  st_ptr(page2, 0, g_spr_vt);
  st_ptr(page2, PAGE_SCRIPT_OFF, script2);
  st_ptr(g_event_buf, EVT_CUR_PAGE_OFF, page2);

  check(run_draw(g_map_data_buf) == 1 && g_mock_icon_sprite_count == 1 &&
            g_mock_icon_sprites[0].rect_calls == 2 && g_mock_icon_sprites[0].rect.x == 24.0f &&
            g_mock_icon_sprites[0].visible == 1,
        "dyn: curPage variant change updates setTextureRect in-place");

  /* Chest opened -> icon hidden in 1 frame. */
  g_check_result = 0;
  check(run_draw(g_map_data_buf) == 1 && g_mock_icon_sprites[0].visible == 0,
        "dyn: opened chest hides icon in 1 frame");

  /* Restore unopened, then eventEnable=0 -> hidden in 1 frame. */
  g_check_result = 1;
  check(run_draw(g_map_data_buf) == 1 && g_mock_icon_sprites[0].visible == 1,
        "dyn: reopened restores icon");
  st_u8(g_event_buf, EVT_FLAG_ENABLE_OFF, 0);
  check(run_draw(g_map_data_buf) == 1 && g_mock_icon_sprites[0].visible == 0,
        "dyn: eventEnable=0 hides icon in 1 frame");

  /* Restore enable, then eventSuspend=1 -> hidden in 1 frame. */
  st_u8(g_event_buf, EVT_FLAG_ENABLE_OFF, 1);
  check(run_draw(g_map_data_buf) == 1 && g_mock_icon_sprites[0].visible == 1,
        "dyn: re-enabled restores icon");
  st_u8(g_event_buf, EVT_FLAG_SUSPEND_OFF, 1);
  check(run_draw(g_map_data_buf) == 1 && g_mock_icon_sprites[0].visible == 0,
        "dyn: eventSuspend=1 hides icon in 1 frame");
}

static void test_clear_teardown_parent_null_and_sq_swap(void) {
  exvkr_ctx c;
  reset_scene_icon();
  check(run_draw(g_map_data_buf) == 1 && g_mock_batch_count == 1, "tear: initial batch created");

  /* clear hook: removeAllChildren (1) -> removeFromParent (2) -> Ref::release (3), 1x each. */
  c = make_ctx(g_manager_buf, g_map_data_buf);
  check(exvkr_h_minimap_clear(&c) == 0, "tear: clear returns 0");
  check(g_mock_batches[0].remove_all_calls == 1 &&
            g_mock_batches[0].remove_from_parent_calls == 1 &&
            g_mock_batches[0].release_calls == 1 && g_mock_batches[0].ref_count == 0,
        "tear: removeAllChildren/removeFromParent/release each called once (no double free)");
  check(g_mock_batches[0].teardown_order_n == 3 &&
            g_mock_batches[0].teardown_order[0] == 1 &&
            g_mock_batches[0].teardown_order[1] == 2 &&
            g_mock_batches[0].teardown_order[2] == 3,
        "tear: exact order removeAllChildren -> removeFromParent -> Ref::release");

  /* Second clear must NOT double-release. */
  check(exvkr_h_minimap_clear(&c) == 0 && g_mock_batches[0].release_calls == 1,
        "tear: repeated clear does not double release");

  /* Re-entry recreates batch while reusing persistent Texture2D! */
  check(run_draw(g_map_data_buf) == 1 && g_mock_batch_count == 2 && g_tex_init_calls == 1,
        "tear: re-entry recreates batch and reuses persistent Texture2D");

  /* External detach (getParent() == NULL) triggers safe teardown + reattach. */
  g_mock_batches[1].parent = NULL;
  check(run_draw(g_map_data_buf) == 1 && g_mock_batch_count == 3 &&
            g_mock_batches[1].release_calls == 1 && g_mock_batches[2].parent != NULL,
        "tear: external getParent==NULL triggers teardown and reattach");

  /* [self+0x50] sq_batch pointer swap triggers teardown + reattach (preserves orderOfArrival). */
  st_ptr(g_manager_buf, MGR_ICON_SOURCE_OFF, g_sq_batch_b);
  check(run_draw(g_map_data_buf) == 1 && g_mock_batch_count == 4 &&
            g_mock_batches[2].release_calls == 1 && g_mock_batches[3].parent != NULL,
        "tear: [self+0x50] pointer change triggers teardown and reattach");
}

static void test_icon_fallbacks_and_64slot_saturation(void) {
  /* 1. Texture2D::initWithData failure -> release tex, free buf, g_tex_failed=1, 3-color fallback */
  reset_scene_icon();
  g_tex_init_fail = 1;
  check(run_draw(g_map_data_buf) == 1 && g_tex_release_calls == 1 && g_free_calls == 1 &&
            g_last_free_ptr == g_last_malloc_ptr && g_tex_failed == 1,
        "fallback: initWithData failure releases tex, frees buf, sets g_tex_failed");
  check(g_opacity == 255 && g_color_calls == 1 && g_color_rgb[0] == 0 && g_color_rgb[1] == 255 &&
            g_color_rgb[2] == 175,
        "fallback: Mode 1 falls back to 3-color minimap_square tint");
  /* Also works in Mode 2 fallback! */
  st_i32(g_manager_buf, MGR_MODE_OFF, 2);
  g_opacity = 77;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255 && g_tex_init_calls == 1,
        "fallback: Mode 2 also uses 3-color fallback and does not retry failed texture");

  /* 2. 64 icon slots saturation -> first 64 use icons, 65th falls back to 3-color square tint */
  reset_scene_icon();
  {
    static uint64_t evts[65][0x160 / 8];
    int i;
    g_ft_entry_count = 0;
    g_sw_entry_count = 0;
    add_ft(4001, 400, 0);
    add_sw(400, 400);
    for (i = 0; i < 65; i++) {
      memset(evts[i], 0, sizeof evts[i]);
      st_ptr(evts[i], 0, g_evt_vt);
      st_i32(evts[i], EVT_EVENT_TYPE_OFF, 2);
      st_u8(evts[i], EVT_FLAG_ENABLE_OFF, 1);
      st_u8(evts[i], EVT_FLAG_SUSPEND_OFF, 0);
      st_u8(evts[i], EVT_FLAG_ICON_OFF, 1);
      st_ptr(evts[i], EVT_CUR_PAGE_OFF, g_page_buf);
      g_events_buf[i] = (uint64_t)(uintptr_t)evts[i];
    }
    st_i32(g_event_array_inner, ARRAY_IMPL_COUNT_OFF, 65);
    check(run_draw(g_map_data_buf) == 1, "sat64: 65-chest draw succeeds");
    check(g_mock_icon_sprite_count == 64, "sat64: first 64 chests occupy icon slots");
    check(g_opacity == 255 && g_color_calls == 1,
          "sat64: 65th chest falls back cleanly to 3-color minimap_square tint");
  }
}

static void test_killswitch_icon_cache_boundary(void) {
  exvkr_ctx c;
  reset_scene_icon();
  check(run_draw(g_map_data_buf) == 1 && g_mock_batch_count == 1 &&
            g_mock_batches[0].visible == 1 && g_file_exists_calls == 1,
        "kill-icon: initial draw enables icon batch");

  /* Activate killswitch on new map after clear */
  c = make_ctx(g_manager_buf, g_map_data_buf);
  exvkr_h_minimap_clear(&c);
  g_kill_file_exists = 1;
  g_file_exists_calls = 0;
  check(run_draw(g_map_data_buf) == 1 && g_file_exists_calls == 1 && g_mock_batch_count == 1,
        "kill-icon: killswitch active prevents batch creation and checks file once");
  /* Removing file WITHOUT clear does NOT recheck file (cached in g_disabled_cached) */
  g_kill_file_exists = 0;
  check(run_draw(g_map_data_buf) == 1 && g_file_exists_calls == 1 && g_mock_batch_count == 1,
        "kill-icon: same map without clear does not recheck killswitch file");
  /* clear() resets g_disabled_cached=-1 -> next draw rechecks and shows icons */
  exvkr_h_minimap_clear(&c);
  check(run_draw(g_map_data_buf) == 1 && g_file_exists_calls == 2 && g_mock_batch_count == 2 &&
            g_mock_batches[1].visible == 1,
        "kill-icon: clear() resets cache and restores icon batch visible=1");
}

/* ---------- Existing Fallback/Cache/Scanner Regression Tests ---------- */
static void test_color_domains(void) {
  static const struct {
    uint16_t domain;
    int tid;
    uint8_t r, g, b;
  } cases[] = {
      {400, 4001, 0, 255, 175},
      {401, 4002, 0, 255, 175},
      {410, 4003, 0, 220, 255},
      {411, 4004, 0, 220, 255},
      {500, 4005, 255, 105, 180},
      {501, 4006, 255, 105, 180},
  };
  int i;
  for (i = 0; i < (int)(sizeof cases / sizeof cases[0]); i++) {
    reset_scene();
    g_ft_entry_count = 0;
    g_sw_entry_count = 0;
    set_single_tid_script(cases[i].tid);
    {
      int pos = 0;
      memset(g_script_data, 0, sizeof g_script_data);
      pos = script_append_treasure(pos, (i & 1) ? 0x4d : 0x48, cases[i].tid, 1);
      finish_script(pos);
    }
    add_ft(cases[i].tid, 100 + i, 0);
    add_sw(100 + i, cases[i].domain);
    {
      int r = run_draw(g_map_data_buf);
      check(r == 1, "domain: should return 1");
      check(g_opacity == 255, "domain: displayed opacity 255");
      check(g_color_calls == 1 && g_color_rgb[0] == cases[i].r && g_color_rgb[1] == cases[i].g &&
                g_color_rgb[2] == cases[i].b,
            "domain: RGB color matches whitelist");
      check(g_set_size_calls == 0, "domain: setSize never called");
      check(g_call_orig_calls == 1, "domain: call_orig invoked once");
      check(g_call_orig_fn == (void *)(uintptr_t)(0x1000u + EXVKR_ORIG_minimap_draw_event),
            "domain: call_orig fn correct");
      check(g_check_calls == 1 && g_check_last_sw == 100 + i && g_check_last_flag == 0,
            "domain: switch check called each frame with false flag");
#ifndef __APPLE__
      check(g_check_last_mm == (void *)g_map_mgr_obj, "domain: android check uses MapManager::shared");
#else
      check(g_check_last_x0_null, "domain: ios check passes NULL x0");
#endif
    }
  }
}

static void test_opened_and_realtime(void) {
  reset_scene();
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255, "realtime: initially visible");
  check(g_color_calls == 1, "realtime: colored when visible");
  g_opacity = 77;
  g_check_result = 0;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 0, "realtime: opened hidden on next frame");
  check(g_check_calls == 2, "realtime: switch checked every frame (not cached)");
  check(g_color_calls == 1, "realtime: hidden does not recolor");
  g_opacity = 77;
  g_check_result = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255, "realtime: unopened restores display");
  check(g_color_calls == 2, "realtime: visible recolors after restore");

  st_u8(g_page_buf, PAGE_DEFAULT_VISIBLE_OFF, 0);
  g_opacity = 0;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255,
        "defaultVisible=0 hidden chest still shown");
}

static void test_ghost_and_whitelist(void) {
  reset_scene();
  set_single_tid_script(1101005);
  g_ft_entry_count = 0;
  g_sw_entry_count = 0;
  add_ft(4001, 400, 0);
  add_sw(400, 400);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0 &&
            g_color_calls == 0,
        "ghost: unknown tid leaves vanilla sprite untouched");
  check(g_check_calls == 0, "ghost: no switch check after MST miss");

  reset_scene();
  g_ft_entry_count = 0;
  g_sw_entry_count = 0;
  add_ft(4001, 400, 1);
  add_sw(400, 400);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0 &&
            g_color_calls == 0,
        "whitelist: objectType 1 leaves vanilla sprite untouched");
  check(g_check_calls == 0, "whitelist: objectType 1 does not call switch check");

  {
    static const uint16_t bad[] = {0, 420, 510, 65535, 399, 402, 409, 412, 499, 502};
    int i;
    for (i = 0; i < (int)(sizeof bad / sizeof bad[0]); i++) {
      reset_scene();
      g_ft_entry_count = 0;
      g_sw_entry_count = 0;
      add_ft(4001, 400, 0);
      add_sw(400, bad[i]);
      check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0 &&
                g_color_calls == 0,
            "whitelist: outside domain leaves vanilla sprite untouched");
    }
  }
  reset_scene();
  g_sw_obj_null = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0 &&
            g_color_calls == 0,
        "whitelist: sw_mst NULL leaves vanilla sprite untouched");
  reset_scene();
  g_sw_shared_null = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0,
        "whitelist: switch list NULL leaves vanilla sprite untouched");
  reset_scene();
  g_ft_shared_null = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0,
        "whitelist: ft list NULL leaves vanilla sprite untouched");
  reset_scene();
  g_missing_ft_sym = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0,
        "missing ft sym leaves vanilla sprite untouched");
  reset_scene();
  g_missing_dict_sym = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0,
        "missing dict sym leaves vanilla sprite untouched");
  reset_scene();
  g_missing_sw_shared_sym = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0,
        "missing switch shared sym leaves vanilla sprite untouched");
  reset_scene();
  g_missing_sw_obj_sym = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0,
        "missing switch obj sym leaves vanilla sprite untouched");
}

static void test_switch_fail_safe_kill_mode(void) {
  reset_scene();
  g_mm_null = 1;
#ifndef __APPLE__
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0 &&
            g_color_calls == 0,
        "fail-closed: MapManager::shared NULL leaves vanilla sprite untouched");
  check(g_check_calls == 0, "fail-closed: check not called when mm NULL");
#else
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255,
        "fail-closed: ios ignores MapManager::shared null flag");
#endif
  reset_scene();
  g_missing_check_sym = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0 &&
            g_color_calls == 0,
        "fail-closed: missing switch check leaves vanilla sprite untouched");
#ifndef __APPLE__
  reset_scene();
  g_missing_mm_shared_sym = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0 &&
            g_color_calls == 0,
        "fail-closed: missing MapManager::shared symbol leaves vanilla sprite untouched");
#endif

  reset_scene();
  g_kill_file_exists = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_color_calls == 0,
        "killswitch: skips postprocess");
  check(g_call_orig_calls == 1, "killswitch: original still called");
  reset_scene();
  strcpy(g_dir, "/tmp/test_exvius");
  g_kill_file_exists = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77, "killswitch: dir without slash works");
  reset_scene();
  g_dir_null = 1;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255, "killswitch: NULL dir stays enabled");

  /* Mode 2 (drawMiniMapAll) now ALSO postprocesses! */
  reset_scene();
  st_i32(g_manager_buf, MGR_MODE_OFF, 2);
  check(run_draw_full(g_manager_buf, g_map_data_buf) == 1 && g_opacity == 255 &&
            g_color_calls == 1,
        "mode: mode 2 postprocesses (integrated Mode 1+2)");
  check(g_call_orig_calls == 1, "mode: mode 2 still calls original");
  /* Mode 0 skips postprocess. */
  reset_scene();
  st_i32(g_manager_buf, MGR_MODE_OFF, 0);
  check(run_draw_full(g_manager_buf, g_map_data_buf) == 1 && g_opacity == 77 &&
            g_color_calls == 0,
        "mode: mode 0 skips postprocess");
  /* Mode 1 works normally. */
  reset_scene();
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255, "mode: mode 1 postprocesses");

  reset_scene();
  check(run_draw_full(NULL, g_map_data_buf) == 1 && g_opacity == 77 && g_color_calls == 0,
        "mode: NULL self safe");

  reset_scene();
  st_ptr(g_manager_buf, MGR_BATCH_NODE_OFF, NULL);
  check(run_draw_full(g_manager_buf, g_map_data_buf) == 1 && g_opacity == 77 &&
            g_color_calls == 0,
        "mode: NULL self+0x30 skips postprocess");

  reset_scene();
  st_ptr(g_manager_buf, MGR_ICON_SOURCE_OFF, NULL);
  check(run_draw_full(g_manager_buf, g_map_data_buf) == 1 && g_opacity == 77 &&
            g_color_calls == 0,
        "mode: NULL self+0x50 skips postprocess");
}

static void test_multitid_scan(void) {
  int pos;
  reset_scene();
  g_ft_entry_count = 0;
  g_sw_entry_count = 0;
  pos = 0;
  memset(g_script_data, 0, sizeof g_script_data);
  pos = script_append_treasure(pos, 0x4d, 9999999, 1);
  pos = script_append_treasure(pos, 0x48, 4001, 1);
  finish_script(pos);
  add_ft(4001, 400, 0);
  add_sw(400, 400);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255 && g_color_rgb[1] == 255,
        "multitid: valid second tid displayed");
  check(count_used_slots() == 1, "multitid: 2-tid page cached");

  reset_scene();
  g_ft_entry_count = 0;
  g_sw_entry_count = 0;
  pos = 0;
  memset(g_script_data, 0, sizeof g_script_data);
  pos = script_append_treasure(pos, 0x4d, 4001, 1);
  pos = script_append_treasure(pos, 0x4d, 4002, 1);
  finish_script(pos);
  add_ft(4001, 400, 0);
  add_sw(400, 400);
  add_ft(4002, 401, 0);
  add_sw(401, 401);
  g_deny_sw = 400;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255, "multitid: skipped opened tid");
  check(g_check_last_sw == 401, "multitid: picked second unopened tid");
  g_deny_sw = -1;
  g_check_result = 0;
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 0, "multitid: all opened hidden");

  reset_scene();
  g_ft_entry_count = 0;
  g_sw_entry_count = 0;
  pos = 0;
  memset(g_script_data, 0, sizeof g_script_data);
  {
    int i;
    for (i = 0; i < 8; i++) {
      pos = script_append_treasure(pos, (i & 1) ? 0x4d : 0x48, 5000 + i, i & 1);
      add_ft(5000 + i, 500 + i, 0);
      add_sw(500 + i, (i < 4) ? 410 : 500);
    }
  }
  finish_script(pos);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255, "multitid: 8 tids displayed");
  check(g_color_rgb[0] == 0 && g_color_rgb[1] == 220 && g_color_rgb[2] == 255,
        "multitid: 8-tid color from first whitelisted tid");
  check(count_used_slots() == 1, "multitid: 8-tid page cached");

  reset_scene();
  g_ft_entry_count = 0;
  g_sw_entry_count = 0;
  pos = 0;
  memset(g_script_data, 0, sizeof g_script_data);
  {
    int i;
    for (i = 0; i < 9; i++) {
      pos = script_append_treasure(pos, 0x4d, 6000 + i, 1);
      add_ft(6000 + i, 600 + i, 0);
      add_sw(600 + i, 400);
    }
  }
  finish_script(pos);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255,
        "multitid: 9 tids displayed via live scan");
  check(count_used_slots() == 0, "multitid: >8 tids page occupies no cache slot");

  reset_scene();
  g_ft_entry_count = 0;
  g_sw_entry_count = 0;
  pos = 0;
  memset(g_script_data, 0, sizeof g_script_data);
  {
    unsigned char other[4] = {0x00, 0x00, 0x00, 0x10};
    unsigned char bad_flag[5] = {0x00, 0x10, 0xcc, 0xc9, 0x02};
    unsigned char short_payload[4] = {0x00, 0x10, 0xcc, 0xc9};
    pos = script_append_cmd(pos, 0x69, other, 4);
    pos = script_append_cmd(pos, 0x01, NULL, 0);
    pos = script_append_cmd(pos, 0x4d, bad_flag, 5);
    pos = script_append_cmd(pos, 0x4d, short_payload, 4);
    pos = script_append_treasure(pos, 0x48, 4001, 1);
  }
  finish_script(pos);
  st_i32(g_script_obj, BA_POS_OFF, 12345);
  add_ft(4001, 400, 0);
  add_sw(400, 400);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 255 && g_color_calls == 1,
        "script: framing and cursor ignored");
}

static void test_script_bounds(void) {
  int i;
  reset_scene();
  g_ft_entry_count = 0;
  g_sw_entry_count = 0;
  {
    static const struct {
      int size;
      unsigned char bytes[12];
    } cases[] = {
        {0, {0}},
        {-1, {0}},
        {1, {0x4d}},
        {2, {0x4d, 0x00}},
        {3, {0x4d, 0x00, 0x05}},
        {6, {0x4d, 0x00, 0x05, 0x00, 0x10, 0xcc}},
        {8, {0x4d, 0x00, 0x05, 0x00, 0x10, 0xcc, 0xc9, 0x01}},
        {9, {0x4d, 0x00, 0x05, 0x00, 0x10, 0xcc, 0xc9, 0x01, 0x00}},
        {3, {0x4d, 0xff, 0xff}},
    };
    for (i = 0; i < (int)(sizeof cases / sizeof cases[0]); i++) {
      chest_cache_invalidate();
      g_opacity = 77;
      g_opacity_calls = 0;
      g_color_calls = 0;
      memset(g_script_data, 0xaa, sizeof g_script_data);
      memcpy(g_script_data, cases[i].bytes, sizeof cases[i].bytes);
      st_ptr(g_script_obj, BA_DATA_OFF, g_script_data);
      st_i32(g_script_obj, BA_POS_OFF, 0);
      st_i32(g_script_obj, BA_SIZE_OFF, cases[i].size);
      check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0 &&
                g_color_calls == 0,
            "bounds: malformed/unknown script leaves vanilla sprite");
    }
  }
  reset_scene();
  st_i32(g_script_obj, BA_SIZE_OFF, CHEST_MAX_SCRIPT_BYTES + 1);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0,
        "bounds: oversized ByteArray rejected");
  reset_scene();
  st_ptr(g_script_obj, BA_DATA_OFF, NULL);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0,
        "bounds: NULL ByteArray data rejected");
  reset_scene();
  st_ptr(g_page_buf, PAGE_SCRIPT_OFF, NULL);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0,
        "bounds: NULL page script rejected");
}

static void test_flags_and_nulls(void) {
  {
    static const int types[] = {0, 1, 14, 25, 31, -1};
    int i;
    for (i = 0; i < (int)(sizeof types / sizeof types[0]); i++) {
      reset_scene();
      st_i32(g_event_buf, EVT_EVENT_TYPE_OFF, types[i]);
      check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_color_calls == 0,
            "flags: non-chest eventType untouched");
    }
  }
  reset_scene();
  st_u8(g_event_buf, EVT_FLAG_ENABLE_OFF, 0);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77, "flags: eventEnable false skipped");
  reset_scene();
  st_u8(g_event_buf, EVT_FLAG_SUSPEND_OFF, 1);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77, "flags: eventSuspend true skipped");
  reset_scene();
  st_u8(g_event_buf, EVT_FLAG_ICON_OFF, 0);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77, "flags: minimapIconDisp false skipped");

  reset_scene();
  check(run_draw(NULL) == 1 && g_call_orig_calls == 1, "null: map_data NULL safe");
  reset_scene();
  st_ptr(g_map_data_buf, MAPDATA_EVENT_ARRAY_OFF, NULL);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77, "null: event array NULL safe");
  reset_scene();
  st_i32(g_event_array_inner, ARRAY_IMPL_COUNT_OFF, CHEST_MAX_EVENTS + 1);
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77, "bounds: absurd count safe");
}

static void test_cache_and_aba(void) {
  int tids8[8];
  int out[8];
  int n = 0;
  int i;
  for (i = 0; i < 8; i++) tids8[i] = 1000 + i;

  reset_scene();
  chest_cache_put((void *)1, (void *)2, (void *)3, tids8, 8);
  check(chest_cache_get((void *)1, (void *)2, (void *)3, out, 8, &n) == 1 && n == 8 &&
            out[0] == 1000 && out[7] == 1007,
        "cache: 8 tids stored and retrieved");

  /* map A -> B -> A invalidation */
  chest_cache_invalidate();
  {
    int t = 42;
    chest_cache_put((void *)0xAAA, (void *)0x11, (void *)0x21, &t, 1);
    check(chest_cache_get((void *)0xAAA, (void *)0x11, (void *)0x21, out, 8, &n) == 1,
          "cache: map A present");
    check(chest_cache_get((void *)0xBBB, (void *)0x11, (void *)0x21, out, 8, &n) == 0,
          "cache: map B triggers invalidation");
    check(chest_cache_get((void *)0xAAA, (void *)0x11, (void *)0x21, out, 8, &n) == 0,
          "cache: ABA A->B->A stale entry not reused");
  }
}

static void test_chest_tint_restore_and_flag(void) {
  /* Mode 1 tinted chest -> Mode 0 restores white color. */
  reset_scene();
  check(run_draw(g_map_data_buf) == 1 && g_color_calls == 1 && g_cache[0].tinted == 1,
        "tint-restore: mode1 tints chest");
  st_i32(g_manager_buf, MGR_MODE_OFF, 0);
  check(run_draw_full(g_manager_buf, g_map_data_buf) == 1, "tint-restore: mode0 draw ok");
  check(g_color_calls == 2 && g_color_rgb[0] == 255 && g_color_rgb[1] == 255 &&
            g_color_rgb[2] == 255,
        "tint-restore: mode0 restores white color");
  check(g_cache[0].tinted == 0 && g_any_tinted == 0, "tint-restore: mode0 clears tinted flags");

  /* Mode 1 tinted chest -> disable_minimap_chest killswitch restores white color. */
  reset_scene();
  check(run_draw(g_map_data_buf) == 1 && g_color_calls == 1 && g_cache[0].tinted == 1,
        "tint-restore: killswitch setup tinted");
  g_kill_file_exists = 1;
  g_disabled_cached = -1;
  check(run_draw(g_map_data_buf) == 1 && g_color_calls == 2 && g_color_rgb[0] == 255 &&
            g_color_rgb[1] == 255 && g_color_rgb[2] == 255,
        "tint-restore: disable_minimap_chest restores white color");

  /* payload[4] == 0x00 treasure command must be rejected. */
  reset_scene();
  {
    int pos = 0;
    memset(g_script_data, 0, sizeof g_script_data);
    pos = script_append_treasure(pos, 0x4d, 4001, 0);
    finish_script(pos);
  }
  check(run_draw(g_map_data_buf) == 1 && g_opacity == 77 && g_opacity_calls == 0 &&
            g_color_calls == 0,
        "flag: payload[4]==0x00 rejected, vanilla sprite untouched");
}

int main(void) {
  test_icon_mode1_mode2_variants();
  test_mode0_set_invisible_and_recovery();
  test_icon_dynamic_updates_and_disappear();
  test_clear_teardown_parent_null_and_sq_swap();
  test_icon_fallbacks_and_64slot_saturation();
  test_killswitch_icon_cache_boundary();
  test_color_domains();
  test_opened_and_realtime();
  test_ghost_and_whitelist();
  test_switch_fail_safe_kill_mode();
  test_multitid_scan();
  test_script_bounds();
  test_flags_and_nulls();
  test_cache_and_aba();
  test_chest_tint_restore_and_flag();
  printf("RESULT: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
