#pragma once
#ifdef __APPLE__
void exvkr_ios_log(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
const char *exvkr_ios_files_dir(void);
char *exvkr_ios_bridge(const char *method, int nargs, const char *const *args);
void exvkr_ios_open_account_manager(void);
int exvkr_ios_fetch_resource(const char *rel, const char *dst_path);
void exvkr_ios_updater_start(void);
int exvkr_ios_updater_is_ready(void);
void exvkr_ios_updater_wait_until_ready(void);
int exvkr_ios_py_is_active(void);
void exvkr_ios_py_prewarm(void);
char *exvkr_ios_py_bridge(const char *method, int nargs, const char *const *args);
void exvkr_ios_set_in_battle(int active);
#ifdef __OBJC__
@class NSString;
@class NSData;
@class NSDictionary;
int exvkr_ios_py_handle_http(NSString *method, NSString *path, NSDictionary *headers,
                             NSData *body, int *outStatus, NSDictionary **outHeaders,
                             NSData **outBody);
#endif
#else
#include <android/log.h>
#endif
#include <stdint.h>

void uiovr_uiko_reset(void);
void uiovr_art_reset(void);

typedef struct {
  uint64_t x[31];
  uint64_t nzcv;
  uint64_t sp;
  uint64_t result;
  uint64_t fpsr, fpcr;
  union { __uint128_t v; double d; float s; } q[32];
} exvkr_ctx;
_Static_assert(sizeof(exvkr_ctx) == 0x320, "ctx layout must match cave.S");

typedef int (*exvkr_handler)(exvkr_ctx *c);

#define EXVKR_TAG "EXVKR_STATIC"
#ifdef __APPLE__
#define EXVKR_LOG(...) exvkr_ios_log(__VA_ARGS__)
#define EXVKR_NODE_SHIFT  (-0x48)
#define EXVKR_SCENE_SHIFT (-0x68)
#define EXVKR_BMGR_SHIFT  (-0x48)
#else
#define EXVKR_LOG(...) __android_log_print(ANDROID_LOG_INFO, EXVKR_TAG, __VA_ARGS__)
#define EXVKR_NODE_SHIFT  0
#define EXVKR_SCENE_SHIFT 0
#define EXVKR_BMGR_SHIFT  0
#endif
#define EXVKR_NODE_OFF(off)  ((off) + EXVKR_NODE_SHIFT)
#define EXVKR_SCENE_OFF(off) ((off) + EXVKR_SCENE_SHIFT)
#define EXVKR_BMGR_OFF(off)  ((off) + EXVKR_BMGR_SHIFT)

uintptr_t exvkr_base(void);
const char *exvkr_files_dir(void);
int exvkr_should_log(unsigned n);
void jp_crash_dump_init(void);
#define EXVKR_PTR(off) ((void *)(exvkr_base() + (off)))
#define EXVKR_FN(type, off) ((type)(exvkr_base() + (off)))

void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn);
#define exvkr_call_orig(c, handler) exvkr_call_orig_abs((c), exvkr_base() + EXVKR_ORIG_##handler)

void exvkr_call_sret1(uintptr_t fn, void *self, void *out);
void exvkr_call_orig_stack3(exvkr_ctx *c, uintptr_t fn, uint64_t a0, uint64_t a1, uint64_t a2);
void exvkr_call_orig_stack1(exvkr_ctx *c, uintptr_t fn, uint64_t stack_arg0);
#define exvkr_call_orig_stack1_m(c, handler, arg0) \
  exvkr_call_orig_stack1((c), exvkr_base() + EXVKR_ORIG_##handler, (arg0))

#include <stddef.h>

void *exvkr_sym(const char *mangled);
#define exvkr_orig_fn(handler) ((void *)(exvkr_base() + EXVKR_ORIG_##handler))

int exvkr_qol_btalk_active(void);
int exvkr_marquee_enabled(void);

int exvkr_is_dev(void);
const char *exvkr_ffbe_dir(void);
const char *exvkr_ui_ko_dir(void);
const char *exvkr_exvius_dir(void);

char *exvkr_read_file(const char *path, size_t *len);
int exvkr_file_exists(const char *path);

const char *exvkr_str_data(const void *s, size_t *len);
void exvkr_str_assign(void *s, const char *v);
void exvkr_str_init(void *s, const char *v);
void exvkr_str_destroy(void *s);

char *exvkr_bridge(const char *method, const char *signature, int nargs, const char *const *args);
void exvkr_open_account_manager(void);

typedef struct exvkr_json exvkr_json;
exvkr_json *exvkr_json_parse(const char *text);
void exvkr_json_free(exvkr_json *j);
enum { EXVKR_JNULL, EXVKR_JBOOL, EXVKR_JNUM, EXVKR_JSTR, EXVKR_JARR, EXVKR_JOBJ };
int exvkr_json_type(const exvkr_json *j);
const exvkr_json *exvkr_json_get(const exvkr_json *obj, const char *key);
const exvkr_json *exvkr_json_at(const exvkr_json *arr, int i);
const char *exvkr_json_key_at(const exvkr_json *obj, int i);
int exvkr_json_len(const exvkr_json *j);
double exvkr_json_num(const exvkr_json *j, double dflt);
const char *exvkr_json_str(const exvkr_json *j, const char *dflt);

extern volatile int exvkr_in_gacha_subheader;
extern volatile int exvkr_in_talk_script;
int exvkr_gacha_in_top_list(void);
int exvkr_gacha_parent_of(int gacha_id);
int exvkr_gacha_tab_filter(int gacha_id, int tab_slot);
void exvkr_gacha_ensure_hierarchy(void);
void exvkr_gacha_on_top_scene(void *scene);
const char *exvkr_icon_fallback(const char *name);
int exvkr_battle_speed_mult(void);
int exvkr_battle_speed_touched(void);
void exvkr_battle_speed_set_mult(int mult);

void exvkr_note_missing_asset(const char *rel);
void exvkr_note_mst_load_fail(void);
void exvkr_snapshot_local_fail(char *out_missing, size_t cap, int *out_mst_fail, int consume);
