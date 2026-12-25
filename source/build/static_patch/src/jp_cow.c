#include <dlfcn.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

#include "exvkr.h"
#include "jp_morale_logic.h" /* r7u64: pure morale helpers for the 940007 scene */
#include "exvkr_sites.h"

#ifndef __ANDROID__
#else
#include <android/log.h>
#endif

/* r7u43: also append every COW_LOG line to <files>/exvius/cow_s0.log so
   the s0/EXVKR_COW diagnostics survive the 256KiB logcat ring (r7u42
   lost them all). One backup generation (cow_s0.log.1) at 256KiB:
   when the file grows past the cap it is renamed over the backup and
   a fresh file starts. Each line is flushed by closing the file, so a
   crash keeps everything written up to the failure point. */
#define COW_S0_LOG_CAP (256 * 1024)

static void cow_log_line(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void cow_log_line(const char *fmt, ...) {
  char buf[1024];
  va_list ap;
  static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
  static char path[512];
  int n;
  va_start(ap, fmt);
  n = vsnprintf(buf, sizeof buf, fmt, ap);
  va_end(ap);
  if (n < 0) return;
  buf[sizeof buf - 1] = 0;
#ifdef __APPLE__
  exvkr_ios_log("%s", buf);
#else
  __android_log_print(ANDROID_LOG_INFO, "EXVKR_COW", "%s", buf);
#endif
  pthread_mutex_lock(&mu);
  if (!path[0]) {
    const char *dir = exvkr_exvius_dir();
    if (dir && dir[0]) snprintf(path, sizeof path, "%scow_s0.log", dir);
  }
  if (path[0]) {
    struct stat st;
    if (stat(path, &st) == 0 && st.st_size > COW_S0_LOG_CAP) {
      char bak[512];
      snprintf(bak, sizeof bak, "%s.1", path);
      rename(path, bak);
    }
    {
      FILE *fp = fopen(path, "a");
      if (fp) {
        fprintf(fp, "%s\n", buf);
        fclose(fp);
      }
    }
  }
  pthread_mutex_unlock(&mu);
}

#define COW_LOG(...) cow_log_line(__VA_ARGS__)

#define COW_SCENE_ID        940000
#define COW_EN_TOP_SCENE_ID 22496
#define COW_MANAGE_SCENE_ID 940002
#define COW_PARTY_SCENE_ID  940004
#define COW_REWARDS_SCENE_ID 940005
#define COW_DV_SCENE_ID     940006
/* r7u60 MEDIUM-1: morale-info scene gets its OWN id 940007 (r7u59 shared
   940006 with the DVR clone and discriminated via a pending flag; the
   flag and the shared dispatch are gone, so genuine DV entry can never
   be diverted into the morale scene or vice versa). */
#define COW_MORALE_SCENE_ID 940007
/* r7u65 M3-A: battle-result scene entered from MissionEndScene on CoW victory. */
#define COW_RESULT_SCENE_ID 940008
/* r7u71 M3-B: Fortuna reward select scene (3 candidates -> 4 storage
   slots -> finalize grant), entered from 940008 [다음] or resumed from
   screen 1 (940000) via cow_tfa_resume. */
#define COW_FORTUNA_SCENE_ID 940009
#define COW_TOP_TAG_PENDING_FORTUNA 940900
#define COW_PARTY_TYPE      8
#define COW_GATE_SCENE_ID   0x259
#define COW_BACK_TAG        (-2000)
#ifdef __APPLE__
#define COW_GAME_SCENE_SIZE 0x4e0
#define COW_GS_OFF_INITIALIZED 0x330
#define COW_GS_OFF_LOAD_FLAG 0x346
#define COW_GS_OFF_NOTICE_FLAG 0x351
#define COW_GS_OFF_RESUME_FLAGS 0x3b8
#define COW_GS_OFF_RESUME_TAIL 0x3c6
#else
#define COW_GAME_SCENE_SIZE 0x580
#define COW_GS_OFF_INITIALIZED 0x378
#define COW_GS_OFF_LOAD_FLAG 0x38e
#define COW_GS_OFF_NOTICE_FLAG 0x399
#define COW_GS_OFF_RESUME_FLAGS 0x400
#define COW_GS_OFF_RESUME_TAIL 0x40e
#endif
#define COW_VTABLE_PTRS     279
#define COW_PATH_CAP        384

typedef union {
  uint64_t u[3];
  char raw[24];
} cow_str;

static int cow_str_make(cow_str *s, const char *v) {
  size_t n = 0;
  const char *d;
  const char *src = v ? v : "";
  exvkr_str_init(s->raw, src);
  d = exvkr_str_data(s->raw, &n);
  if (!d || n != strlen(src)) {
    exvkr_str_destroy(s->raw);
    return 0;
  }
  return 1;
}

static void cow_str_free(cow_str *s) { exvkr_str_destroy(s->raw); }

/* Selected screen-2 (Manage Difficulty) challenge (gambit) option ids,
   forwarded in the screen-4 cow_rfm4: request. Single translation-unit
   state shared with jp_cow_rfm.inc / jp_cow_md_c.inc; the carved EN scene
   updates it through exvkr_cow_set_sel_ids(). */
static int32_t g_cow_sel_gambit_ids[16];
static int g_cow_sel_gambit_cnt = 0;
static int g_cow_sel_area = 0;

static int cow_format_sel_gambit_ids(char *buf, size_t cap) {
  size_t used = 0;
  int i, n;
  if (!buf || cap == 0) return 0;
  buf[0] = '\0';
  n = g_cow_sel_gambit_cnt;
  if (n < 0) n = 0;
  if (n > 16) n = 16;
  for (i = 0; i < n; i++) {
    char item[24];
    int len = snprintf(item, sizeof item, "%s%d", i ? "," : "", (int)g_cow_sel_gambit_ids[i]);
    if (len < 0 || (size_t)len >= sizeof item) break;
    if (used + (size_t)len >= cap) break;
    memcpy(buf + used, item, (size_t)len);
    used += (size_t)len;
    buf[used] = '\0';
  }
  return (int)used;
}

int exvkr_cow_get_sel_ids(int32_t *out, int cap) {
  int n = g_cow_sel_gambit_cnt;
  int i, cnt;
  if (n < 0) n = 0;
  if (n > 16) n = 16;
  if (!out || cap <= 0) return 0;
  cnt = n < cap ? n : cap;
  for (i = 0; i < cnt; i++) out[i] = g_cow_sel_gambit_ids[i];
  return cnt;
}

#ifdef __ANDROID__
#define COW_OFF_BIND_CPK          0x15dc78c
#define COW_OFF_MGR_GET           0x15a246c
#define COW_OFF_IS_EXIST          0x15ddafc
#define COW_OFF_LOADER_SYNC       0x15dc894
#define COW_OFF_LOADER_TEX        0x15a2794
#define COW_OFF_LOADER_CSV        0x15a27c4
#define COW_OFF_LAYOUT_CACHE_LIST 0x3e0

static const uint32_t COW_W_BIND[] = {0xd101c3ff, 0xf9001bf7, 0xa90457f6, 0xa9054ff4, 0xa9067bfd, 0x910183fd,
                                      0xd53bd056};
static const uint32_t COW_W_MGR[] = {0xa9bf7bfd, 0x910003fd, 0xf000c6e8, 0x9118a108, 0x8dffd08, 0x360000a8,
                                     0xf000c6e0};
static const uint32_t COW_W_EXIST[] = {0xa9be4ff4, 0xa9017bfd, 0x910043fd, 0xaa0103f3, 0xaa0003f4, 0x97ffe159};
static const uint32_t COW_W_SYNC[] = {0xa9be4ff4, 0xa9017bfd, 0x910043fd, 0xf9401414, 0x9100c013, 0xeb13029f};
static const uint32_t COW_W_TEX[] = {0xf9400000, 0x39400029, 0xf940082a, 0xf9400008,
                                     0x7200013f, 0x9a811541, 0xf9401902, 0xd61f0040};
static const uint32_t COW_W_CSV[] = {0xf9400000, 0x1400ec98};
#else
#define COW_OFF_LOADER_TEX 0x7bd2c
#define COW_OFF_LOADER_CSV 0x7bd5c
#define COW_OFF_LAYOUT_CACHE_LIST 0x398
#define COW_CRI_SYM_BIND          "_exvkr:cri:PR_OFF_BIND_CPK"
#define COW_CRI_SYM_MGR           "_exvkr:cri:PR_OFF_MGR_GET"
#define COW_CRI_SYM_EXIST         "_exvkr:cri:PR_OFF_IS_EXIST"
#define COW_CRI_SYM_SYNC          "_exvkr:cri:PR_OFF_LOADER_SYNC"
#endif

typedef void *(*cow_new_fn)(size_t);
typedef void (*cow_ctor_fn)(void *);
typedef void *(*cow_shared_fn)(void);
typedef void *(*cow_loader_obj_fn)(void *, const void *);
typedef void (*cow_bind_cpk_fn)(void *, const void *, int);
typedef void (*cow_sync_fn)(void *);
typedef uint8_t (*cow_is_exist_fn)(void *, const char *);
typedef void (*cow_change_scene_id_fn)(void *, int);
typedef void (*cow_load_disp_layout_fn)(void *, const void *, void *);
typedef void (*cow_load_layout_fn)(void *, const void *, const void *, void *);
typedef void *(*cow_get_lc_list_fn)(void *);
typedef void *(*cow_lc_get_obj_fn)(void *, const void *);
typedef float (*cow_lc_getf_fn)(void *);
typedef int (*cow_lc_geti_fn)(void *);
typedef void (*cow_add_search_path_fn)(void *, const void *, int);
typedef void (*cow_sfc_add_fn)(void *, const void *);
typedef void *(*cow_sfc_frame_fn)(void *, const void *);
typedef void *(*cow_bmfont_fn)(const void *, const void *, const int *, int, const float *);
typedef void *(*cow_ss_create_fn)(void *);
typedef void *(*cow_rm_get_data_fn)(void *, const void *);
typedef void (*cow_ss_set_data_fn)(void *, const void *);
typedef void (*cow_set_base_layer_fn)(void *, int);
typedef void (*cow_set_subheader_fn)(void *, const void *);
typedef int (*cow_is_touch_btn_fn)(void *, int, void *);
typedef void *(*cow_sprite_frame_fn)(const void *);
typedef void (*cow_node_pos_fn)(void *, float, float);
typedef void (*cow_node_add_z_fn)(void *, void *, int);

static cow_new_fn p_znew;
static void (*p_zdel)(void *);
static void (*p_gs_dtor)(void *);
static cow_ctor_fn p_gs_ctor;
static void **p_gs_vtable;
static cow_change_scene_id_fn p_change_scene_id;

static cow_shared_fn p_mgr_get;
static cow_bind_cpk_fn p_bind_cpk;
static cow_is_exist_fn p_is_exist;
static cow_sync_fn p_loader_sync;
static cow_loader_obj_fn p_loader_tex, p_loader_csv;
static int g_cri_state;
static int g_cow_cpk_ready;

static int cow_rfm_available(void);
int exvkr_cow_md_c_ready(void);
void *exvkr_cow_new_manage_difficulty(void);
#ifndef __APPLE__
__attribute__((weak)) void exvkr_cow_md_forget(void *scene);
#endif

static int cow_scene_available(int scene_id) {
  if (scene_id == COW_MANAGE_SCENE_ID) {
#ifdef __APPLE__
    return exvkr_cow_md_c_ready();
#else
    return exvkr_cow_md_c_ready() || exvkr_cow_fn("_ZN24TfaManageDifficultySceneC1Ev") != NULL;
#endif
  }
  if (scene_id == COW_PARTY_SCENE_ID) return cow_rfm_available();
  if (scene_id == COW_SCENE_ID) return p_change_scene_id != NULL;
  return 0;
}

static cow_load_disp_layout_fn p_load_disp_layout;
static cow_load_layout_fn p_load_layout;
static cow_get_lc_list_fn p_get_lc_list;
static cow_lc_get_obj_fn p_lc_get_obj;
static cow_lc_getf_fn p_lc_x, p_lc_y, p_lc_w, p_lc_h;
static cow_lc_geti_fn p_lc_fs;

static cow_shared_fn p_fu_inst;
static cow_add_search_path_fn p_fu_add_sp;

static cow_set_base_layer_fn p_set_base_layer;
static cow_set_subheader_fn p_set_subheader;
static cow_is_touch_btn_fn p_is_touch_btn;
static cow_node_pos_fn p_node_pos;
static cow_node_add_z_fn p_node_add_z;

static volatile int g_cow_pending_area;
static volatile int g_cow_busy;
static void *g_cow_vtable[COW_VTABLE_PTRS];
static int g_cow_vtable_ready;

static int cow_cri_ready(void) {
  if (g_cri_state) return g_cri_state > 0;
  g_cri_state = -1;
#ifndef __ANDROID__
  p_bind_cpk = (cow_bind_cpk_fn)exvkr_sym(COW_CRI_SYM_BIND);
  p_mgr_get = (cow_shared_fn)exvkr_sym(COW_CRI_SYM_MGR);
  p_is_exist = (cow_is_exist_fn)exvkr_sym(COW_CRI_SYM_EXIST);
  p_loader_sync = (cow_sync_fn)exvkr_sym(COW_CRI_SYM_SYNC);
  p_loader_tex = (cow_loader_obj_fn)EXVKR_PTR(COW_OFF_LOADER_TEX);
  p_loader_csv = (cow_loader_obj_fn)EXVKR_PTR(COW_OFF_LOADER_CSV);
  if (!p_bind_cpk || !p_mgr_get || !p_is_exist || !p_loader_sync) {
    COW_LOG("cri_ready: iOS CriFileLoader helper unresolved");
    return 0;
  }
  g_cri_state = 1;
  return 1;
#else
  if (memcmp(EXVKR_PTR(COW_OFF_BIND_CPK), COW_W_BIND, sizeof COW_W_BIND) != 0 ||
      memcmp(EXVKR_PTR(COW_OFF_MGR_GET), COW_W_MGR, sizeof COW_W_MGR) != 0 ||
      memcmp(EXVKR_PTR(COW_OFF_IS_EXIST), COW_W_EXIST, sizeof COW_W_EXIST) != 0 ||
      memcmp(EXVKR_PTR(COW_OFF_LOADER_SYNC), COW_W_SYNC, sizeof COW_W_SYNC) != 0 ||
      memcmp(EXVKR_PTR(COW_OFF_LOADER_TEX), COW_W_TEX, sizeof COW_W_TEX) != 0 ||
      memcmp(EXVKR_PTR(COW_OFF_LOADER_CSV), COW_W_CSV, sizeof COW_W_CSV) != 0) {
    COW_LOG("0-2 ANCHOR MISMATCH (CriFileLoader local offsets)");
    return 0;
  }
  p_bind_cpk = (cow_bind_cpk_fn)EXVKR_PTR(COW_OFF_BIND_CPK);
  p_mgr_get = (cow_shared_fn)EXVKR_PTR(COW_OFF_MGR_GET);
  p_is_exist = (cow_is_exist_fn)EXVKR_PTR(COW_OFF_IS_EXIST);
  p_loader_sync = (cow_sync_fn)EXVKR_PTR(COW_OFF_LOADER_SYNC);
  p_loader_tex = (cow_loader_obj_fn)EXVKR_PTR(COW_OFF_LOADER_TEX);
  p_loader_csv = (cow_loader_obj_fn)EXVKR_PTR(COW_OFF_LOADER_CSV);
  g_cri_state = 1;
  return 1;
#endif
}

static void *cow_cri_loader(void) {
  void *holder;
  if (!p_mgr_get) return NULL;
  holder = p_mgr_get();
  return holder ? *(void **)holder : NULL;
}

static int cow_bind_cpk(void *loader, const char *path) {
  cow_str s;
  if (!loader || !path || !p_bind_cpk) return 0;
  if (!cow_str_make(&s, path)) {
    COW_LOG("0-2 std::string init failed for %s", path);
    return 0;
  }
  p_bind_cpk(loader, s.raw, 2);
  cow_str_free(&s);
  return 1;
}

static void cow_resolve_syms(void) {
  if (!p_change_scene_id)
    p_change_scene_id = (cow_change_scene_id_fn)exvkr_sym("_ZN9GameScene22changeSceneWithSceneIDEi");
  if (!p_load_disp_layout)
    p_load_disp_layout = (cow_load_disp_layout_fn)exvkr_sym(
        "_ZN9GameScene28loadDispLayoutFromFileLoaderERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEP13CriFileLoader");
  if (!p_load_layout)
    p_load_layout = (cow_load_layout_fn)exvkr_sym(
        "_ZN9GameScene24loadLayoutFromFileLoaderERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEES8_P13CriFileLoader");
  if (!p_get_lc_list) p_get_lc_list = (cow_get_lc_list_fn)exvkr_sym("_ZN9GameScene18getLayoutCacheListEv");
  if (!p_lc_get_obj)
    p_lc_get_obj = (cow_lc_get_obj_fn)exvkr_sym(
        "_ZN15LayoutCacheList9getObjectERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  if (!p_lc_x) p_lc_x = (cow_lc_getf_fn)exvkr_sym("_ZN11LayoutCache4getXEv");
  if (!p_lc_y) p_lc_y = (cow_lc_getf_fn)exvkr_sym("_ZN11LayoutCache4getYEv");
  if (!p_lc_w) p_lc_w = (cow_lc_getf_fn)exvkr_sym("_ZN11LayoutCache8getWidthEv");
  if (!p_lc_h) p_lc_h = (cow_lc_getf_fn)exvkr_sym("_ZN11LayoutCache9getHeightEv");
  if (!p_lc_fs) p_lc_fs = (cow_lc_geti_fn)exvkr_sym("_ZN11LayoutCache11getFontSizeEv");

  if (!p_fu_inst) p_fu_inst = (cow_shared_fn)exvkr_sym("_ZN7cocos2d9FileUtils11getInstanceEv");
  if (!p_fu_add_sp)
    p_fu_add_sp = (cow_add_search_path_fn)exvkr_sym(
        "_ZN7cocos2d9FileUtils13addSearchPathERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEEb");

  if (!p_set_base_layer) p_set_base_layer = (cow_set_base_layer_fn)exvkr_sym("_ZN9GameScene12setBaseLayerEi");
  if (!p_set_subheader)
    p_set_subheader = (cow_set_subheader_fn)exvkr_sym(
        "_ZN9GameScene15setSubHeaderNewENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  if (!p_is_touch_btn)
    p_is_touch_btn = (cow_is_touch_btn_fn)exvkr_sym("_ZN9GameScene13isTouchButtonEiPN7cocos2d5TouchE");
  if (!p_node_pos) p_node_pos = (cow_node_pos_fn)exvkr_sym("_ZN7cocos2d4Node11setPositionEff");
  if (!p_node_add_z) p_node_add_z = (cow_node_add_z_fn)exvkr_sym("_ZN7cocos2d4Node8addChildEPS0_i");
}


typedef struct {
  float x, y;
} cow_vec2;

typedef void *(*cow_batch_ldr_fn)(const void *, void *, int, int, unsigned);
typedef void *(*cow_batch_fn)(const void *, int, int, unsigned);
typedef void *(*cow_spr_name_fn)(void *, const void *, float, float, float, float, int, const cow_vec2 *);
typedef void *(*cow_spr_key_fn)(const void *, void *, int);
typedef void *(*cow_spr_frame_fn)(void *, const void *, float, float, int, const cow_vec2 *);
typedef void *(*cow_spr_name_layer_fn)(const void *, int, float, float, int);
typedef void *(*cow_spr_img_fn)(const char *, int, float, float, float, float, int, const cow_vec2 *);
typedef void *(*cow_gs_frame_fn)(const void *);
typedef void *(*cow_btn_batch_fn)(void *, int, float, float, int, void *, void *, void *, void *, unsigned short);
typedef void *(*cow_btn_nobatch_top_fn)(void *, int, float, float, int, void *, void *, void *, void *);
typedef void *(*cow_btn_change_fn)(int, float, float, int, void *, void *, int, uint8_t);
typedef void (*cow_add_btn_fn)(void *, void *, unsigned short);
typedef void *(*cow_label_fix_fn)(int, const void *, float, float, float, float, const char *, const void *, int, int,
                                  int, int, uint8_t);
typedef void *(*cow_label_key_fn)(const void *, int, const void *, const char *, const void *, int, int, uint8_t, int,
                                  uint8_t, int);
typedef void *(*cow_bmp_label_fn)(int, int, const void *, float, float, float, float, float, const cow_vec2 *, int);
typedef const void *(*cow_lc_image_fn)(const void *);
typedef int (*cow_str_width_fn)(void *);
typedef void (*cow_set_size_fn)(void *, float, float);
typedef void (*cow_subheader_fn)(void *, void *, float, float, int, int, uint8_t, uint8_t);
typedef void (*cow_self_fn)(void *);
typedef void (*cow_self_f_fn)(void *, float);
typedef void (*cow_self_b_fn)(void *, uint8_t);
typedef void (*cow_play_bgm_fn)(void *, const void *);
typedef void (*cow_group_bind_fn)(const char *);
typedef void (*cow_sheet_fn)(void *, const void *, const void *);
typedef const void *(*cow_get_text_fn)(void *, const void *);
typedef void (*cow_node_add_fn)(void *, void *);
typedef int (*cow_get_layer_fn)(void *, int);
typedef void (*cow_touch_fn)(void *, void *, void *);

static cow_batch_ldr_fn p_batch_ldr;
static cow_batch_fn p_batch;
static cow_spr_name_fn p_spr_name;
static cow_spr_key_fn p_spr_key;
static cow_spr_frame_fn p_spr_frame;
static cow_spr_name_layer_fn p_spr_name_layer;
static cow_spr_img_fn p_spr_img;
static cow_gs_frame_fn p_gs_frame;
static cow_btn_batch_fn p_btn_batch;
static cow_btn_nobatch_top_fn p_top_btn_nobatch;
static cow_btn_change_fn p_btn_change;
static cow_add_btn_fn p_add_btn;
static cow_label_fix_fn p_label_fix;
static cow_label_key_fn p_label_key;
static cow_bmp_label_fn p_bmp_label;
static void *p_get_point;
static cow_lc_image_fn p_lc_image;
static cow_str_width_fn p_str_width;
static cow_set_size_fn p_set_size;
static cow_subheader_fn p_subheader;
static cow_self_fn p_set_header, p_layer_clear;
static cow_self_f_fn p_slide_in_header, p_slide_out_header, p_slide_out_footer;
static cow_self_b_fn p_play_ok_se, p_play_cancel_se;
static cow_shared_fn p_sound_shared, p_layer_shared;
static unsigned int (*p_play_system_se)(void *, int);
static void (*p_stop_se)(void *);
static void (*p_stop_se_id)(void *, unsigned int);
static void (*p_group_bind_sync)(const char *);
static void *(*p_bdl_shared)(void);
static void *(*p_bdl_add_anime)(void *, const void *, int, float, float, int, uint8_t, uint8_t);
static void (*p_bdl_remove_anime)(void *, void *);
static uint8_t (*p_bdl_exist)(void *, void *);
static uint8_t (*p_bmb_end_flg)(void *);
static void (*p_ref_retain)(void *);
static void (*p_ref_release)(void *);
static void (*p_gs_set_scrollbar)(void *, int, int, float, float, float, float, float, uint8_t, uint8_t);
static void (*p_gs_rm_scrollbar)(void *, int);
static uint8_t (*p_gs_touch_scrl_began)(void *, void *, void *, int);
static uint8_t (*p_gs_touch_scrl_moved)(void *, void *, void *, int);
static uint8_t (*p_gs_touch_scrl_ended)(void *, void *, void *, int);
static void *(*p_gs_set_mask_layer)(void *, int, float, float, float, float, int);
static void (*p_gs_rm_mask_layer)(void *, int);
static void (*p_gs_rm_mask_all)(void *);
static void *(*p_gl_get_layer)(void *, int);
static float (*p_gl_get_offset_y)(void *);
static void (*p_sl_set_clip)(void *, float, float, float, float);
static void (*p_sl_set_scrl_area)(void *, float, float, float, float);
/* Non-trivial cocos2d::Vec2 passes via x1 pointer and callee clamps [x1] in place */
static void (*p_sl_set_scroll_pos)(void *, cow_vec2 *, uint8_t, uint8_t);
static void (*p_sl_clear_clip)(void *);
static void (*p_sl_set_offset)(void *, float, float);
static void (*p_sl_init_scrl)(void *);
static void (*p_draw_sys_window)(int, float, float, float, float);
static void *(*p_fill_rect)(int, float, float, float, float, const void *, int, int, int);
static void *(*p_label_multi)(int, const void *, float, float, float, float, const char *, const void *, int, int, int,
                              uint8_t, int, uint8_t, int);
static void (*p_node_set_opacity)(void *, uint8_t);
static void (*p_node_set_vis)(void *, uint8_t);
static void (*p_finish_lbl_spr)(void *, float, float, float, float);
static void (*p_finish_lbl_bmp)(void *, float, float, float, float);
static void (*p_bmp_update_str)(void *, const void *);
static void (*p_bmp_stop_anime)(void *);
static void *(*p_cc_scale_to)(float, float);
static void *(*p_cc_ease_out)(void *, float);
static void *(*p_cc_hide)(void);
static void *(*p_cc_seq)(void *, ...);
static void (*p_node_stop_actions)(void *);
static void *(*p_node_run_action)(void *, void *);
static void *(*p_user_state_shared)(void);
static void *(*p_nonstop_list)(void *);
static void (*p_arr_add_obj)(void *, void *);
static void (*p_arr_remove_obj)(void *, void *, uint8_t);
static void (*p_gs_slide_in_right)(void *, int, float, float);
static void *(*p_sl_get_scrollbar)(void *);
static void (*p_sb_set_vis)(void *, uint8_t);
static void (*p_sb_set_val)(void *, float);
static void (*p_sb_update)(void *);
static int (*p_cu_win_w)(void);
static int (*p_cu_win_h)(void);
static int (*p_cu_contents_top)(void);
static int (*p_cu_canvas_h)(void);
static int (*p_bs_screen_w)(void);
static int (*p_bs_screen_h)(void);
static void *(*p_dmg_log_shared)(void);
static int (*p_dmg_log_count)(void *);
static void *(*p_dmg_log_at)(void *, int);
static int64_t (*p_dmg_entry_dmg)(void *);
static void *(*p_uui_shared)(void);
static void *(*p_uui_by_id)(void *, const void *);
static void *(*p_uib_get_mst)(void *);
static const void *(*p_umst_get_name)(const void *);
static void (*p_layer_add)(void *, int, int, void *);
static void (*p_layer_remove)(void *, int, void *);
static void *(*p_img_key)(const char *, const void *, int, int);
static cow_play_bgm_fn p_play_bgm;
static cow_group_bind_fn p_group_bind;
static cow_get_text_fn p_get_text;
static cow_get_layer_fn p_get_layer_id;
static const cow_vec2 cow_anchor_top_left = {0.0f, 1.0f};
static const cow_vec2 cow_anchor_middle = {0.5f, 0.5f};
static const cow_vec2 cow_anchor_middle_left = {0.0f, 0.5f};
static const cow_vec2 cow_anchor_middle_right = {1.0f, 0.5f};
static const cow_vec2 cow_anchor_top_right = {1.0f, 1.0f};
static const cow_vec2 cow_anchor_bottom_right = {1.0f, 0.0f};
static const cow_vec2 cow_anchor_middle_top = {0.5f, 1.0f};
static const cow_vec2 cow_anchor_bottom_left = {0.0f, 0.0f};
static const uint8_t cow_color_white[3] = {255, 255, 255};
static const cow_vec2 *const a_top_left = &cow_anchor_top_left;
static const cow_vec2 *const a_middle = &cow_anchor_middle;
static const cow_vec2 *const a_middle_left = &cow_anchor_middle_left;
static const cow_vec2 *const a_middle_right = &cow_anchor_middle_right;
static const cow_vec2 *const a_top_right = &cow_anchor_top_right;
static const cow_vec2 *const a_bottom_right = &cow_anchor_bottom_right;
static const cow_vec2 *const a_middle_top = &cow_anchor_middle_top;
static const cow_vec2 *const a_bottom_left = &cow_anchor_bottom_left;
static const void *const c_white = cow_color_white;
static const uint8_t c_orange[3] = {255, 165, 0}, c_yellow[3] = {255, 255, 0};
static const uint8_t c_sky[3] = {135, 206, 235}; /* r7u64: player-advantage passive line */
static const uint8_t c_green[3] = {140, 240, 80};
typedef struct {
  uint64_t u[3];
} cow_sret;
static cow_shared_fn p_mission_list;
static void *(*p_mission_get)(void *, int);
// MissionMst::getMissionName() const returns `const std::string&` (pointer in x0), not sret by value.
static const void *(*p_mission_name)(const void *);
static cow_sret (*p_dmg_entry_uid)(void *);

#ifdef __ANDROID__
#define COW_OFF_SHEET_LOAD 0x15a27b4
static const uint32_t COW_W_SHEET[] = {0xf9400000, 0x1400ec06};
#endif
static cow_sheet_fn p_sheet_load;

#define COW_FONT "font/TT_RodinCattleya-B.ttf"
#define COW_SLOT(off) (2 + (off) / 8)

static volatile int g_cow_area;
static exvkr_json *g_top;

#define S(name, sym) \
  if (!(name)) *(void **)&(name) = exvkr_sym(sym)

static void cow_top_resolve(void) {
  S(p_batch_ldr, "_ZN11LayoutUtils26getOrCreateSpriteBatchNodeERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_"
                 "9allocatorIcEEEEP13CriFileLoaderiij");
  S(p_batch, "_ZN11LayoutUtils26getOrCreateSpriteBatchNodeERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_"
             "9allocatorIcEEEEiij");
  S(p_spr_name, "_ZN11LayoutUtils33createGameSpriteBySpriteFrameNameEPN7cocos2d15SpriteBatchNodeERKNSt6__ndk112basic_"
                "stringIcNS3_11char_traitsIcEENS3_9allocatorIcEEEEffffiRKNS0_4Vec2E");
  S(p_spr_key, "_ZN11LayoutUtils33createGameSpriteBySpriteFrameNameERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_"
               "9allocatorIcEEEEPN7cocos2d15SpriteBatchNodeEi");
  S(p_spr_frame, "_ZN11LayoutUtils29createGameSpriteBySpriteFrameEPN7cocos2d15SpriteBatchNodeERKNSt6__ndk112basic_"
                 "stringIcNS3_11char_traitsIcEENS3_9allocatorIcEEEEffiRKNS0_4Vec2E");
  S(p_spr_name_layer, "_ZN11LayoutUtils33createGameSpriteBySpriteFrameNameERKNSt6__ndk112basic_stringIcNS0_11char_"
                      "traitsIcEENS0_9allocatorIcEEEEiffi");
  S(p_spr_img, "_ZN11LayoutUtils23createGameSpriteByImageEPKciffffiRKN7cocos2d4Vec2E");
  S(p_gs_frame, "_ZN10GameSprite25createWithSpriteFrameNameERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_"
                "9allocatorIcEEEE");
  S(p_btn_batch, "_ZN9GameScene30createSpriteButtonForBatchNodeEiffiP10GameSpriteS1_S1_S1_t");
  S(p_btn_change, "_ZN12SpriteButton19initForChangeSpriteEiffiP10GameSpriteS1_ib");
  S(p_add_btn, "_ZN9GameScene19addSpriteButtonListEP12SpriteButtont");
  S(p_label_fix, "_ZN11LayoutUtils37createStringLabelListWithFixWidthSizeEiRKNSt6__ndk112basic_stringIcNS0_11char_"
                 "traitsIcEENS0_9allocatorIcEEEEffffPKcRKN7cocos2d7Color3BEiiiib");
  S(p_label_key, "_ZN11LayoutUtils21createStringLabelListERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_"
                 "9allocatorIcEEEEiS8_PKcRKN7cocos2d7Color3BEiibibi");
  S(p_bmp_label, "_ZN11LayoutUtils19createBitmapLabelExEiiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_"
                 "9allocatorIcEEEEfffffRKN7cocos2d4Vec2Ei");
  S(p_get_point, "_ZN11LayoutCache8getPointERKN7cocos2d4Vec2E");
  S(p_lc_image, "_ZNK11LayoutCache12getImageFileEv");
  S(p_str_width, "_ZN15StringLabelList14getStringWidthEv");
  S(p_set_size, "_ZN10GameSprite7setSizeEff");
  S(p_subheader, "_ZN9GameScene12setSubHeaderENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEffiibb");
  S(p_set_header, "_ZN9GameScene9setHeaderEv");
  S(p_slide_in_header, "_ZN9GameScene13slideInHeaderEf");
  S(p_slide_out_header, "_ZN9GameScene14slideOutHeaderEf");
  S(p_slide_out_footer, "_ZN9GameScene14slideOutFooterEf");
  S(p_play_ok_se, "_ZN9GameScene8playOkSeEb");
  S(p_play_cancel_se, "_ZN9GameScene12playCancelSeEb");
  S(p_layer_shared, "_ZN9GameLayer6sharedEv");
  S(p_layer_clear, "_ZN9GameLayer9clearWorkEv");
  S(p_layer_add, "_ZN9GameLayer8addChildEiiPN7cocos2d4NodeE");
  S(p_layer_remove, "_ZN9GameLayer11removeChildEiPN7cocos2d4NodeE");
  S(p_gl_get_layer, "_ZN9GameLayer8getLayerEi");
  S(p_gl_get_offset_y, "_ZN9GameLayer10getOffsetYEv");
  S(p_img_key, "_ZN11LayoutUtils23createGameSpriteByImageEPKcRKNSt6__ndk112basic_stringIcNS2_11char_traitsIcEENS2_"
               "9allocatorIcEEEEii");
  S(p_sound_shared, "_ZN16LapisSoundPlayer6sharedEv");
  S(p_play_bgm, "_ZN16LapisSoundPlayer7playBgmERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  S(p_play_system_se, "_ZN16LapisSoundPlayer12playSystemSeEi");
  S(p_stop_se, "_ZN16LapisSoundPlayer6stopSeEv");
  S(p_stop_se_id, "_ZN16LapisSoundPlayer6stopSeEj");
  S(p_group_bind, "_ZN8CriUtils17groupBindCpkAsyncEPKc");
  S(p_group_bind_sync, "_ZN8CriUtils12groupBindCpkEPKc");
  S(p_bdl_shared, "_ZN16BishamonDataList6sharedEv");
  S(p_bdl_add_anime, "_ZN16BishamonDataList8addAnimeENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiffibb");
  S(p_bdl_remove_anime, "_ZN16BishamonDataList11removeAnimeEP12BishamonData");
  S(p_bdl_exist, "_ZN16BishamonDataList5existEP12BishamonData");
  S(p_bmb_end_flg, "_ZN12BishamonData9getEndFlgEv");
  S(p_ref_retain, "_ZN7cocos2d3Ref6retainEv");
  S(p_ref_release, "_ZN7cocos2d3Ref7releaseEv");
  S(p_gs_set_scrollbar, "_ZN9GameScene12setScrollBarEiifffffbb");
  S(p_gs_rm_scrollbar, "_ZN9GameScene15removeScrollBarEi");
  S(p_gs_touch_scrl_began, "_ZN9GameScene14touchScrlBeganEPN7cocos2d5TouchEPNS0_5EventEi");
  S(p_gs_touch_scrl_moved, "_ZN9GameScene14touchScrlMovedEPN7cocos2d5TouchEPNS0_5EventEi");
  S(p_gs_touch_scrl_ended, "_ZN9GameScene14touchScrlEndedEPN7cocos2d5TouchEPNS0_5EventEi");
  S(p_gs_set_mask_layer, "_ZN9GameScene7setMaskEiffffi");
  S(p_gs_rm_mask_layer, "_ZN9GameScene10removeMaskEi");
  S(p_gs_rm_mask_all, "_ZN9GameScene10removeMaskEv");
  S(p_sl_set_clip, "_ZN9ScrlLayer7setClipEffff");
  S(p_sl_set_scrl_area, "_ZN9ScrlLayer11setScrlAreaEffff");
  S(p_sl_set_scroll_pos, "_ZN9ScrlLayer17setScrollPositionEN7cocos2d4Vec2Ebb");
  S(p_sl_clear_clip, "_ZN9ScrlLayer9clearClipEv");
  S(p_sl_set_offset, "_ZN9ScrlLayer9setOffsetEff");
  S(p_sl_init_scrl, "_ZN9ScrlLayer8initScrlEv");
  S(p_draw_sys_window, "_ZN12GraphicUtils16drawSystemWindowEiffff");
  S(p_fill_rect, "_ZN12GraphicUtils8fillRectEiffffRKN7cocos2d7Color3BEiib");
  S(p_label_multi, "_ZN11LayoutUtils21createStringLabelListEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_"
                   "9allocatorIcEEEEffffPKcRKN7cocos2d7Color3BEiiibibi");
  S(p_node_set_opacity, "_ZN7cocos2d4Node10setOpacityEh");
  S(p_node_set_vis, "_ZN7cocos2d4Node10setVisibleEb");
  S(p_finish_lbl_spr, "_ZN9GameUtils20setFinishLabelActionEP10GameSpriteffff");
  S(p_finish_lbl_bmp, "_ZN9GameUtils20setFinishLabelActionEP13BitmapLabelExffff");
  S(p_bmp_update_str,
    "_ZN13BitmapLabelEx12updateStringERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  S(p_bmp_stop_anime, "_ZN13BitmapLabelEx12stopAllAnimeEv");
  S(p_cc_scale_to, "_ZN7cocos2d7ScaleTo6createEff");
  S(p_cc_ease_out, "_ZN7cocos2d7EaseOut6createEPNS_14ActionIntervalEf");
  S(p_cc_hide, "_ZN7cocos2d4Hide6createEv");
  S(p_cc_seq, "_ZN7cocos2d8Sequence6createEPNS_16FiniteTimeActionEz");
  S(p_node_stop_actions, "_ZN7cocos2d4Node14stopAllActionsEv");
  S(p_node_run_action, "_ZN7cocos2d4Node9runActionEPNS_6ActionE");
  S(p_user_state_shared, "_ZN9UserState6sharedEv");
  S(p_nonstop_list, "_ZN9UserState19getNonstopAnimeListEv");
  S(p_arr_add_obj, "_ZN7cocos2d7__Array9addObjectEPNS_3RefE");
  S(p_arr_remove_obj, "_ZN7cocos2d7__Array12removeObjectEPNS_3RefEb");
  S(p_gs_slide_in_right, "_ZN9GameScene21slideInLayerFromRightEiff");
  S(p_sl_get_scrollbar, "_ZN9ScrlLayer12getScrollBarEv");
  S(p_sb_set_vis, "_ZN9ScrollBar12setIsVisibleEb");
  S(p_sb_set_val, "_ZN9ScrollBar11setNowValueEf");
  S(p_sb_update, "_ZN9ScrollBar6updateEv");
  S(p_cu_win_w, "_ZN11CommonUtils11getWinWidthEv");
  S(p_cu_win_h, "_ZN11CommonUtils12getWinHeightEv");
  S(p_cu_contents_top, "_ZN11CommonUtils18getGameContentsTopEv");
  S(p_cu_canvas_h, "_ZN11CommonUtils19getGameCanvasHeightEv");
  S(p_bs_screen_w, "_ZN9BaseScene14getScreenWidthEv");
  S(p_bs_screen_h, "_ZN9BaseScene15getScreenHeightEv");
  S(p_dmg_log_shared, "_ZN17TurnDamageLogList6sharedEv");
  S(p_dmg_log_count, "_ZN17TurnDamageLogList8getCountEv");
  S(p_dmg_log_at, "_ZN17TurnDamageLogList9getObjectEi");
  S(p_dmg_entry_dmg, "_ZN9DamageLog9getDamageEv");
  S(p_dmg_entry_uid, "_ZN9DamageLog15getActionUnitIDEv");
  S(p_uui_shared, "_ZN16UserUnitInfoList6sharedEv");
  S(p_uui_by_id, "_ZN16UserUnitInfoList23getObjectWithUserUnitIDERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_"
                 "9allocatorIcEEEE");
  S(p_uib_get_mst, "_ZN12UnitInfoBase10getUnitMstEv");
  S(p_umst_get_name, "_ZNK7UnitMst11getUnitNameEv");
  S(p_get_text, "_ZN9GameScene7getTextERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  S(p_get_layer_id, "_ZN9GameScene10getLayerIdEi");
  S(p_mission_list, "_ZN14MissionMstList6sharedEv");
  S(p_mission_get, "_ZN14MissionMstList13getMissionMstEi");
  S(p_mission_name, "_ZNK10MissionMst14getMissionNameEv");
#ifdef __ANDROID__
  if (!p_sheet_load && memcmp(EXVKR_PTR(COW_OFF_SHEET_LOAD), COW_W_SHEET, sizeof COW_W_SHEET) == 0)
    p_sheet_load = (cow_sheet_fn)EXVKR_PTR(COW_OFF_SHEET_LOAD);
#endif
}
#undef S

static int cow_top_ready(void) {
  return p_batch_ldr && p_batch && p_spr_name && p_spr_key && p_spr_frame && p_spr_name_layer && p_spr_img &&
         p_gs_frame && p_btn_batch && p_btn_change && p_add_btn && p_label_fix && p_label_key && p_bmp_label &&
         p_get_point && p_lc_image && p_str_width && p_set_size && p_get_text && p_get_layer_id && p_lc_get_obj &&
         p_lc_x && p_lc_y && p_lc_w && p_lc_h && p_lc_fs;
}

static cow_vec2 cow_get_point(void *lc, const cow_vec2 *anchor) {
  cow_vec2 r = {0.0f, 0.0f};
  register void *x0 __asm__("x0") = lc;
  register const void *x1 __asm__("x1") = anchor;
  register void *x8 __asm__("x8") = &r;
  __asm__ volatile("blr %3"
                   : "+r"(x0), "+r"(x1), "+r"(x8)
                   : "r"(p_get_point)
                   : "x2", "x3", "x4", "x5", "x6", "x7", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17",
                     "x30", "v0", "v1", "v2", "v3", "v4", "v5", "v6", "v7", "v16", "v17", "v18", "v19", "v20", "v21",
                     "v22", "v23", "v24", "v25", "v26", "v27", "v28", "v29", "v30", "v31", "cc", "memory");
  return r;
}

static void *cow_lc(void *self, const char *key) {
  cow_str k;
  void *list, *lc;
  list = p_get_lc_list ? p_get_lc_list(self) : NULL;
  if (!list) list = *(void **)((char *)self + COW_OFF_LAYOUT_CACHE_LIST);
  if (!list || !cow_str_make(&k, key)) return NULL;
  lc = p_lc_get_obj(list, k.raw);
  cow_str_free(&k);
  if (!lc) COW_LOG("layout key missing: %s", key);
  return lc;
}

static void *cow_batch_quest(const char *png, int z) {
  cow_str s;
  void *b = NULL;
  if (!cow_str_make(&s, png)) return NULL;
  b = p_batch_ldr(s.raw, cow_cri_loader(), 2, z, 0);
  cow_str_free(&s);
  if (!b) COW_LOG("batch node NULL: %s", png);
  return b;
}

static void *cow_batch_layer(const char *png, int layer) {
  cow_str s;
  void *b = NULL;
  if (!cow_str_make(&s, png)) return NULL;
  b = p_batch(s.raw, layer, 0, 0);
  cow_str_free(&s);
  if (!b) COW_LOG("batch node NULL: %s", png);
  return b;
}

static void *cow_face(void *batch, const char *name) {
  cow_str s;
  void *spr;
  if (!batch || !cow_str_make(&s, name)) return NULL;
  spr = p_spr_name(batch, s.raw, 0.0f, 0.0f, -1.0f, -1.0f, 0, a_top_left);
  cow_str_free(&s);
  return spr;
}

static void *cow_spr_by_key(void *batch, const char *key, int z) {
  cow_str s;
  void *spr;
  if (!batch || !cow_str_make(&s, key)) return NULL;
  spr = p_spr_key(s.raw, batch, z);
  cow_str_free(&s);
  if (!spr) COW_LOG("sprite by key NULL: %s", key);
  return spr;
}

static void *cow_spr_at(void *batch, const char *frame, cow_vec2 p, int z, const cow_vec2 *anchor) {
  cow_str s;
  void *spr;
  if (!batch || !frame || !cow_str_make(&s, frame)) return NULL;
  spr = p_spr_frame(batch, s.raw, p.x, p.y, z, anchor);
  cow_str_free(&s);
  return spr;
}

static void *cow_spr_lc(void *batch, void *lc, const cow_vec2 *anchor, int z) {
  const char *img;
  if (!batch || !lc) return NULL;
  img = exvkr_str_data(p_lc_image(lc), NULL);
  return cow_spr_at(batch, img, cow_get_point(lc, anchor), z, anchor);
}

static void cow_button(void *self, void *batch, void *lc, const char *n, const char *p, int layer, int tag) {
  void *sn, *sp;
  if (!lc || !batch) return;
  sn = cow_face(batch, n);
  sp = cow_face(batch, p);
  if (!sn || !sp) {
    COW_LOG("button faces missing tag=%d %s=%p %s=%p", tag, n, sn, p, sp);
    return;
  }
  p_btn_batch(self, layer, p_lc_x(lc), p_lc_y(lc), tag, sn, NULL, sp, NULL, 0);
}

static const char *cow_game_text(void *self, const char *key) {
  cow_str k;
  const char *t;
  if (!cow_str_make(&k, key)) return "";
  t = exvkr_str_data(p_get_text(self, k.raw), NULL);
  cow_str_free(&k);
  return t ? t : "";
}

static const char *cow_tfa_text(const char *key) {
  return exvkr_json_str(exvkr_json_get(exvkr_json_get(g_top, "texts"), key), key);
}

static const char *cow_top_str(const char *key, const char *dflt) {
  return exvkr_json_str(exvkr_json_get(g_top, key), dflt);
}

static int cow_top_int(const char *key, int dflt) { return (int)exvkr_json_num(exvkr_json_get(g_top, key), dflt); }

static void *cow_label_fix_z(int layer, const char *text, float x, float y, float w, float h, const void *col,
                             int align, int fs, int z, uint8_t flag) {
  cow_str t;
  void *l;
  if (!p_label_fix || !cow_str_make(&t, text ? text : "")) return NULL;
  l = p_label_fix(layer, t.raw, x, y, w, h, COW_FONT, col, align, fs, z, 0, flag);
  cow_str_free(&t);
  return l;
}

static void *cow_label_fix(int layer, const char *text, float x, float y, float w, float h, const void *col,
                           int align, int fs, uint8_t flag) {
  return cow_label_fix_z(layer, text, x, y, w, h, col, align, fs, 1, flag);
}

static void *cow_label_multi(int layer, const char *text, float x, float y, float w, float h, const void *col,
                             int align, int fs, int max_lines) {
  cow_str t;
  void *l;
  if (!p_label_multi) return cow_label_fix(layer, text, x, y, w, h, col, align, fs, 1);
  if (!cow_str_make(&t, text ? text : "")) return NULL;
  l = p_label_multi(layer, t.raw, x, y, w, h, COW_FONT, col, align, fs, 1, 1, 0, 1, max_lines);
  cow_str_free(&t);
  return l;
}

static double cow_now_sec(void) {
  struct timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return 0.0;
  return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

static void *cow_label_key(const char *key, const char *text, const void *col, int a, int f) {
  cow_str k, t;
  void *l = NULL;
  if (!cow_str_make(&k, key)) return NULL;
  if (cow_str_make(&t, text)) {
    l = p_label_key(k.raw, 2, t.raw, COW_FONT, col, a, 1, 1, 0, 1, f);
    cow_str_free(&t);
  }
  cow_str_free(&k);
  return l;
}

static void *cow_bmp(int font, int layer, int value, float x, float y, float w, float h, const cow_vec2 *anchor, int z) {
  char buf[16];
  cow_str t;
  void *l;
  snprintf(buf, sizeof buf, "%d", value);
  if (!cow_str_make(&t, buf)) return NULL;
  l = p_bmp_label(font, layer, t.raw, x, y, w, h, 1.0f, anchor, z);
  cow_str_free(&t);
  return l;
}

/* r7u71: thousands-separated decimal (official GL score text, e.g.
   "62,485 pt"). Negative values keep their sign; cap is dst size. */
void exvkr_cow_fmt_comma(char *dst, unsigned long cap, long long v) {
  char digits[24];
  unsigned long long mag;
  int n = 0, i, o = 0, neg = v < 0;
  if (!dst || cap == 0) return;
  mag = neg ? (unsigned long long)(-(v + 1)) + 1ULL : (unsigned long long)v;
  do {
    digits[n++] = (char)('0' + (int)(mag % 10ULL));
    mag /= 10ULL;
  } while (mag > 0);
  if (neg && (unsigned long)o + 1UL < cap) dst[o++] = '-';
  for (i = n - 1; i >= 0; i--) {
    if (i != n - 1 && i % 3 == 2 && (unsigned long)o + 1UL < cap) dst[o++] = ',';
    if ((unsigned long)o + 1UL < cap) dst[o++] = digits[i];
  }
  dst[o] = '\0';
}

void *exvkr_cow_bind_res(void) {
  const char *files;
  char cpk_path[512];
  void *loader;
  int n;

  cpk_path[0] = '\0';
  cow_resolve_syms();
  files = exvkr_files_dir();
  if (!files || !cow_cri_ready() || !(loader = cow_cri_loader())) {
    g_cow_cpk_ready = 0;
    return NULL;
  }
  n = snprintf(cpk_path, sizeof cpk_path, "%stfa_cow.cpk", files);
  if (n <= 0 || (size_t)n >= sizeof cpk_path || !exvkr_file_exists(cpk_path)) {
    COW_LOG("bind_res: tfa_cow.cpk missing at %s", cpk_path);
    g_cow_cpk_ready = 0;
    return NULL;
  }
  if (cow_bind_cpk(loader, cpk_path)) {
    if (p_loader_sync) p_loader_sync(loader);
    g_cow_cpk_ready = 1;
    return loader;
  }
  COW_LOG("bind_res: tfa_cow.cpk bind failed at %s", cpk_path);
  g_cow_cpk_ready = 0;
  return NULL;
}

int exvkr_cow_area(void) { return g_cow_area; }

void exvkr_cow_group_bind(const char *group) {
  cow_top_resolve();
  if (p_group_bind && group) p_group_bind(group);
}

static void cow_top_load_files(void *self) {
  static const char *const groups[] = {"wave", "unit", "item", "visioncard", "uieffect"};
  static const char *const sheets[][2] = {
      {"image/ui/common/common.plist", "image/ui/common/common.png"},
      {"image/ui/quest/quest.plist", "image/ui/quest/quest.png"},
      {"image/ui/quest/quest2.plist", "image/ui/quest/quest2.png"},
      {"image/ui/menu/menu.plist", "image/ui/menu/menu.png"},
      {"image/ui/equipgrow/equipgrow.plist", "image/ui/equipgrow/equipgrow.png"},
      {"image/ui/unit/unit.plist", "image/ui/unit/unit.png"},
      {"image/ui/unit/unit_ext3.plist", "image/ui/unit/unit_ext3.png"},
      {"image/ui/unit/equipment_icon.plist", "image/ui/unit/equipment_icon.png"},
      {"image/ui/item/item.plist", "image/ui/item/item.png"},
      {"image/ui/item/item_frame.plist", "image/ui/item/item_frame.png"},
      {"image/ui/tfa/tfa.plist", "image/ui/tfa/tfa.png"},
  };
  const char *files = exvkr_files_dir();
  void *loader = NULL, *holder = NULL;

  if (!self) return;
  cow_resolve_syms();
  cow_top_resolve();
  *((uint8_t *)self + COW_GS_OFF_LOAD_FLAG) = 0;

  loader = exvkr_cow_bind_res();
  if (!g_cow_cpk_ready) {
    COW_LOG("loadFiles: tfa_cow.cpk missing -> skip tfa layout to avoid NULL loadLayout crash");
    return;
  }

  {
    static int g_sp_added;
    void *fu = p_fu_inst ? p_fu_inst() : NULL;
    if (fu && p_fu_add_sp && files && !g_sp_added) {
      static const char *const subdirs[] = {"cow_res/", "cow_res/image/ui/tfa/", "cow_res/font/",
                                            "cow_res/spritestudio/tfa_animation/"};
      g_sp_added = 1;
      for (size_t i = 0; i < sizeof subdirs / sizeof subdirs[0]; i++) {
        char sp_buf[COW_PATH_CAP];
        cow_str s;
        snprintf(sp_buf, sizeof sp_buf, "%s%s", files, subdirs[i]);
        if (cow_str_make(&s, sp_buf)) {
          p_fu_add_sp(fu, s.raw, 0);
          cow_str_free(&s);
        }
      }
    }
  }

  if (p_group_bind)
    for (size_t i = 0; i < sizeof groups / sizeof groups[0]; i++) p_group_bind(groups[i]);
  loader = cow_cri_loader();
  if (loader && p_loader_sync) p_loader_sync(loader);

  holder = p_mgr_get ? p_mgr_get() : NULL;
  if (holder && p_sheet_load) {
    for (size_t i = 0; i < sizeof sheets / sizeof sheets[0]; i++) {
      cow_str pl, pn;
      if (!cow_str_make(&pl, sheets[i][0])) continue;
      if (cow_str_make(&pn, sheets[i][1])) {
        p_sheet_load(holder, pl.raw, pn.raw);
        cow_str_free(&pn);
      }
      cow_str_free(&pl);
    }
  } else {
    COW_LOG("loadFiles: sprite-sheet loader missing holder=%p fn=%p", holder, (void *)p_sheet_load);
  }

  loader = cow_cri_loader();
  if (p_load_disp_layout && p_load_layout) {
    cow_str a, b;
    if (cow_str_make(&a, "layout/header/layout_header")) {
      p_load_disp_layout(self, a.raw, loader);
      cow_str_free(&a);
    }
    if (cow_str_make(&a, "layout/header/layout_header.csv")) {
      if (cow_str_make(&b, "header_offset")) {
        p_load_layout(self, a.raw, b.raw, NULL);
        cow_str_free(&b);
      }
      cow_str_free(&a);
    }
    if (cow_str_make(&a, "layout/gate/layout_gateDungeon")) {
      p_load_disp_layout(self, a.raw, loader);
      cow_str_free(&a);
    }
    if (cow_str_make(&a, "layout/tfa/layout_tfa_dungeon")) {
      p_load_disp_layout(self, a.raw, loader);
      cow_str_free(&a);
    }
    if (cow_str_make(&a, "layout/map/layout_questList.csv")) {
      if (cow_str_make(&b, "scrl_area_raid_ranking")) {
        p_load_layout(self, a.raw, b.raw, loader);
        cow_str_free(&b);
      }
      cow_str_free(&a);
    }
    if (cow_str_make(&a, "layout/tfa/layout_tfa_dungeon_boss_info.csv")) {
      if (cow_str_make(&b, "tfa_boss_info_offset")) {
        p_load_layout(self, a.raw, b.raw, NULL);
        cow_str_free(&b);
      }
      cow_str_free(&a);
    }
  }
  COW_LOG("loadFiles done self=%p area=%d", self, g_cow_area);
}

static void cow_set_layout_common(void *self) {
  void *batch = cow_batch_quest("image/ui/quest/quest.png", 1);
  if (!batch) return;
  cow_button(self, batch, cow_lc(self, "world_icon"), "progress_icon1.png", "progress_icon2.png", 2, 4);
  cow_button(self, batch, cow_lc(self, "home_icon"), "home_icon1.png", "home_icon2.png", 2, 5);
}

static void cow_set_time_left_guide(void *self) {
  void *lc = cow_lc(self, "tfa_rest_time_guide_label");
  int ended = cow_top_int("ended", 0);
  cow_vec2 p;
  if (!lc) return;
  p = cow_get_point(lc, ended ? a_middle_top : a_top_left);
  cow_label_fix(2, ended ? cow_tfa_text("TFA_EVENT_ENDED") : cow_game_text(self, "UNTIL_EVENT_END"), p.x, p.y,
                p_lc_w(lc), p_lc_h(lc), c_orange, 5, p_lc_fs(lc), 1);
}

static void cow_set_time_left_value(void *self) {
  void *lc = cow_lc(self, "tfa_time_left_label");
  cow_vec2 p;
  if (!lc) return;
  p = cow_get_point(lc, a_top_left);
  cow_label_fix(2, cow_top_str("time_left", ""), p.x, p.y, p_lc_w(lc), p_lc_h(lc), c_white, 5, p_lc_fs(lc), 1);
}

static void cow_orb_sprites(int layer, cow_vec2 p1, cow_vec2 p2, int z, int step, int cur, int max) {
  unsigned half = (unsigned)max >> 1;
  void *gl = p_layer_shared ? p_layer_shared() : NULL;
  if (!gl || !p_layer_add) return;
  for (int i = 0; i < max; i++) {
    cow_str s;
    void *spr;
    void **vt;
    unsigned col = (unsigned)i;
    cow_vec2 p = p1;
    if (col >= half) {
      col = half ? col % half : col;
      p = p2;
    }
    if (!cow_str_make(&s, "tfa_raid_orb.png")) return;
    spr = p_gs_frame(s.raw);
    cow_str_free(&s);
    if (!spr) continue;
    vt = *(void ***)spr;
    ((void (*)(void *, const cow_vec2 *))vt[0x148 / 8])(spr, a_middle);
    ((void (*)(void *, float, float))vt[0xc8 / 8])(spr, (float)(int)(p.x + (float)(int)(col * (unsigned)step)),
                                                   (float)(int)p.y);
    ((void (*)(void *, uint8_t))vt[0x170 / 8])(spr, i < cur);
    ((void (*)(void *, int))vt[0x18 / 8])(spr, z);
    p_layer_add(gl, layer, z, spr);
  }
}

static void cow_set_layout_banner(void *self) {
  void *batch = cow_batch_quest("image/ui/quest/quest.png", 1);
  void *b_tfa = cow_batch_quest("image/ui/tfa/tfa.png", 1);
  void *lc;
  if (!batch || !b_tfa) return;
  {
    const char *bg = cow_top_str("boss_bg", "");
    cow_str key;
    if (*bg && p_img_key && cow_str_make(&key, "tfa_boss_bg")) {
      p_img_key(bg, key.raw, 2, 0);
      cow_str_free(&key);
    }
  }
  cow_spr_by_key(batch, "tfa_frame_top", 0);
  cow_spr_by_key(batch, "tfa_frame_bottom", 0);
  lc = cow_lc(self, "tfa_orb_offset");
  if (lc) {
    int z = ((int (*)(void *))(*(void ***)batch)[0x30 / 8])(batch) + 1;
    int max = cow_top_int("orb_max", 10);
    cow_vec2 p1 = cow_get_point(lc, a_middle), p2 = p1;
    cow_spr_by_key(b_tfa, "tfa_orb_frame", z);
    p2.x += (float)(max * 0xe);
    cow_orb_sprites(2, p1, p2, z, 0x1c, cow_top_int("orbs", max), max);
  }
  lc = cow_lc(self, "tfa_rest_time_bg");
  if (lc) cow_spr_at(b_tfa, "tfa_countdownbg.png", cow_get_point(lc, a_top_left), 0, a_top_left);
  cow_set_time_left_guide(self);
  lc = cow_lc(self, "tfa_left_label");
  if (lc) {
    cow_vec2 p = cow_get_point(lc, a_top_left);
    cow_label_fix(2, cow_game_text(self, "RAID_LEFT"), p.x, p.y, p_lc_w(lc), p_lc_h(lc), c_orange, 1, p_lc_fs(lc), 1);
  }
  cow_set_time_left_value(self);
  cow_button(self, b_tfa, cow_lc(self, "tfa_boss_help_icon"), "tuto_help_icon1.png", "tuto_help_icon2.png", 2, 6);
}

static void cow_set_layout_boss(void *self) {
  void *batch = cow_batch_quest("image/ui/tfa/tfa.png", 1);
  void *lc;
  if (!batch) return;
  cow_spr_lc(batch, cow_lc(self, "tfa_boss_info_bg"), a_top_left, 0);
  cow_label_key("tfa_tier_level_label", cow_tfa_text("TFA_BOSS_LEVEL"), c_orange, 4, 0);
  lc = cow_lc(self, "tfa_boss_name_label");
  if (lc) {
    cow_vec2 p = cow_get_point(lc, a_middle_left);
    cow_label_fix(2, cow_top_str("boss_name", ""), p.x, p.y - p_lc_h(lc) * 0.5f, p_lc_w(lc), p_lc_h(lc),
                  c_yellow, 4, p_lc_fs(lc), 1);
  }
}

static void cow_utf8_copy(char *dst, size_t cap, const char *src) {
  size_t n;
  if (!dst || cap == 0) return;
  if (!src) src = "";
  n = strlen(src);
  if (n >= cap) {
    n = cap - 1;
    while (n > 0 && ((unsigned char)src[n] & 0xc0) == 0x80) n--;
  }
  memcpy(dst, src, n);
  dst[n] = '\0';
}

static void cow_ranking_row(void *self, void *batch, const char *plate, const char *title, const char *title_key,
                            const char *value, const char *value_key, int number, int show_number) {
  void *lc, *lbl;
  char text[96];
  cow_spr_by_key(batch, plate, 0);
  lc = cow_lc(self, title);
  if (lc) {
    /* r7u60: official GL Korean title for RAID_POINT_TITLE is
       "개인 달성 포인트" (the JP-text Korean patch renders the shorter
       form). r7u63: on device the final syllable overhung the right
       diamond tip of the left silver pill of quest_plate_raid_ranking
       (sprite 468x48; the left hexagon pill spans sprite x=0..176, so
       its flat inner area is ~x=10..166). Centre the title in that pill
       at fs=16 instead of left-anchoring it in the 125px JP slot, so
       the whole string sits inside the pill with margin. The y/h box
       stays the layout title box, keeping the vertical centre aligned
       with the rank title row below (same plate-relative offset). */
    int is_point_title = title_key && strcmp(title_key, "RAID_POINT_TITLE") == 0;
    if (is_point_title) {
      void *plc = cow_lc(self, plate);
      float pw = plc ? p_lc_w(plc) : 468.0f;
      float px = plc ? p_lc_x(plc) : p_lc_x(lc) - 28.0f;
      float scale = pw / 468.0f;
      cow_label_fix(2, "개인 달성 포인트", px + 10.0f * scale, p_lc_y(lc), 156.0f * scale, p_lc_h(lc), c_white, 5, 16,
                    1);
    } else {
      cow_label_fix(2, cow_game_text(self, title_key), p_lc_x(lc), p_lc_y(lc), p_lc_w(lc), p_lc_h(lc), c_white, 5,
                    p_lc_fs(lc), 1);
    }
  }
  lc = cow_lc(self, value);
  if (!lc) return;
  if (show_number) {
    text[0] = ' ';
    cow_utf8_copy(text + 1, sizeof text - 1, cow_game_text(self, value_key));
  } else {
    text[0] = '-';
    text[1] = '\0';
  }
  lbl = cow_label_key(value, text, c_white, 9, 0);
  if (!show_number) return;
  {
    float w = lbl ? (float)p_str_width(lbl) : 0.0f;
    cow_bmp(0x14, 2, number, p_lc_x(lc) + p_lc_w(lc) - w, p_lc_y(lc) + p_lc_h(lc), 0.0f, 0.0f, a_bottom_right, 1);
  }
}

static void cow_set_layout_ranking(void *self) {
  void *b_quest2 = cow_batch_quest("image/ui/quest/quest2.png", 0);
  void *b_common = cow_batch_quest("image/ui/common/common.png", 0);
  void *b_tfa = cow_batch_quest("image/ui/tfa/tfa.png", 1);
  int rank = cow_top_int("rank", 0);
  if (!b_quest2 || !b_common || !b_tfa) return;
  cow_ranking_row(self, b_quest2, "tfa_ranking_point_plate", "tfa_ranking_point_title", "RAID_POINT_TITLE",
                  "tfa_ranking_point_value", "RAID_POINT_VALUE", cow_top_int("points", 0), 1);
  cow_ranking_row(self, b_quest2, "tfa_ranking_rank_plate", "tfa_ranking_rank_title", "RAID_RANKING_TITLE",
                  "tfa_ranking_rank_value", "RAID_RANKING_VALUE", rank, rank > 0);
  cow_button(self, b_tfa, cow_lc(self, "tfa_ranking_details_btn"), "tfa_ranking_details_btn1.png",
             "tfa_ranking_details_btn2.png", 2, 7);
  {
    void *lc = cow_lc(self, "tfa_line");
    if (lc) cow_spr_at(b_common, "bottomline.png", cow_get_point(lc, a_bottom_left), 2, a_bottom_left);
  }
}

static int cow_tier_for_level(int level) {
  if (level <= 19) return 1;
  if (level <= 39) return 2;
  if (level <= 59) return 3;
  if (level <= 79) return 4;
  return 5;
}

static void cow_title_base(const char *src, char *out, size_t cap) {
  const char *s = src ? src : "";
  const char *c = strchr(s, ':');
  size_t n, lim;
  if (!out || cap == 0) return;
  if (c) s = c + 1;
  while (*s == ' ') s++;
  n = strlen(s);
  if (n > 5 && strcmp(s + n - 5, " (GL)") == 0) n -= 5;
  lim = n < cap - 1 ? n : cap - 1;
  while (lim > 0 && ((unsigned char)s[lim] & 0xc0) == 0x80) lim--;
  memcpy(out, s, lim);
  out[lim] = '\0';
}

static const char *cow_mission_title(void) {
  static char buf[128];
  cow_title_base(cow_top_str("dungeon_name", ""), buf, sizeof buf);
  return buf;
}

static void cow_mission_master_base(char *out, size_t cap) {
  static const char tier_mid[] = "단계 · Lv.";
  void *list = p_mission_list ? p_mission_list() : NULL;
  void *m = list && p_mission_get ? p_mission_get(list, cow_top_int("mission_id", 0)) : NULL;
  const void *name = m && p_mission_name ? p_mission_name(m) : NULL;
  const char *t = name ? exvkr_str_data(name, NULL) : NULL;
  const char *best = NULL, *p;
  size_t n, lim, mid_len;
  if (!out || cap == 0) return;
  out[0] = '\0';
  if (!t || !*t) return;
  mid_len = strlen(tier_mid);
  p = t;
  while ((p = strstr(p, " (")) != NULL) {
    const char *q = p + 2;
    int d1 = 0, d2 = 0;
    while (*q >= '0' && *q <= '9') {
      q++;
      d1++;
    }
    if (d1 > 0 && strncmp(q, tier_mid, mid_len) == 0) {
      q += mid_len;
      while (*q >= '0' && *q <= '9') {
        q++;
        d2++;
      }
      if (d2 > 0 && *q == ')' && q[1] == '\0') best = p;
    }
    p++;
  }
  n = best ? (size_t)(best - t) : strlen(t);
  lim = n < cap - 1 ? n : cap - 1;
  while (lim > 0 && ((unsigned char)t[lim] & 0xc0) == 0x80) lim--;
  memcpy(out, t, lim);
  out[lim] = '\0';
}

static void cow_mission_display_label(char *out, size_t cap) {
  char base[160];
  int level = cow_top_int("level", 1);
  const char *title;
  if (!out || cap == 0) return;
  if (level < 1) level = 1;
  if (level > 99) level = 99;
  int tier = cow_tier_for_level(level);
  title = cow_mission_title();
  if (title && *title)
    snprintf(base, sizeof base, "%s", title);
  else
    cow_mission_master_base(base, sizeof base);
  snprintf(out, cap, "%s (%d단계 · Lv.%d)", base, tier, level);
}

static void cow_mission_name_label(void) {
  char text[256];
  cow_mission_display_label(text, sizeof text);
  cow_label_key("label_missionname", text, c_orange, 4, 1);
}

static void cow_set_layout_mission(void *self) {
  void *batch = cow_batch_quest("image/ui/quest/quest.png", 1);
  void *b_tfa = cow_batch_quest("image/ui/tfa/tfa.png", 1);
  int ended = cow_top_int("ended", 0);
  void *lc;
  if (!batch || !b_tfa) return;
  lc = cow_lc(self, "list_frame");
  if (lc) {
    cow_str a, b;
    void *s1 = NULL, *s2 = NULL, *btn;
    if (cow_str_make(&a, ended ? "tfa_plate_ended.png" : "tfa_plate_active.png")) {
      s1 = p_spr_name_layer(a.raw, 2, p_lc_x(lc), p_lc_y(lc), 0);
      cow_str_free(&a);
    }
    if (cow_str_make(&b, "quest_plate2.png")) {
      s2 = p_gs_frame(b.raw);
      cow_str_free(&b);
    }
    if (s1 && s2) {
      ((cow_node_add_fn)(*(void ***)batch)[0x208 / 8])(batch, s2);
      btn = p_btn_change(2, p_lc_x(lc), p_lc_y(lc), 8, s1, s2, 0, 1);
      if (btn) p_add_btn(self, btn, 0);
    }
  }
  if (!ended) {
    lc = cow_lc(self, "point_icon_wave");
    if (lc) cow_spr_at(b_tfa, "tfa_raid_orb_prple.png", cow_get_point(lc, a_middle), 0, a_middle);
    lc = cow_lc(self, "label_point_wave");
    if (lc) cow_bmp(0x14, 2, cow_top_int("cost", 1), p_lc_x(lc), p_lc_y(lc), p_lc_w(lc), p_lc_h(lc), a_top_right, 2);
    lc = cow_lc(self, "wave_icon");
    if (lc) cow_spr_lc(batch, lc, a_top_left, 0);
    lc = cow_lc(self, "wave_num");
    if (lc) cow_bmp(0x14, 2, cow_top_int("waves", 1), p_lc_x(lc), p_lc_y(lc), p_lc_w(lc), p_lc_h(lc), a_top_right, 2);
    cow_mission_name_label();
    lc = cow_lc(self, "continue_icon");
    if (lc) cow_spr_lc(batch, lc, a_top_right, 0);
  } else {
    cow_label_key("label_missionname", cow_game_text(self, "UNIT_TOP"), c_orange, 4, 1);
  }
}

static void cow_set_layout_reward(void *self) {
  int layer = p_get_layer_id(self, 2);
  int layer3 = p_get_layer_id(self, 3);
  void *b_tfa = cow_batch_layer("image/ui/tfa/tfa.png", layer);
  void *b_eg = cow_batch_layer("image/ui/equipgrow/equipgrow.png", layer);
  int ended = cow_top_int("ended", 0);
  int max_slots = cow_top_int("reward_slots_max", 4), user_slots = cow_top_int("reward_slots_user", 4);
  int reward_claimed = cow_top_int("reward_claimed", 0);
  const exvkr_json *slots = g_top ? exvkr_json_get(g_top, "slots") : NULL;
  int n_slots = slots ? exvkr_json_len(slots) : 0;
  void *lc, *f1, *f2, *el, *ic, *nl, *cl;
  float step = 0.0f;
  if (!b_tfa || !b_eg) return;
  cow_spr_lc(b_tfa, cow_lc(self, "tfa_obtained_reward_panel"), a_middle, 0);
  if (cow_top_int("pending_fortuna", 0) != 1) {
    lc = cow_lc(self, "tfa_obtained_reward_notice_bg");
    if (lc) {
      void *spr = cow_spr_lc(b_eg, lc, a_top_left, 0);
      if (spr) p_set_size(spr, p_lc_w(lc), p_lc_h(lc));
    }
    lc = cow_lc(self, "tfa_obtained_reward_notice_label");
    if (lc) {
      cow_label_fix(layer, cow_tfa_text("TFA_BONUS_REWARD_DISCLAIMER"), p_lc_x(lc), p_lc_y(lc), p_lc_w(lc), p_lc_h(lc),
                    c_white, 4, p_lc_fs(lc), 0);
    }
  }
  lc = cow_lc(self, "tfa_obtained_reward_available_btn");
  if (lc) {
    if (!ended) {
      cow_button(self, b_tfa, lc, "tfa_bonus_btn1.png", "tfa_bonus_btn2.png", layer, 14);
    } else {
      void *spr = cow_face(b_tfa, "tfa_bonus_btn3.png");
      if (spr) p_set_size(spr, p_lc_w(lc), p_lc_h(lc));
    }
  }
  f1 = cow_lc(self, "tfa_obtained_reward_frame_1");
  f2 = cow_lc(self, "tfa_obtained_reward_frame_2");
  if (f1 && f2) step = p_lc_x(f2) - p_lc_x(f1);
  lc = cow_lc(self, "tfa_obtained_reward_frame_1_bg");
  if (!lc || !f1) return;
  el = cow_lc(self, "tfa_obtained_reward_empty_label");
  ic = cow_lc(self, "tfa_obtained_reward_frame_icon");
  nl = cow_lc(self, "tfa_obtained_reward_item_num_label");
  cl = cow_lc(self, "tfa_obtained_reward_frame_claimed_icon");
  for (int i = 0; i < max_slots; i++) {
    float dx = step * (float)i;
    const exvkr_json *slot_e = (i < user_slots && slots && i < n_slots) ? exvkr_json_at(slots, i) : NULL;
    int is_rare = slot_e ? (int)exvkr_json_num(exvkr_json_get(slot_e, "is_rare"), 0) : 0;
    const char *frame_name = is_rare > 0 ? "item_frame_5.png" : "item_frame_6.png";
    p_spr_img("image/ui/item/item_frame_bg.png", layer3, p_lc_x(lc) + dx, p_lc_y(lc), p_lc_w(lc), p_lc_h(lc), 0,
              a_top_left);
    if (i < user_slots) {
      if (slot_e) {
        const char *icon = exvkr_json_str(exvkr_json_get(slot_e, "icon_file"), "");
        int cnt = (int)exvkr_json_num(exvkr_json_get(slot_e, "count"), 1);
        if (!icon || !icon[0]) icon = exvkr_json_str(exvkr_json_get(slot_e, "icon"), "");
        if (icon && icon[0]) {
          float ix = ic ? (p_lc_x(ic) + dx) : (p_lc_x(f1) + dx + 7.5f);
          float iy = ic ? p_lc_y(ic) : (p_lc_y(f1) + 7.5f);
          float iw = (ic && p_lc_w(ic) > 0.0f) ? p_lc_w(ic) : 70.0f;
          float ih = (ic && p_lc_h(ic) > 0.0f) ? p_lc_h(ic) : 70.0f;
          p_spr_img(icon, layer3, ix, iy, iw, ih, 1, a_top_left);
        }
        if (cnt > 1) {
          char num[32], qbuf[48];
          float qx = p_lc_x(f1) + dx + 4.0f;
          float qw = p_lc_w(f1) - 8.0f;
          float qy = nl ? p_lc_y(nl) : (p_lc_y(f1) + p_lc_h(f1) - 24.0f);
          float qh = (nl && p_lc_h(nl) >= 20.0f) ? p_lc_h(nl) : 20.0f;
          exvkr_cow_fmt_comma(num, sizeof num, cnt);
          snprintf(qbuf, sizeof qbuf, "×%s", num);
          cow_label_fix_z(layer3, qbuf, qx, qy, qw, qh, c_white, 5, 15, 4, 1);
        }
        if (reward_claimed == 1 && cl) {
          cow_str cs;
          if (cow_str_make(&cs, "mail_receipt.png")) {
            void *sp = p_spr_name_layer(cs.raw, layer3, p_lc_x(cl) + dx, p_lc_y(cl), 5);
            if (sp) p_set_size(sp, p_lc_w(cl), p_lc_h(cl));
            cow_str_free(&cs);
          }
        }
      } else if (el) {
        float ex = p_lc_x(f1) + dx + 4.0f;
        float ew = p_lc_w(f1) - 8.0f;
        float eh = p_lc_h(el) < 22.0f ? 22.0f : p_lc_h(el);
        cow_label_fix_z(layer3, cow_tfa_text("TFA_GET_REWARD_OBTAINED_REWARD_EMPTY"), ex, p_lc_y(el), ew, eh, c_white,
                        5, 16, 3, 1);
      }
    } else if (ic) {
      cow_str s;
      if (cow_str_make(&s, "icon_lock.png")) {
        void *il = p_spr_name_layer(s.raw, layer3, p_lc_x(ic) + dx, p_lc_y(ic), 1);
        if (il) p_set_size(il, p_lc_w(ic), p_lc_h(ic));
        cow_str_free(&s);
      }
    }
    {
      cow_str s;
      if (cow_str_make(&s, frame_name)) {
        void *fr = p_spr_name_layer(s.raw, layer3, p_lc_x(f1) + dx, p_lc_y(f1), 2);
        if (fr) p_set_size(fr, p_lc_w(f1), p_lc_h(f1));
        cow_str_free(&s);
      }
    }
  }
}

/* r7u71 M3-B: screen-1 [미수령 보상] banner, only when the server reports
   pending_fortuna=1 (unclaimed candidates or stored slots). Anchored
   below the obtained-reward notice strip so the existing layout is not
   disturbed; the clean common.plist verylong blue button (284x80,
   measured) is centred on the 640px screen. */
static void cow_set_layout_pending_fortuna(void *self) {
  void *lc, *sn = NULL, *sp = NULL, *btn = NULL;
  cow_str kn, kp;
  /* r7u80: place above reward panel/slots (getLayerId(4)/getLayerId(5)) at
     y=1018 (1018+80=1098) so the 284x80 button sits cleanly below the reward
     slot frames and inside the 640x1136 viewport without notice-bar overlap. */
  int layer_btn = p_get_layer_id ? p_get_layer_id(self, 4) : 5;
  int layer_lbl = p_get_layer_id ? p_get_layer_id(self, 5) : 6;
  float by = 1018.0f;
  if (!self || cow_top_int("pending_fortuna", 0) != 1) return;
  if (!p_top_btn_nobatch)
    p_top_btn_nobatch = (cow_btn_nobatch_top_fn)exvkr_sym(
        "_ZN9GameScene18createSpriteButtonEiffiP10GameSpriteS1_S1_S1_");
  if (!p_top_btn_nobatch || !p_gs_frame) return;
  lc = cow_lc(self, "tfa_obtained_reward_notice_bg");
  if (lc) {
    by = p_lc_y(lc) + p_lc_h(lc) + 6.0f;
    if (by > 1018.0f) by = 1018.0f;
  }
  if (cow_str_make(&kn, "button_middle_verylong1.png")) {
    sn = p_gs_frame(kn.raw);
    cow_str_free(&kn);
  }
  if (cow_str_make(&kp, "button_middle_verylong2.png")) {
    sp = p_gs_frame(kp.raw);
    cow_str_free(&kp);
  }
  if (!sn) {
    COW_LOG("top71: pending fortuna button frame NULL (common.plist unresolved)");
    return;
  }
  btn = p_top_btn_nobatch(self, layer_btn, 178.0f, by, COW_TOP_TAG_PENDING_FORTUNA, sn, NULL, sp, NULL);
  cow_label_fix(layer_lbl, "[미수령 보상]", 178.0f, by + 22.0f, 284.0f, 36.0f, c_white, 5, 22, 1);
  COW_LOG("top71: pending fortuna banner y=%.0f lbtn=%d llbl=%d btn=%p", (double)by, layer_btn, layer_lbl, btn);
}

static void cow_top_initialize(void *self) {
  char area[16];
  const char *args[1];
  char *reply;

  if (!self) return;
  cow_resolve_syms();
  cow_top_resolve();
  if (!cow_top_ready()) {
    COW_LOG("initialize: helper symbols missing -> back to gate");
    if (p_change_scene_id) p_change_scene_id(self, COW_GATE_SCENE_ID);
    return;
  }
  snprintf(area, sizeof area, "cow_top:%d", g_cow_area);
  args[0] = area;
  reply = exvkr_bridge("shopArchive", "(Ljava/lang/String;)Ljava/lang/String;", 1, args);
  if (g_top) exvkr_json_free(g_top);
  g_top = reply ? exvkr_json_parse(reply) : NULL;
  free(reply);
  if (!g_top || !cow_top_int("ok", 0)) {
    COW_LOG("initialize: engine reply bad (%s) -> 0x%x", cow_top_str("error", "no reply"), COW_GATE_SCENE_ID);
    p_change_scene_id(self, COW_GATE_SCENE_ID);
    return;
  }

  if (p_set_base_layer) p_set_base_layer(self, 0);
  if (p_sound_shared && p_play_bgm) {
    cow_str bgm;
    if (cow_str_make(&bgm, "la207_town_differentworld1.acb")) {
      p_play_bgm(p_sound_shared(), bgm.raw);
      cow_str_free(&bgm);
    }
  }
  cow_set_layout_common(self);
  cow_set_layout_banner(self);
  cow_set_layout_boss(self);
  cow_set_layout_ranking(self);
  cow_set_layout_mission(self);
  cow_set_layout_reward(self);
  cow_set_layout_pending_fortuna(self);
  COW_LOG("initialize done area=%d season=%d level=%d", g_cow_area, cow_top_int("season", 0), cow_top_int("level", 0));
}

static void cow_top_init_sub_header(void *self) {
  cow_str name;
  if (!self || !p_subheader) return;
  if (!cow_str_make(&name, cow_top_str("dungeon_name", ""))) return;
  p_subheader(self, name.raw, 0.0f, 151.0f, 0x65, COW_BACK_TAG, 1, 0);
}

static void cow_top_on_visible(void *self) {
  ((cow_self_fn)p_gs_vtable[COW_SLOT(0x560)])(self);
  *(uint16_t *)((char *)self + COW_GS_OFF_RESUME_FLAGS) = 0x101;
  *((uint8_t *)self + COW_GS_OFF_RESUME_TAIL) = 0;
  cow_resolve_syms();
  cow_top_resolve();
  if (p_set_header) p_set_header(self);
  if (p_slide_in_header) p_slide_in_header(self, -1.0f);
  if (p_slide_out_footer) p_slide_out_footer(self, 0.0f);
  if (*((uint8_t *)self + COW_GS_OFF_INITIALIZED) == 0 && p_layer_shared && p_layer_clear) p_layer_clear(p_layer_shared());
}

static void cow_top_on_invisible(void *self) {
  ((cow_self_fn)p_gs_vtable[COW_SLOT(0x578)])(self);
  if (p_layer_shared && p_layer_clear) p_layer_clear(p_layer_shared());
}

static void cow_top_back_scene(void *self) {
  if (!self) return;
  cow_resolve_syms();
  cow_top_resolve();
  if (p_play_cancel_se) p_play_cancel_se(self, 1);
  if (p_change_scene_id) p_change_scene_id(self, COW_GATE_SCENE_ID);
}

static void cow_top_resume_fortuna(void *self); /* r7u71: defined below with the tfa result cache */

static void cow_top_touch_ended(void *self, void *touch, void *event) {
  int max_slots;
  if (!self || !touch) return;
  ((cow_touch_fn)p_gs_vtable[COW_SLOT(0x718)])(self, touch, event);
  if (!p_is_touch_btn) return;
  if (p_is_touch_btn(self, COW_BACK_TAG, touch)) {
    cow_top_back_scene(self);
    return;
  }
  if (p_is_touch_btn(self, COW_TOP_TAG_PENDING_FORTUNA, touch)) {
    cow_top_resume_fortuna(self);
    return;
  }
  if (p_is_touch_btn(self, 5, touch)) {
    if (p_play_ok_se) p_play_ok_se(self, 1);
    *((uint8_t *)self + COW_GS_OFF_NOTICE_FLAG) = 1;
      p_change_scene_id(self, 100);
    return;
  }
  max_slots = cow_top_int("reward_slots_max", 4);
  for (int tag = 4; tag <= 14; tag++) {
    if ((tag > 8 && tag < 9 + max_slots) || tag <= 8 || tag == 14) {
      if (p_is_touch_btn(self, tag, touch)) {
        if (p_play_ok_se) p_play_ok_se(self, 1);
        if (tag == 8) {
          if (!cow_scene_available(COW_MANAGE_SCENE_ID)) {
            COW_LOG("touchEnded tag=8: manage difficulty scene unavailable -> stay on CoW top");
            return;
          }
          p_change_scene_id(self, COW_MANAGE_SCENE_ID);
          return;
        }
        COW_LOG("touchEnded tag=%d (screen not ported yet)", tag);
        return;
      }
    }
  }
}

static void cow_top_update_event(void *self) { (void)self; }


/* Served 35 CoW seasons in gl_cow_rewards.json: 7102..7104 and 9500..9531.
   7100/7101 are JP Chronicle Battle collision areas (MORALE_MISS_COLLIDING_JP7100). */
static int cow_is_area(int a) { return (a >= 7102 && a <= 7104) || (a >= 9500 && a <= 9531); }
static void *volatile g_cow_pending_self;

/* r7u72: any path that opens the old JP 5-dungeon list (GateMissionScene)
   or a legacy DungeonScene for a CoW area must be redirected from
   GameScene::changeScene(nscene, ...) too (retreat/defeat/back/direct).
   Only served 35-season CoW areas are matched, keeping Chronicle 7100/7101,
   DV and normal dungeons untouched. */
static int cow_old_list_area(void *scene) {
  if (!scene) return 0;
#ifndef __APPLE__
  static void **ztv_gm;
  static void **ztv_dg;
  void *vt;
  if (!ztv_gm) ztv_gm = (void **)exvkr_sym("_ZTV16GateMissionScene");
  if (!ztv_dg) ztv_dg = (void **)exvkr_sym("_ZTV12DungeonScene");
  vt = *(void **)scene;
  if (ztv_gm && vt == (void *)(ztv_gm + 2)) {
    void *am = *(void **)((uint8_t *)scene + 0x550);
    int a;
    if ((uintptr_t)am < 0x10000u) return 0;
    a = *(int *)((uint8_t *)am + 0x88);
    if (cow_is_area(a)) {
      COW_LOG("old_list_hit GateMissionScene area=%d", a);
      return a;
    }
    return 0;
  }
  if (ztv_dg && vt == (void *)(ztv_dg + 2)) {
    void *dm = *(void **)((uint8_t *)scene + 0x548);
    int a;
    if ((uintptr_t)dm < 0x10000u) return 0;
    a = *(int *)((uint8_t *)dm + 0x4c);
    if (cow_is_area(a)) {
      COW_LOG("old_list_hit DungeonScene area=%d", a);
      return a;
    }
    return 0;
  }
  return 0;
#else
  return 0;
#endif
}

int exvkr_h_cow_gate_subtype(exvkr_ctx *c) {
  int sub = (int)(uint32_t)c->x[0];
  int area = (int)(uint32_t)c->x[21];
  if (sub == 50 || cow_is_area(area)) {
    g_cow_pending_area = area;
    g_cow_pending_self = (void *)(uintptr_t)c->x[19];
    COW_LOG("gate_subtype sub=%d area=%d", sub, area);
  } else {
    g_cow_pending_area = 0;
    g_cow_pending_self = 0;
  }
  return 0;
}

int exvkr_h_cow_gate_change_scene(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  void *nscene = (void *)(uintptr_t)c->x[1];
  int area = g_cow_pending_area;
#ifndef __APPLE__
  if (exvkr_cow_md_forget) exvkr_cow_md_forget(self);
#endif
  if (g_cow_busy) return 0;
  if (area != 0) {
    if (!self) {
      g_cow_pending_area = 0;
      g_cow_pending_self = NULL;
      return 0;
    }
    if (self != g_cow_pending_self) {
      g_cow_pending_area = 0;
      g_cow_pending_self = NULL;
      return 0;
    }
  } else {
    area = cow_old_list_area(nscene);
    if (area == 0) return 0;
    if (!self) return 0;
  }
  cow_resolve_syms();
  if (!p_change_scene_id) {
    g_cow_pending_area = 0;
    g_cow_pending_self = NULL;
    COW_LOG("gate_change_scene: changeSceneWithSceneID missing");
    return 0;
  }
  g_cow_area = area;
  memset(g_cow_sel_gambit_ids, 0, sizeof g_cow_sel_gambit_ids);
  g_cow_sel_gambit_cnt = 0;
  g_cow_sel_area = 0;
  g_cow_pending_area = 0;
  g_cow_pending_self = NULL;
  g_cow_busy = 1;
  COW_LOG("gate_change_scene: area=%d -> sceneId=%d", area, COW_SCENE_ID);
  /* caller-allocated nscene is intentionally skipped on redirect (same contract as gate path; avoids UAF) */
  p_change_scene_id(self, COW_SCENE_ID);
  g_cow_busy = 0;
  return 1;
}

static void cow_top_delete(void *self) {
  if (g_top) {
    exvkr_json_free(g_top);
    g_top = NULL;
  }
  p_gs_dtor(self);
  p_zdel(self);
}

static void *g_cow_slot11_equip;
static void *g_cow_slot11_deck;
static void *g_cow_slot11_beast;
static int g_cow_depart_started;
/* r7u41 HIGH-1: party-type restore stays pending even if a fallback
   clears the latch before the BattleSceneD2 attach runs. */
static int g_cow_depart_type_pending;
static volatile int g_cow_end_pending;
/* r7u65 M3-A: cow_tfa_end bridge reply cache (parsed once at MissionEnd,
   read by the 940008 result scene in jp_cow_rfm.inc) + one-shot latch. */
static exvkr_json *g_cow_tfa_result;
static void *g_cow_tfa_end_self;
static int g_cow_tfa_end_mid;
/* r7u69 M3-A: result-scene latch dedicated to MissionEndScene. The
   BattleSceneD2Ev attach (battle-party restore) clears
   g_cow_depart_started ~2.4s before MissionEndScene::updateEvent, and
   the RFM path never sets g_cow_dvr_active, so the old guard always
   exited early and screen 940008 was never entered. This latch is
   set at CoW departure and deliberately NOT cleared by
   cow_cow_depart_cleanup("battle-end") (party restore stays there);
   it is cleared on defeat, screen-8 exit/delete, 940000 entry, and
   when exvkr_h_cow_mission_end_update consumes it. */
static int g_cow_result_pending_mid = 0;
static int g_cow_result_log_seen;

/* r7u71 M3-B: screen-1 [미수령 보상] tap -> cow_tfa_resume:<mid> ->
   cache the payload as the Fortuna scene state -> scene 940009. */
static void cow_top_resume_fortuna(void *self) {
  char req[64];
  const char *args[1];
  char *reply;
  exvkr_json *j;
  int mid;
  if (!self) return;
  if (p_play_ok_se) p_play_ok_se(self, 1);
  mid = cow_top_int("pending_mid", 0);
  if (mid <= 0) mid = cow_top_int("mission_id", 0);
  if (mid <= 0) {
    COW_LOG("top71: resume without mid -> stay on screen 1");
    return;
  }
  snprintf(req, sizeof req, "cow_tfa_resume:%d", mid);
  args[0] = req;
  reply = exvkr_bridge("shopArchive", "(Ljava/lang/String;)Ljava/lang/String;", 1, args);
  j = reply ? exvkr_json_parse(reply) : NULL;
  free(reply);
  /* r7u72 LOW: only enter 940009 while an unclaimed batch exists
     (ok==1 && claimed==0); a claimed batch must not re-open the scene. */
  if (!j || (int)exvkr_json_num(exvkr_json_get(j, "ok"), 0) != 1
      || (int)exvkr_json_num(exvkr_json_get(j, "claimed"), 0) != 0) {
    COW_LOG("top71: cow_tfa_resume bad reply mid=%d -> stay on screen 1", mid);
    if (j) exvkr_json_free(j);
    return;
  }
  if (g_cow_tfa_result) exvkr_json_free(g_cow_tfa_result);
  g_cow_tfa_result = j;
  g_cow_tfa_end_mid = mid;
  COW_LOG("top71: resume mid=%d -> sceneId=%d", mid, COW_FORTUNA_SCENE_ID);
  if (p_change_scene_id) p_change_scene_id(self, COW_FORTUNA_SCENE_ID);
}

#include "jp_cow_rfm.inc"
#include "jp_cow_text.inc"
#include "jp_cow_md_c.inc"

typedef void *(*cow_slot_get_fn)(int);
typedef void (*cow_slot_ctor0_fn)(void *);
typedef void (*cow_slot_ctor1_fn)(void *, int);

static void *cow_slot11_new(void **cache, size_t size, const char *ctor0, const char *ctor1) {
  void *o;
  if (*cache) return *cache;
  if (!p_znew) {
    p_znew = (cow_new_fn)dlsym(RTLD_DEFAULT, "_Znwm");
#ifdef __ANDROID__
    if (!p_znew) {
      void *cxx = dlopen("libc++_shared.so", RTLD_NOW | RTLD_NOLOAD);
      if (cxx) p_znew = (cow_new_fn)dlsym(cxx, "_Znwm");
    }
#endif
  }
  if (!p_zdel) {
    p_zdel = (void (*)(void *))dlsym(RTLD_DEFAULT, "_ZdlPv");
#ifdef __ANDROID__
    if (!p_zdel) {
      void *cxx = dlopen("libc++_shared.so", RTLD_NOW | RTLD_NOLOAD);
      if (cxx) p_zdel = (void (*)(void *))dlsym(cxx, "_ZdlPv");
    }
#endif
  }
  if (!p_znew) return NULL;
  o = p_znew(size);
  if (!o) return NULL;
  if (ctor1) {
    cow_slot_ctor1_fn f = (cow_slot_ctor1_fn)exvkr_sym(ctor1);
    if (!f) {
      if (p_zdel) p_zdel(o);
      return NULL;
    }
    f(o, 11);
  } else {
    cow_slot_ctor0_fn f = (cow_slot_ctor0_fn)exvkr_sym(ctor0);
    if (!f) {
      if (p_zdel) p_zdel(o);
      return NULL;
    }
    f(o);
  }
  *cache = o;
  return o;
}

static int cow_slot11_is_current(const char *sym, void *slot) {
  void **p;
  if (!slot || !sym) return 0;
  p = (void **)exvkr_sym(sym);
  return p && *p == slot;
}

int exvkr_h_cow_equip_shared(exvkr_ctx *c) {
  void *o;
  if ((int)(uint32_t)c->x[0] != 11) return 0;
  o = cow_slot11_new(&g_cow_slot11_equip, 0xa8, "_ZN21UserUnitEquipInfoListC2Ev", NULL);
  if (!o) {
    COW_LOG("slot11 equip alloc failed -> return NULL (original shared(11) blocked)");
    c->x[0] = 0;
    return 1;
  }
  c->x[0] = (uint64_t)(uintptr_t)o;
  return 1;
}

int exvkr_h_cow_deck_shared(exvkr_ctx *c) {
  void *o;
  if ((int)(uint32_t)c->x[0] != 11) return 0;
  o = cow_slot11_new(&g_cow_slot11_deck, 0x38, NULL, "_ZN17UserPartyDeckListC2Ei");
  if (!o) {
    COW_LOG("slot11 deck alloc failed -> return NULL (original shared(11) blocked)");
    c->x[0] = 0;
    return 1;
  }
  c->x[0] = (uint64_t)(uintptr_t)o;
  return 1;
}

int exvkr_h_cow_beast_shared(exvkr_ctx *c) {
  void *o;
  if ((int)(uint32_t)c->x[0] != 11) return 0;
  o = cow_slot11_new(&g_cow_slot11_beast, 0x40, NULL, "_ZN21UserBeastDeckInfoListC2Ei");
  if (!o) {
    COW_LOG("slot11 beast alloc failed -> return NULL (original shared(11) blocked)");
    c->x[0] = 0;
    return 1;
  }
  c->x[0] = (uint64_t)(uintptr_t)o;
  return 1;
}

int exvkr_h_cow_deck_current(exvkr_ctx *c) {
  if (!cow_slot11_is_current("temporaryInstance", g_cow_slot11_deck)) return 0;
  c->x[0] = 11;
  return 1;
}

int exvkr_h_cow_beast_current(exvkr_ctx *c) {
  if (!cow_slot11_is_current("_ZN21UserBeastDeckInfoList17temporaryInstanceE", g_cow_slot11_beast)) return 0;
  c->x[0] = 11;
  return 1;
}

int exvkr_h_cow_equip_current(exvkr_ctx *c) {
  (void)c;
  if (!cow_slot11_is_current("_ZN21UserUnitEquipInfoList17temporaryInstanceE", g_cow_slot11_equip)) return 0;
  c->x[0] = 11;
  return 1;
}

int exvkr_h_cow_active_deck(exvkr_ctx *c) {
  void *gs = (void *)(uintptr_t)c->x[0];
  if (!gs || *(void **)gs != (void *)&g_rfm_vt[59]) return 0;
  /* r7u39 Stage 0 probe: PLT getActiveDeckNo return on the RFM clone.
     With vt+0x8c0=17 the JP body itself computes 16 at scroll=0, so
     this hook should be a no-op safety net; log the first calls with
     the caller LR and the [+0x5ac] field to judge the trick. */
  {
    static int s0_n;
    if (++s0_n <= 5)
      COW_LOG("s0: getActiveDeckNo(RFM) -> %d caller=0x%lx field5ac=%d", COW_DECK_NO,
              (unsigned long)(c->x[30] - exvkr_base()),
              *(int *)((uint8_t *)gs + 0x5ac));
  }
  c->x[0] = COW_DECK_NO;
  return 1;
}

int exvkr_h_cow_dvr_probe(exvkr_ctx *c) {
  cow_dvr_entry((void *)(uintptr_t)c->x[0]);
  return 0;
}

int exvkr_h_cow_dvr_scrl_list(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  if (!self || !g_cow_dvr_active) return 0;
  if (!cow_dvr_set_scrl_list(self)) {
    COW_LOG("dvr: setScrlList fallback to original");
    return 0;
  }
  return 1;
}

int exvkr_h_cow_dvr_active_deck(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  if (!self || !g_cow_dvr_active) return 0;
  c->x[0] = COW_DECK_NO;
  return 1;
}

/* r7u41 change 11 (BLOCKER-1): template-builder pulse. The pulse
   opens ONLY under the CoW slot fingerprint (PartyRegisterParamInfo
   +0x60=8 selected party type and +0x64=16 selected deck, our slot
   params saved, deck-16 beast object present). A genuine DV slot
   save has +0x64 = the real active deck (0-15), so the fingerprint
   is false there and deck 16 can never ride a DV template. */
static volatile int g_cow_template_pulse_depth;

static int cow_template_fingerprint(void) {
  static void *(*p_shared)(void);
  void *pi;
  if (!g_cow_slot_type_saved) return 0;
  if (!p_shared) p_shared = (void *(*)(void))exvkr_sym("_ZN22PartyRegisterParamInfo6sharedEv");
  pi = p_shared ? p_shared() : NULL;
  if (!pi) return 0;
  if (*(int *)((uint8_t *)pi + 0x60) != COW_PARTY_TYPE) return 0;
  if (*(int *)((uint8_t *)pi + 0x64) != COW_DECK_NO) return 0;
  return cow_rfm_deck16_object_exists();
}

static void cow_template_pulse_enter(const char *what) {
  static int n;
  if (!cow_template_fingerprint()) {
    if (++n <= 10)
      COW_LOG("s0: template pulse skip %s saved=%d (no cow slot fingerprint)", what,
              g_cow_slot_type_saved);
    return;
  }
  g_cow_template_pulse_depth++;
  if (n < 1000000) n++;
  COW_LOG("s0: template pulse enter %s depth=%d", what, g_cow_template_pulse_depth);
}

static void cow_template_pulse_exit(const char *what) {
  if (g_cow_template_pulse_depth > 0) g_cow_template_pulse_depth--;
  COW_LOG("s0: template pulse exit %s depth=%d", what, g_cow_template_pulse_depth);
}

int exvkr_h_cow_tpl_beast_enter(exvkr_ctx *c) {
  (void)c;
  cow_template_pulse_enter("beast");
  return 0;
}

int exvkr_h_cow_tpl_beast_exit(exvkr_ctx *c) {
  (void)c;
  cow_template_pulse_exit("beast");
  return 0;
}

int exvkr_h_cow_tpl_party_enter(exvkr_ctx *c) {
  (void)c;
  cow_template_pulse_enter("party");
  return 0;
}

int exvkr_h_cow_tpl_party_exit_a(exvkr_ctx *c) {
  (void)c;
  cow_template_pulse_exit("party");
  return 0;
}

int exvkr_h_cow_tpl_party_exit_b(exvkr_ctx *c) {
  (void)c;
  cow_template_pulse_exit("party");
  return 0;
}

/* r7u46: PartyRegisterConfirmLoadScene::loadSlot (0x16732c4) calls
   PartyRegisterUtil::getActiveDeckNum() directly outside the save
   builder pulse, receiving 0 (the DV active deck) and sending
   r21y0YzS="0" to PartyRegisterSlotLoadRequest, which overwrote DV
   deck 0 instead of CoW deck 16. At 0x16732c8 (`str w0, [x20,#0x154]`),
   force w0 = 16 ONLY when the CoW slot fingerprint holds; genuine DV
   slot loads keep JP behavior untouched. */
int exvkr_h_cow_tpl_load_deck(exvkr_ctx *c) {
  int orig = (int)(int32_t)c->x[0];
  if (!cow_template_fingerprint()) return 0;
  c->x[0] = COW_DECK_NO;
  g_cow_tpl_load_pending = 1;
  COW_LOG("s0: template load deck orig=%d -> %d (force-reseed armed)", orig, COW_DECK_NO);
  return 0;
}

int exvkr_h_cow_selecting_save(exvkr_ctx *c) {
  void *gs = (void *)(uintptr_t)c->x[19];
  /* r7u41 HIGH-2: save point is 0x19a656c, inside
     ReadyForMissionScene::pushUnitOptionScene just before it writes
     the Selecting singleton. x19 holds the GameScene subobject
     (obj+0x10) there; only the RFM clone (or an active screen4
     session) snapshots, genuine RFM scenes keep JP behavior. */
  if (!gs || (*(void **)gs != (void *)&g_rfm_vt[59] && !g_cow_screen4_beast_active)) return 0;
  cow_selecting_save("pushUnitOptionScene@0x19a656c");
  return 0;
}

#ifdef __APPLE__
#define COW_LR_IS_CUR_DECK_UNIT 0xefba4
#else
#define COW_LR_IS_CUR_DECK_UNIT 0x148bd54
#endif

int exvkr_h_cow_dvr_parade_deck(exvkr_ctx *c) {
  uintptr_t lr;
  if (!c->x[0]) return 0;
  /* BLOCKER-1 client layer: the deck-edit builder (createBody,
     JP return address 0x1e0f054 after its parade-getter call at
     0x1e0f050) always gets the real active deck, in every gate
     section, so b61ICxJk never carries 16 from our hooks. */
  lr = (uintptr_t)(c->x[30] - exvkr_base());
#ifdef __APPLE__
  if (lr == 0x303d64) {
#else
  if (lr == 0x1e0f054) {
#endif
    static int n;
    if (++n <= 5) COW_LOG("s0: parade createBody caller excluded lr=0x%lx", (unsigned long)lr);
    return 0;
  }
  if (g_cow_screen4_beast_active && lr == COW_LR_IS_CUR_DECK_UNIT && (g_cow_dvr_active || cow_deck16_gate() == 0)) {
    c->x[0] = COW_DECK_NO;
    return 1;
  }
  if (g_cow_dvr_active) {
    c->x[0] = COW_DECK_NO;
    return 1;
  }
  if (g_cow_template_pulse_depth > 0) {
    c->x[0] = COW_DECK_NO;
    return 1;
  }
  if (g_cow_depart_started) {
    c->x[0] = COW_DECK_NO;
    return 1;
  }
  return 0;
}

int exvkr_h_cow_dvr_deck_object(exvkr_ctx *c) {
  uintptr_t lr;
  if (!c->x[0]) return 0;
  if (g_cow_dvr_active) {
    if ((int32_t)c->x[1] != 0) return 0;
    c->x[1] = COW_DECK_NO;
    return 0;
  }
  /* r7u45 Stage A: RFM departure safety — never remap general getObject(0)
     (PartyDeckEditRequest::createBody scans decks 0..16), only
     MissionStartScene::moveMapInit's call at 0x19dde4c (LR 0x19dde50). */
  if (!g_cow_depart_started) return 0;
  lr = (uintptr_t)(c->x[30] - exvkr_base());
#ifdef __APPLE__
  if (lr == 0x9a1a50 && (int32_t)c->x[1] == 0) {
#else
  if (lr == 0x19dde50 && (int32_t)c->x[1] == 0) {
#endif
    c->x[1] = COW_DECK_NO;
    COW_LOG("s0: moveMapInit getObject(0) -> %d lr=0x%lx", COW_DECK_NO, (unsigned long)lr);
  }
  return 0;
}

int exvkr_h_cow_dvr_link_info(exvkr_ctx *c) {
  /* r7u41 change 13 (BLOCKER-3, MEDIUM-2): this argument-forcing
     handler is the real enforcer across the mission-start section.
     moveMapInit overwrites the linked deck with its own w19 in
     both parade and non-parade branches; forcing the argument here
     keeps deck 16 linked until mission start finishes.
     r7u43/r7u45 instrumentation: record caller LR, original/forced arg,
     current partyTypes, and deck-16 party/beast object state so any
     early-return in setPartyDeckLinkedInfo (0x1534e98/e9c) is caught. */
  static int n;
  static int (*p_deck_ptype)(void);
  static int (*p_beast_ptype)(void);
  static void *(*p_updl_shared_l)(void);
  static void *(*p_updl_at)(void *, int);
  static int (*p_bpil_cnt)(void *);
  int orig = (int32_t)c->x[0];
  int gate_dvr = g_cow_dvr_active != 0;
  int gate_latch = g_cow_depart_started != 0;
  if (!gate_dvr && !gate_latch) return 0;
  c->x[0] = COW_DECK_NO;
  if (++n <= 30) {
    int ptype_d = -1, ptype_b = -1, d16_cnt = -1, bmax = -1, bno = -1;
    void *d16 = NULL, *b16 = NULL;
    if (!p_deck_ptype) p_deck_ptype = (int (*)(void))exvkr_sym("_ZN17UserPartyDeckList19getCurrentPartyTypeEv");
    if (!p_beast_ptype) p_beast_ptype = (int (*)(void))exvkr_sym("_ZN21UserBeastDeckInfoList19getCurrentPartyTypeEv");
    if (!p_updl_shared_l) p_updl_shared_l = (void *(*)(void))exvkr_sym("_ZN17UserPartyDeckList6sharedEv");
    if (!p_updl_at) p_updl_at = (void *(*)(void *, int))exvkr_sym("_ZN17UserPartyDeckList16getObjectAtIndexEi");
    if (!p_bpil_cnt) p_bpil_cnt = (int (*)(void *))exvkr_sym("_ZN17BasePartyInfoList8getCountEv");
    if (p_deck_ptype) ptype_d = p_deck_ptype();
    if (p_beast_ptype) ptype_b = p_beast_ptype();
    if (p_updl_shared_l && p_updl_at) {
      void *updl = p_updl_shared_l();
      d16 = updl ? p_updl_at(updl, COW_DECK_NO) : NULL;
      if (d16 && p_bpil_cnt) d16_cnt = p_bpil_cnt(d16);
    }
    b16 = cow_rfm_beast_deck_target(&bmax);
    if (b16) bno = cow_rfm_beast_deck_no(b16);
    COW_LOG("s0: linkedBeast setPartyDeckLinkedInfo orig=%d forced=%d lr=0x%lx dvr=%d latch=%d ptype=%d/%d d16=%p(%d) b16=%p(no=%d,max=%d) b=%d,%d,%d,%d,%d,%d",
            orig, COW_DECK_NO, (unsigned long)(c->x[30] - exvkr_base()), gate_dvr, gate_latch, ptype_d, ptype_b, d16,
            d16_cnt, b16, bno, bmax, cow_rfm_beast_get_vt(b16, 0), cow_rfm_beast_get_vt(b16, 1),
            cow_rfm_beast_get_vt(b16, 2), cow_rfm_beast_get_vt(b16, 3), cow_rfm_beast_get_vt(b16, 4),
            cow_rfm_beast_get_vt(b16, 5));
  }
  return 0;
}

int exvkr_h_cow_dvr_equip_deck(exvkr_ctx *c) {
  static int n;
  uintptr_t lr;
  if (!c->x[0]) return 0;
  if (!g_cow_dvr_active && !g_cow_depart_started) return 0;
  /* r7u46: on the RFM departure path (dvr=0, latch=1), UnitEquipResponse::
     readParam (0x1db63b4/0x1db63cc) calls setDeckNoEx while parsing server
     replies for decks 0-15. Only force deck 16 for the two battle-setup
     callers: MissionStartScene::moveMapInit (0x19ddf10) and
     PlayerParty::entry (0x13e1608). */
  lr = (uintptr_t)(c->x[30] - exvkr_base());
#ifdef __APPLE__
  if (!g_cow_dvr_active && lr != 0x9a1998 && lr != 0x74c950) return 0;
#else
  if (!g_cow_dvr_active && lr != 0x19ddf10 && lr != 0x13e1608) return 0;
#endif
  if (++n <= 15)
    COW_LOG("s0: equipDeck setDeckNoEx orig=%d forced=%d lr=0x%lx dvr=%d latch=%d", (int32_t)c->x[1], COW_DECK_NO,
            (unsigned long)lr, g_cow_dvr_active != 0, g_cow_depart_started != 0);
  c->x[1] = COW_DECK_NO;
  return 0;
}

static void *cow_dvr_scrl_clamp(void *self, int idx) {
  uint8_t *vec;
  int count;
  if (!self) return NULL;
  vec = *(uint8_t **)((uint8_t *)self + 0x28);
  if (!vec) return NULL;
  vec = *(uint8_t **)(vec + 0x30);
  if (!vec) return NULL;
  count = *(int *)vec;
  if (count <= 0) return NULL;
  if (idx < 0) idx = 0;
  if (idx >= count) idx = count - 1;
  return *(void **)(*(uint8_t **)(vec + 0x10) + (int64_t)idx * 8);
}

int exvkr_h_cow_dvr_scrl_object(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  /* r7u40: RFM CoW clone too (vt+0x8c0=17 modular deck results feed this
     1-object list as indices at onEditBegin/getActiveObject/onDragEnd*
     etc.). Screen4 flag is only set for the CoW clones, so genuine
     DV / normal RFM keep the original unchecked lookup. */
  if (!self || !(g_cow_dvr_active || g_cow_screen4_beast_active)) return 0;
  c->x[0] = (uint64_t)(uintptr_t)cow_dvr_scrl_clamp(self, (int)(int32_t)c->x[1]);
  return 1;
}

static int cow_scrl_count(void *self) {
  uint8_t *vec;
  if (!self) return 0;
  vec = *(uint8_t **)((uint8_t *)self + 0x28);
  if (!vec) return 0;
  vec = *(uint8_t **)(vec + 0x30);
  if (!vec) return 0;
  return *(int *)vec;
}

/* r7u40: UnitPartyCommon::updateEvent at 0x16ab590 (mov w20,w0 next insn).
   The RFM clone's vt+0x8c0=17 becomes the scroll-list traversal cap while
   the list holds 1 object -> index 1 NULL fault loop (r7u39 entry fail).
   Cap to the real list count, RFM clone only (DVR keeps original). */
int exvkr_h_cow_rfm_update_cap(exvkr_ctx *c) {
  void *gs = (void *)(uintptr_t)c->x[19];
  void *list;
  int count;
  if (!g_cow_screen4_beast_active || g_cow_dvr_active || !gs) return 0;
  list = *(void **)((uint8_t *)gs + COW_RFM_LIST_OFF);
  count = cow_scrl_count(list);
  if (count < 1) return 0;
  c->x[20] = (uint64_t)(uint32_t)count;
  {
    static int n;
    if (!n) {
      n = 1;
      COW_LOG("rfm: updateEvent cap vt17 -> list count=%d", count);
    }
  }
  return 0;
}

int exvkr_h_cow_dvr_edit_init(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  COW_LOG("dvr: 22010 init active=%d block=%d (%p)", g_cow_dvr_active, g_cow_dvr_depart_block, self);
  return 0;
}

static int cow_dvr_slot_deck(exvkr_ctx *c, const char *what) {
  if (!g_cow_dvr_active) return 0;
#ifdef __APPLE__
  c->x[1] = COW_DECK_NO;
#else
  c->x[8] = COW_DECK_NO;
#endif
  COW_LOG("dvr: party slot %s deck=%d", what, COW_DECK_NO);
  return 0;
}

int exvkr_h_cow_dvr_slot_load(exvkr_ctx *c) {
  return cow_dvr_slot_deck(c, "load");
}

int exvkr_h_cow_dvr_slot_save(exvkr_ctx *c) {
  return cow_dvr_slot_deck(c, "save");
}

int exvkr_h_cow_dvr_update(exvkr_ctx *c) {
  static int n;
  void *gs = (void *)(uintptr_t)c->x[19];
  if (n || !g_cow_dvr_active || !gs) return 0;
  n = 1;
  COW_LOG("dvr: update idx=%d deck=%d", (int)(int32_t)c->x[1], COW_DECK_NO);
  return 0;
}

int exvkr_h_cow_dvr_skill_return(exvkr_ctx *c) {
  void *gs = (void *)(uintptr_t)c->x[19];
  if (!g_dvr_vt_ready || !gs || *(void **)gs != (void *)&g_dvr_vt[2]) return 0;
  c->x[1] = COW_DV_SCENE_ID;
  COW_LOG("dvr: skill return sceneId=%d", COW_DV_SCENE_ID);
  return 0;
}

int exvkr_h_cow_dvr_draw_item_list(exvkr_ctx *c) {
  return cow_dvr_draw_item_list((void *)(uintptr_t)c->x[0]);
}

int exvkr_h_cow_dvr_draw_boss_info(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  if (!cow_dvr_is_mine(self)) return 0;
  g_dvr_in_boss_info = 1;
  exvkr_call_orig(c, cow_dvr_draw_boss_info);
  g_dvr_in_boss_info = 0;
  return 1;
}

int exvkr_h_cow_dvr_boss_spr_key(exvkr_ctx *c) {
  const char *key;
  if (!g_dvr_in_boss_info && !g_dvr_in_draw_ui) return 0;
  key = c->x[0] ? exvkr_str_data((const void *)(uintptr_t)c->x[0], NULL) : NULL;
  if (!key) return 0;
  if (g_dvr_in_boss_info && strcmp(key, "parade_mission_start_boss_title_bg") == 0) {
    c->x[0] = 0;
    return 1;
  }
  if (g_dvr_in_draw_ui &&
      (strcmp(key, "parade_mission_start_stamina_info") == 0 ||
       strcmp(key, "parade_mission_start_no_continue") == 0)) {
    c->x[0] = 0;
    return 1;
  }
  return 0;
}

int exvkr_h_cow_dvr_draw_ui(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  if (!cow_dvr_is_mine(self)) return 0;
  cow_dvr_draw_ui_enter(self);
  exvkr_call_orig(c, cow_dvr_draw_ui);
  cow_dvr_draw_ui_leave();
  cow_dvr_bottom_draw(self);
  return 1;
}

int exvkr_h_cow_dvr_btn_batch(exvkr_ctx *c) {
  return cow_dvr_btn_batch(c);
}

int exvkr_h_cow_dvr_boss_text(exvkr_ctx *c) {
  const void *out;
  if (!g_dvr_in_boss_info) return 0;
  out = cow_dvr_boss_text((const void *)(uintptr_t)c->x[1]);
  if (!out) return 0;
  c->x[0] = (uint64_t)(uintptr_t)out;
  return 1;
}

int exvkr_h_cow_dvr_layout_ls(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  if (!cow_dvr_is_mine(self)) return 0;
  COW_LOG("cow: s4_hide_ls layout self=%p", self);
  return 1;
}

int exvkr_h_cow_dvr_update_ls(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  if (!cow_dvr_is_mine(self)) return 0;
  cow_dvr_power_refresh(self);
  COW_LOG("cow: s4_hide_ls update self=%p", self);
  return 1;
}

int exvkr_h_cow_dvr_update_status_up(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  if (!cow_dvr_is_mine(self)) return 0;
  COW_LOG("cow: s4_hide_status_up self=%p", self);
  return 1;
}

int exvkr_h_cow_dvr_layout_ps(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  if (!cow_dvr_is_mine(self)) return 0;
  COW_LOG("cow: s4_hide_ps layout self=%p", self);
  return 1;
}

int exvkr_h_cow_dvr_ps_icon(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  if (!cow_dvr_is_mine(self)) return 0;
  COW_LOG("cow: s4_hide_ps icon self=%p", self);
  return 1;
}

int exvkr_h_cow_party_unit_valid(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  uint8_t sb;
  uint64_t len;
  int kind, mtype, order;

  exvkr_call_orig(c, cow_party_unit_valid);
  if ((int)(uint32_t)c->x[0] != 0 || !self) return 1;
  kind = *(int *)((uint8_t *)self + 0x4c);
  if (kind != 11) return 1;
  mtype = *(int *)((uint8_t *)self + 0x40);
  order = *(int *)((uint8_t *)self + 0x44);
#ifdef __APPLE__
  sb = *(uint8_t *)((uint8_t *)self + 0x3f);
  len = (sb & 0x80) ? *(uint64_t *)((uint8_t *)self + 0x30) : (uint64_t)sb;
#else
  sb = *(uint8_t *)((uint8_t *)self + 0x28);
  len = (sb & 1) ? *(uint64_t *)((uint8_t *)self + 0x30) : (uint64_t)(sb >> 1);
#endif
  if (mtype <= 1 && order >= 0 && order < 6 && len) c->x[0] = 1;
  return 1;
}

int exvkr_h_cow_party_max_unit(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  exvkr_call_orig(c, cow_party_max_unit);
  if (self && *(int *)((uint8_t *)self + 0x4c) == 11) c->x[0] = 6;
  return 1;
}

static void *cow_shared_deck(void) {
  static void *(*fn)(void);
  if (!fn) fn = (void *(*)(void))exvkr_sym("_ZN17UserPartyDeckList6sharedEv");
  return fn ? fn() : NULL;
}

int exvkr_h_cow_equip_savestate_restore(exvkr_ctx *c) {
  static int n;
  if ((int)(uint32_t)c->x[23] != 11) return 0;
  if (!g_cow_slot11_equip) {
    void *(*p_shared11)(int) = (void *(*)(int))exvkr_sym("_ZN21UserUnitEquipInfoList6sharedEi");
    if (p_shared11) {
      void *ret = p_shared11(11);
      if (!g_cow_slot11_equip && ret != NULL) g_cow_slot11_equip = ret;
    }
  }
  if (!g_cow_slot11_equip) {
    COW_LOG("equip savestate restore skipped (CoW slot11 equip unavailable)");
    return 0;
  }
  c->x[20] = (uint64_t)(uintptr_t)g_cow_slot11_equip;
  if (n < 4) {
    n++;
    COW_LOG("equip savestate restore -> CoW set %p (x23=11)", g_cow_slot11_equip);
  }
  return 0;
}

static int cow_mid_in_band(int mid) { return mid >= 98000000 && mid <= 98009999; }

/* Prefer already-verified CoW mission latches over the raw BattleState field. */
static int cow_mission_latch_mid(void) {
  int m;
  if (cow_mid_in_band(g_cow_result_pending_mid)) return g_cow_result_pending_mid;
  m = exvkr_morale_active_mission_id();
  if (cow_mid_in_band(m)) return m;
  return -1;
}

/* Guarded BattleState mission-id live read. Never consults a latch, so a
   non-CoW battle can release a stale result latch. On __APPLE__ an
   out-of-range raw value is rejected as -1 instead of surfacing bogus ids. */
static int cow_battle_state_mid_raw(void) {
  static void *(*p_battle_state)(void);
  void *bs;
  int mid;
  if (!p_battle_state) p_battle_state = (void *(*)(void))exvkr_sym("_ZN11BattleState6sharedEv");
  if (!p_battle_state) return -1;
  bs = p_battle_state();
  if (!bs || (uintptr_t)bs <= 0x10000u || ((uintptr_t)bs & 3u)) return -1;
  mid = *(const int *)((const uint8_t *)bs + 0xb8);
#ifdef __APPLE__
  if (mid <= 0 || mid > 99999999) return -1;
#endif
  return mid;
}

/* Live-first mission read; on __APPLE__ only, fall back to the verified
   latch when the live read is unavailable or out of range. */
static int cow_battle_state_mid_safe(void) {
  int mid = cow_battle_state_mid_raw();
  if (mid > 0 && mid <= 99999999) return mid;
#ifdef __APPLE__
  {
    int latch = cow_mission_latch_mid();
    if (latch >= 0) return latch;
  }
#endif
  return mid;
}

/* r7u43: CoW mission band check for the battle-name gate, without
   the DVR-active requirement cow_battle_mission_id carries (that
   helper gates on g_cow_dvr_active, which the RFM path never sets). */
static int cow_cow_mission_band_active(void) {
  int live = cow_battle_state_mid_raw();
  if (live > 0 && live <= 99999999) return cow_mid_in_band(live);
  if (cow_mission_latch_mid() >= 0) return 1;
  return 0;
}

static int cow_cow_party_active(void) {
  void *deck;
  /* r7u43: the RFM departure latch (party type 8, deck 16) is a CoW
     party too. The slot11 temporary-instance check below is the DVR
     path and stays first-class for it; genuine DV/general battles
     set neither the latch nor a 980000xx mission, so they are
     untouched. */
  if (g_cow_depart_started || g_cow_depart_type_pending) return 1;
  if (cow_cow_mission_band_active()) return 1;
  if (!g_cow_slot11_deck) return 0;
  if (cow_slot11_is_current("temporaryInstance", g_cow_slot11_deck)) return 1;
  deck = cow_shared_deck();
  return deck && deck == g_cow_slot11_deck;
}

static void cow_s0_dump_linked_beasts(const char *where) {
  static void *(*p_bi_shared)(void);
  static int (*p_deck_ptype)(void);
  static int (*p_beast_ptype)(void);
  void *lst;
  int ptype_d = -1, ptype_b = -1, linked_n = 0;
  int64_t count = 0, i;
  char buf[256];
  int pos = 0;
  if (!p_bi_shared) p_bi_shared = (void *(*)(void))exvkr_sym("_ZN17UserBeastInfoList6sharedEv");
  if (!p_deck_ptype) p_deck_ptype = (int (*)(void))exvkr_sym("_ZN17UserPartyDeckList19getCurrentPartyTypeEv");
  if (!p_beast_ptype) p_beast_ptype = (int (*)(void))exvkr_sym("_ZN21UserBeastDeckInfoList19getCurrentPartyTypeEv");
  if (p_deck_ptype) ptype_d = p_deck_ptype();
  if (p_beast_ptype) ptype_b = p_beast_ptype();
  buf[0] = '\0';
  lst = p_bi_shared ? p_bi_shared() : NULL;
  if (lst) {
    uint8_t *arr = *(uint8_t **)((uint8_t *)lst + 0x30);
    if (arr) {
      count = *(int64_t *)arr;
      void **entries = *(void ***)(arr + 0x10);
      for (i = 0; entries && i < count && i < 64; i++) {
        uint8_t *bi = (uint8_t *)entries[i];
        const char *uid;
        int bid;
        if (!bi) continue;
        uid = exvkr_str_data(bi + 0xe8, NULL);
        if (!uid || !uid[0]) continue;
        bid = *(int *)(bi + 0x68);
        linked_n++;
        if (pos < (int)sizeof buf - 24) {
          int w = snprintf(buf + pos, sizeof buf - (size_t)pos, "%s%d=%s", pos ? "," : "", bid, uid);
          if (w > 0 && w < (int)(sizeof buf - (size_t)pos)) pos += w;
        }
      }
    }
  }
  COW_LOG("s0: %s ptype=%d/%d owned_beasts=%ld linked=%d [%s]", where ? where : "?", ptype_d, ptype_b, (long)count,
          linked_n, buf);
}

int exvkr_h_cow_battle_name_skip(exvkr_ctx *c) {
  int pos = (int)(uint32_t)c->x[0];
  if (pos != 5 || !cow_cow_party_active()) return 0;
  {
    static int n;
    if (++n <= 3) {
      COW_LOG("s0: battle_name pos=5 beasts=%d %d %d %d %d %d", cow_rfm_beast_at(0), cow_rfm_beast_at(1),
              cow_rfm_beast_at(2), cow_rfm_beast_at(3), cow_rfm_beast_at(4), cow_rfm_beast_at(5));
      if (n == 1) cow_s0_dump_linked_beasts("battle_name");
      COW_LOG("battle_name pos=5 cow-party=1 -> use unit name");
    }
  }
  c->x[0] = 0;
  return 0;
}

int exvkr_h_cow_battle_party_restore(exvkr_ctx *c) {
  static void (*p_change_party_type)(int);
  (void)c;
  /* r7u41 change 14: full restore bundle (link relink on the RFM
     path, slot params, Selecting, actual-deck release) plus the
     party-type reset. The type reset also runs when a fallback
     already cleared the latch, via g_cow_depart_type_pending. */
  if (!g_cow_depart_started && !g_cow_depart_type_pending && !g_cow_slot_type_saved &&
      !g_cow_selecting_saved && !g_cow_depart_party_info_set)
    return 0;
  cow_cow_depart_cleanup("battle-end");
  if (!g_cow_depart_type_pending) return 0;
  g_cow_depart_type_pending = 0;
  if (!p_change_party_type)
    p_change_party_type = (void (*)(int))exvkr_sym("_ZN13PartyDeckUtil15changePartyTypeEi");
  if (p_change_party_type) p_change_party_type(1);
  COW_LOG("battle end -> changePartyType(1)");
  return 0;
}

#define COW_WAVE_EXIT_OFF 0x163025c

static int cow_battle_mission_id(void) {
  int mid;
  if (!g_cow_dvr_active) return -1;
  mid = cow_battle_state_mid_raw();
  if (mid > 0 && mid <= 99999999) return cow_mid_in_band(mid) ? mid : -1;
  mid = cow_mission_latch_mid();
  if (mid >= 0) return mid;
  mid = cow_battle_state_mid_safe();
  if (!cow_mid_in_band(mid)) return -1;
  return mid;
}

int exvkr_h_cow_battle_end(exvkr_ctx *c) {
  static void (*p_base_exit)(void *);
  void *self = (void *)(uintptr_t)c->x[0];
  int mid = cow_battle_mission_id();
  if (!self || mid < 0) return 0;
  if (!p_base_exit) p_base_exit = EXVKR_FN(void (*)(void *), COW_WAVE_EXIT_OFF);
  COW_LOG("cow: battle_end route=10012 mission=%d", mid);
  g_cow_end_pending = 1;
  p_base_exit(self);
  c->x[0] = 0;
  return 1;
}

/* r7u70 HIGH: jp_morale.c (non-CoW battle init) releases the result latch
   through this export instead of touching the jp_cow.c static directly. */
void exvkr_cow_clear_result_latch(void) {
  g_cow_result_pending_mid = 0;
  g_cow_result_log_seen = 0;
}

int exvkr_h_cow_battle_lose(exvkr_ctx *c) {
  int mid;
  /* r7u70 HIGH: release before the cow_battle_mission_id() gate, which
     depends on g_cow_dvr_active and misses the RFM defeat path. */
  if (g_cow_result_pending_mid != 0) {
    g_cow_result_pending_mid = 0;
    g_cow_result_log_seen = 0;
    g_cow_end_pending = 2;
  }
  mid = cow_battle_mission_id();
  if (mid < 0) return 0;
  COW_LOG("cow: battle_lose route=0 mission=%d", mid);
  g_cow_end_pending = 2;
  g_cow_result_pending_mid = 0; /* r7u69: defeat releases the result latch */
  g_cow_result_log_seen = 0;
  c->x[0] = 0;
  return 0;
}

/* r7u70 HIGH: raw live BattleState mission id (no latch, no CoW band filter). */

static int cow_tfa_battle_mid(void) {
  int mid = cow_battle_state_mid_raw();
  if (mid < 98000000 || mid > 98009999) return -1;
  return mid;
}

/* r7u65 M3-A: MissionEndScene::updateEvent entry (0x19dcd50), attach.
   Disasm-verified on the pristine JP libgame.so:
     0x19dcd60 ldr w8,[x0,#0x544]   ; completion state offset 0x544
     0x19dcd64 cmp w8,#1            ; complete == 1 (ctor zeroes it, 0x19dcfd8)
     0x19dcd68 b.ne 0x19dcdb0       ; ret path
     ... tail-br via vtable+0x6a8 (changeScene) at 0x19dcdac on success.
   Triple-isolation guard: CoW mid range AND the r7u69 result latch
   (g_cow_result_pending_mid == mid; DVR/depart/band kept for the DVR
   path) AND g_cow_end_pending != 2 (not defeat) AND the verified
   completion state. Anything else returns 0 untouched so the
   native JP result flow (normal / DV / defeat / retire) runs verbatim.
   On the CoW-victory path the bridge settles score+candidates once, the
   reply is cached for scene 940008, and zeroing the completion state
   makes the original immediately take its b.ne early-return — the native
   result transition is blocked before changeSceneId(940008) queues ours. */
int exvkr_h_cow_mission_end_update(exvkr_ctx *c) {
  void *self = (void *)(uintptr_t)c->x[0];
  uint32_t state;
  int mid;
  int64_t max_dmg = 0;
  int weak = 0, chain = 0, turns = 0, final_morale = 0, gained = 0, dead = 0;
  int another_season = 0, another_tier = 0, another_ct = 0;
  char req[256];
  const char *args[1];
  char *reply;
  exvkr_json *j;
  int snap_ok = 0;
  int snap_tried = 0;
  if (!self) return 0;
#ifdef __APPLE__
  state = *(const uint32_t *)((const uint8_t *)self + 0x4dc);
#else
  state = *(const uint32_t *)((const uint8_t *)self + 0x544);
#endif
  if (state != 1) return 0;
  if (g_cow_end_pending == 2) {
    g_cow_result_pending_mid = 0; /* r7u69: defeat never enters screen 8 */
    g_cow_result_log_seen = 0;
    return 0;
  }
  /* r7u70 HIGH: a live non-CoW mission releases the latch at once and
     keeps the native result flow; only an emptied BattleState
     (live_mid <= 0) may fall back to g_cow_result_pending_mid. */
  {
    int live_mid = cow_battle_state_mid_raw();
    if (live_mid > 0 && (live_mid < 98000000 || live_mid > 98009999)) {
      g_cow_result_pending_mid = 0;
      g_cow_result_log_seen = 0;
      return 0;
    }
  }
  mid = cow_tfa_battle_mid();
  if (mid < 0) mid = g_cow_result_pending_mid;
  /* r7u69: one-shot diagnostic so a missed screen-8 entry is traceable
     in logcat without per-frame spam. The snapshot taken here is reused
     below (snap_tried) instead of sampling twice. */
  if (g_cow_result_pending_mid != 0 && !g_cow_result_log_seen) {
    snap_ok = exvkr_cow_battle_stats_snapshot(&max_dmg, &weak, &chain, &turns, &final_morale, &gained, &dead) ? 1 : 0;
    snap_tried = 1;
    COW_LOG("[COW_M3] mission_end_update mid=%d state=%d end_pending=%d snap_ok=%d", mid, (int)state,
            (int)g_cow_end_pending, snap_ok);
    g_cow_result_log_seen = 1;
  }
  if (mid < 98000000 || mid > 98009999) return 0;
  if (!(g_cow_result_pending_mid == mid || g_cow_dvr_active || g_cow_depart_started ||
        cow_cow_mission_band_active()))
    return 0;
  if (g_cow_tfa_end_self == self) return 0;
  cow_resolve_syms();
  if (!p_change_scene_id) return 0;
  if (snap_tried) {
    if (!snap_ok) {
      COW_LOG("[COW_M3] stats snapshot invalid mid=%d -> native result fallback", mid);
      return 0;
    }
  } else if (!exvkr_cow_battle_stats_snapshot(&max_dmg, &weak, &chain, &turns, &final_morale, &gained, &dead)) {
    COW_LOG("[COW_M3] stats snapshot invalid mid=%d -> native result fallback", mid);
    return 0;
  }
  if (turns < 1) turns = 1; /* a valid victory snapshot always has >= 1 turn */
  snprintf(req, sizeof req, "cow_tfa_end:%d:%lld:%d:%d:%d:%d:%d:%d:", mid, (long long)max_dmg, weak, chain, turns,
           final_morale, gained, dead);
  /* DC118366-4: S31-S34 Echelon 5 only - append optional 1 token (never touches other seasons). */
  if (exvkr_cow_another_result(&another_season, &another_tier, &another_ct) && another_season >= 31 &&
      another_season <= 34 && another_tier == 5) {
    size_t used = strlen(req);
    if (used + 5 <= sizeof req) snprintf(req + used, sizeof req - used, "ct=%d", another_ct ? 1 : 0);
  }
  args[0] = req;
  reply = exvkr_bridge("shopArchive", "(Ljava/lang/String;)Ljava/lang/String;", 1, args);
  j = reply ? exvkr_json_parse(reply) : NULL;
  free(reply);
  if (!j || (int)exvkr_json_num(exvkr_json_get(j, "ok"), 0) != 1) {
    COW_LOG("tfa_end: bridge reply bad mid=%d -> native result fallback", mid);
    if (j) exvkr_json_free(j);
    return 0;
  }
  if (g_cow_tfa_result) exvkr_json_free(g_cow_tfa_result);
  g_cow_tfa_result = j;
  g_cow_tfa_end_self = self;
  g_cow_tfa_end_mid = mid;
  COW_LOG("tfa_end: mid=%d dmg=%lld weak=%d chain=%d turns=%d morale=%d gained=%d dead=%d another=%d/%d ct=%d -> sceneId=%d", mid,
          (long long)max_dmg, weak, chain, turns, final_morale, gained, dead, another_season, another_tier, another_ct,
          COW_RESULT_SCENE_ID);
#ifdef __APPLE__
  *(uint32_t *)((uint8_t *)self + 0x4dc) = 0;
#else
  *(uint32_t *)((uint8_t *)self + 0x544) = 0;
#endif
  g_cow_result_pending_mid = 0; /* r7u69: consumed by this transition */
  g_cow_result_log_seen = 0;
  p_change_scene_id(self, COW_RESULT_SCENE_ID);
  return 0;
}

int exvkr_h_cow_scene_after_end(exvkr_ctx *c) {
  int next_id;
  /* r7u41 change 14b fallback: the RFM path never sets
     g_cow_end_pending (its gate needs the DVR flag), so clean the
     latch here too instead of returning on the pending check. */
  if (!g_cow_end_pending) {
    if (g_cow_depart_started && !g_cow_dvr_active) cow_cow_depart_cleanup("scene-after-end");
    return 0;
  }
  next_id = (int)(uint32_t)c->x[1];
  g_cow_end_pending = 0;
  COW_LOG("cow: scene_after_end id=%d active=%d", next_id, g_cow_dvr_active);
  if (g_cow_dvr_active) cow_dvr_turn_off("end");
  else if (g_cow_depart_started) cow_cow_depart_cleanup("scene-after-end");
  return 0;
}

static int cow_dvr_selected_mission_id(void) {
  static const int *sel;
  int mid;
  if (!g_cow_dvr_active) return -1;
  if (!sel) sel = (const int *)exvkr_sym("_ZN26ParadeReadyForMissionScene17SELECT_MISSION_IDE");
  if (!sel) return -1;
  mid = *sel;
  if (mid < 98000000 || mid >= 98010000) return -1;
  return mid;
}

static int cow_result_exit_common(exvkr_ctx *c) {
  int from = (int)(uint32_t)c->x[1];
  /* r7u41 change 14b fallback: on the RFM path the mission-id
     lookups below both need the DVR flag and miss, so run the
     depart cleanup here at result-exit time regardless. */
  if (g_cow_depart_started && !g_cow_dvr_active) cow_cow_depart_cleanup("result-exit");
  else if (g_cow_depart_type_pending && !g_cow_dvr_active)
    cow_depart_type_pending_clear("result-exit");
  int mid = cow_dvr_selected_mission_id();
  if (mid < 0) mid = cow_battle_mission_id();
  if (mid < 0 || from == COW_MANAGE_SCENE_ID) return 0;
  if (g_cow_end_pending == 1)
    COW_LOG("cow: result_exit from=%d to=%d", from, COW_MANAGE_SCENE_ID);
  else
    COW_LOG("cow: lose_exit to=%d", COW_MANAGE_SCENE_ID);
  g_cow_end_pending = 0;
  c->x[1] = (uint64_t)(uint32_t)COW_MANAGE_SCENE_ID;
  if (g_cow_dvr_active) cow_dvr_turn_off("result exit");
  return 0;
}


int exvkr_h_cow_result_exit1(exvkr_ctx *c) { return cow_result_exit_common(c); }
int exvkr_h_cow_result_exit2(exvkr_ctx *c) { return cow_result_exit_common(c); }
int exvkr_h_cow_result_exit3(exvkr_ctx *c) { return cow_result_exit_common(c); }
int exvkr_h_cow_result_exit4(exvkr_ctx *c) { return cow_result_exit_common(c); }
int exvkr_h_cow_result_exit5(exvkr_ctx *c) { return cow_result_exit_common(c); }
int exvkr_h_cow_result_exit6(exvkr_ctx *c) { return cow_result_exit_common(c); }

int exvkr_h_cow_create_scene(exvkr_ctx *c) {
  int scene_id = (int)(uint32_t)c->x[0];
  void *obj;

  if (scene_id == COW_FORTUNA_SCENE_ID) {
    obj = cow_rfm_fortuna_create();
    COW_LOG("create_scene sceneId=%d (fortuna select) obj=%p", scene_id, obj);
    if (!obj) return 0;
    c->x[0] = (uint64_t)(uintptr_t)obj;
    return 1;
  }
  if (scene_id == COW_RESULT_SCENE_ID) {
    obj = cow_rfm_result_create();
    COW_LOG("create_scene sceneId=%d (battle result) obj=%p", scene_id, obj);
    if (!obj) return 0;
    c->x[0] = (uint64_t)(uintptr_t)obj;
    return 1;
  }
  if (scene_id == COW_MORALE_SCENE_ID) {
    obj = cow_rfm_morale_create();
    COW_LOG("create_scene sceneId=%d (morale-info) obj=%p", scene_id, obj);
    if (!obj) return 0;
    c->x[0] = (uint64_t)(uintptr_t)obj;
    return 1;
  }
  if (scene_id == COW_DV_SCENE_ID) {
    const char *why = g_cow_dvr_spawned ? "respawn" : "enter";
    obj = cow_dvr_create();
    g_cow_dvr_spawned = 1;
    COW_LOG("create_scene sceneId=%d reason=%s obj=%p", scene_id, why, obj);
    if (!obj) return 0;
    c->x[0] = (uint64_t)(uintptr_t)obj;
    return 1;
  }
  if (scene_id == COW_PARTY_SCENE_ID) {
    obj = cow_rfm_create();
    COW_LOG("create_scene sceneId=%d (rfm) obj=%p", scene_id, obj);
    if (!obj) {
      COW_LOG("create_scene sceneId=%d unavailable -> JP factory returns NULL for this id", scene_id);
      return 0;
    }
    c->x[0] = (uint64_t)(uintptr_t)obj;
    return 1;
  }
  if (scene_id == COW_REWARDS_SCENE_ID) {
    obj = cow_rfm_rwd_create();
    COW_LOG("create_scene sceneId=%d (rewards) obj=%p", scene_id, obj);
    if (!obj) return 0;
    c->x[0] = (uint64_t)(uintptr_t)obj;
    return 1;
  }
  if (scene_id == COW_MANAGE_SCENE_ID) {
    obj = cow_mdc_create();
    if (!obj) obj = exvkr_cow_new_manage_difficulty();
    COW_LOG("create_scene sceneId=%d (md) obj=%p", scene_id, obj);
    if (!obj) {
      COW_LOG("create_scene sceneId=%d unavailable (no carve on this platform) -> JP factory returns NULL",
              scene_id);
      return 0;
    }
    c->x[0] = (uint64_t)(uintptr_t)obj;
    return 1;
  }
  if (scene_id == COW_EN_TOP_SCENE_ID) scene_id = COW_SCENE_ID;
  if (scene_id != COW_SCENE_ID) return 0;
  g_cow_result_pending_mid = 0; /* r7u69: entering screen 1 (940000) releases the latch */
  g_cow_result_log_seen = 0;

  if (!p_znew) {
    p_znew = (cow_new_fn)dlsym(RTLD_DEFAULT, "_Znwm");
#ifdef __ANDROID__
    if (!p_znew) {
      void *cxx = dlopen("libc++_shared.so", RTLD_NOW | RTLD_NOLOAD);
      if (cxx) p_znew = (cow_new_fn)dlsym(cxx, "_Znwm");
    }
#endif
  }
  if (!p_zdel) {
    p_zdel = (void (*)(void *))dlsym(RTLD_DEFAULT, "_ZdlPv");
#ifdef __ANDROID__
    if (!p_zdel) {
      void *cxx = dlopen("libc++_shared.so", RTLD_NOW | RTLD_NOLOAD);
      if (cxx) p_zdel = (void (*)(void *))dlsym(cxx, "_ZdlPv");
    }
#endif
  }
  if (!p_gs_dtor) p_gs_dtor = (void (*)(void *))exvkr_sym("_ZN9GameSceneD2Ev");
  if (!p_gs_ctor) p_gs_ctor = (cow_ctor_fn)exvkr_sym("_ZN9GameSceneC2Ev");
  if (!p_gs_vtable) p_gs_vtable = (void **)exvkr_sym("_ZTV9GameScene");

  if (!p_znew || !p_zdel || !p_gs_dtor || !p_gs_ctor || !p_gs_vtable) {
    COW_LOG("create_scene missing syms new=%p ctor=%p vtable=%p", (void *)p_znew, (void *)p_gs_ctor,
            (void *)p_gs_vtable);
    return 0;
  }

  obj = p_znew(COW_GAME_SCENE_SIZE);
  if (!obj) {
    COW_LOG("create_scene _Znwm(0x%x) returned NULL", COW_GAME_SCENE_SIZE);
    return 0;
  }
  memset(obj, 0, COW_GAME_SCENE_SIZE);
  p_gs_ctor(obj);

  if (!g_cow_vtable_ready) {
    memcpy(g_cow_vtable, p_gs_vtable, sizeof g_cow_vtable);
    g_cow_vtable[2 + 0x558 / 8] = (void *)cow_top_initialize;
    g_cow_vtable[2 + 0x5b8 / 8] = (void *)cow_top_load_files;
    g_cow_vtable[2 + 0x718 / 8] = (void *)cow_top_touch_ended;
    g_cow_vtable[2 + 0x760 / 8] = (void *)cow_top_update_event;
    g_cow_vtable[2 + 0x798 / 8] = (void *)cow_top_back_scene;
    g_cow_vtable[2 + 0x560 / 8] = (void *)cow_top_on_visible;
    g_cow_vtable[2 + 0x578 / 8] = (void *)cow_top_on_invisible;
    g_cow_vtable[2 + 0x780 / 8] = (void *)cow_top_init_sub_header;
    g_cow_vtable[3] = (void *)cow_top_delete;
    g_cow_vtable_ready = 1;
  }
  *(void **)obj = &g_cow_vtable[2];
  c->x[0] = (uint64_t)(uintptr_t)obj;
  COW_LOG("create_scene sceneId=%d obj=%p vtable=%p", scene_id, obj, (void *)&g_cow_vtable[2]);
  return 1;
}

#ifdef __APPLE__
void *exvkr_cow_new_manage_difficulty(void) { return NULL; }
#endif
