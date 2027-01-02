#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "exvkr.h"
#include "exvkr_sites.h"

#define CHEST_CACHE_SLOTS 64
#define CHEST_ICON_SLOTS 64
#define CHEST_MAX_TIDS_PER_PAGE 8
#define CHEST_MAX_EVENTS 4096
#define CHEST_MAX_SCRIPT_BYTES 65536
#define CHEST_VISIBLE_OPACITY 255

#define CHEST_ATLAS_W 128
#define CHEST_ATLAS_H 32
#define CHEST_ATLAS_BYTES (CHEST_ATLAS_W * CHEST_ATLAS_H * 4)
#define CHEST_CELL_SIZE 24
#define CHEST_PIXEL_FORMAT_RGBA8888 2
#define CHEST_TEX_ALLOC_SIZE 0x100u
#define CHEST_SCALE (8.0f / 58.0f)

#define GAME_LAYER_MINIMAP 31
#define CHEST_BATCH_ZORDER 2

/* Android/iOS device code confirm these field/vtable offsets are 0-byte-shift. */
#define EVT_EVENT_TYPE_OFF 0xc8u
#define EVT_FLAG_ENABLE_OFF 0xf4u
#define EVT_FLAG_SUSPEND_OFF 0xf5u
#define EVT_FLAG_ICON_OFF 0xf6u
#define EVT_CUR_PAGE_OFF 0x140u
#define EVT_VTABLE_GET_HIT_RECT 0x30u
#define EVT_VTABLE_GET_SPRITE 0xe8u

#define MAPDATA_EVENT_ARRAY_OFF 0x48u
#define ARRAY_IMPL_OFF 0x30u
#define ARRAY_IMPL_COUNT_OFF 0x0u
#define ARRAY_IMPL_DATA_OFF 0x10u
#define PAGE_SCRIPT_OFF 0x80u
#define BA_DATA_OFF 0x28u
#define BA_SIZE_OFF 0x34u

#define MGR_BATCH_NODE_OFF 0x30u
#define MGR_ICON_SOURCE_OFF 0x50u
#define MGR_MODE_OFF 0x120u
#define MGR_MODE_NORMAL 1
#define MGR_MODE_ALL 2

#define SPRITE_VTABLE_SET_POS 0xc8u
#define SPRITE_VTABLE_SET_ANCHOR 0x148u
#define NODE_VTABLE_SET_VISIBLE 0x170u
#define NODE_VTABLE_ADD_CHILD_Z 0x210u
#define NODE_VTABLE_GET_PARENT 0x260u
#define NODE_VTABLE_REMOVE_FROM_PARENT 0x270u
#define NODE_VTABLE_REMOVE_ALL_CHILDREN 0x298u
#define SPRITE_VTABLE_SET_OPACITY 0x490u
#define SPRITE_VTABLE_SET_COLOR 0x4c0u
#define SPRITE_VTABLE_SET_TEX_RECT 0x550u

#define FT_OPEN_SWITCH_OFF 0x60u
#define FT_OBJECT_TYPE_OFF 0x68u
#define SWITCH_MST_TYPE_OFF 0x0u
#define CHEST_OBJ_TYPE_EXCLUDED 1
#define SWITCH_TYPE_BASE 0x190u
#define SWITCH_TYPE_MASK 0xc03u

#define CHEST_NONE 0
#define CHEST_OPENED 1
#define CHEST_UNOPENED 2

#define SYM_FT_LIST_SHARED "_ZN20FieldTreasureMstList6sharedEv"
#define SYM_DICT_OBJECT_FOR_KEY "_ZN7cocos2d12__Dictionary12objectForKeyEl"
#define SYM_SWITCH_LIST_SHARED "_ZN13SwitchMstList6sharedEv"
#define SYM_SWITCH_OBJECT_FOR_KEY "_ZN13SwitchMstList12objectForKeyEi"
#define SYM_MAP_MGR_SHARED "_ZN10MapManager6sharedEv"
#define SYM_CHECK_EVENT_SWITCH "_ZN10MapManager16checkEventSwitchEib"
#define SYM_IOS_SWITCH_CHECK "_exvkr:cri:user_switch_check_int"

#define SYM_OPERATOR_NEW "_Znwm"
#define SYM_TEX2D_CTOR "_ZN7cocos2d9Texture2DC1Ev"
#define SYM_TEX2D_INIT_WITH_DATA "_ZN7cocos2d9Texture2D12initWithDataEPKvlNS0_11PixelFormatEiiRKNS_4SizeE"
#define SYM_TEX2D_SET_ALIAS "_ZN7cocos2d9Texture2D21setAliasTexParametersEv"
#define SYM_SBN_CREATE_WITH_TEX "_ZN7cocos2d15SpriteBatchNode17createWithTextureEPNS_9Texture2DEl"
#define SYM_GAME_SPRITE_INIT "_ZN10GameSprite4initEPN7cocos2d9Texture2DE"
#define SYM_GAME_LAYER_SHARED "_ZN9GameLayer6sharedEv"
#define SYM_GAME_LAYER_GET_LAYER "_ZN9GameLayer8getLayerEi"
#define SYM_REF_RETAIN "_ZN7cocos2d3Ref6retainEv"
#define SYM_REF_RELEASE "_ZN7cocos2d3Ref7releaseEv"
#ifndef __APPLE__
#define SYM_VTM_ADD_DATA_TEX "_ZN7cocos2d18VolatileTextureMgr14addDataTextureEPNS_9Texture2DEPviNS1_11PixelFormatERKNS_4SizeE"
#endif

typedef struct { uint8_t r, g, b; } chest_color3b;
typedef struct { float x, y; } chest_vec2;
typedef struct { float w, h; } chest_size;
typedef struct { float x, y, w, h; } chest_rect;

typedef void *(*chest_getter_fn)(void *);
typedef void (*chest_void_fn)(void *);
typedef void (*chest_set_u8_fn)(void *, uint8_t);
typedef void (*chest_set_color_fn)(void *, const chest_color3b *);
typedef void (*chest_set_pos_fn)(void *, float, float);
typedef void (*chest_set_vec2_fn)(void *, const chest_vec2 *);
typedef void (*chest_set_rect_fn)(void *, const chest_rect *);
typedef void (*chest_add_child_z_fn)(void *, void *, int);
typedef void *(*chest_shared_fn)(void);
typedef void *(*chest_dict_get_fn)(void *, long);
typedef void *(*chest_switch_get_fn)(void *, int);
typedef int (*chest_check_switch_fn)(void *, int, int);
typedef void *(*chest_op_new_fn)(size_t);
typedef uint8_t (*chest_tex_init_data_fn)(void *, const void *, intptr_t, int, int, int,
                                          const chest_size *);
typedef void *(*chest_sbn_create_fn)(void *, intptr_t);
typedef void *(*chest_sprite_init_fn)(void *);
typedef void *(*chest_get_layer_fn)(void *, int);
#ifndef __APPLE__
typedef void (*chest_vtm_add_data_fn)(void *, void *, int, int, const chest_size *);
#endif

/* P2-hi baked oct: 3x24x24 4-bit palette icons (1,056 B .rodata: 192 B pal + 864 B idx)
 * variant 0: 400/401 normal wood chest (white-silver oct, Rect(0,0,24,24))
 * variant 1: 500/501 medal/SQ emerald chest (mint oct, Rect(24,0,24,24))
 * variant 2: 410/411 key silver chest (ice-blue oct, Rect(48,0,24,24)) */
static const uint8_t g_chest_icon_pal[3][16][4] = {
  {
    {0,0,0,0}, {10,12,18,255}, {244,248,255,255}, {168,178,194,255},
    {20,24,34,255}, {252,193,140,255}, {190,142,109,255}, {153,109,85,255},
    {131,69,48,255}, {64,60,60,255}, {48,49,51,255}, {125,25,9,255},
    {73,17,11,255}, {47,14,10,255}, {23,24,29,255}, {21,10,10,255},
  },
  {
    {0,0,0,0}, {10,12,18,255}, {128,255,214,255}, {62,186,152,255},
    {14,28,30,255}, {167,197,138,255}, {77,179,133,255}, {111,139,79,255},
    {125,121,62,255}, {106,99,59,255}, {67,98,64,255}, {77,69,29,255},
    {70,56,9,255}, {42,59,32,255}, {39,40,19,255}, {13,19,18,255},
  },
  {
    {0,0,0,0}, {10,12,18,255}, {142,226,255,255}, {72,162,212,255},
    {14,24,38,255}, {218,221,236,255}, {172,167,136,255}, {154,144,83,255},
    {132,120,62,255}, {107,104,87,255}, {94,86,62,255}, {69,64,45,255},
    {56,50,33,255}, {40,37,36,255}, {19,23,33,255}, {8,13,29,255},
  },
};
static const uint8_t g_chest_icon_idx[3][288] = {
  {
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x10, 0x11,
    0x11, 0x11, 0x11, 0x11, 0x11, 0x01, 0x00, 0x00, 0x00, 0x00, 0x21, 0x22, 0x22, 0x22, 0x22, 0x22,
    0x22, 0x12, 0x00, 0x00, 0x00, 0x10, 0x43, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x34, 0x01, 0x00,
    0x00, 0x31, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x13, 0x00, 0x10, 0x42, 0x44, 0x77,
    0x66, 0x66, 0x66, 0x76, 0x96, 0x44, 0x24, 0x01, 0x10, 0x42, 0x44, 0x57, 0x55, 0x55, 0x55, 0x55,
    0x75, 0x44, 0x24, 0x01, 0x10, 0x42, 0x44, 0x76, 0x66, 0x65, 0x66, 0x65, 0x75, 0x44, 0x24, 0x01,
    0x10, 0x42, 0xa4, 0xb7, 0x78, 0x77, 0x77, 0x87, 0x77, 0x4e, 0x24, 0x01, 0x10, 0x42, 0xa4, 0xc9,
    0xbb, 0xbb, 0xbb, 0xbb, 0x7b, 0x44, 0x24, 0x01, 0x10, 0x42, 0xa4, 0xc9, 0xbb, 0xbb, 0xbb, 0xbb,
    0x88, 0x44, 0x24, 0x01, 0x10, 0x42, 0xa4, 0x99, 0x99, 0x99, 0x99, 0x99, 0xa9, 0x4e, 0x24, 0x01,
    0x10, 0x42, 0xa4, 0xfe, 0xff, 0x9d, 0xfa, 0xff, 0xaf, 0x4e, 0x24, 0x01, 0x10, 0x42, 0xa4, 0xde,
    0xdd, 0xad, 0xcd, 0xcc, 0x9c, 0x4e, 0x24, 0x01, 0x10, 0x42, 0x44, 0xda, 0xdd, 0xad, 0xdd, 0xdd,
    0xac, 0x4e, 0x24, 0x01, 0x10, 0x42, 0x44, 0xfa, 0xdd, 0xad, 0xde, 0xdd, 0xaa, 0x4e, 0x24, 0x01,
    0x10, 0x42, 0xe4, 0xee, 0xaa, 0xaa, 0xae, 0xaa, 0xea, 0x4e, 0x24, 0x01, 0x10, 0x42, 0x44, 0xfe,
    0xff, 0xff, 0xff, 0xff, 0xef, 0x44, 0x24, 0x01, 0x10, 0x42, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44,
    0x44, 0x44, 0x24, 0x01, 0x00, 0x31, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x13, 0x00,
    0x00, 0x10, 0x43, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x34, 0x01, 0x00, 0x00, 0x00, 0x21, 0x22,
    0x22, 0x22, 0x22, 0x22, 0x22, 0x12, 0x00, 0x00, 0x00, 0x00, 0x10, 0x11, 0x11, 0x11, 0x11, 0x11,
    0x11, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
  },
  {
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x10, 0x11,
    0x11, 0x11, 0x11, 0x11, 0x11, 0x01, 0x00, 0x00, 0x00, 0x00, 0x21, 0x22, 0x22, 0x22, 0x22, 0x22,
    0x22, 0x12, 0x00, 0x00, 0x00, 0x10, 0x43, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x34, 0x01, 0x00,
    0x00, 0x31, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x13, 0x00, 0x10, 0x42, 0xa4, 0xd9,
    0xaa, 0x6a, 0xa6, 0xad, 0x7d, 0x4d, 0x24, 0x01, 0x10, 0x42, 0x74, 0xa7, 0x55, 0x65, 0x56, 0x55,
    0x5a, 0x4b, 0x24, 0x01, 0x10, 0x42, 0xb4, 0x6b, 0x55, 0x75, 0x67, 0x85, 0x8a, 0x4e, 0x24, 0x01,
    0x10, 0x42, 0xb4, 0x7b, 0x98, 0x66, 0x66, 0x88, 0x8a, 0x4e, 0x24, 0x01, 0x10, 0x42, 0xb4, 0xab,
    0x77, 0x66, 0x66, 0x77, 0x8a, 0x4e, 0x24, 0x01, 0x10, 0x42, 0x94, 0xa8, 0xa7, 0x5a, 0xa7, 0x7a,
    0x5a, 0x4b, 0x24, 0x01, 0x10, 0x42, 0xa4, 0x88, 0x88, 0x88, 0x88, 0x88, 0x88, 0x4d, 0x24, 0x01,
    0x10, 0x42, 0xd4, 0xcc, 0xcc, 0xbc, 0xcb, 0xcc, 0xcc, 0x4f, 0x24, 0x01, 0x10, 0x42, 0xe4, 0xdc,
    0xbd, 0xcc, 0xcb, 0xde, 0xba, 0x4f, 0x24, 0x01, 0x10, 0x42, 0xd4, 0xeb, 0xdd, 0x4d, 0xe4, 0xbd,
    0xbd, 0x4f, 0x24, 0x01, 0x10, 0x42, 0xd4, 0xe9, 0xbb, 0xdd, 0xbb, 0xdb, 0x8d, 0x4f, 0x24, 0x01,
    0x10, 0x42, 0xd4, 0xeb, 0xee, 0xee, 0xee, 0xee, 0xbe, 0x4f, 0x24, 0x01, 0x10, 0x42, 0x44, 0xff,
    0xff, 0xff, 0xff, 0xff, 0xff, 0x4f, 0x24, 0x01, 0x10, 0x42, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44,
    0x44, 0x44, 0x24, 0x01, 0x00, 0x31, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x13, 0x00,
    0x00, 0x10, 0x43, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x34, 0x01, 0x00, 0x00, 0x00, 0x21, 0x22,
    0x22, 0x22, 0x22, 0x22, 0x22, 0x12, 0x00, 0x00, 0x00, 0x00, 0x10, 0x11, 0x11, 0x11, 0x11, 0x11,
    0x11, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
  },
  {
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x10, 0x11,
    0x11, 0x11, 0x11, 0x11, 0x11, 0x01, 0x00, 0x00, 0x00, 0x00, 0x21, 0x22, 0x22, 0x22, 0x22, 0x22,
    0x22, 0x12, 0x00, 0x00, 0x00, 0x10, 0x43, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x34, 0x01, 0x00,
    0x00, 0x31, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x13, 0x00, 0x10, 0x42, 0xb4, 0xb6,
    0x99, 0x99, 0x99, 0x99, 0x6b, 0x4e, 0x24, 0x01, 0x10, 0x42, 0xb4, 0x97, 0x56, 0x55, 0x55, 0x65,
    0x69, 0x4e, 0x24, 0x01, 0x10, 0x42, 0xc4, 0x98, 0x58, 0x55, 0x55, 0x85, 0x89, 0x4e, 0x24, 0x01,
    0x10, 0x42, 0xb4, 0xb8, 0x6a, 0x66, 0x66, 0xa6, 0x7a, 0x4e, 0x24, 0x01, 0x10, 0x42, 0xc4, 0xa8,
    0x9b, 0x99, 0x99, 0xb9, 0x7a, 0x4e, 0x24, 0x01, 0x10, 0x42, 0xd4, 0x77, 0x98, 0x79, 0x98, 0x79,
    0x77, 0x4f, 0x24, 0x01, 0x10, 0x42, 0xd4, 0x88, 0x88, 0xb7, 0x7b, 0x8a, 0x88, 0x4e, 0x24, 0x01,
    0x10, 0x42, 0xd4, 0x4d, 0xd4, 0xa7, 0x88, 0x44, 0xd4, 0x4e, 0x24, 0x01, 0x10, 0x42, 0xd4, 0x4d,
    0xdd, 0x8c, 0xda, 0xdd, 0xc4, 0x4e, 0x24, 0x01, 0x10, 0x42, 0xd4, 0xfc, 0xf4, 0xa4, 0xfd, 0x44,
    0xb4, 0x4e, 0x24, 0x01, 0x10, 0x42, 0xd4, 0xca, 0xdd, 0x8d, 0xda, 0xdd, 0xaa, 0x4f, 0x24, 0x01,
    0x10, 0x42, 0xd4, 0xdc, 0xcc, 0xcb, 0xbc, 0xcc, 0xcc, 0x4f, 0x24, 0x01, 0x10, 0x42, 0x44, 0xff,
    0xff, 0xff, 0xff, 0xff, 0xff, 0x44, 0x24, 0x01, 0x10, 0x42, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44,
    0x44, 0x44, 0x24, 0x01, 0x00, 0x31, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x13, 0x00,
    0x00, 0x10, 0x43, 0x44, 0x44, 0x44, 0x44, 0x44, 0x44, 0x34, 0x01, 0x00, 0x00, 0x00, 0x21, 0x22,
    0x22, 0x22, 0x22, 0x22, 0x22, 0x12, 0x00, 0x00, 0x00, 0x00, 0x10, 0x11, 0x11, 0x11, 0x11, 0x11,
    0x11, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
  },
};
_Static_assert(sizeof(g_chest_icon_pal) == 192 && sizeof(g_chest_icon_idx) == 864,
               "baked chest icon rodata must stay 1,056 B");

static chest_shared_fn g_ft_list_shared;
static chest_dict_get_fn g_dict_object_for_key;
static chest_shared_fn g_switch_list_shared;
static chest_switch_get_fn g_switch_object_for_key;
#ifndef __APPLE__
static chest_shared_fn g_map_mgr_shared;
static chest_vtm_add_data_fn g_vtm_add_data_tex;
#endif
static chest_check_switch_fn g_check_switch;
static chest_op_new_fn g_op_new;
static chest_void_fn g_tex2d_ctor;
static chest_tex_init_data_fn g_tex2d_init_with_data;
static chest_void_fn g_tex2d_set_alias;
static chest_sbn_create_fn g_sbn_create_with_tex;
static chest_sprite_init_fn g_game_sprite_init;
static chest_shared_fn g_game_layer_shared;
static chest_get_layer_fn g_game_layer_get_layer;
static chest_void_fn g_ref_retain;
static chest_void_fn g_ref_release;

typedef struct {
  int used;
  uint32_t epoch;
  void *map_data, *page, *event;
  int tid_count;
  int tids[CHEST_MAX_TIDS_PER_PAGE];
  uint8_t tinted;
} chest_cache_slot;

typedef struct {
  int used;
  void *event;
  void *sprite;
  int variant;
  uint32_t seen_frame;
} chest_icon_slot;

static chest_cache_slot g_cache[CHEST_CACHE_SLOTS];
static chest_icon_slot g_icon_slots[CHEST_ICON_SLOTS];
static void *g_last_map_data;
static uint32_t g_cache_epoch = 1;
static int g_disabled_cached = -1;
static int g_any_tinted;

static void *g_chest_tex;
#ifndef __APPLE__
static void *g_chest_tex_buf;
#endif
static int g_tex_failed;
static void *g_chest_batch;
static void *g_last_square_batch;
static uint32_t g_frame_seq = 1;

static void node_set_visible(void *node, uint8_t visible) {
  void **vt;
  chest_set_u8_fn fn;
  if (!node) return;
  vt = *(void ***)node;
  if (!vt) return;
  fn = (chest_set_u8_fn)vt[NODE_VTABLE_SET_VISIBLE / sizeof(void *)];
  if (fn) fn(node, visible);
}

static int node_add_child_z(void *parent, void *child, int z) {
  void **vt;
  chest_add_child_z_fn fn;
  if (!parent || !child) return 0;
  vt = *(void ***)parent;
  if (!vt) return 0;
  fn = (chest_add_child_z_fn)vt[NODE_VTABLE_ADD_CHILD_Z / sizeof(void *)];
  if (!fn) return 0;
  fn(parent, child, z);
  return 1;
}

static void *node_get_parent(void *node) {
  void **vt;
  chest_getter_fn fn;
  if (!node) return NULL;
  vt = *(void ***)node;
  if (!vt) return NULL;
  fn = (chest_getter_fn)vt[NODE_VTABLE_GET_PARENT / sizeof(void *)];
  if (!fn) return NULL;
  return fn(node);
}

static void node_remove_from_parent(void *node) {
  void **vt;
  chest_void_fn fn;
  if (!node) return;
  vt = *(void ***)node;
  if (!vt) return;
  fn = (chest_void_fn)vt[NODE_VTABLE_REMOVE_FROM_PARENT / sizeof(void *)];
  if (fn) fn(node);
}

static void node_remove_all_children(void *node) {
  void **vt;
  chest_void_fn fn;
  if (!node) return;
  vt = *(void ***)node;
  if (!vt) return;
  fn = (chest_void_fn)vt[NODE_VTABLE_REMOVE_ALL_CHILDREN / sizeof(void *)];
  if (fn) fn(node);
}

static int sprite_set_position(void *sp, float x, float y) {
  void **vt;
  chest_set_pos_fn fn;
  if (!sp) return 0;
  vt = *(void ***)sp;
  if (!vt) return 0;
  fn = (chest_set_pos_fn)vt[SPRITE_VTABLE_SET_POS / sizeof(void *)];
  if (!fn) return 0;
  fn(sp, x, y);
  return 1;
}

static int sprite_set_anchor(void *sp, float ax, float ay) {
  void **vt;
  chest_set_vec2_fn fn;
  chest_vec2 v;
  if (!sp) return 0;
  vt = *(void ***)sp;
  if (!vt) return 0;
  fn = (chest_set_vec2_fn)vt[SPRITE_VTABLE_SET_ANCHOR / sizeof(void *)];
  if (!fn) return 0;
  v.x = ax;
  v.y = ay;
  fn(sp, &v);
  return 1;
}

static int sprite_set_texture_rect(void *sp, float x, float y, float w, float h) {
  void **vt;
  chest_set_rect_fn fn;
  chest_rect r;
  if (!sp) return 0;
  vt = *(void ***)sp;
  if (!vt) return 0;
  fn = (chest_set_rect_fn)vt[SPRITE_VTABLE_SET_TEX_RECT / sizeof(void *)];
  if (!fn) return 0;
  r.x = x;
  r.y = y;
  r.w = w;
  r.h = h;
  fn(sp, &r);
  return 1;
}

static void sbn_set_visible(void *batch, uint8_t visible) {
  node_set_visible(batch, visible);
}

static int event_get_hit_rect(void *event, chest_rect *out) {
  void **vt;
  void *fn;
  if (!event || !out) return 0;
  vt = *(void ***)event;
  if (!vt) return 0;
  fn = vt[EVT_VTABLE_GET_HIT_RECT / sizeof(void *)];
  if (!fn) return 0;
  memset(out, 0, sizeof *out);
  exvkr_call_sret1((uintptr_t)fn, event, out);
  return 1;
}

static void chest_batch_teardown(void) {
  if (g_chest_batch) {
    node_remove_all_children(g_chest_batch);
    node_remove_from_parent(g_chest_batch);
    if (g_ref_release) g_ref_release(g_chest_batch);
    g_chest_batch = NULL;
  }
  g_last_square_batch = NULL;
  memset(g_icon_slots, 0, sizeof g_icon_slots);
}

static void chest_cache_bump(void) {
  g_cache_epoch++;
  if (g_cache_epoch == 0) g_cache_epoch = 1;
}

static void chest_cache_invalidate(void) {
  memset(g_cache, 0, sizeof g_cache);
  g_last_map_data = NULL;
  g_any_tinted = 0;
  if (g_chest_batch) {
    node_remove_all_children(g_chest_batch);
    memset(g_icon_slots, 0, sizeof g_icon_slots);
  }
  chest_cache_bump();
}

static void chest_cache_sync_map(void *map_data) {
  if (map_data != g_last_map_data) {
    int had_prev_map = (g_last_map_data != NULL);
    memset(g_cache, 0, sizeof g_cache);
    g_last_map_data = map_data;
    g_any_tinted = 0;
    if (had_prev_map && g_chest_batch) {
      node_remove_all_children(g_chest_batch);
      memset(g_icon_slots, 0, sizeof g_icon_slots);
    }
    chest_cache_bump();
  }
}

static chest_cache_slot *chest_find_slot(void *map_data, void *event) {
  int i;
  if (!map_data || !event) return NULL;
  for (i = 0; i < CHEST_CACHE_SLOTS; i++) {
    chest_cache_slot *s = &g_cache[i];
    if (s->used && s->epoch == g_cache_epoch && s->map_data == map_data && s->event == event)
      return s;
  }
  return NULL;
}

static int chest_cache_get(void *map_data, void *page, void *event, int *out_tids, int cap,
                           int *out_count) {
  int i;
  if (out_count) *out_count = 0;
  if (!map_data || !page || !event || !out_tids || cap <= 0) return 0;
  chest_cache_sync_map(map_data);
  for (i = 0; i < CHEST_CACHE_SLOTS; i++) {
    chest_cache_slot *s = &g_cache[i];
    int n;
    if (!s->used || s->epoch != g_cache_epoch || s->map_data != map_data || s->event != event ||
        s->page != page)
      continue;
    n = s->tid_count;
    if (n > cap) n = cap;
    if (n > 0) memcpy(out_tids, s->tids, (size_t)n * sizeof(int));
    if (out_count) *out_count = n;
    return 1;
  }
  return 0;
}

static void chest_cache_put(void *map_data, void *page, void *event, const int *tids, int count) {
  int i, free_slot = -1, zero_slot = -1;
  if (!map_data || !page || !event || !tids || count < 0) return;
  if (count > CHEST_MAX_TIDS_PER_PAGE) return;
  chest_cache_sync_map(map_data);
  for (i = 0; i < CHEST_CACHE_SLOTS; i++) {
    chest_cache_slot *s = &g_cache[i];
    if (s->used && s->epoch == g_cache_epoch && s->map_data == map_data && s->event == event) {
      s->page = page;
      s->tid_count = count;
      if (count > 0) memcpy(s->tids, tids, (size_t)count * sizeof(int));
      return;
    }
    if (!s->used && free_slot < 0) free_slot = i;
    if (s->used && s->epoch == g_cache_epoch && s->tid_count == 0 && zero_slot < 0) zero_slot = i;
  }
  if (free_slot < 0) {
    if (count <= 0 || zero_slot < 0) return;
    free_slot = zero_slot;
  }
  {
    chest_cache_slot *s = &g_cache[free_slot];
    s->used = 1;
    s->epoch = g_cache_epoch;
    s->map_data = map_data;
    s->page = page;
    s->event = event;
    s->tid_count = count;
    s->tinted = 0;
    if (count > 0) memcpy(s->tids, tids, (size_t)count * sizeof(int));
  }
}

static int resolve_tid_state(int tid, int *out_variant, chest_color3b *out_color);

static uint32_t chest_be32(const unsigned char *p) {
  return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static int scan_page_tids(void *page, int *tids, int cap, int *out_count, int *overflow,
                          int *out_state, int *out_variant, chest_color3b *out_color) {
  const unsigned char *data;
  void *script;
  int size, pos, count = 0, state = CHEST_NONE;
  if (out_count) *out_count = 0;
  if (overflow) *overflow = 0;
  if (out_state) *out_state = CHEST_NONE;
  if (out_variant) *out_variant = 0;
  if (!page || !tids || cap <= 0) return 0;
  if (!*(void **)page) return 0;
  script = *(void **)((const char *)page + PAGE_SCRIPT_OFF);
  if (!script || !*(void **)script) return 0;
  data = *(const unsigned char *const *)((const char *)script + BA_DATA_OFF);
  size = *(const int *)((const char *)script + BA_SIZE_OFF);
  if (!data || size <= 0 || size > CHEST_MAX_SCRIPT_BYTES) return 0;
  pos = 0;
  while (pos + 3 <= size) {
    unsigned char op = data[pos];
    unsigned int len = ((unsigned int)data[pos + 1] << 8) | (unsigned int)data[pos + 2];
    int i;
    pos += 3;
    if (len > (unsigned int)(size - pos)) break;
    if ((op == 0x48u || op == 0x4du) && len == 5u && data[pos + 4] == 1u) {
      uint32_t raw = chest_be32(data + pos);
      if (raw > 0u && raw <= 2147483647u) {
        int tid = (int)raw, seen = 0;
        for (i = 0; i < count; i++) {
          if (tids[i] == tid) {
            seen = 1;
            break;
          }
        }
        if (!seen) {
          chest_color3b color;
          int variant = 0;
          int ts;
          if (count < cap) tids[count++] = tid;
          else if (overflow) *overflow = 1;
          ts = resolve_tid_state(tid, &variant, &color);
          if (ts == CHEST_UNOPENED) {
            if (state != CHEST_UNOPENED) {
              state = CHEST_UNOPENED;
              if (out_variant) *out_variant = variant;
              if (out_color) *out_color = color;
            }
          } else if (ts == CHEST_OPENED && state == CHEST_NONE) {
            state = CHEST_OPENED;
          }
        }
      }
    }
    pos += (int)len;
  }
  if (out_count) *out_count = count;
  if (out_state) *out_state = state;
  return count;
}

static void *resolve_sym(void **cache, const char *name) {
  if (!*cache) *cache = exvkr_sym(name);
  return *cache;
}

static void chest_resolve_syms(void) {
  resolve_sym((void **)&g_ft_list_shared, SYM_FT_LIST_SHARED);
  resolve_sym((void **)&g_dict_object_for_key, SYM_DICT_OBJECT_FOR_KEY);
  resolve_sym((void **)&g_switch_list_shared, SYM_SWITCH_LIST_SHARED);
  resolve_sym((void **)&g_switch_object_for_key, SYM_SWITCH_OBJECT_FOR_KEY);
#ifndef __APPLE__
  resolve_sym((void **)&g_map_mgr_shared, SYM_MAP_MGR_SHARED);
  resolve_sym((void **)&g_check_switch, SYM_CHECK_EVENT_SWITCH);
  resolve_sym((void **)&g_vtm_add_data_tex, SYM_VTM_ADD_DATA_TEX);
#else
  resolve_sym((void **)&g_check_switch, SYM_IOS_SWITCH_CHECK);
#endif
  resolve_sym((void **)&g_op_new, SYM_OPERATOR_NEW);
  resolve_sym((void **)&g_tex2d_ctor, SYM_TEX2D_CTOR);
  resolve_sym((void **)&g_tex2d_init_with_data, SYM_TEX2D_INIT_WITH_DATA);
  resolve_sym((void **)&g_tex2d_set_alias, SYM_TEX2D_SET_ALIAS);
  resolve_sym((void **)&g_sbn_create_with_tex, SYM_SBN_CREATE_WITH_TEX);
  resolve_sym((void **)&g_game_sprite_init, SYM_GAME_SPRITE_INIT);
  resolve_sym((void **)&g_game_layer_shared, SYM_GAME_LAYER_SHARED);
  resolve_sym((void **)&g_game_layer_get_layer, SYM_GAME_LAYER_GET_LAYER);
  resolve_sym((void **)&g_ref_retain, SYM_REF_RETAIN);
  resolve_sym((void **)&g_ref_release, SYM_REF_RELEASE);
}

static int check_chest_unopened(int switch_no) {
#ifndef __APPLE__
  void *mm;
  if (!g_map_mgr_shared || !g_check_switch) return -1;
  mm = g_map_mgr_shared();
  if (!mm) return -1;
  return g_check_switch(mm, switch_no, 0) != 0;
#else
  if (!g_check_switch) return -1;
  return g_check_switch(NULL, switch_no, 0) == 0;
#endif
}

static int chest_disabled(void) {
  const char *dir;
  char path[640];
  size_t n;
  int len;
  if (g_disabled_cached >= 0) return g_disabled_cached;
  dir = exvkr_exvius_dir();
  if (!dir || !dir[0]) return 0;
  n = strlen(dir);
  if (dir[n - 1] == '/') len = snprintf(path, sizeof path, "%sdisable_minimap_chest", dir);
  else len = snprintf(path, sizeof path, "%s/disable_minimap_chest", dir);
  if (len < 0 || (size_t)len >= sizeof path) return 0;
  g_disabled_cached = exvkr_file_exists(path) ? 1 : 0;
  return g_disabled_cached;
}

static int switch_type_allowed(uint16_t type) {
  unsigned int delta = (unsigned int)type - SWITCH_TYPE_BASE;
  if (delta <= 11u && (((1u << delta) & SWITCH_TYPE_MASK) != 0u)) return 1;
  return (unsigned int)((uint16_t)(type - 0x1f4u)) < 2u;
}

static int domain_info(uint16_t domain, int *out_variant, chest_color3b *out_color) {
  if (!out_variant || !out_color || !switch_type_allowed(domain)) return 0;
  if (domain == 400 || domain == 401) {
    *out_variant = 0;
    out_color->r = 0;
    out_color->g = 255;
    out_color->b = 175;
    return 1;
  }
  if (domain == 500 || domain == 501) {
    *out_variant = 1;
    out_color->r = 255;
    out_color->g = 105;
    out_color->b = 180;
    return 1;
  }
  if (domain == 410 || domain == 411) {
    *out_variant = 2;
    out_color->r = 0;
    out_color->g = 220;
    out_color->b = 255;
    return 1;
  }
  return 0;
}

static int resolve_tid_state(int tid, int *out_variant, chest_color3b *out_color) {
  void *ft_list, *sw_list, *ft, *sw_mst;
  int open_switch, object_type, variant = 0;
  uint16_t domain;
  chest_color3b color;
  if (!out_variant || !out_color) return CHEST_NONE;
  if (!g_ft_list_shared || !g_dict_object_for_key) return CHEST_NONE;
  if (!g_switch_list_shared || !g_switch_object_for_key) return CHEST_NONE;
  ft_list = g_ft_list_shared();
  sw_list = g_switch_list_shared();
  if (!ft_list || !sw_list) return CHEST_NONE;
  ft = g_dict_object_for_key(ft_list, (long)tid);
  if (!ft) return CHEST_NONE;
  object_type = *(const int *)((const char *)ft + FT_OBJECT_TYPE_OFF);
  if (object_type == CHEST_OBJ_TYPE_EXCLUDED) return CHEST_NONE;
  open_switch = *(const int *)((const char *)ft + FT_OPEN_SWITCH_OFF);
  sw_mst = g_switch_object_for_key(sw_list, open_switch);
  if (!sw_mst) return CHEST_NONE;
  domain = *(const uint16_t *)((const char *)sw_mst + SWITCH_MST_TYPE_OFF);
  if (!domain_info(domain, &variant, &color)) return CHEST_NONE;
  {
    int unopened = check_chest_unopened(open_switch);
    if (unopened < 0) return CHEST_NONE;
    if (!unopened) return CHEST_OPENED;
  }
  *out_variant = variant;
  *out_color = color;
  return CHEST_UNOPENED;
}

static int resolve_page_state(const int *tids, int tid_count, int *out_variant,
                              chest_color3b *out_color) {
  int i, state = CHEST_NONE;
  if (out_variant) *out_variant = 0;
  if (!tids || tid_count <= 0) return CHEST_NONE;
  for (i = 0; i < tid_count; i++) {
    chest_color3b color;
    int variant = 0;
    int ts = resolve_tid_state(tids[i], &variant, &color);
    if (ts == CHEST_UNOPENED) {
      if (state != CHEST_UNOPENED) {
        state = CHEST_UNOPENED;
        if (out_variant) *out_variant = variant;
        if (out_color) *out_color = color;
      }
    } else if (ts == CHEST_OPENED && state == CHEST_NONE) {
      state = CHEST_OPENED;
    }
  }
  return state;
}

static void *event_cur_page(void *event) {
  void *cur;
  if (!event) return NULL;
  cur = *(void **)((const char *)event + EVT_CUR_PAGE_OFF);
  if (!cur || !*(void **)cur) return NULL;
  return cur;
}

static void *chest_event_sprite(void *event) {
  void **evt;
  chest_getter_fn get_sprite;
  if (!event) return NULL;
  evt = *(void ***)event;
  if (!evt) return NULL;
  get_sprite = (chest_getter_fn)evt[EVT_VTABLE_GET_SPRITE / sizeof(void *)];
  if (!get_sprite) return NULL;
  return get_sprite(event);
}

static int chest_restore_sprite_color(void *event) {
  void *sprite = chest_event_sprite(event);
  void **svt;
  chest_set_color_fn set_color;
  chest_color3b white;
  if (!sprite) return 0;
  svt = *(void ***)sprite;
  if (!svt) return 0;
  set_color = (chest_set_color_fn)svt[SPRITE_VTABLE_SET_COLOR / sizeof(void *)];
  if (!set_color) return 0;
  white.r = 255;
  white.g = 255;
  white.b = 255;
  set_color(sprite, &white);
  return 1;
}

static void chest_mark_tinted(void *map_data, void *event) {
  chest_cache_slot *s;
  g_any_tinted = 1;
  s = chest_find_slot(map_data, event);
  if (s) s->tinted = 1;
}

static void restore_tinted_for_map(void *map_data) {
  void *event_array, *inner, *data;
  void **events;
  int count, i;
  if (!g_any_tinted) return;
  if (map_data) {
    event_array = *(void **)((const char *)map_data + MAPDATA_EVENT_ARRAY_OFF);
    if (event_array) {
      inner = *(void **)((const char *)event_array + ARRAY_IMPL_OFF);
      if (inner) {
        count = *(const int *)((const char *)inner + ARRAY_IMPL_COUNT_OFF);
        if (count > 0 && count <= CHEST_MAX_EVENTS) {
          data = *(void **)((const char *)inner + ARRAY_IMPL_DATA_OFF);
          if (data) {
            events = (void **)data;
            for (i = 0; i < count; i++) {
              void *event = events[i];
              chest_cache_slot *s;
              if (!event) continue;
              s = chest_find_slot(map_data, event);
              if (!s || !s->tinted) continue;
              chest_restore_sprite_color(event);
              s->tinted = 0;
            }
          }
        }
      }
    }
  }
  for (i = 0; i < CHEST_CACHE_SLOTS; i++) {
    chest_cache_slot *s = &g_cache[i];
    if (s->used) s->tinted = 0;
  }
  g_any_tinted = 0;
}

static void *ensure_chest_texture(void) {
  uint8_t *buf;
  void *tex;
  chest_size sz;
  int v, y, x;
  if (g_chest_tex) return g_chest_tex;
  if (g_tex_failed) return NULL;
  if (!g_op_new || !g_tex2d_ctor || !g_tex2d_init_with_data || !g_tex2d_set_alias ||
      !g_ref_release) {
    g_tex_failed = 1;
    return NULL;
  }
#ifndef __APPLE__
  if (!g_vtm_add_data_tex) {
    g_tex_failed = 1;
    return NULL;
  }
#endif
  buf = (uint8_t *)malloc(CHEST_ATLAS_BYTES);
  if (!buf) {
    g_tex_failed = 1;
    return NULL;
  }
  memset(buf, 0, CHEST_ATLAS_BYTES);
  for (v = 0; v < 3; v++) {
    for (y = 0; y < CHEST_CELL_SIZE; y++) {
      for (x = 0; x < CHEST_CELL_SIZE; x++) {
        uint8_t packed = g_chest_icon_idx[v][y * 12 + (x >> 1)];
        uint8_t idx = (x & 1) ? (uint8_t)(packed >> 4) : (uint8_t)(packed & 0x0fu);
        size_t dst_off =
            ((size_t)y * (size_t)CHEST_ATLAS_W + (size_t)(v * CHEST_CELL_SIZE + x)) * 4u;
        memcpy(buf + dst_off, g_chest_icon_pal[v][idx], 4u);
      }
    }
  }
  tex = g_op_new(CHEST_TEX_ALLOC_SIZE);
  if (!tex) {
    free(buf);
    g_tex_failed = 1;
    return NULL;
  }
  g_tex2d_ctor(tex);
  sz.w = (float)CHEST_ATLAS_W;
  sz.h = (float)CHEST_ATLAS_H;
  if (!g_tex2d_init_with_data(tex, buf, (intptr_t)CHEST_ATLAS_BYTES, CHEST_PIXEL_FORMAT_RGBA8888,
                              CHEST_ATLAS_W, CHEST_ATLAS_H, &sz)) {
    g_ref_release(tex);
    free(buf);
    g_tex_failed = 1;
    return NULL;
  }
#ifndef __APPLE__
  /* Register VolatileTexture BEFORE setAliasTexParameters so EGL restore preserves GL_NEAREST. */
  g_vtm_add_data_tex(tex, buf, CHEST_ATLAS_BYTES, CHEST_PIXEL_FORMAT_RGBA8888, &sz);
  g_chest_tex_buf = buf;
#endif
  g_tex2d_set_alias(tex);
#ifdef __APPLE__
  free(buf);
#endif
  g_chest_tex = tex;
  return g_chest_tex;
}

static void *ensure_chest_batch(void *self) {
  void *sq_batch, *tex, *gl_shared, *layer, *batch;
  if (!self) return NULL;
  sq_batch = *(void *const *)((const char *)self + MGR_ICON_SOURCE_OFF);
  if (!sq_batch) return NULL;
  if (g_chest_batch) {
    if (node_get_parent(g_chest_batch) != NULL && sq_batch == g_last_square_batch) {
      return g_chest_batch;
    }
    chest_batch_teardown();
  }
  if (!g_sbn_create_with_tex || !g_game_sprite_init || !g_game_layer_shared ||
      !g_game_layer_get_layer || !g_ref_retain || !g_ref_release) {
    return NULL;
  }
  tex = ensure_chest_texture();
  if (!tex) return NULL;
  gl_shared = g_game_layer_shared();
  if (!gl_shared) return NULL;
  layer = g_game_layer_get_layer(gl_shared, GAME_LAYER_MINIMAP);
  if (!layer) return NULL;
  batch = g_sbn_create_with_tex(tex, (intptr_t)CHEST_ICON_SLOTS);
  if (!batch) return NULL;
  g_ref_retain(batch);
  if (!node_add_child_z(layer, batch, CHEST_BATCH_ZORDER)) {
    g_ref_release(batch);
    return NULL;
  }
  g_chest_batch = batch;
  g_last_square_batch = sq_batch;
  memset(g_icon_slots, 0, sizeof g_icon_slots);
  return g_chest_batch;
}

static int place_chest_icon(void *event, int variant, int i0, int i1, int i2, int i3, int i4,
                            int i5) {
  chest_rect rect;
  int cx, cy, i, free_idx = -1, stale_idx = -1;
  void *sp;
  if (!g_chest_batch || !g_chest_tex || !g_game_sprite_init || !event) return 0;
  if (variant < 0 || variant > 2) return 0;
  if (!event_get_hit_rect(event, &rect)) return 0;
  cx = (int)(((rect.x - (float)i0) * CHEST_SCALE + (float)i2 - (float)i4) +
             (rect.w * 0.5f) * CHEST_SCALE);
  cy = (int)(((rect.y - (float)i1) * CHEST_SCALE + (float)i3 - (float)i5) +
             (rect.h * 0.5f) * CHEST_SCALE);
  for (i = 0; i < CHEST_ICON_SLOTS; i++) {
    chest_icon_slot *slot = &g_icon_slots[i];
    if (slot->used && slot->event == event && slot->sprite) {
      if (slot->variant != variant) {
        if (!sprite_set_texture_rect(slot->sprite, (float)(variant * CHEST_CELL_SIZE), 0.0f,
                                     (float)CHEST_CELL_SIZE, (float)CHEST_CELL_SIZE)) {
          return 0;
        }
        slot->variant = variant;
      }
      if (!sprite_set_position(slot->sprite, (float)cx, (float)cy)) return 0;
      node_set_visible(slot->sprite, 1);
      slot->seen_frame = g_frame_seq;
      return 1;
    }
    if (!slot->used && free_idx < 0) free_idx = i;
    if (slot->used && slot->sprite &&
        (slot->seen_frame == 0u || (uint32_t)(g_frame_seq - slot->seen_frame) > 1u) &&
        stale_idx < 0) {
      stale_idx = i;
    }
  }
  if (free_idx < 0 && stale_idx >= 0) {
    chest_icon_slot *slot = &g_icon_slots[stale_idx];
    if (slot->variant != variant) {
      if (!sprite_set_texture_rect(slot->sprite, (float)(variant * CHEST_CELL_SIZE), 0.0f,
                                   (float)CHEST_CELL_SIZE, (float)CHEST_CELL_SIZE)) {
        return 0;
      }
      slot->variant = variant;
    }
    if (!sprite_set_position(slot->sprite, (float)cx, (float)cy)) return 0;
    node_set_visible(slot->sprite, 1);
    slot->event = event;
    slot->seen_frame = g_frame_seq;
    return 1;
  }
  if (free_idx < 0) return 0;
  sp = g_game_sprite_init(g_chest_tex);
  if (!sp) return 0;
  if (!sprite_set_anchor(sp, 0.5f, 0.5f) ||
      !sprite_set_texture_rect(sp, (float)(variant * CHEST_CELL_SIZE), 0.0f,
                               (float)CHEST_CELL_SIZE, (float)CHEST_CELL_SIZE) ||
      !sprite_set_position(sp, (float)cx, (float)cy) ||
      !node_add_child_z(g_chest_batch, sp, 1)) {
    return 0;
  }
  node_set_visible(sp, 1);
  g_icon_slots[free_idx].used = 1;
  g_icon_slots[free_idx].event = event;
  g_icon_slots[free_idx].sprite = sp;
  g_icon_slots[free_idx].variant = variant;
  g_icon_slots[free_idx].seen_frame = g_frame_seq;
  return 1;
}

static void hide_unseen_icon_slots(void) {
  int i;
  for (i = 0; i < CHEST_ICON_SLOTS; i++) {
    chest_icon_slot *slot = &g_icon_slots[i];
    if (slot->used && slot->sprite && slot->seen_frame != g_frame_seq) {
      node_set_visible(slot->sprite, 0);
    }
  }
}

static void apply_fallback_tint(void *map_data, void *event, int state,
                                const chest_color3b *color) {
  void *sprite = chest_event_sprite(event);
  void **svt;
  chest_set_u8_fn set_opacity;
  chest_set_color_fn set_color;
  if (!sprite) return;
  svt = *(void ***)sprite;
  if (!svt) return;
  set_opacity = (chest_set_u8_fn)svt[SPRITE_VTABLE_SET_OPACITY / sizeof(void *)];
  if (!set_opacity) return;
  set_color = (chest_set_color_fn)svt[SPRITE_VTABLE_SET_COLOR / sizeof(void *)];
  if (state == CHEST_UNOPENED) {
    if (set_color && color) {
      set_color(sprite, color);
      chest_mark_tinted(map_data, event);
    }
    set_opacity(sprite, (uint8_t)CHEST_VISIBLE_OPACITY);
  } else {
    set_opacity(sprite, 0u);
  }
}

static void restore_if_fallback_tinted(void *map_data, void *event) {
  chest_cache_slot *s = chest_find_slot(map_data, event);
  void *sprite;
  void **svt;
  chest_set_u8_fn set_opacity;
  if (!s || !s->tinted) return;
  chest_restore_sprite_color(event);
  s->tinted = 0;
  sprite = chest_event_sprite(event);
  if (!sprite) return;
  svt = *(void ***)sprite;
  if (!svt) return;
  set_opacity = (chest_set_u8_fn)svt[SPRITE_VTABLE_SET_OPACITY / sizeof(void *)];
  if (set_opacity) set_opacity(sprite, 0u);
}

static void minimap_chest_postprocess(void *self, void *map_data, int i0, int i1, int i2, int i3,
                                      int i4, int i5) {
  void *event_array, *inner, *data, *batch;
  void **events;
  int count, i;
  chest_resolve_syms();
  batch = ensure_chest_batch(self);
  if (batch) sbn_set_visible(batch, 1);
  g_frame_seq++;
  if (g_frame_seq == 0) {
    for (i = 0; i < CHEST_ICON_SLOTS; i++) g_icon_slots[i].seen_frame = 0;
    g_frame_seq = 1;
  }
  if (!map_data) {
    hide_unseen_icon_slots();
    return;
  }
  chest_cache_sync_map(map_data);
  event_array = *(void **)((const char *)map_data + MAPDATA_EVENT_ARRAY_OFF);
  if (!event_array) {
    hide_unseen_icon_slots();
    return;
  }
  inner = *(void **)((const char *)event_array + ARRAY_IMPL_OFF);
  if (!inner) {
    hide_unseen_icon_slots();
    return;
  }
  count = *(const int *)((const char *)inner + ARRAY_IMPL_COUNT_OFF);
  if (count <= 0 || count > CHEST_MAX_EVENTS) {
    hide_unseen_icon_slots();
    return;
  }
  data = *(void **)((const char *)inner + ARRAY_IMPL_DATA_OFF);
  if (!data) {
    hide_unseen_icon_slots();
    return;
  }
  events = (void **)data;
  for (i = 0; i < count; i++) {
    void *event = events[i], *cur_page;
    void **evt;
    int tids[CHEST_MAX_TIDS_PER_PAGE], tid_count = 0, overflow = 0, state, variant = 0;
    chest_color3b color;
    if (!event) continue;
    evt = *(void ***)event;
    if (!evt) continue;
    if (*(const int *)((const char *)event + EVT_EVENT_TYPE_OFF) != 2) continue;
    if ((*(const unsigned char *)((const char *)event + EVT_FLAG_ENABLE_OFF) & 1u) == 0) continue;
    if ((*(const unsigned char *)((const char *)event + EVT_FLAG_SUSPEND_OFF) & 1u) != 0) continue;
    if ((*(const unsigned char *)((const char *)event + EVT_FLAG_ICON_OFF) & 1u) == 0) continue;
    cur_page = event_cur_page(event);
    if (!cur_page) continue;
    if (chest_cache_get(map_data, cur_page, event, tids, CHEST_MAX_TIDS_PER_PAGE, &tid_count)) {
      state = resolve_page_state(tids, tid_count, &variant, &color);
    } else {
      scan_page_tids(cur_page, tids, CHEST_MAX_TIDS_PER_PAGE, &tid_count, &overflow, &state,
                     &variant, &color);
      if (!overflow) chest_cache_put(map_data, cur_page, event, tids, tid_count);
    }
    if (state == CHEST_NONE) {
      chest_cache_slot *s = chest_find_slot(map_data, event);
      if (s && s->tinted) {
        chest_restore_sprite_color(event);
        s->tinted = 0;
      }
      continue;
    }
    if (state == CHEST_UNOPENED) {
      if (batch && place_chest_icon(event, variant, i0, i1, i2, i3, i4, i5)) {
        restore_if_fallback_tinted(map_data, event);
      } else {
        apply_fallback_tint(map_data, event, CHEST_UNOPENED, &color);
      }
    } else {
      apply_fallback_tint(map_data, event, CHEST_OPENED, NULL);
    }
  }
  hide_unseen_icon_slots();
}

int exvkr_h_minimap_draw_event(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  void *map_data = (void *)(uintptr_t)c->x[1];
  int i0 = (int)(int32_t)c->x[2];
  int i1 = (int)(int32_t)c->x[3];
  int i2 = (int)(int32_t)c->x[4];
  int i3 = (int)(int32_t)c->x[5];
  int i4 = (int)(int32_t)c->x[6];
  int i5 = (int)(int32_t)c->x[7];
  int32_t mode;
  exvkr_call_orig(c, minimap_draw_event);
  if (chest_disabled()) {
    if (g_chest_batch) sbn_set_visible(g_chest_batch, 0);
    restore_tinted_for_map(map_data);
    return 1;
  }
  if (!self) {
    if (g_chest_batch) sbn_set_visible(g_chest_batch, 0);
    restore_tinted_for_map(map_data);
    return 1;
  }
  mode = *(const int32_t *)((const char *)self + MGR_MODE_OFF);
  if (mode != MGR_MODE_NORMAL && mode != MGR_MODE_ALL) {
    if (g_chest_batch) sbn_set_visible(g_chest_batch, 0);
    restore_tinted_for_map(map_data);
    return 1;
  }
  if (!*(void *const *)((const char *)self + MGR_BATCH_NODE_OFF) ||
      !*(void *const *)((const char *)self + MGR_ICON_SOURCE_OFF)) {
    if (g_chest_batch) sbn_set_visible(g_chest_batch, 0);
    restore_tinted_for_map(map_data);
    return 1;
  }
  minimap_chest_postprocess(self, map_data, i0, i1, i2, i3, i4, i5);
  return 1;
}

int exvkr_h_minimap_set_invisible(exvkr_ctx *c) {
  (void)c;
  if (g_chest_batch) sbn_set_visible(g_chest_batch, 0);
  return 0;
}

int exvkr_h_minimap_clear(exvkr_ctx *c) {
  (void)c;
  chest_batch_teardown();
  chest_cache_invalidate();
  g_disabled_cached = -1;
  return 0;
}
